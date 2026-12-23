import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

from database.store import Denied, Store
from services import notebook as n
from services import workflows as w


# Kurucu notunun sınırlı geçmişini, gizliliğini ve eski ekranın üzerine yazamadığını sınar.
# Kullandığı: database.store.Store, services.notebook.notes, database.store.Denied,
# services.notebook.history.
def test_versions(tmp_path):
    db = Store(str(tmp_path / "test.db")).db
    data = {"action": "noteSave", "body": "gizli metin"}
    note = n.notes(db, 1, 2, data)[0]
    for i in range(7):
        data.update(id=note["id"], revision=note["revision"], body=f"gizli metin {i}")
        note = n.notes(db, 1, 2, data)[0]
    with pytest.raises(Denied):
        n.notes(db, 1, 2, data)
    assert [r["body"] for r in n.history(db, 1, 2, note["id"])] == [
        f"gizli metin {i}" for i in range(5, 0, -1)
    ]
    assert not n.history(db, 1, 3, note["id"])
    assert not n.history(db, 2, 2, note["id"])
    assert all(b"gizli" not in r[0] for r in db.execute("SELECT body FROM owner_versions"))


# Otomatik olay kurallarının yalnızca eşikte çalıştığını, beklemeye ve sunucuya uyduğunu sınar.
# Kullandığı: database.store.Store, services.workflows.update, services.workflows.rules,
# database.store.Denied, services.workflows.fire.
def test_rules():
    bot = Obj(store=Store(":memory:"), allowed={7})
    g = Obj(id=7, name="Test", owner=Obj(send=AsyncMock()))
    data = {
        "action": "flowTest",
        "event": "voice",
        "limit": 4,
        "mode": "owner",
        "wait": 10,
        "sample": 4,
        "active": True,
    }
    assert w.update(bot, g, data) == w.ACTIONS["owner"]
    assert not w.rules(bot.store, 7)
    for bad in [{"mode": "emergency"}, {"limit": True}, {"wait": 0}]:
        with pytest.raises(Denied):
            w.update(bot, g, data | bad)
    data.update(action="flowSave")
    w.update(bot, g, data)
    assert not w.rules(bot.store, 8)
    for value in [3, 4, 5]:
        asyncio.run(w.fire(bot, g, "voice", value, 23, "ses"))
    g.owner.send.assert_awaited_once()
    w.update(bot, g, data | {"event": "delete", "mode": "emergency"})
    asyncio.run(w.fire(bot, g, "delete", 4, 42, "kanal"))
    assert int(bot.store.get(7, "emergency")) == 1


# Veri olmayan sunucuda özet sayılarının sıfır geldiğini doğrular.
# Kullandığı: database.store.Store, services.workflows.overview.
def test_overview():
    bot = Obj(store=Store(":memory:"))
    g = Obj(
        id=7,
        me=Obj(guild_permissions=Obj(view_audit_log=True)),
        voice_channels=[],
        stage_channels=[],
    )
    assert w.overview(bot, g)["rounds"] == (0, 0, 0)
