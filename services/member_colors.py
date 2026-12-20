"""Üyelerin yalnızca botun oluşturduğu, yetkisiz renk rollerini değiştirmesini sağla."""

import json
import re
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


def custom_colors(store, gid):
    return json.loads(store.get(gid, "custom_colors", "{}"))


def add_color(store, gid, name, code):
    name = name.strip()
    if not re.fullmatch(r"[^\W_][\w -]{0,15}", name) or not name[0].isalpha():
        raise Denied("Renk adı harfle başlamalı ve en fazla 16 karakter olmalı.")
    if not re.fullmatch(r"#?[a-fA-F0-9]{6}", code.strip()):
        raise Denied("Altı haneli bir HEX kodu gir. Örneğin #FFAF38")
    rgb = int(code.strip().lstrip("#"), 16)
    custom = custom_colors(store, gid)
    all_colors = PALETTE | custom
    if name.casefold() in {n.casefold() for n in (*all_colors, "Varsayılan")}:
        raise Denied("Bu isim kullanılıyor.")
    if not rgb or rgb in all_colors.values():
        raise Denied("Bu renk zaten var veya Discord varsayılanı. Siyah için #010101 kullan.")
    if len(custom) >= 24:
        raise Denied("Palet dolu (48 renk).")
    custom[name] = rgb
    store.put(gid, "custom_colors", json.dumps(custom))


@lru_cache(maxsize=8)
def palette_png(items=()):
    """Menü sırasındaki gerçek rol renklerini bir kez çiz."""
    items = items or tuple(PALETTE.items())
    image = Image.new("RGB", (900, 24 + 92 * ((len(items) + 2) // 3)), "#161623")
    draw = ImageDraw.Draw(image)
    for index, (name, rgb) in enumerate(items):
        x = 12 + 292 * (index % 3)
        y = 12 + 92 * (index // 3)
        code = f"#{rgb:06X}"
        draw.rounded_rectangle((x, y, x + 282, y + 82), 16, fill="#252539")
        draw.rounded_rectangle((x + 12, y + 12, x + 70, y + 70), 14, fill=code)
        size = 27
        while size > 10 and font(size).getlength(name) > 188:
            size -= 1
        draw.text((x + 86, y + 10), name, font=font(size), fill="#FAFAFF")
        draw.text((x + 87, y + 46), code, font=font(21, False), fill="#BDBDD4")
    data = BytesIO()
    image.save(data, "PNG")
    return data.getvalue()


def swatch(rgb):
    # Discord menüsünde gerçek HEX simgesi yok. En yakın örneği renk değerinden seç.
    samples = {
        0xFFAB91: "🍑",
        0xFFD700: "🟡",
        0xA9C9A4: "🌿",
        0xB6E8FF: "🧊",
        0x007EAE: "🌊",
        0xC7B4FF: "🪻",
        0xEB30C0: "🌺",
        0xFB7185: "🌹",
        0xE53935: "🔴",
        0xFF9900: "🟠",
        0xFFE040: "🟡",
        0x29B65A: "🟢",
        0x3380EA: "🔵",
        0xA45AE0: "🟣",
        0x905330: "🟤",
        0xFFFFFF: "⚪",
        0x161616: "⚫",
        0xFF78B7: "🩷",
        0x68DBEF: "🩵",
        0xB5BAC5: "🩶",
        0x992442: "🍷",
        0xEC174B: "❤️",
        0x74F9C4: "🍃",
        0x4056A1: "💙",
        0x18844B: "🌲",
    }

    def distance(value):
        return sum((((rgb >> n) & 255) - ((value >> n) & 255)) ** 2 for n in (16, 8, 0))

    return samples[min(samples, key=distance)]


def options(colors=None):
    return [
        discord.SelectOption(label=n, emoji=swatch(v), description=f"#{v:06X}")
        for n, v in (PALETTE if colors is None else colors).items()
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
    async with cog.registry.locks[guild.id, "palette"]:
        colors = PALETTE | custom_colors(cog.bot.store, guild.id)
        if choice not in colors and choice != "Varsayılan":
            raise Denied("Listeden bir renk seç.")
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
        for name in colors:
            key = "palette:" + name
            rid = int(store.get(guild.id, key, 0))
            role = guild.get_role(rid)
            if role and (name == choice or user.get_role(role.id)):
                validate(guild, role, staff, member)
                if visitor and role.id == visitor.id:
                    raise Denied("Kayıtsız rolü renk olamaz.")
                if name == choice:
                    selected = role
                else:
                    old.append(role)
        if choice in colors and not selected:
            selected = await guild.create_role(
                name="🎨 " + choice,
                colour=discord.Colour(colors[choice]),
                permissions=discord.Permissions.none(),
                reason="Üyelik rengi",
            )
            store.put(guild.id, "palette:" + choice, selected.id)
        # Paylaşılan bir rolün üyeyi moderatörlerin üzerine taşımasına izin verme.
        # Üstteki renkli rolleri yalnızca güvenli aralıkta geç.
        blocker = None
        if selected:
            others = [
                r for r in user.roles if r not in old and r.id != selected.id and r.colour.value
            ]
            blocker = max((r for r in others if r >= staff), default=None)
            top = max((r for r in others if r < staff), default=None)
            if top and top > selected:
                # Aşağıdan yukarı taşırken hedefteki rol bir sıra aşağı kayar.
                await selected.edit(position=top.position, reason="İsim rengini görünür yap")
        if selected and not user.get_role(selected.id):
            await user.add_roles(selected, reason="Üye renk tercihi")
        if old:
            await user.remove_roles(*old, reason="Önceki renk tercihini kaldır")
        return blocker


async def manage_color(bot, g, actor, data):
    """Yalnızca açıkça seçilen palet rolünü yönet. Toplu silme yapma."""
    name = data.get("name")
    op = data.get("operation")
    code = data.get("code", "")
    store = bot.store
    if not isinstance(name, str) or not isinstance(code, str):
        raise Denied("Renk adı ve kodunu kontrol et.")
    async with bot.get_cog("Registration").registry.locks[g.id, "palette"]:
        if actor != g.owner_id or g.id not in bot.allowed:
            raise Denied("Yalnızca kurucu renkleri yönetebilir.")
        if op == "add":
            add_color(store, g.id, name, code)
            return
        custom = custom_colors(store, g.id)
        if name not in custom and not (op == "clean" and name in PALETTE):
            raise Denied("Paleti yenile.")
        key = "palette:" + name
        rid = store.get(g.id, key)
        role = g.get_role(int(rid)) if rid else None
        if role:
            ids = store.roles(g.id)
            if not ids or not all(map(g.get_role, ids)):
                raise Denied("Önce /kurulum rollerini denetle.")
            staff, member = map(g.get_role, ids)
            if store.get(g.id, "registration"):
                member, _, staff = registration_roles(bot, g)
            validate(g, role, staff, member)
            if role.name != "🎨 " + name or not role.is_assignable() or role.id in ids:
                raise Denied("Rol bot tarafından güvenle yönetilemiyor.")
        if op == "edit":
            if not re.fullmatch("#[0-9a-fA-F]{6}", code):
                raise Denied("Geçerli HEX rengi seç.")
            rgb = int(code[1:], 16)
            if not rgb or rgb in (PALETTE | custom).values():
                raise Denied("Farklı bir renk seç.")
            if role:
                await role.edit(colour=discord.Colour(rgb), reason="Kurucu palet değişikliği")
            custom[name] = rgb
        elif op in ("delete", "clean"):
            if role:
                if not g.chunked or role.members:
                    raise Denied("Üyesi olan veya boşluğu doğrulanamayan rol silinemez.")
                await role.delete(reason="Kurucu boş renk temizliği")
            store.put(g.id, key, None)
            if op == "delete":
                del custom[name]
        else:
            raise Denied("İşlem tanınmadı.")
        store.put(g.id, "custom_colors", json.dumps(custom))


def name_preview(name, rgb):
    """Kişisel önizlemeyi ortak palet önbelleğinin dışında üret."""
    image = Image.new("RGB", (840, 138), "#202127")
    draw = ImageDraw.Draw(image)
    draw.ellipse((24, 26, 110, 112), fill=f"#{rgb:06X}")
    draw.text((134, 21), name[:32], font=font(34), fill=f"#{rgb:06X}")
    draw.text((134, 74), "Bugün hangi oyuna giriyoruz?", font=font(26, False), fill="#DDDDE3")
    data = BytesIO()
    image.save(data, "PNG")
    return data.getvalue()
