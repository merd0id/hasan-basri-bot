"""Discord komut simgeleri ve ortak kart biçimi."""

import discord

from core.config import BOT_NAME, VERSION

# Simge, başlık, Discord rengi ve boşlukla ayrılan komutlar. Yetkiyi komutta da doğrula.
GROUPS = {
    "registration": ("📥", "Kayıt masası", 0x39C6A4, "kayıtlar"),
    "community": (
        "🎮",
        "Topluluk",
        0x7289FF,
        "topluluk ismim oyuncuara oylama odapaneli destekpuan çalış market satınal envanter afk oda taglılar takvim renk rolbilgi destek davetler bakiye günlük transfer zenginler casino doğumgünü rol odadavet hatırlat görev",
    ),
    "rank": (
        "🏆",
        "Seviye ve istatistik",
        0xB197FC,
        "seviye sıralama enler yılözeti puanbilgi istatistik kart grafik",
    ),
    "info": (
        "🧭",
        "Bilgi",
        0x4895FF,
        "yardım kayıt ping botbilgi sunucubilgi profil kullanıcıbilgi",
    ),
    "mod": (
        "🛡️",
        "Moderasyon",
        0xFF826E,
        "logara onayla uyar sustur susturmakaldır at yasakla geçmiş sicil cezalar notekle etkinlik çekiliş çekilişyönet talep çekilişşart destekraporu kayıtraporu isimdeğiştir sesyönet",
    ),
    "owner": (
        "⚙️",
        "Kurucu",
        0x927CFF,
        "kurulum log ismimkur kayıtpaneli ayarlar yasakkaldır uyarısil kilitle kilitaç yavaşmod temizle acildurum roltanımla puanayar xpayar panel destekkur destekayar odakur kayıtkur korumaayar davetödül destekrol rolyönet tag kutlama sayaç seviyeödül filtre güvenlik davetayar karşılama otorol komutayar baskın webpanel",
    ),
}
ICONS = {
    "profil": "🪪",
    "ismim": "🏷️",
    "log": "📋",
    "logara": "🔍",
    "ismimkur": "⚙️",
    "topluluk": "⭐",
    "webpanel": "🖥️",
    "sesyönet": "🎙️",
    "isimdeğiştir": "🏷️",
    "baskın": "🚧",
    "komutayar": "🔐",
    "görev": "🎯",
    "grafik": "📈",
    "hatırlat": "⏰",
    "otorol": "🎫",
    "karşılama": "👋",
    "davetödül": "🎁",
    "korumaayar": "🛡️",
    "kayıtkur": "📝",
    "odakur": "🔊",
    "destekayar": "🎫",
    "destekraporu": "📊",
    "çekilişşart": "🎟️",
    "envanter": "🎒",
    "satınal": "🛒",
    "market": "🛍️",
    "çalış": "💼",
    "destekpuan": "💎",
    "odapaneli": "🎛️",
    "destekrol": "🎫",
    "xpayar": "⭐",
    "oda": "🔊",
    "taglılar": "🏷️",
    "takvim": "🗓️",
    "rolbilgi": "🪪",
    "destek": "🎫",
    "davetler": "🔗",
    "bakiye": "🪙",
    "günlük": "🎁",
    "transfer": "💸",
    "zenginler": "💎",
    "casino": "🎰",
    "kart": "✨",
    "çekiliş": "✨",
    "çekilişyönet": "✨",
    "talep": "✨",
    "kayıtraporu": "✨",
    "panel": "⚙️",
    "destekkur": "⚙️",
    "renk": "🎨",
    "rolyönet": "⚙️",
    "tag": "⚙️",
    "kutlama": "⚙️",
    "sayaç": "⚙️",
    "seviyeödül": "⚙️",
    "filtre": "⚙️",
    "güvenlik": "⚙️",
    "davetayar": "⚙️",
    "kayıt": "📝",
    "kayıtpaneli": "🎛️",
    "kayıtlar": "📥",
    "oyuncuara": "🎮",
    "oylama": "🗳️",
    "afk": "💤",
    "doğumgünü": "🎂",
    "rol": "🎭",
    "odadavet": "🎧",
    "seviye": "⭐",
    "sıralama": "🏅",
    "enler": "🏆",
    "yılözeti": "🎆",
    "puanbilgi": "💡",
    "istatistik": "📊",
    "yardım": "🧭",
    "ping": "📡",
    "botbilgi": "🤖",
    "sunucubilgi": "🏰",
    "kullanıcıbilgi": "👤",
    "onayla": "✅",
    "uyar": "⚠️",
    "sustur": "🔇",
    "susturmakaldır": "🔊",
    "at": "🚪",
    "yasakla": "🔨",
    "geçmiş": "🕘",
    "sicil": "📂",
    "cezalar": "📋",
    "notekle": "📝",
    "etkinlik": "📅",
    "kurulum": "🛠️",
    "ayarlar": "⚙️",
    "yasakkaldır": "🔓",
    "uyarısil": "🧹",
    "kilitle": "🔒",
    "kilitaç": "🔑",
    "yavaşmod": "⏳",
    "temizle": "🗑️",
    "acildurum": "🚨",
    "roltanımla": "🏷️",
    "puanayar": "🎚️",
}
CATEGORY = {name: key for key, (_, _, _, names) in GROUPS.items() for name in names.split()}


def decorate(tree):
    """Komut açıklamalarına ilgili simgeleri ekle."""
    for command in tree.get_commands():
        icon = ICONS.get(command.name)
        if icon and not command.description.startswith(icon):
            command.description = f"{icon} {command.description}"


def heading(section, detail=""):
    """Kart başlığında bölüm ve konumu tutarlı göster."""
    return f"{BOT_NAME}  /  {section}" + (f"  ·  {detail}" if detail else "")


def progress(value, total, width=10):
    """Dar Discord ekranlarında da okunabilen oransal gösterge."""
    filled = max(0, min(width, int(value * width / total))) if total else 0
    return "▰" * filled + "▱" * (width - filled)


def themed_card(card, name):
    """Kişisel kartın özel alanlarını ve durum renklerini koru."""
    if not isinstance(card, discord.Embed) or not name:
        return card
    group = CATEGORY.get(name.split()[0])
    if not group:
        return card
    _, category, accent, _ = GROUPS[group]
    if card.color is not None and card.author.name:
        return card
    result = card.copy()
    if result.color is None:
        result.color = accent
    header = heading(category, f"/{name}")
    if not result.author.name and len(result) + len(header) <= 6000:
        result.set_author(name=header)
    return result


def command_card(interaction, title, body):
    """Komut için ortak başlık ve alt bilgiyle kart oluştur."""
    name = getattr(interaction, "extras", {}).get("shortcut") or getattr(
        getattr(interaction, "command", None), "name", ""
    )
    _, _, color, _ = GROUPS[CATEGORY.get(name, "info")]
    card = discord.Embed(title=f"{ICONS.get(name, '✨')}  {title}", description=body, color=color)
    guild = getattr(interaction, "guild", None)
    store = getattr(getattr(interaction, "client", None), "store", None)
    tone = store.get(guild.id, "tone") if getattr(guild, "id", None) and store else None
    hint = {
        "Samimi": "Yardıma ihtiyacın olursa /yardım",
        "Eğlenceli": "Evladım, ipuçları /yardım içinde!",
    }.get(tone, "/yardım → Ara")
    return themed_card(card.set_footer(text=f"{hint}  ·  v{VERSION}"), name)


def website_button():
    """Discord bağlantı düğmesi her görünüm için ayrı oluşturulur."""
    return discord.ui.Button(
        label="Web sitesi",
        emoji="🌐",
        url="https://hasanbasribot.merd0id.com/",
        row=3,
    )
