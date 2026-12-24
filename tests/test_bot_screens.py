"""Bot ekranlarında bulunan hataların geri gelmediğini sınar."""

import asyncio
import time
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import discord
import pytest

from cogs.arcade import Wardrobe, inventory_card
from cogs.casino import Table
from cogs.controls import Controls
from cogs.events import Events
from cogs.hub import Hub, Panel
from cogs.lobby import card as lobby_card
from cogs.lobby import change
from cogs.registration import Queue, Withdraw
from cogs.registration_setup import PublishView
from core.bot import create_bot
from core.screens import MENU, Screens, personal, screen_modal
from core.ui import whole
from database.registration import Applications
from database.store import Denied, Store
from tests.test_registration_setup import interaction as setup  # noqa: F401


# Her sınama için ayrı ve boş bir veri deposu açar.
@pytest.fixture
def store(tmp_path):
    data = Store(tmp_path / "bot.sqlite3")
    yield data
    data.db.close()


# Ekran testlerinin ortak sahte etkileşimini kurar.
# Çağıran: bu dosyadaki sınamalar.
def interaction(client, mid=11, user=10):
    return Obj(
        client=client,
        guild=Obj(id=1, owner_id=10, get_member=lambda _: None, icon=None, name="Test"),
        guild_id=1,
        channel_id=17,
        user=Obj(id=user, get_role=lambda _: None),
        command=None,
        extras={},
        type=discord.InteractionType.component,
        message=None,
        response=Obj(
            send_message=AsyncMock(return_value=Obj(message_id=mid)),
            edit_message=AsyncMock(),
            defer=AsyncMock(),
            is_done=lambda: False,
        ),
        edit_original_response=AsyncMock(return_value=Obj(id=mid)),
        delete_original_response=AsyncMock(),
        followup=Obj(send=AsyncMock(), delete_message=AsyncMock()),
        data={},
    )


# Bot tutarları noktalı yazdığı için üyenin aynı biçimi kullanabildiğini sınar.
@pytest.mark.parametrize(
    "text,value",
    [
        ("1000", 1000),
        (" 1.000 ", 1000),
        ("1.000.000", 1000000),
        ("10 000", 10000),
        ("0", 0),
        ("1.5", None),
        ("1,5", None),
        ("-5", None),
        ("²", None),
        ("", None),
        ("9" * 13, None),
    ],
)
def test_whole_numbers(text, value):
    assert whole(text) == value


# Tek oyuncusu ayrılan ilanın kartında Discord'un reddedeceği boş alan kalmadığını sınar.
def test_empty_lobby_card():
    state = {
        "game": "Valorant",
        "mode": "Serbest",
        "size": 5,
        "players": [10],
        "ready": [],
        "end": int(time.time()),
    }
    change(state, 10, "leave")
    assert all(field.value for field in lobby_card(state, True).fields)


# Kendi yakalayıcısı olmayan ekranda hatanın üyeye yazıldığını, olanın değişmediğini sınar.
def test_screen_errors_reach_member():
    # Çağıran: test_screen_errors_reach_member.
    async def run():
        i = interaction(Obj(allowed={1}))
        view = discord.ui.View()
        await personal(i, view=view, seconds=MENU)
        modal = screen_modal(view, discord.ui.Modal(title="Form"))
        for target, args in ((view, (i, Denied("Neden"), None)), (modal, (i, Denied("Neden")))):
            i.response.send_message.reset_mock()
            await target.on_error(*args)
            assert "Neden" in i.response.send_message.await_args.kwargs["embed"].description

        # Kendi yakalayıcısını tanımlayan ekran.
        class Own(discord.ui.View):
            on_error = AsyncMock()

        own = Own()
        await personal(i, view=own, seconds=MENU)
        assert own.on_error is Own.on_error

    asyncio.run(run())


# Yönetim panelinde sonuç vermeyecek düğmelerin kapalı durduğunu sınar.
def test_panel_disables_dead_buttons(store):
    # Çağıran: test_panel_disables_dead_buttons.
    async def run():
        i = interaction(create_bot(store, {1}))
        view = Panel()
        view.card(i)
        assert view.preview.disabled and view.reset.disabled
        view.key = "draw"
        view.card(i)
        assert not view.preview.disabled and view.reset.disabled
        store.put(1, "module:draw", 0)
        view.card(i)
        assert not view.reset.disabled

    asyncio.run(run())


# Kayıt raporunda iç durum adı ve boş etiket görünmediğini sınar.
def test_registration_report_is_readable(store):
    # Çağıran: test_registration_report_is_readable.
    async def run():
        data = Applications(store)
        data.finish(data.submit(1, 12, "Oyuncu", ""), "approved", 11)
        data.submit(1, 13, "Diğer", "")
        i = interaction(Obj(store=store, allowed={1}))
        with (
            patch("cogs.hub.access"),
            patch("cogs.hub.module", return_value=store),
            patch("cogs.hub.reply", new_callable=AsyncMock) as reply,
        ):
            await Hub.report.callback(None, i, Obj(id=12))
            assert "🟢 Onaylandı • <@11>" in reply.await_args.args[2]
            await Hub.report.callback(None, i, Obj(id=13))
            text = reply.await_args.args[2]
            assert "İncelemede" in text and "pending" not in text and "None" not in text

    asyncio.run(run())


# Tahmin istemeyen oyunlarda düğmenin iç hamle adını göstermediğini sınar.
def test_replay_label(store):
    # Çağıran: test_replay_label.
    async def run():
        for kind, pick, shown in (("slot", "oyna", False), ("para", "yazı", True)):
            view = Table(5, kind, replay=pick, funds=100)
            label = next(x.label for x in view.children if "Tekrar" in (x.label or ""))
            assert label.endswith(f"· {pick}") is shown

    asyncio.run(run())


# Seçimden sonra envanter kartının ve menüdeki işaretin güncellendiğini sınar.
def test_wardrobe_shows_current_choice(store):
    # Çağıran: test_wardrobe_shows_current_choice.
    async def run():
        i = interaction(Obj(store=store, allowed={1}))
        i.data = {"custom_id": "theme", "values": ["orman"]}
        with (
            patch("cogs.arcade.policy_allows", return_value=True),
            patch("cogs.arcade.module", return_value=store),
        ):
            assert "gece" in inventory_card(i).description
            await Wardrobe(i).apply(i)
        sent = i.response.edit_message.await_args.kwargs
        assert "orman" in sent["embed"].description
        theme = next(x for x in sent["view"].children if getattr(x, "custom_id", "") == "theme")
        assert [o.value for o in theme.options if o.default] == ["orman"]

    asyncio.run(run())


# Kayıt masasının ad gösterdiğini ve yenilenince eski sayacın yeni sayfayı silmediğini sınar.
def test_queue_is_a_screen(store):
    # Çağıran: test_queue_is_a_screen.
    async def run():
        data = Applications(store)
        data.submit(1, 12, "Oyuncu", "")
        cog = Obj(requests=data)
        i = interaction(Obj(store=store, allowed={1}))
        i.guild.get_member = lambda uid: Obj(display_name="Ayşe")
        first = Queue(cog, i.guild)
        menu = next(x for x in first.children if isinstance(x, discord.ui.Select))
        assert "Ayşe" in menu.options[0].label
        await personal(i, embed=first.embed, view=first, seconds=MENU)
        i.message = Obj(id=11)
        with patch("cogs.registration.module", return_value=cog):
            await first.refresh.callback(i)
        fresh = i.response.edit_message.await_args.kwargs["view"]
        assert fresh is not first and first.is_finished() and not fresh.is_finished()
        assert Screens.for_interaction(i).messages[11].view is fresh
        i.followup.delete_message.assert_not_awaited()
        i.delete_original_response.assert_not_awaited()

    asyncio.run(run())


# Süresi dolan başvuru ekranında basınca yanıt vermeyen düğme kalmadığını sınar.
def test_withdraw_timeout_clears_buttons():
    # Çağıran: test_withdraw_timeout_clears_buttons.
    async def run():
        i = interaction(Obj())
        await Withdraw(1, i).on_timeout()
        sent = i.edit_original_response.await_args.kwargs
        assert sent["view"] is None and "/kayıt" in sent["content"]

    asyncio.run(run())


# Kurulum bitince sihirbazın yerine gelen yayımlama düğmesinin silinmediğini sınar.
def test_wizard_result_stays_open(setup, monkeypatch):  # noqa: F811
    monkeypatch.setattr("cogs.registration_setup.audit_event", AsyncMock())

    # Çağıran: test_wizard_result_stays_open.
    async def run():
        i = setup
        i.response.send_message.return_value = Obj(message_id=11)
        i.edit_original_response.return_value = Obj(id=11)
        i.followup = Obj(delete_message=AsyncMock(), send=AsyncMock())
        i.delete_original_response = AsyncMock()
        await Controls.setup_registration.callback(Controls(), i)
        wizard = i.response.send_message.await_args.kwargs["view"]
        i.message = Obj(id=11)
        await wizard.run.callback(i)
        view = i.edit_original_response.await_args.kwargs["view"]
        assert isinstance(view, PublishView) and not view.is_finished()
        assert Screens.for_interaction(i).messages[11].view is view
        i.followup.delete_message.assert_not_awaited()
        i.delete_original_response.assert_not_awaited()

    asyncio.run(run())


# Kategori rolü silinmişken gelen mesajın ilk yanıt kaydını bozmadığını sınar.
def test_missing_category_role_keeps_first_reply(store):
    store.put(1, "staff:Diğer", 99)
    with store.db:
        store.db.execute("INSERT INTO tickets VALUES(1,17,12,'Diğer',NULL,9999999999,0)")
        store.db.execute("INSERT INTO hb_support(guild,channel,opened) VALUES(1,17,1)")
    guild = Obj(id=1, get_role=lambda _: None)
    author = Obj(id=11, bot=False, get_role=lambda _: None)
    message = Obj(guild=guild, author=author, channel=Obj(id=17))
    cog = Obj(bot=Obj(allowed={1}, store=store), db=store.db)
    with patch("cogs.events.staff_level", return_value=True):
        asyncio.run(Events.on_message(cog, message))
    assert store.db.execute("SELECT first_reply FROM hb_support").fetchone()[0]
