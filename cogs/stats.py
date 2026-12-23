"""Kalıcı istatistikleri besleyen olaylar ve /istatistik komutu."""

import discord
from discord import app_commands as ac
from discord.ext import commands, tasks

from core.loops import resilient
from core.presentation import command_card
from core.screens import INFO, personal
from database.store import Denied
from services import stats_report as report
from services.ranking import PERIODS
from services.stats import Recorder

periods = [ac.Choice(name=name, value=key) for key, name in PERIODS.items()]


# Kullanıcının göremediği kanalları istatistikten çıkarır. Gizli kanal adları ve yoğunluğu sızmaz.
# Çağıran: Stats.server_card, Stats.member_card.
def visible(i, channels):
    """Komutu kullanan kişinin göremediği kanalların adını ve süresini gizle."""

    # Tek kanal satırının kullanıcıya görünür olup olmadığını denetler. Geçici odaların ortak
    # toplamına izin verir.
    # Çağıran: visible.
    def allowed(row):
        if row["id"] == "0":
            return True
        channel = i.guild.get_channel(int(row["id"]))
        return bool(channel and channel.permissions_for(i.user).view_channel)

    return [row for row in channels if allowed(row)]


# En çok on satırı sıra numarası veya madalyayla yazar.
# Çağıran: Stats.server_card, Stats.member_card.
def lines(rows, text):
    """En fazla on satırı madalyalı liste olarak yaz."""
    places = ["🥇", "🥈", "🥉"]
    return "\n".join(
        f"{places[n] if n < 3 else f'`{n + 1:>2}`'} {text(row)}" for n, row in enumerate(rows[:10])
    )


# Kanal adını ve değerini birimiyle yazar. Silinen geçici odaları ortak adla gösterir.
# Çağıran: Stats.server_card, Stats.member_card.
# Kullandığı: services.stats_report.show.
def where(row, unit):
    """Kanal satırı. Geçici odaların toplamı ortak adla görünür."""
    name = row["name"] if row["id"] == "0" else f"<#{row['id']}>"
    return f"{name} · **{report.show(row['value'], unit)}**"


# Ayrıntılı ses, mesaj, tepki ve komut istatistiklerini toplar ve gösterir. Kalıcı kayıt işini
# Recorder yapar.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Stats(commands.Cog):
    # Recorder nesnesini botun veritabanına bağlar.
    # Kullandığı: services.stats.Recorder.
    def __init__(self, bot):
        """Kayıt nesnesini botun veri deposuna bağla."""
        self.bot = bot
        self.data = Recorder(bot.store)

    # Bileşen kaldırılırken ses örneklemesini durdurur.
    # Çağıran: modül kaldırılınca discord.py.
    # Kullandığı: Stats.tick.
    def cog_unload(self):
        """Modül kaldırılırken ses örneklemesini durdur."""
        self.tick.cancel()

    # Ses örnekleme döngüsünü bir kez başlatır.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: Stats.tick.
    @commands.Cog.listener()
    async def on_ready(self):
        """Ses örneklemesini bağlantı hazırken başlat."""
        if not self.tick.is_running():
            self.tick.start()

    # Etkin ses kayıtlarını temizler, bağlantının koptuğu süre üyelere yazılmaz.
    # Çağıran: Discord olayı on_disconnect.
    @commands.Cog.listener()
    async def on_disconnect(self):
        """Görülmeyen süreyi kimseye yazma."""
        self.data.active.clear()

    # Seste bulunanların o ana kadarki süresini kaydeder ve bot olmayan kişi sayısını verir.
    # Çağıran: Stats.tick, Stats.on_voice_state_update, Stats.stats.
    def sample(self, guild):
        """Ses süresini güncelle ve seste bulunan kişi sayısını döndür."""
        if guild.id not in self.bot.allowed or guild.unavailable:
            self.data.active.pop(guild.id, None)
            return None
        people = self.data.snapshot(guild)
        self.data.voice(guild.id, people)
        return sum(not row[2] for row in people.values())

    # Ses sürelerini ve sunucu büyüklüğünü yirmi saniyede bir yazar. Ani kapanmada kaybı bu süreyle
    # sınırlar.
    # Çağıran: zamanlayıcı (seconds=20), Stats.cog_unload, Stats.on_ready.
    # Kullandığı: Stats.sample.
    @tasks.loop(seconds=20)
    @resilient
    async def tick(self):
        """Süreyi kısa aralıklarla yaz. Ani kapanmada en çok 20 saniye kaybolur."""
        if self.bot.is_ready():
            for guild in self.bot.guilds:
                size = self.sample(guild)
                if size is not None:
                    self.data.server(guild.id, None, guild.member_count, size)

    # Oda, mikrofon veya yayın değişince önceki durumun süresini hemen kapatır.
    # Çağıran: Discord olayı on_voice_state_update.
    # Kullandığı: Stats.sample.
    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        """Oda, mikrofon veya yayın değişince önceki durumun süresini kapat."""
        if self.bot.is_ready():
            self.sample(member.guild)

    # Tepkiyi verene ve mesaj yazarına sayar, bot hesaplarını atlar.
    # Çağıran: Discord olayı on_raw_reaction_add.
    # Kullandığı: services.stats.Recorder.reaction.
    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload):
        """Üyelerin verdiği ve aldığı tepkileri say."""
        if payload.guild_id not in self.bot.allowed or not payload.member or payload.member.bot:
            return
        guild = self.bot.get_guild(payload.guild_id)
        author = guild and guild.get_member(payload.message_author_id or 0)
        self.data.reaction(
            payload.guild_id,
            payload.user_id,
            payload.message_id,
            str(payload.emoji),
            author.id if author and not author.bot else None,
        )

    # Başarıyla tamamlanan komutları üye bazında sayar.
    # Çağıran: Discord olayı on_app_command_completion.
    @commands.Cog.listener()
    async def on_app_command_completion(self, interaction, command):
        """Başarılı komutları üye bazında say."""
        if interaction.guild_id in self.bot.allowed and not interaction.user.bot:
            self.data.command(interaction.guild_id, interaction.user.id, command.qualified_name)

    # Günlük katılım sayısını artırır.
    # Çağıran: Discord olayı on_member_join.
    @commands.Cog.listener()
    async def on_member_join(self, member):
        """Günlük katılımı say."""
        if member.guild.id in self.bot.allowed and not member.bot:
            self.data.server(member.guild.id, "joins", member.guild.member_count)

    # Günlük ayrılma sayısını artırır.
    # Çağıran: Discord olayı on_raw_member_remove.
    @commands.Cog.listener()
    async def on_raw_member_remove(self, payload):
        """Günlük ayrılmayı say."""
        guild = self.bot.get_guild(payload.guild_id)
        if guild and guild.id in self.bot.allowed and not payload.user.bot:
            self.data.server(guild.id, "leaves", guild.member_count)

    # Sunucu liderlerini veya seçilen üyenin ayrıntılarını gösterir. Uzun sorguyu ayrı bağlantıda
    # çalıştırır, bot beklemez.
    # Çağıran: Discord'da /istatistik komutu.
    # Kullandığı: database.store.Denied, Stats.sample, services.stats_report.window,
    # services.stats_report.location, services.stats_report.run ve 5 yer daha.
    @ac.command(
        name="istatistik",
        description="Ses ve mesaj liderlerini, kanal sürelerini veya bir üyenin ayrıntılarını gösterir.",
    )
    @ac.rename(member="üye", period="dönem")
    @ac.describe(
        member="Kanal kanal süresini görmek istediğin üye", period="Takvim dönemi, varsayılan hafta"
    )
    @ac.choices(period=periods)
    async def stats(self, interaction, member: discord.Member | None = None, period: str = "week"):
        """Ses ve mesaj liderlerini, kanal sürelerini veya bir üyenin ayrıntılarını gösterir."""
        i = interaction
        if i.guild_id not in i.client.allowed:
            raise Denied("Sunucu etkin değil.")
        if member and member.bot:
            raise Denied("Botların istatistiği tutulmaz.")
        self.sample(i.guild)
        span = report.window({"period": period})
        path = report.location(self.bot.store.db)
        # Yıllık sorgu üç saniyelik yanıt süresini aşabilir.
        await i.response.defer(ephemeral=True, thinking=True)
        if member:
            data = await report.run(
                self.bot.store.db, path, report.member, i.guild_id, span, member.id
            )
            card = self.member_card(i, member, data)
        else:
            data = await report.run(self.bot.store.db, path, report.server, i.guild_id, span)
            card = self.server_card(i, data)
        since = data["since"]
        started = f"{since[8:]}.{since[5:7]}.{since[:4]}" if since else "bugün"
        card.set_footer(text=f"{span.label}  •  Ayrıntılı kayıt başlangıcı {started}")
        await personal(i, embed=card, mode="followup", seconds=INFO)

    # Toplamları, liderleri ve görünür kanalları tek kartta gösterir.
    # Çağıran: Stats.stats.
    # Kullandığı: core.presentation.command_card, services.stats_report.show,
    # services.stats_report.leaders, lines, visible ve 1 yer daha.
    def server_card(self, i, data):
        """Dönemin ses, mesaj ve kanal liderleri."""
        card = command_card(i, "Sunucu istatistikleri", "")
        total = data["totals"]
        card.description = (
            f"💬 **{report.show(total['messages'], 'n')}** mesaj  ·  "
            f"🔊 **{report.show(total['voice'], 'time')}** ses  ·  "
            f"👥 **{total['people']}** aktif üye"
            if total["people"]
            else "Bu dönemde henüz kayıt yok."
        )
        for key, title in (
            ("voice", "🔊 Seste en çok kalanlar"),
            ("messages", "💬 Mesaj liderleri"),
        ):
            unit = report.METRICS[key][1]
            top = report.leaders(data["people"], key)
            if top:
                body = lines(top, lambda r, u=unit: f"<@{r[0]}> · **{report.show(r[1], u)}**")
                card.add_field(name=title, value=body)
        for key, title, unit in (
            ("voiceRooms", "🎧 En dolu ses kanalları", "time"),
            ("textRooms", "📝 En yoğun sohbetler", "n"),
        ):
            rooms = visible(i, data[key])[:5]
            if rooms:
                card.add_field(
                    name=title, value=lines(rooms, lambda r, u=unit: where(r, u)), inline=False
                )
        return card

    # Üyenin süre, mesaj, kanal ve saat bilgilerini gösterir. Kiminle vakit geçirdiğini yalnızca
    # üyenin kendisine açar.
    # Çağıran: Stats.stats.
    # Kullandığı: core.presentation.command_card, services.stats_report.show, visible, lines,
    # where.
    def member_card(self, i, member, data):
        """Üyenin kanal kanal süresi ve alışkanlıkları."""
        card = command_card(i, member.display_name, "")
        card.set_thumbnail(url=member.display_avatar.url)
        values, ranks = data["values"], data["ranks"]
        if not any(values.values()):
            card.description = "Bu dönemde henüz kayıt yok."
            return card
        for key in ("voice", "messages", "longest", "days"):
            label, unit = report.METRICS[key]
            place = f" · #{ranks[key]}" if values[key] else ""
            card.add_field(name=label, value=f"**{report.show(values[key], unit)}**{place}")
        # Bir dakikadan kısa süreler "0 dk" görünür, onları yazma.
        modes = [
            f"{icon} {report.METRICS[key][0]} · **{report.show(values[key], 'time')}**"
            + (f" · %{values[key] * 100 / values['voice']:.0f}" if values["voice"] else "")
            for key, icon in (("muted", "🔇"), ("deaf", "🙉"), ("stream", "📺"), ("video", "📷"))
            if values[key] >= 60
        ]
        if modes:
            card.add_field(name="🎚️ Ses durumu", value="\n".join(modes), inline=False)
        for key, title, unit in (
            ("voiceRooms", "🎧 Hangi ses kanalında ne kadar", "time"),
            ("textRooms", "📝 Hangi kanalda kaç mesaj", "n"),
        ):
            rooms = visible(i, data[key])
            if rooms:
                card.add_field(
                    name=title, value=lines(rooms, lambda r, u=unit: where(r, u)), inline=False
                )
        # Kiminle vakit geçirdiği yalnızca üyenin kendisine görünür.
        if data["friends"] and member.id == i.user.id:
            card.add_field(
                name="🤝 Seste en çok kiminle",
                value=lines(
                    data["friends"][:5],
                    lambda r: f"<@{r[0]}> · **{report.show(r[1], 'time')}**",
                ),
                inline=False,
            )
        peak = data["peak"]
        if peak is not None:
            card.description = f"En hareketli saati **{peak:02}.00–{(peak + 1) % 24:02}.00**"
        return card
