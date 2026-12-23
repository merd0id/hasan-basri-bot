import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

from cogs.safety import Safety
from core.log_filters import COUNTER, Filters, MuteButton, muted, rules
from database.store import Store
from services.insights import presence


# Kurucunun kanal logunu kapatıp açabildiğini, önemli sayaç değişikliklerinin gizlenmediğini sınar.
def test_filters(monkeypatch):
    # Filtre düğmelerini ve farklı sayaç olaylarını sırayla dener.
    # Çağıran: test_filters.
    # Kullandığı: database.store.Store, core.log_filters.MuteButton, core.log_filters.rules,
    # core.log_filters.muted, core.log_filters.Filters ve 2 yer daha.
    async def run():
        s = Store(":memory:")
        g = Obj(
            id=1,
            owner_id=42,
            get_member=lambda _: None,
            get_channel_or_thread=lambda _: Obj(name="test"),
        )
        bot = Obj(allowed={1}, store=s, user=Obj(id=7))
        i = Obj(
            client=bot,
            user=Obj(id=41),
            guild_id=1,
            guild=g,
            response=AsyncMock(),
            edit_original_response=AsyncMock(),
        )
        monkeypatch.setattr("core.log_filters.confirm", AsyncMock(return_value=True))
        monkeypatch.setattr("core.audit.audit_event", AsyncMock())
        button = MuteButton("message", 20)
        await button.callback(i)
        assert not rules(s, 1)
        i.user.id = 42
        await button.callback(i)
        assert rules(s, 1) == [("message", 20)]
        assert not any(
            muted(s, *args) for args in [(1, "invite", 20), (1, "message", 21), (2, "message", 20)]
        )
        menu = Filters(i).children[0]
        menu._values = ["message:20"]
        await menu.callback(i)
        assert not rules(s, 1)
        for cid in range(20, 31):
            s.put(1, f"mute:server:{cid}", 1)
        assert len(Filters(i, 1).children[0].options) == 1
        log = AsyncMock()
        monkeypatch.setattr("cogs.safety.audit_event", log)
        s.put(1, "counter:20", "aktif-toplam:0")
        e = Obj(
            action=Obj(name="channel_update"),
            guild=g,
            target=Obj(id=20),
            after=Obj(name="Aktif Üye: 3 / 4"),
            before=Obj(name="Aktif Üye: 2 / 4"),
            user_id=7,
            reason="Aktif üye sayacı",
        )
        handler = Safety(bot).on_audit_log_entry_create
        await handler(e)
        log.assert_not_awaited()
        e.user_id = 42
        await handler(e)
        assert log.await_count == 1 and log.await_args.kwargs["source_id"] is None
        e.user_id = 7
        e.after.topic = "test"
        await handler(e)
        assert log.await_count == 2
        del e.after.topic
        s.put(1, COUNTER, 1)
        await handler(e)
        assert log.await_args.kwargs["counter_id"] == 20
        await MuteButton("counter", 20).callback(i)
        assert not s.get(1, COUNTER)
        s.db.close()

    asyncio.run(run())


# Aktif üye örneklerinin sunucu bazında saatlik özete dönüştüğünü doğrular.
# Kullandığı: database.store.Store, services.insights.presence.
def test_presence():
    s = Store(":memory:")
    t = presence(s.db, 1)["end"] // 3600 * 3600 - 14400
    s.db.executemany(
        "INSERT INTO presence_samples VALUES(?,?,?,?)",
        [(1, t, 3, 10), (1, t + 300, 4, 11), (2, t, 8, 20)],
    )
    assert presence(s.db, 1)["rows"] == [(t, 7, 2, 4, 10, 11)]
    s.db.close()
