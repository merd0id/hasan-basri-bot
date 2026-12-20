"""Discord uygulamasının ortak profilini tek sunucunun sahibine açar."""

import discord

from core.screens import ERROR, SETTINGS, personal, screen_modal

DEFAULT = "🌐 Web sitesi • /botbilgi"
STATES = {
    "online": "🟢 Çevrimiçi",
    "idle": "🌙 Boşta",
    "dnd": "⛔ Rahatsız etmeyin",
    "invisible": "⚪ Görünmez",
}


def permitted(i):
    # Profil her sunucuda değişir. Birden fazla kurucuya yetki devretme.
    return bool(i.guild and i.client.allowed == {i.guild.id} and i.user.id == i.guild.owner_id)


def presence(store, allowed):
    if len(allowed) != 1:
        return discord.Status.online, DEFAULT
    gid = next(iter(allowed))
    state = store.get(gid, "profile_status", "online")
    return discord.Status(state if state in STATES else "online"), store.get(
        gid, "profile_text", DEFAULT
    )


TYPES = {
    "custom": "Özel durum",
    "playing": "Oynuyor",
    "listening": "Dinliyor",
    "watching": "İzliyor",
    "competing": "Yarışıyor",
}


def line(text, guild=None, index=0):
    from core.config import VERSION

    rows = [r.strip() for r in text.splitlines() if r.strip()]
    if not rows:
        return ""
    value = rows[index % len(rows)].replace("{sürüm}", VERSION)
    if guild and "{" in value:
        value = value.replace("{sunucu}", guild.name).replace("{üye}", str(guild.member_count or 0))
        value = value.replace("{ses}", str(sum(len(c.voice_states) for c in guild.voice_channels)))
    return value[:128]


def activity(text, kind="custom"):
    if text and kind in TYPES and kind != "custom":
        return discord.Activity(type=discord.ActivityType[kind], name=text)
    return discord.CustomActivity(name=text) if text else None


async def open_editor(i):
    if not permitted(i):
        await personal(i, "Bu panel yalnızca tek yetkili sunucunun sahibine açık.", seconds=ERROR)
        return
    await i.response.defer(ephemeral=True, thinking=True)
    view = Editor(i.client)
    try:
        view.app = await i.client.application_info()
    except discord.HTTPException:
        pass
    await personal(i, embed=view.preview(), view=view, mode="followup", seconds=SETTINGS)


class Editor(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=300)
        self.bot = bot
        self.app = None

    def preview(self):
        state, text = presence(self.bot.store, self.bot.allowed)
        card = discord.Embed(
            title="Bot profili",
            description="Değişiklikler tüm sunucularda görünür. Görünmez modda komutlar çalışmaya devam eder.",
            color=0x8176EF,
        )
        if self.bot.user:
            card.set_thumbnail(url=self.bot.user.display_avatar.url)
        card.add_field(name="Durum", value=STATES[state.value])
        card.add_field(
            name="Durum metni", value=discord.utils.escape_markdown(text) or "Yok", inline=False
        )
        card.add_field(
            name="Etkinlik",
            value=TYPES.get(
                self.bot.store.get(next(iter(self.bot.allowed)), "profile_kind"), "Özel durum"
            ),
        )
        self.bio.disabled = self.app is None
        card.add_field(
            name="Profil açıklaması",
            value=(discord.utils.escape_markdown(self.app.description or "") or "Yok")
            if self.app
            else "Discord’dan okunamadı. Paneli tekrar aç.",
            inline=False,
        )
        return card

    async def interaction_check(self, i):
        if permitted(i):
            return True
        await personal(i, "Profil düzenleme yetkin yok.", seconds=ERROR)
        return False

    async def save(self, i, key, value):
        if not await self.interaction_check(i):
            return
        await i.response.defer()
        bot = self.bot
        async with bot.profile_lock:
            if not permitted(i):
                return await personal(i, "Yetkin değişti.", mode="followup", seconds=ERROR)
            try:
                if key == "description":
                    self.app = await self.app.edit(description=value)
                else:
                    state, text = presence(bot.store, bot.allowed)
                    kind = bot.store.get(i.guild.id, "profile_kind", "custom")
                    if key == "profile_kind":
                        kind = value
                    elif key == "profile_status":
                        state = discord.Status(value)
                    else:
                        text = value
                    current = activity(line(text, i.guild), kind)
                    await bot.change_presence(status=state, activity=current)
                    # Yeni Gateway oturumunda IDENTIFY da son seçimi taşımalı.
                    bot.status = state
                    bot.activity = current
                    bot.store.put(i.guild.id, key, value)
            except (discord.DiscordException, OSError, RuntimeError):
                await personal(
                    i,
                    "Discord değişikliği doğrulamadı. Profili yeniden açıp kontrol et.",
                    mode="followup",
                    seconds=ERROR,
                )
                return
            await i.edit_original_response(
                embed=self.preview().set_footer(text="✓ Profil güncellendi"), view=self
            )

    @discord.ui.select(
        placeholder="Çevrimiçi durumunu seç",
        options=[discord.SelectOption(label=v, value=k) for k, v in STATES.items()],
    )
    async def status(self, i, select):
        await self.save(i, "profile_status", select.values[0])

    @discord.ui.select(
        placeholder="Etkinlik türü",
        options=[discord.SelectOption(label=v, value=k) for k, v in TYPES.items()],
    )
    async def kind_select(self, i, select):
        await self.save(i, "profile_kind", select.values[0])

    @discord.ui.button(emoji="💬", label="Durum metni", style=discord.ButtonStyle.primary)
    async def text(self, i, button):
        await i.response.send_modal(
            screen_modal(
                self, EditText(self, "profile_text", presence(self.bot.store, self.bot.allowed)[1])
            )
        )

    @discord.ui.button(emoji="📝", label="Profil açıklaması")
    async def bio(self, i, button):
        await i.response.send_modal(
            screen_modal(self, EditText(self, "description", self.app.description))
        )

    @discord.ui.button(emoji="↩️", label="Varsayılan metne dön")
    async def reset(self, i, button):
        await self.save(i, "profile_text", DEFAULT)


class EditText(discord.ui.Modal):
    def __init__(self, editor, key, current):
        bio = key == "description"
        super().__init__(title="Profil açıklaması" if bio else "Durum metni", timeout=300)
        self.editor, self.key = editor, key
        self.field = discord.ui.TextInput(
            default=current,
            required=False,
            max_length=400 if bio else 128,
            style=discord.TextStyle.paragraph,
        )
        self.add_item(
            discord.ui.Label(
                text="Yeni metin",
                description="Kaldırmak için boş bırak."
                if bio
                else "Her satır 5 dakika görünür. {üye} {ses} {sunucu} {sürüm}",
                component=self.field,
            )
        )

    async def on_submit(self, i):
        await self.editor.save(i, self.key, self.field.value.strip())
