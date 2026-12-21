import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from cogs.registration import ApplicationPreview, ColorForm
from database.store import Denied


def test_color_page_submits_single_choice():
    async def run():
        for values, expected in [([[], ["Nane"]], "Nane"), ([[], []], None)]:
            submit = AsyncMock()
            preview = SimpleNamespace(color="x", data={"alias": "Ali"}, stop=Mock())
            form = SimpleNamespace(
                preview=preview,
                pickers=[SimpleNamespace(component=SimpleNamespace(values=v)) for v in values],
            )
            interaction = SimpleNamespace(
                response=SimpleNamespace(defer=AsyncMock()),
                client=SimpleNamespace(store=None),
                guild_id=1,
            )
            with (
                patch("cogs.registration.custom_colors", return_value={}),
                patch("cogs.registration.module", return_value=SimpleNamespace(submit=submit)),
            ):
                await ColorForm.on_submit(form, interaction)
            submit.assert_awaited_once_with(interaction, color=expected, alias="Ali")
            assert preview.color == expected
            preview.stop.assert_called_once()

    asyncio.run(run())


def test_color_page_rejects_two_choices():
    form = SimpleNamespace(
        pickers=[SimpleNamespace(component=SimpleNamespace(values=["Nane"]))] * 2
    )
    with pytest.raises(Denied):
        asyncio.run(ColorForm.on_submit(form, SimpleNamespace()))


def test_preview_timeout_removes_controls():
    async def run():
        interaction = SimpleNamespace(edit_original_response=AsyncMock())
        view = SimpleNamespace(preview_interaction=interaction)
        await ApplicationPreview.on_timeout(view)
        interaction.edit_original_response.assert_awaited_once()
        assert interaction.edit_original_response.call_args.kwargs["view"] is None

    asyncio.run(run())
