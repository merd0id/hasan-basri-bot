"""Twitch yayını ve YouTube videosu duyuruları."""

import logging
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands, tasks

from core.audit import audit_event
from core.loops import resilient
from core.permissions import access
from core.ui import reply
from database.store import Denied
from services import feeds

log = logging.getLogger(__name__)


# Yeni yayın veya video duyurusunun kartını üretir. Panel önizlemesi aynı işlevi kullanır.
# Çağıran: Streams.announce, services.previews.feed.
def feed_card(heading, title, url, detail, color, image=None):
    """Yeni yayın veya video duyurusunun kartı."""
    card = discord.Embed(
        title=discord.utils.escape_markdown(title)[:256], url=url, description=detail, color=color
    ).set_author(name=heading[:256])
    return card.set_image(url=image) if image else card


# Twitch ve YouTube takiplerini yönetir ve yeni içeriği kanala duyurur.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Streams(commands.Cog):
    # Takip tablosunu veritabanına kurar.
    # Kullandığı: services.feeds.install.
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.store.db
        feeds.install(self.db)

    # Yayın denetleme döngüsünü bir kez başlatır.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: Streams.poll.
    @commands.Cog.listener()
    async def on_ready(self):
        """Bağlantı hazırken takibi başlat."""
        if not self.poll.is_running():
            self.poll.start()

    # Bileşen kaldırılırken yayın döngüsünü durdurur.
    # Çağıran: modül kaldırılınca discord.py.
    # Kullandığı: Streams.poll.
    def cog_unload(self):
        self.poll.cancel()

    # Yayın takibi ekler, siler veya listeler. Hesabın doğruluğunu services.feeds denetler.
    # Çağıran: Discord'da /yayınbildir komutu.
    # Kullandığı: core.permissions.access, core.ui.reply, database.store.Denied,
    # services.feeds.follow, core.audit.audit_event.
    @ac.command(
        name="yayınbildir", description="Twitch yayınlarını ve YouTube videolarını kanala duyurur."
    )
    @ac.describe(
        işlem="Takip ekle, kaldır veya listele",
        platform="Yayının bulunduğu platform",
        hesap="Twitch adı veya YouTube kanal kimliği (UC…)",
        kanal="Duyuruların gönderileceği kanal",
        rol="Duyuruda etiketlenecek rol",
    )
    async def follow(
        self,
        i,
        işlem: Literal["ekle", "kaldır", "liste"],
        platform: Literal["twitch", "youtube"] | None = None,
        hesap: ac.Range[str, 3, 120] | None = None,
        kanal: discord.TextChannel | None = None,
        rol: discord.Role | None = None,
    ):
        """Twitch yayınlarını ve YouTube videolarını kanala duyurur."""
        access(i, True)
        gid = i.guild_id
        if işlem == "liste":
            rows = self.db.execute(
                "SELECT platform,name,target,channel FROM feeds WHERE guild=? ORDER BY id", (gid,)
            ).fetchall()
            lines = [
                f"**{discord.utils.escape_markdown(n)}** · {p} · `{t}` → <#{c}>"
                for p, n, t, c in rows
            ]
            return await reply(i, "Yayın bildirimleri", "\n".join(lines) or "Takip edilen yok.")
        if not platform or not hesap:
            raise Denied("Platform ve hesap alanlarını doldur.")
        if işlem == "kaldır":
            target = hesap.strip().rstrip("/").rsplit("/", 1)[-1]
            with self.db:
                removed = self.db.execute(
                    "DELETE FROM feeds WHERE guild=? AND platform=? AND target=? COLLATE NOCASE",
                    (gid, platform, target),
                ).rowcount
            if not removed:
                raise Denied("Bu hesap takip edilmiyor. Listeden kontrol et.")
            return await reply(i, "Yayın bildirimleri", "Takip kaldırıldı.")
        if not kanal:
            raise Denied("Duyuru kanalını seç.")
        await i.response.defer(ephemeral=True)
        name = await feeds.follow(self.db, i.guild, platform, hesap, kanal, rol)
        await reply(
            i, "Yayın bildirimleri", f"**{name}** takip ediliyor. Duyurular {kanal.mention}"
        )
        await audit_event(
            self.bot, i.guild, f"Yayın takibi • {platform} • {name}", "server", actor_id=i.user.id
        )

    # Beş dakikada bir bütün takipleri okur. Twitch hesaplarını toplu sorar ve tek hesabın hatası
    # diğerlerini durdurmaz.
    # Çağıran: zamanlayıcı (minutes=5), Streams.on_ready, Streams.cog_unload.
    # Kullandığı: services.feeds.session, services.feeds.credentials, services.feeds.twitch,
    # Streams.stream, Streams.videos ve 1 yer daha.
    @tasks.loop(minutes=5)
    @resilient
    async def poll(self):
        """Yeni yayınları oku. Bir hesaptaki hata diğerlerini durdurmaz."""
        if not self.bot.is_ready():
            return
        rows = [
            r
            for r in self.db.execute(
                "SELECT id,guild,platform,target,name,channel,role,seen FROM feeds"
            ).fetchall()
            if r[1] in self.bot.allowed
        ]
        if not rows:
            return
        async with feeds.session() as http:
            names = sorted({r[3] for r in rows if r[2] == "twitch"})
            live = None
            if names and all(feeds.credentials()):
                try:
                    live = {}
                    for n in range(0, len(names), 100):
                        live |= await feeds.twitch(http, names[n : n + 100])
                except feeds.FAILURES as exc:
                    live = None
                    log.warning("Twitch okunamadı: %s", type(exc).__name__)
            for row in rows:
                try:
                    if row[2] == "twitch":
                        await self.stream(row, live)
                    else:
                        await self.videos(row, await feeds.youtube(http, row[3]))
                except (*feeds.FAILURES, discord.HTTPException) as exc:
                    log.warning("Yayın takibi başarısız: kayıt=%s %s", row[0], type(exc).__name__)

    # Son duyurulan içeriği gönderimden önce kaydeder. Bağlantı yarıda kalırsa aynı duyuru tekrar
    # gitmez.
    # Çağıran: Streams.stream, Streams.videos.
    def mark(self, fid, seen):
        """Göndermeden önce işaretle. Belirsiz ağ hatası aynı duyuruyu yinelemesin."""
        with self.db:
            self.db.execute("UPDATE feeds SET seen=? WHERE id=?", (seen, fid))

    # Yeni Twitch yayınını kimliğiyle ayırt edip bir kez duyurur.
    # Çağıran: Streams.poll.
    # Kullandığı: Streams.mark, Streams.announce.
    async def stream(self, row, live):
        """Aynı Twitch yayınını yalnızca bir kez duyur."""
        current = (live or {}).get(row[3])
        if not current or current["id"] == row[7]:
            return
        self.mark(row[0], current["id"])
        await self.announce(
            row,
            f"🔴 {row[4]} canlı yayında",
            current.get("title") or "Canlı yayın",
            f"https://www.twitch.tv/{row[3]}",
            current.get("game_name"),
            0x9146FF,
        )

    # Son görülenden yeni en çok üç videoyu eskiden yeniye duyurur.
    # Çağıran: Streams.poll.
    # Kullandığı: Streams.mark, Streams.announce.
    async def videos(self, row, found):
        """Son görülen zamandan yeni en fazla üç videoyu eskiden yeniye duyur."""
        fresh = [v for v in (found[1] if found else []) if v[0] > int(row[7])][:3]
        if not fresh:
            return
        self.mark(row[0], str(fresh[0][0]))
        for _, vid, title in reversed(fresh):
            await self.announce(
                row,
                f"▶️ {row[4]} yeni video yayınladı",
                title,
                f"https://www.youtube.com/watch?v={vid}",
                None,
                0xFF0033,
                f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
            )

    # Duyuru kartını seçilen kanala yollar ve yalnızca ayarlanan rolü etiketler.
    # Çağıran: Streams.stream, Streams.videos.
    # Kullandığı: feed_card.
    async def announce(self, row, heading, title, url, detail, color, image=None):
        guild = self.bot.get_guild(row[1])
        channel = guild and guild.get_channel(row[5])
        if not channel:
            return
        card = feed_card(heading, title, url, detail, color, image)
        role = guild.get_role(row[6]) if row[6] else None
        await channel.send(
            role.mention if role else None,
            embed=card,
            allowed_mentions=discord.AllowedMentions(roles=[role] if role else False),
        )
