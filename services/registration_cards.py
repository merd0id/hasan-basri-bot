"""Başvuru kartları. Sonuç kartlarına kişisel form yanıtları yazılmaz."""

import discord

from core.config import BOT_NAME
from core.theme import ACCENT, DARK, GOLD, GRAY, GREEN, ORANGE, RED

STAGES = {
    "pending": ("🟡", "Beklemede", GOLD),
    "claimed": ("🔵", "İnceleniyor", ACCENT),
    "correction": ("🟠", "Düzeltme istendi", ORANGE),
    "approved": ("🟢", "Onaylandı", GREEN),
    "rejected": ("🔴", "Reddedildi", RED),
    "cancelled": ("⚪", "Geri çekildi", GRAY),
    "left": ("⚫", "İptal edildi", DARK),
}
EVENTS = {
    "submitted": "📥 Başvuru oluşturuldu",
    "manual": "✍️ Elle kaydedildi",
    "claimed": "🔍 Başvuru üstlenildi",
    "transferred": "🔁 Başvuru devralındı",
    "assigned": "🤝 Başvuru devredildi",
    "released": "↩️ Başvuru sıraya döndü",
    "edited": "📝 Bilgiler düzenlendi",
    "color": "🎨 Renk değiştirildi",
    "voice": "🎙️ Sesli teyit kaydedildi",
    "note": "💬 Yetkili notu yazıldı",
    "correction": "🟠 Düzeltme istendi",
    "corrected": "✏️ Üye bilgilerini düzeltti",
    "reminded": "⏰ Kayıt ekibine hatırlatıldı",
    "role_error": "⚠️ Rol işlemi tamamlanamadı",
    "approved": "🟢 Onaylandı",
    "rejected": "🔴 Reddedildi",
    "cancelled": "⚪ Geri çekildi",
    "left": "⚫ Üye sunucudan ayrıldı",
}
COLOR_RESULTS = {
    "applied": "uygulandı",
    "hidden": "uygulandı, üstteki rolün rengi görünüyor",
    "failed": "uygulanamadı",
}
MISSING = "Kaydı yok"
HISTORY_LIMIT = 20


# Kayıt kartlarının sunucu adı, simgesi ve alt yazısını ortak biçimde ekler. Diğer kart işlevleri
# gövdeyi buna verir.
# Çağıran: cogs.registration.welcome, cogs.registration.correction_card,
# cogs.registration.rejection_card, cogs.registration.detail ve 14 yer daha.
def panel(guild, title, body, color=ACCENT):
    """Sunucuya özgü kayıt kartı hazırla."""
    embed = discord.Embed(title=title, description=body, color=color)
    embed.set_author(name=guild.name, icon_url=guild.icon.url if guild.icon else None)
    return embed.set_footer(text=f"{BOT_NAME}   /   Üye kaydı")


# Kullanıcının yazdığı biçim işaretlerini ve etiketleri etkisizleştirir. Form metni kartı bozamaz
# veya toplu etiket oluşturamaz.
# Çağıran: cogs.registration.approval_message, cogs.registration.correction_card,
# cogs.registration.rejection_card, cogs.registration.detail ve 8 yer daha.
def clean(value):
    """Form metnini gösterime hazırla."""
    return discord.utils.escape_markdown(discord.utils.escape_mentions(" ".join(value.split())))


# Bekleme ve inceleme süresini kısa metne çevirir. Yalnızca iki büyük birimi yazarak kartı sade
# tutar.
# Çağıran: progress, result_card.
def duration(seconds):
    """Süreyi en büyük iki birimle yaz."""
    seconds = max(0, int(seconds))
    if seconds < 60:
        return "1 dakikadan kısa"
    parts = []
    for size, label in ((86400, "gün"), (3600, "saat"), (60, "dakika")):
        count, seconds = divmod(seconds, size)
        if count:
            parts.append(f"{count} {label}")
    return " ".join(parts[:2])


# Kişiyi ad ve profil bağlantısıyla gösterir. Üye sunucuda yoksa etiketle devam eder, kayıt eksikse
# bunu belirtir.
# Çağıran: result_card.
# Kullandığı: clean.
def person(guild, uid, known=()):
    """Sunucudan ayrılan üyeler de okunabilsin diye adı profil bağlantısıyla yaz."""
    if not uid:
        return MISSING
    member = next((m for m in known if m and m.id == uid), None) or guild.get_member(uid)
    name = getattr(member, "display_name", None)
    return f"[{clean(name)}](https://discord.com/users/{uid})" if name else f"<@{uid}>"


# Bekleyen başvuruyu üstlenildi veya düzeltme bekliyor diye ayırır. Bu ara durumlar için başvuru
# tablosuna yeni durum eklenmez.
# Çağıran: queue_card.
# Kullandığı: cogs.registration.Decision.correction.
def stage(request, archive):
    """Açık başvurunun ara durumunu arşiv bilgisinden çıkar."""
    if request.state != "pending":
        return request.state
    if archive.correction:
        return "correction"
    return "claimed" if archive.claimed_by else "pending"


# Üyenin kendi durum ekranındaki bekleme metnini üretir. Hangi yetkilinin baktığını özellikle
# gizler.
# Çağıran: cogs.registration.Registration.progress.
# Kullandığı: duration.
def progress(position, typical, claimed):
    """Bekleyen üyeye sırasını, incelemeyi ve olağan süreyi göster. Yetkilinin adı yazılmaz."""
    lines = [
        "🔍 Bir yetkili başvurunu inceliyor."
        if claimed
        else "📋 Başvurunu henüz kimse üstlenmedi.",
        f"👥 Sıran · **{position}**",
    ]
    if typical is not None:
        lines.append(f"⏱️ Son başvuruların olağan yanıt süresi · **{duration(typical)}**")
    return "\n".join(lines)


# En eski on başvuruyu inceleme mesajı bağlantısıyla listeler. Kalan sayıyı ekler ki kart sınırı
# aşılmasın.
# Çağıran: services.registration.remind.
# Kullandığı: panel.
def reminder_card(guild, channel, rows, hours):
    """Süresi dolan başvuruları kayıt ekibine tek kartta listele."""
    lines = [
        (
            f"**[#{row.id}](https://discord.com/channels/{guild.id}/{channel}/{row.message})**"
            if row.message
            else f"**#{row.id}**"
        )
        + f"   <@{row.user}>   ·   <t:{row.created}:R>"
        for row in rows[:10]
    ]
    if len(rows) > 10:
        lines.append(f"ve {len(rows) - 10} başvuru daha")
    return panel(
        guild,
        f"⏰  {len(rows)} başvuru {hours} saattir yanıt bekliyor",
        "\n".join(lines) + "\n\nTümünü **/kayıtlar** ile aç.",
        ORANGE,
    )


# İnceleme kanalındaki açık başvuru kartını durumuna göre çizer. Form yanıtlarını yazmaz, yetkili
# onları kişisel ekranda açar.
# Çağıran: cogs.registration.Registration.submit, cogs.registration.Registration.refresh_card.
# Kullandığı: stage, panel, cogs.registration.Decision.correction, clean.
def queue_card(guild, request, archive):
    """İnceleme kanalında açık başvurunun durumunu göster."""
    icon, label, color = STAGES[stage(request, archive)]
    lines = [
        f"👤 Başvuru sahibi · <@{request.user}>",
        f"📥 Oluşturuldu · <t:{request.created}:f> · <t:{request.created}:R>",
    ]
    if archive.claimed_by:
        lines.append(f"🔍 Üstlenen · <@{archive.claimed_by}> · <t:{archive.claimed_at}:R>")
    embed = panel(guild, f"{icon}  Başvuru #{request.id} — {label}", "\n".join(lines), color)
    if archive.correction:
        embed.add_field(name="🟠 Düzeltme gerekçesi", value=clean(archive.correction), inline=False)
    embed.add_field(
        name="Form yanıtları", value="Yalnızca senin göreceğin ekranda açılır.", inline=False
    )
    return embed


# Kayıtlı rol kimliklerini etiketlere çevirir. Eski kaydın bulunmaması ile hiç rol verilmemesini
# farklı metinle gösterir.
# Çağıran: result_card.
def roles_text(value, empty):
    if value is None:
        return MISSING
    return " ".join(f"<@&{rid}>" for rid in value.split(",") if rid) or empty


# Seçilen rengi ve uygulanma sonucunu yazar. Eski, varsayılan ve başarısız durumları birbirinden
# ayırır.
# Çağıran: result_card.
# Kullandığı: clean.
def color_text(archive):
    if archive.color is None:
        return MISSING
    if not archive.color:
        return "Varsayılan"
    result = COLOR_RESULTS.get(archive.color_applied)
    return clean(archive.color) + (f" · {result}" if result else "")


# Karar sonrasında kalıcı arşiv kartını olay geçmişinden kurar. Kişisel form yanıtlarını içermez.
# Çağıran: cogs.registration.Registration.archive_card, details_card.
# Kullandığı: person, clean, color_text, roles_text, panel ve 1 yer daha.
def result_card(guild, request, archive, events, known=()):
    """Sonuçlanan başvurunun kalıcı kartını hazırla."""
    icon, label, color = STAGES[request.state]
    approved = request.state == "approved"
    lines = [f"👤 **Başvuru sahibi:** {person(guild, request.user, known)}"]
    if approved:
        nickname = MISSING if archive.nickname is None else clean(archive.nickname)
        lines += [
            f"🏷️ **Kayıt sonrası takma ad:** {nickname or 'Uygulanmadı'}",
            f"🎨 **Seçilen isim rengi:** {color_text(archive)}",
            f"🎭 **Verilen roller:** {roles_text(archive.roles_added, 'Üye rolü zaten vardı')}",
            f"🗑️ **Kaldırılan roller:** {roles_text(archive.roles_removed, 'Yok')}",
        ]
    embed = panel(guild, f"{icon}  Başvuru #{request.id} — {label}", "\n".join(lines), color)

    steps = [f"📥 **Oluşturuldu:** <t:{request.created}:f>"]
    if archive.claimed_by:
        steps += [
            f"🔍 **Üstlenen:** {person(guild, archive.claimed_by, known)}",
            f"🕒 **İnceleme başlangıcı:** <t:{archive.claimed_at}:f>",
        ]
    elif request.state in ("approved", "rejected"):
        steps.append("🔍 **Üstlenen:** Üstlenme kaydı yok")
    voice = next((item for item in events if item.event == "voice"), None)
    if voice:
        steps.append(f"🎙️ **Sesli teyit:** {person(guild, voice.actor, known)}")
    if request.state in ("approved", "rejected"):
        title = "✅ **Onaylayan:**" if approved else "⛔ **Reddeden:**"
        steps.append(f"{title} {person(guild, request.reviewer, known)}")
    if request.resolved:
        steps.append(f"📅 **Sonuçlanma:** <t:{request.resolved}:f> · <t:{request.resolved}:R>")
        if archive.claimed_at:
            steps.append(
                f"🔎 **İnceleme süresi:** {duration(request.resolved - archive.claimed_at)}"
            )
        steps.append(f"⏱️ **Toplam işlem süresi:** {duration(request.resolved - request.created)}")
    embed.add_field(name="📋 Başvuru süreci", value="\n".join(steps), inline=False)

    if request.state == "rejected":
        embed.add_field(
            name="📩 Ret gerekçesi", value=clean(request.reason) or MISSING, inline=False
        )
    elif request.state == "left":
        embed.add_field(name="İptal gerekçesi", value="Üye sunucudan ayrıldı.", inline=False)
    if archive.staff_note:
        embed.add_field(name="📝 Yetkili notu", value=clean(archive.staff_note), inline=False)
    return embed.set_footer(text=f"{BOT_NAME}   /   Başvuru arşivi")


# Yetkilinin ayrıntı ekranına kimlik, hesap tarihi ve güncelleme bilgisini ekler. Herkese görünen
# sonuç kartını sade tutar.
# Çağıran: cogs.registration.ResultCard.details.
# Kullandığı: result_card.
def details_card(guild, request, archive, events):
    """Sonuç kartını güncel kayıtla yeniden kur ve teknik bilgileri ekle."""
    embed = result_card(guild, request, archive, events)
    account = int(discord.utils.snowflake_time(request.user).timestamp())
    lines = [
        f"Üye kimliği · `{request.user}`",
        f"Discord hesabı · <t:{account}:D>",
        f"Kayıtlı adım · {len(events)}",
    ]
    if archive.updated_at:
        lines.append(f"Son güncelleme · <t:{archive.updated_at}:f>")
    embed.add_field(name="🗂️ Kayıt bilgileri", value="\n".join(lines), inline=False)
    embed.add_field(
        name="🔒 Form yanıtları",
        value="Başvuru yanıtları karar sonrasında silinir. Onaylanan üyenin yaşı, cinsiyeti ve oyunları üye kartında tutulur. Kartı yalnızca sunucu sahibi açar.",
        inline=False,
    )
    return embed


# Başvuru adımlarını kişi ve zamanla sıralar. Mesaj sınırı aşılmasın diye yalnızca son
# HISTORY_LIMIT adımı gösterir.
# Çağıran: cogs.registration.ResultCard.history.
# Kullandığı: panel.
def history_card(guild, request, events):
    """Son işlemleri eskiden yeniye sırala."""
    _, _, color = STAGES[request.state]
    lines = [
        f"<t:{item.created}:f> · **{EVENTS.get(item.event, item.event)}**"
        + (f" · <@{item.actor}>" if item.actor else "")
        + (f"\n> {item.details}" if item.details else "")
        for item in events[-HISTORY_LIMIT:]
    ]
    embed = panel(guild, f"🕒  Başvuru #{request.id} — İşlem geçmişi", "\n".join(lines), color)
    if len(events) > HISTORY_LIMIT:
        embed.set_footer(text=f"Son {HISTORY_LIMIT} işlem gösteriliyor. Toplam {len(events)}.")
    return embed
