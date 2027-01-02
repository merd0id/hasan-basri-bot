"""Rehearse migration on a disposable SQLite copy, without opening Discord."""

import asyncio
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from discord import AppCommandType

from core.bot import create_bot
from database.store import Store


# Yeni sürümü veritabanı kopyasında açar, komut sayısını ve veri kaybını denetler. Canlı bot
# değişmeden geçiş hataları yakalanır.
# Çağıran: modül düzeyi, deploy.restore_check.rehearse.
# Kullandığı: database.store.Store, core.bot.create_bot, core.bot.Bot.load_modules.
async def check(source):
    """Kurulumu canlı veriden ayrı bir ortamda doğrula."""
    with TemporaryDirectory() as folder:
        target = Path(folder) / "check.sqlite3"
        original = {}
        if source:
            with (
                closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as live,
                closing(sqlite3.connect(target)) as trial,
            ):
                live.backup(trial)
                for name in (
                    "cases",
                    "content_reviews",
                    "settings",
                    "rank_daily",
                    "applications",
                    "application_events",
                    "application_archive",
                    "wallet",
                    "tag_claims",
                    "vault",
                    "podium",
                    "lobby",
                    "timers",
                    "duels",
                    "announcements",
                    "tickets",
                    "giveaways",
                    "reminders",
                    "ledger",
                    "games",
                    "inventory",
                    "rewards",
                    "arena",
                    "votes",
                    "panel_history",
                    "work_claims",
                    "staff_leave",
                    "staff_notes",
                    "panel_designs",
                    "planned_designs",
                    "reports",
                    "stat_text",
                    "stat_voice",
                    "stat_pair",
                    "stat_session",
                    "stat_count",
                    "stat_server",
                ):
                    if trial.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
                    ).fetchone():
                        original[name] = trial.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
        store = Store(target)
        try:
            bot = create_bot(store, {1}, True)
            await bot.load_modules()
            commands = bot.tree.get_commands()
            # Sağ tık menüleri Discord’un 100 slash komutu sınırına dahil değildir.
            slash = bot.tree.get_commands(type=AppCommandType.chat_input)
            if not 0 < len(slash) <= 100:
                raise RuntimeError("Komut sayısını kontrol et.")
            for command in commands:
                json.dumps(command.to_dict(bot.tree))
            for name, count in original.items():
                if store.db.execute(f"SELECT count(*) FROM {name}").fetchone()[0] != count:
                    raise RuntimeError("Satır sayısı değişti.")
            if store.db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("Veritabanı doğrulanamadı.")
            print(f"Geçiş denemesi başarılı • {len(slash)} komut")
        finally:
            store.db.close()


if __name__ == "__main__":
    import sys

    asyncio.run(check(Path(sys.argv[1]) if len(sys.argv) > 1 else None))
