"""Kurucunun okuyabileceği yetki özeti ve yerel günlüklerde sır maskeleme."""

import logging
import os
import re

import discord

from core.theme import GREEN, ORANGE

WEBHOOK = re.compile(r"(?i)(?:https?://[^\s/]+)?/api/(?:v\d+/)?webhooks/[^\s]+")
AUTH = re.compile(
    r"(?i)\b(authorization|discord_token|discord_oauth_secret|access_token|refresh_token)\b['\"]?\s*[:=]\s*['\"]?(?:(?:bearer|bot)\s+)?[^\s'\",&}]+"
)
TOKEN = re.compile(r"(?<![\w-])[\w-]{20,64}\.[\w-]{5,16}\.[\w-]{20,128}")


# Ortamdaki sırları, webhook adreslerini ve belirteç kalıplarını yer tutucuyla değiştirir. Log
# kartları ve günlük dosyası yayımlanmadan önce buradan geçer.
# Çağıran: cogs.community.Community.profile, core.audit.audit_event, core.audit_details.clean,
# core.log_cache.masked ve 3 yer daha.
def redact(text: str) -> str:
    """Yalnızca çıktı üzerinde çalış. Kimlik bilgilerini değiştirme."""
    for key in ("DISCORD_TOKEN", "DISCORD_OAUTH_SECRET", "TWITCH_CLIENT_SECRET"):
        secret = os.getenv(key, "").strip()
        if secret:
            text = text.replace(secret, "[gizli]")
    text = WEBHOOK.sub("[webhook]", text)
    text = AUTH.sub(r"\1=[gizli]", text)
    return TOKEN.sub("[gizli]", text)


# Python günlük biçimleyicisinin maskeleyen sürümü. run_locked bütün günlük çıkışlarına bunu
# bağlar.
# Kullanan: core.bot.run_locked.
# Temel sınıf: logging.Formatter.
class SafeFormatter(logging.Formatter):
    # Önce normal satırı üretir, sonra tamamını redact ile temizler. Hata dökümünde geçen sırlar da
    # böylece dosyaya yazılmaz.
    # Kullandığı: redact.
    def format(self, record: logging.LogRecord) -> str:
        # Traceback ve HTTP hatasının içindeki URL dahil, son metni temizle.
        return redact(super().format(record))


# Botun izinlerini ve Discord uygulama ayarlarını önbellekten okuyup riskli olanları uyarı olarak
# yazar. Yönetici izni gibi gereğinden geniş yetkileri kurucuya göstermek için vardır.
# Çağıran: core.audit.SettingsView.inspect_permissions, services.inspection.inspection_card.
def permissions_card(client: discord.Client, guild: discord.Guild) -> discord.Embed:
    """Önbellekten oku. Discord rolü, kanal veya uygulama ayarı değiştirme."""
    app = client.application
    perms = guild.me.guild_permissions
    extra = {g.id for g in client.guilds} - client.allowed
    warnings = []
    if extra:
        warnings.append("İzin listesi dışında sunucu üyeliği var.")
    if perms.administrator:
        warnings.append("Yönetici açık. Kanal kısıtlamaları aşılabilir.")
    if perms.manage_webhooks:
        warnings.append("Webhook yönetimi sürekli gönderim için gerekli değil.")
    if app and app.bot_public:
        warnings.append("Public Bot açık.")
    if app and app.user_integration_config is not None:
        warnings.append("User Install etkin görünüyor.")
    card = discord.Embed(
        title="🛡️ Kurulum ve yetki denetimi",
        description="\n".join(warnings) or "Aşağıdaki izinleri açık özelliklere göre kontrol et.",
        color=ORANGE if warnings else GREEN,
    )
    card.add_field(
        name="Sunucu sınırı",
        value=f"İzinli {len(client.allowed)} · Liste dışı {len(extra)}",
        inline=False,
    )
    if app:
        guild_status = (
            "Tanımlı" if app.guild_integration_config is not None else "Portaldan kontrol et"
        )
        user_status = "Tanımlı" if app.user_integration_config is not None else "Tanım yok"
        card.add_field(
            name="Uygulama · son bağlantı",
            value=f"Public Bot {'açık' if app.bot_public else 'kapalı'}\nGuild Install · {guild_status}\nUser Install · {user_status}\nInstall Link değerini portalda doğrula.",
            inline=False,
        )
    groups = {
        "Temel ve kartlar": ("view_channel", "send_messages", "embed_links", "attach_files"),
        "Kayıt ve işlemler": (
            "view_audit_log",
            "read_message_history",
            "manage_messages",
            "manage_roles",
        ),
        "Oda ve moderasyon": (
            "manage_channels",
            "move_members",
            "moderate_members",
            "kick_members",
            "ban_members",
        ),
    }
    for label, names in groups.items():
        card.add_field(
            name=label,
            value="\n".join(("✅ " if getattr(perms, n) else "❌ ") + n for n in names),
            inline=False,
        )
    card.set_footer(
        text="Sunucu genelindeki izinler • Kanal istisnaları ve rol sırası ayrıca kontrol edilmeli."
    )
    return card
