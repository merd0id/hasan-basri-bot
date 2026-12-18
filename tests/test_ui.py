import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from core.audit import ROUTES, SettingsView, audit_event, destination
from core.bot import create_bot
from core.help_content import GUIDE, TOPICS
from core.help_panel import HelpView, visible_topics
from core.presentation import CATEGORY, ICONS
from database.store import Store


@pytest.fixture
def context():
    store = Store(":memory:")
    store.setup(1, 5, 2)
    bot = create_bot(store, {1})
    public = Obj(id=1, tags=None)
    guild = Obj(id=1, owner_id=10, me=Obj(id=99), roles=[public], default_role=public)
    interaction = Obj(
        guild=guild,
        guild_id=1,
        channel_id=12,
        client=bot,
        user=Obj(id=10, get_role=lambda role: None),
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
        store = bot.store
        store.put(1, "registration", "21,22,23,24,25,26")
        store.put(1, "room:13", "10")
        context.user.voice = Obj(channel=Obj(id=13))
        context.user.get_role = lambda role: role == 2
        context.guild.get_role = lambda role: role
        context.response = AsyncMock()
        view = HelpView(context)
        assert view.topics == TOPICS
        names = [n for group in TOPICS.values() for n in group]
        assert sorted(names) == sorted(GUIDE) == sorted(CATEGORY)
        for topic, entries in TOPICS.items():
            view.topic = topic
            assert len(view.card(context).description) <= 4096
            for name in entries:
                card = view.card(context, name)
                assert len(card) <= 6000 and len(card.fields) <= 25
                assert all(len(f.value) <= 1024 for f in card.fields)
                assert "/" + name in card.fields[0].value
                for opt in bot.tree.get_command(name).to_dict(bot.tree)["options"]:
                    if opt.get("required"):
                        assert opt["name"] + ":" in GUIDE[name][0]
                for menu in (view.menu, view.commands):
                    assert 1 <= len(menu.options) <= 25
                    assert all(len(opt.description) <= 100 for opt in menu.options)
        context.user.id = 11
        await view.show(context, "Sunucu ayarları", "kurulum")
        context.response.send_message.assert_awaited_once()
        context.user.get_role = lambda role: role == 25

        def visible():
            return {n for ns in visible_topics(context).values() for n in ns}

        assert "kayıtlar" in visible()
        assert not visible().intersection({"rol", "oda", "talep", "uyar", "kurulum"})
        store.db.execute("INSERT INTO tickets(guild,channel,user) VALUES(1,12,11)")
        assert "talep" in visible()
        context.user.get_role = lambda role: role == 5
        assert "uyar" in visible() and "kurulum" not in visible()
        mod_view = HelpView(context)
        await mod_view.show(context, "Uyarı ve kısıtlama", "uyar")
        assert "/uyar" in context.response.edit_message.call_args.kwargs["embed"].title
        store.put(1, "emergency", "1")
        await mod_view.show(context, "Uyarı ve kısıtlama", "uyar")
        assert "Erişim değişti" in context.response.edit_message.call_args.kwargs["embed"].title
        assert "uyar" not in visible()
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
