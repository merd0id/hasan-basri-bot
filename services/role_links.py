"""Kurucunun kendi rollerini topluluk statülerine bağlar."""

import json

import discord

from database.store import Denied
from services import club

# Tek kayıtta rol verilecek en fazla üye. Daha fazlası panel isteğinin süresini aşar.
MOVE = 40


# Başka bir özelliğin yönettiği rolleri nedeniyle toplar. Aynı rolü iki sistem birden verip
# almamalı.
# Çağıran: overview, link.
def busy(store, g):
    """{rol kimliği: neden}"""
    used = dict.fromkeys(store.roles(g.id) or (), "Üye veya yetkili rolü")
    ids = {r.id for r in g.roles}
    for key, value in store.db.execute(
        "SELECT key,value FROM preferences WHERE guild=? AND key NOT GLOB 'club_*' AND key NOT GLOB 'auto:*'",
        (g.id,),
    ):
        kind, _, tail = key.partition(":")
        if kind in ("reward", "role"):
            found = tail
        elif key == "celebrate":
            found = str(json.loads(value)[1])
        else:
            found = value
        if found.isascii() and found.isdecimal() and int(found) in ids:
            used.setdefault(int(found), "Başka bir özellikte kullanılıyor")
    for (rid,) in store.db.execute("SELECT role FROM shop_items WHERE guild=?", (g.id,)):
        if rid in ids:
            used.setdefault(rid, "Market ürünü")
    return used


# Rolün neden bağlanamayacağını söyler.
# Çağıran: overview, link.
# Kullandığı: services.club.extra.
def obstacle(g, role, used):
    """Engel yoksa boş metin döner."""
    if role >= g.me.top_role:
        return "Botun üstünde"
    if role.managed:
        return "Discord yönetiyor"
    if role.id in used:
        return used[role.id]
    if club.extra(g, role):
        return "Üyelerden fazla izni var"
    return ""


# Statülerin bağlı olduğu rol kimliklerini okur. Silinmiş rol boş görünür.
# Çağıran: overview, link, services.panel_history.systems_read.
# Kullandığı: services.club.role_for.
def links(store, g):
    """{statü: rol kimliği} sözlüğü."""
    return {
        code: str(role.id) if (role := club.role_for(store, g, code)) else ""
        for code in club.COLORS
    }


# Çağıran: services.systems_panel.overview.
# Kullandığı: links, busy, obstacle.
def overview(store, g):
    """Statüleri, bağlı rolleri ve seçilebilecek rolleri döndür."""
    used = busy(store, g)
    return {
        "codes": [[code, club.NAMES[code], rid] for code, rid in links(store, g).items()],
        "roles": [
            [str(r.id), r.name, obstacle(g, r, used)]
            for r in sorted(g.roles, reverse=True)
            if not r.is_default()
        ],
    }


# Yeni eşleştirmeyi doğrular. Discord'a istek gitmeden bütün engeller burada bulunur.
# Çağıran: link.
# Kullandığı: links, busy, obstacle, services.club.check, database.store.Denied.
def changes(store, g, wanted):
    """Değişen satırları (statü, eski rol, yeni rol) olarak döndür."""
    if not isinstance(wanted, dict) or not all(
        code in club.COLORS and isinstance(rid, str) for code, rid in wanted.items()
    ):
        raise Denied("Rol eşleştirmesini kontrol et.")
    now, used, rows = links(store, g), busy(store, g), []
    for code, rid in wanted.items():
        if rid == now[code]:
            continue
        role = g.get_role(int(rid)) if rid.isascii() and rid.isdecimal() else None
        if rid:
            if not role or role.is_default():
                raise Denied("Rol artık yok. Sayfayı yenile.")
            if problem := obstacle(g, role, used):
                raise Denied(f"{role.name} bağlanamaz • {problem}.")
            try:
                club.check(store, g, role, code, linked=True)
            except Denied:
                raise Denied(
                    f"{role.name} bağlanamaz • Bir kanalda yönetim izni var. "
                    "Discord’da rolün kanal izinlerini incele."
                ) from None
        rows.append((code, club.role_for(store, g, code), role))
    if not rows:
        raise Denied("Değişen eşleştirme yok.")
    taken = [rid for rid in (now | wanted).values() if rid]
    taken += [str(r.id) for code in club.SELF if (r := club.role_for(store, g, code))]
    if len(taken) != len(set(taken)):
        raise Denied("Aynı rolü iki statüye bağlayamazsın.")
    if (
        any(code == "live" for code, _, _ in rows)
        and store.db.execute(
            "SELECT 1 FROM preferences WHERE guild=? AND key GLOB 'club_air:*'", (g.id,)
        ).fetchone()
    ):
        raise Denied("Şu an yayında olan üye var. Canlı rolünü yayın bitince değiştir.")
    return rows


# Eşleştirmeyi kaydeder. Yarıda hata olursa verilen rolleri ve kanal izinlerini geri alır. Eski
# rolü kimseden almaz ve silmez.
# Çağıran: services.systems_panel.update.
# Kullandığı: changes, database.store.Denied.
async def link(store, g, wanted, move):
    """Statüleri seçilen rollere bağla. Değişen statü ve rol verilen üye sayısını döndür."""
    async with club.locks[g.id]:
        rows = changes(store, g, wanted)
        pairs = [(code, old, new) for code, old, new in rows if old and new]
        gifts = []
        if move and pairs:
            if not g.chunked:
                raise Denied(
                    "Üye listesi alınamadı. Server Members Intent’i aç veya üyelere verme "
                    "seçeneğini kapat."
                )
            gifts = [
                (m, new)
                for _, old, new in pairs
                for m in old.members
                if not m.bot and not m.get_role(new.id)
            ]
        if len(gifts) > MOVE:
            raise Denied(
                f"{len(gifts)} üyeye rol verilmesi gerekiyor, tek seferde en fazla {MOVE} olabilir. "
                "Statüleri ayrı ayrı bağla veya üyelere verme seçeneğini kapat."
            )
        rooms = [
            (room, new, room.overwrites_for(old))
            for code, old, new in pairs
            if code in club.PUBLISHERS
            for name in club.ROOMS
            if (room := g.get_channel(int(store.get(g.id, "club_room:" + name, "0"))))
            and not room.overwrites_for(old).is_empty()
            and room.overwrites_for(new).is_empty()
        ]
        opened, given = [], []
        try:
            for room, new, rules in rooms:
                await room.set_permissions(new, overwrite=rules, reason="Hasan Basri • Yayın alanı")
                opened.append((room, new))
            for m, new in gifts:
                await m.add_roles(new, reason="Hasan Basri • Rol eşleştirme")
                given.append((m, new))
        except discord.HTTPException:
            for m, new in given:
                try:
                    await m.remove_roles(new, reason="Hasan Basri • Eşleştirme geri alındı")
                except discord.HTTPException:
                    continue
            for room, new in opened:
                try:
                    await room.set_permissions(new, overwrite=None)
                except discord.HTTPException:
                    continue
            raise
        for code, _, new in rows:
            store.put(g.id, "club_role:" + code, new.id if new else None)
            store.put(g.id, "club_link:" + code, new.id if new else None)
    return len(rows), len(given)
