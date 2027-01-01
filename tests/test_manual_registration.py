"""Formu kullanamayan üyenin elle kaydı, yetki sınırları ve logları."""

import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import discord
import pytest

from cogs.moderation import Moderation
from cogs.registration import Entry
from database.store import Denied
from services.registration_cards import history_card
from tests.test_registration import Role
from tests.test_registration_archive import store, world  # noqa: F401

FORBIDDEN = discord.Forbidden(Obj(status=403, reason="Forbidden"), "")


# Kayıt ve başvuru loglarını yakalar.
# Çağıran: pytest, adını parametre olarak alan testler.
@pytest.fixture
def audit():
    event = AsyncMock()
    with (
        patch("services.registration.audit_event", event),
        patch("cogs.registration.audit_event", event),
        patch("cogs.registration.error", AsyncMock()),
    ):
        yield event


# /onayla komutunu Discord'daki gibi alanlarıyla çalıştırır.
# Çağıran: bu dosyadaki testler.
def enroll(world, **options):  # noqa: F811
    cog = Moderation()
    asyncio.run(cog.approve.callback(cog, world.ctx, world.target, **options))


# Kayıt yetkilisinin formsuz kaydının rol, takma ad, log, geçmiş ve rapora işlendiğini sınar.
def test_staff_enrolls_with_full_trace(world, audit):  # noqa: F811
    enroll(world, alias=" Deniz  Su ", age=24, note="Form açılmadı")
    world.target.add_roles.assert_awaited_once()
    world.target.remove_roles.assert_awaited_once()
    assert world.target.edit.await_args.kwargs["nick"] == "∮ Deniz Su 24"
    requests = world.cog.requests
    row = requests.latest(1, 12)
    saved = requests.archive(row)
    assert (row.state, row.reviewer, row.alias, row.age) == ("approved", 11, "", None)
    assert (saved.roles_added, saved.roles_removed) == ("5", "2")
    assert (saved.nickname, saved.staff_note) == ("∮ Deniz Su 24", "Form açılmadı")
    # Üye başvuru göndermediği için geçmişte gönderim adımı uydurulmaz.
    assert [item.event for item in requests.events(row)] == ["manual", "approved"]
    assert "Elle kaydedildi" in history_card(world.ctx.guild, row, requests.events(row)).description
    audit.assert_awaited_once()
    sent = audit.await_args.kwargs
    fields = dict(sent["fields"])
    assert sent["title"] == "Elle kayıt yapıldı"
    assert (sent["actor_id"], sent["subject_id"]) == (11, 12)
    assert fields["📝 Yetkili notu"] == "Form açılmadı" and "Deniz Su" in fields["✏️ Takma ad"]
    assert f"Elle kayıt #{row.id}" in fields["📋 İşlem"]
    assert "Elle kayıt" in world.channel.send.await_args.kwargs["embed"].title
    assert world.ctx.client.store.history(1, 12)[0][6] == "completed"
    # Anında biten elle kayıtlar üyelere gösterilen olağan bekleme süresini düşürmez.
    for uid in (20, 21, 22):
        requests.enroll(1, uid, 11)
    assert requests.typical(1) is None


# İsim yazılmazsa takma ada dokunulmadığını, hatalı alanların rol verilmeden reddedildiğini sınar.
def test_optional_fields_are_checked_before_roles(world, audit):  # noqa: F811
    for options in ({"age": 24}, {"alias": "Deniz"}, {"alias": "   ", "age": 24}):
        with pytest.raises(Denied):
            enroll(world, **options)
    world.target.add_roles.assert_not_awaited()
    assert not world.ctx.client.store.history(1, 12)
    enroll(world)
    world.target.add_roles.assert_awaited_once()
    world.target.edit.assert_not_awaited()


# Yetkisiz üyenin, bekleyen başvurunun ve kayıtlı üyenin reddedildiğini sınar.
def test_refusals(world, audit):  # noqa: F811
    actor, target = world.ctx.user, world.target
    actor.get_role = lambda key: False
    with pytest.raises(Denied, match="kayıt yetkisi"):
        enroll(world)
    actor.get_role = lambda key: key == 7
    row = world.cog.requests.submit(1, 12, "Deniz", "")
    with pytest.raises(Denied, match=f"#{row.id}"):
        enroll(world)
    world.cog.requests.finish(row, "cancelled", 12)
    target.get_role = lambda key: key == 5
    with pytest.raises(Denied, match="zaten kayıtlı"):
        enroll(world)
    target.add_roles.assert_not_awaited()


# Rolü kayıt yetkilisine eşit üyeyi yalnızca moderatörün kaydedebildiğini sınar.
def test_high_role_needs_moderator(world, audit):  # noqa: F811
    world.target.top_role = Role(7)
    with pytest.raises(Denied, match="moderatör"):
        enroll(world)
    world.ctx.user.get_role = lambda key: key == 8
    enroll(world)
    world.target.add_roles.assert_awaited_once()
    # Moderatörün kendi düzeyindeki hesaplar kapalı kalır.
    world.target.top_role = Role(8)
    with pytest.raises(Denied, match="Yetkililere"):
        enroll(world)


# Yarım kalan rol işleminin loglandığını ve ikinci denemede tamamlandığını sınar.
def test_partial_failure_is_logged_and_resumed(world, audit):  # noqa: F811
    target = world.target
    target.remove_roles.side_effect = FORBIDDEN
    with pytest.raises(Denied):
        enroll(world)
    sent = audit.await_args.kwargs
    assert sent["title"] == "Kayıt tamamlanamadı"
    assert dict(sent["fields"])["🏷️ Üye rolü"] == "Verildi"
    assert world.cog.requests.latest(1, 12) is None
    target.remove_roles.side_effect = None
    target.get_role = lambda key: key in (2, 5)
    enroll(world)
    target.add_roles.assert_awaited_once()
    assert world.cog.requests.archive(world.cog.requests.latest(1, 12)).roles_removed == "2"


# Formu açamayan üyenin nedeniyle bir kez loglandığını, bekleyen üyenin loglanmadığını sınar.
def test_blocked_applicant_is_logged_once(world, audit):  # noqa: F811
    ctx, target = world.ctx, world.target
    ctx.user = target

    # Aynı üye için Başvur düğmesine basar.
    async def press():
        await Entry().apply.callback(ctx)

    target.top_role = Role(7)
    asyncio.run(press())
    asyncio.run(press())
    ctx.response.send_modal.assert_not_awaited()
    audit.assert_awaited_once()
    assert audit.await_args.kwargs["subject_id"] == 12
    assert "/onayla" in str(audit.await_args.kwargs["fields"])

    audit.reset_mock()
    world.cog.blocked.clear()
    target.top_role = Role(2)
    world.cog.requests.submit(1, 12, "Deniz", "")
    asyncio.run(press())
    audit.assert_not_awaited()
