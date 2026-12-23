"""VPS erişimi değişince mevcut GitHub bildirim kanalını kullan."""

import asyncio
import os

import aiohttp

from services.webhooks import Event, Target, WebhookManager


# Site veya VPS erişim sonucunu Türkçe uyarı kartına çevirir.
# Çağıran: main.
# Kullandığı: services.webhooks.Event.
def message(state: str, reason: str) -> Event:
    if state == "success":
        return Event("VPS yeniden erişilebilir", "GitHub üzerinden kontroller başarılı.", 0x26BD96)
    if reason == "site":
        return Event(
            "Site yanıt vermiyor",
            "VPS’e bağlanılıyor ama site üç denemede açılmadı. Caddy, DNS ve sertifikayı kontrol et.",
            0xDF5757,
        )
    return Event(
        "VPS bağlantısı kurulamadı",
        "Üç bağlantı denemesi başarısız. VPS ve ağ erişimini kontrol et.",
        0xDF5757,
    )


# Actions kontrolünün sonucunu geliştirme webhook'una gönderir. VPS kapalıyken haber bu yolla
# ulaşır.
# Çağıran: modül düzeyi.
# Kullandığı: services.webhooks.Target, message, services.webhooks.WebhookManager.
async def main():
    target = Target(os.environ["HB_DEVELOPMENT_WEBHOOK"], "Hasan Basri • İzleme", enabled=True)
    event = message(os.environ["STATE"], os.getenv("REASON", ""))
    async with aiohttp.ClientSession() as session:
        if (
            await WebhookManager(session, {"development": target}).send("development", event)
            != "sent"
        ):
            raise SystemExit("Bildirim doğrulanamadı.")


if __name__ == "__main__":
    asyncio.run(main())
