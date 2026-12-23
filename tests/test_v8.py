import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from database.modules import balance
from database.store import Denied, Store
from services import games, operations


# Boş bellek veritabanı verir ve test sonunda kapatır.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store.
@pytest.fixture
def store():
    value = Store(":memory:")
    yield value
    value.db.close()


# Yedi günlük etkinlik raporunun mesaj, katılım ve coin sayılarını doğrular.
# Kullandığı: services.operations.activity, database.modules.balance, services.operations.supply,
# services.operations.report.
def test_activity(store):
    g = SimpleNamespace(id=1)
    for uid in (2, 2, 3):
        operations.activity(store.db, 1, uid, 5)
    operations.activity(store.db, 2, 9, 5)
    operations.activity(store.db, 1, 2, joined=True)
    operations.activity(store.db, 1, 3)
    balance(store.db, 1, 2, True)
    operations.supply(store.db, 1)
    report = operations.report(store, g)
    assert len(report["daily"]) == 7
    assert report["daily"][-1][1:] == [2, 3, 1, 1, 50]
    assert report["channels"] == [["5", 3]]


# Pokerde kart değiştirmenin bir kez yapıldığını ve hatalı seçimin reddedildiğini sınar.
# Kullandığı: database.modules.balance, services.games.play, database.store.Denied.
@pytest.mark.parametrize("pick", ["kal", "1,2,5", "1,2,3,4,5"])
def test_draw(store, pick):
    db = store.db
    balance(db, 1, 2, True)
    t = games.play(db, 1, 2, "poker", "dağıt")
    assert t.payout is None and t == games.play(db, 1, 2)
    for token, choice in [(t.token, "1,1"), ("bad", pick), (t.token, "0")]:
        with pytest.raises(Denied):
            games.play(db, 1, 2, text=choice, token=token)
    done = games.play(db, 1, 2, text=pick, token=t.token)
    with pytest.raises(Denied):
        games.play(db, 1, 2, text=pick, token=t.token)
    assert balance(db, 1, 2)[0] == 45 + done.payout
    assert len(set(done.asset.split())) == 5
    assert (done.asset == t.asset) == (pick == "kal")


# Süresi dolan elin kapandığını ve oyun molasında yeni bahis alınmadığını sınar.
# Kullandığı: database.modules.balance, services.games.play, database.store.Denied.
def test_timeout_pause(store):
    db = store.db
    balance(db, 1, 2, True)
    games.play(db, 1, 2, "poker", "dağıt")
    db.execute("UPDATE games SET expires=unixepoch()")
    db.execute("INSERT INTO hb_pause VALUES(1,2,unixepoch()+3600)")
    db.commit()
    with pytest.raises(Denied, match="molan"):
        games.play(db, 1, 2, "slot", "oyna")
    assert balance(db, 1, 2)[:2] == (45, 1)


# Panel sayfasındaki kimliklerin benzersiz olduğunu ve betiğin aradıklarının bulunduğunu denetler.
def test_unique_ids():
    html = Path("services/panel/index.html").read_text()
    ids = re.findall(r'\bid="([^"]+)"', html)
    assert len(ids) == len(set(ids))
    # Betikte sabit adla aranan her öğe sayfada bulunmalı.
    script = Path("services/panel/app.js").read_text()
    assert set(re.findall(r'\bel\("(\w+)"\)', script)) - {"pulseMetric"} <= set(ids)
    assert {"activityDays", "pulseRange", "routeCards", "memberRole"} <= set(ids)


# Rol yedeğinden dönmeden önce değişikliklerin doğru gösterildiğini sınar.
# Kullandığı: services.operations.role_changes, services.operations.permission_diff.
def test_restore_preview(store, monkeypatch):
    import json

    import discord

    g = SimpleNamespace(id=7)
    snap = {"roles": {"8": "Yeni"}, "permissions": {"1/8": ["0", "1024"]}}
    monkeypatch.setattr(operations, "role_snapshot", lambda _: snap)
    store.put(
        7, "ops_roles", json.dumps({"roles": {"8": "Eski"}, "permissions": {"1/8": ["1024", "0"]}})
    )
    first, second = operations.role_changes(store, g)
    assert operations.permission_diff(first) == "Yeni → Eski"
    assert "ret → izin" in operations.permission_diff(second)
    snap["permissions"]["1/8"] = ["0", "2048"]
    assert second not in operations.role_changes(store, g)
    assert discord.Permissions(1024).view_channel


# Profil arka planlarının birbirinden farklı görseller ürettiğini doğrular.
# Kullandığı: services.cards.profile_card.
def test_backgrounds():
    from services.cards import profile_card

    images = {
        profile_card("Hasan", 100, 1, [], None, None, background=bg).getvalue()
        for bg in ("Izgara", "Dalgalar", "Halkalar")
    }
    assert len(images) == 3


# Haftalık kurucu özetinin haftada bir kez gönderildiğini sınar.
# Kullandığı: core.log_center.tick.
def test_digest(store):
    import asyncio
    from datetime import datetime
    from unittest.mock import AsyncMock

    from core.log_center import tick
    from database.logbook import TR

    owner = SimpleNamespace(send=AsyncMock())
    guild = SimpleNamespace(id=1, name="Deneme", owner=owner, unavailable=False)
    bot = SimpleNamespace(store=store, guilds=[guild], allowed={1})
    store.put(1, "owner_digest", "Haftalık")
    for day in [20, 21, 21, 22]:
        asyncio.run(tick(bot, datetime(2026, 12, day, 9, tzinfo=TR)))
    owner.send.assert_awaited_once()
