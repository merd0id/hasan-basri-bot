"""Ceza kaldırılınca ilk log kartını güncelle."""

import logging
import time

import aiohttp
import discord

from core.log_buttons import add_actions
from core.theme import GRAY

log = logging.getLogger(__name__)


# Vaka numarasıyla log mesajının yerini eşler. Ceza kaldırıldığında settle bu kaydı kullanarak ilk
# kartı bulur.
# Çağıran: core.audit.audit_event.
def remember(db, guild_id, case, channel_id, message_id):
    """Vakanın kartını sakla. Kart metni değil yalnızca kimlikler tutulur."""
    with db:
        db.execute(
            "INSERT OR REPLACE INTO log_cards(case_id,guild,channel,message) VALUES(?,?,?,?)",
            (case, guild_id, channel_id, message_id),
        )


# Belirtilen türdeki son tamamlanmış vakayı bulur. Ceza Discord üzerinden elle kaldırıldığında
# hangi kartın kapanacağını bu belirler.
# Çağıran: cogs.moderation.Moderation.unban, cogs.safety.Safety.on_audit_log_entry_create,
# services.moderation.perform.
def active(db, guild_id, target, action):
    """Üyenin yürürlükteki son cezasının numarası. Süresi dolmuş susturma sayılmaz."""
    row = db.execute(
        """SELECT c.id,e.until FROM cases c LEFT JOIN expiry e ON e.id=c.id
        WHERE c.guild=? AND c.target=? AND c.action=? AND c.status='completed'
        ORDER BY c.id DESC LIMIT 1""",
        (guild_id, target, action),
    ).fetchone()
    if not row or (action == "timeout" and (row[1] or 0) <= time.time()):
        return None
    return row[0]


# Kartı bulup griye çevirir, düğmeleri kaldırma düğmesi olmadan yeniden kurar ve kaydı siler.
# Geçici ağ hatasında kayıt silinmez.
# Çağıran: cogs.moderation.Moderation.unban, cogs.moderation.Moderation.revoke,
# cogs.safety.Safety.on_audit_log_entry_create, services.moderation.perform.
# Kullandığı: core.log_buttons.add_actions.
async def settle(bot, guild, case, actor):
    """Kartı griye çevir ve cezayı kaldıranı yaz. Hata asıl işlemi etkilemez."""
    db = bot.store.db
    row = db.execute(
        "SELECT channel,message FROM log_cards WHERE guild=? AND case_id=?", (guild.id, case)
    ).fetchone()
    channel = guild.get_channel(row[0]) if row else None
    if not channel:
        return
    try:
        card = await channel.fetch_message(row[1])
        if card.embeds:
            embed = card.embeds[0].copy()
            embed.color = GRAY
            who = f" · <@{actor}>" if actor else ""
            embed.description = (
                f"🔓 **Kaldırıldı**{who} · <t:{int(time.time())}:f>\n{embed.description or ''}"
            )
            target = db.execute("SELECT target FROM cases WHERE id=?", (case,)).fetchone()[0]
            view = discord.ui.View(timeout=600)
            add_actions(view, target, note=True)
            await card.edit(embed=embed, view=view)
    except discord.NotFound:
        pass
    except (discord.HTTPException, aiohttp.ClientError, OSError):
        log.warning("Ceza kartı güncellenemedi • %s", case, exc_info=True)
        return
    with db:
        db.execute("DELETE FROM log_cards WHERE case_id=?", (case,))
