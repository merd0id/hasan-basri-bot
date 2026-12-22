"""Sunucuya özel metin kısayolları. Mesaj metni veya parametreleri saklanmaz."""

import json
import re
from collections import Counter
from difflib import get_close_matches
from time import monotonic
from types import SimpleNamespace

import discord

from core.errors import error
from core.permissions import policy_allows
from core.presentation import ICONS, heading
from core.theme import ACCENT
from database.store import Denied
from services.delete_actor import mark_own

KEY = "text_commands"
COMMANDS = [
    "yardım",
    "ping",
    "botbilgi",
    "sunucubilgi",
    "profil",
    "kullanıcıbilgi",
    "seviye",
    "sıralama",
    "yılözeti",
    "puanbilgi",
    "grafik",
    "istatistik",
    "renk",
    "bakiye",
    "günlük",
    "zenginler",
    "market",
    "envanter",
    "görev",
    "casino",
    "davetler",
    "takvim",
]
DEFAULTS = {
    "yardım": "y",
    "profil": "p",
    "kullanıcıbilgi": "bilgi i",
    "seviye": "level",
    "sıralama": "top",
    "bakiye": "b",
    "günlük": "daily",
    "casino": "c",
    "renk": "r",
}
PREFIXES = ("!", "!.", ".", "?", "!!", "$", "-", "+", "~")


def current(cfg):
    """Kaldırılmış komutlara kalan kısayol ayarlarını yok say."""
    cfg["disabled"] = [n for n in cfg["disabled"] if n in COMMANDS]
    cfg["aliases"] = {n: words for n, words in cfg["aliases"].items() if n in COMMANDS}
    return cfg


def settings(store, gid):
    raw = store.get(gid, KEY)
    return (
        current(json.loads(raw))
        if raw
        else {
            "enabled": False,
            "prefix": "!",
            "alt": "!.",
            "fold": True,
            "delete": False,
            "ttl": 60,
            "wait": 3,
            "channels": [],
            "disabled": [],
            "aliases": DEFAULTS.copy(),
        }
    )


def norm(text, cfg):
    text = text.replace("İ", "i").casefold()
    return text.translate(str.maketrans("çğıöşü", "cgiosu")) if cfg["fold"] else text


def mapping(cfg):
    names = {norm(n, cfg): n for n in COMMANDS}
    for n, words in cfg["aliases"].items():
        if (
            n not in COMMANDS
            or not isinstance(words, str)
            or len(words) > 48
            or len(words.split()) > 4
        ):
            raise Denied("Komut başına en fazla dört kısayol kullan.")
        for word in words.split():
            token = norm(word, cfg)
            if not re.fullmatch("[a-zçğıöşü0-9]{1,20}", token) or token in names:
                raise Denied("Kısayollar benzersiz olmalı ve yalnızca harf veya rakam içermeli.")
            names[token] = n
    return {k: v for k, v in names.items() if v not in cfg["disabled"]}


def rooms(g):
    return {
        str(c.id): c.name
        for c in [
            *getattr(g, "text_channels", []),
            *getattr(g, "voice_channels", []),
            *getattr(g, "stage_channels", []),
        ]
    }


def panel(bot, g, data):
    cfg = settings(bot.store, g.id)
    channels = rooms(g)
    channels.pop(bot.store.get(g.id, "notes_channel"), None)
    intent = bot.intents.message_content
    if data.get("action") == "shortcutsSave":
        new = data.get("config")
        if (
            not isinstance(new, dict)
            or new.keys() != cfg.keys()
            or any(type(new[k]) is not type(v) for k, v in cfg.items())
        ):
            raise Denied("Eksik veya geçersiz ayar.")
        if (
            new["prefix"] not in PREFIXES
            or new["alt"] not in ("", *PREFIXES)
            or new["prefix"] == new["alt"]
        ):
            raise Denied("Farklı ön ekler seç.")
        if not 1 <= new["wait"] <= 60 or not 10 <= new["ttl"] <= 300:
            raise Denied("Bekleme 1–60, yanıt süresi 10–300 saniye olmalı.")
        for k, allowed in (("channels", channels), ("disabled", COMMANDS)):
            if any(not isinstance(v, str) or v not in allowed for v in new[k]) or len(
                set(new[k])
            ) != len(new[k]):
                raise Denied("Kanal veya komut seçimini kontrol et.")
        if new["enabled"] and (not intent or not new["channels"]):
            raise Denied("Mesaj içeriği erişimi ve en az bir kanal gerekli.")
        mapping(new)
        bot.store.put(g.id, KEY, json.dumps(new, ensure_ascii=False))
        cfg = new
    return {
        "config": cfg,
        "rooms": channels,
        "names": COMMANDS,
        "prefixes": PREFIXES,
        "intent": intent,
        "counts": dict(getattr(bot, "shortcut_counts", {}).get(g.id, {})),
    }


def parse(content, cfg):
    prefix = next(
        (
            p
            for p in sorted([cfg["prefix"], cfg["alt"]], key=len, reverse=True)
            if p and content.startswith(p)
        ),
        None,
    )
    if not prefix or content[len(prefix) :].startswith(" "):
        return None
    parts = content[len(prefix) :].strip().split(maxsplit=1)
    token = norm(parts[0] if parts else "yardım", cfg)
    names = mapping(cfg)
    if token in {norm(n, cfg) for n in cfg["disabled"]}:
        return None
    name = names.get(token)
    if not name:
        near = (
            get_close_matches(token, names, n=1, cutoff=0.76)
            if 4 <= len(token) <= 20 and len(parts) == 1
            else []
        )
        return (names[near[0]], "", True) if near else None
    return name, parts[1] if len(parts) > 1 else "", False


def allowed(i, cfg, name):
    return (
        cfg["enabled"]
        and str(i.channel_id) in cfg["channels"]
        and name in COMMANDS
        and name not in cfg["disabled"]
        and i.client.store.get(i.guild_id, "notes_channel") != str(i.channel_id)
        and (i.user.id == i.guild.owner_id or not i.client.store.get(i.guild_id, "emergency"))
        and i.channel.permissions_for(i.user).use_application_commands
        and policy_allows(i, name)
    )


class Launch(discord.ui.View):
    def __init__(self, owner, name, arg, ttl):
        super().__init__(timeout=ttl)
        self.owner, self.name, self.arg = owner, name, arg
        self.open.label = f"/{name} aç"
        self.open.emoji = ICONS[name]
        self.used = False
        self.deadline = monotonic() + ttl

    async def on_error(self, interaction, exc, item):
        await error(interaction, exc)

    @discord.ui.button(style=discord.ButtonStyle.primary)
    async def open(self, i, button):
        bot = i.client
        cfg = settings(bot.store, i.guild_id)
        if (
            self.used
            or monotonic() >= self.deadline
            or i.user.id != self.owner
            or not allowed(i, cfg, self.name)
        ):
            return await i.response.send_message("Bu kısayolu kullanamazsın.", ephemeral=True)
        cmd = bot.tree.get_command(self.name)
        if not cmd or cmd.checks or cmd.default_permissions is not None:
            return await i.response.send_message("Slash komutunu kullan.", ephemeral=True)
        self.used = True
        i.extras["shortcut"] = self.name
        try:
            kwargs = {}
            if self.arg and self.name in ("kullanıcıbilgi", "seviye"):
                member = i.guild.get_member(int(self.arg))
                if not member:
                    raise Denied("Üye bulunamadı.")
                kwargs["member"] = member
            if self.arg and self.name == "yardım":
                from core.help_panel import HelpView, search
                from core.screens import MENU, personal

                view = HelpView(i)
                view.topics = search(view.topics, bot.tree, self.arg)
                if not view.topics:
                    raise Denied("Eşleşme bulunamadı. /yardım ile ara.")
                view.topic = next(iter(view.topics))
                view.query = self.arg
                entries = view.topics[view.topic]
                selected = entries[0] if sum(map(len, view.topics.values())) == 1 else None
                await personal(i, embed=view.card(i, selected), view=view, seconds=MENU)
            else:
                await cmd.callback(cmd.binding, i, **kwargs)
            bot.shortcut_counts.setdefault(i.guild_id, Counter())["text"] += 1
        except (Denied, discord.HTTPException, discord.app_commands.AppCommandError) as exc:
            await error(i, exc)
        finally:
            self.stop()
            try:
                mark_own(i.client, i.message.id)
                await i.message.delete()
            except discord.HTTPException:
                pass


async def handle(bot, m):
    if (
        not m.content
        or m.content[0] not in "!.?$-+~"
        or getattr(m, "webhook_id", None)
        or m.author.bot
        or not m.guild
        or m.guild.id not in bot.allowed
    ):
        return False
    gid = m.guild.id
    cfg = settings(bot.store, gid)
    if not cfg["enabled"] or str(m.channel.id) not in cfg["channels"]:
        return False
    parsed = parse(m.content, cfg)
    if not parsed:
        return False
    name, arg, typo = parsed
    i = SimpleNamespace(
        client=bot,
        guild=m.guild,
        guild_id=gid,
        channel=m.channel,
        channel_id=m.channel.id,
        user=m.author,
    )
    if not allowed(i, cfg, name):
        return True
    perms = m.channel.permissions_for(m.guild.me)
    if not perms.send_messages or not perms.embed_links:
        return True
    now = monotonic()
    key = (gid, m.author.id)
    if bot.shortcut_wait.get(key, 0) > now:
        return True
    if len(bot.shortcut_wait) >= 1024:
        bot.shortcut_wait = {k: v for k, v in bot.shortcut_wait.items() if v > now}
    bot.shortcut_wait[key] = now + cfg["wait"]
    ttl = cfg["ttl"]
    view = None
    member = re.fullmatch(r"<@!?(\d{15,20})>", arg)
    direct = False
    if typo:
        text = f"`{cfg['prefix']}{name}` mi demek istedin?"
    elif arg and not (
        name == "yardım" and len(arg) <= 60 or name in ("kullanıcıbilgi", "seviye") and member
    ):
        text = f"Bu seçenekler için `/{name}` kullan."
    elif name == "ping":
        text = latency_text(bot)
        direct = True
    else:
        view = Launch(m.author.id, name, member[1] if member and name != "yardım" else arg, ttl)
        text = f"{m.author.mention} · Yalnızca sen açabilirsin. Sonuç sana özel."
    card = discord.Embed(title=f"{ICONS[name]}  /{name}", description=text, color=ACCENT)
    card.set_author(name=heading("Kısayollar", m.guild.name))
    card.set_footer(text=f"Bu kart {ttl} saniye sonra silinir.")
    try:
        await m.channel.send(
            embed=card, view=view, delete_after=ttl, allowed_mentions=discord.AllowedMentions.none()
        )
        if direct:
            bot.shortcut_counts.setdefault(gid, Counter())["text"] += 1
        if (
            cfg["delete"]
            and perms.manage_messages
            and (direct or view is not None)
            and not getattr(m, "attachments", None)
        ):
            mark_own(bot, m.id)
            await m.delete()
    except discord.HTTPException:
        pass
    return True


def latency_text(bot):
    ms = bot.latency * 1000
    return f"**{ms:.0f} ms**" if ms >= 0 else "Ölçülüyor…"
