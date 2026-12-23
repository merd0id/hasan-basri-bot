"""Ses oturumunun tek kartta sonuçlanmasını ve kesinti senaryolarını doğrula."""

import asyncio
import json
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, create_autospec

import discord
import pytest

from cogs.guard import Guard
from core.audit import audit_event
from database.store import Store
from services import voice_log


# Saati ilerletilebilen iki odalı ses kaydı testini hazırlar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, cogs.guard.Guard.
@pytest.fixture
def context(monkeypatch):
    db = Store(":memory:")
    clock = Obj(now=100)
    monkeypatch.setattr(voice_log, "time", Obj(time=lambda: clock.now))
    a = Obj(id=11, name="Ana salon", voice_states={})
    b = Obj(id=12, name="Takım", voice_states={})
    member = Obj(
        id=101,
        bot=False,
        display_name="Tester",
        display_avatar=Obj(url="https://example.org/a.png"),
    )
    guild = Obj(id=1, voice_channels=[a, b], stage_channels=[], get_member=lambda uid: member)
    member.guild = guild
    # Gerçek imzayı denetle. Kaldırılan bir parametre testte de hata versin.
    send = create_autospec(audit_event)
    monkeypatch.setattr("cogs.guard.audit_event", send)
    guard = Guard(Obj(store=db, allowed={1}))
    guard.update_rooms = AsyncMock()
    try:
        yield guard, member, clock, a, b, send
    finally:
        db.db.close()


# Verilen odadaki sahte ses oturumunu üretir.
# Çağıran: test_summary_on_exit_only.run, test_recovery, test_departed_during_restart,
# test_many_rooms ve 2 yer daha.
def voice(room, session="abc", **modes):
    return Obj(channel=room, session_id=session, **modes)


# Oda değişimlerinin tek kartta toplandığını ve yalnızca çıkışta gönderildiğini sınar.
# Kullandığı: cogs.guard.Guard.update_rooms.
def test_summary_on_exit_only(context):
    guard, member, clock, a, b, send = context

    # Üyeyi iki oda arasında dolaştırıp sesten çıkarır.
    # Çağıran: test_summary_on_exit_only.
    # Kullandığı: voice.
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


# Çıkış kartının gerçek kart üreticisinden geçip üyenin adı ve resmiyle gönderildiğini sınar.
# Kullandığı: voice, core.audit.audit_event.
def test_exit_card_is_sent(context, monkeypatch):
    guard, member, clock, a, _, _ = context
    send = AsyncMock(return_value=Obj(id=500))
    channel = Obj(id=70, send=send, permissions_for=lambda _: discord.Permissions.all())
    monkeypatch.setattr("core.audit.destination", lambda *_: (channel, "ok"))
    monkeypatch.setattr("cogs.guard.audit_event", audit_event)

    # Üyeyi bir odaya sokup çıkarır.
    # Çağıran: test_exit_card_is_sent.
    # Kullandığı: voice.
    async def run():
        await guard.on_voice_state_update(member, voice(None), voice(a))
        clock.now = 160
        await guard.on_voice_state_update(member, voice(a), voice(None))

    asyncio.run(run())
    send.assert_awaited_once()
    card = send.await_args.kwargs["embed"]
    assert card.author.name == "Tester · Ses oturumu sona erdi" and card.author.icon_url
    assert "00:01:00" in card.description
    row = guard.bot.store.db.execute("SELECT title,subject FROM log_detail").fetchone()
    assert row == ("Ses oturumu sona erdi", 101)


# Mikrofon ve kulaklık sürelerinin harekete ve toplama yazıldığını sınar. Seste kapalı girilen
# mikrofon da sayılır.
# Kullandığı: voice, services.voice_log.transition, services.voice_log.activity.
def test_mode_durations(context):
    guard, _, clock, a, b, _ = context
    db = guard.bot.store
    muted, deaf = voice(a, self_mute=True), voice(a, self_mute=True, self_deaf=True)
    voice_log.transition(db, 101, 1, voice(None), muted)
    clock.now = 110
    voice_log.activity(db, 101, 1, muted, deaf)
    clock.now = 130
    voice_log.activity(db, 101, 1, deaf, voice(a))
    clock.now = 140
    voice_log.activity(db, 101, 1, voice(a), voice(a, self_stream=True))
    # Yayın oda değişiminde sürer, çıkışta kapanır.
    clock.now = 150
    streaming = voice(b, self_stream=True)
    voice_log.transition(db, 101, 1, voice(a, self_stream=True), streaming)
    clock.now = 200
    fields = dict(voice_log.transition(db, 101, 1, streaming, voice(None))["fields"])
    moves = fields["Son hareketler"]
    assert "Kulaklık kapandı" in moves and "Mikrofon açıldı · 00:00:30 kapalı kaldı" in moves
    assert "Kulaklık açıldı · 00:00:20 kapalı kaldı" in moves
    assert fields["🎚️ Durum süreleri"].splitlines() == [
        "📺 Yayın · **00:01:00** · %60.0",
        "🔇 Mikrofon kapalı · **00:00:30** · %30.0",
        "🙉 Kulaklık kapalı · **00:00:20** · %20.0",
    ]


# Bot kapalıyken açılan mikrofonun son görülme anına kadar sayıldığını, süren kulaklığın
# kesilmediğini sınar. Önceki sürümden kalan kayıt da hata vermez.
# Kullandığı: voice, services.voice_log.transition, services.voice_log.restore.
def test_modes_after_restart(context):
    guard, member, clock, a, _, _ = context
    db = guard.bot.store
    voice_log.transition(db, 101, 1, voice(None), voice(a, self_mute=True, self_deaf=True))
    db.put(1, "voice_checkpoint", 130)
    clock.now = 160
    a.voice_states[101] = voice(a, self_deaf=True)
    voice_log.restore(db, member.guild)
    clock.now = 200
    modes = dict(voice_log.transition(db, 101, 1, voice(a), voice(None))["fields"])
    assert "Mikrofon kapalı · **00:00:30**" in modes["🎚️ Durum süreleri"]
    assert "Kulaklık kapalı · **00:01:40**" in modes["🎚️ Durum süreleri"]
    old = voice_log.start(a, 200, voice_log.session_key(voice(a)))
    db.put(1, "voice_session:101", json.dumps(old))
    voice_log.activity(db, 101, 1, voice(a, self_mute=True), voice(a))
    clock.now = 210
    fields = dict(voice_log.transition(db, 101, 1, voice(a), voice(None))["fields"])
    assert fields["Son hareketler"].endswith("Mikrofon açıldı")
    assert "🎚️ Durum süreleri" not in fields


# Yeniden başlatmada aynı ses oturumunun sürdüğünü, yenisinin baştan sayıldığını sınar.
# Kullandığı: services.voice_log.transition, voice, services.voice_log.restore.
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
    assert "yaklaşık" not in report["text"]
    assert ("Giriş" if same else "İlk gözlem") in dict(report["fields"])


# Bot kapalıyken sesten ayrılan üyenin açık kaydının silindiğini doğrular.
# Kullandığı: services.voice_log.transition, voice, services.voice_log.restore.
def test_departed_during_restart(context):
    guard, member, _, a, _, _ = context
    db = guard.bot.store
    voice_log.transition(db, 101, 1, voice(None), voice(a))
    voice_log.restore(db, member.guild)
    assert db.get(1, "voice_session:101") is None


# Yüz oda değiştiren üyenin kartının Discord sınırına sığdığını sınar.
# Kullandığı: voice, services.voice_log.transition.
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


# Yetkilinin taşıdığı üyenin doğru denetim kaydıyla eşleştirildiğini sınar.
def test_exact_voice_moves(monkeypatch):
    import datetime

    from cogs.safety import Safety

    # Üç ses hareketini kayıtlarla eşleştirir, belirsiz olanı da dener.
    # Çağıran: test_exact_voice_moves.
    # Kullandığı: cogs.safety.Safety, voice, cogs.safety.Safety.on_audit_log_entry_create,
    # cogs.safety.Safety.voice_subject.
    async def run():
        send = AsyncMock()
        monkeypatch.setattr("cogs.safety.audit_event", send)
        monkeypatch.setattr("cogs.safety.time", Obj(time=lambda: 102))
        fetch = AsyncMock(
            return_value={
                "audit_log_entries": [
                    {"id": "900", "options": {"member_id": "404"}},
                    {"id": "800", "options": {"member_id": "101"}},
                    {"id": "801", "options": {"member_id": "101"}},
                ]
            }
        )
        safety = Safety(Obj(allowed={1}, store=None, http=Obj(get_audit_logs=fetch)))
        g = Obj(id=1)
        a, b = Obj(id=11), Obj(id=12)
        for uid, start, end in [(101, a, b), (404, a, b), (101, b, a)]:
            await safety.on_voice_state_update(Obj(guild=g, id=uid), voice(start), voice(end))
        for i, target, expected in [
            (800, b, "<#11> → <#12>"),
            (801, a, "<#12> → <#11>"),
            (802, b, None),
        ]:
            entry = Obj(
                id=i,
                guild=g,
                action=Obj(name="member_move", value=26),
                user_id=55,
                extra=Obj(channel=target, count=1),
                created_at=datetime.datetime.fromtimestamp(100, datetime.UTC),
            )
            await safety.on_audit_log_entry_create(entry)
            card = send.await_args.kwargs
            assert card["actor_id"] == 55 and card["event_time"] == entry.created_at
            fields = dict(card["fields"])
            if expected:
                assert card["subject_id"] == 101 and "<@101>" in fields["Taşınan üye"]
                assert fields["Oda geçişi"] == expected
            else:
                assert card["subject_id"] is None and "Taşınan üye" not in fields
        entry.extra.count = 2
        assert await safety.voice_subject(entry) is None
        assert fetch.await_count == 3

    asyncio.run(run())


# Bot kapalıyken oda değiştiren üyenin sürelerinin son görülme anına göre ayrıldığını sınar.
# Kullandığı: services.voice_log.transition, voice, services.voice_log.restore.
def test_restore_moved_during_gap(context):
    guard, member, clock, a, b, _ = context
    store = guard.bot.store
    voice_log.transition(store, 101, 1, voice(None), voice(a))
    store.put(1, "voice_checkpoint", 130)
    clock.now = 150
    b.voice_states[101] = voice(b)
    voice_log.restore(store, member.guild)
    clock.now = 160
    report = voice_log.transition(store, 101, 1, voice(b), voice(None))
    assert "00:00:40" in report["text"] and "00:00:20" in report["text"]
    assert "00:00:30" in dict(report["fields"])["Oda süreleri"]
