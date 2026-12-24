"""Discord denetim olaylarının yalnızca izin verilen alanlarını log kartına aktar."""

import discord

from core.audit import profile
from core.security import redact

LABELS = {
    "nick": "Takma ad",
    "timed_out_until": "Kısıtlama bitişi",
    "name": "Ad",
    "type": "Tür",
    "category": "Kategori",
    "parent_id": "Kategori",
    "position": "Sıra",
    "nsfw": "Yaş sınırı",
    "topic": "Kanal açıklaması",
    "slowmode_delay": "Yavaş mod",
    "bitrate": "Bit hızı",
    "user_limit": "Kişi sınırı",
    "colour": "Renk",
    "hoist": "Ayrı göster",
    "mentionable": "Etiketlenebilir",
    "permissions": "İzinler",
    "allow": "İzin verilen",
    "deny": "Reddedilen",
    "overwrites": "Kanal izinleri",
    "archived": "Arşiv",
    "locked": "Kilit",
    "verification_level": "Doğrulama",
    "afk_timeout": "AFK süresi",
    "channel": "Kanal",
    "roles": "Roller",
    "rules_channel": "Kurallar",
    "system_channel": "Sistem kanalı",
    "default_auto_archive_duration": "Arşiv süresi (dk)",
}

# Discord izinlerinin Türkçe adları. Listede olmayan yeni izin ham adıyla yazılır.
PERMISSIONS = {
    "create_instant_invite": "Davet oluştur",
    "kick_members": "Üyeleri at",
    "ban_members": "Üyeleri yasakla",
    "administrator": "Yönetici",
    "manage_channels": "Kanalları yönet",
    "manage_guild": "Sunucuyu yönet",
    "add_reactions": "Tepki ekle",
    "view_audit_log": "Denetim kaydını görüntüle",
    "priority_speaker": "Öncelikli konuşmacı",
    "stream": "Yayın aç",
    "read_messages": "Kanalları görüntüle",
    "view_channel": "Kanalları görüntüle",
    "send_messages": "Mesaj gönder",
    "send_tts_messages": "Sesli okunan mesaj gönder",
    "manage_messages": "Mesajları yönet",
    "embed_links": "Bağlantı yerleştir",
    "attach_files": "Dosya ekle",
    "read_message_history": "Mesaj geçmişini oku",
    "mention_everyone": "Herkesi etiketle",
    "external_emojis": "Harici emoji kullan",
    "view_guild_insights": "Sunucu istatistiklerini görüntüle",
    "connect": "Sese bağlan",
    "speak": "Konuş",
    "mute_members": "Üyeleri sustur",
    "deafen_members": "Üyeleri sağırlaştır",
    "move_members": "Üyeleri taşı",
    "use_voice_activation": "Ses eylemini kullan",
    "change_nickname": "Takma ad değiştir",
    "manage_nicknames": "Takma adları yönet",
    "manage_roles": "Rolleri yönet",
    "manage_webhooks": "Webhookları yönet",
    "manage_expressions": "İfadeleri yönet",
    "use_application_commands": "Uygulama komutlarını kullan",
    "request_to_speak": "Konuşma isteği gönder",
    "manage_events": "Etkinlikleri yönet",
    "manage_threads": "Alt başlıkları yönet",
    "create_public_threads": "Herkese açık alt başlık oluştur",
    "create_private_threads": "Özel alt başlık oluştur",
    "external_stickers": "Harici çıkartma kullan",
    "send_messages_in_threads": "Alt başlıklarda mesaj gönder",
    "use_embedded_activities": "Etkinlik kullan",
    "moderate_members": "Üyelere zaman aşımı uygula",
    "view_creator_monetization_analytics": "Gelir analizini görüntüle",
    "use_soundboard": "Ses panelini kullan",
    "create_expressions": "İfade oluştur",
    "create_events": "Etkinlik oluştur",
    "use_external_sounds": "Harici ses kullan",
    "send_voice_messages": "Sesli mesaj gönder",
    "set_voice_channel_status": "Ses kanalı durumunu ayarla",
    "send_polls": "Anket oluştur",
    "use_external_apps": "Harici uygulama kullan",
    "pin_messages": "Mesaj sabitle",
    "bypass_slowmode": "Yavaş modu atla",
}


# İzni okunur adıyla verir. Rol kartı ve log kayıtları aynı adları kullanır.
# Çağıran: details, cogs.automation.Automation.info,
# cogs.safety.Safety.on_audit_log_entry_create.
def permission_name(key):
    """Discord izninin Türkçe adını döndür."""
    return PERMISSIONS.get(key, key)


# Metni tek satıra indirir, sırları maskeler, etiket ve biçim işaretlerini etkisizleştirir, 145
# karaktere keser. Kanal adı gibi kullanıcı girdisi log kartını bozamaz.
# Çağıran: cogs.moderation.Moderation.unban, display, details, services.member_log.describe_exit ve
# 4 yer daha.
# Kullandığı: core.security.redact.
def clean(value):
    return discord.utils.escape_markdown(
        discord.utils.escape_mentions(redact(" ".join(str(value).split())))
    )[:145]


# Discord nesnesini alanın türüne göre okunur metne çevirir. Örneğin süreyi tarihe, bit hızını kbps
# değerine, rolleri etikete dönüştürür.
# Çağıran: details.
# Kullandığı: clean.
def display(key, value):
    if value is None:
        return "—"
    if key == "timed_out_until":
        return f"<t:{int(value.timestamp())}:F> (<t:{int(value.timestamp())}:R>)"
    if isinstance(value, bool):
        return "Açık" if value else "Kapalı"
    if key == "overwrites":
        return f"{len(value)} kural"
    if key == "roles":
        return " ".join(f"<@&{r.id}>" for r in value[:6]) or "—"
    if key == "bitrate":
        return f"{value / 1000:g} kbps"
    if key in ("slowmode_delay", "afk_timeout"):
        return f"{value} sn"
    if key == "user_limit" and not value:
        return "Sınırsız"
    if key == "parent_id":
        return f"<#{value}>"
    if hasattr(value, "id"):
        return f"<#{value.id}>"
    return clean(value)


# Denetim kaydının önceki ve sonraki hâlini LABELS içindeki alanlarda karşılaştırır, yalnızca
# değişenleri yazar. Liste sabittir, böylece tanınmayan veya hassas bir alan loga sızmaz.
# Çağıran: cogs.safety.Safety.on_audit_log_entry_create.
# Kullandığı: core.audit.profile, clean, display.
def details(entry, action):
    target = entry.target
    tid = getattr(target, "id", None)
    before = getattr(entry, "before", None)
    after = getattr(entry, "after", None)
    if action in ("member_update", "unban", "role_assignment", "ban", "kick", "bot_add"):
        title = profile(tid)
    else:
        name = (
            getattr(after, "name", None)
            or getattr(before, "name", None)
            or getattr(target, "name", None)
        )
        title = clean(name) if name else "Hedef"
        if (
            tid
            and action.startswith(("channel_", "overwrite_", "thread_"))
            and not action.endswith("channel_delete")
            and action != "thread_delete"
        ):
            title += f" · <#{tid}>"
    fields = [("Hedef", title + (f"\n`{tid}`" if tid and not title.startswith("<@") else ""))]
    extra = getattr(entry, "extra", None)
    if action.startswith("overwrite_") and getattr(extra, "id", None):
        fields.append(
            (
                "İzin hedefi",
                f"<@&{extra.id}>"
                if isinstance(extra, discord.Role)
                or getattr(extra, "type", None) in ("role", 0, "0")
                else profile(extra.id),
            )
        )
    changes = []
    for key, label in LABELS.items():
        old = getattr(before, key, None)
        new = getattr(after, key, None)
        if old == new:
            continue
        if key in ("permissions", "allow", "deny"):
            left = {k for k, v in old or () if v}
            right = {k for k, v in new or () if v}
            for mark, diff in [("+", right - left), ("−", left - right)]:
                if diff:
                    changes.append(
                        f"**{label}** {mark} " + ", ".join(sorted(map(permission_name, diff)))
                    )
        elif key == "roles" and action == "role_assignment":
            if old:
                changes.append(f"**Kaldırılan** {display(key, old)}")
            if new:
                changes.append(f"**Eklenen** {display(key, new)}")
        elif key == "topic":
            changes.append(f"**{label}** {len(old or '')} → {len(new or '')} karakter")
        else:
            changes.append(f"**{label}** {display(key, old)} → {display(key, new)}")
    if changes:
        remaining = "\n".join(changes)
        for part in range(3):
            if not remaining:
                break
            end = (
                1000
                if len(remaining) <= 1000
                else max(remaining.rfind("\n", 0, 1000), remaining.rfind(" ", 0, 1000), 1)
            )
            block, remaining = remaining[:end], remaining[end:].lstrip()
            if part == 2 and remaining:
                block += "… (devamı sığmadı)"
            fields.append(("Değişiklikler" if not part else f"Değişiklikler · {part + 1}", block))
    if reason := getattr(entry, "reason", None):
        fields.append(("Gerekçe", clean(reason)))
    if stamp := getattr(entry, "created_at", None):
        fields.append(
            ("İşlem zamanı", f"<t:{int(stamp.timestamp())}:F> · <t:{int(stamp.timestamp())}:T>")
        )
    if getattr(entry, "id", None):
        fields.append(("Denetim kaydı", f"`{entry.id}`"))
    return fields
