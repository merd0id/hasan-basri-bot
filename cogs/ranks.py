"""Mesaj ve ses puanlarının takibi ve sıralama ekranları."""

import asyncio
import json
import re
import time
from collections import defaultdict, deque
from datetime import date, timedelta
from functools import partial
from hashlib import blake2s
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands, tasks

from core.config import BOT_NAME
from core.loops import resilient
from core.permissions import access
from core.presentation import command_card
from core.screens import ERROR, INFO, personal
from core.theme import ACCENT
from core.ui import reply
from database.community import close_month
from database.store import Denied
from services import vakit, vip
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
from services.social_cards import leaderboard_card, leaders_card, rank_card

periods = [ac.Choice(name=name, value=key) for key, name in PERIODS.items()]
metrics = [ac.Choice(name=name, value=key) for key, name in METRICS.items()]
metrics.append(ac.Choice(name="Hepsinin liderleri", value="all"))
# Sıralama kartında gösterilen kişi sayısı ve ölçüt düğmelerinin simgeleri.
TOP = 10
METRIC_EMOJI = {"xp": "⭐", "messages": "💬", "seconds": "🔊", "days": "📅"}


# İki üyenin seviye, XP, mesaj, ses ve sırasını yan yana yazar. Her satırda önde olanı işaretler.
# Çağıran: Ranks.profile.
# Kullandığı: services.ranking.Score, services.ranking.placement, services.ranking.level,
# services.ranking.duration, core.presentation.command_card.
def versus(i, scores, first, second):
    """İki üyeyi karşılaştıran kart."""
    found = {s.user: s for s in scores}
    pair = [found.get(m.id, Score(m.id)) for m in (first, second)]
    ranks = [placement(scores, s) for s in pair]
    rows = [
        ("Seviye", [level(s.xp) for s in pair], str),
        ("XP", [s.xp for s in pair], grouped),
        ("Mesaj", [s.messages for s in pair], grouped),
        ("Ses", [s.seconds for s in pair], duration),
        ("Aktif gün", [s.days for s in pair], str),
    ]
    card = command_card(i, "Karşılaştırma", "🔸 işareti o alanda önde olanı gösterir.")
    for n, member in enumerate((first, second)):
        lines = [f"Sıra · **{ranks[n]}**"]
        for name, values, show in rows:
            lead = " 🔸" if values[n] > values[1 - n] else ""
            lines.append(f"{name} · **{show(values[n])}**{lead}")
        card.add_field(name=member.display_name[:256], value="\n".join(lines))
    return card


# Yazılan tarihi doğrular, boşsa bugünü kullanır. Gelecek tarihleri ve yanlış biçimi reddeder.
# Çağıran: Ranks.leaderboard.
# Kullandığı: services.ranking.today, database.store.Denied.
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


# Ses kanalında puan alabilecek üyeleri bulur. En az iki etkin kişi istediği için tek başına
# beklemek puan kazandırmaz.
# Çağıran: Ranks.refresh.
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


# Ölçütün değerini süre, XP veya adet olarak yazar.
# Çağıran: top_lines, winner_line, Leaderboard, Leaderboard.picture, Ranks.leaders.
# Kullandığı: services.ranking.duration.
def readable(score, metric):
    """Süre veya puanı ölçüte göre biçimlendir."""
    if metric == "seconds":
        return duration(score.seconds)
    return f"{getattr(score, metric)} {METRICS[metric].lower() if metric != 'xp' else 'XP'}"


# Komutun izinli sunucuda çalıştığını doğrular ve sunucu kimliğini verir.
# Çağıran: Ranks.profile, Ranks.leaderboard, Ranks.recap, Ranks.rules ve 1 yer daha.
# Kullandığı: database.store.Denied.
def scope(interaction):
    """İzin verilen sunucunun kimliğini döndür."""
    if not interaction.guild or interaction.guild_id not in interaction.client.allowed:
        raise Denied("Bu sunucu etkin değil.")
    return interaction.guild_id


# Sıralama döneminin başlangıç ve bitiş tarihini yazar. Süren dönemde bitiş olarak bugünü gösterir.
# Çağıran: winners, Leaderboard, Ranks.leaders.
# Kullandığı: services.ranking.bounds, services.ranking.today.
def period_label(period, anchor):
    """Dönem için kullanıcıya gösterilecek başlığı oluştur."""
    if period == "all":
        return PERIODS[period]
    start, end = bounds(period, anchor)
    return f"{start:%d.%m.%Y} – {min(today(), end - timedelta(days=1)):%d.%m.%Y}"


# Seviyeyi, dolan çubuğu ve sonraki seviyeye kalan XP miktarını hazırlar.
# Çağıran: Ranks.profile.
# Kullandığı: services.ranking.level, services.ranking.Score.xp.
def progress(score):
    """Seviye eşiğine kalan XP bilgisini hesapla."""
    current = level(score.xp)
    goal = 100 * current**2
    base = 100 * (current - 1) ** 2
    blocks = (score.xp - base) * 15 // (goal - base)
    return f"Seviye {current}  •  {score.xp} XP\n{'▰' * blocks}{'▱' * (15 - blocks)}  {goal - score.xp} XP kaldı"


# Puanları sıralayıp ilk onu metne çevirir.
# Kullandığı: top_lines, ordered.
def board(scores, metric):
    """Sıralama görünümünü oluştur."""
    return top_lines(ordered(scores, metric), metric)


# Sıfır puanlıları çıkarıp seçilen ölçüte göre sıralar. Eşitlikte üye kimliğini kullanarak
# satırların yer değiştirmesini önler.
# Çağıran: board, Leaderboard.
def ordered(scores, metric):
    """Puanları seçilen ölçüte göre sırala."""
    return sorted(
        (s for s in scores if getattr(s, metric)), key=lambda s: (-getattr(s, metric), s.user)
    )


# Hazır sıralamanın ilk on kişisini yazar.
# Çağıran: board, Leaderboard.card.
# Kullandığı: services.ranking.placement, readable.
def top_lines(leaders, metric):
    """İlk on kişinin listesini hazırla."""
    return (
        "\n".join(
            f"**{placement(leaders, s, metric)}**  <@{s.user}>  ·  {readable(s, metric)}"
            for s in leaders[:TOP]
        )
        or "Bu dönem için kayıt yok."
    )


# Her ölçütün en yüksek değerini paylaşan üyeleri bulur. Tek günde herkesin aktif günü 1 olduğu için
# o ölçüt günlük dönemde atlanır.
# Çağıran: winners, Ranks.leaders.
def peaks(scores, period):
    """Ölçütleri ve birincilerini sırayla döndür."""
    found = []
    for key in METRICS:
        if key == "days" and period == "day":
            continue
        peak = max((getattr(s, key) for s in scores), default=0)
        if peak:
            found.append((key, [s for s in scores if getattr(s, key) == peak]))
    return found


# Bir ölçütün birincilerini etiketleyerek yazar. Eşit puanlılar birlikte yazılır.
# Çağıran: winners, Ranks.leaders.
# Kullandığı: readable.
def winner_line(key, tied):
    """Tek ölçütün başlığını, değerini ve birincilerini yaz."""
    users = " · ".join(f"<@{s.user}>" for s in tied[:5])
    if len(tied) > 5:
        users += f" ve {len(tied) - 5} kişi"
    return f"**{METRICS[key]}**  /  {readable(tied[0], key)}\n{users}"


# Her ölçütün birincilerini tek metinde toplar. Görsel gönderilemediğinde kullanılır.
# Çağıran: Ranks.leaders.
# Kullandığı: period_label, peaks, winner_line.
def winners(scores, period, anchor):
    """Her ölçütün liderlerini tek metinde topla. Eşit puanlar aynı sırayı paylaşır."""
    found = peaks(scores, period)
    if not found:
        return "Bu dönemde henüz kayıt yok."
    return "\n\n".join([period_label(period, anchor), *(winner_line(*row) for row in found)])


# Seçilen ölçütün ilk onunu gösterir, düğmelerle diğer ölçütlere geçer.
# Kullanan: Ranks.leaderboard.
# Temel sınıf: discord.ui.View.
class Leaderboard(discord.ui.View):
    # Dönemin puanlarını saklar ve ölçüt düğmelerini kurar. Tek günde herkesin aktif günü 1 olduğu
    # için o düğme günlük dönemde yalnızca ölçüt özellikle seçilmişse çıkar.
    # Kullandığı: period_label, Leaderboard.select.
    def __init__(self, interaction, scores, period, metric, anchor):
        """Dönemin puanlarını ve ölçüt düğmelerini hazırla."""
        super().__init__(timeout=300)
        self.original = interaction
        self.actor = interaction.user.id
        # Kanala yazılan kartta "Sen" herkese başka anlam taşır, üyenin etiketi kullanılır.
        self.public = "post" in getattr(interaction, "extras", {})
        self.everyone = scores
        self.period = period
        self.dates = period_label(period, anchor)
        self.buttons = {}
        for key, emoji in METRIC_EMOJI.items():
            if key == "days" and period == "day" and metric != "days":
                continue
            button = discord.ui.Button(label=METRICS[key], emoji=emoji)
            button.callback = partial(self.change, target=key)
            self.buttons[key] = button
            self.add_item(button)
        self.select(metric)

    # Ölçütü değiştirip sıralamayı ve komutu yazan üyenin yerini yeniden hesaplar. Açık ölçütün
    # düğmesi kapanır.
    # Çağıran: Leaderboard, Leaderboard.change.
    # Kullandığı: ordered, services.ranking.Score, services.ranking.placement, readable.
    def select(self, metric):
        """Gösterilecek ölçütü seç."""
        self.metric = metric
        self.title = f"{METRICS[metric]}  /  {PERIODS[self.period]}"
        self.scores = ordered(self.everyone, metric)
        index = next((j for j, s in enumerate(self.scores) if s.user == self.actor), None)
        # İlk ondaki üye listede zaten görünür, sırası altta yinelenmez.
        self.outside = self.scores[index] if index is not None and index >= TOP else None
        self.summary = ""
        if self.outside:
            place = placement(self.scores, self.outside, metric)
            who = f"<@{self.actor}>" if self.public else "Sen"
            self.summary = f"{who}  •  **{place}**  •  {readable(self.outside, metric)}"
        elif index is None and self.scores:
            self.summary = (
                f"<@{self.actor}> bu sıralamada henüz yer almıyor."
                if self.public
                else "Bu sıralamada henüz yerin yok."
            )
        for key, button in self.buttons.items():
            button.disabled = key == metric
            button.style = (
                discord.ButtonStyle.primary if key == metric else discord.ButtonStyle.secondary
            )

    # Sıralama kartını hazırlar. Görsel varsa listeyi ve üyenin sırasını metinde yinelemez.
    # Çağıran: Leaderboard.change, Ranks.leaderboard.
    # Kullandığı: core.presentation.command_card, top_lines.
    def card(self, image=False):
        """Geçerli sıralama kartını oluştur. image açıksa listeyi görsele bırak."""
        if image:
            card = command_card(self.original, self.title, "" if self.outside else self.summary)
            card.set_image(url="attachment://siralama.png")
        else:
            parts = [self.dates, top_lines(self.scores, self.metric), self.summary]
            card = command_card(self.original, self.title, "\n\n".join(filter(None, parts)))
        return card.set_footer(
            text=f"İlk {TOP}  •  Sıralamada {len(self.scores)} kişi  •  Yenilemek için /sıralama"
        )

    # İlk on üyenin, gerekiyorsa komutu yazanın avatarını alıp sıralama görselini üretir. Çizim
    # başarısızsa metin kartına dönülür.
    # Çağıran: Leaderboard.change, Ranks.leaderboard.
    # Kullandığı: services.avatars.member_photo, services.ranking.placement, readable,
    # services.social_cards.leaderboard_card.
    async def picture(self, i):
        """İlk onun görselini hazırla. Üretilemezse None döndür."""
        # Avatarlar inerken başka düğmeye basılabilir, bu görselin ölçütü değişmemeli.
        scores, metric, title, outside = self.scores, self.metric, self.title, self.outside
        shown = scores[:TOP] + ([outside] if outside else [])
        members = [i.guild.get_member(s.user) for s in shown]
        photos = await asyncio.gather(*(member_photo(m) for m in members))
        rows = [
            (
                placement(scores, s, metric),
                m.display_name if m else "Ayrılmış üye",
                readable(s, metric),
                photo,
                s.user == self.actor,
            )
            for s, m, photo in zip(shown, members, photos, strict=True)
        ]
        try:
            buffer = await asyncio.to_thread(
                leaderboard_card, title, self.dates, rows[:TOP], rows[TOP] if outside else None
            )
        except (OSError, ValueError):
            return None
        return discord.File(buffer, filename="siralama.png", description=title)

    # Görsel üretmek için kayıt ve dosya ekleme izni bulunduğunu denetler.
    # Çağıran: Leaderboard.change, Ranks.leaderboard.
    def pictured(self, i):
        """Görsel için kayıt ve Dosya Ekle izni gerekir."""
        return bool(self.scores) and i.app_permissions.attach_files

    # Düğmeleri yalnızca sıralamayı açan üyeye, izinli sunucuda kullandırır. Kanaldaki kartta
    # başkası basarsa ne yapacağını kişisel yanıtla söyler.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: core.screens.personal.
    async def interaction_check(self, i):
        """Etkileşimi işleme almadan önce erişimi denetle."""
        if i.guild_id not in i.client.allowed:
            return False
        if i.user.id == self.actor:
            return True
        if self.public:
            await personal(
                i,
                "Bu kartı başka bir üye açtı. Kendi sıralaman için /sıralama kullan.",
                seconds=ERROR,
            )
        return False

    # Seçilen ölçütü açar ve görseli yeniler. Görsel hazırlanırken Discord yanıt süresi dolmasın
    # diye isteği önce kabul eder.
    # Çağıran: ölçüt düğmesine basılması.
    # Kullandığı: Leaderboard.select, Leaderboard.pictured, Leaderboard.card, Leaderboard.picture.
    async def change(self, i, target):
        """Sıralamanın ölçütünü değiştir."""
        self.select(target)
        if not self.pictured(i):
            # Önceki ölçüt görselse eski ek mesajda kalmasın.
            return await i.response.edit_message(embed=self.card(), view=self, attachments=[])
        # Avatar indirme üç saniyelik yanıt süresini aşabilir.
        await i.response.defer()
        file = await self.picture(i)
        # Bu sırada başka ölçüt seçildiyse geç kalan görsel yenisinin üzerine yazılmaz.
        if self.metric != target:
            return
        await i.edit_original_response(
            embed=self.card(file is not None), view=self, attachments=[file] if file else []
        )


# Üyenin yıllık etkinliğini dört özet kartına böler. Zirve gününü, serisini ve aylık dağılımını
# hesaplar.
# Çağıran: Ranks.recap.
# Kullandığı: services.cards.monthly_scores, services.ranking.Score.xp, services.ranking.duration,
# services.ranking.streak.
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
            f"**{score.messages}** puanlı mesaj  •  {score.messages * 10 + score.adjustment} XP\n**{duration(score.seconds)}** birlikte vakit  •  {score.seconds // 30} XP\nÖdül ve takviye bonusu • **{score.bonus} XP**\n\nEn uzun serin **{streak(d for d, v in days.items() if v.days)} gün**.",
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


# Yıl özetindeki kartlar arasında geçişi sağlar.
# Kullanan: Ranks.recap.
# Temel sınıf: discord.ui.View.
class Recap(discord.ui.View):
    # Hazır kartları saklar ve ilk karttan başlar.
    def __init__(self, pages):
        """Özet sayfalarını aynı mesajda gezinmek için sakla."""
        super().__init__(timeout=300)
        self.pages = pages
        self.index = 0

    # Kart sırasını istenen yönde değiştirir, sonda başa döner.
    # Çağıran: Recap.previous, Recap.forward.
    async def turn(self, interaction, step):
        """Özet sayfasını değiştir."""
        self.index = (self.index + step) % len(self.pages)
        await interaction.response.edit_message(embed=self.pages[self.index], view=self)

    # Özetin önceki kartını gösterir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Recap.turn.
    @discord.ui.button(label="Geri", emoji="◀️")
    async def previous(self, interaction, button):
        """Önceki özeti göster."""
        await self.turn(interaction, -1)

    # Özetin sonraki kartını gösterir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Recap.turn.
    @discord.ui.button(label="İleri", emoji="▶️", style=discord.ButtonStyle.primary)
    async def forward(self, interaction, button):
        """Sonraki özeti göster."""
        await self.turn(interaction, 1)


# Mesaj ve ses puanlarını toplar, seviye, sıralama ve yıl özeti komutlarını sağlar.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Ranks(commands.Cog):
    # Puan deposunu ve tekrar eden mesajları yakalayan kısa listeyi kurar.
    # Kullandığı: services.ranking.Ranking.
    def __init__(self, bot):
        """Sunucu puanlarını botun veri deposuna bağla."""
        self.bot = bot
        self.data = Ranking(bot.store)
        self.closed_month = {}
        self.recent = defaultdict(lambda: deque(maxlen=6))

    # Ses puanı döngüsünü bir kez başlatır.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: Ranks.tick.
    @commands.Cog.listener()
    async def on_ready(self):
        """Ses takibini bağlantı hazırken başlat."""
        if not self.tick.is_running():
            self.tick.start()

    # Etkin ses kullanıcılarını sıfırlar. Bağlantı koptuğunda geçen belirsiz süre puana eklenmez.
    # Çağıran: Discord olayı on_disconnect.
    @commands.Cog.listener()
    async def on_disconnect(self):
        """Bağlantı kesintisinin ses süresine eklenmemesi için izlenen üyeleri sıfırla."""
        self.data.active.clear()

    # Bileşen kaldırılırken ses puanı döngüsünü durdurur.
    # Çağıran: modül kaldırılınca discord.py.
    # Kullandığı: Ranks.tick.
    def cog_unload(self):
        """Modül kaldırılırken arka plan işlerini sonlandır."""
        self.tick.cancel()

    # Kanalda puan kazanmanın kurucu tarafından kapatılmadığını denetler.
    # Çağıran: Ranks.credit_message, Ranks.refresh.
    def enabled(self, channel):
        """Puan modülünün açık olduğunu denetle."""
        return not self.bot.store.get(channel.guild.id, f"rank_off:{channel.id}")

    # Mesaj puana uygunsa Ranking.message ile kaydeder. Kısa, bağlantılı ve son beş dakikada
    # yinelenen metinler puan kazandırmaz.
    # Çağıran: cogs.guard.Guard.on_message.
    # Kullandığı: Ranks.enabled, cogs.automation.Automation.digest.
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
            rate = vip.rate(self.bot.store, guild.id, message.author)
            if self.data.message(*key, message.id, rate=rate):
                self.recent[key].append((digest, now))

    # O anda ses puanı alabilecek üyeleri belirleyip Ranking katmanına verir. Muaf roller ve kapalı
    # kanallar çıkarılır.
    # Çağıran: Ranks.tick, Ranks.on_voice_state_update, Ranks.profile, Ranks.leaderboard ve 3 yer
    # daha.
    # Kullandığı: Ranks.enabled, eligible, services.ranking.Ranking.update_voice.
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
        self.data.rates[guild.id] = {
            u: pct
            for u in participants
            if (m := guild.get_member(u)) and (pct := vip.rate(self.bot.store, guild.id, m))
        }
        self.data.update_voice(guild.id, participants)

    # Yirmi saniyede bir ses sürelerini işler ve yeni ayda geçen ayın kürsüsünü kaydeder.
    # Çağıran: zamanlayıcı (seconds=20), Ranks.on_ready, Ranks.cog_unload.
    # Kullandığı: Ranks.refresh, services.ranking.today, database.community.close_month.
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

    # Kanal veya ses durumu değişince puan alanları hemen yeniler. Yalnız kalan üye sonraki tura
    # kadar puan toplamaz.
    # Çağıran: Discord olayı on_voice_state_update.
    # Kullandığı: Ranks.refresh.
    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        """Kanal değişince ses takibini yenile."""
        if self.bot.is_ready():
            self.refresh(member.guild)

    # Üyenin seviye kartını gösterir. Görsel çizilemezse seviye, sıra ve ilerleme metin olarak
    # gider.
    # Çağıran: Discord'da /seviye komutu.
    # Kullandığı: scope, Ranks.refresh, services.ranking.Ranking.scores, services.ranking.Score,
    # services.ranking.placement ve 8 yer daha.
    @ac.command(name="seviye", description="Seviyeni, XP ilerlemeni ve sunucu sıranı gösterir.")
    @ac.rename(member="üye", other="karşılaştır")
    @ac.describe(
        member="Kartını görmek istediğin üye", other="Yan yana karşılaştırılacak ikinci üye"
    )
    async def profile(
        self,
        interaction,
        member: discord.Member | None = None,
        other: discord.Member | None = None,
    ):
        """Seviyeni, XP ilerlemeni ve sunucu sıranı gösterir."""
        guild = scope(interaction)
        member = member or interaction.user
        if other and other.id == member.id:
            raise Denied("Karşılaştırmak için farklı bir üye seç.")
        self.refresh(interaction.guild)
        scores = self.data.scores(guild)
        if other:
            card = versus(interaction, scores, member, other)
            return await personal(interaction, embed=card, seconds=INFO)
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
                    vip.theme(store, guild, member),
                    json.loads(store.get(guild, f"palette:{member.id}", "{}")),
                    vip.badge(store, guild, member),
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

    # İlk yıl özeti kartını görseliyle gönderir. Çizim hatası düğmeli metin özetini engellemez.
    # Çağıran: Ranks.recap.
    # Kullandığı: services.cards.render, services.avatars.member_photo, core.screens.personal.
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
                    vip.theme(interaction.client.store, interaction.guild_id, member),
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

    # Bütün ölçütlerin birincilerini tek görselde gösterir. Eşitlik varsa birlikte birinci olanların
    # adları kartın metninde yazar. Görsel üretilemezse liste metin olarak gider.
    # Çağıran: Ranks.leaderboard.
    # Kullandığı: peaks, winner_line, winners, period_label, readable, services.avatars.member_photo,
    # services.social_cards.leaders_card, core.presentation.command_card, core.screens.personal.
    async def leaders(self, interaction, scores, period, anchor):
        """Her ölçütün birincisini avatarıyla gönder."""
        title = f"Enler  /  {PERIODS[period]}"
        found = peaks(scores, period)
        text = command_card(interaction, title, winners(scores, period, anchor))
        if not found or not interaction.app_permissions.attach_files:
            return await personal(interaction, embed=text, seconds=INFO)
        await interaction.response.defer(ephemeral=True, thinking=True)
        members = []
        for _, tied in found:
            present = (interaction.guild.get_member(s.user) for s in tied)
            # Eşitlikte ayrılmış üye yerine sunucudaki birinci gösterilir.
            members.append(next((m for m in present if m), None))
        photos = await asyncio.gather(*(member_photo(m, 256) for m in members))
        rows = [
            (
                METRICS[key],
                m.display_name if m else "Ayrılmış üye",
                readable(tied[0], key),
                photo,
                len(tied) - 1,
            )
            for (key, tied), m, photo in zip(found, members, photos, strict=True)
        ]
        kwargs = {"embed": text}
        try:
            buffer = await asyncio.to_thread(
                leaders_card, title, period_label(period, anchor), rows
            )
            shared = "\n\n".join(winner_line(*row) for row in found if len(row[1]) > 1)
            card = command_card(interaction, title, shared)
            card.set_image(url="attachment://enler.png")
            file = discord.File(buffer, filename="enler.png", description=title)
            kwargs = {"embed": card, "file": file}
        except (OSError, ValueError):
            pass
        await personal(interaction, **kwargs, mode="followup", seconds=INFO)

    # Seste ve yazıda geçen vakti, sıradaki basamağı ve haftanın önde gidenlerini gösterir.
    # Çağıran: Discord'da /vakit komutu.
    # Kullandığı: cogs.hub.module, Ranks.refresh, services.vakit.status_card.
    @ac.command(
        name="vakit", description="Seste ve yazıda geçirdiğin vakti ve basamaklarını gösterir."
    )
    @ac.describe(üye="Boş bırakırsan kendi vaktin açılır")
    async def spent(self, interaction, üye: discord.Member | None = None):
        """Seste ve yazıda geçirdiğin vakti ve basamaklarını gösterir."""
        from cogs.hub import module

        module(interaction, "rank")
        self.refresh(interaction.guild)
        card = vakit.status_card(interaction, self.data, üye or interaction.user)
        await personal(interaction, embed=card, seconds=INFO)

    # Dönem ve ölçüte göre sıralama ekranını açar. Bütün ölçütler istenirse yalnızca liderleri
    # listeler.
    # Çağıran: Discord'da /sıralama komutu.
    # Kullandığı: scope, anchor_date, Ranks.refresh, services.ranking.Ranking.scores, core.ui.reply
    # ve 4 yer daha.
    @ac.command(name="sıralama", description="Dönemin ilk 10’unu ve kendi sıranı gösterir.")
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
        """Dönemin ilk 10’unu ve kendi sıranı gösterir."""
        guild = scope(interaction)
        anchor = anchor_date(reference)
        self.refresh(interaction.guild)
        scores = self.data.scores(guild, period, anchor)
        if metric == "all":
            return await self.leaders(interaction, scores, period, anchor)
        view = Leaderboard(interaction, scores, period, metric, anchor)
        kwargs = {"view": view} if scores else {}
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

    # Üyenin yıllık puan ve etkinlik takvimini okuyup dört kartlık özeti açar.
    # Çağıran: Discord'da /yılözeti komutu.
    # Kullandığı: scope, services.ranking.today, Ranks.refresh, services.ranking.Ranking.scores,
    # core.ui.reply ve 4 yer daha.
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

    # Mesaj puanını, muaf rolü, duyuruyu ve puansız kanalları ayarlar. Yazılmayan alanları
    # değiştirmez.
    # Çağıran: Discord'da /xpayar komutu.
    # Kullandığı: core.permissions.access, database.store.Denied, Ranks.refresh, core.ui.reply.
    @ac.command(
        name="xpayar",
        description="Mesaj XP’sini, muaf rolü, seviye duyurusunu ve puan kanallarını ayarlar.",
    )
    @ac.describe(
        puan="Mesaj başına XP",
        muaf="Puan kazanmayacak rol",
        kanal="Seviye duyuru kanalı",
        mesaj="Şablon içinde {üye} ve {seviye} kullan",
        kaldır="Muaf rolü veya duyuru kanalını ayardan çıkar",
        puan_kanalı="Puan kazanımı açılacak veya kapatılacak kanal",
        puan_açık="Seçtiğin kanalda puan kazanılsın mı?",
    )
    async def xpconfig(
        self,
        i,
        puan: ac.Range[int, 1, 100] | None = None,
        muaf: discord.Role | None = None,
        kanal: discord.TextChannel | None = None,
        mesaj: ac.Range[str, 1, 300] | None = None,
        kaldır: Literal["muaf", "kanal"] | None = None,
        puan_kanalı: discord.TextChannel | discord.VoiceChannel | None = None,
        puan_açık: bool | None = None,
    ):
        """Mesaj XP’sini, muaf rolü, seviye duyurusunu ve puan kanallarını ayarlar."""
        access(i, True)
        if (puan_kanalı is None) != (puan_açık is None):
            raise Denied("puan_kanalı ve puan_açık alanlarını birlikte doldur.")
        if puan_kanalı:
            self.bot.store.put(i.guild_id, f"rank_off:{puan_kanalı.id}", None if puan_açık else "1")
            self.refresh(i.guild)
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

        # XP ayar özetini hazırlarken kayıtlı değeri okur.
        # Çağıran: Ranks.xpconfig.
        def saved(key):
            return self.bot.store.get(i.guild_id, key)

        role, channel = saved("xp_exempt"), saved("level_channel")
        closed = [
            f"<#{key[9:]}>"
            for (key,) in self.bot.store.db.execute(
                "SELECT key FROM preferences WHERE guild=? AND key GLOB 'rank_off:*' ORDER BY key",
                (i.guild_id,),
            )
        ]
        await reply(
            i,
            "XP ayarları",
            f"Yeni mesajlar • **{saved('message_xp') or 10} XP**\n"
            f"Muaf rol • {f'<@&{role}>' if role else 'Yok'}\n"
            f"Seviye duyurusu • {f'<#{channel}>' if channel else 'Kapalı'}\n"
            f"Puansız kanallar • {' '.join(closed[:20]) or 'Yok'}"
            + (f" ve {len(closed) - 20} kanal" if len(closed) > 20 else "")
            + "\n\n"
            "Yazmadığın ayarlar ve önceki puanlar korunur.",
        )

    # Üyeye puan ve seviye kurallarını anlatır. Mesaj puanını sunucunun güncel ayarından yazar.
    # Çağıran: Discord'da /puanbilgi komutu.
    # Kullandığı: scope, core.ui.reply.
    @ac.command(name="puanbilgi", description="XP kazanma ve seviye kurallarını gösterir.")
    async def rules(self, interaction):
        """XP kazanma ve seviye kurallarını gösterir."""
        scope(interaction)
        await reply(
            interaction,
            "Nasıl seviye atlarım?",
            f"45 saniyede bir özgün mesaj • {self.bot.store.get(interaction.guild_id, 'message_xp', 10)} XP\nEn az iki kişiyle seste her 30 saniye • 1 XP\nAFK odası, sağırlaştırılmış üyeler ve botlar sayılmaz.\nSeviye 2 için 100, seviye 3 için 400 XP gerekir.\nDönemler Türkiye saatine göre hesaplanır. Toplam seviyen sıfırlanmaz.",
        )

    # Kişisel veya sunucu etkinliğini gün gün toplayıp grafiğe çevirir. Dosya izni yoksa toplamları
    # kartta gösterir.
    # Çağıran: Discord'da /grafik komutu.
    # Kullandığı: scope, Ranks.refresh, services.ranking.today, services.ranking.duration,
    # services.canvas.grouped ve 3 yer daha.
    @ac.command(
        name="grafik", description="Son 7 veya 30 günün XP, mesaj veya ses grafiğini gösterir."
    )
    @ac.describe(
        gün="Bugün dahil dönem",
        ölçüt="Grafikte gösterilecek değer",
        sunucu="Kişisel veriler yerine sunucu toplamını göster",
        üye="Grafiğini görmek istediğin üye",
    )
    async def graph(
        self,
        i,
        gün: Literal[7, 30] = 7,
        ölçüt: Literal["XP", "mesaj", "ses"] = "XP",
        sunucu: bool = False,
        üye: discord.Member | None = None,
    ):
        """Son 7 veya 30 günün XP, mesaj veya ses grafiğini gösterir."""
        gid = scope(i)
        if sunucu and üye:
            raise Denied("Sunucu toplamı veya tek bir üye seç.")
        who = üye or i.user
        self.refresh(i.guild)
        days = [today() - timedelta(days=k) for k in reversed(range(gün))]
        query = """SELECT day,sum(messages),sum(seconds),sum(adjustment+bonus) FROM rank_daily
          WHERE guild=? AND day BETWEEN ? AND ? AND (? OR user=?) GROUP BY day"""
        values = {}
        for dt, msg, seconds, adjust in i.client.store.db.execute(
            query, (gid, days[0].isoformat(), days[-1].isoformat(), sunucu, who.id)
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
            "Sunucu" if sunucu else "Aktivitem" if who.id == i.user.id else who.display_name,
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
