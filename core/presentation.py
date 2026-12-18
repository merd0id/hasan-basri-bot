import discord

from core.config import BOT_NAME, VERSION

GROUPS = {
    "registration": ("📥", "Kayıt masası", 0x26BD96, "kayıtlar"),
    "community": (
        "🎮",
        "Topluluk",
        0x16B8A6,
        "oyuncuara oylama odapaneli destekpuan çalış market satınal envanter afk oda taglılar takvim rolbilgi destek davetler bakiye günlük transfer zenginler oyun hamle doğumgünü rol odadavet",
    ),
    "rank": (
        "🏆",
        "Seviye ve istatistik",
        0xECA936,
        "seviye sıralama enler yılözeti puanbilgi istatistik kart",
    ),
    "info": ("🧭", "Bilgi", 0x6095FF, "yardım kayıt ping botbilgi sunucubilgi kullanıcıbilgi"),
    "mod": (
        "🛡️",
        "Moderasyon",
        0xFC765D,
        "onayla uyar sustur susturmakaldır at yasakla geçmiş sicil cezalar notekle etkinlik çekiliş çekilişyönet talep çekilişşart destekraporu kayıtraporu",
    ),
    "owner": (
        "⚙️",
        "Kurucu",
        0x9678FF,
        "kurulum kayıtpaneli ayarlar yasakkaldır uyarısil kilitle kilitaç yavaşmod temizle acildurum roltanımla puanayar xpayar panel destekkur destekayar odakur kayıtkur korumaayar davetödül destekrol rolpaneli rolyönet tag kutlama sayaç seviyeödül filtre güvenlik davetayar",
    ),
}
ICONS = {
    "davetödül": "🔹",
    "korumaayar": "🔹",
    "kayıtkur": "🔹",
    "odakur": "🔹",
    "destekayar": "🔹",
    "destekraporu": "🔹",
    "çekilişşart": "🔹",
    "envanter": "🔹",
    "satınal": "🔹",
    "market": "🔹",
    "çalış": "🔹",
    "destekpuan": "🔹",
    "odapaneli": "🔹",
    "destekrol": "🎫",
    "xpayar": "⭐",
    "oda": "🎮",
    "taglılar": "🎮",
    "takvim": "🎮",
    "rolbilgi": "🎮",
    "destek": "🎮",
    "davetler": "🎮",
    "bakiye": "🎮",
    "günlük": "🎮",
    "transfer": "🎮",
    "zenginler": "🎮",
    "oyun": "🎮",
    "hamle": "🎮",
    "kart": "✨",
    "çekiliş": "✨",
    "çekilişyönet": "✨",
    "talep": "✨",
    "kayıtraporu": "✨",
    "panel": "⚙️",
    "destekkur": "⚙️",
    "rolpaneli": "⚙️",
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
    "rol": "🎨",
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
    for command in tree.get_commands():
        icon = ICONS.get(command.name)
        if icon and not command.description.startswith(icon):
            command.description = f"{icon} {command.description}"


def command_card(interaction, title, body):
    name = getattr(getattr(interaction, "command", None), "name", "")
    _, label, color, _ = GROUPS[CATEGORY.get(name, "info")]
    return discord.Embed(
        title=f"{ICONS.get(name, '✨')}  {title}", description=body, color=color
    ).set_footer(text=f"{BOT_NAME}   /   {label}   •   v{VERSION}")


def available_groups(interaction):
    guild = interaction.guild
    owner = interaction.user.id == guild.owner_id
    roles = interaction.client.store.roles(guild.id)
    keys = ["community", "rank", "info"]
    if owner or (roles and interaction.user.get_role(roles[0])):
        keys.append("mod")
    registration = interaction.client.store.get(guild.id, "registration")
    if registration and (
        owner or "mod" in keys or interaction.user.get_role(int(registration.split(",")[4]))
    ):
        keys.append("registration")
    if owner:
        keys.append("owner")
    return keys


def help_card(interaction, key):
    icon, label, color, names = GROUPS[key]
    lines = []
    for name in names.split():
        command = interaction.client.tree.get_command(name)
        if command:
            description = command.description.removeprefix(ICONS[name]).strip()
            lines.append(f"{ICONS[name]}  **/{name}**\n{description}")
    return discord.Embed(
        title=f"{icon}  {label}", description="\n\n".join(lines), color=color
    ).set_footer(text=f"{BOT_NAME}   /   {len(lines)} komut   •   Kategoriyi aşağıdan değiştir")


class HelpView(discord.ui.View):
    def __init__(self, interaction):
        super().__init__(timeout=300)
        self.actor = interaction.user.id
        self.menu = discord.ui.Select(
            placeholder="Bir kategori seç",
            options=[
                discord.SelectOption(
                    label=GROUPS[key][1],
                    emoji=GROUPS[key][0],
                    value=key,
                    description=f"{len(GROUPS[key][3].split())} komut",
                )
                for key in available_groups(interaction)
            ],
        )
        self.menu.callback = self.select_group
        self.add_item(self.menu)

    async def select_group(self, interaction):
        key = self.menu.values[0]
        if self.actor != interaction.user.id or key not in available_groups(interaction):
            return await interaction.response.send_message(
                "Bu kategoriye erişimin yok.", ephemeral=True
            )
        await interaction.response.edit_message(embed=help_card(interaction, key), view=self)
