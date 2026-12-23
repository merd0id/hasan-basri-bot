import sqlite3
from contextlib import closing

import pytest

pytest.importorskip("fcntl")
from deploy.backup import backup


# Açık durumdaki veritabanının son verisiyle yedeklendiğini sınar.
# Kullandığı: deploy.backup.backup.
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


# Boyut temizliğinin en yeni yedeği ve ilgisiz dosyaları koruduğunu doğrular.
# Kullandığı: deploy.backup.prune.
def test_budget_keeps_newest_and_unrelated_files(tmp_path):
    from deploy.backup import prune

    newest, old, unrelated = [
        tmp_path / name
        for name in (
            "bot-1800000000000000001.sqlite3",
            "bot-1800000000000000000.sqlite3",
            "bot.sqlite3",
        )
    ]
    for path in (newest, old, unrelated):
        path.write_bytes(b"123")
    prune(tmp_path, newest, budget=5)
    assert newest.exists() and unrelated.exists() and not old.exists()


# Disk yetersizse eski yedeğin kaldığını ve yarım dosya oluşmadığını sınar.
# Kullandığı: deploy.backup.backup.
def test_low_space_preserves_previous_backup(tmp_path, monkeypatch):
    from types import SimpleNamespace

    source = tmp_path / "bot.sqlite3"
    with closing(sqlite3.connect(source)) as db:
        db.execute("CREATE TABLE example (value INTEGER)")
    old = tmp_path / "bot-1800000000000000000.sqlite3"
    old.touch()
    monkeypatch.setattr("shutil.disk_usage", lambda _: SimpleNamespace(free=0))
    with pytest.raises(RuntimeError):
        backup(source, tmp_path)
    assert old.exists() and not (tmp_path / "bot.partial").exists()


# Hatalı saklama süresinin hiçbir yedeği sildirmediğini doğrular.
# Kullandığı: deploy.backup.backup.
def test_invalid_retention_does_not_delete(tmp_path, monkeypatch):
    source = tmp_path / "live.sqlite3"
    old = tmp_path / "bot-1000000000000000000.sqlite3"
    old.write_bytes(b"untouched")
    monkeypatch.setenv("HB_BACKUP_DAYS", "0")
    with pytest.raises(ValueError):
        backup(source, tmp_path)
    assert old.read_bytes() == b"untouched"
