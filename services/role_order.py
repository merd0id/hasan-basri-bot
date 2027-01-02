"""Renk, market ve topluluk rollerini isim rengi önceliğine göre sıralar."""

import hashlib
import itertools

from database.store import Denied
from services import club
from services.member_colors import PALETTE, bounds, custom_colors, limit
from services.role_looks import LEVELS, staff_colors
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
        and not club.extra(g, r)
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
    # Yetkili renkleri, yetkili rollerinin kendi sırasını izler.
    carriers = staff_colors(store, g)
    badges = movable(g, (carriers[r.id].id for r in old if r.id in carriers), fixed)
    groups = {*palette, *bought, *status, *levels, *vip, *badges}
    rest = [r for r in old if r not in groups]
    top = limit(g, staff, member)
    # Market rolleri Üye rolünün altında kalmalı, yoksa satın alma denetimi onları reddeder.
    at = rest.index(member)
    rest[at:at] = [*levels, *reversed(status), *bought, *vip]
    at = max(i for i, r in enumerate(rest) if r == member or (r.colour.value and member < r < top))
    rest[at + 1 : at + 1] = [*badges, *palette]
    return old, rest, (palette, bought, status, levels, vip, badges), member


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
            ("Üye rengi", "Market", "Statü", "Seviye", "Takviye", "Yetkili rengi"),
            groups,
            strict=True,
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


# Rolleri alttan üste numaralar. Discord botun kendi numarasına ve üstüne rol taşınmasını reddeder.
# Aynı numaradaki rollerden kimliği küçük olan üstte durur. Yer dar ise roller numara paylaşır,
# paylaşım alttan başlar, yetkili rolleri ayrı numarada kalır.
# Çağıran: place.
# Kullandığı: database.store.Denied.
def number(roles, palette, cap):
    """{rol: numara} sözlüğü. Numaralar 1 ile cap arasındadır."""

    def spare(order):
        return cap - 1 - sum(a.id < b.id for a, b in itertools.pairwise(order))

    if spare(roles) < 0 and palette:
        # Paletin kendi içindeki sırası rengi etkilemez, tek numarada toplanabilir.
        at = min(map(roles.index, palette))
        block = sorted(palette, key=lambda r: -r.id)
        roles = [*roles[:at], *block, *roles[at + len(block) :]]
    left = spare(roles)
    if left < 0:
        raise Denied(
            "Rol numaralarında yer kalmadı. Discord’da bir rolü sürükleyip kaydet, sonra yeniden dene."
        )
    spots, spot, upper = {}, cap, None
    for role in reversed(roles):
        if upper and role.id < upper.id:
            spot -= 1
        elif upper and left:
            spot -= 1
            left -= 1
        spots[role] = spot
        upper = role
    return spots


# Yeni sırayı tek istekle Discord'a yazar.
# Çağıran: arrange, services.color_access.split, services.member_colors.lift.
# Kullandığı: number.
async def place(g, old, new, palette, reason="Hasan Basri • Renk önceliği"):
    """old ve new, everyone dışındaki bütün rolleri alttan üste taşır."""
    spots = [r.position for r in old]
    if len(set(spots)) == len(spots):
        wanted = dict(zip(new, spots, strict=True))
    else:
        # Discord aynı sırada birden fazla rol tutabilir.
        top = g.me.top_role
        wanted = number([r for r in new if r < top], palette, top.position - 1)
    await g.edit_role_positions(
        {r: spot for r, spot in wanted.items() if r.position != spot}, reason=reason
    )


# Onaylanan sırayı uygular. Önizlemeden sonra roller değiştiyse uygulamaz.
# Çağıran: services.systems_panel.update.
# Kullandığı: plan, stamp, place, database.store.Denied.
async def arrange(bot, g, token):
    """Rolleri önizlenen sıraya taşı."""
    async with bot.get_cog("Registration").registry.locks[g.id, "palette"], club.locks[g.id]:
        old, new, groups, _ = plan(bot, g)
        if token != stamp(old, new):
            raise Denied("Roller bu arada değişti. Sayfayı yenileyip sırayı yeniden incele.")
        if old == new:
            raise Denied("Rol sırası zaten doğru.")
        await place(g, old, new, groups[0])
