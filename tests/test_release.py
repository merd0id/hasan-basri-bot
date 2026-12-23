import asyncio
import json
import time
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

from cogs.controls import conditions, current_room
from cogs.guard import violation
from cogs.hub import Panel
from core.bot import create_bot
from database.modules import balance, draw, enter, transfer
from database.release import activity_reward, archive, prune, purchase, reroll
from database.store import Denied, Store
from deploy.preflight import check
from services.ranking import Ranking


# Boş bellek veritabanı verir ve test sonunda kapatır.
# Çağıran: pytest, adını parametre olarak alan testler, test_preflight_never_changes_source.
# Kullandığı: database.store.Store.
@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.db.close()


# Coin aktarımı ile satın almanın defterle tutarlı kaldığını ve yinelenmediğini sınar.
# Kullandığı: database.modules.balance, database.modules.transfer, database.release.purchase,
# database.store.Denied.
def test_atomic_inventory(store):
    db = store.db
    balance(db, 1, 2, True)
    balance(db, 1, 3, True)
    transfer(db, 1, 3, 2, 50)
    purchase(db, 1, 2, "kutup", 50)
    with pytest.raises(Denied):
        purchase(db, 1, 2, "kutup", 50)
    assert balance(db, 1, 2)[0] == 50
    assert db.execute("SELECT sum(delta) FROM ledger WHERE user=2").fetchone() == (50,)
    assert db.execute("SELECT sum(delta) FROM ledger WHERE user=3").fetchone() == (0,)
    with pytest.raises(Denied):
        purchase(db, 2, 2, "lav", 75)


# Etkinlikten kazanılan coinin günlük sınırı aşmadığını doğrular.
# Kullandığı: database.release.activity_reward, database.modules.balance.
def test_activity_is_capped(store):
    db = store.db
    for xp in (50, 50, 500, 25000, 50000):
        activity_reward(db, 1, 1, "2026-01-01", xp)
    assert balance(db, 1, 1)[0] == 50
    activity_reward(db, 1, 1, "2026-01-02", 100)
    assert balance(db, 1, 1)[0] == 52
    assert balance(db, 2, 1)[0] == 0


# Biten çekilişin arşivlendiğini ve yeniden çekilişte eski kazananın seçilmediğini sınar.
# Kullandığı: database.modules.enter, database.modules.draw, database.release.archive,
# database.store.Denied, database.release.reroll ve 1 yer daha.
def test_archive(store):
    db = store.db
    db.execute("INSERT INTO giveaways VALUES(1,2,3,'test',unixepoch()+3600,1,0,0,0,NULL)")
    for uid in range(1, 4):
        enter(db, 1, 2, uid, set(), 0)
    winners = draw(db, 1, 2)
    archive(db, 1, 2, 3, "test", winners)
    assert not db.execute("SELECT * FROM entries").fetchall()
    with pytest.raises(Denied):
        reroll(db, 2, 2, lambda u: True)
    assert len({*winners, reroll(db, 1, 2, bool), reroll(db, 1, 2, bool)}) == 3
    with pytest.raises(Denied):
        reroll(db, 1, 2, bool)
    db.execute("UPDATE draw_archive SET created=0")
    prune(db)
    assert not db.execute("SELECT * FROM draw_archive").fetchall()


# Çekilişin tag, üyelik günü ve mesaj şartlarını doğru uyguladığını sınar.
# Kullandığı: services.ranking.Ranking, database.store.Denied, cogs.controls.conditions.
def test_draw_conditions(store):
    Ranking(store)
    i = Obj(guild_id=1, message=Obj(id=5), user=Obj(name="abc", id=4, joined_at=None))
    store.put(1, "rules:5", json.dumps(["ab", 1, 0, 0]))
    with pytest.raises(Denied):
        conditions(store, i)
    store.put(1, "rules:5", json.dumps(["AB", 0, 0, 0]))
    conditions(store, i)
    store.put(1, "rules:5", json.dumps(["AB", 0, 1, 0]))
    with pytest.raises(Denied):
        conditions(store, i)


# Oda panelinin Discord sınırına sığdığını ve yalnızca oda sahibinin kullandığını sınar.
def test_controls(store):
    # Oda sahibini kaydetmeden önce ve sonra erişimi dener.
    # Çağıran: test_controls.
    # Kullandığı: core.bot.create_bot, core.bot.Bot.load_modules, cogs.hub.Panel,
    # database.store.Denied, cogs.rooms.current_room ve 1 yer daha.
    async def run():
        bot = create_bot(store, {1})
        await bot.load_modules()
        assert max(len(r["components"]) for r in Panel().to_components()) <= 5
        i = Obj(
            guild=Obj(id=1),
            guild_id=1,
            client=bot,
            user=Obj(id=3, voice=Obj(channel=Obj(id=7))),
            response=AsyncMock(),
        )
        with pytest.raises(Denied):
            current_room(i)
        store.put(1, "room:7", 3)
        assert current_room(i).id == 7
        balance(store.db, 1, 3, True)

    asyncio.run(run())


# Toplu etiket ve tekrarlanan mesajın koruma tarafından yakalandığını doğrular.
# Kullandığı: cogs.guard.violation.
def test_shield():
    from collections import deque

    assert violation(deque(), time.monotonic(), "hi", 2, 2) == "Toplu etiket"
    h = deque()
    assert violation(h, 0, "test", 0, 5, 2) is None
    assert violation(h, 2, "test", 0, 5, 2) == "Tekrarlanan mesaj"


# Yayın öncesi denetimin canlı veritabanı dosyasını değiştirmediğini sınar.
# Kullandığı: database.store.Store, store, deploy.preflight.check.
def test_preflight_never_changes_source(tmp_path):
    p = tmp_path / "production.sqlite3"
    store = Store(p)
    store.setup(1, 2, 3)
    store.db.execute("DROP TABLE ledger")
    store.db.close()
    before = p.read_bytes()
    asyncio.run(check(p))
    assert before == p.read_bytes()


# Destek puanının yalnızca kapanmış talebe ve bir kez verildiğini sınar.
def test_ticket_rating(store):
    # Destek komutuna taleple, talepsiz ve ikinci kez puan verir.
    # Çağıran: test_ticket_rating.
    # Kullandığı: core.bot.create_bot, core.bot.Bot.load_modules, database.store.Denied.
    async def run():
        bot = create_bot(store, {1})
        await bot.load_modules()
        i = Obj(
            guild=Obj(id=1),
            guild_id=1,
            user=Obj(id=9),
            client=bot,
            response=Obj(is_done=lambda: False, send_message=AsyncMock()),
        )
        cog = bot.get_cog("Events")
        with pytest.raises(Denied):
            await cog.support.callback(cog, i, "Öneri", puan=5)
        with store.db:
            store.db.execute("INSERT INTO support_history VALUES(1,7,9,3,'test',unixepoch(),NULL)")
        await cog.support.callback(cog, i, puan=5)
        with pytest.raises(Denied):
            await cog.support.callback(cog, i, puan=1)
        assert store.db.execute("SELECT rating FROM support_history").fetchone() == (5,)

    asyncio.run(run())


# Kanal silme sınırının kurucuyu ve botu saymadan acil durumu açtığını sınar.
def test_guard_emergency(store, monkeypatch):
    from cogs import safety

    # Kurucu, bot ve yetkili adına art arda silme kaydı gönderir.
    # Çağıran: test_guard_emergency.
    # Kullandığı: cogs.safety.Safety, cogs.safety.Safety.on_audit_log_entry_create.
    async def run():
        bot = Obj(allowed={1}, store=store, user=Obj(id=88))
        handler = safety.Safety(bot)
        g = Obj(id=1, owner_id=9, get_member=lambda uid: None)
        entry = Obj(guild=g, action=Obj(name="channel_delete"), target=Obj(id=14), user_id=9)
        store.put(1, "limit:kanal", 2)
        store.put(1, "auto_emergency", 1)
        monkeypatch.setattr(safety, "audit_event", AsyncMock())
        for uid in (9, 9, 88, 88, 10):
            entry.user_id = uid
            await handler.on_audit_log_entry_create(entry)
        assert not store.get(1, "emergency")
        await handler.on_audit_log_entry_create(entry)
        assert store.get(1, "emergency") == "1"

    asyncio.run(run())


# Komut eşitlemesi eksikse botun kendini hazır saymadığını doğrular.
def test_release_heartbeat(store):
    # Discord'dan boş komut listesi dönen açılışı dener.
    # Çağıran: test_release_heartbeat.
    # Kullandığı: core.bot.create_bot.
    async def run():
        bot = create_bot(store, {1})
        bot.tree.sync = AsyncMock(return_value=[])
        with pytest.raises(RuntimeError):
            await bot.setup_hook()
        assert not bot.synced

    asyncio.run(run())


# Disk uyarısının eşik başına bir kez gittiğini ve normale dönüşü bildirdiğini sınar.
def test_storage_threshold(store, monkeypatch):
    from cogs import automation

    # Farklı doluluk oranlarıyla disk denetimini çalıştırır.
    # Çağıran: test_storage_threshold.
    # Kullandığı: core.bot.create_bot, cogs.automation.Automation,
    # cogs.automation.Automation.storage.
    async def run():
        bot = create_bot(store, {1})
        c = automation.Automation(bot)
        sent = AsyncMock()
        monkeypatch.setattr(automation, "audit_event", sent)
        for n in (14, 70, 79, 80, 90, 95, 12):
            monkeypatch.setattr(
                automation.shutil,
                "disk_usage",
                lambda _, n=n: Obj(total=100 * 1024**3, used=n * 1024**3, free=(100 - n) * 1024**3),
            )
            await c.storage(Obj(id=1))
        assert sent.await_count == 4
        assert store.get(1, "disk_alert") == "0"

    asyncio.run(run())


# Türkçe harfli doğum günü görselinin beklenen boyutta çizildiğini doğrular.
# Kullandığı: services.cards.birthday_card.
def test_birthday_picture():
    from PIL import Image

    from services.cards import birthday_card

    with Image.open(birthday_card("İrem Çığ Şule")) as pic:
        assert pic.size == (900, 320)
