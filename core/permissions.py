"""Komut, rol ve hedef üye için yetki sınırları."""

from time import monotonic

import discord

from core.config import BOT_NAME
from core.screens import ERROR, personal
from database.store import Denied

ChatChannel = discord.TextChannel | discord.VoiceChannel | discord.StageChannel


def owner_channel(interaction):
    """Kurucunun mesajları yönetebileceği sunucu sohbetini doğrula."""
    access(interaction, True)
    if not isinstance(interaction.channel, ChatChannel):
        raise Denied("Bir metin kanalında veya ses ya da sahne kanalının sohbetinde kullan.")
    return interaction.channel


def admin_role(store, guild):
    """Kurucunun seçtiği yönetici rolü. Moderatör rolünün altına inerse geçersiz sayılır."""
    roles = store.roles(guild.id)
    chosen = store.get(guild.id, "admin_role")
    role = guild.get_role(int(chosen)) if chosen and roles else None
    moderator = guild.get_role(roles[0]) if role else None
    return role if moderator and role > moderator else None


def staff_level(store, guild, member):
    """Üyenin yetki düzeyi: "owner", "admin", "mod" veya None. Acil durumu çağıran denetler."""
    if member.id == guild.owner_id:
        return "owner"
    if (role := admin_role(store, guild)) and member.get_role(role.id):
        return "admin"
    roles = store.roles(guild.id)
    if roles and guild.get_role(roles[0]) and member.get_role(roles[0]):
        return "mod"
    return None


def access(interaction, owner_only=False, *, admin=False):
    """Sunucu, kurucu ve rol bilgilerini yetki denetiminden sonra döndür.

    owner_only=True yalnızca kurucuya izin verir. admin=True yöneticiyi de kabul eder. Başarıda (sunucu, kurucu_mu, roller) döner. Ret durumunda Denied yükselir.
    """
    guild = interaction.guild
    if not guild or guild.id not in interaction.client.allowed:
        raise Denied("Bu sunucu etkin değil.")
    owner = interaction.user.id == guild.owner_id
    if owner_only and not owner and not admin:
        raise Denied("Yalnızca sunucu sahibi kullanabilir.")
    level = staff_level(interaction.client.store, guild, interaction.user)
    if owner_only and level not in ("owner", "admin"):
        raise Denied("Yalnızca sunucu sahibi veya yönetici kullanabilir.")
    if not level:
        raise Denied("Moderatör yetkin yok.")
    roles = interaction.client.store.roles(guild.id)
    if not owner and interaction.client.store.get(guild.id, "emergency"):
        raise Denied("Acil durum açık. Sadece sunucu sahibi işlem yapabilir.")
    return guild, owner, roles


def safe_role(guild, role, *, moderator=False, registration=False):
    """Yönetilecek rolün güvenli olduğunu doğrula."""
    if not role or role.is_default() or role.managed:
        raise Denied("Normal bir sunucu rolü seç.")
    # Yalnızca temel sohbet, ses ve görüntüleme izinlerini kabul et.
    safe = discord.Permissions.none()
    safe.update(
        view_audit_log=moderator,
        use_embedded_activities=registration,
        view_guild_insights=registration,
        view_channel=True,
        send_messages=True,
        read_message_history=True,
        add_reactions=True,
        embed_links=True,
        attach_files=True,
        connect=True,
        speak=True,
        stream=True,
        use_voice_activation=True,
        use_application_commands=True,
        send_messages_in_threads=True,
        external_emojis=True,
        external_stickers=True,
        request_to_speak=True,
        create_instant_invite=True,
        change_nickname=True,
    )
    for permissions in [role.permissions] + [
        channel.overwrites_for(role).pair()[0] for channel in guild.channels
    ]:
        if permissions.value & ~safe.value:
            raise Denied(
                "Rolde izin listesi dışında yetkiler var. Boş bir rol kullan veya kanal izinlerini kontrol et."
            )


def configure_roles(guild, store, moderator, member):
    """Moderatör ve üye rollerini doğrulayıp kaydet."""
    safe_role(guild, moderator, moderator=True)
    safe_role(guild, member)
    if not guild.me.top_role > moderator > member:
        raise Denied(f"Rol sırası yukarıdan aşağıya {BOT_NAME} > Moderatör > Üye olmalı.")
    store.setup(guild.id, moderator.id, member.id)


def initial_setup(guild, store, role_ids):
    """İlk kurulum ayarlarını uygula."""
    if not role_ids or store.roles(guild.id):
        return False
    moderator, member = (guild.get_role(role_id) for role_id in role_ids)
    configure_roles(guild, store, moderator, member)
    return True


def check_target(guild, actor, target, owner, moderator_id):
    """İşlem hedefini rol hiyerarşisine göre denetle."""
    if target.bot or target.id in (guild.owner_id, actor.id):
        raise Denied("Bu üyeye işlem yapılamaz.")
    if target.top_role >= guild.me.top_role:
        raise Denied("Botun rolü hedefin üzerinde olmalı.")
    if not owner and (
        target.get_role(moderator_id)
        or target.top_role >= guild.get_role(moderator_id)
        or target.guild_permissions.administrator
    ):
        raise Denied("Yetkililere veya eşit ve üst rollere işlem yapamazsın.")


def policy_allows(i, name):
    """Komuta özgü rol ve kanal koşullarını değerlendir."""
    import json

    if not i.guild or i.guild_id not in i.client.allowed:
        return False
    if i.user.id == i.guild.owner_id:
        return True
    # Bu filtre erişimi daraltır. Her komut kendi işlem yetkisini ayrıca denetler.
    raw = i.client.store.get(i.guild_id, "policy:" + name)
    if not raw:
        return True
    role, channel = json.loads(raw)
    return (not role or bool(i.user.get_role(role))) and (not channel or i.channel_id == channel)


# Sağ tık menüleri, karşılık gelen slash komutlarının /komutayar sınırlarını da uygular.
MENUS = {
    "Profili gör": ("kullanıcıbilgi",),
    "Sicili aç": ("sicil",),
    "Uyar": ("uyar",),
    "Sustur": ("sustur",),
    "Yetkiliye bildir": (),
    "Yıldız ver / geri al": ("topluluk",),
    "Etkinlik yanıtları": ("topluluk",),
}


class PolicyTree(discord.app_commands.CommandTree):
    async def interaction_check(self, interaction):
        """Etkileşimi işleme almadan önce erişimi denetle."""
        if interaction.type != discord.InteractionType.application_command:
            return True
        if hasattr(interaction, "extras"):
            interaction.extras["hb_start"] = monotonic()
        name = interaction.data.get("name", "")
        # Sunucu denetimi, ek sınırı olmayan menülerde de çalışmalı.
        if not all(policy_allows(interaction, n) for n in MENUS.get(name) or (name,)):
            await personal(
                interaction,
                "Bu komut mevcut rolünle veya bu kanalda kullanılamıyor.",
                seconds=ERROR,
            )
            return False
        return True
