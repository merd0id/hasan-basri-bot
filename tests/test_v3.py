import asyncio
from datetime import date
from time import time
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from PIL import Image

from cogs.lobby import LobbyView, card, change
from database.community import bank, close_month, funds, gift, prices
from database.release import credit, prune
from database.store import Denied, Store
from services import log_search
from services.cards import profile_card
from services.publishing import publish_due, schedule
from services.ranking import Ranking, today


# Boş bellek veritabanı verir ve test sonunda kapatır.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store.
@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.db.close()


# Banka işlemlerinin parayı eksiltmeden aktardığını ve hatalı miktarı reddettiğini sınar.
# Kullandığı: database.release.credit, database.community.bank, database.store.Denied,
# database.community.funds.
def test_funds_atomic(store):
    db = store.db
    with db:
        credit(db, 1, 1, 100, "test")
    assert bank(db, 1, 1, 60, True) == (40, 60)
    for a, d in [(50, True), (61, False), (0, False), (-1, True), (True, False)]:
        with pytest.raises(Denied):
            bank(db, 1, 1, a, d)
    assert funds(db, 2, 1) == (0, 0)
    assert funds(db, 1, 1) == (40, 60)
    assert bank(db, 1, 1, 60, False) == (100, 0)
    assert db.execute("SELECT sum(delta) FROM ledger").fetchone()[0] == 100


# Hediye alımında para ile envanterin birlikte değiştiğini, ikinci hediyenin reddedildiğini sınar.
# Kullandığı: database.community.prices, services.ranking.today, database.store.Denied,
# database.community.gift, database.release.credit ve 1 yer daha.
def test_gift_atomic(store):
    db = store.db
    price = prices(today())[0]["lav"]
    with pytest.raises(Denied):
        gift(db, 1, 1, 2, "lav", price)
    assert not db.execute("SELECT * FROM inventory").fetchall()
    with db:
        credit(db, 1, 1, 200, "test")
    gift(db, 1, 1, 2, "lav", price)
    with pytest.raises(Denied):
        gift(db, 1, 1, 2, "lav", price)
    assert funds(db, 1, 1) == (200 - price, 0)
    assert db.execute("SELECT * FROM inventory").fetchall() == [(1, 2, "lav")]


# Ay derecelerinin yalnızca kendi ayını saydığını ve ödülü bir kez verdiğini sınar.
# Kullandığı: services.ranking.Ranking, database.community.close_month.
def test_podium_boundary(store):
    data = Ranking(store)
    with store.db:
        store.db.executemany(
            "INSERT INTO rank_daily(guild,user,day,messages) VALUES(?,?,?,?)",
            [
                (1, 3, "2025-12-30", 5),
                (1, 2, "2025-12-31", 5),
                (1, 5, "2026-01-01", 50),
                (2, 9, "2025-12-31", 1000),
            ],
        )
    for _ in range(2):
        close_month(data, 1, date(2026, 1, 5))
    assert store.db.execute("SELECT * FROM podium ORDER BY place").fetchall() == [
        (1, "2025-12", 1, 2, 50),
        (1, "2025-12", 2, 3, 50),
    ]


# Ekip kadrosunun hazır olma, yedek ve ayrılma kurallarını sınar.
# Kullandığı: cogs.lobby.change, cogs.lobby.card, database.store.Denied, cogs.lobby.LobbyView.
def test_lobby_waiting():
    s = {"players": [1], "size": 2, "ready": [], "game": "A", "mode": "B", "end": 1}
    for uid in range(2, 8):
        change(s, uid, "join")
    for uid in (1, 2):
        change(s, uid, "ready")
    assert "hazır" in card(s).author.name
    with pytest.raises(Denied):
        change(s, 3, "ready")
    with pytest.raises(Denied):
        change(s, 8, "join")
    change(s, 2, "leave")
    assert s["players"][:2] == [1, 3] and s["ready"] == [1]
    assert LobbyView().is_persistent()


# Ekip durumunun yeni görünümden devam ettiğini ve süresi dolunca kapandığını sınar.
def test_lobby_restart(store):
    import json

    s = {
        "players": [1],
        "size": 2,
        "ready": [],
        "game": "A",
        "mode": "B",
        "end": int(time()) + 1800,
    }
    with store.db:
        store.db.execute("INSERT INTO lobby VALUES(1,5,6,1,?,?)", (s["end"], json.dumps(s)))

    # Üyeyi ekibe sokar, hazır yapar ve ilanın süresini geçirir.
    # Çağıran: test_lobby_restart.
    # Kullandığı: cogs.lobby.LobbyView.press, cogs.lobby.LobbyView, database.store.Denied.
    async def exercise():
        bot = Obj(store=store, allowed={1}, get_cog=lambda name: Obj(lock=asyncio.Lock()))
        i = Obj(
            guild=Obj(owner_id=1),
            guild_id=1,
            user=Obj(id=3),
            client=bot,
            message=Obj(id=5),
            channel_id=6,
            response=AsyncMock(),
            edit_original_response=AsyncMock(),
            followup=AsyncMock(),
        )
        await LobbyView().press(i, "join")
        await LobbyView().press(i, "ready")
        updated = json.loads(store.db.execute("SELECT state FROM lobby").fetchone()[0])
        assert updated["ready"] == [3]
        with store.db:
            store.db.execute("UPDATE lobby SET expires=1")
        with pytest.raises(Denied):
            await LobbyView().press(i, "leave")

    asyncio.run(exercise())


# Animasyonlu profil kartının farklı puanlarda birden çok kare ürettiğini doğrular.
# Kullandığı: services.cards.profile_card.
@pytest.mark.parametrize("xp", [0, 187, 399])
def test_gif(xp):
    with Image.open(profile_card("Üye", xp, 1, [], "lav", "neon", 99, animated=True)) as im:
        assert im.n_frames > 1 and im.size == (960, 340)


# Log aramasının yalnızca kendi sunucusunu gösterdiğini ve eski kaydı sildiğini sınar.
# Kullandığı: services.ranking.Ranking, services.log_search.listing, database.release.prune.
def test_index_scoped(store):
    Ranking(store)
    with store.db:
        store.db.executemany(
            "INSERT INTO audit_index(guild,kind,actor,channel,message) VALUES(?,?,?,?,?)",
            [(1, "message", 2, 3, 4), (9, "bot", 6, 7, 8)],
        )
    guild = Obj(id=1, members=[], get_member=lambda _: None, get_channel=lambda _: None)
    state = log_search.listing(Obj(store=store), guild, {})
    assert state["total"] == 1 and state["rows"][0]["url"].endswith("/1/3/4")
    with store.db:
        store.db.execute("UPDATE audit_index SET created=1")
    prune(store.db)
    assert store.db.execute("SELECT count(*) FROM audit_index").fetchone()[0] == 0


# Zamanlanmış duyurunun bir kez gittiğini, sahip değişirse gönderilmediğini sınar.
# Kullandığı: services.publishing.schedule, services.publishing.publish_due.
@pytest.mark.parametrize("changed", [False, True])
def test_announcement(store, monkeypatch, changed):
    monkeypatch.setattr("services.publishing.audit_event", AsyncMock())
    ch = Obj(
        id=4,
        name="test",
        send=AsyncMock(),
        permissions_for=lambda m: Obj(view_channel=True, send_messages=True),
    )
    g = Obj(id=1, owner_id=2, me=None, text_channels=[ch], get_channel=lambda n: ch)
    data = {"due": int(time()) + 60, "body": "@everyone", "channel": "4"}
    with pytest.raises(web.HTTPBadRequest):
        schedule(store, g, "schedule", {**data, "channel": "6"})
    schedule(store, g, "schedule", data)
    if changed:
        g.owner_id = 9
    with store.db:
        store.db.execute("UPDATE announcements SET due=unixepoch()-1")
    for _ in range(2):
        asyncio.run(publish_due(Obj(store=store), g))
    assert ch.send.await_count == int(not changed)
    if not changed:
        assert ch.send.await_args.kwargs["allowed_mentions"].everyone is False


# Mesaj önizlemesinin izinle açıldığını ve gizli değer ile yaş sınırlı kanalı koruduğunu sınar.
# Kullandığı: cogs.guard.excerpts.
def test_preview_is_opt_in_and_skips_restricted_channels(store):
    from unittest.mock import Mock

    import discord

    from cogs.guard import excerpts

    channel = Mock(spec=discord.TextChannel)
    channel.is_nsfw.return_value = False
    channel.permissions_for.return_value.view_channel = True
    bot = Obj(store=store, intents=Obj(message_content=True))
    g = Obj(id=1, get_channel=lambda cid: channel, default_role=None)
    message = Obj(channel=Obj(id=1), author=Obj(bot=False), webhook_id=None, content="Merhaba")
    assert excerpts(bot, g, message) == ()
    store.put(1, "log_preview", 1)
    assert excerpts(bot, g, message, "Selam") == (("Önce", "Merhaba"), ("Sonra", "Selam"))
    assert excerpts(bot, g, None, "Selam", message.channel.id)[1][1] == "Selam"
    message.content = "Merhaba <@123456789012345678> https://example.org/private"
    assert excerpts(bot, g, message)[0][1] == message.content
    message.content = "token=test"
    assert "test" not in excerpts(bot, g, message)[0][1]
    channel.is_nsfw.return_value = True
    assert not excerpts(bot, g, message)
    channel.is_nsfw.return_value = False
    channel.permissions_for.return_value.view_channel = False
    message.content = "a" * 2000
    assert excerpts(bot, g, message)[0][1] == message.content
    channel.is_nsfw.return_value = True
    store.put(1, "log_preview_nsfw", 1)
    assert excerpts(bot, g, message, "yeni")[1][1] == "yeni"
    store.put(1, "log_preview", 0)
    assert not excerpts(bot, g, message)


# Günlük oyun sınırının banka hareketlerini saymadığını doğrular.
# Kullandığı: database.release.credit, services.games.play, database.community.funds,
# database.store.Denied.
def test_reward_limit_excludes_bank(store):
    from services.games import play

    with store.db:
        for _ in range(50):
            credit(store.db, 1, 1, 10, "Bankadan çekme")
    play(store.db, 1, 1, "zar", "tek")
    with store.db:
        for _ in range(50):
            credit(store.db, 1, 1, 10, "zar")
    before = funds(store.db, 1, 1)
    with pytest.raises(Denied, match="50 oyun"):
        play(store.db, 1, 1, "zar", "tek")
    assert funds(store.db, 1, 1) == before


# Mesaj trafiğinin sunucuya göre tutulduğunu ve süresi dolunca silindiğini sınar.
# Kullandığı: cogs.guard.register, services.insights.record_health, services.insights.trends,
# database.release.prune.
def test_traffic_retention(store):
    from cogs.guard import register
    from services.insights import record_health, trends

    register(store, 1, 2, "message", 1, 33)
    register(store, 2, 2, "message", 1, 99)
    for _ in range(2):
        record_health(Obj(store=store, latency=0.1), Obj(id=1, member_count=8))
    state = trends(store.db, 1)
    assert sum(state["hourly"]) == 1 and state["traffic"] == [["33", 1]]
    assert len(state["samples"]) == 1
    with store.db:
        store.db.execute("UPDATE traffic SET day='2002-02-02'")
    prune(store.db)
    assert not trends(store.db, 1)["traffic"]
