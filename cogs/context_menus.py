"""Üyeye veya mesaja sağ tıklayınca açılan Uygulamalar menüsü."""

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.board import answers, star
from cogs.community import public
from cogs.policy import target
from core.audit import audit_event, destination
from core.errors import error
from core.permissions import MENUS, access, policy_allows
from core.ui import reply
from database.store import Denied
from services.moderation import perform

REPORTS_PER_HOUR = 5


def present(member):
    """Discord, sunucudan ayrılmış kişiler için Member yerine User gönderir."""
    if not isinstance(member, discord.Member):
        raise Denied("Bu kişi artık sunucuda değil.")
    return member


def recheck(i, menu):
    """Form gönderimi komut ağacından geçmez. Komut sınırını yeniden uygula."""
    if not all(policy_allows(i, name) for name in MENUS[menu]):
        raise Denied("Bu işlem mevcut rolünle veya bu kanalda kullanılamıyor.")


def reportable(i, message):
    """Bildirimi kaydetmeden önce hedefi, log kanalını ve tekrarları denetle."""
    db = public(i).db
    if message.author.id in (i.user.id, i.client.user.id):
        raise Denied("Kendi mesajını veya botun mesajını bildiremezsin.")
    if not destination(i.client, i.guild, "moderation")[0]:
        raise Denied("Bildirimler için moderasyon logu ayarlanmamış. Sunucu sahibine haber ver.")
    if db.execute(
        "SELECT 1 FROM votes WHERE guild=? AND channel=? AND message=? AND user=? AND kind='report'",
        (i.guild_id, message.channel.id, message.id, i.user.id),
    ).fetchone():
        raise Denied("Bu mesajı zaten bildirdin.")
    if (
        db.execute(
            "SELECT count(*) FROM votes WHERE guild=? AND user=? AND kind='report' AND created>unixepoch()-3600",
            (i.guild_id, i.user.id),
        ).fetchone()[0]
        >= REPORTS_PER_HOUR
    ):
        raise Denied(f"Bir saatte en fazla {REPORTS_PER_HOUR} mesaj bildirebilirsin.")
    return db


def excerpt(i, message):
    """Bildirilen metni hazırla. Yaş sınırlı kanallarda log tercihini koru."""
    channel = message.channel
    if channel.is_nsfw() and i.client.store.get(i.guild_id, "log_preview_nsfw") != "1":
        return "Yaş sınırlı kanal. Metin için mesaja git."
    parts = []
    if message.content:
        parts.append(discord.utils.escape_markdown(message.content[:700]))
    if message.attachments:
        parts.append(f"{len(message.attachments)} ek")
    return "\n".join(parts) or "Metin yok."


class Form(discord.ui.Modal):
    reason = discord.ui.TextInput(
        label="Sebep", style=discord.TextStyle.paragraph, min_length=1, max_length=180
    )

    async def on_error(self, i, exc):
        """Form hatasını komutlarla aynı biçimde göster."""
        await error(i, exc)


class WarnForm(Form):
    def __init__(self, member):
        super().__init__(title=f"Uyar · {member.display_name}"[:45])
        self.member = member

    async def on_submit(self, i):
        """Yetki ve hedef, form açıkken değişmiş olabilir. perform ikisini de yeniler."""
        i.extras["shortcut"] = "uyar"
        recheck(i, "Uyar")
        access(i)
        await i.response.defer(ephemeral=True, thinking=True)
        await perform(i, self.member, "warn", self.reason.value)


class ReportForm(Form):
    def __init__(self, message):
        super().__init__(title="Yetkiliye bildir")
        self.message = message
        self.reason.placeholder = "Adın, sebebin ve mesajın içeriği yetkililere iletilir."

    async def on_submit(self, i):
        """Mesajı moderasyon loguna gönder. Gönderilemezse tekrar denenebilsin."""
        message = self.message
        reason = self.reason.value.strip()
        if not reason:
            raise Denied("Sebep boş olamaz.")
        db = reportable(i, message)
        key = (i.guild_id, message.channel.id, message.id, i.user.id)
        # Kart gönderilirken gelen ikinci form aynı bildirimi yinelemesin.
        with db:
            db.execute(
                "INSERT INTO votes(guild,channel,message,user,kind,value) VALUES(?,?,?,?,'report',1)",
                key,
            )
        sent = None
        try:
            await i.response.defer(ephemeral=True, thinking=True)
            sent = await audit_event(
                i.client,
                i.guild,
                f"<@{i.user.id}> bir mesajı bildirdi.",
                "moderation",
                title="Mesaj bildirimi",
                actor_id=i.user.id,
                subject_id=None if message.webhook_id else message.author.id,
                source_id=message.channel.id,
                original_id=message.id,
                url=message.jump_url,
                fields=[
                    ("Mesajın yazarı", f"{message.author.mention} · `{message.author.id}`"),
                    ("Kanal", f"<#{message.channel.id}>"),
                    ("Gerekçe", discord.utils.escape_markdown(reason)),
                    ("İçerik", excerpt(i, message)),
                ],
            )
        finally:
            if not sent:
                with db:
                    db.execute(
                        "DELETE FROM votes WHERE guild=? AND channel=? AND message=? AND user=? AND kind='report'",
                        key,
                    )
        if not sent:
            raise Denied("Bildirim iletilemedi. Biraz sonra tekrar dene.")
        await reply(i, "Bildirim iletildi", "Yetkililer mesajı inceleyecek.")


async def show_profile(i: discord.Interaction, member: discord.Member):
    """Seçilen üyenin /kullanıcıbilgi kartını aç."""
    public(i)
    present(member)
    i.extras["shortcut"] = "kullanıcıbilgi"
    command = i.client.tree.get_command("kullanıcıbilgi")
    await command.callback(command.binding, i, member)


async def show_record(i: discord.Interaction, user: discord.User):
    """Son işlemleri göster. Sunucudan ayrılmış kişilerde de çalışır."""
    access(i)
    i.extras["shortcut"] = "sicil"
    command = i.client.tree.get_command("sicil")
    await command.callback(command.binding, i, member_id=str(user.id))


async def warn(i: discord.Interaction, member: discord.Member):
    """Yetkisiz kullanıcıya veya uygun olmayan hedefe form açma."""
    access(i)
    target(i, present(member))
    await i.response.send_modal(WarnForm(member))


async def report(i: discord.Interaction, message: discord.Message):
    """Bildirim formunu aç."""
    reportable(i, message)
    await i.response.send_modal(ReportForm(message))


async def give_star(i: discord.Interaction, message: discord.Message):
    """Mesaja yıldız ver veya yıldızı geri al."""
    given, total = star(i, message)
    await reply(
        i,
        "Yıldız verildi" if given else "Yıldız geri alındı",
        f"⭐ {total} · Kanalın sıralaması için /topluluk işlem:pano",
    )


async def show_answers(i: discord.Interaction, message: discord.Message):
    """Etkinliğe katılacakları listele."""
    rows = answers(i, message)
    lines = [f"<@{uid}> · {'Katılacak' if value == 1 else 'Belki'}" for uid, value in rows[:80]]
    if len(rows) > 80:
        lines.append(f"ve {len(rows) - 80} kişi daha")
    await reply(i, f"Etkinlik yanıtları • {len(rows)} kişi", "\n".join(lines) or "Henüz yanıt yok.")


class ContextMenus(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.menus = [
            ac.ContextMenu(name=name, callback=callback)
            for name, callback in zip(
                MENUS,
                (show_profile, show_record, warn, report, give_star, show_answers),
                strict=True,
            )
        ]

    async def cog_load(self):
        """Menüleri komut ağacına ekle."""
        for menu in self.menus:
            self.bot.tree.add_command(menu)

    async def cog_unload(self):
        """Modül kaldırıldığında menüleri de kaldır."""
        for menu in self.menus:
            self.bot.tree.remove_command(menu.name, type=menu.type)
