import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from cogs.registration import ApplicationPreview


def test_color_selection_acknowledges_and_refreshes():
    async def run():
        for values, expected in [(["Nane"], "Nane"), ([], None)]:
            view = SimpleNamespace(color=None, refresh=Mock(), card=Mock())
            interaction = SimpleNamespace(
                response=SimpleNamespace(defer=AsyncMock()),
                edit_original_response=AsyncMock(),
            )
            await ApplicationPreview.pick.callback(
                view, interaction, SimpleNamespace(values=values)
            )
            assert view.color == expected
            interaction.response.defer.assert_awaited_once()
            view.refresh.assert_called_once()
            interaction.edit_original_response.assert_awaited_once_with(
                embed=view.card.return_value, view=view
            )

    asyncio.run(run())


def test_preview_timeout_removes_controls():
    async def run():
        interaction = SimpleNamespace(edit_original_response=AsyncMock())
        view = SimpleNamespace(preview_interaction=interaction)
        await ApplicationPreview.on_timeout(view)
        interaction.edit_original_response.assert_awaited_once()
        assert interaction.edit_original_response.call_args.kwargs["view"] is None

    asyncio.run(run())
