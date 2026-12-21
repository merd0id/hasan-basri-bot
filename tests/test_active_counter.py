import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord

from cogs.automation import Automation, active_title
from database.store import Store


def test_active_title():
    members = [
        Obj(bot=False, status=status)
        for status in (
            discord.Status.online,
            discord.Status.idle,
            discord.Status.dnd,
            discord.Status.offline,
            discord.Status.invisible,
        )
    ]
    members.append(Obj(bot=True, status=discord.Status.offline))
    guild = Obj(chunked=False, members=members)
    assert active_title(guild) is None
    guild.chunked = True
    assert active_title(guild) == "🟢 Aktif Üye: 3 / 6"
    members.append(Obj(bot=True, status=discord.Status.online))
    assert active_title(guild) == "🟢 Aktif Üye: 4 / 7"


def test_active_counter_with_multiple_bots():
    members = [Obj(bot=False, status=discord.Status.online)] * 6
    members += [Obj(bot=False, status=discord.Status.offline)] * 62
    members.append(Obj(bot=True, status=discord.Status.online))
    guild = Obj(chunked=True, members=members)
    assert active_title(guild) == "🟢 Aktif Üye: 7 / 69"
    members.append(Obj(bot=True, status=discord.Status.idle))
    assert active_title(guild) == "🟢 Aktif Üye: 8 / 70"
    members[-1].status = discord.Status.offline
    assert active_title(guild) == "🟢 Aktif Üye: 7 / 70"


def test_active_counter(monkeypatch):
    monkeypatch.setenv("ACTIVE_MEMBER_CHANNEL", "77")

    async def run():
        s = Store(":memory:")
        bot = Obj(store=s, intents=Obj(presences=False), add_view=Mock())
        channel = Mock(spec=discord.VoiceChannel)
        channel.name = "Aktif Üye"
        channel.edit = AsyncMock()
        g = Obj(
            id=1,
            chunked=True,
            members=[
                Obj(bot=False, status=discord.Status.online),
                Obj(bot=True, status=discord.Status.online),
            ],
            get_channel=lambda n: channel if n == 77 else None,
        )
        cog = Automation(bot)
        await cog.active_counter(g)
        channel.edit.assert_not_awaited()
        bot.intents.presences = True
        await cog.active_counter(g)
        assert channel.edit.await_args.kwargs["name"] == "🟢 Aktif Üye: 2 / 2"
        channel.name = "🟢 Aktif Üye: 2 / 2"
        await cog.active_counter(g)
        channel.edit.assert_awaited_once()
        assert s.db.execute("SELECT DISTINCT online,total FROM presence_samples").fetchall() == [
            (2, 2)
        ]
        g.members[0].status = discord.Status.offline
        await cog.active_counter(g)
        assert channel.edit.await_args.kwargs["name"] == "🟢 Aktif Üye: 1 / 2"
        s.put(1, "counter:77", None)
        await Automation(bot).active_counter(g)
        assert channel.edit.await_count == 2
        s.db.close()

    asyncio.run(run())
