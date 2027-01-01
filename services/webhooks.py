"""Sadece Discord webhook hedeflerine sınırlı ve maskeli gönderim."""

import asyncio
import logging
import random
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime

import aiohttp

from core.security import redact
from core.theme import ACCENT, GREEN

LOG = logging.getLogger(__name__)
ROUTES = {
    "system": ("sistem-log", "Sistem"),
    "development": ("geliştirme-log", "Geliştirme"),
    "backup": ("yedek-log", "Yedekleme"),
    "security": ("güvenlik-log", "Güvenlik"),
}
URL = re.compile(
    r"https://discord\.com/api/(?:v10/)?webhooks/[1-9][0-9]{15,19}/[A-Za-z0-9_-]{40,200}"
)
AVATAR = re.compile(
    r"https://(?:cdn\.discordapp\.com|media\.discordapp\.net)/[a-zA-Z0-9_/.-]+\.(?:png|jpg|webp|gif)"
)


# Webhook adresi, görünen ad ve durumunu tutar. Adres repr çıktısından çıkarıldığı için günlükte
# yanlışlıkla görünmez.
# Kullanan: deploy.monitor.main, deploy.notify.main, deploy.provision_logs.provision,
# deploy.uptime.main ve 2 yer daha.
@dataclass
class Target:
    url: str = field(repr=False)
    name: str
    avatar: str = ""
    enabled: bool = False
    blocked: bool = False

    # Adresin Discord webhook adresi olduğunu ve görselin izinli kaynaktan geldiğini doğrular.
    # İzleme servisinin başka siteye veri göndermesini engeller.
    def __post_init__(self) -> None:
        if (
            not URL.fullmatch(self.url)
            or not 1 <= len(self.name) <= 80
            or (self.avatar and not AVATAR.fullmatch(self.avatar))
        ):
            raise ValueError("Webhook yapılandırması geçersiz.")


# Webhook'a gidecek başlık, metin, renk ve bağlantıyı taşır. Gönderim anına kadar değişmez kalır.
# Kullanan: deploy.monitor.Monitor.deliver, deploy.notify.notification, deploy.uptime.message,
# WebhookManager ve 1 yer daha.
@dataclass(frozen=True)
class Event:
    title: str
    body: str
    color: int = ACCENT
    link: str = ""
    # Düğme yazısı ve kimliği. Tıklamayı bot yanıtlar.
    button: tuple[str, str] | None = None

    # Olayı Discord JSON'una çevirir, gizli değerleri maskeler ve uzunlukları sınırlar. Kimseye
    # etiket bildirimi gitmesine izin vermez.
    # Çağıran: WebhookManager.send.
    # Kullandığı: core.security.redact.
    def payload(self, target: Target) -> dict:
        embed = {
            "title": redact(self.title[:4096])[:256],
            "description": redact(self.body[:8192])[:4000],
            "color": self.color,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        if re.fullmatch(r"https://github\.com/[a-zA-Z0-9_./-]+", self.link):
            embed["url"] = self.link
        data = {"username": target.name, "embeds": [embed], "allowed_mentions": {"parse": []}}
        if target.avatar:
            data["avatar_url"] = target.avatar
        if self.button:
            label, custom_id = self.button
            data["components"] = [
                {
                    "type": 1,
                    "components": [{"type": 2, "style": 2, "label": label, "custom_id": custom_id}],
                }
            ]
        return data


# Birden çok webhook hedefine sıralı ve sınırlı gönderim yapar. Discord bekleme süresini hedef veya
# genel düzeyde izler.
# Kullanan: deploy.monitor.Monitor, deploy.monitor.main, deploy.notify.main, deploy.uptime.main.
class WebhookManager:
    # Her hedef için kilit açar ve eşzamanlı gönderimi üçle sınırlar. HTTP oturumunu çağıran verir
    # ve kapatır.
    def __init__(self, session: aiohttp.ClientSession, targets: dict[str, Target]):
        self.session = session
        self.targets = targets
        self.locks = {key: asyncio.Lock() for key in targets}
        self.until = {}
        self.slots = asyncio.Semaphore(3)

    # Olayı en çok dört kez göndermeyi dener. Kalıcı hatada hedefi kapatır, geçici hatada bekler ve
    # sonucu kısa durum adıyla döndürür.
    # Çağıran: WebhookManager.test.
    # Kullandığı: cogs.rooms.RoomControls.blocked, Event.payload.
    async def send(self, key: str, event: Event) -> str:
        target = self.targets.get(key)
        if not target or not target.enabled or target.blocked:
            return "disabled"
        async with self.locks[key], self.slots:
            plain = False
            for attempt in range(4):
                delay = max(self.until.get(key, 0), self.until.get("*", 0)) - time.monotonic()
                if delay > 30:
                    return "limited"
                if delay > 0:
                    await asyncio.sleep(delay)
                if not target.enabled or target.blocked:
                    return "disabled"
                status = 0
                try:
                    payload = event.payload(target)
                    if plain:
                        payload.pop("components", None)
                    if key in ROUTES:
                        icon = {"security": "🛡️", "system": "🖥️", "backup": "💾", "development": "🛠️"}[
                            key
                        ]
                        card = payload["embeds"][0]
                        card["author"] = {"name": f"{icon}  {ROUTES[key][1]} · Hasan Basri"}
                        card["footer"] = {"text": f"#{ROUTES[key][0]} · İzleme servisi"}
                        if key == "security":
                            card["title"] = ("🛡️  " + card["title"])[:256]
                    if key in ROUTES and not target.avatar:
                        payload["avatar_url"] = (
                            "https://raw.githubusercontent.com/merd0id/hasan-basri-bot/"
                            f"main/docs/assets/webhook-{key}.png"
                        )
                    async with self.session.post(
                        target.url,
                        params={"wait": "true"},
                        json=payload,
                        allow_redirects=False,
                        timeout=aiohttp.ClientTimeout(total=10, connect=3),
                    ) as res:
                        status = res.status
                        if status in (200, 204):
                            LOG.info("Webhook %s • %s", key, status)
                            return "sent"
                        if status == 429:
                            body = await res.json(content_type=None)
                            seconds = max(
                                0.1,
                                float(body.get("retry_after", res.headers.get("Retry-After", 2))),
                            )
                            self.until["*" if body.get("global") else key] = (
                                time.monotonic() + seconds
                            )
                        elif status == 400 and event.button and not plain:
                            # Webhook bota ait değilse düğme reddedilebilir. Bildirim yine ulaşsın.
                            plain = True
                            continue
                        elif status < 500:
                            target.blocked = status in (401, 403, 404)
                            LOG.warning("Webhook %s • %s", key, status)
                            return "rejected"
                except (aiohttp.ClientError, TimeoutError, ValueError, TypeError, AttributeError):
                    # HTTP istisnasının metni tam URL içerebilir.
                    status = 0
                LOG.warning("Webhook %s • %s • deneme %s", key, status, attempt + 1)
                if attempt < 3 and status != 429:
                    await asyncio.sleep(2**attempt + random.uniform(0, 0.4))
            return "retry"

    # Seçilen hedefe hazır bir bağlantı mesajı yollar. Kurulumdan sonra kanalın doğru olduğu gözle
    # doğrulanır.
    # Kullandığı: WebhookManager.send, Event.
    async def test(self, key: str) -> str:
        return await self.send(
            key, Event("🔔 Bağlantı testi", "Hasan Basri • Bildirim kanalı doğrulandı.", GREEN)
        )
