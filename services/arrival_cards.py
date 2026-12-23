"""Sunucuya giriş ve çıkış için özel kanal kartları."""

import asyncio
import logging

import discord

from core.audit import usable
from services.avatars import member_photo
from services.social_cards import arrival_png


# Ayarlanan kanala üyenin adı ve fotoğrafıyla giriş ya da çıkış resmi gönderir. Ayar veya izin
# yoksa sessizce çıkar; kart hatası üyelik akışını durdurmaz.
# Çağıran: cogs.safety.Safety.on_member_join, cogs.safety.Safety.on_raw_member_remove.
# Kullandığı: core.audit.usable, services.avatars.member_photo, services.social_cards.arrival_png.
async def post_arrival(bot, g, user, leaving=False):
    key = bot.store.get(g.id, "arrival_cards")
    if not key:
        return
    channel = g.get_channel(int(key))
    if not usable(channel, g, bot.store) or not channel.permissions_for(g.me).attach_files:
        return
    try:
        avatar = await member_photo(user, 256)
        image = await asyncio.to_thread(
            arrival_png, user.display_name, g.name, g.member_count, avatar, leaving
        )
        await channel.send(
            content=f"<@{user.id}> · {'Ayrıldı' if leaving else 'Katıldı'}",
            allowed_mentions=discord.AllowedMentions.none(),
            file=discord.File(image, filename="ayrilis.png" if leaving else "katilim.png"),
        )
    except Exception:
        logging.getLogger(__name__).exception("Üye kartı gönderilemedi")
