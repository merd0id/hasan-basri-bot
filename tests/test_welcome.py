import asyncio
import json
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import pytest

from cogs.welcome import Welcome
from database.store import Denied, Store


def test_reminder_restart_and_scope(tmp_path):
    async def run():
        path = tmp_path / "r.sqlite"
        store = Store(path)
        member = Obj(send=AsyncMock())
        guild = Obj(name="test", icon=None, get_member=lambda uid: member)
        bot = Obj(store=store, allowed={1}, is_ready=lambda: True, get_guild=lambda gid: guild)
        i = Obj(
            user=Obj(id=2),
            guild=guild,
            guild_id=1,
            client=bot,
            response=Obj(is_done=lambda: False, send_message=AsyncMock()),
        )
        cog = Welcome(bot)
        await cog.remind.callback(cog, i, "kur", 1, "merhaba")
        i.user.id = 3
        with pytest.raises(Denied):
            await cog.remind.callback(cog, i, "iptal", numara=1)
        store.db.close()
        bot.store = Store(path)
        cog = Welcome(bot)
        await cog.deliver()
        member.send.assert_not_awaited()
        cog.db.execute("UPDATE reminders SET due=0")
        cog.db.commit()
        await cog.deliver()
        await cog.deliver()
        member.send.assert_awaited_once()
        assert "merhaba" in member.send.await_args.args[0]
        cog.db.close()

    asyncio.run(run())


def test_join_skips_bots_and_emergency():
    async def run():
        store = Store(":memory:")
        channel = Obj(send=AsyncMock())
        guild = Obj(id=1, name="guild", get_channel=Mock(return_value=channel))
        member = Obj(bot=True, guild=guild, send=AsyncMock(), mention="<@2>", id=2)
        cog = Welcome(Obj(store=store, allowed={1}))
        store.put(1, "greet", json.dumps([1, "{üye} {sunucu}", True]))
        await cog.on_member_join(member)
        member.bot = False
        store.put(1, "emergency", 1)
        await cog.on_member_join(member)
        channel.send.assert_not_awaited()
        store.put(1, "emergency", None)
        await cog.on_member_join(member)
        assert channel.send.await_args.args[0] == "<@2> guild"
        member.send.assert_awaited_once()
        store.db.close()

    asyncio.run(run())
