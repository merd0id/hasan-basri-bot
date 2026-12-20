"""Kanal kilitleri ve toplu temizlik görevleri."""

import time

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.cleanup import SCOPES, Cleanup, ScopeMenu, verify
from core.audit import ROUTES, SettingsView, audit_event, dashboard, usable
from core.permissions import access
from core.screens import INFO, SETTINGS, personal
from core.ui import reply
from database.store import Denied


async def set_lock(channel, store, locked):
    """Kanalın mesaj iznini değiştir veya eski değerini yükle."""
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
    """Kurucunun metin kanalında işlem yaptığını doğrula."""
    access(interaction, True)
    if not isinstance(interaction.channel, discord.TextChannel):
        raise Denied("Bir metin kanalında kullan.")
    return interaction.channel


class Admin(commands.Cog):
    @ac.command(
        name="log", description="Log merkezini aç, kalıcı önbelleği ve günlük rapor saatini ayarla."
    )
    @ac.describe(
        önbellek="İzinli mesajların maskelenmiş sürümlerini diskte 7 gün tut. Kapatmak önbelleği siler.",
        rapor_saati="Dünün özetini bot loguna gönder. Türkiye saati 0–23, kapatmak için -1.",
    )
    async def logs(
        self, i, önbellek: bool | None = None, rapor_saati: ac.Range[int, -1, 23] | None = None
    ):
        g, _, _ = access(i, True)
        store = i.client.store
        from core.audit import destination

        if rapor_saati is not None and rapor_saati >= 0 and not destination(i.client, g, "bot")[0]:
            raise Denied("Önce Bot türünü özel bir log kanalına bağla.")
        if önbellek and (
            not i.client.intents.message_content
            or not destination(i.client, g, "message")[0]
            or store.get(g.id, "log_preview") != "1"
        ):
            raise Denied(
                "Önce Mesajlar için özel bir kanal seç, mesaj erişimini ve metin gösterimini aç."
            )
        if önbellek is not None:
            store.put(g.id, "log_cache", int(önbellek))
        if rapor_saati is not None:
            store.put(g.id, "log_hour", rapor_saati)
        await personal(i, embed=dashboard(i.client, g), view=SettingsView(), seconds=SETTINGS)
        if önbellek is not None or rapor_saati is not None:
            await audit_event(
                i.client,
                g,
                f"Önbellek · {store.get(g.id, 'log_cache', 0)} · Rapor saati · {store.get(g.id, 'log_hour', -1)}",
                "bot",
                actor_id=i.user.id,
                title="Log ayarları değişti",
            )

    @ac.command(
        name="logara",
        description="Erişebildiğin son 7 günlük kayıtları filtrele ve log kartlarını aç.",
    )
    @ac.choices(tür=[ac.Choice(name=v[1], value=k) for k, v in ROUTES.items()])
    @ac.describe(
        üye="İşlem yapılan üye veya mesaj sahibi",
        yetkili="İşlemi yapan kişi",
        kanal="Kaynak kanal. Metin ararken zorunlu.",
        tür="Log kategorisi",
        işlem="Kart başlığı, örneğin Mesaj silindi veya Yasaklama",
        metin="Maskelenmiş mesaj sürümlerinde aranacak ifade",
        başlangıç="İlk gün, GG.AA.YYYY",
        bitiş="Son gün dahil, GG.AA.YYYY",
    )
    async def search_logs(
        self,
        i,
        üye: discord.User | None = None,
        yetkili: discord.User | None = None,
        kanal: discord.TextChannel | None = None,
        tür: str | None = None,
        işlem: ac.Range[str, 1, 100] | None = None,
        metin: ac.Range[str, 1, 100] | None = None,
        başlangıç: str | None = None,
        bitiş: str | None = None,
    ):
        from core.log_center import Results, date_filter

        access(i)
        start = date_filter(başlangıç)
        end = date_filter(bitiş) + 86400 if bitiş else None
        if end is not None and start >= end:
            raise Denied("Başlangıç tarihi bitişten sonra olamaz.")
        if metin and (not kanal or tür not in (None, "message")):
            raise Denied(
                "Metin aramak için mesajın yazıldığı kanalı seç. Türü Mesajlar olarak ayarla veya boş bırak."
            )
        view = Results(
            {
                "start": start,
                "end": end,
                "subject": üye.id if üye else None,
                "actor": yetkili.id if yetkili else None,
                "source": kanal.id if kanal else None,
                "kind": tür,
                "action": işlem,
                "query": metin,
            }
        )
        await personal(i, embed=view.card(i), view=view, seconds=300)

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
        """Sunucu sahibi bot ayarlarını görüntüler veya değiştirir."""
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
        await personal(
            interaction,
            embed=dashboard(interaction.client, guild),
            view=SettingsView(),
            seconds=SETTINGS,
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
        """Bu kanalda herkes rolünün mesaj gönderme iznini kapatır."""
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
        """Botun değiştirdiği mesaj iznini eski durumuna döndürür."""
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
        """Metin kanalının mesaj aralığını ayarlar."""
        await owner_channel(interaction).edit(slowmode_delay=seconds)
        await audit_event(
            interaction.client,
            interaction.guild,
            f"{interaction.channel.mention} • Yavaş mod",
            actor_id=interaction.user.id,
        )
        await reply(interaction, "Yavaş mod", f"{seconds} saniye")

    def __init__(self):
        """Kanal başına temizlik görevlerini ve yakın silmeleri bellekte izle."""
        self.cleanups = {}
        self.last_cleanup = {}
        self.recent_deletions = {}

    @commands.Cog.listener()
    async def on_guild_channel_pins_update(self, channel, last_pin):
        """Temizlik sırasında sabitlenen mesajları bir sonraki istekte yeniden denetle."""
        if job := self.cleanups.get(channel.id):
            job.pin_revision += 1

    def track_deleted(self, messages):
        """Yakın zamanda silinen mesajları yinelenen logları ayırt etmek için izle."""
        now = time.monotonic()
        while self.recent_deletions:
            first = next(iter(self.recent_deletions))
            if self.recent_deletions[first] > now and len(self.recent_deletions) < 3000:
                break
            del self.recent_deletions[first]
        self.recent_deletions.update((m.id, now + 60) for m in messages)

    @ac.command(
        name="temizle", description="Kapsama göre kanal geçmişini önizle ve iki onayla temizle."
    )
    @ac.rename(count="adet", scope="kapsam")
    @ac.describe(
        count="Özel sayı (1–50), kapsam ile birlikte kullanılmaz",
        scope="Son mesajlar, zaman aralığı veya tüm geçmiş",
    )
    @ac.choices(scope=[ac.Choice(name=name, value=key) for key, name in SCOPES.items()])
    async def purge(
        self, interaction, scope: str | None = None, count: ac.Range[int, 1, 50] | None = None
    ):
        """Kapsama göre kanal geçmişini önizle ve iki onayla temizle."""
        verify(interaction)
        if scope is not None and count is not None:
            raise Denied("Kapsam ve adet seçeneklerinden yalnızca birini kullan.")
        if scope is None and count is None and interaction.channel_id not in self.cleanups:
            card = discord.Embed(
                title="🗑️  Kanal temizliği",
                description=f"{interaction.channel.mention} için bir kapsam seç. Önce mesajları sayacağım.",
                color=0x968AFF,
            )
            previous = self.last_cleanup.get(interaction.channel_id)
            if previous:
                card.add_field(name="Son işlem", value=previous, inline=False)
            card.add_field(name="Mesaj sayısı", value="Son 5 veya 10 mesaj")
            card.add_field(name="Zaman aralığı", value="30 dakika – 12 ay")
            card.add_field(
                name="Tüm geçmiş",
                value="Sabitlenmiş mesajlar korunur. Silme işlemi iki onay gerektirir.",
                inline=False,
            )
            await personal(
                interaction, embed=card, view=ScopeMenu(self, interaction.user.id), seconds=INFO
            )
            return
        await self.start_cleanup(interaction, scope or str(count))

    async def start_cleanup(self, interaction, scope, from_menu=False):
        """Kanal için temizlik görevini başlat."""
        cid = interaction.channel_id
        current = self.cleanups.get(cid)
        if current:
            await interaction.response.defer(ephemeral=True, thinking=True)
            if current.view and not current.cancelled and self.cleanups.get(cid) is current:
                if (
                    current.ui is not current.detached
                    and current.ui is not interaction
                    and not current.ui.is_expired()
                ):
                    try:
                        await current.ui.edit_original_response(
                            content="Durum yeni /temizle ekranına taşındı.", embed=None, view=None
                        )
                    except discord.HTTPException:
                        pass
                if self.cleanups.get(cid) is not current or current.phase in ("done", "error"):
                    await interaction.edit_original_response(embed=current.card(current.title))
                    return
                current.ui = interaction
                await current.show(current.title)
            else:
                await interaction.edit_original_response(content="İşlem güncelleniyor.")
            return
        job = Cleanup(interaction, scope)
        self.cleanups[cid] = job
        try:
            if from_menu:
                await interaction.response.defer()
            else:
                await interaction.response.defer(ephemeral=True, thinking=True)
            await job.run()
        finally:
            if job.view:
                job.view.stop()
            if job.phase in ("done", "error"):
                self.last_cleanup[cid] = (
                    f"{job.title} · <t:{int(time.time())}:R> · {job.deleted} silindi · {job.missing} bulunamadı · {job.skipped} korundu"
                )
                if len(self.last_cleanup) > 256:
                    self.last_cleanup.pop(next(iter(self.last_cleanup)))
            self.cleanups.pop(cid, None)

    @ac.command(
        name="acildurum",
        description="Bot üzerinden yeni üye onayını ve moderatör işlemlerini durdurur veya açar.",
    )
    @ac.rename(enabled="etkin")
    @ac.describe(enabled="Açıkken sadece kurucu üye işlemi yapabilir.")
    async def emergency(self, interaction, enabled: bool):
        """Bot üzerinden yeni üye onayını ve moderatör işlemlerini durdurur veya açar."""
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
