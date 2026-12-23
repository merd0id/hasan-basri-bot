"""Yönetici ve moderatörün web paneli: giriş, ekran ayrımı ve yetki sınırları."""

import asyncio
import re
import time
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit

import discord
import pytest
from aiohttp.test_utils import TestClient, TestServer

from cogs.dashboard import BIND, COOKIE, DOMAIN, IDLE, MANAGE, ORIGIN, PUBLIC, Dashboard
from core.bot import create_bot
from core.permissions import access, admin_role, staff_level
from database.store import Denied, Store
from services import staff_panel
from tests.test_manage import GUEST, MEMBER, OWNER, STAFF, Role, person, server

ADMIN = 12


# Kurucu, yönetici, moderatör ve üye bulunan sahte sunucuyu hazırlar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: tests.test_manage.server, tests.test_manage.Role, tests.test_manage.person.
@pytest.fixture
def g():
    guild = server()
    boss = Role(10, "Yönetici", 12)
    guild.roles.append(boss)
    guild.get_role(99).managed = True
    admin = person(ADMIN, "Ece", [guild.default_role, guild.get_role(4), boss], boss)
    admin.guild = guild
    boss.members = [admin]
    guild.members.append(admin)
    # Yetkililer talep kanalını Discord'da da görür.
    for channel in guild.text_channels:
        channel.permissions_for = lambda who: (
            discord.Permissions.none()
            if who.id in (1, MEMBER, GUEST)
            else discord.Permissions.all()
        )
    return guild


# Yetkili paneli açık, bekleyen işleri olan test botunu kurar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, core.bot.create_bot, core.bot.Bot.load_modules.
@pytest.fixture
def bot(g):
    store = Store(":memory:")
    store.setup(1, 9, 4)
    store.put(1, "admin_role", "10")
    store.put(1, "panel_admin", "1")
    store.put(1, "panel_mod", "1")
    bot = create_bot(store, {1})
    asyncio.run(bot.load_modules())
    bot.get_guild = lambda _: g
    bot.is_ready = lambda: True
    now = int(time.time())
    with store.db as db:
        db.execute("INSERT INTO tickets VALUES(1,14,50,'Genel destek',NULL,?,0)", (now + 9000,))
        db.execute("INSERT INTO hb_support(guild,channel,opened) VALUES(1,14,?)", (now - 90000,))
        db.execute(
            """INSERT INTO reports(guild,channel,message,author,reporter,reason)
            VALUES(1,12,900,50,51,'Hakaret'),(1,12,901,11,51,'Yetkili hakkında')"""
        )
        db.execute(
            "INSERT INTO applications(guild,user,alias,games,created,state) VALUES(1,51,'Can','',?,'pending')",
            (now,),
        )
    with patch("core.audit.audit_event", AsyncMock()):
        yield bot
    store.db.close()


# Gerçek paneli moderatör, yönetici ve kurucu oturumlarıyla açıp testi çalıştırır.
# Çağıran: test_owner_actions_stay_closed, test_screens_differ_and_hide_data,
# test_mod_cannot_use_admin_operations, test_member_operations ve 8 yer daha.
def drive(bot, g, work):
    """Yerel paneli aç ve her düzey için hazır oturumlarla isteği çalıştır."""

    # Oturumları kurar ve test istemcisini panele bağlar.
    # Çağıran: drive.
    # Kullandığı: cogs.dashboard.Dashboard, cogs.dashboard.Dashboard.open_session.
    async def run():
        panel = Dashboard(bot)
        panel.secret = "x"
        for name, uid in (("mod", STAFF), ("admin", ADMIN), ("owner", OWNER)):
            panel.open_session(name, g, uid)
        async with TestClient(TestServer(panel.app())) as client:
            # Seçilen oturumla API isteği yollayıp durum kodunu ve yanıtı verir.
            # Çağıran: drive.run.
            async def call(session, action, **data):
                response = await client.post(
                    "/api",
                    json={"action": action, **data},
                    headers={
                        "Host": "127.0.0.1:8765",
                        "Origin": ORIGIN,
                        "Authorization": "Bearer " + session,
                    },
                )
                body = {}
                if response.content_type == "application/json":
                    body = await response.json()
                return response.status, body

            await work(panel, call)

    asyncio.run(run())


# Rollere göre panel düzeyini ve moderatör altına inen yönetici rolünün geçersizliğini sınar.
# Kullandığı: core.permissions.staff_level, core.permissions.admin_role.
def test_levels(bot, g):
    store = bot.store
    assert [staff_level(store, g, g.get_member(u)) for u in (OWNER, ADMIN, STAFF, MEMBER)] == [
        "owner",
        "admin",
        "mod",
        None,
    ]
    # Rol moderatörün altına inerse yönetici sayılmaz.
    g.get_role(10).position = 7
    assert admin_role(store, g) is None and not staff_level(store, g, g.get_member(ADMIN))


# Kaynak kodda bulunan bütün kurucu işlemlerinin yetkililere kapalı kaldığını sınar.
# Kullandığı: drive.
def test_owner_actions_stay_closed(bot, g):
    """Kurucunun bütün istekleri kaynak koddan toplanır. Yeni eklenen de burada denetlenir."""
    source = Path("cogs/dashboard.py").read_text(encoding="utf8")
    body = source[source.index("async def perform") :]
    named = {
        name
        for line in re.findall(r"action (?:==|in|!=) (\([^)]*\)|\"\w+\")", body)
        for name in re.findall(r'"(\w+)"', line)
    }
    assert {"set", "schedule", "ticketReply", "systemsSave", "restoreRole"} <= named

    # Her kurucu işlemini moderatör ve yönetici oturumuyla dener.
    # Çağıran: test_owner_actions_stay_closed.
    async def work(panel, call):
        for who in ("mod", "admin"):
            for action in (named | MANAGE | {"undo"}) - staff_panel.ACTIONS - {"status"}:
                assert (await call(who, action))[0] == 403, (who, action)
                assert who in panel.sessions

    drive(bot, g, work)
    assert not staff_panel.ACTIONS & {
        "set",
        "setup",
        "setupSave",
        "designAct",
        "siteSave",
        "accessSave",
        "wait",
        "stats",
    }


# Yetkililerin yalnızca kendi düzeylerine açık sayfa ve bilgileri gördüğünü sınar.
# Kullandığı: drive.
def test_screens_differ_and_hide_data(bot, g):
    # Moderatör ile yöneticinin ekran, bildirim ve üye verilerini karşılaştırır.
    # Çağıran: test_screens_differ_and_hide_data.
    async def work(panel, call):
        mod = (await call("mod", "status"))[1]["state"]
        admin = (await call("admin", "status"))[1]["state"]
        assert set(mod["pages"]) < set(admin["pages"])
        assert {"applications", "banned"} == set(admin["pages"]) - set(mod["pages"])
        assert "pending" not in mod["live"] and admin["live"]["pending"] == 1
        assert not any(n[5] == "applications" for n in mod["live"]["notices"])
        for state in (mod, admin):
            assert not {"modules", "history", "logs", "people", "channels", "ui"} & state.keys()
        one, two = [(await call(w, "home"))[1]["home"] for w in ("mod", "admin")]
        assert "team" not in one and "team" in two and "mine" in one
        # Yetkili, kendi mesajı hakkındaki bildirimi görmez.
        rows = (await call("mod", "desk", view="reports"))[1]["desk"]["data"]["waiting"]
        assert [r["user"] for r in rows] == [str(MEMBER)] and mod["live"]["reports"] == 1
        assert admin["live"]["reports"] == 2
        status, body = await call("mod", "desk", view="applications")
        assert status == 400 and "yetkin" in body["problem"]
        assert (await call("admin", "desk", view="applications"))[0] == 200
        for view in ("channels", "draws"):
            assert (await call("admin", "desk", view=view))[0] == 400
        desk = (await call("admin", "desk", view="tickets"))[1]["desk"]
        assert "lists" not in desk and "forms" not in desk
        card = (await call("admin", "member", id=str(MEMBER)))[1]["member"]
        assert not {"wallet", "bank", "invites", "inviter", "assign", "xp"} & card.keys()
        assert card["manageable"]
        assert (await call("mod", "members", filter="banned"))[0] == 400
        assert (await call("admin", "members", filter="banned"))[1]["members"]["total"] == 1

    drive(bot, g, work)


# Atma, yasaklama ve başvuru kararının moderatöre kapalı olduğunu doğrular.
# Kullandığı: drive.
@pytest.mark.parametrize("op", ["kick", "ban", "unban", "revoke", "approve"])
def test_mod_cannot_use_admin_operations(bot, g, op):
    # Yöneticiye ait işlemi moderatör oturumuyla ister.
    # Çağıran: test_mod_cannot_use_admin_operations.
    async def work(_, call):
        status, body = await call("mod", "memberAct", op=op, member=str(MEMBER), reason="x", case=1)
        assert status == 400 and body["problem"] == "Bu işlem için yetkin yok."

    drive(bot, g, work)
    g.ban.assert_not_awaited()


# Yetkililerin üye işlemlerinde hedef, süre ve kayıt görme sınırlarını sınar.
# Kullandığı: drive.
def test_member_operations(bot, g):
    ada = g.get_member(MEMBER)

    # Susturma, yasaklama ve etkinlik isteklerini iki yetki düzeyiyle dener.
    # Çağıran: test_member_operations.
    async def work(_, call):
        for who in ("mod", "admin"):
            for op in ("coins", "xp", "invites", "dm", "roleAdd", "roleRemove", None, ["warn"]):
                data = {"op": op, "member": str(MEMBER), "amount": 5, "role": "5", "reason": "x"}
                assert (await call(who, "memberAct", **data))[0] == 400
            # Kurucu, diğer yetkililer ve kendisi hedef olamaz.
            for target in (OWNER, STAFF, ADMIN):
                data = {"op": "warn", "member": str(target), "reason": "x"}
                assert (await call(who, "memberAct", **data))[0] == 400
        base = {"op": "timeout", "member": str(MEMBER), "reason": "Taşkınlık"}
        assert (await call("mod", "memberAct", **base, minutes=1441))[0] == 400
        ada.timeout.assert_not_awaited()
        status, body = await call("mod", "memberAct", **base, minutes=60, quarantine=True)
        assert status == 200 and "live" in body
        ada.add_roles.assert_not_awaited()
        assert (await call("admin", "memberAct", **base, minutes=10080))[0] == 200
        assert (await call("admin", "memberAct", **base, minutes=10081))[0] == 400
        ban = {"op": "ban", "member": str(MEMBER), "reason": "Spam"}
        assert (await call("admin", "memberAct", **ban))[0] == 200
        g.ban.assert_awaited_once()
        # Moderatör yalnızca kendi kayıtlarını, yönetici herkesinkini görür.
        mine = (await call("mod", "activity", who=str(ADMIN)))[1]["activity"]
        assert {r["actor"] for r in mine["rows"]} == {"Deniz"} and not mine["team"]
        every = (await call("admin", "activity"))[1]["activity"]
        assert {r["actor"] for r in every["rows"]} == {"Deniz", "Ece"}

    drive(bot, g, work)
    # İşlemler kurucunun geçmişine yetkilinin adıyla yazılır.
    rows = bot.store.db.execute("SELECT DISTINCT actor,setting FROM panel_history").fetchall()
    assert {(STAFF, "Moderatör"), (ADMIN, "Yönetici")} <= set(rows)


# Komutlardaki işlem sınırının panelde de geçerli olduğunu doğrular.
# Kullandığı: drive.
def test_limits_apply(bot, g):
    # Aynı susturmayı art arda dört kez ister.
    # Çağıran: test_limits_apply.
    async def work(_, call):
        base = {"op": "timeout", "member": str(MEMBER), "reason": "x", "minutes": 5}
        assert [(await call("mod", "memberAct", **base))[0] for _ in range(4)] == [
            200,
            200,
            200,
            400,
        ]

    drive(bot, g, work)


# Yöneticinin üye uyarısını kaldırabildiğini, yetkili uyarısını kaldıramadığını sınar.
# Kullandığı: drive.
def test_admin_cannot_clear_staff_warnings(bot, g):
    with bot.store.db as db:
        db.execute("INSERT INTO cases VALUES(1,1,10,12,'warn','x',1,'completed')")
        db.execute("INSERT INTO cases VALUES(2,1,11,50,'warn','x',1,'completed')")

    # Biri yöneticiye, biri üyeye ait iki uyarıyı kaldırmayı dener.
    # Çağıran: test_admin_cannot_clear_staff_warnings.
    async def work(_, call):
        assert (await call("admin", "memberAct", op="revoke", case=1))[0] == 400
        card = (await call("admin", "member", id=str(ADMIN)))[1]["member"]
        assert not any(c["revoke"] for c in card["cases"])
        assert (await call("admin", "memberAct", op="revoke", case=2))[0] == 200

    drive(bot, g, work)


# Yetkililerin destek işlemlerinin düzeylerine ve gerçek talep kanalına sınırlı olduğunu sınar.
# Kullandığı: drive.
def test_tickets(bot, g):
    channel = g.get_channel(14)
    channel.set_permissions = AsyncMock()

    # Talebi üstlenir, yanıtlar, atar ve izin verilmeyen işlemleri dener.
    # Çağıran: test_tickets.
    async def work(_, call):
        for op, extra in (("assign", {"member": "12"}), ("transfer", {"topic": "x"}), ("add", {})):
            assert (await call("mod", "deskAct", view="tickets", op=op, channel="14", **extra))[
                0
            ] == 400
        for who in ("mod", "admin"):
            assert (await call(who, "deskAct", view="tickets", op="voice", channel="14"))[0] == 400
            assert (await call(who, "deskAct", view="channels", op="lock", channel="12"))[0] == 400
            # Talep olmayan kanala yazılamaz ve okunamaz.
            assert (await call(who, "ticketReply", channel="12", body="selam"))[0] == 400
            assert (await call(who, "conversation", channel="12"))[0] == 400
        assert (await call("mod", "deskAct", view="tickets", op="claim", channel="14"))[0] == 200
        channel.send.reset_mock()
        assert (await call("mod", "ticketReply", channel="14", body="Bakıyoruz"))[0] == 200
        text = channel.send.await_args.args[0]
        assert "Moderatör yanıtı" in text and "Kurucu" not in text
        data = {"view": "tickets", "op": "assign", "channel": "14", "member": str(ADMIN)}
        assert (await call("admin", "deskAct", **data))[0] == 200

    drive(bot, g, work)
    handler, first = bot.store.db.execute(
        "SELECT handler,first_reply FROM tickets JOIN hb_support USING(channel)"
    ).fetchone()
    assert handler == ADMIN and first


# Rol, erişim ayarı veya acil durum değişince açık oturumun kapandığını sınar.
# Kullandığı: drive.
def test_sessions_close_with_role(bot, g):
    """Rol, anahtar, düzey veya acil durum değişince açık oturum bir sonraki istekte kapanır."""

    # Moderatör ve yöneticinin erişimini farklı yollarla kaldırır.
    # Çağıran: test_sessions_close_with_role.
    async def work(panel, call):
        # Değişiklikten sonra oturumun kapandığını denetler, ayarı ve oturumu geri kurar.
        # Çağıran: test_sessions_close_with_role.work.
        # Kullandığı: cogs.dashboard.Dashboard.open_session.
        async def closes(who, uid, change, undo):
            assert (await call(who, "live"))[0] == 200
            change()
            assert (await call(who, "live"))[0] == 403 and who not in panel.sessions
            undo()
            panel.open_session(who, g, uid)

        put = bot.store.put
        await closes(
            "mod", STAFF, lambda: put(1, "panel_mod", None), lambda: put(1, "panel_mod", "1")
        )
        await closes(
            "admin", ADMIN, lambda: put(1, "emergency", "1"), lambda: put(1, "emergency", None)
        )
        deniz = g.get_member(STAFF)
        had = deniz.get_role
        await closes(
            "mod",
            STAFF,
            lambda: setattr(deniz, "get_role", lambda _: None),
            lambda: setattr(deniz, "get_role", had),
        )
        # Yönetici, moderatörlüğe düşerse eski ekranla devam edemez.
        ece = g.get_member(ADMIN)
        ece.get_role = lambda rid: g.get_role(9) if rid == 9 else None
        assert (await call("admin", "home"))[0] == 403
        assert (await call("owner", "live"))[0] == 200

    drive(bot, g, work)


# Arka plan yenilemelerinin yetkili oturumunu uzatmadığını doğrular.
# Kullandığı: drive.
def test_background_requests_do_not_extend(bot, g, monkeypatch):
    now = [100]
    monkeypatch.setattr("cogs.dashboard.monotonic", lambda: now[0])

    # Sessiz ve kullanıcı kaynaklı isteklerden sonra oturum süresini karşılaştırır.
    # Çağıran: test_background_requests_do_not_extend.
    async def work(panel, call):
        now[0] += 500
        await call("mod", "live")
        await call("mod", "home", quiet=True)
        assert panel.sessions["mod"][3] == 100 + IDLE
        await call("mod", "home")
        assert panel.sessions["mod"][3] == 600 + IDLE

    drive(bot, g, work)


# Bir role kısıtlanan komutun panelden de kullanılamadığını sınar.
# Kullandığı: drive.
def test_command_policy_applies(bot, g):
    """/komutayar ile role bağlanan komut panelden de aynı role kapalıdır."""
    bot.store.put(1, "policy:uyar", "[5, 0]")

    # Uyarma izni kaldırılmış moderatörle uyarı ister.
    # Çağıran: test_command_policy_applies.
    async def work(_, call):
        assert "warn" not in (await call("mod", "status"))[1]["state"]["can"]["member"]
        data = {"op": "warn", "member": str(MEMBER), "reason": "x"}
        assert (await call("mod", "memberAct", **data))[0] == 400

    drive(bot, g, work)


# Yetkili girişinin yalnızca uygun rolle açıldığını ve kapatılınca oturumun düştüğünü sınar.
# Kullandığı: drive.
def test_access_page(bot, g):
    for key in ("admin_role", "panel_admin", "panel_mod"):
        bot.store.put(1, key, None)

    # Hatalı ve geçerli erişim ayarlarını kaydeder, açık oturumu kapatır.
    # Çağıran: test_access_page.
    # Kullandığı: services.staff_panel.level_of, cogs.dashboard.Dashboard.open_session.
    async def work(panel, call):
        view = (await call("owner", "access"))[1]["access"]
        assert [r[1] for r in view["roles"]] == ["Yönetici"] and not view["admin"]["on"]
        for bad in (
            {"role": "", "admin": True, "mod": False},
            {"role": "4", "admin": False, "mod": False},
            {"role": "9", "admin": True, "mod": True},
            {"role": "10", "admin": 1, "mod": False},
            {"role": 10, "admin": True, "mod": False},
        ):
            assert (await call("owner", "accessSave", **bad))[0] == 400
        assert not staff_panel.level_of(bot.store, g, ADMIN)
        data = {"role": "10", "admin": True, "mod": False}
        assert (await call("owner", "accessSave", **data))[0] == 200
        assert staff_panel.level_of(bot.store, g, ADMIN) == "admin"
        assert not staff_panel.level_of(bot.store, g, STAFF)
        panel.open_session("ece", g, ADMIN)
        view = (await call("owner", "access"))[1]["access"]
        assert [s[0] for s in view["sessions"]] == [str(ADMIN)] and "ece" not in str(view)
        assert (await call("owner", "accessClose", user=str(ADMIN)))[0] == 200
        assert (await call("ece", "live"))[0] == 401 and "owner" in panel.sessions
        # Giriş kapatılınca açık oturum hemen düşer.
        panel.open_session("ece", g, ADMIN)
        await call("owner", "accessSave", role="10", admin=False, mod=False)
        assert "ece" not in panel.sessions

    drive(bot, g, work)


# Discord girişinin yetkiliyi kendi düzeyine aldığını, diğerlerini reddettiğini sınar.
def test_public_login(bot, g, monkeypatch):
    """Yetkililer kurucuyla aynı Discord girişini kullanır."""
    bot._connection.application_id = 123

    # Yönetici, moderatör ve yetkisiz hesaplarla giriş akışını çalıştırır.
    # Çağıran: test_public_login.
    # Kullandığı: cogs.dashboard.Dashboard.
    async def run():
        panel = Dashboard(bot)
        panel.secret = "x"
        who = AsyncMock()
        monkeypatch.setattr("cogs.dashboard.identity", who)
        headers = {"Host": DOMAIN}
        async with TestClient(TestServer(panel.app(public=True))) as client:
            # Discord'un verdiği sahte kimlikle giriş dönüşünü tamamlar.
            # Çağıran: test_public_login.run.
            async def login(uid):
                who.return_value = uid
                begin = await client.get("/auth/login", headers=headers, allow_redirects=False)
                state = parse_qs(urlsplit(begin.headers["Location"]).query)["state"][0]
                return await client.get(
                    f"/auth/callback?code=x&state={state}",
                    headers=headers,
                    cookies={BIND: begin.cookies[BIND].value},
                    allow_redirects=False,
                )

            for uid, level in ((ADMIN, "admin"), (STAFF, "mod")):
                done = await login(uid)
                assert done.headers["Location"] == "/panel"
                cookie = {COOKIE: done.cookies[COOKIE].value}
                page = await client.get(
                    "/panel", headers=headers, cookies=cookie, allow_redirects=False
                )
                assert page.status == 200
                status = await client.post(
                    "/api",
                    headers={**headers, "Origin": PUBLIC},
                    cookies=cookie,
                    json={"action": "status"},
                )
                assert (await status.json())["state"]["level"] == level
            bot.store.put(1, "reader", "1")
            bot.store.put(1, "panel_mod", None)
            for uid in (MEMBER, STAFF, 999):
                assert (await login(uid)).headers["Location"] == "/?login=denied"

    asyncio.run(run())


# Yönetici rolü seçilince Discord'daki yasaklamanın moderatöre kapandığını sınar.
# Kullandığı: database.store.Denied, core.permissions.access.
def test_discord_kick_and_ban_need_admin(bot, g):
    from core.panel_actor import PanelInteraction
    from services.moderation import perform

    ada = g.get_member(MEMBER)

    # Aynı yasaklamayı moderatör, yönetici ve rol seçilmemiş sunucuda dener.
    # Çağıran: test_discord_kick_and_ban_need_admin.
    # Kullandığı: database.store.Denied, services.moderation.perform,
    # core.panel_actor.PanelInteraction.
    async def run():
        with pytest.raises(Denied, match="yöneticilere"):
            await perform(PanelInteraction(bot, g, STAFF), ada, "ban", "x")
        await perform(PanelInteraction(bot, g, ADMIN), ada, "ban", "x")
        g.ban.assert_awaited_once()
        # Rol seçilmemiş sunucuda moderatörün önceki yetkisi değişmez.
        bot.store.put(1, "admin_role", None)
        await perform(PanelInteraction(bot, g, STAFF), ada, "ban", "x")
        assert g.ban.await_count == 2

    asyncio.run(run())
    i = Obj(client=bot, guild=g, user=g.get_member(STAFF))
    for options in ({}, {"admin": True}):
        with pytest.raises(Denied):
            access(i, True, **options)


# Başvuruya panelden yalnızca yöneticinin karar verebildiğini doğrular.
# Kullandığı: drive, services.registration.staff_access, database.store.Denied.
def test_application_decision(bot, g):
    """Başvuruya yönetici karar verir. Moderatörün isteği karara ulaşmaz."""
    from services import registration

    cog = bot.get_cog("Registration")
    cog.resolve = AsyncMock()
    settings = Obj(staff=8, visitor=3)

    # Aynı başvuru onayını moderatör ve yönetici olarak gönderir.
    # Çağıran: test_application_decision.
    async def work(_, call):
        desk = (await call("admin", "desk", view="applications"))[1]["desk"]["data"]
        data = {
            "view": "applications",
            "op": "approve",
            "id": desk["waiting"][0]["id"],
            "rev": desk["waiting"][0]["rev"],
        }
        assert (await call("mod", "deskAct", **data))[0] == 400
        cog.resolve.assert_not_awaited()
        assert (await call("admin", "deskAct", **data))[0] == 200
        cog.resolve.assert_awaited_once()

    drive(bot, g, work)
    with patch.object(registration, "config", lambda *_: settings):
        assert registration.staff_access(bot, g, g.get_member(ADMIN))
        with pytest.raises(Denied):
            registration.staff_access(bot, g, g.get_member(MEMBER))
