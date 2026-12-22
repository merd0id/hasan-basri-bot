"""Web panelinden gelen işlemi mevcut komutların beklediği etkileşime uyarlar.

Komutların yetki, hedef ve kayıt denetimleri tek yerde kalsın diye panel aynı işlevleri çağırır.
"""

import re

import discord

from database.store import Denied


def plain(guild, text):
    """Discord biçimini ve etiketlerini tarayıcıda okunur metne çevir."""

    def member(match):
        user = guild.get_member(int(match[1]))
        return "@" + (user.display_name if user else match[1])

    def role(match):
        found = guild.get_role(int(match[1]))
        return "@" + (found.name if found else match[1])

    def channel(match):
        found = guild.get_channel(int(match[1]))
        return "#" + (found.name if found else match[1])

    text = re.sub(r"<@!?(\d+)>", member, text or "")
    text = re.sub(r"<@&(\d+)>", role, text)
    text = re.sub(r"<#(\d+)>", channel, text)
    text = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", text)
    text = re.sub(r"<t:(\d+)(?::\w)?>", moment, text)
    return re.sub(r"\*\*|`|\\(?=[*_~|>`\\])", "", text).strip()


def moment(match):
    from datetime import datetime

    from services.ranking import LOCAL

    return f"{datetime.fromtimestamp(int(match[1]), LOCAL):%d.%m.%Y %H:%M}"


class Reply:
    """Kişisel yanıtın kimliği yoktur. Ekran kaydı bu alanları okur."""

    id = message_id = None

    async def delete(self):
        """Tarayıcıya giden yanıtta silinecek Discord mesajı bulunmaz."""


class PanelInteraction:
    """Komut işlevlerinin kullandığı etkileşim alanlarını sağlar.

    Kişisel yanıtlar toplanır ve tarayıcıya döner. Herkese açık yanıtlar seçilen kanala gider.
    """

    def __init__(self, bot, guild, actor, channel=None):
        self.client, self.guild, self.guild_id = bot, guild, guild.id
        self.user = guild.get_member(actor) or getattr(guild, "owner", None)
        if not self.user or self.user.id != actor:
            raise Denied("Kurucu üye listesinde bulunamadı. Bot hazır olunca yeniden dene.")
        self.channel = channel
        self.channel_id = channel.id if channel else None
        self.extras, self.command, self.message, self.type = {}, None, None, None
        self.response = self.followup = self
        self.answers, self.published, self.done = [], None, False

    @property
    def app_permissions(self):
        """Botun hedef kanaldaki izinleri."""
        if self.channel:
            return self.channel.permissions_for(self.guild.me)
        return self.guild.me.guild_permissions

    def is_done(self):
        return self.done

    async def defer(self, **_):
        self.done = True

    async def send_message(self, content=None, *, ephemeral=False, **kwargs):
        """Kişisel yanıtı topla, herkese açık olanı kanala gönder."""
        self.done = True
        if ephemeral:
            return self.collect(content, **kwargs)
        if not self.channel:
            raise Denied("Mesajın gideceği kanalı seç.")
        self.published = await self.channel.send(content, **kwargs)
        return self.published

    async def send(self, content=None, *, ephemeral=False, **kwargs):
        return await self.send_message(content, ephemeral=ephemeral, **kwargs)

    async def edit_message(self, content=None, **kwargs):
        return self.collect(content, **kwargs)

    async def edit_original_response(self, content=None, **kwargs):
        return self.collect(content, **kwargs)

    async def original_response(self):
        return self.published or Reply()

    async def delete_original_response(self):
        """Toplanan yanıt Discord’a gönderilmediği için silinecek bir şey yok."""

    def collect(self, content=None, *, embed=None, **_):
        self.answers.append((content, embed))
        return Reply()

    @property
    def note(self):
        """Komut yanıtlarını tek bir düz metinde birleştir."""
        parts = []
        for content, embed in self.answers:
            parts.append(content)
            if isinstance(embed, discord.Embed):
                parts += [embed.title, embed.description]
                parts += [f"{f.name}: {f.value}" for f in embed.fields]
        return "\n".join(plain(self.guild, p) for p in parts if p)[:1500]
