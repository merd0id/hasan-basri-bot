import asyncio
from collections import deque
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import discord
import pytest

from cogs.admin import set_lock
from cogs.guard import register, violation
from core.bot import create_bot
from database.store import Denied, Store
from services.moderation import perform


@pytest.fixture
def store():
    database = Store(":memory:")
    database.setup(1, 5, 2)
    yield database
    database.db.close()


def test_sync_payload(store):
    bot = create_bot(store, {1})
    bot.tree.sync = AsyncMock(side_effect=lambda guild: bot.tree.get_commands(guild=guild))
    asyncio.run(bot.setup_hook())
    guild = discord.Object(id=1)
    assert not bot.tree.get_commands(guild=guild)
    assert bot.tree.sync.await_args_list[0].kwargs["guild"] is None
    assert bot.tree.sync.await_args_list[1].kwargs["guild"].id == 1
    from cogs.hub import MODULES

    panel = bot.get_cog("Dashboard")
    for key in MODULES:
        names = [t[1:] for t in MODULES[key][2].split() if t.startswith("/")]
        listed = panel.commands_of(key)
        assert [name for name, _ in listed] == names and all(text for _, text in listed)
    assert all(c.guild_only for c in bot.tree.get_commands())
    commands = bot.tree.get_commands(type=discord.AppCommandType.chat_input)
    assert len(commands) == 100
    for command in commands:
        payload = command.to_dict(bot.tree)
        assert 0 < len(payload["description"]) <= 100
        for option in payload["options"]:
            assert 1 < len(option["description"]) <= 100
    assert not bot.intents.members and not bot.intents.message_content


def test_penalties(store):
    with patch("database.store.time.time", return_value=100):
        case = store.reserve(1, 11, 12, "timeout", "test")
        store.finish(case, "completed")
        store.expire(case, 1)
        assert store.penalties(1) == [(case, 12, "timeout")]
    assert not store.penalties(1)
    case = store.reserve(1, 11, 12, "warn", "test")
    store.finish(case, "completed")
    with pytest.raises(Denied):
        store.revoke(2, 10, case)
    store.revoke(1, 10, case)
    assert not store.penalties(1)
    assert store.history(1)[1][-1] == "revoked"


def test_unban(store):
    for action in ["ban", "unban"]:
        case = store.reserve(1, 11, 12, action, "test")
        store.finish(case, "completed")
        assert bool(store.penalties(1)) == (action == "ban")


def test_spam():
    history = deque()
    assert not violation(history, 0, "Merhaba", 0)
    assert not violation(history, 1, "merhaba", 0)
    assert violation(history, 2, "merhaba", 0)
    assert not violation(history, 12, "merhaba", 0)
    assert violation(history, 13, "https://discord.gg/test", 0)
    assert violation(history, 14, "", 5)


def test_activity(store):
    register(store, 1, 12, "voice", 100)
    register(store, 1, 12, "voice", 20)
    assert store.db.execute("SELECT value FROM preferences").fetchone() == ("120",)


@pytest.mark.parametrize("initial", [None, True])
def test_lock_restore(store, initial):
    overwrite = discord.PermissionOverwrite(send_messages=initial, attach_files=False)
    channel = Obj(
        id=2,
        guild=Obj(id=1, default_role=0),
        overwrites_for=lambda role: overwrite,
        set_permissions=AsyncMock(),
    )
    asyncio.run(set_lock(channel, store, True))
    assert overwrite.send_messages is False
    asyncio.run(set_lock(channel, store, False))
    assert overwrite.send_messages is initial and overwrite.attach_files is False


@pytest.mark.parametrize("accept", [True, False])
def test_confirmation(store, accept):
    actor = Obj(id=11, get_role=lambda role: role == 5)
    target = Obj(
        id=12,
        mention="test",
        bot=False,
        top_role=2,
        get_role=lambda role: None,
        guild_permissions=discord.Permissions.none(),
    )
    guild = Obj(
        id=1,
        owner_id=10,
        me=Obj(top_role=9),
        get_role=lambda role: role,
        fetch_member=AsyncMock(side_effect=[actor, target]),
        ban=AsyncMock(),
        get_channel=lambda channel: None,
    )
    interaction = Obj(
        client=Obj(store=store, allowed={1}),
        user=actor,
        guild=guild,
        response=Obj(is_done=lambda: True),
        followup=Obj(send=AsyncMock()),
    )
    with patch("services.moderation.confirm", AsyncMock(return_value=accept)):
        asyncio.run(perform(interaction, target, "ban", "test"))
    assert guild.ban.await_count == int(accept)
    assert len(store.history(1)) == int(accept)

    async def emergency(*args):
        store.put(1, "emergency", "1")
        return True

    guild.fetch_member.side_effect = [actor, target]
    with patch("services.moderation.confirm", emergency), pytest.raises(Denied):
        asyncio.run(perform(interaction, target, "ban", "test"))
    assert guild.ban.await_count == int(accept)


def test_initial_setup(store):
    from core.permissions import initial_setup

    class Role(int):
        managed = False
        permissions = discord.Permissions.none()

        def is_default(self):
            return False

        @property
        def id(self):
            return int(self)

    guild = Obj(id=2, channels=[], get_role=Role, me=Obj(top_role=4))
    with pytest.raises(Denied):
        initial_setup(guild, store, (8, 5))
    assert not store.roles(2)
    guild.me.top_role = 9
    assert initial_setup(guild, store, (8, 5))
    assert not initial_setup(guild, store, (7, 4))
    assert store.roles(2) == (8, 5)
