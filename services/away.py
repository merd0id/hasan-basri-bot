"""Uzakta durumu: etiketleyene haber ver, üye yazınca kaldır."""

import re
import time

import discord

from database.store import Denied

GRACE = 60
QUIET = 60


# Durumu ve başlangıcını yazar veya siler. Sebep bot mesajında görüneceği için bağlantı içeremez,
# yoksa sohbet filtresi bu yolla aşılabilirdi.
# Çağıran: cogs.community.Community.set_away, handle.
# Kullandığı: database.store.Denied.
def save(store, gid, uid, reason):
    """Uzakta durumunu kaydet, sebep yoksa kaldır."""
    if reason and re.search(r"https?://|www\.|discord(?:app)?\.(?:gg|com)/", reason, re.IGNORECASE):
        raise Denied("Durum metninde bağlantı kullanma.")
    store.put(gid, f"afk:{uid}", reason or None)
    store.put(gid, f"afk_since:{uid}", int(time.time()) if reason else None)


# Mesajı yazan uzaktaysa durumunu kaldırır, etiketlenen uzaktaysa kanala kısa bilgi yazar. Aynı üye
# için bir kanalda dakikada bir bilgi gider, arka arkaya etiketler kanalı doldurmaz.
# Çağıran: cogs.guard.Guard.on_message.
# Kullandığı: save.
async def handle(bot, message):
    """Uzaktaki üyeleri mesajla eşleştir."""
    store, gid, author = bot.store, message.guild.id, message.author
    lines = []
    if store.get(gid, f"afk:{author.id}"):
        since = int(store.get(gid, f"afk_since:{author.id}", 0))
        # Komutun hemen ardından yazılan veda mesajı durumu kaldırmasın.
        if time.time() - since >= GRACE:
            save(store, gid, author.id, None)
            lines.append(f"👋 {author.mention} döndü, uzakta durumu kaldırıldı.")
    now = time.monotonic()
    told = getattr(bot, "away_told", None)
    if told is None:
        told = bot.away_told = {}
    for member in message.mentions[:5]:
        if member.id == author.id or not (reason := store.get(gid, f"afk:{member.id}")):
            continue
        key = (message.channel.id, member.id)
        if told.get(key, 0) > now:
            continue
        told[key] = now + QUIET
        since = store.get(gid, f"afk_since:{member.id}")
        lines.append(
            f"💤 {member.mention} uzakta · {discord.utils.escape_markdown(reason)}"
            + (f" · <t:{since}:R>" if since else "")
        )
    if len(told) > 1024:
        bot.away_told = {k: v for k, v in told.items() if v > now}
    if not lines:
        return
    try:
        await message.channel.send(
            "\n".join(lines),
            delete_after=30,
            silent=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )
    except discord.HTTPException:
        pass
