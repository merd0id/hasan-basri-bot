"""Üyelerin kendi takma adlarını değiştirmesi."""

import re
import unicodedata

import discord
from discord import app_commands as ac
from discord.ext import commands

from core.errors import error
from core.permissions import access, policy_allows
from core.screens import SUCCESS, personal
from core.ui import reply
from database.store import Denied
from services.content_filter import URL

ROLE = "İsim Değiştirme"
ROLE_KEY = "nickname_role"
BAD = re.compile(
    r"\b(?:amk|aq|oç|oc|piç\w*|sik(?:tir|im|ik|er|eyim)\w*|sik|orospu\w*|yarr?ak\w*|amına\w*|amcık\w*|göt|pezevenk\w*|fuck\w*|bitch)\b"
)


# Üyenin yazdığı adı doğrular ve sembolünü korur. Harf yerine rakam koyarak küfür veya reklam
# gizlemeyi de yakalar.
# Çağıran: NameForm.on_submit.
# Kullandığı: database.store.Denied.
def nickname(member, raw, symbol):
    """Boş girişte profil adını kullan, mevcut ön eki koru."""
    current = member.nick or ""
    if symbol:
        prefix = symbol + " " if current.startswith(symbol) else ""
    else:
        prefix = re.match(r"^[^\w]*", current).group()
    name = raw.strip() if raw else member.global_name or member.name
    if prefix:
        name = name.removeprefix(prefix.strip()).strip()
    value = prefix + name
    if not name or not any(c.isalnum() for c in name) or len(value) > 32:
        raise Denied("Harf veya sayı kullan. Sembolle birlikte en fazla 32 karakter yaz.")
    if any(unicodedata.category(c).startswith("C") for c in name):
        raise Denied("Görünmez veya kontrol karakteri kullanma.")
    plain = unicodedata.normalize("NFKC", name).casefold().replace("\u0307", "")
    plain = plain.translate(str.maketrans("01345@", "oieasa"))
    compact = re.sub(r"\W|_", "", plain)
    if (
        BAD.search(plain)
        or BAD.search(compact)
        or URL.search(re.sub(r"\s+", "", unicodedata.normalize("NFKC", name)))
        or any(
            x in compact
            for x in (
                "discordgg",
                "discordinvite",
                "discordcominvite",
                "davetlinki",
                "satılık",
                "bedavanitro",
            )
        )
        or "@" in name
        or "://" in name
    ):
        raise Denied("Küfür, reklam, etiket veya bağlantı içeren isim kullanamazsın.")
    return value if raw or prefix else None


# Rolün adının beklenen İsim Değiştirme rolüyle eşleştiğini Türkçe harf farklarını gözeterek bulur.
# Çağıran: check, Nicknames.setup_role.
def named(role):
    """Kurucunun elle açtığı rolü büyük küçük harf farkı olmadan tanı."""
    return " ".join(role.name.split()).casefold().replace("\u0307", "") == ROLE.casefold().replace(
        "\u0307", ""
    )


# Komut iznini, acil durumu ve gerekli rolü denetler. Form gönderilirken de çağrılır çünkü rol o
# arada alınabilir.
# Çağıran: NameForm.on_submit, Nicknames.change.
# Kullandığı: core.permissions.policy_allows, database.store.Denied, named.
def check(i):
    """Form açılırken ve kaydedilirken rolü denetle."""
    store = i.client.store
    if not policy_allows(i, "ismim") or store.get(i.guild_id, "emergency"):
        raise Denied("Bu işlem şu anda kullanılamıyor.")
    role = int(store.get(i.guild_id, ROLE_KEY, 0))
    if not (role and i.user.get_role(role)) and not any(named(r) for r in i.user.roles):
        raise Denied(f"{ROLE} rolü gerekiyor.")


# Üyenin yeni sunucu adını yazdığı formdur.
# Kullanan: Nicknames.change.
# Temel sınıf: discord.ui.Modal.
class NameForm(discord.ui.Modal, title="Sunucu adım"):
    name_input = discord.ui.TextInput(
        label="Yeni isim • sıfırlamak için boş bırak",
        required=False,
        max_length=32,
        placeholder="İstediğin zaman değiştirebilirsin",
    )

    # Formu açan hesabı ve ortak meşgul listesini saklar.
    def __init__(self, i, busy):
        super().__init__(timeout=300)
        self.actor = (i.guild_id, i.user.id)
        self.busy = busy

    # Adı doğrulayıp Discord'a yazar. Meşgul listesi iki formun aynı anda ad değiştirmesini önler.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: database.store.Denied, check, nickname, core.screens.personal.
    async def on_submit(self, i):
        if self.actor != (i.guild_id, i.user.id) or self.actor in self.busy:
            raise Denied("Bu form şu anda kullanılamıyor.")
        check(i)
        store = i.client.store
        value = nickname(i.user, self.name_input.value, store.get(i.guild_id, "nickname_symbol"))
        if value == i.user.nick:
            raise Denied("Takma adın zaten böyle.")
        self.busy.add(self.actor)
        try:
            await i.response.defer(ephemeral=True, thinking=True)
            await i.user.edit(nick=value, reason=f"/ismim • {i.user.id}")
        finally:
            self.busy.discard(self.actor)
        await personal(i, "Sunucudaki takma adın güncellendi.", mode="followup", seconds=SUCCESS)

    # Form hatasını üyeye kişisel yanıt olarak gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, interaction, exc):
        await error(interaction, exc)


# Üyenin kendi adını değiştirme ve kurucunun rolü kurma komutlarını sağlar.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Nicknames(commands.Cog):
    # Süren ad değişikliklerinin listesini açar.
    def __init__(self):
        self.busy = set()

    # Rolü denetleyip ad formunu açar.
    # Çağıran: Discord'da /ismim komutu.
    # Kullandığı: check, NameForm.
    @ac.command(
        name="ismim",
        description="Kendi takma adını değiştir veya sıfırla. İsim Değiştirme rolü gerekir.",
    )
    async def change(self, i):
        check(i)
        await i.response.send_modal(NameForm(i, self.busy))

    # Var olan rolü kullanır veya izinsiz bir rol oluşturur, istenen ad sembolünü kaydeder.
    # Çağıran: Discord'da /ismimkur komutu.
    # Kullandığı: core.permissions.access, named, core.ui.reply.
    @ac.command(
        name="ismimkur",
        description="İsim Değiştirme rolünü oluştur veya mevcut rolü kullan. Rolü üyelere elle ver.",
    )
    @ac.describe(
        sembol="Varsa korunacak mevcut isim ön eki. Boş bırakırsan baştaki simgeler korunur."
    )
    @ac.checks.cooldown(1, 10, key=lambda i: (i.guild_id, i.user.id))
    async def setup_role(self, i, sembol: ac.Range[str, 1, 16] | None = None):
        guild, _, _ = access(i, True)
        store = i.client.store
        role = guild.get_role(int(store.get(guild.id, ROLE_KEY, 0)))
        if not role:
            role = discord.utils.find(named, guild.roles)
            if not role:
                await i.response.defer(ephemeral=True, thinking=True)
                role = await guild.create_role(
                    name=ROLE, permissions=discord.Permissions.none(), reason="/ismimkur"
                )
            store.put(guild.id, ROLE_KEY, role.id)
        store.put(guild.id, "nickname_symbol", (sembol or "").strip() or None)
        await reply(
            i,
            "İsim değiştirme",
            f"{role.mention} rolünü yalnızca seçtiğin üyelere ver. Diğer rollerin Takma Adı Değiştir iznini kontrol et.",
        )
