import asyncio
from collections import deque
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from cogs.guard import join_limit
from core.bot import create_bot
from core.permissions import access, policy_allows
from database.store import Denied, Store


# Komut kuralındaki rol ve kanalın normal yetkinin yerine geçmediğini, ona eklendiğini sınar.
# Kullandığı: database.store.Store, core.bot.create_bot, core.permissions.policy_allows,
# database.store.Denied, core.permissions.access.
def test_role_and_channel_are_additional_restrictions():
    store = Store(":memory:")
    store.setup(1, 8, 5)
    store.put(1, "policy:uyar", "[9,42]")
    bot = create_bot(store, {1})
    i = Obj(
        guild_id=1,
        guild=Obj(id=1, owner_id=99, get_role=lambda r: r),
        client=bot,
        channel_id=42,
        user=Obj(id=10, get_role=lambda r: r == 9),
        data={"name": "uyar"},
        type=discord.InteractionType.application_command,
        response=AsyncMock(),
    )
    assert policy_allows(i, "uyar")
    with pytest.raises(Denied):
        access(i)
    i.channel_id = 17
    assert not asyncio.run(bot.tree.interaction_check(i))
    i.response.send_message.assert_awaited_once()
    i.user.id = 99
    assert policy_allows(i, "uyar")
    i.guild_id = 2
    assert not policy_allows(i, "uyar")
    store.db.close()


# Hızlı katılım sınırının süre penceresinde çalıştığını ve uyarıdan sonra sıfırlandığını doğrular.
# Kullandığı: cogs.guard.join_limit.
def test_window_and_reset():
    q = deque()
    assert not join_limit(q, 1, 3, 10)
    assert not join_limit(q, 9, 3, 10)
    assert not join_limit(q, 12, 3, 10)
    assert join_limit(q, 19, 3, 10)
    assert not q
