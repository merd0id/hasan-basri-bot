"""Ortam değişkenleri ve sürüm bilgisi."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
BOT_NAME = "Hasan Basri Bot"
VERSION = "3.5.0"


def settings():
    """Botun çalışma ayarlarını ortamdan oku ve doğrula.

    Sırasıyla erişim anahtarı, izinli sunucular ve veri dizini döner. Anahtarı günlüğe yazma.
    """
    load_dotenv(ROOT / ".env")
    token = os.getenv("DISCORD_TOKEN", "").strip()
    ids = [value.strip() for value in os.getenv("GUILD_IDS", "").split(",")]
    if not token or not all(
        value.isascii() and value.isdigit() and 10**15 <= int(value) < 2**63 for value in ids
    ):
        raise SystemExit(".env dosyasına DISCORD_TOKEN ve GUILD_IDS gir.")
    folder = Path(os.getenv("BOT_DATA_DIR", ROOT))
    folder.mkdir(exist_ok=True, parents=True)
    return token, set(map(int, ids)), folder
