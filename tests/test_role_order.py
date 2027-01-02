import asyncio
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import discord
import pytest

from database import systems
from database.store import Denied, Store
from services import (
    auto_colors,
    club,
    panel_history,
    role_links,
    role_looks,
    role_order,
    shop,
    systems_panel,
)
from services.member_colors import apply_color, drop_boost, keep_visible, locks, set_lock


class Role:
    def __init__(self, rid, position, color=0, permissions=0):
        self.id, self.position, self.name = rid, position, str(rid)
        self.colour = discord.Colour(color)
        self.permissions = discord.Permissions(permissions)
        self.managed = self.hoist = False
        self.members = []
        self.secondary_colour = self.tertiary_colour = None
        self.edit = AsyncMock(side_effect=self.change)

    async def change(self, **fields):
        self.colour = fields.get("colour", self.colour)
        self.secondary_colour = fields.get("secondary_color", self.secondary_colour)
        self.hoist = fields.get("hoist", self.hoist)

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
        features=[],
        roles=list(roles.values()),
        default_role=roles[1],
        chunked=True,
        get_role=roles.get,
        me=Obj(top_role=roles[BOT], guild_permissions=Obj(manage_roles=True)),
    )

    async def move(positions, reason):
        for role, position in positions.items():
            role.position = position

    g.edit_role_positions = AsyncMock(side_effect=move)
    cog = Obj(registry=Obj(locks=defaultdict(asyncio.Lock)))
    cog.bot = Obj(store=store, get_cog=lambda name: cog, allowed={1})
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


# Discord, botun kendi sırasına veya üstüne rol taşınmasını reddeder.
# Kullanan: test_arrange_stays_below_bot, test_arrange_without_room.
def strict(g, roles):
    async def move(positions, reason):
        top = roles[BOT].position
        if any(r.position >= top or spot >= top for r, spot in positions.items()):
            raise discord.Forbidden(Obj(status=403, reason=""), {"code": 50013, "message": ""})
        for role, spot in positions.items():
            role.position = spot

    g.edit_role_positions = AsyncMock(side_effect=move)


def test_arrange_stays_below_bot(server):
    cog, g, roles = server
    strict(g, roles)
    # Yeni roller Discord'da aynı sırada birikir, botun sırası rol sayısından küçük kalır.
    spots = {BLUE: 1, LIVE: 1, SOLD: 1, RED: 2, MEMBER: 3, STREAMER: 3, GAME: 4}
    for rid, spot in {**spots, TRIAL: 5, MOD: 6, BOT: 7}.items():
        roles[rid].position = spot
    view = role_order.overview(cog.bot, g)
    asyncio.run(role_order.arrange(cog.bot, g, view["stamp"]))
    assert role_order.overview(cog.bot, g)["ready"]
    order = ids(g)
    assert max(map(order.index, (STREAMER, LIVE, SOLD))) < order.index(MEMBER)
    assert order.index(GAME) < min(map(order.index, (BLUE, RED)))
    assert order[-3:] == [TRIAL, MOD, BOT]


def test_arrange_without_room(server):
    cog, g, roles = server
    strict(g, roles)
    for rid in roles:
        roles[rid].position = min(roles[rid].position, 1)
    roles[MEMBER].position, roles[MOD].position, roles[BOT].position = 2, 3, 4
    with pytest.raises(Denied, match="yer kalmadı"):
        asyncio.run(role_order.arrange(cog.bot, g, role_order.overview(cog.bot, g)["stamp"]))
    g.edit_role_positions.assert_not_awaited()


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
        id=7,
        premium_since=None,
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
    store, role = cog.bot.store, roles[STREAMER]
    asyncio.run(role_looks.style(store, g, "streamer", "#123456", True))
    assert role_looks.hexes(role) == ["#123456", ""] and role.hoist
    with pytest.raises(Denied):
        asyncio.run(role_looks.style(store, g, "streamer", "#123456", True, "#654321"))
    g.features.append("ENHANCED_ROLE_COLORS")
    asyncio.run(role_looks.style(store, g, "streamer", "#123456", True, "#654321"))
    assert role_looks.hexes(role) == ["#123456", "#654321"]
    asyncio.run(role_looks.style(store, g, "streamer", "", False))
    assert role_looks.hexes(role) == ["", ""]
    for code, color in (("game_Rust", "#123456"), ("streamer", "kırmızı"), ("partner", "#123456")):
        with pytest.raises(Denied):
            asyncio.run(role_looks.style(store, g, code, color, False))


def test_discord_clears_old_gradient():
    """discord.py secondary_colour=None değerini yok sayar. İsteğin gerçekten null gittiğini sına."""
    http = Obj(edit_role=AsyncMock(return_value={"id": 5, "name": "a", "permissions": 0}))
    role = discord.Role.__new__(discord.Role)
    role.guild, role.id, role._state = Obj(id=1), 5, Obj(http=http)
    with patch.object(discord.role, "Role"):
        asyncio.run(role.edit(**role_looks.paint(Obj(features=[]), 0x112233)))
    assert http.edit_role.await_args.kwargs["colors"] == {
        "primary_color": 0x112233,
        "secondary_color": None,
        "tertiary_color": None,
    }


def test_theme_and_undo(server):
    cog, g, _ = server
    bot = cog.bot
    data = {"action": "systemsSave", "op": "clubTheme", "theme": "pastel", "blend": False}
    before = panel_history.read(bot, g, data)
    assert "2 rol" in asyncio.run(systems_panel.update(bot, g, data))
    after = panel_history.read(bot, g, data)
    assert after["looks"]["streamer"] == ["#c9b1ff", ""] and before != after
    assert [str(STREAMER), "#112233", "#c9b1ff"] in panel_history.compare(
        bot, g, data, before, after
    )
    asyncio.run(systems_panel.update(bot, g, {"op": "clubTheme", **before}))
    assert panel_history.read(bot, g, data) == before
    for bad in ({"theme": "yok", "blend": False}, {"theme": "neon", "blend": True}, {"looks": []}):
        with pytest.raises(Denied):
            asyncio.run(systems_panel.update(bot, g, {"op": "clubTheme", **bad}))


def test_labels_follow_discord_names(server):
    cog, g, roles = server
    store = cog.bot.store
    roles[STREAMER].name = "∮ Yayıncı"
    tints = {row[0]: row[1] for row in role_looks.overview(store, g)["tints"]}
    assert tints["streamer"] == "∮ Yayıncı"
    assert club.label(store, g, "partner") == "Partner"
    data = {"action": "systemsSave", "op": "clubTheme", "theme": "neon", "blend": False}
    before = panel_history.read(cog.bot, g, data)
    summary = asyncio.run(
        systems_panel.update(
            cog.bot,
            g,
            {
                "op": "clubStyle",
                "code": "streamer",
                "main": "#010203",
                "second": "",
                "hoist": False,
            },
        )
    )
    assert summary == "∮ Yayıncı • #010203"
    after = panel_history.read(cog.bot, g, data)
    assert panel_history.compare(cog.bot, g, data, before, after)[0][0] == "∮ Yayıncı"


def holder(*held):
    user = Obj(bot=False, held=set(held), fail=False)
    user.get_role = lambda rid: rid in user.held

    async def add(role, reason):
        if user.fail:
            raise discord.HTTPException(Obj(status=500, reason=""), "")
        user.held.add(role.id)

    async def remove(role, reason):
        user.held.discard(role.id)

    user.add_roles, user.remove_roles = add, remove
    return user


def test_link_own_role(server):
    cog, g, roles = server
    bot, store = cog.bot, cog.bot.store
    basic = discord.Permissions(send_messages=True, view_channel=True)
    # Elle açılan rol @everyone izinlerinin kopyasını taşır.
    roles[1].permissions = roles[GAME].permissions = basic
    first, second = holder(STREAMER), holder(STREAMER, GAME)
    roles[STREAMER].members = [first, second]
    old_rule = discord.PermissionOverwrite(view_channel=True, send_messages=True)
    rules = {STREAMER: old_rule}
    room = Obj(id=500, overwrites_for=lambda r: rules.get(r.id, discord.PermissionOverwrite()))

    async def allow(role, overwrite, reason=None):
        rules[role.id] = overwrite

    room.set_permissions = allow
    club_room = Obj(
        id=501,
        overwrites_for=lambda r: discord.PermissionOverwrite(
            view_channel=True if r.id == GAME else None
        ),
    )
    g.channels = [room, club_room]
    g.get_channel = {500: room}.get
    store.put(1, "club_room:klipler", 500)
    data = {
        "action": "systemsSave",
        "op": "clubLink",
        "links": {"streamer": str(GAME)},
        "move": True,
    }
    before = panel_history.read(bot, g, data)
    summary = asyncio.run(systems_panel.update(bot, g, data))
    assert summary == "Rol eşleştirme • 1 statü • 1 üyeye verildi"
    assert first.held == second.held == {STREAMER, GAME}
    assert rules[GAME] == old_rule
    assert club.role_for(store, g, "streamer") is roles[GAME]
    # Bağlanan rolün kendi kanalına erişimi sonraki işlemleri engellemez.
    club.check(store, g, roles[GAME], "streamer")
    with pytest.raises(Denied):
        club.check(store, g, roles[GAME], "partner")
    assert roles[GAME] in role_order.plan(bot, g)[2][2]
    after = panel_history.read(bot, g, data)
    assert panel_history.compare(bot, g, data, before, after) == [
        ["Yayıncı", str(STREAMER), str(GAME)]
    ]
    third = holder(GAME)
    roles[GAME].members = [third]
    asyncio.run(systems_panel.update(bot, g, {"op": "clubLink", **before}))
    assert panel_history.read(bot, g, data) == before
    assert third.held == {GAME}


def test_link_rolls_back(server):
    cog, g, roles = server
    first, second = holder(STREAMER), holder(STREAMER)
    second.fail = True
    roles[STREAMER].members = [first, second]
    g.get_channel = lambda cid: None
    store = cog.bot.store
    with pytest.raises(discord.HTTPException):
        asyncio.run(role_links.link(store, g, {"streamer": str(GAME)}, True))
    assert first.held == {STREAMER}
    assert club.role_for(store, g, "streamer") is roles[STREAMER]
    roles[STREAMER].members = [holder(STREAMER) for _ in range(role_links.MOVE + 1)]
    with pytest.raises(Denied):
        asyncio.run(role_links.link(store, g, {"streamer": str(GAME)}, True))
    g.chunked = False
    with pytest.raises(Denied):
        asyncio.run(role_links.link(store, g, {"streamer": str(GAME)}, True))
    assert asyncio.run(role_links.link(store, g, {"streamer": str(GAME)}, False)) == (1, 0)


def test_link_rejects_unsafe_roles(server):
    cog, g, _roles = server
    store = cog.bot.store
    g.get_channel = lambda cid: None
    for bad in (
        {"partner": str(MOD)},
        {"partner": str(MEMBER)},
        {"partner": str(TRIAL)},
        {"partner": str(BOT)},
        {"partner": str(BLUE)},
        {"partner": str(SOLD)},
        {"partner": str(STREAMER)},
        {"partner": str(GAME), "honor": str(GAME)},
        {"partner": "1"},
        {"partner": "999"},
        {"partner": 14},
        {"game_Rust": str(GAME)},
        {"streamer": str(STREAMER)},
        {},
        None,
    ):
        with pytest.raises(Denied):
            asyncio.run(role_links.link(store, g, bad, False))
    store.put(1, f"reward:{GAME}", "seviye:5")
    with pytest.raises(Denied):
        asyncio.run(role_links.link(store, g, {"partner": str(GAME)}, False))
    store.put(1, f"reward:{GAME}", None)
    g.channels = [
        Obj(id=7, overwrites_for=lambda r: discord.PermissionOverwrite(manage_messages=True))
    ]
    with pytest.raises(Denied):
        asyncio.run(role_links.link(store, g, {"partner": str(GAME)}, False))
    g.channels = []
    store.put(1, "club_air:8", 1)
    with pytest.raises(Denied):
        asyncio.run(role_links.link(store, g, {"live": str(GAME)}, False))
    # İki statü tek kayıtta rol değiştirebilir.
    store.put(1, "club_air:8", None)
    swap = {"streamer": str(LIVE), "live": str(STREAMER)}
    assert asyncio.run(role_links.link(store, g, swap, False)) == (2, 0)
    assert asyncio.run(role_links.link(store, g, {"live": ""}, False)) == (1, 0)
    assert club.role_for(store, g, "live") is None


def test_recolor_any_role(server):
    cog, g, roles = server
    bot = cog.bot
    data = {
        "action": "systemsSave",
        "op": "roleColors",
        "colors": {str(MOD): ["#3498db", ""], str(MEMBER): ["", ""]},
    }
    before = panel_history.read(bot, g, data)
    assert set(before["colors"]) == {
        str(r) for r in (MOD, MEMBER, TRIAL, GAME, SOLD, STREAMER, LIVE)
    }
    assert asyncio.run(systems_panel.update(bot, g, data)) == "Rol renkleri • 1 rol"
    # Yetkili rolüne giden istekte renkten başka alan bulunmaz.
    assert set(roles[MOD].edit.await_args.kwargs) == {
        "colour",
        "secondary_color",
        "tertiary_color",
        "reason",
    }
    after = panel_history.read(bot, g, data)
    assert panel_history.compare(bot, g, data, before, after) == [[str(MOD), "#112233", "#3498db"]]
    asyncio.run(systems_panel.update(bot, g, {"op": "roleColors", **before}))
    assert panel_history.read(bot, g, data) == before


def test_recolor_rejects_unsafe_roles(server):
    cog, g, roles = server
    good = {str(MOD): ["#3498db", ""]}
    for bad in (
        {str(BOT): ["#3498db", ""]},
        {str(BLUE): ["#3498db", ""]},
        {"1": ["#3498db", ""]},
        {"999": ["#3498db", ""]},
        {"x": ["#3498db", ""]},
        {str(GAME): ["mavi", ""]},
        {str(GAME): "#3498db"},
    ):
        with pytest.raises(Denied):
            asyncio.run(role_looks.recolor(cog.bot.store, g, good | bad))
    for bad in (None, [], {}):
        with pytest.raises(Denied):
            asyncio.run(role_looks.recolor(cog.bot.store, g, bad))
    for role in roles.values():
        role.edit.assert_not_awaited()


def test_theme_says_why_nothing_changed(server):
    cog, g, _ = server
    bot, store = cog.bot, cog.bot.store
    data = {"op": "clubTheme", "theme": "pastel", "blend": False}
    asyncio.run(systems_panel.update(bot, g, data))
    with pytest.raises(Denied, match="Pastel teması zaten uygulanmış"):
        asyncio.run(systems_panel.update(bot, g, data))
    for code in club.COLORS:
        store.put(1, "club_role:" + code, None)
    with pytest.raises(Denied, match="Henüz statü rolü yok"):
        asyncio.run(systems_panel.update(bot, g, data))


def test_failed_theme_rolls_back(server):
    cog, g, roles = server
    old = role_looks.looks(cog.bot.store, g)
    error = discord.HTTPException(Obj(status=500, reason="x"), "x")
    roles[LIVE].edit.side_effect = error
    with pytest.raises(discord.HTTPException):
        asyncio.run(role_looks.apply(cog.bot.store, g, role_looks.themed(g, "neon", False)))
    assert role_looks.looks(cog.bot.store, g) == old


def test_level_colors(server):
    cog, g, roles = server
    bot = cog.bot
    bot.intents = Obj(members=True)

    async def create(**fields):
        role = Role(100 + len(roles), 1, fields["colour"].value)
        roles[role.id] = role
        g.roles.append(role)
        return role

    g.create_role = AsyncMock(side_effect=create)
    for levels in (
        [5, 5, 6, 7, 8, 9, 10],
        [1, 2, 3, 4, 5, 6, 7],
        [9, 8, 7, 6, 5, 4, 3],
        [5, 6, 7],
        [5, 6, 7, 8, 9, 10, True],
        [None] * 7,
    ):
        with pytest.raises(Denied):
            asyncio.run(role_looks.set_levels(bot, g, True, levels))
    asyncio.run(role_looks.set_levels(bot, g, True, [None, 3, 6, 9, None, None, 12]))
    asyncio.run(role_looks.set_levels(bot, g, True, [None, 3, 6, 9, None, None, 12]))
    assert g.create_role.await_count == 4
    assert all(c.kwargs["permissions"].value == 0 for c in g.create_role.await_args_list)
    settings = role_looks.level_settings(bot.store, 1)
    found = [role_looks.tier(bot.store, g, settings, n) for n in (2, 3, 8, 50)]
    rid = [int(bot.store.get(1, "level_role:" + k)) for k in ("bronz", "gumus", "altin", "elmas")]
    assert found == [None, roles[rid[0]], roles[rid[1]], roles[rid[3]]]
    asyncio.run(role_order.arrange(bot, g, role_order.overview(bot, g)["stamp"]))
    order = ids(g)
    assert max(order.index(r) for r in rid) < order.index(STREAMER) < order.index(MEMBER)


def test_auto_colors(server):
    cog, g, roles = server
    bot, store = cog.bot, cog.bot.store
    bot.intents = Obj(members=True)
    store.put(1, "club_role:game_Rust", LIVE)
    store.put(1, "club_role:live", None)
    for rid, name in ((MOD, "Moderatör"), (TRIAL, "Deneme"), (GAME, "∮ Herdaim"), (LIVE, "Rust")):
        roles[rid].name, roles[rid].colour = name, discord.Colour(0)
    roles[STREAMER].colour = discord.Colour(0)
    view = auto_colors.overview(bot, g)
    found = {int(rid): (color, kind) for rid, _, color, kind in view["rows"]}
    # Üye, oyun, palet ve renkli roller listeye girmez.
    assert found == {
        MOD: ("#3498db", "Yetkili"),
        TRIAL: ("#a83250", "Yetkili"),
        GAME: ("#c9a227", "Kendi rolün"),
        STREAMER: ("#9b5cff", "Statü"),
    }
    assert [n for _, n in view["levels"]] == role_looks.DEFAULTS and not view["follow"]

    async def create(**fields):
        role = Role(100 + len(roles), 1, fields["colour"].value)
        roles[role.id] = role
        g.roles.append(role)
        return role

    g.create_role = AsyncMock(side_effect=create)
    data = {
        "action": "systemsSave",
        "op": "autoColors",
        "picks": {str(MOD): "#3498db", str(GAME): "#010203"},
        "open": True,
        "follow": True,
    }
    for picks in ({str(MEMBER): "#010203"}, {str(RED): "#010203"}, {str(MOD): ""}, [], None):
        with pytest.raises(Denied):
            asyncio.run(systems_panel.update(bot, g, data | {"picks": picks}))
    bot.intents.members = False
    with pytest.raises(Denied):
        asyncio.run(systems_panel.update(bot, g, data))
    roles[MOD].edit.assert_not_awaited()
    bot.intents.members = True
    before = panel_history.read(bot, g, data)
    summary = asyncio.run(systems_panel.update(bot, g, data))
    assert summary.startswith("Otomatik renk • 2 rol boyandı")
    assert g.create_role.await_count == 7
    assert roles[GAME].colour.value == 0x010203 and not roles[TRIAL].colour.value
    after = panel_history.read(bot, g, data)
    assert after["active"] and after["follow"]
    changes = panel_history.compare(bot, g, data, before, after)
    assert {"∮ Herdaim", "Moderatör", "Yeni rolleri boya"} <= {row[0] for row in changes}
    assert auto_colors.overview(bot, g)["levels"] is None
    asyncio.run(systems_panel.update(bot, g, {"op": "autoColors", **before}))
    assert not roles[GAME].colour.value and not roles[MOD].colour.value
    assert not role_looks.level_settings(store, 1)["active"]
    assert not auto_colors.following(store, 1)
    with pytest.raises(Denied):
        asyncio.run(auto_colors.apply(bot, g, {}, False, False))


def test_new_roles_painted_once(server):
    cog, g, roles = server
    bot, store = cog.bot, cog.bot.store
    roles[GAME].colour = roles[TRIAL].colour = discord.Colour(0)
    now = datetime.now(UTC)
    for role in roles.values():
        role.created_at = now - timedelta(days=9)
    assert asyncio.run(auto_colors.paint_new(bot, g)) == []
    store.put(1, "auto_color", int(now.timestamp()) - 3600)
    roles[GAME].created_at = now - timedelta(minutes=20)
    roles[TRIAL].created_at = now - timedelta(minutes=2)
    assert asyncio.run(auto_colors.paint_new(bot, g)) == [str(GAME)]
    assert roles[GAME].colour.value and not roles[TRIAL].colour.value
    # Kurucu rengi kaldırırsa rol yeniden boyanmaz.
    roles[GAME].colour = discord.Colour(0)
    assert asyncio.run(auto_colors.paint_new(bot, g)) == []


def test_old_level_settings(server):
    store = server[0].bot.store
    store.put(1, "level_colors", '{"active": true, "levels": [5, 10, 20, 35]}')
    settings = role_looks.level_settings(store, 1)
    assert settings == {"active": True, "levels": [None, 5, 10, 20, None, None, 35]}
    assert auto_colors.proposal(store, 1) == role_looks.DEFAULTS


def test_color_locks(server):
    cog, g, roles = server
    store = cog.bot.store
    user = user_with(g, roles, MEMBER)
    g.fetch_member = AsyncMock(return_value=user)
    set_lock(store, 1, "Mavi", "boost", 0)
    with pytest.raises(Denied, match="Takviye"):
        asyncio.run(apply_color(cog, g, 7, "Mavi"))
    user.premium_since = True
    asyncio.run(apply_color(cog, g, 7, "Mavi"))
    user.add_roles.assert_awaited_once()
    score = Obj(xp=900)
    ranks = Obj(data=Obj(scores=lambda gid, user: [score]))
    cog.bot.get_cog = lambda name: ranks
    set_lock(store, 1, "Yakut", "level", 5)
    with pytest.raises(Denied, match="Seviye 5"):
        asyncio.run(apply_color(cog, g, 7, "Yakut"))
    score.xp = 1600
    asyncio.run(apply_color(cog, g, 7, "Yakut"))
    for bad in (("Yok", "boost", 0), ("Mavi", "level", 1), ("Mavi", "başka", 0), ([], "open", 0)):
        with pytest.raises(Denied):
            set_lock(store, 1, *bad)
    set_lock(store, 1, "Mavi", "open", 0)
    assert list(locks(store, 1)) == ["Yakut"]


def test_lock_keeps_current_user_until_boost_ends(server):
    cog, g, roles = server
    set_lock(cog.bot.store, 1, "Mavi", "boost", 0)
    user = user_with(g, roles, MEMBER, BLUE, RED)
    g.fetch_member = AsyncMock(return_value=user)
    asyncio.run(apply_color(cog, g, 7, "Mavi"))
    user.remove_roles.reset_mock()
    asyncio.run(drop_boost(cog, user))
    assert user.remove_roles.await_args.args == (roles[BLUE],)


def test_shop_gradient(server):
    cog, g, _ = server
    g.create_role = AsyncMock(return_value=Obj(id=77, edit=AsyncMock(return_value=None)))
    data = {
        "name": "Şafak",
        "kind": "color",
        "price": 5,
        "days": 0,
        "stock": None,
        "sale": None,
        "color": "#112233",
        "color2": "#445566",
    }
    with pytest.raises(Denied):
        asyncio.run(shop.add(cog.bot.store, g, data))
    g.features.append("ENHANCED_ROLE_COLORS")
    asyncio.run(shop.add(cog.bot.store, g, data))
    assert g.create_role.await_args.kwargs["secondary_color"].value == 0x445566


def test_new_status_role_has_color(server):
    cog, g, _ = server
    g.create_role = AsyncMock(return_value=Obj(id=50))
    asyncio.run(club.create(cog.bot.store, g, "partner"))
    assert g.create_role.await_args.kwargs["colour"].value == club.COLORS["partner"]
    asyncio.run(club.create(cog.bot.store, g, "game_Rust"))
    assert g.create_role.await_args.kwargs["colour"].value == 0
