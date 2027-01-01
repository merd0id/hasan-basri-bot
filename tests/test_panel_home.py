"""Panelin geri alma, genel bakış, tasarımcı ve anlık bildirim davranışları."""

import asyncio
import base64
import json
import time
from io import BytesIO

import pytest
from aiohttp.test_utils import TestClient, TestServer
from PIL import Image

from cogs import dashboard
from cogs.dashboard import ORIGIN, Dashboard
from core import shortcuts
from database.store import Denied, Store
from services import designer, live_panel, operations, panel_history, panel_home, setup_panel
from services import welcome_center as wc
from tests.test_manage import OWNER, bot, g, group_of, seed, server  # noqa: F401


# Görsel yükleme testleri için istenen boyutta küçük PNG üretir.
# Çağıran: test_designer.work.
def photo(size=(40, 20)):
    out = BytesIO()
    Image.new("RGB", size, "red").save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


# Geçerli bir mesaj tasarımı verir, test yalnızca deneyeceği alanı değiştirir.
# Çağıran: test_designer.work, test_design_rejects, test_design_empty_and_picture.
def design(**changes):
    return {
        "content": "Selam",
        "title": "Turnuva",
        "description": "Saat 21.00",
        "footer": "",
        "color": "#5865F2",
        "card": True,
        "fields": [{"name": "Ödül", "value": "Nitro", "inline": True}],
        "buttons": [{"label": "Kurallar", "url": "https://example.com/kurallar"}],
    } | changes


# Testi gerçek panel uygulamasına kurucu oturumuyla bağlar.
# Çağıran: test_undo_round_trip, test_undo_refuses_newer_change,
# test_failed_or_same_save_has_no_undo, test_wait ve 3 yer daha.
def panel_run(bot, g, work):  # noqa: F811
    """Gerçek panel sunucusuna kurucu olarak bağlan."""
    bot.get_guild, bot.is_ready = lambda gid: g, lambda: True

    # Sunucuyu açar, oturumu başlatır ve verilen testi çalıştırır.
    # Çağıran: panel_run.
    # Kullandığı: cogs.dashboard.Dashboard, cogs.dashboard.Dashboard.issue.
    async def run():
        panel = Dashboard(bot)
        async with TestClient(TestServer(panel.app())) as client:
            # Panel API'sine güvenlik başlıkları ve oturumla istek yollar.
            # Çağıran: panel_run.run.
            async def call(token, action, **data):
                return await client.post(
                    "/api",
                    json={"action": action, **data},
                    headers={
                        "Host": "127.0.0.1:8765",
                        "Origin": ORIGIN,
                        "Authorization": "Bearer " + token,
                    },
                )

            token = (await (await call(panel.issue(g), "login")).json())["session"]
            await work(panel, lambda action, **data: call(token, action, **data), token)

    asyncio.run(run())


# Karşılama ayarının yalnızca metni değiştirilmiş kopyasını verir.
# Çağıran: modül düzeyi.
# Kullandığı: services.welcome_center.settings.
def arrival(bot):  # noqa: F811
    return {**wc.settings(bot.store, 1, "join"), "body": "Yeni metin {üye}"}


# Seçilen kurulum grubunun şu anki değerlerini okur.
# Çağıran: modül düzeyi.
# Kullandığı: services.setup_panel.overview, tests.test_manage.server, tests.test_manage.group_of.
def setup_values(bot, key):  # noqa: F811
    groups = setup_panel.overview(bot, server())
    return group_of(groups, key)["values"]


CASES = {
    "xp": lambda b: {"action": "set", "key": "message_xp", "value": 42},
    "module": lambda b: {"action": "set", "key": "rank", "value": False},
    "star": lambda b: {
        "action": "systemsSave",
        "op": "star",
        "active": True,
        "channel": "12",
        "stars": 4,
    },
    "warning": lambda b: {"action": "systemsSave", "op": "warnStep", "count": 9, "penalty": 0},
    "transcript": lambda b: {"action": "systemsSave", "op": "transcript", "active": False},
    # Tek kayıtta iki tercih değişir, geçmişte tek satır kalır.
    "options": lambda b: {
        "action": "opsSave",
        "options": {**operations.settings(b.store, 1), "casino_cap": 777, "log_days": 2},
    },
    "guard": lambda b: {
        "action": "setupSave",
        "group": "guard",
        "op": "save",
        "values": {**setup_values(b, "guard"), "caps": 70, "links": True},
    },
    "reward": lambda b: {
        "action": "setupSave",
        "group": "xp",
        "op": "add",
        "name": "rewards",
        "values": {"role": "5", "measure": "seviye", "amount": 10},
    },
    "shortcuts": lambda b: {
        "action": "shortcutsSave",
        "config": {**shortcuts.settings(b.store, 1), "ttl": 30},
    },
    "raid": lambda b: {
        "action": "systemsSave",
        "op": "raid",
        "active": True,
        "count": 8,
        "seconds": 20,
        "emergency": False,
        "timeout": 5,
    },
    "days": lambda b: {"action": "systemsSave", "op": "warnDays", "days": 45},
    "arrival": lambda b: {"action": "arrivalSave", "kind": "join", "item": arrival(b)},
}


# Her ayar türünün geri alındığında eski, yeniden alındığında yeni değere döndüğünü sınar.
# Kullandığı: panel_run.
@pytest.mark.parametrize("name", CASES)
def test_undo_round_trip(bot, g, name):  # noqa: F811
    data = CASES[name](bot)
    bot._connection._intents.members = True
    if name == "warning":
        data["penalty"] = 60

    # Ayarı kaydeder, geçmişten geri alır ve ikinci kez geri almayı dener.
    # Çağıran: test_undo_round_trip.
    # Kullandığı: services.panel_history.read.
    async def work(panel, call, token):
        before = panel_history.read(bot, g, data)
        saved = await call(**data)
        assert saved.status == 200, await saved.text()
        after = panel_history.read(bot, g, data)
        assert before != after
        row = (await (await call("history")).json())["history"]["rows"][0]
        assert row["undo"] and row["changes"] and row["who"] == "Kurucu"
        done = await call("undo", id=row["id"])
        assert done.status == 200, await done.text()
        assert panel_history.read(bot, g, data) == before
        rows = (await done.json())["history"]["rows"]
        # Geri alma da geçmişe yazılır ve kendisi geri alınabilir.
        assert rows[0]["back"]
        assert next(r for r in rows if r["id"] == row["id"])["undone"]
        assert (await call("undo", id=row["id"])).status == 400
        if name == "reward":
            assert not rows[0]["undo"]
            return
        assert (await call("undo", id=rows[0]["id"])).status == 200
        assert panel_history.read(bot, g, data) == after

    panel_run(bot, g, work)


# Sonradan değişmiş bir ayarın eski kayıtla ezilmediğini doğrular.
# Kullandığı: panel_run.
def test_undo_refuses_newer_change(bot, g):  # noqa: F811
    # Aynı ayarı iki kez değiştirip kayıtları farklı sırayla geri alır.
    # Çağıran: test_undo_refuses_newer_change.
    async def work(panel, call, token):
        for value in (20, 30):
            assert (await call("set", key="message_xp", value=value)).status == 200
        newest, oldest = (await (await call("history")).json())["history"]["rows"][:2]
        refused = await call("undo", id=oldest["id"])
        assert refused.status == 400 and "yeniden değişti" in (await refused.json())["problem"]
        assert int(bot.store.get(1, "message_xp")) == 30
        assert (await call("undo", id=newest["id"])).status == 200
        # Ayar eski kaydın bıraktığı değere döndü. Artık o da geri alınabilir.
        assert (await call("undo", id=oldest["id"])).status == 200
        assert int(bot.store.get(1, "message_xp")) == 10
        for bad in (None, True, "1", -1, 2**60, 999):
            assert (await call("undo", id=bad)).status == 400

    panel_run(bot, g, work)


# Başarısız veya değişiklik yapmayan kaydın geri alma düğmesi sunmadığını sınar.
# Kullandığı: panel_run.
def test_failed_or_same_save_has_no_undo(bot, g):  # noqa: F811
    # Sınır dışı ve mevcut değerle iki kayıt gönderir.
    # Çağıran: test_failed_or_same_save_has_no_undo.
    async def work(panel, call, token):
        assert (await call("set", key="message_xp", value=1000)).status == 400
        assert (await call("set", key="message_xp", value=10)).status == 200
        rows = (await (await call("history")).json())["history"]["rows"]
        assert not any(row["undo"] for row in rows)

    panel_run(bot, g, work)


# Geçmişin sınırlı tutulduğunu ve eski tablonun kayıp olmadan yükseltildiğini sınar.
# Kullandığı: database.store.Store, services.panel_history.install, services.panel_history.add.
def test_undo_limits_and_old_table():
    db = Store(":memory:").db
    # Eski kurulumun satırları sütun eklenince korunur.
    db.executescript("""DROP TABLE IF EXISTS panel_history;
        CREATE TABLE panel_history(id INTEGER PRIMARY KEY,guild INTEGER,actor INTEGER,
        setting TEXT,value TEXT,created INTEGER DEFAULT(unixepoch()));
        INSERT INTO panel_history(guild,actor,setting,value) VALUES(1,10,'rank','1')""")
    panel_history.install(db)
    panel_history.install(db)
    assert db.execute("SELECT value,undo FROM panel_history").fetchall() == [("1", None)]
    for n in range(panel_history.KEEP + 5):
        panel_history.add(db, 1, 10, "rank", str(n))
    assert db.execute("SELECT count(*) FROM panel_history").fetchone()[0] == panel_history.KEEP


# Genel bakış düzeninin kaydedildiğini, eksik kartın eklendiğini ve hatalı değerin reddedildiğini
# sınar.
# Kullandığı: services.panel_home.layout, services.panel_home.save, database.store.Denied.
def test_layout(bot):  # noqa: F811
    store = bot.store
    first = panel_home.layout(store, 1)
    assert first["pins"] and not first["hidden"]
    order = [key for key, _ in reversed(first["tiles"])]
    saved = panel_home.save(store, 1, {"tiles": order, "hidden": ["draws"], "pins": ["stats"]})
    assert [key for key, _ in saved["tiles"]] == order
    assert saved["hidden"] == ["draws"] and saved["pins"] == ["stats"]
    # Kaydedilmeyen bölüm değişmez, eksik kart sona eklenir.
    partial = panel_home.save(store, 1, {"tiles": ["draws"]})
    assert partial["pins"] == ["stats"] and len(partial["tiles"]) == len(order)
    for bad in (
        {"pins": ["a" * 30]},
        {"pins": ["stats", "stats"]},
        {"pins": [f"page{'x' * n}" for n in range(9)]},
        {"hidden": ["yok"]},
        {"tiles": "draws"},
    ):
        with pytest.raises(Denied):
            panel_home.save(store, 1, bad)


# Bekleyen işlerin öncelik sırasını, bildirimleri ve günlük eğilimleri doğrular.
# Kullandığı: tests.test_manage.seed, services.live_panel.counts, services.panel_home.trends.
def test_attention_and_trends(bot, g):  # noqa: F811
    seed(bot)
    now = int(time.time())
    with bot.store.db as db:
        db.execute(
            "INSERT INTO applications(guild,user,created,state) VALUES(1,51,?,'pending')", (now,)
        )
        db.execute("INSERT INTO hb_failures(guild,kind,stamp) VALUES(1,'member',?)", (now,))
    live = live_panel.counts(bot, g)
    pages = [row[4] for row in live["attention"]]
    assert pages[:3] == ["applications", "tickets", "records"]
    assert live["notices"][0][3:] == ["Yeni başvuru", "Misafir", "applications"]
    trends = panel_home.trends(bot.store.db, 1)
    assert all(len(rows) == 14 for rows in trends.values())
    assert trends["pending"][-1] == 1 and trends["members"][0] is None
    # Karara bağlanan başvuru hem listeden hem bildirimlerden düşer.
    with bot.store.db as db:
        db.execute("UPDATE applications SET state='approved'")
    after = live_panel.counts(bot, g)
    assert not after["notices"] and after["mark"] != live["mark"]


# Anlık bildirim isteğinin değişiklikte döndüğünü, oturumu uzatmadığını ve sınırlandığını sınar.
# Kullandığı: panel_run.
def test_wait(bot, g, monkeypatch):  # noqa: F811
    # Bekleyen istek sürerken başvuru ekler, sonra oturumu kapatır.
    # Çağıran: test_wait.
    async def work(panel, call, token):
        mark = (await (await call("wait", mark="")).json())["live"]["mark"]
        waiting = asyncio.create_task(call("wait", mark=mark))
        await asyncio.sleep(0.1)
        assert not waiting.done()
        left = panel.sessions[token][3]
        with bot.store.db as db:
            db.execute(
                "INSERT INTO applications(guild,user,created,state) VALUES(1,51,unixepoch(),'pending')"
            )
        found = await asyncio.wait_for(waiting, 5)
        live = (await found.json())["live"]
        assert found.status == 200 and live["mark"] != mark and live["pending"] == 1
        # Bekleyen istek oturumu uzatmaz.
        assert panel.sessions[token][3] == left
        # Oturum kapanınca bekleyen istek veri döndürmez.
        waiting = asyncio.create_task(call("wait", mark=live["mark"]))
        await asyncio.sleep(0.1)
        panel.waiters += dashboard.WAITERS
        assert (await call("wait", mark="")).status == 429
        panel.waiters -= dashboard.WAITERS
        await call("logout")
        assert (await asyncio.wait_for(waiting, 5)).status == 401
        assert panel.waiters == 0

    panel_run(bot, g, work)


# Değişiklik olmasa da bekleyen isteğin süresi dolunca yanıt verdiğini doğrular.
# Kullandığı: panel_run.
def test_wait_ends(bot, g, monkeypatch):  # noqa: F811
    monkeypatch.setattr(dashboard, "WAIT", 0)

    # Bekleme süresi sıfırken güncel işaretle istek yollar.
    # Çağıran: test_wait_ends.
    # Kullandığı: services.live_panel.counts.
    async def work(panel, call, token):
        mark = live_panel.counts(bot, g)["mark"]
        reply = await asyncio.wait_for(call("wait", mark=mark), 5)
        assert reply.status == 200 and (await reply.json())["live"]["mark"] == mark

    panel_run(bot, g, work)


# Mesaj tasarımının kaydedildiğini, görselin korunduğunu ve kimse etiketlenmeden gönderildiğini
# sınar.
# Kullandığı: panel_run.
def test_designer(bot, g):  # noqa: F811
    # Tasarımı kaydeder, düzenler, gönderir ve siler.
    # Çağıran: test_designer.
    # Kullandığı: design, photo.
    async def work(panel, call, token):
        # Tasarımcıya tek işlem gönderip durum kodunu ve yanıtı döndürür.
        # Çağıran: test_designer.work.
        async def act(**data):
            reply = await call("designAct", **data)
            return reply.status, await reply.json()

        status, saved = await act(op="save", name="Turnuva", design=design(), image=photo())
        assert status == 200
        item = saved["designs"]["templates"][0]
        assert item["name"] == "Turnuva" and item["image"] and item["color"] == "#5865f2"
        first = (await (await call("design", id=item["id"])).json())["image"]
        assert base64.b64decode(first).startswith(b"\xff\xd8")
        # Görsel yeniden yüklenmeden metin değişir.
        status, _ = await act(
            op="save", id=item["id"], name="Turnuva", design=design(title="Final"), keep=True
        )
        assert status == 200
        assert (await (await call("design", id=item["id"])).json())["image"] == first
        assert (await act(op="save", name="Turnuva", design=design()))[0] == 400

        status, _ = await act(op="send", channel="12", design=design(), id=item["id"], keep=True)
        assert status == 200
        sent = g.text_channels[0].send.await_args.kwargs
        assert sent["embed"].title == "Turnuva" and sent["file"] and sent["content"] == "Selam"
        assert not sent["allowed_mentions"].everyone
        assert sent["view"].children[0].url == "https://example.com/kurallar"
        status, left = await act(op="delete", id=item["id"])
        assert status == 200 and not left["designs"]["templates"]
        assert (await call("design", id=item["id"])).status == 400

    panel_run(bot, g, work)


# Discord sınırını aşan veya güvensiz bağlantı içeren tasarımların reddedildiğini sınar.
# Kullandığı: database.store.Denied, services.designer.clean, design.
@pytest.mark.parametrize(
    "changes",
    [
        {"title": "a" * 257},
        {"color": "red"},
        {"card": 1},
        {"fields": [{"name": "", "value": "x"}]},
        {"fields": [{"name": "a", "value": "b"}] * 11},
        {"buttons": [{"label": "x", "url": "http://example.com"}]},
        {"buttons": [{"label": "x", "url": "javascript:alert(1)"}]},
        {"buttons": [{"label": "x", "url": "https://example.com"}] * 6},
        {"description": "a" * 4000, "fields": [{"name": "a", "value": "b" * 1000}] * 3},
    ],
)
def test_design_rejects(changes):
    with pytest.raises(Denied):
        designer.clean(design(**changes))


# Boş tasarımın ve bozuk ya da büyük görselin kabul edilmediğini doğrular.
# Kullandığı: services.designer.visible, services.designer.clean, design, database.store.Denied,
# services.designer.picture.
def test_design_empty_and_picture():
    bare = {"content": "", "title": "", "description": "", "fields": [], "buttons": []}
    assert not designer.visible(designer.clean(design(**bare, footer="yalnız")), "")
    assert designer.visible(designer.clean(design(**bare)), "x")
    for bad in ("bozuk", "a" * (designer.IMAGE_BYTES + 1), 5):
        with pytest.raises(Denied):
            designer.picture(bad)
    assert designer.picture(None) == ""


# Başka sunucunun değişiklik geçmişinin görülemediğini ve geri alınamadığını sınar.
# Kullandığı: panel_run.
def test_history_is_owner_only(bot, g):  # noqa: F811
    # Yabancı sunucuya ait kayıt ekleyip okumayı ve geri almayı dener.
    # Çağıran: test_history_is_owner_only.
    async def work(panel, call, token):
        with bot.store.db as db:
            db.execute(
                "INSERT INTO panel_history(guild,actor,setting,value) VALUES(2,1,'rank','1')"
            )
        history = (await (await call("history")).json())["history"]
        assert not history["rows"]
        other = bot.store.db.execute("SELECT id FROM panel_history WHERE guild=2").fetchone()[0]
        assert (await call("undo", id=other)).status == 400
        assert json.dumps(history) and OWNER

    panel_run(bot, g, work)
