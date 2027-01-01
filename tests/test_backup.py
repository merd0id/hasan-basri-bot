import os
import sqlite3
import time
from contextlib import closing
from unittest.mock import patch

import pytest

pytest.importorskip("fcntl")
from deploy.backup import backup, prune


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


# Son üç günün bütün yedeklerinin, eski günlerin ise yalnızca en yenisinin kaldığını sınar.
# Kullandığı: deploy.backup.prune.
def test_old_days_keep_one_backup(tmp_path):
    noon = time.mktime((2027, 1, 20, 12, 0, 0, 0, 0, -1))
    names = {}
    for days, hour in [(d, h) for d in (0, 1, 2, 5, 10, 29, 31) for h in (0, 1, 2)]:
        stamp = noon - days * 86400 - hour * 3600
        path = tmp_path / f"bot-{int(stamp)}000000000.sqlite3"
        path.write_bytes(b"123")
        os.utime(path, (stamp, stamp))
        names[days, hour] = path
    with patch("deploy.backup.time.time", return_value=noon):
        prune(tmp_path, names[0, 0])
    kept = {key for key, path in names.items() if path.exists()}
    assert kept == {(d, h) for d in (0, 1, 2) for h in (0, 1, 2)} | {(5, 0), (10, 0), (29, 0)}
