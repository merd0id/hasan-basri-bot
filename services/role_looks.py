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
    "demir": ("Demir", 0x7A7F87, None),
    "bronz": ("Bronz", 0xCD7F32, None),
    "gumus": ("Gümüş", 0xC0C7D1, None),
    "altin": ("Altın", 0xF5B921, None),
    "platin": ("Platin", 0x3FC1B0, None),
    "zumrut": ("Zümrüt", 0x25C982, None),
    "elmas": ("Elmas", 0x7DE3FF, 0xB9A7FF),
}
# Renksiz yetkili rolleri için panelin önereceği renkler, küçük harfli rol adına göre.
STAFF = {
    "kurucu": 0xC0392B,
    "yönetici": 0xE74C3C,
    "moderatör": 0x3498DB,
    "kayıt yetkilisi": 0x1ABC9C,
}
DEFAULTS = [3, 5, 10, 20, 30, 40, 50]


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


# Tema veya toplu rol isteğinin {anahtar: [ana renk, ikinci renk]} biçiminde olduğunu denetler.
# Çağıran: apply, recolor.
# Kullandığı: database.store.Denied.
def pairs(wanted):
    if not isinstance(wanted, dict) or not all(
        isinstance(pair, list) and len(pair) == 2 for pair in wanted.values()
    ):
        raise Denied("Rol renklerini kontrol et.")
    return wanted.items()


# Verilen rolleri boyar. Yarıda hata çıkarsa boyananları eski rengine döndürür, karışık renk
# bırakmaz.
# Çağıran: apply, recolor.
# Kullandığı: parse, paint, hexes, settle, database.store.Denied.
async def repaint(g, chosen, reason, empty):
    """Birden fazla rolü tek işlem gibi boya ve değişen rol sayısını döndür."""
    # Bütün renkler ilk istekten önce doğrulanır.
    jobs = [
        (role, pair, hexes(role), paint(g, *map(parse, pair)))
        for role, pair in chosen
        if hexes(role) != pair
    ]
    if not jobs:
        raise Denied(empty)
    done = []
    try:
        for role, _, old, fields in jobs:
            await role.edit(**fields, reason="Hasan Basri • " + reason)
            done.append((role, old))
    except discord.HTTPException:
        for role, old in done:
            try:
                await role.edit(
                    **paint(g, *map(parse, old)), reason="Hasan Basri • Renk geri alındı"
                )
            except (Denied, discord.HTTPException):
                continue
        raise
    for role, pair, _, _ in jobs:
        await settle(g, role.id, [*pair, role.hoist])
    return len(jobs)


# Açılmış statü rollerini verilen renklere boyar.
# Çağıran: services.systems_panel.update.
# Kullandığı: pairs, repaint, services.club.check, database.store.Denied.
async def apply(store, g, wanted, name="Bu renkler"):
    """Temayı veya geri alınan statü renklerini uygula. name, uyarıda görünen addır."""
    rows = pairs(wanted)
    if any(code not in club.COLORS for code in wanted):
        raise Denied("Rol renklerini kontrol et.")
    async with club.locks[g.id]:
        chosen, found = [], False
        for code, pair in rows:
            role = club.role_for(store, g, code)
            found = found or role is not None
            if role and hexes(role) != pair:
                club.check(store, g, role, code)
                chosen.append((role, pair))
        return await repaint(
            g,
            chosen,
            "Renk teması",
            f"{name} zaten uygulanmış. Bu bölüm yalnızca statü rollerini boyar, "
            "diğer roller için Otomatik renklendir’i kullan."
            if found
            else "Henüz statü rolü yok. Önce Topluluk rolleri bölümünden oluştur.",
        )


# Rolün panelden neden boyanamadığını söyler. Palet rollerinin rengi /renk ile aynı kalmalı.
# Çağıran: every, recolor, overview.
def obstacle(g, role, palette):
    """Engel yoksa boş metin döner."""
    if role >= g.me.top_role:
        return "Botun üstünde, Discord’dan değiştir"
    return palette.get(role.id, "")


# Yetkili rollerinin rengini taşıyan yetkisiz rolleri bulur.
# Çağıran: palette_roles, services.color_access, services.role_order.plan.
def staff_colors(store, g):
    """{yetkili rol kimliği: renk rolü} sözlüğü."""
    rows = store.db.execute(
        "SELECT key,value FROM preferences WHERE guild=? AND key GLOB 'staff_color:*'", (g.id,)
    )
    return {int(key[12:]): role for key, rid in rows if (role := g.get_role(int(rid)))}


# Rengi başka yerden yönetilen rolleri nedeniyle toplar: /renk paleti ve rengi ayrı role taşınan
# yetkili rolleri.
# Çağıran: every, recolor, overview, services.auto_colors.plan.
# Kullandığı: staff_colors, services.member_colors.palette_ids.
def palette_roles(store, g):
    """{rol kimliği: neden} sözlüğü."""
    from services.member_colors import palette_ids

    moved = {rid: f"Rengi “{r.name}” rolünde" for rid, r in staff_colors(store, g).items()}
    return dict.fromkeys(palette_ids(store, g.id), "/renk paleti") | moved


# Panelden boyanabilen bütün rollerin renklerini okur. Toplu işlem geri alınırken kullanılır.
# Çağıran: services.panel_history.systems_read.
# Kullandığı: palette_roles, obstacle, hexes.
def every(store, g):
    """{rol kimliği: [ana renk, ikinci renk]} sözlüğü."""
    palette = palette_roles(store, g)
    return {
        str(r.id): hexes(r) for r in g.roles if not r.is_default() and not obstacle(g, r, palette)
    }


# Sunucudaki rolleri renkleri dışında hiçbir ayarına dokunmadan boyar.
# Çağıran: services.systems_panel.update.
# Kullandığı: pairs, palette_roles, obstacle, repaint, database.store.Denied.
async def recolor(store, g, wanted):
    """Kurucunun seçtiği rollerin yalnızca rengini değiştir."""
    rows = pairs(wanted)
    async with club.locks[g.id]:
        palette, chosen = palette_roles(store, g), []
        for rid, pair in rows:
            role = g.get_role(int(rid)) if rid.isascii() and rid.isdecimal() else None
            if not role or role.is_default():
                raise Denied("Rol artık yok. Sayfayı yenile.")
            if problem := obstacle(g, role, palette):
                raise Denied(f"{role.name} • {problem}.")
            chosen.append((role, pair))
        return await repaint(g, chosen, "Rol rengi", "Değişen renk yok.")


# Seviye renklerinin açık olup olmadığını ve eşiklerini okur.
# Çağıran: tier, overview, services.panel_history.systems_read.
def level_settings(store, gid):
    """Eşikler LEVELS sırasındadır. None, kullanılmayan kademedir."""
    saved = json.loads(store.get(gid, "level_colors", "null"))
    if not saved:
        return {"active": False, "levels": DEFAULTS}
    if len(saved["levels"]) == 4:
        # 15.3.0 öncesinde yalnızca Bronz, Gümüş, Altın ve Elmas vardı.
        bronze, silver, gold, diamond = saved["levels"]
        saved["levels"] = [None, bronze, silver, gold, None, None, diamond]
    return saved


# Seviye rollerinin dağıtılabilmesi için gereken ayarları denetler.
# Çağıran: set_levels, services.auto_colors.apply.
# Kullandığı: cogs.hub.enabled, database.store.Denied.
def level_check(bot, g):
    from cogs.hub import enabled

    if not bot.intents.members:
        raise Denied("Seviye renkleri için önce üye olaylarını etkinleştir.")
    if not enabled(bot.store, g.id, "rank"):
        raise Denied("Seviye renkleri için önce seviye modülünü aç.")
    ids = bot.store.roles(g.id)
    if not ids or not g.get_role(ids[1]):
        raise Denied("Önce /kurulum ile Üye rolünü tanımla.")


# Üyenin seviyesine uyan tek rolü bulur. Alt kademe rolleri üyede birikmez.
# Çağıran: cogs.automation.Automation.members.
def tier(store, g, settings, current):
    """Ulaşılan en yüksek kademenin rolü. Hiçbirine ulaşılmadıysa None."""
    found = None
    for key, need in zip(LEVELS, settings["levels"], strict=True):
        if need is not None and current >= need:
            found = g.get_role(int(store.get(g.id, "level_role:" + key, 0))) or found
    return found


# Seviye renklerini açar veya kapatır. Eksik rolleri yetkisiz oluşturur, dağıtımı dönemsel üye
# taraması yapar.
# Çağıran: services.systems_panel.update.
# Kullandığı: paint, gradients, database.store.Denied, cogs.hub.enabled.
async def set_levels(bot, g, active, levels):
    """Eşikleri kaydet ve eksik seviye rollerini aç."""
    store = bot.store
    needs = [n for n in levels if n is not None] if isinstance(levels, list) else []
    if (
        not needs
        or len(levels) != len(LEVELS)
        or not all(type(n) is int and 2 <= n <= 1000 for n in needs)
        or needs != sorted(set(needs))
    ):
        raise Denied("Seviyeler 2–1000 arasında olmalı ve sırayla artmalı.")
    if active:
        level_check(bot, g)
        async with club.locks[g.id]:
            for (key, (name, first, second)), need in zip(LEVELS.items(), levels, strict=True):
                if need is None or g.get_role(int(store.get(g.id, "level_role:" + key, 0))):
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
    palette = palette_roles(store, g)
    return {
        "roles": [
            [
                str(r.id),
                r.name,
                *hexes(r),
                obstacle(g, r, palette),
                f"#{STAFF[r.name.casefold()]:06x}" if r.name.casefold() in STAFF else "",
            ]
            for r in sorted(g.roles, reverse=True)
            if not r.is_default()
        ],
        "gradient": gradients(g),
        "themes": [
            [key, name, {c: f"#{rgb:06x}" for c, rgb in tones.items()}]
            for key, (name, tones) in THEMES.items()
        ],
        "tints": [
            [code, r.name, *hexes(r), r.hoist, f"#{rgb:06x}"]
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
