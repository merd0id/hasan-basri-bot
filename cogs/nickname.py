"""Üyelerin kendi takma adlarını değiştirmesi."""

import re
import time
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


def check(i):
    """Form açılırken ve kaydedilirken rolü ve bekleme süresini denetle."""
    store = i.client.store
    if not policy_allows(i, "ismim") or store.get(i.guild_id, "emergency"):
        raise Denied("Bu işlem şu anda kullanılamıyor.")
    role = int(store.get(i.guild_id, ROLE_KEY, 0))
    if not role or not i.user.get_role(role):
        raise Denied(f"{ROLE} rolü gerekiyor.")
    key = f"nickname_until:{i.user.id}"
    until = int(store.get(i.guild_id, key, 0))
    if until > time.time():
        raise Denied(f"Tekrar değiştirebileceğin zaman <t:{until}:f> (<t:{until}:R>).")
    return key


class NameForm(discord.ui.Modal, title="Sunucu adım"):
    name_input = discord.ui.TextInput(
        label="Yeni isim • sıfırlamak için boş bırak",
        required=False,
        max_length=32,
        placeholder="24 saatte bir değiştirebilirsin",
    )

    def __init__(self, i, busy):
        super().__init__(timeout=300)
        self.actor = (i.guild_id, i.user.id)
        self.busy = busy

    async def on_submit(self, i):
        if self.actor != (i.guild_id, i.user.id) or self.actor in self.busy:
            raise Denied("Bu form şu anda kullanılamıyor.")
        key = check(i)
        store = i.client.store
        value = nickname(i.user, self.name_input.value, store.get(i.guild_id, "nickname_symbol"))
        if value == i.user.nick:
            raise Denied("Takma adın zaten böyle.")
        self.busy.add(self.actor)
        try:
            await i.response.defer(ephemeral=True, thinking=True)
            await i.user.edit(nick=value, reason=f"/ismim • {i.user.id}")
            store.put(i.guild_id, key, int(time.time()) + 86400)
        finally:
            self.busy.discard(self.actor)
        await personal(i, "Sunucudaki takma adın güncellendi.", mode="followup", seconds=SUCCESS)

    async def on_error(self, interaction, exc):
        await error(interaction, exc)


class Nicknames(commands.Cog):
    def __init__(self):
        self.busy = set()

    @ac.command(
        name="ismim",
        description="Kendi takma adını değiştir veya sıfırla. 24 saatte bir kullanılabilir.",
    )
    async def change(self, i):
        check(i)
        await i.response.send_modal(NameForm(i, self.busy))

    @ac.command(
        name="ismimkur",
        description="İzinleri boş İsim Değiştirme rolünü oluştur. Rolü üyelere elle ver.",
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
            if discord.utils.get(guild.roles, name=ROLE):
                raise Denied("Aynı adlı kayıt dışı rol var. Önce o rolü yeniden adlandır.")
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
