"""Geçici ses odalarında sahiplik, erişim ve panel işlemleri."""

import json
import logging

import discord

from cogs.hub import View, module
from core.errors import error
from core.ui import confirm, reply
from database.store import Denied

log = logging.getLogger(__name__)


def owned(store, gid, uid):
    """Üyenin sahip olduğu odayı bul."""
    return [
        int(k[5:])
        for (k,) in store.db.execute(
            "SELECT key FROM preferences WHERE guild=? AND key GLOB 'room:[0-9]*' AND value=?",
            (gid, str(uid)),
        )
        if k[5:].isdigit()
    ]


def forget(store, gid, cid):
    """Silinen odanın sahiplik kaydını kaldır."""
    with store.db:
        store.db.execute(
            "DELETE FROM preferences WHERE guild=? AND key IN (?,?)",
            (gid, f"room:{cid}", f"locked_room:{cid}"),
        )


def saved(store, gid, uid):
    """Üyenin son oda tercihlerini getir."""
    return json.loads(store.get(gid, f"roompref:{uid}", "{}"))


def save(store, gid, uid, **changes):
    """Verilen tercihleri yaz, diğerlerini koru."""
    store.put(gid, f"roompref:{uid}", json.dumps(saved(store, gid, uid) | changes))


def befriend(store, gid, uid, friend, keep):
    """Davet edilen üyeyi sonraki odalar için hatırla veya listeden çıkar."""
    friends = [f for f in saved(store, gid, uid).get("friends", []) if f != friend]
    save(store, gid, uid, friends=(friends + [friend])[-20:] if keep else friends)


def restored(store, guild, member):
    """Tercihleri yeni oda ayarlarına çevir. Üyeliği biten arkadaşlar atlanır."""
    pref = saved(store, guild.id, member.id)
    if not pref:
        return {}, {}
    rid = store.roles(guild.id)[1]
    allow = discord.PermissionOverwrite(view_channel=True, connect=True)
    users = [guild.get_member(uid) for uid in pref.get("friends", [])]
    rules = {u: allow for u in users if u and u.get_role(rid)}
    role = guild.get_role(rid)
    if pref.get("open") and role and not role.is_default():
        rules[role] = allow
    options = {"name": pref["name"]} if pref.get("name") else {}
    if pref.get("limit"):
        options["user_limit"] = pref["limit"]
    return options, rules


def current_room(i):
    """İşlem yapılan odayı ve sahipliğini doğrula."""
    s = module(i, "room")
    room = i.user.voice and i.user.voice.channel
    if not room or s.get(i.guild_id, f"room:{room.id}") != str(i.user.id):
        raise Denied("Yalnızca bulunduğun odanın sahibi yönetebilir.")
    return room


def eligible(store, room, user):
    """Oda yönetimine uygun üyeleri belirle."""
    roles = store.roles(room.guild.id)
    return (
        roles
        and not user.bot
        and user in room.members
        and user.get_role(roles[1])
        and room.overwrites_for(user).connect is not False
        and not owned(store, room.guild.id, user.id)
    )


async def transfer_room(store, room, user):
    """Oda sahipliğini başka üyeye geçir."""
    if not eligible(store, room, user):
        raise Denied("Odada bulunan, başka odası olmayan onaylı bir üye seç.")
    await room.set_permissions(user, view_channel=True, connect=True)
    store.put(room.guild.id, f"room:{room.id}", user.id)


async def reconcile(store, room):
    """Kayıtlı odalarla gerçek kanalları karşılaştır."""
    gid = room.guild.id
    owner = store.get(gid, f"room:{room.id}")
    if not owner or room.guild.unavailable:
        return
    # Üye önbelleği eksik olsa bile ses durumları dolu bir odayı silmemizi engeller.
    if not room.voice_states:
        await room.delete(reason="Boş özel oda")
        forget(store, gid, room.id)
    elif int(owner) not in room.voice_states:
        successor = next((m for m in room.members if eligible(store, room, m)), None)
        if successor:
            await transfer_room(store, room, successor)
            await send_panel(room, successor)


async def send_panel(room, owner):
    """Oda yönetim panelini gönder."""
    try:
        await room.send(
            f"🎧 **Özel oda** • <@{owner.id}>\nOdayı aşağıdan yönet. Son kişi ayrıldığında oda silinir. Paneli yeniden açmak için /odapaneli yaz.",
            view=RoomControls(),
            allowed_mentions=discord.AllowedMentions.none(),
        )
    except discord.HTTPException:
        log.warning("Oda paneli gönderilemedi • %s", room.id)


class EditRoom(discord.ui.Modal, title="Oda ayarları"):
    name = discord.ui.TextInput(label="Oda adı", max_length=70)
    limit = discord.ui.TextInput(label="Kişi sınırı (0 sınırsız)", max_length=2)

    def __init__(self, room):
        """Odanın mevcut değerlerini düzenleme formuna yükle."""
        super().__init__()
        self.cid = room.id
        self.name.default = room.name[:70]
        self.limit.default = str(room.user_limit)

    async def on_error(self, i, exc):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)

    async def on_submit(self, i):
        """Formdaki oda ayarlarını uygula."""
        room = current_room(i)
        if room.id != self.cid or not self.limit.value.isdecimal() or not self.name.value.strip():
            raise Denied("Odayı, adı ve 0–99 arasındaki sınırı kontrol et.")
        await i.response.defer(ephemeral=True, thinking=True)
        await room.edit(name=self.name.value.strip(), user_limit=int(self.limit.value))
        save(
            i.client.store,
            i.guild_id,
            i.user.id,
            name=self.name.value.strip(),
            limit=int(self.limit.value),
        )
        await reply(i, "Oda güncellendi", f"{room.mention} · Sonraki odanda da kullanılacak.")


class RoomControls(View):
    def __init__(self, cid=None):
        """Kanal kimliği verilmediğinde kalıcı oda denetimlerini kur."""
        super().__init__(timeout=None if cid is None else 180)
        self.cid = cid

    async def interaction_check(self, i):
        """Başka bir odanın panelinden işlem yapılmasını engelle."""
        if current_room(i).id != (self.cid or i.channel_id):
            raise Denied("Bu panel başka bir odaya ait.")
        return True

    @discord.ui.button(emoji="🚫", label="Yasak listesi", custom_id="hb:room:list", row=0)
    async def blocked(self, i, b):
        """Bağlantısı engellenmiş hesapları listele."""
        room = current_room(i)
        ids = [
            target.id
            for target, rule in room.overwrites.items()
            if not isinstance(target, discord.Role)
            and target.id != i.guild.id
            and rule.connect is False
        ]
        await reply(
            i,
            f"Oda yasakları • {len(ids)}",
            " · ".join(f"<@{uid}>" for uid in ids) or "Yasaklı üye yok.",
        )

    @discord.ui.button(emoji="✏️", label="İsim ve limit", custom_id="hb:room:edit", row=0)
    async def edit(self, i, b):
        """Oda düzenleme formunu aç."""
        await i.response.send_modal(EditRoom(current_room(i)))

    @discord.ui.button(emoji="🔐", label="Davet kilidi", custom_id="hb:room:lock", row=0)
    async def lock(self, i, b):
        """Odaya bağlanma iznini değiştir."""
        key = f"locked_room:{current_room(i).id}"
        s = i.client.store
        locked = not s.get(i.guild_id, key)
        s.put(i.guild_id, key, 1 if locked else None)
        await reply(i, "Davetler", "Yeni davetler durdu." if locked else "Davetler açıldı.")

    @discord.ui.button(emoji="🔒", label="Açık / Özel", custom_id="hb:room:privacy", row=0)
    async def privacy(self, i, b):
        """Odanın görünürlüğünü değiştir."""
        room = current_room(i)
        roles = i.client.store.roles(i.guild_id)
        role = roles and i.guild.get_role(roles[1])
        if not role or role.is_default():
            raise Denied("Onaylı üye rolünü kontrol et.")
        opened = room.overwrites_for(role).connect is not True
        await room.set_permissions(
            role,
            overwrite=discord.PermissionOverwrite(view_channel=True, connect=True)
            if opened
            else None,
        )
        save(i.client.store, i.guild_id, i.user.id, open=opened)
        await reply(
            i,
            "Oda erişimi",
            "Onaylı üyelere açık." if opened else "Yalnızca davetliler bağlanabilir.",
        )

    @discord.ui.button(
        label="Sil", style=discord.ButtonStyle.danger, custom_id="hb:room:delete", row=0
    )
    async def delete(self, i, b):
        """Özel odayı sil."""
        room = current_room(i)
        if await confirm(i, "Oda silinecek ve herkesin bağlantısı kesilecek."):
            if current_room(i).id != room.id:
                raise Denied("Oda değişti.")
            await room.delete(reason="Oda sahibinin isteği")
            forget(i.client.store, i.guild_id, room.id)

    @discord.ui.select(
        cls=discord.ui.UserSelect, placeholder="Davet et", custom_id="hb:room:invite", row=1
    )
    async def invite(self, i, select):
        """Seçilen üyeye oda erişimi ver."""
        guard = i.client.get_cog("Guard")
        await guard.invite.callback(guard, i, select.values[0])

    @discord.ui.select(
        cls=discord.ui.UserSelect, placeholder="Sahipliği devret", custom_id="hb:room:give", row=2
    )
    async def give(self, i, select):
        """Odayı seçilen üyeye devret."""
        await transfer_room(i.client.store, current_room(i), select.values[0])
        await reply(i, "Özel oda", "Sahiplik devredildi.")

    @discord.ui.select(
        cls=discord.ui.UserSelect,
        placeholder="Çıkar ve daveti kaldır",
        custom_id="hb:room:kick",
        row=3,
    )
    async def kick(self, i, select):
        """Üyeyi odadan çıkar."""
        await self.remove(i, select.values[0], False)

    @discord.ui.select(
        cls=discord.ui.UserSelect,
        placeholder="Oda yasağını aç / kaldır",
        custom_id="hb:room:ban",
        row=4,
    )
    async def ban(self, i, select):
        """Üyenin odaya yeniden girmesini engelle."""
        await self.remove(i, select.values[0], True)

    async def remove(self, i, user, ban):
        """Hedefi doğrula ve gerekirse bağlantı iznini kapat."""
        room = current_room(i)
        if (
            not isinstance(user, discord.Member)
            or user.bot
            or user.id in (i.user.id, i.guild.owner_id)
            or user.guild_permissions.administrator
        ):
            raise Denied("Bu üyeyi seçemezsin.")
        blocked = room.overwrites_for(user).connect is False
        if not ban and (
            blocked or (user not in room.members and room.overwrites_for(user).connect is not True)
        ):
            raise Denied("Bir oda üyesi veya davetli seç.")
        deny = ban and not blocked
        await room.set_permissions(
            user,
            overwrite=discord.PermissionOverwrite(view_channel=False, connect=False)
            if deny
            else None,
        )
        befriend(i.client.store, i.guild_id, i.user.id, user.id, False)
        if (deny or not ban) and user.voice and user.voice.channel == room:
            await user.move_to(None, reason="Özel oda erişimi")
        await reply(
            i,
            "Oda erişimi",
            "Yasaklandı." if deny else "Yasak kaldırıldı." if ban else "Davet kaldırıldı.",
        )
