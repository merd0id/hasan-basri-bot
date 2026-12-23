import asyncio
import json
import time
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import pytest

from cogs.welcome import Welcome
from database.store import Denied, Store


# Hatırlatıcının yeniden başlatmada kaldığını, bir kez gittiğini ve başkasınca silinemediğini
# sınar.
def test_reminder_restart_and_scope(tmp_path):
    # Hatırlatıcı kurar, veritabanını yeniden açar ve teslim zamanını getirir.
    # Çağıran: test_reminder_restart_and_scope.
    # Kullandığı: database.store.Store, cogs.welcome.Welcome, database.store.Denied.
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
        await cog.remind.callback(cog, i, "kur", "1", "merhaba")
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


# Karşılamanın botlara ve acil durumda gönderilmediğini doğrular.
def test_join_skips_bots_and_emergency():
    # Bot, acil durum ve olağan üye katılımını sırayla dener.
    # Çağıran: test_join_skips_bots_and_emergency.
    # Kullandığı: database.store.Store, cogs.welcome.Welcome, cogs.welcome.Welcome.welcome_member.
    async def run():
        store = Store(":memory:")
        channel = Obj(send=AsyncMock())
        guild = Obj(id=1, name="guild", get_channel=Mock(return_value=channel))
        member = Obj(bot=True, guild=guild, send=AsyncMock(), mention="<@2>", id=2)
        cog = Welcome(Obj(store=store, allowed={1}))
        store.put(1, "greet", json.dumps([1, "{üye} {sunucu}", True]))
        await cog.welcome_member(member)
        member.bot = False
        store.put(1, "emergency", 1)
        await cog.welcome_member(member)
        channel.send.assert_not_awaited()
        store.put(1, "emergency", None)
        await cog.welcome_member(member)
        assert channel.send.await_args.args[0] == "<@2> guild"
        member.send.assert_awaited_once()
        store.db.close()

    asyncio.run(run())


# Baskında acil durumun katılım rolünden önce açıldığını sınar.
def test_raid_stops_welcome_before_join_role(monkeypatch):
    import discord

    from cogs.guard import Guard

    # Sınırı dolduran yeni üyeyi sunucuya sokar.
    # Çağıran: test_raid_stops_welcome_before_join_role.
    # Kullandığı: database.store.Store, cogs.welcome.Welcome, cogs.guard.Guard.
    async def run():
        store = Store(":memory:")
        store.put(1, "raid", "[2,30,true]")
        store.put(1, "join_role", 27)
        guild = Obj(id=1, name="test", get_role=Mock())
        member = Obj(
            id=3, guild=guild, bot=False, mention="<@3>", created_at=discord.utils.utcnow()
        )
        bot = Obj(store=store, allowed={1})
        bot.get_cog = Mock(return_value=Welcome(bot))
        cog = Guard(bot)
        cog.joins[1].append(time.monotonic())
        monkeypatch.setattr("cogs.guard.audit_event", AsyncMock())
        await cog.on_member_join(member)
        assert store.get(1, "emergency") == "1"
        guild.get_role.assert_not_called()
        store.db.close()

    asyncio.run(run())
