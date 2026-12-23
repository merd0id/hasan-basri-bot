import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

from database.store import Denied, Store
from services import automod, notebook


# AutoMod kurulumunun yinelenmediğini ve yalnızca botun kurallarını kurucunun değiştirebildiğini
# sınar.
def test_badge_setup_and_ownership():
    # Kuralları iki kez kurar, sonra farklı sahip ve kişilerle düzenlemeyi dener.
    # Çağıran: test_badge_setup_and_ownership.
    # Kullandığı: database.store.Store, services.automod.trigger, services.automod.setup,
    # database.store.Denied, services.automod.panel.
    async def exercise():
        store = Store(":memory:")
        g = Obj(id=42, owner_id=7, me=Obj(id=3, guild_permissions=Obj(manage_guild=True)))
        external = Obj(
            name=automod.PREFIX + "Spam", creator_id=99, trigger=automod.trigger("spam", {})
        )
        g.fetch_automod_rules = AsyncMock(return_value=[external])
        g.create_automod_rule = AsyncMock()
        await automod.setup(g, store)
        await automod.setup(g, store)
        g.create_automod_rule.assert_awaited_once()
        assert not g.create_automod_rule.await_args.kwargs["enabled"]
        req = {"action": "autoSave", "enabled": True, "id": "", "key": "spam"}
        with pytest.raises(Denied):
            await automod.panel(g, req, 7)
        req["key"] = "invite"
        with pytest.raises(Denied):
            await automod.panel(g, req, 8)
        rule = Obj(
            id=5,
            name=automod.PREFIX + "Discord davetleri",
            creator_id=3,
            trigger=automod.trigger("invite", {}),
            enabled=False,
        )
        rule.edit = AsyncMock(return_value=Obj(**{**vars(rule), "enabled": True}))
        g.fetch_automod_rules.return_value = [rule]
        req["id"] = "5"
        assert (await automod.panel(g, req, 7))[0]["enabled"]
        rule.edit.assert_awaited_once()

    asyncio.run(exercise())


# AutoMod kural ayarlarının sınırlandırıldığını ve yinelenen kelimenin atıldığını doğrular.
# Kullandığı: services.automod.trigger, database.store.Denied.
def test_rules():
    assert automod.trigger("mentions", {"limit": 10}).mention_limit == 10
    assert automod.trigger("words", {"words": "abc\nabc"}).keyword_filter == ["abc"]
    for k, options in [("mentions", {"limit": 51}), ("words", {"words": "*"})]:
        with pytest.raises(Denied):
            automod.trigger(k, options)


# Kurucu notunun şifreli saklandığını, yalnızca sahibine açıldığını ve eski ekranla değişmediğini
# sınar.
# Kullandığı: database.store.Store, services.notebook.notes, database.store.Denied,
# services.notebook.next_due.
def test_notebook(tmp_path):
    db = Store(tmp_path / "bot.sqlite3").db
    data = {"action": "noteSave", "body": "confidential"}
    entry = notebook.notes(db, 1, 2, data)[0]
    assert b"confidential" not in db.execute("SELECT body FROM owner_notes").fetchone()[0]
    assert not notebook.notes(db, 1, 3, {})
    assert not notebook.notes(db, 2, 2, {})
    update = {"action": "noteDone", "id": entry["id"], "revision": 1}
    with pytest.raises(Denied):
        notebook.notes(db, 1, 3, update)
    assert notebook.notes(db, 1, 2, update)[0]["done"]
    with pytest.raises(Denied):
        notebook.notes(db, 1, 2, update)
    assert notebook.next_due(1700000000, "haftalık") > 1700000000
