"""Etkileşim yanıtları ve onay düğmeleri."""

import asyncio
import logging
import time

import aiohttp
import discord

from core.presentation import command_card
from core.screens import CONFIRMED, ERROR, SUCCESS, personal
from core.theme import ORANGE


def target_label(member):
    """Üye etiketini Discord kimliğiyle birlikte göster."""
    return f"{member.mention} ({member.id})"


async def reply(interaction, title, body, *, seconds=None):
    """Etkileşimin durumuna uygun yanıtı gönder."""
    await personal(
        interaction,
        mode="followup" if interaction.response.is_done() else "send",
        embed=command_card(interaction, title, body),
        seconds=seconds,
    )


# Çalışan geri sayımların referansını tut, yoksa Python görevi erken silebilir.
COUNTDOWNS = set()


def remaining(seconds, precise=True):
    """Kalan süreyi saat, dakika ve istenirse saniye olarak yaz."""
    minutes, sec = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    if not precise:
        return f"{hours} saat {minutes:02} dakika" if hours or minutes else "1 dakikadan az"
    return f"{hours} saat {minutes:02} dakika {sec:02} saniye"


async def countdown(interaction, title, body, until, command):
    """Açık kaldığı bir dakika boyunca kalan süreyi canlı göster."""

    def card():
        left = until - time.time()
        text = f"⏳ **{remaining(left)}**" if left > 0 else "✅ **Hazır!**"
        return command_card(
            interaction,
            title,
            f"{body}\n{text}\n\n<t:{until}:f> itibarıyla **/{command}** yazabilirsin.",
        )

    view = discord.ui.View(timeout=ERROR)
    await personal(interaction, embed=card(), view=view, seconds=ERROR)

    async def tick():
        while not view.is_finished():
            await asyncio.sleep(1)
            if view.is_finished():
                return
            try:
                await interaction.edit_original_response(embed=card())
            except discord.NotFound:
                return
            except (discord.HTTPException, aiohttp.ClientError, OSError):
                # Kesin tarih kartta yazılı. Sayaç dursa da bilgi eksilmez.
                logging.getLogger(__name__).warning("Geri sayım yenilenemedi.", exc_info=True)
                return
            if time.time() >= until:
                return

    task = asyncio.create_task(tick())
    COUNTDOWNS.add(task)
    task.add_done_callback(COUNTDOWNS.discard)


class Confirmation(discord.ui.View):
    def __init__(self, actor):
        """Kararı yalnızca actor kimliğine bağla ve 35 saniye bekle."""
        super().__init__(timeout=35)
        self.actor = actor
        self.accepted = False

    async def interaction_check(self, interaction):
        """Yalnızca onay istenen hesabın düğmeye basmasına izin ver."""
        return interaction.user.id == self.actor

    @discord.ui.button(label="Onayla", emoji="✅", style=discord.ButtonStyle.danger)
    async def accept(self, interaction, button):
        """Onay seçimini kaydet."""
        await personal(
            interaction,
            mode="edit",
            embed=None,
            seconds=SUCCESS,
            content="✅ Onayın alındı.",
        )
        self.accepted = True
        self.stop()

    @discord.ui.button(label="Vazgeç", emoji="↩️")
    async def cancel(self, interaction, button):
        """İptal seçimini kaydet."""
        await personal(
            interaction, mode="edit", embed=None, content="İşlem iptal edildi.", seconds=SUCCESS
        )
        self.stop()


async def confirm(interaction, text):
    """Kullanıcının kararını veya zaman aşımını bekle."""
    from core.panel_actor import PanelInteraction

    if isinstance(interaction, PanelInteraction):
        # Web panelinde onay, istek gönderilmeden önce tarayıcıda alınır.
        return True
    view = Confirmation(interaction.user.id)
    await interaction.response.send_message(
        embed=discord.Embed(
            title="⚠️  İşlemi onaylıyor musun?", description=text, color=ORANGE
        ).set_footer(text="35 saniye içinde onaylamazsan işlem iptal edilir."),
        view=view,
        ephemeral=True,
    )
    if await view.wait():
        await personal(
            interaction, mode="original", embed=None, content="Onay süresi doldu.", seconds=ERROR
        )
    elif view.accepted and hasattr(interaction, "extras"):
        interaction.extras[CONFIRMED] = True
    return view.accepted
