"""Ses oturumunun tek kartta sonuçlanmasını ve kesinti senaryolarını doğrula."""

import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

from cogs.guard import Guard
from database.store import Store
from services import voice_log


@pytest.fixture
def context(monkeypatch):
    db = Store(":memory:")
    clock = Obj(now=100)
    monkeypatch.setattr(voice_log, "time", Obj(time=lambda: clock.now))
    a = Obj(id=11, name="Ana salon", voice_states={})
    b = Obj(id=12, name="Takım", voice_states={})
    member = Obj(id=101, bot=False)
    guild = Obj(id=1, voice_channels=[a, b], stage_channels=[], get_member=lambda uid: member)
    member.guild = guild
    send = AsyncMock()
    monkeypatch.setattr("cogs.guard.audit_event", send)
    guard = Guard(Obj(store=db, allowed={1}))
    guard.update_rooms = AsyncMock()
    try:
        yield guard, member, clock, a, b, send
    finally:
        db.db.close()


def voice(room, session="abc"):
    return Obj(channel=room, session_id=session)


def test_summary_on_exit_only(context):
    guard, member, clock, a, b, send = context

    async def run():
        for old, new, stamp in [
            (None, a, 100),
            (a, a, 105),
            (a, b, 110),
            (b, a, 130),
            (a, None, 160),
        ]:
            clock.now = stamp
            send.assert_not_called()
            await guard.on_voice_state_update(member, voice(old), voice(new))

    asyncio.run(run())
    send.assert_awaited_once()
    card = send.await_args.kwargs
    fields = dict(card["fields"])
    assert "00:01:00" in card["text"] and "2 oda" in card["text"]
    assert "<t:100:T>" in fields["Giriş"] and "<t:160:T>" in fields["Çıkış"]
    assert "`00:00:40`  Ana salon" in fields["Oda süreleri"]
    assert "`00:00:20`  Takım" in fields["Oda süreleri"]
    assert "<@101>" in fields["Üye"]
    assert guard.update_rooms.await_count == 4
    assert guard.bot.store.get(1, "voice_session:101") is None


@pytest.mark.parametrize("same", [True, False])
def test_recovery(context, same):
    guard, member, clock, a, _, _ = context
    db = guard.bot.store
    voice_log.transition(db, 101, 1, voice(None), voice(a))
    clock.now = 150
    a.voice_states[101] = voice(a, "abc" if same else "xyz")
    voice_log.restore(db, member.guild)
    clock.now = 170
    report = voice_log.transition(db, 101, 1, a.voice_states[101], voice(None))
    assert ("00:01:10" if same else "00:00:20") in report["text"]
    assert ("Giriş" if same else "İlk gözlem") in dict(report["fields"])


def test_departed_during_restart(context):
    guard, member, _, a, _, _ = context
    db = guard.bot.store
    voice_log.transition(db, 101, 1, voice(None), voice(a))
    voice_log.restore(db, member.guild)
    assert db.get(1, "voice_session:101") is None


def test_many_rooms(context):
    guard, _, clock, _, _, _ = context
    db = guard.bot.store
    before = voice(None)
    for i in range(100):
        after = voice(Obj(id=i, name="*" * 100))
        voice_log.transition(db, 101, 1, before, after)
        before = after
        clock.now += 1
    report = voice_log.transition(db, 101, 1, before, voice(None))
    assert "100 oda" in report["text"]
    assert all(len(value) <= 1024 for _, value in report["fields"])
    assert sum(len(value) for _, value in report["fields"]) < 5000
