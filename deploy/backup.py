"""Canlı veritabanının tutarlı yedeğini alma."""

import fcntl
import re
import shutil
import sqlite3
import time
from contextlib import closing
from pathlib import Path

GIB = 1024**3


def prune(destination, newest, budget=2 * GIB):
    """Yaş ve boyut sınırına göre eski yedekleri temizle."""
    used = newest.stat().st_size
    cutoff = time.time() - 30 * 86400
    others = sorted(
        (
            p
            for p in destination.iterdir()
            if re.fullmatch(r"bot-[0-9]{19}\.sqlite3", p.name)
            and not p.is_symlink()
            and p.is_file()
            and p != newest
        ),
        key=lambda p: p.stat().st_mtime_ns,
        reverse=True,
    )
    for old in others:
        info = old.stat()
        if info.st_mtime < cutoff or used + info.st_size > budget:
            old.unlink()
        else:
            used += info.st_size


def backup(source, destination):
    """Eşzamanlı yedeklemeyi kilitle önleyip kopyayı doğrula."""
    with (destination / ".backup.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        target = destination / f"bot-{time.time_ns()}.sqlite3"
        partial = destination / "bot.partial"
        partial.unlink(missing_ok=True)
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
            size = (
                db.execute("PRAGMA page_count").fetchone()[0]
                * db.execute("PRAGMA page_size").fetchone()[0]
            )
            if size > 2 * GIB or shutil.disk_usage(destination).free < size + 5 * GIB:
                raise RuntimeError(
                    "Yedek sınırı aşıldı veya boş alan yetersiz. Eski yedekler korundu."
                )
            try:
                with closing(sqlite3.connect(partial)) as out:
                    db.backup(out)
                    if out.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                        raise RuntimeError("Yedek bütünlük kontrolünden geçemedi.")
                partial.replace(target)
            finally:
                partial.unlink(missing_ok=True)
        prune(destination, target)
        return target


if __name__ == "__main__":
    print(
        backup(Path("/var/lib/hasan-basri-bot/bot.sqlite3"), Path("/var/backups/hasan-basri-bot"))
    )
