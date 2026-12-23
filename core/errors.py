"""Komut hatalarını kullanıcı yanıtlarına dönüştürme."""

import logging
import time

import discord

from core.audit import audit_event
from core.screens import ERROR, SETTINGS, personal
from core.theme import ORANGE, RED
from database.store import Denied

# Discord hata kodları için başlık ve çözüm. Diğer kodlar destek için kartta gösterilir.
DISCORD = {
    10003: ("Kanal bulunamadı", "Kanal silinmiş veya bot onu göremiyor. Başka bir kanal seç."),
    10007: ("Üye bulunamadı", "Üye sunucudan ayrılmış olabilir."),
    10008: ("Mesaj bulunamadı", "Mesaj silinmiş. Komutu yeniden kullan."),
    10011: ("Rol bulunamadı", "Rol silinmiş. Başka bir rol seç."),
    10013: ("Kullanıcı bulunamadı", "Kimliği kontrol edip yeniden dene."),
    30005: ("Rol sınırı doldu", "Sunucu en fazla 250 rol alır. Kullanılmayan bir rolü sil."),
    30013: ("Kanal sınırı doldu", "Sunucu en fazla 500 kanal alır. Kullanılmayan bir kanalı sil."),
    40005: ("Dosya çok büyük", "Daha küçük bir dosyayla yeniden dene."),
    50007: (
        "Özel mesaj gönderilemedi",
        "Üyenin özel mesajları kapalı veya üye botu engellemiş.",
    ),
    50035: (
        "Geçersiz bilgi",
        "Discord bir alanı kabul etmedi. Yazdıklarını kısaltıp yeniden dene.",
    ),
    50083: ("Konu arşivlenmiş", "Konuyu yeniden açıp tekrar dene."),
}


# Önce DISCORD sözlüğüne bakar, yoksa izin, yoğunluk ve genel hata diye ayırır. Kurucuya izinleri
# nasıl düzelteceğini, üyeye kime başvuracağını söyler.
# Çağıran: error.
def explain(cause, owner):
    """Discord hatasını başlığa ve üyenin yapabileceği bir adıma çevir."""
    if cause.code in DISCORD:
        return DISCORD[cause.code]
    if isinstance(cause, discord.Forbidden):
        return "Botun yetkisi yetmedi", (
            "Botun bir izni eksik veya rolü, işlem yapılacak rolün altında. "
            "**Yetki denetimi** ile eksikleri gör."
            if owner
            else "Bu senden kaynaklanmıyor. Sunucu sahibine botun izinlerini kontrol etmesini söyle."
        )
    if cause.status == 429 or cause.status >= 500:
        return (
            "Discord şu anda yoğun",
            "İşlem tamamlanmamış olabilir. Birkaç dakika sonra sonucu kontrol edip yeniden dene.",
        )
    return (
        "Discord işlemi kabul etmedi",
        f"Tekrarlamadan önce sonucu kontrol et.\n-# Destek için hata kodu · {cause.code}",
    )


# İzin hatası kartına eklenen tek düğmeli görünüm. Yalnızca kurucuya gösterilir, çünkü izinleri
# düzeltebilecek kişi odur.
# Kullanan: error.
# Temel sınıf: discord.ui.View.
class PermissionHelp(discord.ui.View):
    """Kurucuyu izin hatasından doğrudan denetim kartına götürür."""

    # Kurucuyu yeniden doğrular ve inspection_card sonucunu açar. İçe aktarma işlevin içindedir,
    # yoksa iki modül birbirini karşılıklı yükler.
    # Çağıran: düğmeye basılması.
    # Kullandığı: database.store.Denied, core.screens.personal,
    # services.inspection.inspection_card.
    @discord.ui.button(label="Yetki denetimi", emoji="🛡️", style=discord.ButtonStyle.primary)
    async def inspect(self, i, button):
        from services.inspection import inspection_card

        if i.user.id != i.guild.owner_id:
            raise Denied("Yalnızca sunucu sahibi kullanabilir.")
        await personal(i, embed=inspection_card(i.client, i.guild), seconds=SETTINGS)

    # Düğmede çıkan hatayı ortak error işlevine iletir, kullanıcı yanıtsız kalmaz.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: error.
    async def on_error(self, i, exc, item):
        await error(i, exc)


# Bütün komut ve düğmelerin ortak hata kapısıdır. Beklenen reddi olduğu gibi yazar, Discord
# hatasını explain ile açıklar. Beklenmeyen hatayı günlüğe ve bot loguna kaydeder, kullanıcıya
# teknik ayrıntı vermez.
# Çağıran: cogs.bank.Amount.on_error, cogs.casino.Limits.on_error, cogs.casino.Number.on_error,
# cogs.casino.Stake.on_error ve 28 yer daha.
# Kullandığı: database.store.Denied, explain, core.audit.audit_event, PermissionHelp,
# core.screens.personal.
async def error(interaction, exc):
    """Beklenen hataları kullanıcıya bildir ve beklenmeyenleri işle."""
    cause = getattr(exc, "original", exc)
    guild = getattr(interaction, "guild", None)
    owner = guild is not None and interaction.user.id == getattr(guild, "owner_id", None)
    if isinstance(cause, Denied):
        title, message = "İşlem yapılamadı", str(cause)
    elif isinstance(cause, discord.app_commands.CommandOnCooldown):
        title = "Biraz bekle"
        message = f"Tekrar denemeden önce {int(cause.retry_after) + 1} saniye bekle."
    elif isinstance(cause, discord.HTTPException):
        title, message = explain(cause, owner)
    else:
        if interaction.guild_id in interaction.client.allowed and interaction.guild:
            if hasattr(interaction.client, "panel_errors"):
                interaction.client.panel_errors.append(
                    (interaction.guild_id, int(time.time()), type(cause).__name__)
                )
            await audit_event(
                interaction.client,
                interaction.guild,
                f"Komut hatası • {type(cause).__name__}",
                "bot",
            )
        logging.getLogger(__name__).error("Komut hatası", exc_info=cause)
        title = "Beklenmeyen bir sorun oluştu"
        message = (
            "Hata kaydedildi. İşlem tamamlanmış olabilir, tekrarlamadan önce sonucu kontrol et."
        )
    waiting = isinstance(cause, discord.app_commands.CommandOnCooldown)
    card = discord.Embed(
        title=("⏳  " if waiting else "❌  ") + title,
        description=message,
        color=ORANGE if waiting else RED,
    )
    view = None
    if owner and isinstance(cause, discord.Forbidden) and cause.code not in DISCORD:
        view = PermissionHelp()
    await personal(
        interaction,
        embed=card,
        view=view,
        seconds=ERROR,
        mode="followup" if interaction.response.is_done() else "send",
    )
