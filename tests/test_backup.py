import sqlite3
from contextlib import closing

from deploy.backup import backup


def test_backup_live_database(tmp_path):
    source = tmp_path / "bot.sqlite3"
    with closing(sqlite3.connect(source)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE example (value INTEGER)")
        db.execute("INSERT INTO example VALUES (42)")
        db.commit()
        target = backup(source, tmp_path)
        with closing(sqlite3.connect(target)) as saved:
            assert saved.execute("SELECT value FROM example").fetchone() == (42,)
