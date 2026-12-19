"""Etkileşim yanıtları ve onay düğmeleri."""

import discord

from core.presentation import command_card


def target_label(member):
    """Üye etiketini Discord kimliğiyle birlikte göster."""
    return f"{member.mention} ({member.id})"


async def reply(interaction, title, body):
    """Etkileşimin durumuna uygun yanıtı gönder."""
    send = (
        interaction.followup.send
        if interaction.response.is_done()
        else interaction.response.send_message
    )
    await send(embed=command_card(interaction, title, body), ephemeral=True)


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
        await interaction.response.edit_message(
            content="Onay alındı. Sonuç ayrı bir yanıtta gösterilecek.", view=None
        )
        self.accepted = True
        self.stop()

    @discord.ui.button(label="Vazgeç", emoji="↩️")
    async def cancel(self, interaction, button):
        """İptal seçimini kaydet."""
        await interaction.response.edit_message(content="İşlem iptal edildi.", view=None)
        self.stop()


async def confirm(interaction, text):
    """Kullanıcının kararını veya zaman aşımını bekle."""
    view = Confirmation(interaction.user.id)
    await interaction.response.send_message(
        "İşlemi onaylıyor musun?\n" + text, view=view, ephemeral=True
    )
    if await view.wait():
        await interaction.edit_original_response(content="Onay süresi doldu.", view=None)
    return view.accepted
