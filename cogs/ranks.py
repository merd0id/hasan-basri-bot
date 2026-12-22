"""Mesaj ve ses puanlarının takibi ve sıralama ekranları."""

import asyncio
import json
import re
import time
from collections import defaultdict, deque
from datetime import date, timedelta
from hashlib import blake2s
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands, tasks

from core.config import BOT_NAME
from core.loops import resilient
from core.permissions import access
from core.presentation import command_card
from core.screens import INFO, personal
from core.theme import ACCENT
from core.ui import reply
from database.community import close_month
from database.store import Denied
from services.avatars import member_photo
from services.canvas import grouped
from services.cards import activity_chart, monthly_scores, render
from services.ranking import (
    METRICS,
    MONTHS,
    PERIODS,
    Ranking,
    Score,
    bounds,
    duration,
    level,
    placement,
    streak,
    today,
)
from services.social_cards import leaderboard_card, rank_card

periods = [ac.Choice(name=name, value=key) for key, name in PERIODS.items()]
metrics = [ac.Choice(name=name, value=key) for key, name in METRICS.items()]


def anchor_date(value):
    """Dönemin referans tarihini bul."""
    if not value:
        return today()
    try:
        day = date.fromisoformat(value)
        if 2000 <= day.year <= today().year and day <= today():
            return day
    except ValueError:
        pass
    raise Denied("Geçerli bir tarih seç. Örnek • 2026-12-18")


def eligible(room):
    """Ses puanı alabilecek üyeleri seç."""
    users = set()
    for member in room.members:
        state = member.voice
        if (
            not member.bot
            and state
            and not (state.self_deaf or state.deaf or state.afk or state.suppress)
        ):
            users.add(member.id)
    return users if len(users) >= 2 else set()


def readable(score, metric):
    """Süre veya puanı ölçüte göre biçimlendir."""
    if metric == "seconds":
        return duration(score.seconds)
    return f"{getattr(score, metric)} {METRICS[metric].lower() if metric != 'xp' else 'XP'}"


def scope(interaction):
    """İzin verilen sunucunun kimliğini döndür."""
    if not interaction.guild or interaction.guild_id not in interaction.client.allowed:
        raise Denied("Bu sunucu etkin değil.")
    return interaction.guild_id


def period_label(period, anchor):
    """Dönem için kullanıcıya gösterilecek başlığı oluştur."""
    if period == "all":
        return PERIODS[period]
    start, end = bounds(period, anchor)
    return f"{start:%d.%m.%Y} – {min(today(), end - timedelta(days=1)):%d.%m.%Y}"


def progress(score):
    """Seviye eşiğine kalan XP bilgisini hesapla."""
    current = level(score.xp)
    goal = 100 * current**2
    base = 100 * (current - 1) ** 2
    blocks = (score.xp - base) * 15 // (goal - base)
    return f"Seviye {current}  •  {score.xp} XP\n{'▰' * blocks}{'▱' * (15 - blocks)}  {goal - score.xp} XP kaldı"


def board(scores, metric, page=0):
    """Sıralama görünümünü oluştur."""
    return board_page(ordered(scores, metric), metric, page)


def ordered(scores, metric):
    """Puanları seçilen ölçüte göre sırala."""
    return sorted(
        (s for s in scores if getattr(s, metric)), key=lambda s: (-getattr(s, metric), s.user)
    )


def board_page(leaders, metric, page):
    """Sıralamanın tek sayfasını hazırla."""
    return (
        "\n".join(
            f"**{placement(leaders, s, metric)}**  <@{s.user}>  ·  {readable(s, metric)}"
            for s in leaders[page * 10 : page * 10 + 10]
        )
        or "Bu dönem için kayıt yok."
    )


class Leaderboard(discord.ui.View):
    def __init__(self, interaction, scores, period, metric, anchor):
        """Dönem ve ölçüte göre gezinilecek puan listesini hazırla."""
        super().__init__(timeout=300)
        self.original = interaction
        self.actor = interaction.user.id
        self.metric = metric
        self.title = f"{METRICS[metric]}  /  {PERIODS[period]}"
        self.dates = period_label(period, anchor)
        self.scores = ordered(scores, metric)
        self.page = 0
        self.pages = max(1, (len(self.scores) + 9) // 10)
        index = next((j for j, s in enumerate(self.scores) if s.user == self.actor), None)
        self.mine = None if index is None else index // 10
        own = Score(self.actor) if index is None else self.scores[index]
        self.summary = f"Sen  •  {placement(scores, own, metric)}  •  {readable(own, metric)}"

    def card(self, image=False):
        """Geçerli sıralama kartını oluştur. image açıksa listeyi görsele bırak."""
        self.previous.disabled = self.page == 0
        self.next_page.disabled = self.page == self.pages - 1
        self.personal.disabled = self.mine is None or self.mine == self.page
        if image:
            card = command_card(self.original, self.title, self.summary)
            card.set_image(url="attachment://siralama.png")
        else:
            body = board_page(self.scores, self.metric, self.page)
            card = command_card(
                self.original, self.title, f"{self.dates}\n\n{body}\n\n{self.summary}"
            )
        return card.set_footer(
            text=f"Sayfa {self.page + 1} / {self.pages}  •  {len(self.scores)} kişi  •  Yenilemek için /sıralama"
        )

    async def picture(self, i):
        """Geçerli sayfanın görselini hazırla. Üretilemezse None döndür."""
        leaders = self.scores[self.page * 10 : self.page * 10 + 10]
        members = [i.guild.get_member(s.user) for s in leaders]
        photos = await asyncio.gather(*(member_photo(m) for m in members))
        rows = [
            (
                placement(self.scores, s, self.metric),
                m.display_name if m else "Ayrılmış üye",
                readable(s, self.metric),
                photo,
                s.user == self.actor,
            )
            for s, m, photo in zip(leaders, members, photos, strict=True)
        ]
        try:
            buffer = await asyncio.to_thread(leaderboard_card, self.title, self.dates, rows)
        except (OSError, ValueError):
            return None
        return discord.File(buffer, filename="siralama.png", description=self.title)

    def pictured(self, i):
        """Görsel için kayıt ve Dosya Ekle izni gerekir."""
        return bool(self.scores) and i.app_permissions.attach_files

    async def interaction_check(self, i):
        """Etkileşimi işleme almadan önce erişimi denetle."""
        return i.user.id == self.actor and i.guild_id in i.client.allowed

    async def change(self, i, target):
        """Sıralama görünümünü değiştir."""
        self.page = max(0, min(target, self.pages - 1))
        if not self.pictured(i):
            # Önceki sayfa görselse eski ek mesajda kalmasın.
            return await i.response.edit_message(embed=self.card(), view=self, attachments=[])
        # Avatar indirme üç saniyelik yanıt süresini aşabilir.
        await i.response.defer()
        file = await self.picture(i)
        await i.edit_original_response(
            embed=self.card(file is not None), view=self, attachments=[file] if file else []
        )

    @discord.ui.button(label="Önceki", emoji="◀️")
    async def previous(self, i, button):
        """Bir önceki sıralama sayfasına git."""
        await self.change(i, self.page - 1)

    @discord.ui.button(emoji="🏅", label="Sıram", style=discord.ButtonStyle.primary)
    async def personal(self, i, button):
        """Üyenin kendi sırasını göster."""
        if self.mine is not None:
            await self.change(i, self.mine)

    @discord.ui.button(label="Sonraki", emoji="▶️")
    async def next_page(self, i, button):
        """Sonraki sıralama sayfasına git."""
        await self.change(i, self.page + 1)


def summary_pages(member, score, rank, year, days):
    """Etkinlik özetini sayfalara böl."""
    months = monthly_scores(days)
    peak = max(months)
    best = max(days, key=lambda day: days[day].xp)
    style = (
        "Sohbetin kalbi"
        if score.messages * 10 + score.adjustment > score.seconds // 30
        else "Ses odalarının müdavimi"
    )
    if not score.days:
        style = "Topluluk destekçisi"
    pages = [
        (
            "Senin yılın",
            f"**{member.display_name}**\n{style}\n\n**{score.xp} XP**  •  Sunucuda {rank}\n{score.days} ayrı günde buradaydın.",
        ),
        (
            "Sohbet ve ses",
            f"**{score.messages}** puanlı mesaj  •  {score.messages * 10 + score.adjustment} XP\n**{duration(score.seconds)}** birlikte vakit  •  {score.seconds // 30} XP\nEtiket ödülleri • **{score.bonus} XP**\n\nEn uzun serin **{streak(d for d, v in days.items() if v.days)} gün**.",
        ),
        (
            "Zirve günün",
            f"**{best.day} {MONTHS[best.month - 1]}**  •  {days[best].xp} XP\n{days[best].messages} puanlı mesaj  •  {duration(days[best].seconds)} ses\n\nEn çok XP kazandığın ay **{MONTHS[months.index(peak)]}**.",
        ),
        (
            "Ay ay etkinliğin",
            "\n".join(
                f"{MONTHS[index][:3]}  {'▰' * int(12 * value / max(1, peak)) or '·'}  {value} XP"
                for index, value in enumerate(months)
            ),
        ),
    ]
    return [
        discord.Embed(title=f"🎆  {year}  /  {title}", description=body, color=ACCENT).set_footer(
            text=f"{BOT_NAME}   •   {index + 1}/4   •   Kayıtlı etkinlikler"
        )
        for index, (title, body) in enumerate(pages)
    ]


class Recap(discord.ui.View):
    def __init__(self, pages):
        """Özet sayfalarını aynı mesajda gezinmek için sakla."""
        super().__init__(timeout=300)
        self.pages = pages
        self.index = 0

    async def turn(self, interaction, step):
        """Özet sayfasını değiştir."""
        self.index = (self.index + step) % len(self.pages)
        await interaction.response.edit_message(embed=self.pages[self.index], view=self)

    @discord.ui.button(label="Geri", emoji="◀️")
    async def previous(self, interaction, button):
        """Önceki özeti göster."""
        await self.turn(interaction, -1)

    @discord.ui.button(label="İleri", emoji="▶️", style=discord.ButtonStyle.primary)
    async def forward(self, interaction, button):
        """Sonraki özeti göster."""
        await self.turn(interaction, 1)


class Ranks(commands.Cog):
    def __init__(self, bot):
        """Sunucu puanlarını botun veri deposuna bağla."""
        self.bot = bot
        self.data = Ranking(bot.store)
        self.closed_month = {}
        self.recent = defaultdict(lambda: deque(maxlen=6))

    @commands.Cog.listener()
    async def on_ready(self):
        """Ses takibini bağlantı hazırken başlat."""
        if not self.tick.is_running():
            self.tick.start()

    @commands.Cog.listener()
    async def on_disconnect(self):
        """Bağlantı kesintisinin ses süresine eklenmemesi için izlenen üyeleri sıfırla."""
        self.data.active.clear()

    def cog_unload(self):
        """Modül kaldırılırken arka plan işlerini sonlandır."""
        self.tick.cancel()

    def enabled(self, channel):
        """Puan modülünün açık olduğunu denetle."""
        return not self.bot.store.get(channel.guild.id, f"rank_off:{channel.id}")

    def credit_message(self, message):
        """Uygun mesaja puan yaz."""
        exempt = self.bot.store.get(message.guild.id, "xp_exempt")
        if exempt and message.author.get_role(int(exempt)):
            return
        if message.webhook_id or not self.enabled(message.channel):
            return
        guild = message.guild
        if isinstance(message.channel, discord.Thread) and (
            not message.channel.parent or not self.enabled(message.channel.parent)
        ):
            return
        if not message.is_system() and message.type in (
            discord.MessageType.default,
            discord.MessageType.reply,
        ):
            text = " ".join(message.content.casefold().replace("i\u0307", "i").split())
            if (
                sum(c.isalnum() for c in text) < 3
                or text.startswith(("/", "!"))
                or re.search(r"https?://|discord\.gg/", text)
            ):
                return
            key = guild.id, message.author.id
            now = time.monotonic()
            digest = blake2s(text.encode(), digest_size=12).digest()
            if any(old == digest and now - stamp < 300 for old, stamp in self.recent[key]):
                return
            if self.data.message(*key, message.id):
                self.recent[key].append((digest, now))

    def refresh(self, guild):
        """Ses puanına uygun üyeleri yenile."""
        if guild.id not in self.bot.allowed or guild.unavailable:
            self.data.active.pop(guild.id, None)
            return
        participants = set()
        for channel in guild.voice_channels:
            if channel != guild.afk_channel and self.enabled(channel):
                participants.update(eligible(channel))
        exempt = self.bot.store.get(guild.id, "xp_exempt")
        if exempt:
            participants = {
                u
                for u in participants
                if guild.get_member(u) and not guild.get_member(u).get_role(int(exempt))
            }
        self.data.update_voice(guild.id, participants)

    @tasks.loop(seconds=20)
    @resilient
    async def tick(self):
        """Ses süresini dönemsel olarak güncelle."""
        if self.bot.is_ready():
            for guild in self.bot.guilds:
                self.refresh(guild)
                month = today().replace(day=1)
                if guild.id in self.bot.allowed and self.closed_month.get(guild.id) != month:
                    close_month(self.data, guild.id, month)
                    self.closed_month[guild.id] = month

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        """Kanal değişince ses takibini yenile."""
        if self.bot.is_ready():
            self.refresh(member.guild)

    @ac.command(name="seviye", description="Seviyeni, XP ilerlemeni ve sunucu sıranı gösterir.")
    @ac.rename(member="üye")
    @ac.describe(member="Kartını görmek istediğin üye")
    async def profile(self, interaction, member: discord.Member | None = None):
        """Seviyeni, XP ilerlemeni ve sunucu sıranı gösterir."""
        guild = scope(interaction)
        member = member or interaction.user
        self.refresh(interaction.guild)
        scores = self.data.scores(guild)
        score = next((s for s in scores if s.user == member.id), Score(member.id))
        rank = placement(scores, score)
        body = f"{progress(score)}\n\nSıra **{rank}**  •  {score.messages} puanlı mesaj  •  {duration(score.seconds)}"
        await interaction.response.defer(ephemeral=True, thinking=True)
        kwargs = {"embed": command_card(interaction, member.display_name, body)}
        if interaction.app_permissions.attach_files:
            store = interaction.client.store
            photo = await member_photo(member, 256)
            try:
                buffer = await asyncio.to_thread(
                    rank_card,
                    member.display_name,
                    score.xp,
                    rank,
                    photo,
                    store.get(guild, f"theme:{member.id}"),
                    json.loads(store.get(guild, f"palette:{member.id}", "{}")),
                )
                # Aynı bilgileri tekrarlamamak için görsel tek başına gönderilir.
                kwargs = {
                    "file": discord.File(
                        buffer,
                        filename="seviye.png",
                        description=f"{member.display_name} · Seviye {level(score.xp)} · "
                        f"{score.xp} XP · Sıra {rank}",
                    )
                }
            except (OSError, ValueError):
                pass
        await personal(interaction, **kwargs, mode="followup", seconds=INFO)

    async def send_recap(self, interaction, member, score, rank, embed, year, days, view):
        """Yıl özetini görseliyle birlikte gönder."""
        await interaction.response.defer(ephemeral=True, thinking=True)
        kwargs = {"embed": embed, "view": view}
        if interaction.app_permissions.attach_files:
            try:
                buffer = await asyncio.to_thread(
                    render,
                    member.display_name,
                    score,
                    rank,
                    year,
                    days,
                    interaction.client.store.get(interaction.guild_id, f"theme:{member.id}"),
                    json.loads(
                        interaction.client.store.get(
                            interaction.guild_id, f"palette:{member.id}", "{}"
                        )
                    ),
                    await member_photo(member, 256),
                )
                kwargs["file"] = discord.File(buffer, filename=f"hasan-basri-bot-{year}.png")
            except (OSError, ValueError):
                pass
        await personal(interaction, **kwargs, mode="followup", seconds=INFO)

    @ac.command(
        name="sıralama", description="Dönem ve ölçüt seç, sıralamada gez veya kendi sırana git."
    )
    @ac.rename(period="dönem", metric="ölçüt", reference="tarih")
    @ac.describe(
        period="Takvim dönemi",
        metric="Sıralama türü",
        reference="Geçmiş bir dönemi seçmek için YYYY-AA-GG",
    )
    @ac.choices(period=periods, metric=metrics)
    async def leaderboard(
        self, interaction, period: str = "week", metric: str = "xp", reference: str | None = None
    ):
        """Dönem ve ölçüt seç, sıralamada gez veya kendi sırana git."""
        guild = scope(interaction)
        anchor = anchor_date(reference)
        self.refresh(interaction.guild)
        scores = self.data.scores(guild, period, anchor)
        view = Leaderboard(interaction, scores, period, metric, anchor)
        kwargs = {"view": view} if view.pages > 1 else {}
        if not view.pictured(interaction):
            return await personal(interaction, embed=view.card(), **kwargs, seconds=INFO)
        await interaction.response.defer(ephemeral=True, thinking=True)
        file = await view.picture(interaction)
        if file:
            kwargs["file"] = file
        await personal(
            interaction,
            embed=view.card(file is not None),
            **kwargs,
            mode="followup",
            seconds=INFO,
        )

    @ac.command(
        name="enler", description="Dönemin XP, mesaj, ses ve aktif gün liderlerini gösterir."
    )
    @ac.rename(period="dönem", reference="tarih")
    @ac.describe(period="Takvim dönemi", reference="Geçmiş bir dönem için YYYY-AA-GG")
    @ac.choices(period=periods)
    async def winners(self, interaction, period: str = "day", reference: str | None = None):
        """Dönemin XP, mesaj, ses ve aktif gün liderlerini gösterir."""
        guild = scope(interaction)
        anchor = anchor_date(reference)
        self.refresh(interaction.guild)
        scores = self.data.scores(guild, period, anchor)
        lines = [period_label(period, anchor)]
        for key, label in METRICS.items():
            if key == "days" and period == "day":
                continue
            peak = max((getattr(s, key) for s in scores), default=0)
            if peak:
                tied = [s for s in scores if getattr(s, key) == peak]
                users = " · ".join(f"<@{s.user}>" for s in tied[:5])
                if len(tied) > 5:
                    users += f" ve {len(tied) - 5} kişi"
                lines.append(f"**{label}**  /  {readable(tied[0], key)}\n{users}")
        await reply(
            interaction,
            f"Enler  /  {PERIODS[period]}",
            "\n\n".join(lines) if scores else "Bu dönemde henüz kayıt yok.",
        )

    @ac.command(
        name="yılözeti", description="Dört kartta kendi yılını keşfet. Sadece sana görünür."
    )
    @ac.rename(year="yıl")
    @ac.describe(year="Boş bırakırsan bu yılın şu ana kadarki özeti")
    async def recap(self, interaction, year: ac.Range[int, 2000, 9998] | None = None):
        """Dört kartta kendi yılını keşfet. Sadece sana görünür."""
        guild = scope(interaction)
        year = year or today().year
        self.refresh(interaction.guild)
        scores = self.data.scores(guild, "year", date(year, 1, 1))
        member = interaction.user
        score = next((s for s in scores if s.user == member.id), None)
        if not score:
            return await reply(
                interaction, "Yıl özeti", f"{year} yılı için henüz kayıtlı etkinliğin yok."
            )
        days = self.data.calendar(guild, member.id, year)
        rank = placement(scores, score)
        pages = summary_pages(member, score, rank, year, days)
        await self.send_recap(interaction, member, score, rank, pages[0], year, days, Recap(pages))

    @ac.command(
        name="puanayar",
        description="Kurucu bir sohbet veya ses kanalında puan kazanımını açar ya da kapatır.",
    )
    @ac.rename(channel="kanal", enabled="etkin")
    @ac.describe(channel="Puanlama yapılacak kanal", enabled="Kapalıyken yeni XP verilmez.")
    async def settings(
        self, interaction, channel: discord.TextChannel | discord.VoiceChannel, enabled: bool
    ):
        """Kurucu bir sohbet veya ses kanalında puan kazanımını açar ya da kapatır."""
        guild, _, _ = access(interaction, True)
        self.bot.store.put(guild.id, f"rank_off:{channel.id}", None if enabled else "1")
        self.refresh(guild)
        await reply(
            interaction, "Puan ayarı", f"{channel.mention} • {'Açık' if enabled else 'Kapalı'}"
        )

    @ac.command(
        name="xpayar",
        description="Sonraki mesajların XP miktarını, muaf rolü ve seviye duyurularını ayarlar.",
    )
    @ac.describe(
        puan="Mesaj başına XP",
        muaf="Puan kazanmayacak rol",
        kanal="Seviye duyuru kanalı",
        mesaj="Şablon içinde {üye} ve {seviye} kullan",
        kaldır="Muaf rolü veya duyuru kanalını ayardan çıkar",
    )
    async def xpconfig(
        self,
        i,
        puan: ac.Range[int, 1, 100] | None = None,
        muaf: discord.Role | None = None,
        kanal: discord.TextChannel | None = None,
        mesaj: ac.Range[str, 1, 300] | None = None,
        kaldır: Literal["muaf", "kanal"] | None = None,
    ):
        """Sonraki mesajların XP miktarını, muaf rolü ve seviye duyurularını ayarlar."""
        access(i, True)
        for key, value in [
            ("message_xp", puan),
            ("xp_exempt", muaf.id if muaf else None),
            ("level_channel", kanal.id if kanal else None),
            ("level_text", mesaj),
        ]:
            # Yazılmayan alan kayıtlı değerini korur.
            if value is not None:
                self.bot.store.put(i.guild_id, key, value)
        if kaldır:
            self.bot.store.put(
                i.guild_id, {"muaf": "xp_exempt", "kanal": "level_channel"}[kaldır], None
            )

        def saved(key):
            return self.bot.store.get(i.guild_id, key)

        role, channel = saved("xp_exempt"), saved("level_channel")
        await reply(
            i,
            "XP ayarları",
            f"Yeni mesajlar • **{saved('message_xp') or 10} XP**\n"
            f"Muaf rol • {f'<@&{role}>' if role else 'Yok'}\n"
            f"Seviye duyurusu • {f'<#{channel}>' if channel else 'Kapalı'}\n\n"
            "Yazmadığın ayarlar ve önceki puanlar korunur.",
        )

    @ac.command(name="puanbilgi", description="XP kazanma ve seviye kurallarını gösterir.")
    async def rules(self, interaction):
        """XP kazanma ve seviye kurallarını gösterir."""
        scope(interaction)
        await reply(
            interaction,
            "Nasıl seviye atlarım?",
            f"45 saniyede bir özgün mesaj • {self.bot.store.get(interaction.guild_id, 'message_xp', 10)} XP\nEn az iki kişiyle seste her 30 saniye • 1 XP\nAFK odası, sağırlaştırılmış üyeler ve botlar sayılmaz.\nSeviye 2 için 100, seviye 3 için 400 XP gerekir.\nDönemler Türkiye saatine göre hesaplanır. Toplam seviyen sıfırlanmaz.",
        )

    @ac.command(
        name="grafik", description="Son 7 veya 30 günün XP, mesaj veya ses grafiğini gösterir."
    )
    @ac.describe(
        gün="Bugün dahil dönem",
        ölçüt="Grafikte gösterilecek değer",
        sunucu="Kişisel veriler yerine sunucu toplamını göster",
    )
    async def graph(
        self,
        i,
        gün: Literal[7, 30] = 7,
        ölçüt: Literal["XP", "mesaj", "ses"] = "XP",
        sunucu: bool = False,
    ):
        """Son 7 veya 30 günün XP, mesaj veya ses grafiğini gösterir."""
        gid = scope(i)
        self.refresh(i.guild)
        days = [today() - timedelta(days=k) for k in reversed(range(gün))]
        query = """SELECT day,sum(messages),sum(seconds),sum(adjustment+bonus) FROM rank_daily
          WHERE guild=? AND day BETWEEN ? AND ? AND (? OR user=?) GROUP BY day"""
        values = {}
        for dt, msg, seconds, adjust in i.client.store.db.execute(
            query, (gid, days[0].isoformat(), days[-1].isoformat(), sunucu, i.user.id)
        ):
            values[dt] = {"XP": msg * 10 + seconds // 30 + adjust, "mesaj": msg, "ses": seconds}[
                ölçüt
            ]
        series = [values.get(day.isoformat(), 0) for day in days]
        label = {"XP": "Günlük XP", "mesaj": "Puanlı mesaj", "ses": "Seste geçen süre"}[ölçüt]
        total = duration(sum(series)) if ölçüt == "ses" else grouped(sum(series))
        best = days[series.index(max(series))].strftime("%d.%m") if any(series) else "—"
        card = command_card(
            i,
            "Sunucu" if sunucu else "Aktivitem",
            f"{label} • Son {gün} gün\n**Toplam** {total}  ·  **En yoğun gün** {best}",
        )
        if not i.app_permissions.attach_files:
            return await personal(i, embed=card, seconds=INFO)
        await i.response.defer(ephemeral=True, thinking=True)
        buf = await asyncio.to_thread(
            activity_chart, days, series, label, duration if ölçüt == "ses" else grouped
        )
        card.set_image(url="attachment://aktivite.png")
        await personal(
            i,
            embed=card,
            file=discord.File(buf, filename="aktivite.png"),
            mode="followup",
            seconds=INFO,
        )
