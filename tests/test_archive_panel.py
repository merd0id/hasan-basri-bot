"""Ceza merkezi, log araması, yayın takvimi, hazır yanıtlar ve üye listesinin sayfaları."""

import asyncio
import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest

from cogs.automation import Automation
from database.store import Denied
from services import calendar_panel, case_panel, designer, live_panel, log_search, member_panel
from tests.test_manage import GUEST, MEMBER, OWNER, STAFF, person
from tests.test_panel_home import design, photo
from tests.test_staff_panel import ADMIN, bot, drive, g  # noqa: F401

NOW = int(time.time())


# Verilen cezayı, içerik kaydıysa inceleme satırıyla birlikte ekler ve numarasını verir.
# Çağıran: bu dosyadaki ceza testleri.
def case(bot, actor, target, action="warn", reason="Spam", status="completed", appealed=None):  # noqa: F811
    with bot.store.db as db:
        number = db.execute(
            "INSERT INTO cases(guild,actor,target,action,reason,created,status) VALUES(1,?,?,?,?,unixepoch(),?)",
            (actor, target, action, reason, status),
        ).lastrowid
        if action == "content":
            db.execute(
                "INSERT INTO content_reviews(case_id,channel,message,appealed) VALUES(?,12,?,?)",
                (number, 7000 + number, appealed or 0),
            )
    return number


# Kurucunun ceza listesini varsayılan yetkilerle ister.
# Çağıran: test_case_filters, test_case_pages.
# Kullandığı: services.case_panel.listing.
def cases(bot, g, **data):  # noqa: F811
    return case_panel.listing(bot, g, OWNER, data, ("revoke", "review"))


# Cezaların üye, yetkili, tür, tarih ve sebebe göre süzüldüğünü sınar.
# Kullandığı: case, cases, database.store.Denied.
def test_case_filters(bot, g):  # noqa: F811
    first = case(bot, STAFF, MEMBER, reason="İçerik KURALI")
    ban = case(bot, ADMIN, GUEST, "ban", "Reklam")
    note = case(bot, ADMIN, MEMBER, "note", "Takip")

    # Dönen kayıtların numaralarını verir.
    # Çağıran: test_case_filters.
    # Kullandığı: cases.
    def found(**data):
        return [row["id"] for row in cases(bot, g, **data)["rows"]]

    assert found() == [note, ban, first]
    assert found(q="ada") == [note, first]
    assert found(q="içerik kuralı") == found(q=f"#{first}") == [first]
    assert found(q=str(GUEST)) == [ban]
    assert found(who=str(ADMIN)) == [note, ban]
    assert found(kind="punish") == [ban, first]
    assert found(end=NOW - 3600) == [] and found(start=NOW - 3600) == [note, ban, first]
    for bad in ({"kind": "x"}, {"q": "a" * 65}, {"page": -1}, {"start": True}, {"who": "x"}):
        with pytest.raises(Denied):
            cases(bot, g, **bad)


# Uzun listenin sayfalara bölündüğünü ve ek bilgilerin yalnızca ilk sayfada geldiğini sınar.
# Kullandığı: case, cases.
def test_case_pages(bot, g):  # noqa: F811
    for _ in range(case_panel.LIMIT + 3):
        case(bot, STAFF, MEMBER)
    first, second = cases(bot, g), cases(bot, g, page=1)
    assert first["total"] == second["total"] == case_panel.LIMIT + 3
    assert len(second["rows"]) == 3 and "waiting" not in second
    assert not {r["id"] for r in first["rows"]} & {r["id"] for r in second["rows"]}


# İtiraz kararının yetkilere açık olduğunu, uyarı silmenin moderatöre kapalı kaldığını sınar.
# Kullandığı: case, tests.test_staff_panel.drive.
def test_case_decisions(bot, g):  # noqa: F811
    warn = case(bot, STAFF, MEMBER)
    appeal = case(bot, STAFF, MEMBER, "content", appealed=1)
    own = case(bot, OWNER, STAFF, "content", appealed=1)
    with bot.store.db as db:
        db.execute("UPDATE content_reviews SET message=7100+case_id")
    g.fetch_member = AsyncMock(side_effect=g.get_member)
    ada = g.get_member(MEMBER)
    ada.send = AsyncMock()

    # Üç yetki düzeyiyle listeyi okuyup karar verir.
    # Çağıran: test_case_decisions.
    async def work(_, call):
        mine = (await call("mod", "cases"))[1]["cases"]
        # Moderatör kendi hakkındaki itirazı bekleyenler arasında görmez.
        assert [row["id"] for row in mine["waiting"]] == [appeal]
        assert mine["own"] and not any(row["revoke"] for row in mine["rows"])
        assert (await call("mod", "live"))[1]["live"]["appeals"] == 1
        assert (await call("admin", "live"))[1]["live"]["appeals"] == 2
        base = {"op": "review", "member": str(MEMBER), "case": appeal}
        assert (await call("mod", "memberAct", **base, decision="sil"))[0] == 400
        data = {"op": "review", "member": str(STAFF), "case": own, "decision": "iptal"}
        assert (await call("mod", "memberAct", **data))[0] == 400
        revoke = {"op": "revoke", "member": str(MEMBER), "case": warn}
        assert (await call("mod", "memberAct", **revoke))[0] == 400
        status, body = await call("mod", "memberAct", **base, decision="itirazı-reddet")
        assert status == 200 and "İtiraz reddedildi" in body["note"]
        ada.send.assert_awaited_once()
        assert (await call("admin", "memberAct", **revoke))[0] == 200
        every = (await call("owner", "cases"))[1]["cases"]
        assert [row["id"] for row in every["waiting"]] == [own]

    drive(bot, g, work)
    status = bot.store.db.execute("SELECT status FROM cases WHERE id=?", (warn,)).fetchone()[0]
    assert status == "revoked"


# Logların metin, kişi, tür ve inceleme durumuna göre yedi gün içinde arandığını sınar.
# Kullandığı: services.log_search.listing, database.store.Denied.
def test_log_search(bot, g):  # noqa: F811
    with bot.store.db as db:
        db.execute("DELETE FROM audit_index")
        db.executemany(
            "INSERT INTO audit_index(guild,kind,actor,channel,message,created) VALUES(?,?,?,13,?,?)",
            [
                (1, "message", STAFF, 1, NOW),
                (1, "member", MEMBER, 2, NOW - 10),
                (1, "message", STAFF, 3, NOW - 8 * 86400),
                (9, "message", STAFF, 4, NOW),
                *((1, "bot", 0, n, NOW - 100) for n in range(100, 205)),
            ],
        )
        db.executemany(
            "INSERT INTO log_detail(message,guild,source,original,title,subject) VALUES(?,?,12,?,?,?)",
            [(1, 1, 40, "Mesaj silindi", MEMBER), (4, 9, 40, "Mesaj silindi", MEMBER)],
        )
        db.execute(
            "INSERT INTO log_merged(message,guild,original,created) VALUES(1,1,41,?)", (NOW,)
        )
        db.executemany(
            "INSERT INTO log_body(guild,source,original,author,body,created) VALUES(?,12,?,50,?,?)",
            [(1, 40, "Turnuva IŞIĞI %100", NOW - 5), (1, 41, "ikinci mesaj", NOW - 5)],
        )
        db.execute("INSERT INTO hb_reviews VALUES(1,2,10,'Bakıldı')")

    # Süzgece uyan kart kimliklerini verir.
    # Çağıran: test_log_search.
    # Kullandığı: services.log_search.listing.
    def found(**data):
        return [row["id"] for row in log_search.listing(bot, g, data)["rows"]]

    everything = log_search.listing(bot, g, {})
    assert everything["total"] == 107 and len(everything["rows"]) == log_search.LIMIT
    assert len(found(page=1)) == 7
    assert found(q="turnuva ışığı") == found(q="ikinci") == found(q="silindi") == ["1"]
    # Yüzde işareti joker sayılmaz.
    assert found(q="%100") == ["1"] and found(q="%") == ["1"]
    assert found(q="ada") == ["1", "2"] and found(q="bakıldı") == found(state="done") == ["2"]
    assert found(kind="message", state="open") == ["1"] and found(end=NOW - 3600) == []
    row = log_search.listing(bot, g, {"q": "ikinci"})["rows"][0]
    assert row["text"] == "ikinci mesaj" and row["subject"] == [str(MEMBER), "Ada"]
    for bad in ({"kind": "x"}, {"state": "x"}, {"page": "1"}):
        with pytest.raises(Denied):
            log_search.listing(bot, g, bad)


# Aynı gün tarihlenen yayınların tek listede toplandığını, taşındığını ve iptal edildiğini sınar.
# Kullandığı: services.calendar_panel.overview, services.calendar_panel.act, database.store.Denied.
def test_calendar(bot, g):  # noqa: F811
    with bot.store.db as db:
        number = db.execute(
            "INSERT INTO announcements(guild,owner,channel,due,body) VALUES(1,10,12,?,'Turnuva')",
            (NOW + 7200,),
        ).lastrowid
        db.execute("INSERT INTO event_starts VALUES(?,?)", (number, NOW + 9000))
        db.execute(
            "INSERT INTO giveaways(message,guild,channel,prize,deadline,winners) VALUES(500,1,12,'Oyun',?,1)",
            (NOW + 3600,),
        )
    g.scheduled_events = []
    items = calendar_panel.overview(bot, g)["items"]
    assert [(i["kind"], i["title"]) for i in items] == [("draw", "Oyun"), ("announce", "Turnuva")]

    # Takvimde izin verilen ve reddedilen değişiklikleri dener.
    # Çağıran: test_calendar.
    # Kullandığı: services.calendar_panel.act, database.store.Denied.
    async def run():
        base = {"kind": "announce", "id": number}
        for bad in (
            {"op": "move", "due": NOW - 5},
            {"op": "move", "due": NOW + 31 * 86400},
            {"op": "move", "due": "yarın"},
            {"op": "x"},
            {"op": "cancel", "kind": "draw"},
            {"op": "cancel", "id": True},
        ):
            with pytest.raises(Denied):
                await calendar_panel.act(bot, g, OWNER, base | bad)
        await calendar_panel.act(bot, g, OWNER, base | {"op": "move", "due": NOW + 10800})
        # Etkinliğin başlangıcı yayınla aynı süre kayar.
        starts = bot.store.db.execute("SELECT starts FROM event_starts").fetchone()[0]
        assert starts == NOW + 9000 + 3600
        await calendar_panel.act(bot, g, OWNER, base | {"op": "cancel"})
        with pytest.raises(Denied):
            await calendar_panel.act(bot, g, OWNER, base | {"op": "cancel"})

    asyncio.run(run())


# Planlanan kartın görseliyle bir kez gittiğini, geciken veya sahibi değişen kartın gitmediğini
# sınar.
# Kullandığı: services.designer.act, services.designer.publish_due, database.store.Denied.
def test_planned_design(bot, g):  # noqa: F811
    room, db = g.get_channel(12), bot.store.db
    plan = {"op": "plan", "channel": "12", "design": design(), "name": "Yılbaşı"}

    # Kartı planlar, zamanını geri alır ve zamanlayıcının gönderimini izler.
    # Çağıran: test_planned_design.
    async def run():
        with pytest.raises(Denied):
            await designer.act(bot, g, OWNER, plan | {"due": NOW - 5})
        with pytest.raises(Denied):
            await designer.act(bot, g, OWNER, plan | {"due": NOW + 600, "name": ""})
        await designer.act(bot, g, OWNER, plan | {"due": NOW + 600, "image": photo()})
        await designer.publish_due(bot, g)
        room.send.assert_not_awaited()
        db.execute("UPDATE planned_designs SET due=unixepoch()-5")
        with patch("services.designer.audit_event", AsyncMock()) as log:
            await Automation.announce(MagicMock(bot=bot), g)
            await designer.publish_due(bot, g)
        room.send.assert_awaited_once()
        sent = room.send.await_args.kwargs
        assert sent["embed"].title == "Turnuva" and sent["file"]
        assert "Gönderildi" in log.await_args.args[2]
        for change in ("due=unixepoch()-4000", "due=unixepoch()-5,owner=77"):
            await designer.act(bot, g, OWNER, plan | {"due": NOW + 600})
            db.execute("UPDATE planned_designs SET " + change)
            with patch("services.designer.audit_event", AsyncMock()) as log:
                await designer.publish_due(bot, g)
            assert "Gönderilemedi" in log.await_args.args[2]
        assert room.send.await_count == 1
        assert not db.execute("SELECT 1 FROM planned_designs").fetchone()
        for _ in range(designer.MAX_PLANNED):
            await designer.act(bot, g, OWNER, plan | {"due": NOW + 600})
        with pytest.raises(Denied):
            await designer.act(bot, g, OWNER, plan | {"due": NOW + 600})

    asyncio.run(run())


# Hazır yanıtları kurucunun değiştirdiğini, yetkililerin yalnızca okuyabildiğini sınar.
# Kullandığı: services.live_panel.presets, tests.test_staff_panel.drive.
def test_presets(bot, g):  # noqa: F811
    assert live_panel.presets(bot.store, 1) == live_panel.PRESETS

    # Yanıtı ekler, değiştirir, siler ve yetkili oturumuyla aynısını dener.
    # Çağıran: test_presets.
    async def work(_, call):
        new = {
            "view": "tickets",
            "op": "presetSave",
            "title": "Bekle",
            "text": "Birazdan geliyorum.",
        }
        for who in ("mod", "admin"):
            assert (await call(who, "deskAct", **new))[0] == 400
            assert (await call(who, "deskAct", view="tickets", op="presetDelete", id=1))[0] == 400
        assert (await call("owner", "deskAct", **new))[0] == 200
        assert (await call("owner", "deskAct", **new | {"id": 1, "title": "Alındı"}))[0] == 200
        for bad in ({"title": ""}, {"text": "x" * 1501}, {"id": 99}, {"id": "1"}):
            assert (await call("owner", "deskAct", **new | bad))[0] == 400
        desk = (await call("mod", "desk", view="tickets"))[1]["desk"]["data"]
        assert [row[1] for row in desk["presets"]] == [
            "Alındı",
            "Ayrıntı iste",
            "Tamamlandı",
            "Bekle",
        ]
        for number in (1, 2, 3, 4):
            data = {"view": "tickets", "op": "presetDelete", "id": number}
            assert (await call("owner", "deskAct", **data))[0] == 200

    drive(bot, g, work)
    # Hepsi silinince ilk metinler geri gelmez.
    assert live_panel.presets(bot.store, 1) == []
    assert json.loads(bot.store.get(1, "ticket_presets")) == []


# Üye listesinin sayfalandığını, sıralandığını ve role göre süzüldüğünü sınar.
# Kullandığı: services.member_panel.search, database.store.Denied.
def test_member_pages(bot, g):  # noqa: F811
    role = g.get_role(4)
    for n in range(70):
        g.members.append(person(1000 + n, f"Kişi {n:02}", [g.default_role, role], role))

    # Kurucu adına üye listesi ister.
    # Çağıran: test_member_pages.
    # Kullandığı: services.member_panel.search.
    def search(**data):
        return asyncio.run(member_panel.search(bot, g, data))

    first, second = search(sort="name"), search(sort="name", page=1)
    names = [row["name"] for row in first["rows"] + second["rows"]]
    assert len(names) == first["total"] == len(g.members) and names[0] == "Ada"
    assert len(set(names)) == len(names)
    gift = search(role="5")
    assert [row["id"] for row in gift["rows"]] == [str(MEMBER)]
    assert ["5", "Oyuncu"] in gift["roles"] and "1" not in dict(gift["roles"])
    for bad in ({"sort": "x"}, {"page": -1}, {"page": True}, {"role": "404"}):
        with pytest.raises((Denied, discord.DiscordException)):
            search(**bad)


# Dolu mesaj önbelleğinde aramanın botu bekletmediğini sınar. Kart başına tarama yapılırsa bu
# sorgu dakikalarca sürer.
# Kullandığı: services.log_search.listing.
def test_log_search_scales(bot, g):  # noqa: F811
    with bot.store.db as db:
        db.executemany(
            "INSERT INTO log_body(guild,source,original,author,body,created) VALUES(1,12,?,50,?,?)",
            [(n, f"akşam oyun var {n}", NOW - 9) for n in range(20000)],
        )
        db.executemany(
            "INSERT INTO audit_index(guild,kind,actor,channel,message,created) VALUES(1,'message',11,13,?,?)",
            [(n, NOW) for n in range(1, 5001)],
        )
        db.executemany(
            "INSERT INTO log_detail(message,guild,source,original,title) VALUES(?,1,12,?,'Mesaj silindi')",
            [(n, n) for n in range(1, 5001)],
        )
    steps = []
    # Süre makineye göre değişir, bu yüzden SQLite'ın adım sayısı ölçülür.
    bot.store.db.set_progress_handler(lambda: steps.append(1), 100_000)
    assert log_search.listing(bot, g, {"q": "oyun var 4999"})["total"] == 1
    bot.store.db.set_progress_handler(None, 0)
    assert len(steps) < 60
