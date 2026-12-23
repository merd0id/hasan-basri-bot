"""Zaman yazımı, alan önerileri, sağ tık yıldızı ve yerinde güncellenen onay."""

import asyncio
import json
import time
from datetime import datetime
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import discord
import pytest

from cogs import context_menus as menus
from core import suggest
from core.screens import personal
from core.ui import Confirmation, confirm, reply
from core.when import TR, parse_when
from database.store import Denied
from tests.test_context_menus import bot, interaction, member, message  # noqa: F401

# 23 Aralık 2026 Çarşamba 14:30:20
NOW = datetime(2026, 12, 23, 14, 30, 20, tzinfo=TR).timestamp()


# Zaman yazısını sabit saate göre okuyup karşılaştırılacak tarihe çevirir.
# Çağıran: test_when.
# Kullandığı: core.when.parse_when.
def shown(text):
    return f"{datetime.fromtimestamp(parse_when(text, NOW), TR):%d.%m.%Y %H:%M}"


# Türkçe zaman yazımlarının beklenen tarihe çevrildiğini sınar.
# Kullandığı: shown.
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("30", "23.12.2026 15:00"),
        ("30 dk", "23.12.2026 15:00"),
        ("2 saat", "23.12.2026 16:30"),
        ("2 SAAT sonra", "23.12.2026 16:30"),
        ("1 saat 30 dakika", "23.12.2026 16:00"),
        ("1,5 saat", "23.12.2026 16:00"),
        ("bir buçuk saat", "23.12.2026 16:00"),
        ("yarım saat", "23.12.2026 15:00"),
        ("3 gün", "26.12.2026 14:30"),
        ("1 hafta", "30.12.2026 14:30"),
        ("yarın 20:00", "24.12.2026 20:00"),
        ("YARIN 20.00", "24.12.2026 20:00"),
        ("yarin saat 8", "24.12.2026 08:00"),
        ("bugün 21:15", "23.12.2026 21:15"),
        ("20:00", "23.12.2026 20:00"),
        ("20:00’de", "23.12.2026 20:00"),
        ("09:00", "24.12.2026 09:00"),
        ("cuma 19:30", "25.12.2026 19:30"),
        ("çarşamba 10:00", "30.12.2026 10:00"),
        ("Çarşamba 20:00", "23.12.2026 20:00"),
        ("25.12 18:00", "25.12.2026 18:00"),
        ("05.01 18:00", "05.01.2027 18:00"),
        ("25.12.2026 18:00", "25.12.2026 18:00"),
        ("30 gün", "22.01.2027 14:30"),
    ],
)
def test_when(text, expected):
    assert shown(text) == expected


# Geçersiz veya geçmiş zamanlarda anlaşılır hata verildiğini doğrular.
# Kullandığı: database.store.Denied, core.when.parse_when.
@pytest.mark.parametrize(
    ("text", "hint"),
    [
        ("yarın", "Saati de yaz"),
        ("bugün 10:00", "geçti"),
        ("25:00", "Böyle bir"),
        ("31.02 10:00", "Böyle bir"),
        ("31 gün", "30 gün"),
        ("99999 hafta", "30 gün"),
        ("01.12.2026 10:00", "geçti"),
        ("0", "1 dakika"),
        ("-5", "anlayamadım"),
        ("bir ara", "anlayamadım"),
        ("2 saat falan", "anlayamadım"),
        ("", "anlayamadım"),
    ],
)
def test_when_rejects(text, hint):
    with pytest.raises(Denied, match=hint):
        parse_when(text, NOW)


# Belirli komutta öneri isteyen sahte kullanıcı etkileşimi kurar.
# Çağıran: test_time_suggestions.run, test_reminder_flow.run, test_private_lists_follow_access.run,
# test_topic_and_title_suggestions.run.
# Kullandığı: tests.test_context_menus.interaction.
def asking(bot, user, name, **fields):  # noqa: F811
    i = interaction(bot, user)
    i.command, i.namespace = Obj(name=name), Obj(**fields)
    i.guild.get_member = lambda uid: None
    return i


# Öneri işlevini çağırıp yalnızca seçenek değerlerini döndürür.
# Çağıran: test_time_suggestions.run, test_reminder_flow.run, test_private_lists_follow_access.run,
# test_topic_and_title_suggestions.run.
async def values(call, i, current=""):
    return [c.value for c in await call(None, i, current)]


# Zaman önerilerinin yazılanı tamamladığını ve komut iznine uyduğunu sınar.
def test_time_suggestions(bot):  # noqa: F811
    # Geçerli, yarım ve izin verilmeyen aramaları sırayla dener.
    # Çağıran: test_time_suggestions.
    # Kullandığı: asking, tests.test_context_menus.member, core.suggest.times, values.
    async def run():
        i = asking(bot, member(12), "hatırlat")
        (choice,) = await suggest.times(None, i, "2 saat")
        assert choice.value == "2 saat" and "→" in choice.name
        assert "1 saat" in await values(suggest.times, i)
        # Yarım kalan yazım hazır seçenekleri süzer.
        assert set(await values(suggest.times, i, "yarın")) == {"yarın 09:00", "yarın 20:00"}
        bot.store.put(1, "policy:hatırlat", json.dumps([77, 0]))
        assert await values(suggest.times, i) == []

    asyncio.run(run())


# Hatırlatıcının kurulduğunu, yalnızca sahibine önerildiğini ve iptal edildiğini sınar.
def test_reminder_flow(bot):  # noqa: F811
    # Hatırlatma komutunun bütün adımlarını gerçek kayıtla yürütür.
    # Çağıran: test_reminder_flow.
    # Kullandığı: core.bot.Bot.load_modules, asking, tests.test_context_menus.member, values,
    # core.suggest.reminders ve 1 yer daha.
    async def run():
        await bot.load_modules()
        command = bot.tree.get_command("hatırlat")
        i = asking(bot, member(12), "hatırlat")
        await command.callback(command.binding, i, "kur", "2 saat", "Toplantı")
        ((key, due),) = bot.store.db.execute("SELECT id,due FROM reminders")
        assert abs(due - time.time() - 7200) < 5
        assert await values(suggest.reminders, i, "toplantı") == [key]
        assert await values(suggest.reminders, asking(bot, member(13), "hatırlat")) == []
        with pytest.raises(Denied, match="anlayamadım"):
            await command.callback(command.binding, i, "kur", "bir ara", "Toplantı")
        await command.callback(command.binding, i, "iptal", None, None, key)
        assert not bot.store.db.execute("SELECT 1 FROM reminders").fetchall()

    asyncio.run(run())


# Alan önerilerinin yetkisiz üyeye ceza veya çekiliş kaydı göstermediğini sınar.
def test_private_lists_follow_access(bot):  # noqa: F811
    """Öneri isteği komut denetiminden geçmez. Yetkisiz üye kayıtları görmemeli."""

    # Aynı önerileri üye, moderatör ve kurucu olarak ister.
    # Çağıran: test_private_lists_follow_access.
    # Kullandığı: database.store.Store.reserve, tests.test_context_menus.member,
    # core.suggest.draws, core.suggest.warnings, core.suggest.bans ve 3 yer daha.
    async def run():
        store, db = bot.store, bot.store.db
        for action in ("warn", "ban"):
            store.finish(store.reserve(1, 10, 13, action, "Reklam"), "completed")
        with db:
            db.execute("INSERT INTO giveaways VALUES(1,900,12,'Oyun',9999999999,1,0,0,0,NULL)")
            db.execute(
                "INSERT INTO draw_archive(guild,message,channel,prize,winners,participants,created) VALUES(1,901,12,'Eski','[]','[]',unixepoch())"
            )
        guest, mod, owner = member(12), member(11, 5), member(10)
        for call, name in (
            (suggest.draws, "çekilişyönet"),
            (suggest.warnings, "uyarısil"),
            (suggest.bans, "yasakkaldır"),
            (suggest.staff_topics, "destekayar"),
        ):
            assert await values(call, asking(bot, guest, name)) == []
        assert await values(suggest.warnings, asking(bot, mod, "uyarısil")) == []
        assert await values(suggest.warnings, asking(bot, owner, "uyarısil"), "rekl") == [1]
        assert await values(suggest.bans, asking(bot, owner, "yasakkaldır")) == ["13"]
        store.finish(store.reserve(1, 10, 13, "unban", "Af", True), "completed")
        assert await values(suggest.bans, asking(bot, owner, "yasakkaldır")) == []
        i = asking(bot, mod, "çekilişyönet", işlem="bitir")
        assert await values(suggest.draws, i) == ["900"]
        i.namespace = Obj(işlem="yeniden")
        assert await values(suggest.draws, i) == ["901"]
        bot.allowed = set()
        assert await values(suggest.draws, i) == []

    asyncio.run(run())


# Destek konusu ve sahip olunan unvan önerilerini doğrular.
def test_topic_and_title_suggestions(bot):  # noqa: F811
    # Türkçe harfsiz aramayla konu ve unvan seçeneklerini okur.
    # Çağıran: test_topic_and_title_suggestions.
    # Kullandığı: asking, tests.test_context_menus.member, values, core.suggest.support_topics,
    # core.suggest.honors.
    async def run():
        bot.store.put(1, "topics", "Teknik,Öneri")
        i = asking(bot, member(12), "destek")
        assert await values(suggest.support_topics, i, "oneri") == ["Öneri"]
        with bot.store.db as db:
            db.executemany(
                "INSERT INTO inventory(guild,user,item) VALUES(1,12,?)", [("lav",), ("Usta",)]
            )
        assert await values(suggest.honors, asking(bot, member(12), "kart")) == ["-", "Usta"]

    asyncio.run(run())


# Öneri verilen komut alanlarının Discord'a bağlı kaldığını denetler.
# Kullandığı: core.bot.Bot.load_modules.
def test_registered_suggestions(bot):  # noqa: F811
    asyncio.run(bot.load_modules())
    for name, field in (
        ("hatırlat", "zaman"),
        ("hatırlat", "numara"),
        ("çekilişyönet", "kimlik"),
        ("uyarısil", "işlem"),
        ("yasakkaldır", "üye_kimliği"),
        ("destek", "konu"),
        ("talep", "kategori"),
        ("destekayar", "kategori"),
        ("kart", "unvan"),
    ):
        fields = {p.display_name: p for p in bot.tree.get_command(name).parameters}
        assert fields[field].autocomplete, (name, field)


# Yıldız menüsünün verip geri aldığını, kendi mesajına izin vermediğini sınar.
def test_star_menu_toggles(bot):  # noqa: F811
    # Aynı mesaja iki kez yıldız verir, ardından kendi mesajını dener.
    # Çağıran: test_star_menu_toggles.
    # Kullandığı: tests.test_context_menus.interaction, tests.test_context_menus.member,
    # tests.test_context_menus.message, cogs.context_menus.give_star, database.store.Denied.
    async def run():
        i, target = interaction(bot, member(12)), message(member(13))
        await menus.give_star(i, target)
        card = i.response.send_message.await_args.kwargs["embed"]
        assert "verildi" in card.title and "⭐ 1" in card.description
        await menus.give_star(i, target)
        assert "geri alındı" in i.response.send_message.await_args.kwargs["embed"].title
        assert not bot.store.db.execute("SELECT 1 FROM votes").fetchone()
        with pytest.raises(Denied, match="Kendi"):
            await menus.give_star(i, message(i.user))

    asyncio.run(run())


# Etkinlik yanıtlarını yalnızca yetkilinin ve doğru mesajda görebildiğini sınar.
def test_answers_menu(bot):  # noqa: F811
    # Üye ve moderatör olarak aynı duyurunun yanıtlarını açar.
    # Çağıran: test_answers_menu.
    # Kullandığı: tests.test_context_menus.message, tests.test_context_menus.member,
    # database.store.Denied, cogs.context_menus.show_answers, tests.test_context_menus.interaction.
    async def run():
        with bot.store.db as db:
            db.execute(
                "INSERT INTO votes(guild,channel,message,user,kind,value) VALUES(1,12,700,13,'event',1)"
            )
        event = message(member(99))
        with pytest.raises(Denied):
            await menus.show_answers(interaction(bot, member(12)), event)
        i = interaction(bot, member(11, 5))
        await menus.show_answers(i, event)
        card = i.response.send_message.await_args.kwargs["embed"]
        assert "1 kişi" in card.title and "<@13> · Katılacak" in card.description
        with pytest.raises(Denied, match="duyurusunda"):
            await menus.show_answers(i, message(member(13)))

    asyncio.run(run())


# Onay ekranına beklemeden istenen cevabı veren etkileşim kurar.
# Çağıran: test_result_replaces_confirmation.run, test_closed_confirmation_still_gets_result.run.
# Kullandığı: tests.test_context_menus.interaction, tests.test_context_menus.member,
# core.ui.Confirmation.
def confirming(bot, accept):  # noqa: F811
    i = interaction(bot, member(12))
    i.response.is_done = Mock(return_value=True)
    i.edit_original_response = AsyncMock(return_value=Obj(id=5))
    i.delete_original_response = AsyncMock()

    # Kullanıcının seçimini önceden belirlenen değerle taklit eder.
    # Çağıran: confirming.
    async def wait(view):
        view.accepted = accept
        return False

    return i, patch.object(Confirmation, "wait", wait)


# İşlem sonucunun onay ekranının yerine geçtiğini ve ikinci cevabın onu silmediğini sınar.
def test_result_replaces_confirmation(bot):  # noqa: F811
    # Onayın ardından kart ve düz metin sonuçları gönderir.
    # Çağıran: test_result_replaces_confirmation.
    # Kullandığı: confirming, core.ui.confirm, core.ui.reply, core.screens.personal.
    async def run():
        i, waiting = confirming(bot, True)
        with waiting:
            assert await confirm(i, "Emin misin?")
        await reply(i, "Tamamlandı", "Bitti")
        card = i.edit_original_response.await_args.kwargs
        assert "Tamamlandı" in card["embed"].title and card["content"] is None
        i.followup.send.assert_not_awaited()
        # İkinci yanıt ilk sonucu silmez.
        await reply(i, "Ek bilgi", "Not")
        i.followup.send.assert_awaited_once()
        assert i.edit_original_response.await_count == 1

        i, waiting = confirming(bot, True)
        with waiting:
            await confirm(i, "Emin misin?")
        await personal(i, "Yazı", mode="followup", seconds=0)
        assert i.edit_original_response.await_args.kwargs == {
            "content": "Yazı",
            "embed": None,
            "view": None,
        }

    asyncio.run(run())


# Onay ekranı kapanmışsa sonucun yeni mesajla ulaştığını doğrular.
def test_closed_confirmation_still_gets_result(bot):  # noqa: F811
    # Kapanmış ve reddedilmiş iki onayı dener.
    # Çağıran: test_closed_confirmation_still_gets_result.
    # Kullandığı: confirming, core.ui.confirm, core.ui.reply.
    async def run():
        i, waiting = confirming(bot, True)
        i.edit_original_response.side_effect = discord.NotFound(MagicMock(status=404), "yok")
        with waiting:
            await confirm(i, "Emin misin?")
        await reply(i, "Tamamlandı", "Bitti")
        i.followup.send.assert_awaited_once()

        i, waiting = confirming(bot, False)
        with waiting:
            assert not await confirm(i, "Emin misin?")
        assert not i.extras

    asyncio.run(run())
