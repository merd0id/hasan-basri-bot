"""Üyelik kartları. Davet kodu veya başvuru metni saklanmaz."""

import asyncio
import logging
import time

import discord

from core.audit import profile
from core.audit_details import clean
from database import logbook


def when(stamp):
    return f"<t:{stamp}:F>\n<t:{stamp}:R>" if stamp else "Bilinmiyor"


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
                ("Kayıt işlemi", f"#{number} · <t:{int(stamp)}:F>"),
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
                    f"#{n} · {label} · <t:{created}:F>"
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


def member_report(store, g, user, joined, now, source, inviter, leaving=False, reason=None):
    created = int(user.created_at.timestamp())
    fields = [
        ("Hesap", profile(user.id)),
        ("Kullanıcı adı", clean(user.name)),
        ("Görünen ad", clean(user.display_name)),
        ("Hesap açılışı", when(created)),
        (
            "Hesap yaşı",
            f"{max(0, now - created) // 86400} gün"
            + (" · ⚠️ Yeni hesap" if now - created < 172800 else ""),
        ),
        ("Sunucuya giriş", when(joined)),
    ]
    if leaving:
        duration = "Giriş kaydı yok"
        if joined:
            d, rest = divmod(max(0, now - joined), 86400)
            h, rest = divmod(rest, 3600)
            m, s = divmod(rest, 60)
            duration = f"{d} gün {h} sa {m} dk {s} sn"
        fields.extend([("Çıkış", when(now)), ("Üyelik süresi", duration)])
    if leaving:
        fields.append(
            (
                "Çıkış nedeni",
                reason
                or "Discord ayrılma olayında neden bildirmiyor. Atma ve yasak işlemleri için sunucu kayıtlarına bak.",
            )
        )
    joins, seconds = logbook.member_stats(store.db, g.id, user.id, joined, now, leaving)
    fields.extend(
        [
            ("İzlenen katılımlar", str(joins)),
            (
                "Toplam üyelik · tamamlanan",
                f"{seconds // 86400} gün {seconds // 3600 % 24} sa {seconds // 60 % 60} dk",
            ),
        ]
    )
    fields.extend(registration(store, g, user, joined))
    fields.append(("Katılım kaynağı", source))
    if inviter:
        fields.append(("Olası davet eden", profile(inviter)))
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
    if getattr(user, "premium_since", None):
        fields.append(("Takviye başlangıcı", when(int(user.premium_since.timestamp()))))
    if g.member_count is not None:
        fields.append(("Sunucudaki hesaplar", f"{g.member_count} · Botlar dahil"))
    return {
        "subject_id": user.id,
        "title": "Sunucudan ayrıldı" if leaving else "Sunucuya katıldı",
        "color": 0xF68A39 if leaving else 0x33D69F,
        "text": f"**{'Bot' if user.bot else 'Üye'}** · <@{user.id}> · `{user.id}`",
        "fields": fields,
        "thumbnail": str(user.display_avatar.url),
    }
