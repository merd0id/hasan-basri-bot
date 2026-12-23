"""Üyelik kartları. Davet kodu veya başvuru metni saklanmaz."""

import asyncio
import logging
import time

import discord

from core.audit_details import clean
from core.theme import ACCENT, GREEN, ORANGE, RED
from database import logbook

NO_APPROVAL = ("🛡️ Kaydeden", "Onay kaydı yok")


# Zaman damgasını tarih ve göreli süre olarak iki satırda yazar. Discord bunu her okuyucunun kendi
# saat dilimine çevirir.
# Çağıran: member_report.
def when(stamp):
    return f"<t:{stamp}:f>\n<t:{stamp}:R>" if stamp else "Bilinmiyor"


# Kullanıcı kimliğini etiket ve kopyalanabilir numara olarak yazar. Üye sunucudan ayrılsa bile
# kartta kim olduğu anlaşılır.
# Çağıran: registration, member_report, nick_report, services.registration.Registry.decide.
def person(user_id):
    """Kişiyi dar sütuna sığacak biçimde iki satırda göster."""
    return f"<@{user_id}>\n`{user_id}`" if user_id else "Belirlenemedi"


# Üyenin şu anki rolünü, onay vakasını ve son başvurusunu kart alanlarına çevirir. Yalnızca bu
# katılıştan sonraki kayıtlara bakar.
# Çağıran: member_report.
# Kullandığı: person.
def registration(store, guild, user, joined):
    """Rol durumunu geçmiş kararlardan ayır. Yeniden girişte eski onayı taşımama."""
    pair = store.roles(guild.id)
    roles = getattr(user, "roles", None)
    if user.bot:
        return [("🤖 Hesap türü", "Bot")]
    if user.id == guild.owner_id:
        status = "Sunucu sahibi"
    elif roles is None or not pair or not guild.get_role(pair[1]):
        status = "Üye rolü doğrulanamadı"
    else:
        status = "🟢 Üye" if any(r.id == pair[1] for r in roles) else "🟠 Kayıtsız"
    db = store.db
    approval = db.execute(
        """SELECT id,actor,created FROM cases
        WHERE guild=? AND target=? AND action='approve' AND status='completed'
        AND created>=? ORDER BY id DESC LIMIT 1""",
        (guild.id, user.id, joined or 0),
    ).fetchone()
    result = [("🏷️ Kayıt durumu", status)]
    if approval:
        number, actor, stamp = approval
        result.extend(
            [
                ("🛡️ Kaydeden" if joined else "🛡️ Son kaydeden", person(actor)),
                ("✅ Kayıt işlemi", f"#{number}\n<t:{int(stamp)}:f>"),
            ]
        )
    else:
        result.append(NO_APPROVAL)
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='applications'").fetchone():
        row = db.execute(
            "SELECT id,state,reviewer,created FROM applications WHERE guild=? AND user=? AND created>=? ORDER BY id DESC LIMIT 1",
            (guild.id, user.id, joined or 0),
        ).fetchone()
        if row:
            n, state, reviewer, created = row
            label = {
                "approved": "Onaylandı",
                "pending": "İncelemede",
                "rejected": "Reddedildi",
                "left": "Üye ayrıldı",
                "unknown": "Kontrol gerekli",
            }.get(state, "Sonuç bekleniyor")
            result.append(
                (
                    "📨 Son başvuru",
                    f"#{n} · {label}\n<t:{created}:d>"
                    + (f"\nİnceleyen <@{reviewer}>" if reviewer else ""),
                )
            )
    return result


EXIT_LABELS = {"kick": "Atıldı", "ban": "Yasaklandı"}


# Atma veya yasak bilgisini, yetkiliyi ve sebebi tek metinde birleştirir. exit_reason hem kendi
# vakasından hem denetim kaydından gelen sonucu bununla yazar.
# Çağıran: exit_reason.
# Kullandığı: core.audit_details.clean.
def describe_exit(action, actor, reason):
    text = EXIT_LABELS[action]
    if actor:
        text += f" · Yetkili <@{actor}>"
    return text + (
        f"\nSebep: {clean(reason)}" if (reason or "").strip() else "\nSebep belirtilmedi"
    )


# Son bir dakikadaki bot vakasını, yoksa Discord denetim kaydını arar. İkisinde de iz yoksa üyenin
# kendi ayrıldığını, okuma başarısızsa nedeninin bilinmediğini döndürür.
# Çağıran: cogs.safety.Safety.on_raw_member_remove.
# Kullandığı: describe_exit.
async def exit_reason(bot, guild, user_id, attempts=3, delay=1.0):
    """Ayrılmanın atma, yasak veya üyenin kendi kararı olduğunu belirle.

    Discord ayrılma olayında neden göndermez. Önce botun kendi vakasına, sonra denetim
    kaydına bakılır. Denetim kaydı olaydan biraz sonra oluşabildiği için kısa aralıklarla
    yeniden okunur.
    """
    since = time.time() - 60
    row = bot.store.db.execute(
        """SELECT action,actor,reason FROM cases WHERE guild=? AND target=?
        AND action IN ('kick','ban') AND status IN ('pending','completed') AND created>=?
        ORDER BY id DESC LIMIT 1""",
        (guild.id, user_id, since),
    ).fetchone()
    if row:
        return describe_exit(*row)
    me = getattr(guild, "me", None)
    if not me or not me.guild_permissions.view_audit_log:
        return "Belirlenemedi · Botun Denetim Kaydını Görüntüle izni yok"
    try:
        for attempt in range(attempts):
            for action in (discord.AuditLogAction.ban, discord.AuditLogAction.kick):
                async for entry in guild.audit_logs(limit=10, action=action):
                    if entry.created_at.timestamp() < since:
                        break
                    if getattr(entry.target, "id", None) == user_id:
                        return describe_exit(action.name, entry.user_id, entry.reason)
            if attempt + 1 < attempts:
                await asyncio.sleep(delay)
    except discord.HTTPException:
        logging.getLogger(__name__).warning("Denetim kaydı okunamadı • %s", guild.id)
        return "Belirlenemedi · Denetim kaydı okunamadı"
    return "Kendi ayrıldı"


# Saniyeyi gün, saat ve dakika olarak kısa metne çevirir. Bir dakikanın altındaki süre boş
# görünmesin diye ayrıca yazılır.
# Çağıran: member_report.
def span(seconds):
    d, rest = divmod(max(0, seconds), 86400)
    h, m = rest // 3600, rest // 60 % 60
    return " ".join(f"{n} {u}" for n, u in ((d, "gün"), (h, "sa"), (m, "dk")) if n) or "1 dk'dan az"


# Katılma ve ayrılma log kartının başlığını, rengini, metnini ve alanlarını üretir. Yeni açılmış
# hesabı uyarıyla belirtir ve gereksiz boş alanları eklemez.
# Çağıran: cogs.safety.Safety.on_member_join, cogs.safety.Safety.on_raw_member_remove.
# Kullandığı: database.logbook.member_stats, span, person, when, registration ve 1 yer daha.
def member_report(store, g, user, joined, now, source, inviter, leaving=False, reason=None):
    """Kartı üç sütuna diz: önce kişi ve zaman, sonra kayıt ve davet bilgisi."""
    created = int(user.created_at.timestamp())
    young = now - created < 172800
    joins, seconds = logbook.member_stats(store.db, g.id, user.id, joined, now, leaving)
    history = f"{joins} giriş\nToplam {span(seconds)}"
    count = "Bilinmiyor" if g.member_count is None else f"**{g.member_count}** · botlar dahil"
    fields = [("👤 Bot" if user.bot else "👤 Üye", person(user.id))]
    fields.append(("📅 Hesap açılışı", when(created)))
    if leaving:
        fields += [
            ("📥 Sunucuya giriş", when(joined)),
            ("⏳ Üyelik süresi", span(now - joined) if joined else "Giriş kaydı yok"),
        ]
    fields.append(("👥 Üye sayısı", count))
    # Katılım anı kartın alt satırında durur. Ayrıca alan olarak tekrarlanmaz.
    if leaving or joins > 1:
        fields.append(("🔁 Giriş geçmişi", history))
    if leaving:
        fields.append(
            ("🚪 Çıkış nedeni", reason or "Belirlenemedi · Discord ayrılma nedenini bildirmiyor")
        )
    fields += [
        pair
        for pair in registration(store, g, user, joined)
        # Yeni gelen üyenin onayı zaten olamaz. Boş bilgiyle yer kaplama.
        if leaving or pair != NO_APPROVAL
    ]
    if not user.bot:
        fields.append(("🤝 Olası davet eden", person(inviter)))
    fields.append(("🔗 Katılım kaynağı", source))
    if getattr(user, "premium_since", None):
        fields.append(("💎 Takviye başlangıcı", when(int(user.premium_since.timestamp()))))
    roles = [r for r in reversed(getattr(user, "roles", ())) if r.id != g.id]
    if roles:
        fields.append(
            (
                "🎭 Roller",
                f"**{len(roles)}** · "
                + " ".join(r.mention for r in roles[:30])
                + (f" +{len(roles) - 30}" if len(roles) > 30 else ""),
            )
        )
    icon, verb = ("📤", "sunucudan ayrıldı") if leaving else ("📥", "sunucuya katıldı")
    text = f"{icon} <@{user.id}> (**{clean(user.name)}**) {verb}."
    if young:
        text += "\n⚠️ **Yeni hesap** · Açılalı 2 günden az oldu."
    return {
        "subject_id": user.id,
        "message_user": user,
        "title": "Sunucudan ayrıldı" if leaving else "Sunucuya katıldı",
        "color": (RED if (reason or "").startswith("Yasaklandı") else ORANGE) if leaving else GREEN,
        "text": text,
        "fields": fields,
    }


# Eski ve yeni takma adı, değiştireni ve gerekçeyi log kartına dönüştürür. Üyenin kendi değişikliği
# ile yetkilinin değişikliğini farklı cümleyle anlatır.
# Çağıran: cogs.safety.Safety.on_audit_log_entry_create, cogs.safety.Safety.on_member_update.
# Kullandığı: person, core.audit_details.clean.
def nick_report(user, before, after, actor=None, reason=None):
    """Takma ad değişikliğini iki olay kaynağı için de aynı kartla göster."""
    name = getattr(user, "name", None)
    fields = [
        ("👤 Üye", person(user.id)),
        ("↩️ Eski ad", clean(before or name or "Takma ad yok")),
        ("↪️ Yeni ad", clean(after or name or "Takma ad yok")),
    ]
    if actor:
        fields.append(("🛡️ Değiştiren", "Kendisi" if actor == user.id else person(actor)))
    if (reason or "").strip():
        fields.append(("📝 Gerekçe", clean(reason)))
    verb = "takma adını kaldırdı" if before and not after else "takma adını değiştirdi"
    if actor != user.id:
        verb = "için takma ad kaldırıldı" if before and not after else "için takma ad değişti"
    return {
        "actor_id": actor,
        "subject_id": user.id,
        "message_user": user,
        "title": "Takma ad değişti",
        "color": ACCENT,
        "text": f"✏️ <@{user.id}> {verb}.",
        "fields": fields,
    }
