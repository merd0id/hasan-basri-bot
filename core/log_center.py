"""Log merkezi, kanal izinlerine bağlı arama ve Türkiye saatli günlük özet."""

from datetime import datetime, timedelta

import discord

from core.audit import ROUTES, destination
from core.log_cache import permitted
from core.permissions import access, policy_allows
from core.screens import ERROR, MENU, personal
from core.theme import ACCENT
from database import logbook as book
from database.store import Denied


def report(bot, guild, start):
    db = bot.store.db
    a = int(start.timestamp())
    b = a + 86400
    args = (guild.id, a, b)
    counts = dict(
        db.execute(
            """SELECT kind,count(*) FROM audit_index WHERE guild=? AND created>=? AND created<? GROUP BY kind""",
            args,
        )
    )
    titles = dict(
        db.execute(
            """SELECT title,count(*) FROM log_detail WHERE guild=? AND created>=? AND created<? GROUP BY title""",
            args,
        )
    )
    top = db.execute(
        """SELECT source,count(*) n FROM log_detail WHERE guild=? AND created>=? AND created<? AND source IS NOT NULL GROUP BY source ORDER BY n DESC LIMIT 3""",
        args,
    ).fetchall()
    volume = db.execute(
        "SELECT source,n FROM log_volume WHERE guild=? AND day=? ORDER BY n DESC LIMIT 3",
        (guild.id, str(start.date())),
    ).fetchall()
    embed = discord.Embed(
        title=f"📊 Günlük log özeti · {start:%d.%m.%Y}",
        description=f"**{sum(counts.values())}** kayıt · {len(counts)} etkin kategori",
        color=ACCENT,
        timestamp=discord.utils.utcnow(),
    )
    for heading, pairs in [
        (
            "💬 Mesajlar",
            [
                ("Silindi", "Mesaj silindi"),
                ("Düzenlendi", "Mesaj düzenlendi ↗"),
                ("Toplu silme", "Toplu silme"),
            ],
        ),
        ("👥 Üyeler", [("Giriş", "Sunucuya katıldı"), ("Çıkış", "Sunucudan ayrıldı")]),
        ("🎫 Destek", [("Açıldı", "Destek talebi açıldı"), ("Kapandı", "Talep kapandı")]),
    ]:
        embed.add_field(
            name=heading,
            value="\n".join(f"{label} · **{titles.get(key, 0)}**" for label, key in pairs),
        )
    embed.add_field(
        name="🛡️ Denetim",
        value=f"Moderasyon · **{counts.get('moderation', 0)}**\nGüvenlik uyarısı · **{titles.get('Güvenlik uyarısı', 0)}**\nSes · **{counts.get('voice', 0)}**",
    )
    embed.add_field(
        name="📍 En çok log üreten kanallar",
        value="\n".join(f"<#{cid}> · **{n}**" for cid, n in top) or "Kanal kaydı yok",
    )
    if volume:
        embed.add_field(
            name="📈 En aktif kanallar · mesaj",
            value="\n".join(
                f"<#{cid}> · **{n}**"
                for cid, n in volume
                if permitted(bot, guild, cid, volume=True)
            )
            or "—",
        )
    embed.set_footer(text="Türkiye saati · Başarıyla gönderilen kartlar sayılır")
    return embed


def digest_text(store, guild, digest):
    """Kurucuya özel mesajla giden günlük veya haftalık rapor."""
    from services.operations import report as stats

    days = 7 if digest == "Haftalık" else 1
    daily = stats(store, guild, days + 1)["daily"][:-1]
    return (
        f"📊 **{guild.name} · {digest} rapor** · Son {days} tam gün\n"
        f"💬 {sum(r[2] for r in daily)} mesaj · ↗ {sum(r[3] for r in daily)} giriş · ↘ {sum(r[4] for r in daily)} çıkış\n"
        "Tercihlerini /panel özet ile değiştir."
    )


async def tick(bot, now=None):
    now = now or datetime.now(book.TR)
    store = bot.store
    book.cleanup(store.db)
    for guild in bot.guilds:
        gid = guild.id
        if gid not in bot.allowed or guild.unavailable:
            continue
        hour = int(store.get(gid, "log_hour", -1))
        day = str(now.date())
        digest = store.get(gid, "owner_digest")
        if (
            now.hour >= 9
            and (digest == "Günlük" or digest == "Haftalık" and now.weekday() == 0)
            and store.get(gid, "digest_sent") != day
            and guild.owner
        ):
            try:
                await guild.owner.send(
                    digest_text(store, guild, digest),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                pass
            store.put(gid, "digest_sent", day)
        if hour < 0 or now.hour < hour or store.get(gid, "log_sent") == day:
            continue
        channel, _ = destination(bot, guild, "bot")
        if channel:
            try:
                await channel.send(
                    embed=report(bot, guild, book.day_start(now) - timedelta(days=1)),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except (discord.HTTPException, OSError):
                continue
            store.put(gid, "log_sent", day)


def date_filter(value):
    if value:
        try:
            return int(datetime.strptime(value, "%d.%m.%Y").replace(tzinfo=book.TR).timestamp())
        except (ValueError, OverflowError, OSError):
            raise Denied("Tarihi 20.12.2026 biçiminde gir.") from None
    return 0


class Results(discord.ui.View):
    def __init__(self, filters, page=0):
        super().__init__(timeout=MENU)
        self.filters = filters
        self.page = page

    def card(self, i):
        guild, _, _ = access(i)
        if not policy_allows(i, "logara"):
            raise Denied("Burada log arama yetkin yok.")
        channels = {}
        for key in ROUTES:
            channel, _ = destination(i.client, guild, key)
            if channel:
                perms = channel.permissions_for(i.user)
                if perms.view_channel and perms.read_message_history:
                    channels[key] = channel.id
        filters = self.filters
        if filters["query"] and (
            "message" not in channels or not permitted(i.client, guild, filters["source"])
        ):
            raise Denied("Metin aramak için izinli bir kaynak kanal seç ve kalıcı önbelleği aç.")
        rows = book.search(i.client.store.db, guild.id, channels, offset=self.page * 5, **filters)
        self.prev.disabled = self.page == 0
        self.next.disabled = len(rows) <= 5
        card = discord.Embed(
            title="🔍 Log arama",
            description=f"Son 7 gün · Sayfa {self.page + 1}"
            if rows
            else "Bu filtrelerle erişilebilir kayıt bulunamadı.",
            color=ACCENT,
        )
        for stamp, kind, cid, mid, title, uid, source, original, actor in rows[:5]:
            icon, label, *_ = ROUTES[kind]
            parts = [
                f"<t:{stamp}:f>",
                f"[Kartı aç](https://discord.com/channels/{guild.id}/{cid}/{mid})",
            ]
            if uid:
                parts.append(f"Üye <@{uid}>")
            if actor:
                parts.append(f"İşlemi yapan <@{actor}>")
            if source:
                parts.append(f"<#{source}>")
            card.add_field(name=f"{icon} {title or label}", value=" · ".join(parts), inline=False)
        return card

    async def move(self, i, step):
        view = Results(self.filters, max(0, self.page + step))
        try:
            card = view.card(i)
        except Denied as exc:
            return await personal(i, str(exc), seconds=ERROR)
        await personal(i, embed=card, view=view, mode="edit", seconds=MENU)
        self.stop()

    @discord.ui.button(label="Önceki", emoji="◀️")
    async def prev(self, i, button):
        await self.move(i, -1)

    @discord.ui.button(label="Sonraki", emoji="▶️")
    async def next(self, i, button):
        await self.move(i, 1)
