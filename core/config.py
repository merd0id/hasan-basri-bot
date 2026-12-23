"""Ortam değişkenleri ve sürüm bilgisi."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
BOT_NAME = "Hasan Basri Bot"
VERSION = "12.18.1"


# Virgülle ayrılmış kimlikleri uzunluk ve aralık olarak doğrular. Yanlış kimlikle açılan bot
# komutlarını hiçbir yere kaydedemez, bu yüzden başlangıçta durur.
# Çağıran: settings.
def guild_ids(raw: str, *, multiple: bool = False) -> set[int]:
    """Tek sunucuyu varsay. Eski çoklu kurulumlar açıkça etkinleştirilebilir."""
    values = [value.strip() for value in raw.split(",")]
    if not all(
        16 <= len(v) <= 19 and v.isascii() and v.isdigit() and 10**15 <= int(v) < 2**63
        for v in values
    ):
        raise SystemExit("GUILD_IDS için geçerli sunucu kimliği gir.")
    ids = set(map(int, values))
    if len(ids) > 1 and not multiple:
        raise SystemExit("Tek sunucu modunda GUILD_IDS yalnızca bir sunucu içerebilir.")
    return ids


# .env dosyasını yükler, eksik bilgide SystemExit ile durur ve veri dizinini oluşturur. Hata botun
# ortasında değil açılışta görünür.
# Çağıran: core.bot.run, deploy.offline.main, deploy.provision_logs.main.
# Kullandığı: guild_ids.
def settings():
    """Botun çalışma ayarlarını ortamdan oku ve doğrula.

    Sırasıyla erişim anahtarı, izinli sunucular ve veri dizini döner. Anahtarı günlüğe yazma.
    """
    load_dotenv(ROOT / ".env")
    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        raise SystemExit("DISCORD_TOKEN eksik.")
    ids = guild_ids(os.getenv("GUILD_IDS", ""), multiple=os.getenv("ALLOW_MULTIPLE_GUILDS") == "1")
    folder = Path(os.getenv("BOT_DATA_DIR", ROOT))
    folder.mkdir(exist_ok=True, parents=True)
    return token, ids, folder
