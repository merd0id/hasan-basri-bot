"""/renk kullanımını yetkili, takviye ve seviye koşuluna bağlar, yetkili renklerini ayrı role taşır."""

import asyncio
import json
import logging

import discord

from database.store import Denied
from services import club, role_order
from services.member_colors import POWERS, bounds, palette_ids, validate
from services.ranking import level
from services.role_looks import STAFF, hexes, paint, parse, repaint, staff_colors

log = logging.getLogger(__name__)
# Discord sunucu başına 250 role izin verir. Üyelerin yeni renkleri için yer bırakılır.
ROOM = 240
NEED = 20


# Çağıran: services.member_colors.apply_color, cogs.registration ve services.vip.perks.
def access(store, gid):
    """Koşul kapalıysa None, açıksa {staff, boost, need} döner. need, en az seviye veya None."""
    return json.loads(store.get(gid, "color_access", "null"))


# Çağıran: services.member_colors.apply_color, cogs.registration.ColorPicker.render.
def text(rule):
    """Koşulu üyeye tek cümleyle açıkla."""
    parts = [
        name
        for key, name in (("staff", "yetkililere"), ("boost", "takviye yapanlara"))
        if rule[key]
    ]
    if rule["need"]:
        parts.append(f"{rule['need']}. seviye ve üstüne")
    joined = " ve ".join(filter(None, [", ".join(parts[:-1]), parts[-1]]))
    return f"Renk seçimi {joined} açık."


# Yetki taşıyan rolleri ve kurulumdaki yetkili rollerini bulur.
# Çağıran: eligible, overview, split, sweep.
# Kullandığı: services.member_colors.bounds.
def staff_roles(bot, g):
    """Alttan üste yetkili rolleri."""
    staff, member, _ = bounds(bot, g)
    known = {staff.id, *(bot.store.roles(g.id) or ())[:1]}
    return [
        r
        for r in sorted(g.roles)
        if r > member
        and not r.managed
        and (
            r.permissions.value & POWERS
            or r.id in known
            or (r > staff and r.name.casefold() in STAFF)
        )
    ]


# Seviye koşulu denetlenebiliyorsa üyelerin seviyelerini okur.
# Çağıran: eligible, overview, sweep.
def levels(bot, g, uid=None):
    """{üye: seviye} sözlüğü. Seviye modülü kapalıysa None."""
    from cogs.hub import enabled

    ranks = bot.get_cog("Ranks")
    if not ranks or not enabled(bot.store, g.id, "rank"):
        return None
    rows = ranks.data.scores(g.id) if uid is None else ranks.data.scores(g.id, user=uid)
    return {row.user: level(row.xp) for row in rows}


# Çağıran: eligible, sweep.
def fits(g, user, rule, staff, reached):
    """Üye koşullardan en az birini karşılıyor mu?"""
    return bool(
        user.id == g.owner_id
        or (rule["staff"] and any(r.id in staff for r in user.roles))
        or (rule["boost"] and user.premium_since)
        or (rule["need"] and (reached or {}).get(user.id, 0) >= rule["need"])
    )


# Çağıran: services.member_colors.apply_color, cogs.registration.ColorPicker.render,
# cogs.registration.Registration.resolve.
# Kullandığı: access, staff_roles, levels, fits.
def eligible(bot, g, user):
    """Koşul kapalıysa herkes renk seçebilir."""
    rule = access(bot.store, g.id)
    if not rule or user.id == g.owner_id:
        return True
    staff = {r.id for r in staff_roles(bot, g)} if rule["staff"] else set()
    return fits(g, user, rule, staff, levels(bot, g, user.id) if rule["need"] else None)


# Çağıran: services.systems_panel.overview.
# Kullandığı: access, staff_roles, levels, services.role_looks.staff_colors.
def overview(bot, g):
    """Güncel koşul, renk taşıyan üyeler ve rengi seçimi kapatan yetkili rolleri."""
    store = bot.store
    rule = access(store, g.id)
    view = {"active": bool(rule), **(rule or {"staff": True, "boost": True, "need": NEED})}
    try:
        staff = staff_roles(bot, g)
    except Denied as exc:
        return view | {"problem": str(exc), "holders": [], "visible": []}
    ids, codes = {r.id for r in staff}, palette_ids(store, g.id)
    held = {m for rid in codes if (role := g.get_role(rid)) for m in role.members}
    reached = (levels(bot, g) or {}) if held else {}
    return view | {
        "holders": [
            [any(r.id in ids for r in m.roles), bool(m.premium_since), reached.get(m.id, 0)]
            for m in held
            if m.id != g.owner_id
        ],
        "visible": [[r.name, r >= g.me.top_role] for r in reversed(staff) if r.colour.value],
    }


# Renk taşıyan rolün dağıtılabilir olduğunu denetler.
# Çağıran: split, sweep.
# Kullandığı: services.member_colors.validate.
def safe(bot, g, carriers):
    staff, member, _ = bounds(bot, g)
    for role in carriers.values():
        validate(g, role, staff, member)


# Her yetkiliye en üstteki yetkili rolünün rengini verir, hak etmeyenden geri alır.
# Çağıran: split, sweep.
async def dress(g, carriers):
    """carriers, {yetkili rol kimliği: renk rolü} sözlüğüdür."""
    for m in g.members:
        if m.bot:
            continue
        top = max((r for r in m.roles if r.id in carriers), default=None)
        want = carriers[top.id] if top else None
        old = [r for r in m.roles if r in carriers.values() and r != want]
        try:
            if want and not m.get_role(want.id):
                await m.add_roles(want, reason="Yetkili rengi")
            if old:
                await m.remove_roles(*old, reason="Yetkili rengi değişti")
        except discord.NotFound:
            continue  # Üye bu sırada ayrıldı.


# Yetkili renklerini /renk rollerinin altında duran yetkisiz rollere taşır. Yetkili rolünün kendisi
# renksiz kalır. Renk rolünü yetkililerin üstüne taşımak, o rengi alanlara ceza verilmesini
# engellerdi.
# Çağıran: configure.
# Kullandığı: staff_roles, safe, dress, services.role_order.plan, services.role_order.place,
# services.role_looks.paint, services.role_looks.repaint.
async def split(bot, g):
    """Renkli yetkili rollerini ayır. Yarıda kalırsa yetkili rolleri eski renginde durur."""
    store = bot.store
    carriers, jobs = staff_colors(store, g), []
    for role in staff_roles(bot, g):
        tone, default = hexes(role), STAFF.get(role.name.casefold())
        if not tone[0] and (role.id in carriers or default is None):
            continue
        jobs.append((role, tone if tone[0] else [f"#{default:06x}", ""]))
    if len(g.roles) + sum(r.id not in carriers for r, _ in jobs) > ROOM:
        raise Denied("Sunucuda yetkili renkleri için rol yeri kalmadı.")
    for role, tone in jobs:
        if carrier := carriers.get(role.id):
            if hexes(carrier) != tone:
                await repaint(g, [(carrier, tone)], "Yetkili rengi", "")
            continue
        made = await g.create_role(
            name=f"{role.name[:90]} rengi",
            permissions=discord.Permissions.none(),
            reason="Hasan Basri • Yetkili rengi",
            **paint(g, *map(parse, tone)),
        )
        store.put(g.id, f"staff_color:{role.id}", made.id)
        # Yeni rol önbelleğe olayla gelir, sıralama onu görmeli.
        for _ in range(30):
            if g.get_role(made.id):
                break
            await asyncio.sleep(0.1)
    old, new, groups, _ = role_order.plan(bot, g)
    if old != new:
        await role_order.place(g, old, new, groups[0])
    carriers = staff_colors(store, g)
    safe(bot, g, carriers)
    await dress(g, carriers)
    # Sıralama rolleri yeni nesnelerle değiştirir. Eski nesnedeki sıra, botun üstündeki Kurucu
    # rolünü altta gösterebilir.
    plain = [
        (role, ["", ""])
        for old_role, _ in jobs
        if (role := g.get_role(old_role.id))
        and role.id in carriers
        and role.colour.value
        and role < g.me.top_role
    ]
    if plain:
        await repaint(g, plain, "Renk ayrı role taşındı", "")


# Yetkili rollerine renklerini geri verir ve ayrı renk rollerini siler.
# Çağıran: configure.
# Kullandığı: services.role_looks.staff_colors, services.role_looks.repaint.
async def merge(bot, g):
    """Elle yetki verilmiş renk rolüne dokunma."""
    store, carriers = bot.store, staff_colors(bot.store, g)
    jobs = [
        (role, hexes(carrier))
        for rid, carrier in carriers.items()
        if (role := g.get_role(rid)) and role < g.me.top_role and not role.colour.value
    ]
    if jobs:
        await repaint(g, jobs, "Yetkili rengi geri verildi", "")
    for rid, carrier in carriers.items():
        if carrier.managed or carrier.permissions.value or carrier >= g.me.top_role:
            raise Denied(
                f"{carrier.name} rolünün yetkisi veya sırası değişmiş. Discord’dan düzelt."
            )
        await carrier.delete(reason="Hasan Basri • Yetkili rengi kaldırıldı")
        store.put(g.id, f"staff_color:{rid}", None)


# Koşulu açar, değiştirir veya kaldırır. Ayar, rol işlemleri başarılı olunca yazılır.
# Çağıran: services.systems_panel.update.
# Kullandığı: access, split, merge, levels, text, database.store.Denied.
async def configure(bot, g, active, staff=False, boost=False, need=None):
    """Geçmiş için özet döndür."""
    store = bot.store
    if active:
        if need is not None and (type(need) is not int or not 2 <= need <= 1000):
            raise Denied("Seviye 2–1000 arasında olmalı.")
        if not (staff or boost or need):
            raise Denied("En az bir koşul seç.")
        if not bot.intents.members:
            raise Denied("Önce üye olaylarını etkinleştir.")
        if need and levels(bot, g, g.owner_id) is None:
            raise Denied("Seviye koşulu için önce seviye modülünü aç.")
        bounds(bot, g)
    elif not access(store, g.id):
        raise Denied("Renk seçimi zaten herkese açık.")
    async with bot.get_cog("Registration").registry.locks[g.id, "palette"], club.locks[g.id]:
        await (split if active and staff else merge)(bot, g)
        rule = {"staff": staff, "boost": boost, "need": need}
        store.put(g.id, "color_access", json.dumps(rule) if active else None)
    return text(rule).rstrip(".") if active else "Renk seçimi herkese açıldı"


# Koşulu karşılamayan üyelerden /renk rolünü alır, yetkili renklerini güncel tutar. Seviye
# okunamıyorsa kimsenin rengi alınmaz.
# Çağıran: cogs.automation.Automation.colors.
# Kullandığı: access, staff_roles, levels, fits, safe, dress.
async def sweep(bot, g):
    """Rengi kaldırılan üyeleri döndür."""
    store = bot.store
    if not (rule := access(store, g.id)) or not bot.intents.members:
        return []
    dropped = []
    async with bot.get_cog("Registration").registry.locks[g.id, "palette"]:
        ids = {r.id for r in staff_roles(bot, g)}
        if rule["staff"] and (carriers := staff_colors(store, g)):
            safe(bot, g, carriers)
            await dress(g, carriers)
        reached = levels(bot, g) if rule["need"] else {}
        if reached is None:
            return []
        staff, member, _ = bounds(bot, g)
        codes = palette_ids(store, g.id)
        for m in g.members:
            mine = [r for r in m.roles if r.id in codes]
            if m.bot or not mine or fits(g, m, rule, ids, reached):
                continue
            for role in mine:
                validate(g, role, staff, member)
            try:
                await m.remove_roles(*mine, reason="Renk seçme koşulu karşılanmıyor")
            except discord.NotFound:
                continue
            dropped.append(m)
    return dropped
