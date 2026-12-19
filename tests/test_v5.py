import asyncio
from collections import defaultdict
from time import time
from types import SimpleNamespace as Obj

import pytest
from aiohttp import web

from cogs.arcade import wardrobe_items
from database.store import Denied, Store
from services.inspection import inspect_guild
from services.member_colors import custom_colors, manage_color
from services.publishing import schedule


@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.db.close()


def test_schedule_series(store):
    ch = Obj(id=4, permissions_for=lambda me: Obj(view_channel=True, send_messages=True))
    g = Obj(id=1, owner_id=2, text_channels=[ch], me=None)
    due = int(time()) + 120
    data = {"channel": "4", "due": due, "body": "Lig", "lead": 15, "repeat": 4}
    schedule(store, g, "schedule", data)
    rows = store.db.execute(
        "SELECT announcement,starts FROM event_starts ORDER BY starts"
    ).fetchall()
    assert [r[1] for r in rows] == [due + 900 + i * 604800 for i in range(4)]
    schedule(store, g, "cancel", {"id": rows[1][0]})
    assert store.db.execute("SELECT count(*) FROM event_starts").fetchone()[0] == 3
    for invalid in [{"repeat": 5}, {"lead": True}, {"due": due + 20 * 86400}]:
        with pytest.raises(web.HTTPBadRequest):
            schedule(store, g, "schedule", data | invalid)


def test_palette_owner(store):
    registry = Obj(locks=defaultdict(asyncio.Lock))
    bot = Obj(store=store, allowed={1}, get_cog=lambda _: Obj(registry=registry))
    g = Obj(
        id=1, owner_id=2, get_role=lambda _: None, me=Obj(guild_permissions=Obj()), chunked=False
    )

    def run(actor, op, code):
        asyncio.run(manage_color(bot, g, actor, {"operation": op, "name": "Nar", "code": code}))

    with pytest.raises(Denied):
        run(3, "add", "#AB3456")
    run(2, "add", "#AB3456")
    run(2, "edit", "#AB3457")
    assert custom_colors(store, 1)["Nar"] == 0xAB3457
    store.put(1, "palette:Nar", 123)
    assert "Nar" in inspect_guild(bot, g)["stale"]
    run(2, "delete", "")
    assert not custom_colors(store, 1)


def test_free_themes(store):
    choices = wardrobe_items(store.db, 1, 2)
    assert "gece" in choices["theme"] and "lav" not in choices["theme"]
    assert choices["honor"] == ["-"]
