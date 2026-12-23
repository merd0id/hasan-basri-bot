"""Üyenin kayıt sırasında gördüğü ekranlar ve yetkili hatırlatması."""

import asyncio
import time
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock, patch

import discord
import pytest

from cogs.registration import (
    ApplicationForm,
    ApplicationPreview,
    Correction,
    PartyForm,
    QuickStart,
    Registration,
    RetryForm,
    RolePicker,
)
from database.registration import Applications
from database.store import Denied, Store
from services.registration import remind


# Kayıt modülünü, sunucuyu ve istenen üyenin etkileşimini hazır verir.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, cogs.registration.Registration.
@pytest.fixture
def world():
    store = Store(":memory:")
    store.setup(1, 8, 5)
    store.put(1, "registration", "100,101,102,103,7,2")
    cogs = {}
    bot = Obj(store=store, allowed={1}, add_view=lambda view: None, get_cog=cogs.get)
    cogs["Registration"] = cog = Registration(bot)
    roles = {20: Obj(id=20, name="Valorant"), 5: Obj(id=5, name="Üye", mention="<@&5>")}
    guild = Obj(id=1, owner_id=10, name="Test", icon=None, get_role=roles.get)

    # Verilen üye adına sahte Discord etkileşimi üretir.
    # Çağıran: world.
    def interaction(uid=12):
        return Obj(
            client=bot,
            guild=guild,
            guild_id=1,
            channel_id=100,
            user=Obj(id=uid, display_name="Ali", get_role=lambda key: None),
            response=AsyncMock(is_done=Mock(return_value=False)),
            followup=AsyncMock(),
            edit_original_response=AsyncMock(),
        )

    yield Obj(store=store, bot=bot, cog=cog, cogs=cogs, guild=guild, i=interaction)
    store.db.close()


# Form alanlarına Discord'un gönderimde yazdığı değerleri yerleştirir.
# Çağıran: test_invalid_form_reopens_with_answers.run, test_preview_edit_keeps_color.run,
# test_invalid_correction_reopens_with_answers.run, test_quick_start_for_members.run.
def fill(form, **values):
    """Discord'un form gönderiminde yazdığı değerleri taklit et."""
    for key, value in values.items():
        component = getattr(form, key).component
        if isinstance(component, discord.ui.Select):
            component._values = value
        else:
            component._value = value


BAD = {
    "alias": "Basri",
    "age": "yirmi",
    "gender": ["Erkek"],
    "games": ["Rust", "CS2"],
    "birthday": "",
}


# Menüde önceden seçili gelen değerleri verir.
# Çağıran: test_invalid_form_reopens_with_answers.run.
def chosen(select):
    return {option.value for option in select.options if option.default}


# Hatalı başvurunun üyenin yanıtları silinmeden yeniden açıldığını sınar.
def test_invalid_form_reopens_with_answers(world):
    # Formu iki kez hatalı, sonra doğru yaşla gönderir.
    # Çağıran: test_invalid_form_reopens_with_answers.
    # Kullandığı: cogs.registration.ApplicationForm, fill, cogs.registration.RetryForm,
    # cogs.registration.RetryForm.fix, chosen ve 1 yer daha.
    async def run():
        first = world.i()
        form = ApplicationForm()
        fill(form, **BAD)
        await form.on_submit(first)
        sent = first.response.send_message.await_args.kwargs
        retry = sent["view"]
        assert isinstance(retry, RetryForm) and "1 ile 120" in sent["embed"].description

        assert not await retry.interaction_check(world.i(99))
        again = world.i()
        await retry.fix.callback(again)
        form = again.response.send_modal.await_args.args[0]
        assert form.alias.component.default == "Basri" and form.age.component.default == "yirmi"
        assert chosen(form.games.component) == {"Rust", "CS2"}
        assert chosen(form.gender.component) == {"Erkek"}

        # İkinci hatada da aynı mesaj yenilenir, yanıtlar korunur.
        fill(form, **BAD | {"age": "0"})
        third = world.i()
        await form.on_submit(third)
        assert retry.is_finished()
        retry = third.response.edit_message.await_args.kwargs["view"]
        await retry.fix.callback(third)
        form = third.response.send_modal.await_args.args[0]
        fill(form, **BAD | {"age": "24"})
        last = world.i()
        await form.on_submit(last)
        last.response.send_message.assert_not_awaited()
        preview = last.response.edit_message.await_args.kwargs["view"]
        assert isinstance(preview, ApplicationPreview) and retry.is_finished()
        assert preview.data == {
            "alias": "Basri",
            "age": 24,
            "gender": "Erkek",
            "games": "Rust, CS2",
            "birthday": "",
        }
        # Boş form önceki üyenin yanıtlarını taşımaz.
        assert not chosen(ApplicationForm().games.component)

    asyncio.run(run())


# Başvuru önizlemede düzenlenince seçilen rengin korunduğunu doğrular.
def test_preview_edit_keeps_color(world):
    # Rengi seçilmiş önizlemede yaşı değiştirir.
    # Çağıran: test_preview_edit_keeps_color.
    # Kullandığı: cogs.registration.ApplicationPreview, fill.
    async def run():
        preview = ApplicationPreview(world.i(), "Basri", 24, "Erkek", "Rust", "")
        preview.color = "Mavi"
        i = world.i()
        await preview.edit.callback(i)
        form = i.response.send_modal.await_args.args[0]
        assert form.age.component.default == "24"
        fill(form, **BAD | {"age": "25"})
        await form.on_submit(i)
        fresh = i.response.edit_message.await_args.kwargs["view"]
        assert fresh.color == "Mavi" and fresh.data["age"] == 25 and preview.is_finished()

    asyncio.run(run())


# Yetkilinin istediği düzeltmenin de hatada yanıtları koruduğunu sınar.
def test_invalid_correction_reopens_with_answers(world):
    # Düzeltme formunu önce hatalı, sonra doğru yaşla gönderir.
    # Çağıran: test_invalid_correction_reopens_with_answers.
    # Kullandığı: database.registration.Applications.annotate, cogs.registration.Correction,
    # cogs.registration.Correction.correct, fill, cogs.registration.RetryForm.fix.
    async def run():
        requests = world.cog.requests
        row = requests.submit(1, 12, "Basri", "Rust", age=24, gender="Erkek")
        requests.annotate(row, 11, "correction", "Yaşını düzelt")
        i = world.i()
        view = Correction(world.cog, row)
        await view.correct.callback(i)
        form = i.response.send_modal.await_args.args[0]
        fill(form, **BAD)
        await form.on_submit(i)
        retry = i.response.edit_message.await_args.kwargs["view"]
        await retry.fix.callback(i)
        form = i.response.send_modal.await_args.args[0]
        assert form.age.component.default == "yirmi" and form.title == "Başvurunu düzelt"
        fill(form, **BAD | {"age": "30"})
        await form.on_submit(i)
        assert requests.open(1, row.id).age == 30 and retry.is_finished()

    asyncio.run(run())


# Üyenin sıradaki yerini ve olağan bekleme süresini gördüğünü, yetkilinin kimliğini görmediğini
# sınar.
# Kullandığı: database.registration.Applications.typical.
def test_status_shows_progress(world):
    requests = world.cog.requests
    for uid in range(100, 103):
        row = requests.submit(1, uid, "Eski", "")
        requests.finish(row, "approved", 11)
        if uid < 102:
            assert requests.typical(1) is None
    with world.store.db as db:
        db.execute("UPDATE applications SET created=resolved-7200")
    requests.submit(1, 50, "Önceki", "")
    requests.submit(2, 51, "Başka sunucu", "")
    row = requests.submit(1, 12, "Basri", "")
    assert requests.typical(1) == 7200 and requests.typical(2) is None
    text = world.cog.progress(row)
    assert "**2**" in text and "2 saat" in text and "henüz kimse" in text
    requests.claim(row, 11)
    text = world.cog.progress(row)
    assert "inceliyor" in text and "11" not in text


# Geciken başvuru hatırlatmasının bir kez gittiğini, düzeltme bekleyeni saymadığını sınar.
# Kullandığı: database.registration.Applications.annotate,
# database.registration.Applications.revise, database.registration.Applications.overdue.
def test_reminder_is_sent_once(world):
    requests = world.cog.requests
    late = requests.submit(1, 12, "Basri", "")
    waiting = requests.submit(1, 13, "Düzeltme", "")
    requests.annotate(waiting, 11, "correction", "Yaşını düzelt")
    with world.store.db as db:
        db.execute("UPDATE applications SET created=created-7200")
    requests.submit(1, 14, "Yeni", "")
    channel = Obj(id=101, send=AsyncMock())

    # Hatırlatmayı kapalı, acil durumda, izinsiz ve açıkken çalıştırır.
    # Çağıran: test_reminder_is_sent_once.
    # Kullandığı: services.registration.remind.
    async def run():
        with patch("services.registration.private_channel", return_value=channel):
            await remind(world.bot, world.guild)
            channel.send.assert_not_awaited()
            world.store.put(1, "registration_reminder", 2)
            for key, value in (("emergency", "1"), ("module:registration", "0")):
                world.store.put(1, key, value)
                await remind(world.bot, world.guild)
                channel.send.assert_not_awaited()
                world.store.put(1, key, None)

            channel.send.side_effect = discord.Forbidden(Obj(status=403, reason="x"), "")
            await remind(world.bot, world.guild)
            channel.send.side_effect = None
            await remind(world.bot, world.guild)
            await remind(world.bot, world.guild)
        assert channel.send.await_count == 2
        sent = channel.send.await_args.kwargs
        assert sent["allowed_mentions"].to_dict()["roles"] == [7]
        assert f"#{late.id}" in sent["embed"].description
        assert f"#{waiting.id}" not in sent["embed"].description

    asyncio.run(run())
    # Düzeltme gelince bekleme süresi baştan başlar.
    requests.revise(requests.open(1, waiting.id), Obj(**vars(waiting) | {"age": 20}), 13)
    assert not requests.overdue(1, 2)
    with patch("database.registration.time.time", return_value=time.time() + 7300):
        assert waiting.id in [row.id for row in requests.overdue(1, 2)]


# Onaylı üyeye yalnızca kullanabileceği hızlı başlangıç düğmelerinin gösterildiğini sınar.
def test_quick_start_for_members(world):
    # Renk, oyun rolü ve ekip bulma kısayollarını farklı ayarlarla dener.
    # Çağıran: test_quick_start_for_members.
    # Kullandığı: cogs.registration.QuickStart, database.store.Denied, cogs.registration.PartyForm,
    # cogs.registration.RolePicker, fill.
    async def run():
        store, i = world.store, world.i()
        i.user.get_role = lambda key: key == 5
        labels = lambda view: {getattr(item, "label", None) for item in view.children}
        assert labels(QuickStart(i)) == {"Renk seç", "Ekip bul"}
        store.put(1, "role:20", "1")
        store.put(1, "role:21", "1")  # Silinmiş rol listeye girmez.
        assert "Oyun rolü al" in labels(QuickStart(i))
        store.put(1, "policy:oyuncuara", "[0, 999]")
        assert "Ekip bul" not in labels(QuickStart(i))
        with pytest.raises(Denied):
            await PartyForm().on_submit(i)
        store.put(1, "policy:oyuncuara", None)

        member = world.guild.get_role(5)
        with patch("cogs.registration.registration_roles", return_value=(member, None, None)):
            await world.cog.status(i)
        sent = i.response.send_message.await_args.kwargs
        assert isinstance(sent["view"], QuickStart) and sent["ephemeral"]

        world.cogs["Community"] = Obj(toggle=Obj(callback=AsyncMock()))
        picker = RolePicker(i.user, [world.guild.get_role(20)])
        picker.pick._values = ["20"]
        await picker.pick.callback(i)
        assert world.cogs["Community"].toggle.callback.await_args.args[2].id == 20
        store.put(1, "role:20", None)
        with pytest.raises(Denied):
            await picker.pick.callback(i)

        world.cogs["Lobbies"] = Obj(publish=AsyncMock())
        form = PartyForm()
        fill(form, game="Valorant", size="1", mode="Serbest")
        with pytest.raises(Denied):
            await form.on_submit(i)
        fill(form, size="5")
        await form.on_submit(i)
        world.cogs["Lobbies"].publish.assert_awaited_once_with(i, "Valorant", 5, "Serbest")

    asyncio.run(run())


# Kapanan başvurunun bekleme sırasından düştüğünü doğrular.
# Kullandığı: database.registration.Applications.
def test_position_ignores_closed(world):
    requests = Applications(world.store)
    first, second = (requests.submit(1, uid, "Ali", "") for uid in (30, 31))
    assert requests.position(second) == 2
    requests.finish(first, "cancelled", 30)
    assert requests.position(second) == 1
