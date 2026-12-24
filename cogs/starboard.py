"""Yeterli ⭐ alan mesajları seçilen panoya bir kez taşı."""

import asyncio
import json
import logging

import discord
from discord.ext import commands

from core.audit import audit_event
from core.permissions import access
from core.theme import GOLD
from core.ui import reply
from database.store import Denied

log = logging.getLogger(__name__)
KEY = "starboard"


# Pano kartının üstündeki yıldız sayısı ve kaynak kanal yazısını hazırlar.
# Çağıran: Starboard.update, services.previews.star.
def star_text(stars, source):
    return f"⭐ **{stars}** · {source.mention}"


# Panoya taşınan mesajın metnini, yazarını ve bağlantısını karta dizer. Önizleme ekranı da bunu
# kullanır.
# Çağıran: Starboard.update, services.previews.star.
def star_card(author, content, created, url):
    """Panoya taşınan mesajın kartı."""
    return (
        discord.Embed(description=content[:3500] or None, timestamp=created, color=GOLD)
        .set_author(name=author.display_name[:256], icon_url=author.display_avatar.url)
        .add_field(name="Kaynak", value=f"[Mesaja git]({url})")
    )


# Pano kanalını ve yıldız eşiğini okur, kapalıysa sıfır döndürür.
# Çağıran: Starboard.on_raw_reaction_add, services.previews.star.
def settings(store, gid):
    """Pano kanalı ve eşik. Kapalıyken (0, 0)."""
    return json.loads(store.get(gid, KEY, "[0,0]"))


# Panonun, kaynak kanalı göremeyen bir role açık olduğunu bulur. Gizli kanaldaki mesajın panoya
# taşınmasını önler.
# Çağıran: Starboard.on_raw_reaction_add.
def exposes(guild, board, source):
    """Panoyu gören bir rol kaynağı göremiyorsa mesajı taşımak onu açığa çıkarır."""
    return any(
        board.permissions_for(role).view_channel and not source.permissions_for(role).view_channel
        for role in guild.roles
    )


# Botun kanal izinlerini denetleyip panoyu ve eşiği kaydeder, kanal verilmezse panoyu kapatır.
# Çağıran: cogs.board.Board.board.
# Kullandığı: core.permissions.access, core.ui.reply, database.store.Denied,
# core.audit.audit_event.
async def configure(i, kanal, eşik):
    """/topluluk işlem:pano-ayar. Eşik verilmezse 3, kanal verilmezse kapat."""
    guild, _, _ = access(i, True)
    store = i.client.store
    if not kanal:
        store.put(guild.id, KEY, None)
        return await reply(i, "Yıldız panosu", "Otomatik pano kapalı.")
    perms = kanal.permissions_for(guild.me)
    if not (perms.view_channel and perms.send_messages and perms.embed_links):
        raise Denied("Botun pano kanalında mesaj ve bağlantı gönderme izni yok.")
    store.put(guild.id, KEY, json.dumps([kanal.id, eşik]))
    await reply(
        i,
        "Yıldız panosu",
        f"{eşik} ⭐ alan mesajlar {kanal.mention} kanalına eklenir. Panoyu gören herkesin göremediği kanallar atlanır.",
    )
    await audit_event(
        i.client, guild, f"Yıldız panosu • {kanal.id} • {eşik}", "server", actor_id=i.user.id
    )


# Yeterli yıldız alan mesajların kopyasını panoda tutar ve sayıyı günceller.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Starboard(commands.Cog):
    # Pano tablosunu ve aynı mesajın iki kez taşınmasını önleyen kilidi kurar.
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.store.db
        self.lock = asyncio.Lock()
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS starboard(
            guild INTEGER,source INTEGER PRIMARY KEY,board INTEGER,post INTEGER,stars INTEGER)"""
        )

    # Yıldız tepkisinde kanalların uygunluğunu denetleyip update işlevini çağırır. Eski mesajlarda
    # da çalışır.
    # Çağıran: Discord olayı on_raw_reaction_add.
    # Kullandığı: settings, exposes, Starboard.update.
    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload):
        """Eşik geçildiğinde kartı gönder, sonraki yıldızlarda sayıyı yenile."""
        if payload.emoji.name != "⭐" or payload.guild_id not in self.bot.allowed:
            return
        cid, need = settings(self.bot.store, payload.guild_id)
        guild = self.bot.get_guild(payload.guild_id)
        if not cid or not guild:
            return
        board = guild.get_channel(cid)
        source = guild.get_channel_or_thread(payload.channel_id)
        if not board or not source or source.id == cid:
            return
        parent = getattr(source, "parent", None) if isinstance(source, discord.Thread) else source
        if (
            not parent
            or (isinstance(source, discord.Thread) and source.is_private())
            or (parent.is_nsfw() and not board.is_nsfw())
            or exposes(guild, board, parent)
        ):
            return
        async with self.lock:
            try:
                await self.update(guild, board, source, payload.message_id, need)
            except discord.HTTPException as exc:
                log.warning("Yıldız panosu güncellenemedi: %s", exc.code)

    # Yazarın kendisini ve botları çıkararak yıldızları sayar. Kart varsa sayısını yeniler, yoksa
    # oluşturur.
    # Çağıran: Starboard.on_raw_reaction_add.
    # Kullandığı: star_text, star_card.
    async def update(self, guild, board, source, mid, need):
        """Yazarın kendi yıldızını ve botları sayma."""
        message = await source.fetch_message(mid)
        reaction = next((r for r in message.reactions if str(r.emoji) == "⭐"), None)
        if not reaction or reaction.count < need:
            return
        stars = 0
        async for user in reaction.users(limit=200):
            stars += not user.bot and user.id != message.author.id
        row = self.db.execute("SELECT board,post,stars FROM starboard WHERE source=?", (mid,))
        row = row.fetchone()
        if stars < need or (row and row[2] >= stars):
            return
        text = star_text(stars, source)
        if row:
            old = guild.get_channel(row[0])
            if old:
                try:
                    await old.get_partial_message(row[1]).edit(content=text)
                except discord.NotFound:
                    pass  # Kart elle silinmiş. Sayı kaydedilir, her yıldızda yeniden denenmez.
            with self.db:
                self.db.execute("UPDATE starboard SET stars=? WHERE source=?", (stars, mid))
            return
        card = star_card(message.author, message.content, message.created_at, message.jump_url)
        image = next(
            (
                a
                for a in message.attachments
                if (a.content_type or "").startswith("image/") and not a.is_spoiler()
            ),
            None,
        )
        if image:
            card.set_image(url=image.url)
        post = await board.send(text, embed=card, allowed_mentions=discord.AllowedMentions.none())
        with self.db:
            self.db.execute(
                "INSERT INTO starboard VALUES(?,?,?,?,?)", (guild.id, mid, board.id, post.id, stars)
            )

    # Kaynak mesaj silinince panodaki kopyasını ve kaydını kaldırır.
    # Çağıran: Starboard.on_raw_message_delete, Starboard.on_raw_bulk_message_delete.
    async def forget(self, gid, mids):
        """Kaynağı silinen mesajın kopyasını da kaldır."""
        if gid not in self.bot.allowed:
            return
        guild = self.bot.get_guild(gid)
        async with self.lock:
            for mid in mids:
                with self.db:
                    row = self.db.execute(
                        "DELETE FROM starboard WHERE guild=? AND source=? RETURNING board,post",
                        (gid, mid),
                    ).fetchone()
                board = row and guild and guild.get_channel(row[0])
                if board:
                    try:
                        await board.get_partial_message(row[1]).delete()
                    except discord.HTTPException as exc:
                        log.warning("Pano kartı silinemedi: %s", exc.code)

    # Tek mesaj silinmesini forget işlevine iletir.
    # Çağıran: Discord olayı on_raw_message_delete.
    # Kullandığı: Starboard.forget.
    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload):
        await self.forget(payload.guild_id, [payload.message_id])

    # Toplu silinen bütün mesajları forget işlevine iletir.
    # Çağıran: Discord olayı on_raw_bulk_message_delete.
    # Kullandığı: Starboard.forget.
    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload):
        await self.forget(payload.guild_id, payload.message_ids)
