import logging

import discord

from core.config import BOT_NAME

ROUTES = {
    "support": ("🎫", "Destek", 0x26BD96, "Talep açma, yönetme ve kapatma"),
    "server": ("🔧", "Sunucu", 0xE7B149, "Kanal, emoji, webhook ve yetkili işlemleri"),
    "member": ("👥", "Üyeler", 0x37BF93, "Katılım, ayrılma, yeni hesap ve üye onayı"),
    "moderation": ("🛡️", "Moderasyon", 0xEE705C, "Ceza, koruma ve kanal yönetimi"),
    "message": ("💬", "Mesajlar", 0x569BFF, "Silme, düzenleme ve toplu temizlik"),
    "role": ("🏷️", "Roller", 0xAD85F5, "Üyelerin aldığı ve bıraktığı roller"),
    "voice": ("🎧", "Ses", 0x2FCAC7, "Odaya katılma, geçiş ve ayrılma"),
    "invite": ("🔗", "Davetler", 0xF6AC4C, "Davet oluşturma ve silme"),
    "bot": ("🤖", "Bot", 0x7284EA, "Başlatma, ayar değişiklikleri ve hatalar"),
}


def usable(channel, guild, store):
    if not isinstance(channel, discord.TextChannel) or channel.guild.id != guild.id or not guild.me:
        return False
    perms = channel.permissions_for(guild.me)
    if not (perms.view_channel and perms.send_messages and perms.embed_links):
        return False
    if channel.permissions_for(guild.default_role).view_channel:
        return False
    roles = store.roles(guild.id)
    for subject, overwrite in channel.overwrites.items():
        if (
            not isinstance(subject, discord.Role)
            and overwrite.view_channel
            and subject.id not in (guild.owner_id, guild.me.id)
        ):
            return False
    for role in guild.roles:
        if (role.tags and role.tags.bot_id == guild.me.id) or (roles and role.id == roles[0]):
            continue
        if channel.permissions_for(role).view_channel and not (
            role.permissions.administrator or role.permissions.view_audit_log
        ):
            return False
    return True


def destination(bot, guild, kind):
    value = bot.store.get(guild.id, f"log:{kind}")
    if value is None:
        value = bot.store.get(guild.id, "log")
    if not value or value == "0":
        return None, "Kapalı"
    channel = guild.get_channel(int(value))
    if not channel:
        return None, "Kanal bulunamadı"
    if not usable(channel, guild, bot.store):
        return None, "İzinleri kontrol et"
    return channel, channel.mention


async def audit_event(bot, guild, text, kind="moderation"):
    if guild.id not in bot.allowed:
        return
    channel, _ = destination(bot, guild, kind)
    if not channel:
        return
    icon, label, color, _ = ROUTES[kind]
    embed = discord.Embed(
        title=f"{icon}  {label}",
        description=text[:3900],
        color=color,
        timestamp=discord.utils.utcnow(),
    )
    embed.set_footer(text=f"{BOT_NAME}   /   Sunucu kaydı")
    try:
        return await channel.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())
    except discord.HTTPException:
        logging.getLogger(__name__).warning("Kayıt gönderilemedi: %s / %s", guild.id, kind)


def dashboard(bot, guild, kind=None):
    store = bot.store
    lines = []
    for key, (icon, label, _, _) in ROUTES.items():
        _, status = destination(bot, guild, key)
        lines.append(f"{icon}  **{label}**   ›   {status}")
    panel = discord.Embed(title="⚙️  Sunucu yönetimi", color=0x9474FF)
    panel.set_author(name=guild.name)
    roles = store.roles(guild.id)
    lobby = store.get(guild.id, "lobby")
    panel.add_field(
        name="🛠️  Yetkilendirme",
        value=f"<@&{roles[0]}> · <@&{roles[1]}>" if roles else "/kurulum gerekli",
        inline=False,
    )
    panel.add_field(
        name="🛡️  Koruma", value="Açık" if store.get(guild.id, "protect") == "1" else "Kapalı"
    )
    panel.add_field(
        name="🚨  Acil durum", value="Açık" if store.get(guild.id, "emergency") else "Kapalı"
    )
    panel.add_field(name="🎙️  Oda girişi", value=f"<#{lobby}>" if lobby else "Kapalı")
    panel.add_field(name="📚  Kayıt kanalları", value="\n".join(lines), inline=False)
    if kind:
        icon, label, _, hint = ROUTES[kind]
        panel.add_field(
            name=f"{icon}  {label} seçildi",
            value=hint + "\nYeni kanal seçildiği anda kaydedilir.",
            inline=False,
        )
    panel.set_footer(text=f"{BOT_NAME}   /   Yalnızca kurucu   •   5 dakika")
    return panel


class SettingsView(discord.ui.View):
    def __init__(self, kind=None):
        super().__init__(timeout=300)
        self.kind = kind
        menu = discord.ui.Select(
            row=0,
            placeholder="Kayıt türünü seç",
            options=[
                discord.SelectOption(
                    value=key, label=label, emoji=icon, description=hint, default=key == kind
                )
                for key, (icon, label, _, hint) in ROUTES.items()
            ],
        )

        async def select(interaction):
            await self.redraw(interaction, menu.values[0])

        menu.callback = select
        self.add_item(menu)
        if kind:
            picker = discord.ui.ChannelSelect(
                row=1,
                placeholder="Yeni kayıt kanalını seç",
                channel_types=[discord.ChannelType.text],
            )

            async def assign(interaction):
                channel = interaction.guild.get_channel(picker.values[0].id)
                if not usable(channel, interaction.guild, interaction.client.store):
                    return await interaction.response.send_message(
                        "Kanal yetkililere özel olmalı. Botun görüntüleme, mesaj ve bağlantı yerleştirme izinlerini kontrol et.",
                        ephemeral=True,
                    )
                await self.save(interaction, channel.id)

            picker.callback = assign
            self.add_item(picker)
        self.disable_route.disabled = not kind
        self.test_route.disabled = not kind

    async def interaction_check(self, interaction):
        if (
            interaction.guild_id not in interaction.client.allowed
            or interaction.user.id != interaction.guild.owner_id
        ):
            await interaction.response.send_message(
                "Yalnızca sunucu sahibi kullanabilir.", ephemeral=True
            )
            return False
        return True

    async def redraw(self, interaction, kind):
        await interaction.response.edit_message(
            embed=dashboard(interaction.client, interaction.guild, kind), view=SettingsView(kind)
        )
        self.stop()

    async def save(self, interaction, value):
        interaction.client.store.put(interaction.guild_id, f"log:{self.kind}", value)
        await self.redraw(interaction, self.kind)
        await audit_event(
            interaction.client,
            interaction.guild,
            f"{ROUTES[self.kind][1]} kayıt ayarı değiştirildi.",
            "bot",
        )

    @discord.ui.button(
        label="Bu kaydı kapat", emoji="⏸️", row=2, style=discord.ButtonStyle.secondary
    )
    async def disable_route(self, interaction, button):
        if self.kind:
            await self.save(interaction, 0)

    @discord.ui.button(label="Test gönder", emoji="📨", row=2, style=discord.ButtonStyle.success)
    async def test_route(self, interaction, button):
        if not self.kind:
            return
        channel, status = destination(interaction.client, interaction.guild, self.kind)
        if not channel:
            return await interaction.response.send_message(status, ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        sent = await audit_event(
            interaction.client,
            interaction.guild,
            "Kurucu tarafından başlatılan bağlantı testi.",
            self.kind,
        )
        await interaction.followup.send(
            f"✅ Test gönderildi • {status}"
            if sent
            else "⚠️ Test gönderilemedi. Kanal izinlerini kontrol et.",
            ephemeral=True,
        )

    @discord.ui.button(label="Yenile", emoji="🔄", row=2, style=discord.ButtonStyle.primary)
    async def refresh(self, interaction, button):
        await self.redraw(interaction, None)
