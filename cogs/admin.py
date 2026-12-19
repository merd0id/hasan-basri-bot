import discord
from discord import app_commands as ac
from discord.ext import commands

from core.audit import ROUTES, SettingsView, audit_event, dashboard, usable
from core.permissions import access
from core.ui import confirm, reply
from database.store import Denied


async def set_lock(channel, store, locked):
    guild = channel.guild
    key = f"lock:{channel.id}"
    previous = store.get(guild.id, key)
    overwrite = channel.overwrites_for(guild.default_role)
    if locked:
        if previous or overwrite.send_messages is False:
            raise Denied("Kanal zaten kilitli.")
        store.put(guild.id, key, "allow" if overwrite.send_messages else "inherit")
        overwrite.send_messages = False
    else:
        if not previous:
            raise Denied("Bu kanalda botun kaydettiği kilit yok.")
        overwrite.send_messages = True if previous == "allow" else None
    try:
        await channel.set_permissions(
            guild.default_role,
            overwrite=None if overwrite.is_empty() else overwrite,
            reason="Kanal kilidi",
        )
    except discord.Forbidden:
        if locked:
            store.put(guild.id, key, None)
        raise
    if not locked:
        store.put(guild.id, key, None)


def owner_channel(interaction):
    access(interaction, True)
    if not isinstance(interaction.channel, discord.TextChannel):
        raise Denied("Bir metin kanalında kullan.")
    return interaction.channel


class Admin(commands.Cog):
    @ac.command(
        name="ayarlar", description="Sunucu sahibi bot ayarlarını görüntüler veya değiştirir."
    )
    @ac.rename(log="kayıt_kanalı", protect="koruma", lobby="oda_girişi", disable_log="kayıt_kapat")
    @ac.describe(
        log="Özel hedefi olmayan olaylar için ortak kanal",
        protect="Spam ve reklam mesajlarını otomatik sil",
        lobby="Özel oda oluşturmak için girilecek ses kanalı",
        disable_log="Tüm kayıt hedeflerini kaldır",
    )
    async def settings(
        self,
        interaction,
        log: discord.TextChannel | None = None,
        protect: bool | None = None,
        lobby: discord.VoiceChannel | None = None,
        disable_log: bool = False,
    ):
        guild, _, _ = access(interaction, True)
        store = interaction.client.store
        if log and not usable(log, guild, store):
            raise Denied("Botun yazabildiği, yalnızca yetkililere açık bir kanal seç.")
        if protect and not interaction.client.intents.message_content:
            raise Denied("Önce olay erişimini açıp botu yeniden başlat.")
        if disable_log or log:
            store.put(guild.id, "log", None if disable_log else log.id)
        if lobby:
            store.put(guild.id, "lobby", lobby.id)
        if protect is not None:
            store.put(guild.id, "protect", int(protect))
        if disable_log:
            for kind in ROUTES:
                store.put(guild.id, f"log:{kind}", None)
        await interaction.response.send_message(
            embed=dashboard(interaction.client, guild), view=SettingsView(), ephemeral=True
        )
        if log or lobby or protect is not None:
            await audit_event(
                interaction.client,
                guild,
                "Kurucu sunucu ayarlarını güncelledi.",
                "bot",
                actor_id=interaction.user.id,
            )

    @ac.command(
        name="kilitle", description="Bu kanalda herkes rolünün mesaj gönderme iznini kapatır."
    )
    async def lock(self, interaction):
        await set_lock(owner_channel(interaction), interaction.client.store, True)
        await audit_event(
            interaction.client,
            interaction.guild,
            f"{interaction.channel.mention} • Kanal kilitlendi",
            actor_id=interaction.user.id,
        )
        await reply(interaction, "Kanal kilitlendi", "Özel rol ve üye izinleri korunuyor.")

    @ac.command(
        name="kilitaç", description="Botun değiştirdiği mesaj iznini eski durumuna döndürür."
    )
    async def unlock(self, interaction):
        await set_lock(owner_channel(interaction), interaction.client.store, False)
        await audit_event(
            interaction.client,
            interaction.guild,
            f"{interaction.channel.mention} • Kilit açıldı",
            actor_id=interaction.user.id,
        )
        await reply(interaction, "Kilit açıldı", "Önceki izin geri yüklendi.")

    @ac.command(name="yavaşmod", description="Metin kanalının mesaj aralığını ayarlar.")
    @ac.rename(seconds="saniye")
    @ac.describe(seconds="Kapatmak için sıfır gir.")
    async def slowmode(self, interaction, seconds: ac.Range[int, 0, 21600]):
        await owner_channel(interaction).edit(slowmode_delay=seconds)
        await audit_event(
            interaction.client,
            interaction.guild,
            f"{interaction.channel.mention} • Yavaş mod",
            actor_id=interaction.user.id,
        )
        await reply(interaction, "Yavaş mod", f"{seconds} saniye")

    @ac.command(
        name="temizle", description="Onaydan sonra en fazla 50 yeni ve sabitlenmemiş mesajı siler."
    )
    @ac.rename(count="adet")
    @ac.describe(count="İncelenecek son mesaj sayısı")
    async def purge(self, interaction, count: ac.Range[int, 1, 50]):
        channel = owner_channel(interaction)
        if not await confirm(
            interaction, f"Son {count} mesajdaki sabitlenmemiş iletiler kalıcı olarak silinecek."
        ):
            return
        deleted = await channel.purge(
            limit=count, check=lambda message: not message.pinned, before=interaction.created_at
        )
        await reply(interaction, "Temizlik tamamlandı", f"{len(deleted)} mesaj silindi.")
        await audit_event(
            interaction.client,
            interaction.guild,
            f"{channel.mention} • {len(deleted)} mesaj silindi.",
            "message",
            actor_id=interaction.user.id,
        )

    @ac.command(
        name="acildurum",
        description="Bot üzerinden yeni üye onayını ve moderatör işlemlerini durdurur veya açar.",
    )
    @ac.rename(enabled="etkin")
    @ac.describe(enabled="Açıkken sadece kurucu üye işlemi yapabilir.")
    async def emergency(self, interaction, enabled: bool):
        guild, _, _ = access(interaction, True)
        interaction.client.store.put(guild.id, "emergency", "1" if enabled else None)
        await audit_event(
            interaction.client,
            guild,
            "Acil durum açıldı." if enabled else "Acil durum kapatıldı.",
            actor_id=interaction.user.id,
        )
        await reply(
            interaction,
            "Acil durum",
            "Moderatör işlemleri durduruldu." if enabled else "Normal işleyişe dönüldü.",
        )
