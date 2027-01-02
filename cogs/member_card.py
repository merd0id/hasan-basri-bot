"""Kurucunun Discord'dan üye kartı doldurduğu /üyekartı komutu."""

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.registration import Form, RetryForm, View, form_colors, retry_card
from core.permissions import access
from core.presentation import command_card
from core.screens import MENU, personal, screen_modal
from database.store import Denied
from services import club, member_record
from services.member_colors import custom_colors, options
from services.member_facts import GENDERS


# Üyenin kartındaki bilgileri ve kayıt durumunu gösterir.
# Çağıran: show.
# Kullandığı: services.member_record.values.
def draw(i, member):
    store = i.client.store
    now = member_record.values(store, i.guild, member)
    joins = member_record.joins(store, i.guild, member)
    card = command_card(
        i,
        f"{discord.utils.escape_markdown(member.display_name)} · Üye kartı",
        f"{member.mention} · "
        + ("Kayıtsız. Kartı kaydedince üyeliği de açılır." if joins else "Onaylı üye"),
    )
    rows = now | {"games": ", ".join(now["games"]), "age": str(now["age"] or "")}
    for key, label in member_record.LABELS.items():
        text = discord.utils.escape_markdown(rows[key]) or "Belirtilmedi"
        card.add_field(name=label, value=text, inline=key != "games")
    return card


# Kartı düğmeleriyle açar.
# Çağıran: MemberCard.card, save.
# Kullandığı: draw, CardView, core.screens.personal.
async def show(i, member, mode="send", **extra):
    await personal(
        i, embed=draw(i, member), view=CardView(i, member), mode=mode, seconds=MENU, **extra
    )


# Değerleri kaydeder ve açık kartı yeniler. Üye kaydı da yapıldıysa kayıt sonucu ayrı mesajdır,
# kart onun altına gelir.
# Çağıran: CardForm.on_submit, CardView.color.
# Kullandığı: services.member_record.joins, services.member_record.apply, show.
async def save(i, member, answers):
    joins = member_record.joins(i.client.store, i.guild, member)
    note = await member_record.apply(i, member, answers)
    fresh = await i.guild.fetch_member(member.id)
    await show(i, fresh, "followup" if joins else "original", content=note)


# Üyenin isim, yaş, cinsiyet, oyun ve doğum günü bilgilerinin formudur.
# Kullanan: CardView.edit, CardForm.on_submit.
# Temel sınıf: cogs.registration.Form.
class CardForm(Form, title="Üye kartı"):
    # Alanları kayıtlı değerlerle veya hatalı gönderimdeki yanıtlarla doldurur.
    def __init__(self, member, now):
        super().__init__(timeout=600)
        self.member = member
        self.alias = discord.ui.TextInput(required=False, max_length=32, default=now["alias"])
        self.age = discord.ui.TextInput(
            required=False, max_length=3, default=str(now["age"] or ""), placeholder="Örn. 24"
        )
        self.gender = discord.ui.Select(
            required=False,
            min_values=0,
            max_values=1,
            options=[discord.SelectOption(label=x, default=x == now["gender"]) for x in GENDERS],
        )
        self.birthday = discord.ui.TextInput(
            required=False, max_length=10, default=now["birthday"], placeholder="GG.AA"
        )
        self.games = discord.ui.Select(
            required=False,
            min_values=0,
            max_values=len(club.GAMES),
            options=[discord.SelectOption(label=x, default=x in now["games"]) for x in club.GAMES],
        )
        for text, hint, item in (
            ("İsim", "Takma ada yazılır. Boş bırakırsan takma ad değişmez.", self.alias),
            ("Yaş", None, self.age),
            ("Cinsiyet", None, self.gender),
            ("Doğum günü", "Gün ve ay yeter.", self.birthday),
            ("Oyunlar", None, self.games),
        ):
            self.add_item(discord.ui.Label(text=text, description=hint, component=item))

    # Değerleri önce doğrular. Hata varsa yazılanlar kaybolmasın diye dolu formu yeniden sunar.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: services.member_record.check, services.member_record.apply, show.
    async def on_submit(self, i):
        access(i, True)
        age = self.age.value.strip()
        answers = {
            "alias": self.alias.value,
            "age": int(age) if age.isascii() and age.isdecimal() else age or None,
            "gender": self.gender.values[0] if self.gender.values else "",
            "birthday": self.birthday.value,
            "games": list(self.games.values),
        }
        try:
            member_record.check(i.client.store, i.guild, answers)
        except Denied as exc:
            view = RetryForm(i, lambda _, source: CardForm(self.member, answers), "üyekartı")
            return await i.response.send_message(
                embed=retry_card(i.guild, exc), view=view, ephemeral=True
            )
        await save(i, self.member, answers)


# Kartın düzenleme düğmesi ve renk menüsüdür.
# Kullanan: show.
# Temel sınıf: cogs.registration.View.
class CardView(View):
    # Menüye üyenin şimdiki rengiyle birlikte en çok yirmi dört renk koyar.
    # Kullandığı: services.member_record.values, cogs.registration.form_colors.
    def __init__(self, i, member):
        super().__init__(timeout=MENU)
        self.member = member
        self.now = member_record.values(i.client.store, i.guild, member)
        names = form_colors(custom_colors(i.client.store, i.guild_id), self.now["color"], limit=24)
        self.color.options = [
            *options(names),
            discord.SelectOption(label=member_record.NO_COLOR, emoji="⚪"),
        ]
        for option in self.color.options:
            option.default = option.value == self.now["color"]
        # Renk yalnızca onaylı üyede taşınır.
        if member_record.joins(i.client.store, i.guild, member):
            self.remove_item(self.color)

    # Seçilen rengi hemen uygular, kartın diğer alanlarına dokunmaz.
    # Çağıran: menüden seçim.
    # Kullandığı: services.member_record.values, services.member_record.apply, show.
    @discord.ui.select(placeholder="İsim rengini değiştir", row=0)
    async def color(self, i, select):
        access(i, True)
        member = i.guild.get_member(self.member.id)
        if not member:
            raise Denied("Üye sunucudan ayrılmış.")
        now = member_record.values(i.client.store, i.guild, member)
        await save(i, member, now | {"color": select.values[0]})

    # Formu güncel bilgilerle açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: core.screens.screen_modal, CardForm, services.member_record.values.
    @discord.ui.button(label="Düzenle", emoji="✏️", style=discord.ButtonStyle.primary, row=1)
    async def edit(self, i, button):
        access(i, True)
        member = i.guild.get_member(self.member.id)
        if not member:
            raise Denied("Üye sunucudan ayrılmış.")
        now = member_record.values(i.client.store, i.guild, member)
        await i.response.send_modal(screen_modal(self, CardForm(member, now)))


# /üyekartı komutunu bota ekler.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class MemberCard(commands.Cog):
    # Seçilen üyenin kartını kurucuya özel açar.
    # Çağıran: Discord'da /üyekartı komutu.
    # Kullandığı: core.permissions.access, show.
    @ac.command(
        name="üyekartı",
        description="Üyenin isim, yaş, cinsiyet, doğum günü, oyun ve rengini elle düzenle.",
    )
    @ac.rename(member="üye")
    @ac.describe(member="Kartı düzenlenecek üye. Kayıtsızsa kaydı da yapılır.")
    async def card(self, i: discord.Interaction, member: discord.Member):
        """Üyenin kartını aç. Form doldurmamış eski üyeler buradan kaydedilir."""
        access(i, True)
        if member.bot:
            raise Denied("Bot hesaplarının kartı düzenlenemez.")
        await show(i, member)
