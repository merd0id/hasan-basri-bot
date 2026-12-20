import asyncio
from datetime import datetime
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from cogs.guard import Guard
from core import log_cache, log_center
from core.log_buttons import Action, Reason
from database import logbook
from database.store import Denied, Store


@pytest.fixture
def env(tmp_path, monkeypatch):
    path = tmp_path / "test.sqlite"
    store = Store(path)
    channel = Mock(spec=discord.TextChannel)
    channel.id = 30
    channel.is_nsfw.return_value = False
    guild = Obj(
        id=1, owner_id=42, unavailable=False, get_channel=lambda cid: channel if cid == 30 else None
    )
    bot = Obj(
        store=store,
        intents=Obj(message_content=True),
        allowed={1},
        guilds=[guild],
        get_guild=lambda _: guild,
        get_cog=lambda _: None,
    )
    target = Obj(
        id=99,
        send=AsyncMock(return_value=Obj(id=404)),
        permissions_for=lambda user: discord.Permissions.all(),
    )
    for mod in ("core.audit", "core.log_cache", "core.log_center"):
        monkeypatch.setattr(mod + ".destination", lambda *args: (target, "ok"))
    for key in ("log_cache", "log_preview"):
        store.put(1, key, 1)
    msg = Obj(
        id=55,
        guild=guild,
        author=Obj(id=42, bot=False),
        channel=channel,
        content="merhaba parola=örnek",
    )
    yield bot, guild, target, msg, path
    bot.store.db.close()


def test_restart_edit_delete(env):
    bot, _g, target, msg, path = env

    async def run():
        guard = Guard(bot)
        guard.content_guard.check = AsyncMock(return_value=True)
        await guard.on_message(msg)
        bot.store.db.close()
        bot.store = Store(path)
        p = Obj(
            guild_id=1,
            channel_id=30,
            message_id=55,
            cached_message=None,
            message=msg,
            data={"content": "yeni", "edited_timestamp": "now"},
        )
        await guard.on_raw_message_edit(p)
        card = target.send.await_args.kwargs["embed"].to_dict()
        assert "örnek" not in str(card) and "gizli" in str(card) and "```diff" in str(card)
        bot.store.db.close()
        bot.store = Store(path)
        target.send.return_value = Obj(id=405)
        await guard.on_raw_message_delete(p)
        kwargs = target.send.await_args.kwargs
        assert kwargs["embed"].fields[0].value == "```\nyeni\n```"
        assert len(kwargs["view"].children) <= 5
        rows = logbook.search(bot.store.db, 1, {"message": 99}, subject=42, query="yeni", source=30)
        assert [row[3] for row in rows] == [405, 404]
        assert not logbook.search(bot.store.db, 2, {"message": 99})
        assert not logbook.search(bot.store.db, 1, {"message": 98})
        assert not logbook.search(bot.store.db, 1, {"message": 99}, actor=40)

    asyncio.run(run())


@pytest.mark.parametrize(
    "key,value",
    [
        ("log_cache", 0),
        ("log_preview", 0),
        ("mute:message:30", 1),
        ("log:message", 0),
        ("log_preview_nsfw", 0),
    ],
)
def test_forget(env, key, value):
    bot, g, _target, msg, _ = env
    msg.channel.is_nsfw.return_value = True
    log_cache.remember(bot, g, msg, "secret", 55, 30)
    assert not logbook.versions(bot.store.db, 1, 30, 55)
    bot.store.put(1, "log_preview_nsfw", 1)
    log_cache.remember(bot, g, msg, "allowed", 55, 30)
    assert log_cache.history(bot, g, 30, 55)
    bot.store.put(1, key, value)
    assert not logbook.versions(bot.store.db, 1, 30, 55)


def test_capacity_and_expiry(env, monkeypatch):
    bot, *_ = env
    db = bot.store.db
    monkeypatch.setattr(logbook, "LIMIT", 2)
    for text in ("a", "b", "c", "c"):
        logbook.save(db, 1, 3, 4, 5, text, False)
    assert [r[1] for r in logbook.versions(db, 1, 3, 4)] == ["c", "b"]
    db.execute("UPDATE log_body SET created=1")
    assert not logbook.versions(db, 1, 3, 4)
    logbook.cleanup(db)
    assert not db.execute("SELECT 1 FROM log_body").fetchone()


def test_daily_once(env):
    bot, _g, target, *_ = env

    async def run():
        bot.store.put(1, "log_hour", 21)
        for hour in (20, 21, 21, 22):
            await log_center.tick(bot, datetime(2026, 12, 20, hour, tzinfo=logbook.TR))
        target.send.assert_awaited_once()
        assert "19.12.2026" in target.send.await_args.kwargs["embed"].title

    asyncio.run(run())


def test_pages_and_access(env):
    bot, g, target, *_ = env

    async def run():
        i = Obj(user=Obj(id=42), guild=g, guild_id=1, client=bot)
        for n in range(7):
            bot.store.db.execute(
                "INSERT INTO audit_index(guild,kind,channel,message) VALUES(1,'message',99,?)", (n,)
            )
        v = log_center.Results({"query": None})
        assert len(v.card(i).fields) == 5 and not v.next.disabled
        v.page = 1
        assert len(v.card(i).fields) == 2 and v.next.disabled
        target.permissions_for = lambda _: discord.Permissions.none()
        assert not v.card(i).fields
        i.user.id = 88
        with pytest.raises(Denied):
            v.card(i)
        assert Action("undo", 42, 9).item.custom_id == "hb:log:undo:42:9:0"
        assert Reason("uyarısil", 42, 9).case == 9

    asyncio.run(run())
