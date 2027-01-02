"""Seviye ve vakit duyurularının kanallarını tek kategoride kurar."""

import asyncio
import json
from collections import defaultdict

import discord

from database.store import Denied
from services import vakit

CATEGORY = "Seviye ve Vakit"
REASON = "Hasan Basri • Seviye ve vakit kanalları"
# Ad, açıklama ve üyelerin yazıp yazamayacağı
ROOMS = {
    "level": ("🏆・seviye", "Seviye atlayan üyeler burada paylaşılır.", False),
    "time": ("⏳・vakit", "Vakit basamakları ve haftanın yıldızları.", False),
    "commands": ("🤖・komutlar", "Bot komutları burada. Liste için /yardım yaz.", True),
}
locks = defaultdict(asyncio.Lock)


# Kanalın bağlı olduğu ayarı okur. Silinmiş kanal yok sayılır.
# Çağıran: build.
# Kullandığı: services.vakit.program.
def linked(store, g, code):
    """Bağlı kanal veya None."""
    if code == "time":
        cid = vakit.program(store, g.id)["channel"]
    else:
        cid = store.get(g.id, {"level": "level_channel", "commands": "progress_commands"}[code])
    return g.get_channel(int(cid or 0))


# Açılan kanalı ilgili duyuruya bağlar. Vakit programının açık veya kapalı olması değişmez.
# Çağıran: build.
# Kullandığı: services.vakit.program.
def bind(store, g, code, cid):
    if code == "time":
        settings = vakit.program(store, g.id) | {"channel": cid}
        store.put(g.id, "time_program", json.dumps(settings))
    else:
        store.put(g.id, {"level": "level_channel", "commands": "progress_commands"}[code], cid)


# Duyuru kanallarında yalnızca bot, komut kanalında üyeler de yazar. Kayıtsızlar görmez.
# Çağıran: build.
def rules(g, member, writable):
    return {
        g.default_role: discord.PermissionOverwrite(view_channel=False),
        g.me: discord.PermissionOverwrite(
            view_channel=True, send_messages=True, embed_links=True, attach_files=True
        ),
        member: discord.PermissionOverwrite(
            view_channel=True,
            read_message_history=True,
            send_messages=writable,
            use_application_commands=writable,
            create_public_threads=False,
            create_private_threads=False,
            send_messages_in_threads=False,
        ),
    }


# Eksik kanalları seçilen kategoride açar ve duyurulara bağlar. Zaten bağlı kanalın izinlerine
# dokunmaz, istenirse yalnızca kategorisini değiştirir. Yarıda kalan kurulum kaldığı yerden sürer.
# Çağıran: services.setup_panel.progress_create.
# Kullandığı: linked, bind, rules, database.store.Denied.
async def build(store, g, category, move):
    """Açılan, taşınan ve yerinde kalan kanal adlarını döndür."""
    async with locks[g.id]:
        ids = store.roles(g.id)
        member = ids and g.get_role(ids[1])
        if not member or member.is_default():
            raise Denied("Önce Temel roller bölümünden Üye rolünü seç.")
        if not g.me.guild_permissions.manage_channels:
            raise Denied("Bota Kanalları Yönet izni ver.")
        found = {code: linked(store, g, code) for code in ROOMS}
        if not category:
            category = g.get_channel(int(store.get(g.id, "progress_category") or 0))
        incoming = {
            code
            for code, room in found.items()
            if not room or (move and (not category or room.category_id != category.id))
        }
        made, moved = [], []
        if incoming:
            if category and len(category.channels) + len(incoming) > 50:
                raise Denied("Bu kategoride yer yok. Bir kategoride en fazla 50 kanal olabilir.")
            if not category:
                category = await g.create_category(
                    CATEGORY, overwrites=rules(g, member, False), reason=REASON
                )
                store.put(g.id, "progress_category", category.id)
            for code, (name, topic, writable) in ROOMS.items():
                if code not in incoming:
                    continue
                if room := found[code]:
                    await room.edit(category=category, sync_permissions=False, reason=REASON)
                    moved.append(room.name)
                    continue
                room = await g.create_text_channel(
                    name,
                    category=category,
                    topic=topic,
                    overwrites=rules(g, member, writable),
                    reason=REASON,
                )
                bind(store, g, code, room.id)
                made.append(room.name)
        kept = [found[code].name for code in ROOMS if code not in incoming]
    return made, moved, kept
