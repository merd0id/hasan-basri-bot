"""systemd ExecStopPost ile çalışır. Discord Gateway oturumu açmaz."""

import asyncio
import logging
import time
from contextlib import closing

import discord

from core.audit import usable
from core.availability import offline_card, read, save
from core.config import settings
from core.outage import stop_context
from database.store import Store


# Duruşu henüz bildirilmemiş sunucuları bulur ve zamanını kaydeder. Ağ isteğinden önce yazdığı için
# saat kaybolmaz.
# Çağıran: main.
# Kullandığı: core.outage.stop_context, core.availability.read, core.availability.save.
def pending(store, allowed):
    """Çökme zamanını HTTP isteğinden önce yaz. Bildirilmiş duruşları atla."""
    now = int(time.time())
    context = stop_context()
    for gid in allowed:
        state = read(store, gid)
        if not state or state["sent"]:
            continue
        save(store, gid, False, now if state["online"] else state["stamp"], **context)
        route = store.get(gid, "log:bot")
        if route is None:
            route = store.get(gid, "log")
        if route and route != "0":
            yield gid, int(route), now if state["online"] else state["stamp"]


# Log kanalının izinlerini yeniden denetleyip duruş kartını yollar. Başarılı olursa aynı duruşu
# tekrar bildirmez.
# Çağıran: main.
# Kullandığı: core.audit.usable, core.availability.offline_card, core.availability.read,
# core.availability.save.
async def deliver(client, store, gid, cid, stamp):
    """REST ile rol ve kanal izinlerini yeniden doğrula. Herkese açık hedefe yazma."""
    guild = await client.fetch_guild(gid)
    member = await guild.fetch_member(client.user.id)
    channel = await guild.fetch_channel(cid)
    if not usable(channel, guild, store, member=member):
        return
    card = offline_card(stamp, read(store, gid))
    embed = discord.Embed(
        title="🤖  " + card["title"],
        description=card["text"],
        color=card["color"],
        timestamp=discord.utils.utcnow(),
    )
    message = await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    save(store, gid, False, stamp, True)
    with store.db:
        store.db.execute(
            "INSERT OR IGNORE INTO audit_index(guild,kind,channel,message) VALUES(?,?,?,?)",
            (gid, "bot", cid, message.id),
        )


# Servis durduktan sonra Gateway açmadan bekleyen kartları gönderir. Discord yanıt vermezse yeniden
# başlatmayı sekiz saniyeden çok bekletmez.
# Çağıran: modül düzeyi.
# Kullandığı: core.config.settings, database.store.Store, pending, deliver.
async def main():
    """Yeniden başlatmayı uzun bir Discord kesintisi boyunca bekletme."""
    token, allowed, folder = settings()
    path = folder / "bot.sqlite3"
    if not path.exists():
        return
    store = Store(path)
    with closing(store.db):
        jobs = list(pending(store, allowed))
        if not jobs:
            return
        async with asyncio.timeout(8), discord.Client(intents=discord.Intents.none()) as client:
            await client.login(token)
            for job in jobs:
                try:
                    await deliver(client, store, *job)
                except (discord.DiscordException, OSError):
                    logging.getLogger(__name__).warning("Servis duruşu bildirilemedi • %s", job[0])


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (TimeoutError, OSError, discord.DiscordException):
        logging.getLogger(__name__).warning(
            "Discord servis duruşu bildirimi için erişilebilir değil."
        )
