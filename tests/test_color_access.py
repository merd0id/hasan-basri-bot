"""Renk seçme koşulu, yetkili renklerinin ayrılması ve koşul dışı renklerin kaldırılması."""

import asyncio
import copy
import json
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from database.store import Denied
from services import auto_colors, color_access, panel_history, role_looks, role_order, systems_panel
from services.member_colors import apply_color
from tests.test_role_order import (  # noqa: F401
    BLUE,
    BOT,
    GAME,
    KICK,
    MEMBER,
    MOD,
    RED,
    TRIAL,
    Role,
    server,
    strict,
)


# Kümeye girebilen sahte üye.
class Person(Obj):
    __hash__ = object.__hash__


# Rolleri gerçekten alıp veren üye.
def person(uid, roles, *held, boost=None):
    user = Person(id=uid, bot=False, roles=[roles[r] for r in held], premium_since=boost)
    user.get_role = lambda rid: next((r for r in user.roles if r.id == rid), None)

    async def add(*new, reason=None):
        user.roles += new
        for role in new:
            role.members.append(user)

    async def remove(*old, reason=None):
        user.roles = [r for r in user.roles if r not in old]
        for role in old:
            role.members.remove(user)

    user.add_roles, user.remove_roles = add, remove
    for role in user.roles:
        role.members.append(user)
    return user


# Üyeleri, rol oluşturması ve seviye puanı olan sunucu.
@pytest.fixture
def club(server):  # noqa: F811
    cog, g, roles = server
    bot = cog.bot
    bot.intents = Obj(members=True)
    roles[MOD].name, roles[TRIAL].name = "Moderatör", "Deneme"
    people = {
        1: person(1, roles, MEMBER, MOD),
        2: person(2, roles, MEMBER, BLUE, boost=True),
        3: person(3, roles, MEMBER, RED),
        4: person(4, roles, MEMBER, BLUE),
        5: person(5, roles, MEMBER, TRIAL, MOD),
    }
    g.members = list(people.values())
    g.fetch_member = AsyncMock(side_effect=people.get)
    xp = {3: 10**6}
    cog.data = Obj(
        scores=lambda gid, user=None: [
            Obj(user=u, xp=n) for u, n in xp.items() if user in (None, u)
        ]
    )

    async def create(name, permissions, reason, **fields):
        role = Role(100 + len(roles), 1, 0)
        role.name = name
        role.colour = fields.get("colour") or fields["color"]

        async def delete(reason):
            del roles[role.id]
            g.roles.remove(role)

        role.delete = delete
        roles[role.id] = role
        g.roles.append(role)
        return role

    g.create_role = AsyncMock(side_effect=create)
    strict(g, roles)
    return cog, g, roles, people


RULE = {"op": "colorAccess", "active": True, "staff": True, "boost": True, "need": 20}


# Üyenin isminde görünen rol.
def shown(user):
    return max((r for r in user.roles if r.colour.value), default=None)


def test_only_eligible_members_choose(club):
    cog, g, roles, people = club
    bot = cog.bot
    asyncio.run(systems_panel.update(bot, g, RULE))
    for uid in (1, 2, 3):
        asyncio.run(apply_color(cog, g, uid, "Mavi"))
        # Yetkili dahil herkesin isminde kendi seçtiği renk görünür.
        assert shown(people[uid]) is roles[BLUE]
    with pytest.raises(Denied, match="20. seviye ve üstüne açık"):
        asyncio.run(apply_color(cog, g, 4, "Yakut"))
    asyncio.run(apply_color(cog, g, 4, "Varsayılan"))
    assert not people[4].get_role(BLUE)


def test_staff_colors_move_and_return(club):
    cog, g, roles, people = club
    bot = cog.bot
    before = panel_history.read(bot, g, {"action": "systemsSave", **RULE})
    old = {rid: roles[rid].colour.value for rid in (MOD, TRIAL)}
    asyncio.run(systems_panel.update(bot, g, RULE))
    carriers = role_looks.staff_colors(bot.store, g)
    assert set(carriers) == {MOD, TRIAL}
    for rid, carrier in carriers.items():
        assert carrier.colour.value == old[rid] and not roles[rid].colour.value
        # Renk rolü yetki taşımaz ve /renk rollerinin altında kalır.
        assert not carrier.permissions.value and roles[GAME] < carrier < min(
            roles[BLUE], roles[RED]
        )
    assert max(roles[BLUE], roles[RED]) < roles[TRIAL] < roles[MOD] < roles[BOT]
    assert roles[MOD].permissions.value == KICK
    # Renk seçmeyen yetkili eski renginde görünür, iki rolü varsa üsttekini alır.
    assert shown(people[1]) is carriers[MOD] and shown(people[5]) is carriers[MOD]
    assert not people[5].get_role(carriers[TRIAL].id)
    assert role_order.overview(bot, g)["ready"]
    assert {str(MOD), str(TRIAL)}.isdisjoint(r[0] for r in auto_colors.overview(bot, g)["rows"])
    with pytest.raises(Denied, match="Moderatör rengi"):
        asyncio.run(role_looks.recolor(bot.store, g, {str(MOD): ["#010203", ""]}))
    # Yeniden uygulamak ikinci rol açmaz.
    asyncio.run(systems_panel.update(bot, g, RULE | {"need": None}))
    assert g.create_role.await_count == 2
    # Geri alma renkleri yetkili rollerine döndürür.
    asyncio.run(systems_panel.update(bot, g, {"op": "colorAccess", **before}))
    assert {rid: roles[rid].colour.value for rid in old} == old
    assert not role_looks.staff_colors(bot.store, g) and len(g.roles) == 11
    with pytest.raises(Denied, match="zaten"):
        asyncio.run(systems_panel.update(bot, g, {"op": "colorAccess", "active": False}))


def test_sweep_drops_only_outsiders(club):
    cog, g, roles, people = club
    bot = cog.bot
    assert asyncio.run(color_access.sweep(bot, g)) == []
    view = color_access.overview(bot, g)
    assert not view["active"] and len(view["holders"]) == 3
    assert [name for name, _ in view["visible"]] == ["Moderatör", "Deneme"]
    asyncio.run(systems_panel.update(bot, g, RULE))
    # Seviye okunamıyorsa kimsenin rengi alınmaz.
    bot.store.put(1, "module:rank", "0")
    assert asyncio.run(color_access.sweep(bot, g)) == []
    bot.store.put(1, "module:rank", None)
    assert asyncio.run(color_access.sweep(bot, g)) == [people[4]]
    assert people[2].get_role(BLUE) and people[3].get_role(RED)
    # Yetkisi alınan üyenin rengi de kalkar.
    asyncio.run(people[1].remove_roles(roles[MOD]))
    people[2].premium_since = None
    assert asyncio.run(color_access.sweep(bot, g)) == [people[2]]
    assert shown(people[1]) is None


def test_bad_rules(club):
    cog, g, _, _ = club
    bot = cog.bot
    for bad in (
        {"staff": False, "boost": False, "need": None},
        {"need": 1},
        {"need": "20"},
        {"need": True},
        {"staff": None},
    ):
        with pytest.raises(Denied):
            asyncio.run(systems_panel.update(bot, g, RULE | bad))
    bot.store.put(1, "module:rank", "0")
    with pytest.raises(Denied, match="seviye modülünü"):
        asyncio.run(systems_panel.update(bot, g, RULE))
    bot.intents.members = False
    with pytest.raises(Denied, match="üye olaylarını"):
        asyncio.run(systems_panel.update(bot, g, RULE))
    assert color_access.access(bot.store, 1) is None
    g.create_role.assert_not_awaited()


def test_failed_split_keeps_staff_colors(club):
    cog, g, roles, _ = club
    g.edit_role_positions = AsyncMock(
        side_effect=discord.Forbidden(Obj(status=403, reason=""), "izin yok")
    )
    with pytest.raises(discord.Forbidden):
        asyncio.run(systems_panel.update(cog.bot, g, RULE))
    assert roles[MOD].colour.value and roles[TRIAL].colour.value
    assert color_access.access(cog.bot.store, 1) is None


def test_registration_skips_color_page(club):
    from cogs.registration import ApplicationPreview

    cog, g, _, _ = club
    i = Obj(client=cog.bot, guild=g, guild_id=1, user=Obj(id=9))

    async def labels():
        view = ApplicationPreview(i, "Basri", 24, "Erkek", "", "")
        return view.direct, view.next_step.label

    assert asyncio.run(labels()) == (False, "Devam et · Renk seç (2/2)")
    cog.bot.store.put(1, "color_access", json.dumps({"staff": True, "boost": True, "need": 20}))
    assert asyncio.run(labels()) == (True, "Başvuruyu gönder")


# discord.py sıralamadan sonra rolleri yeni nesnelerle değiştirir, eski nesnede eski sıra kalır.
def test_role_above_bot_survives_reorder(club):
    cog, g, roles, _ = club
    owner = Role(50, 30, 0xC0392B, KICK)
    owner.name = "Kurucu"
    owner.edit = AsyncMock(
        side_effect=discord.Forbidden(Obj(status=403, reason=""), {"code": 50013, "message": ""})
    )
    roles[50] = owner
    g.roles.append(owner)
    move = g.edit_role_positions

    async def renumber(positions, reason):
        await move(positions, reason=reason)
        for spot, role in enumerate(sorted(g.roles)):
            new = copy.copy(role)
            # Discord yeni rollerden sonra botun numarasını eski Kurucu numarasının üstüne taşır.
            new.position = spot + 40 if spot else 0
            if role is not owner:
                new.edit = AsyncMock(side_effect=new.change)
            roles[role.id] = new
        g.roles[:] = roles.values()
        g.me.top_role = roles[BOT]

    g.edit_role_positions = renumber
    asyncio.run(systems_panel.update(cog.bot, g, RULE))
    assert color_access.access(cog.bot.store, 1)
    assert roles[50].colour.value and not roles[MOD].colour.value
    owner.edit.assert_not_awaited()
