"""İçerik uyarıları, özel bildirimler ve insan incelemesi."""

import logging

import discord

from core.audit import audit_event, destination
from core.permissions import access, staff_level
from core.screens import ERROR, personal
from core.theme import ORANGE
from core.ui import confirm, reply
from database import content_cases as cases
from database import staff
from database.store import Denied
from services.content_filter import age_restricted, inspect_message
from services.delete_actor import mark_own
from services.workload import guard

log = logging.getLogger(__name__)


# Üyeye özel mesajla giden itiraz düğmesidir. Süresiz olduğu için bot yeniden başlasa da çalışır.
# Kullanan: ContentGuard.check, cogs.guard.Guard.cog_load.
# Temel sınıf: discord.ui.View.
class Appeal(discord.ui.View):
    # Görünümü süresiz kurar, böylece eski bildirimlerdeki düğme de tanınır.
    def __init__(self):
        """Önceki inceleme mesajları için kalıcı itiraz denetimini kur."""
        super().__init__(timeout=None)

    # Özel mesajdaki vakaya itirazı bir kez kaydeder ve moderasyon loguna bildirir. Kapanmış veya
    # itiraz edilmiş kayıtta işlem yapmaz.
    # Çağıran: düğmeye basılması.
    # Kullandığı: database.content_cases.appeal, core.screens.personal, core.audit.audit_event.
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
            return await personal(i, "Kayıt kapanmış veya itiraz zaten alınmış.", seconds=ERROR)
        gid, number = result
        await i.response.edit_message(
            content=f"#{number} için itirazın kaydedildi. İçeriği tekrar gönderme.", view=None
        )
        guild = i.client.get_guild(gid)
        if guild:
            await audit_event(
                i.client,
                guild,
                f"<@{i.user.id}> #{number} numaralı incelemeye itiraz etti. /sicil ile incele.",
                "moderation",
                title="İçerik itirazı",
                color=ORANGE,
            )


# Mesajlardaki yetişkin içerik bağlantılarını denetler ve vaka açar. Olay bileşeni her yeni ve
# düzenlenen mesajı buraya verir.
# Kullanan: cogs.guard.Guard.
class ContentGuard:
    # Denetimin kullanacağı bot nesnesini saklar.
    def __init__(self, bot):
        """İçerik incelemesini botun olay akışına bağla."""
        self.bot = bot

    # Ayara göre şüpheli mesajı izler veya siler, vakayı loglar ve yazarına itiraz yolunu bildirir.
    # Mesaj işlendiyse çağırana bunu haber verir.
    # Kullandığı: services.content_filter.age_restricted, services.content_filter.inspect_message,
    # database.content_cases.flag, services.delete_actor.mark_own, database.content_cases.count ve
    # 2 yer daha.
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
        why = inspect_message(message, extra)
        if not why:
            return False
        uid = message.author.id
        cid = message.channel.id
        ref = f"<@{uid}> • <#{cid}> • {message.id}"
        db = s.db
        number = cases.flag(db, guild.id, guild.me.id, uid, cid, message.id, why)
        if not number:
            # İzlemeden kaldırmaya geçildiğinde aynı mesajın yeni sürümünü de engelle.
            if mode == "kaldır":
                try:
                    mark_own(self.bot, message.id)
                    await message.delete()
                except discord.NotFound:
                    pass
                except discord.HTTPException:
                    log.warning("Tekrar düzenlenen mesaj silinemedi • %s", message.id)
            return True
        status = "İzleme • silinmedi"
        if mode == "kaldır":
            try:
                mark_own(self.bot, message.id)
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
            f"#{number} · {status}\n{why} • {ref}\nÖnceki doğrulanmış ihlal • {total}\n/sicil ile incele. Tespit tek başına ceza gerekçesi değildir.",
            "moderation",
            title="İçerik incelemesi",
            color=ORANGE,
        )
        if not sent:
            log.warning("Özel moderasyon bildirimi iletilemedi • #%s", number)
        if not message.author.bot:
            try:
                dm = await message.author.send(
                    f"{guild.name} • İnceleme #{number} • {status}\n{why}. Otomatik tespit hatalı olabilir. İtiraz için düğmeyi kullan veya /destek ile numarayı bildir. Bağlantıyı tekrar gönderme.",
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


# Kararı yazar ve moderasyon loguna işler. Onay beklerken yetki alınmış olabileceği için kişiyi
# Discord'dan yeniden okur. /sicil ile panel aynı yolu kullanır.
# Çağıran: review, services.member_panel.act.
# Kullandığı: core.permissions.access, core.permissions.staff_level, database.store.Denied,
# services.workload.guard, database.content_cases.decide, core.audit.audit_event.
async def conclude(i, uid, number, decision):
    """Kararı kaydet, log metnini ve üyenin doğrulanmış ihlal sayısını döndür."""
    guild, _, _ = access(i)
    actor = await guild.fetch_member(i.user.id)
    if not staff_level(i.client.store, guild, actor):
        raise Denied("Moderatör yetkisi değişti.")
    access(i)
    guard(i.client.store, guild, "case", number, actor)
    total = cases.decide(i.client.store.db, guild.id, uid, number, actor.id, decision)
    staff.drop(i.client.store.db, guild.id, "case", number)
    text = f"#{number} • {decision} • Üye <@{uid}> • Doğrulanmış ihlal {total}"
    await audit_event(i.client, guild, text, "moderation", actor_id=i.user.id)
    return text, total


# Kararı üyeye özel mesajla bildirir. Üye ayrılmış veya mesajları kapatmış olabilir, karar yine
# geçerlidir.
# Çağıran: review, services.member_panel.act.
async def notify(guild, member, number, decision):
    """İnceleme sonucunu üyeye ilet."""
    if not member:
        return
    try:
        await member.send(f"{guild.name} • İçerik kaydı #{number} için yetkili kararı • {decision}")
    except discord.HTTPException:
        pass


# /sicil komutundaki doğrulama veya iptal kararını onaya sunar, sonra uygular ve önerilen adımı
# yazar.
# Çağıran: cogs.moderation.Moderation.record.
# Kullandığı: core.permissions.access, database.store.Denied, core.ui.confirm, conclude,
# core.ui.reply, notify.
async def review(i, member, number, decision):
    """Yetkilinin vaka kararını işle."""
    guild, _, _ = access(i)
    if not number or not decision:
        raise Denied("Karar ve vaka numarasını birlikte seç.")
    if not await confirm(
        i,
        f"İçerik kaydı #{number} • {member.mention} • {decision}\nBu karar tek başına Discord cezasını değiştirmez.",
    ):
        return
    text, total = await conclude(i, member.id, number, decision)
    advice = (
        "Kısıtlama uygulanmışsa /susturmakaldır ile ayrıca değerlendir."
        if decision == "iptal"
        else f"Uygun görülürse /sustur ile {10080 if total > 1 else 1440} dakika uygula."
    )
    await reply(i, "İnceleme sonucu", text + "\n" + advice)
    await notify(guild, member, number, decision)


# İçerik denetimi açılmadan önce mesaj izninin ve özel log kanalının hazır olduğunu doğrular.
# Tespitler kimsenin görmediği yerde kaybolmaz.
# Çağıran: cogs.filter_panel.update, services.setup_panel.guard_save.
# Kullandığı: database.store.Denied, core.audit.destination.
def require_log(bot, guild):
    """İnceleme için log kanalının kullanılabildiğini doğrula."""
    if not bot.intents.message_content:
        raise Denied("Önce ENABLE_EVENTS ve Discord Message Content Intent ayarlarını aç.")
    if not destination(bot, guild, "moderation")[0]:
        raise Denied("Önce /ayarlar ile özel bir Moderasyon kayıt kanalı bağla.")
