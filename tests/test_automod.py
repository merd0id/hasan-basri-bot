import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from cogs.automod import AutoModerator, respond
from database.store import Denied, Store
from services import automod


# İzinli davetlerin elle yazılmış kuralları silmeden eklendiğini ve hatalı muafiyetlerin
# reddedildiğini sınar.
# Kullandığı: services.automod.invite_patterns, services.automod.exemptions, database.store.Denied.
def test_invites_and_exemptions():
    keep = ["manuel"]
    items, managed = automod.invite_patterns(["Ab-c"], keep, [])
    assert "discord.gg/Ab-c" in items and len(managed) == 3
    assert automod.invite_patterns([], items, managed) == (keep, [])
    assert len(automod.invite_patterns(map(str, range(70)), keep, [])[0]) == 100
    g = Obj(id=1, get_role=lambda i: Obj(id=i), get_channel=lambda i: None)
    assert automod.exemptions(g, {"roles": ["7"]})["exempt_roles"][0].id == 7
    for bad in [{"roles": ["1"]}, {"roles": ["7"] * 21}, {"channels": ["5"]}]:
        with pytest.raises(Denied):
            automod.exemptions(g, bad)


# AutoMod ihlalinde önce uyarı, sonra susturma verildiğini ve içeriğin saklanmadığını sınar.
def test_automod_flow():
    # Aynı üyeye art arda ihlal göndererek ceza basamaklarını yürütür.
    # Çağıran: test_automod_flow.
    # Kullandığı: database.store.Store, services.automod.trigger, cogs.automod.AutoModerator,
    # cogs.automod.AutoModerator.on_automod_action, cogs.automod.respond.
    async def exercise():
        store = Store(":memory:")
        member = Obj(
            id=4,
            bot=False,
            top_role=1,
            is_timed_out=lambda: False,
            send=AsyncMock(),
            timeout=AsyncMock(),
            guild_permissions=discord.Permissions.none(),
        )
        rule = Obj(
            name=automod.PREFIX + "Discord davetleri",
            creator_id=2,
            trigger=automod.trigger("invite", {}),
        )
        guild = Obj(
            name="Test",
            id=1,
            owner_id=3,
            unavailable=False,
            me=Obj(id=2, top_role=9, guild_permissions=discord.Permissions.all()),
            fetch_member=AsyncMock(return_value=member),
            fetch_automod_rule=AsyncMock(return_value=rule),
            get_channel=lambda i: None,
        )
        bot = Obj(
            allowed={1}, get_guild=lambda i: guild, store=store, intents=discord.Intents.none()
        )
        cog = AutoModerator(bot)
        event = Obj(
            guild_id=1,
            user_id=4,
            channel_id=5,
            rule_id=6,
            message_id=None,
            content="özel",
            action=discord.AutoModRuleAction(type=discord.AutoModRuleActionType.block_message),
        )
        await cog.on_automod_action(event)
        await cog.on_automod_action(event)
        member.send.assert_awaited_once()
        member.timeout.assert_not_awaited()
        event.content = "ikinci"
        await cog.on_automod_action(event)
        member.timeout.assert_awaited_once()
        assert member.timeout.await_args.args[0].total_seconds() == 300
        assert store.db.execute("SELECT count(*),count(body) FROM hb_automod").fetchone() == (2, 0)
        member.is_timed_out = lambda: True
        assert "korundu" in await respond(store, guild, 4, 3, "invite")
        member.is_timed_out = lambda: False
        store.put(1, "automod:minutes", "0")
        assert await respond(store, guild, 4, 3, "invite") == "Uyarı"
        member.timeout.assert_awaited_once()
        rule.creator_id = 88
        event.content = "dış kural"
        await cog.on_automod_action(event)
        assert store.db.execute("SELECT count(*) FROM hb_automod").fetchone() == (2,)

    asyncio.run(exercise())
