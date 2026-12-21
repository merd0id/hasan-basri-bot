import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import discord
import pytest

from cogs.automation import Automation
from cogs.events import Events
from core.bot import create_bot
from database.store import Denied, Store


@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.db.close()


def forbidden():
    return discord.Forbidden(Obj(status=403, reason="Forbidden"), "Missing Access")


def giveaway(store):
    with store.db:
        store.db.execute("INSERT INTO giveaways VALUES(1,5,3,'prize',unixepoch()-1,1,0,0,0,NULL)")
        store.db.execute("INSERT INTO entries VALUES(5,7)")


@pytest.mark.parametrize("where", ["fetch", "edit"])
def test_forbidden_giveaway_is_archived_once(store, where):
    async def run():
        cog = Events(create_bot(store, {1}))
        giveaway(store)
        message = Obj(edit=AsyncMock(side_effect=forbidden()))
        channel = Obj(get_partial_message=lambda mid: message)
        g = Obj(
            id=1,
            chunked=False,
            get_channel_or_thread=lambda cid: None if where == "fetch" else channel,
            fetch_channel=AsyncMock(side_effect=forbidden()),
        )
        with patch("cogs.events.audit_event", AsyncMock()) as audit:
            await cog.finish(g, 5)
            await cog.finish(g, 5)
        assert audit.await_count == 1
        assert "izinlerini kontrol et" in audit.await_args.args[2]
        assert not store.db.execute("SELECT 1 FROM giveaways").fetchone()
        assert store.db.execute("SELECT winners FROM draw_archive").fetchone() == ("[7]",)

    asyncio.run(run())


def test_transient_giveaway_error_retries(store):
    async def run():
        cog = Events(create_bot(store, {1}))
        giveaway(store)
        error = discord.HTTPException(Obj(status=503, reason="Unavailable"), "busy")
        channel = Obj(get_partial_message=lambda mid: Obj(edit=AsyncMock(side_effect=error)))
        g = Obj(id=1, chunked=False, get_channel_or_thread=lambda cid: channel)
        with pytest.raises(discord.HTTPException):
            await cog.finish(g, 5)
        assert store.db.execute("SELECT 1 FROM giveaways").fetchone()

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["denied", "forbidden"])
def test_blocked_timed_role_retries_hourly(store, monkeypatch, failure):
    async def run():
        cog = Automation(create_bot(store, {1}))

        def validate(*args):
            if failure == "denied":
                raise Denied("Rol botun üstünde.")

        monkeypatch.setattr("cogs.automation.validate", validate)
        m = Obj(get_role=lambda rid: rid, remove_roles=AsyncMock(side_effect=forbidden()))
        g = Obj(id=1, get_member=lambda uid: m, get_role=lambda rid: rid)
        with store.db:
            store.db.execute("INSERT INTO timed_roles VALUES(1,3,5,0)")
        await cog.expire(g)
        await cog.expire(g)
        assert m.remove_roles.await_count == (failure == "forbidden")
        left = store.db.execute("SELECT expires-unixepoch() FROM timed_roles").fetchone()[0]
        assert 3500 < left <= 3600

    asyncio.run(run())
