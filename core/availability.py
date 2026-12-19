"""Gateway ve servis geçişlerini sunucu başına tek bir kalıcı kayıtta izle."""

import asyncio
import json
import logging
import time

from core.audit import audit_event
from core.config import VERSION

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

    def heartbeat(self):
        """Ani güç kaybında son bilinen zamanı koru. Yeni satır biriktirme."""
        now = int(time.time())
        for gid in self.connected:
            save(self.bot.store, gid, True, now)

    async def change(self, online, guilds):
        """Önce tüm geçişleri kaydet, sonra Discord'a süre sınırıyla bildir."""
        now = int(time.time())
        async with self.lock:
            pending = []
            for guild in guilds:
                gid = guild.id
                if gid not in self.bot.allowed or (gid in self.connected) == online:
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
                pending.append((guild, card))

            async def notify(guild, card):
                """REST erişimi yoksa zaman bilgisi bir sonraki açılış için saklanır."""
                try:
                    async with asyncio.timeout(5):
                        sent = await audit_event(self.bot, guild, kind="bot", **card)
                        if not online and sent:
                            save(self.bot.store, guild.id, False, now, True)
                except (TimeoutError, OSError, RuntimeError):
                    log.warning("Bağlantı bildirimi iletilemedi • %s", guild.id)

            await asyncio.gather(*(notify(g, card) for g, card in pending))
