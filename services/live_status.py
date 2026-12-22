"""Sunucudaki anlık çevrimiçi durumu ve ses odaları."""

import discord

from services.member_panel import avatar

# Listelenen en fazla kişi. Sayılar her zaman tüm üyeleri kapsar.
SHOWN = 150
STATES = ("online", "idle", "dnd", "offline")
VERBS = {
    discord.ActivityType.playing: "🎮",
    discord.ActivityType.streaming: "📡",
    discord.ActivityType.listening: "🎧",
    discord.ActivityType.watching: "📺",
    discord.ActivityType.competing: "🏆",
}


def known(bot, g):
    """Durum izni kapalıyken veya üyeler yüklenmeden herkes çevrimdışı görünür."""
    return bot.intents.presences is True and getattr(g, "chunked", True)


def state(member):
    value = str(getattr(member, "status", "offline"))
    return value if value in STATES else "offline"


def tally(bot, g):
    """Bot olmayan üyelerin durum sayıları. Bilinmiyorsa None döner."""
    if not known(bot, g):
        return None
    counts = dict.fromkeys(STATES, 0)
    for member in g.members:
        if not member.bot:
            counts[state(member)] += 1
    return counts


def activity(member):
    """Oyun, müzik veya yayın bilgisini tek satıra indir. Özel durum metni alınmaz."""
    for item in getattr(member, "activities", None) or ():
        icon = VERBS.get(getattr(item, "type", None))
        name = getattr(item, "name", None)
        if icon and isinstance(name, str):
            song = getattr(item, "title", None) if isinstance(item, discord.Spotify) else None
            return f"{icon} {song or name}"[:80]
    return ""


def platforms(member):
    """Üyenin bağlı olduğu cihazlar."""
    if state(member) == "offline":
        return ""
    names = (("mobile_status", "📱"), ("desktop_status", "🖥️"), ("web_status", "🌐"))
    return "".join(
        icon for key, icon in names if str(getattr(member, key, "offline")) in STATES[:3]
    )


def person(member, visible):
    """Listede gösterilecek üye özeti."""
    row = {
        "id": str(member.id),
        "name": member.display_name,
        "avatar": avatar(member),
        "bot": member.bot,
    }
    if visible:
        row |= {"state": state(member), "doing": activity(member), "on": platforms(member)}
    return row


def started(db, gid):
    """Süren ses oturumlarının başlangıcı. Ayrıntılı istatistik kapalıysa boş kalır."""
    return dict(
        db.execute(
            "SELECT user,max(started) FROM stat_session WHERE guild=? AND ended>=unixepoch()-90 GROUP BY user",
            (gid,),
        )
    )


def rooms(bot, g, visible):
    """Tüm ses ve sahne kanallarını içindeki üyelerle, dolu olanlar üstte olacak biçimde ver."""
    since = started(bot.store.db, g.id)
    result = []
    for channel in [*g.voice_channels, *g.stage_channels]:
        people = []
        for member in channel.members:
            voice = member.voice
            people.append(
                person(member, visible)
                | {
                    "since": since.get(member.id),
                    "mute": bool(voice and (voice.mute or voice.self_mute)),
                    "deaf": bool(voice and (voice.deaf or voice.self_deaf)),
                    "stream": bool(voice and voice.self_stream),
                    "video": bool(voice and voice.self_video),
                }
            )
        result.append(
            {
                "id": str(channel.id),
                "name": channel.name,
                "category": getattr(channel.category, "name", "") or "",
                "limit": channel.user_limit or 0,
                "afk": channel == g.afk_channel,
                "stage": channel in g.stage_channels,
                "people": people,
            }
        )
    result.sort(key=lambda room: not room["people"])
    return result


def overview(bot, g):
    """Canlı durum sayfasının tamamı."""
    visible = known(bot, g)
    lists = {}
    if visible:
        groups = {key: [] for key in STATES}
        for member in g.members:
            if not member.bot:
                groups[state(member)].append(member)
        lists = {
            key: [
                person(m, True)
                for m in sorted(
                    members, key=lambda m: (not activity(m), m.display_name.casefold())
                )[:SHOWN]
            ]
            for key, members in groups.items()
        }
    return {
        "states": tally(bot, g),
        "loading": bot.intents.presences is True and not visible,
        "members": sum(not m.bot for m in g.members),
        "bots": sum(m.bot for m in g.members),
        "rooms": rooms(bot, g, visible),
        "lists": lists,
    }
