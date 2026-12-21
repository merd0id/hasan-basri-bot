"""Uyarı sayısına göre otomatik iletişim kısıtlaması."""

import json
from datetime import timedelta

import discord

KEY = "warn_steps"


def steps(store, gid):
    """Uyarı sayısı → dakika eşlemesi. Varsayılan olarak boştur."""
    return {int(n): m for n, m in json.loads(store.get(gid, KEY, "{}")).items()}


def configure(store, gid, count, minutes):
    """Kademeyi yaz, sıfır dakika ile kaldır."""
    current = steps(store, gid)
    if minutes:
        current[count] = minutes
    else:
        current.pop(count, None)
    store.put(gid, KEY, json.dumps(current) if current else None)


def summary(store, gid):
    return "\n".join(f"{n}. uyarı → {m} dk susturma" for n, m in sorted(steps(store, gid).items()))


async def escalate(bot, guild, target):
    """İptal edilmemiş uyarı sayısı bir kademeye denk geldiyse kısıtla.

    Vaka bot adına açılır, yetkilinin kişisel ceza limitini kullanmaz. Not döndürür.
    """
    store = bot.store
    count = store.db.execute(
        "SELECT count(*) FROM cases WHERE guild=? AND target=? AND action='warn' AND status='completed'",
        (guild.id, target.id),
    ).fetchone()[0]
    minutes = steps(store, guild.id).get(count)
    if not minutes:
        return None
    ends = discord.utils.utcnow() + timedelta(minutes=minutes)
    if target.timed_out_until and target.timed_out_until >= ends:
        return f"{count}. uyarı. Süren kısıtlama daha uzun, değiştirilmedi."
    reason = f"{minutes} dk • {count}. uyarı kademesi"
    case = store.reserve(guild.id, bot.user.id, target.id, "timeout", reason, True)
    try:
        await target.timeout(ends, reason=f"#{case} | {bot.user.id} | {reason}")
    except discord.HTTPException as exc:
        store.finish(case, "rejected" if 400 <= exc.status < 500 else "unknown")
        return f"{count}. uyarı kademesi uygulanamadı. Botun izinlerini ve rol sırasını kontrol et."
    store.finish(case, "completed")
    store.expire(case, minutes)
    return f"{count}. uyarı kademesi · {minutes} dk kısıtlandı (#{case})"
