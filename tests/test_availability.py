"""Discord bağlantısını ve servis kapanışını gerçek API çağrısı olmadan sına."""

import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from core import availability as status
from core.bot import create_bot
from database.store import Store
from deploy.offline import deliver, pending


@pytest.fixture
def env(monkeypatch):
    store = Store(":memory:")
    clock = Obj(now=100)
    sender = AsyncMock(return_value=True)
    monkeypatch.setattr(status, "time", Obj(time=lambda: clock.now))
    monkeypatch.setattr(status, "audit_event", sender)
    bot = create_bot(store, {1})
    try:
        yield bot, clock, sender
    finally:
        store.db.close()


def test_disconnect_resume_and_restart(env):
    bot, clock, sender = env
    guilds = [Obj(id=1), Obj(id=2)]

    async def check():
        state = bot.availability
        await asyncio.gather(state.change(True, guilds), state.change(True, guilds))
        clock.now = 120
        await state.change(False, guilds)
        clock.now = 130
        await state.change(False, guilds)
        state.heartbeat()
        assert status.read(bot.store, 1)["stamp"] == 120
        assert not list(pending(bot.store, {1}))
        clock.now = 120 + 93784
        await status.Availability(bot).change(True, guilds)
        assert sender.await_count == 3
        assert sender.await_args_list[1].kwargs["title"] == "Bot çevrimdışı"
        assert sender.await_args.kwargs["fields"][-1] == (
            "Kapalı kaldığı süre",
            "1 gün 2 saat 3 dakika 4 saniye",
        )
        assert status.read(bot.store, 2) is None

    asyncio.run(check())


def test_gateway_callbacks(env, monkeypatch):
    bot, clock, sender = env
    guild = Obj(id=1, unavailable=False)
    monkeypatch.setattr(type(bot), "guilds", property(lambda self: [guild]))

    async def check():
        await bot.on_resumed()
        sender.side_effect = OSError()
        await bot.on_disconnect()
        clock.now += 45
        sender.side_effect = None
        await bot.on_resumed()
        await bot.on_resumed()
        assert sender.await_count == 3
        assert sender.await_args.kwargs["fields"][-1][1].endswith("45 saniye")
        await bot.close()
        assert not status.read(bot.store, 1)["online"]

    asyncio.run(check())


def test_power_loss_is_estimated(env):
    bot, clock, sender = env

    async def check():
        await bot.availability.change(True, [Obj(id=1)])
        clock.now += 30
        bot.availability.heartbeat()
        clock.now += 10
        await status.Availability(bot).change(True, [Obj(id=1)])
        assert sender.await_args.kwargs["fields"][-1] == (
            "Tahmini kesinti",
            "0 gün 0 saat 0 dakika 10 saniye",
        )

    asyncio.run(check())


@pytest.mark.parametrize("public", [True, False])
def test_stop_hook_checks_private_route(env, public):
    bot, _, _ = env
    store = bot.store
    store.put(1, "log", 45)
    status.save(store, 1, True, 100)
    (job,) = pending(store, {1})
    assert not status.read(store, 1)["online"]
    member = Obj(id=3)
    channel = Mock(spec=discord.TextChannel)
    guild = Obj(
        id=1,
        roles=[],
        default_role=Obj(id=1),
        fetch_member=AsyncMock(return_value=member),
        fetch_channel=AsyncMock(return_value=channel),
    )
    channel.guild = guild
    channel.overwrites = {}
    channel.permissions_for.side_effect = lambda who: discord.Permissions(
        view_channel=public or who is member, send_messages=True, embed_links=True
    )
    channel.send = AsyncMock(return_value=Obj(id=11))
    client = Obj(user=member, fetch_guild=AsyncMock(return_value=guild))
    asyncio.run(deliver(client, store, *job))
    assert channel.send.await_count == int(not public)
    assert status.read(store, 1)["sent"] is not public
    assert store.db.execute("SELECT count(*) FROM audit_index").fetchone()[0] == int(not public)
    store.put(1, "log:bot", 0)
    assert not list(pending(store, {1}))


def test_connection_cards_survive_database_reopen(tmp_path, monkeypatch):
    """İlk kaydın eksikliğini açıkla, servis tekrar açılınca gerçek süreyi göster."""
    path = tmp_path / "bot.sqlite3"
    guild = Obj(id=1)
    now = Obj(value=100)
    monkeypatch.setattr(status, "time", Obj(time=lambda: now.value))
    send = AsyncMock(return_value=True)
    monkeypatch.setattr(status, "audit_event", send)

    async def run():
        store = Store(path)
        first = status.Availability(Obj(store=store, allowed={1}))
        await first.change(True, [guild])
        assert "Takip başladı" in dict(send.await_args.kwargs["fields"])["Kapalı kaldığı süre"]
        now.value = 205
        await first.change(False, [guild])
        store.db.close()
        now.value = 270
        store = Store(path)
        await status.Availability(Obj(store=store, allowed={1})).change(True, [guild])
        assert (
            dict(send.await_args.kwargs["fields"])["Kapalı kaldığı süre"]
            == "0 gün 0 saat 1 dakika 5 saniye"
        )
        store.db.close()

    asyncio.run(run())


def test_brief_gateway_flap_and_shutdown(env):
    bot, clock, sender = env
    state = bot.availability
    guilds = [Obj(id=1)]

    async def check():
        await state.change(True, guilds)
        for delay in (0, 14):
            await state.change(False, guilds, gateway=True)
            await state.change(False, guilds, gateway=True)
            clock.now += delay
            await state.change(True, guilds)
            assert not state.waiting and status.read(bot.store, 1)["online"]
            assert sender.await_count == 1
        await state.change(False, guilds, gateway=True)
        await state.change(False, guilds)
        assert not state.waiting and sender.await_count == 2
        assert status.read(bot.store, 1)["sent"]

    asyncio.run(check())


def test_sustained_gateway_loss(env, monkeypatch):
    bot, clock, sender = env
    state = bot.availability
    guilds = [Obj(id=1)]
    monkeypatch.setattr(status, "GRACE", 0)

    async def check():
        await state.change(True, guilds)
        await state.change(False, guilds, gateway=True)
        clock.now += 21
        await state.waiting[1]
        assert sender.await_count == 2 and status.read(bot.store, 1)["stamp"] == 100
        await state.change(True, guilds)
        assert sender.await_count == 3
        assert sender.await_args.kwargs["fields"][-1][1].endswith("21 saniye")

    asyncio.run(check())


def test_delivery_cycle(env, monkeypatch):
    from core import outage

    bot, clock, sender = env
    old = "a" * 40
    new = "b" * 40
    monkeypatch.setattr(outage, "MANAGED", True)
    monkeypatch.setattr(outage, "REVISION", old)
    monkeypatch.setenv("SERVICE_RESULT", "success")
    monkeypatch.setattr(
        outage.subprocess,
        "check_output",
        lambda *a, **kw: f"hb-delivery@{new}.service loaded activating start deployment",
    )
    status.save(bot.store, 1, True, 85)
    bot.store.put(1, "log", 45)
    monkeypatch.setattr("deploy.offline.time", Obj(time=lambda: clock.now))
    assert list(pending(bot.store, {1})) == [(1, 45, 100)]
    last = status.read(bot.store, 1)
    assert status.offline_card(100, last)["title"] == "Planlı bakım"
    assert outage.recovery(last, old)[0] == "Hedef sürüm devrede değil"
    status.save(bot.store, 1, False, 100, True)
    monkeypatch.setattr(outage, "REVISION", new)
    clock.now += 10
    asyncio.run(bot.availability.change(True, [Obj(id=1)]))
    card = sender.await_args.kwargs
    assert card["title"] == "Güncelleme tamamlandı"
    assert new[:8] in str(card["fields"]) and old[:8] in str(card["fields"])
    assert dict(card["fields"])["Kapalı kaldığı süre"].endswith("10 saniye")


def test_outage_sources(monkeypatch):
    from core import outage

    monkeypatch.setattr(outage, "BOOT", "boot2")
    monkeypatch.setenv("SERVICE_RESULT", "exit-code")
    monkeypatch.setenv("EXIT_STATUS", "1")
    state = dict(online=False, **outage.stop_context())
    assert status.offline_card(1, state)["title"] == "Beklenmeyen kapanma"
    assert "exit-code" in str(outage.recovery(state, None))
    assert outage.recovery(dict(state, boot="boot1"), None)[0] == "VPS yeniden başlatıldı"
    assert "Gateway" in outage.recovery({"online": False, "cause": "gateway"}, None)[0]
    assert "Gateway" in status.offline_card(1, {"cause": "gateway"})["title"]


def test_no_delivery_guess(monkeypatch):
    from core import outage

    monkeypatch.setattr(outage, "MANAGED", True)
    monkeypatch.setenv("SERVICE_RESULT", "success")
    monkeypatch.setattr(outage.subprocess, "check_output", Mock(side_effect=OSError))
    assert outage.stop_context() == {"cause": "stop"}
