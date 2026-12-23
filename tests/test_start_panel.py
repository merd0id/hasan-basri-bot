"""/yardım açılışı ve kurulum listesi."""

import asyncio
import json
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock, patch

import discord
import pytest

from core.help_panel import HelpView
from core.start_panel import BUTTONS, GoalView, StartView, TopicPicker, goals, open_goal
from database.store import Denied
from services import live_panel, setup_guide
from tests.test_ui import context  # noqa: F401


@pytest.fixture
def i(context):  # noqa: F811
    asyncio.run(context.client.load_modules())
    channels = {40: Obj(id=40, mention="<#40>")}
    context.guild.get_channel = channels.get
    context.guild.get_role = lambda role: role
    context.guild.name, context.guild.icon = "Deneme", None
    context.extras = {}
    context.response = AsyncMock(is_done=Mock(return_value=False))
    context.user.id = 11
    return context


def member(i):
    i.user.get_role = lambda role: role == 2


def test_goals_follow_access(i):
    store = i.client.store
    store.put(1, "registration", "21,22,23,24,25,26")
    guest = goals(i)
    assert "join" in guest and not {"support", "room", "setup", "moderation"} & set(guest)
    member(i)
    store.put(1, "support_panel", 5)
    store.put(1, "lobby", 40)
    found = goals(i)
    assert {"party", "room", "profile", "coins", "rank", "support"} <= set(found)
    assert "join" not in found and "<#40>" in found["room"].text
    for module in ("games", "rank", "ticket", "room"):
        store.put(1, "module:" + module, "0")
    assert not {"coins", "rank", "support", "room"} & set(goals(i))
    i.user.get_role = lambda role: role == 5
    assert "moderation" in goals(i)
    i.user.id = 10
    assert "setup" in goals(i)


def test_every_goal_screen_is_valid(i):
    async def run():
        i.user.id = 10
        i.user.get_role = lambda role: True
        store = i.client.store
        store.put(1, "registration", "21,22,23,24,25,26")
        store.put(1, "support_panel", 5)
        store.put(1, "lobby", 40)
        start = StartView(i)
        assert len(start.to_components()) <= 5 and len(start.card()) <= 4096
        for goal in goals(i).values():
            view = GoalView(i, goal)
            assert view.card(i).description
            assert len(view.children) <= 24
            assert view.children[-1] is view.back
        for name in BUTTONS:
            command = i.client.tree.get_command(name)
            # Düğme komutu seçeneksiz çalıştırır.
            assert command and not any(p.required for p in command.parameters), name

    asyncio.run(run())


def test_goal_runs_command_and_rechecks_access(i):
    async def run():
        member(i)
        await open_goal(i, "coins")
        view = i.response.edit_message.call_args.kwargs["view"]
        button = next(b for b in view.children if b.label == "Çalış")
        await button.callback(i)
        assert "+15" in i.response.send_message.call_args.kwargs["embed"].description
        i.client.store.put(1, "policy:çalış", json.dumps([0, 77]))
        with pytest.raises(Denied):
            await button.callback(i)
        i.client.store.put(1, "module:games", "0")
        with pytest.raises(Denied):
            await open_goal(i, "coins")

    asyncio.run(run())


def test_support_topic_opens_form(i):
    async def run():
        member(i)
        i.client.store.put(1, "support_panel", 5)
        i.client.store.put(1, "topics", "Teknik,Öneri")
        await open_goal(i, "support")
        view = i.response.edit_message.call_args.kwargs["view"]
        await next(b for b in view.children if b.label == "Talep aç").callback(i)
        picker = i.response.send_message.call_args.kwargs["view"]
        assert isinstance(picker, TopicPicker)
        assert [o.label for o in picker.choose.options] == ["Teknik", "Öneri"]
        with patch.object(type(picker.choose), "values", ["Teknik"]):
            await picker.choose.callback(i)
        i.response.send_modal.assert_awaited_once()

    asyncio.run(run())


def test_search_opens_guide(i):
    async def run():
        member(i)
        start = StartView(i)
        await start.show(i, None, query="market")
        view = i.response.edit_message.call_args.kwargs["view"]
        assert isinstance(view, HelpView) and view.query == "market"
        with pytest.raises(Denied):
            await start.show(i, None, query="qqqq")
        stranger = Obj(**{**i.__dict__, "user": Obj(id=99, get_role=lambda role: None)})
        assert not await start.interaction_check(stranger)

    asyncio.run(run())


def test_setup_steps(i):
    bot, g, store = i.client, i.guild, i.client.store

    def done():
        return {step.target: step.done for step in setup_guide.steps(bot, g)}

    assert done() == {
        "roles": True,
        "registration": False,
        "log": False,
        "publish": False,
        "support": False,
    }
    assert setup_guide.percent(setup_guide.steps(bot, g)) == 20
    log = Mock(spec=discord.TextChannel)
    log.id, log.guild, log.overwrites = 50, g, {}
    log.permissions_for = lambda user: (
        discord.Permissions.all() if user == g.me else discord.Permissions.none()
    )
    g.get_channel = lambda n: log if n in (21, 22, 23, 24, 50) else None
    store.put(1, "registration", "21,22,23,24,25,26")
    step = setup_guide.steps(bot, g)[1]
    assert not step.done and step.command.startswith("kayıtpaneli")
    store.put(1, "registration_panel", 7)
    store.put(1, "log", 50)
    store.put(1, "support_panel", 5)
    assert [key for key, ready in done().items() if not ready] == ["publish"]
    # Silinen kanal veya rol adımı yeniden açar. Kapalı modül listeye girmez.
    g.get_role = lambda role: None
    store.put(1, "module:ticket", "0")
    assert not done()["roles"] and not done()["registration"] and "support" not in done()


def test_live_counts_carry_setup(i, monkeypatch):
    # Rol ve log denetimi tam bir sunucu ister. Burada yalnızca kurulum adımları sınanır.
    monkeypatch.setattr("services.panel_home.attention", lambda bot, g: [])
    i.guild.members = []
    rows = live_panel.counts(i.client, i.guild)["setup"]
    assert rows[0] == ["👑", "Temel roller", rows[0][2], "roles", True]
    json.dumps(rows)
