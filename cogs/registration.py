"""Üye başvuruları, kayıt formları ve inceleme kuyruğu."""

import asyncio
import logging
from contextlib import closing, suppress
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from io import BytesIO
from time import monotonic

import discord
from discord import app_commands as ac
from discord.ext import commands

from core.audit import audit_event, profile
from core.errors import error
from core.permissions import access, policy_allows
from core.screens import INFO, MENU, SETTINGS, SUCCESS, personal, screen_modal
from core.theme import ACCENT
from database.store import Denied
from services import club, color_access, member_facts, vip
from services.member_colors import (
    PALETTE,
    add_color,
    apply_color,
    custom_colors,
    drop_boost,
    keep_visible,
    lock_text,
    locks,
    name_preview,
    options,
    palette_png,
    unlocked,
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
from services.registration_cards import (
    GREEN,
    ORANGE,
    RED,
    clean,
    details_card,
    history_card,
    panel,
    progress,
    queue_card,
    result_card,
)

DEFAULT_DM = "{üye}, {sunucu} sunucusuna hoş geldin! Üye kanalları artık sana açık."


# Onaylanan üyeye gidecek özel mesajı kurucu şablonundan üretir. Komut ve renk ipucunu her zaman
# sonuna ekler.
# Kullandığı: services.registration_cards.clean.
def approval_message(store, guild, target):
    body = store.get(guild.id, "approval_dm") or DEFAULT_DM
    return (
        body.replace("{sunucu}", clean(guild.name)).replace("{üye}", clean(target.display_name))
        + "\n\n❓ Komutları keşfetmek için **/yardım**, isim rengin için **/renk** kullan."
    )


# Kayıt panelindeki kuralları ve başvuru adımlarını anlatan kartı hazırlar. Panel yayını ve
# önizleme aynı metni kullanır.
# Çağıran: Registration.status, Registration.publish, publish_panel, services.previews.signup.
# Kullandığı: services.registration_cards.panel.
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
        value=f"<#{cfg.rules}> kanalını oku. **Başvur** düğmesine bastığında sunucu kurallarını kabul etmiş olursun.",
        inline=False,
    )
    embed.add_field(
        name="📝  2. Kendini tanıt · Zorunlu",
        value="Kullanıcı adı, yaş ve cinsiyet",
        inline=False,
    )
    embed.add_field(
        name="🎨  Opsiyonel bilgiler",
        value="Oyunlarını listeden seçebilir, doğum tarihini yazabilirsin. Doğum günün onaydan sonra takvime eklenir ve o gün kutlanırsın.\nİkinci sayfada isim rengini seçersin. Onaydan sonra **/renk** ile değiştirebilirsin.",
        inline=False,
    )
    embed.add_field(
        name="📬  3. Başvurunu takip et",
        value="Onaylandığında Üye rolün açılır. Sonucu **Durumum** düğmesinden veya **/kayıt** ile görebilirsin.",
        inline=False,
    )
    return embed


# Düzeltme istenen üyeye gidecek özel mesaj kartını hazırlar.
# Çağıran: Registration.notify_correction, services.previews.correction.
# Kullandığı: services.registration_cards.panel, services.registration_cards.clean.
def correction_card(guild, text):
    """Düzeltme isteğinde üyeye özel mesajla giden kart."""
    return panel(
        guild,
        "🟠  Başvurunda düzeltme gerekiyor",
        f"{clean(text)}\n\nSunucuda **/kayıt** veya **Durumum** ile bilgilerini güncelle.",
        ORANGE,
    )


# Reddedilen üyeye nedeni ve yeniden başvuru zamanını bildiren kartı hazırlar.
# Çağıran: Registration.resolve, services.previews.rejection.
# Kullandığı: services.registration_cards.panel, services.registration_cards.clean.
def rejection_card(guild, reason):
    """Reddedilen üyeye özel mesajla giden kart."""
    return panel(
        guild,
        "📩  Başvurun hakkında",
        f"{clean(reason)}\n\nBeş dakika sonra tekrar başvurabilirsin.",
        RED,
    )


# Yetkilinin inceleyeceği başvuru kartını form yanıtlarından üretir. Üye metinlerini Discord
# biçimlendirmesine karşı temizler.
# Çağıran: Decision.card.
# Kullandığı: services.registration_cards.clean, services.registration_cards.panel,
# ColorPicker.favorite.
def detail(guild, row, member_name=None):
    """Açık başvurunun form yanıtlarını yalnızca yetkili ekranı için hazırla."""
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


# Kayıt ayarlarının tamam olduğunu doğrulayıp Registration bileşenini verir.
# Çağıran: ColorForm.on_submit, Entry.apply, Entry.status, Withdraw.withdraw ve 7 yer daha.
# Kullandığı: services.registration.config.
def module(interaction):
    """Kayıt modülünün erişilebilir olduğunu doğrula."""
    config(interaction.client, interaction.guild)
    return interaction.client.get_cog("Registration")


# Kayıt ekranlarının ortak temelidir, düğme hatalarını kullanıcıya gösterir.
# Kullanan: modül düzeyi.
# Temel sınıf: discord.ui.View.
class View(discord.ui.View):
    # Etkileşim hatasını ortak error yanıtına çevirir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, interaction, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(interaction, exc)


# Kayıt formlarının ortak temelidir, gönderim hatalarını tek yerde karşılar.
# Kullanan: modül düzeyi, cogs.registration_setup (modül düzeyi).
# Temel sınıf: discord.ui.Modal.
class Form(discord.ui.Modal):
    # Form hatasını kişisel yanıta çevirir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, interaction, exc):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(interaction, exc)


# Üyenin şimdiki rengini bulup ColorPicker ekranını açar. Komut ve panel düğmesi aynı ekranı
# kullanır.
# Çağıran: cogs.automation.Roles.color, QuickStart.color, Registration.color,
# core.help_panel.HelpView.palette.
# Kullandığı: core.permissions.policy_allows, database.store.Denied,
# services.member_colors.custom_colors, ColorPicker, ColorPicker.render.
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


# Palete renk eklemeyi yalnızca sunucu sahibine bırakır. Form açılırken ve gönderilirken
# denetlenir.
# Çağıran: SaveColor.on_submit, ColorPicker.create.
# Kullandığı: core.permissions.policy_allows, database.store.Denied.
def owner_check(i):
    if not policy_allows(i, "renk") or i.user.id != i.guild.owner_id:
        raise Denied("Yalnızca sunucu sahibi renk ekleyebilir.")


# Renkleri yirmi dörtlü sayfaya ayırır. Menüdeki son yer Varsayılan seçeneğine kalır.
# Çağıran: ColorPicker.render, Decision.refresh.
def palette_page(extra, page, favorites=None):
    # Her sayfada Varsayılan seçeneği için bir yer bırak.
    items = [(n, v) for n, v in (extra | PALETTE).items() if favorites is None or n in favorites]
    if extra:
        items.sort(key=lambda pair: pair[0].casefold())
    return dict(items[page * 24 : page * 24 + 24]), len(items)


# Başvuru formu için en çok yirmi beş renk seçer. Kurucunun renklerine öncelik verir ve üyenin eski
# seçimini listede tutar.
# Çağıran: ColorForm.
def form_colors(extra, chosen=None, limit=25, hidden=()):
    """Başvuru formu için tek liste: sunucunun özel renkleri önce, kalan yer paletten."""
    every = {n: v for n, v in (extra | PALETTE).items() if n not in hidden}
    if len(every) <= limit:
        return dict(sorted(every.items(), key=lambda pair: pair[0].casefold()))
    picked = dict([(n, v) for n, v in every.items() if n in extra][:limit])
    if chosen in every and chosen not in picked:
        picked[chosen] = every[chosen]
    for name, value in every.items():
        if len(picked) >= limit:
            break
        picked.setdefault(name, value)
    return dict(list(picked.items())[:limit])


# Renk değişikliğini eski ve yeni renkle log kanalına yazar.
# Çağıran: SaveColor.on_submit, ColorPicker.apply, Registration.resolve.
# Kullandığı: services.member_colors.custom_colors, core.audit.profile, core.audit.audit_event.
async def color_log(i, uid, name, title, previous=None):
    rgb = (PALETTE | custom_colors(i.client.store, i.guild_id)).get(name)
    rows = [("Üye", profile(uid))]
    if previous:
        rows.append(("Önceki renk", previous))
    rows.append(("Renk", f"**{name}** · `#{rgb:06X}`" if rgb else name))
    await audit_event(
        i.client, i.guild, "", "color", actor_id=i.user.id, title=title, color=rgb, fields=rows
    )


# Kurucunun palete ad ve HEX koduyla renk eklediği formdur.
# Kullanan: ColorPicker.create.
# Temel sınıf: Form.
class SaveColor(Form, title="Palete renk ekle"):
    # Renk alanlarını kurar ve yenilenecek palet ekranını saklar.
    def __init__(self, picker):
        super().__init__()
        self.picker = picker
        self.name_input = discord.ui.TextInput(max_length=16, placeholder="Örneğin Kobalt")
        self.code = discord.ui.TextInput(placeholder="#5588FF", min_length=6, max_length=7)
        self.add_item(discord.ui.Label(text="Renk adı", component=self.name_input))
        self.add_item(discord.ui.Label(text="HEX kodu", component=self.code))

    # Rengi add_color ile kaydeder, paleti yeni rengin sayfasında açar ve loglar.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: owner_check, services.member_colors.add_color,
    # services.member_colors.custom_colors, ColorPicker.render, core.screens.personal ve 1 yer
    # daha.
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


# Menünün sonundaki sıfırlama seçeneği. Renk kalkınca statü veya market rolünün rengi görünür.
# Çağıran: ColorPicker.render, ColorPicker.
def reset_option():
    return discord.SelectOption(
        label="Varsayılan", description="Rolümün rengini kullan", emoji="⚪"
    )


# Üyenin renk önizlediği, favorilediği ve uyguladığı kişisel ekrandır.
# Kullanan: show_palette.
# Temel sınıf: View.
class ColorPicker(View):
    # Şimdiki rengin sayfasını açar. Renk ekleme düğmelerini yalnızca kurucuya gösterir.
    # Kullandığı: ColorPicker.switch, ColorPicker.create.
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

    # Seçime, sayfaya ve favorilere göre kartı ve görseli yeniler. Üstteki rol rengi gizliyorsa
    # hangi rol olduğunu açıklar.
    # Çağıran: show_palette, SaveColor.on_submit, ColorPicker.choose, ColorPicker.apply ve 3 yer
    # daha.
    # Kullandığı: palette_page, ColorPicker.favorite_list, ColorPicker.favorite, ColorPicker.apply,
    # ColorPicker.switch ve 6 yer daha.
    async def render(self, i, initial=False, updated=False, blocker=None):
        store = i.client.store
        key = f"favorite_colors:{i.user.id}"
        favorites = set((store.get(i.guild_id, key) or "").split("|"))
        colors, total = palette_page(self.extra, self.page, favorites if self.favorites else None)
        self.favorite_list.label = "Tüm renkler" if self.favorites else "Favoriler"
        self.favorite.label = "Favoriden çıkar" if self.pending in favorites else "Favoriye ekle"
        self.favorite.disabled = self.pending in (None, "Varsayılan")
        self.switch.label = "← Önceki" if self.page else "Sonraki →"
        self.switch.disabled = total <= 24
        rules = locks(store, i.guild_id)
        rule = rules.get(self.pending) if self.pending != self.current else None
        closed = bool(rule) and not unlocked(i.client, i.guild, i.user, rule)
        allowed = color_access.eligible(i.client, i.guild, i.user)
        self.apply.disabled = (
            self.pending is None or closed or (not allowed and self.pending != "Varsayılan")
        )
        choices = options(colors, rules)
        self.choose.options = choices + [reset_option()]
        for option in self.choose.options:
            option.default = option.value == (self.pending or self.current)
        title = f"Önizleme · {self.pending}" if self.pending else "🎨  İsim rengin"
        if updated:
            title = "⚠️  Renk seçildi ama görünmüyor" if blocker else "✅  Renk tercihi güncellendi"
        card = panel(
            i.guild,
            title,
            "Önce rengi seç, ardından **Uygula** düğmesine bas. **Varsayılan** seçersen rolünün rengi görünür.",
            (PALETTE | self.extra).get(self.pending or self.current, ACCENT),
        )
        card.add_field(name="Seçili renk", value=self.current)
        card.add_field(
            name="Favoriler" if self.favorites else "Renk paleti",
            value=f"{total} renk · Sayfa {self.page + 1}/{max(1, (total + 23) // 24)}",
        )
        card.set_footer(text="Hasan Basri  •  İsim renkleri")
        if not allowed:
            card.add_field(
                name="🔒 Renk seçemezsin",
                value=color_access.text(color_access.access(store, i.guild_id))
                + " İsminde rolünün rengi görünür.",
                inline=False,
            )
        elif closed:
            card.add_field(name="🔒 Bu renk kilitli", value=lock_text(rule), inline=False)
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

    # Seçilen rengi önizlemeye alır, rolünü henüz değiştirmez.
    # Çağıran: menüden seçim, ColorPicker.render.
    # Kullandığı: core.permissions.policy_allows, database.store.Denied, ColorPicker.render.
    @discord.ui.select(
        placeholder="İsim rengini değiştir",
        options=[*options(), reset_option()],
    )
    async def choose(self, i, select):
        if not policy_allows(i, "renk"):
            raise Denied("Renk seçimi iznin değişti.")
        self.pending = select.values[0]
        await i.response.defer()
        await self.render(i)

    # Paleti yalnızca açan üyeye ve renk komutunun izinli olduğu kanalda kullandırır.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: cogs.safety.Safety.origin, core.permissions.policy_allows.
    async def interaction_check(self, i):
        if self.origin is None or self.origin.user.id != i.user.id:
            return False
        if not policy_allows(i, "renk"):
            raise Denied("Bu kanalda renk seçimi kullanılamıyor.")
        return True

    # Renk rolünü verir ve Discord'dan yeniden okuyarak doğrular. Rengi üstte başka rol
    # belirliyorsa üyeyi uyarır.
    # Çağıran: düğmeye basılması, ColorPicker.render.
    # Kullandığı: database.store.Denied, services.member_colors.custom_colors,
    # services.member_colors.apply_color, ColorPicker.render, color_log.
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

    # Seçili rengi favorilere ekler veya çıkarır. Favori sayısını tek menü sayfasıyla sınırlar.
    # Çağıran: düğmeye basılması, detail, ColorPicker.render, Decision.refresh ve 4 yer daha.
    # Kullandığı: database.store.Denied, ColorPicker.render.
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

    # Bütün renkler ile favoriler arasında geçiş yapar.
    # Çağıran: düğmeye basılması, ColorPicker.render.
    # Kullandığı: ColorPicker.render.
    @discord.ui.button(emoji="⭐", label="Favoriler", row=1)
    async def favorite_list(self, i, button):
        self.page = 0
        self.favorites = not self.favorites
        self.pending = None
        await i.response.defer()
        await self.render(i)

    # Palet sayfasını değiştirir ve bekleyen seçimi temizler.
    # Çağıran: düğmeye basılması, ColorPicker, ColorPicker.render.
    # Kullandığı: core.permissions.policy_allows, database.store.Denied, ColorPicker.render.
    @discord.ui.button(emoji="▶️", label="Sonraki", row=1)
    async def switch(self, i, button):
        if not policy_allows(i, "renk"):
            raise Denied("Renk seçimi iznin değişti.")
        await i.response.defer()
        self.pending = None
        self.favorites = False
        self.page = 1 - self.page
        await self.render(i)

    # Kurucuya palete renk ekleme formunu açar.
    # Çağıran: düğmeye basılması, ColorPicker.
    # Kullandığı: owner_check, core.screens.screen_modal, SaveColor.
    @discord.ui.button(label="Renk ekle", emoji="🎨", row=1, style=discord.ButtonStyle.primary)
    async def create(self, i, button):
        owner_check(i)
        await i.response.send_modal(screen_modal(self, SaveColor(self)))


# Kullanıcı adı, yaş ve doğum tarihini doğrular. Yaş ile tarih çelişiyorsa başvuru gönderilmeden
# düzeltme ister.
# Çağıran: ApplicationForm.on_submit, EditApplication.on_submit.
# Kullandığı: database.store.Denied.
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


# Başvurunun kişisel bilgi ve oyun seçimi sayfasıdır.
# Kullanan: ApplicationForm.on_submit, ApplicationPreview.edit, Entry.apply, modül düzeyi.
# Temel sınıf: Form.
class ApplicationForm(Form, title="Üyelik başvurusu · 1/2"):
    alias = discord.ui.Label(
        text="İsim (kullanıcı adı)", component=discord.ui.TextInput(min_length=2, max_length=32)
    )
    age = discord.ui.Label(
        text="Yaş",
        description="Yaş, cinsiyet ve oyunlarını sunucu sahibi görür. İstatistikte kullanılır, /profil ile silinir.",
        component=discord.ui.TextInput(max_length=3, placeholder="Örn. 24"),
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
            options=[discord.SelectOption(label=x) for x in club.GAMES],
        ),
    )
    birthday = discord.ui.Label(
        text="Doğum tarihi",
        description="İsteğe bağlı. Onaydan sonra gün ve ay doğum günü takvimine eklenir.",
        component=discord.ui.TextInput(required=False, max_length=10, placeholder="GG.AA.YYYY"),
    )

    # Eski yanıtları ve geldiği ekranı saklar. Düzeltme sırasında yeni mesaj açmak yerine aynı
    # ekran yenilenir.
    # Kullandığı: ApplicationForm.fill.
    def __init__(self, *, answers=None, source=None, color=None, timeout=600):
        """Yanıtlarla doldurulmuş form, geldiği ekranı (source) yeniler, yeni mesaj açmaz."""
        super().__init__(timeout=timeout)
        self.source, self.color = source, color
        if answers:
            self.fill(answers)

    # Daha önce yazılan yanıtları form alanlarına yerleştirir. Üye tek hata için bütün formu
    # yeniden doldurmaz.
    # Çağıran: ApplicationForm.
    def fill(self, answers):
        """Önceki yanıtları forma yaz."""
        self.alias.component.default = answers["alias"]
        self.age.component.default = str(answers["age"] or "")
        self.birthday.component.default = answers["birthday"] or ""
        for opt in self.games.component.options:
            opt.default = opt.value in answers["games"].split(", ")
        for opt in self.gender.component.options:
            opt.default = opt.value == answers["gender"]

    # Form alanlarını tek sözlükte toplar, doğrulamayı on_submit yapar.
    # Çağıran: ApplicationForm.on_submit, EditApplication.on_submit.
    def answers(self):
        """Gönderilen yanıtları doğrulamadan oku."""
        return {
            "alias": self.alias.component.value,
            "age": self.age.component.value.strip(),
            "gender": self.gender.component.values[0],
            "games": ", ".join(self.games.component.values),
            "birthday": self.birthday.component.value.strip(),
        }

    # Bilgiler geçerliyse ikinci adım önizlemesini, hatalıysa dolu düzeltme ekranını gösterir.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: ApplicationForm.answers, validate_profile, database.store.Denied, RetryForm,
    # retry_card ve 1 yer daha.
    async def on_submit(self, interaction):
        answers = self.answers()
        try:
            answers["alias"], answers["age"] = validate_profile(
                answers["alias"], answers["age"], answers["birthday"]
            )
        except Denied as exc:
            view = RetryForm(
                interaction,
                lambda i, source: ApplicationForm(answers=answers, source=source, color=self.color),
            )
            card = retry_card(interaction.guild, exc)
        else:
            view = ApplicationPreview(interaction, **answers)
            view.color = self.color
            card = view.card()
        if self.source:
            await interaction.response.edit_message(embed=card, view=view)
            # Eski ekranın süresi dolunca yeni ekranın üzerine yazmasın.
            self.source.stop()
        else:
            await interaction.response.send_message(embed=card, view=view, ephemeral=True)


# Hatanın nedenini ve yazılanların korunduğunu söyleyen kartı hazırlar.
# Çağıran: ApplicationForm.on_submit, EditApplication.on_submit.
# Kullandığı: services.registration_cards.panel.
def retry_card(guild, problem):
    return panel(
        guild,
        "✏️  Bir bilgiyi düzeltmen gerekiyor",
        f"{problem}\n\nYazdıkların duruyor. **Düzelt** ile formu dolu olarak aç.",
        ORANGE,
    )


# Hatalı formu eski yanıtlarla yeniden açan tek düğmeli ekrandır.
# Kullanan: ApplicationForm.on_submit, EditApplication.on_submit.
# Temel sınıf: View.
class RetryForm(View):
    """Hatalı formu üyenin yazdıklarıyla yeniden açar."""

    # Başvuruyu açan etkileşimi ve formu yeniden kuracak işlevi saklar.
    def __init__(self, i, build, command="kayıt"):
        super().__init__(timeout=840)
        self.origin, self.build, self.command = i, build, command

    # Düzeltme düğmesini yalnızca formu dolduran üyeye açar.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: cogs.safety.Safety.origin.
    async def interaction_check(self, i):
        return i.user.id == self.origin.user.id

    # Süre dolunca ekrandaki düğmeyi kaldırır ve yeniden başlama yolunu yazar.
    # Çağıran: süre dolunca discord.py.
    # Kullandığı: cogs.safety.Safety.origin.
    async def on_timeout(self):
        with suppress(discord.HTTPException):
            await self.origin.edit_original_response(
                content=f"Formun süresi doldu. **/{self.command}** ile yeniden aç.",
                embed=None,
                view=None,
            )

    # Saklanan yanıtlarla dolu formu açar.
    # Çağıran: düğmeye basılması.
    @discord.ui.button(label="Düzelt", emoji="✏️", style=discord.ButtonStyle.primary)
    async def fix(self, i, button):
        await i.response.send_modal(self.build(i, self))


# Birinci sayfanın özetini gösterip üyeyi ikinci sayfaya geçirir.
# Kullanan: ApplicationForm.on_submit.
# Temel sınıf: View.
class ApplicationPreview(View):
    """Birinci sayfanın özeti. Discord, modal yanıtında ikinci modal açmaya izin vermez.

    Bu yüzden ikinci sayfa tek bir Devam et düğmesiyle açılır.
    """

    # Doğrulanmış yanıtları gönderim adımına kadar bellekte tutar.
    def __init__(self, i, alias, age, gender, games, birthday):
        super().__init__(timeout=900)
        self.preview_interaction = i
        self.uid = i.user.id
        self.guild = i.guild
        self.store = i.client.store
        self.data = {
            "alias": alias,
            "age": age,
            "gender": gender,
            "games": games,
            "birthday": birthday,
        }
        self.color = None
        # Yeni üye renk seçme koşulunu henüz karşılayamaz, ikinci sayfa açılmaz.
        self.direct = bool(color_access.access(self.store, self.guild.id))
        if self.direct:
            self.next_step.label, self.next_step.emoji = "Başvuruyu gönder", "📨"

    # Onaydan sonra üyeye verilecek takma adı sunucu şablonuyla önizler.
    # Çağıran: ApplicationPreview.card.
    # Kullandığı: services.registration.registration_nick, services.registration.nick_template.
    def nickname(self):
        d = self.data
        return registration_nick(nick_template(self.store, self.guild.id), d["alias"], d["age"])

    # Yanıtları ve onay sonrası görünecek adı kontrol kartında toplar.
    # Kullandığı: services.registration_cards.panel, services.registration_cards.clean,
    # ApplicationPreview.nickname.
    def card(self):
        d = self.data
        embed = panel(
            self.guild,
            "📝  Başvurunu kontrol et" if self.direct else "📝  Başvurun · 1/2 tamamlandı",
            (
                "Bilgilerin doğruysa **Başvuruyu gönder** düğmesine bas."
                if self.direct
                else "Bilgilerini kontrol et. **Devam et** ile ikinci sayfada isim rengini seç ve başvurunu gönder."
            )
            + "\nOnaydan sonra sunucudaki takma adını diğer üyeler de görebilir.",
        )
        embed.add_field(
            name="🏷️ Onay sonrası görünen ad", value=clean(self.nickname()), inline=False
        )
        embed.add_field(name="Kullanıcı adı", value=clean(d["alias"]))
        embed.add_field(name="Yaş", value=str(d["age"]))
        embed.add_field(name="Cinsiyet", value=d["gender"])
        embed.add_field(name="Oyunlar", value=d["games"] or "—", inline=False)
        embed.add_field(name="Doğum tarihi", value=d["birthday"] or "—")
        return embed

    # Süre dolunca yarım başvuruyu kapatır ve formun yeniden açılmasını ister.
    # Çağıran: süre dolunca discord.py.
    async def on_timeout(self):
        try:
            await self.preview_interaction.edit_original_response(
                content="Başvuru süresi doldu. Lütfen kayıt formunu yeniden aç.",
                embed=None,
                view=None,
            )
        except discord.HTTPException:
            pass

    # Önizlemeyi yalnızca başvuruyu dolduran üyeye açar.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: database.store.Denied.
    async def interaction_check(self, i):
        if i.user.id != self.uid or i.guild_id != self.guild.id:
            raise Denied("Bu başvuru sana ait değil.")
        return True

    # Renk seçimi ve gönderme adımı olan ColorForm ekranını açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: ColorForm.
    @discord.ui.button(
        label="Devam et · Renk seç (2/2)", emoji="🎨", style=discord.ButtonStyle.primary
    )
    async def next_step(self, i, button):
        if not self.direct:
            return await i.response.send_modal(ColorForm(self))
        await i.response.defer()
        await module(i).submit(i, color=None, **self.data)
        self.stop()

    # Birinci sayfayı yazılan yanıtlarla yeniden açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: ApplicationForm.
    @discord.ui.button(label="Bilgileri düzelt", emoji="✏️")
    async def edit(self, i, button):
        await i.response.send_modal(
            ApplicationForm(answers=self.data, source=self, color=self.color)
        )

    # Başvuru kaydı oluşturmadan ekranı kapatır.
    # Çağıran: düğmeye basılması.
    @discord.ui.button(label="Vazgeç")
    async def cancel(self, i, button):
        self.stop()
        await i.response.edit_message(content="Başvuru gönderilmedi.", embed=None, view=None)


# Başvurunun isteğe bağlı renk seçimi ve gönderme sayfasıdır.
# Kullanan: ApplicationPreview.next_step.
# Temel sınıf: Form.
class ColorForm(Form, title="Üyelik başvurusu · 2/2"):
    # Güncel paletten seçenekleri kurar ve önceki renk seçimini işaretler.
    # Kullandığı: services.member_colors.custom_colors, services.registration_cards.clean,
    # form_colors, services.member_colors.options.
    def __init__(self, preview):
        super().__init__(timeout=600)
        self.preview = preview
        extra = custom_colors(preview.store, preview.guild.id)
        self.add_item(
            discord.ui.TextDisplay(
                f"🏷️ Onay sonrası görünen adın: **{clean(preview.nickname())}**\n"
                "Renk seçmeden de gönderebilirsin. Onaydan sonra **/renk** ile değiştirebilirsin."
            )
        )
        # Yeni üye kilitli renklerin koşulunu henüz karşılayamaz.
        rules = locks(preview.store, preview.guild.id)
        colors = form_colors(extra, preview.color, hidden=rules)
        # Discord boş menüyü reddeder. Bütün renkler kilitliyse yine de göster.
        colors = colors or form_colors(extra, preview.color)
        choices = options(colors)
        for opt in choices:
            opt.default = opt.label == preview.color
        hidden = len(extra | PALETTE) - len(colors)
        self.picker = discord.ui.Label(
            text="İsim rengi",
            description="İsteğe bağlı"
            + (f" · {hidden} renk daha /renk ile seçilebilir" if hidden > 0 else ""),
            component=discord.ui.Select(
                required=False, min_values=0, max_values=1, options=choices
            ),
        )
        self.add_item(self.picker)

    # Rengin hâlâ palette olduğunu doğrular ve bütün yanıtları Registration.submit işlevine verir.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: services.member_colors.custom_colors, database.store.Denied, module.
    async def on_submit(self, i):
        values = self.picker.component.values
        color = values[0] if values else None
        if color and color not in (PALETTE | custom_colors(i.client.store, i.guild_id)):
            raise Denied("Renk kaldırıldı. Devam et ile ikinci sayfayı yeniden aç.")
        self.preview.color = color
        await i.response.defer()
        await module(i).submit(i, color=color, **self.preview.data)
        self.preview.stop()


# Kayıt panelindeki başvuru, durum ve kurallar düğmelerini taşır.
# Kullanan: Registration, Registration.status, Registration.publish, publish_panel.
# Temel sınıf: View.
class Entry(View):
    # Yeni panelde kurallara doğrudan bağlantı koyar, eski mesajlar için kalıcı düğmeyi de tanır.
    # Kullandığı: Entry.rules.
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

    # Üyenin başvurabildiğini denetleyip formu açar. Engel varsa form doldurulmadan söylenir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: module, Registration.check_new, ApplicationForm.
    @discord.ui.button(
        label="Başvur",
        emoji="📝",
        custom_id="registration:apply",
        style=discord.ButtonStyle.primary,
    )
    async def apply(self, interaction, button):
        """Yeni başvuru formunu aç."""
        cog = module(interaction)
        try:
            cog.check_new(interaction, interaction.user)
        except Denied as exc:
            # Discord üç saniyede yanıt bekler. Önce üyeye söyle, sonra logla.
            await error(interaction, exc)
            return await cog.log_blocked(interaction.guild, interaction.user, exc)
        await interaction.response.send_modal(ApplicationForm())

    # Üyenin güncel başvuru durumunu Registration.status ile açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: module.
    @discord.ui.button(label="Durumum", emoji="📬", custom_id="registration:status")
    async def status(self, interaction, button):
        """Başvuru durumunu göster."""
        await module(interaction).status(interaction)

    # Eski panel düğmesinden kurallar kanalının bağlantısını verir.
    # Çağıran: düğmeye basılması, Entry.
    # Kullandığı: services.registration.config.
    @discord.ui.button(label="Kurallar", emoji="📖", custom_id="registration:rules")
    async def rules(self, interaction, button):
        """Üyeyi kurallara yönlendir."""
        cfg = config(interaction.client, interaction.guild)
        await interaction.response.send_message(
            f"📖 Sunucu kuralları • <#{cfg.rules}>", ephemeral=True
        )


# Bekleyen başvuruyu geri çekme düğmesidir.
# Kullanan: modül düzeyi, Registration.status.
# Temel sınıf: View.
class Withdraw(View):
    # Düğmeyi tek başvuru numarasına bağlar.
    # origin, süre dolunca düğmeleri kaldırmak için ekranı açan etkileşimdir.
    def __init__(self, number, origin=None):
        """Geri çekme düğmesini tek bir başvuruyla sınırla."""
        super().__init__(timeout=840)
        self.number, self.origin = number, origin

    # Yanıt vermeyen düğme bırakmamak için kartı koruyup düğmeleri kaldırır.
    # Çağıran: süre dolunca discord.py.
    async def on_timeout(self):
        if self.origin:
            with suppress(discord.HTTPException):
                await self.origin.edit_original_response(
                    content="Ekranın süresi doldu. **/kayıt** ile yeniden aç.", view=None
                )

    # Başvurunun sahibini kilit içinde doğrulayıp kaydı kapatır ve yetkili kartını günceller.
    # Çağıran: düğmeye basılması.
    # Kullandığı: module, database.store.Denied, services.registration_cards.panel,
    # Registration.close_card.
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
        self.stop()
        await interaction.response.edit_message(
            embed=panel(
                guild, "↩️  Başvurun geri çekildi", "Beş dakika sonra tekrar başvurabilirsin."
            ),
            view=None,
        )
        await cog.close_card(guild, row, interaction.user)


# Düzeltme istenen üyenin yanıtlarını değiştirme veya başvurusunu çekme ekranıdır.
# Kullanan: EditApplication.on_submit, Registration.status.
# Temel sınıf: Withdraw.
class Correction(Withdraw):
    """Düzeltme istenen üyenin kendi yanıtlarını güncellemesini sağlar."""

    # Başvurunun görüldüğü sürümü saklar. Sonraki değişiklikler bununla karşılaştırılır.
    def __init__(self, cog, row, origin=None):
        super().__init__(row.id, origin)
        self.cog, self.snapshot = cog, row

    # Başvuru bilgileriyle dolu düzeltme formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Correction.form.
    @discord.ui.button(label="Bilgilerimi düzelt", emoji="✏️", style=discord.ButtonStyle.primary)
    async def correct(self, i, button):
        """Mevcut yanıtlarla doldurulmuş formu aç."""
        await i.response.send_modal(self.form(i))

    # Başvurunun hâlâ açık ve üyeye ait olduğunu doğrulayıp düzenleme formunu hazırlar.
    # Çağıran: Correction.correct.
    # Kullandığı: database.store.Denied, EditApplication.
    def form(self, i, answers=None, source=None):
        """Güncel başvuruyu doğrula, formu kayıtlı veya son yazılan yanıtlarla doldur."""
        row = self.cog.requests.open(i.guild_id, self.number)
        if row.user != i.user.id:
            raise Denied("Bu başvuru sana ait değil.")
        self.snapshot = row
        form = EditApplication(self, answers=answers, source=source)
        form.title = "Başvurunu düzelt"
        form.games.text = "Oynadığın oyunlar"
        return form

    # Üyenin yeni yanıtlarını kaydeder ve yetkili kartını yeniler. Eski ekran sonradan yapılan
    # düzenlemenin üzerine yazamaz.
    # Kullandığı: database.store.Denied, database.registration.Applications.revise,
    # services.registration_cards.panel, Registration.refresh_card.
    async def save(self, i, previous, **changes):
        if i.guild_id != previous.guild or i.user.id != previous.user:
            raise Denied("Bu başvuru sana ait değil.")
        async with self.cog.registry.locks[previous.guild, previous.user]:
            row = self.cog.requests.revise(previous, replace(previous, **changes), i.user.id)
            await i.response.edit_message(
                embed=panel(
                    i.guild,
                    f"📬  Düzeltmen alındı   /   #{row.id}",
                    "Kayıt ekibi başvurunu yeniden inceleyecek.",
                    GREEN,
                ),
                view=None,
            )
            await self.cog.refresh_card(i.guild, row)
        self.stop()


# Sonuçlanan başvuru kartının ayrıntı ve geçmiş düğmelerini taşır.
# Kullanan: Registration, Registration.archive_card.
# Temel sınıf: View.
class ResultCard(View):
    """Sonuç kartının yeniden başlatma sonrasında da çalışan düğmeleri."""

    # Kalıcı düğmeleri kurar, üye biliniyorsa profil bağlantısını ekler.
    def __init__(self, user=None):
        super().__init__(timeout=None)
        if user:
            self.add_item(
                discord.ui.Button(
                    label="Üye profili", emoji="👤", url=f"https://discord.com/users/{user}"
                )
            )

    # Düğmeye her basıldığında kayıt yetkisini denetler ve arşiv bilgisini getirir. Kart sonradan
    # yetkisini yitiren kişiye açılmaz.
    # Çağıran: ResultCard.details, ResultCard.history.
    # Kullandığı: module, services.registration.staff_access,
    # database.registration.Applications.archive.
    def load(self, i):
        """Yetkiyi her basışta yeniden denetle, ardından kaydı oku."""
        cog = module(i)
        staff_access(i.client, i.guild, i.user)
        row = cog.requests.from_message(i.guild_id, i.message.id, archived=True)
        return row, cog.requests.archive(row), cog.requests.events(row)

    # Başvurunun arşiv ayrıntılarını yalnızca soran yetkiliye gösterir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: ResultCard.load, services.registration_cards.details_card.
    @discord.ui.button(label="Başvuru detayları", emoji="📋", custom_id="registration:details")
    async def details(self, i, button):
        """Arşivlenen işlem bilgilerini göster."""
        row, archive, events = self.load(i)
        await i.response.send_message(
            embed=details_card(i.guild, row, archive, events), ephemeral=True
        )

    # Başvurunun üstlenme, not ve karar adımlarını sırayla gösterir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: ResultCard.load, services.registration_cards.history_card.
    @discord.ui.button(label="İşlem geçmişi", emoji="🕒", custom_id="registration:history")
    async def history(self, i, button):
        """Başvurunun adımlarını sırayla göster."""
        row, _, events = self.load(i)
        await i.response.send_message(embed=history_card(i.guild, row, events), ephemeral=True)


# Bekleyen başvuru kartındaki kalıcı inceleme düğmesidir.
# Kullanan: Registration, Registration.submit, Registration.refresh_card.
# Temel sınıf: View.
class Review(View):
    # Görünümü süresiz kurar, yeniden başlatmadan önceki kartlar da açılır.
    def __init__(self):
        """Yeniden başlatma sonrasında da çalışan inceleme düğmesini kur."""
        super().__init__(timeout=None)

    # Yetkiyi ve mesajın başvurusunu doğrulayıp karar ekranını açar.
    # Çağıran: düğmeye basılması, StaffText.on_submit, EditApplication.on_submit.
    # Kullandığı: module, services.registration.staff_access, Registration.show_review.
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


# Başvuru reddedilirken üyeye gidecek nedeni alan formdur.
# Kullanan: Decision.reject.
# Temel sınıf: Form.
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

    # Başvuru numarasını ve yetkilinin gördüğü sürümü saklar.
    def __init__(self, number, expected=None):
        """Ret gerekçesini ilgili başvuru numarasına bağla."""
        self.expected = expected
        super().__init__(timeout=300)
        self.number = number

    # Red kararını nedeniyle Registration.resolve işlevine iletir.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: module.
    async def on_submit(self, interaction):
        """Karar gerekçesini kaydetmek üzere ilet."""
        await module(interaction).resolve(
            interaction,
            self.number,
            False,
            self.reason.component.value.strip(),
            expected=self.expected,
        )


# Yetkili notu veya düzeltme isteği yazmak için kullanılan tek alanlı formdur.
# Kullanan: Decision.correction, Decision.note.
# Temel sınıf: Form.
class StaffText(Form):
    """Yetkili notu ve düzeltme isteği için tek alanlı form."""

    # Alanı istenen başlık, sınır ve varsa eski notla kurar.
    def __init__(self, view, event, title, label, *, default=None, limit=500):
        super().__init__(title=title, timeout=300)
        self.review, self.event = view, event
        self.text = discord.ui.TextInput(
            style=discord.TextStyle.paragraph, min_length=3, max_length=limit, default=default
        )
        self.add_item(discord.ui.Label(text=label, component=self.text))

    # Metni doğrulayıp Decision.step ile başvuru geçmişine yazar.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: database.store.Denied, Review.review.
    async def on_submit(self, i):
        text = self.text.value.strip()
        if len(text) < 3:
            raise Denied("En az üç karakter yaz.")
        await self.review.step(i, self.event, text)


# Başvuru bilgilerini üyenin veya yetkilinin düzenlediği formdur.
# Kullanan: Correction.form, Decision.edit_form.
# Temel sınıf: ApplicationForm.
class EditApplication(ApplicationForm, title="Başvuru bilgilerini düzenle"):
    # Alanları mevcut kayıttan ya da son yazılan yanıtlardan doldurur.
    def __init__(self, view, *, answers=None, source=None):
        self.review = view
        self.snapshot = row = view.snapshot
        super().__init__(
            answers=answers
            or {key: getattr(row, key) for key in ("alias", "age", "gender", "games", "birthday")},
            source=source,
        )
        self.games.text = "Üyenin oynadığı oyunlar"

    # Yanıtları doğrulayıp açan ekranın save işlevine verir. Üyenin hatalı yazdıkları düzeltme
    # ekranında korunur.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: ApplicationForm.answers, validate_profile, database.store.Denied, Review.review,
    # Correction ve 2 yer daha.
    async def on_submit(self, i):
        answers = self.answers()
        try:
            answers["alias"], answers["age"] = validate_profile(
                answers["alias"], answers["age"], answers["birthday"]
            )
        except Denied as exc:
            if not isinstance(self.review, Correction):
                raise
            view = RetryForm(i, lambda i, source: self.review.form(i, answers, source))
            await i.response.edit_message(embed=retry_card(i.guild, exc), view=view)
            # Eski ekranın sayacı yeni ekranın düğmesini kaldırmasın.
            self.review.stop()
        else:
            await self.review.save(i, self.snapshot, **answers)
        if self.source:
            self.source.stop()


# Yeni üyenin komut yazmadan ekip ilanı açmasını sağlayan formdur.
# Kullanan: QuickStart.party, core.start_panel.GoalView.party.
# Temel sınıf: Form.
class PartyForm(Form, title="Ekip bul"):
    game = discord.ui.Label(
        text="Oyun", component=discord.ui.TextInput(max_length=60, placeholder="Örn. Valorant")
    )
    size = discord.ui.Label(
        text="Kaç kişi? · Sen dahil",
        component=discord.ui.TextInput(max_length=2, default="5"),
    )
    mode = discord.ui.Label(
        text="Mod veya rütbe", component=discord.ui.TextInput(max_length=60, default="Serbest")
    )

    # Kişi sayısını ve komut iznini denetleyip Lobbies.publish işlevini çağırır.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: core.permissions.policy_allows, database.store.Denied.
    async def on_submit(self, i):
        if not policy_allows(i, "oyuncuara"):
            raise Denied("Bu kanalda ekip ilanı açamazsın.")
        size = self.size.component.value.strip()
        if not size.isdecimal() or not 2 <= int(size) <= 25:
            raise Denied("Kişi sayısını 2 ile 25 arasında yaz.")
        await i.client.get_cog("Lobbies").publish(
            i, self.game.component.value.strip(), int(size), self.mode.component.value.strip()
        )


# Üyenin alabileceği oyun rollerini kurucu ayarından okur. Modül veya komut kapalıysa liste boş
# kalır.
# Çağıran: RolePicker.pick, QuickStart, QuickStart.roles.
# Kullandığı: core.permissions.policy_allows.
def game_roles(i):
    """Üyenin panelden alabileceği oyun ve topluluk rolleri."""
    store = i.client.store
    if store.get(i.guild_id, "module:roles", "1") != "1" or not policy_allows(i, "rol"):
        return []
    rows = store.db.execute(
        "SELECT key FROM preferences WHERE guild=? AND key LIKE 'role:%' AND value='1'",
        (i.guild_id,),
    )
    roles = [i.guild.get_role(int(key.split(":")[1])) for (key,) in rows]
    return sorted(filter(None, roles), key=lambda role: role.name.casefold())


# Oyun rolünü menüden alma veya bırakma ekranıdır.
# Kullanan: QuickStart.roles.
# Temel sınıf: View.
class RolePicker(View):
    # İlk yirmi beş rolü üyede bulunup bulunmadığını göstererek listeler.
    # Kullandığı: RolePicker.pick.
    # flip, az önce alınan veya bırakılan rolün kimliğidir. Etkileşimdeki üye eski rolleri taşır.
    def __init__(self, member, roles, flip=None):
        super().__init__(timeout=MENU)
        owned = {role.id for role in roles if bool(member.get_role(role.id)) != (role.id == flip)}
        self.pick.options = [
            discord.SelectOption(
                label=role.name[:100],
                value=str(role.id),
                emoji="✅" if role.id in owned else "🎮",
                description="Sende var. Seçersen bırakırsın." if role.id in owned else None,
            )
            for role in roles[:25]
        ]

    # Seçilen rolün hâlâ açık olduğunu denetleyip Community.toggle ile değiştirir.
    # Çağıran: menüden seçim, RolePicker.
    # Kullandığı: game_roles, database.store.Denied.
    @discord.ui.select(placeholder="Oyun veya topluluk rolü seç")
    async def pick(self, i, select):
        role = next((r for r in game_roles(i) if str(r.id) == select.values[0]), None)
        if not role:
            raise Denied("Bu rol artık seçilemiyor. /kayıt ile yenile.")
        cog = i.client.get_cog("Community")
        # Sonuç ayrı mesajda, güncel işaretler aynı menüde görünür.
        await i.response.defer()
        await cog.toggle.callback(cog, i, role)
        view = RolePicker(i.user, game_roles(i), role.id)
        await personal(i, view=view, mode="original", seconds=MENU)


# Yeni üyeye renk, oyun rolü ve ekip bulma düğmelerini sunar.
# Kullanan: Registration.status.
# Temel sınıf: View.
class QuickStart(View):
    """Onaylı üyenin ilk adımları. Kullanamayacağı düğmeler gösterilmez."""

    # Üyenin kullanamayacağı düğmeleri kaldırır.
    # Kullandığı: core.permissions.policy_allows, QuickStart.color, game_roles, QuickStart.roles,
    # QuickStart.party.
    def __init__(self, i):
        super().__init__(timeout=MENU)
        if not policy_allows(i, "renk"):
            self.remove_item(self.color)
        if not game_roles(i):
            self.remove_item(self.roles)
        if not policy_allows(i, "oyuncuara"):
            self.remove_item(self.party)

    # Kişisel renk paletini açar.
    # Çağıran: düğmeye basılması, QuickStart.
    # Kullandığı: show_palette.
    @discord.ui.button(label="Renk seç", emoji="🎨", style=discord.ButtonStyle.primary)
    async def color(self, i, button):
        await show_palette(i)

    # Alınabilecek oyun rollerini menüde gösterir.
    # Çağıran: düğmeye basılması, QuickStart.
    # Kullandığı: game_roles, database.store.Denied, core.screens.personal, RolePicker.
    @discord.ui.button(label="Oyun rolü al", emoji="🎭")
    async def roles(self, i, button):
        roles = game_roles(i)
        if not roles:
            raise Denied("Şu anda seçilebilecek oyun rolü yok.")
        text = "🎭 Almak veya bırakmak istediğin rolü seç."
        if len(roles) > 25:
            text += " Listede olmayanlar için **/rol** kullan."
        await personal(i, text, view=RolePicker(i.user, roles), seconds=MENU)

    # Ekip bulma formunu açar.
    # Çağıran: düğmeye basılması, QuickStart.
    # Kullandığı: core.screens.screen_modal, PartyForm.
    @discord.ui.button(label="Ekip bul", emoji="🎮")
    async def party(self, i, button):
        await i.response.send_modal(screen_modal(self, PartyForm()))


# Yetkilinin başvuruyu düzenlediği ve sonuçlandırdığı ana inceleme ekranıdır.
# Kullanan: Registration.show_review.
# Temel sınıf: View.
class Decision(View):
    # Başvurunun o anki sürümünü ve ekranı açan yetkiliyi saklar.
    # Kullandığı: Decision.refresh.
    def __init__(self, cog, source, row):
        super().__init__(timeout=300)
        self.cog, self.source, self.snapshot = cog, source, row
        self.page = 0
        self.refresh()

    # Üstlenme, sesli teyit ve renk düğmelerini son arşiv bilgisine göre günceller.
    # Çağıran: Decision, Decision.step, Decision.save, Decision.palette.
    # Kullandığı: database.registration.Applications.archive, Decision.claim, Decision.voice,
    # database.registration.Applications.confirmed, palette_page ve 5 yer daha.
    def refresh(self):
        self.archive = self.cog.requests.archive(self.snapshot)
        mine = self.archive.claimed_by == self.source.user.id
        self.claim.disabled = mine
        self.claim.label = (
            "Sende" if mine else "Devral" if self.archive.claimed_by else "Başvuruyu üstlen"
        )
        self.voice.disabled = self.cog.requests.confirmed(self.snapshot)
        colors, total = palette_page(
            custom_colors(self.cog.bot.store, self.snapshot.guild), self.page
        )
        self.pages = (total + 23) // 24
        self.palette.disabled = self.pages == 1
        self.palette.label = f"Sonraki palet · {self.page + 1}/{self.pages}"
        self.color.options = [
            discord.SelectOption(label="Varsayılan", value="__clear__"),
            *options(colors, locks(self.cog.bot.store, self.snapshot.guild)),
        ]
        for opt in self.color.options:
            opt.default = opt.value == (self.snapshot.favorite or "__clear__")
        if color_access.access(self.cog.bot.store, self.snapshot.guild):
            self.color.disabled = True
            self.color.placeholder = "🔒 Renk seçimi koşula bağlı"

    # Başvuru bilgisini, notları ve onayda yapılacak rol ile ad değişikliklerini gösterir.
    # Çağıran: Decision.step, Decision.save, Decision.palette.
    # Kullandığı: detail, database.registration.Applications.archive, Decision.voice,
    # Decision.correction, services.registration_cards.clean ve 3 yer daha.
    def card(self):
        row = self.snapshot
        g = self.source.guild
        member = g.get_member(row.user)
        card = detail(g, row, member.display_name if member else None)
        card.description = f"<@{row.user}> · `{row.user}` · [Profili aç](https://discord.com/users/{row.user})\n📥 Başvuru · <t:{row.created}:f> · <t:{row.created}:R>"
        if self.archive.claimed_by:
            card.description += (
                f"\n🔍 Üstlenen · <@{self.archive.claimed_by}> · <t:{self.archive.claimed_at}:R>"
            )
        if self.voice.disabled:
            card.description += "\n🎙️ Sesli teyit kaydedildi"
        if self.archive.correction:
            card.add_field(
                name="🟠 Üyeden istenen düzeltme",
                value=clean(self.archive.correction),
                inline=False,
            )
        if self.archive.staff_note:
            card.add_field(
                name="📝 Yetkili notu", value=clean(self.archive.staff_note), inline=False
            )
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

    # İnceleme ekranını kapatır ve açık ekranlar listesinden çıkarır.
    # Çağıran: Decision.on_timeout.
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

    # Süre dolunca başvuru bilgilerini ekranda bırakmamak için close işlevini çağırır.
    # Çağıran: süre dolunca discord.py.
    # Kullandığı: Decision.close.
    async def on_timeout(self):
        await self.close()

    # Ekranı yalnızca açan ve hâlâ yetkili olan kişiye kullandırır. Yetkili kendi başvurusunu
    # düzenleyemez.
    # Çağıran: Decision.step, Decision.save, Decision.correction, Decision.note.
    # Kullandığı: database.store.Denied, services.registration.staff_access.
    def check(self, i):
        """Ekranın sahibini ve kayıt yetkisini doğrula."""
        row = self.snapshot
        if (
            i.guild_id != row.guild
            or i.user.id != self.source.user.id
            or i.user.id == row.user
            or self.is_finished()
        ):
            raise Denied("Bu başvuruyu düzenleyemezsin.")
        staff_access(i.client, i.guild, i.user)

    # Üstlenme, not, teyit veya düzeltme adımını kilit içinde kaydeder. Başvuru başkası tarafından
    # değiştirildiyse işlemi durdurur.
    # Çağıran: Decision.claim, Decision.voice.
    # Kullandığı: Decision.check, database.store.Denied,
    # database.registration.Applications.annotate, Decision.refresh, Decision.card ve 2 yer daha.
    async def step(self, i, event, text=""):
        """Üstlenme, not, sesli teyit veya düzeltme adımını kaydet."""
        row = self.snapshot
        requests = self.cog.requests
        async with self.cog.registry.locks[row.guild, row.user]:
            self.check(i)
            if requests.open(row.guild, row.id) != row:
                raise Denied("Başvuru değişti. İnceleme ekranını yeniden aç.")
            if event == "claim":
                requests.claim(row, i.user.id)
            else:
                requests.annotate(row, i.user.id, event, text)
            self.refresh()
            await i.response.edit_message(embed=self.card(), view=self)
            await self.cog.refresh_card(i.guild, row)
        if event == "correction" and not await self.cog.notify_correction(i.guild, row, text):
            await i.followup.send(
                "Düzeltme isteği kaydedildi ancak özel mesaj iletilemedi. Üye isteği **Durumum** ekranında görebilir.",
                ephemeral=True,
            )

    # Yetkilinin bilgi veya renk değişikliğini kaydeder, inceleme kartlarını yeniler.
    # Çağıran: Decision.color.
    # Kullandığı: Decision.check, services.registration.staff_access,
    # database.registration.Applications.revise, Decision.refresh, Decision.card ve 1 yer daha.
    async def save(self, i, previous, **changes):
        self.check(i)
        async with self.cog.registry.locks[previous.guild, previous.user]:
            staff_access(i.client, i.guild, i.user)
            self.snapshot = self.cog.requests.revise(
                previous, replace(previous, **changes), i.user.id
            )
            if "favorite" in changes:
                i.client.store.put(previous.guild, f"request_color:{previous.id}", None)
            self.refresh()
            await i.response.edit_message(embed=self.card(), view=self)
            await self.cog.refresh_card(i.guild, self.snapshot)

    # Başvuruda istenen isim rengini değiştirir, uygulama onay anına kalır.
    # Çağıran: menüden seçim, Decision.refresh.
    # Kullandığı: services.member_colors.custom_colors, database.store.Denied, Decision.save.
    @discord.ui.select(placeholder="🎨 Üyenin rengini değiştir", row=0)
    async def color(self, i, select):
        name = select.values[0]
        if name != "__clear__" and name not in (
            PALETTE | custom_colors(i.client.store, i.guild_id)
        ):
            raise Denied("Renk kaldırıldı. Başvuruyu yeniden aç.")
        await self.save(i, self.snapshot, favorite="" if name == "__clear__" else name)

    # Başvuru bilgilerini düzenleme formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: services.registration.staff_access, EditApplication.
    @discord.ui.button(
        label="Bilgileri düzenle", emoji="📝", style=discord.ButtonStyle.primary, row=1
    )
    async def edit_form(self, i, button):
        staff_access(i.client, i.guild, i.user)
        await i.response.send_modal(EditApplication(self))

    # Renk menüsünün sonraki sayfasını gösterir.
    # Çağıran: düğmeye basılması, Decision.refresh.
    # Kullandığı: services.registration.staff_access, Decision.refresh, Decision.card.
    @discord.ui.button(label="Sonraki palet", row=1)
    async def palette(self, i, button):
        staff_access(i.client, i.guild, i.user)
        self.page = (self.page + 1) % self.pages
        self.refresh()
        await i.response.edit_message(embed=self.card(), view=self)

    # Yetkilinin gördüğü sürümü onay kararına gönderir. Bu arada değişen başvuru yanlışlıkla
    # onaylanmaz.
    # Çağıran: düğmeye basılması.
    # Kullandığı: module.
    @discord.ui.button(label="Üyeliği onayla", emoji="✅", style=discord.ButtonStyle.success, row=2)
    async def approve(self, interaction, button):
        await module(interaction).resolve(
            interaction, self.snapshot.id, True, expected=self.snapshot
        )

    # Red nedeni formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: services.registration.staff_access, ReasonForm.
    @discord.ui.button(
        label="Gerekçeyle reddet", emoji="❌", style=discord.ButtonStyle.danger, row=2
    )
    async def reject(self, interaction, button):
        staff_access(interaction.client, interaction.guild, interaction.user)
        await interaction.response.send_modal(ReasonForm(self.snapshot.id, self.snapshot))

    # Üyeden istenecek düzeltmenin yazıldığı formu açar.
    # Çağıran: düğmeye basılması, Decision.card, Registration.status,
    # database.registration.Applications.revise ve 3 yer daha.
    # Kullandığı: Decision.check, StaffText.
    @discord.ui.button(label="Düzeltme iste", emoji="✏️", row=2)
    async def correction(self, i, button):
        self.check(i)
        await i.response.send_modal(
            StaffText(
                self, "correction", "Üyeden düzeltme iste", "Üyeye iletilecek açıklama", limit=240
            )
        )

    # Başvuruyu üstlenir veya başka yetkiliden devralır.
    # Çağıran: düğmeye basılması, Decision.refresh.
    # Kullandığı: Decision.step.
    @discord.ui.button(label="Başvuruyu üstlen", emoji="🔍", row=3)
    async def claim(self, i, button):
        await self.step(i, "claim")

    # Üyeyle sesli görüşüldüğünü başvuru geçmişine yazar.
    # Çağıran: düğmeye basılması, Decision.refresh, Decision.card.
    # Kullandığı: Decision.step.
    @discord.ui.button(label="Sesli teyit alındı", emoji="🎙️", row=3)
    async def voice(self, i, button):
        await self.step(i, "voice")

    # Yalnızca kayıt ekibinin göreceği not formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Decision.check, StaffText, database.registration.Applications.archive.
    @discord.ui.button(label="Yetkili notu", emoji="💬", row=3)
    async def note(self, i, button):
        self.check(i)
        await i.response.send_modal(
            StaffText(
                self,
                "note",
                "Yetkili notu",
                "Yalnızca kayıt ekibi görür",
                default=self.archive.staff_note or None,
            )
        )


# Eski sonuç kartlarından kişisel bilgileri kaldırmadan önce kurucudan onay alır.
# Kullanan: Queue.old_cards.
# Temel sınıf: View.
class RefreshCards(View):
    """Eski kartlardaki kişisel yanıtları kaldırmadan önce kurucudan onay al."""

    # Kartları güncelleyecek kayıt bileşenini saklar.
    def __init__(self, cog):
        super().__init__(timeout=120)
        self.cog = cog

    # Onaydan sonra kartları yeniler ve başarılı, eksik, hatalı sayılarını bildirir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: database.store.Denied, Registration.refresh_archive.
    @discord.ui.button(label="Kartları güncelle", emoji="♻️", style=discord.ButtonStyle.danger)
    async def confirm(self, i, button):
        if i.user.id != i.guild.owner_id:
            raise Denied("Eski kartları yalnızca sunucu sahibi güncelleyebilir.")
        await personal(
            i, content="Kartlar güncelleniyor…", embed=None, view=None, mode="edit", seconds=0
        )
        done, missing, failed, left = await self.cog.refresh_archive(i.guild)
        lines = [f"✅ {done} kart güncellendi."]
        if missing:
            lines.append(f"{missing} kartın mesajı artık kanalda yok.")
        if failed:
            lines.append(f"⚠️ {failed} kart güncellenemedi. Bot izinlerini kontrol et.")
        if left:
            lines.append(f"{left} kart kaldı. İşlemi yeniden başlat.")
        await personal(i, content="\n".join(lines), mode="original", seconds=INFO)


# Kayıt menüsünde başvuranın sunucudaki adını, sunucuda değilse kimliğini verir. Seçim menüsü
# etiketleri ada çevirmediği için ayrıca bulunur.
# Çağıran: Queue.
def applicant(guild, uid):
    member = guild.get_member(uid)
    return f"{member.display_name} ({uid})" if member else str(uid)


# Bekleyen başvuruların sayfalı kayıt masasıdır.
# Kullanan: Queue.redraw, Registration.pending.
# Temel sınıf: View.
class Queue(View):
    # İstenen sayfayı okur, seçim menüsünü ve gezinme düğmelerini kurar. Eski kart düğmesini
    # yalnızca kurucuya gösterir.
    # Kullandığı: database.registration.Applications.outdated, Queue.old_cards,
    # database.registration.Applications.queue, Queue.previous, Queue.next_page ve 1 yer daha.
    def __init__(self, cog, guild, page=0, owner=False):
        """Başvuruları getir ve sayfa sınırlarındaki gezinme düğmelerini kapat."""
        super().__init__(timeout=300)
        old = len(cog.requests.outdated(guild.id)) if owner else 0
        if old:
            self.old_cards.label = f"Eski kartları güncelle · {old}"
        else:
            self.remove_item(self.old_cards)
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
                    discord.SelectOption(
                        label=f"#{r.id}  •  {applicant(guild, r.user)}"[:100],
                        value=str(r.id),
                        emoji="📄",
                    )
                    for r in rows
                ],
            )

            # Menüden seçilen açık başvurunun inceleme ekranını açar.
            # Çağıran: Queue.
            # Kullandığı: Registration.show_review.
            async def choose(interaction):
                """Kuyruktan bir başvuru seç."""
                row = cog.requests.open(interaction.guild_id, int(select.values[0]))
                await cog.show_review(interaction, row)

            select.callback = choose
            self.add_item(select)

    # Her düğmede kayıt yetkisini yeniden denetler.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: services.registration.staff_access.
    async def interaction_check(self, interaction):
        """Etkileşimi işleme almadan önce erişimi denetle."""
        staff_access(interaction.client, interaction.guild, interaction.user)
        return True

    # Kuyruğu veritabanından okuyup istenen sayfayla yeniden çizer.
    # Çağıran: Queue.previous, Queue.refresh, Queue.next_page.
    # Kullandığı: module.
    async def redraw(self, interaction, offset):
        """Kuyruğu güncel kayıtlarla yeniden çiz."""
        view = Queue(
            module(interaction),
            interaction.guild,
            self.page + offset,
            interaction.user.id == interaction.guild.owner_id,
        )
        await personal(interaction, embed=view.embed, view=view, mode="edit", seconds=SETTINGS)

    # Önceki başvuru sayfasını açar.
    # Çağıran: düğmeye basılması, Queue.
    # Kullandığı: Queue.redraw.
    @discord.ui.button(label="Önceki", emoji="◀️", row=1)
    async def previous(self, interaction, button):
        """Önceki başvurulara git."""
        await self.redraw(interaction, -1)

    # Bulunulan sayfayı güncel kayıtlarla yeniler.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Queue.redraw.
    @discord.ui.button(label="Yenile", emoji="🔄", row=1, style=discord.ButtonStyle.primary)
    async def refresh(self, interaction, button):
        """Kuyruğu yeniden yükle."""
        await self.redraw(interaction, 0)

    # Sonraki başvuru sayfasını açar.
    # Çağıran: düğmeye basılması, Queue.
    # Kullandığı: Queue.redraw.
    @discord.ui.button(label="Sonraki", emoji="▶️", row=1)
    async def next_page(self, interaction, button):
        """Sonraki başvurulara git."""
        await self.redraw(interaction, 1)

    # Eski kartların güncellenmesiyle silinecek bilgileri açıklar ve onay düğmesi gösterir.
    # Çağıran: düğmeye basılması, Queue.
    # Kullandığı: services.registration_cards.panel, RefreshCards, module.
    @discord.ui.button(label="Eski kartları güncelle", emoji="♻️", row=2)
    async def old_cards(self, i, button):
        """Kurucuya değişikliği açıkla ve onay iste."""
        await personal(
            i,
            embed=panel(
                i.guild,
                "♻️  Eski sonuç kartlarını güncelle",
                "Sonuçlanmış kartlar yeni arşiv düzenine geçer. Bu kartlarda görünen kullanıcı adı, yaş, cinsiyet, doğum tarihi ve oyun bilgileri **kalıcı olarak kaldırılır**, geri getirilemez.\n\nEski başvurularda tutulmamış bilgiler *Kaydı yok* olarak görünür.",
                ORANGE,
            ),
            view=RefreshCards(module(i)),
            seconds=INFO,
        )


# Başvuru, inceleme, renk ve panel işlemlerini bir araya getirir. Karar ve kayıt kuralları
# services.registration içindedir.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Registration(commands.Cog):
    # Kayıt hizmetini kurar ve bütün kalıcı kayıt düğmelerini tanıtır.
    # Kullandığı: services.registration.Registry, Entry, Review, ResultCard.
    def __init__(self, bot):
        """Botu kayıt hizmeti ve başvuru deposuyla birleştir."""
        self.bot = bot
        self.registry = Registry(bot)
        self.requests = self.registry.requests
        self.reviews = set()
        self.blocked = {}
        bot.add_view(Entry())
        bot.add_view(Review())
        bot.add_view(ResultCard())

    # Yayınlanması istenen veya biçimi eskiyen kayıt panelini günceller. Bir sunucunun hatası
    # diğerlerini durdurmaz.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: publish_panel, database.store.Denied.
    @commands.Cog.listener()
    async def on_ready(self):
        """Bağlantı kurulunca kayıt panellerini hazırla."""
        for guild in self.bot.guilds:
            if guild.id not in self.bot.allowed or guild.unavailable:
                continue
            async with self.registry.locks[guild.id, 0]:
                refresh = self.bot.store.get(
                    guild.id, "registration_panel"
                ) and not self.bot.store.get(guild.id, "registration_form_v6")
                if not refresh and self.bot.store.get(guild.id, "publish_registration") != "1":
                    continue
                try:
                    await publish_panel(self.bot, guild)
                except (Denied, discord.HTTPException):
                    logging.getLogger(__name__).exception("Kayıt paneli yayımlanamadı.")
                else:
                    self.bot.store.put(guild.id, "publish_registration", None)
                    self.bot.store.put(guild.id, "registration_form_v6", 1)
                    logging.getLogger(__name__).info("Kayıt paneli hazır • %s", guild.id)

    # Acil durumu, üyeliği, bekleyen başvuruyu ve özel inceleme kanalını denetler.
    # Çağıran: Entry.apply, Registration.submit.
    # Kullandığı: database.store.Denied, services.registration.registration_roles,
    # services.registration.validate_applicant, database.registration.Applications.latest,
    # services.registration.private_channel.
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

    # Kurulum veya rol sırası yüzünden başvuramayan üyeyi loga yazar. Yetkili kimin elle
    # kaydedilmesi gerektiğini ve nedenini görür.
    # Çağıran: Entry.apply, Registration.submit.
    # Kullandığı: database.registration.Applications.latest, core.audit.profile,
    # core.audit.audit_event.
    async def log_blocked(self, guild, user, exc):
        """Başvuru engelini üye başına on dakikada bir logla."""
        store = self.bot.store
        roles = store.roles(guild.id)
        row = self.requests.latest(guild.id, user.id)
        # Kayıtlı veya bekleyen üye ile acil durum beklenen sonuçlardır.
        if (
            user.bot
            or user.id == guild.owner_id
            or store.get(guild.id, "emergency")
            or (roles and user.get_role(roles[1]))
            or (row and row.state == "pending")
        ):
            return
        now = monotonic()
        self.blocked = {key: at for key, at in self.blocked.items() if now - at < 600}
        if (guild.id, user.id) in self.blocked:
            return
        self.blocked[guild.id, user.id] = now
        await audit_event(
            self.bot,
            guild,
            f"🚧 <@{user.id}> başvuru yapamadı.",
            "member",
            subject_id=user.id,
            message_user=user,
            color=ORANGE,
            title="Başvuru yapılamadı",
            fields=[
                ("Üye", profile(user.id)),
                ("Neden", str(exc)),
                ("Elle kayıt", "Üyeyi **/onayla** ile formsuz kaydedebilirsin."),
            ],
        )

    # Başvuruyu üye başına kilitle kaydeder ve yetkililere kart yollar. Kart gönderilemezse başvuru
    # kayıt masasında kalır.
    # Kullandığı: Registration.check_new, services.registration.config,
    # services.registration_cards.queue_card, database.registration.Applications.archive, Review ve
    # 2 yer daha.
    async def submit(self, interaction, alias, games, color=None, *, age, gender, birthday):
        """Başvuruyu kaydet ve inceleme kanalına ilet."""
        guild = interaction.guild
        async with self.registry.locks[guild.id, interaction.user.id]:
            user = await guild.fetch_member(interaction.user.id)
            try:
                channel = self.check_new(interaction, user)
            except Denied as exc:
                await self.log_blocked(guild, user, exc)
                raise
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
                    embed=queue_card(guild, row, self.requests.archive(row)),
                    view=Review(),
                )
                self.requests.link(row, message.id)
            except discord.HTTPException:
                logging.getLogger(__name__).warning("Başvuru #%s sadece kayıt masasında.", row.id)
        await interaction.edit_original_response(
            embed=panel(
                guild,
                f"📬  Başvurun alındı   /   #{row.id}",
                f"{self.progress(row)}\n\n**Durumum** ile sonucu takip edebilirsin.",
                GREEN,
            ),
            view=None,
        )

    # Başvurunun sıradaki yerini, beklenen süreyi ve üstlenen yetkiliyi üyeye yazar.
    # Çağıran: Registration.submit, Registration.status.
    # Kullandığı: services.registration_cards.progress, database.registration.Applications.typical,
    # database.registration.Applications.archive.
    def progress(self, row):
        """Bekleyen başvurunun üyeye gösterilecek durumu."""
        return progress(
            self.requests.position(row),
            self.requests.typical(row.guild),
            self.requests.archive(row).claimed_by,
        )

    # Üyenin durumuna göre bekleme, düzeltme, ret, başvuru veya başlangıç ekranını gösterir.
    # Çağıran: Registration.entry.
    # Kullandığı: services.registration.registration_roles,
    # database.registration.Applications.latest, Entry, services.registration.config,
    # services.registration_cards.panel ve 9 yer daha.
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
                f"Gönderildi  ·  <t:{row.created}:R>\n{self.progress(row)}\n\nYeniden doldurman gerekmiyor.",
                ORANGE,
            )
            view = Withdraw(row.id, interaction)
            note = self.requests.archive(row).correction
            if note:
                embed = panel(
                    guild,
                    f"🟠  Düzeltme istendi   /   #{row.id}",
                    f"**Kayıt ekibinin notu**\n{clean(note)}\n\n**Bilgilerimi düzelt** ile yanıtlarını güncelle. Yeni başvuru açman gerekmiyor.",
                    ORANGE,
                )
                view = Correction(self, row, interaction)
        elif interaction.user.get_role(member.id):
            embed = panel(
                guild,
                "✅  Üyeliğin aktif",
                f"{member.mention} rolün hazır. Aşağıdaki düğmelerle başla.\n\n❓ **/yardım** ile komutları keşfet.",
                GREEN,
            )
            return await personal(
                interaction, embed=embed, view=QuickStart(interaction), seconds=MENU
            )
        elif row and row.state == "rejected":
            embed = panel(
                guild,
                f"📩  Başvuru #{row.id}",
                f"**Başvur** düğmesiyle <#{config(self.bot, guild).rules}> kurallarını kabul edersin.\n\n**Kayıt ekibinin notu**\n{clean(row.reason)}\n\nTekrar başvuru  ·  <t:{row.resolved + 300}:R>",
                RED,
            )
        else:
            embed = welcome(
                guild, config(self.bot, guild), self.bot.store.get(guild.id, "welcome_text")
            )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    # Başvurunun son halini kilit içinde okuyup Decision ekranını açar.
    # Çağıran: Review.review, Queue.choose.
    # Kullandığı: services.registration.staff_access, Decision.
    async def show_review(self, i, row):
        staff_access(i.client, i.guild, i.user)
        async with self.registry.locks[row.guild, row.user]:
            view = Decision(self, i, self.requests.open(i.guild_id, row.id))
            await i.response.send_message(embed=view.card(), view=view, ephemeral=True)
            self.reviews.add(view)

    # Başvurunun özel inceleme kanalındaki mesajını düzenler.
    # Çağıran: Registration.refresh_card, Registration.archive_card.
    # Kullandığı: services.registration.private_channel.
    async def edit_card(self, guild, row, embed, view):
        """Başvurunun inceleme kanalındaki mesajını güncelle."""
        channel = private_channel(self.bot, guild, "review")
        await channel.get_partial_message(row.message).edit(content=None, embed=embed, view=view)

    # Bekleyen başvuru kartını son kayıtla yeniler. Kart hatası, kaydedilen işlemi geri almaz.
    # Çağıran: Correction.save, Decision.step, Decision.save, services.live_panel.application_act.
    # Kullandığı: Registration.edit_card, services.registration_cards.queue_card,
    # database.registration.Applications.archive, Review, database.store.Denied.
    async def refresh_card(self, guild, row):
        """Açık başvurunun kartını güncelle. Başvuru kilidi alınmışken çağır."""
        row = self.requests.get(guild.id, row.id)
        if not row.message or row.state != "pending":
            return
        try:
            await self.edit_card(
                guild, row, queue_card(guild, row, self.requests.archive(row)), Review()
            )
        except (discord.HTTPException, Denied):
            logging.getLogger(__name__).warning("Başvuru kartı güncellenemedi: %s", row.id)

    # Sonuçlanan başvurunun kişisel yanıtları göstermeyen kartını yayımlar ve yenilendiğini
    # kaydeder.
    # Çağıran: Registration.close_card, Registration.refresh_archive.
    # Kullandığı: services.registration_cards.result_card,
    # database.registration.Applications.archive, Registration.edit_card, ResultCard.
    async def archive_card(self, guild, row, known=()):
        """Sonuç kartını yayımla ve yeni düzende olduğunu kaydet."""
        requests = self.requests
        embed = result_card(guild, row, requests.archive(row), requests.events(row), known)
        await self.edit_card(guild, row, embed, ResultCard(row.user))
        requests.record(row, card=1)

    # Başvuru sonuçlanınca açık inceleme ekranlarını kapatır ve kartı arşive çevirir.
    # Çağıran: Withdraw.withdraw, Registration.resolve, Registration.on_member_remove.
    # Kullandığı: Registration.archive_card, database.store.Denied.
    async def close_card(self, guild, row, *known):
        """Açık inceleme ekranlarını kapat ve kartı arşive dönüştür."""
        await asyncio.gather(
            *(
                v.close()
                for v in self.reviews
                if v.snapshot.guild == guild.id and v.snapshot.id == row.id
            )
        )
        self.bot.store.put(guild.id, f"request_color:{row.id}", None)
        row = self.requests.get(guild.id, row.id)
        if row.message:
            try:
                await self.archive_card(guild, row, known)
            except (discord.HTTPException, Denied):
                logging.getLogger(__name__).warning(
                    "Arşiv başvuru kartı güncellenemedi: %s", row.id
                )

    # Eski kartları elliye kadar gruplarla günceller. Hataları sayar ve kalan kartları yeniden
    # denemeye bırakır.
    # Çağıran: RefreshCards.confirm.
    # Kullandığı: database.store.Denied, services.registration.private_channel,
    # database.registration.Applications.outdated, Registration.archive_card.
    async def refresh_archive(self, guild, limit=50):
        """Eski sonuç kartlarını sınırlı sayıda yeni düzene geçir."""
        lock = self.registry.locks[guild.id, "cards"]
        if lock.locked():
            raise Denied("Kart güncellemesi zaten sürüyor.")
        async with lock:
            private_channel(self.bot, guild, "review")
            rows = self.requests.outdated(guild.id)
            done = missing = failed = 0
            for row in rows[:limit]:
                try:
                    await self.archive_card(guild, row)
                    done += 1
                except discord.NotFound:
                    self.requests.record(row, card=1)
                    missing += 1
                except (discord.HTTPException, Denied):
                    failed += 1
            return done, missing, failed, max(0, len(rows) - limit)

    # Düzeltme isteğini üyeye özel mesajla yollar ve iletilip iletilmediğini döndürür.
    # Çağıran: Decision.step, services.live_panel.application_act.
    # Kullandığı: correction_card.
    async def notify_correction(self, guild, row, text):
        """Düzeltme isteğini üyeye özel mesajla ilet."""
        try:
            member = await guild.fetch_member(row.user)
            await member.send(
                allowed_mentions=discord.AllowedMentions.none(),
                embed=correction_card(guild, text),
            )
        except discord.HTTPException:
            return False
        return True

    # Kararı kayıt hizmetine uygulatır, ardından rengi, kartı ve bildirimleri işler. Özel mesaj
    # veya renk hatası verilen onayı bozmaz.
    # Kullandığı: database.store.Denied, Registration.close_card, ColorPicker.favorite,
    # services.member_colors.apply_color, color_log ve 6 yer daha.
    # details, elle kayıtta yazılan alias, age ve note değerlerini Registry.decide işlevine taşır.
    async def resolve(
        self,
        interaction,
        number,
        approve,
        reason="",
        manual=None,
        *,
        expected=None,
        **details,
    ):
        """Yetkili kararını başvuruya uygula."""
        await interaction.response.defer(ephemeral=True, thinking=True)
        guild = interaction.guild
        try:
            target, row, text = await self.registry.decide(
                interaction, number, approve, reason, manual, expected=expected, **details
            )
        except Denied:
            # Karar sırasında üyenin ayrıldığı anlaşıldıysa kart açık kalmasın.
            if number and (gone := self.requests.get(guild.id, number)).state == "left":
                await self.close_card(guild, gone)
            raise
        choice = (
            (row.favorite or self.bot.store.get(guild.id, f"request_color:{row.id}"))
            if row
            else None
        )
        if approve and choice and not color_access.eligible(self.bot, guild, target):
            choice = None  # Renk, başvurudan sonra koşula bağlanmış.
        feedback = []
        if approve and row and row.games:
            for game in row.games.split(","):
                code = "game_" + game.strip()
                if code in club.SELF and club.role_for(self.bot.store, guild, code):
                    try:
                        await club.change(self.bot.store, guild, target.id, code, personal=True)
                    except (Denied, discord.HTTPException):
                        feedback.append("Oyun rolü verilemedi: " + game.strip())
        if approve and choice:
            outcome = "failed"
            try:
                blocker = await apply_color(self, guild, target.id, choice)
                outcome = "hidden" if blocker else "applied"
                await color_log(interaction, target.id, choice, "Kayıt rengi uygulandı")
            except (Denied, discord.HTTPException):
                feedback.append(
                    "Üyelik onaylandı. Renk uygulanamadı, üye /renk ile yeniden seçebilir."
                )
            if row:
                self.requests.record(row, color=choice, color_applied=outcome)
        if row:
            await self.close_card(guild, row, target, getattr(interaction, "user", None))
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
                        embed=rejection_card(guild, reason),
                    )
            except discord.HTTPException:
                feedback.append("Özel mesaj iletilemedi. Sonuç /kayıt ekranında görünüyor.")
        result = panel(
            guild,
            "✍️  Elle kayıt" if manual else "✅  Üye onayı" if approve else "↩️  Başvuru reddi",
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

    # Üye renkli yeni bir rol alınca seçtiği rengin üstte kalmasını sağlar.
    # Çağıran: Discord olayı on_member_update.
    # Kullandığı: services.member_colors.keep_visible, database.store.Denied.
    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        """Renk tercihi görünür kalsın, takviye başlayınca ve bitince ayrıcalıklar güncellensin."""
        added = set(after.roles) - set(before.roles)
        if after.guild.id not in self.bot.allowed:
            return
        try:
            if vip.since(after) and not before.premium_since:
                await vip.thank(self.bot, after)
            if before.premium_since and not after.premium_since:
                await drop_boost(self, after)
                await vip.drop_own(self.bot, after.guild, after.id)
            if any(r.colour.value for r in added):
                await keep_visible(self, after)
        except (Denied, discord.HTTPException):
            logging.getLogger(__name__).warning("Üye rengi güncellenemedi • %s", after.guild.id)

    # Ayrılan üyenin bekleyen başvurusunu kapatır, kuyrukta karar verilemeyecek kayıt kalmaz.
    # Çağıran: Discord olayı on_member_remove.
    # Kullandığı: database.registration.Applications.latest, Registration.close_card.
    @commands.Cog.listener()
    async def on_member_remove(self, member):
        """Sunucudan ayrılan üyenin başvurusunu güncelle."""
        guild = member.guild
        if guild.id not in self.bot.allowed:
            return
        async with self.registry.locks[guild.id, member.id]:
            member_facts.forget(self.bot.store.db, guild.id, member.id)
            row = self.requests.latest(guild.id, member.id)
            if row and row.state == "pending":
                self.requests.finish(row, "left", None)
                await self.close_card(guild, row, member)
        try:
            await vip.drop_own(self.bot, guild, member.id)
        except (Denied, discord.HTTPException):
            logging.getLogger(__name__).warning("Kişisel rol silinemedi • %s", guild.id)

    # Üyenin isim rengi ekranını açar.
    # Çağıran: Discord'da /renk komutu.
    # Kullandığı: show_palette.
    @ac.command(name="renk", description="İsim rengini seç, değiştir veya varsayılana dön.")
    async def color(self, interaction):
        """Onaylı üyeye kişisel renk paletini göster."""
        await show_palette(interaction)

    # Üyenin başvuru veya durum ekranını açar.
    # Çağıran: Discord'da /kayıt komutu, services.delete_actor.refresh,
    # services.delete_actor.identify.
    # Kullandığı: module, Registration.status.
    @ac.command(name="kayıt", description="Üyeliğe başvur veya başvuru durumunu takip et.")
    async def entry(self, interaction):
        """Üyeliğe başvur veya başvuru durumunu takip et."""
        module(interaction)
        await self.status(interaction)

    # Yetkiliye bekleyen başvurular masasını açar.
    # Çağıran: Discord'da /kayıtlar komutu.
    # Kullandığı: services.registration.staff_access, Queue.
    @ac.command(
        name="kayıtlar", description="Yetkili kayıt masasını aç ve bekleyen başvuruları incele."
    )
    async def pending(self, interaction):
        """Yetkili kayıt masasını aç ve bekleyen başvuruları incele."""
        staff_access(self.bot, interaction.guild, interaction.user)
        view = Queue(
            self,
            interaction.guild,
            owner=interaction.user.id == interaction.guild.owner_id,
        )
        await personal(interaction, embed=view.embed, view=view, seconds=SETTINGS)

    # Kayıt panelini yalnızca kurucuya önizler veya kayıt kanalında yayımlar.
    # Çağıran: Discord'da /kayıtpaneli komutu.
    # Kullandığı: core.permissions.access, services.registration.config, welcome, Entry,
    # publish_panel ve 1 yer daha.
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


# Kanal ve rolleri doğrulayıp var olan paneli günceller, silinmişse yenisini gönderir. Kanal
# açıklamasına kayıt adımlarını da ekler.
# Çağıran: Registration.on_ready, Registration.publish,
# cogs.registration_setup.PublishView.publish, services.setup_panel.registration_publish.
# Kullandığı: services.registration.config, services.registration.registration_roles,
# services.registration.private_channel, database.store.Denied, welcome ve 1 yer daha.
async def publish_panel(bot, guild):
    """Kayıt panelini hedef kanala gönder."""
    cfg = config(bot, guild)
    registration_roles(bot, guild)
    private_channel(bot, guild, "review")
    private_channel(bot, guild, "results")
    channel = guild.get_channel(cfg.public)
    if not channel or not guild.get_channel(cfg.rules):
        raise Denied("Kayıt veya kurallar kanalı bulunamadı.")
    old_guides = (
        "Kayıt • Zorunlu: oyun adı ve kural onayı. İsteğe bağlı: oyunlar, platform ve isim rengi. Üye: /kayıt. İsim rengi: /renk. Yetkili: /kayıtlar → başvuruyu incele → onayla veya gerekçeyle geri gönder.",
        "Kayıt • Kuralları okuyup Uygulamaya katıl ile kabul et. Kullanıcı adı, yaş ve cinsiyet zorunlu. Durum için /kayıt, inceleme için /kayıtlar.",
    )
    guide = "Kayıt • Kuralları oku ve Başvur düğmesine bas. Kullanıcı adı, yaş ve cinsiyet zorunlu. Durum için /kayıt, inceleme için /kayıtlar."
    topic = channel.topic or ""
    for old in old_guides:
        topic = topic.replace(old, "")
    topic = topic.strip()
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
