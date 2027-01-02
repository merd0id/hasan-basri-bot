"""Üyelerin bildirdiği mesajların kaydı, log kartındaki düğmeleri ve sonuçlandırılması.

Discord kartı ve web paneli aynı işlevleri çağırır. Mesajın metni burada saklanmaz.
"""

import logging
import time
from contextlib import contextmanager

import discord

from core.audit import audit_event
from core.errors import error
from core.permissions import access, check_target, staff_level
from core.theme import GRAY, GREEN
from core.ui import reply
from database import staff
from database.report_store import COLUMNS, OUTCOMES, Report
from database.store import Denied
from services.delete_actor import mark_own
from services.moderation import perform

log = logging.getLogger(__name__)
BUTTONS = {
    "warn": ("Uyar", "⚠️"),
    "mute": ("Sustur", "🔇"),
    "delete": ("Mesajı sil", "🗑️"),
    "close": ("Bildirimi kapat", "☑️"),
    "claim": ("Üstlen", "🙋"),
}
OWNER = "Üstlenen"
# Aynı mesajın bildirimlerini iki yetkili aynı anda işlerse üye iki ceza almasın.
BUSY = set()


# Bildirimi veritabanından yeniden okur ve yetkiliyi sınar. Kendi mesajı hakkındaki bildirimi
# kapatmayı ve ikinci kez sonuçlandırmayı engeller.
# Çağıran: punish, remove, finish, ReportAction.callback.
# Kullandığı: core.permissions.access, database.store.Denied, services.workload.guard.
def find(i, number, closed=False):
    """Yetkiyi, bildirimin güncel durumunu ve sahibini denetle."""
    from services.workload import guard

    guild, owner, _ = access(i)
    row = i.client.store.db.execute(
        f"SELECT {COLUMNS} FROM reports WHERE guild=? AND id=?", (guild.id, number)
    ).fetchone()
    if not row:
        raise Denied("Bildirim kaydı bulunamadı. Kayıtlar 90 gün saklanır.")
    row = Report(*row)
    if row.author == i.user.id and not owner:
        raise Denied("Kendi mesajınla ilgili bildirimi sonuçlandıramazsın.")
    if row.state != "open" and not closed:
        raise Denied(f"Bu bildirimi <@{row.handler}> sonuçlandırdı.")
    guard(i.client.store, guild, "report", row.message, i.user)
    return row


# Mesajı işlem süresince meşgul listesine koyar. with bloğu hatayla bitse bile kilidi kaldırır.
# Çağıran: punish, remove, finish.
# Kullandığı: database.store.Denied.
@contextmanager
def hold(row):
    key = (row.guild, row.message)
    if key in BUSY:
        raise Denied("Bu bildirimle şu anda başka bir yetkili ilgileniyor.")
    BUSY.add(key)
    try:
        yield
    finally:
        BUSY.discard(key)


# Bildirimin durumuna uyan düğmeleri üretir. İlk kart gönderimi ve sonradan güncelleme aynı kuralı
# kullanır.
# Çağıran: cogs.context_menus.ReportForm.on_submit, mark_cards.
# Kullandığı: ReportAction.
def controls(number, *, is_open=True, deleted=False):
    """Duruma göre kalan düğmeler. Kapanan bildirimin mesajı yine de silinebilir."""
    kinds = [
        *(["warn", "mute"] if is_open else []),
        *([] if deleted else ["delete"]),
        *(["close", "claim"] if is_open else []),
    ]
    return [ReportAction(kind, number) for kind in kinds]


# Aynı mesaja ait bütün log kartlarına sonuç alanı ekler. Bir kart silinmişse diğerlerini
# güncellemeyi sürdürür. Üstlenen alanı tek kalır ve bildirim kapanınca kalkar.
# Çağıran: settle, remove, mark_owner.
# Kullandığı: controls, core.log_buttons.add_actions.
async def mark_cards(bot, g, rows, name, value, color=None):
    """Aynı mesajın bütün bildirim kartlarına sonucu yaz ve düğmelerini yenile."""
    from core.log_buttons import add_actions

    for row in rows:
        room = g.get_channel(row.room) if row.room else None
        if not room:
            continue
        try:
            card = await room.fetch_message(row.card)
            if not card.embeds:
                continue
            embed = card.embeds[0].copy()
            if name == OWNER or row.state != "open":
                for index in reversed(range(len(embed.fields))):
                    if embed.fields[index].name == OWNER:
                        embed.remove_field(index)
            if value:
                embed.add_field(name=name, value=value, inline=False)
            if color is not None:
                embed.color = color
            view = discord.ui.View(timeout=600)
            url = f"https://discord.com/channels/{g.id}/{row.channel}/{row.message}"
            for item in controls(row.id, is_open=row.state == "open", deleted=row.deleted):
                view.add_item(item)
            add_actions(
                view,
                row.author,
                None,
                row.message,
                row.channel,
                None if row.deleted else url,
                False,
            )
            await card.edit(embed=embed, view=view)
        except discord.HTTPException:
            log.warning("Bildirim kartı güncellenemedi • %s", row.id)


# Bildirimin sahibi değişince log kartındaki adı yeniler. Sahip yoksa alanı kaldırır.
# Çağıran: services.workload.mark.
# Kullandığı: mark_cards, database.staff.holder.
async def mark_owner(bot, g, message):
    """Açık bildirim kartlarına üstlenen kişiyi yaz."""
    db = bot.store.db
    rows = [
        Report(*r)
        for r in db.execute(
            f"SELECT {COLUMNS} FROM reports WHERE guild=? AND message=? AND state='open'",
            (g.id, message),
        )
    ]
    owner = staff.holder(db, g.id, "report", message)
    await mark_cards(bot, g, rows, OWNER, f"<@{owner}>" if owner else "")


# Üstlen düğmesi kişide olmayan işi alır, kendi işini geri bırakır.
# Çağıran: ReportAction.callback.
# Kullandığı: find, services.workload.claim, services.workload.release.
async def toggle(i, number):
    """Bildirimi üstlen veya bırak."""
    from services import workload

    row = find(i, number)
    level = staff_level(i.client.store, i.guild, i.user)
    mine = staff.holder(i.client.store.db, i.guild.id, "report", row.message) == i.user.id
    run = workload.release if mine else workload.claim
    return await run(i.client, i.guild, i.user.id, level, "report", row.message)


# Aynı mesajın açık bildirimlerini birlikte kapatır ve bildirenlere sonucu iletir. Üyeye verilen
# cezanın ayrıntısı bildirene söylenmez.
# Çağıran: punish, finish.
# Kullandığı: mark_cards.
async def settle(i, row, punished=False):
    """Mesajın açık bildirimlerini kapat, kartları güncelle ve bildirenlere haber ver."""
    db, g = i.client.store.db, i.guild
    with db:
        rows = [
            Report(*r)
            for r in db.execute(
                f"""UPDATE reports SET handler=?,closed=?,
                state=CASE WHEN ? OR deleted THEN 'acted' ELSE 'dismissed' END
                WHERE guild=? AND message=? AND state='open' RETURNING {COLUMNS}""",
                (i.user.id, int(time.time()), punished, g.id, row.message),
            ).fetchall()
        ]
    if not rows:
        return None
    staff.drop(db, g.id, "report", row.message)
    state = rows[0].state
    await mark_cards(
        i.client,
        g,
        rows,
        "Sonuç",
        f"{OUTCOMES[state]} · <@{i.user.id}> · <t:{rows[0].closed}:R>",
        GREEN if state == "acted" else GRAY,
    )
    # Uygulanan ceza bildirene yazılmaz.
    text = (
        "Bildirdiğin mesaj incelendi ve gereken işlem yapıldı."
        if state == "acted"
        else "Bildirdiğin mesaj incelendi. Kural ihlali bulunmadı."
    )
    card = discord.Embed(title="🛡️  Bildirimin sonuçlandı", description=text, color=GREEN)
    card.set_author(name=g.name)
    card.set_footer(text="Haber verdiğin için teşekkürler.")
    for uid in {r.reporter for r in rows}:
        member = g.get_member(uid)
        if not member:
            continue
        try:
            await member.send(embed=card)
        except discord.HTTPException:
            log.info("Bildirim sonucu iletilemedi • %s", row.id)
    return state


# Mesaj yazarına uyarı veya susturma uygular, başarılı olursa bildirimi kapatır. Ceza kuralları
# moderasyon işlevlerinde kalır.
# Çağıran: cogs.mod_forms.WarnForm.run, cogs.mod_forms.TimeoutForm.run,
# services.live_panel.report_act.
# Kullandığı: find, database.store.Denied, hold, services.moderation.perform, settle.
async def punish(i, number, action, reason, duration=None):
    """Mesajın yazarını uyar veya sustur, ardından bildirimi kapat."""
    row = find(i, number)
    member = i.guild.get_member(row.author)
    if not member:
        raise Denied("Mesajın yazarı sunucuda değil. Bildirimi kapatabilirsin.")
    with hold(row):
        if action == "warn":
            await perform(i, member, "warn", reason)
        else:
            cog = i.client.get_cog("Moderation")
            await cog.timeout.callback(cog, i, member, duration, reason)
        await settle(i, row, punished=True)


# Bildirilen mesajı siler ve bütün kartlarına not düşer. Mesaj zaten silinmişse işlemi başarısız
# saymadan durumu kaydeder.
# Çağıran: services.live_panel.report_act, ReportAction.callback.
# Kullandığı: find, core.permissions.access, database.store.Denied, core.permissions.check_target,
# hold ve 3 yer daha.
async def remove(i, number):
    """Bildirilen mesajı sil. Bildirim açık kalır, yetkili ayrıca ceza verebilir."""
    row = find(i, number, closed=True)
    g, owner, roles = access(i)
    if row.deleted:
        raise Denied("Mesaj zaten silindi.")
    author = g.get_member(row.author)
    # Moderatör, yetkililerin mesajını bildirim yoluyla da silemez.
    if author and not owner:
        check_target(g, i.user, author, owner, roles[0])
    channel = g.get_channel_or_thread(row.channel)
    if not channel:
        raise Denied("Mesajın kanalı silinmiş veya bot onu göremiyor.")
    with hold(row):
        mark_own(i.client, row.message)
        note = "Mesaj silindi"
        try:
            await channel.get_partial_message(row.message).delete()
        except discord.NotFound:
            note = "Mesaj daha önce silinmiş"
        db = i.client.store.db
        with db:
            rows = [
                Report(*r)
                for r in db.execute(
                    f"UPDATE reports SET deleted=1 WHERE guild=? AND message=? RETURNING {COLUMNS}",
                    (g.id, row.message),
                ).fetchall()
            ]
        await mark_cards(i.client, g, rows, "Mesaj", f"{note} · <@{i.user.id}>")
        await audit_event(
            i.client,
            g,
            f"<@{i.user.id}> bildirilen mesajı sildi." if note == "Mesaj silindi" else note + ".",
            "moderation",
            title="Bildirilen mesaj",
            actor_id=i.user.id,
            fields=[
                ("Mesajın yazarı", f"<@{row.author}> · `{row.author}`"),
                ("Kanal", f"<#{row.channel}>"),
                ("Bildirim", f"#{row.id}"),
            ],
        )
    return note


# Bildirimi ceza vermeden kapatıp sonuç metnini döndürür. Düğme ve web paneli bu işlevi paylaşır.
# Çağıran: services.live_panel.report_act, ReportAction.callback.
# Kullandığı: find, hold, settle.
async def finish(i, number):
    """Ceza vermeden kapat. Mesaj silindiyse sonuç işlem yapıldı sayılır."""
    row = find(i, number)
    with hold(row):
        return OUTCOMES[await settle(i, row)]


# Bildirim numarasını düğme kimliğinde taşır. Bot yeniden başlayınca eski log kartındaki düğmeler
# de çalışır.
# Kullanan: core.bot.Bot.setup_hook, controls.
# Temel sınıf: discord.ui.DynamicItem[discord.ui.Button].
class ReportAction(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"hb:report:(warn|mute|delete|close|claim):([0-9]{1,18})",
):
    """Log kartındaki kalıcı düğme. Her tıklamada yetki ve bildirim yeniden okunur."""

    # BUTTONS tablosundan düğmenin yazısını alır ve kalıcı kimliğini kurar.
    def __init__(self, kind, number):
        self.kind, self.number = kind, number
        label, emoji = BUTTONS[kind]
        super().__init__(
            discord.ui.Button(
                label=label, emoji=emoji, row=1, custom_id=f"hb:report:{kind}:{number}"
            )
        )

    # Discord'dan gelen kimlikteki işlem ve numarayı çözüp düğme nesnesini yeniden kurar.
    # Çağıran: kalıcı düğmeye basılınca discord.py.
    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match[1], int(match[2]))

    # Uyarı ve susturmada formu açar, silme ve kapatmada işlemi doğrudan yapar. Beklenen hataları
    # kişisel yanıt olarak gösterir.
    # Çağıran: tıklama veya seçim gelince discord.py.
    # Kullandığı: find, toggle, database.store.Denied, cogs.mod_forms.WarnForm, cogs.mod_forms.TimeoutForm,
    # cogs.mod_forms.open_form ve 4 yer daha.
    async def callback(self, i):
        from cogs.mod_forms import TimeoutForm, WarnForm, open_form

        try:
            if self.kind in ("warn", "mute"):
                row = find(i, self.number)
                member = i.guild.get_member(row.author)
                if not member:
                    raise Denied("Mesajın yazarı sunucuda değil. Bildirimi kapatabilirsin.")
                form = WarnForm if self.kind == "warn" else TimeoutForm
                return await open_form(i, form(member, report=row.id))
            find(i, self.number, closed=self.kind == "delete")
            await i.response.defer(ephemeral=True, thinking=True)
            if self.kind == "delete":
                note = await remove(i, self.number)
                return await reply(
                    i, note, "Üyeye ayrıca işlem yapabilir veya bildirimi kapatabilirsin."
                )
            if self.kind == "claim":
                return await reply(
                    i, await toggle(i, self.number), "Kararı verince iş kuyruktan düşer."
                )
            await reply(i, "Bildirim kapatıldı", await finish(i, self.number))
        except (Denied, discord.HTTPException) as exc:
            await error(i, exc)
