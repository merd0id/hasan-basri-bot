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


# Durum verisine güvenilip güvenilmeyeceğini söyler. Güvenilmezse sayfa yanlış bir "herkes
# çevrimdışı" listesi yerine verinin olmadığını gösterir.
# Çağıran: tally, overview, services.member_panel.search.
def known(bot, g):
    """Durum izni kapalıyken veya üyeler yüklenmeden herkes çevrimdışı görünür."""
    return bot.intents.presences is True and getattr(g, "chunked", True)


# Üyenin Discord durumunu dört bilinen değerden birine indirger. Beklenmeyen veya eksik değer
# sayımı bozmasın diye çevrimdışı kabul edilir.
# Çağıran: tally, platforms, person, overview ve 1 yer daha.
def state(member):
    value = str(getattr(member, "status", "offline"))
    return value if value in STATES else "offline"


# Her durum için kaç üye olduğunu sayar. Panel rozetleri ve canlı durum sayfası aynı sayıyı
# göstersin diye ortak kullanılır.
# Çağıran: services.live_panel.counts, overview.
# Kullandığı: known, state.
def tally(bot, g):
    """Bot olmayan üyelerin durum sayıları. Bilinmiyorsa None döner."""
    if not known(bot, g):
        return None
    counts = dict.fromkeys(STATES, 0)
    for member in g.members:
        if not member.bot:
            counts[state(member)] += 1
    return counts


# Üyenin etkinliklerinden ilk tanınanı simgesiyle alır ve 80 karakterde keser. Spotify için
# uygulama adı yerine şarkı adı yazılır.
# Çağıran: person, overview.
def activity(member):
    """Oyun, müzik veya yayın bilgisini tek satıra indir. Özel durum metni alınmaz."""
    for item in getattr(member, "activities", None) or ():
        icon = VERBS.get(getattr(item, "type", None))
        name = getattr(item, "name", None)
        if icon and isinstance(name, str):
            song = getattr(item, "title", None) if isinstance(item, discord.Spotify) else None
            return f"{icon} {song or name}"[:80]
    return ""


# Telefon, bilgisayar ve tarayıcı durumlarına bakıp bağlı olanların simgelerini birleştirir.
# Çevrimdışı üyede boş metin döner.
# Çağıran: person.
# Kullandığı: state.
def platforms(member):
    """Üyenin bağlı olduğu cihazlar."""
    if state(member) == "offline":
        return ""
    names = (("mobile_status", "📱"), ("desktop_status", "🖥️"), ("web_status", "🌐"))
    return "".join(
        icon for key, icon in names if str(getattr(member, key, "offline")) in STATES[:3]
    )


# Kimlik, ad ve avatarı hazırlar; durum verisi güvenilirse etkinlik ve cihazı da ekler. Hem ses
# odalarında hem çevrimiçi listelerinde aynı satır biçimi kullanılır.
# Çağıran: rooms, overview.
# Kullandığı: services.member_panel.avatar, state, activity, platforms.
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


# Açık ses oturumlarının başlangıç anını istatistik tablosundan okur. Son 90 saniyede
# güncellenmeyen oturum yarım kalmış sayılıp atlanır.
# Çağıran: rooms.
def started(db, gid):
    """Süren ses oturumlarının başlangıcı. Ayrıntılı istatistik kapalıysa boş kalır."""
    return dict(
        db.execute(
            "SELECT user,max(started) FROM stat_session WHERE guild=? AND ended>=unixepoch()-90 GROUP BY user",
            (gid,),
        )
    )


# Ses ve sahne kanallarını, içindekilerin mikrofon, kulaklık, yayın ve kamera durumuyla döndürür.
# Süre bilgisi started sonucundan gelir.
# Çağıran: overview.
# Kullandığı: started, person.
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


# Durum sayılarını, listeleri ve ses odalarını tek yanıtta birleştirir. Etkinliği olan üyeleri öne
# alır ve büyük sunucuda her listeyi SHOWN sınırında keser.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: known, state, person, activity, tally ve 1 yer daha.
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
