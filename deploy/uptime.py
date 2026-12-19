"""VPS erişimi değişince mevcut GitHub bildirim kanalını kullan."""

import asyncio
import os

import aiohttp

from services.webhooks import Event, Target, WebhookManager


async def main():
    ok = os.environ["STATE"] == "success"
    target = Target(os.environ["HB_DEVELOPMENT_WEBHOOK"], "Hasan Basri • İzleme", enabled=True)
    event = Event(
        "VPS yeniden erişilebilir" if ok else "VPS bağlantısı kurulamadı",
        "GitHub üzerinden SSH portuna bağlantı sağlandı."
        if ok
        else "Üç bağlantı denemesi başarısız. VPS ve ağ erişimini kontrol et.",
        0x26BD96 if ok else 0xDF5757,
    )
    async with aiohttp.ClientSession() as session:
        if (
            await WebhookManager(session, {"development": target}).send("development", event)
            != "sent"
        ):
            raise SystemExit("Bildirim doğrulanamadı.")


if __name__ == "__main__":
    asyncio.run(main())
