"""Yıl özetine kaynak olan kayıt ve raporlar."""

import asyncio
import json
import time
from datetime import date, datetime
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest

from cogs.stats import Stats
from database.modules import balance
from database.release import finish_game, prune
from database.store import Denied, Store
from services import stats_report as report
from services.ranking import LOCAL, Ranking
from services.stats import Recorder, emojis, measure


# Boş veritabanında istatistik kaydedici hazırlar ve sonunda kapatır.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, services.ranking.Ranking, services.stats.Recorder.
@pytest.fixture
def data():
    store = Store(":memory:")
    Ranking(store)
    yield Recorder(store)
    store.db.close()


# Türkiye saatindeki tarihi zaman damgasına çevirir.
# Çağıran: test_messages, test_voice_splits_hours_and_years, test_voice_gaps_and_sessions,
# test_temporary_rooms_merge.
def at(*parts):
    return int(datetime(*parts, tzinfo=LOCAL).timestamp())


# Üyenin ses odasındaki konumunu ve durumunu kısa biçimde üretir.
# Çağıran: test_voice_splits_hours_and_years, test_voice_gaps_and_sessions,
# test_temporary_rooms_merge, test_switch_off.
def seat(cid, name="Oyun", afk=False, alone=False, muted=False):
    return (cid, name, afk, alone, muted, False, False, False)


# Sabit bugüne göre rapor dönemini hesaplar.
# Çağıran: test_messages, test_voice_splits_hours_and_years, test_voice_gaps_and_sessions,
# test_temporary_rooms_merge ve 1 yer daha.
# Kullandığı: services.stats_report.window.
def span(period="year", day="2026-12-31"):
    with patch("services.stats_report.today", return_value=date(2027, 1, 20)):
        return report.window({"period": period, "date": day})


# Sayılacak sahte Discord mesajını istenen değişikliklerle üretir.
# Çağıran: test_messages, test_switch_off, test_file_reader_and_panel.run,
# test_command_hides_private_channels.run.
def message(uid=5, text="Selam ekip 🎉", cid=11, **changes):
    values = {
        "guild": Obj(id=1),
        "author": Obj(id=uid, bot=False),
        "channel": Obj(id=cid, name="sohbet"),
        "content": text,
        "webhook_id": None,
        "is_system": lambda: False,
        "reference": None,
        "type": discord.MessageType.default,
        "attachments": [],
        "stickers": [],
        "mentions": [],
        "raw_mentions": [],
    }
    return Obj(**values | changes)


# Kelime, harf ve emoji sayımının etiket ile bağlantıları ayırdığını sınar.
# Kullandığı: services.stats.measure, services.stats.emojis.
def test_text_measures():
    assert measure("Selam <@123> <:kedi:123456789012345678> https://a.com/x dünya!") == (2, 11)
    assert emojis("🎉🎉 <a:kedi:123456789012345678> 👨‍👩‍👧 🇹🇷 1 #") == {
        "🎉": 2,
        "<a:kedi:123456789012345678>": 1,
        "👨‍👩‍👧": 1,
        "🇹🇷": 1,
    }


# Mesaj özelliklerinin sayıldığını ve mesaj metninin saklanmadığını sınar.
# Kullandığı: at, message, services.stats_report.member, span.
def test_messages(data):
    now = at(2026, 12, 31, 2, 5)
    other = Obj(id=6, bot=False)
    data.message(message(), now)
    data.message(
        message(
            text="<@6> bak https://a.com",
            channel=Obj(id=99, name="konu", parent=Obj(id=11, name="sohbet")),
            type=discord.MessageType.reply,
            reference=Obj(resolved=Obj(author=other)),
            mentions=[other],
            raw_mentions=[6],
            attachments=[1, 2],
        ),
        now,
    )
    data.message(message(webhook_id=3), now)
    result = report.member(data.db, 1, span(), 5)
    values = result["values"]
    assert (values["messages"], values["words"], values["files"], values["links"]) == (2, 3, 2, 1)
    assert values["replies"] == values["mentions"] == values["emoji"] == 1
    assert values["nightText"] == 2 and result["peak"] == 2
    # Konudaki mesaj ana kanala yazılır.
    assert [(r["id"], r["value"]) for r in result["textRooms"]] == [("11", 2)]
    assert result["talks"] == [[6, 2]]
    # Mesaj metni hiçbir tabloda bulunmamalı.
    assert "Selam" not in "\n".join(data.db.iterdump())


# Ses süresinin saat ve yıl sınırında bölündüğünü, AFK'nin ayrı sayıldığını sınar.
# Kullandığı: at, seat, services.stats_report.member, span, services.stats_report.server.
def test_voice_splits_hours_and_years(data):
    start = at(2026, 12, 31, 23, 59, 40)
    data.voice(1, {5: seat(20), 6: seat(20, muted=True), 7: seat(30, "AFK", afk=True)}, start)
    data.voice(1, {5: seat(21, "Müzik", alone=True)}, start + 40)
    data.voice(1, {}, start + 60)
    old, new = (
        report.member(data.db, 1, span(), 5),
        report.member(data.db, 1, span(day="2027-01-10"), 5),
    )
    assert old["values"]["voice"] == 20 and new["values"]["voice"] == 40
    assert new["values"]["alone"] == 20 and new["values"]["nightVoice"] == 40
    assert [(r["name"], r["value"]) for r in new["voiceRooms"]] == [("Oyun", 20), ("Müzik", 20)]
    assert old["friends"] == [[6, 20]]
    assert old["longest"] == [start, 60]
    people = report.server(data.db, 1, span())["people"]
    assert people[6]["muted"] == 20
    assert people[7]["afk"] == 20 and people[7]["voice"] == 0 and people[7]["sessions"] == 0


# Kısa kesintinin aynı oturumda kaldığını ve kesinti süresinin sayılmadığını doğrular.
# Kullandığı: at, seat, services.stats_report.member, span.
def test_voice_gaps_and_sessions(data):
    start = at(2026, 5, 4, 12)
    data.voice(1, {5: seat(20)}, start)
    data.voice(1, {5: seat(20)}, start + 60)
    # Uzun kesinti süreye eklenmez. Beş dakikadan kısa aralık aynı oturumdur.
    data.voice(1, {5: seat(20)}, start + 200)
    data.voice(1, {5: seat(20)}, start + 230)
    data.voice(1, {5: seat(20)}, start + 1000)
    data.voice(1, {}, start + 1010)
    values = report.member(data.db, 1, span(), 5)["values"]
    assert (values["voice"], values["sessions"], values["longest"]) == (100, 2, 90)


# Kişisel odaların istatistikte tek satırda toplandığını sınar.
# Kullandığı: at, seat, services.stats_report.member, span.
def test_temporary_rooms_merge(data):
    start = at(2026, 5, 4, 12)
    for n, cid in enumerate((41, 42)):
        data.store.put(1, f"room:{cid}", 5)
        data.voice(1, {5: seat(cid, f"oda {cid}")}, start + n * 1000)
        data.voice(1, {}, start + n * 1000 + 30)
        data.store.put(1, f"room:{cid}", None)
    # Kayıt silindikten sonra gelen son örnek türü değiştirmemeli.
    data.names.clear()
    data.voice(1, {5: seat(42, "oda 42")}, start + 5000)
    data.voice(1, {}, start + 5030)
    rooms = report.member(data.db, 1, span(), 5)["voiceRooms"]
    assert [(r["id"], r["name"], r["value"]) for r in rooms] == [("0", report.ROOMS, 90)]


# İstatistik kapalıyken hiçbir hareketin kaydedilmediğini doğrular.
# Kullandığı: message, seat, services.stats.Recorder.reaction, database.modules.balance.
def test_switch_off(data):
    data.store.put(1, "stats", "0")
    data.message(message())
    data.voice(1, {5: seat(20)}, 1000)
    data.voice(1, {}, 1030)
    data.reaction(1, 5, 9, "⭐", 6)
    data.command(1, 5, "ping")
    data.server(1, "joins", 10)
    balance(data.db, 1, 5, True)
    for name in ("text", "voice", "count", "server", "pair", "session"):
        assert not data.db.execute(f"SELECT * FROM stat_{name}").fetchall()


# Tepki, komut, oyun, coin ve üye sayaçlarının doğru toplandığını sınar.
# Kullandığı: services.stats.Recorder.reaction, database.modules.balance,
# database.release.finish_game, database.release.prune, services.stats_report.server ve 1 yer daha.
def test_reactions_and_counters(data):
    for _ in range(3):
        data.reaction(1, 5, 9, "⭐", 6)
    data.reaction(1, 5, 9, "🎉", 5)
    data.command(1, 5, "ping")
    balance(data.db, 1, 5, True)
    with data.db:
        finish_game(data.db, 1, 5, "zar", 10, 10)
        finish_game(data.db, 1, 5, "zar", 10, -10)
        data.db.execute(
            "INSERT INTO ledger(guild,user,delta,total,reason) VALUES(1,5,500,0,'Bankadan çekme')"
        )
        for online in (12, 7):
            data.db.execute("INSERT OR REPLACE INTO presence_samples VALUES(1,300,?,50)", (online,))
        data.db.execute("UPDATE ledger SET created=0")
    prune(data.db)
    result = report.server(data.db, 1, report.window({"period": "day"}))
    mine = result["people"][5]
    assert (mine["reactGiven"], mine["reactGot"], mine["commands"]) == (2, 0, 1)
    assert (mine["games"], mine["wins"], mine["coinIn"]) == (2, 1, 50)
    assert result["people"][6]["reactGot"] == 1
    assert result["games"] == [["zar", 2]] and result["growth"]["peakOnline"] == 12


# Rapor dönemlerinin eşit uzunlukta karşılaştırıldığını ve hatalı tarihin reddedildiğini sınar.
# Kullandığı: span, database.store.Denied, services.stats_report.window,
# services.stats_report.server.
def test_windows(data):
    assert span("month", "2026-12-05").compare == ("2026-11-01", "2026-12-01")
    # Süren dönem, önceki dönemin yalnızca aynı uzunluktaki bölümüyle karşılaştırılır.
    assert span("month", "2027-01-20").compare == ("2026-12-01", "2026-12-21")
    assert span("month", "2027-01-20").after is None and span("all").before is None
    for bad in (
        {"period": "x"},
        {"period": []},
        {"date": "2999-01-01"},
        {"date": 5},
        {"date": "0001-01-01"},
    ):
        with pytest.raises(Denied):
            report.window(bad)
    for period in ("day", "week", "month", "year", "all"):
        report.server(data.db, 1, report.window({"period": period}))


# Panelin dosyadaki istatistikleri okuyup sunucu ve üye raporu verdiğini sınar.
def test_file_reader_and_panel(tmp_path):
    # Kayıtlı mesajla sunucu ve üye raporlarını ister.
    # Çağıran: test_file_reader_and_panel.
    # Kullandığı: database.store.Store, services.stats.Recorder, message,
    # services.stats_report.panel, database.store.Denied.
    async def run():
        store = Store(tmp_path / "x y?.sqlite3")
        recorder = Recorder(store)
        recorder.message(message())
        guild = Obj(
            id=1,
            get_member=lambda uid: Obj(display_name="Ada") if uid == 5 else None,
            get_channel=lambda cid: None,
        )
        bot = Obj(store=store)
        page = await report.panel(bot, guild, {"period": "year"})
        json.dumps(page)
        assert page["names"] == {"5": "Ada"} and page["people"][0][0] == "5"
        assert len(page["people"][0]) == len(page["metrics"]) + 1
        assert page["textRooms"][0]["name"] == "sohbet"
        one = await report.panel(bot, guild, {"period": "week", "member": "5"})
        json.dumps(one)
        assert one["values"]["messages"] == 1 and one["ranks"]["messages"] == 1
        with pytest.raises(Denied):
            await report.panel(bot, guild, {"member": 5})
        store.db.close()

    asyncio.run(run())


# İstatistik komutunun gizli kanalın adını veya kimliğini göstermediğini sınar.
def test_command_hides_private_channels(data):
    # Komutu sunucu, üye ve bot hedefiyle çalıştırır.
    # Çağıran: test_command_hides_private_channels.
    # Kullandığı: message, cogs.stats.Stats, database.store.Denied.
    async def run():
        store = data.store
        data.message(message(cid=11))
        data.message(message(cid=12, channel=Obj(id=12, name="gizli")))
        now = int(time.time())
        data.voice(1, {5: seat(11, muted=True)}, now - 60)
        data.voice(1, {}, now)
        cog = Stats(Obj(store=store, allowed={1}, is_ready=lambda: True))

        # Yalnızca tek kanalı herkese görünür yapan sahte kanal üretir.
        # Çağıran: test_command_hides_private_channels.run.
        def channel(cid):
            return Obj(permissions_for=lambda who: Obj(view_channel=cid == 11))

        guild = MagicMock(id=1, unavailable=False, voice_channels=[], stage_channels=[])
        guild.get_channel = channel
        user = MagicMock(id=5, bot=False, display_name="Ada")
        user.display_avatar.url = "https://cdn.discordapp.com/embed/avatars/1.png"
        i = MagicMock(guild=guild, guild_id=1, user=user, client=Obj(allowed={1}, store=store))
        i.extras = {}
        i.response.defer = AsyncMock()
        for target in (None, user):
            with patch("cogs.stats.personal", AsyncMock()) as sent:
                await cog.stats.callback(cog, i, target, "week")
            card = json.dumps(sent.call_args.kwargs["embed"].to_dict(), ensure_ascii=False)
            assert "<#11>" in card and "<#12>" not in card and "gizli" not in card
            assert ("Mikrofonu kapalı süre · **1 dk** · %100" in card) is bool(target)
        with pytest.raises(Denied):
            await cog.stats.callback(cog, i, Obj(bot=True), "week")

    asyncio.run(run())


# Ses kaydının yalnızlık, susturma ve AFK durumunu alıp botları saymadığını sınar.
def test_snapshot(data):
    # Ses durumu istenen özellikleri taşıyan sahte üye üretir.
    # Çağıran: test_snapshot.
    def person(uid, bot=False, **state):
        flags = dict.fromkeys(
            ("self_mute", "mute", "self_deaf", "deaf", "self_stream", "self_video"), False
        )
        return Obj(id=uid, bot=bot, voice=Obj(**flags | state))

    lounge = Obj(id=1, name="A", members=[person(5, self_mute=True), person(9, bot=True)])
    away = Obj(id=2, name="AFK", members=[person(6), person(7)])
    guild = Obj(voice_channels=[lounge, away], stage_channels=[], afk_channel=away)
    people = data.snapshot(guild)
    assert people[5] == (1, "A", False, True, True, False, False, False)
    assert people[6][2] and 9 not in people
