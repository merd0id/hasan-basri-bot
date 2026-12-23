"""Moderasyon işlemlerinin yetki, onay ve sonuç takibi."""

from datetime import timedelta

import discord

from core.audit import audit_event, profile
from core.audit_details import clean
from core.permissions import access, admin_role, check_target, safe_role, staff_level
from core.presentation import action_card, timeout_card, warning_card
from core.screens import personal
from core.theme import GREEN, RED
from core.ui import confirm, target_label
from database.store import Denied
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
STATUS_LABELS = {
    "revoked": "İptal edildi",
    "pending": "Bekliyor",
    "completed": "Tamamlandı",
    "rejected": "Reddedildi",
    "unknown": "Sonuç belirsiz",
}


async def perform(interaction, member, action, reason, minutes=None, *, quarantine=None):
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
    if action in ("ban", "kick") and not await confirm(
        interaction, f"{target_label(member)} • {ACTION_LABELS[action]}\n{reason}"
    ):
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
            await guild.ban(target, reason=audit, delete_message_seconds=0)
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
    if action == "timeout":
        interaction.client.store.expire(case, minutes)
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
    details = [("Karantina", marker.strip(" ·"))] if marker else []
    if action == "warn" and step:
        details.append(("Uyarı kademesi", step))
    if action in {"ban", "kick", "timeout", "warn"}:
        issued, received = interaction.client.store.db.execute(
            """SELECT count(*) FILTER (WHERE actor=?), count(*) FILTER (WHERE target=?)
               FROM cases WHERE guild=? AND action=? AND status='completed'""",
            (interaction.user.id, target.id, guild.id, action),
        ).fetchone()
        details.extend(
            [("Yetkilinin bu işlemi", f"{issued} kez"), ("Üyeye uygulanan", f"{received} kez")]
        )
    for key, label in [("created_at", "Hesap açılışı"), ("joined_at", "Sunucuya katılım")]:
        if date := getattr(target, key, None):
            details.append((label, f"<t:{int(date.timestamp())}:D>"))
    if channel := getattr(interaction, "channel_id", None):
        details.append(("İşlem kanalı", f"<#{channel}>"))
    await audit_event(
        interaction.client,
        guild,
        f"<@{interaction.user.id}> → <@{target.id}>  ·  **Dosya #{case}**",
        "member" if action == "approve" else "moderation",
        actor_id=interaction.user.id,
        subject_id=target.id,
        case_id=case if action in ("warn", "timeout", "ban") else None,
        color=RED
        if action in ("ban", "kick")
        else GREEN
        if action in ("approve", "untimeout")
        else None,
        title=ACTION_LABELS[action],
        thumbnail=getattr(getattr(target, "display_avatar", None), "url", None),
        fields=[
            ("Hedef", profile(target.id)),
            ("Gerekçe", clean(reason) if action != "note" else "Özel not içeriği gizli"),
        ]
        + details
        + (
            [
                ("Süre", f"{minutes} dakika"),
                (
                    "Bitiş",
                    f"<t:{int(ends.timestamp())}:F> · <t:{int(ends.timestamp())}:R>",
                ),
            ]
            if action == "timeout" and minutes
            else []
        ),
    )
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
