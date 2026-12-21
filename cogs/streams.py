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
LIMIT = 20


class Streams(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.store.db
        feeds.install(self.db)

    @commands.Cog.listener()
    async def on_ready(self):
        """Bağlantı hazırken takibi başlat."""
        if not self.poll.is_running():
            self.poll.start()

    def cog_unload(self):
        self.poll.cancel()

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
        target = feeds.parse_target(platform, hesap)
        if not kanal:
            raise Denied("Duyuru kanalını seç.")
        perms = kanal.permissions_for(i.guild.me)
        if not (perms.view_channel and perms.send_messages and perms.embed_links):
            raise Denied("Botun bu kanalda mesaj ve bağlantı gönderme izni yok.")
        if rol and (rol.is_default() or not (rol.mentionable or perms.mention_everyone)):
            raise Denied("Bot bu rolü etiketleyemez. Rolü etiketlenebilir yap.")
        await i.response.defer(ephemeral=True)
        try:
            name, seen = await feeds.resolve(platform, target)
        except feeds.FAILURES:
            raise Denied(f"{platform.title()} yanıt vermedi. Biraz sonra tekrar dene.") from None
        with self.db:
            args = (gid, platform, target)
            known = self.db.execute(
                "SELECT 1 FROM feeds WHERE guild=? AND platform=? AND target=?", args
            ).fetchone()
            count = self.db.execute("SELECT count(*) FROM feeds WHERE guild=?", (gid,)).fetchone()
            if not known and count[0] >= LIMIT:
                raise Denied(f"En fazla {LIMIT} hesap takip edilebilir.")
            self.db.execute(
                """INSERT INTO feeds(guild,platform,target,name,channel,role,seen) VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(guild,platform,target) DO UPDATE SET name=excluded.name,
                channel=excluded.channel,role=excluded.role""",
                (*args, name, kanal.id, rol.id if rol else 0, seen),
            )
        await reply(
            i, "Yayın bildirimleri", f"**{name}** takip ediliyor. Duyurular {kanal.mention}"
        )
        await audit_event(
            self.bot, i.guild, f"Yayın takibi • {platform} • {name}", "server", actor_id=i.user.id
        )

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

    def mark(self, fid, seen):
        """Göndermeden önce işaretle. Belirsiz ağ hatası aynı duyuruyu yinelemesin."""
        with self.db:
            self.db.execute("UPDATE feeds SET seen=? WHERE id=?", (seen, fid))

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

    async def announce(self, row, heading, title, url, detail, color, image=None):
        guild = self.bot.get_guild(row[1])
        channel = guild and guild.get_channel(row[5])
        if not channel:
            return
        card = discord.Embed(
            title=discord.utils.escape_markdown(title)[:256],
            url=url,
            description=detail,
            color=color,
        ).set_author(name=heading[:256])
        if image:
            card.set_image(url=image)
        role = guild.get_role(row[6]) if row[6] else None
        await channel.send(
            role.mention if role else None,
            embed=card,
            allowed_mentions=discord.AllowedMentions(roles=[role] if role else False),
        )
