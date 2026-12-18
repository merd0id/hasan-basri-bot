import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from core.audit import ROUTES, SettingsView, audit_event, destination
from core.bot import create_bot
from core.presentation import CATEGORY, ICONS, HelpView, available_groups, help_card
from database.store import Store


@pytest.fixture
def context():
    store = Store(":memory:")
    store.setup(1, 5, 2)
    bot = create_bot(store, {1})
    public = Obj(id=1, tags=None)
    guild = Obj(id=1, owner_id=10, me=Obj(id=99), roles=[public], default_role=public)
    interaction = Obj(
        guild=guild, guild_id=1, client=bot, user=Obj(id=10, get_role=lambda role: None)
    )
    yield interaction
    store.db.close()


def test_help(context):
    async def exercise():
        bot = context.client
        await bot.load_modules()
        assert set(ICONS) == set(CATEGORY) == {command.name for command in bot.tree.get_commands()}
        for command in bot.tree.get_commands():
            assert command.to_dict(bot.tree)["description"].startswith(ICONS[command.name] + " ")
        assert len(HelpView(context).menu.options) == 5
        for key in available_groups(context):
            assert len(help_card(context, key).description) <= 4096
        context.user.id = 11
        assert set(available_groups(context)) == {"info", "rank", "community"}
        context.user.get_role = lambda role: role == 5
        assert "mod" in available_groups(context)
        assert "owner" not in available_groups(context)
        assert (
            await SettingsView().interaction_check(
                Obj(**{**context.__dict__, "response": AsyncMock()})
            )
            is False
        )

    asyncio.run(exercise())


def test_settings_view(context):
    async def exercise():
        view = SettingsView()
        assert view.disable_route.disabled
        for kind in ROUTES:
            view = SettingsView(kind)
            assert not view.disable_route.disabled
            assert len(view.to_components()) == 3
            assert await view.interaction_check(context)

    asyncio.run(exercise())


def test_routing(context):
    bot = context.client
    guild = context.guild
    channels = {}
    guild.get_channel = channels.get
    for index, kind in enumerate(ROUTES, 100):
        channel = Mock(spec=discord.TextChannel)
        channel.guild = guild
        channel.mention = f"<#{index}>"
        channel.overwrites = {}
        channel.permissions_for = lambda user: (
            discord.Permissions.all() if user == guild.me else discord.Permissions.none()
        )
        channel.send = AsyncMock()
        channels[index] = channel
        bot.store.put(1, "log:" + kind, index)
        asyncio.run(audit_event(bot, guild, "deneme", kind))
        channel.send.assert_awaited_once()
    assert sum(c.send.await_count for c in channels.values()) == len(ROUTES)
    bot.store.put(1, "log", 101)
    protected = channels[100 + list(ROUTES).index("member")]
    protected.permissions_for = lambda _: discord.Permissions.all()
    assert destination(bot, guild, "member")[0] is None
    bot.store.put(1, "log:member", 0)
    assert destination(bot, guild, "member") == (None, "Kapalı")
    bot.store.put(1, "log:member", None)
    assert destination(bot, guild, "member")[0] is channels[101]
