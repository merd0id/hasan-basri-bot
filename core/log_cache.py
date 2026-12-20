"""Güncel kanal ve log izinlerini hem yazarken hem okurken denetle."""

import re
from types import SimpleNamespace

import discord

from core.audit import destination
from core.log_filters import muted
from core.security import redact
from database import logbook


def masked(value):
    return re.sub(
        r"(?i)\b(token|password|şifre|parola)\s*[:=]\s*[^\s]+", r"\1=[gizli]", redact(value)
    )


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


def remember(bot, guild, message, body, mid, cid):
    if getattr(message.author, "bot", False) or getattr(message, "webhook_id", None):
        return
    allowed = permitted(bot, guild, cid)
    if allowed:
        logbook.save(bot.store.db, guild.id, cid, mid, message.author.id, masked(body), allowed[1])


def history(bot, guild, cid, mid):
    if not permitted(bot, guild, cid):
        return []
    rows = logbook.versions(bot.store.db, guild.id, cid, mid)
    if any(row[3] for row in rows) and bot.store.get(guild.id, "log_preview_nsfw") != "1":
        return []
    return rows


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
