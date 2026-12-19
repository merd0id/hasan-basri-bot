"""Üye başvuruları, kayıt formları ve inceleme kuyruğu."""

import asyncio
import logging
from contextlib import closing
from io import BytesIO

import discord
from discord import app_commands as ac
from discord.ext import commands

from core.config import BOT_NAME
from core.errors import error
from core.permissions import access, policy_allows
from database.store import Denied
from services.member_colors import (
    PALETTE,
    add_color,
    apply_color,
    custom_colors,
    name_preview,
    options,
    palette_png,
)
from services.registration import (
    Registry,
    config,
    private_channel,
    registration_roles,
    staff_access,
    validate_applicant,
)

PURPLE = 0x9075FF
GREEN = 0x26BD96
ORANGE = 0xE5A13A
RED = 0xE76D64
STATES = {
    "pending": ("🕓 İncelemede", ORANGE),
    "approved": ("✅ Onaylandı", GREEN),
    "rejected": ("📩 Yeniden başvurabilirsin", RED),
    "cancelled": ("↩️ Geri çekildi", PURPLE),
    "left": ("🚪 Üyelik sona erdi", PURPLE),
}


def panel(guild, title, body, color=PURPLE):
    """Sunucuya özgü kayıt kartı hazırla."""
    embed = discord.Embed(title=title, description=body, color=color)
    embed.set_author(name=guild.name, icon_url=guild.icon.url if guild.icon else None)
    return embed.set_footer(text=f"{BOT_NAME}   /   Üye kaydı")


def welcome(guild, cfg, text=None):
    """Üye karşılama kartını oluştur."""
    embed = panel(
        guild,
        "🎮  Aramıza hoş geldin!",
        text
        or "Birlikte oynayacağın ekibe katılmak için kısa bir başvuru yap.\nGönderdiğin bilgileri yalnızca kayıt ekibi inceleyebilir.",
    )
    embed.add_field(
        name="📖  1. Kuralları oku",
        value=f"<#{cfg.rules}> kanalını okuyup formda kabul et.",
        inline=False,
    )
    embed.add_field(
        name="📝  2. Kendini tanıt · Zorunlu",
        value="• Oyun adı (2–32 karakter)\n• Sunucu kurallarını kabul onayı",
        inline=False,
    )
    embed.add_field(
        name="🎨  Opsiyonel bilgiler",
        value="• Oynadığın oyunlar ve platformlar\n• İsim rengi (24 seçenek)\nOnaydan sonra **/renk** ile rengini değiştirebilirsin.",
        inline=False,
    )
    embed.add_field(
        name="📬  3. Başvurunu takip et",
        value="Onaylandığında Üye rolün açılır. Sonucu **Durumum** düğmesinden veya **/kayıt** ile görebilirsin.",
        inline=False,
    )
    return embed


def queue_card(guild, row):
    """Bekleyen başvuruları sayfalı karta yerleştir."""
    return panel(
        guild,
        f"🕓  Kayıt talebi   /   #{row.id}",
        f"<@{row.user}>   ·   <t:{row.created}:R>\n\nBaşvuruyu yalnızca senin göreceğin ekranda aç.",
        ORANGE,
    )


def clean(value):
    """Form metnini gösterime hazırla."""
    return discord.utils.escape_markdown(discord.utils.escape_mentions(" ".join(value.split())))


def detail(guild, row):
    """Tek başvurunun ayrıntılarını hazırla."""
    embed = panel(
        guild,
        f"🔎  Başvuru #{row.id}",
        f"<@{row.user}>   ·   `{row.user}`\nGönderildi   ·   <t:{row.created}:f>",
        ORANGE,
    )
    embed.add_field(name="🎮  Oyun adı", value=clean(row.alias), inline=False)
    embed.add_field(name="🕹️  Oyunlar", value=clean(row.games) or "Belirtilmedi", inline=False)
    embed.add_field(name="📖  Kurallar", value="Kabul edildi")
    embed.add_field(
        name="📅  Discord hesabı",
        value=f"<t:{int(discord.utils.snowflake_time(row.user).timestamp())}:R>",
    )
    return embed


def module(interaction):
    """Kayıt modülünün erişilebilir olduğunu doğrula."""
    config(interaction.client, interaction.guild)
    return interaction.client.get_cog("Registration")


class View(discord.ui.View):
    async def on_error(self, interaction, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(interaction, exc)


class Form(discord.ui.Modal):
    async def on_error(self, interaction, exc):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(interaction, exc)


async def show_palette(i):
    """Komut ve düğmeler aynı kişisel paleti açar."""
    if not policy_allows(i, "renk"):
        raise Denied("Bu kanalda renk seçimi kullanılamıyor.")
    store = i.client.store
    extra = custom_colors(store, i.guild_id)
    current = next(
        (
            name
            for name in PALETTE | extra
            if i.user.get_role(int(store.get(i.guild_id, "palette:" + name, 0)))
        ),
        "Varsayılan",
    )
    view = ColorPicker(i, extra, current)
    await view.render(i, initial=True)


def owner_check(i):
    if not policy_allows(i, "renk") or i.user.id != i.guild.owner_id:
        raise Denied("Yalnızca sunucu sahibi renk ekleyebilir.")


class SaveColor(Form, title="Sunucuya renk ekle"):
    def __init__(self, code):
        super().__init__()
        self.name_input = discord.ui.TextInput(max_length=16, placeholder="Örneğin Kobalt")
        self.code = discord.ui.TextInput(default=code, max_length=7)
        self.add_item(discord.ui.Label(text="Renk adı", component=self.name_input))
        self.add_item(discord.ui.Label(text="HEX kodu", component=self.code))

    async def on_submit(self, i):
        owner_check(i)
        add_color(i.client.store, i.guild_id, self.name_input.value, self.code.value)
        await i.response.edit_message(
            embed=discord.Embed(
                title="Renk palete eklendi",
                description="Üyeler **/renk → Özel renkler** ile seçebilir.",
                color=int(self.code.value.strip().lstrip("#"), 16),
            ),
            view=None,
        )


class Mixer(View):
    def __init__(self):
        super().__init__(timeout=300)
        self.rgb = [85, 136, 255]
        self.add_item(
            discord.ui.Button(
                label="Renk seçiciyi aç",
                url="https://hasanbasribot.merd0id.com/panel?renk=1",
                row=3,
            )
        )
        for index, label in enumerate(["🔴 Kırmızı", "🟢 Yeşil", "🔵 Mavi"]):
            menu = discord.ui.Select(
                row=index,
                placeholder=label,
                options=[
                    discord.SelectOption(
                        label=f"{label} · {n}", value=str(n), default=n == self.rgb[index]
                    )
                    for n in range(0, 256, 17)
                ],
            )

            async def update(i, m=menu, k=index):
                owner_check(i)
                self.rgb[k] = int(m.values[0])
                for item in m.options:
                    item.default = item.value == m.values[0]
                await i.response.edit_message(embed=self.card(), view=self)

            menu.callback = update
            self.add_item(menu)

    def card(self):
        code = bytes(self.rgb).hex().upper()
        return discord.Embed(
            title=f"🎨  #{code}",
            color=int(code, 16),
            description="Kırmızı, yeşil ve mavi değerlerini seç. Soldaki şerit seçtiğin rengi gösterir. Kaydederken tam HEX kodunu da girebilirsin.",
        )

    @discord.ui.button(label="Adlandır ve kaydet", row=3, style=discord.ButtonStyle.success)
    async def save(self, i, button):
        owner_check(i)
        await i.response.send_modal(SaveColor("#" + bytes(self.rgb).hex().upper()))


class ColorPicker(View):
    def __init__(self, i=None, extra=None, current="Varsayılan"):
        super().__init__(timeout=300)
        self.origin = i
        self.pending = None
        self.favorites = False
        self.extra = extra or {}
        self.current = current
        self.custom = current in self.extra
        if not self.extra:
            self.remove_item(self.switch)
        if not i or i.user.id != i.guild.owner_id:
            self.remove_item(self.create)

    async def render(self, i, initial=False, updated=False, blocker=None):
        colors = self.extra if self.custom else PALETTE
        store = i.client.store
        key = f"favorite_colors:{i.user.id}"
        favorites = set((store.get(i.guild_id, key) or "").split("|"))
        if self.favorites:
            colors = {n: c for n, c in (PALETTE | self.extra).items() if n in favorites}
        self.favorite_list.label = "Tüm renkler" if self.favorites else "Favoriler"
        self.favorite.label = "Favoriden çıkar" if self.pending in favorites else "Favoriye ekle"
        self.favorite.disabled = self.pending in (None, "Varsayılan")
        self.apply.disabled = self.pending is None
        self.switch.label = "Standart renkler" if self.custom else "Özel renkler"
        choices = (
            [discord.SelectOption(label=n, description=f"#{v:06X}") for n, v in colors.items()]
            if self.custom or self.favorites
            else options()
        )
        self.choose.options = choices + [discord.SelectOption(label="Varsayılan", emoji="⚪")]
        for option in self.choose.options:
            option.default = option.value == (self.pending or self.current)
        title = f"Önizleme · {self.pending}" if self.pending else "🎨  İsim rengin"
        if updated:
            title = "⚠️  Renk seçildi ama görünmüyor" if blocker else "✅  Renk tercihi güncellendi"
        card = panel(
            i.guild,
            title,
            "Önce rengi seç, ardından **Uygula** düğmesine bas. **Varsayılan** renk tercihini kaldırır.",
            (PALETTE | self.extra).get(self.pending or self.current, PURPLE),
        )
        card.add_field(name="Seçili renk", value=self.current)
        card.add_field(
            name="Favoriler"
            if self.favorites
            else "Özel renkler"
            if self.custom
            else "Standart renkler",
            value=f"{len(colors)} seçenek",
        )
        card.set_footer(text="Hasan Basri  •  İsim renkleri")
        if blocker:
            card.add_field(
                name="Rengi belirleyen rol",
                value=f"{blocker.mention} daha üstte. Sunucu sahibi bu rolün rengini Varsayılan yapabilir. Bu işlem rolü taşıyan herkesi etkiler.",
                inline=False,
            )
        if i.app_permissions.attach_files:
            if self.pending and self.pending != "Varsayılan":
                data = await asyncio.to_thread(
                    name_preview, i.user.display_name, colors[self.pending]
                )
            elif colors:
                data = await asyncio.to_thread(palette_png, tuple(colors.items()))
            else:
                card.description = (
                    "Favori renk yok. Tüm renklerden birini seçip Favoriye ekle düğmesine bas."
                )
                return await i.edit_original_response(embed=card, view=self, attachments=[])
            card.set_image(url="attachment://renkler.png")
            with closing(discord.File(BytesIO(data), filename="renkler.png")) as file:
                if initial:
                    return await i.response.send_message(
                        embed=card, view=self, file=file, ephemeral=True
                    )
                return await i.edit_original_response(embed=card, view=self, attachments=[file])
        card.add_field(
            name="Önizleme", value="Görsel için botun Dosya Ekle izni gerekiyor.", inline=False
        )
        if initial:
            return await i.response.send_message(embed=card, view=self, ephemeral=True)
        await i.edit_original_response(embed=card, view=self, attachments=[])

    @discord.ui.select(
        placeholder="İsim rengini değiştir",
        options=[*options(), discord.SelectOption(label="Varsayılan", emoji="⚪")],
    )
    async def choose(self, i, select):
        if not policy_allows(i, "renk"):
            raise Denied("Renk seçimi iznin değişti.")
        self.pending = select.values[0]
        await i.response.defer()
        await self.render(i)

    async def interaction_check(self, i):
        return (
            self.origin is not None
            and self.origin.user.id == i.user.id
            and policy_allows(i, "renk")
        )

    async def on_timeout(self):
        if self.origin:
            try:
                await self.origin.edit_original_response(
                    content="Renk seçimi sona erdi. Yenilemek için /renk yaz.",
                    attachments=[],
                    embed=None,
                    view=None,
                )
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Uygula", style=discord.ButtonStyle.success, row=2)
    async def apply(self, i, button):
        choice = self.pending
        if not choice:
            raise Denied("Önce renk seç.")
        await i.response.defer()
        cog = i.client.get_cog("Registration")
        if self.extra != custom_colors(i.client.store, i.guild_id):
            raise Denied("Palet değişti. /renk ile yenile.")
        blocker = await apply_color(cog, i.guild, i.user.id, choice)
        self.pending = None
        self.current = choice
        if choice != "Varsayılan":
            user = await i.guild.fetch_member(i.user.id)
            rid = int(i.client.store.get(i.guild_id, "palette:" + choice, 0))
            if not user.get_role(rid):
                raise Denied("Renk rolü doğrulanamadı. /renk ile kontrol et.")
            visible = next((r for r in reversed(user.roles) if r.colour.value), None)
            if visible is None or (
                visible.id == rid and visible.colour.value != (PALETTE | self.extra)[choice]
            ):
                raise Denied("Rolün rengi paletle uyuşmuyor. Renk rolünü kontrol et.")
            blocker = visible if visible.id != rid else None
        await self.render(i, updated=True, blocker=blocker)

    @discord.ui.button(label="Favoriye ekle", row=2)
    async def favorite(self, i, button):
        key = f"favorite_colors:{i.user.id}"
        store = i.client.store
        names = set((store.get(i.guild_id, key) or "").split("|")) & (PALETTE | self.extra).keys()
        if self.pending not in (PALETTE | self.extra):
            raise Denied("Önce bir renk seç.")
        if self.pending in names:
            names.remove(self.pending)
            if self.favorites:
                self.pending = None
        elif len(names) < 24:
            names.add(self.pending)
        else:
            raise Denied("Önce 24 favorinden birini çıkar.")
        store.put(i.guild_id, key, "|".join(sorted(names)) or None)
        await i.response.defer()
        await self.render(i)

    @discord.ui.button(label="Favoriler", row=1)
    async def favorite_list(self, i, button):
        self.favorites = not self.favorites
        self.pending = None
        await i.response.defer()
        await self.render(i)

    @discord.ui.button(label="Özel renkler", row=1)
    async def switch(self, i, button):
        if not policy_allows(i, "renk"):
            raise Denied("Renk seçimi iznin değişti.")
        await i.response.defer()
        self.pending = None
        self.favorites = False
        self.custom = not self.custom
        await self.render(i)

    @discord.ui.button(label="Renk ekle", emoji="🎨", row=1, style=discord.ButtonStyle.primary)
    async def create(self, i, button):
        owner_check(i)
        mixer = Mixer()
        await i.response.send_message(embed=mixer.card(), view=mixer, ephemeral=True)


class ApplicationForm(Form, title="🎮  Üyelik başvurusu"):
    alias = discord.ui.Label(
        text="Oyun adın · zorunlu",
        description="Sadece oyun adını yaz.",
        component=discord.ui.TextInput(
            placeholder="Oyundaki takma adın", min_length=2, max_length=32
        ),
    )
    games = discord.ui.Label(
        text="Oynadığın oyunlar · opsiyonel",
        component=discord.ui.TextInput(
            required=False, max_length=120, placeholder="Örneğin Valorant, CS2, Minecraft"
        ),
    )
    platform = discord.ui.Label(
        text="Oyun platformu · opsiyonel",
        component=discord.ui.Select(
            options=[
                discord.SelectOption(label=name)
                for name in ["PC", "PlayStation", "Xbox", "Nintendo", "Mobil", "Diğer"]
            ],
            required=False,
            min_values=0,
            max_values=6,
        ),
    )
    color_choice = discord.ui.Label(
        text="İsim rengi · isteğe bağlı",
        component=discord.ui.Select(options=options(), required=False, min_values=0, max_values=1),
    )
    consent = discord.ui.Label(
        text="Kuralları kabul ediyorum · zorunlu", component=discord.ui.Checkbox()
    )

    async def on_submit(self, interaction):
        """Form yanıtlarını başvuru işlemine aktar."""
        if not self.consent.component.value:
            raise Denied("Başvurmak için kuralları okuyup kutuyu işaretle.")
        alias = self.alias.component.value.strip()
        if len(alias) < 2:
            raise Denied("En az iki karakterlik bir oyun adı yaz.")
        await interaction.response.defer(ephemeral=True)
        games = self.games.component.value.strip()
        if self.platform.component.values:
            games += " • " + ", ".join(self.platform.component.values)
        await module(interaction).submit(
            interaction, alias, games, next(iter(self.color_choice.component.values), None)
        )


class RegistrationPalette(View):
    async def open_form(self, i, custom):
        module(i).check_new(i, i.user)
        form = ApplicationForm(timeout=600)
        if custom:
            extra = custom_colors(i.client.store, i.guild_id)
            if not extra:
                raise Denied("Özel palet boş. Standart renkleri seç.")
            form.color_choice.component.options = [
                discord.SelectOption(label=n, description=f"#{v:06X}") for n, v in extra.items()
            ]
        await i.response.send_modal(form)

    @discord.ui.button(label="Standart renkler")
    async def standard(self, i, button):
        await self.open_form(i, False)

    @discord.ui.button(label="Özel renkler")
    async def custom(self, i, button):
        await self.open_form(i, True)


class Entry(View):
    def __init__(self, guild_id=None, rules_id=None):
        """Kalıcı kayıt düğmelerini kurallar kanalına bağla."""
        super().__init__(timeout=None)
        # Eski panellerin kalıcı düğmesi bot açılışında hâlâ kaydedilir.
        if guild_id and rules_id:
            self.remove_item(self.rules)
            self.add_item(
                discord.ui.Button(
                    label="Kuralları aç",
                    emoji="📖",
                    url=f"https://discord.com/channels/{guild_id}/{rules_id}",
                )
            )

    @discord.ui.button(
        label="Başvur",
        emoji="📝",
        custom_id="registration:apply",
        style=discord.ButtonStyle.primary,
    )
    async def apply(self, interaction, button):
        """Yeni başvuru formunu aç."""
        cog = module(interaction)
        cog.check_new(interaction, interaction.user)
        extra = custom_colors(cog.bot.store, interaction.guild_id)
        if extra:
            return await interaction.response.send_message(
                "Başvuru için renk paletini seç. Renk seçimi isteğe bağlıdır.",
                view=RegistrationPalette(),
                ephemeral=True,
            )
        await interaction.response.send_modal(ApplicationForm(timeout=600))

    @discord.ui.button(label="Durumum", emoji="📬", custom_id="registration:status")
    async def status(self, interaction, button):
        """Başvuru durumunu göster."""
        await module(interaction).status(interaction)

    @discord.ui.button(label="Kurallar", emoji="📖", custom_id="registration:rules")
    async def rules(self, interaction, button):
        """Üyeyi kurallara yönlendir."""
        cfg = config(interaction.client, interaction.guild)
        await interaction.response.send_message(
            f"📖 Sunucu kuralları • <#{cfg.rules}>", ephemeral=True
        )


class Withdraw(View):
    def __init__(self, number):
        """Geri çekme düğmesini tek bir başvuruyla sınırla."""
        super().__init__(timeout=180)
        self.number = number

    @discord.ui.button(label="Başvurumu geri çek", emoji="↩️", style=discord.ButtonStyle.danger)
    async def withdraw(self, interaction, button):
        """Açık başvuruyu geri çek."""
        cog = module(interaction)
        guild = interaction.guild
        async with cog.registry.locks[guild.id, interaction.user.id]:
            row = cog.requests.open(guild.id, self.number)
            if row.user != interaction.user.id:
                raise Denied("Bu başvuru sana ait değil.")
            cog.requests.finish(row, "cancelled", row.user)
        await interaction.response.edit_message(
            embed=panel(
                guild, "↩️  Başvurun geri çekildi", "Beş dakika sonra tekrar başvurabilirsin."
            ),
            view=None,
        )
        await cog.close_card(guild, row, "Geri çekildi")


class Review(View):
    def __init__(self):
        """Yeniden başlatma sonrasında da çalışan inceleme düğmesini kur."""
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Başvuruyu incele",
        emoji="🔎",
        custom_id="registration:review",
        style=discord.ButtonStyle.primary,
    )
    async def review(self, interaction, button):
        """İnceleme ekranını aç."""
        cog = module(interaction)
        staff_access(interaction.client, interaction.guild, interaction.user)
        row = cog.requests.from_message(interaction.guild_id, interaction.message.id)
        await interaction.response.send_message(
            embed=detail(interaction.guild, row), view=Decision(row.id), ephemeral=True
        )


class ReasonForm(Form, title="Başvuruyu geri gönder"):
    reason = discord.ui.Label(
        text="Üyeye iletilecek gerekçe",
        component=discord.ui.TextInput(
            style=discord.TextStyle.paragraph,
            min_length=3,
            max_length=240,
            placeholder="Neyi düzeltmesi gerektiğini açıkla.",
        ),
    )

    def __init__(self, number):
        """Ret gerekçesini ilgili başvuru numarasına bağla."""
        super().__init__(timeout=300)
        self.number = number

    async def on_submit(self, interaction):
        """Karar gerekçesini kaydetmek üzere ilet."""
        await module(interaction).resolve(
            interaction, self.number, False, self.reason.component.value.strip()
        )


class Decision(View):
    def __init__(self, number):
        """Karar düğmelerini tek bir başvuru için hazırla."""
        super().__init__(timeout=300)
        self.number = number

    @discord.ui.button(label="Üyeliği onayla", emoji="✅", style=discord.ButtonStyle.success)
    async def approve(self, interaction, button):
        """Onay akışını başlat."""
        await module(interaction).resolve(interaction, self.number, True)

    @discord.ui.button(label="Gerekçeyle reddet", emoji="↩️", style=discord.ButtonStyle.danger)
    async def reject(self, interaction, button):
        """Ret akışını başlat."""
        staff_access(interaction.client, interaction.guild, interaction.user)
        await interaction.response.send_modal(ReasonForm(self.number))


class Queue(View):
    def __init__(self, cog, guild, page=0):
        """Başvuruları getir ve sayfa sınırlarındaki gezinme düğmelerini kapat."""
        super().__init__(timeout=300)
        rows, self.page, count = cog.requests.queue(guild.id, page)
        self.previous.disabled = self.page == 0
        self.next_page.disabled = (self.page + 1) * 10 >= count
        self.embed = panel(
            guild,
            f"📥  Kayıt masası   /   {count} bekleyen",
            f"Sayfa {self.page + 1}   ·   En eski talep üstte"
            if rows
            else "Bekleyen başvuru yok. Yeni talepler burada görünecek.",
            ORANGE if rows else GREEN,
        )
        if rows:
            self.embed.add_field(
                name="Başvurular",
                value="\n".join(
                    f"**#{row.id}**   <@{row.user}>   ·   <t:{row.created}:R>" for row in rows
                ),
            )
            select = discord.ui.Select(
                row=0,
                placeholder="İncelenecek başvuruyu seç",
                options=[
                    discord.SelectOption(label=f"#{r.id}  •  {r.user}", value=str(r.id), emoji="📄")
                    for r in rows
                ],
            )

            async def choose(interaction):
                """Kuyruktan bir başvuru seç."""
                row = cog.requests.open(interaction.guild_id, int(select.values[0]))
                await interaction.response.send_message(
                    embed=detail(guild, row), view=Decision(row.id), ephemeral=True
                )

            select.callback = choose
            self.add_item(select)

    async def interaction_check(self, interaction):
        """Etkileşimi işleme almadan önce erişimi denetle."""
        staff_access(interaction.client, interaction.guild, interaction.user)
        return True

    async def redraw(self, interaction, offset):
        """Kuyruğu güncel kayıtlarla yeniden çiz."""
        view = Queue(module(interaction), interaction.guild, self.page + offset)
        await interaction.response.edit_message(embed=view.embed, view=view)
        self.stop()

    @discord.ui.button(label="Önceki", emoji="◀️", row=1)
    async def previous(self, interaction, button):
        """Önceki başvurulara git."""
        await self.redraw(interaction, -1)

    @discord.ui.button(label="Yenile", emoji="🔄", row=1, style=discord.ButtonStyle.primary)
    async def refresh(self, interaction, button):
        """Kuyruğu yeniden yükle."""
        await self.redraw(interaction, 0)

    @discord.ui.button(label="Sonraki", emoji="▶️", row=1)
    async def next_page(self, interaction, button):
        """Sonraki başvurulara git."""
        await self.redraw(interaction, 1)


class Registration(commands.Cog):
    def __init__(self, bot):
        """Botu kayıt hizmeti ve başvuru deposuyla birleştir."""
        self.bot = bot
        self.registry = Registry(bot)
        self.requests = self.registry.requests
        bot.add_view(Entry())
        bot.add_view(Review())

    @commands.Cog.listener()
    async def on_ready(self):
        """Bağlantı kurulunca kayıt panellerini hazırla."""
        for guild in self.bot.guilds:
            if guild.id not in self.bot.allowed or guild.unavailable:
                continue
            async with self.registry.locks[guild.id, 0]:
                refresh = self.bot.store.get(
                    guild.id, "registration_panel"
                ) and not self.bot.store.get(guild.id, "palette_panel_v4")
                if not refresh and self.bot.store.get(guild.id, "publish_registration") != "1":
                    continue
                try:
                    await publish_panel(self.bot, guild)
                except (Denied, discord.HTTPException):
                    logging.getLogger(__name__).exception("Kayıt paneli yayımlanamadı.")
                else:
                    self.bot.store.put(guild.id, "publish_registration", None)
                    self.bot.store.put(guild.id, "palette_panel_v4", 1)
                    logging.getLogger(__name__).info("Kayıt paneli hazır • %s", guild.id)

    def check_new(self, interaction, user):
        """Acil durum ve üyelik koşullarını başvuru öncesi denetle."""
        guild = interaction.guild
        if self.bot.store.get(guild.id, "emergency"):
            raise Denied("Acil durum sırasında yeni başvuru alınmıyor.")
        member, _, staff = registration_roles(self.bot, guild)
        validate_applicant(guild, user, member, staff)
        row = self.requests.latest(guild.id, user.id)
        if row and row.state == "pending":
            raise Denied(f"#{row.id} zaten incelemede. Durumum düğmesine dokun.")
        return private_channel(self.bot, guild, "review")

    async def submit(self, interaction, alias, games, color=None):
        """Başvuruyu kaydet ve inceleme kanalına ilet."""
        guild = interaction.guild
        async with self.registry.locks[guild.id, interaction.user.id]:
            user = await guild.fetch_member(interaction.user.id)
            channel = self.check_new(interaction, user)
            row = self.requests.submit(guild.id, user.id, alias, games)
            if color:
                self.bot.store.put(guild.id, f"request_color:{row.id}", color)
            try:
                message = await channel.send(embed=queue_card(guild, row), view=Review())
                self.requests.link(row, message.id)
            except discord.HTTPException:
                logging.getLogger(__name__).warning("Başvuru #%s sadece kayıt masasında.", row.id)
        await interaction.followup.send(
            embed=panel(
                guild,
                f"📬  Başvurun alındı   /   #{row.id}",
                "Kayıt ekibi başvurunu inceleyecek. **Durumum** ile sonucu takip edebilirsin.",
                GREEN,
            ),
            ephemeral=True,
        )

    async def status(self, interaction):
        """Üyenin güncel kayıt durumunu yanıtla."""
        guild = interaction.guild
        member, _, _ = registration_roles(self.bot, guild)
        row = self.requests.latest(guild.id, interaction.user.id)
        view = Entry(guild.id, config(self.bot, guild).rules)
        if row and row.state == "pending":
            embed = panel(
                guild,
                f"🕓  İncelemede   /   #{row.id}",
                f"Gönderildi  ·  <t:{row.created}:R>\nBaşvurun sırada. Yeniden doldurman gerekmiyor.",
                ORANGE,
            )
            view = Withdraw(row.id)
        elif interaction.user.get_role(member.id):
            embed = panel(
                guild,
                "✅  Üyeliğin aktif",
                f"{member.mention} rolün hazır.\n\n🎨 **/renk** ile isim rengini seç veya sıfırla.\n🎮 **/oyuncuara** ile ekip kur.\n🧭 **/yardım** ile komutları keşfet.",
                GREEN,
            )
            return await interaction.response.send_message(embed=embed, ephemeral=True)
        elif row and row.state == "rejected":
            embed = panel(
                guild,
                f"📩  Başvuru #{row.id}",
                f"**Kayıt ekibinin notu**\n{clean(row.reason)}\n\nTekrar başvuru  ·  <t:{row.resolved + 300}:R>",
                RED,
            )
        else:
            embed = welcome(
                guild, config(self.bot, guild), self.bot.store.get(guild.id, "welcome_text")
            )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    async def close_card(self, guild, row, label):
        """Sonuçlanan başvurunun kartını kapat."""
        self.bot.store.put(guild.id, f"request_color:{row.id}", None)
        if row.message:
            try:
                channel = private_channel(self.bot, guild, "review")
                await channel.get_partial_message(row.message).edit(
                    embed=panel(guild, f"📂  Başvuru #{row.id}", label), view=None
                )
            except (discord.HTTPException, Denied):
                logging.getLogger(__name__).warning(
                    "Eski inceleme kartı güncellenemedi: %s", row.id
                )

    async def resolve(self, interaction, number, approve, reason="", manual=None):
        """Yetkili kararını başvuruya uygula."""
        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        target, row, text = await self.registry.decide(interaction, number, approve, reason, manual)
        choice = self.bot.store.get(guild.id, f"request_color:{row.id}") if row else None
        if row:
            await self.close_card(guild, row, "Onaylandı" if approve else "Reddedildi")
        feedback = []
        if approve and choice:
            try:
                await apply_color(self, guild, target.id, choice)
            except (Denied, discord.HTTPException):
                feedback.append(
                    "Üyelik onaylandı. Renk uygulanamadı, üye /renk ile yeniden seçebilir."
                )
        if row:
            try:
                title = "✅  Üyeliğin onaylandı" if approve else "📩  Başvurun hakkında"
                body = (
                    "Artık üye kanallarına katılabilirsin. İsim rengini /renk ile seçebilirsin. İyi oyunlar!"
                    if approve
                    else f"{clean(reason)}\n\nBeş dakika sonra tekrar başvurabilirsin."
                )
                await target.send(embed=panel(guild, title, body, GREEN if approve else RED))
            except discord.HTTPException:
                feedback.append("Özel mesaj iletilemedi. Sonuç /kayıt ekranında görünüyor.")
        result = panel(
            guild,
            "✅  Üye onayı" if approve else "↩️  Başvuru reddi",
            text,
            GREEN if approve else RED,
        )
        try:
            await private_channel(self.bot, guild, "results").send(embed=result)
        except (Denied, discord.HTTPException):
            feedback.append("Sonuç kaydedildi ancak bildirim kanalına iletilemedi.")
        if feedback:
            result.add_field(name="Bilgi", value="\n".join(feedback))
        await interaction.followup.send(embed=result, ephemeral=True)

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        """Sunucudan ayrılan üyenin başvurusunu güncelle."""
        guild = member.guild
        if guild.id not in self.bot.allowed:
            return
        async with self.registry.locks[guild.id, member.id]:
            row = self.requests.latest(guild.id, member.id)
            if row and row.state == "pending":
                self.requests.finish(row, "left", None)
                await self.close_card(guild, row, "Üye ayrıldı")

    @ac.command(name="renk", description="İsim rengini seç, değiştir veya varsayılana dön.")
    async def color(self, interaction):
        """Onaylı üyeye kişisel renk paletini göster."""
        await show_palette(interaction)

    @ac.command(name="kayıt", description="Üyeliğe başvur veya başvuru durumunu takip et.")
    async def entry(self, interaction):
        """Üyeliğe başvur veya başvuru durumunu takip et."""
        module(interaction)
        await self.status(interaction)

    @ac.command(
        name="kayıtlar", description="Yetkili kayıt masasını aç ve bekleyen başvuruları incele."
    )
    async def pending(self, interaction):
        """Yetkili kayıt masasını aç ve bekleyen başvuruları incele."""
        staff_access(self.bot, interaction.guild, interaction.user)
        view = Queue(self, interaction.guild)
        await interaction.response.send_message(embed=view.embed, view=view, ephemeral=True)

    @ac.command(
        name="kayıtpaneli",
        description="Kurucu, kayıt panelini önizler veya kayıt kanalında yayımlar.",
    )
    @ac.rename(publish="yayımla")
    @ac.describe(publish="Mevcut paneli güncelle veya silindiyse tekrar oluştur.")
    async def publish(self, interaction, publish: bool = False):
        """Kurucu, kayıt panelini önizler veya kayıt kanalında yayımlar."""
        guild, _, _ = access(interaction, True)
        cfg = config(self.bot, guild)
        if not publish:
            return await interaction.response.send_message(
                embed=welcome(guild, cfg, self.bot.store.get(guild.id, "welcome_text")),
                view=Entry(guild.id, cfg.rules),
                ephemeral=True,
            )
        await interaction.response.defer(ephemeral=True)
        async with self.registry.locks[guild.id, 0]:
            message = await publish_panel(self.bot, guild)
        await interaction.followup.send(
            f"✅ [Kayıt paneline git]({message.jump_url})", ephemeral=True
        )


async def publish_panel(bot, guild):
    """Kayıt panelini hedef kanala gönder."""
    cfg = config(bot, guild)
    registration_roles(bot, guild)
    private_channel(bot, guild, "review")
    private_channel(bot, guild, "results")
    channel = guild.get_channel(cfg.public)
    if not channel or not guild.get_channel(cfg.rules):
        raise Denied("Kayıt veya kurallar kanalı bulunamadı.")
    guide = "Kayıt • Zorunlu: oyun adı ve kural onayı. İsteğe bağlı: oyunlar, platform ve isim rengi. Üye: /kayıt. İsim rengi: /renk. Yetkili: /kayıtlar → başvuruyu incele → onayla veya gerekçeyle geri gönder."
    topic = channel.topic or ""
    if guide not in topic:
        updated = (topic + "\n" + guide).strip()
        if len(updated) <= 1024 and channel.permissions_for(guild.me).manage_channels:
            try:
                await channel.edit(topic=updated, reason="Kayıt rehberi")
            except discord.HTTPException:
                logging.getLogger(__name__).warning("Kayıt açıklaması güncellenemedi.")
    current = bot.store.get(guild.id, "registration_panel")
    if current:
        try:
            message = await channel.fetch_message(int(current))
        except discord.NotFound:
            pass
        else:
            if message.author.id != bot.user.id:
                raise Denied("Panel kimliği doğrulanamadı.")
            return await message.edit(
                embed=welcome(guild, cfg, bot.store.get(guild.id, "welcome_text")),
                view=Entry(guild.id, cfg.rules),
            )
    message = await channel.send(
        embed=welcome(guild, cfg, bot.store.get(guild.id, "welcome_text")),
        view=Entry(guild.id, cfg.rules),
    )
    bot.store.put(guild.id, "registration_panel", message.id)
    return message
