"""Renksiz rollere uyumlu renk önerir, kurucunun onayladıklarını tek seferde boyar."""

import time

import discord

from database.store import Denied
from services import club, role_looks

# Tek kayıtta boyanacak en fazla rol. Daha fazlası panel isteğinin süresini aşar.
LIMIT = 40
# Yeni açılan role kurucunun kendi rengini vermesi için tanınan süre, saniye.
WAIT = 600
# Kurucunun kendi açtığı rollere sırayla verilen tonlar. Kullanılmayan ton önce seçilir.
TONES = (
    0xA83250,
    0xC9A227,
    0x4F8EF7,
    0x3FB68B,
    0xE07A5F,
    0x8E7CC3,
    0x2FA4B5,
    0xD96C9F,
    0x7FA650,
    0xD98E32,
    0x6C7FD8,
    0xB5657A,
    0x5AA9E6,
    0x9C6B4F,
    0x58B09C,
    0xB07CC6,
)


# Adın başındaki simgeyi ve harf büyüklüğünü eler.
# Çağıran: plan.
def plain(name):
    return " ".join("".join(c if c.isalnum() else " " for c in name.casefold()).split())


# Renksiz kalması gereken rolleri bulur. Üye ve Kayıtsız renkli olursa altındaki renkler görünmez,
# oyun, bildirim ve vakit rolleri ise bilerek renksiz açılır.
# Çağıran: plan.
# Kullandığı: services.registration.config.
def neutral(bot, g):
    from services.registration import config

    store = bot.store
    found = set((store.roles(g.id) or ())[1:])
    try:
        found.add(config(bot, g).visitor)
    except Denied:
        pass  # Kayıt paneli kurulmadıysa Kayıtsız rolü de yok.
    found |= {r.id for code in club.SELF if (r := club.role_for(store, g, code))}
    found |= {
        int(rid)
        for (rid,) in store.db.execute(
            "SELECT value FROM preferences WHERE guild=? AND key GLOB 'time_role:*'", (g.id,)
        )
        if rid.isdecimal()
    }
    return found


# Renksiz rollerin önerilen renklerini hazırlar. Renkli role, bot rollerine ve palete dokunmaz.
# Çağıran: overview, apply, paint_new.
# Kullandığı: neutral, plain, services.role_looks.obstacle, services.role_looks.palette_roles.
def plan(bot, g):
    """(rol, renk, grup) satırlarını yukarıdan aşağıya döndür."""
    from services.member_colors import POWERS

    store = bot.store
    skip, palette = neutral(bot, g), role_looks.palette_roles(store, g)
    status = {r.id: code for code in club.COLORS if (r := club.role_for(store, g, code))}
    names = {plain(club.NAMES[code]): code for code in club.COLORS}
    tiers = {
        int(store.get(g.id, "level_role:" + key, 0)): rgb
        for key, (_, rgb, _) in role_looks.LEVELS.items()
    }
    used = {r.colour.value for r in g.roles}
    free = [rgb for rgb in TONES if rgb not in used] or list(TONES)
    rows, turn = [], 0
    for role in sorted(g.roles, reverse=True):
        if (
            role.is_default()
            or role.managed
            or role.colour.value
            or role.id in skip
            or role_looks.obstacle(g, role, palette)
        ):
            continue
        name = plain(role.name)
        powers = role.permissions.value & POWERS
        if name in role_looks.STAFF:
            rows.append((role, role_looks.STAFF[name], "Yetkili"))
        elif code := status.get(role.id) or (not powers and names.get(name)):
            rows.append((role, club.COLORS[code], "Statü"))
        elif role.id in tiers:
            rows.append((role, tiers[role.id], "Seviye"))
        else:
            rows.append((role, free[turn % len(free)], "Yetkili" if powers else "Kendi rolün"))
            turn += 1
    return rows


# Çağıran: overview, apply, services.panel_history.systems_read.
def following(store, gid):
    """Sonradan açılan roller kendiliğinden boyanıyor mu?"""
    return store.get(gid, "auto_color") is not None


# Seviye sisteminin açılması gerekiyorsa önerilen eşikleri verir. Yedi kademe de açıksa None.
# Çağıran: overview, apply.
# Kullandığı: services.role_looks.level_settings.
def proposal(store, gid):
    now = role_looks.level_settings(store, gid)
    if None in now["levels"]:
        return role_looks.DEFAULTS
    return None if now["active"] else now["levels"]


# Çağıran: services.systems_panel.overview.
# Kullandığı: plan, proposal, following.
def overview(bot, g):
    """Önizleme listesi, açılacak seviyeler ve sürekli boyama durumu."""
    levels = proposal(bot.store, g.id)
    return {
        "rows": [[str(r.id), r.name, f"#{rgb:06x}", kind] for r, rgb, kind in plan(bot, g)],
        "levels": levels
        and [
            [name, need]
            for (name, _, _), need in zip(role_looks.LEVELS.values(), levels, strict=True)
        ],
        "follow": following(bot.store, g.id),
        "limit": LIMIT,
    }


# Sürekli boyamayı açar veya kapatır. Açıldığı andan önceki rollere dokunulmaz.
# Çağıran: apply, restore.
# Kullandığı: following.
def follow(store, gid, on):
    if on != following(store, gid):
        store.put(gid, "auto_color", int(time.time()) if on else None)


# Onaylanan listeyi uygular. Renkler başarılı olmadan seviye sistemi açılmaz.
# Çağıran: services.systems_panel.update.
# Kullandığı: plan, proposal, follow, services.role_looks.level_check,
# services.role_looks.recolor, services.role_looks.set_levels, database.store.Denied.
async def apply(bot, g, picks, levels, keep):
    """Seçilen renksiz rolleri boya, istenirse seviyeleri aç. Geçmiş için özet döndür."""
    store = bot.store
    if not isinstance(picks, dict) or not all(isinstance(c, str) and c for c in picks.values()):
        raise Denied("Rol renklerini kontrol et.")
    if len(picks) > LIMIT:
        raise Denied(f"Tek seferde en fazla {LIMIT} rol boyanır. Kalanları sonraki kayıtta seç.")
    if not picks.keys() <= {str(r.id) for r, _, _ in plan(bot, g)}:
        raise Denied("Roller bu arada değişti. Sayfayı yenileyip listeyi yeniden incele.")
    goal = proposal(store, g.id) if levels else None
    if goal:
        role_looks.level_check(bot, g)
    if not picks and not goal and keep == following(store, g.id):
        raise Denied("Önce en az bir değişiklik seç.")
    done = []
    if picks:
        count = await role_looks.recolor(store, g, {rid: [c, ""] for rid, c in picks.items()})
        done.append(f"{count} rol boyandı")
    if keep != following(store, g.id):
        follow(store, g.id, keep)
        done.append("yeni roller boyanacak" if keep else "yeni roller boyanmayacak")
    if goal:
        try:
            await role_looks.set_levels(bot, g, True, goal)
            done.append("seviye renkleri açıldı")
        except discord.HTTPException:
            # Boyanan roller kalsın, kurucu seviyeyi kendi bölümünden yeniden deneyebilir.
            done.append("seviye renkleri açılamadı, yeniden dene")
    return "Otomatik renk • " + " • ".join(done)


# Geçmişten geri alınan renkleri ve ayarları önceki haline döndürür. Açılan seviye rolleri silinmez.
# Çağıran: services.systems_panel.update.
# Kullandığı: follow, services.role_looks.recolor, services.role_looks.set_levels.
async def restore(bot, g, data):
    """Kaydın önceki değerlerini uygula."""
    store = bot.store
    now = role_looks.every(store, g)
    old = {rid: pair for rid, pair in data["colors"].items() if now.get(rid) != pair}
    if old:
        await role_looks.recolor(store, g, old)
    before = {"active": data["active"], "levels": data["levels"]}
    if before != role_looks.level_settings(store, g.id):
        await role_looks.set_levels(bot, g, before["active"], before["levels"])
    follow(store, g.id, data["follow"])
    return f"Otomatik renk geri alındı • {len(old)} rol"


# Son taramadan sonra açılan renksiz rolleri boyar. Her role bir kez bakılır, kurucu rengi sonradan
# kaldırırsa yeniden boyanmaz.
# Çağıran: cogs.automation.Automation.fresh_roles.
# Kullandığı: following, plan, services.role_looks.recolor.
async def paint_new(bot, g):
    """Boyanan rollerin adlarını döndür."""
    store = bot.store
    if not following(store, g.id):
        return []
    since, until = int(store.get(g.id, "auto_color")), int(time.time()) - WAIT
    if until <= since:
        return []
    fresh = [
        (role, rgb) for role, rgb, _ in plan(bot, g) if since < role.created_at.timestamp() <= until
    ][:LIMIT]
    if fresh:
        try:
            await role_looks.recolor(
                store, g, {str(role.id): [f"#{rgb:06x}", ""] for role, rgb in fresh}
            )
        except (Denied, discord.Forbidden):
            fresh = []  # İzin eksikse aynı hata her turda yinelenmesin.
    # Discord geçici hata verirse bu satıra gelinmez, sonraki tur yeniden dener.
    if following(store, g.id):
        store.put(g.id, "auto_color", until)
    return [role.name for role, _ in fresh]
