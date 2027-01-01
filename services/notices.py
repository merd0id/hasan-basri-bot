"""Basri Coin özel mesajları: gelen transfer ve hazır günlük ödül."""

import re
import time

import discord

from core.theme import GOLD
from database.store import Denied

PAIR_WAIT = 600


# Günlük ödül bildirimi isteyen üyeyi bulur. Varsayılan kapalıdır.
# Çağıran: cogs.bank.Notices.
def wants_daily(store, gid, uid):
    return store.get(gid, f"notify_daily:{uid}") is not None


# Tercihi yazar. Değer, hakkında bildirim gönderilmiş son ödülün alınma anıdır; ödül zaten hazırsa
# üyeye hemen mesaj gitmez.
# Çağıran: cogs.bank.Notices.daily.
def set_daily(store, gid, uid, on):
    """Günlük ödül bildirimini aç veya kapat."""
    row = store.db.execute(
        "SELECT daily FROM wallet WHERE guild=? AND user=? AND daily<=unixepoch()-86400",
        (gid, uid),
    ).fetchone()
    store.put(gid, f"notify_daily:{uid}", (row and row[0] or 0) if on else None)


# Transfer bildirimi isteyen üyeyi bulur. Varsayılan açıktır.
# Çağıran: cogs.bank.Notices, transfer.
def wants_transfer(store, gid, uid):
    return store.get(gid, f"mute_transfer:{uid}") is None


# Transfer bildirimini açar veya kapatır.
# Çağıran: cogs.bank.Notices.incoming.
def set_transfer(store, gid, uid, on):
    store.put(gid, f"mute_transfer:{uid}", None if on else 1)


# Transfer notunu denetler. Not bot tarafından özel mesajla iletildiği için bağlantı taşıyamaz.
# Çağıran: cogs.arcade.Arcade.send.
# Kullandığı: database.store.Denied.
def clean_note(text):
    """Notta bağlantı varsa reddet."""
    if text and re.search(r"https?://|www\.|discord(?:app)?\.(?:gg|com)/", text, re.IGNORECASE):
        raise Denied("Notta bağlantı kullanma.")


# Alıcıya transferi haber verir. Aynı gönderenden aynı kişiye on dakikada bir mesaj gider, küçük
# tutarlarla mesaj yağdırılamaz.
# Çağıran: cogs.arcade.Arcade.send.
# Kullandığı: wants_transfer.
async def transfer(i, member, amount, note):
    """Mesaj gittiyse True döndür."""
    bot = i.client
    if not wants_transfer(bot.store, i.guild_id, member.id):
        return False
    sent = getattr(bot, "transfer_told", None) or {}
    now, key = time.monotonic(), (i.guild_id, i.user.id, member.id)
    if sent.get(key, 0) > now:
        return False
    bot.transfer_told = {k: v for k, v in sent.items() if v > now} | {key: now + PAIR_WAIT}
    card = discord.Embed(
        title="💸  Basri Coin geldi",
        description=f"{i.user.mention} sana **{amount} Basri Coin** gönderdi."
        + (f"\n> {discord.utils.escape_markdown(note)}" if note else ""),
        color=GOLD,
    )
    card.set_footer(text=f"{i.guild.name} · /bakiye → Bildirimler ile kapatabilirsin.")
    try:
        await member.send(embed=card)
    except discord.HTTPException:
        return False
    return True


# Ödülü hazır olan üyelere bir kez haber verir. Mesajları kapalı üyenin tercihi kapatılır, her
# dakika yeniden denenmez.
# Çağıran: cogs.automation.Automation.daily_ready.
async def daily(bot, g):
    """Günlük ödül bildirimlerini gönder."""
    rows = bot.store.db.execute(
        """SELECT p.key,w.user,w.daily FROM preferences p
        JOIN wallet w ON w.guild=p.guild AND p.key='notify_daily:'||w.user
        WHERE p.guild=? AND p.key LIKE 'notify_daily:%' AND w.daily>0
        AND w.daily<=unixepoch()-86400 AND CAST(p.value AS INTEGER)!=w.daily LIMIT 20""",
        (g.id,),
    ).fetchall()
    for key, uid, claimed in rows:
        member = g.get_member(uid)
        if not member:
            continue
        card = discord.Embed(
            title="🎁  Günlük ödülün hazır",
            description=f"**{g.name}** sunucusunda `/günlük` yazıp 50 Basri Coin alabilirsin.",
            color=GOLD,
        )
        card.set_footer(text="/bakiye → Bildirimler ile kapatabilirsin.")
        try:
            await member.send(embed=card)
        except (discord.Forbidden, discord.NotFound):
            bot.store.put(g.id, key, None)
            continue
        except discord.HTTPException:
            continue
        bot.store.put(g.id, key, claimed)
