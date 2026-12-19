"""Üyelerin yalnızca botun oluşturduğu, yetkisiz renk rollerini değiştirmesini sağla."""

from functools import lru_cache
from io import BytesIO

import discord
from PIL import Image, ImageDraw

from database.store import Denied
from services.cards import font
from services.registration import registration_roles

PALETTE = {
    "Mercan": 0xFF665E,
    "Kehribar": 0xFFAF38,
    "Limon": 0xF5D94B,
    "Zümrüt": 0x25C982,
    "Turkuaz": 0x24C9D2,
    "Mavi": 0x529BFF,
    "Mor": 0xAD80FA,
    "Pembe": 0xF77CB5,
    "Bordo": 0x992442,
    "Yakut": 0xEC174B,
    "Şeftali": 0xFFAB91,
    "Bakır": 0xB86E41,
    "Altın": 0xFFD700,
    "Adaçayı": 0xA9C9A4,
    "Nane": 0x74F9C4,
    "Orman": 0x18844B,
    "Buz": 0xB6E8FF,
    "Okyanus": 0x007EAE,
    "Lacivert": 0x4056A1,
    "Lavanta": 0xC7B4FF,
    "Fuşya": 0xEB30C0,
    "Gül": 0xFB7185,
    "Gümüş": 0xACB6C7,
    "İnci": 0xFFF6EA,
}


@lru_cache(maxsize=1)
def palette_png():
    """Menü sırasındaki gerçek rol renklerini bir kez çiz."""
    image = Image.new("RGB", (900, 760), "#161623")
    draw = ImageDraw.Draw(image)
    for index, (name, rgb) in enumerate(PALETTE.items()):
        x = 12 + 292 * (index % 3)
        y = 12 + 92 * (index // 3)
        code = f"#{rgb:06X}"
        draw.rounded_rectangle((x, y, x + 282, y + 82), 16, fill="#252539")
        draw.rounded_rectangle((x + 12, y + 12, x + 70, y + 70), 14, fill=code)
        draw.text((x + 86, y + 10), name, font=font(27), fill="#FAFAFF")
        draw.text((x + 87, y + 46), code, font=font(21, False), fill="#BDBDD4")
    data = BytesIO()
    image.save(data, "PNG")
    return data.getvalue()


def options():
    return [
        discord.SelectOption(label=name, emoji=icon, description=f"#{PALETTE[name]:06X}")
        for name, icon in zip(
            PALETTE, "🔴🟠🟡🟢🩵🔵🟣🩷🍷💎🍑🟤🌟🌿🍃🌲🧊🌊🌌🪻🌺🌹🩶⚪", strict=True
        )
    ]


def validate(guild, role, staff, member):
    # Renk rolüne sonradan kanal izni tanımlanmışsa kendi kendine rol vermeyi durdur.
    if (
        role.managed
        or role.is_default()
        or role >= staff
        or role.id == member.id
        or role.permissions.value
        or any(not ch.overwrites_for(role).is_empty() for ch in guild.channels)
    ):
        raise Denied("Renk rolü yetki veya hiyerarşi denetiminden geçmedi.")


async def apply_color(cog, guild, user_id, choice):
    if choice not in PALETTE and choice != "Varsayılan":
        raise Denied("Listeden bir renk seç.")
    async with cog.registry.locks[guild.id, "palette"]:
        store = cog.bot.store
        if store.get(guild.id, "registration"):
            member, visitor, staff = registration_roles(cog.bot, guild)
        else:
            # Kayıt paneli olmayan sunucularda /kurulum rolleri sınırı belirler.
            ids = store.roles(guild.id)
            if not ids:
                raise Denied("Sunucu sahibi /kurulum ile Üye ve Moderatör rollerini tanımlamalı.")
            staff, member = map(guild.get_role, ids)
            visitor = None
            if not (
                staff
                and member
                and not member.is_default()
                and not member.managed
                and guild.me.guild_permissions.manage_roles
                and guild.me.top_role > staff > member
            ):
                raise Denied(
                    "Rolleri Yönet iznini ve Hasan Basri > Moderatör > Üye sırasını kontrol et."
                )
        user = await guild.fetch_member(user_id)
        if user.bot or (not user.get_role(member.id) and user_id != guild.owner_id):
            raise Denied("Önce üyeliğini tamamla.")
        old = []
        selected = None
        for name in PALETTE:
            key = "palette:" + name
            rid = int(store.get(guild.id, key, 0))
            role = guild.get_role(rid)
            if role and (name == choice or user.get_role(role.id)):
                validate(guild, role, staff, member)
                if visitor and role.id == visitor.id:
                    raise Denied("Ziyaretçi rolü renk olamaz.")
                if name == choice:
                    selected = role
                else:
                    old.append(role)
        if choice in PALETTE and not selected:
            selected = await guild.create_role(
                name="🎨 " + choice,
                colour=discord.Colour(PALETTE[choice]),
                permissions=discord.Permissions.none(),
                reason="Üyelik rengi",
            )
            store.put(guild.id, "palette:" + choice, selected.id)
            if member.colour.value:
                await selected.edit(
                    position=member.position + 1, reason="Renk rolünü Üye üzerinde göster"
                )
        if selected and not user.get_role(selected.id):
            await user.add_roles(selected, reason="Üye renk tercihi")
        if old:
            await user.remove_roles(*old, reason="Önceki renk tercihini kaldır")
