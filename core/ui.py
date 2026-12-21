"""Etkileşim yanıtları ve onay düğmeleri."""

import discord

from core.presentation import command_card
from core.screens import ERROR, SUCCESS, personal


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
            content="Onay alındı. Sonuç ayrı bir yanıtta gösterilecek.",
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
    view = Confirmation(interaction.user.id)
    await interaction.response.send_message(
        embed=discord.Embed(
            title="⚠️  İşlemi onaylıyor musun?", description=text, color=0xFFB547
        ).set_footer(text="35 saniye içinde onaylamazsan işlem iptal edilir."),
        view=view,
        ephemeral=True,
    )
    if await view.wait():
        await personal(
            interaction, mode="original", embed=None, content="Onay süresi doldu.", seconds=ERROR
        )
    return view.accepted
