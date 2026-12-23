import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from cogs.registration import ApplicationPreview, ColorForm


# Renk sayfasının tek seçimi veya seçimsiz başvuruyu doğru gönderdiğini sınar.
def test_color_page_submits_single_choice():
    # Renk formunu seçimli ve seçimsiz olarak gönderir.
    # Çağıran: test_color_page_submits_single_choice.
    # Kullandığı: cogs.registration.ColorForm.on_submit, cogs.registration.ColorForm.
    async def run():
        for values, expected in [(["Nane"], "Nane"), ([], None)]:
            submit = AsyncMock()
            preview = SimpleNamespace(color="x", data={"alias": "Ali"}, stop=Mock())
            form = SimpleNamespace(
                preview=preview,
                picker=SimpleNamespace(component=SimpleNamespace(values=values)),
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


# Menü dolunca özel renklerin öne alındığını ve seçili rengin kaybolmadığını doğrular.
# Kullandığı: cogs.registration.form_colors.
def test_color_page_lists_custom_colors_first_when_full():
    from cogs.registration import PALETTE, form_colors

    extra = {f"Özel {n}": n for n in range(10)}
    colors = form_colors(extra, chosen=list(PALETTE)[-1])
    assert len(colors) == 25
    assert list(colors)[:10] == list(extra)
    assert list(PALETTE)[-1] in colors
    assert len(form_colors({"Tek": 1})) == len(PALETTE) + 1


# Süresi dolan önizlemenin çalışmayan düğme bırakmadığını sınar.
def test_preview_timeout_removes_controls():
    # Önizlemenin süre dolma olayını çağırır.
    # Çağıran: test_preview_timeout_removes_controls.
    # Kullandığı: cogs.registration.ApplicationPreview.on_timeout,
    # cogs.registration.ApplicationPreview.
    async def run():
        interaction = SimpleNamespace(edit_original_response=AsyncMock())
        view = SimpleNamespace(preview_interaction=interaction)
        await ApplicationPreview.on_timeout(view)
        interaction.edit_original_response.assert_awaited_once()
        assert interaction.edit_original_response.call_args.kwargs["view"] is None

    asyncio.run(run())
