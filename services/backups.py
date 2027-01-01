"""Sunucudaki veritabanı yedeklerini indirme için bulma."""

import re
from pathlib import Path

FOLDER = Path("/var/backups/hasan-basri-bot")
NAME = re.compile(r"bot-([0-9]{19})\.sqlite3")


# Bildirimin anlattığı yedeği bulur. O dosya temizlendiyse sonraki ilk yedeği, o da yoksa kalanların
# en yenisini verir. Yalnızca yedek adına uyan düz dosyalara bakar.
# Çağıran: cogs.integrations.BackupDownload.callback.
def find(stamp: int, folder: Path | None = None) -> tuple[Path, int, bool] | None:
    """Dosya yolunu, alındığı zamanı ve bildirimdeki yedek olup olmadığını döndür."""
    rows = sorted(
        (int(match[1]) // 10**9, path)
        for path in (folder or FOLDER).iterdir()
        if (match := NAME.fullmatch(path.name)) and not path.is_symlink() and path.is_file()
    )
    if not rows:
        return None
    # İzleyici sonucu 30 saniyelik turlarla görür, yedek bildirimden biraz önce alınmıştır.
    if exact := [row for row in rows if stamp - 600 <= row[0] <= stamp]:
        when, path = exact[-1]
        return path, when, True
    when, path = next((row for row in rows if row[0] > stamp), rows[-1])
    return path, when, False
