import asyncio
import json
import time
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

from cogs.arcade import game_view
from cogs.controls import conditions, current_room
from cogs.guard import violation
from cogs.hub import Panel
from core.bot import create_bot
from database.modules import balance, draw, enter, transfer
from database.release import activity_reward, archive, prune, purchase, reroll
from database.store import Denied, Store
from deploy.preflight import check
from services.games import play
from services.ranking import Ranking


@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.db.close()


def test_atomic_inventory(store):
    db = store.db
    balance(db, 1, 2, True)
    balance(db, 1, 3, True)
    transfer(db, 1, 3, 2, 50)
    purchase(db, 1, 2, "kutup", 50)
    with pytest.raises(Denied):
        purchase(db, 1, 2, "kutup", 50)
    assert balance(db, 1, 2)[0] == 50
    assert db.execute("SELECT sum(delta) FROM ledger WHERE user=2").fetchone() == (50,)
    assert db.execute("SELECT sum(delta) FROM ledger WHERE user=3").fetchone() == (0,)
    with pytest.raises(Denied):
        purchase(db, 2, 2, "lav", 75)


def test_activity_is_capped(store):
    db = store.db
    for xp in (50, 50, 500, 25000, 50000):
        activity_reward(db, 1, 1, "2026-01-01", xp)
    assert balance(db, 1, 1)[0] == 50
    activity_reward(db, 1, 1, "2026-01-02", 100)
    assert balance(db, 1, 1)[0] == 52
    assert balance(db, 2, 1)[0] == 0


def test_archive(store):
    db = store.db
    db.execute("INSERT INTO giveaways VALUES(1,2,3,'test',unixepoch()+3600,1,0,0,0,NULL)")
    for uid in range(1, 4):
        enter(db, 1, 2, uid, set(), 0)
    winners = draw(db, 1, 2)
    archive(db, 1, 2, 3, "test", winners)
    assert not db.execute("SELECT * FROM entries").fetchall()
    with pytest.raises(Denied):
        reroll(db, 2, 2, lambda u: True)
    assert len({*winners, reroll(db, 1, 2, bool), reroll(db, 1, 2, bool)}) == 3
    with pytest.raises(Denied):
        reroll(db, 1, 2, bool)
    db.execute("UPDATE draw_archive SET created=0")
    prune(db)
    assert not db.execute("SELECT * FROM draw_archive").fetchall()


def test_draw_conditions(store):
    Ranking(store)
    i = Obj(guild_id=1, message=Obj(id=5), user=Obj(name="abc", id=4, joined_at=None))
    store.put(1, "rules:5", json.dumps(["ab", 1, 0, 0]))
    with pytest.raises(Denied):
        conditions(store, i)
    store.put(1, "rules:5", json.dumps(["AB", 0, 0, 0]))
    conditions(store, i)
    store.put(1, "rules:5", json.dumps(["AB", 0, 1, 0]))
    with pytest.raises(Denied):
        conditions(store, i)


def test_controls(store):
    async def run():
        bot = create_bot(store, {1})
        await bot.load_modules()
        assert max(len(r["components"]) for r in Panel().to_components()) <= 5
        i = Obj(
            guild=Obj(id=1),
            guild_id=1,
            client=bot,
            user=Obj(id=3, voice=Obj(channel=Obj(id=7))),
            response=AsyncMock(),
        )
        with pytest.raises(Denied):
            current_room(i)
        store.put(1, "room:7", 3)
        assert current_room(i).id == 7
        balance(store.db, 1, 3, True)
        play(store.db, 1, 3, "mayın")
        view = game_view(store.db, i)
        assert len(view.children) == 25
        await view.children[0].callback(i)
        i.response.edit_message.assert_awaited_once()
        with pytest.raises(Denied):
            await view.children[0].callback(i)

    asyncio.run(run())


def test_shield():
    from collections import deque

    assert violation(deque(), time.monotonic(), "hi", 2, 2) == "Toplu etiket"
    h = deque()
    assert violation(h, 0, "test", 0, 5, 2) is None
    assert violation(h, 2, "test", 0, 5, 2) == "Tekrarlanan mesaj"


def test_preflight_never_changes_source(tmp_path):
    p = tmp_path / "production.sqlite3"
    store = Store(p)
    store.setup(1, 2, 3)
    store.db.execute("DROP TABLE ledger")
    store.db.close()
    before = p.read_bytes()
    asyncio.run(check(p))
    assert before == p.read_bytes()


def test_ticket_rating(store):
    async def run():
        bot = create_bot(store, {1})
        await bot.load_modules()
        i = Obj(
            guild=Obj(id=1),
            guild_id=1,
            user=Obj(id=9),
            client=bot,
            response=Obj(is_done=lambda: False, send_message=AsyncMock()),
        )
        cog = bot.get_cog("Events")
        with store.db:
            store.db.execute("INSERT INTO support_history VALUES(1,7,9,3,'test',unixepoch(),NULL)")
        await cog.rate.callback(cog, i, 5)
        with pytest.raises(Denied):
            await cog.rate.callback(cog, i, 1)
        assert store.db.execute("SELECT rating FROM support_history").fetchone() == (5,)

    asyncio.run(run())


def test_guard_emergency(store, monkeypatch):
    from cogs import safety

    async def run():
        bot = Obj(allowed={1}, store=store, user=Obj(id=88))
        handler = safety.Safety(bot)
        g = Obj(id=1, owner_id=9, get_member=lambda uid: None)
        entry = Obj(guild=g, action=Obj(name="channel_delete"), target=Obj(id=14), user_id=9)
        store.put(1, "limit:kanal", 2)
        store.put(1, "auto_emergency", 1)
        monkeypatch.setattr(safety, "audit_event", AsyncMock())
        for uid in (9, 9, 88, 88, 10):
            entry.user_id = uid
            await handler.on_audit_log_entry_create(entry)
        assert not store.get(1, "emergency")
        await handler.on_audit_log_entry_create(entry)
        assert store.get(1, "emergency") == "1"

    asyncio.run(run())


def test_release_heartbeat(store):
    async def run():
        bot = create_bot(store, {1})
        bot.tree.sync = AsyncMock(return_value=[])
        with pytest.raises(RuntimeError):
            await bot.setup_hook()
        assert not bot.synced

    asyncio.run(run())


def test_storage_threshold(store, monkeypatch):
    from cogs import automation

    async def run():
        bot = create_bot(store, {1})
        c = automation.Automation(bot)
        sent = AsyncMock()
        monkeypatch.setattr(automation, "audit_event", sent)
        for n in (14, 70, 79, 80, 90, 95, 12):
            monkeypatch.setattr(
                automation.shutil,
                "disk_usage",
                lambda _, n=n: Obj(total=100 * 1024**3, used=n * 1024**3, free=(100 - n) * 1024**3),
            )
            await c.storage(Obj(id=1))
        assert sent.await_count == 4
        assert store.get(1, "disk_alert") == "0"

    asyncio.run(run())


def test_birthday_picture():
    from PIL import Image

    from services.cards import birthday_card

    with Image.open(birthday_card("İrem Çığ Şule")) as pic:
        assert pic.size == (900, 320)
