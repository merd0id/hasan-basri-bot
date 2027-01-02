import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from database.store import Denied, Store
from services import club, feeds
from services import publishers as pub


@pytest.fixture
def request_data(monkeypatch):
    store = Store(":memory:")
    store.setup(1, 2, 3)
    feeds.install(store.db)
    role = MagicMock(id=7, managed=False, permissions=discord.Permissions.none())
    role.is_default.return_value = False
    role.__ge__.return_value = False
    member = Obj(
        id=4,
        bot=False,
        get_role=lambda rid: rid == 3,
        add_roles=AsyncMock(),
        display_name="Ece",
        display_avatar=Obj(url="https://example.org/avatar.png"),
    )
    channel = Obj(id=9, category_id=6, permissions_for=lambda _: discord.Permissions.all())
    g = Obj(
        id=1,
        channels=[],
        me=Obj(top_role=8),
        get_role=lambda _: role,
        get_channel=lambda _: channel,
        fetch_member=AsyncMock(return_value=member),
    )
    for k, v in [
        ("club_role:streamer", 7),
        ("club_role:notify", 7),
        ("club_room:" + club.ROOMS[0], 9),
        ("club_category", 6),
    ]:
        store.put(1, k, v)
    p = pub.parse("Kick", "Ece", "Oyun ve sohbet", "Cuma 21.00", "mor")
    p.update(uid="4", name="Ece", ticket="abc", status="Bekliyor")
    pub.save(store, 1, 4, p)
    monkeypatch.setenv("KICK_ACCESS_TOKEN", "test")
    monkeypatch.setattr(feeds, "resolve", AsyncMock(return_value=("Ece", "")))
    yield store, g, member
    store.db.close()


def test_accept_once(request_data):
    s, g, m = request_data
    asyncio.run(pub.review(s, g, 4, "abc", True))
    m.add_roles.assert_awaited_once_with(g.get_role(7), reason="Topluluk tercihi")
    assert s.get(1, "club_bind:kick:ece") == "4"
    assert s.db.execute("SELECT platform,target,channel,role FROM feeds").fetchone() == (
        "kick",
        "ece",
        9,
        7,
    )
    with pytest.raises(Denied):
        asyncio.run(pub.review(s, g, 4, "abc", True))
    card = pub.decorate(discord.Embed(), pub.get(s, 1, 4), m)
    assert card.thumbnail.url == m.display_avatar.url and card.fields[1].value == "Cuma 21.00"


def test_stale_and_denied(request_data):
    s, g, m = request_data
    with pytest.raises(Denied):
        asyncio.run(pub.review(s, g, 4, "old", True))
    m.get_role = lambda _: None
    with pytest.raises(Denied):
        asyncio.run(pub.review(s, g, 4, "abc", True))
    asyncio.run(pub.review(s, g, 4, "abc", False))
    assert pub.get(s, 1, 4)["status"] == "Reddedildi"
    m.add_roles.assert_not_awaited()
    assert not s.db.execute("SELECT 1 FROM feeds").fetchone()


def test_rollback(request_data):
    s, g, m = request_data
    m.add_roles.side_effect = Denied("izin")
    with pytest.raises(Denied):
        asyncio.run(pub.review(s, g, 4, "abc", True))
    assert pub.get(s, 1, 4)["status"] == "Bekliyor"
    assert not s.db.execute("SELECT 1 FROM feeds").fetchone()


@pytest.mark.parametrize("bad", ["@everyone", "https://example.org", "<@123>", "  "])
def test_card_input(bad):
    with pytest.raises(Denied):
        pub.parse("kick", "ece", bad, "Cuma", "mor")
