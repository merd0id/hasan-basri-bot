"""Statü rollerinin renk temaları, geçişli renkler ve seviye renkleri."""

import asyncio
import json
import re

import discord

from database.store import Denied
from services import club

THEMES = {
    "canli": ("Canlı", club.COLORS),
    "pastel": (
        "Pastel",
        {
            "streamer": 0xC9B1FF,
            "creator": 0xEDB7FF,
            "partner": 0xA9D4FF,
            "designer": 0xFFBFD9,
            "dev": 0xA6E8D2,
            "honor": 0xFFE2A0,
            "guest": 0xC8D0DA,
            "veteran": 0xE3BF9B,
            "active": 0xB5E5B0,
            "champion": 0xFFCB94,
            "monthly": 0xFFF1B3,
            "live": 0xFF9DA6,
        },
    ),
    "neon": (
        "Neon",
        {
            "streamer": 0xB026FF,
            "creator": 0xFF2BF1,
            "partner": 0x00C2FF,
            "designer": 0xFF3D9A,
            "dev": 0x00FFC6,
            "honor": 0xFFD300,
            "guest": 0x8FA3BF,
            "veteran": 0xFF8A3D,
            "active": 0x39FF14,
            "champion": 0xFF7A00,
            "monthly": 0xF6FF33,
            "live": 0xFF1744,
        },
    ),
}
# Temada geçiş istenirse bu iki rol ikinci rengini aynı temadaki komşu rolden alır.
BLENDS = {"partner": "creator", "honor": "champion"}
LEVELS = {
    "bronz": ("Bronz", 0xCD7F32, None),
    "gumus": ("Gümüş", 0xC0C7D1, None),
    "altin": ("Altın", 0xF5B921, None),
    "elmas": ("Elmas", 0x7DE3FF, 0xB9A7FF),
}
DEFAULTS = [5, 10, 20, 35]


# Discord geçişli rengi yalnızca bu özelliği açılmış sunucuda kabul eder.
# Çağıran: paint, overview.
def gradients(g):
    return "ENHANCED_ROLE_COLORS" in g.features


# Panelden gelen HEX kodunu sayıya çevirir. Boş metin renksiz anlamına gelir.
# Çağıran: style, restyle, services.shop.add.
# Kullandığı: database.store.Denied.
def parse(code):
    if not isinstance(code, str) or not re.fullmatch("(#[0-9a-fA-F]{6})?", code):
        raise Denied("Geçerli bir HEX rengi seç.")
    # Discord 0 değerini renksiz sayar, siyah için en yakın tonu kullan.
    return (int(code[1:], 16) or 1) if code else 0


# Rol oluşturma ve düzenleme isteğinin renk alanlarını hazırlar. Desteklenmeyen geçişi Discord'a
# göndermeden reddeder.
# Çağıran: style, apply, set_levels, services.shop.add.
# Kullandığı: gradients, database.store.Denied.
def paint(g, first, second=0):
    """Ana ve isteğe bağlı ikinci rengi Discord alanlarına çevir."""
    if second and not first:
        raise Denied("Geçişli renk için önce ana rengi seç.")
    if second and not gradients(g):
        raise Denied(
            "Geçişli renk bu sunucuda açık değil. Discord bunu takviye düzeyine göre açar."
        )
    # discord.py, secondary_colour=None değerini yok sayar. Eski geçiş color yazımıyla silinir.
    return {
        "colour": discord.Colour(first),
        "secondary_color": discord.Colour(second) if second else None,
        "tertiary_color": None,
    }


# Rolün iki rengini panelin kullandığı HEX metinleriyle verir.
# Çağıran: looks, overview, style, apply, services.panel_history.systems_read.
def hexes(role):
    second = role.secondary_colour
    return [
        f"#{role.colour.value:06x}" if role.colour.value else "",
        f"#{second.value:06x}" if second else "",
    ]


# Açılmış statü rollerinin renklerini okur. Tema geri alınırken bu kayıt kullanılır.
# Çağıran: services.panel_history.systems_read.
# Kullandığı: services.club.role_for, hexes.
def looks(store, g):
    return {code: hexes(r) for code in club.COLORS if (r := club.role_for(store, g, code))}


# Discord'un rol güncellemesini önbelleğe yazmasını kısa süre bekler. Beklenmezse panel eski rengi
# gösterir ve değişiklik geri alınamaz.
# Çağıran: style, apply.
async def settle(g, rid, wanted):
    for _ in range(30):
        role = g.get_role(rid)
        if role and [*hexes(role), role.hoist] == wanted:
            return
        await asyncio.sleep(0.1)


# Tek statü rolünün rengini, geçişini ve ayrı gösterimini değiştirir.
# Çağıran: services.systems_panel.update.
# Kullandığı: parse, paint, settle, services.club.check, database.store.Denied.
async def style(store, g, code, color, hoist, second=""):
    """Statü rolünün rengini ve üye listesinde ayrı gösterilmesini ayarla."""
    if code not in club.COLORS:
        raise Denied("Yalnızca statü rollerine renk verilebilir.")
    fields = paint(g, parse(color), parse(second))
    async with club.locks[g.id]:
        role = club.role_for(store, g, code)
        club.check(store, g, role, code)
        await role.edit(**fields, hoist=hoist, reason="Hasan Basri • Rol görünümü")
        await settle(g, role.id, [color.lower(), second.lower(), hoist])


# Seçilen temanın her statüye vereceği iki rengi hazırlar.
# Çağıran: services.systems_panel.update.
# Kullandığı: gradients, database.store.Denied.
def themed(g, key, blend):
    """Temayı {rol kodu: [ana renk, ikinci renk]} sözlüğüne çevir."""
    if not isinstance(key, str) or key not in THEMES:
        raise Denied("Listeden bir tema seç.")
    if blend and not gradients(g):
        raise Denied("Geçişli renk bu sunucuda açık değil.")
    tones = THEMES[key][1]
    return {
        code: [f"#{rgb:06x}", f"#{tones[BLENDS[code]]:06x}" if blend and code in BLENDS else ""]
        for code, rgb in tones.items()
    }


# Açılmış statü rollerini verilen renklere boyar. Yarıda hata çıkarsa boyananları eski rengine
# döndürür, karışık tema bırakmaz.
# Çağıran: services.systems_panel.update.
# Kullandığı: parse, paint, hexes, settle, services.club.check, database.store.Denied.
async def apply(store, g, wanted):
    """Birden fazla rolü tek işlem gibi boya ve değişen rol sayısını döndür."""
    if not isinstance(wanted, dict) or not all(
        code in club.COLORS and isinstance(pair, list) and len(pair) == 2
        for code, pair in wanted.items()
    ):
        raise Denied("Rol renklerini kontrol et.")
    async with club.locks[g.id]:
        jobs = []
        for code, pair in wanted.items():
            role = club.role_for(store, g, code)
            if not role or hexes(role) == pair:
                continue
            club.check(store, g, role, code)
            jobs.append((role, pair, hexes(role), paint(g, *map(parse, pair))))
        if not jobs:
            raise Denied("Boyanacak rol yok. Önce statü rolü oluştur veya başka tema seç.")
        done = []
        try:
            for role, pair, old, fields in jobs:
                await role.edit(**fields, reason="Hasan Basri • Renk teması")
                done.append((role, old))
        except discord.HTTPException:
            for role, old in done:
                try:
                    await role.edit(
                        **paint(g, *map(parse, old)), reason="Hasan Basri • Tema geri alındı"
                    )
                except (Denied, discord.HTTPException):
                    continue
            raise
        for role, pair, _, _ in jobs:
            await settle(g, role.id, [*pair, role.hoist])
    return len(jobs)


# Seviye renklerinin açık olup olmadığını ve eşiklerini okur.
# Çağıran: tier, overview, services.panel_history.systems_read.
def level_settings(store, gid):
    return json.loads(store.get(gid, "level_colors", "null")) or {
        "active": False,
        "levels": DEFAULTS,
    }


# Üyenin seviyesine uyan tek rolü bulur. Alt kademe rolleri üyede birikmez.
# Çağıran: cogs.automation.Automation.members.
def tier(store, g, settings, current):
    """Ulaşılan en yüksek kademenin rolü. Hiçbirine ulaşılmadıysa None."""
    found = None
    for key, need in zip(LEVELS, settings["levels"], strict=True):
        if current >= need:
            found = g.get_role(int(store.get(g.id, "level_role:" + key, 0))) or found
    return found


# Seviye renklerini açar veya kapatır. Eksik rolleri yetkisiz oluşturur, dağıtımı dönemsel üye
# taraması yapar.
# Çağıran: services.systems_panel.update.
# Kullandığı: paint, gradients, database.store.Denied, cogs.hub.enabled.
async def set_levels(bot, g, active, levels):
    """Eşikleri kaydet ve eksik seviye rollerini aç."""
    from cogs.hub import enabled

    store = bot.store
    if (
        not isinstance(levels, list)
        or len(levels) != len(LEVELS)
        or not all(type(n) is int and 2 <= n <= 1000 for n in levels)
        or levels != sorted(set(levels))
    ):
        raise Denied("Seviyeler 2–1000 arasında olmalı ve sırayla artmalı.")
    if active:
        if not bot.intents.members:
            raise Denied("Önce üye olaylarını etkinleştir.")
        if not enabled(store, g.id, "rank"):
            raise Denied("Önce seviye modülünü aç.")
        ids = store.roles(g.id)
        if not ids or not g.get_role(ids[1]):
            raise Denied("Önce /kurulum ile Üye rolünü tanımla.")
        async with club.locks[g.id]:
            for key, (name, first, second) in LEVELS.items():
                if g.get_role(int(store.get(g.id, "level_role:" + key, 0))):
                    continue
                role = await g.create_role(
                    name="Seviye • " + name,
                    permissions=discord.Permissions.none(),
                    reason="Hasan Basri • Seviye rengi",
                    **paint(g, first, second if second and gradients(g) else 0),
                )
                store.put(g.id, "level_role:" + key, role.id)
    store.put(g.id, "level_colors", json.dumps({"active": active, "levels": levels}))


# Panelin renk bölümündeki tema, geçiş, seviye ve kilit bilgisini hazırlar.
# Çağıran: services.systems_panel.overview.
# Kullandığı: gradients, hexes, level_settings, services.member_colors.locks,
# services.member_colors.custom_colors.
def overview(store, g):
    """Renk ayarlarının paneldeki güncel hali."""
    from services.member_colors import PALETTE, custom_colors, locks

    rules = locks(store, g.id)
    return {
        "gradient": gradients(g),
        "themes": [
            [key, name, {c: f"#{rgb:06x}" for c, rgb in tones.items()}]
            for key, (name, tones) in THEMES.items()
        ],
        "tints": [
            [code, club.NAMES[code], *hexes(r), r.hoist, f"#{rgb:06x}"]
            for code, rgb in club.COLORS.items()
            if (r := club.role_for(store, g, code))
        ],
        "levels": level_settings(store, g.id),
        "tiers": [[name, f"#{rgb:06x}"] for name, rgb, _ in LEVELS.values()],
        "locks": [
            [name, f"#{rgb:06x}", *rules.get(name, ["open", 0])]
            for name, rgb in sorted(
                (PALETTE | custom_colors(store, g.id)).items(), key=lambda p: p[0].casefold()
            )
        ],
    }
