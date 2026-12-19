import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

from aiohttp.test_utils import TestClient, TestServer

from cogs.dashboard import ORIGIN, Dashboard
from database.registration import Applications
from database.store import Store
from services.ranking import Ranking


def test_dashboard_scoped_and_expiring(monkeypatch):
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

            async def begin():
                res = await call(panel.issue(guild))
                data = await res.json()
                assert "session" not in data
                url = urlsplit(data["authorize"])
                assert url.hostname == "discord.com"
                return parse_qs(url.query)["state"][0], res.cookies["hb_bind"].value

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
            guild.get_member = lambda uid: Obj(get_role=lambda rid: rid == 15)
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
            for action in ("system", "preview", "clean"):
                assert (await call(key, action)).status == 403
            assert (await call(key, "set", key="games", value=True)).status == 403
            assert (await call(key, "schedule")).status == 403
            store.put(7, "reader", 0)
            assert (await call(key, "status")).status == 403
        store.db.close()

    asyncio.run(exercise())
