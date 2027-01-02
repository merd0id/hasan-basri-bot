"""Renk, market ve topluluk rollerini isim rengi önceliğine göre sıralar."""

import hashlib

from database.store import Denied
from services import club
from services.member_colors import PALETTE, bounds, custom_colors, limit
from services.role_looks import LEVELS
from services.vip import TIERS

# Üye birden fazla statü taşıyorsa rengi soldaki belirler.
PRIORITY = (
    "live",
    "partner",
    "creator",
    "streamer",
    "honor",
    "champion",
    "monthly",
    "designer",
    "dev",
    "veteran",
    "active",
    "guest",
)


# Kayıtlı rol kimliklerini, botun güvenle taşıyabileceği rollere çevirir. Yetki taşıyan rol
# listeye girmez.
# Çağıran: plan.
def movable(g, ids, fixed):
    """Yetkisiz ve botun altında kalan rolleri verilen sırayla döndür."""
    found = (g.get_role(int(rid)) for rid in ids if rid)
    return [
        r
        for r in found
        if r
        and r not in fixed
        and not r.managed
        and not r.is_default()
        and not r.permissions.value
        and r < g.me.top_role
    ]


# Rollerin şimdiki ve önerilen sırasını alttan üste hesaplar. Yetkili rolleri ve kurucunun kendi
# rolleri birbirine göre yerini korur.
# Çağıran: overview, arrange.
# Kullandığı: services.member_colors.bounds, services.member_colors.limit, movable.
def plan(bot, g):
    """Şimdiki sırayı, yeni sırayı ve taşınan grupları döndür."""
    store = bot.store
    staff, member, visitor = bounds(bot, g)
    fixed = {staff, member, visitor} - {None}
    palette = movable(
        g,
        (store.get(g.id, "palette:" + n) for n in PALETTE | custom_colors(store, g.id)),
        fixed,
    )
    bought = movable(
        g,
        (
            rid
            for (rid,) in store.db.execute(
                "SELECT role FROM shop_items WHERE guild=? AND kind='color' ORDER BY id", (g.id,)
            )
        ),
        fixed,
    )
    vip = movable(g, (store.get(g.id, "vip_role:" + key) for key in TIERS), fixed)
    palette += movable(
        g,
        (
            rid
            for (rid,) in store.db.execute(
                "SELECT value FROM preferences WHERE guild=? AND key GLOB 'vip_own:*'", (g.id,)
            )
        ),
        fixed,
    )
    status = movable(g, (store.get(g.id, "club_role:" + code) for code in PRIORITY), fixed)
    levels = movable(g, (store.get(g.id, "level_role:" + key) for key in LEVELS), fixed)
    old = sorted(r for r in g.roles if not r.is_default())
    # Paletin kendi içindeki sırası rengi etkilemez, yerinde bırak.
    palette.sort()
    bought.sort()
    groups = {*palette, *bought, *status, *levels, *vip}
    rest = [r for r in old if r not in groups]
    top = limit(g, staff, member)
    # Market rolleri Üye rolünün altında kalmalı, yoksa satın alma denetimi onları reddeder.
    at = rest.index(member)
    rest[at:at] = [*levels, *reversed(status), *bought, *vip]
    at = max(i for i, r in enumerate(rest) if r == member or (r.colour.value and member < r < top))
    rest[at + 1 : at + 1] = palette
    return old, rest, (palette, bought, status, levels, vip), member


# Onaylanan sıranın uygulanan sırayla aynı olduğunu denetlemek için kısa bir iz üretir.
# Çağıran: overview, arrange.
def stamp(old, new):
    text = ",".join(str(r.id) for r in (*old, *new))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


# Panelde gösterilecek yeni sırayı, uyarıyı ve onay izini hazırlar.
# Çağıran: services.systems_panel.overview.
# Kullandığı: plan, stamp, database.store.Denied.
def overview(bot, g):
    """Sıra önizlemesi. Kurulum eksikse sayfanın kalanı açılsın diye nedeni döndür."""
    try:
        old, new, groups, member = plan(bot, g)
    except Denied as exc:
        return {"problem": str(exc)}
    names = {
        r: label
        for label, roles in zip(
            ("Üye rengi", "Market", "Statü", "Seviye", "Takviye"), groups, strict=True
        )
        for r in roles
    }
    return {
        "ready": old == new,
        "stamp": stamp(old, new),
        "rows": [
            [r.name, f"#{r.colour.value:06x}" if r.colour.value else "", names.get(r, "")]
            for r in reversed(new)
        ],
        "warning": f"{member.name} rolü renkli. Altındaki market, statü ve seviye renkleri görünmez. "
        "Discord’da bu rolün rengini kaldır."
        if member.colour.value
        else "",
    }


# Onaylanan sırayı tek istekle uygular. Önizlemeden sonra roller değiştiyse uygulamaz.
# Çağıran: services.systems_panel.update.
# Kullandığı: plan, stamp, database.store.Denied.
async def arrange(bot, g, token):
    """Rolleri önizlenen sıraya taşı."""
    async with bot.get_cog("Registration").registry.locks[g.id, "palette"], club.locks[g.id]:
        old, new, _, _ = plan(bot, g)
        if token != stamp(old, new):
            raise Denied("Roller bu arada değişti. Sayfayı yenileyip sırayı yeniden incele.")
        moved = [i for i, (a, b) in enumerate(zip(old, new, strict=True)) if a != b]
        if not moved:
            raise Denied("Rol sırası zaten doğru.")
        first, last = moved[0], moved[-1]
        spots = [r.position for r in old]
        if len(set(spots)) != len(spots):
            # Discord aynı sırada iki rol tutabilir. Botun altındaki bütün rolleri yeniden numarala.
            first, last = 0, sum(r < g.me.top_role for r in old) - 1
            spots = range(1, len(old) + 1)
        await g.edit_role_positions(
            {new[i]: spots[i] for i in range(first, last + 1)},
            reason="Hasan Basri • Renk önceliği",
        )
