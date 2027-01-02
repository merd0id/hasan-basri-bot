import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock

import discord
import pytest

from database.store import Denied, Store
from services import club, feeds


@pytest.fixture
def setup():
    store = Store(":memory:")
    store.setup(1, 2, 3)
    role = MagicMock(id=5, managed=False, permissions=discord.Permissions.none())
    role.is_default.return_value = False
    role.__ge__.return_value = False
    member = Obj(
        bot=False,
        get_role=lambda rid: rid in (3, 5),
        add_roles=AsyncMock(),
        remove_roles=AsyncMock(),
    )
    guild = Obj(
        id=1,
        fetch_member=AsyncMock(return_value=member),
        get_role=lambda rid: role,
        channels=[],
        default_role=Obj(permissions=discord.Permissions.none()),
        me=Obj(top_role=9),
    )
    for code in ["guest", "game_Rust", "streamer", "live"]:
        store.put(1, "club_role:" + code, 5)
    yield store, guild, member, role
    store.db.close()


def test_timed_status(setup):
    store, g, m, _r = setup
    with pytest.raises(Denied):
        asyncio.run(club.change(store, g, 8, "guest"))
    asyncio.run(club.change(store, g, 8, "guest", 2))
    assert int(store.get(1, "club_until:8:guest")) > 0
    asyncio.run(club.expire(store, g))
    m.remove_roles.assert_not_awaited()
    store.put(1, "club_until:8:guest", 1)
    asyncio.run(club.expire(store, g))
    asyncio.run(club.expire(store, g))
    m.remove_roles.assert_awaited_once()
    assert not store.get(1, "club_until:8:guest")


def test_personal_access(setup):
    store, g, m, r = setup
    with pytest.raises(Denied):
        asyncio.run(club.change(store, g, 8, "streamer", personal=True))
    g.channels = [
        Obj(id=1, overwrites_for=lambda role: discord.PermissionOverwrite(view_channel=True))
    ]
    with pytest.raises(Denied):
        asyncio.run(club.change(store, g, 8, "game_Rust", personal=True))
    g.channels = []
    r.permissions = discord.Permissions(administrator=True)
    with pytest.raises(Denied):
        asyncio.run(club.change(store, g, 8, "game_Rust", personal=True))
    r.permissions = discord.Permissions.none()
    m.add_roles.assert_not_awaited()
    asyncio.run(club.change(store, g, 8, "game_Rust", personal=True))
    m.add_roles.assert_awaited_once()
    assert club.reserved(store, 1, 5)


def test_end_live(setup):
    store, g, m, _r = setup
    feeds.install(store.db)
    g.get_member = lambda uid: m
    for i, platform in enumerate(("kick", "twitch"), 1):
        store.db.execute("INSERT INTO feeds VALUES(?,1,?,'test','Test',22,0,'1')", (i, platform))
        store.put(1, f"club_bind:{platform}:test", 8)
        store.put(1, f"air:{platform}:test", "22:44")
    asyncio.run(club.sync_live(store, g))
    assert store.get(1, "club_air:8")
    store.db.execute("DELETE FROM feeds WHERE id=1")
    assert not store.get(1, "club_bind:kick:test")
    asyncio.run(club.sync_live(store, g))
    m.remove_roles.assert_not_awaited()
    store.put(1, "air:twitch:test", None)
    asyncio.run(club.sync_live(store, g))
    m.remove_roles.assert_awaited_once()


def test_kick(monkeypatch):
    monkeypatch.setenv("KICK_ACCESS_TOKEN", "example")
    assert feeds.parse_target("kick", "https://kick.com/Ornek") == "ornek"
    with pytest.raises(Denied):
        feeds.parse_target("kick", "https://kick.com.example.org/foo")


def test_hub_permissions_and_retry(setup):
    store, g, _, publisher = setup
    partner = MagicMock(id=6, managed=False, permissions=discord.Permissions.none())
    partner.__ge__.return_value = False
    partner.is_default.return_value = False
    member = MagicMock(id=3)
    member.is_default.return_value = False
    store.put(1, "club_role:creator", 6)
    g.get_role = {3: member, 5: publisher, 6: partner}.get
    g.me = MagicMock(top_role=9)
    g.default_role = MagicMock()
    rooms = {}
    g.get_channel = rooms.get

    async def add(name, **kw):
        cid = len(rooms) + 100
        rooms[cid] = Obj(id=cid, name=name, rules=kw["overwrites"])
        return rooms[cid]

    g.create_category = g.create_text_channel = g.create_voice_channel = add
    asyncio.run(club.hub(store, g))
    asyncio.run(club.hub(store, g))
    assert len(rooms) == 8
    assert rooms[101].rules[member].send_messages is False
    assert rooms[106].rules[member].speak is False
    assert rooms[106].rules[publisher].speak
    assert member not in rooms[107].rules
    assert rooms[107].rules[g.default_role].view_channel is False
    assert rooms[107].rules[partner].view_channel


def test_stream_closes_original_card_only_after_confirmed_end():
    from cogs.streams import Streams

    store = Store(":memory:")
    try:
        feeds.install(store.db)
        message = Obj(author=Obj(id=14), embeds=[discord.Embed(title="Oyun")], edit=AsyncMock())
        channel = Obj(fetch_message=AsyncMock(return_value=message))
        bot = Obj(
            store=store, user=Obj(id=14), get_guild=lambda gid: Obj(get_channel=lambda cid: channel)
        )
        streams = Streams(bot)
        row = (10, 1, "kick", "oyun", "Oyun", 33, 0, "old")
        store.put(1, "air:kick:oyun", "33:99")
        asyncio.run(streams.stream(row, None))
        assert store.get(1, "air:kick:oyun") == "33:99"
        asyncio.run(streams.stream(row, {}))
        asyncio.run(streams.stream(row, {}))
        channel.fetch_message.assert_awaited_once_with(99)
        message.edit.assert_awaited_once()
        assert "sona erdi" in message.embeds[0].author.name
        assert not store.get(1, "air:kick:oyun")
    finally:
        store.db.close()
