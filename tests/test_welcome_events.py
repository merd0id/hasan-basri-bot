"""Gerçek olay kayıtlarıyla katılım ve ayrılma mesajlarını denetle."""

import asyncio
import json
from datetime import timedelta
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from core.bot import create_bot
from database.store import Store


# Davet takibi ve karşılama ayarları açık sahte sunucuyu hazırlar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store.
@pytest.fixture
def scene(monkeypatch):
    monkeypatch.setattr("cogs.safety.audit_event", AsyncMock())
    monkeypatch.setattr("cogs.safety.exit_reason", AsyncMock(return_value="Kendi ayrıldı"))
    store = Store(":memory:")
    store.setup(1, 2, 3)
    store.put(1, "track", 1)
    for kind in ("join", "leave", "dm"):
        item = {"enabled": True, "channel": "32", "embed": False}
        item["body"] = kind + " {isim} {davet_eden} {davet_sayısı}"
        store.put(1, "arrival:" + kind, json.dumps(item))
    channel = Obj(id=32, send=AsyncMock())

    # Davet listesini kısa gecikmeyle vererek dinleyici sırasını sınar.
    # Çağıran: scene.
    async def invites():
        await asyncio.sleep(0.02)
        return [Obj(code="abc", uses=2, inviter=Obj(id=42))]

    guild = Obj(
        id=1,
        name="Ottoman",
        owner_id=99,
        member_count=25,
        invites=invites,
        get_role=lambda _: None,
        get_channel=lambda cid: channel if cid == 32 else None,
        get_member=lambda uid: Obj(id=42, display_name="Deniz") if uid == 42 else None,
    )
    now = discord.utils.utcnow()
    member = Obj(
        name="ece",
        display_avatar=Obj(url="https://example.org/test"),
        primary_guild=None,
        get_role=lambda _: None,
        id=7,
        guild=guild,
        bot=False,
        display_name="Ece",
        mention="<@7>",
        roles=[],
        created_at=now - timedelta(days=9),
        joined_at=now,
        send=AsyncMock(),
    )
    yield store, guild, member, channel
    store.db.close()


# Bir Discord olayının bütün dinleyicilerini gerçek bottaki gibi birlikte başlatır.
# Çağıran: test_join_and_leave_send_once_with_inviter.run,
# test_unmanaged_guild_gets_no_messages.run.
async def fire(bot, event, *args):
    """discord.py gibi tüm dinleyicileri kayıt sırasıyla görev olarak başlat."""
    await asyncio.gather(*(asyncio.create_task(f(*args)) for f in bot.extra_events[event]))


# Karşılama ve vedanın doğru davet edenle bir kez gönderildiğini sınar.
def test_join_and_leave_send_once_with_inviter(scene):
    store, guild, member, channel = scene

    # Aynı üye için katılma ve ayrılma olaylarını çalıştırır.
    # Çağıran: test_join_and_leave_send_once_with_inviter.
    # Kullandığı: core.bot.create_bot, core.bot.Bot.load_modules, fire.
    async def run():
        bot = create_bot(store, {1}, True)
        await bot.load_modules()
        bot.get_guild = lambda _: guild
        bot.get_cog("Safety").cache[1] = {"abc": (1, 42)}
        await fire(bot, "on_member_join", member)
        assert [c.args[0] for c in channel.send.await_args_list] == ["join Ece Deniz 1"]
        assert [c.args[0] for c in member.send.await_args_list] == ["dm Ece Deniz 1"]

        channel.send.reset_mock()
        await fire(bot, "on_raw_member_remove", Obj(guild_id=1, user=member))
        # Ayrılan üye davet edenin etkin sayısından düşer.
        assert [c.args[0] for c in channel.send.await_args_list] == ["leave Ece Deniz 0"]

    asyncio.run(run())


# İzin listesinde olmayan sunucuda mesaj gönderilmediğini doğrular.
def test_unmanaged_guild_gets_no_messages(scene):
    store, guild, member, channel = scene

    # Yönetilmeyen sunucudan katılma ve ayrılma olayı gönderir.
    # Çağıran: test_unmanaged_guild_gets_no_messages.
    # Kullandığı: core.bot.create_bot, core.bot.Bot.load_modules, fire.
    async def run():
        bot = create_bot(store, {2}, True)
        await bot.load_modules()
        bot.get_guild = lambda _: guild
        await fire(bot, "on_member_join", member)
        await fire(bot, "on_raw_member_remove", Obj(guild_id=1, user=member))
        channel.send.assert_not_awaited()
        member.send.assert_not_awaited()

    asyncio.run(run())
