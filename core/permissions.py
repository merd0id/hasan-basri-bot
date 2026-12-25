"""Komut, rol ve hedef üye için yetki sınırları."""

from time import monotonic

import discord

from core.config import BOT_NAME
from core.screens import ERROR, personal
from database.store import Denied

ChatChannel = discord.TextChannel | discord.VoiceChannel | discord.StageChannel


# Önce access ile kurucuyu, sonra kanal türünü denetler. Forum veya konu gibi yerlerde kilit ve
# yavaş mod çalışmadığı için kabul edilmez.
# Çağıran: cogs.admin.Admin.lock, cogs.admin.Admin.unlock, cogs.admin.Admin.slowmode,
# cogs.cleanup.verify.
# Kullandığı: access, database.store.Denied.
def owner_channel(interaction):
    """Kurucunun mesajları yönetebileceği sunucu sohbetini doğrula."""
    access(interaction, True)
    if not isinstance(interaction.channel, ChatChannel):
        raise Denied("Bir metin kanalında veya ses ya da sahne kanalının sohbetinde kullan.")
    return interaction.channel


# Seçili rolü moderatör rolünün sırasıyla karşılaştırır. Sıra bozulduysa None döner, böylece altta
# kalan bir rol yönetici yetkisi vermez.
# Çağıran: cogs.ticket_views.Request.on_submit, core.audit.usable, staff_level,
# services.live_panel.tickets ve 4 yer daha.
def admin_role(store, guild):
    """Kurucunun seçtiği yönetici rolü. Moderatör rolünün altına inerse geçersiz sayılır."""
    roles = store.roles(guild.id)
    chosen = store.get(guild.id, "admin_role")
    role = guild.get_role(int(chosen)) if chosen and roles else None
    moderator = guild.get_role(roles[0]) if role else None
    return role if moderator and role > moderator else None


# Kurucu, yönetici, moderatör sırasıyla bakar ve ilk eşleşeni döndürür. Komutlar, panel ve destek
# aynı sıralamayı buradan alır.
# Çağıran: cogs.automod.respond, cogs.content_guard.review, cogs.events.Events.ticket,
# cogs.events.Events.on_message ve 12 yer daha.
# Kullandığı: admin_role.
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


# Yetkili komutların ilk satırında çağrılır. Sunucuyu, düzeyi ve acil durumu sınar, uygun değilse
# Denied yükseltir. Acil durumda yetkililerin de durması, ele geçirilmiş bir yetkili hesabın
# zararını sınırlar.
# Çağıran: cogs.admin.Admin.logs, cogs.admin.Admin.search_logs, cogs.admin.Admin.settings,
# cogs.admin.Admin.emergency ve 75 yer daha.
# Kullandığı: database.store.Denied, staff_level.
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


# Rolün genel ve kanala özel izinlerini güvenli izin listesiyle karşılaştırır. Botun dağıttığı bir
# rol yanlışlıkla yönetim yetkisi taşırsa herkes yetkili olabilirdi.
# Çağıran: cogs.community.Community.validate, cogs.registration_setup.check_roles,
# cogs.registration_setup.check_guest, configure_roles ve 2 yer daha.
# Kullandığı: database.store.Denied.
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


# İki rolü safe_role ile sınar ve bot > moderatör > üye sırasını ister. Bot, kendi üstündeki rolü
# Discord kuralı gereği yönetemez.
# Çağıran: cogs.moderation.Moderation.setup, initial_setup, services.setup_panel.roles_save.
# Kullandığı: safe_role, database.store.Denied.
def configure_roles(guild, store, moderator, member):
    """Moderatör ve üye rollerini doğrulayıp kaydet."""
    safe_role(guild, moderator, moderator=True)
    safe_role(guild, member)
    if not guild.me.top_role > moderator > member:
        raise Denied(f"Rol sırası yukarıdan aşağıya {BOT_NAME} > Moderatör > Üye olmalı.")
    store.setup(guild.id, moderator.id, member.id)


# Roller zaten kayıtlıysa dokunmaz, değilse ortamdan gelen kimliklerle kurar. Kurucunun sonradan
# yaptığı seçimi ezmemek için yalnızca bir kez çalışır.
# Çağıran: core.bot.Bot.check_setup.
# Kullandığı: configure_roles.
def initial_setup(guild, store, role_ids):
    """İlk kurulum ayarlarını uygula."""
    if not role_ids or store.roles(guild.id):
        return False
    moderator, member = (guild.get_role(role_id) for role_id in role_ids)
    configure_roles(guild, store, moderator, member)
    return True


# Kurucuya, bota, kendine ve üst roldekilere işlemi reddeder. Yetkililerin birbirine ceza vermesi
# de burada engellenir. Ret durumunda Denied yükselir.
# Çağıran: cogs.policy.target, services.moderation.perform, services.registration.Registry.decide,
# services.reports.remove ve 1 yer daha.
# Kullandığı: database.store.Denied.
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


# /komutayar ile kaydedilen rol ve kanal sınırını okur. Sınır yoksa True döner. Yalnızca erişimi
# daraltır, tek başına yetki vermez.
# Çağıran: cogs.arcade.Wardrobe.apply, cogs.arcade.Counter.pick, cogs.cleanup.verify,
# cogs.community.Community.profile ve 22 yer daha.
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
    "Mesajlarını temizle": ("temizle",),
    "Yetkiliye bildir": (),
    "Yıldız ver / geri al": ("topluluk",),
    "Etkinlik yanıtları": ("topluluk",),
    "Buradan sonrasını temizle": ("temizle",),
}


# Discord komutlarının tümünü çalışmadan önce karşılayan ağaç. create_bot tarafından tree_cls
# olarak verilir.
# Kullanan: core.bot.create_bot.
# Temel sınıf: discord.app_commands.CommandTree.
class PolicyTree(discord.app_commands.CommandTree):
    # Süre ölçümünü başlatır, sonra komutun veya sağ tık menüsünün karşılık geldiği komutların
    # sınırına bakar. Uygun değilse kişisel uyarı yollar ve False döner, komut hiç çalışmaz.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: policy_allows, core.screens.personal.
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
