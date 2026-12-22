"""Komut hatalarını kullanıcı yanıtlarına dönüştürme."""

import logging
import time

import discord

from core.audit import audit_event
from core.screens import ERROR, personal
from core.theme import ORANGE, RED
from database.store import Denied


async def error(interaction, exc):
    """Beklenen hataları kullanıcıya bildir ve beklenmeyenleri işle."""
    cause = getattr(exc, "original", exc)
    if isinstance(cause, Denied):
        message = str(cause)
    elif isinstance(cause, discord.app_commands.CommandOnCooldown):
        message = f"Tekrar denemeden önce {int(cause.retry_after) + 1} saniye bekle."
    elif isinstance(cause, discord.Forbidden):
        message = "Botun kanal erişimini ve rol sırasını kontrol et. Kurucu /panel denetim:True ile eksikleri görebilir."
    elif isinstance(cause, discord.HTTPException):
        message = (
            f"Discord hatası ({cause.code}). İşlem durumunu, izinleri ve rol sırasını kontrol et."
        )
    else:
        if interaction.guild_id in interaction.client.allowed and interaction.guild:
            if hasattr(interaction.client, "panel_errors"):
                interaction.client.panel_errors.append(
                    (interaction.guild_id, int(time.time()), type(cause).__name__)
                )
            await audit_event(
                interaction.client,
                interaction.guild,
                f"Komut hatası • {type(cause).__name__}",
                "bot",
            )
        logging.getLogger(__name__).error("Komut hatası", exc_info=cause)
        message = "İşlem doğrulanamadı. Tekrarlamadan önce geçmişi kontrol et."
    title = "İşlem doğrulanamadı"
    if isinstance(cause, Denied):
        title = "İşlem yapılamadı"
    elif isinstance(cause, discord.app_commands.CommandOnCooldown):
        title = "Biraz bekle"
    elif isinstance(cause, discord.HTTPException):
        title = "Discord yanıtı"
    waiting = isinstance(cause, discord.app_commands.CommandOnCooldown)
    card = discord.Embed(
        title=("⏳  " if waiting else "❌  ") + title,
        description=message,
        color=ORANGE if waiting else RED,
    )
    await personal(
        interaction,
        embed=card,
        seconds=ERROR,
        mode="followup" if interaction.response.is_done() else "send",
    )
