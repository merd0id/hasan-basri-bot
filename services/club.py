"""Kurucu tarafından açılan topluluk rolleri ve yayın alanı."""

import asyncio
import logging
import time
from collections import defaultdict

import discord

from database.store import Denied

log = logging.getLogger(__name__)
locks = defaultdict(asyncio.Lock)
GAMES = (
    "Valorant",
    "CS2",
    "Minecraft",
    "GTA V",
    "FiveM",
    "Rust",
    "PUBG",
    "PUBG Mobile",
    "League of Legends",
    "Fortnite",
    "Dota 2",
    "Apex Legends",
    "Path of Exile 2",
    "World of Warcraft",
    "EA Sports FC",
    "Rocket League",
    "Roblox",
    "Overwatch 2",
    "Call of Duty",
    "Teamfight Tactics",
)
PUBLISHERS = ("streamer", "creator")
SPECIAL = {
    "streamer": "Yayıncı",
    "creator": "Partner Yayıncı",
    "partner": "Partner",
    "designer": "Tasarımcı",
    "dev": "Geliştirici",
    "honor": "Onur Üyesi",
    "guest": "Misafir",
    "veteran": "Veteran",
    "active": "Aktif Üye",
    "champion": "Şampiyon",
    "monthly": "Ayın Üyesi",
}
SELF = {"notify": "Yayın Bildirimi", **{"game_" + game: game for game in GAMES}}
NAMES = {**SPECIAL, **SELF, "live": "Canlı Yayında"}
# Yeni statü rolleri bu renklerle açılır. Oyun ve bildirim rolleri renksiz kalır.
COLORS = {
    "streamer": 0x9B5CFF,
    "creator": 0xD65CFF,
    "partner": 0x3BA5FF,
    "designer": 0xFF7AB8,
    "dev": 0x2ED3A6,
    "honor": 0xFFC83D,
    "guest": 0x9AA7B8,
    "veteran": 0xD08A4E,
    "active": 0x5FD068,
    "champion": 0xFF9F1C,
    "monthly": 0xFFE066,
    "live": 0xFF3B4E,
}
ROOMS = (
    "canlı-yayınlar",
    "yayıncı-duyuruları",
    "klipler",
    "yayın-takvimi",
    "yayın-sohbet",
    "Yayın Odası",
    "yayıncı-kulis",
)


def role_for(store, g, code):
    rid = store.get(g.id, "club_role:" + code)
    return g.get_role(int(rid)) if rid else None


# Kurucu rolü Discord'da yeniden adlandırabilir. Açılmamış rolde hazır ad kullanılır.
# Çağıran: services.role_looks.overview, services.systems_panel, services.panel_history.compare,
# cogs.community.
# Kullandığı: role_for.
def label(store, g, code):
    """Rolün Discord'daki güncel adı."""
    role = role_for(store, g, code)
    return role.name if role else NAMES[code]


def reserved(store, gid, rid):
    return store.db.execute(
        "SELECT 1 FROM preferences WHERE guild=? AND key GLOB 'club_role:*' AND value=?",
        (gid, str(rid)),
    ).fetchone()


# Statü rolünün yayın alanında veya kurucunun bağladığı rolün herhangi bir kanalda taşıyabileceği
# izinler.
ROOM_ACCESS = discord.Permissions(
    view_channel=True,
    send_messages=True,
    read_message_history=True,
    connect=True,
    speak=True,
    attach_files=True,
    embed_links=True,
)
LINK_ACCESS = ROOM_ACCESS | discord.Permissions(
    add_reactions=True,
    external_emojis=True,
    external_stickers=True,
    send_messages_in_threads=True,
    create_public_threads=True,
    send_voice_messages=True,
    send_polls=True,
    use_application_commands=True,
    use_voice_activation=True,
    stream=True,
    change_nickname=True,
)


# Elle açılan roller çoğunlukla @everyone izinlerinin kopyasını taşır, bu ek yetki sayılmaz.
# Çağıran: check, services.role_links.obstacle, services.role_order.movable.
def extra(g, role):
    """Rolün herkeste bulunmayan izinleri."""
    value = role.permissions.value
    return value and value & ~g.default_role.permissions.value


# Rolün güvenle verilebileceğini denetler. Kurucunun bağladığı rol kendi kanallarına erişim
# verebilir ama yönetim izni taşıyamaz.
# Çağıran: change, hub, sync_live, services.role_links.changes, services.role_looks.
# Kullandığı: extra, database.store.Denied.
def check(store, g, role, code, linked=False):
    if (
        not role
        or role.managed
        or role.is_default()
        or extra(g, role)
        or role >= g.me.top_role
        or role.id in (store.roles(g.id) or ())
    ):
        raise Denied("Rol eksik, yetkili veya botun yönetim sınırı dışında.")
    allowed = (
        {int(store.get(g.id, "club_room:" + name, "0")) for name in ROOMS}
        if code in PUBLISHERS
        else set()
    )
    linked = linked or store.get(g.id, "club_link:" + code) == str(role.id)
    for c in g.channels:
        grant = c.overwrites_for(role).pair()[0]
        if linked and grant.is_subset(LINK_ACCESS):
            continue
        if grant.value and (c.id not in allowed or not grant.is_subset(ROOM_ACCESS)):
            raise Denied("Rolde beklenmeyen kanal izni var. Önce izinleri incele.")


async def create(store, g, code):
    async with locks[g.id]:
        if (
            code not in NAMES
            or role_for(store, g, code)
            or any(r.name == NAMES[code] for r in g.roles)
        ):
            raise Denied("Rol zaten var veya seçim geçersiz. Mevcut roller otomatik bağlanmaz.")
        role = await g.create_role(
            name=NAMES[code],
            permissions=discord.Permissions.none(),
            colour=discord.Colour(COLORS.get(code, 0)),
            reason="Hasan Basri • Topluluk",
        )
        store.put(g.id, "club_role:" + code, role.id)


async def change(store, g, uid, code, days=0, remove=False, *, personal=False):
    if (
        code not in (SELF if personal else SPECIAL)
        or not 0 <= days <= 365
        or (code == "guest" and not days and not remove)
    ):
        raise Denied("Geçerli bir rol ve süre seç. Misafir için süre zorunlu.")
    async with locks[g.id]:
        member = await g.fetch_member(uid)
        role = role_for(store, g, code)
        key = f"club_until:{uid}:{code}"
        if not remove:
            check(store, g, role, code)
            ids = store.roles(g.id)
            if member.bot or not ids or not member.get_role(ids[1]):
                raise Denied("Önce üye kaydı onaylanmalı.")
            await member.add_roles(role, reason="Topluluk tercihi")
        elif role and member.get_role(role.id):
            await member.remove_roles(role, reason="Topluluk rolü kaldırıldı")
        store.put(g.id, key, int(time.time()) + days * 86400 if days and not remove else None)


async def expire(store, g):
    rows = store.db.execute(
        "SELECT key,value FROM preferences WHERE guild=? AND key GLOB 'club_until:*' AND CAST(value AS INTEGER)<=unixepoch()",
        (g.id,),
    ).fetchall()
    for key, stamp in rows:
        _, uid, code = key.split(":")
        async with locks[g.id]:
            if store.get(g.id, key) != stamp:
                continue
            try:
                role = role_for(store, g, code)
                if role:
                    member = await g.fetch_member(int(uid))
                    if member.get_role(role.id):
                        await member.remove_roles(role, reason="Topluluk süresi doldu")
            except discord.NotFound as exc:
                if exc.code != 10007:
                    continue
            except discord.HTTPException:
                log.warning("Süreli rol tekrar denenecek • %s", g.id)
                continue
            store.put(g.id, key, None)


ICONS = ("🔴", "📢", "🎬", "📅", "💬", "🎙", "🔒")


async def hub(store, g):
    async with locks[g.id]:
        ids = store.roles(g.id)
        member = ids and g.get_role(ids[1])
        publishers = [role_for(store, g, k) for k in PUBLISHERS]
        if not member or member.is_default() or not all(publishers):
            raise Denied("Önce Üye, Yayıncı ve Partner Yayıncı rollerini hazırla.")
        for code, r in zip(PUBLISHERS, publishers, strict=True):
            check(store, g, r, code)
        category = g.get_channel(int(store.get(g.id, "club_category", "0")))
        base = {
            g.default_role: discord.PermissionOverwrite(view_channel=False),
            g.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, embed_links=True, attach_files=True
            ),
        }
        if not category:
            category = await g.create_category("Yayın Merkezi", overwrites=base)
            store.put(g.id, "club_category", category.id)
        for index, name in enumerate(ROOMS):
            key = "club_room:" + name
            if g.get_channel(int(store.get(g.id, key, "0"))):
                continue
            rules = base.copy()
            if index != 6:
                rules[member] = discord.PermissionOverwrite(
                    view_channel=True,
                    read_message_history=True,
                    send_messages=index in (2, 4, 5),
                    send_messages_in_threads=False,
                    create_public_threads=False,
                    create_private_threads=False,
                    connect=index == 5,
                    speak=False,
                )
            if index:
                for r in publishers:
                    rules[r] = discord.PermissionOverwrite(
                        view_channel=True,
                        read_message_history=True,
                        send_messages=True,
                        attach_files=True,
                        embed_links=True,
                        connect=index == 5,
                        speak=index == 5,
                    )
            make = g.create_voice_channel if index == 5 else g.create_text_channel
            channel = await make(ICONS[index] + name, category=category, overwrites=rules)
            store.put(g.id, key, channel.id)


async def sync_live(store, g):
    """Birden fazla platform açıkken son yayın bitene kadar rolü koru."""
    role = role_for(store, g, "live")
    if not role:
        return
    active = set()
    for platform, target in store.db.execute(
        "SELECT platform,target FROM feeds WHERE guild=? AND platform IN ('kick','twitch')", (g.id,)
    ).fetchall():
        suffix = f"{platform}:{target}"
        uid = store.get(g.id, "club_bind:" + suffix)
        if uid and store.get(g.id, "air:" + suffix):
            active.add(int(uid))
    previous = {
        int(key.split(":")[1])
        for (key,) in store.db.execute(
            "SELECT key FROM preferences WHERE guild=? AND key GLOB 'club_air:*'", (g.id,)
        )
    }
    for uid in active | previous:
        try:
            user = g.get_member(uid) or await g.fetch_member(uid)
            ids = store.roles(g.id)
            eligible = (
                uid in active
                and ids
                and user.get_role(ids[1])
                and not user.bot
                and any((r := role_for(store, g, k)) and user.get_role(r.id) for k in PUBLISHERS)
            )
            if eligible:
                check(store, g, role, "live")
                if not user.get_role(role.id):
                    await user.add_roles(role, reason="Canlı yayın başladı")
            elif uid in previous and user.get_role(role.id):
                await user.remove_roles(role, reason="Canlı yayın bitti")
            if bool(eligible) != (uid in previous):
                store.put(g.id, f"club_air:{uid}", 1 if eligible else None)
        except (Denied, discord.HTTPException):
            log.warning("Yayın rolü güncellenemedi • %s", g.id)
