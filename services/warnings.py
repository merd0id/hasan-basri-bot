"""Uyarı sayısına göre otomatik yaptırım ve uyarıların geçerlilik süresi."""

import json
import time
from datetime import timedelta

import discord

from database.store import Denied

KEY = "warn_steps"
DAYS = "warn_days"
PENALTIES = {"kick": "sunucudan çıkarma", "ban": "yasaklama"}


def steps(store, gid):
    """Uyarı sayısı → dakika, "kick" veya "ban" eşlemesi. Varsayılan olarak boştur."""
    return {int(n): m for n, m in json.loads(store.get(gid, KEY, "{}")).items()}


def configure(store, gid, count, penalty):
    """Kademeyi yaz, sıfır ile kaldır."""
    if penalty not in PENALTIES and (type(penalty) is not int or not 0 <= penalty <= 40320):
        raise Denied("Geçerli bir ceza seç.")
    current = steps(store, gid)
    if penalty:
        current[count] = penalty
    else:
        current.pop(count, None)
    store.put(gid, KEY, json.dumps(current) if current else None)


def label(penalty):
    return PENALTIES.get(penalty) or f"{penalty} dk susturma"


def valid_days(store, gid):
    """Uyarının sayıldığı gün. 0 süresizdir."""
    return int(store.get(gid, DAYS, 0))


def count(store, gid, uid):
    """İptal edilmemiş ve süresi dolmamış uyarıları say. Eski kayıtlar geçmişte kalır."""
    days = valid_days(store, gid)
    return store.db.execute(
        "SELECT count(*) FROM cases WHERE guild=? AND target=? AND action='warn' AND status='completed' AND created>?",
        (gid, uid, time.time() - days * 86400 if days else 0),
    ).fetchone()[0]


def summary(store, gid):
    lines = [f"{n}. uyarı → {label(m)}" for n, m in sorted(steps(store, gid).items())]
    if days := valid_days(store, gid):
        lines.append(f"Uyarılar {days} gün sonra sayılmaz.")
    return "\n".join(lines)


async def escalate(bot, guild, target):
    """Geçerli uyarı sayısı bir kademeye denk geldiyse cezayı uygula.

    Vaka bot adına açılır, yetkilinin kişisel ceza limitini kullanmaz. Not döndürür.
    """
    store = bot.store
    total = count(store, guild.id, target.id)
    penalty = steps(store, guild.id).get(total)
    if not penalty:
        return None
    action = penalty if penalty in PENALTIES else "timeout"
    ends = None
    if action == "timeout":
        ends = discord.utils.utcnow() + timedelta(minutes=penalty)
        if target.timed_out_until and target.timed_out_until >= ends:
            return f"{total}. uyarı. Süren kısıtlama daha uzun, değiştirilmedi."
    reason = (f"{penalty} dk • " if ends else "") + f"{total}. uyarı kademesi"
    case = store.reserve(guild.id, bot.user.id, target.id, action, reason, True)
    note = f"#{case} | {bot.user.id} | {reason}"
    try:
        if action == "kick":
            await target.kick(reason=note)
        elif action == "ban":
            await target.ban(reason=note, delete_message_seconds=0)
        else:
            await target.timeout(ends, reason=note)
    except discord.HTTPException as exc:
        store.finish(case, "rejected" if 400 <= exc.status < 500 else "unknown")
        return f"{total}. uyarı kademesi uygulanamadı. Botun izinlerini ve rol sırasını kontrol et."
    store.finish(case, "completed")
    if not ends:
        return f"{total}. uyarı kademesi · {label(penalty)} uygulandı (#{case})"
    store.expire(case, penalty)
    return f"{total}. uyarı kademesi · {penalty} dk kısıtlandı (#{case})"
