"""Gateway ve servis geçişlerini sunucu başına tek bir kalıcı kayıtta izle."""

import asyncio
import json
import logging
import time

from core.audit import audit_event
from core.config import VERSION

GRACE = 15
KEY = "bot_availability"
log = logging.getLogger(__name__)


def duration(seconds):
    """Saat kayması durumunda negatif süre gösterme."""
    days, seconds = divmod(max(0, int(seconds)), 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    return f"{days} gün {hours} saat {minutes} dakika {seconds} saniye"


def read(store, gid):
    """Son çevrimiçi örnek veya kesintinin ilk anını oku."""
    return json.loads(store.get(gid, KEY, "null"))


def save(store, gid, online, stamp, sent=False):
    """Sonraki bağlantı denemeleri kesinti başlangıcını değiştirmemeli."""
    store.put(gid, KEY, json.dumps({"online": online, "stamp": stamp, "sent": sent}))


def offline_card(stamp):
    """Gateway ve systemd için aynı durum kartını kullan."""
    return {
        "title": "Bot çevrimdışı",
        "color": 0xED626C,
        "text": f"Bağlantı kesildi  ·  <t:{stamp}:D> · <t:{stamp}:T>\nHasan Basri  ·  v{VERSION}",
    }


class Availability:
    """Tekrarlanan READY, RESUMED ve DISCONNECT olaylarını birleştir."""

    def __init__(self, bot):
        self.bot = bot
        self.connected = set()
        self.lock = asyncio.Lock()
        self.waiting = {}

    async def delayed(self, guild, stamp):
        """Kopma sürüyorsa ilk gözlem zamanını kullanarak yalnız bir alarm gönder."""
        await asyncio.sleep(GRACE)
        async with self.lock:
            if self.waiting.get(guild.id) is not asyncio.current_task():
                return
            self.waiting.pop(guild.id)
            await self.notify(guild, offline_card(stamp), False, stamp)

    async def notify(self, guild, card, online, stamp):
        try:
            async with asyncio.timeout(5):
                sent = await audit_event(self.bot, guild, kind="bot", **card)
                if not online and sent:
                    save(self.bot.store, guild.id, False, stamp, True)
        except (TimeoutError, OSError, RuntimeError):
            log.warning("Bağlantı bildirimi iletilemedi • %s", guild.id)

    def heartbeat(self):
        """Ani güç kaybında son bilinen zamanı koru. Yeni satır biriktirme."""
        now = int(time.time())
        for gid in self.connected:
            save(self.bot.store, gid, True, now)

    async def change(self, online, guilds, *, gateway=False):
        """Önce tüm geçişleri kaydet, sonra Discord'a süre sınırıyla bildir."""
        now = int(time.time())
        async with self.lock:
            pending = []
            for guild in guilds:
                gid = guild.id
                if gid not in self.bot.allowed:
                    continue
                if gid in self.waiting and (online or not gateway):
                    self.waiting.pop(gid).cancel()
                    start = read(self.bot.store, gid)["stamp"]
                    if not online or now - start >= GRACE:
                        await self.notify(guild, offline_card(start), False, start)
                    else:
                        log.info("Gateway kısa kesinti • %s • %s sn", gid, now - start)
                        self.connected.add(gid)
                        save(self.bot.store, gid, True, now)
                        continue
                if (gid in self.connected) == online:
                    continue
                last = read(self.bot.store, gid)
                if online:
                    self.connected.add(gid)
                    card = {
                        "title": "Bot çevrimiçi",
                        "color": 0x36CBAB,
                        "text": f"Hasan Basri  ·  v{VERSION}",
                    }
                    if not last:
                        card["fields"] = [
                            ("Kapalı kaldığı süre", "Önceki bağlantı kaydı yok. Takip başladı."),
                            ("Bağlantı zamanı", f"<t:{now}:D> · <t:{now}:T>"),
                        ]
                    else:
                        stamp = last["stamp"]
                        approximate = last["online"]
                        card.update(
                            title="Bot yeniden çevrimiçi",
                            fields=[
                                (
                                    "Son bağlantı" if approximate else "Kesinti başlangıcı",
                                    f"<t:{stamp}:D> · <t:{stamp}:T>",
                                ),
                                ("Yeniden bağlandı", f"<t:{now}:D> · <t:{now}:T>"),
                                (
                                    "Tahmini kesinti" if approximate else "Kapalı kaldığı süre",
                                    duration(now - stamp),
                                ),
                            ],
                        )
                else:
                    self.connected.remove(gid)
                    card = offline_card(now)
                save(self.bot.store, gid, online, now)
                if gateway and not online:
                    log.info("Gateway bağlantısı kesildi • %s", gid)
                    self.waiting[gid] = asyncio.create_task(self.delayed(guild, now))
                else:
                    pending.append((guild, card))

            await asyncio.gather(*(self.notify(g, card, online, now) for g, card in pending))
