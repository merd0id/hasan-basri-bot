"""Üye başvurusu, kurucu incelemesi ve yayın kartı."""

import asyncio
import json
import re
import secrets
from collections import defaultdict

import discord

from core.errors import error
from core.permissions import policy_allows
from core.security import redact
from database.store import Denied
from services import club, feeds

locks = defaultdict(asyncio.Lock)
themes = {"mor": 0x9864FF, "turkuaz": 0x00BFA5, "altın": 0xF5AA29, "pembe": 0xED548B}
links = {
    "twitch": "https://www.twitch.tv/",
    "kick": "https://kick.com/",
    "youtube": "https://www.youtube.com/channel/",
}


def get(store, gid, uid):
    return json.loads(store.get(gid, f"publisher:{uid}", "null"))


def save(store, gid, uid, p):
    store.put(gid, f"publisher:{uid}", json.dumps(p, ensure_ascii=False) if p else None)


def entries(store, gid):
    return [
        json.loads(v)
        for (v,) in store.db.execute(
            "SELECT value FROM preferences WHERE guild=? AND key GLOB 'publisher:*'", (gid,)
        )
    ]


def eligible(store, g, user):
    ids = store.roles(g.id)
    return user and not user.bot and ids and user.get_role(ids[1])


def active(store, g, user):
    return eligible(store, g, user) and any(
        (r := club.role_for(store, g, k)) and user.get_role(r.id) for k in club.PUBLISHERS
    )


def parse(platform, target, bio, schedule, theme):
    platform = platform.strip().lower()
    target = target.strip()
    theme = theme.strip().lower()
    if platform not in links or theme not in themes:
        raise Denied("Platform veya kart rengi geçersiz.")
    if platform != "youtube":
        target = target.lower()
    if not re.fullmatch(
        {
            "twitch": r"[a-z0-9_]{3,25}",
            "kick": r"[a-z0-9_-]{3,40}",
            "youtube": r"UC[A-Za-z0-9_-]{22}",
        }[platform],
        target,
    ):
        raise Denied("Kanal adı veya YouTube UC kimliği gir. Bağlantı kullanma.")

    def clean(value):
        value = " ".join(value.split())
        if (
            not value
            or len(value) > 150
            or redact(value) != value
            or re.search(r"[@<>]|https?://|discord\.gg|www\.", value, re.IGNORECASE)
        ):
            raise Denied("Tanıtım ve programda etiket, bağlantı veya hassas bilgi kullanma.")
        return value

    return {
        "platform": platform,
        "target": target,
        "bio": clean(bio),
        "schedule": clean(schedule),
        "theme": theme,
    }


def decorate(card, p, user):
    card.colour = discord.Colour(themes[p["theme"]])
    card.set_thumbnail(url=user.display_avatar.url)
    card.add_field(
        name=discord.utils.escape_markdown(user.display_name),
        value=discord.utils.escape_markdown(p["bio"]),
        inline=False,
    )
    card.add_field(
        name="Yayın programı", value=discord.utils.escape_markdown(p["schedule"]), inline=False
    )
    card.set_footer(text=p["platform"].title() + " • " + p["target"])
    return card


def validate(i):
    if (
        not i.guild
        or i.guild.id not in i.client.allowed
        or not policy_allows(i, "profil")
        or not policy_allows(i, "kullanıcıbilgi")
        or not eligible(i.client.store, i.guild, i.user)
    ):
        raise Denied("Yalnızca kayıtlı üyeler izin verilen kanalda başvurabilir.")


class Application(discord.ui.Modal, title="Yayıncı başvurusu"):
    platform = discord.ui.TextInput(label="Platform • Twitch, Kick veya YouTube", max_length=10)
    target = discord.ui.TextInput(label="Kanal adı veya YouTube UC kimliği", max_length=40)
    bio = discord.ui.TextInput(
        label="Kartta görünecek tanıtım", max_length=150, style=discord.TextStyle.paragraph
    )
    schedule = discord.ui.TextInput(
        label="Yayın programı", placeholder="Cuma 21.00 • Türkiye saati", max_length=80
    )
    theme = discord.ui.TextInput(
        label="Renk • mor, turkuaz, altın, pembe", default="mor", max_length=10
    )

    async def on_error(self, i, exc):
        await error(i, exc)

    async def on_submit(self, i):
        validate(i)
        store = i.client.store
        gid, uid = i.guild.id, i.user.id
        p = parse(
            *(
                item.value
                for item in (self.platform, self.target, self.bio, self.schedule, self.theme)
            )
        )
        async with locks[gid]:
            old = get(store, gid, uid)
            if old and old["status"] != "Reddedildi":
                raise Denied("Mevcut başvurunu /profil üzerinden kontrol et.")
            p.update(
                uid=str(uid),
                name=i.user.display_name,
                status="Bekliyor",
                ticket=secrets.token_hex(8),
            )
            save(store, gid, uid, p)
        await preview(i, p)


async def preview(i, p):
    card = discord.Embed(
        title="Yayıncı kartı • " + p["status"], url=links[p["platform"]] + p["target"]
    )
    await i.response.send_message(
        embed=decorate(card, p, i.user),
        ephemeral=True,
        allowed_mentions=discord.AllowedMentions.none(),
    )


async def profile(i, action):
    validate(i)
    store = i.client.store
    gid, uid = i.guild.id, i.user.id
    async with locks[gid]:
        p = get(store, gid, uid)
        if action == "Geri çek":
            if not p or p["status"] != "Bekliyor":
                raise Denied("Bekleyen başvurun yok.")
            save(store, gid, uid, None)
            return await i.response.send_message("Başvurun geri çekildi.", ephemeral=True)
        if action == "Başvur" and (not p or p["status"] == "Reddedildi"):
            return await i.response.send_modal(Application())
        if not p:
            raise Denied("Önce /profil üzerinden yayıncı başvurusu yap.")
        return await preview(i, p)


async def review(store, g, uid, ticket, approve):
    async with locks[g.id]:
        p = get(store, g.id, uid)
        if not p or p["ticket"] != ticket or p["status"] != "Bekliyor":
            raise Denied("Başvuru değişmiş. Listeyi yenile.")
        if approve:
            user = await g.fetch_member(uid)
            if not eligible(store, g, user):
                raise Denied("Üyelik artık geçerli değil.")
            platform, target = p["platform"], p["target"]
            channel = g.get_channel(int(store.get(g.id, "club_room:" + club.ROOMS[0], "0")))
            notify = club.role_for(store, g, "notify")
            if (
                not channel
                or channel.category_id != int(store.get(g.id, "club_category", "0"))
                or not notify
            ):
                raise Denied("Yayın Merkezi veya bildirim rolü eksik.")
            club.check(store, g, notify, "notify")
            role = club.role_for(store, g, "streamer")
            club.check(store, g, role, "streamer")
            if store.db.execute(
                "SELECT 1 FROM feeds WHERE guild=? AND platform=? AND target=?",
                (g.id, platform, target),
            ).fetchone():
                raise Denied("Bu kanal zaten takip ediliyor. Mevcut takibi incele.")
            await feeds.follow(store.db, g, platform, target, channel, notify, exclusive=True)
            try:
                if not active(store, g, user):
                    await club.change(store, g, uid, "streamer")
            except Exception:
                with store.db:
                    store.db.execute(
                        "DELETE FROM feeds WHERE guild=? AND platform=? AND target=?",
                        (g.id, platform, target),
                    )
                raise
            store.put(g.id, f"club_bind:{platform}:{target}", uid)
            p["status"] = "Onaylandı"
        else:
            p["status"] = "Reddedildi"
        save(store, g.id, uid, p)
        return f"Yayıncı başvurusu • {uid} • {p['status']}"
