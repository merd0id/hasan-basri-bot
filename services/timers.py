"""Süresi dolunca geri alınacak işler: yasak, kanal kilidi, yavaş mod ve oylama özeti.

Kayıtlar veritabanında durur. Bot kapalıyken süresi dolan iş, açılıştan sonraki ilk turda yapılır.
"""

import json
import logging
import time

import discord

from core import log_cards
from core.audit import audit_event
from core.theme import ACCENT
from database.store import Denied

logger = logging.getLogger(__name__)
RETRY = 300
BLOCKED = 3600


# İşi kaydeder. Aynı hedefin önceki kaydı yenisiyle değişir, iki süre yarışmaz.
# Çağıran: services.moderation.perform, cogs.admin.Admin.lock, cogs.admin.Admin.slowmode,
# cogs.community.Community.poll.
def plan(db, gid, kind, target, due, data=None):
    """Hedefin süreli işini yaz veya yenile."""
    with db:
        db.execute(
            "INSERT OR REPLACE INTO timers VALUES(?,?,?,?,?)",
            (gid, kind, target, int(due), json.dumps(data)),
        )


# Bekleyen işin verisini okur, kayıt yoksa None döner.
# Çağıran: cogs.admin.Admin.slowmode.
def pending(db, gid, kind, target):
    """Hedefin bekleyen kaydını getir."""
    row = db.execute(
        "SELECT data FROM timers WHERE guild=? AND kind=? AND target=?", (gid, kind, target)
    ).fetchone()
    return json.loads(row[0]) if row else None


# Bekleyen işi siler. Yasak veya kilit elle kaldırılınca çağrılır.
# Çağıran: cogs.moderation.Moderation.unban, cogs.admin.Admin.unlock, services.moderation.perform
# ve run.
def drop(db, gid, kind, target):
    """Hedefin süreli işini iptal et."""
    with db:
        db.execute("DELETE FROM timers WHERE guild=? AND kind=? AND target=?", (gid, kind, target))


# Süresi dolan yasağı kaldırır. Discord'daki yasağın nedeni vaka numarasını taşımıyorsa biri yasağı
# elle yenilemiştir, o yasağa dokunulmaz.
# Çağıran: run.
# Kullandığı: services.moderation.log_action, core.log_cards.settle.
async def lift_ban(bot, g, uid, case):
    from services.moderation import log_action

    store, target = bot.store, discord.Object(id=uid)
    ban = await g.fetch_ban(target)
    if not (ban.reason or "").startswith(f"#{case} |"):
        return
    reason = f"Süreli yasak #{case} sona erdi"
    await g.unban(target, reason=reason)
    lifted = store.reserve(g.id, g.me.id, uid, "unban", reason, True)
    store.finish(lifted, "completed")
    await log_action(bot, g, g.me.id, target, "unban", lifted, reason)
    await log_cards.settle(bot, g, case, g.me.id)


# Süreli kilidi açar. Kilit kaydı kalmadıysa veya izin elle açıldıysa kanala dokunmaz.
# Çağıran: run.
# Kullandığı: cogs.admin.set_lock, core.audit.audit_event.
async def open_channel(bot, g, cid, _):
    from cogs.admin import set_lock

    channel = g.get_channel(cid)
    if not channel or not bot.store.get(g.id, f"lock:{cid}"):
        return
    if channel.overwrites_for(g.default_role).send_messages is not False:
        return bot.store.put(g.id, f"lock:{cid}", None)
    await set_lock(channel, bot.store, False)
    try:
        await channel.send(
            embed=discord.Embed(description="🔓 Kanal yeniden yazışmaya açık.", color=ACCENT)
        )
    except discord.HTTPException:
        pass
    await audit_event(
        bot, g, f"{channel.mention} · Süre doldu", title="Kanal açıldı", actor_id=g.me.id
    )


# Yavaş modu eski değerine döndürür. Değer bu arada elle değiştiyse yeni ayar korunur.
# Çağıran: run.
# Kullandığı: core.audit.audit_event.
async def restore_pace(bot, g, cid, data):
    before, applied = data
    channel = g.get_channel(cid)
    if not channel or channel.slowmode_delay != applied:
        return
    await channel.edit(slowmode_delay=before, reason="Süreli yavaş mod sona erdi")
    await audit_event(
        bot,
        g,
        f"{channel.mention} · {f'{before} saniye' if before else 'Kapalı'} · Süre doldu",
        title="Yavaş mod",
        actor_id=g.me.id,
    )


# Biten oylamanın oylarını çubuklarla özetler. Oylamaya yanıt olarak gönderir.
# Çağıran: run.
# Kullandığı: poll_card.
async def sum_poll(bot, g, mid, cid):
    channel = g.get_channel_or_thread(cid)
    if not channel:
        return
    message = await channel.fetch_message(mid)
    if message.poll:
        await message.reply(embed=poll_card(message.poll), mention_author=False)


# Seçenekleri oy sayısına göre sıralar. Eşitlikte birinciliği paylaşanların hepsine kupa koyar.
# Çağıran: sum_poll.
def poll_card(poll):
    """Oylama sonucu kartı."""
    rows = sorted(((a.vote_count, a.text or "—") for a in poll.answers), reverse=True)
    total, best = sum(n for n, _ in rows), rows[0][0] if rows else 0
    lines = []
    for n, text in rows:
        share = n / total if total else 0
        filled = round(share * 10)
        lines.append(
            f"{'🏆 ' if n and n == best else ''}**{discord.utils.escape_markdown(text)}**\n"
            f"{'▰' * filled}{'▱' * (10 - filled)}  %{share * 100:.0f} · {n} oy"
        )
    card = discord.Embed(
        title="🗳️  " + discord.utils.escape_markdown(str(poll.question))[:240],
        description="\n\n".join(lines) if total else "Hiç oy kullanılmadı.",
        color=ACCENT,
    )
    return card.set_footer(text=f"Oylama bitti · Toplam {total} oy")


JOBS = {"ban": lift_ban, "lock": open_channel, "slow": restore_pace, "poll": sum_poll}


# Sunucunun süresi dolan işlerini yapar ve kaydını siler. Ağ hatası beş dakika, izin eksikliği bir
# saat sonra yeniden denenir. Hedef artık yoksa kayıt silinir.
# Çağıran: cogs.automation.Automation.timed.
async def run(bot, g):
    """Zamanı gelen işleri uygula."""
    db = bot.store.db
    for kind, target, due, data in db.execute(
        "SELECT kind,target,due,data FROM timers WHERE guild=? AND due<=unixepoch() ORDER BY due LIMIT 20",
        (g.id,),
    ).fetchall():
        try:
            await JOBS[kind](bot, g, target, json.loads(data))
        except (discord.NotFound, Denied):
            pass
        except (discord.HTTPException, OSError, TimeoutError) as exc:
            blocked = isinstance(exc, discord.Forbidden)
            logger.warning(
                "Süreli iş yapılamadı, yeniden denenecek • %s • %s • %s", g.id, kind, exc
            )
            with db:
                db.execute(
                    "UPDATE timers SET due=? WHERE guild=? AND kind=? AND target=? AND due=?",
                    (time.time() + (BLOCKED if blocked else RETRY), g.id, kind, target, due),
                )
            continue
        # İş sürerken aynı hedefe yeni süre verilmiş olabilir, yalnızca yapılan kayıt silinir.
        with db:
            db.execute(
                "DELETE FROM timers WHERE guild=? AND kind=? AND target=? AND due=?",
                (g.id, kind, target, due),
            )
