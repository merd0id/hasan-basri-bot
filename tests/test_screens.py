import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest
from discord.ui.view import ViewStore

from core.screens import ERROR, INFO, MENU, SETTINGS, SUCCESS, Screens, personal


# Seçilen kişi, sunucu ve komut için sahte etkileşim üretir.
# Çağıran: test_replacement_scope_and_manual_close.run, test_busy_callback_and_followup.run,
# test_view_activity_renews_timeout.run, test_edit_and_active_game.run.
def interaction(bot, mid, user=1, guild=1, command="yardım"):
    return Obj(
        client=bot,
        guild_id=guild,
        user=Obj(id=user),
        command=Obj(qualified_name=command),
        type=discord.InteractionType.application_command,
        response=Obj(
            send_message=AsyncMock(return_value=Obj(message_id=mid)),
            defer=AsyncMock(),
            edit_message=AsyncMock(),
        ),
        edit_original_response=AsyncMock(return_value=Obj(id=mid)),
        delete_original_response=AsyncMock(),
        followup=Obj(
            send=AsyncMock(return_value=Obj(id=mid, delete=AsyncMock())), delete_message=AsyncMock()
        ),
        message=None,
        data={},
    )


# Yeni kişisel ekranın yalnızca aynı kişinin aynı komuttaki eskisini kapattığını sınar.
def test_replacement_scope_and_manual_close():
    # Farklı kişi ve komutların ekranlarını açar, birini yenileyip kapatır.
    # Çağıran: test_replacement_scope_and_manual_close.
    # Kullandığı: interaction, core.screens.personal, core.screens.Screens.for_interaction,
    # core.screens.Screens.
    async def run():
        bot = Obj()
        first = interaction(bot, 11)
        others = [
            interaction(bot, 12, user=2),
            interaction(bot, 13, guild=2),
            interaction(bot, 14, command="panel"),
        ]
        for i in [first, *others]:
            await personal(i, seconds=MENU)
        new = interaction(bot, 15)
        new.response.send_message.side_effect = OSError()
        with pytest.raises(OSError):
            await personal(new)
        first.delete_original_response.assert_not_awaited()
        new.response.send_message.side_effect = None
        await personal(new, seconds=MENU)
        first.delete_original_response.assert_awaited_once()
        for other in others:
            other.delete_original_response.assert_not_awaited()
        view = new.response.send_message.await_args.kwargs["view"]
        button = view.children[-1]
        assert button.label == "Kapat" and view.timeout == 300
        await button.callback(others[0])
        assert not view.is_finished()
        await button.callback(new)
        await view.on_timeout()
        new.delete_original_response.assert_awaited_once()
        assert len(Screens.for_interaction(new).messages) == 3

    asyncio.run(run())


# İşlem sürerken süresi dolan ekranın iş bitene kadar silinmediğini sınar.
def test_busy_callback_and_followup():
    # Süre dolumunu düğme çalışırken ve ek mesajda tetikler.
    # Çağıran: test_busy_callback_and_followup.
    # Kullandığı: interaction, core.screens.personal, core.screens.Screens.for_interaction,
    # core.screens.Screens.
    async def run():
        i = interaction(Obj(), 51)
        view = discord.ui.View()
        button = discord.ui.Button(label="Başlat")
        view.add_item(button)

        # Düğme işi sürerken ekranın süre dolma olayını çağırır.
        # Çağıran: test_busy_callback_and_followup.run.
        async def action(click):
            await view.on_timeout()
            assert not view.is_finished()
            click.followup.delete_message.assert_not_awaited()

        button.callback = action
        await personal(i, view=view, seconds=SETTINGS)
        i.message = Obj(id=51)
        await button.callback(i)
        i.followup.delete_message.assert_awaited_once_with(51)
        assert view.is_finished()
        result = await personal(i, mode="followup", seconds=ERROR)
        await i.followup.send.await_args.kwargs["view"].on_timeout()
        result.delete.assert_awaited_once()
        assert not Screens.for_interaction(i).messages

    asyncio.run(run())


# Ekrandaki düğmeye basmanın kapanma süresini yenilediğini doğrular.
def test_view_activity_renews_timeout():
    # Süre dolmadan düğmeye basıp ekranın yeni sürede kapandığını bekler.
    # Çağıran: test_view_activity_renews_timeout.
    # Kullandığı: interaction, core.screens.personal.
    async def run():
        i = interaction(Obj(), 20)
        button = discord.ui.Button(label="Yenile")
        button.callback = AsyncMock()
        view = discord.ui.View().add_item(button)
        await personal(i, view=view, seconds=0.4)
        store = ViewStore(None)
        store.add_view(view, 20)
        i.message = Obj(id=20)
        await asyncio.sleep(0.25)
        store.dispatch_view(2, button.custom_id, i)
        await asyncio.sleep(0.22)
        button.callback.__wrapped__.assert_awaited_once()
        assert not view.is_finished()
        await asyncio.wait_for(view.wait(), 1)
        await asyncio.sleep(0)
        i.followup.delete_message.assert_awaited_once_with(20)

    asyncio.run(run())


# Süren oyunun genel ekran süresiyle kapatılmadığını ve kendi süresini koruduğunu sınar.
def test_edit_and_active_game():
    # Menüyü düzenler ve yerine etkin oyun ekranı koyar.
    # Çağıran: test_edit_and_active_game.
    # Kullandığı: interaction, core.screens.personal, core.screens.Screens.for_interaction,
    # core.screens.Screens.
    async def run():
        assert (SUCCESS, ERROR, INFO, MENU, SETTINGS) == (30, 60, 120, 300, 600)
        i = interaction(Obj(), 71, command="casino")
        await personal(i, seconds=MENU)
        original = i.response.send_message.await_args.kwargs["view"]
        i.message = Obj(id=71)
        i.type = discord.InteractionType.component
        await personal(i, mode="edit", seconds=MENU)
        updated = i.response.edit_message.await_args.kwargs["view"]
        assert original.is_finished() and not updated.is_finished()
        active = discord.ui.View(timeout=900)
        await personal(i, mode="original", view=active, seconds=0)
        assert updated.is_finished() and not active.children and active.timeout == 900
        assert not Screens.for_interaction(i).commands
        i.delete_original_response.assert_not_awaited()

    asyncio.run(run())
