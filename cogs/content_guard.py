"""İçerik uyarıları, özel bildirimler ve insan incelemesi."""

import asyncio
import logging

import discord

from core.audit import audit_event, destination
from core.permissions import access
from core.ui import confirm, reply
from database import content_cases as cases
from database.store import Denied
from services.content_filter import age_restricted, inspect_message

log = logging.getLogger(__name__)


class Appeal(discord.ui.View):
    def __init__(self):
        """Önceki inceleme mesajları için kalıcı itiraz denetimini kur."""
        super().__init__(timeout=None)

    @discord.ui.button(
        label="İtiraz et", custom_id="hb:content:appeal", style=discord.ButtonStyle.secondary
    )
    async def appeal(self, i, button):
        """İlgili vaka için itiraz kaydet."""
        result = (
            cases.appeal(i.client.store.db, i.message.id, i.user.id, i.client.allowed)
            if not i.guild
            else None
        )
        if not result:
            return await i.response.send_message(
                "Kayıt kapanmış veya itiraz zaten alınmış.", ephemeral=True
            )
        gid, number = result
        await i.response.edit_message(
            content=f"#{number} için itirazın kaydedildi. İçeriği tekrar gönderme.", view=None
        )
        guild = i.client.get_guild(gid)
        if guild:
            await audit_event(
                i.client,
                guild,
                f"İtiraz • #{number} • <@{i.user.id}> • /sicil ile incele.",
                "moderation",
            )


class ContentGuard:
    def __init__(self, bot):
        """İçerik incelemesini botun olay akışına bağla."""
        self.bot = bot
        self.slots = asyncio.Semaphore(2)

    async def check(self, message):
        """Mesajı içerik denetiminden geçir."""
        guild = message.guild
        if not guild or guild.id not in self.bot.allowed or message.author.id == self.bot.user.id:
            return False
        s = self.bot.store
        mode = s.get(guild.id, "nsfw", "kapalı")
        if mode not in ("izle", "kaldır") or age_restricted(message.channel):
            return False
        extra = s.get(guild.id, "nsfw_domains", "").split()
        verdict = await inspect_message(message, self.slots, extra)
        if not verdict:
            return False
        why, high = verdict
        # Tarama sürerken sunucu sahibi özelliği veya kanal sınıfını değiştirebilir.
        if s.get(guild.id, "nsfw") != mode or age_restricted(message.channel):
            return False
        uid = message.author.id
        cid = message.channel.id
        ref = f"<@{uid}> • <#{cid}> • {message.id}"
        if not high:
            await audit_event(self.bot, guild, f"{why} • {ref} • Otomatik işlem yok.", "moderation")
            return False
        db = s.db
        number = cases.flag(db, guild.id, guild.me.id, uid, cid, message.id, why)
        if not number:
            # İzlemeden kaldırmaya geçildiğinde aynı mesajın yeni sürümünü de engelle.
            if mode == "kaldır":
                try:
                    await message.delete()
                except discord.NotFound:
                    pass
                except discord.HTTPException:
                    log.warning("Tekrar düzenlenen mesaj silinemedi • %s", message.id)
            return True
        status = "İzleme • silinmedi"
        if mode == "kaldır":
            try:
                await message.delete()
                status = "Kaldırıldı"
            except discord.NotFound:
                status = "Mesaj zaten yok"
            except discord.HTTPException:
                status = "Silinemedi • Mesajları Yönet iznini kontrol et"
        total = cases.count(db, guild.id, uid)
        sent = await audit_event(
            self.bot,
            guild,
            f"İçerik incelemesi #{number} • {status}\n{why} • {ref}\nÖnceki doğrulanmış ihlal • {total}\n/sicil ile incele. Tespit tek başına ceza gerekçesi değildir.",
            "moderation",
        )
        if not sent:
            log.warning("Özel moderasyon bildirimi iletilemedi • #%s", number)
        if not message.author.bot:
            try:
                dm = await message.author.send(
                    f"{guild.name} • İnceleme #{number} • {status}\n{why}. Otomatik tespit hatalı olabilir. İtiraz için düğmeyi kullan veya /destek ile numarayı bildir. Görseli tekrar gönderme.",
                    view=Appeal(),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                with db:
                    db.execute("UPDATE content_reviews SET dm=? WHERE case_id=?", (dm.id, number))
            except discord.HTTPException:
                await audit_event(
                    self.bot,
                    guild,
                    f"#{number} • Üyeye özel mesaj iletilemedi. İtiraz için /destek kullanılabilir.",
                    "moderation",
                )
        return True


async def review(i, member, number, decision):
    """Yetkilinin vaka kararını işle."""
    guild, _, _ = access(i)
    db = i.client.store.db
    if not number or not decision:
        raise Denied("Karar ve vaka numarasını birlikte seç.")
    if not await confirm(
        i,
        f"İçerik kaydı #{number} • {member.mention} • {decision}\nBu karar tek başına Discord cezasını değiştirmez.",
    ):
        return
    actor = await guild.fetch_member(i.user.id)
    if actor.id != guild.owner_id:
        roles = i.client.store.roles(guild.id)
        if not roles or not actor.get_role(roles[0]):
            raise Denied("Moderatör yetkisi değişti.")
    access(i)
    total = cases.decide(db, guild.id, member.id, number, actor.id, decision)
    text = f"#{number} • {decision} • Üye <@{member.id}> • Doğrulanmış ihlal {total}"
    await audit_event(i.client, guild, text, "moderation", actor_id=i.user.id)
    advice = (
        "Kısıtlama uygulanmışsa /susturmakaldır ile ayrıca değerlendir."
        if decision == "iptal"
        else f"Uygun görülürse /sustur ile {10080 if total > 1 else 1440} dakika uygula."
    )
    await reply(i, "İnceleme sonucu", text + "\n" + advice)
    try:
        await member.send(f"{guild.name} • İçerik kaydı #{number} için yetkili kararı • {decision}")
    except discord.HTTPException:
        pass


def require_log(bot, guild):
    """İnceleme için log kanalının kullanılabildiğini doğrula."""
    if not bot.intents.message_content:
        raise Denied("Önce ENABLE_EVENTS ve Discord Message Content Intent ayarlarını aç.")
    if not destination(bot, guild, "moderation")[0]:
        raise Denied("Önce /ayarlar ile özel bir Moderasyon kayıt kanalı bağla.")
