import asyncio
import logging
import sqlite3
from contextlib import closing
from types import SimpleNamespace as Obj

import discord
import pytest

from core.config import guild_ids
from core.security import SafeFormatter, permissions_card
from database.store import Store
from deploy.restore_check import newest, rehearse


def test_guild_scope():
    one = "123456789012345678"
    two = "223456789012345678"
    assert guild_ids(one) == {int(one)}
    for bad in ("", one + "," + two, "-1", one + ",", one * 999):
        with pytest.raises(SystemExit):
            guild_ids(bad)
    assert guild_ids(one + "," + two, multiple=True) == {int(one), int(two)}


def test_sensitive_logs(monkeypatch):
    monkeypatch.setenv("DISCORD_TOKEN", "sample-secret")
    try:
        raise RuntimeError("https://discord.com/api/v10/webhooks/123/never-log-this")
    except RuntimeError as exc:
        record = logging.LogRecord(
            "test",
            40,
            "",
            1,
            "sample-secret Authorization: Bearer hidden-key",
            (),
            (type(exc), exc, exc.__traceback__),
        )
        message = SafeFormatter().format(record)
        assert "RuntimeError" in message
        for value in ("sample-secret", "hidden-key", "never-log-this"):
            assert value not in message


def test_permissions_card():
    client = Obj(
        application=Obj(bot_public=True, guild_integration_config=None, user_integration_config={}),
        allowed={1},
        guilds=[Obj(id=1), Obj(id=2)],
    )
    card = permissions_card(client, Obj(me=Obj(guild_permissions=discord.Permissions.all())))
    assert "Public Bot açık" in card.description
    assert "Yönetici açık" in card.description
    assert "Liste dışı 1" in card.fields[0].value


def test_restore_read_only(tmp_path):
    path = tmp_path / "bot-1800000000000000000.sqlite3"
    store = Store(path)
    store.setup(1, 2, 3)
    store.db.close()
    (tmp_path / "bot.partial").write_bytes(b"partial")
    assert newest(tmp_path) == path
    before = path.read_bytes()
    asyncio.run(rehearse(path))
    assert path.read_bytes() == before


def test_restore_rejects_foreign_db(tmp_path):
    path = tmp_path / "wrong.sqlite3"
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE unrelated (a)")
    with pytest.raises(ValueError):
        asyncio.run(rehearse(path))


def test_real_backup_roundtrip(tmp_path):
    pytest.importorskip("fcntl")
    from deploy.backup import backup

    source = tmp_path / "live.sqlite3"
    store = Store(source)
    store.setup(1, 2, 3)
    store.db.execute("INSERT INTO wallet(guild,user,balance) VALUES(1,2,187)")
    store.db.commit()
    try:
        copy = backup(source, tmp_path)
        before = copy.read_bytes()
        asyncio.run(rehearse(copy))
        assert copy.read_bytes() == before
        assert store.db.execute("SELECT balance FROM wallet").fetchone() == (187,)
    finally:
        store.db.close()


def test_restore_foreign_key_violation(tmp_path):
    path = tmp_path / "test.sqlite3"
    store = Store(path)
    store.db.executescript("""
    CREATE TABLE broken (ref INTEGER REFERENCES settings(guild));
    INSERT INTO broken VALUES (500);
    """)
    store.db.close()
    with pytest.raises(ValueError, match="bütünlük"):
        asyncio.run(rehearse(path))
