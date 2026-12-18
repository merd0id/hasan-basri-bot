import logging

import discord

from core.audit import audit_event
from database.store import Denied


async def error(interaction, exc):
    cause = getattr(exc, "original", exc)
    if isinstance(cause, Denied):
        message = str(cause)
    elif isinstance(cause, discord.app_commands.CommandOnCooldown):
        message = f"Tekrar denemeden önce {int(cause.retry_after) + 1} saniye bekle."
    elif isinstance(cause, discord.HTTPException):
        message = (
            f"Discord hatası ({cause.code}). İşlem durumunu, izinleri ve rol sırasını kontrol et."
        )
    else:
        if interaction.guild_id in interaction.client.allowed and interaction.guild:
            await audit_event(
                interaction.client,
                interaction.guild,
                f"Komut hatası • {type(cause).__name__}",
                "bot",
            )
        logging.getLogger(__name__).error("Komut hatası", exc_info=cause)
        message = "İşlem doğrulanamadı. Tekrarlamadan önce geçmişi kontrol et."
    message = "⚠️  " + message
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)
