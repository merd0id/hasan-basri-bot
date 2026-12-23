"""Mesaj bildirimi, ceza formları, uyarı listesi ve destek düğmeleri."""

import asyncio
import json
import time
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest

from cogs import mod_forms
from cogs.moderation import Appeal
from core import suggest
from core.when import minutes_of
from database import release, report_store
from database.store import Denied
from services import live_panel, reports
from tests.test_manage import GUEST, MEMBER, OWNER, STAFF, bot, g, seed  # noqa: F401


def interaction(bot, g, uid, channel=13):  # noqa: F811
    done = []
    response = AsyncMock()
    response.is_done = lambda: bool(done)
    response.defer.side_effect = lambda **_: done.append(1)
    return Obj(
        client=bot,
        guild=g,
        guild_id=1,
        channel_id=channel,
        channel=g.get_channel(channel),
        user=g.get_member(uid),
        response=response,
        followup=AsyncMock(),
        extras={},
    )


@pytest.fixture
def filed(bot, g):  # noqa: F811
    """İki üyenin bildirdiği bir mesaj ve log kartları."""
    for member in g.members:
        member.send = AsyncMock()
    g.fetch_member = AsyncMock(side_effect=g.get_member)
    room, log = g.get_channel(12), g.get_channel(13)
    g.get_channel_or_thread = g.get_channel
    room.get_partial_message = MagicMock(return_value=Obj(delete=AsyncMock()))
    cards = {}
    log.fetch_message = AsyncMock(side_effect=lambda mid: cards[mid])
    message = Obj(id=700, channel=room, author=Obj(id=MEMBER))
    numbers = []
    for n, reporter in enumerate((GUEST, OWNER)):
        cards[900 + n] = Obj(embeds=[discord.Embed(title="Bildirim")], edit=AsyncMock())
        number = report_store.add(bot.store.db, message, 1, reporter, f"Hakaret {n}")
        report_store.attach(bot.store.db, number, Obj(id=900 + n, channel=log))
        numbers.append(number)
    with (
        patch("services.moderation.audit_event", AsyncMock()),
        patch("services.reports.audit_event", AsyncMock()),
    ):
        yield Obj(ids=numbers, cards=cards, room=room)


def labels(card):
    view = card.edit.await_args.kwargs["view"]
    return {getattr(c, "label", None) or c.item.label for c in view.children}


def states(bot):  # noqa: F811
    return [s for (s,) in bot.store.db.execute("SELECT state FROM reports ORDER BY id")]


def test_warn_closes_every_report_of_the_message(bot, g, filed):  # noqa: F811
    i = interaction(bot, g, STAFF)
    form = mod_forms.WarnForm(g.get_member(MEMBER), report=filed.ids[0])
    form.reason._value = "Hakaret"

    asyncio.run(form.on_submit(i))
    assert bot.store.history(1, MEMBER)[0][3:5] == ("warn", "Hakaret")
    assert states(bot) == ["acted", "acted"]
    for card in filed.cards.values():
        sent = card.edit.await_args.kwargs["embed"]
        assert "İşlem yapıldı" in sent.fields[-1].value
        assert labels(card) & {"Uyar", "Sustur", "Bildirimi kapat"} == set()
        assert "Mesajı sil" in labels(card)
    # Bildiren sonucu öğrenir, cezanın türünü öğrenmez.
    for uid in (GUEST, OWNER):
        (call,) = g.get_member(uid).send.await_args_list
        text = str(call.kwargs["embed"].to_dict())
        assert "işlem yapıldı" in text and "uyar" not in text.lower() and "Ada" not in text
    # İkinci yetkili aynı mesaj için bir daha ceza veremez.
    with pytest.raises(Denied, match="sonuçlandırdı"):
        asyncio.run(reports.punish(interaction(bot, g, OWNER), filed.ids[1], "warn", "x"))
    assert len(bot.store.history(1, MEMBER)) == 1


def test_mute_uses_command_limits(bot, g, filed):  # noqa: F811
    i = interaction(bot, g, STAFF)
    for text in ("2 gün", "yarın", "0"):
        with pytest.raises(Denied):
            asyncio.run(reports.punish(i, filed.ids[0], "timeout", "Hakaret", text))
    assert states(bot) == ["open", "open"] and not reports.BUSY
    member = g.get_member(MEMBER)
    asyncio.run(reports.punish(i, filed.ids[0], "timeout", "Hakaret", "2 saat"))
    ends = member.timeout.await_args.args[0]
    assert 7100 < ends.timestamp() - time.time() < 7300
    dm = member.send.await_args.kwargs["embed"]
    assert "Susturuldun" in dm.title and {"Sebep", "Bitiş"} <= {f.name for f in dm.fields}
    assert states(bot) == ["acted", "acted"]


def test_failed_penalty_keeps_report_open(bot, g, filed):  # noqa: F811
    error = discord.Forbidden(MagicMock(status=403, reason="x"), "x")
    g.get_member(MEMBER).timeout = AsyncMock(side_effect=error)
    with pytest.raises(discord.Forbidden):
        asyncio.run(reports.punish(interaction(bot, g, STAFF), filed.ids[0], "timeout", "x", "5"))
    assert states(bot) == ["open", "open"] and not reports.BUSY


def test_delete_then_close(bot, g, filed):  # noqa: F811
    i = interaction(bot, g, STAFF)

    async def run():
        assert await reports.remove(i, filed.ids[0]) == "Mesaj silindi"
        filed.room.get_partial_message.assert_called_once_with(700)
        assert states(bot) == ["open", "open"]
        assert labels(filed.cards[901]) >= {"Uyar", "Bildirimi kapat"}
        assert "Mesajı sil" not in labels(filed.cards[901])
        with pytest.raises(Denied, match="zaten"):
            await reports.remove(i, filed.ids[1])
        assert await reports.finish(i, filed.ids[1]) == "İşlem yapıldı"

    asyncio.run(run())


def test_close_without_action(bot, g, filed):  # noqa: F811
    assert asyncio.run(reports.finish(interaction(bot, g, STAFF), filed.ids[0])) == (
        "İhlal bulunmadı"
    )
    assert "bulunmadı" in g.get_member(GUEST).send.await_args.kwargs["embed"].description


def test_report_permissions(bot, g, filed):  # noqa: F811
    async def run():
        with pytest.raises(Denied, match="Moderatör"):
            await reports.finish(interaction(bot, g, GUEST), filed.ids[0])
        # Yetkilinin mesajı: kendisi kapatamaz, başka moderatör silemez, kurucu silebilir.
        for author in (STAFF, OWNER):
            with bot.store.db as db:
                db.execute("UPDATE reports SET author=?", (author,))
            i = interaction(bot, g, STAFF)
            with pytest.raises(Denied):
                await reports.remove(i, filed.ids[0])
        with bot.store.db as db:
            db.execute("UPDATE reports SET author=?", (STAFF,))
        with pytest.raises(Denied, match="Kendi"):
            await reports.finish(interaction(bot, g, STAFF), filed.ids[0])
        filed.room.get_partial_message.assert_not_called()
        await reports.remove(interaction(bot, g, OWNER), filed.ids[0])

        # Başka sunucunun kaydı bu sunucudan açılamaz.
        with bot.store.db as db:
            db.execute("UPDATE reports SET guild=2")
        with pytest.raises(Denied, match="bulunamadı"):
            await reports.finish(interaction(bot, g, OWNER), filed.ids[0])

    asyncio.run(run())


def test_simultaneous_moderators(bot, g, filed):  # noqa: F811
    async def run():
        gate = asyncio.Event()

        async def slow(*_):
            await gate.wait()

        with patch("services.reports.perform", side_effect=slow):
            i = interaction(bot, g, STAFF)
            first = asyncio.create_task(reports.punish(i, filed.ids[0], "warn", "x"))
            await asyncio.sleep(0)
            with pytest.raises(Denied, match="başka bir yetkili"):
                await reports.punish(interaction(bot, g, OWNER), filed.ids[1], "warn", "x")
            gate.set()
            await first

    asyncio.run(run())


def test_buttons_survive_restart_and_follow_policy(bot, g, filed):  # noqa: F811
    async def run():
        for kind in reports.BUTTONS:
            item = reports.ReportAction(kind, filed.ids[0])
            match = reports.ReportAction.__discord_ui_compiled_template__.fullmatch(item.custom_id)
            again = await reports.ReportAction.from_custom_id(None, item.item, match)
            assert (again.kind, again.number) == (kind, filed.ids[0])
        i = interaction(bot, g, STAFF)
        await reports.ReportAction("mute", filed.ids[0]).callback(i)
        i.response.send_modal.assert_awaited_once()
        bot.store.put(1, "policy:uyar", json.dumps([77, 0]))
        i = interaction(bot, g, STAFF)
        with patch("services.reports.error", AsyncMock()) as shown:
            await reports.ReportAction("warn", filed.ids[0]).callback(i)
        assert isinstance(shown.await_args.args[1], Denied)
        i.response.send_modal.assert_not_awaited()

    asyncio.run(run())


def test_panel_page(bot, g, filed):  # noqa: F811
    async def act(op, **data):
        return await live_panel.act(
            bot, g, OWNER, {"view": "reports", "op": op, "id": filed.ids[0], **data}
        )

    live = live_panel.counts(bot, g)
    assert live["reports"] == 1
    assert "reports" in [row[4] for row in live["attention"]]
    assert [n[3] for n in live["notices"] if n[5] == "reports"] == ["Yeni mesaj bildirimi"]
    (row,) = live_panel.desk(bot, g, "reports")["data"]["waiting"]
    assert row["name"] == "Ada" and row["url"].endswith("/1/12/700")
    assert [r[1] for r in row["by"]] == ["Hakaret 0", "Hakaret 1"]
    for op, data in (
        ("warn", {"reason": ""}),
        ("timeout", {"reason": "x", "minutes": 1441}),
        ("x", {}),
        ("close", {"id": 99}),
    ):
        with pytest.raises(Denied):
            asyncio.run(act(op, **data))
    assert "susturuldu" in asyncio.run(act("timeout", reason="Hakaret", minutes=60))
    data = live_panel.desk(bot, g, "reports")["data"]
    assert not data["waiting"] and data["recent"][0][3:5] == ["İşlem yapıldı", "Kurucu"]
    json.dumps(data)


def test_reports_expire(bot, g, filed):  # noqa: F811
    with bot.store.db as db:
        db.execute("UPDATE reports SET created=unixepoch()-7776001 WHERE id=?", (filed.ids[0],))
    release.prune(bot.store.db)
    assert len(states(bot)) == 1


def warn(bot, uid, reason, age=0):  # noqa: F811
    case = bot.store.reserve(1, STAFF, uid, "warn", reason, True)
    bot.store.finish(case, "completed")
    with bot.store.db as db:
        db.execute("UPDATE cases SET created=created-? WHERE id=?", (age * 86400, case))
    return case


def own(bot, g, uid):  # noqa: F811
    cog, i = bot.get_cog("Moderation"), interaction(bot, g, uid)
    asyncio.run(cog.own.callback(cog, i))
    return i.response.send_message.await_args.kwargs


def test_own_warnings_and_appeal(bot, g):  # noqa: F811
    assert "Uyarın yok" in own(bot, g, MEMBER)["embed"].description
    old, new = warn(bot, MEMBER, "Eski", 40), warn(bot, MEMBER, "Reklam")
    warn(bot, GUEST, "Başkasının uyarısı")
    note = bot.store.reserve(1, STAFF, MEMBER, "note", "gizli not", True)
    bot.store.finish(note, "completed")
    bot.store.put(1, "warn_days", 30)
    bot.store.put(1, "support_panel", None)

    sent = own(bot, g, MEMBER)
    text = sent["embed"].description
    assert "Geçerli uyarı • **1**" in text and "Süresi doldu" in text
    # Yetkili adı, yetkili notu ve başka üyenin kaydı görünmez.
    assert "gizli not" not in text and "Başkasının" not in text and str(STAFF) not in text
    assert not any(isinstance(c, discord.ui.Select) for c in sent["view"].children)

    bot.store.put(1, "support_panel", 5)
    view = own(bot, g, MEMBER)["view"]
    assert isinstance(view, Appeal)
    assert [o.value for o in view.choose.options] == [str(new)] and old != new
    i = interaction(bot, g, MEMBER)
    view.choose._values = [str(new)]
    asyncio.run(Appeal.choose(view, i, view.choose))
    form = i.response.send_modal.await_args.args[0]
    assert form.category == "Ceza itirazı" and form.detail.default == f"#{new}"
    bot.store.put(1, "topics", "Öneri")
    assert not isinstance(own(bot, g, MEMBER)["view"], Appeal)


def test_record_offers_actions(bot, g):  # noqa: F811
    for _ in range(9):
        warn(bot, MEMBER, "Reklam")
    cog = bot.get_cog("Moderation")

    def record(target):
        i = interaction(bot, g, STAFF)
        asyncio.run(cog.record.callback(cog, i, g.get_member(target)))
        return i.response.send_message.await_args.kwargs

    sent = record(MEMBER)
    # Liste sekiz kayıtla sınırlı, özet hepsini sayar.
    assert "Geçerli uyarı **9**" in sent["embed"].description
    assert isinstance(sent["view"], mod_forms.RecordView)
    assert not isinstance(record(OWNER)["view"], mod_forms.RecordView)


def test_durations():
    cases = {"15": 15, "2 saat": 120, "1 gün": 1440, "1 hafta": 10080, "1 saat 30 dk": 90}
    assert {text: minutes_of(text) for text in cases} == cases
    for text in ("", "0", "yarın", "-5"):
        with pytest.raises(Denied):
            minutes_of(text)


def test_ticket_buttons(bot, g):  # noqa: F811
    from cogs.ticket_views import Close

    seed(bot)

    async def run():
        view = Close()
        assert [c.custom_id for c in view.children] == [
            "hb:claim",
            "hb:priority",
            "hb:extend",
            "hb:close",
        ]
        i = interaction(bot, g, MEMBER, 14)
        with pytest.raises(Denied):
            await view.claim.callback(i)
        i = interaction(bot, g, STAFF, 14)
        await view.claim.callback(i)
        text = i.response.send_message.await_args.args[0]
        assert f"<@{STAFF}> ilgileniyor" in text
        before = bot.store.db.execute("SELECT deadline FROM tickets").fetchone()[0]
        await view.extend.callback(interaction(bot, g, STAFF, 14))
        assert bot.store.db.execute("SELECT deadline FROM tickets").fetchone()[0] == before + 86400
        i = interaction(bot, g, STAFF, 14)
        await view.priority.callback(i)
        assert "öncelikli" in i.response.send_message.await_args.args[0]

    asyncio.run(run())


def test_length_suggestions_show_the_end_and_stay_valid(bot, g):  # noqa: F811
    async def ask(text, uid=STAFF):
        i = interaction(bot, g, uid)
        i.command = Obj(name="sustur")
        return await suggest.lengths(None, i, text)

    listed = asyncio.run(ask(""))
    assert [c.value for c in listed] == list(suggest.LENGTHS)
    typed = asyncio.run(ask("45"))
    assert [c.value for c in typed] == ["45"] and typed[0].name.startswith("45 dakika → ")
    # Öneri isteği komut denetiminden geçmez. Üye öneri göremez.
    assert not asyncio.run(ask("", MEMBER))
