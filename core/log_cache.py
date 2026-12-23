"""Güncel kanal ve log izinlerini hem yazarken hem okurken denetle."""

import re
from types import SimpleNamespace

import discord

from core.audit import destination
from core.log_filters import muted
from core.security import redact
from database import logbook


# redact çıktısına ek olarak "şifre: ..." gibi kalıpları da gizler. Üyenin yanlışlıkla yazdığı
# parola önbelleğe girmez.
# Çağıran: cogs.automod.AutoModerator.on_automod_action, cogs.events.Events.ticket,
# cogs.events.Events.transcript, cogs.guard.excerpts ve 3 yer daha.
# Kullandığı: core.security.redact.
def masked(value):
    return re.sub(
        r"(?i)\b(token|password|şifre|parola)\s*[:=]\s*[^\s]+", r"\1=[gizli]", redact(value)
    )


# Önbellek ayarına, kanal türüne, susturma filtresine, yaş sınırına ve log hedefine bakar. İzin
# varsa (kanal, nsfw_mi), yoksa None döner. volume=True yalnızca mesaj sayımı içindir ve metin
# ayarlarını aramaz.
# Çağıran: cogs.automod.AutoModerator.on_automod_action, cogs.cleanup.Cleanup.run,
# cogs.guard.Guard.on_message, remember ve 5 yer daha.
# Kullandığı: core.log_filters.muted, core.audit.destination.
def permitted(bot, guild, cid, *, volume=False):
    store = bot.store
    if (
        guild.id not in bot.allowed
        or not bot.intents.message_content
        or (
            not volume
            and (
                store.get(guild.id, "log_cache") != "1" or store.get(guild.id, "log_preview") != "1"
            )
        )
    ):
        return None
    channel = getattr(guild, "get_channel_or_thread", guild.get_channel)(cid)
    parent = channel.parent if isinstance(channel, discord.Thread) else channel
    if not isinstance(
        parent,
        (discord.TextChannel, discord.VoiceChannel, discord.StageChannel, discord.ForumChannel),
    ):
        return None
    if muted(store, guild.id, "message", cid) or muted(store, guild.id, "message", parent.id):
        return None
    if parent.is_nsfw() and store.get(guild.id, "log_preview_nsfw") != "1":
        return None
    target, _ = destination(bot, guild, "message")
    if not target or target.id == parent.id:
        return None
    return channel, parent.is_nsfw()


# Bot ve webhook mesajlarını atlar, izin varsa metni maskeleyerek logbook.save ile yazar. Mesaj
# silindiğinde içeriği gösterebilmenin tek yolu önceden saklamaktır.
# Çağıran: cogs.guard.Guard.on_message, cogs.guard.Guard.on_raw_message_edit.
# Kullandığı: permitted, database.logbook.save, masked.
def remember(bot, guild, message, body, mid, cid):
    if getattr(message.author, "bot", False) or getattr(message, "webhook_id", None):
        return
    allowed = permitted(bot, guild, cid)
    if allowed:
        logbook.save(bot.store.db, guild.id, cid, mid, message.author.id, masked(body), allowed[1])


# Okurken de izin denetler. Kayıt sonrasında kanal kapatıldıysa veya yaş sınırlı metin kapatıldıysa
# eski sürümler gösterilmez.
# Çağıran: cogs.cleanup.Cleanup.run, cogs.guard.Guard.on_raw_message_delete,
# core.audit.audit_event, core.log_buttons.Versions.read ve 4 yer daha.
# Kullandığı: permitted, database.logbook.versions.
def history(bot, guild, cid, mid):
    if not permitted(bot, guild, cid):
        return []
    rows = logbook.versions(bot.store.db, guild.id, cid, mid)
    if any(row[3] for row in rows) and bot.store.get(guild.id, "log_preview_nsfw") != "1":
        return []
    return rows


# Silme olayında discord.py mesajı bellekte tutuyorsa onu, yoksa kalıcı önbellekten kurulan benzer
# bir nesneyi döndürür. Bot yeniden başladıktan sonra silinen mesajlar da böyle loglanır.
# Çağıran: cogs.guard.Guard.on_raw_bulk_message_delete, cogs.guard.Guard.on_raw_message_delete,
# cogs.guard.Guard.on_raw_message_edit.
# Kullandığı: history.
def restore(bot, guild, payload):
    if getattr(payload, "cached_message", None) is not None:
        return payload.cached_message
    rows = history(bot, guild, payload.channel_id, payload.message_id)
    if rows:
        uid, body, *_ = rows[0]
        author = guild.get_member(uid) if hasattr(guild, "get_member") else None
        return SimpleNamespace(
            content=body,
            channel=SimpleNamespace(id=payload.channel_id),
            author=author or SimpleNamespace(id=uid, display_name=f"Üye {uid}"),
        )
