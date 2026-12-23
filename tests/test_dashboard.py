import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest
from aiohttp.test_utils import TestClient, TestServer

from cogs.dashboard import ORIGIN, Dashboard
from database.registration import Applications
from database.store import Store
from services.ranking import Ranking


# Panel girişinin süre, yetki, sunucu ve işlem sınırlarını uçtan uca sınar.
def test_dashboard_scoped_and_expiring(monkeypatch):
    # Test sunucusunda giriş, ayar, oturum ve salt okunur erişim akışlarını yürütür.
    # Çağıran: test_dashboard_scoped_and_expiring.
    # Kullandığı: database.store.Store, services.ranking.Ranking,
    # database.registration.Applications, cogs.dashboard.Dashboard, cogs.dashboard.Dashboard.issue.
    async def exercise():
        store = Store(":memory:")
        Ranking(store)
        Applications(store)
        guild = Obj(id=7, owner_id=6, member_count=69, name="Test", unavailable=False)
        bot = Obj(
            store=store,
            allowed={7},
            is_ready=lambda: True,
            get_guild=lambda gid: guild,
            intents=Obj(message_content=False),
        )
        monkeypatch.delenv("DISCORD_OAUTH_SECRET", raising=False)
        panel = Dashboard(bot)
        audit = AsyncMock()
        monkeypatch.setattr("cogs.dashboard.audit_event", audit)
        now = [100]
        monkeypatch.setattr("cogs.dashboard.monotonic", lambda: now[0])
        host = {"Host": "127.0.0.1:8765"}
        async with TestClient(TestServer(panel.app())) as client:
            # Oturum koduyla panele tek işlem isteği gönderir.
            # Çağıran: test_dashboard_scoped_and_expiring.exercise,
            # test_dashboard_scoped_and_expiring.exercise.begin.
            async def call(code, action="login", origin=ORIGIN, **kwargs):
                return await client.post(
                    "/api",
                    json={"action": action, **kwargs},
                    headers={**host, "Origin": origin, "Authorization": "Bearer " + code},
                )

            for path in ["/", "/app.css", "/app.js"]:
                res = await client.get(path, headers=host)
                assert res.status == 200 and res.headers["Cache-Control"] == "no-store"
                assert len(await res.text()) > 300
            assert (await client.get("/", headers={"Host": "invalid.test"})).status == 403
            code = panel.issue(guild)
            assert (await call(code, origin="https://example.org")).status == 403
            now[0] += 121
            assert (await call(code)).status == 401
            code = panel.issue(guild)
            result = await (await call(code)).json()
            assert result["state"]["members"] == 69
            assert (await call(code)).status == 401
            key = result["session"]
            short = (await (await call(key, "shortcuts")).json())["shortcuts"]
            assert not short["config"]["enabled"]
            assert (await call(key, "shortcutsSave", config=short["config"])).status == 200
            assert (await call(key, "shortcutsSave", config={"enabled": True})).status == 400
            ops = (await (await call(key, "ops")).json())["ops"]
            assert ops["guild"] == "7" and ops["options"]["log_days"] == 7
            assert (await call(key, "opsSave", options={})).status == 400
            assert (await call(key, "set", key="secret", value=True)).status == 400
            assert (await call(key, "set", key="protect", value=True)).status == 409
            assert (await call(key, "set", key="games", value=False, guild=999)).status == 200
            assert store.get(7, "module:games") == "0" and store.get(999, "module:games") is None
            audit.assert_awaited_once()
            assert result["state"]["canMonitor"]
            assert (await call(key, "system")).status == 200
            helper = AsyncMock(side_effect=[{"digest": "abc", "count": 1}, {"count": 1}])
            monkeypatch.setattr("cogs.dashboard.maintenance", helper)
            plan = await (await call(key, "preview")).json()
            assert "digest" not in plan["plan"]
            assert (await call(key, "clean", nonce=plan["nonce"])).status == 200
            assert (await call(key, "clean", nonce=plan["nonce"])).status == 409
            helper.assert_awaited_with("abc")
            bot.allowed.add(8)
            assert (await call(key, "preview")).status == 403
            bot.allowed.remove(8)
            assert (await call(key, "set", key="message_xp", value=True)).status == 400
            assert (await call(key, "set", key="message_xp", value=101)).status == 400
            state = (await (await call(key, "set", key="message_xp", value=40)).json())["state"]
            assert state["xp"] == 40 and len(state["activity"]) == 30
            assert state["history"][0][1:] == ["6", "message_xp", 40]
            assert (await call(key, "logout")).status == 200
            assert (await call(key, "status")).status == 401
            key = (await (await call(panel.issue(guild))).json())["session"]
            now[0] += 901
            assert (await call(key, "status")).status == 401
            key = (await (await call(panel.issue(guild))).json())["session"]
            guild.owner_id = 3
            assert (await call(key, "status")).status == 403
            from urllib.parse import parse_qs, urlsplit

            panel.secret = "test-only"
            bot.application_id = 123

            # Discord giriş akışını başlatıp doğrulama bilgilerini alır.
            # Çağıran: test_dashboard_scoped_and_expiring.exercise.
            # Kullandığı: test_dashboard_scoped_and_expiring.exercise.call,
            # cogs.dashboard.Dashboard.issue.
            async def begin():
                res = await call(panel.issue(guild))
                data = await res.json()
                assert "session" not in data
                url = urlsplit(data["authorize"])
                assert url.hostname == "discord.com"
                return parse_qs(url.query)["state"][0], res.cookies["hb_bind"].value

            # Giriş dönüşünü verilen durum ve çerezle tamamlamayı dener.
            # Çağıran: test_dashboard_scoped_and_expiring.exercise.
            async def finish(state, cookie):
                client.session.cookie_jar.clear()
                return await client.post(
                    "/api",
                    json={"action": "oauth", "code": "fake"},
                    headers={
                        **host,
                        "Origin": ORIGIN,
                        "Authorization": "Bearer " + state,
                        "Cookie": "hb_bind=" + cookie,
                    },
                )

            who = AsyncMock(return_value=7)
            monkeypatch.setattr("cogs.dashboard.identity", who)
            state, cookie = await begin()
            assert (await finish(state, "invalid")).status == 401
            who.assert_not_called()
            assert (await finish(state, cookie)).status == 403
            who.return_value = guild.owner_id
            state, cookie = await begin()
            assert "session" in await (await finish(state, cookie)).json()
            assert (await finish(state, cookie)).status == 401
            store.setup(7, 15, 16)
            store.put(7, "reader", 1)
            guild.get_member = lambda uid: Obj(id=uid, get_role=lambda rid: rid == 15)
            guild.get_role = lambda rid: Obj(id=rid)
            who.return_value = 9
            res = await call(panel.issue(guild, 9))
            data = await res.json()
            state = parse_qs(urlsplit(data["authorize"]).query)["state"][0]
            auth = await (await finish(state, res.cookies["hb_bind"].value)).json()
            assert auth["state"]["readonly"]
            assert (
                not {"logs", "health", "people", "history", "channels", "announcements"}
                & auth["state"].keys()
            )
            key = auth["session"]
            for action in (
                "system",
                "preview",
                "clean",
                "ops",
                "opsSave",
                "structure",
                "snapshot",
                "restoreName",
                "restoreRole",
                "memberRole",
                "ticketReply",
                "routeLog",
                "flows",
                "shortcuts",
                "shortcutsSave",
                "flowTest",
                "flowSave",
                "reviewLog",
                "noteHistory",
                "guestAuto",
            ):
                assert (await call(key, action)).status == 403
            assert (await call(key, "set", key="games", value=True)).status == 403
            assert (await call(key, "schedule")).status == 403
            store.put(7, "reader", 0)
            assert (await call(key, "status")).status == 403
        store.db.close()

    asyncio.run(exercise())


# Web panelinin yalnızca güncel sunucu sahibine açıldığını ve eski oturumu kapattığını sınar.
@pytest.mark.parametrize("suffix", ["", "?renk=1"])
def test_public_owner_login(monkeypatch, suffix):
    from urllib.parse import parse_qs, urlsplit

    from cogs.dashboard import BIND, CALLBACK, COOKIE, DOMAIN, PUBLIC

    # Discord girişini, çıkışı ve sunucu devrini test istemcisiyle yürütür.
    # Çağıran: test_public_owner_login.
    # Kullandığı: cogs.dashboard.Dashboard.
    async def run():
        guild = Obj(id=7, owner_id=6, unavailable=False)
        bot = Obj(
            allowed={7},
            is_ready=lambda: True,
            get_guild=lambda gid: guild,
            application_id=123,
            store=Obj(get=lambda *_: None, roles=lambda _: None),
        )
        guild.get_member = lambda uid: None
        panel = Dashboard(bot)
        panel.secret = "test"
        monkeypatch.setattr(panel, "state", lambda g, readonly: {"ok": True})
        identify = AsyncMock(return_value=6)
        monkeypatch.setattr("cogs.dashboard.identity", identify)
        h = {"Host": DOMAIN}
        async with TestClient(TestServer(panel.app(public=True))) as c:
            # Panel adresini yönlendirmeyi izlemeden ister.
            # Çağıran: test_public_owner_login.run.start, test_public_owner_login.run.
            async def get(path, cookies=None):
                return await c.get(path, headers=h, cookies=cookies, allow_redirects=False)

            # Giriş adresini açıp Discord dönüş bağlantısını ve çerezini hazırlar.
            # Çağıran: test_public_owner_login.run.
            # Kullandığı: test_public_owner_login.run.get.
            async def start():
                response = await get("/auth/login" + suffix)
                query = parse_qs(urlsplit(response.headers["Location"]).query)
                assert query["redirect_uri"] == [CALLBACK] and query["scope"] == ["identify"]
                return "/auth/callback?code=mock&state=" + query["state"][0], {
                    BIND: response.cookies[BIND].value
                }

            assert (await get("/panel" + suffix)).headers["Location"] == "/auth/login" + suffix
            assert (await c.get("/auth/login", headers={"Host": "127.0.0.1:8765"})).status == 403
            path, cookies = await start()
            assert (await get(path)).headers["Location"] == "/?login=expired"
            identify.assert_not_awaited()
            r = await get(path, cookies)
            assert r.headers["Location"] == "/panel" + suffix
            token = r.cookies[COOKIE]
            html = await (await get("/panel", {COOKIE: token.value})).text()
            footer = html.split("<footer>")[1].split("</footer>")[0]
            assert "Discord ile yeniden giriş yap" in footer and "kod" not in footer
            assert token["secure"] and token["httponly"]
            assert (await get(path, cookies)).headers["Location"] == "/?login=expired"

            # Oturum çerezi ve seçilen kaynakla panel işlemi gönderir.
            # Çağıran: test_public_owner_login.run.
            async def api(action, origin=PUBLIC):
                return await c.post(
                    "/api",
                    headers={**h, "Origin": origin},
                    cookies={COOKIE: token.value},
                    json={"action": action},
                )

            assert (await api("status")).status == 200
            assert (await api("status", ORIGIN)).status == 403
            assert (await api("login")).status == 403
            assert (await api("logout")).status == 200
            assert (await api("status")).status == 401
            identify.return_value = 42
            assert (await get(*await start())).headers["Location"] == "/?login=denied"
            assert not panel.sessions

            # Sunucu devredildiğinde önceki sahibin açık oturumu da geçersiz olmalı.
            identify.return_value = guild.owner_id
            token = (await get(*await start())).cookies[COOKIE]
            guild.owner_id = 42
            assert (await get("/panel", {COOKIE: token.value})).headers["Location"] == "/auth/login"
            assert (await api("status")).status == 403
            assert not panel.sessions

    asyncio.run(run())
