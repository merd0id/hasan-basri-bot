import asyncio
from collections import defaultdict
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from database import systems
from database.store import Denied, Store
from services import club, role_order
from services.member_colors import apply_color, keep_visible


class Role:
    def __init__(self, rid, position, color=0, permissions=0):
        self.id, self.position, self.name = rid, position, str(rid)
        self.colour = discord.Colour(color)
        self.permissions = discord.Permissions(permissions)
        self.managed = self.hoist = False
        self.edit = AsyncMock()

    def is_default(self):
        return self.position == 0

    def __lt__(self, other):
        return (self.position, -self.id) < (other.position, -other.id)

    def __gt__(self, other):
        return other < self

    def __ge__(self, other):
        return not self < other


MOD, MEMBER, TRIAL, GAME, BLUE, RED, SOLD, STREAMER, LIVE, BOT = range(11, 21)
KICK = discord.Permissions(kick_members=True).value


@pytest.fixture
def server():
    store = Store(":memory:")
    systems.install(store.db)
    store.setup(1, MOD, MEMBER)
    for key, rid in {
        "palette:Mavi": BLUE,
        "palette:Yakut": RED,
        "club_role:streamer": STREAMER,
        "club_role:live": LIVE,
    }.items():
        store.put(1, key, rid)
    with store.db:
        store.db.execute(
            "INSERT INTO shop_items(guild,name,kind,price,role,days) VALUES(1,'Gece','color',5,?,0)",
            (SOLD,),
        )
    order = [1, BLUE, LIVE, SOLD, RED, MEMBER, STREAMER, GAME, TRIAL, MOD, BOT]
    colored = {BLUE, LIVE, SOLD, RED, STREAMER, GAME, TRIAL, MOD}
    roles = {
        rid: Role(rid, i, 0x112233 if rid in colored else 0, KICK if rid in (TRIAL, MOD) else 0)
        for i, rid in enumerate(order)
    }
    g = Obj(
        id=1,
        owner_id=99,
        channels=[],
        roles=list(roles.values()),
        get_role=roles.get,
        me=Obj(top_role=roles[BOT], guild_permissions=Obj(manage_roles=True)),
    )

    async def move(positions, reason):
        for role, position in positions.items():
            role.position = position

    g.edit_role_positions = AsyncMock(side_effect=move)
    cog = Obj(registry=Obj(locks=defaultdict(asyncio.Lock)))
    cog.bot = Obj(store=store, get_cog=lambda name: cog)
    yield cog, g, roles
    store.db.close()


def ids(g):
    return [r.id for r in sorted(g.roles)]


def test_arrange_order(server):
    cog, g, _ = server
    view = role_order.overview(cog.bot, g)
    assert not view["ready"] and not view["warning"]
    asyncio.run(role_order.arrange(cog.bot, g, view["stamp"]))
    assert ids(g) == [1, STREAMER, LIVE, SOLD, MEMBER, GAME, BLUE, RED, TRIAL, MOD, BOT]
    moved = g.edit_role_positions.await_args.args[0]
    assert {r.id for r in moved}.isdisjoint({1, TRIAL, MOD, BOT})
    view = role_order.overview(cog.bot, g)
    assert view["ready"]
    with pytest.raises(Denied):
        asyncio.run(role_order.arrange(cog.bot, g, view["stamp"]))


def test_arrange_rejects_stale_preview(server):
    cog, g, roles = server
    token = role_order.overview(cog.bot, g)["stamp"]
    roles[GAME].position, roles[TRIAL].position = roles[TRIAL].position, roles[GAME].position
    with pytest.raises(Denied):
        asyncio.run(role_order.arrange(cog.bot, g, token))
    g.edit_role_positions.assert_not_awaited()


def test_arrange_equal_positions(server):
    cog, g, roles = server
    roles[LIVE].position = roles[BLUE].position
    asyncio.run(role_order.arrange(cog.bot, g, role_order.overview(cog.bot, g)["stamp"]))
    assert role_order.overview(cog.bot, g)["ready"]
    assert ids(g)[-2:] == [MOD, BOT]


def test_powerful_status_role_stays(server):
    cog, g, roles = server
    roles[STREAMER].permissions = discord.Permissions(KICK)
    asyncio.run(role_order.arrange(cog.bot, g, role_order.overview(cog.bot, g)["stamp"]))
    # Yetki almış statü rolü taşınmaz ve üye renkleri onun altında kalır.
    order = ids(g)
    assert order.index(MEMBER) < order.index(BLUE) < order.index(STREAMER) < order.index(GAME)


def test_colored_member_role_warns(server):
    cog, g, roles = server
    roles[MEMBER].colour = discord.Colour(0x888888)
    assert "renkli" in role_order.overview(cog.bot, g)["warning"]
    cog.bot.store.setup(1, 500, 501)
    assert "problem" in role_order.overview(cog.bot, g)


def user_with(g, roles, *held):
    mine = [roles[r] for r in held]
    return Obj(
        bot=False,
        guild=g,
        roles=mine,
        get_role=lambda rid: next((r for r in mine if r.id == rid), None),
        add_roles=AsyncMock(),
        remove_roles=AsyncMock(),
    )


def test_color_beats_status_but_not_staff(server):
    cog, g, roles = server
    g.fetch_member = AsyncMock(return_value=user_with(g, roles, MEMBER, STREAMER))
    assert asyncio.run(apply_color(cog, g, 7, "Mavi")) is None
    roles[BLUE].edit.assert_awaited_once()
    assert roles[BLUE].edit.await_args.kwargs["position"] == roles[STREAMER].position
    roles[BLUE].edit.reset_mock()
    g.fetch_member.return_value = user_with(g, roles, MEMBER, TRIAL)
    assert asyncio.run(apply_color(cog, g, 7, "Mavi")) is roles[TRIAL]
    roles[BLUE].edit.assert_not_awaited()


def test_new_role_keeps_choice(server):
    cog, g, roles = server
    asyncio.run(keep_visible(cog, user_with(g, roles, MEMBER, BLUE, GAME)))
    assert roles[BLUE].edit.await_args.kwargs["position"] == roles[GAME].position
    roles[BLUE].edit.reset_mock()
    # Renk seçmeyen, rengi zaten üstte olan ve yetkili rolü alan üyede sıra değişmez.
    for held in ((MEMBER, GAME), (MEMBER, LIVE, RED), (MEMBER, BLUE, TRIAL)):
        asyncio.run(keep_visible(cog, user_with(g, roles, *held)))
    for role in roles.values():
        role.edit.assert_not_awaited()


def test_status_style(server):
    cog, g, roles = server
    store = cog.bot.store
    asyncio.run(club.style(store, g, "streamer", "#123456", True))
    sent = roles[STREAMER].edit.await_args.kwargs
    assert sent["colour"].value == 0x123456 and sent["hoist"] is True
    asyncio.run(club.style(store, g, "streamer", "", False))
    assert roles[STREAMER].edit.await_args.kwargs["colour"].value == 0
    for code, color in (("game_Rust", "#123456"), ("streamer", "kırmızı"), ("partner", "#123456")):
        with pytest.raises(Denied):
            asyncio.run(club.style(store, g, code, color, False))


def test_new_status_role_has_color(server):
    cog, g, _ = server
    g.create_role = AsyncMock(return_value=Obj(id=50))
    asyncio.run(club.create(cog.bot.store, g, "partner"))
    assert g.create_role.await_args.kwargs["colour"].value == club.COLORS["partner"]
    asyncio.run(club.create(cog.bot.store, g, "game_Rust"))
    assert g.create_role.await_args.kwargs["colour"].value == 0
