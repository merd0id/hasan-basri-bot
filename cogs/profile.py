"""Kişisel, kısa ömürlü profil sayfaları. Özel hesap hareketleri burada gösterilmez."""

from datetime import timedelta

import discord

from core.errors import error
from core.screens import MENU, personal
from core.theme import ACCENT
from database.rewards import TAG_BONUSES, tag_claims
from services.ranking import Score, bounds, duration, placement, today


# İlerlemeyi on parçalı metin çubuğuna çevirir. Hedef aşılsa da çubuk taşmaz.
# Çağıran: pages.
def meter(value, goal):
    """İlerlemeyi metin göstergesine çevir."""
    n = min(10, value * 10 // goal)
    return "▰" * n + "▱" * (10 - n)


# Aktivite, rozet, sezon ve ekonomi sekmelerinin kartlarını hazırlar. Verileri bir kez okuduğu için
# sekme değişince yeni sorgu gerekmez.
# Çağıran: cogs.community.Community.user_info.
# Kullandığı: services.ranking.today, services.ranking.duration, services.ranking.Score.xp, meter,
# database.rewards.tag_claims ve 3 yer daha.
def pages(i, member, score, medals, coins):
    """Üye verilerinden profil sekmelerini oluştur."""
    data = i.client.get_cog("Ranks").data
    gid = i.guild_id
    now = today()

    # Seçilen dönemin sıralamasını ve üyenin puanını getirir. Haftalık karşılaştırmada yalnızca bu
    # üyeyi okur.
    # Çağıran: pages.
    # Kullandığı: services.ranking.Ranking.scores, services.ranking.Score.
    def period(key, anchor):
        """Dönem verilerini hazırla."""
        rows = data.scores(gid, key, anchor, user=member.id if key == "week" else None)
        return next((s for s in rows if s.user == member.id), Score(member.id)), rows

    week, _ = period("week", now)
    previous, _ = period("week", now - timedelta(days=7))
    month, rows = period("month", now)
    result = []

    # Yeni sekme kartını üyenin adı ve avatarıyla başlatıp sonuç listesine ekler.
    # Çağıran: pages.
    def page(label):
        """Seçilen profil sayfasını oluştur."""
        card = discord.Embed(
            title=label, color=ACCENT, url=f"https://discord.com/users/{member.id}"
        )
        card.set_author(name=member.display_name, icon_url=member.display_avatar.url)
        result.append(card)
        return card

    stats = page("📈  Aktivite  /  Haftalık karşılaştırma")
    for label, key, fmt in (
        ("XP", "xp", str),
        ("Puanlı mesaj", "messages", str),
        ("Ses", "seconds", duration),
    ):
        a, b = getattr(week, key), getattr(previous, key)
        stats.add_field(name=label, value=f"**{fmt(a)}**\nGeçen hafta · {fmt(b)}")
    stats.description = f"Pazartesiden bugüne **{week.days} aktif gün** · Önceki haftanın toplamına göre **{week.xp - previous.xp:+} XP**"
    daily = {
        d: m * 10 + adjust + sec // 30
        for d, m, sec, adjust in data.db.execute(
            "SELECT day,messages,seconds,adjustment+bonus FROM rank_daily WHERE guild=? AND user=? AND day BETWEEN ? AND ?",
            (gid, member.id, str(now - timedelta(days=6)), str(now)),
        )
    }
    peak = max([1, *daily.values()])
    lines = []
    for n in reversed(range(7)):
        d = now - timedelta(days=n)
        xp = daily.get(str(d), 0)
        lines.append(f"{d:%d.%m}  {meter(xp, peak)}  {xp:>5} XP")
    stats.add_field(name="Son yedi gün", value="```\n" + "\n".join(lines) + "\n```", inline=False)
    awards = page("🏅  Başarı koleksiyonu")
    awards.description = "  ·  ".join(medals) or "Henüz rozet yok."
    days = {
        d
        for (d,) in data.db.execute(
            "SELECT day FROM rank_daily WHERE guild=? AND user=? AND day>=? AND (messages>0 OR seconds>0)",
            (gid, member.id, str(now - timedelta(days=364))),
        )
    }
    streak = 0
    while str(now - timedelta(days=streak)) in days:
        streak += 1
    thanks = data.db.execute(
        "SELECT count(*) FROM hb_thanks WHERE guild=? AND target=?", (gid, member.id)
    ).fetchone()[0]
    stats.add_field(
        name="🔥 Bugün dahil aktiflik serisi", value=f"{streak} gün · Son 365 gün", inline=False
    )
    claimed = tag_claims(data.db, gid, member.id)
    for kind, (label, amount, xp) in TAG_BONUSES.items():
        state = "✅ Alındı" if kind in claimed else "Henüz alınmadı"
        awards.add_field(name=label, value=f"{state}\n{amount} BC · {xp} XP", inline=True)
    for name, n, goal in (
        ("Acemi", score.messages, 100),
        ("Geveze", score.messages, 1000),
        ("Mikrofon ustası", score.seconds // 3600, 100),
        ("Daimi üye", score.days, 30),
        ("Sohbet emektarı", score.messages, 10000),
        ("Topluluk destekçisi", thanks, 25),
        ("Kesintisiz katılım", streak, 30),
    ):
        awards.add_field(
            name=("🏅 " if n >= goal else "🔒 ") + name,
            value=f"{meter(n, goal)}  {min(n, goal)}/{goal}",
            inline=False,
        )
    season = page("🏆  Aylık sezon  /  " + now.strftime("%m.%Y"))
    first, end = bounds("month", now)
    season.description = f"**{month.xp} XP**   ·   Sıra **{placement(rows, month)}**   ·   {month.days} aktif gün\nYeni sezon {end:%d.%m.%Y} tarihinde başlar. Kalıcı XP korunur."
    for label, board in (
        ("Bu ay", rows),
        ("Geçen ay", data.scores(gid, "month", first - timedelta(days=1))),
    ):
        top = sorted((s for s in board if s.xp), key=lambda s: -s.xp)[:3]
        season.add_field(
            name=label,
            value="\n".join(
                f"{place} <@{s.user}>   ·   **{s.xp} XP**" for place, s in zip("🥇🥈🥉", top)
            )
            or "Henüz katılım yok.",
            inline=False,
        )
    history = data.db.execute(
        "SELECT month,place,xp FROM podium WHERE guild=? AND user=? ORDER BY month DESC LIMIT 6",
        (gid, member.id),
    ).fetchall()
    if history:
        season.add_field(
            name="Kürsü geçmişi",
            value="\n".join(
                f"{month}   ·   #{place}   ·   {xp} XP" for month, place, xp in history
            ),
            inline=False,
        )
    wallet = page("🪙  Basri Coin  /  Oyun karnesi")
    played, won = i.client.store.db.execute(
        "SELECT played,won FROM wallet WHERE guild=? AND user=?", (gid, member.id)
    ).fetchone() or (0, 0)
    wallet.description = f"🪙 **{coins:,} Basri Coin**".replace(",", ".")
    for label, val in (
        ("Oyun", played),
        ("Galibiyet", won),
        ("Kazanma", f"%{100 * won // played}" if played else "—"),
    ):
        wallet.add_field(name=label, value=str(val))
    history = i.client.store.db.execute(
        "SELECT count(*),sum(net>0),sum(net) FROM hb_rounds WHERE guild=? AND user=? AND stamp>unixepoch()-604800",
        (gid, member.id),
    ).fetchone()
    if history[0] and i.user.id == member.id:
        wallet.add_field(
            name="Son 7 gün",
            value=f"{history[0]} tur · {history[1]} galibiyet · {history[2]:+} BC",
            inline=False,
        )
    for index, card in enumerate(result, 1):
        card.set_footer(text=f"Hasan Basri  /  Profil  ·  {index}/{len(result)}  ·  {now:%d.%m.%Y}")
    return result


# Üyenin avatarını en büyük boyutta gösteren kartı üretir.
# Çağıran: ProfileView.show_avatar.
def avatar_card(member):
    """Avatarı Discord'un sakladığı en büyük boyutta göster. Hareketli avatar GIF kalır."""
    card = discord.Embed(title=f"🖼️  {member.display_name}", color=ACCENT)
    return card.set_image(url=member.display_avatar.with_size(4096).url)


# Profil kartındaki sekme, avatar ve teşekkür düğmelerini taşır.
# Kullanan: cogs.community.Community.user_info.
# Temel sınıf: discord.ui.View.
class ProfileView(discord.ui.View):
    # Düğmeleri görüntülenen üyeye göre kurar. Bot hesaplarında sekme, kendi profilinde teşekkür
    # düğmesi bulunmaz.
    def __init__(self, i, member, card, extra):
        """Sekme seçimini komutu çağıran hesaba bağla."""
        super().__init__(timeout=300)
        self.owner = i.user.id
        avatar = discord.ui.Button(label="Avatarı aç", emoji="🖼️", row=1)

        # Büyük avatarı ayrı kişisel mesajda açar, profil kartını değiştirmez.
        # Çağıran: ProfileView.
        # Kullandığı: core.screens.personal, avatar_card.
        async def show_avatar(interaction):
            """Avatarı tarayıcı yerine yalnızca tıklayana görünen ayrı bir mesajda aç."""
            await personal(interaction, embed=avatar_card(member), seconds=MENU)

        avatar.callback = show_avatar
        self.add_item(avatar)
        self.add_item(discord.ui.Button(label="Discord profili", url=card.url, row=1))
        if not extra:
            return
        if self.owner != member.id:
            thanks = discord.ui.Button(label="Teşekkür et", emoji="🤝", row=1)

            # Üyeye bir kez teşekkür kaydeder ve düğmeyi kapatır. Sayı profil ve rozet ekranlarında
            # kullanılır.
            # Çağıran: ProfileView.
            # Kullandığı: core.permissions.policy_allows, database.store.Denied,
            # cogs.community.public.
            async def thank(interaction):
                from cogs.community import public
                from core.permissions import policy_allows
                from database.store import Denied

                if (
                    interaction.user.id != self.owner
                    or not policy_allows(interaction, "kullanıcıbilgi")
                    or not interaction.guild.get_member(member.id)
                ):
                    raise Denied("Üye veya profil erişimi bulunamadı.")
                db = public(interaction).db
                with db:
                    if not db.execute(
                        "INSERT OR IGNORE INTO hb_thanks VALUES(?,?,?)",
                        (interaction.guild_id, self.owner, member.id),
                    ).rowcount:
                        raise Denied("Bu üyeye daha önce teşekkür ettin.")
                thanks.disabled = True
                thanks.label = "Teşekkür edildi"
                await interaction.response.edit_message(view=self)

            thanks.callback = thank
            self.add_item(thanks)
        self.cards = [card, *extra]
        self.tabs = []
        for idx, label in enumerate(["Profil", "Aktivite", "Rozetler", "Sezon", "Ekonomi"]):
            button = discord.ui.Button(
                label=label,
                emoji=["🪪", "📈", "🏅", "🏆", "🪙"][idx],
                row=0,
                style=discord.ButtonStyle.primary if not idx else discord.ButtonStyle.secondary,
            )

            # Seçilen sekmenin kartını gösterir ve düğme renklerini günceller. İlk karttaki profil
            # görselini korur.
            # Çağıran: ProfileView.
            # Kullandığı: cogs.registration_setup.SetupWizard.cards.
            async def select(interaction, index=idx):
                """Seçilen sekmeyle profil mesajını yenile."""
                for j, tab in enumerate(self.tabs):
                    tab.style = (
                        discord.ButtonStyle.primary if index == j else discord.ButtonStyle.secondary
                    )
                selected = self.cards[index].copy()
                if self.cards[0].image.url:
                    selected.set_image(url=self.cards[0].image.url)
                await interaction.response.edit_message(
                    embed=selected, view=self, allowed_mentions=discord.AllowedMentions.none()
                )

            button.callback = select
            self.tabs.append(button)
            self.add_item(button)

    # Düğmeleri yalnızca profili açan kişinin kullanmasını sağlar.
    # Çağıran: her tıklamadan önce discord.py.
    async def interaction_check(self, i):
        """Etkileşimi işleme almadan önce erişimi denetle."""
        return i.user.id == self.owner

    # Düğme hatasını kullanıcıya kişisel yanıt olarak gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)
