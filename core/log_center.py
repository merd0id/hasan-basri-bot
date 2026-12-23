"""Log merkezi, kanal izinlerine bağlı arama ve Türkiye saatli günlük özet."""

import asyncio
import logging
import time
from collections import Counter
from datetime import datetime, timedelta

import discord

from core.audit import ROUTES, destination
from core.log_cache import permitted
from core.permissions import access, policy_allows
from core.screens import ERROR, MENU, personal
from core.theme import ACCENT
from database import logbook as book
from database.store import Denied


# audit_index'ten türleri, log_detail'den başlıkları sayar ve birleştirilen silmeleri ekler.
# Baştaki + işareti sıfır olan sayaçları atar.
# Çağıran: report.
def tally(db, gid, a, b):
    """Aralıktaki kartları türe ve başlığa göre say. Tek kartta birleşen silmeler ayrı sayılır."""
    args = (gid, a, b)
    counts = Counter(
        dict(
            db.execute(
                "SELECT kind,count(*) FROM audit_index WHERE guild=? AND created>=? AND created<? GROUP BY kind",
                args,
            )
        )
    )
    titles = Counter(
        dict(
            db.execute(
                "SELECT title,count(*) FROM log_detail WHERE guild=? AND created>=? AND created<? GROUP BY title",
                args,
            )
        )
    )
    # Kartın ilk mesajı log_detail içinde sayılır, burada yalnızca sonradan eklenenler var.
    merged = db.execute(
        "SELECT count(*) FROM log_merged WHERE guild=? AND created>=? AND created<?", args
    ).fetchone()[0]
    counts["message"] += merged
    titles["Mesaj silindi"] += merged
    return +counts, +titles


# Kayıtları günün başlangıcına göre 3600 saniyelik dilimlere böler. Sonuç grafikte kullanılacak 24
# sayılık listedir.
# Çağıran: digest.
def hourly(db, gid, start):
    """Günün saatlik kayıt sayıları. Türkiye'de saat farkı sabit olduğu için gün 24 saattir."""
    a = int(start.timestamp())
    result = [0] * 24
    for table in ("audit_index", "log_merged"):
        for hour, n in db.execute(
            f"SELECT (created-?)/3600,count(*) FROM {table} WHERE guild=? AND created>=? AND created<? GROUP BY 1",
            (a, gid, a, a + 86400),
        ):
            result[hour] += n
    return result


# Rapor kartını kurar, veri varsa grafiği ayrı bir iş parçacığında çizer. Çizim botu bekletmez,
# başarısız olursa kart grafiksiz gönderilir.
# Çağıran: core.audit.SettingsView.stats, tick, services.previews.reports.
# Kullandığı: report, hourly, services.cards.hourly_chart.
async def digest(bot, guild, start, *, attach=True):
    """Özet kartını ve saatlik grafiğini channel.send ile gönderilebilecek biçimde hazırla."""
    embed = report(bot, guild, start)
    values = hourly(bot.store.db, guild.id, start)
    if not attach or not any(values):
        return {"embed": embed}
    from services.cards import hourly_chart

    before = hourly(bot.store.db, guild.id, start - timedelta(days=1))
    try:
        image = await asyncio.to_thread(hourly_chart, start, values, before)
    except (OSError, ValueError):
        logging.getLogger(__name__).warning("Günlük log grafiği çizilemedi.", exc_info=True)
        return {"embed": embed}
    embed.set_image(url="attachment://log-ozeti.png")
    return {"embed": embed, "file": discord.File(image, filename="log-ozeti.png")}


# Seçilen günü bir önceki günle karşılaştırıp özet kartını hazırlar. Gün sürüyorsa dünün yalnızca
# aynı saate kadarki bölümü alınır, yoksa her sabah düşüş görünürdü.
# Çağıran: digest.
# Kullandığı: tally, core.log_cache.permitted.
def report(bot, guild, start):
    db = bot.store.db
    a = int(start.timestamp())
    b = a + 86400
    args = (guild.id, a, b)
    counts, titles = tally(db, guild.id, a, b)
    # Gün bitmediyse dünün yalnızca aynı saate kadarki bölümüyle karşılaştır.
    until = min(b, max(a, int(time.time()) + 1)) - 86400
    old_counts, old_titles = tally(db, guild.id, a - 86400, until)
    compare = bool(old_counts)

    # Sayıyı ve önceki güne göre farkını yazar. Dünden kayıt yoksa karşılaştırma anlamsız olduğu
    # için ok eklenmez.
    # Çağıran: report.
    def shown(now, old):
        change = f" {'▲' if now > old else '▼'}{abs(now - old)}" if compare and now != old else ""
        return f"**{now}**{change}"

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
        description=f"{shown(sum(counts.values()), sum(old_counts.values()))} kayıt · {len(counts)} etkin kategori"
        + ("\n-# ▲ ▼ önceki günün aynı saatlerine göre değişim" if compare else ""),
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
            value="\n".join(
                f"{label} · {shown(titles[key], old_titles[key])}" for label, key in pairs
            ),
        )
    embed.add_field(
        name="🛡️ Denetim",
        value="\n".join(
            f"{label} · {shown(now[key], old[key])}"
            for label, now, old, key in (
                ("Moderasyon", counts, old_counts, "moderation"),
                ("Güvenlik uyarısı", titles, old_titles, "Güvenlik uyarısı"),
                ("Ses", counts, old_counts, "voice"),
            )
        ),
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


# operations.report verilerinden mesaj, giriş ve çıkış toplamlarını yazar. Bugün henüz bitmediği
# için listenin son günü atılır.
# Çağıran: tick, services.previews.reports.
# Kullandığı: services.operations.report.
def digest_text(store, guild, period):
    """Kurucuya özel mesajla giden günlük veya haftalık rapor."""
    from services.operations import report as stats

    days = 7 if period == "Haftalık" else 1
    daily = stats(store, guild, days + 1)["daily"][:-1]
    return (
        f"📊 **{guild.name} · {period} rapor** · Son {days} tam gün\n"
        f"💬 {sum(r[2] for r in daily)} mesaj · ↗ {sum(r[3] for r in daily)} giriş · ↘ {sum(r[4] for r in daily)} çıkış\n"
        "Tercihlerini /panel özet ile değiştir."
    )


# Eski kayıtları temizler, zamanı gelen kurucu raporunu ve log özetini gönderir. Gönderilen gün
# ayara yazılır, böylece yeniden başlatmada aynı rapor iki kez gitmez.
# Çağıran: cogs.events.Events.timer.
# Kullandığı: database.logbook.cleanup, digest_text, core.audit.destination, digest,
# database.logbook.day_start.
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
        period = store.get(gid, "owner_digest")
        if (
            now.hour >= 9
            and (period == "Günlük" or period == "Haftalık" and now.weekday() == 0)
            and store.get(gid, "digest_sent") != day
            and guild.owner
        ):
            try:
                await guild.owner.send(
                    digest_text(store, guild, period),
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
                    **await digest(
                        bot,
                        guild,
                        book.day_start(now) - timedelta(days=1),
                        attach=channel.permissions_for(getattr(guild, "me", None)).attach_files,
                    ),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except (discord.HTTPException, OSError):
                continue
            store.put(gid, "log_sent", day)


# GG.AA.YYYY metnini Türkiye saatiyle saniyeye çevirir. Boş değer 0 olur ve alt sınır uygulanmaz.
# Çağıran: cogs.admin.Admin.search_logs.
# Kullandığı: database.store.Denied.
def date_filter(value):
    if value:
        try:
            return int(datetime.strptime(value, "%d.%m.%Y").replace(tzinfo=book.TR).timestamp())
        except (ValueError, OverflowError, OSError):
            raise Denied("Tarihi 20.12.2026 biçiminde gir.") from None
    return 0


# /logara sonuçlarının sayfalanan ekranı. Filtreler nesnede kalır, sonuçlar her sayfada yeniden
# sorgulanır.
# Kullanan: cogs.admin.Admin.search_logs, Results.move.
# Temel sınıf: discord.ui.View.
class Results(discord.ui.View):
    # Filtreleri ve sayfa numarasını saklar.
    def __init__(self, filters, page=0):
        super().__init__(timeout=MENU)
        self.filters = filters
        self.page = page

    # Yalnızca üyenin Discord'da görebildiği log kanallarında arar. Altı satır ister, beşini
    # gösterir. Altıncı satır sonraki sayfa olup olmadığını söyler.
    # Kullandığı: core.permissions.access, core.permissions.policy_allows, database.store.Denied,
    # core.audit.destination, core.log_cache.permitted ve 3 yer daha.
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

    # Yeni sayfa görünümünü kurar. Yetki bu arada alındıysa Denied metnini gösterir ve sayfayı
    # değiştirmez.
    # Çağıran: Results.prev, Results.next.
    # Kullandığı: database.store.Denied, core.screens.personal.
    async def move(self, i, step):
        view = Results(self.filters, max(0, self.page + step))
        try:
            card = view.card(i)
        except Denied as exc:
            return await personal(i, str(exc), seconds=ERROR)
        await personal(i, embed=card, view=view, mode="edit", seconds=MENU)
        self.stop()

    # Bir sayfa geri gider.
    # Çağıran: düğmeye basılması, Results.card.
    # Kullandığı: Results.move.
    @discord.ui.button(label="Önceki", emoji="◀️")
    async def prev(self, i, button):
        await self.move(i, -1)

    # Bir sayfa ileri gider.
    # Çağıran: düğmeye basılması, Results.card.
    # Kullandığı: Results.move.
    @discord.ui.button(label="Sonraki", emoji="▶️")
    async def next(self, i, button):
        await self.move(i, 1)
