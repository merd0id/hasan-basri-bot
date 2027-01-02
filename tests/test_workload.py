"""Tek iş kuyruğu, ekip düzeni ve /yetkili ekranı."""

import asyncio
import json
import time
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest

from cogs import staff as screen
from core.panel_actor import PanelInteraction
from database import staff
from database.release import prune
from database.store import Denied
from services import reports, staff_panel, staff_team, workload
from tests.test_manage import GUEST, MEMBER, OWNER, STAFF, person
from tests.test_staff_panel import ADMIN, bot, drive, g  # noqa: F401

SECOND = 13


# Kuyruğa itiraz ekler, ikinci moderatörü katar ve log gönderimlerini susturur.
# Çağıran: pytest, adını parametre olarak alan testler.
@pytest.fixture
def team(bot, g):  # noqa: F811
    mod = person(SECOND, "Selin", [g.default_role, g.get_role(4), g.get_role(9)], g.get_role(9))
    mod.guild = g
    g.members.append(mod)
    g.get_role(9).members = [*g.get_role(9).members, mod]
    for member in g.members:
        member.send = AsyncMock()
    g.fetch_member = AsyncMock(side_effect=g.get_member)
    g.get_channel_or_thread = g.get_channel
    for channel in g.text_channels:
        channel.send = AsyncMock()
    now = int(time.time())
    with bot.store.db as db:
        db.execute(
            """INSERT INTO cases(id,guild,actor,target,action,reason,created,status)
            VALUES(70,1,2,50,'content','Kumar bağlantısı',?,'completed')""",
            (now,),
        )
        db.execute(
            "INSERT INTO content_reviews(message,channel,case_id,appealed) VALUES(600,12,70,1)"
        )
        db.execute("UPDATE reports SET created=?", (now,))
    bot.get_cog("Registration").refresh_card = AsyncMock()
    names = ("services.workload", "services.staff_team", "services.reports", "cogs.content_guard")
    mocks = [patch(f"{name}.audit_event", AsyncMock()) for name in names]
    for mock in mocks:
        mock.start()
    yield g
    for mock in mocks:
        mock.stop()


# Kişinin gördüğü işleri tür ve numarasıyla verir.
# Çağıran: kuyruk testleri.
# Kullandığı: services.workload.rows.
def seen(bot, g, uid, level):  # noqa: F811
    return [(w.kind, w.ref) for w in workload.rows(bot, g, uid, level)]


# Zaman uyumsuz işlevi çalıştırır.
# Çağıran: bu dosyadaki testler.
def go(work):
    return asyncio.run(work)


# Geciken işin öne geçtiğini ve her düzeyin yalnızca kendi işlerini gördüğünü sınar.
# Kullandığı: seen, services.workload.summary.
def test_queue_order_and_visibility(bot, team):  # noqa: F811
    assert seen(bot, team, STAFF, "mod")[0] == ("ticket", 14)
    assert set(seen(bot, team, STAFF, "mod")) == {("ticket", 14), ("report", 900), ("case", 70)}
    everything = {
        ("ticket", 14),
        ("report", 900),
        ("report", 901),
        ("case", 70),
        ("application", 1),
    }
    assert (
        set(seen(bot, team, ADMIN, "admin")) == set(seen(bot, team, OWNER, "owner")) == everything
    )
    # Kişi kendi kaydını ve kendi mesajının bildirimini görmez.
    bot.store.db.execute("UPDATE cases SET target=? WHERE id=70", (ADMIN,))
    assert ("case", 70) not in seen(bot, team, ADMIN, "admin")
    # Komuta konan rol şartı kuyruğu da daraltır.
    bot.store.put(1, "policy:talep", json.dumps([10, None]))
    assert ("ticket", 14) not in seen(bot, team, STAFF, "mod")
    assert ("ticket", 14) in seen(bot, team, OWNER, "owner")
    assert workload.summary(bot, team, STAFF, "mod")["work"] == 2


# Üstlenilen işin başkasında sona indiğini ve moderatörün onu alamadığını sınar.
# Kullandığı: services.workload.claim, services.workload.release, seen.
def test_claims_protect_work(bot, team):  # noqa: F811
    before = workload.summary(bot, team, SECOND, "mod")
    for kind, ref in (("report", 900), ("case", 70)):
        go(workload.claim(bot, team, STAFF, "mod", kind, str(ref)))
        assert (kind, ref) in seen(bot, team, SECOND, "mod")[-2:]
        with pytest.raises(Denied, match="Deniz ilgileniyor"):
            go(workload.claim(bot, team, SECOND, "mod", kind, ref))
        with pytest.raises(Denied, match="kendi işini"):
            go(workload.release(bot, team, SECOND, "mod", kind, ref))
        # Yönetici de farkında olmadan işi alamaz, devralmayı ayrıca ister.
        with pytest.raises(Denied, match="Deniz ilgileniyor"):
            go(workload.claim(bot, team, ADMIN, "admin", kind, ref))
    after = workload.summary(bot, team, SECOND, "mod")
    assert after["workMark"] != before["workMark"] and after["work"] == before["work"] - 2
    go(workload.claim(bot, team, ADMIN, "admin", "case", 70, take=True))
    assert staff.holder(bot.store.db, 1, "case", 70) == ADMIN
    with pytest.raises(Denied, match="sonuçlanmış"):
        go(workload.claim(bot, team, STAFF, "mod", "application", 1))


# Üstlenilen bildirimi başka moderatörün sonuçlandıramadığını, kurucunun sonuçlandırdığını sınar.
# Kullandığı: services.reports.finish, database.staff.holder.
def test_guard_on_reports(bot, team):  # noqa: F811
    go(workload.claim(bot, team, STAFF, "mod", "report", 900))
    with pytest.raises(Denied, match="Deniz ilgileniyor"):
        go(reports.finish(PanelInteraction(bot, team, SECOND), 1))
    # Yetkiden düşen kişinin üstlenmesi işi kilitlemez.
    with patch.object(team.get_member(STAFF), "get_role", lambda _: None):
        reports.find(PanelInteraction(bot, team, SECOND), 1)
    go(reports.finish(PanelInteraction(bot, team, OWNER), 1))
    assert staff.holder(bot.store.db, 1, "report", 900) is None


# İki saat dolunca üstlenmenin düştüğünü ve temizlikte silindiğini sınar.
# Kullandığı: database.staff.hold, database.release.prune.
def test_claim_expires(bot, team):  # noqa: F811
    staff.hold(bot.store.db, 1, "report", 900, STAFF)
    with bot.store.db as db:
        db.execute("UPDATE work_claims SET created=created-?", (staff.HOLD + 1,))
    assert staff.holder(bot.store.db, 1, "report", 900) is None
    with patch("services.reports.mark_owner", AsyncMock()) as card:
        go(staff_team.sweep(bot, team))
    card.assert_awaited_once_with(bot, team, 900)
    prune(bot.store.db)
    assert not bot.store.db.execute("SELECT 1 FROM work_claims").fetchone()


# Devirde alıcının yetkisinin, izninin ve işin konusu olup olmadığının denetlendiğini sınar.
# Kullandığı: services.workload.give.
def test_give_checks_receiver(bot, team):  # noqa: F811
    for kind, ref in (("report", 900), ("ticket", 14)):
        go(workload.claim(bot, team, STAFF, "mod", kind, ref))
        go(workload.give(bot, team, STAFF, "mod", kind, ref, SECOND))
        assert (kind, ref) in seen(bot, team, SECOND, "mod")
        with pytest.raises(Denied, match="kendi işini"):
            go(workload.give(bot, team, STAFF, "mod", kind, ref, ADMIN))
    assert len(staff_team.notes(bot, team, SECOND, "mod")) == 2
    with pytest.raises(Denied, match="bu tür işlere"):
        go(workload.give(bot, team, ADMIN, "admin", "application", 1, STAFF))
    with pytest.raises(Denied, match="uygun bir yetkili"):
        go(workload.give(bot, team, ADMIN, "admin", "report", 900, MEMBER))
    with pytest.raises(Denied, match="uygun bir yetkili"):
        go(workload.give(bot, team, OWNER, "owner", "report", 901, STAFF))
    now = int(time.time())
    go(staff_team.leave(bot, team, STAFF, "mod", {"start": now, "end": now + 86400}))
    with pytest.raises(Denied, match="izinde"):
        go(workload.give(bot, team, ADMIN, "admin", "report", 900, STAFF))


# İzin başlayınca kişinin dört türdeki işinin de sıraya döndüğünü sınar.
# Kullandığı: services.staff_team.leave, services.staff_team.sweep.
def test_leave_releases_work(bot, team):  # noqa: F811
    db, now = bot.store.db, int(time.time())
    for kind, ref in (("report", 900), ("ticket", 14), ("case", 70), ("application", 1)):
        go(workload.claim(bot, team, ADMIN, "admin", kind, ref))
    assert sum(w.owner == ADMIN for w in workload.rows(bot, team, ADMIN, "admin")) == 4
    go(
        staff_team.leave(
            bot, team, ADMIN, "admin", {"start": now + 600, "end": now + 86400, "note": "Tatil"}
        )
    )
    go(staff_team.sweep(bot, team))
    assert staff.holder(db, 1, "report", 900) == ADMIN
    with db:
        db.execute("UPDATE staff_leave SET starts=?", (now - 1,))
    go(staff_team.sweep(bot, team))
    assert not any(w.owner for w in workload.rows(bot, team, ADMIN, "admin"))
    assert db.execute("SELECT handler FROM tickets").fetchone() == (None,)
    assert db.execute("SELECT released FROM staff_leave").fetchone() == (1,)
    # İzindeyken kendisi iş alırsa bir sonraki tur onu geri almaz.
    go(workload.claim(bot, team, ADMIN, "admin", "report", 900))
    go(staff_team.sweep(bot, team))
    assert staff.holder(db, 1, "report", 900) == ADMIN


# İzin tarihlerini ve başkasının iznini değiştirme sınırını sınar.
# Kullandığı: services.staff_team.act.
def test_leave_limits(bot, team):  # noqa: F811
    now = int(time.time())
    ok = {"op": "leave", "start": now, "end": now + 86400}
    for bad in ({"end": now + 60}, {"end": now + 91 * 86400}, {"start": "yarın"}, {"end": True}):
        with pytest.raises(Denied):
            go(staff_team.act(bot, team, STAFF, "mod", ok | bad))
    with pytest.raises(Denied, match="kendi iznini"):
        go(staff_team.act(bot, team, STAFF, "mod", ok | {"user": str(SECOND)}))
    with pytest.raises(Denied, match="Ekipten"):
        go(staff_team.act(bot, team, ADMIN, "admin", ok | {"user": str(MEMBER)}))
    go(staff_team.act(bot, team, ADMIN, "admin", ok | {"user": str(SECOND)}))
    assert "Selin · izinli" in [name for _, name in workload.colleagues(bot, team, ADMIN)]
    go(staff_team.act(bot, team, SECOND, "mod", {"op": "back"}))
    with pytest.raises(Denied, match="Kayıtlı izin yok"):
        go(staff_team.act(bot, team, SECOND, "mod", {"op": "back"}))


# Toplu devirde alıcının bakamadığı işin sahipsiz kalmadan sıraya döndüğünü sınar.
# Kullandığı: services.staff_team.hand_over.
def test_hand_over(bot, team):  # noqa: F811
    for kind, ref in (("report", 900), ("application", 1)):
        go(workload.claim(bot, team, ADMIN, "admin", kind, ref))
    data = {"op": "handover", "target": str(STAFF), "body": "Gece nöbeti"}
    note = go(staff_team.act(bot, team, ADMIN, "admin", data))
    assert note == "1 iş Deniz adlı yetkiliye geçti · 1 iş sıraya döndü."
    assert staff.holder(bot.store.db, 1, "report", 900) == STAFF
    assert [n["body"] for n in staff_team.notes(bot, team, STAFF, "mod")] == ["Gece nöbeti"]
    # Not yalnızca yazanla alıcıya görünür.
    assert not staff_team.notes(bot, team, SECOND, "mod")
    with pytest.raises(Denied, match="devredilecek iş yok"):
        go(staff_team.act(bot, team, ADMIN, "admin", {"op": "handover", "target": ""}))


# Ekip notunun zile düştüğünü ve yabancı moderatörün onu silemediğini sınar.
# Kullandığı: services.staff_team.act, services.staff_panel.live.
def test_notes(bot, team):  # noqa: F811
    go(staff_team.act(bot, team, ADMIN, "admin", {"op": "note", "target": "", "body": "Toplantı"}))
    ident = staff_team.notes(bot, team, STAFF, "mod")[0]["id"]
    bell = [n[0] for n in staff_panel.live(bot, team, STAFF, "mod")["notices"]]
    assert f"note:{ident}" in bell
    assert f"note:{ident}" not in [
        n[0] for n in staff_panel.live(bot, team, ADMIN, "admin")["notices"]
    ]
    with pytest.raises(Denied, match="sana ait değil"):
        go(staff_team.act(bot, team, STAFF, "mod", {"op": "done", "id": ident}))
    go(staff_team.act(bot, team, OWNER, "owner", {"op": "done", "id": ident}))
    with pytest.raises(Denied):
        go(staff_team.act(bot, team, STAFF, "mod", {"op": "note", "body": ""}))


# Panel isteklerinin her düzeyde çalıştığını ve iş yükünün moderatöre gönderilmediğini sınar.
# Kullandığı: tests.test_staff_panel.drive.
def test_panel_requests(bot, team):  # noqa: F811
    # Üç oturumla kuyruğu ve Ekip sayfasını dener.
    # Çağıran: test_panel_requests.
    async def work(panel, call):
        for who in ("mod", "admin", "owner"):
            status, body = await call(who, "work")
            assert status == 200 and body["work"]["rows"][0]["kind"] == "ticket"
            assert body["work"]["manage"] == (who != "mod")
            status, body = await call(who, "team")
            assert status == 200 and ("team" in body["team"]) == (who != "mod")
        status, body = await call("mod", "workAct", op="claim", kind="report", ref="900")
        assert status == 200 and body["note"] == "İş sende."
        row = (await call("owner", "desk", view="reports"))[1]["desk"]["data"]["waiting"]
        assert {r["message"]: r["claimed"] for r in row} == {"900": "Deniz", "901": ""}
        status, body = await call("owner", "workAct", op="claim", kind="report", ref="900")
        assert status == 400 and "Deniz ilgileniyor" in body["problem"]
        for bad in ({"kind": "x", "ref": "1"}, {"kind": "report", "ref": 900}, {"op": "x"}):
            data = {"op": "claim", "kind": "report", "ref": "900"} | bad
            assert (await call("owner", "workAct", **data))[0] == 400
        board = (await call("admin", "team"))[1]["team"]["team"]
        assert next(r for r in board if r["id"] == str(STAFF))["open"] == 1
        card = (await call("mod", "member", id=str(MEMBER)))[1]["member"]
        assert "Spam" in card["reasons"]["warn"]

    drive(bot, team, work)


# Ekranın son kartını ve düğmelerini saklayan etkileşim.
# Kullanan: /yetkili testleri.
# Temel sınıf: core.panel_actor.PanelInteraction.
class Tap(PanelInteraction):
    card = view = None
    modal = None

    # Son kartı ve görünümü saklar.
    def collect(self, content=None, **kwargs):
        self.card, self.view = kwargs.get("embed"), kwargs.get("view")
        return super().collect(content, embed=self.card)

    # Açılan formu saklar.
    async def send_modal(self, modal):
        self.modal = modal


# Görünümdeki düğmeyi adıyla bulur.
# Çağıran: /yetkili testleri.
def find(view, label):
    return next(c for c in view.children if getattr(c, "label", None) == label)


# Kuyruktaki işi seçip ayrıntı ekranını açar.
# Çağıran: /yetkili testleri.
async def choose(bot, g, uid, value):  # noqa: F811
    i = Tap(bot, g, uid)
    cog = bot.get_cog("Staff")
    await cog.desk.callback(cog, i)
    menu = MagicMock(values=[value])
    await type(i.view).pick(i.view, i, menu)
    return i


# Düğmeye yeni bir etkileşimle basar.
# Çağıran: /yetkili testleri.
async def tap(bot, g, uid, view, label):  # noqa: F811
    i = Tap(bot, g, uid)
    await find(view, label).callback(i)
    return i


# /yetkili ekranında üstlenme, bildirim kapatma ve kararın panel kurallarıyla çalıştığını sınar.
# Kullandığı: choose, tap.
def test_staff_command(bot, team):  # noqa: F811
    # İşleri sırayla açıp düğmelerini dener.
    # Çağıran: test_staff_command.
    async def run():
        i = await choose(bot, team, STAFF, "report:900")
        labels = {getattr(c, "label", "") for c in i.view.children}
        assert {"Uyar", "Sustur", "Mesajı sil", "Bildirimi kapat", "Üstlen"} <= labels
        assert "Devret" not in labels
        i = await tap(bot, team, STAFF, i.view, "Üstlen")
        assert "İş sende" in i.card.description and "**1** sende" in i.card.description
        other = await choose(bot, team, SECOND, "report:900")
        assert "Devral" not in {getattr(c, "label", "") for c in other.view.children}
        other = await tap(bot, team, SECOND, other.view, "Bildirimi kapat")
        assert "⚠️" in other.card.description and "Deniz ilgileniyor" in other.card.description
        i = await tap(
            bot, team, STAFF, (await choose(bot, team, STAFF, "report:900")).view, "Bildirimi kapat"
        )
        assert "Bildirim kapandı" in i.card.description
        # İtiraz kararı üyeye de gider.
        i = await choose(bot, team, STAFF, "case:70")
        i = await tap(bot, team, STAFF, i.view, "İtirazı reddet")
        assert "✅" in i.card.description and ("case", 70) not in seen(bot, team, STAFF, "mod")
        # Başvuru moderatöre kapalı, kuruculara açık.
        i = await choose(bot, team, STAFF, "application:1")
        assert "sana kapalı" in i.card.description
        i = await choose(bot, team, OWNER, "application:1")
        assert {"Onayla", "Reddet"} <= {getattr(c, "label", "") for c in i.view.children}

    go(run())


# Talep yanıtının formla gittiğini ve kapatmanın onay istediğini sınar.
# Kullandığı: choose, tap.
def test_staff_ticket(bot, team):  # noqa: F811
    async def run():
        i = await choose(bot, team, OWNER, "ticket:14")
        asked = await tap(bot, team, OWNER, i.view, "Yanıtla")
        asked.modal.inputs["body"]._value = "Merhaba"
        sent = Tap(bot, team, OWNER)
        await asked.modal.on_submit(sent)
        assert "Yanıt gönderildi" in sent.card.description
        text = team.get_channel(14).send.await_args.args[0]
        assert "Kurucu yanıtı" in text and "Merhaba" in text
        bot.store.db.execute("UPDATE hb_support SET first_reply=NULL")
        i = await choose(bot, team, OWNER, "ticket:14")
        i = await tap(bot, team, OWNER, i.view, "Kapat")
        assert i.card.title == "Talep kapatılsın mı?"
        assert bot.store.db.execute("SELECT count(*) FROM tickets").fetchone()[0] == 1

    go(run())


# Yetkisi olmayan üyenin ekranı açamadığını, komut sınırının düğmede de geçtiğini sınar.
# Kullandığı: choose, tap.
def test_staff_command_access(bot, team):  # noqa: F811
    async def run():
        cog = bot.get_cog("Staff")
        for uid in (MEMBER, GUEST):
            with pytest.raises(Denied):
                await cog.desk.callback(cog, Tap(bot, team, uid))
        i = await choose(bot, team, STAFF, "ticket:14")
        bot.store.put(1, "policy:talep", json.dumps([None, 999]))
        with pytest.raises(Denied, match="bu kanalda"):
            await tap(bot, team, STAFF, i.view, "Üstlen")

    go(run())


# İzin formunun zaman yazımlarını okuduğunu ve düğmenin izin bitirmeye döndüğünü sınar.
# Kullandığı: cogs.staff.leave_request.
def test_leave_from_discord(bot, team):  # noqa: F811
    action, data = screen.leave_request({"start": "şimdi", "end": "3 gün", "note": ""})
    assert action == "teamAct" and abs(data["end"] - data["start"] - 3 * 86400) < 5

    async def run():
        await staff_team.act(bot, team, STAFF, "mod", data)
        i, cog = Tap(bot, team, STAFF), bot.get_cog("Staff")
        await cog.desk.callback(cog, i)
        assert any(f.name == "İzindekiler" for f in i.card.fields)
        i = await tap(bot, team, STAFF, i.view, "İzni bitir")
        assert "izin bitti" in i.card.description

    go(run())


# Log kartındaki Üstlen düğmesinin işi alıp geri bıraktığını ve kartın tek sahip yazdığını sınar.
# Kullandığı: services.reports.toggle, services.reports.mark_cards.
def test_claim_button_on_card(bot, team):  # noqa: F811
    embed = discord.Embed(title="Bildirim")
    card = MagicMock(embeds=[embed])

    async def edit(embed, view):
        card.embeds = [embed]

    card.edit = edit
    log = team.get_channel(13)
    log.fetch_message = AsyncMock(return_value=card)
    with bot.store.db as db:
        db.execute("UPDATE reports SET room=13,card=5000 WHERE id=1")

    async def run():
        assert await reports.toggle(PanelInteraction(bot, team, STAFF), 1) == "İş sende."
        assert [(f.name, f.value) for f in card.embeds[0].fields] == [("Üstlenen", f"<@{STAFF}>")]
        await workload.claim(bot, team, ADMIN, "admin", "report", 900, take=True)
        assert [f.value for f in card.embeds[0].fields] == [f"<@{ADMIN}>"]
        assert "sıraya" in await reports.toggle(PanelInteraction(bot, team, ADMIN), 1)
        assert not card.embeds[0].fields

    go(run())
