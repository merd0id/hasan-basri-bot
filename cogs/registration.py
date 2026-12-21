"""Üye başvuruları, kayıt formları ve inceleme kuyruğu."""

import asyncio
import logging
from contextlib import closing, suppress
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from io import BytesIO

import discord
from discord import app_commands as ac
from discord.ext import commands

from core.audit import audit_event, profile
from core.config import BOT_NAME
from core.errors import error
from core.permissions import access, policy_allows
from core.screens import MENU, SUCCESS, personal, screen_modal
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
    nick_template,
    private_channel,
    registration_nick,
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


DEFAULT_DM = "{üye}, {sunucu} sunucusuna hoş geldin! Üye kanalları artık sana açık."


def approval_message(store, guild, target):
    body = store.get(guild.id, "approval_dm") or DEFAULT_DM
    return (
        body.replace("{sunucu}", clean(guild.name)).replace("{üye}", clean(target.display_name))
        + "\n\n🧭 Komutları keşfetmek için **/yardım**, isim rengin için **/renk** kullan."
    )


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
        value=f"<#{cfg.rules}> kanalını oku. **Uygulamaya katıl** düğmesine basarak sunucu kurallarını kabul edersin.",
        inline=False,
    )
    embed.add_field(
        name="📝  2. Kendini tanıt · Zorunlu",
        value="Kullanıcı adı, yaş ve cinsiyet",
        inline=False,
    )
    embed.add_field(
        name="🎨  Opsiyonel bilgiler",
        value="Oyunlarını listeden seçebilir, doğum tarihini yazabilir ve sonraki adımda isim rengini seçebilirsin.\nOnaydan sonra **/renk** ile rengini değiştirebilirsin.",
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


def detail(guild, row, member_name=None):
    """Tek başvurunun ayrıntılarını, arşivde de korunacak şekilde hazırla."""
    name = clean(member_name or "Başvuru sahibi")
    embed = panel(
        guild,
        f"🔎  Başvuru #{row.id}",
        f"[{name}](https://discord.com/users/{row.user})   ·   `{row.user}`\nGönderildi   ·   <t:{row.created}:f>",
        ORANGE,
    )
    embed.add_field(name="👤  Kullanıcı adı", value=clean(row.alias), inline=False)
    embed.add_field(name="Yaş", value=str(row.age or "—"))
    embed.add_field(name="Cinsiyet", value=row.gender or "—")
    embed.add_field(name="Doğum tarihi", value=row.birthday or "—")
    embed.add_field(name="🎨  Renk", value=clean(row.favorite) or "—")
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


def palette_page(extra, page, favorites=None):
    # Her sayfada Varsayılan seçeneği için bir yer bırak.
    items = [(n, v) for n, v in (extra | PALETTE).items() if favorites is None or n in favorites]
    if extra:
        items.sort(key=lambda pair: pair[0].casefold())
    return dict(items[page * 24 : page * 24 + 24]), len(items)


async def color_log(i, uid, name, title, previous=None):
    rgb = (PALETTE | custom_colors(i.client.store, i.guild_id)).get(name)
    rows = [("Üye", profile(uid))]
    if previous:
        rows.append(("Önceki renk", previous))
    rows.append(("Renk", f"**{name}** · `#{rgb:06X}`" if rgb else name))
    await audit_event(
        i.client, i.guild, "", "color", actor_id=i.user.id, title=title, color=rgb, fields=rows
    )


class SaveColor(Form, title="Palete renk ekle"):
    def __init__(self, picker):
        super().__init__()
        self.picker = picker
        self.name_input = discord.ui.TextInput(max_length=16, placeholder="Örneğin Kobalt")
        self.code = discord.ui.TextInput(placeholder="#5588FF", min_length=6, max_length=7)
        self.add_item(discord.ui.Label(text="Renk adı", component=self.name_input))
        self.add_item(discord.ui.Label(text="HEX kodu", component=self.code))

    async def on_submit(self, i):
        owner_check(i)
        name = self.name_input.value.strip()
        add_color(i.client.store, i.guild_id, name, self.code.value)
        await i.response.defer()
        picker = self.picker
        picker.extra = custom_colors(i.client.store, i.guild_id)
        picker.page = sorted(picker.extra | PALETTE, key=str.casefold).index(name) // 24
        picker.favorites = False
        picker.pending = None
        await picker.render(i)
        await personal(i, f"🎨 **{name}** palete eklendi.", mode="followup", seconds=SUCCESS)
        await color_log(i, i.user.id, name, "Palete renk eklendi")


class ColorPicker(View):
    def __init__(self, i=None, extra=None, current="Varsayılan"):
        super().__init__(timeout=300)
        self.origin = i
        self.pending = None
        self.favorites = False
        self.extra = extra or {}
        self.current = current
        self.page = (
            sorted(self.extra | PALETTE, key=str.casefold).index(current) // 24
            if current in (self.extra | PALETTE)
            else 0
        )
        if not self.extra:
            self.switch.disabled = True
        if not i or i.user.id != i.guild.owner_id:
            self.remove_item(self.create)
        else:
            self.add_item(
                discord.ui.Button(
                    label="Web renk seçici",
                    url="https://hasanbasribot.merd0id.com/panel?renk=1",
                    row=1,
                )
            )

    async def render(self, i, initial=False, updated=False, blocker=None):
        store = i.client.store
        key = f"favorite_colors:{i.user.id}"
        favorites = set((store.get(i.guild_id, key) or "").split("|"))
        colors, total = palette_page(self.extra, self.page, favorites if self.favorites else None)
        self.favorite_list.label = "Tüm renkler" if self.favorites else "Favoriler"
        self.favorite.label = "Favoriden çıkar" if self.pending in favorites else "Favoriye ekle"
        self.favorite.disabled = self.pending in (None, "Varsayılan")
        self.apply.disabled = self.pending is None
        self.switch.label = "← Önceki" if self.page else "Sonraki →"
        self.switch.disabled = total <= 24
        choices = options(colors)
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
            name="Favoriler" if self.favorites else "Renk paleti",
            value=f"{total} renk · Sayfa {self.page + 1}/{max(1, (total + 23) // 24)}",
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
                    return await personal(i, embed=card, view=self, file=file, seconds=MENU)
                return await i.edit_original_response(embed=card, view=self, attachments=[file])
        card.add_field(
            name="Önizleme", value="Görsel için botun Dosya Ekle izni gerekiyor.", inline=False
        )
        if initial:
            return await personal(i, embed=card, view=self, seconds=MENU)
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

    @discord.ui.button(emoji="✅", label="Uygula", style=discord.ButtonStyle.success, row=2)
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
        previous = self.current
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
        if previous != choice:
            await color_log(i, i.user.id, choice, "Renk tercihi değişti", previous)

    @discord.ui.button(emoji="🌟", label="Favoriye ekle", row=2)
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

    @discord.ui.button(emoji="⭐", label="Favoriler", row=1)
    async def favorite_list(self, i, button):
        self.page = 0
        self.favorites = not self.favorites
        self.pending = None
        await i.response.defer()
        await self.render(i)

    @discord.ui.button(emoji="▶️", label="Sonraki →", row=1)
    async def switch(self, i, button):
        if not policy_allows(i, "renk"):
            raise Denied("Renk seçimi iznin değişti.")
        await i.response.defer()
        self.pending = None
        self.favorites = False
        self.page = 1 - self.page
        await self.render(i)

    @discord.ui.button(label="Renk ekle", emoji="🎨", row=1, style=discord.ButtonStyle.primary)
    async def create(self, i, button):
        owner_check(i)
        await i.response.send_modal(screen_modal(self, SaveColor(self)))


def validate_profile(alias, age, birthday):
    alias = alias.strip()
    if len(alias) < 2 or not age.isdecimal() or not 1 <= int(age) <= 120:
        raise Denied(
            "Kullanıcı adın en az iki karakter olmalı. Yaşını 1 ile 120 arasında sayı olarak yaz."
        )
    if birthday:
        try:
            born = datetime.strptime(birthday, "%d.%m.%Y").date()
        except ValueError:
            raise Denied("Geçerli bir doğum tarihi yaz (GG.AA.YYYY) veya boş bırak.") from None
        today = datetime.now(timezone(timedelta(hours=3))).date()
        if today.year - born.year - ((today.month, today.day) < (born.month, born.day)) != int(age):
            raise Denied("Doğum tarihin ile yaşın uyuşmuyor. Formu tekrar açıp kontrol et.")
    return alias, int(age)


class ApplicationForm(Form, title="Üyelik başvurusu · 1/2"):
    alias = discord.ui.Label(
        text="İsim (kullanıcı adı)", component=discord.ui.TextInput(min_length=2, max_length=32)
    )
    age = discord.ui.Label(
        text="Yaş", component=discord.ui.TextInput(max_length=3, placeholder="Örn. 24")
    )
    gender = discord.ui.Label(
        text="Cinsiyet",
        component=discord.ui.Select(
            required=True,
            options=[discord.SelectOption(label=x) for x in ("Kadın", "Erkek", "Diğer")],
        ),
    )
    games = discord.ui.Label(
        text="Oynadığın oyunlar",
        component=discord.ui.Select(
            required=False,
            min_values=0,
            max_values=20,
            options=[
                discord.SelectOption(label=x)
                for x in (
                    "Valorant",
                    "CS2",
                    "Minecraft",
                    "GTA V",
                    "FiveM",
                    "Rust",
                    "PUBG",
                    "PUBG Mobile",
                    "League of Legends",
                    "Fortnite",
                    "Dota 2",
                    "Apex Legends",
                    "Path of Exile 2",
                    "World of Warcraft",
                    "EA Sports FC",
                    "Rocket League",
                    "Roblox",
                    "Overwatch 2",
                    "Call of Duty",
                    "Teamfight Tactics",
                )
            ],
        ),
    )
    birthday = discord.ui.Label(
        text="Doğum tarihi",
        description="Kayıt ekibi inceleyebilir. Takvime eklenmez.",
        component=discord.ui.TextInput(required=False, max_length=10, placeholder="GG.AA.YYYY"),
    )

    async def on_submit(self, interaction):
        alias, age = validate_profile(
            self.alias.component.value,
            self.age.component.value.strip(),
            self.birthday.component.value.strip(),
        )
        view = ApplicationPreview(
            interaction,
            alias,
            age,
            self.gender.component.values[0],
            ", ".join(self.games.component.values),
            self.birthday.component.value.strip(),
        )
        await interaction.response.send_message(embed=view.card(), view=view, ephemeral=True)


class ApplicationPreview(View):
    def __init__(self, i, alias, age, gender, games, birthday):
        super().__init__(timeout=900)
        self.preview_interaction = i
        self.uid = i.user.id
        self.guild = i.guild
        self.store = i.client.store
        self.extra = custom_colors(i.client.store, i.guild_id)
        self.data = {
            "alias": alias,
            "age": age,
            "gender": gender,
            "games": games,
            "birthday": birthday,
        }
        self.color = None
        self.page = 0
        self.refresh()

    def refresh(self):
        colors, total = palette_page(self.extra, self.page)
        self.pick.options = options(colors)
        for opt in self.pick.options:
            opt.default = opt.label == self.color
        self.pages = (total + 23) // 24
        self.more.disabled = self.pages == 1
        self.more.label = f"Sonraki palet · {self.page + 1}/{self.pages}"

    def card(self):
        d = self.data
        embed = panel(
            self.guild,
            "📝  Başvurunu kontrol et · 2/2",
            "Kuralları kabul ettin. Renk seçmeden de gönderebilirsin.\nOnaydan sonra sunucudaki takma adını diğer üyeler de görebilir.",
        )
        nick = registration_nick(nick_template(self.store, self.guild.id), d["alias"], d["age"])
        embed.add_field(name="🏷️ Onay sonrası görünen ad", value=clean(nick), inline=False)
        embed.add_field(name="Kullanıcı adı", value=clean(d["alias"]))
        embed.add_field(name="Yaş", value=str(d["age"]))
        embed.add_field(name="Cinsiyet", value=d["gender"])
        embed.add_field(name="Oyunlar", value=d["games"] or "—", inline=False)
        embed.add_field(name="Doğum tarihi", value=d["birthday"] or "—")
        embed.add_field(name="İsim rengi", value=self.color or "Varsayılan")
        return embed

    async def on_timeout(self):
        try:
            await self.preview_interaction.edit_original_response(
                content="Başvuru süresi doldu. Lütfen kayıt formunu yeniden aç.",
                embed=None,
                view=None,
            )
        except discord.HTTPException:
            pass

    async def interaction_check(self, i):
        if i.user.id != self.uid or i.guild_id != self.guild.id:
            raise Denied("Bu başvuru sana ait değil.")
        return True

    @discord.ui.select(placeholder="🎨 İsim rengi seç · isteğe bağlı", min_values=0, row=0)
    async def pick(self, i, select):
        await i.response.defer()
        self.color = next(iter(select.values), None)
        self.refresh()
        await i.edit_original_response(embed=self.card(), view=self)

    @discord.ui.button(label="Sonraki palet", row=1)
    async def more(self, i, button):
        await i.response.defer()
        self.page = (self.page + 1) % self.pages
        self.refresh()
        await i.edit_original_response(embed=self.card(), view=self)

    @discord.ui.button(label="Başvuruyu gönder", style=discord.ButtonStyle.success, row=1)
    async def send_request(self, i, button):
        if self.color and self.color not in (PALETTE | custom_colors(i.client.store, i.guild_id)):
            raise Denied("Renk kaldırıldı. Formu yeniden aç.")
        await i.response.defer()
        await module(i).submit(i, color=self.color, **self.data)
        self.stop()

    @discord.ui.button(label="Vazgeç", row=1)
    async def cancel(self, i, button):
        self.stop()
        await i.response.edit_message(content="Başvuru gönderilmedi.", embed=None, view=None)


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
        label="Uygulamaya katıl",
        emoji="📝",
        custom_id="registration:apply",
        style=discord.ButtonStyle.primary,
    )
    async def apply(self, interaction, button):
        """Yeni başvuru formunu aç."""
        cog = module(interaction)
        cog.check_new(interaction, interaction.user)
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
        await cog.show_review(interaction, row)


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

    def __init__(self, number, expected=None):
        """Ret gerekçesini ilgili başvuru numarasına bağla."""
        self.expected = expected
        super().__init__(timeout=300)
        self.number = number

    async def on_submit(self, interaction):
        """Karar gerekçesini kaydetmek üzere ilet."""
        await module(interaction).resolve(
            interaction,
            self.number,
            False,
            self.reason.component.value.strip(),
            expected=self.expected,
        )


class EditApplication(ApplicationForm, title="Başvuru bilgilerini düzenle"):
    def __init__(self, view):
        super().__init__(timeout=300)
        self.review = view
        self.snapshot = row = view.snapshot
        self.alias.component.default = row.alias
        self.age.component.default = str(row.age or "")
        self.birthday.component.default = row.birthday or ""
        self.games.text = "Üyenin oynadığı oyunlar"
        for opt in self.games.component.options:
            opt.default = opt.value in row.games.split(", ")
        for opt in self.gender.component.options:
            opt.default = opt.value == row.gender

    async def on_submit(self, i):
        birthday = self.birthday.component.value.strip()
        alias, age = validate_profile(
            self.alias.component.value, self.age.component.value.strip(), birthday
        )
        await self.review.save(
            i,
            self.snapshot,
            alias=alias,
            age=age,
            birthday=birthday,
            gender=self.gender.component.values[0],
            games=", ".join(self.games.component.values),
        )


class Decision(View):
    def __init__(self, cog, source, row):
        super().__init__(timeout=300)
        self.cog, self.source, self.snapshot = cog, source, row
        self.page = 0
        self.refresh()

    def refresh(self):
        colors, total = palette_page(
            custom_colors(self.cog.bot.store, self.snapshot.guild), self.page
        )
        self.pages = (total + 23) // 24
        self.palette.disabled = self.pages == 1
        self.palette.label = f"Sonraki palet · {self.page + 1}/{self.pages}"
        self.color.options = [
            discord.SelectOption(label="Varsayılan", value="__clear__"),
            *options(colors),
        ]
        for opt in self.color.options:
            opt.default = opt.value == (self.snapshot.favorite or "__clear__")

    def card(self):
        row = self.snapshot
        g = self.source.guild
        member = g.get_member(row.user)
        card = detail(g, row, member.display_name if member else None)
        card.description = f"<@{row.user}> · `{row.user}` · [Profili aç](https://discord.com/users/{row.user})\n📥 Başvuru · <t:{row.created}:f> · <t:{row.created}:R>"
        if member:
            card.set_thumbnail(url=member.display_avatar.url)
            if member.joined_at:
                card.add_field(
                    name="Sunucuya katıldı", value=f"<t:{int(member.joined_at.timestamp())}:f>"
                )
        cfg = config(self.cog.bot, g)
        nick = (
            registration_nick(nick_template(self.cog.bot.store, g.id), row.alias, row.age)
            if row.age
            else "Değişmeyecek"
        )
        card.add_field(name="🏷️ Onay sonrası takma ad", value=clean(nick), inline=False)
        card.add_field(
            name="Onay sonrası roller",
            value=f"<@&{cfg.visitor}> kaldırılır → <@&{self.cog.bot.store.roles(g.id)[1]}> verilir",
            inline=False,
        )
        card.set_footer(text="Değişiklikler kaydedilir. Üyelik için ayrıca onay ver.")
        return card

    async def close(self):
        self.stop()
        self.cog.reviews.discard(self)
        try:
            await self.source.delete_original_response()
        except discord.HTTPException:
            with suppress(discord.HTTPException):
                await self.source.edit_original_response(
                    content="İnceleme kapandı.", embed=None, view=None
                )

    async def on_timeout(self):
        await self.close()

    async def save(self, i, previous, **changes):
        if (
            i.guild_id != previous.guild
            or i.user.id != self.source.user.id
            or i.user.id == previous.user
            or self.is_finished()
        ):
            raise Denied("Bu başvuruyu düzenleyemezsin.")
        async with self.cog.registry.locks[previous.guild, previous.user]:
            staff_access(i.client, i.guild, i.user)
            self.snapshot = self.cog.requests.revise(previous, replace(previous, **changes))
            if "favorite" in changes:
                i.client.store.put(previous.guild, f"request_color:{previous.id}", None)
            self.refresh()
            await i.response.edit_message(embed=self.card(), view=self)

    @discord.ui.select(placeholder="🎨 Üyenin rengini değiştir", row=0)
    async def color(self, i, select):
        name = select.values[0]
        if name != "__clear__" and name not in (
            PALETTE | custom_colors(i.client.store, i.guild_id)
        ):
            raise Denied("Renk kaldırıldı. Başvuruyu yeniden aç.")
        await self.save(i, self.snapshot, favorite="" if name == "__clear__" else name)

    @discord.ui.button(
        label="Bilgileri düzenle", emoji="📝", style=discord.ButtonStyle.primary, row=1
    )
    async def edit_form(self, i, button):
        staff_access(i.client, i.guild, i.user)
        await i.response.send_modal(EditApplication(self))

    @discord.ui.button(label="Sonraki palet", row=1)
    async def palette(self, i, button):
        staff_access(i.client, i.guild, i.user)
        self.page = (self.page + 1) % self.pages
        self.refresh()
        await i.response.edit_message(embed=self.card(), view=self)

    @discord.ui.button(label="Üyeliği onayla", emoji="✅", style=discord.ButtonStyle.success, row=2)
    async def approve(self, interaction, button):
        await module(interaction).resolve(
            interaction, self.snapshot.id, True, expected=self.snapshot
        )

    @discord.ui.button(
        label="Gerekçeyle reddet", emoji="↩️", style=discord.ButtonStyle.danger, row=2
    )
    async def reject(self, interaction, button):
        staff_access(interaction.client, interaction.guild, interaction.user)
        await interaction.response.send_modal(ReasonForm(self.snapshot.id, self.snapshot))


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
                await cog.show_review(interaction, row)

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
        self.reviews = set()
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
                ) and not self.bot.store.get(guild.id, "registration_form_v5")
                if not refresh and self.bot.store.get(guild.id, "publish_registration") != "1":
                    continue
                try:
                    await publish_panel(self.bot, guild)
                except (Denied, discord.HTTPException):
                    logging.getLogger(__name__).exception("Kayıt paneli yayımlanamadı.")
                else:
                    self.bot.store.put(guild.id, "publish_registration", None)
                    self.bot.store.put(guild.id, "registration_form_v5", 1)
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

    async def submit(self, interaction, alias, games, color=None, *, age, gender, birthday):
        """Başvuruyu kaydet ve inceleme kanalına ilet."""
        guild = interaction.guild
        async with self.registry.locks[guild.id, interaction.user.id]:
            user = await guild.fetch_member(interaction.user.id)
            channel = self.check_new(interaction, user)
            staff = config(self.bot, guild).staff
            row = self.requests.submit(
                guild.id,
                user.id,
                alias,
                games,
                age=age,
                gender=gender,
                birthday=birthday,
                favorite=color or "",
            )
            try:
                message = await channel.send(
                    content=f"<@&{staff}> Yeni üyelik başvurusu",
                    allowed_mentions=discord.AllowedMentions(
                        everyone=False, users=False, roles=[discord.Object(id=staff)]
                    ),
                    embed=queue_card(guild, row),
                    view=Review(),
                )
                self.requests.link(row, message.id)
            except discord.HTTPException:
                logging.getLogger(__name__).warning("Başvuru #%s sadece kayıt masasında.", row.id)
        await interaction.edit_original_response(
            embed=panel(
                guild,
                f"📬  Başvurun alındı   /   #{row.id}",
                "Kayıt ekibi başvurunu inceleyecek. **Durumum** ile sonucu takip edebilirsin.",
                GREEN,
            ),
            view=None,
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
                f"Uygulamaya katıl ile <#{config(self.bot, guild).rules}> kurallarını kabul edersin.\n\n**Kayıt ekibinin notu**\n{clean(row.reason)}\n\nTekrar başvuru  ·  <t:{row.resolved + 300}:R>",
                RED,
            )
        else:
            embed = welcome(
                guild, config(self.bot, guild), self.bot.store.get(guild.id, "welcome_text")
            )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    async def show_review(self, i, row):
        staff_access(i.client, i.guild, i.user)
        async with self.registry.locks[row.guild, row.user]:
            view = Decision(self, i, self.requests.open(i.guild_id, row.id))
            await i.response.send_message(embed=view.card(), view=view, ephemeral=True)
            self.reviews.add(view)

    async def close_card(self, guild, row, label, target=None, actor=None):
        """Başvuru ayrıntılarını koruyarak sonuçlanmış kartı arşivle."""
        await asyncio.gather(
            *(
                v.close()
                for v in self.reviews
                if v.snapshot.guild == guild.id and v.snapshot.id == row.id
            )
        )
        self.bot.store.put(guild.id, f"request_color:{row.id}", None)
        if row.message:
            try:
                channel = private_channel(self.bot, guild, "review")
                if actor is None:
                    await channel.get_partial_message(row.message).edit(
                        content=None, embed=panel(guild, f"Başvuru #{row.id}", label), view=None
                    )
                    return
                target_name = getattr(
                    target, "display_name", getattr(target, "name", str(target.id))
                )
                actor_name = getattr(actor, "display_name", getattr(actor, "name", str(actor.id)))
                archived = detail(guild, row, target_name)
                archived.color = GREEN if label == "Onaylandı" else RED
                archived.add_field(name="📋  Sonuç", value=label, inline=False)
                archived.add_field(
                    name="🛡️  İşlemi yapan",
                    value=f"[{clean(actor_name)}](https://discord.com/users/{actor.id})",
                    inline=False,
                )
                archived.set_footer(text=f"{BOT_NAME}   /   Başvuru arşivi")
                await channel.get_partial_message(row.message).edit(
                    content=None, embed=archived, view=None
                )
            except (discord.HTTPException, Denied):
                logging.getLogger(__name__).warning(
                    "Arşiv başvuru kartı güncellenemedi: %s", row.id
                )

    async def resolve(self, interaction, number, approve, reason="", manual=None, *, expected=None):
        """Yetkili kararını başvuruya uygula."""
        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        target, row, text = await self.registry.decide(
            interaction, number, approve, reason, manual, expected=expected
        )
        choice = (
            (row.favorite or self.bot.store.get(guild.id, f"request_color:{row.id}"))
            if row
            else None
        )
        if row:
            await self.close_card(
                guild,
                row,
                "Onaylandı" if approve else "Reddedildi",
                target,
                getattr(interaction, "user", target),
            )
        feedback = []
        if approve and choice:
            try:
                await apply_color(self, guild, target.id, choice)
                await color_log(interaction, target.id, choice, "Kayıt rengi uygulandı")
            except (Denied, discord.HTTPException):
                feedback.append(
                    "Üyelik onaylandı. Renk uygulanamadı, üye /renk ile yeniden seçebilir."
                )
        if row:
            try:
                from services import welcome_center as wc

                if approve:
                    item = wc.settings(self.bot.store, guild.id, "approval")
                    if item["enabled"]:
                        await target.send(
                            **await wc.payload(self.bot.store, guild, target, "approval", item)
                        )
                else:
                    await target.send(
                        allowed_mentions=discord.AllowedMentions.none(),
                        embed=panel(
                            guild,
                            "📩  Başvurun hakkında",
                            f"{clean(reason)}\n\nBeş dakika sonra tekrar başvurabilirsin.",
                            RED,
                        ),
                    )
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
        await personal(interaction, embed=result, mode="followup", seconds=SUCCESS)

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
        await personal(
            interaction,
            f"✅ [Kayıt paneline git]({message.jump_url})",
            mode="followup",
            seconds=SUCCESS,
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
    old_guide = "Kayıt • Zorunlu: oyun adı ve kural onayı. İsteğe bağlı: oyunlar, platform ve isim rengi. Üye: /kayıt. İsim rengi: /renk. Yetkili: /kayıtlar → başvuruyu incele → onayla veya gerekçeyle geri gönder."
    guide = "Kayıt • Kuralları okuyup Uygulamaya katıl ile kabul et. Kullanıcı adı, yaş ve cinsiyet zorunlu. Durum için /kayıt, inceleme için /kayıtlar."
    topic = (channel.topic or "").replace(old_guide, "").strip()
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
