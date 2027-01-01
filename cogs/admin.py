"""Kanal kilitleri ve toplu temizlik görevleri."""

import time

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.cleanup import SCOPES, Cleanup, ScopeMenu, verify
from core import suggest
from core.audit import ROUTES, SettingsView, audit_event, dashboard, usable
from core.permissions import access, owner_channel
from core.screens import INFO, SETTINGS, personal
from core.theme import ACCENT
from core.ui import reply
from core.when import minutes_between, spell
from database.store import Denied
from services import timers
from services.message_match import KINDS, MessageMatch


# Kanaldaki herkes rolünün yazma iznini kapatır veya saklanan eski değere döndürür. Önceki izin
# kaydedildiği için kilit açılınca kanal daha geniş izinle kalmaz.
# Çağıran: Admin.lock, Admin.unlock.
# Kullandığı: database.store.Denied.
async def set_lock(channel, store, locked):
    """Kanalın mesaj iznini değiştir veya eski değerini yükle."""
    guild = channel.guild
    key = f"lock:{channel.id}"
    previous = store.get(guild.id, key)
    overwrite = channel.overwrites_for(guild.default_role)
    if locked:
        # İzin Discord ayarlarından elle açıldıysa eski kayıt yeni kilidi engellemesin.
        if overwrite.send_messages is False:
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


# Kurucunun kanal, log, temizlik ve acil durum komutlarını toplar. Süren temizlik görevleri de bu
# nesnede izlenir.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Admin(commands.Cog):
    # Log merkezini açar, istenirse önbellek ve rapor saatini değiştirir. Özel log kanalı veya
    # mesaj erişimi eksikse ayarı yazmadan nedenini söyler.
    # Çağıran: Discord'da /log komutu.
    # Kullandığı: core.permissions.access, core.audit.destination, database.store.Denied,
    # core.screens.personal, core.audit.dashboard ve 2 yer daha.
    @ac.command(
        name="log", description="Log merkezini aç, kalıcı önbelleği ve günlük rapor saatini ayarla."
    )
    @ac.describe(
        önbellek="İzinli metinleri en çok 7 gün, medya eklerini 24 saat tut. Kapatmak önbelleği siler.",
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

    # Seçilen süzgeçlerden Results ekranını kurar. Metin aramasını tek kanala bağlayarak yetkilinin
    # göremediği kanallardaki mesajlara ulaşmasını önler.
    # Çağıran: Discord'da /logara komutu.
    # Kullandığı: core.permissions.access, core.log_center.date_filter, database.store.Denied,
    # core.log_center.Results, core.screens.personal.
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

    # Ortak log, koruma ve oda girişi ayarlarını değiştirir, ardından güncel ayar ekranını
    # gösterir. Seçenek verilmezse yalnızca ekran açılır.
    # Çağıran: Discord'da /ayarlar komutu.
    # Kullandığı: core.permissions.access, core.audit.usable, database.store.Denied,
    # core.screens.personal, core.audit.dashboard ve 2 yer daha.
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

    # Bulunulan kanalı set_lock ile kilitler ve işlemi loglar.
    # Çağıran: Discord'da /kilitle komutu.
    # Kullandığı: set_lock, core.permissions.owner_channel, core.audit.audit_event, core.ui.reply.
    @ac.command(
        name="kilitle", description="Bu kanalda herkes rolünün mesaj gönderme iznini kapatır."
    )
    @ac.describe(
        süre="30 dakika veya 2 saat gibi yaz, süre dolunca kanal açılır. En fazla 7 gün.",
        sebep="Kanalda gösterilecek açıklama",
    )
    async def lock(
        self,
        interaction,
        süre: ac.Range[str, 1, 40] | None = None,
        sebep: ac.Range[str, 1, 180] | None = None,
    ):
        """Bu kanalda herkes rolünün mesaj gönderme iznini kapatır."""
        channel, store = owner_channel(interaction), interaction.client.store
        minutes = minutes_between(süre, 1, 7 * 1440) if süre else None
        await set_lock(channel, store, True)
        gid, due = interaction.guild_id, int(time.time()) + 60 * (minutes or 0)
        timers.drop(store.db, gid, "lock", channel.id)
        note = "Özel rol ve üye izinleri korunuyor."
        if minutes:
            timers.plan(store.db, gid, "lock", channel.id, due)
            note += f"\n<t:{due}:R> kendiliğinden açılacak."
        if minutes or sebep:
            lines = ["🔒 **Kanal kilitlendi**"]
            if sebep:
                lines.append(discord.utils.escape_mentions(sebep))
            if minutes:
                lines.append(f"Açılış <t:{due}:t> · <t:{due}:R>")
            try:
                await channel.send(
                    embed=discord.Embed(description="\n".join(lines), color=ACCENT),
                    allowed_mentions=discord.AllowedMentions.none(),
                )
            except discord.HTTPException:
                note += "\nDuyuru kanala gönderilemedi."
        await reply(interaction, "Kanal kilitlendi", note)
        await audit_event(
            interaction.client,
            interaction.guild,
            interaction.channel.mention
            + (f" · {spell(minutes)}" if minutes else "")
            + (f"\n> {discord.utils.escape_mentions(sebep)}" if sebep else ""),
            title="Kanal kilitlendi",
            actor_id=interaction.user.id,
        )

    lock.autocomplete("süre")(suggest.channel_lengths)

    # Botun koyduğu kilidi set_lock ile kaldırır. Elle değiştirilmiş izinlere kayıt olmadan
    # dokunmaz.
    # Çağıran: Discord'da /kilitaç komutu.
    # Kullandığı: set_lock, core.permissions.owner_channel, core.audit.audit_event, core.ui.reply.
    @ac.command(
        name="kilitaç", description="Botun değiştirdiği mesaj iznini eski durumuna döndürür."
    )
    async def unlock(self, interaction):
        """Botun değiştirdiği mesaj iznini eski durumuna döndürür."""
        channel, store = owner_channel(interaction), interaction.client.store
        await set_lock(channel, store, False)
        timers.drop(store.db, interaction.guild_id, "lock", channel.id)
        await reply(interaction, "Kilit açıldı", "Önceki izin geri yüklendi.")
        await audit_event(
            interaction.client,
            interaction.guild,
            interaction.channel.mention,
            title="Kanal kilidi açıldı",
            actor_id=interaction.user.id,
        )

    # Kanalın iki mesaj arasındaki bekleme süresini değiştirir. Kurucu yetkisi owner_channel içinde
    # denetlenir.
    # Çağıran: Discord'da /yavaşmod komutu, services.live_panel.channel_act.
    # Kullandığı: core.permissions.owner_channel, core.audit.audit_event, core.ui.reply.
    @ac.command(
        name="yavaşmod",
        description="Metin, ses veya sahne kanalındaki mesajların gönderim aralığını ayarlar.",
    )
    @ac.rename(seconds="saniye")
    @ac.describe(
        seconds="Kapatmak için sıfır gir.",
        süre="1 saat gibi yaz, süre dolunca önceki ayar geri gelir. En fazla 7 gün.",
    )
    async def slowmode(
        self,
        interaction,
        seconds: ac.Range[int, 0, 21600],
        süre: ac.Range[str, 1, 40] | None = None,
    ):
        """Metin, ses veya sahne kanalındaki mesajların gönderim aralığını ayarlar."""
        channel, db, gid = (
            owner_channel(interaction),
            interaction.client.store.db,
            interaction.guild_id,
        )
        minutes = minutes_between(süre, 1, 7 * 1440) if süre else None
        before = getattr(channel, "slowmode_delay", 0)
        # Süreli ayar sürerken yeniden süre verilirse en baştaki değere dönülür.
        if (old := timers.pending(db, gid, "slow", channel.id)) and old[1] == before:
            before = old[0]
        await channel.edit(slowmode_delay=seconds)
        timers.drop(db, gid, "slow", channel.id)
        state = f"{seconds} saniye" if seconds else "Kapalı"
        if minutes and seconds != before:
            due = int(time.time()) + 60 * minutes
            timers.plan(db, gid, "slow", channel.id, due, [before, seconds])
            state += f" · <t:{due}:R> {f'{before} saniyeye döner' if before else 'kapanır'}"
        await reply(interaction, "Yavaş mod", state)
        await audit_event(
            interaction.client,
            interaction.guild,
            interaction.channel.mention + f" · {state}",
            title="Yavaş mod",
            actor_id=interaction.user.id,
        )

    slowmode.autocomplete("süre")(suggest.channel_lengths)

    # Kanal başına temizlik görevlerini, son sonuçları ve yakın silmeleri tutan sözlükleri açar.
    # Bilgiler kısa ömürlü olduğu için veritabanına yazılmaz.
    def __init__(self):
        """Kanal başına temizlik görevlerini ve yakın silmeleri bellekte izle."""
        self.cleanups = {}
        self.last_cleanup = {}
        self.recent_deletions = {}

    # Sabitleme değişince süren temizliğin sürüm sayısını artırır. Görev böylece yeni sabitlenen
    # mesajı silmeden önce yeniden denetler.
    # Çağıran: Discord olayı on_guild_channel_pins_update.
    @commands.Cog.listener()
    async def on_guild_channel_pins_update(self, channel, last_pin):
        """Temizlik sırasında sabitlenen mesajları bir sonraki istekte yeniden denetle."""
        for job in self.cleanups.values():
            if job.channel.id == channel.id:
                job.pin_revision += 1

    # Kanalda ya da sunucu genelinde süren temizliği bulur. Aynı mesajı iki iş birden silmesin.
    # Çağıran: Admin.start_cleanup, services.live_panel.channel_act.
    def busy(self, guild_id, channel_id=None):
        """Çakışan temizliği döndür. Kanal verilmezse sunucudaki her iş çakışır."""
        for cid, job in self.cleanups.items():
            if job.origin.guild_id == guild_id and (channel_id in (None, cid) or job.server):
                return job
        return None

    # Botun temizlediği mesaj kimliklerini bir dakika saklar. Olay bileşeni aynı silmeleri log
    # kanalına tek tek yazmaz.
    # Çağıran: cogs.cleanup.Cleanup.track, services.live_panel.channel_act.
    def track_deleted(self, messages):
        """Yakın zamanda silinen mesajları yinelenen logları ayırt etmek için izle."""
        now = time.monotonic()
        while self.recent_deletions:
            first = next(iter(self.recent_deletions))
            if self.recent_deletions[first] > now and len(self.recent_deletions) < 3000:
                break
            del self.recent_deletions[first]
        self.recent_deletions.update((m.id, now + 60) for m in messages)

    # Seçenek verilmediyse kapsam menüsünü, verildiyse temizlik önizlemesini başlatır. Kapsam ve
    # adet birlikte kabul edilmez.
    # Çağıran: Discord'da /temizle komutu.
    # Kullandığı: cogs.cleanup.verify, database.store.Denied, core.screens.personal,
    # cogs.cleanup.ScopeMenu, Admin.start_cleanup.
    @ac.command(
        name="temizle",
        description="Metin, ses veya sahne kanalındaki mesajları önizle ve iki onayla temizle.",
    )
    @ac.rename(count="adet", scope="kapsam", member="üye", kind="tür", text="içeren", place="yer")
    @ac.describe(
        count="Özel sayı (1–50), kapsam ile birlikte kullanılmaz",
        scope="Son mesajlar, zaman aralığı veya tüm geçmiş",
        member="Yalnızca bu kişinin mesajları. Ayrılan üye için kimliğini yapıştır",
        kind="Yalnızca bu türdeki mesajlar",
        text="Yalnızca bu kelime veya ifade geçen mesajlar",
        place="Tüm kanallar yalnızca üye seçiliyken çalışır",
    )
    @ac.choices(
        scope=[ac.Choice(name=name, value=key) for key, name in SCOPES.items()],
        kind=[ac.Choice(name=name, value=key) for key, name in KINDS.items()],
        place=[
            ac.Choice(name="Bu kanal", value="here"),
            ac.Choice(name="Tüm kanallar", value="all"),
        ],
    )
    async def purge(
        self,
        interaction,
        scope: str | None = None,
        count: ac.Range[int, 1, 50] | None = None,
        member: discord.User | None = None,
        kind: str | None = None,
        text: ac.Range[str, 2, 100] | None = None,
        place: str | None = None,
    ):
        """Metin, ses veya sahne kanalındaki mesajları önizle ve iki onayla temizle."""
        verify(interaction)
        if scope is not None and count is not None:
            raise Denied("Kapsam ve adet seçeneklerinden yalnızca birini kullan.")
        intents = getattr(interaction.client, "intents", None)
        match = MessageMatch(member, kind, text, content=getattr(intents, "message_content", False))
        server = place == "all"
        if server:
            if not member:
                raise Denied("Tüm kanallarda temizlik için bir üye seç.")
            if member.id == interaction.client.user.id:
                raise Denied(
                    "Botun mesajları arasında paneller ve loglar var. Bunları kanal kanal temizle."
                )
            if count is not None or (scope or "").isdecimal():
                raise Denied("Tüm kanallarda adet yerine bir zaman aralığı seç.")
            # Eski mesajlar tek tek silinir. Kapsam seçilmediyse toplu silinebilen süreyi kullan.
            scope = scope or "2w"
        if scope is None and count is None and interaction.channel_id not in self.cleanups:
            await self.scope_menu(interaction, match)
            return
        await self.start_cleanup(interaction, scope or str(count), match=match, server=server)

    # Bulunulan kanal için kapsam menüsünü gösterir. Filtre varsa kartta yazar ve menüyle taşınır.
    # Çağıran: Admin.purge, cogs.cleanup.PlaceMenu.here.
    # Kullandığı: cogs.cleanup.ScopeMenu, core.screens.personal.
    async def scope_menu(self, interaction, match, mode="send"):
        """Bu kanal için kapsam seçtir."""
        card = discord.Embed(
            title="🗑️  Kanal temizliği",
            description=f"{interaction.channel.mention} için bir kapsam seç. Önce mesajları sayacağım.",
            color=ACCENT,
        )
        previous = self.last_cleanup.get(interaction.channel_id)
        if previous:
            card.add_field(name="Son işlem", value=previous, inline=False)
        if match:
            card.add_field(name="Filtre", value=str(match), inline=False)
        card.add_field(
            name="Mesaj sayısı", value=f"{'Eşleşen son' if match else 'Son'} 5 veya 10 mesaj"
        )
        card.add_field(name="Zaman aralığı", value="30 dakika – 12 ay")
        card.add_field(
            name="Tüm geçmiş",
            value="Sabitlenmiş mesajlar korunur. Silme işlemi iki onay gerektirir.",
            inline=False,
        )
        await personal(
            interaction,
            embed=card,
            view=ScopeMenu(self, interaction.user.id, match),
            mode=mode,
            seconds=INFO,
        )

    # Kanal için tek temizlik görevi çalıştırır. Zaten süren görev varsa yenisini açmak yerine
    # durumunu bu ekrana taşır.
    # Çağıran: Admin.purge, cogs.cleanup.ScopeMenu.pick, cogs.cleanup.PlaceMenu.everywhere,
    # cogs.context_menus.clean_after.
    # Kullandığı: cogs.cleanup.Cleanup.
    async def start_cleanup(
        self, interaction, scope, from_menu=False, match=None, *, after=None, server=False
    ):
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
        if other := self.busy(interaction.guild_id, None if server else cid):
            raise Denied(
                f"Sunucuda başka bir temizlik sürüyor. {other.origin.channel.mention} kanalında /temizle yazarak durumunu aç."
            )
        job = Cleanup(interaction, scope, match, after=after, server=server)
        self.cleanups[cid] = job
        try:
            if from_menu:
                await interaction.response.defer()
            else:
                await interaction.response.defer(ephemeral=True, thinking=True)
            await job.run()
        finally:
            job.over = True
            if job.view:
                job.view.stop()
            if job.phase in ("done", "error"):
                self.last_cleanup[cid] = (
                    f"{job.title} · <t:{int(time.time())}:R> · {job.deleted} silindi · {job.missing} bulunamadı · {job.skipped} korundu"
                )
                if len(self.last_cleanup) > 256:
                    self.last_cleanup.pop(next(iter(self.last_cleanup)))
            self.cleanups.pop(cid, None)

    # Acil durum ayarını açar veya kapatır ve loglar. Açıkken üye işlemi yapma yetkisi yalnızca
    # kurucuda kalır.
    # Çağıran: Discord'da /acildurum komutu.
    # Kullandığı: core.permissions.access, core.audit.audit_event, core.ui.reply.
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
        await reply(
            interaction,
            "Acil durum",
            "Moderatör işlemleri durduruldu." if enabled else "Normal işleyişe dönüldü.",
        )
        await audit_event(
            interaction.client,
            guild,
            "Acil durum açıldı." if enabled else "Acil durum kapatıldı.",
            actor_id=interaction.user.id,
        )
