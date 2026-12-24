"""Başvuru arşivi, işlem geçmişi ve kalıcı sonuç kartları."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock, patch

import discord
import pytest

from cogs.registration import Correction, Queue, Registration, ResultCard
from database.registration import Applications
from database.store import Denied, Store
from services.registration_cards import (
    STAGES,
    details_card,
    duration,
    history_card,
    queue_card,
    result_card,
)
from tests.test_registration import make_context

PROFILE = {
    "age": 24,
    "gender": "Erkek",
    "birthday": "01.02.2002",
    "favorite": "Nane",
}
SECRETS = ("01.02.2002", "Erkek", "GizliOyun", "GizliAd")


# Kayıt ayarı bulunan geçici veritabanını verir.
# Çağıran: pytest, adını parametre olarak alan testler, test_birthday_joins_calendar_on_approval.
# Kullandığı: database.store.Store.
@pytest.fixture
def store():
    db = Store(":memory:")
    db.setup(1, 8, 5)
    db.put(1, "registration", "100,101,102,103,7,2")
    yield db
    db.db.close()


# Başvuru kartının gönderimini ve düzenlenmesini izleyen sahte kayıt ortamını kurar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: tests.test_registration.make_context, cogs.registration.Registration.
@pytest.fixture
def world(store):
    """Kartların düzenlendiği kanalı izleyen kayıt modülü."""
    ctx, target = make_context(store)
    ctx.guild.name, ctx.guild.icon, ctx.guild_id = "Test", None, 1
    ctx.guild.get_member = lambda uid: None
    ctx.client.add_view = Mock()
    ctx.response = AsyncMock()
    ctx.followup = AsyncMock()
    ctx.edit_original_response = AsyncMock()
    ctx.delete_original_response = AsyncMock()
    target.edit, target.send = AsyncMock(), AsyncMock()
    target.display_name, ctx.user.display_name = "Deniz", "Yetkili"
    cog = Registration(ctx.client)
    ctx.client.get_cog = lambda name: cog
    message = Obj(edit=AsyncMock())
    channel = Obj(get_partial_message=Mock(return_value=message), send=AsyncMock())
    with (
        patch("cogs.registration.private_channel", return_value=channel),
        patch("cogs.registration.personal", new_callable=AsyncMock),
        patch("cogs.registration.color_log", new_callable=AsyncMock),
        patch("cogs.registration.apply_color", new_callable=AsyncMock, return_value=None) as color,
    ):
        yield Obj(ctx=ctx, target=target, cog=cog, message=message, channel=channel, color=color)


# Gizli bilgiler içeren örnek başvuru açıp mesajına bağlar.
# Çağıran: test_approved_card, test_failures_are_reported, test_role_failure_stays_open,
# test_rejected_left_and_withdrawn_cards ve 5 yer daha.
def apply(cog, user=12, message=42):
    row = cog.requests.submit(1, user, "GizliAd", "GizliOyun", **PROFILE)
    cog.requests.link(row, message)
    return cog.requests.open(1, row.id)


# Kartın bütün içeriğini aranabilir metne çevirir.
# Çağıran: test_old_database_upgrade, test_stage_cards.expect, test_approved_card,
# test_failures_are_reported ve 3 yer daha.
def text(embed):
    return str(embed.to_dict())


# Başvurunun geçmişindeki olay adlarını sırayla verir.
# Çağıran: test_history_and_privacy, test_role_failure_stays_open,
# test_steps_recheck_staff_access.run.
def names(requests, row):
    return [item.event for item in requests.events(requests.get(1, row.id))]


# Eski başvuruların yeni arşiv tablosu eklenince değişmeden kaldığını sınar.
# Kullandığı: database.registration.Applications, text, services.registration_cards.result_card,
# database.registration.Applications.archive, database.registration.Applications.outdated.
def test_old_database_upgrade(store):
    # Yayındaki şema ve sonuçlanmış bir başvuru. Yeni tablolar mevcut satırı değiştirmez.
    store.db.executescript("""
    CREATE TABLE applications(id INTEGER PRIMARY KEY,guild INTEGER,user INTEGER,alias TEXT,games TEXT,
    created INTEGER,state TEXT,reviewer INTEGER,reason TEXT DEFAULT '',message INTEGER,resolved INTEGER,
    age INTEGER,gender TEXT DEFAULT '',birthday TEXT DEFAULT '',favorite TEXT DEFAULT '');
    INSERT INTO applications VALUES(2,1,12,'','',1000,'approved',11,'',42,1300,NULL,'','','');
    """)
    before = store.db.execute("SELECT * FROM applications").fetchall()
    Applications(store)
    data = Applications(store)
    assert store.db.execute("SELECT * FROM applications").fetchall() == before
    row = data.get(1, 2)
    assert [(e.event, e.actor, e.created) for e in data.events(row)] == [
        ("submitted", 12, 1000),
        ("approved", 11, 1300),
    ]
    guild = Obj(id=1, name="Test", icon=None, get_member=lambda uid: None)
    card = text(result_card(guild, row, data.archive(row), data.events(row)))
    assert card.count("Kaydı yok") == 4 and "5 dakika" in card
    assert [r.id for r in data.outdated(1)] == [2] and not data.outdated(2)


# Başvuru geçmişinin adımları tuttuğunu ama kişisel yanıtları saklamadığını sınar.
# Kullandığı: database.registration.Applications, database.registration.Applications.revise,
# database.registration.Applications.annotate, database.store.Denied,
# database.registration.Applications.archive ve 1 yer daha.
def test_history_and_privacy(store):
    data = Applications(store)
    row = data.submit(1, 12, "GizliAd", "GizliOyun", **PROFILE)
    changed = data.revise(row, replace(row, birthday="02.02.2002", alias="Yeni"), 11)
    changed = data.revise(changed, replace(changed, favorite="Mavi"), 11)
    assert data.revise(changed, changed, 11) == changed
    data.annotate(changed, 11, "voice")
    with pytest.raises(Denied):
        data.annotate(changed, 11, "voice")
    data.annotate(changed, 11, "note", "Sesli teyit tamamlandı.")
    with pytest.raises(Denied):
        data.claim(changed, 11)
    started = data.archive(changed).claimed_at
    data.claim(changed, 13)
    assert data.archive(changed).claimed_by == 13 and data.archive(changed).claimed_at == started
    data.finish(changed, "approved", 13, nickname="", roles_added="5", roles_removed="")
    assert names(data, row) == [
        "submitted",
        "claimed",
        "edited",
        "color",
        "voice",
        "note",
        "transferred",
        "approved",
    ]
    stored = str(store.db.execute("SELECT * FROM application_events").fetchall())
    stored += str(store.db.execute("SELECT * FROM application_archive").fetchall())
    assert not any(value in stored for value in (*SECRETS, "02.02.2002", "Yeni"))
    assert "Kullanıcı adı, Doğum tarihi" in stored
    assert data.archive(row).color == "Mavi"
    for action in (
        lambda: data.claim(changed, 11),
        lambda: data.annotate(changed, 11, "note", "geç"),
    ):
        with pytest.raises(Denied):
            action()
    # Reddedilen ikinci karar geçmişe satır eklemez.
    with pytest.raises(Denied):
        data.finish(changed, "rejected", 11, "x")
    assert names(data, row)[-1] == "approved"
    with pytest.raises(Denied):
        data.get(2, row.id)


# Bekleme, inceleme ve düzeltme aşamalarının kart başlığını ve rengini doğrular.
# Kullandığı: database.registration.Applications, database.registration.Applications.annotate,
# database.registration.Applications.revise.
def test_stage_cards(store):
    data = Applications(store)
    guild = Obj(id=1, name="Test", icon=None, get_member=lambda uid: None)
    row = data.submit(1, 12, "GizliAd", "GizliOyun", **PROFILE)

    # Kartın verilen aşamayı gösterdiğini ve gizli yanıt içermediğini denetler.
    # Çağıran: test_stage_cards.
    # Kullandığı: services.registration_cards.queue_card,
    # database.registration.Applications.archive, text.
    def expect(stage):
        card = queue_card(guild, row, data.archive(row))
        assert STAGES[stage][1] in card.title and card.color.value == STAGES[stage][2]
        assert not any(value in text(card) for value in SECRETS)

    expect("pending")
    data.claim(row, 11)
    expect("claimed")
    data.annotate(row, 11, "correction", "Yaşını düzelt")
    expect("correction")
    data.revise(row, replace(row, age=25), 12)
    expect("claimed")
    assert len({color for _, _, color in STAGES.values()}) == len(STAGES)


# Başvurunun bekleme süresinin okunur Türkçe metne çevrildiğini sınar.
# Kullandığı: services.registration_cards.duration.
@pytest.mark.parametrize(
    "seconds,expected",
    [
        (-5, "1 dakikadan kısa"),
        (59, "1 dakikadan kısa"),
        (300, "5 dakika"),
        (90061, "1 gün 1 saat"),
    ],
)
def test_duration(seconds, expected):
    assert duration(seconds) == expected


# Onay kartının yetkiliyi, rolleri ve renk sonucunu gösterip kişisel yanıtları gizlediğini sınar.
# Kullandığı: apply, database.registration.Applications.annotate, text,
# database.registration.Applications.outdated, database.registration.Applications.archive ve 1 yer
# daha.
@pytest.mark.parametrize("blocker,label", [(None, "uygulandı"), (object(), "üstteki rol")])
def test_approved_card(world, blocker, label):
    world.color.return_value = blocker
    row = apply(world.cog)
    world.cog.requests.annotate(row, 11, "note", "Sesli teyit tamamlandı.")
    asyncio.run(world.cog.resolve(world.ctx, row.id, True, expected=row))
    world.message.edit.assert_awaited_once()
    sent = world.message.edit.await_args.kwargs
    card = text(sent["embed"])
    for value in ("Onaylandı", "Deniz", "Yetkili", "<@&5>", "<@&2>", "Nane", label, "Sesli teyit"):
        assert value in card
    assert not any(value in card for value in SECRETS[:3])
    assert sent["embed"].color.value == STAGES["approved"][2]
    assert [b.label for b in sent["view"].children] == [
        "Başvuru detayları",
        "İşlem geçmişi",
        "Üye profili",
    ]
    assert not world.cog.requests.outdated(1)
    # Başka bir kopya aynı kaydı yeniden başlatma sonrasında da okuyabilir.
    assert Applications(world.ctx.client.store).archive(row).nickname == "∮ GizliAd 24"


# Takma ad veya renk hatasının sonuç kartında belirtildiğini doğrular.
# Kullandığı: apply, text.
def test_failures_are_reported(world):
    failure = discord.Forbidden(Obj(status=403, reason="Forbidden"), "")
    world.target.edit.side_effect = failure
    world.color.side_effect = failure
    row = apply(world.cog)
    asyncio.run(world.cog.resolve(world.ctx, row.id, True))
    card = text(world.message.edit.await_args.kwargs["embed"])
    assert "Uygulanmadı" in card and "uygulanamadı" in card


# Rol verilemezse başvurunun açık kaldığını ve hatanın geçmişe yazıldığını sınar.
# Kullandığı: apply, database.store.Denied, names.
def test_role_failure_stays_open(world):
    world.target.add_roles.side_effect = discord.Forbidden(Obj(status=403, reason="x"), "")
    row = apply(world.cog)
    with pytest.raises(Denied):
        asyncio.run(world.cog.resolve(world.ctx, row.id, True))
    assert world.cog.requests.open(1, row.id) == row
    assert names(world.cog.requests, row) == ["submitted", "role_error"]
    world.message.edit.assert_not_awaited()


# Reddedilen ve sunucudan ayrılan üyenin başvuru kartının doğru kapandığını sınar.
# Kullandığı: apply, text, cogs.registration.Registration.on_member_remove, database.store.Denied.
def test_rejected_left_and_withdrawn_cards(world):
    row = apply(world.cog)
    asyncio.run(world.cog.resolve(world.ctx, row.id, False, "Yaşını düzelt"))
    card = text(world.message.edit.await_args.kwargs["embed"])
    assert "Reddeden" in card and "Yaşını düzelt" in card and "Verilen roller" not in card
    assert not any(value in card for value in SECRETS)

    row = apply(world.cog, 13, 43)
    member = Obj(id=13, guild=world.ctx.guild, display_name="Ayrılan")
    asyncio.run(world.cog.on_member_remove(member))
    card = text(world.message.edit.await_args.kwargs["embed"])
    assert "İptal edildi" in card and "Üye sunucudan ayrıldı" in card and "Ayrılan" in card

    # Üyenin ayrıldığı karar anında anlaşılırsa kart yine kapanır.
    row = apply(world.cog, 14, 44)
    fetch = world.ctx.guild.fetch_member
    world.ctx.guild.fetch_member = AsyncMock(
        side_effect=discord.NotFound(Obj(status=404, reason="x"), "")
    )
    with pytest.raises(Denied):
        asyncio.run(world.cog.resolve(world.ctx, row.id, True))
    assert f"#{row.id}" in world.message.edit.await_args.kwargs["embed"].title
    assert world.cog.requests.get(1, row.id).state == "left"
    world.ctx.guild.fetch_member = fetch


# Sonuç kartı düğmelerinin yeniden başlatmadan sonra çalıştığını ve yetkiyi yeniden denetlediğini
# sınar.
def test_result_buttons_survive_restart_and_check_access(world):
    # Detay ve geçmiş düğmelerini yetkili ve yetkisiz olarak kullanır.
    # Çağıran: test_result_buttons_survive_restart_and_check_access.
    # Kullandığı: cogs.registration.ResultCard, apply, text, database.store.Denied.
    async def run():
        views = [call.args[0] for call in world.ctx.client.add_view.call_args_list]
        assert any(isinstance(view, ResultCard) for view in views)
        assert all(view.is_persistent() for view in views) and ResultCard(12).is_persistent()
        row = apply(world.cog)
        await world.cog.resolve(world.ctx, row.id, True)
        world.ctx.message = Obj(id=42)
        view = ResultCard()
        for button, expected in ((view.details, "silinir"), (view.history, "İşlem geçmişi")):
            world.ctx.response.send_message.reset_mock()
            await button.callback(world.ctx)
            sent = world.ctx.response.send_message.await_args.kwargs
            assert sent["ephemeral"] and expected in text(sent["embed"])
            assert not any(value in text(sent["embed"]) for value in SECRETS[:3])
        world.ctx.user.get_role = lambda key: False
        world.ctx.response.send_message.reset_mock()
        for button in (view.details, view.history):
            with pytest.raises(Denied):
                await button.callback(world.ctx)
        world.ctx.response.send_message.assert_not_awaited()

    asyncio.run(run())


# Üstlenme, not ve düzeltme adımlarını ve üyenin yanıtını bir kez düzeltebildiğini sınar.
def test_staff_steps_and_member_correction(world):
    # Yetkili ve üyenin inceleme adımlarını sırayla uygular.
    # Çağıran: test_staff_steps_and_member_correction.
    # Kullandığı: apply, cogs.registration.Registration.show_review,
    # database.registration.Applications.archive, text, cogs.registration.Correction ve 3 yer daha.
    async def run():
        ctx, cog, requests = world.ctx, world.cog, world.cog.requests
        row = apply(cog)
        await cog.show_review(ctx, row)
        view = ctx.response.send_message.await_args.kwargs["view"]
        assert len(view.to_components()) == 4
        await view.step(ctx, "claim")
        assert view.claim.disabled and requests.archive(row).claimed_by == 11
        assert "İnceleniyor" in world.message.edit.await_args.kwargs["embed"].title
        await view.step(ctx, "voice")
        assert view.voice.disabled
        await view.step(ctx, "note", "Not metni")
        assert "Not metni" in text(view.card())
        world.target.send.side_effect = discord.Forbidden(Obj(status=403, reason="x"), "")
        await view.step(ctx, "correction", "Yaşını düzelt")
        ctx.followup.send.assert_awaited_once()
        assert "Düzeltme istendi" in world.message.edit.await_args.kwargs["embed"].title

        member = Obj(id=12, get_role=lambda key: False)
        mine = Obj(
            client=ctx.client, guild=ctx.guild, guild_id=1, user=member, response=AsyncMock()
        )
        with patch("cogs.registration.registration_roles", return_value=(Obj(id=5), None, None)):
            await cog.status(mine)
        sent = mine.response.send_message.await_args.kwargs
        assert isinstance(sent["view"], Correction) and "Yaşını düzelt" in text(sent["embed"])
        await sent["view"].correct.callback(mine)
        form = mine.response.send_modal.await_args.args[0]
        assert form.age.component.default == "24" and form.title == "Başvurunu düzelt"
        with pytest.raises(Denied):
            await sent["view"].save(mine, row)
        with pytest.raises(Denied):
            await sent["view"].save(ctx, row, age=25)
        await sent["view"].save(mine, row, age=25)
        assert requests.open(1, row.id).age == 25 and not requests.archive(row).correction
        # İstek kapandıktan sonra üye yanıtlarını tekrar değiştiremez, eski ekran da karar veremez.
        with pytest.raises(Denied):
            await sent["view"].save(mine, requests.open(1, row.id), age=26)
        with pytest.raises(Denied):
            await view.step(ctx, "note", "Eski ekran")
        with pytest.raises(Denied):
            await cog.resolve(ctx, row.id, True, expected=view.snapshot)

    asyncio.run(run())


# Ekran açıkken yetkisini kaybeden kişinin işlem yapamadığını doğrular.
def test_steps_recheck_staff_access(world):
    # Yetki rolünü kaldırıp bütün inceleme adımlarını dener.
    # Çağıran: test_steps_recheck_staff_access.
    # Kullandığı: apply, cogs.registration.Registration.show_review, database.store.Denied, names.
    async def run():
        row = apply(world.cog)
        await world.cog.show_review(world.ctx, row)
        view = world.ctx.response.send_message.await_args.kwargs["view"]
        world.ctx.user.get_role = lambda key: False
        for event in ("claim", "voice", "note", "correction"):
            with pytest.raises(Denied):
                await view.step(world.ctx, event, "metin")
        assert names(world.cog.requests, row) == ["submitted"]

    asyncio.run(run())


# Eski kart yenilemenin yalnızca kurucuya açıldığını ve başarısız kartı sonraya bıraktığını sınar.
def test_old_cards_need_owner(world):
    # Üç eski kartı başarılı, silinmiş ve izinsiz sonuçlarla yeniler.
    # Çağıran: test_old_cards_need_owner.
    # Kullandığı: apply, cogs.registration.Queue.old_cards, cogs.registration.Queue,
    # database.store.Denied, cogs.registration.RefreshCards.confirm ve 2 yer daha.
    async def run():
        cog, ctx, requests = world.cog, world.ctx, world.cog.requests
        for user in (12, 13, 14):
            requests.finish(apply(cog, user, user), "cancelled", user)
        assert Queue(cog, ctx.guild).old_cards not in Queue(cog, ctx.guild).children
        queue = Queue(cog, ctx.guild, owner=True)
        assert queue.old_cards in queue.children and "3" in queue.old_cards.label
        with patch("cogs.registration.personal", new_callable=AsyncMock) as sent:
            await queue.old_cards.callback(ctx)
        view = sent.await_args.kwargs["view"]
        with pytest.raises(Denied):
            await view.confirm.callback(ctx)
        world.message.edit.assert_not_awaited()
        missing = discord.NotFound(Obj(status=404, reason="x"), "")
        failed = discord.Forbidden(Obj(status=403, reason="x"), "")
        world.message.edit.side_effect = [None, missing, failed]
        assert await cog.refresh_archive(ctx.guild) == (1, 1, 1, 0)
        # Yalnızca başarısız kart yeniden denenir.
        assert len(requests.outdated(1)) == 1

    asyncio.run(run())


# Çok uzun başvuru geçmişinin Discord kart sınırına sığdığını sınar.
# Kullandığı: database.registration.Applications, database.registration.Applications.annotate,
# database.registration.Applications.revise, database.registration.Applications.archive,
# services.registration_cards.details_card ve 1 yer daha.
def test_card_limits(store):
    data = Applications(store)
    guild = Obj(id=1, name="T" * 100, icon=None, get_member=lambda uid: Obj(display_name="_" * 32))
    row = data.submit(1, 10**18, "GizliAd", "GizliOyun", **PROFILE)
    data.annotate(row, 10**18 + 1, "voice")
    for _ in range(30):
        data.annotate(row, 10**18 + 1, "note", "_" * 500)
        row = data.revise(row, replace(row, age=row.age + 1, alias=str(row.age)), 10**18 + 1)
    data.finish(row, "rejected", 10**18 + 1, "*" * 240)
    row = data.get(1, row.id)
    archive, events = data.archive(row), data.events(row)
    for card in (details_card(guild, row, archive, events), history_card(guild, row, events)):
        assert len(card) <= 6000 and len(card.description) <= 4096
        assert all(len(field.value) <= 1024 for field in card.fields)


# Doğum gününün yalnızca onaydan sonra ve yıl olmadan takvime eklendiğini doğrular.
# Kullandığı: apply, store.
def test_birthday_joins_calendar_on_approval(world):
    store = world.ctx.client.store
    row = apply(world.cog)
    asyncio.run(world.cog.resolve(world.ctx, row.id, False, "Eksik bilgi"))
    assert store.get(1, "birthday:12") is None
    # Yeniden başvuru bekleme süresini atla.
    with store.db:
        store.db.execute("UPDATE applications SET resolved=0 WHERE state='rejected'")
    row = apply(world.cog, message=43)
    asyncio.run(world.cog.resolve(world.ctx, row.id, True))
    # Yıl ve yaş saklanmaz. Kutlama yalnızca gün ve ayı okur.
    assert store.get(1, "birthday:12") == "02-01"
