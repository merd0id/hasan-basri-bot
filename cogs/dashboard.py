"""Single-owner, loopback-only management over an SSH tunnel."""

import asyncio
import secrets
from datetime import timedelta
from pathlib import Path
from time import monotonic

from aiohttp import web
from discord import app_commands as ac
from discord.ext import commands

from cogs.hub import MODULES, SWITCHES, enabled
from core.audit import audit_event
from core.config import VERSION
from core.permissions import access
from core.ui import reply
from database.store import Denied
from services.ranking import today

STATIC = Path(__file__).resolve().parents[1] / "services" / "panel"
HOST = "127.0.0.1"
PORT = 8765
ORIGIN = f"http://{HOST}:{PORT}"
HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class Dashboard(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.codes = {}
        self.sessions = {}
        self.runner = None
        self.lock = asyncio.Lock()

    def cleanup(self):
        for mapping in (self.codes, self.sessions):
            for key, (_, _, expires) in list(mapping.items()):
                if expires <= monotonic():
                    del mapping[key]

    def issue(self, g):
        self.cleanup()
        for mapping in (self.codes, self.sessions):
            for key, (gid, _, _) in list(mapping.items()):
                if gid == g.id:
                    del mapping[key]
        code = secrets.token_urlsafe(24)
        self.codes[code] = (g.id, g.owner_id, monotonic() + 120)
        return code

    def app(self):
        @web.middleware
        async def local(request, handler):
            if request.headers.get("Host") != f"{HOST}:{PORT}":
                raise web.HTTPForbidden()
            if request.method == "POST" and (
                request.headers.get("Origin") != ORIGIN
                or request.content_type != "application/json"
            ):
                raise web.HTTPForbidden()
            response = await handler(request)
            response.headers.update(HEADERS)
            return response

        app = web.Application(middlewares=[local], client_max_size=2048)

        async def page(request):
            filename, mime = {
                "/": ("index.html", "text/html"),
                "/app.js": ("app.js", "application/javascript"),
                "/app.css": ("app.css", "text/css"),
            }[request.path]
            return web.Response(
                text=(STATIC / filename).read_text(encoding="utf8"), content_type=mime
            )

        for path in ("/", "/app.js", "/app.css"):
            app.router.add_get(path, page)
        app.router.add_post("/api", self.api)
        return app

    async def start(self):
        async with self.lock:
            if self.runner:
                return
            runner = web.AppRunner(self.app(), access_log=None, handle_signals=False)
            await runner.setup()
            try:
                await web.TCPSite(runner, HOST, PORT).start()
            except OSError as exc:
                await runner.cleanup()
                raise Denied("Yerel panel portu kullanılamıyor. 8765 portunu kontrol et.") from exc
            self.runner = runner

    async def cog_unload(self):
        if self.runner:
            await self.runner.cleanup()
            self.runner = None
        self.sessions.clear()
        self.codes.clear()

    @ac.command(
        name="webpanel",
        description="Sunucu sahibi için iki dakika geçerli tek kullanımlık panel kodu oluşturur.",
    )
    async def open_panel(self, i):
        g, _, _ = access(i, True)
        await self.start()
        code = self.issue(g)
        await reply(
            i,
            "Yönetim paneli",
            f"VPS için önce SSH tünelini aç. Tarayıcıda <{ORIGIN}/> adresine git.\n\nTek kullanımlık kod • 2 dakika\n`{code}`\n\nKodu paylaşma. Yeni kod önceki oturumu kapatır.",
        )

    def snapshot(self, g):
        store = self.bot.store
        db = store.db

        def count(query):
            return db.execute(query, (g.id,)).fetchone()[0]

        days = [today() - timedelta(days=n) for n in reversed(range(7))]
        rows = dict(
            db.execute(
                "SELECT day,sum(messages) FROM rank_daily WHERE guild=? AND day BETWEEN ? AND ? GROUP BY day",
                (g.id, days[0].isoformat(), days[-1].isoformat()),
            )
        )
        return {
            "name": g.name,
            "version": VERSION,
            "members": g.member_count,
            "tickets": count("SELECT count(*) FROM tickets WHERE guild=?"),
            "pending": count("SELECT count(*) FROM applications WHERE guild=? AND state='pending'"),
            "draws": count("SELECT count(*) FROM giveaways WHERE guild=? AND result IS NULL"),
            "chart": [[d.strftime("%d.%m"), rows.get(d.isoformat(), 0)] for d in days],
            "emergency": bool(store.get(g.id, "emergency")),
            "protect": store.get(g.id, "protect") == "1",
            "modules": [
                {"key": k, "title": MODULES[k][1], "on": enabled(store, g.id, k)}
                for k in MODULES
                if k in SWITCHES
            ],
        }

    async def api(self, request):
        self.cleanup()
        try:
            data = await request.json()
        except (ValueError, UnicodeError):
            raise web.HTTPBadRequest() from None
        if not isinstance(data, dict):
            raise web.HTTPBadRequest()
        action = data.get("action")
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            raise web.HTTPUnauthorized()
        key = auth[7:]
        entry = self.codes.pop(key, None) if action == "login" else self.sessions.get(key)
        if not entry:
            raise web.HTTPUnauthorized()
        gid, owner, _ = entry
        g = self.bot.get_guild(gid)
        if (
            not self.bot.is_ready()
            or not g
            or g.unavailable
            or gid not in self.bot.allowed
            or g.owner_id != owner
        ):
            self.sessions.pop(key, None)
            raise web.HTTPForbidden()
        if action == "logout":
            self.sessions.pop(key, None)
            return web.json_response({})
        if action == "login":
            token = secrets.token_urlsafe(32)
            self.sessions[token] = (gid, owner, monotonic() + 900)
            return web.json_response({"session": token, "state": self.snapshot(g)})
        if action == "set":
            name = data.get("key")
            value = data.get("value")
            if (
                not isinstance(name, str)
                or type(value) is not bool
                or name not in SWITCHES | {"emergency", "protect"}
            ):
                raise web.HTTPBadRequest()
            if value and name == "protect" and not self.bot.intents.message_content:
                raise web.HTTPConflict()
            if name in SWITCHES:
                self.bot.store.put(gid, "module:" + name, int(value))
            else:
                self.bot.store.put(gid, name, "1" if value else None)
            await audit_event(self.bot, g, f"Web paneli • {owner} • {name} • {int(value)}", "bot")
        elif action != "status":
            raise web.HTTPBadRequest()
        return web.json_response({"state": self.snapshot(g)})
