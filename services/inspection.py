"""Kurucu denetimi. Eksik önbelleği kullanılmayan rol olarak yorumlama."""

from core.audit import LOG_NAMES, destination
from services.member_colors import PALETTE, custom_colors


def inspect_guild(bot, g):
    store = bot.store
    issues = []
    ids = store.roles(g.id)
    me = g.me
    if not ids or not all(map(g.get_role, ids)):
        issues.append("Üye veya moderatör rolü eksik · /kurulum")
    elif not me.top_role > g.get_role(ids[0]) > g.get_role(ids[1]):
        issues.append("Rol sırası Hasan Basri > Moderatör > Üye olmalı.")
    for perm, label in (
        ("manage_roles", "Rolleri yönet"),
        ("view_audit_log", "Denetim kaydını görüntüle"),
        ("manage_channels", "Kanalları yönet"),
        ("manage_messages", "Mesajları yönet"),
    ):
        if not getattr(me.guild_permissions, perm, False):
            issues.append("Eksik izin · " + label)
    cfg = store.get(g.id, "registration")
    if cfg:
        values = cfg.split(",")
        for index, value in enumerate(values):
            if not value.isdigit() or not (g.get_channel if index < 4 else g.get_role)(int(value)):
                issues.append("Kayıt kanalı veya rolü eksik · /kayıtkur")
                break
    routes = {}
    for key, label in LOG_NAMES.items():
        channel, reason = destination(bot, g, key)
        routes[label] = channel.name if channel else reason
        if not channel and reason != "Kapalı":
            issues.append(f"{label} · {reason}")
    unused = []
    stale = []
    for name in PALETTE | custom_colors(store, g.id):
        value = store.get(g.id, "palette:" + name)
        if value:
            role = g.get_role(int(value))
            if not role:
                stale.append(name)
            elif g.chunked and not role.members:
                unused.append(name)
    dead = sum(
        not g.get_role(int(key[5:]))
        for (key,) in store.db.execute(
            "SELECT key FROM preferences WHERE guild=? AND key LIKE 'role:%' AND value='1'", (g.id,)
        )
        if key[5:].isdigit()
    )
    if dead:
        issues.append(f"Silinmiş rol bağlantısı · {dead}")
    if stale:
        issues.append(f"Silinmiş renk rolü · {len(stale)}")
    return {
        "issues": issues,
        "routes": routes,
        "unused": unused,
        "stale": stale,
        "complete": g.chunked,
    }
