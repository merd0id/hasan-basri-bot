"""Kapalı bir Hasan Basri yedeğini geçici dizinde aç. Canlı veriye yazmaz."""

import argparse
import asyncio
import re
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from deploy.preflight import check

BACKUPS = Path("/var/backups/hasan-basri-bot")


# Tamamlanmış yedeklerin en yenisini seçer, bağlantıları ve yarım dosyaları atlar.
# Çağıran: modül düzeyi.
def newest(folder: Path) -> Path:
    """Yalnızca yedek servisinin tamamlanmış, normal dosyalarını seç."""
    files = [
        p
        for p in folder.iterdir()
        if re.fullmatch(r"bot-[0-9]{19}\.sqlite3", p.name) and not p.is_symlink() and p.is_file()
    ]
    if not files:
        raise ValueError("Tamamlanmış yedek yok.")
    return max(files)


# Yedeği salt okunur açıp bütünlüğünü, temel tablolarını ve bakiyeleri denetler. Boş dosyanın
# geçerli yedek sayılmasını önler.
# Çağıran: rehearse.
def verify(source: Path, target: Path) -> None:
    """Boş veya ilgisiz SQLite veritabanının şema kurulumu ile geçerli görünmesini engelle."""
    if source.is_symlink() or not source.is_file() or not source.stat().st_size:
        raise ValueError("Geçersiz yedek.")
    if any(Path(str(source) + suffix).exists() for suffix in ("-wal", "-journal", "-shm")):
        raise ValueError("Yalnızca bağımsız, kapalı bir yedek seç.")
    if shutil.disk_usage(target.parent).free < 2 * source.stat().st_size + 512 * 1024**2:
        raise ValueError("İki deneme kopyası için yeterli alan yok.")
    uri = source.resolve().as_uri() + "?mode=ro&immutable=1"
    with (
        closing(sqlite3.connect(uri, uri=True)) as saved,
        closing(sqlite3.connect(target)) as trial,
    ):
        saved.execute("PRAGMA trusted_schema=OFF")
        saved.backup(trial)
        trial.execute("PRAGMA trusted_schema=OFF")
        if (
            trial.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or trial.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Yedek bütünlük denetimi başarısız.")
        tables = {
            row[0] for row in trial.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if not {"cases", "settings", "preferences", "wallet"} <= tables:
            raise ValueError("Hasan Basri temel tabloları eksik.")
        if trial.execute(
            "SELECT 1 FROM wallet WHERE balance IS NULL OR balance<0 LIMIT 1"
        ).fetchone():
            raise ValueError("Geçersiz cüzdan bakiyesi.")


# Doğrulanan kopyada preflight.check çalıştırır. Yedeğin yeni sürümle açılabildiğini canlı veriye
# dokunmadan kanıtlar.
# Çağıran: modül düzeyi.
# Kullandığı: verify, deploy.preflight.check.
async def rehearse(source: Path) -> None:
    """Gerçek botu başlatmadan geçiş ve komut kaydı provasını çalıştır."""
    with TemporaryDirectory(prefix="hb-restore-") as folder:
        target = Path(folder) / "trial.sqlite3"
        await asyncio.to_thread(verify, source, target)
        await check(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("backup", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        asyncio.run(rehearse(args.backup or newest(BACKUPS)))
    except (ValueError, OSError, sqlite3.Error, RuntimeError) as exc:
        raise SystemExit(f"Yedek provası başarısız ({type(exc).__name__}).") from None
    print("Yedek provası başarılı. Canlı veritabanı değiştirilmedi.")
