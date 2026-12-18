import sqlite3
import time
from contextlib import closing
from pathlib import Path


def backup(source, destination):
    now = time.time_ns()
    target = destination / f"bot-{now}.sqlite3"
    partial = target.with_suffix(".partial")
    with (
        closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db,
        closing(sqlite3.connect(partial)) as out,
    ):
        db.backup(out)
        if out.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise RuntimeError("Yedek bütünlük kontrolünden geçemedi.")
    partial.replace(target)
    for old in destination.glob("bot-*.sqlite3"):
        if old.stat().st_mtime < time.time() - 30 * 86400:
            old.unlink()
    return target


if __name__ == "__main__":
    backup(Path("/var/lib/hasan-basri-bot/bot.sqlite3"), Path("/var/backups/hasan-basri-bot"))
