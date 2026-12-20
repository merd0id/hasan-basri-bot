"""Discord'un yerleşik filtreleri. Başka uygulamaların kuralları salt okunur."""

import discord

from database.store import Denied

Kind = discord.AutoModRuleTriggerType
RULES = {
    "invite": ("Discord davetleri", Kind.keyword),
    "words": ("Yasaklı kelimeler", Kind.keyword),
    "spam": ("Spam", Kind.spam),
    "mentions": ("Toplu etiket", Kind.mention_spam),
}
PREFIX = "Hasan Basri · "
INVITES = ["*discord.gg/*", "*discord.com/invite/*", "*discordapp.com/invite/*"]


def trigger(key, data):
    kind = RULES[key][1]
    if key == "mentions":
        n = data.get("limit", 5)
        if type(n) is not int or not 1 <= n <= 50:
            raise Denied("Etiket sınırı 1 ile 50 arasında olmalı.")
        return discord.AutoModTrigger(type=kind, mention_limit=n)
    if key == "spam":
        return discord.AutoModTrigger(type=kind)
    words = INVITES
    if key == "words":
        raw = data.get("words")
        if not isinstance(raw, str):
            raise Denied("Kelime listesi gerekli.")
        words = list(dict.fromkeys(w.strip() for w in raw.splitlines() if w.strip()))
        if not 1 <= len(words) <= 100 or any(len(w) > 60 or "*" in w for w in words):
            raise Denied(
                "1–100 satır gir. Her satır en fazla 60 karakter olmalı ve yıldız içermemeli."
            )
    return discord.AutoModTrigger(type=kind, keyword_filter=words)


def find(g, rules, key):
    title, kind = RULES[key]
    return next(
        (
            r
            for r in rules
            if r.creator_id == g.me.id and r.name == PREFIX + title and r.trigger.type == kind
        ),
        None,
    )


def blocked(rules, key):
    kind = RULES[key][1]
    return sum(r.trigger.type == kind for r in rules) >= (6 if kind == Kind.keyword else 1)


async def create(g, key, data):
    return await g.create_automod_rule(
        name=PREFIX + RULES[key][0],
        event_type=discord.AutoModRuleEventType.message_send,
        trigger=trigger(key, data),
        actions=[discord.AutoModRuleAction(type=discord.AutoModRuleActionType.block_message)],
        enabled=data["enabled"],
        reason="Hasan Basri AutoMod",
    )


async def setup(g, store):
    marker = "automod:initial"
    if store.get(g.id, marker) or not g.me.guild_permissions.manage_guild:
        return
    rules = await g.fetch_automod_rules()
    if not find(g, rules, "invite") and not blocked(rules, "invite"):
        await create(g, "invite", {"enabled": False})
    store.put(g.id, marker, "1")


async def panel(g, data, owner):
    if not g.me.guild_permissions.manage_guild:
        raise Denied("Bota Sunucuyu Yönet izni ver ve yenile.")
    rules = await g.fetch_automod_rules()
    if data["action"] == "autoSave":
        key = data.get("key")
        enabled = data.get("enabled")
        if (
            not isinstance(key, str)
            or key not in RULES
            or type(enabled) is not bool
            or g.owner_id != owner
        ):
            raise Denied("Geçersiz kural veya yetki.")
        rule = find(g, rules, key)
        if data.get("id") != (str(rule.id) if rule else ""):
            raise Denied("Kural değişti. Sayfayı yenile.")
        if not rule:
            if blocked(rules, key):
                raise Denied("Discord kural kotası dolu.")
            rules.append(await create(g, key, data))
        else:
            opts = {}
            if enabled and key in ("words", "mentions"):
                opts["trigger"] = trigger(key, data)
            updated = await rule.edit(enabled=enabled, reason=f"Kurucu paneli · {owner}", **opts)
            rules[rules.index(rule)] = updated
    cards = []
    for key, (title, _) in RULES.items():
        rule = find(g, rules, key)
        cards.append(
            {
                "key": key,
                "title": title,
                "id": str(rule.id) if rule else "",
                "enabled": bool(rule and rule.enabled),
                "full": not rule and blocked(rules, key),
                "words": "\n".join(rule.trigger.keyword_filter or [])
                if rule and key == "words"
                else "",
                "limit": rule.trigger.mention_limit if rule and key == "mentions" else 5,
            }
        )
    return cards
