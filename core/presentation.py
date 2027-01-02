"""Discord komut simgeleri ve ortak kart biçimi."""

import discord

from core.theme import ACCENT, GREEN, ORANGE, RED

# Simge, başlık, Discord rengi ve boşlukla ayrılan komutlar. Yetkiyi komutta da doğrula.
GROUPS = {
    "registration": ("📥", "Kayıt masası", ACCENT, "kayıtlar"),
    "community": (
        "🎮",
        "Topluluk",
        ACCENT,
        "topluluk ismim oyuncuara oylama odapaneli çalış market satınal envanter afk taglılar takvim renk rolbilgi destek davetler bakiye günlük transfer zenginler casino doğumgünü rol hatırlat görev takviye",
    ),
    "rank": (
        "🏆",
        "Seviye ve istatistik",
        ACCENT,
        "seviye sıralama yılözeti puanbilgi istatistik kart grafik vakit",
    ),
    "info": (
        "❓",
        "Bilgi",
        ACCENT,
        "yardım kayıt ping botbilgi sunucubilgi profil kullanıcıbilgi uyarılarım",
    ),
    "mod": (
        "🛡️",
        "Moderasyon",
        ACCENT,
        "logara onayla uyar sustur susturmakaldır at yasakla sicil cezalar notekle etkinlik turnuva çekiliş çekilişyönet talep destekraporu kayıtraporu isimdeğiştir sesyönet yetkili",
    ),
    "owner": (
        "⚙️",
        "Kurucu",
        ACCENT,
        "üyekartı kurulum log ismimkur kayıtpaneli ayarlar yasakkaldır uyarısil kilitle kilitaç yavaşmod temizle acildurum roltanımla xpayar panel destekkur destekayar odakur kayıtkur korumaayar rolyönet tag kutlama sayaç seviyeödül filtre güvenlik davetayar karşılama otorol komutayar baskın webpanel yayınbildir",
    ),
}
ICONS = {
    "profil": "🪪",
    "takviye": "💜",
    "vakit": "🕰️",
    "ismim": "🏷️",
    "log": "📜",
    "logara": "🔍",
    "ismimkur": "🔤",
    "topluluk": "💬",
    "webpanel": "🖥️",
    "sesyönet": "🎙️",
    "isimdeğiştir": "✏️",
    "baskın": "🚧",
    "komutayar": "🔐",
    "görev": "🎯",
    "grafik": "📈",
    "hatırlat": "⏰",
    "otorol": "🪄",
    "karşılama": "👋",
    "yayınbildir": "📺",
    "turnuva": "🏆",
    "korumaayar": "🛡️",
    "kayıtkur": "📋",
    "odakur": "🏗️",
    "destekayar": "🧰",
    "destekraporu": "⏱️",
    "envanter": "🎒",
    "satınal": "🛒",
    "market": "🛍️",
    "çalış": "💼",
    "odapaneli": "🎛️",
    "xpayar": "🆙",
    "taglılar": "👥",
    "takvim": "🗓️",
    "rolbilgi": "ℹ️",
    "destek": "🎫",
    "davetler": "📨",
    "bakiye": "🪙",
    "günlük": "🎁",
    "transfer": "💸",
    "zenginler": "💰",
    "casino": "🎰",
    "kart": "🖼️",
    "çekiliş": "🎉",
    "çekilişyönet": "🎲",
    "talep": "📩",
    "kayıtraporu": "🧾",
    "panel": "🧩",
    "destekkur": "🛟",
    "renk": "🎨",
    "rolyönet": "📛",
    "tag": "🔖",
    "kutlama": "🎊",
    "sayaç": "🔢",
    "seviyeödül": "🎖️",
    "filtre": "🚫",
    "güvenlik": "👮",
    "davetayar": "🔗",
    "kayıt": "📝",
    "kayıtpaneli": "📌",
    "kayıtlar": "📥",
    "oyuncuara": "🎮",
    "oylama": "🗳️",
    "afk": "💤",
    "doğumgünü": "🎂",
    "rol": "🎭",
    "seviye": "⭐",
    "sıralama": "🏅",
    "yılözeti": "🎆",
    "puanbilgi": "💡",
    "istatistik": "📊",
    "yardım": "❓",
    "ping": "📡",
    "botbilgi": "🤖",
    "sunucubilgi": "🏰",
    "kullanıcıbilgi": "👤",
    "onayla": "✅",
    "üyekartı": "📇",
    "uyar": "⚠️",
    "uyarılarım": "📃",
    "sustur": "🔇",
    "susturmakaldır": "🗣️",
    "at": "🚪",
    "yasakla": "🔨",
    "sicil": "📂",
    "yetkili": "🗃️",
    "cezalar": "⚖️",
    "notekle": "🗒️",
    "etkinlik": "📅",
    "kurulum": "🛠️",
    "ayarlar": "⚙️",
    "yasakkaldır": "🕊️",
    "uyarısil": "🧹",
    "kilitle": "🔒",
    "kilitaç": "🔓",
    "yavaşmod": "⏳",
    "temizle": "🗑️",
    "acildurum": "🚨",
    "roltanımla": "🗂️",
}
# İlk komutunun simgesi konuyu anlatmayan başlıklar.
TOPIC_ICONS = {
    "Sunucu ayarları": "⚙️",
    "Seviye ve kart": "⭐",
    "Roller ve isim rengi": "🎨",
    "Basri Coin": "🪙",
}
CATEGORY = {name: key for key, (_, _, _, names) in GROUPS.items() for name in names.split()}


# Komutun adına karşılık gelen simgeyi açıklamanın başına ekler. startswith denetimi, işlev iki kez
# çalışırsa simgenin yinelenmesini önler.
# Çağıran: core.bot.Bot.load_modules.
def decorate(tree):
    """Komut açıklamalarına ilgili simgeleri ekle."""
    for command in tree.get_commands():
        icon = ICONS.get(command.name)
        if icon and not command.description.startswith(icon):
            command.description = f"{icon} {command.description}"


# Bölüm adını ve varsa ayrıntıyı ortadaki noktayla birleştirir. Bütün kart üst satırları aynı
# biçimde olsun diye ayrıdır.
# Çağıran: cogs.casino.Table.history, cogs.casino.menu, cogs.casino.show, cogs.cleanup.Cleanup.card
# ve 9 yer daha.
def heading(section, detail=""):
    """Çok adımlı ekranlarda bölümü ve konumu göster."""
    return section + (f"  ·  {detail}" if detail else "")


# Oranı dolu ve boş karakterlere çevirir. Toplam sıfırsa bölme hatası yerine boş çubuk döner.
# Çağıran: cogs.hub.Panel.card, core.audit.dashboard, core.start_panel.setup_text.
def progress(value, total, width=10):
    """Dar Discord ekranlarında da okunabilen oransal gösterge."""
    filled = max(0, min(width, int(value * width / total))) if total else 0
    return "▰" * filled + "▱" * (width - filled)


# Kartın kendi rengi yoksa komut grubunun rengini verir. Özgün kartı değiştirmemek için kopya
# üzerinde çalışır.
# Çağıran: core.screens.personal.
def themed_card(card, name):
    """Rengi seçilmemiş karta komut grubunun şerit rengini ver."""
    if not isinstance(card, discord.Embed) or not name or card.color is not None:
        return card
    group = CATEGORY.get(name.split()[0])
    if not group:
        return card
    result = card.copy()
    result.color = GROUPS[group][2]
    return result


# Komutun adından simgeyi ve rengi bulur, standart sonuç kartını kurar. Kurucu konuşma tonu
# seçtiyse alt satıra kısa bir ipucu ekler.
# Çağıran: cogs.arcade.Arcade.inventory, cogs.community.event_card, cogs.community.Community.info,
# cogs.community.Community.server ve 10 yer daha.
def command_card(interaction, title, body):
    """Komut sonucunu renkli şerit, başlık ve metinden oluşan sade kartla göster."""
    name = getattr(interaction, "extras", {}).get("shortcut") or getattr(
        getattr(interaction, "command", None), "name", ""
    )
    _, _, color, _ = GROUPS[CATEGORY.get(name, "info")]
    card = discord.Embed(title=f"{ICONS.get(name, '✨')}  {title}", description=body, color=color)
    guild = getattr(interaction, "guild", None)
    store = getattr(getattr(interaction, "client", None), "store", None)
    tone = store.get(guild.id, "tone") if getattr(guild, "id", None) and store else None
    # Alt bilgi yalnızca kurucu bir konuşma tonu seçtiyse görünür.
    hint = {
        "Samimi": "Yardıma ihtiyacın olursa /yardım",
        "Eğlenceli": "Evladım, ipuçları /yardım içinde!",
    }.get(tone)
    return card.set_footer(text=hint) if hint else card


# Ceza sonucundaki cümle ve şerit rengi.
ACTIONS = {
    "warn": ("⚠️ {} uyarıldı", ORANGE),
    "timeout": ("🔇 {} susturuldu", ORANGE),
    "kick": ("🚪 {} sunucudan çıkarıldı", RED),
    "ban": ("🔨 {} yasaklandı", RED),
    "approve": ("✅ {} onaylandı", GREEN),
    "untimeout": ("🔊 {} artık konuşabilir", GREEN),
    "note": ("📝 {} için not eklendi", ACCENT),
}


# ACTIONS sözlüğünden cümleyi ve rengi alır. Susturma, uyarı, atma ve yasaklama komutları aynı
# sonucu aynı düzende gösterir.
# Çağıran: services.moderation.perform.
def action_card(target, actor, action, case, reason, *, ends=None, notes=()):
    """Moderasyon sonucunu üyenin avatarı, gerekçe ve dosya numarasıyla göster."""
    sentence, color = ACTIONS[action]
    card = discord.Embed(description=f"<@{target.id}>", color=color)
    name = getattr(target, "display_name", None) or str(target.id)
    avatar = getattr(getattr(target, "display_avatar", None), "url", None)
    card.set_author(name=sentence.format(name), icon_url=avatar)
    label = "Not" if action == "note" else "Sebep"
    card.add_field(name=label, value=discord.utils.escape_markdown(reason)[:1024], inline=False)
    card.add_field(name="Yetkili", value=f"<@{actor}>")
    card.add_field(name="Dosya", value=f"#{case}")
    if ends:
        card.add_field(name="Bitiş", value=discord.utils.format_dt(ends, "R"))
    if notes:
        card.add_field(name="Bilgi", value="\n".join(notes), inline=False)
    return card


# Sunucu adını, sebebi ve dosya numarasını yazar. Alt satır itiraz yolunu gösterir, çünkü üye özel
# mesajdan komut çalıştıramaz.
# Çağıran: services.moderation.perform, services.previews.warn.
def warning_card(guild, case, reason):
    """Uyarılan üyeye özel mesajla giden kart."""
    card = discord.Embed(title="⚠️  Uyarı aldın", color=ORANGE)
    icon = getattr(getattr(guild, "icon", None), "url", None)
    card.set_author(name=guild.name, icon_url=icon)
    card.add_field(name="Sebep", value=discord.utils.escape_markdown(reason)[:1024], inline=False)
    card.add_field(name="Dosya", value=f"#{case}")
    return card.set_footer(
        text="Uyarılarını görmek veya itiraz etmek için sunucuda /uyarılarım yaz."
    )


# Sebep ile bitiş zamanını yazar. İtiraz komutu önerilmez, çünkü susturulan üye sunucuda komut
# kullanamaz.
# Çağıran: services.moderation.perform.
def timeout_card(guild, case, reason, ends):
    """Susturulan üyeye özel mesajla giden kart. Üye bu sürede komut kullanamaz."""
    card = discord.Embed(title="🔇  Susturuldun", color=ORANGE)
    icon = getattr(getattr(guild, "icon", None), "url", None)
    card.set_author(name=guild.name, icon_url=icon)
    card.add_field(name="Sebep", value=discord.utils.escape_markdown(reason)[:1024], inline=False)
    card.add_field(name="Bitiş", value=discord.utils.format_dt(ends, "R"))
    return card.add_field(name="Dosya", value=f"#{case}")


# Her çağrıda yeni düğme üretir. discord.py aynı düğme nesnesinin iki görünümde kullanılmasına izin
# vermez.
# Çağıran: cogs.community.Community.info, core.help_panel.HelpView, core.start_panel.StartView.
def website_button():
    """Discord bağlantı düğmesi her görünüm için ayrı oluşturulur."""
    return discord.ui.Button(
        label="Web sitesi",
        emoji="🌐",
        url="https://hasanbasribot.merd0id.com/",
        row=3,
    )
