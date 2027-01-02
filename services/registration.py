"""Kayıt yetkisi, kanal gizliliği ve rol atama."""

import asyncio
import logging
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

import discord

from core.audit import audit_event
from core.audit_details import clean
from core.permissions import admin_role, check_target, safe_role, staff_level
from core.theme import GREEN, ORANGE, RED
from database.registration import Applications
from database.store import Denied
from services.member_log import person
from services.registration_cards import reminder_card

DEFAULT_NICK = "∮ {adı} {yaş}"


# Sunucunun takma ad biçimini okur, yoksa varsayılanı verir. Onay ve ayar ekranı aynı değeri
# kullanır.
# Çağıran: cogs.registration.ApplicationPreview.nickname, cogs.registration.Decision.card,
# cogs.registration_setup.NickEditor, cogs.registration_setup.SetupWizard ve 2 yer daha.
def nick_template(store, gid):
    return store.get(gid, "registration_nick") or DEFAULT_NICK


# Ad ve yaşı şablona yerleştirip Discord'un 32 karakter sınırına uydurur. Geçersiz şablonu onay
# sırasında değil, kaydederken yakalamayı sağlar.
# Çağıran: cogs.registration.ApplicationPreview.nickname, cogs.registration.Decision.card,
# cogs.registration_setup.NickEditor.on_submit, cogs.registration_setup.SetupWizard ve 3 yer daha.
# Kullandığı: database.store.Denied.
def registration_nick(template, alias, age):
    """Sadece adı kısaltarak şablonun kalanını koru."""
    if (
        template.count("{adı}") != 1
        or template.count("{yaş}") > 1
        or re.search(r"[{}]", template.replace("{adı}", "").replace("{yaş}", ""))
        or any(not c.isprintable() or c in "@#:`" for c in template)
    ):
        raise Denied("Bir {adı} ve isteğe bağlı bir {yaş} kullan. Geçersiz karakterleri kaldır.")
    pattern = template.replace("{yaş}", str(age or ""))
    room = 32 - len(pattern.replace("{adı}", ""))
    if room < 2:
        raise Denied("Şablonu kısalt. Ad için en az iki karakter bırak.")
    name = " ".join(alias.split())[:room].strip()
    return pattern.replace("{adı}", name).strip()


# Kayıt sisteminin dört kanalını ve iki rolünü adlandırılmış alanlarda taşır. Virgülle saklanan
# ayarın sıra numarasıyla okunmasını önler.
# Kullanan: services.previews.signup, config.
@dataclass(frozen=True)
class Setup:
    public: int
    review: int
    results: int
    rules: int
    staff: int
    visitor: int


# Etkin sunucunun kayıt ayarını Setup nesnesine çevirir. Kurulum yoksa bütün kayıt akışları aynı
# anlaşılır hatayı verir.
# Çağıran: cogs.dashboard.Dashboard.perform, cogs.registration.module,
# cogs.registration.Entry.rules, cogs.registration.Decision.card ve 10 yer daha.
# Kullandığı: database.store.Denied, Setup.
def config(bot, guild):
    """Sunucuya özgü kayıt ayarlarını oku."""
    if not guild or guild.id not in bot.allowed:
        raise Denied("Sunucu etkin değil.")
    raw = bot.store.get(guild.id, "registration")
    if not raw:
        raise Denied("Bu sunucuda kayıt paneli henüz kurulmadı.")
    return Setup(*map(int, raw.split(",")))


# Kurucu, moderatör, yönetici veya kayıt yetkilisi olup olmadığını denetler. Acil durumda kararı
# yalnızca kurucuya bırakır.
# Çağıran: cogs.registration.ResultCard.load, cogs.registration.Review.review,
# cogs.registration.Decision.check, cogs.registration.Decision.save ve 8 yer daha.
# Kullandığı: config, database.store.Denied, core.permissions.staff_level.
def staff_access(bot, guild, actor):
    """Kayıt yetkilisinin erişimini doğrula."""
    cfg = config(bot, guild)
    roles = bot.store.roles(guild.id)
    if not roles:
        raise Denied("Önce /kurulum gerekli.")
    if actor.id == guild.owner_id:
        return roles
    if bot.store.get(guild.id, "emergency"):
        raise Denied("Acil durumda yalnızca sunucu sahibi karar verebilir.")
    if not staff_level(bot.store, guild, actor) and not (
        guild.get_role(cfg.staff) and actor.get_role(cfg.staff)
    ):
        raise Denied("Bu işlem için kayıt yetkisi gerekiyor.")
    return roles


# Başvuru veya sonuç kanalını göndermeden önce gizlilik ve bot izinleri açısından inceler. Kişisel
# yanıtların herkese açık kanala gitmesini önler.
# Çağıran: cogs.controls.Controls.setup_registration, cogs.registration.Registration.check_new,
# cogs.registration.Registration.edit_card, cogs.registration.Registration.refresh_archive ve 4 yer
# daha.
# Kullandığı: config, database.store.Denied, core.permissions.admin_role.
def private_channel(bot, guild, key):
    """İnceleme kanalının gizlilik koşullarını denetle."""
    cfg = config(bot, guild)
    channel = guild.get_channel(getattr(cfg, key))
    roles = bot.store.roles(guild.id)
    if not channel or not roles:
        raise Denied("Kayıt kanalı bulunamadı.")
    allowed = {cfg.staff, roles[0]}
    if admin := admin_role(bot.store, guild):
        allowed.add(admin.id)
    for role in guild.roles:
        if role.id in allowed or (role.tags and role.tags.bot_id == guild.me.id):
            continue
        if channel.permissions_for(role).view_channel and not (
            role.permissions.administrator or role.permissions.view_audit_log
        ):
            raise Denied("Kayıt kanalı yetkililere özel olmalı.")
    for subject, overwrite in channel.overwrites.items():
        if (
            not isinstance(subject, discord.Role)
            and overwrite.view_channel
            and subject.id not in (guild.owner_id, guild.me.id)
        ):
            raise Denied("Kayıt kanalında kişiye özel erişim var.")
    perms = channel.permissions_for(guild.me)
    if not (perms.send_messages and perms.embed_links and perms.read_message_history):
        raise Denied("Kayıt kanalında bot izinleri eksik.")
    return channel


# Üye, kayıtsız ve kayıt yetkilisi rollerinin varlığını, sırasını ve güvenliğini doğrular. Rol
# sırası bozuksa onay başlamaz.
# Çağıran: cogs.controls.Controls.setup_registration, cogs.dashboard.Dashboard.perform,
# cogs.registration.Registration.check_new, cogs.registration.Registration.status ve 6 yer daha.
# Kullandığı: config, database.store.Denied, core.permissions.safe_role.
def registration_roles(bot, guild):
    """Kayıtta kullanılacak rolleri çözümle."""
    cfg = config(bot, guild)
    roles = bot.store.roles(guild.id)
    if not roles:
        raise Denied("Önce /kurulum gerekli.")
    moderator, member = map(guild.get_role, roles)
    visitor = guild.get_role(cfg.visitor)
    staff = guild.get_role(cfg.staff)
    safe_role(guild, member, registration=True)
    if not (
        moderator
        and visitor
        and staff
        and not visitor.managed
        and not visitor.is_default()
        and guild.me.top_role > moderator > staff > member > visitor
        and guild.me.guild_permissions.manage_roles
    ):
        raise Denied("Bot izinlerini ve kayıt rollerinin sıralamasını kontrol et.")
    return member, visitor, staff


# Botların, kayıtlı üyelerin ve yetkili hesapların başvurmasını engeller. Form açılırken ve
# gönderilirken kullanılır.
# Çağıran: cogs.registration.Registration.check_new.
# Kullandığı: database.store.Denied.
def validate_applicant(guild, user, member, staff):
    """Başvuru sahibinin kayıt koşullarını denetle."""
    if user.bot or user.id == guild.owner_id or user.get_role(member.id):
        raise Denied("Bu hesap zaten kayıtlı veya başvuruya uygun değil.")
    if user.top_role >= staff or user.guild_permissions.administrator:
        raise Denied(
            "Rolün kayıt yetkilisiyle aynı veya daha üstte, bu yüzden form açılmıyor. "
            "Bir moderatörden seni **/onayla** ile kaydetmesini iste."
        )


# Formdaki doğum tarihinin yalnızca ay ve gününü ayırır. Tarih geçersizse boş döner ve onay işlemi
# etkilenmez.
# Çağıran: Registry.decide.
def birthday_key(text):
    """Başvurudaki GG.AA.YYYY tarihini doğum günü sisteminin AA-GG anahtarına çevir."""
    try:
        return datetime.strptime(text or "", "%d.%m.%Y").strftime("%m-%d")
    except ValueError:
        return None


# Elle kayıtta yazılan ad ve yaşı takma ada çevirir. Rol verilmeden önce çalışır, hatalı bilgi yarım
# kayıt bırakmaz.
# Çağıran: Registry.decide.
# Kullandığı: database.store.Denied, nick_template, registration_nick.
def manual_nick(store, gid, alias, age):
    """Ad yazılmadıysa None döndür, takma ad değişmez."""
    alias = " ".join(alias.split())
    if not alias:
        if age:
            raise Denied("Yaş yazdığında isim alanını da doldur.")
        return None
    if len(alias) < 2:
        raise Denied("İsim en az iki karakter olmalı.")
    template = nick_template(store, gid)
    if "{yaş}" in template and not age:
        raise Denied(
            "Sunucunun takma ad biçimi yaş içeriyor. yaş alanını doldur veya isim alanını boş bırak."
        )
    return registration_nick(template, alias, age)


# Veritabanındaki başvuru ile Discord'daki rol değişikliğini aynı karar altında yürütür.
# Registration bileşeni ve web paneli bu nesneyi paylaşır.
# Kullanan: cogs.registration.Registration.
class Registry:
    # Başvuru deposunu ve üye başına kilitleri hazırlar. Aynı üyeye ait kararlar sırayla işlenir.
    # Kullandığı: database.registration.Applications.
    def __init__(self, bot):
        """Başvuru kayıtlarını ve Discord rol işlemlerini birleştir."""
        self.bot = bot
        self.requests = Applications(bot.store)
        self.locks = defaultdict(asyncio.Lock)

    # Onay veya reddin bütün güvenlik denetimlerini, rol değişikliğini, vakasını ve logunu yürütür.
    # Rol işlemi başarısızsa başvuruyu kapatmaz, yetkili yeniden deneyebilir.
    # Kullandığı: staff_access, database.registration.Applications.latest, database.store.Denied,
    # core.permissions.staff_level, registration_roles ve 8 yer daha.
    async def decide(
        self,
        interaction,
        number,
        approve,
        reason="",
        manual=None,
        *,
        expected=None,
        alias="",
        age=None,
        note="",
    ):
        """Yetkili kararını rol ve başvuru kayıtlarına uygula.

        manual, formsuz kaydedilecek üyenin kimliğidir. alias, age ve note yalnızca bu yolda kullanılır.
        """
        guild = interaction.guild
        bot = self.bot
        if manual and not approve:
            raise ValueError("Elle kayıt yalnızca onay içindir.")
        staff_access(bot, guild, interaction.user)
        requests = self.requests
        user = manual if manual is not None else requests.open(guild.id, number).user
        async with self.locks[guild.id, user]:
            request = requests.open(guild.id, number) if number else requests.latest(guild.id, user)
            if expected is not None and request != expected:
                raise Denied("Başvuru değişti. Güncel bilgileri incelemek için yeniden aç.")
            if request and request.state != "pending":
                request = None
            if manual and request:
                raise Denied(
                    f"Üyenin #{request.id} numaralı başvurusu bekliyor. /kayıtlar üzerinden incele."
                )
            if interaction.user.id == user:
                raise Denied("Kendi kaydına karar veremezsin.")
            try:
                target = await guild.fetch_member(user)
            except discord.NotFound:
                if request:
                    requests.finish(request, "left", None)
                raise Denied("Üye sunucudan ayrılmış.") from None
            actor = await guild.fetch_member(interaction.user.id)
            roles = staff_access(bot, guild, actor)
            member, visitor, staff = registration_roles(bot, guild)
            check_target(guild, actor, target, actor.id == guild.owner_id, roles[0])
            # Süs rolü kayıt yetkilisinin üstünde kalan üye formu açamaz. Moderatör onu elle
            # kaydedebilir, kendi sınırını check_target korur.
            if target.top_role >= staff and not (manual and staff_level(bot.store, guild, actor)):
                raise Denied(
                    "Üyenin rolü kayıt yetkilisiyle aynı veya daha üstte. Bir moderatör /onayla ile kaydedebilir."
                )
            # Üye rolü verilip Kayıtsız rolü kalmışsa elle kayıt yarım işlemi tamamlar.
            if (
                target.get_role(member.id)
                and not request
                and not (manual and target.get_role(visitor.id))
            ):
                raise Denied("Bu üye zaten kayıtlı.")
            if not approve and (target.get_role(member.id) or not reason.strip()):
                raise Denied("Kayıtlı üyeler reddedilemez. Geçerli bir gerekçe gir.")
            if request and target.joined_at and target.joined_at.timestamp() > request.created + 1:
                requests.finish(request, "left", None)
                raise Denied("Üye tekrar katılmış. Yeni bir başvuru gerekli.")
            store = bot.store
            nick = manual_nick(store, guild.id, alias, age) if manual else None
            case = store.reserve(
                guild.id,
                actor.id,
                user,
                "approve" if approve else "decline",
                "Üye onayı" if approve else "Kayıt reddi",
                actor.id == guild.owner_id,
            )
            added = removed = ""
            try:
                if approve:
                    if not target.get_role(member.id):
                        await target.add_roles(member, reason=f"Kayıt #{case} • {actor.id}")
                        added = str(member.id)
                    if target.get_role(visitor.id):
                        await target.remove_roles(visitor, reason=f"Kayıt #{case} • {actor.id}")
                        removed = str(visitor.id)
            except discord.HTTPException:
                store.finish(case, "unknown")
                if request:
                    requests.log(request, actor.id, "role_error", f"İşlem #{case}")
                await audit_event(
                    bot,
                    guild,
                    f"⚠️ <@{target.id}> için rol işlemi tamamlanamadı.",
                    "member",
                    actor_id=actor.id,
                    subject_id=target.id,
                    message_user=target,
                    color=ORANGE,
                    title="Kayıt tamamlanamadı",
                    fields=[
                        ("👤 Üye", person(target.id)),
                        ("🛡️ Kayıt yetkilisi", person(actor.id)),
                        (
                            "📋 İşlem",
                            f"#{case}\n" + ("Elle kayıt" if manual else f"Başvuru #{number}"),
                        ),
                        ("🏷️ Üye rolü", "Verildi" if added else "Bu işlemde verilmedi"),
                        ("🔧 Çözüm", "Rol sırasını ve Rolleri Yönet iznini kontrol et."),
                    ],
                )
                raise Denied(
                    "Rol işlemi tamamlanamadı. Rolleri kontrol edip tekrar dene."
                ) from None
            state = "approved" if approve else "rejected"
            if request:
                requests.finish(
                    request,
                    state,
                    actor.id,
                    reason,
                    details=f"İşlem #{case}",
                    nickname="",
                    roles_added=added,
                    roles_removed=removed,
                )
            elif manual:
                request = requests.enroll(
                    guild.id,
                    user,
                    actor.id,
                    details=f"İşlem #{case}",
                    nickname="",
                    roles_added=added,
                    roles_removed=removed,
                    staff_note=note.strip(),
                )
            store.finish(case, "completed")
            nick_status = ""
            if approve and not manual and request and request.age:
                nick = registration_nick(nick_template(store, guild.id), request.alias, request.age)
            if nick:
                try:
                    await target.edit(nick=nick, reason=f"Kayıt #{case} • {actor.id}")
                except discord.HTTPException:
                    nick_status = "Rol verildi. Takma ad uygulanamadı. Adı, rol sırasını ve Takma Adları Yönet iznini kontrol et."
                else:
                    nick_status = f"Sunucu takma adı · {clean(nick)}"
                    requests.record(request, nickname=nick)
            if approve and request and (day := birthday_key(request.birthday)):
                # Yıl ve yaş saklanmaz. /doğumgünü ile aynı gün-ay biçimi kutlamayı besler.
                store.put(guild.id, f"birthday:{user}", day)
                nick_status = (nick_status + "\n" if nick_status else "") + (
                    "🎂 Doğum günü takvime eklendi"
                )
            # Başvuru yanıtları silindi. Üye kartı ve toplu istatistik için üç alan ayrıca tutulur.
            if approve:
                from services import member_facts

                member_facts.remember(store.db, guild.id, user, request, age)
        record = f"{'Elle kayıt' if manual else 'Başvuru'} #{request.id}"
        label = "Onaylandı" if approve else "Reddedildi"
        target_name = getattr(target, "display_name", getattr(target, "name", str(target.id)))
        actor_name = getattr(actor, "display_name", getattr(actor, "name", str(actor.id)))
        text = (
            f"**{label}**  •  "
            f"[{clean(target_name)}](https://discord.com/users/{target.id})\n"
            f"Yetkili  ·  "
            f"[{clean(actor_name)}](https://discord.com/users/{actor.id})"
            f"    /    İşlem #{case}    /    {record}"
        )
        if nick_status:
            text += "\n" + nick_status
        fields = [
            ("👤 Üye", person(target.id)),
            ("🛡️ Kayıt yetkilisi", person(actor.id)),
            ("📋 İşlem", f"#{case}\n{record}"),
        ]
        if approve:
            fields += [
                ("🏷️ Verilen rol", f"<@&{member.id}>"),
                ("🔓 Kayıtsız rolü", f"<@&{visitor.id}>\nKaldırıldı veya zaten yoktu"),
            ]
        if manual:
            fields += [
                ("✏️ Takma ad", nick_status or "Değiştirilmedi"),
                ("📝 Yetkili notu", clean(note) if note.strip() else "Yazılmadı"),
            ]
        else:
            fields.append(
                ("📨 Başvuru zamanı", f"<t:{request.created}:f>\n<t:{request.created}:R>")
            )
        if not approve and reason:
            fields.append(("📝 Gerekçe", clean(reason)))
        await audit_event(
            bot,
            guild,
            f"✍️ <@{target.id}> elle kaydedildi."
            if manual
            else f"✅ <@{target.id}> üyeliğe kabul edildi."
            if approve
            else f"❌ <@{target.id}> için kayıt reddedildi.",
            "member",
            actor_id=actor.id,
            subject_id=target.id,
            message_user=target,
            color=GREEN if approve else RED,
            title="Elle kayıt yapıldı"
            if manual
            else "Kayıt onaylandı"
            if approve
            else "Kayıt reddedildi",
            fields=fields,
        )
        return target, request, text


# Ayarlanan süreyi aşan başvuruları kayıt ekibine toplu bildirir. Mesaj gittikten sonra işaretler,
# böylece her başvuru bir kez hatırlatılır.
# Çağıran: cogs.automation.Automation.pending_applications.
# Kullandığı: database.registration.Applications.overdue, private_channel, config,
# services.registration_cards.reminder_card, database.store.Denied.
async def remind(bot, guild):
    """Süresi dolan başvuruları kayıt ekibine bir kez hatırlat."""
    store = bot.store
    hours = int(store.get(guild.id, "registration_reminder", 0) or 0)
    if (
        not hours
        or not store.get(guild.id, "registration")
        or store.get(guild.id, "module:registration", "1") != "1"
        or store.get(guild.id, "emergency")
    ):
        return
    requests = bot.get_cog("Registration").requests
    rows = requests.overdue(guild.id, hours)
    if not rows:
        return
    try:
        channel = private_channel(bot, guild, "review")
        staff = config(bot, guild).staff
        await channel.send(
            content=f"<@&{staff}> Yanıt bekleyen başvurular",
            allowed_mentions=discord.AllowedMentions(
                everyone=False, users=False, roles=[discord.Object(id=staff)]
            ),
            embed=reminder_card(guild, channel.id, rows, hours),
        )
    except (Denied, discord.HTTPException):
        # İşaretlenmeyen başvurular bir sonraki turda yeniden denenir.
        logging.getLogger(__name__).warning("Başvuru hatırlatması gönderilemedi: %s", guild.id)
        return
    for row in rows:
        requests.log(row, None, "reminded")
