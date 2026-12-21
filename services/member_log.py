"""Üyelik kartları. Davet kodu veya başvuru metni saklanmaz."""

import asyncio
import logging
import time

import discord

from core.audit import profile
from core.audit_details import clean
from database import logbook


def when(stamp):
    return f"<t:{stamp}:f>\n<t:{stamp}:R>" if stamp else "Bilinmiyor"


def registration(store, guild, user, joined):
    """Rol durumunu geçmiş kararlardan ayır. Yeniden girişte eski onayı taşımama."""
    pair = store.roles(guild.id)
    roles = getattr(user, "roles", None)
    if user.bot:
        return [("Kayıt", "Bot hesabı")]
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
    result = [("Kayıt durumu", status)]
    if approval:
        number, actor, stamp = approval
        result.extend(
            [
                ("Kaydeden" if joined else "Son kayıt yetkilisi", profile(actor)),
                ("Kayıt işlemi", f"#{number} · <t:{int(stamp)}:f>"),
            ]
        )
    else:
        result.append(("Kaydeden", "Onay kaydı yok"))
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
                    "Son başvuru",
                    f"#{n} · {label} · <t:{created}:d>"
                    + (f"\nİnceleyen <@{reviewer}>" if reviewer else ""),
                )
            )
    return result


EXIT_LABELS = {"kick": "Atıldı", "ban": "Yasaklandı"}


def describe_exit(action, actor, reason):
    text = EXIT_LABELS[action]
    if actor:
        text += f" · Yetkili <@{actor}>"
    return text + (
        f"\nSebep: {clean(reason)}" if (reason or "").strip() else "\nSebep belirtilmedi"
    )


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


def span(seconds):
    d, rest = divmod(max(0, seconds), 86400)
    h, m = rest // 3600, rest // 60 % 60
    return " ".join(f"{n} {u}" for n, u in ((d, "gün"), (h, "sa"), (m, "dk")) if n) or "1 dk'dan az"


def member_report(store, g, user, joined, now, source, inviter, leaving=False, reason=None):
    """Kartı üç sütunlu bloklara diz: zaman çizgisi, kayıt, katılım, roller."""
    created = int(user.created_at.timestamp())
    young = now - created < 172800
    fields = [
        ("Hesap açılışı", when(created) + (" · ⚠️ Yeni hesap" if young else "")),
        ("Sunucuya giriş", when(joined)),
    ]
    if leaving:
        fields.append(("Çıkış", when(now)))
    joins, seconds = logbook.member_stats(store.db, g.id, user.id, joined, now, leaving)
    history = f"{joins} giriş · toplam {span(seconds)}"
    if leaving:
        fields.extend(
            [
                ("Üyelik süresi", span(now - joined) if joined else "Giriş kaydı yok"),
                ("Geçmiş", history),
            ]
        )
    registered = registration(store, g, user, joined)
    status = registered.pop(0)
    fields.append(status)
    if leaving:
        fields.append(
            (
                "Çıkış nedeni",
                reason
                or "Discord ayrılma olayında neden bildirmiyor. Atma ve yasak işlemleri için sunucu kayıtlarına bak.",
            )
        )
    fields.extend(registered)
    fields.append(("Katılım kaynağı", source))
    if inviter:
        fields.append(("Olası davet eden", profile(inviter)))
    if not leaving:
        fields.append(("Geçmiş", history))
    if getattr(user, "premium_since", None):
        fields.append(("Takviye başlangıcı", when(int(user.premium_since.timestamp()))))
    if hasattr(user, "roles"):
        roles = [r for r in reversed(user.roles) if r.id != g.id]
        fields.append(
            (
                f"Roller · {len(roles)}",
                " ".join(r.mention for r in roles[:30])
                + (f" +{len(roles) - 30}" if len(roles) > 30 else "")
                or "Ek rol yok",
            )
        )
    names = clean(user.name)
    if clean(user.display_name) != names:
        names += f" · {clean(user.display_name)}"
    text = f"**{'Bot' if user.bot else 'Üye'}** · <@{user.id}> · `{user.id}`\n{names}"
    if g.member_count is not None:
        text += f"\nSunucuda artık **{g.member_count}** hesap var · botlar dahil"
    return {
        "subject_id": user.id,
        "title": "Sunucudan ayrıldı" if leaving else "Sunucuya katıldı",
        "color": 0xF68A39 if leaving else 0x33D69F,
        "text": text,
        "fields": fields,
        "thumbnail": str(user.display_avatar.url),
    }
