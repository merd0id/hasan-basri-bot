import logging

import discord


def card(title, body):
    return discord.Embed(title=title, description=body, color=0x7453D8).set_footer(
        text="Hasan Basri"
    )


def target_label(member):
    return f"{member.mention} ({member.id})"


async def reply(interaction, title, body):
    send = (
        interaction.followup.send
        if interaction.response.is_done()
        else interaction.response.send_message
    )
    await send(embed=card(title, body), ephemeral=True)


async def audit_event(bot, guild, text):
    channel = guild.get_channel(int(bot.store.get(guild.id, "log", 0)))
    if not channel or channel.permissions_for(guild.default_role).view_channel:
        return
    try:
        await channel.send(embed=card("Sunucu kaydı", text[:3900]))
    except discord.HTTPException:
        logging.getLogger(__name__).warning("Kayıt kanalına erişilemiyor: %s", guild.id)


class Confirmation(discord.ui.View):
    def __init__(self, actor):
        super().__init__(timeout=35)
        self.actor = actor
        self.accepted = False

    async def interaction_check(self, interaction):
        return interaction.user.id == self.actor

    @discord.ui.button(label="Onayla", style=discord.ButtonStyle.danger)
    async def accept(self, interaction, button):
        await interaction.response.edit_message(
            content="Onay alındı. Sonuç ayrı bir yanıtta gösterilecek.", view=None
        )
        self.accepted = True
        self.stop()

    @discord.ui.button(label="Vazgeç")
    async def cancel(self, interaction, button):
        await interaction.response.edit_message(content="İşlem iptal edildi.", view=None)
        self.stop()


async def confirm(interaction, text):
    view = Confirmation(interaction.user.id)
    await interaction.response.send_message(
        "İşlemi onaylıyor musun?\n" + text, view=view, ephemeral=True
    )
    if await view.wait():
        await interaction.edit_original_response(content="Onay süresi doldu.", view=None)
    return view.accepted
