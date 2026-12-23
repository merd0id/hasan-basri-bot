import asyncio
import re
import sqlite3
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from cogs.automation import Automation, tagged
from cogs.events import Events
from cogs.hub import MODULES, Panel, module
from cogs.safety import attribution, extra_filter
from core.bot import create_bot
from database.modules import balance, draw, enter, transfer
from database.store import Denied, Store
from services.ranking import Ranking


# Her test için bellek veritabanı açar ve sonunda kapatır.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store.
@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.db.close()


# Eski rütbe verisinin geçişten ve yeniden açılıştan sonra korunduğunu sınar.
# Kullandığı: database.store.Store, services.ranking.Ranking, services.ranking.Score.xp,
# services.ranking.Ranking.scores.
def test_migrate_and_reopen(tmp_path):
    path = tmp_path / "old.sqlite3"
    db = sqlite3.connect(path)
    db.execute(
        "CREATE TABLE rank_daily(guild INTEGER,user INTEGER,day TEXT,messages INTEGER,seconds INTEGER,PRIMARY KEY(guild,user,day))"
    )
    db.execute("INSERT INTO rank_daily VALUES(1,2,'2024-01-01',20,30)")
    db.commit()
    db.close()
    s = Store(path)
    r = Ranking(s)
    assert r.scores(1)[0].xp == 201
    s.put(1, "message_xp", 35)
    r.message(1, 2, 10, 1704105000)
    s.db.close()
    s = Store(path)
    r = Ranking(s)
    assert r.scores(1)[0].xp == 236
    assert sum(score.xp for score in r.calendar(1, 2, 2024).values()) == 236
    s.db.close()


# Çekiliş koşullarını, kişi sınırını ve sonucun ikinci kez değişmediğini doğrular.
# Kullandığı: database.store.Denied, database.modules.enter, database.modules.draw.
def test_giveaway(store):
    db = store.db
    db.execute("INSERT INTO giveaways VALUES(1,5,3,'prize',unixepoch()+200,2,2,6,20,NULL)")
    db.commit()
    for guild, roles, xp in [(2, {6}, 22), (1, set(), 30), (1, {6}, 19)]:
        with pytest.raises(Denied):
            enter(db, guild, 5, 7, roles, xp)
    assert enter(db, 1, 5, 7, {6}, 21) == 1
    with pytest.raises(Denied):
        enter(db, 1, 5, 7, {6}, 22)
    assert enter(db, 1, 5, 8, {6}, 22) == 2
    with pytest.raises(Denied):
        enter(db, 1, 5, 9, {6}, 22)
    result = draw(db, 1, 5)
    assert set(result) == {7, 8}
    assert draw(db, 1, 5) == result
    with pytest.raises(Denied):
        draw(db, 2, 5)


# Günlük ödül ve transferde bakiye, sunucu ve tutar kurallarını sınar.
# Kullandığı: database.modules.balance, database.store.Denied, database.modules.transfer.
def test_cash(store):
    db = store.db
    assert balance(db, 1, 1, True) == (50, 0, 0)
    with pytest.raises(Denied):
        balance(db, 1, 1, True)
    for target, n in [(1, 4), (2, -1), (2, 51)]:
        with pytest.raises(Denied):
            transfer(db, 1, 1, target, n)
    transfer(db, 1, 1, 2, 30)
    assert balance(db, 1, 1)[0] == 20
    assert balance(db, 1, 2)[0] == 30
    assert balance(db, 2, 2)[0] == 0


# Davet edenin yalnızca kesin sayı artışında bulunduğunu doğrular.
# Kullandığı: cogs.safety.attribution.
def test_invites():
    old = {"a": (1, 55), "b": (0, 77)}
    assert attribution(old, {"a": (2, 55), "b": (0, 77)}) == 55
    for after in [{}, {"a": (2, 55)}, {"a": (3, 55), "b": (0, 77)}, {"a": (2, 55), "b": (1, 77)}]:
        assert attribution(old, after) is None


# Sohbet sınırlarının yalnızca ayarlı sunucuda çalıştığını ve muaf rolü atladığını sınar.
# Kullandığı: cogs.automation.tagged, cogs.safety.extra_filter.
def test_filters(store):
    m = Obj(name="abc_tag", bot=False, get_role=lambda rid: rid == 555)
    assert tagged(m, "TAG") and not tagged(m, "test")
    for k, v in [("caps", 80), ("links", 1), ("emoji", 2)]:
        store.put(1, k, v)
    for txt in ["http://example.org", "😄😄", "ABCDEFGHIJKLMNOP"]:
        assert extra_filter(store, 1, m, txt)
        assert not extra_filter(store, 2, m, txt)
    store.put(1, "filter_exempt", 555)
    assert not extra_filter(store, 1, m, "ABCDEFGHIJKLMNOP")


# Kalıcı düğmelerin kaydolduğunu ve ayar panelinin yalnızca kurucuya açıldığını sınar.
def test_persistent_panels(store):
    # Bütün modül kartlarını ve kapalı modül engelini dener.
    # Çağıran: test_persistent_panels.
    # Kullandığı: core.bot.create_bot, core.bot.Bot.load_modules, cogs.hub.Panel,
    # database.store.Denied, cogs.hub.module.
    async def run():
        bot = create_bot(store, {1})
        await bot.load_modules()
        i = Obj(guild=Obj(id=1, owner_id=10), guild_id=1, user=Obj(id=9), client=bot)
        view = Panel()
        with pytest.raises(Denied):
            await view.interaction_check(i)
        i.user.id = 10
        assert await view.interaction_check(i)
        for key in MODULES:
            view.key = key
            assert len(view.card(i)) < 6000
        ids = {c.custom_id for v in bot.persistent_views for c in v.children}
        assert {"hb:join", "hb:ticket", "hb:close", "hb:roles"} <= ids
        store.put(1, "module:games", "0")
        with pytest.raises(Denied):
            module(i, "games")

    asyncio.run(run())


# Süresi dolan destek kanalının silindiğini, süresi bitmeyenin kaldığını sınar.
def test_ticket_expiry(store):
    # Kapanış saatini ileri ve geçmiş yaparak aynı talebi dener.
    # Çağıran: test_ticket_expiry.
    # Kullandığı: core.bot.create_bot, cogs.events.Events, cogs.events.Events.end_ticket.
    async def run():
        bot = create_bot(store, {1})
        cog = Events(bot)
        channel = Obj(delete=AsyncMock())
        g = Obj(id=1, get_channel=lambda _: channel)
        with store.db:
            store.db.execute("INSERT INTO tickets VALUES(1,5,9,'Test',NULL,unixepoch()+30,0)")
        with pytest.raises(sqlite3.IntegrityError), store.db:
            store.db.execute("INSERT INTO tickets VALUES(1,6,9,'Test',NULL,0,0)")
        await cog.end_ticket(g, 5, "Süre doldu")
        channel.delete.assert_not_awaited()
        with store.db:
            store.db.execute("UPDATE tickets SET deadline=0")
        await cog.end_ticket(g, 5, "Süre doldu")
        channel.delete.assert_awaited_once()
        assert not store.db.execute("SELECT * FROM tickets").fetchall()

    asyncio.run(run())


# Süreli rolün yalnızca zamanı gelince ve doğru sunucuda alındığını sınar.
def test_role_deadlines(store, monkeypatch):
    # Farklı süreli üç rol kaydıyla temizlik döngüsünü çalıştırır.
    # Çağıran: test_role_deadlines.
    # Kullandığı: core.bot.create_bot, cogs.automation.Automation.
    async def run():
        bot = create_bot(store, {1})
        cog = Automation(bot)
        monkeypatch.setattr("cogs.automation.validate", lambda *args: None)
        m = Obj(get_role=lambda rid: rid, remove_roles=AsyncMock())
        g = Obj(id=1, get_member=lambda uid: m, get_role=lambda rid: rid)
        with store.db:
            store.db.executemany(
                "INSERT INTO timed_roles VALUES(?,?,?,?)",
                [(1, 3, 5, 0), (2, 3, 5, 0), (1, 4, 6, 9999999999)],
            )
        await cog.expire(g)
        m.remove_roles.assert_awaited_once_with(5)
        assert store.db.execute("SELECT count(*) FROM timed_roles").fetchone()[0] == 2

    asyncio.run(run())


# Ayar panelindeki kısa yolların ilgili modülü gerçekten açtığını sınar.
def test_quick_actions(store):
    # Hızlı işlem düğmelerini kullanıp çekiliş formunu gönderir.
    # Çağıran: test_quick_actions.
    # Kullandığı: core.bot.create_bot, core.bot.Bot.load_modules, cogs.hub.Panel,
    # cogs.hub.Panel.quick.
    async def run():
        bot = create_bot(store, {1})
        await bot.load_modules()
        i = Obj(
            guild=Obj(id=1, owner_id=10),
            guild_id=1,
            user=Obj(id=10),
            client=bot,
            channel_id=17,
            response=AsyncMock(),
            original_response=AsyncMock(return_value=Obj(id=90)),
        )
        panel = Panel()
        for key in ("room", "birthday", "roles", "rank", "ticket", "draw"):
            panel.key = key
            panel.card(i)
            assert not panel.quick.disabled
            await panel.quick.callback(i)
        assert store.get(1, "support_panel") == "90"
        form = i.response.send_modal.await_args.args[0]
        form.prize._value = "Hediye"
        await form.on_submit(i)
        assert store.db.execute("select prize from giveaways where message=90").fetchone() == (
            "Hediye",
        )

    asyncio.run(run())


# Bütün komutların Discord ad, seçenek ve sıra kurallarına uyduğunu denetler.
def test_real_command_constraints(store):
    # Kayıtlı komutların Discord'a gidecek verisini tek tek inceler.
    # Çağıran: test_real_command_constraints.
    # Kullandığı: core.bot.create_bot, core.bot.Bot.load_modules.
    async def run():
        bot = create_bot(store, {1})
        await bot.load_modules()
        for c in bot.tree.get_commands(type=discord.AppCommandType.chat_input):
            payload = c.to_dict(bot.tree)
            assert payload["name"] == payload["name"].lower()
            assert len(payload["name"]) <= 32
            optional = False
            for p in payload["options"]:
                assert len(p["name"]) <= 32
                if not p.get("required", False):
                    optional = True
                elif optional:
                    pytest.fail(f"{c.name} • {p['name']}")
                assert len(p.get("choices", [])) <= 25

    asyncio.run(run())


# Destek konusu listesinin tekrar, uzunluk ve sayı kurallarını sınar.
# Kullandığı: cogs.ticket_views.topics, database.store.Denied.
def test_topic_validation():
    from cogs.ticket_views import topics

    assert topics("Başvuru, Teknik, Başvuru") == ["Başvuru", "Teknik"]
    for value in [" , ", "a" * 41, ",".join(map(str, range(21)))]:
        with pytest.raises(Denied):
            topics(value)


# Doğum günü mesajının aynı gün iki kez gitmediğini doğrular.
def test_birthday_only_once_and_counters(store):
    from datetime import datetime

    from services.ranking import LOCAL

    # Aynı üye için günlük kutlama işlemini iki kez çalıştırır.
    # Çağıran: test_birthday_only_once_and_counters.
    # Kullandığı: core.bot.create_bot, cogs.automation.Automation.
    async def run():
        bot = create_bot(store, {1}, events=True)
        c = Automation(bot)
        channel = Obj(send=AsyncMock())
        m = Obj(bot=False, id=555, mention="<@555>")
        g = Obj(
            id=1,
            get_channel=lambda n: channel if n == 2 else None,
            get_role=lambda _: None,
            members=[m],
        )
        store.put(1, "celebrate", '[2,0,"Selam {üye}"]')
        store.put(1, "birthday:555", datetime.now(LOCAL).strftime("%m-%d"))
        await c.members(g)
        await c.members(g)
        channel.send.assert_awaited_once()
        assert channel.send.await_args.args[0] == "Selam <@555>"

    asyncio.run(run())


# Erken istenen günlük ödülün bakiyeyi değiştirmeden kalan süreyi gösterdiğini sınar.
# Kullandığı: database.modules.balance, cogs.arcade.Arcade.daily, cogs.arcade.Arcade.
def test_daily_countdown(store, monkeypatch):
    from cogs.arcade import Arcade

    db = store.db
    monkeypatch.setattr("cogs.arcade.module", lambda i, key: store)
    i = Obj(
        guild_id=1, user=Obj(id=2), response=Obj(is_done=lambda: False, send_message=AsyncMock())
    )
    balance(db, 1, 2, True)
    db.execute("UPDATE wallet SET daily=unixepoch()-3600 WHERE guild=1 AND user=2")
    db.commit()
    due = db.execute("SELECT daily+86400 FROM wallet WHERE guild=1 AND user=2").fetchone()[0]
    asyncio.run(Arcade.daily.callback(None, i))
    sent = i.response.send_message.await_args.kwargs
    assert sent["ephemeral"]
    assert re.search(r"2[23] saat \d\d dakika \d\d saniye", sent["embed"].description)
    assert f"<t:{due}:f>" in sent["embed"].description
    assert balance(db, 1, 2)[0] == 50
    assert (
        db.execute("SELECT daily FROM wallet WHERE guild=1 AND user=2").fetchone()[0] == due - 86400
    )
    db.execute("UPDATE wallet SET daily=unixepoch()-86400 WHERE guild=1 AND user=2")
    assert balance(db, 1, 2, True)[0] == 100


# Geri sayımın yenilenip sürede veya ekran kapanınca durduğunu sınar.
# Kullandığı: core.ui.remaining.
def test_countdown_ticks(monkeypatch):
    """Sayaç saniyede bir yenilenir, süre dolunca veya ekran kapanınca durur."""
    from core import ui

    assert ui.remaining(86399) == "23 saat 59 dakika 59 saniye"
    assert ui.remaining(3661, False) == "1 saat 01 dakika"
    assert ui.remaining(-5) == "0 saat 00 dakika 00 saniye"
    assert ui.remaining(20, False) == "1 dakikadan az"
    clock = [1000.0]
    real_sleep = asyncio.sleep

    # Gerçekte beklemeden test saatini ilerletir.
    # Çağıran: test_countdown_ticks.
    async def sleep(seconds):
        clock[0] += seconds
        await real_sleep(0)

    monkeypatch.setattr(ui.time, "time", lambda: clock[0])
    monkeypatch.setattr(ui.asyncio, "sleep", sleep)

    # Geri sayım mesajı alabilen küçük sahte etkileşim kurar.
    # Çağıran: test_countdown_ticks.run.
    def interaction():
        return Obj(
            user=Obj(id=2),
            response=Obj(is_done=lambda: False, send_message=AsyncMock()),
            edit_original_response=AsyncMock(),
        )

    # Biten ve erken kapatılan iki geri sayımı çalıştırır.
    # Çağıran: test_countdown_ticks.
    # Kullandığı: test_countdown_ticks.interaction, core.ui.countdown.
    async def run():
        i = interaction()
        await ui.countdown(i, "Bekle", "Ödül", 1003, "günlük")
        await asyncio.gather(*ui.COUNTDOWNS)
        texts = [c.kwargs["embed"].description for c in i.edit_original_response.await_args_list]
        assert ["02 saniye" in texts[0], "01 saniye" in texts[1], "Hazır" in texts[2]] == [True] * 3
        assert len(texts) == 3
        closed = interaction()
        await ui.countdown(closed, "Bekle", "Ödül", 9000, "günlük")
        closed.response.send_message.await_args.kwargs["view"].stop()
        await asyncio.gather(*ui.COUNTDOWNS)
        closed.edit_original_response.assert_not_awaited()
        # Geçici bağlantı hatası sayacı durdurmamalı.
        flaky = interaction()
        flaky.edit_original_response.side_effect = [OSError(), None, None]
        await ui.countdown(flaky, "Bekle", "Ödül", int(clock[0]) + 3, "günlük")
        await asyncio.gather(*ui.COUNTDOWNS)
        assert flaky.edit_original_response.await_count == 3

    asyncio.run(run())
