"""Moderasyon işlemlerinin yetki, onay ve sonuç takibi."""

from datetime import timedelta

import discord

from core import log_cards
from core.audit import audit_event
from core.audit_details import clean
from core.permissions import access, admin_role, check_target, safe_role, staff_level
from core.presentation import action_card, timeout_card, warning_card
from core.screens import personal
from core.theme import GRAY, GREEN, ORANGE, RED
from core.ui import confirm, target_label
from core.when import spell
from database.store import Denied
from services import timers
from services.warnings import escalate

ACTION_LABELS = {
    "content": "İçerik incelemesi",
    "decline": "Kayıt reddi",
    "unban": "Yasak kaldırma",
    "untimeout": "Kısıtlama kaldırma",
    "note": "Yetkili notu",
    "revoke": "Uyarı iptali",
    "approve": "Üye onayı",
    "warn": "Uyarı",
    "timeout": "İletişim kısıtlaması",
    "kick": "Sunucudan çıkarma",
    "ban": "Yasaklama",
}
# Log kartının başlığı, özet cümlesi ve rengi. {0} yetkili, {1} üye, {2} süredir.
LOG_CARDS = {
    "warn": ("Uyarıldı", "⚠️ {0}, {1} üyesini uyardı.", ORANGE),
    "timeout": ("Susturuldu", "🔇 {0}, {1} üyesini **{2}** susturdu.", ORANGE),
    "kick": ("Atıldı", "🚪 {0}, {1} üyesini sunucudan attı.", RED),
    "ban": ("Yasaklandı", "🔨 {0}, {1} üyesini yasakladı.", RED),
    "note": ("Not eklendi", "📝 {0}, {1} üyesi için not yazdı.", GRAY),
    "approve": ("Onaylandı", "✅ {0}, {1} üyesini onayladı.", GREEN),
    "untimeout": ("Susturma kaldırıldı", "🔊 {0}, {1} üyesinin susturmasını kaldırdı.", GREEN),
    "unban": ("Yasak kaldırıldı", "🔓 {0}, {1} üyesinin yasağını kaldırdı.", GREEN),
    "revoke": ("Uyarı iptal edildi", "↩️ {0}, {1} üyesinin uyarısını iptal etti.", GREEN),
}
# Yasaklarken Discord'un sileceği mesajların süresi (saniye).
ERASE = {3600: "Son 1 saat", 86400: "Son 1 gün", 604800: "Son 7 gün"}
COUNTED = {"warn": "uyarı", "timeout": "susturma", "kick": "atma", "ban": "yasak"}
STATUS_LABELS = {
    "revoked": "İptal edildi",
    "pending": "Bekliyor",
    "completed": "Tamamlandı",
    "rejected": "Reddedildi",
    "unknown": "Sonuç belirsiz",
}


# LOG_CARDS şablonuyla moderasyon kartını hazırlar ve audit_event işlevine verir. Komut, panel ve
# otomatik cezalar aynı görünümü paylaşır.
# Çağıran: cogs.moderation.Moderation.unban, cogs.moderation.Moderation.revoke, perform.
# Kullandığı: core.when.spell, core.audit.audit_event.
async def log_action(bot, guild, actor, target, action, case, reason, *, minutes=None, **card):
    """Ceza ve kaldırma işlemlerini aynı düzende logla."""
    heading, sentence, color = LOG_CARDS[action]
    summary = sentence.format(f"<@{actor}>", f"<@{target.id}>", spell(minutes or 0))
    return await audit_event(
        bot,
        guild,
        f"{summary}\n> {reason}",
        "member" if action == "approve" else "moderation",
        actor_id=actor,
        subject_id=target.id,
        message_user=target if getattr(target, "display_name", None) else None,
        case_id=case if action in ("warn", "timeout", "ban") else None,
        number=case,
        title=ACTION_LABELS[action],
        headline=heading,
        color=color,
        **card,
    )


# Uyarı, susturma, atma, yasak ve onayın ortak yoludur. Yetkiyi onay sonrasında yeniden sınar,
# vakayı önce açar ve Discord hatasını vakaya işler.
# Çağıran: cogs.mod_forms.WarnForm.run, cogs.mod_forms.NoteForm.run,
# cogs.moderation.Moderation.approve, cogs.moderation.Moderation.warn ve 6 yer daha.
# Kullandığı: core.permissions.access, database.store.Denied, core.permissions.staff_level,
# core.permissions.admin_role, core.ui.confirm ve 14 yer daha.
async def perform(interaction, member, action, reason, minutes=None, *, quarantine=None, erase=0):
    """Yetki ve hedefi denetle, vakayı açıp Discord işleminin sonucunu kaydet."""
    guild, owner, roles = access(interaction)
    if not roles:
        raise Denied("Önce /kurulum çalıştır.")
    if not reason.strip():
        raise Denied("Sebep boş olamaz.")
    level = staff_level(interaction.client.store, guild, interaction.user)
    # Yönetici rolü seçilmemiş sunucularda moderatörün önceki yetkisi değişmez.
    if action in ("ban", "kick") and level == "mod" and admin_role(interaction.client.store, guild):
        raise Denied("Atma ve yasaklama yalnızca yöneticilere açık.")
    if type(erase) is not int or (erase and (action != "ban" or erase not in ERASE)):
        raise Denied("Silinecek mesajlar için listeden bir süre seç.")
    question = f"{target_label(member)} • {ACTION_LABELS[action]}\n{reason}"
    if action == "ban" and minutes:
        question += f"\nYasak {spell(minutes)} sonra kendiliğinden kalkacak."
    if erase:
        question += f"\nBütün kanallardaki mesajları da silinecek • {ERASE[erase]}"
    if action in ("ban", "kick") and not await confirm(interaction, question):
        return
    if not interaction.response.is_done():
        await interaction.response.defer(ephemeral=True)
    # Onay beklenirken roller değişebilir. İşlemden önce üyeyi Discord’dan tekrar al.
    if not owner:
        actor = await guild.fetch_member(interaction.user.id)
        store = interaction.client.store
        if staff_level(store, guild, actor) != level or store.roles(guild.id) != roles:
            raise Denied("Yetkin değişti. İşlem uygulanmadı.")
    target = await guild.fetch_member(member.id)
    if access(interaction)[1:] != (owner, roles):
        raise Denied("Yetki ayarları değişti. Tekrar dene.")
    check_target(guild, interaction.user, target, owner, roles[0])
    if action == "approve":
        role = guild.get_role(roles[1])
        safe_role(guild, role)
        moderator_role = guild.get_role(roles[0])
        if (
            not moderator_role
            or not guild.me.top_role > moderator_role > role
            or target.get_role(role.id)
        ):
            raise Denied("Rol sırası değişmiş veya üye zaten onaylı.")
    plain_reason = reason
    ends = None
    if minutes:
        reason = f"{minutes} dk • {reason}"
    case = interaction.client.store.reserve(
        guild.id, interaction.user.id, target.id, action, reason, owner
    )
    audit = f"#{case} | {interaction.user.id} | {reason}"
    try:
        if action == "ban":
            await guild.ban(target, reason=audit, delete_message_seconds=erase)
            if minutes:
                ends = discord.utils.utcnow() + timedelta(minutes=minutes)
        elif action == "kick":
            await target.kick(reason=audit)
        elif action == "timeout":
            ends = discord.utils.utcnow() + timedelta(minutes=minutes)
            await target.timeout(ends, reason=audit)
        elif action == "approve":
            await target.add_roles(role, reason=audit)
        elif action == "untimeout":
            await target.timeout(None, reason=audit)
        elif action not in ("warn", "note"):
            raise ValueError(action)
    except discord.HTTPException as exc:
        interaction.client.store.finish(case, "rejected" if 400 <= exc.status < 500 else "unknown")
        raise
    interaction.client.store.finish(case, "completed")
    if ends:
        interaction.client.store.expire(case, minutes)
    if action == "ban":
        db = interaction.client.store.db
        if ends:
            timers.plan(db, guild.id, "ban", target.id, ends.timestamp(), case)
        else:
            timers.drop(db, guild.id, "ban", target.id)
    marker = ""
    store = interaction.client.store
    key = f"quarantine:{target.id}"
    if action == "timeout" and quarantine:
        from cogs.automation import validate

        try:
            access(interaction, True)
            validate(store, guild, quarantine)
            if guild.get_role(quarantine.id) != quarantine:
                raise Denied("Rol değişti.")
            until = int(ends.timestamp()) + 1
            if target.get_role(quarantine.id):
                # Karantinadaki üyeye yeni kısıtlama: rol önceki cezanın bitişinde düşmesin.
                # Elle verilmiş, süresi kayıtlı olmayan role dokunma.
                with store.db:
                    extended = store.db.execute(
                        "UPDATE timed_roles SET expires=max(expires,?) WHERE guild=? AND user=? AND role=?",
                        (until, guild.id, target.id, quarantine.id),
                    ).rowcount
                if not extended:
                    raise Denied("Rol süresiz olarak verilmiş.")
                store.put(guild.id, key, quarantine.id)
                marker = " · Karantina süresi uzatıldı"
            else:
                with store.db:
                    store.db.execute(
                        "INSERT OR REPLACE INTO timed_roles VALUES(?,?,?,?)",
                        (guild.id, target.id, quarantine.id, until),
                    )
                store.put(guild.id, key, quarantine.id)
                await target.add_roles(quarantine, reason=audit)
                marker = " · Karantina rolü eklendi"
        except (Denied, discord.HTTPException):
            marker = " · Kısıtlama etkin, Karantina rolü eklenemedi"
    if action == "untimeout" and (rid := store.get(guild.id, key)):
        with store.db:
            store.db.execute(
                "UPDATE timed_roles SET expires=0 WHERE guild=? AND user=? AND role=?",
                (guild.id, target.id, int(rid)),
            )
        store.put(guild.id, key, None)
    notes = []
    if action == "warn":
        try:
            await target.send(embed=warning_card(guild, case, plain_reason))
        except discord.HTTPException:
            notes.append("Uyarı kaydedildi, özel mesaj iletilemedi.")
        if step := await escalate(interaction.client, guild, target):
            notes.append(step)
    if action == "timeout":
        try:
            await target.send(embed=timeout_card(guild, case, plain_reason, ends))
        except discord.HTTPException:
            notes.append("Üye susturuldu, özel mesaj iletilemedi.")
    if marker:
        notes.append(marker.strip(" ·"))
    details = []
    if erase:
        notes.append(f"Mesajları silindi · {ERASE[erase]}")
        details.append(("Silinen mesajlar", ERASE[erase]))
    if ends:
        stamp = int(ends.timestamp())
        details.append(("⏱️ Bitiş", f"<t:{stamp}:f>\n<t:{stamp}:R>"))
    if channel := getattr(interaction, "channel_id", None):
        details.append(("Kanal", f"<#{channel}>"))
    if action in COUNTED:
        received = interaction.client.store.db.execute(
            "SELECT count(*) FROM cases WHERE guild=? AND target=? AND action=? AND status='completed'",
            (guild.id, target.id, action),
        ).fetchone()[0]
        details.append(("📋 Sicil", f"{received}. {COUNTED[action]}"))
    if marker:
        details.append(("Karantina", marker.strip(" ·")))
    if action == "warn" and step:
        details.append(("Uyarı kademesi", step))
    dates = [
        f"{label} <t:{int(date.timestamp())}:D>"
        for key, label in (("created_at", "Hesap"), ("joined_at", "Katılım"))
        if (date := getattr(target, key, None))
    ]
    if dates:
        details.append(("📅 Üyelik", " · ".join(dates)))
    lifted = action == "untimeout" and log_cards.active(store.db, guild.id, target.id, "timeout")
    await log_action(
        interaction.client,
        guild,
        interaction.user.id,
        target,
        action,
        case,
        clean(plain_reason) if action != "note" else "Özel not içeriği gizli",
        minutes=minutes,
        fields=details,
    )
    if lifted:
        await log_cards.settle(interaction.client, guild, lifted, interaction.user.id)
    await personal(
        interaction,
        embed=action_card(
            target,
            interaction.user.id,
            action,
            case,
            plain_reason,
            ends=ends,
            notes=notes,
        ),
        mode="followup",
        seconds=0,
    )
