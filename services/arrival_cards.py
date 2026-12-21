"""Sunucuya giriş ve çıkış için özel kanal kartları."""

import asyncio
import logging
from io import BytesIO

import discord
from PIL import Image, ImageDraw, ImageOps

from core.audit import usable
from services.cards import font


def arrival_png(name, server, count, avatar, leaving):
    accent = "#FFAA87" if leaving else "#6EF0D3"
    edge = (99, 44, 73) if leaving else (43, 62, 117)
    image = Image.new("RGB", (900, 280))
    draw = ImageDraw.Draw(image)
    for x in range(900):
        draw.line(
            (x, 0, x, 280),
            tuple(
                int(a + (b - a) * (x / 899) ** 2) for a, b in zip((20, 22, 42), edge, strict=True)
            ),
        )
    for r in range(126, 401, 35):
        draw.ellipse(
            (750 - r, 140 - r, 750 + r, 140 + r), outline="#78485E" if leaving else "#434E81"
        )
    for x, y in [(597, 54), (839, 227), (869, 33), (611, 218)]:
        draw.polygon(
            [
                (x - 6, y),
                (x - 1, y - 2),
                (x, y - 8),
                (x + 2, y - 2),
                (x + 6, y),
                (x + 1, y + 2),
                (x, y + 8),
                (x - 2, y + 2),
            ],
            fill=accent,
        )
    draw.ellipse((650, 40, 850, 240), fill="#191B30", outline=accent, width=5)
    draw.text((750, 140), name[:1].upper(), font=font(66), anchor="mm", fill=accent)
    if avatar:
        try:
            with Image.open(BytesIO(avatar)) as src:
                face = ImageOps.fit(src.convert("RGB"), (180, 180))
            mask = Image.new("L", face.size)
            ImageDraw.Draw(mask).ellipse((0, 0, 179, 179), fill=255)
            image.paste(face, (660, 50), mask)
        except (OSError, ValueError):
            pass

    def fit(value, size):
        f = font(size)
        while value and draw.textlength(value + "…", font=f) > 535:
            value = value[:-1]
        return value

    draw.text((46, 39), "GÖRÜŞMEK ÜZERE" if leaving else "HOŞ GELDİN", font=font(21), fill=accent)
    for value, y, size in [(name, 85, 46), (server, 152, 25)]:
        short = fit(value, size)
        draw.text((44, y), short + ("…" if short != value else ""), font=font(size), fill="white")
    draw.text(
        (46, 211),
        ("Sunucudan ayrıldı" if leaving else "Sunucuya katıldı")
        + (f"   •   {count} üye" if count is not None else ""),
        font=font(19, False),
        fill="#CDD3EE",
    )
    out = BytesIO()
    image.save(out, "PNG")
    out.seek(0)
    return out


async def post_arrival(bot, g, user, leaving=False):
    key = bot.store.get(g.id, "arrival_cards")
    if not key:
        return
    channel = g.get_channel(int(key))
    if not usable(channel, g, bot.store) or not channel.permissions_for(g.me).attach_files:
        return
    try:
        try:
            avatar = await asyncio.wait_for(
                user.display_avatar.replace(size=256, format="png").read(), 4
            )
        except (discord.HTTPException, TimeoutError):
            avatar = None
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
