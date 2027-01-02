"""Kurucu paneli, yönetici ve moderatör ekranları, isteğe bağlı salt okunur özet."""

import asyncio
import base64
import logging
import os
import secrets
from datetime import timedelta
from pathlib import Path
from time import monotonic

import discord
from aiohttp import ClientError, web
from discord import app_commands as ac
from discord.ext import commands

from cogs.hub import MODULES, SWITCHES, enabled
from core.audit import audit_event
from core.config import VERSION
from core.permissions import access
from core.ui import reply
from database.store import Denied
from services import member_panel, panel_history, panel_home, site_look, staff_panel
from services import welcome_center as wc
from services.insights import insights
from services.live_panel import owner_reply
from services.oauth import authorize, identity
from services.panel_fields import snowflake
from services.publishing import drafts, schedule
from services.ranking import today
from services.system_health import maintenance, sample

log = logging.getLogger(__name__)
STATIC = Path(__file__).resolve().parents[1] / "services" / "panel"
# Paneli yalnızca yerel arayüzde dinle. Uzak yönetim için SSH tüneli kullan.
HOST = "127.0.0.1"
PORT = 8765
ORIGIN = f"http://{HOST}:{PORT}"
PUBLIC_REQUEST = web.RequestKey("hb_public", bool)
RENEWED = web.RequestKey("hb_renewed", str)
SESSION_KEY = web.RequestKey("hb_session", str)
# İşlem yapıldıkça oturum 15 dakika uzar. Giriş ne kadar etkin olursa olsun 8 saatte yenilenir.
IDLE = 900
LONGEST = 8 * 3600
# services/ altındaki yönetim modüllerine giden istekler
MANAGE = {
    "live",
    "wait",
    "history",
    "cases",
    "logs",
    "calendar",
    "calendarAct",
    "uiSave",
    "designs",
    "design",
    "designAct",
    "watch",
    "mock",
    "members",
    "member",
    "memberAct",
    "setup",
    "setupSave",
    "desk",
    "deskAct",
    "conversation",
    "entrants",
    "stats",
    "site",
    "siteMock",
    "siteSave",
    "access",
    "accessSave",
    "accessClose",
    "work",
    "workAct",
    "team",
    "teamAct",
}
# Gövdesi büyük olabilen kayıtlar. Diğer istekler 8 KiB ile sınırlıdır.
BODY_LIMITS = {
    "designAct": 198000,
    "arrivalSave": 200000,
    "presenceSave": 32768,
    "setupSave": 32768,
    "deskAct": 16384,
    "systemsSave": 198000,
    "autoSave": 65536,
    "shortcutsSave": 65536,
    "mock": 32768,
    "siteMock": 65536,
    "siteSave": 65536,
}
# Yeni olay bekleyen istek bu süre açık kalır. Sayı sınırı açık unutulan sekmeleri durdurur.
WAIT, WAITERS = 25, 8
DOMAIN = "hasanbasribot.merd0id.com"
PUBLIC = "https://" + DOMAIN
CALLBACK = PUBLIC + "/auth/callback"
COOKIE = "__Host-hb_session"
BIND = "__Host-hb_login"
HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' https://cdn.discordapp.com; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


# Yönetim panelinin web sunucusu, girişi ve bütün panel istekleri buradan geçer. Asıl işleri
# services altındaki modüllere yaptırır, kendisi oturum ve yetkiyi denetler.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Dashboard(commands.Cog):
    # Oturum, giriş kodu ve kilit kayıtlarını bellekte açar. Bot yeniden başlayınca bütün girişler
    # bu yüzden kapanır.
    def __init__(self, bot):
        """Giriş kodları ve oturumlar için bellekte ayrı kayıtlar oluştur."""
        self.bot = bot
        self.codes = {}
        self.plans = {}
        self.secret = os.getenv("DISCORD_OAUTH_SECRET", "").strip()
        self.pending = {}
        self.sessions = {}
        self.births = {}
        # Oturum açılırken geçerli olan yetki. Değişirse oturum kapanır.
        self.levels = {}
        self.runner = None
        self.lock = asyncio.Lock()
        # Geri alınabilen kayıtlar sırayla işlenir. Önceki değer yanlış işleme bağlanmaz.
        self.saving = asyncio.Lock()
        self.closing = asyncio.Event()
        self.waiters = 0
        self.avatar = (None, None)
        self.public_runner = None
        self.logins = {}
        self.downloads = {}
        self.public_enabled = os.getenv("HB_PUBLIC_PANEL") == "1"

    # Süresi dolan kodları, oturumları ve temizlik planlarını siler. Her istekten önce çalıştığı
    # için eski anahtar kullanılamaz.
    # Çağıran: Dashboard.access_view, Dashboard.close_sessions, Dashboard.issue,
    # Dashboard.finish_login ve 3 yer daha.
    def cleanup(self):
        """Süresi geçen erişim kayıtlarını temizle."""
        for token, (_, _, expires) in list(self.plans.items()):
            if expires <= monotonic():
                del self.plans[token]
        for mapping in (self.codes, self.sessions, self.pending):
            for key, (_, _, _, expires) in list(mapping.items()):
                if expires <= monotonic():
                    del mapping[key]
        self.births = {k: v for k, v in self.births.items() if k in self.sessions}
        self.levels = {k: v for k, v in self.levels.items() if k in self.sessions}

    # Kişinin panel düzeyini bulur. Oturum açılırken ve her istekte yeniden sorulur, böylece alınan
    # yetki hemen etkisini yitirir.
    # Çağıran: Dashboard.open_session, Dashboard.close_sessions, Dashboard.issue,
    # Dashboard.finish_login ve 3 yer daha.
    # Kullandığı: services.staff_panel.level_of, Dashboard.reader.
    def level(self, g, uid):
        """Panele giriş düzeyi: owner, admin, mod, reader veya None."""
        if uid == g.owner_id:
            return "owner"
        if not self.secret:
            return None
        return staff_panel.level_of(self.bot.store, g, uid) or (
            "reader" if self.reader(g, uid) else None
        )

    # Yeni oturumu o anki yetki düzeyiyle kaydeder. Yetkili girişlerini kurucunun görebileceği
    # işlem geçmişine yazar.
    # Çağıran: Dashboard.finish_login, Dashboard.api.
    # Kullandığı: Dashboard.level, Dashboard.remember.
    def open_session(self, key, g, uid):
        """Oturumu başlat. Yetkilinin girişi kurucunun işlem geçmişine yazılır."""
        self.sessions[key] = (g.id, g.owner_id, uid, monotonic() + IDLE)
        self.births[key] = monotonic()
        self.levels[key] = level = self.level(g, uid)
        if level in staff_panel.LEVELS:
            self.remember(g.id, uid, "Panel girişi", staff_panel.LEVELS[level])

    # Panel erişimi sayfasında açık yetkili oturumlarını ve ayarları gösterir. Oturum anahtarlarını
    # yanıta koymaz.
    # Çağıran: Dashboard.manage.
    # Kullandığı: Dashboard.cleanup, services.member_panel.name_of, services.member_panel.avatar,
    # services.staff_panel.access_view.
    def access_view(self, g):
        """Panel erişimi sayfası. Oturum anahtarı tarayıcıya gönderilmez."""
        self.cleanup()
        now, seen = monotonic(), {}
        for key, (gid, _, actor, _) in self.sessions.items():
            if gid == g.id and self.levels.get(key) in staff_panel.LEVELS:
                minutes = int((now - self.births.get(key, now)) / 60)
                seen[actor] = (self.levels[key], max(minutes, seen.get(actor, ("", 0))[1]))
        rows = [
            [
                str(uid),
                member_panel.name_of(g, uid),
                member_panel.avatar(g.get_member(uid)),
                staff_panel.LEVELS[level],
                minutes,
            ]
            for uid, (level, minutes) in seen.items()
        ]
        url = PUBLIC + "/panel" if self.public_runner and len(self.bot.allowed) == 1 else ""
        return staff_panel.access_view(self.bot, g, bool(self.secret), url, rows)

    # Tek yetkilinin veya düzeyi değişenlerin oturumlarını kapatır. Kurucunun kendi oturumuna
    # dokunmaz.
    # Çağıran: Dashboard.manage.
    # Kullandığı: Dashboard.level, Dashboard.cleanup.
    def close_sessions(self, g, uid=None):
        """Seçilen yetkilinin, seçilmediyse yetkisi değişen herkesin oturumunu kapat."""
        for key, (gid, _, actor, _) in list(self.sessions.items()):
            if gid != g.id or actor == g.owner_id:
                continue
            if actor == uid if uid else self.level(g, actor) != self.levels.get(key):
                del self.sessions[key]
        self.cleanup()

    # Oturumu on beş dakika uzatır ancak toplam sekiz saati aşırmaz. Yalnızca kullanıcının yaptığı
    # işlemlerde çağrılır.
    # Çağıran: Dashboard.api.
    def renew(self, key):
        """Etkin oturumu uzat. Kalan süreyi saniye olarak döndür."""
        now = monotonic()
        born = self.births.setdefault(key, now)
        expires = min(now + IDLE, born + LONGEST)
        self.sessions[key] = (*self.sessions[key][:3], expires)
        return max(0, int(expires - now))

    # Salt okunur özet erişiminin açık ve kişinin yönetici rolünde olduğunu denetler. Acil durumda
    # bu erişim kapanır.
    # Çağıran: Dashboard.level, core.help_panel.visible_topics.
    def reader(self, g, uid):
        """Okuma yetkisini sunucu ve kullanıcı için denetle."""
        roles = self.bot.store.roles(g.id)
        return bool(
            self.secret
            and self.bot.store.get(g.id, "reader") == "1"
            and not self.bot.store.get(g.id, "emergency")
            and roles
            and (member := g.get_member(uid))
            and member.get_role(roles[0])
        )

    # Yerel giriş için iki dakikalık tek kullanımlık kod üretir. Aynı kişinin eski kodlarını ve
    # oturumlarını iptal eder.
    # Çağıran: Dashboard.open_panel.
    # Kullandığı: Dashboard.level, database.store.Denied, Dashboard.cleanup.
    def issue(self, g, uid=None):
        """Kısa ömürlü giriş kodunu hesaba ve sunucuya bağla."""
        uid = uid or g.owner_id
        if not self.level(g, uid):
            raise Denied("Panel erişimin kapalı. Kurucu Panel erişimi sayfasından açabilir.")
        self.cleanup()
        for mapping in (self.codes, self.sessions, self.pending):
            for key, (gid, _, actor, _) in list(mapping.items()):
                if gid == g.id and actor == uid:
                    del mapping[key]
        code = secrets.token_urlsafe(24)
        self.codes[code] = (g.id, g.owner_id, uid, monotonic() + 120)
        return code

    # Dış adresteki panelin yöneteceği tek sunucuyu verir. Birden çok izinli sunucu varsa yanlış
    # sunucuyu açmamak için reddeder.
    # Çağıran: Dashboard.begin_login, Dashboard.finish_login, Dashboard.app.page.
    def public_guild(self):
        """Tek sunucu kurulumunda yalnızca mevcut kurucu yönetebilir."""
        if not self.secret or len(self.bot.allowed) != 1 or not self.bot.is_ready():
            raise web.HTTPServiceUnavailable(text="Panel henüz hazır değil.")
        guild = self.bot.get_guild(next(iter(self.bot.allowed)))
        if not guild or guild.unavailable or not guild.owner_id:
            raise web.HTTPServiceUnavailable()
        return guild

    # Tanıtım sitesini yayımlar ve ayar açıksa dış panelin yerel dinleyicisini başlatır. Site
    # yazılamasa da panel açılmayı sürdürür.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: services.site_look.publish, Dashboard.app.
    @commands.Cog.listener()
    async def on_ready(self):
        # Yeni sürümün site dosyaları ve kayıtlı görünüm yayınla birlikte siteye geçer.
        try:
            await site_look.publish(self.bot)
        except OSError as exc:
            log.warning("Tanıtım sitesi yazılamadı • %s", type(exc).__name__)
        if not self.public_enabled or not self.secret:
            return
        async with self.lock:
            if self.public_runner:
                return
            runner = web.AppRunner(self.app(public=True), access_log=None, handle_signals=False)
            await runner.setup()
            try:
                await web.TCPSite(runner, HOST, 8766).start()
            except OSError:
                await runner.cleanup()
                raise
            self.public_runner = runner

    # Discord girişini başlatır, isteği tarayıcı çerezine bağlar. Bekleyen giriş sayısını
    # sınırlayarak belleğin doldurulmasını önler.
    # Çağıran: Dashboard.app.
    # Kullandığı: Dashboard.public_guild, services.oauth.authorize.
    async def begin_login(self, request):
        g = self.public_guild()
        now = monotonic()
        self.logins = {k: v for k, v in self.logins.items() if v[2] > now}
        if len(self.logins) >= 256:
            raise web.HTTPTooManyRequests()
        state = secrets.token_urlsafe(32)
        bind = secrets.token_urlsafe(32)
        self.logins[state + "." + bind] = (
            g.id,
            g.owner_id,
            now + 180,
            request.query.get("renk") == "1",
        )
        response = web.HTTPFound(authorize(self.bot.application_id, CALLBACK, state))
        response.set_cookie(
            BIND, bind, secure=True, httponly=True, samesite="Lax", max_age=180, path="/"
        )
        raise response

    # Discord dönüşünü tek kullanımlık durum ve çerezle doğrular. Kimlik ve yetki uygunsa oturum
    # çerezini verir.
    # Çağıran: Dashboard.app.
    # Kullandığı: services.oauth.identity, Dashboard.public_guild, Dashboard.level,
    # Dashboard.cleanup, Dashboard.open_session.
    async def finish_login(self, request):
        # Kod, tarayıcı çerezi ve tek kullanımlık state aynı akıştan gelmeli.
        bind = request.cookies.get(BIND, "")
        pending = self.logins.pop(request.query.get("state", "") + "." + bind, None)
        code = request.query.get("code", "")
        if not pending or pending[2] <= monotonic() or not code or len(code) > 512:
            raise web.HTTPFound("/?login=expired")
        try:
            uid = await identity(self.bot.application_id, self.secret, CALLBACK, code)
        except (ClientError, TimeoutError, ValueError, KeyError, TypeError):
            raise web.HTTPFound("/?login=expired") from None
        g = self.public_guild()
        level = self.level(g, uid)
        if (g.id, g.owner_id) != pending[:2] or level not in ("owner", *staff_panel.LEVELS):
            raise web.HTTPFound("/?login=denied")
        self.cleanup()
        token = secrets.token_urlsafe(32)
        self.open_session("public:" + token, g, uid)
        response = web.HTTPFound("/panel?renk=1" if pending[3] and level == "owner" else "/panel")
        response.del_cookie(BIND, path="/", secure=True, httponly=True, samesite="Lax")
        response.set_cookie(
            COOKIE, token, secure=True, httponly=True, samesite="Lax", max_age=IDLE, path="/"
        )
        raise response

    # Yedek dosyası için beş dakikalık gizli adres üretir. Yeni adres öncekini geçersiz kılar.
    # Çağıran: cogs.integrations.BackupDownload.callback.
    def offer_backup(self, g, path):
        """İndirme adresini döndür. Dış panel kapalıysa None verir."""
        if not self.public_runner or not self.can_monitor(g):
            return None
        token = secrets.token_urlsafe(32)
        self.downloads = {token: (path, g.id, g.owner_id, monotonic() + 300)}
        return f"{PUBLIC}/api?yedek={token}"

    # Geçerli adresle istenen yedeği gönderir. Kurucu değiştiyse veya süre dolduysa reddeder.
    # Adres süresi içinde yeniden kullanılabilir, yarım kalan indirme böylece sürdürülür.
    # Çağıran: Dashboard.app.
    async def download_backup(self, request):
        """Yedeği tarayıcıya dosya olarak gönder."""
        path, gid, owner, expires = self.downloads.get(
            request.query.get("yedek", ""), (None, 0, 0, 0)
        )
        g = self.bot.get_guild(gid) if path else None
        if expires <= monotonic() or not g or g.owner_id != owner or not self.can_monitor(g):
            raise web.HTTPNotFound(text="Bağlantının süresi doldu. Discord’dan yenisini al.")
        if not path.is_file():
            raise web.HTTPNotFound(text="Bu yedek temizlenmiş. Discord’dan yeni bağlantı al.")
        return web.FileResponse(
            path,
            headers={
                "Content-Type": "application/octet-stream",
                "Content-Disposition": f'attachment; filename="{path.name}"',
            },
        )

    # Yerel ve dış panelin aiohttp uygulamasını kurar. İkisi aynı yolları kullanır, yalnızca adres
    # ve giriş yöntemi değişir.
    # Çağıran: Dashboard.on_ready, Dashboard.start.
    # Kullandığı: Dashboard.begin_login, Dashboard.finish_login, Dashboard.api.
    def app(self, public=False):
        """HTTP yollarını uygulamaya kaydet."""

        # Her isteğin adresini ve gönderen siteyi denetler, yanıta güvenlik başlıklarını ekler.
        # Başka sitelerin panel adına işlem yapmasını önler.
        # Çağıran: Dashboard.app.
        @web.middleware
        async def local(request, handler):
            """Yerel erişim şartlarını doğrula."""
            request[PUBLIC_REQUEST] = public
            if request.headers.get("Host") != (DOMAIN if public else f"{HOST}:{PORT}"):
                raise web.HTTPForbidden()
            if request.method == "POST" and (
                request.headers.get("Origin") != (PUBLIC if public else ORIGIN)
                or request.content_type != "application/json"
            ):
                raise web.HTTPForbidden()

            # Kalan oturum süresini yanıt başlıklarına koyar. Paneldeki sayaç süreyi kendisi tahmin
            # etmek zorunda kalmaz.
            # Çağıran: Dashboard.app.local.
            def left():
                """Tarayıcı süreyi tahmin etmesin. 8 saat sınırını yalnızca sunucu bilir."""
                key = request.get(SESSION_KEY, "")
                if not (entry := self.sessions.get(key)):
                    return {}
                now = monotonic()
                limit = self.births.get(key, now) + LONGEST
                return {
                    "X-Session-Left": str(max(0, int(entry[3] - now))),
                    "X-Session-Limit": str(max(0, int(limit - now))),
                }

            try:
                response = await handler(request)
            except web.HTTPException as exc:
                exc.headers.update(HEADERS | left())
                raise
            response.headers.update(HEADERS | left())
            if token := request.get(RENEWED):
                left = int(self.sessions.get("public:" + token, (0, 0, 0, 0))[3] - monotonic())
                if left > 0:
                    response.set_cookie(
                        COOKIE,
                        token,
                        secure=True,
                        httponly=True,
                        samesite="Lax",
                        max_age=left,
                        path="/",
                    )
            return response

        app = web.Application(middlewares=[local], client_max_size=200000)

        # Panel sayfasını, birleştirilmiş betiği ve stil dosyasını gönderir. Dış adreste oturum
        # yoksa Discord girişine yönlendirir.
        # Çağıran: Dashboard.app.
        # Kullandığı: Dashboard.cleanup, Dashboard.public_guild, Dashboard.colors.
        async def page(request):
            """Tarayıcıya panel sayfasını gönder."""
            if public and request.path == "/panel":
                self.cleanup()
                entry = self.sessions.get("public:" + request.cookies.get(COOKIE, ""))
                if not entry or entry[1] != self.public_guild().owner_id:
                    raise web.HTTPFound(
                        "/auth/login?renk=1" if request.query.get("renk") == "1" else "/auth/login"
                    )
            filename, mime = {
                "/panel": ("index.html", "text/html"),
                "/": ("index.html", "text/html"),
                "/app.js": ("app.js", "application/javascript"),
                "/app.css": ("app.css", "text/css"),
            }[request.path]
            content = (STATIC / filename).read_text(encoding="utf8")
            # Yönetim ekranları ayrı dosyada durur. Vekil sunucu yalnızca bilinen yolları iletir.
            if filename in ("app.js", "app.css"):
                for part in (
                    "icons",
                    "manage",
                    "stats",
                    "home",
                    "live",
                    "look",
                    "design",
                    "staff",
                    "archive",
                    "work",
                    "forms",
                ):
                    extra = filename.replace("app", part)
                    content += "\n" + (STATIC / extra).read_text(encoding="utf8")
            if filename == "app.css":
                content += self.colors()
            if filename == "index.html":
                hint = (
                    "Süre dolduğunda Discord ile yeniden giriş yap."
                    if public
                    else "Sayfayı kapattığında /webpanel üzerinden yeni kod al."
                )
                content = content.replace("{{SESSION_HINT}}", hint)
            if public and filename == "index.html":
                content = content.replace('<section id="sign">', '<section id="sign" hidden>')
            return web.Response(text=content, content_type=mime)

        if public:
            app.router.add_get("/auth/login", self.begin_login, allow_head=False)
            app.router.add_get("/auth/callback", self.finish_login, allow_head=False)
            # Caddy yalnızca bilinen yolları iletir. /api kullanmak vekil ayarını değiştirmez.
            app.router.add_get("/api", self.download_backup, allow_head=False)
        for path in ("/panel" if public else "/", "/app.js", "/app.css"):
            app.router.add_get(path, page)

        # Site önizlemesine yalnızca bilinen dosyaları verir. İstenen ad listede aranır, dosya yolu
        # olarak kullanılmaz.
        # Çağıran: Dashboard.app.
        async def asset(request):
            """Site önizlemesinin görsel, yazı tipi ve oyun dosyaları.

            Dış adreste bu yolları Caddy yanıtlar.
            """
            names = {path.name: path for path in (site_look.SITE / "gallery").iterdir()}
            names["site.js"] = site_look.SITE / "site.js"
            name = request.match_info.get("name", "site.js")
            if name not in names:
                raise web.HTTPNotFound()
            return web.FileResponse(names[name])

        app.router.add_get("/site.js", asset)
        app.router.add_get("/gallery/{name}", asset)
        app.router.add_post("/api", self.api)
        return app

    # Seçilen site renklerini panel stil dosyasına ekler. Birden çok sunucuda ortak görünüm
    # belirsiz kalacağı için varsayılanı korur.
    # Çağıran: Dashboard.app.page.
    # Kullandığı: services.site_look.load, services.site_look.panel_css.
    def colors(self):
        """Panelin seçili renkleri. Birden çok sunucu varsa ortak dosya değişmez."""
        if len(self.bot.allowed) != 1:
            return ""
        look = site_look.load(self.bot.store, next(iter(self.bot.allowed)))
        return "\n" + site_look.panel_css(look)

    # Yerel panel dinleyicisini bir kez başlatır. Kilit, iki komutun aynı portu birlikte açmaya
    # çalışmasını önler.
    # Çağıran: Dashboard.open_panel.
    # Kullandığı: core.start_panel.GoalView.runner, Dashboard.app, database.store.Denied.
    async def start(self):
        """Yerel HTTP dinleyicisini başlat."""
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

    # Bekleyen istekleri sonlandırıp iki dinleyiciyi kapatır, bellekteki girişleri temizler.
    # Çağıran: modül kaldırılınca discord.py.
    # Kullandığı: core.start_panel.GoalView.runner.
    async def cog_unload(self):
        """Modül kaldırılırken arka plan işlerini sonlandır."""
        self.closing.set()
        if self.runner:
            await self.runner.cleanup()
            self.runner = None
        if self.public_runner:
            await self.public_runner.cleanup()
            self.public_runner = None
        self.logins.clear()
        self.sessions.clear()
        self.codes.clear()
        self.pending.clear()

    # Yetkiliye dış panel bağlantısını veya yerel giriş kodunu verir. Kod kişisel yanıtta kalır.
    # Çağıran: Discord'da /webpanel komutu.
    # Kullandığı: core.permissions.access, Dashboard.level, database.store.Denied, core.ui.reply,
    # Dashboard.start ve 1 yer daha.
    @ac.command(
        name="webpanel",
        description="Yönetim paneli bağlantısını veya yerel giriş kodunu gösterir.",
    )
    @ac.describe(yerel="SSH tüneli için yerel giriş kodu oluştur")
    async def open_panel(self, i, yerel: bool = False):
        """Yönetim paneli bağlantısını veya yerel giriş kodunu gösterir."""
        g, _, _ = access(i)
        level = self.level(g, i.user.id)
        if not level:
            raise Denied("Panel erişimin kapalı. Kurucu Panel erişimi sayfasından açabilir.")
        if not yerel and self.public_runner and len(self.bot.allowed) == 1 and level != "reader":
            return await reply(i, "Yönetim paneli", f"Discord ile giriş yap · <{PUBLIC}/panel>")
        await self.start()
        code = self.issue(g, i.user.id)
        await reply(
            i,
            "Yönetim paneli",
            f"VPS için önce SSH tünelini aç. Tarayıcıda <{ORIGIN}/> adresine git.\n\nTek kullanımlık kod • 2 dakika\n`{code}`\n\nKodu paylaşma. Yeni kod önceki oturumu kapatır.",
        )

    # Makine ekranını kimin görebileceğini belirler. Çok sunuculu kurulumda bütün kurucuların aynı
    # makineyi yönetmesini önler.
    # Çağıran: Dashboard.state, Dashboard.perform.
    def can_monitor(self, g):
        """Çok sunuculu kurulumda makine yöneticisi açıkça seçilmeli."""
        admin = os.getenv("HOST_ADMIN_ID", "").strip()
        return admin == str(g.owner_id) if admin else len(self.bot.allowed) == 1

    # Panel ana verisini oturuma göre hazırlar. Salt okunur kişiye yalnızca izinli alanları
    # gönderir.
    # Çağıran: Dashboard.api, Dashboard.perform.
    # Kullandığı: Dashboard.snapshot, Dashboard.can_monitor.
    def state(self, g, readonly):
        """Salt okunur oturum için panel verisini sınırla."""
        data = self.snapshot(g)
        if not readonly:
            data["canMonitor"] = self.can_monitor(g)
            data["canProfile"] = self.bot.allowed == {g.id}
            return data
        # Tarayıcıya gizli alanları hiç göndermeyiz.
        public = {
            key: data[key]
            for key in (
                "name",
                "version",
                "members",
                "pending",
                "tickets",
                "draws",
                "activity",
                "hourly",
            )
        }
        return {**public, "readonly": True}

    # Modüle bağlı ve gerçekten kayıtlı komutları açıklamalarıyla döndürür. Modül kartları
    # kaldırılmış komutu göstermez.
    # Çağıran: Dashboard.snapshot.
    # Kullandığı: core.help_panel.summary.
    def commands_of(self, key):
        """Modülün kayıtlı komutlarını açıklamalarıyla listele."""
        from core.help_panel import summary

        tree = getattr(self.bot, "tree", None)
        names = [t[1:] for t in MODULES[key][2].split() if t.startswith("/")]
        found = [tree.get_command(name) for name in names] if tree else []
        return [[c.name, summary(c)] for c in found if c]

    # Bot durumu sayfası için ekranları, açıklamayı ve avatarı toplar. Avatar adresi değişmedikçe
    # resmi yeniden indirmez.
    # Çağıran: Dashboard.perform.
    # Kullandığı: services.presence.panel.
    async def profile(self, g):
        """Bot durumu sayfasının verisini hazırla."""
        from services.presence import panel

        data = {**panel(self.bot, g), "bio": None, "avatar": None}
        try:
            data["bio"] = (await self.bot.application_info()).description or ""
        except (discord.HTTPException, OSError):
            pass
        # İçerik politikası dış görselleri engeller. Avatarı yanıtla birlikte gönder.
        if self.bot.user:
            photo = self.bot.user.display_avatar.replace(size=128, static_format="png")
            if self.avatar[0] != photo.url:
                try:
                    raw = await asyncio.wait_for(photo.read(), timeout=5)
                    self.avatar = (photo.url, base64.b64encode(raw).decode())
                except (discord.DiscordException, OSError, TimeoutError):
                    pass
            data["avatar"] = self.avatar[1]
        return data

    # Panelden yapılan değişikliği işlem geçmişine yazar. Kimin neyi değiştirdiği Geçmiş
    # sayfasından izlenir.
    # Çağıran: Dashboard.open_session, Dashboard.manage, Dashboard.staff, Dashboard.perform.
    # Kullandığı: services.panel_history.add.
    def remember(self, gid, actor, name, value):
        """Panel değişikliğini işlem geçmişine ekle."""
        panel_history.add(self.bot.store.db, gid, actor, name, value)

    # Yeni olay olana kadar isteği en çok yirmi beş saniye açık tutar. Panel sürekli sorgu
    # göndermeden canlı kalır.
    # Çağıran: Dashboard.manage.
    # Kullandığı: Dashboard.cleanup, services.live_panel.counts.
    async def wait(self, g, key, seen):
        """Yeni olay olunca veya süre dolunca canlı sayıları döndür.

        Oturumu uzatmaz. Oturum bu sırada kapanırsa sonuç gönderilmez.
        """
        from services import live_panel

        if self.waiters >= WAITERS:
            raise web.HTTPTooManyRequests()
        db, end, changes = self.bot.store.db, monotonic() + WAIT, None
        self.waiters += 1
        try:
            while True:
                self.cleanup()
                if key not in self.sessions or g.owner_id != self.sessions[key][2]:
                    raise web.HTTPUnauthorized()
                # Veritabanına yazılmadıysa sorguları yineleme.
                if changes != db.total_changes:
                    changes = db.total_changes
                    live = live_panel.counts(self.bot, g)
                    if live["mark"] != seen:
                        break
                if monotonic() >= end or self.closing.is_set():
                    live = live_panel.counts(self.bot, g)
                    break
                try:
                    await asyncio.wait_for(self.closing.wait(), 1)
                except TimeoutError:
                    pass
        finally:
            self.waiters -= 1
        return web.json_response({"live": live})

    # Ana sayfadaki sayıları, ayarları, grafikleri ve modülleri tek veride toplar. state bunu
    # yetkiye göre süzer.
    # Çağıran: Dashboard.state.
    # Kullandığı: services.ranking.today, services.insights.insights, services.publishing.drafts,
    # services.welcome_center.snapshot, services.panel_home.trends ve 3 yer daha.
    def snapshot(self, g):
        """Panelde gösterilecek verileri derle."""
        store = self.bot.store
        db = store.db

        # Verilen özet sorgusunu bu sunucu için çalıştırır ve tek sayı döndürür.
        # Çağıran: Dashboard.snapshot.
        def count(query):
            """Özet sorgusunun sayısal sonucunu al."""
            return db.execute(query, (g.id,)).fetchone()[0]

        days = [today() - timedelta(days=n) for n in reversed(range(7))]
        rows = dict(
            db.execute(
                "SELECT day,sum(messages) FROM rank_daily WHERE guild=? AND day BETWEEN ? AND ? GROUP BY day",
                (g.id, days[0].isoformat(), days[-1].isoformat()),
            )
        )
        period = [today() - timedelta(days=n) for n in reversed(range(30))]
        activity = {
            day: [messages, seconds // 60, active]
            for day, messages, seconds, active in db.execute(
                """SELECT day,sum(messages),sum(seconds),count(distinct CASE WHEN messages>0 OR seconds>0 THEN user END) FROM rank_daily
            WHERE guild=? AND day BETWEEN ? AND ? GROUP BY day""",
                (g.id, period[0].isoformat(), period[-1].isoformat()),
            )
        }
        return {
            **insights(self.bot, g),
            **drafts(store, g),
            "arrivals": wc.snapshot(store, g.id),
            "backgrounds": {k: store.get(g.id, "bg:" + k) for k in wc.LABELS},
            "activity": [
                [d.strftime("%d.%m"), *activity.get(d.isoformat(), [0, 0, 0])] for d in period
            ],
            "xp": int(store.get(g.id, "message_xp", 10)),
            "trends": panel_home.trends(db, g.id),
            "ui": panel_home.layout(store, g.id),
            "history": [
                [ts, str(actor), key, value]
                for ts, actor, key, value in db.execute(
                    "SELECT created,actor,setting,value FROM panel_history WHERE guild=? ORDER BY id DESC LIMIT 20",
                    (g.id,),
                )
            ],
            "name": g.name,
            "version": VERSION,
            "members": g.member_count,
            "tickets": count("SELECT count(*) FROM tickets WHERE guild=?"),
            "pending": count("SELECT count(*) FROM applications WHERE guild=? AND state='pending'"),
            "draws": count("SELECT count(*) FROM giveaways WHERE guild=? AND result IS NULL"),
            "chart": [[d.strftime("%d.%m"), rows.get(d.isoformat(), 0)] for d in days],
            "emergency": bool(store.get(g.id, "emergency")),
            "log_preview_nsfw": store.get(g.id, "log_preview_nsfw") == "1",
            "log_preview": store.get(g.id, "log_preview") == "1",
            "reader": store.get(g.id, "reader") == "1",
            "weekly_report": store.get(g.id, "weekly_report") == "1",
            "protect": store.get(g.id, "protect") == "1",
            "stats": store.get(g.id, "stats", "1") == "1",
            "modules": [
                {
                    "key": k,
                    "title": MODULES[k][1],
                    "on": enabled(store, g.id, k),
                    "commands": self.commands_of(k),
                }
                for k in MODULES
                if k in SWITCHES
            ],
        }

    # Yönetim sayfalarının isteklerini ilgili services modülüne iletir. Değiştiren işlemlerde
    # kurucuyu kilit içinde yeniden doğrular ve sonucu geçmişe yazar.
    # Çağıran: Dashboard.perform.
    # Kullandığı: services.live_panel.counts, Dashboard.wait, services.panel_history.overview,
    # services.panel_home.save, services.designer.overview ve 21 yer daha.
    async def manage(self, g, actor, action, data, key=""):
        """Üye, kurulum ve canlı yönetim sayfalarının isteklerini ilgili modüle ilet."""
        from services import (
            calendar_panel,
            case_panel,
            designer,
            live_panel,
            live_status,
            log_search,
            previews,
            setup_panel,
            staff_team,
            stats_report,
            workload,
        )

        bot = self.bot
        try:
            if action == "live":
                return web.json_response({"live": live_panel.counts(bot, g)})
            if action == "wait":
                return await self.wait(g, key, data.get("mark"))
            if action == "history":
                return web.json_response({"history": panel_history.overview(bot, g)})
            if action == "cases":
                can = ("revoke", "review")
                return web.json_response({"cases": case_panel.listing(bot, g, actor, data, can)})
            if action == "work":
                return web.json_response({"work": workload.listing(bot, g, actor, "owner")})
            if action == "team":
                return web.json_response({"team": staff_team.overview(bot, g, actor, "owner")})
            if action in ("workAct", "teamAct"):
                async with self.lock:
                    if g.owner_id != actor or g.id not in bot.allowed:
                        raise web.HTTPForbidden()
                    module = workload if action == "workAct" else staff_team
                    note = await module.act(bot, g, actor, "owner", data)
                self.remember(g.id, actor, "Ekip", note[:200])
                return web.json_response({"note": note, "live": live_panel.counts(bot, g)})
            if action == "logs":
                return web.json_response({"logs": log_search.listing(bot, g, data)})
            if action == "calendar":
                return web.json_response({"calendar": calendar_panel.overview(bot, g)})
            if action == "uiSave":
                return web.json_response({"ui": panel_home.save(bot.store, g.id, data)})
            if action == "designs":
                return web.json_response({"designs": designer.overview(bot, g)})
            if action == "design":
                image = designer.template(bot.store.db, g.id, data.get("id"))[1]
                return web.json_response({"image": image})
            if action == "designAct":
                async with self.lock:
                    if g.owner_id != actor or g.id not in bot.allowed:
                        raise web.HTTPForbidden()
                    note, ident = await designer.act(bot, g, actor, data)
                self.remember(g.id, actor, "designs", note)
                return web.json_response(
                    {"note": note + ".", "id": ident, "designs": designer.overview(bot, g)}
                )
            if action == "access":
                return web.json_response({"access": self.access_view(g)})
            if action in ("accessSave", "accessClose"):
                async with self.lock:
                    if g.owner_id != actor or g.id not in bot.allowed:
                        raise web.HTTPForbidden()
                    if action == "accessSave":
                        note = await staff_panel.access_save(bot, g, actor, data)
                        self.close_sessions(g)
                    else:
                        uid = snowflake(data.get("user"))
                        self.close_sessions(g, uid)
                        note = f"{member_panel.name_of(g, uid)} · Oturumu kapatıldı"
                self.remember(g.id, actor, "Panel erişimi", note[:200])
                return web.json_response({"note": note + ".", "access": self.access_view(g)})
            if action == "watch":
                return web.json_response({"watch": live_status.overview(bot, g)})
            if action == "site":
                return web.json_response({"site": site_look.overview(bot, g)})
            if action == "siteMock":
                return web.json_response({"mock": site_look.mock(data)})
            if action == "mock":
                if data.get("kind") == "list":
                    return web.json_response({"gallery": previews.gallery()})
                return web.json_response({"mock": await previews.show(bot, g, actor, data)})
            if action == "members":
                return web.json_response({"members": await member_panel.search(bot, g, data)})
            if action == "member":
                uid = snowflake(data.get("id"))
                return web.json_response({"member": await member_panel.card(bot, g, uid)})
            if action == "stats":
                return web.json_response({"stats": await stats_report.panel(bot, g, data)})
            if action == "setup":
                return web.json_response({"setup": setup_panel.overview(bot, g)})
            if action == "desk":
                return web.json_response({"desk": live_panel.desk(bot, g, data.get("view"))})
            if action == "conversation":
                talk = await live_panel.conversation(bot, g, data)
                return web.json_response({"conversation": talk})
            if action == "entrants":
                return web.json_response({"entrants": live_panel.entrants(bot, g, data)})
            module = {
                "memberAct": member_panel,
                "setupSave": setup_panel,
                "deskAct": live_panel,
                "siteSave": site_look,
                "calendarAct": calendar_panel,
            }[action]
            async with self.lock:
                # Kilit beklenirken sunucu sahibi değişmiş olabilir.
                if g.owner_id != actor or g.id not in bot.allowed:
                    raise web.HTTPForbidden()
                run = module.update if action == "setupSave" else module.act
                note = await run(bot, g, actor, data)
            if action == "memberAct":
                scope, subject = "Üye", str(data.get("member") or "")
                member = g.get_member(int(subject)) if subject.isdecimal() else None
                subject = member.display_name if member else subject
            elif action == "setupSave":
                scope, subject = "Kurulum", setup_panel.GROUPS[data["group"]].title
            elif action == "siteSave":
                scope, subject = "Site", ""
            elif action == "calendarAct":
                scope, subject = "Takvim", ""
            else:
                scope, subject = "Yönetim", ""
            self.remember(g.id, actor, scope, f"{subject} · {note}".strip(" ·")[:200])
            return web.json_response({"note": note, "live": live_panel.counts(bot, g)})
        except Denied as exc:
            return web.json_response({"problem": str(exc)}, status=400)
        except (discord.HTTPException, OSError) as exc:
            log.warning("Panel işlemi tamamlanamadı • %s • %s", action, type(exc).__name__)
            return web.json_response(
                {
                    "problem": "Discord işlemi doğrulamadı. Botun izinlerini ve rol sırasını kontrol et."
                },
                status=400,
            )

    # Yönetici ve moderatör isteklerini staff_panel içinde tutar. Kurucu işlemlerine giden kod yolu
    # ayrı olduğu için yetki karışmaz.
    # Çağıran: Dashboard.api.
    # Kullandığı: services.staff_panel.state, services.staff_panel.read, Dashboard.level,
    # services.staff_panel.act, services.member_panel.name_of ve 3 yer daha.
    async def staff(self, g, actor, level, data):
        """Yönetici ve moderatör istekleri. Kurucunun işlemlerine giden yol buradan geçmez."""
        bot, action = self.bot, data["action"]
        try:
            if action == "status":
                return web.json_response({"state": staff_panel.state(bot, g, actor, level)})
            if action not in staff_panel.WRITES:
                return web.json_response(await staff_panel.read(bot, g, actor, level, data))
            async with self.lock:
                # Kilit beklenirken rol alınmış veya giriş kapatılmış olabilir.
                if self.level(g, actor) != level or g.id not in bot.allowed:
                    raise web.HTTPForbidden()
                note = await staff_panel.act(bot, g, actor, level, data)
            subject = str(data.get("member") or "") if action == "memberAct" else ""
            if subject.isdecimal():
                subject = member_panel.name_of(g, int(subject))
            self.remember(
                g.id, actor, staff_panel.LEVELS[level], f"{subject} · {note}".strip(" ·")[:200]
            )
            live = staff_panel.live(bot, g, actor, level)
            return web.json_response({"note": note, "live": live})
        except Denied as exc:
            return web.json_response({"problem": str(exc)}, status=400)
        except (discord.HTTPException, OSError) as exc:
            log.warning("Yetkili işlemi tamamlanamadı • %s • %s", action, type(exc).__name__)
            return web.json_response(
                {"problem": "Discord işlemi doğrulamadı. Kurucuya haber ver."}, status=400
            )

    # Bütün panel isteklerinin giriş kapısıdır. Gövdeyi, oturumu ve yetkiyi doğrular, ardından
    # isteği staff, tracked veya perform yoluna gönderir.
    # Çağıran: Dashboard.app.
    # Kullandığı: Dashboard.cleanup, Dashboard.level, Dashboard.renew, services.oauth.authorize,
    # services.oauth.identity ve 6 yer daha.
    async def api(self, request):
        """Oturum ve yetkiye göre API isteğini işle."""
        self.cleanup()
        try:
            data = await request.json()
        except (ValueError, UnicodeError):
            raise web.HTTPBadRequest() from None
        if not isinstance(data, dict):
            raise web.HTTPBadRequest()
        action = data.get("action")
        if not isinstance(action, str):
            raise web.HTTPBadRequest()
        if len(await request.read()) > BODY_LIMITS.get(action, 8192):
            return web.json_response(
                {"problem": "Gönderdiğin içerik çok uzun. Metinleri kısaltıp yeniden dene."},
                status=400,
            )
        public = request.get(PUBLIC_REQUEST, False)
        if public:
            if action in ("login", "oauth"):
                raise web.HTTPForbidden()
            key = "public:" + request.cookies.get(COOKIE, "")
        else:
            auth = request.headers.get("Authorization", "")
            if not auth.startswith("Bearer ") or ":" in auth:
                raise web.HTTPUnauthorized()
            key = auth[7:]
        if action == "login":
            entry = self.codes.pop(key, None)
        elif action == "oauth":
            # Tarayıcı bağı ve OAuth state birlikte doğrulanır, tekrar kullanılamaz.
            if not self.secret or not request.cookies.get("hb_bind"):
                raise web.HTTPUnauthorized()
            key = key + "." + request.cookies["hb_bind"]
            entry = self.pending.get(key)
        else:
            entry = self.sessions.get(key)
        if not entry:
            raise web.HTTPUnauthorized()
        gid, owner, actor, _ = entry
        readonly = owner != actor
        g = self.bot.get_guild(gid)
        level = self.level(g, actor) if g else None
        if (
            not self.bot.is_ready()
            or not g
            or g.unavailable
            or gid not in self.bot.allowed
            or g.owner_id != owner
            or not level
            or self.levels.get(key, level) != level
        ):
            self.sessions.pop(key, None)
            raise web.HTTPForbidden()
        if action == "logout":
            self.sessions.pop(key, None)
            response = web.json_response({})
            if public:
                response.del_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="Lax")
            return response
        if key in self.sessions:
            request[SESSION_KEY] = key
        staff = level in staff_panel.LEVELS
        # İzin listesinde olmayan her istek reddedilir.
        if (
            readonly
            and action not in ("login", "oauth", "status", "renew")
            and not (staff and action in staff_panel.ACTIONS)
        ):
            raise web.HTTPForbidden()
        # Arka planda yenilenen istekler oturumu uzatmaz. Açık unutulan sekme yine kapanır.
        if (
            key in self.sessions
            and action not in ("live", "wait")
            and data.get("quiet") is not True
        ):
            self.renew(key)
            if public:
                request[RENEWED] = key.removeprefix("public:")
        if action == "renew":
            return web.json_response({})
        redirect = ORIGIN + "/"
        if action == "login" and self.secret:
            state = secrets.token_urlsafe(32)
            bind = secrets.token_urlsafe(32)
            self.pending[state + "." + bind] = (gid, owner, actor, monotonic() + 180)
            response = web.json_response(
                {"authorize": authorize(self.bot.application_id, redirect, state)}
            )
            response.set_cookie(
                "hb_bind", bind, httponly=True, samesite="Strict", max_age=180, path="/api"
            )
            return response
        if action == "oauth":
            code = data.get("code")
            if not isinstance(code, str) or not code:
                raise web.HTTPBadRequest()
            try:
                uid = await identity(self.bot.application_id, self.secret, redirect, code)
            except (ClientError, TimeoutError, ValueError, KeyError, TypeError):
                self.pending.pop(key, None)
                raise web.HTTPUnauthorized() from None
            self.cleanup()
            if (
                self.pending.pop(key, None) != entry
                or uid != actor
                or not self.bot.is_ready()
                or self.bot.get_guild(gid) != g
                or g.unavailable
                or g.owner_id != owner
                or self.level(g, actor) != level
                or gid not in self.bot.allowed
            ):
                raise web.HTTPForbidden()
        if action in ("login", "oauth"):
            token = secrets.token_urlsafe(32)
            self.open_session(token, g, actor)
            request[SESSION_KEY] = token
            state = (
                staff_panel.state(self.bot, g, actor, level) if staff else self.state(g, readonly)
            )
            return web.json_response({"session": token, "state": state})
        if staff:
            return await self.staff(g, actor, level, data)
        if action != "undo" and action not in panel_history.AREAS:
            return await self.perform(request, g, actor, readonly, key, data)
        async with self.saving:
            # Sıra beklenirken sunucu sahibi değişmiş olabilir.
            if g.owner_id != actor or gid not in self.bot.allowed:
                raise web.HTTPForbidden()
            return await self.tracked(request, g, actor, readonly, key, data)

    # Ayarın eski değerini okuyup kaydı yapar ve ikisini geçmişe bağlar. Geri alma isteği de aynı
    # denetimlerden geçer.
    # Çağıran: Dashboard.api.
    # Kullandığı: services.panel_history.prepare, services.panel_history.read,
    # services.panel_history.last, Dashboard.perform, database.store.Denied ve 2 yer daha.
    async def tracked(self, request, g, actor, readonly, key, data):
        """Ayarı kaydet ve önceki değeri geçmişe bağla. undo eski değeri aynı yoldan kaydeder."""
        origin = data.get("id") if data.get("action") == "undo" else None
        undoing = data.get("action") == "undo"
        db = self.bot.store.db
        try:
            if undoing:
                data = panel_history.prepare(self.bot, g, origin)
            before = panel_history.read(self.bot, g, data)
            since = panel_history.last(db, g.id)
            response = await self.perform(request, g, actor, readonly, key, data)
        except Denied as exc:
            return web.json_response({"problem": str(exc)}, status=400)
        except (web.HTTPBadRequest, web.HTTPConflict):
            if not undoing:
                raise
            return web.json_response(
                {"problem": "Eski değer artık uygulanamıyor. Ayarı kendi sayfasından değiştir."},
                status=400,
            )
        if response.status == 200:
            panel_history.track(self.bot, g, actor, data, before, since, origin)
            if undoing:
                return web.json_response(
                    {
                        "note": "Önceki değer geri geldi.",
                        "history": panel_history.overview(self.bot, g),
                    }
                )
        return response

    # Doğrulanmış kurucu isteğini adına göre ayar, içerik, sistem veya duyuru işlemine çevirir.
    # Tanımadığı isteği reddeder.
    # Çağıran: Dashboard.api, Dashboard.tracked.
    # Kullandığı: database.store.Denied, services.presence.update, services.presence.summary,
    # Dashboard.remember, core.audit.audit_event ve 42 yer daha.
    async def perform(self, request, g, actor, readonly, key, data):
        """Doğrulanmış isteği ilgili bölüme uygulat."""
        action, gid, owner = data.get("action"), g.id, g.owner_id
        if action in ("presence", "presenceSave", "bioSave"):
            from services import presence

            try:
                if self.bot.allowed != {gid}:
                    raise Denied("Bot durumu yalnızca tek sunuculu kurulumda değiştirilebilir.")
                if action == "presenceSave":
                    show = await presence.update(self.bot, g, actor, lambda _: data.get("config"))
                    note = presence.summary(show)
                    self.remember(gid, actor, "presence", note)
                    await audit_event(
                        self.bot,
                        g,
                        "Web paneli • Bot durumu • " + discord.utils.escape_markdown(note),
                        "bot",
                        actor_id=owner,
                    )
                elif action == "bioSave":
                    bio = data.get("bio")
                    if not isinstance(bio, str) or len(bio.strip()) > 400:
                        raise Denied("Profil açıklaması en fazla 400 karakter olabilir.")
                    async with self.bot.profile_lock:
                        app = await self.bot.application_info()
                        if g.owner_id != actor or self.bot.allowed != {gid}:
                            raise web.HTTPForbidden()
                        await app.edit(description=bio.strip())
                    self.remember(gid, actor, "bio", "Güncellendi")
                    await audit_event(
                        self.bot, g, "Web paneli • Profil açıklaması", "bot", actor_id=owner
                    )
                return web.json_response({"presence": await self.profile(g)})
            except Denied as exc:
                return web.json_response({"problem": str(exc)}, status=400)
            except (discord.HTTPException, OSError):
                return web.json_response(
                    {"problem": "Discord değişikliği doğrulamadı. Biraz sonra yeniden dene."},
                    status=400,
                )
        if action in ("shortcuts", "shortcutsSave"):
            from core.shortcuts import panel as shortcut_panel

            try:
                return web.json_response({"shortcuts": shortcut_panel(self.bot, g, data)})
            except Denied as exc:
                return web.json_response({"problem": str(exc)}, status=400)
        if action in ("flows", "flowTest", "flowSave"):
            from services import workflows

            try:
                result = workflows.update(self.bot, g, data) if action != "flows" else ""
                return web.json_response(
                    {"flows": workflows.overview(self.bot, g), "trial": result}
                )
            except Denied as exc:
                return web.json_response({"problem": str(exc)}, status=400)
        if action in ("systems", "systemsSave"):
            from services import systems_panel

            try:
                note = ""
                if action == "systemsSave":
                    async with self.lock:
                        # Kilit beklenirken sunucu sahibi değişmiş olabilir.
                        if g.owner_id != actor or gid not in self.bot.allowed:
                            raise web.HTTPForbidden()
                        note = await systems_panel.update(self.bot, g, data)
                    self.remember(gid, actor, "systems", note)
                    await audit_event(
                        self.bot,
                        g,
                        "Web paneli • " + discord.utils.escape_markdown(note),
                        "bot",
                        actor_id=actor,
                    )
                result = systems_panel.overview(self.bot, g)
                if g.owner_id == actor:
                    from services.publishers import entries

                    result["applications"] = [
                        p for p in entries(self.bot.store, gid) if p["status"] == "Bekliyor"
                    ]
                return web.json_response({"systems": result})
            except Denied as exc:
                return web.json_response({"problem": str(exc)}, status=400)
            except discord.HTTPException as exc:
                log.warning(
                    "Sistem ayarı tamamlanamadı • %s • %s • %s",
                    data.get("op"),
                    exc.status,
                    exc.code,
                )
                return web.json_response(
                    {
                        "problem": "Discord işlemi doğrulamadı. İzinleri ve rol sırasını kontrol et. "
                        f"Hata kodu {exc.code or exc.status}."
                    },
                    status=400,
                )
        if action in MANAGE:
            return await self.manage(g, actor, action, data, key)
        if action == "reviewLog":
            mid, note = data.get("message"), data.get("note")
            if (
                not isinstance(mid, str)
                or not mid.isascii()
                or not mid.isdecimal()
                or not 1 <= len(mid) <= 19
                or int(mid) >= 2**63
                or not isinstance(note, str)
                or len(note) > 200
            ):
                raise web.HTTPBadRequest()
            db = self.bot.store.db
            with db:
                if not db.execute(
                    "SELECT 1 FROM audit_index WHERE guild=? AND message=? AND created>=unixepoch()-604800",
                    (gid, int(mid)),
                ).fetchone():
                    raise web.HTTPBadRequest()
                if note.strip():
                    db.execute(
                        "INSERT OR REPLACE INTO hb_reviews VALUES(?,?,?,?)",
                        (gid, int(mid), actor, note.strip()),
                    )
                else:
                    db.execute(
                        "DELETE FROM hb_reviews WHERE guild=? AND message=?", (gid, int(mid))
                    )
            return web.json_response({"reviewed": [mid, note.strip() or None]})
        if action in ("notes", "noteSave", "noteDone", "noteHistory"):
            from services.notebook import history as note_history
            from services.notebook import notes

            if (action in ("noteDone", "noteHistory") or "id" in data) and any(
                type(data.get(k)) is not int or not 0 < data[k] < 2**53 for k in ("id", "revision")
            ):
                raise web.HTTPBadRequest()
            try:
                if action == "noteHistory":
                    return web.json_response(
                        {
                            "noteHistory": note_history(self.bot.store.db, gid, actor, data["id"]),
                            "noteId": data["id"],
                        }
                    )
                return web.json_response({"notes": notes(self.bot.store.db, gid, actor, data)})
            except Denied as exc:
                return web.json_response({"problem": str(exc)}, status=400)
        if action in ("autoRules", "autoSave", "autoPolicy"):
            from services import automod

            try:
                async with self.bot.automod_lock:
                    cards = await automod.panel(g, data, actor)
                    if g.owner_id != actor:
                        raise web.HTTPForbidden()
                    if action == "autoPolicy":
                        minutes = data.get("minutes")
                        if type(minutes) is not int or minutes not in (0, 1, 5, 10, 30, 60):
                            raise Denied("Geçersiz süre.")
                        self.bot.store.put(gid, "automod:minutes", str(minutes))
                    if action == "autoSave" and data.get("key") == "invite":
                        cog = self.bot.get_cog("AutoModerator")
                        if cog:
                            cog.dirty.add(gid)
                return web.json_response(
                    {"autoRules": cards, "autoInfo": automod.summary(self.bot, g)}
                )
            except Denied as exc:
                return web.json_response({"problem": str(exc)}, status=400)
            except (discord.HTTPException, TimeoutError):
                return web.json_response(
                    {
                        "problem": "Discord işlemi doğrulamadı. İzinleri ve kural kotasını kontrol edip yenile."
                    },
                    status=400,
                )
        if action in (
            "routeLog",
            "guestAuto",
            "ticketReply",
            "ops",
            "opsSave",
            "structure",
            "snapshot",
            "restoreName",
            "restoreRole",
        ):
            from services import operations

            if action in ("routeLog", "guestAuto", "ticketReply"):
                # İstekteki kanal, rol veya üye kimliğinin geçerli bir Discord kimliği olduğunu
                # doğrulayıp sayıya çevirir.
                # Çağıran: Dashboard.perform.
                def snow(key):
                    value = data.get(key)
                    if (
                        not isinstance(value, str)
                        or not value.isascii()
                        or not value.isdecimal()
                        or len(value) > 19
                        or not 0 < int(value) < 2**63
                    ):
                        raise web.HTTPBadRequest()
                    return int(value)

                db = self.bot.store.db
                async with self.lock:
                    if g.owner_id != actor or gid not in self.bot.allowed:
                        raise web.HTTPForbidden()
                    try:
                        if action in ("routeLog", "guestAuto"):
                            if action == "routeLog":
                                from core.audit import ROUTES, usable

                                route = data.get("route")
                                cid = snow("channel")
                                if (
                                    not isinstance(route, str)
                                    or route not in ROUTES
                                    or not usable(g.get_channel(cid), g, self.bot.store)
                                ):
                                    raise web.HTTPBadRequest()
                                key = "log:" + route
                                value = str(cid)
                            else:
                                from cogs.registration_setup import check_guest
                                from services.registration import config, registration_roles

                                key = "registration_guest"
                                if type(data.get("active")) is not bool:
                                    raise web.HTTPBadRequest()
                                value = "0"
                                if data["active"]:
                                    cfg = config(self.bot, g)
                                    _, guest, _ = registration_roles(self.bot, g)
                                    check_guest(g, guest, {cfg.public, cfg.rules})
                                    value = str(guest.id)
                            with db:
                                db.execute(
                                    "INSERT OR REPLACE INTO preferences VALUES(?,?,?)",
                                    (gid, key, value),
                                )
                                db.execute(
                                    "INSERT INTO panel_history(guild,actor,setting,value) VALUES(?,?,?,?)",
                                    (gid, actor, key, value),
                                )
                            notice = f"Panel · {key} → {value}"
                        else:
                            cid = snow("channel")
                            channel = g.get_channel(cid)
                            body = data.get("body")
                            row = db.execute(
                                "SELECT user FROM tickets WHERE guild=? AND channel=?", (gid, cid)
                            ).fetchone()
                            if (
                                not row
                                or not isinstance(channel, discord.TextChannel)
                                or not isinstance(body, str)
                                or not 1 <= len(body.strip()) <= 1500
                                or channel.permissions_for(g.default_role).view_channel
                            ):
                                raise web.HTTPBadRequest()
                            await channel.send(
                                owner_reply(actor, body),
                                allowed_mentions=discord.AllowedMentions.none(),
                                suppress_embeds=True,
                            )
                            with db:
                                db.execute(
                                    "UPDATE hb_support SET first_reply=unixepoch() WHERE guild=? AND channel=? AND first_reply IS NULL",
                                    (gid, cid),
                                )
                            notice = f"Destek talebine panelden yanıt verildi · <#{cid}>"
                    except (Denied, discord.HTTPException) as exc:
                        raise web.HTTPBadRequest() from exc
                    await audit_event(self.bot, g, notice, "bot", actor_id=actor)
            if action == "structure":
                return web.json_response({"structure": operations.structure(g)})
            if action == "snapshot":
                import json as codec

                self.bot.store.put(gid, "ops_roles", codec.dumps(operations.role_snapshot(g)))
                self.bot.store.put(
                    gid, "ops_channels", codec.dumps({str(c.id): c.name for c in g.channels})
                )
                await audit_event(
                    self.bot,
                    g,
                    "Kanal ve rol adları ile mevcut rol izinleri için geri dönüş noktası oluşturuldu.",
                    "bot",
                    actor_id=actor,
                )
            if action == "restoreRole":
                change = data.get("change")
                async with self.lock:
                    if (
                        g.owner_id != actor
                        or not isinstance(change, list)
                        or change not in operations.role_changes(self.bot.store, g)
                    ):
                        raise web.HTTPBadRequest()
                    key, kind, current, old = change
                    role = g.get_role(int(key.split("/")[-1]))
                    reason = f"Panel · {actor} · kayıtlı ayara dönüş"
                    try:
                        if kind == "roles":
                            await role.edit(name=old, reason=reason)
                        else:
                            channel = g.get_channel(int(key.split("/")[0]))
                            override = discord.PermissionOverwrite.from_pair(
                                *(discord.Permissions(int(v)) for v in old)
                            )
                            await channel.set_permissions(role, overwrite=override, reason=reason)
                    except discord.HTTPException as exc:
                        raise web.HTTPBadRequest() from exc
                    await audit_event(
                        self.bot,
                        g,
                        f"Panel · {key} · {operations.permission_diff(change)}",
                        "server",
                        actor_id=actor,
                    )
            if action == "restoreName":
                change = data.get("change")
                if not isinstance(change, list) or change not in operations.differences(
                    self.bot.store, g
                ):
                    raise web.HTTPBadRequest()
                cid, current, name = change
                channel = g.get_channel(int(cid))
                if not channel or channel.name != current:
                    raise web.HTTPBadRequest()
                try:
                    await channel.edit(name=name, reason=f"Panel • {actor} • kayıtlı ada dönüş")
                except discord.HTTPException as exc:
                    raise web.HTTPBadRequest() from exc
                await audit_event(
                    self.bot, g, f"<#{cid}> kayıtlı adına döndürüldü.", "server", actor_id=actor
                )
            if action == "opsSave":
                try:
                    operations.update(self.bot.store, gid, actor, data.get("options"))
                except Denied as exc:
                    raise web.HTTPBadRequest() from exc
                await audit_event(
                    self.bot,
                    g,
                    "Kurucu bahis, önbellek, bildirim veya konuşma tercihlerini güncelledi.",
                    "bot",
                    actor_id=actor,
                    title="Panel tercihleri",
                )
            return web.json_response({"ops": operations.summary(self.bot.store, g)})
        if action in ("inspect", "palette"):
            from services.inspection import inspect_guild
            from services.member_colors import PALETTE, custom_colors, manage_color

            if action == "palette":
                try:
                    await manage_color(self.bot, g, actor, data)
                except Denied as exc:
                    return web.json_response({"problem": str(exc)}, status=400)
                except discord.HTTPException:
                    return web.json_response(
                        {"problem": "Rol sırasını ve Rolleri Yönet iznini kontrol et."}, status=400
                    )
                await audit_event(
                    self.bot,
                    g,
                    "",
                    "color",
                    title={
                        "add": "Palete renk eklendi",
                        "edit": "Renk düzenlendi",
                        "delete": "Renk kaldırıldı",
                        "clean": "Renk rolü temizlendi",
                    }[data["operation"]],
                    fields=(("Renk", data["name"]), ("Kaynak", "Web paneli"))
                    + ((("HEX", data["code"]),) if data["operation"] in ("add", "edit") else ()),
                    actor_id=owner,
                )
            return web.json_response(
                {
                    "inspection": inspect_guild(self.bot, g),
                    "palette": custom_colors(self.bot.store, g.id) | PALETTE,
                    "fixed": list(PALETTE),
                }
            )
        if action in ("system", "preview", "clean"):
            if readonly or not self.can_monitor(g):
                raise web.HTTPForbidden()
            if action == "system":
                folder = getattr(self.bot, "stop_file", Path(".stop")).parent
                report = await asyncio.to_thread(
                    sample,
                    folder,
                    getattr(self.bot, "latency", float("nan")),
                    list(getattr(self.bot, "timings", ())),
                )
                from statistics import median

                from cogs.integrations import control

                samples = {}
                for name, elapsed in getattr(self.bot, "command_stats", ()):
                    samples.setdefault(name, []).append(elapsed)
                report["slow"] = sorted(
                    [[name, len(v), round(median(v))] for name, v in samples.items()],
                    key=lambda x: -x[2],
                )[:5]
                try:
                    async with asyncio.timeout(2):
                        overview = await control(action="status")
                    report["trends"] = {
                        k: overview.get(k)
                        for k in (
                            "history",
                            "forecast",
                            "sampled",
                            "timeline",
                            "service",
                            "backup",
                            "success",
                            "network",
                            "failed",
                            "reboot",
                        )
                    }
                except (OSError, TimeoutError, ValueError):
                    report["trends"] = None
                return web.json_response({"system": report})
            code = "preview"
            if action == "clean":
                nonce, code, expires = self.plans.pop(key, ("", None, 0))
                if not code or nonce != data.get("nonce") or expires <= monotonic():
                    raise web.HTTPConflict()
            try:
                result = await maintenance(code)
            except (OSError, ValueError, NotImplementedError, AttributeError):
                raise web.HTTPServiceUnavailable() from None
            if action == "preview":
                nonce = secrets.token_urlsafe(24)
                self.plans[key] = (nonce, result.pop("digest"), monotonic() + 60)
                return web.json_response({"plan": result, "nonce": nonce})
            await audit_event(
                self.bot,
                g,
                f"Web paneli • {result['count']} eski yayın paketi temizlendi",
                "bot",
                actor_id=owner,
            )
            return web.json_response({"cleaned": result["count"]})
        if action == "set":
            name = data.get("key")
            value = data.get("value")
            if name == "message_xp":
                if type(value) is not int or not 1 <= value <= 100:
                    raise web.HTTPBadRequest()
            elif (
                not isinstance(name, str)
                or type(value) is not bool
                or name
                not in SWITCHES
                | {
                    "emergency",
                    "protect",
                    "weekly_report",
                    "reader",
                    "log_preview",
                    "log_preview_nsfw",
                    "stats",
                }
            ):
                raise web.HTTPBadRequest()
            if (
                value
                and name in ("protect", "log_preview", "log_preview_nsfw")
                and not self.bot.intents.message_content
            ):
                raise web.HTTPConflict()
            db = self.bot.store.db
            setting = "module:" + name if name in SWITCHES else name
            with db:
                if not value and name in ("protect", "emergency"):
                    db.execute("DELETE FROM preferences WHERE guild=? AND key=?", (gid, setting))
                else:
                    db.execute(
                        "INSERT OR REPLACE INTO preferences VALUES(?,?,?)",
                        (gid, setting, str(int(value))),
                    )
            self.remember(gid, owner, name, int(value))
            await audit_event(
                self.bot, g, f"Web paneli • {name} • {int(value)}", "bot", actor_id=owner
            )
        elif action in (
            "arrivalSave",
            "arrivalTest",
            "introPublish",
            "introCreate",
            "counterInstall",
            "arrivalAccess",
        ):
            try:
                if action == "introCreate":
                    await wc.intro_channel(self.bot, g)
                elif action == "introPublish":
                    await wc.publish(self.bot, g)
                elif action == "counterInstall":
                    await wc.install_counters(self.bot, g)
                elif action == "arrivalAccess":
                    await wc.set_visibility(self.bot, g)
                else:
                    kind = data.get("kind")
                    if not isinstance(kind, str) or kind not in wc.LABELS:
                        raise Denied("Mesaj türünü seç.")
                    if action == "arrivalTest":
                        user = g.get_member(owner)
                        if not user:
                            raise Denied("Kurucu bulunamadı.")
                        await user.send(
                            **await wc.payload(
                                self.bot.store,
                                g,
                                user,
                                kind,
                                wc.settings(self.bot.store, gid, kind),
                            )
                        )
                    else:
                        bg = data.get("background")
                        if bg:
                            if not isinstance(bg, str):
                                raise Denied("Geçersiz görsel.")
                            bg = await asyncio.to_thread(
                                wc.normalize, base64.b64decode(bg, validate=True)
                            )
                        wc.save(self.bot.store, g, kind, data.get("item"))
                        if bg is not None:
                            self.bot.store.put(gid, "bg:" + kind, bg or None)
            except (Denied, ValueError, discord.HTTPException) as exc:
                return web.json_response(
                    {
                        "problem": str(exc)
                        if isinstance(exc, Denied)
                        else "İzinleri, DM ayarını veya görseli kontrol et."
                    },
                    status=400,
                )
            await audit_event(self.bot, g, "Karşılama merkezi • " + action, "bot", actor_id=owner)
        elif action in ("schedule", "cancel", "welcome"):
            schedule(self.bot.store, g, action, data)
            label = {
                "schedule": "Duyuru planlandı",
                "cancel": "Duyuru iptal edildi",
                "welcome": "Karşılama değiştirildi",
            }[action]
            await audit_event(self.bot, g, label, "bot", actor_id=owner)
        elif action != "status":
            raise web.HTTPBadRequest()
        return web.json_response({"state": self.state(g, readonly)})
