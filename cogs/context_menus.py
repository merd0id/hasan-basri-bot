"""Üyeye veya mesaja sağ tıklayınca açılan Uygulamalar menüsü."""

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.board import answers, star
from cogs.cleanup import PlaceMenu, verify
from cogs.community import public
from cogs.mod_forms import Form, TimeoutForm, WarnForm, open_form, reason_field
from core.audit import audit_event, destination
from core.permissions import MENUS, access
from core.screens import INFO, personal
from core.theme import ACCENT
from core.ui import reply
from database import report_store
from database.store import Denied
from services import reports
from services.message_match import MessageMatch

REPORTS_PER_HOUR = 5


# Seçilen kişinin hâlâ sunucuda olduğunu doğrular. Ayrılmış kişide uyarı ve susturma uygulanamadığı
# için anlaşılır yanıt verir.
# Çağıran: show_profile, warn, mute.
# Kullandığı: database.store.Denied.
def present(member):
    """Discord, sunucudan ayrılmış kişiler için Member yerine User gönderir."""
    if not isinstance(member, discord.Member):
        raise Denied("Bu kişi artık sunucuda değil.")
    return member


# Bildirimin hedefini, log kanalını, tekrarı ve saatlik sınırı denetler. Form açılırken ve
# gönderilirken ayrı ayrı çağrılır.
# Çağıran: ReportForm.on_submit, report.
# Kullandığı: cogs.community.public, database.store.Denied, core.audit.destination.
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


# Bildirim kartına girecek kısa mesaj metnini hazırlar. Yaş sınırlı kanalda, log ayarı izin
# vermiyorsa içeriği yazmaz.
# Çağıran: ReportForm.on_submit.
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


# Üyenin mesajı yetkililere bildirirken gerekçe yazdığı formdur.
# Kullanan: report.
# Temel sınıf: Form.
class ReportForm(Form):
    # Bildirilen mesajı saklar ve hangi bilgilerin yetkililere gideceğini alan ipucunda söyler.
    # Kullandığı: cogs.mod_forms.reason_field.
    def __init__(self, message):
        super().__init__(title="Yetkiliye bildir")
        self.message = message
        self.reason = reason_field()
        self.reason.placeholder = "Adın, sebebin ve mesajın içeriği yetkililere iletilir."
        self.add_item(self.reason)

    # Bildirimi kaydedip moderasyon loguna düğmeli kart gönderir. Kart iletilemezse kaydı geri
    # alır, üye yeniden deneyebilir.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: database.store.Denied, reportable, database.report_store.add,
    # core.audit.audit_event, services.reports.controls ve 4 yer daha.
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
        number = report_store.add(db, message, i.guild_id, i.user.id, reason)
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
                buttons=reports.controls(number),
                fields=[
                    ("Mesajın yazarı", f"{message.author.mention} · `{message.author.id}`"),
                    ("Kanal", f"<#{message.channel.id}>"),
                    ("Gerekçe", discord.utils.escape_markdown(reason)),
                    ("İçerik", excerpt(i, message)),
                ],
            )
        finally:
            if not sent:
                report_store.discard(db, number)
                with db:
                    db.execute(
                        "DELETE FROM votes WHERE guild=? AND channel=? AND message=? AND user=? AND kind='report'",
                        key,
                    )
        if not sent:
            raise Denied("Bildirim iletilemedi. Biraz sonra tekrar dene.")
        report_store.attach(db, number, sent)
        await reply(
            i,
            "Bildirim iletildi",
            "Yetkililer mesajı inceleyecek. Sonuçlanınca özel mesajla haber veririm.",
        )


# Sağ tık menüsünden profil komutunu çalıştırır. Kısa yol adı kaydedildiği için komutun kanal
# kuralları burada da geçerlidir.
# Çağıran: ContextMenus.
# Kullandığı: cogs.community.public, present.
async def show_profile(i: discord.Interaction, member: discord.Member):
    """Seçilen üyenin /kullanıcıbilgi kartını aç."""
    public(i)
    present(member)
    i.extras["shortcut"] = "kullanıcıbilgi"
    command = i.client.tree.get_command("kullanıcıbilgi")
    await command.callback(command.binding, i, member)


# Sağ tık menüsünden kişinin sicilini açar. Kimlikle aradığı için sunucudan ayrılanlarda da sonuç
# verir.
# Çağıran: ContextMenus.
# Kullandığı: core.permissions.access.
async def show_record(i: discord.Interaction, user: discord.User):
    """Son işlemleri göster. Sunucudan ayrılmış kişilerde de çalışır."""
    access(i)
    i.extras["shortcut"] = "sicil"
    command = i.client.tree.get_command("sicil")
    await command.callback(command.binding, i, member_id=str(user.id))


# Yetkiyi denetleyip seçilen üye için uyarı formunu açar.
# Çağıran: ContextMenus.
# Kullandığı: core.permissions.access, cogs.mod_forms.open_form, cogs.mod_forms.WarnForm, present.
async def warn(i: discord.Interaction, member: discord.Member):
    """Uyarı formunu aç."""
    access(i)
    await open_form(i, WarnForm(present(member)))


# Yetkiyi denetleyip seçilen üye için süreli susturma formunu açar.
# Çağıran: ContextMenus.
# Kullandığı: core.permissions.access, cogs.mod_forms.open_form, cogs.mod_forms.TimeoutForm,
# present.
async def mute(i: discord.Interaction, member: discord.Member):
    """Süre ve sebep soran susturma formunu aç."""
    access(i)
    await open_form(i, TimeoutForm(present(member)))


# Mesaj bildirilebiliyorsa gerekçe formunu gösterir. Geçersiz bildirimde üye boşuna form doldurmaz.
# Çağıran: ContextMenus.
# Kullandığı: reportable, ReportForm.
async def report(i: discord.Interaction, message: discord.Message):
    """Bildirim formunu aç."""
    reportable(i, message)
    await i.response.send_modal(ReportForm(message))


# Mesaja yıldız verir veya yıldızı geri alır, toplam sayıyı gösterir.
# Çağıran: ContextMenus.
# Kullandığı: cogs.board.star, core.ui.reply.
async def give_star(i: discord.Interaction, message: discord.Message):
    """Mesaja yıldız ver veya yıldızı geri al."""
    given, total = star(i, message)
    await reply(
        i,
        "Yıldız verildi" if given else "Yıldız geri alındı",
        f"⭐ {total} · Kanalın sıralaması için /topluluk işlem:pano",
    )


# Etkinlik kartına yanıt verenleri yetkiliye listeler. Mesaj sınırı için ilk seksen kişiyi yazar.
# Çağıran: ContextMenus.
# Kullandığı: cogs.board.answers, core.ui.reply.
async def show_answers(i: discord.Interaction, message: discord.Message):
    """Etkinliğe katılacakları listele."""
    rows = answers(i, message)
    lines = [f"<@{uid}> · {'Katılacak' if value == 1 else 'Belki'}" for uid, value in rows[:80]]
    if len(rows) > 80:
        lines.append(f"ve {len(rows) - 80} kişi daha")
    await reply(i, f"Etkinlik yanıtları • {len(rows)} kişi", "\n".join(lines) or "Henüz yanıt yok.")


# Kişinin mesajlarının nereden temizleneceğini sorar. Kimlikle çalıştığı için sunucudan
# ayrılanlarda da kullanılır. Bu kanalda süren iş varsa onun durumunu açar.
# Çağıran: ContextMenus.
# Kullandığı: cogs.cleanup.verify, cogs.cleanup.PlaceMenu, cogs.admin.Admin.start_cleanup,
# core.screens.personal.
async def clean_member(i: discord.Interaction, user: discord.User):
    """Üyenin mesajları için bu kanalı veya tüm kanalları seçtir."""
    verify(i)
    i.extras["shortcut"] = "temizle"
    admin = i.client.get_cog("Admin")
    match = MessageMatch(user)
    if i.channel_id in admin.cleanups:
        return await admin.start_cleanup(i, "all", match=match)
    card = discord.Embed(
        title="🗑️  Üyenin mesajlarını temizle",
        description=f"<@{user.id}> · Mesajlar nereden silinsin?",
        color=ACCENT,
    )
    card.add_field(name="Bu kanal", value=f"{i.channel.mention} · Kapsamı sonra seçersin")
    everywhere = user.id != i.client.user.id
    card.add_field(
        name="Tüm kanallar",
        value="Son 14 gün" if everywhere else "Botun panelleri ve logları için kapalı",
    )
    card.set_footer(text="Silmeden önce mesajlar sayılır ve iki onay istenir.")
    view = PlaceMenu(admin, i.user.id, match, everywhere=everywhere)
    await personal(i, embed=card, view=view, seconds=INFO)


# Seçilen mesajı ve ondan sonra yazılanları sayıp onaya sunar.
# Çağıran: ContextMenus.
# Kullandığı: cogs.cleanup.verify, cogs.admin.Admin.start_cleanup.
async def clean_after(i: discord.Interaction, message: discord.Message):
    """Seçilen mesajdan başlayan temizlik önizlemesini aç."""
    verify(i)
    i.extras["shortcut"] = "temizle"
    await i.client.get_cog("Admin").start_cleanup(i, "all", after=message)


# Üye ve mesaj sağ tık menülerini komut ağacına bağlar.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class ContextMenus(commands.Cog):
    # Menü adlarını işlevlerle eşler. Sayılar uyuşmazsa bot açılırken hata verir, yanlış işlev
    # bağlanmaz.
    # Kullandığı: show_profile, show_record, warn, mute, report ve 2 yer daha.
    def __init__(self, bot):
        self.bot = bot
        self.menus = [
            ac.ContextMenu(name=name, callback=callback)
            for name, callback in zip(
                MENUS,
                (
                    show_profile,
                    show_record,
                    warn,
                    mute,
                    clean_member,
                    report,
                    give_star,
                    show_answers,
                    clean_after,
                ),
                strict=True,
            )
        ]

    # Bileşen yüklenince menüleri komut ağacına ekler. discord.py bu menüleri kendiliğinden
    # kaydetmez.
    # Çağıran: modül yüklenince discord.py.
    async def cog_load(self):
        """Menüleri komut ağacına ekle."""
        for menu in self.menus:
            self.bot.tree.add_command(menu)

    # Bileşen kaldırılınca menüleri ağaçtan siler. Yeniden yüklemede aynı ad çakışmaz.
    # Çağıran: modül kaldırılınca discord.py.
    async def cog_unload(self):
        """Modül kaldırıldığında menüleri de kaldır."""
        for menu in self.menus:
            self.bot.tree.remove_command(menu.name, type=menu.type)
