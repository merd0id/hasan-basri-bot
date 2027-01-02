"""Üye bilgileri ve topluluk komutları."""

import asyncio
import json
import time
from contextlib import closing
from datetime import UTC, date, datetime, timedelta
from time import monotonic
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.bot_profile import open_editor, permitted, quick_set
from cogs.profile import ProfileView, pages
from core import suggest
from core.config import BOT_NAME, VERSION
from core.permissions import access, safe_role
from core.presentation import command_card, website_button
from core.screens import INFO, MENU, personal
from core.start_panel import StartView
from core.ui import reply
from core.when import minutes_between, parse_when
from database.rewards import badges, series
from database.store import Denied
from services import away, club, member_facts, timers, vip
from services.avatars import profile_photo
from services.cards import profile_card
from services.presence import KINDS
from services.ranking import Score, birthdays, duration, level, level_progress, placement, today


# Komutun izinli bir sunucuda çalıştığını doğrulayıp veri deposunu verir. Üyelere açık komutların
# ortak giriş denetimidir.
# Çağıran: cogs.board.star, cogs.board.Ballot.click, cogs.board.Board.board, Community.ping ve 22
# yer daha.
# Kullandığı: database.store.Denied.
def public(interaction):
    """İzin verilen sunucunun veri deposunu döndür."""
    if not interaction.guild or interaction.guild_id not in interaction.client.allowed:
        raise Denied("Sunucu etkin değil.")
    return interaction.client.store


# Etkinliğin zamanını, ses kanalını ve ayrıntılarını karta dizer. Etkinlik komutu ve panel
# önizlemesi aynı görünümü kullanır.
# Çağıran: Community.event, services.previews.event.
# Kullandığı: core.presentation.command_card.
def event_card(interaction, title, start, details=None, voice=None):
    """Etkinlik duyurusunun kartı."""
    body = f"Başlangıç • <t:{start}:F> (<t:{start}:R>)"
    if voice:
        body += f"\nYer • {voice.mention}"
    if details:
        body += f"\n\n{discord.utils.escape_mentions(details)}"
    card = command_card(interaction, title, body)
    card.timestamp = datetime.fromtimestamp(start, UTC)
    return card


MONTHS = (
    "Ocak",
    "Şubat",
    "Mart",
    "Nisan",
    "Mayıs",
    "Haziran",
    "Temmuz",
    "Ağustos",
    "Eylül",
    "Ekim",
    "Kasım",
    "Aralık",
)


# Kayıtlı doğum gününü silen düğmedir. Yalnızca basan üyenin kendi kaydına dokunur.
# Kullanan: Community.birthday.
# Temel sınıf: discord.ui.View.
class ForgetBirthday(discord.ui.View):
    # Kaydı siler ve sonucu aynı kartta gösterir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: public, core.screens.personal.
    @discord.ui.button(label="Tarihimi sil", emoji="🗑️")
    async def forget(self, i, button):
        """Üyenin doğum gününü kaldır."""
        public(i).put(i.guild_id, f"birthday:{i.user.id}", None)
        card = discord.Embed(title="Doğum günü", description="Tarihin kaldırıldı.")
        await personal(
            i, mode="edit", embed=card, view=None, command_name="doğumgünü", seconds=INFO
        )


# İsim rengi için üretilen rollerin rol panelinden alınmasını engeller. Bu rolleri yalnızca renk
# menüsü yönetir.
# Çağıran: Community.allow_role, Community.toggle.
# Kullandığı: database.store.Denied.
def reject_palette_role(store, guild_id, role_id):
    """Palet ve topluluk rollerini kendi menülerine yönlendir."""
    if club.reserved(store, guild_id, role_id):
        raise Denied("Topluluk rolü bu menüden verilemez.")
    if store.db.execute(
        "SELECT 1 FROM preferences WHERE guild=? AND key LIKE 'palette:%' AND value=?",
        (guild_id, str(role_id)),
    ).fetchone():
        raise Denied("İsim renkleri için /renk kullan.")
    if store.db.execute(
        """SELECT 1 FROM preferences WHERE guild=? AND value=? AND (key GLOB 'vip_*'
        OR key GLOB 'time_role:*' OR key GLOB 'time_star:*' OR key GLOB 'staff_color:*')""",
        (guild_id, str(role_id)),
    ).fetchone():
        raise Denied("Takviye, vakit ve yetkili rengi rolleri kendiliğinden verilir.")


# Yardım, profil, afk, oylama, etkinlik ve rol seçimi gibi herkese açık komutları toplar.
# Kullanan: cogs.automation.validate, cogs.automation.Roles.pick, cogs.hub.QuickSetup.apply,
# core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Community(commands.Cog):
    # Botun Discord bağlantı gecikmesini latency_text ile gösterir.
    # Çağıran: Discord'da /ping komutu.
    # Kullandığı: public, core.shortcuts.latency_text, core.ui.reply.
    @ac.command(name="ping", description="Discord bağlantısının gecikmesini gösterir.")
    async def ping(self, interaction):
        """Discord bağlantısının gecikmesini gösterir."""
        public(interaction)
        from core.shortcuts import latency_text

        body = latency_text(interaction.client)
        await reply(interaction, "Discord gecikmesi", body)

    # Üyenin yetkisine göre hazırlanan StartView yardım menüsünü açar.
    # Çağıran: Discord'da /yardım komutu.
    # Kullandığı: public, core.start_panel.StartView, core.screens.personal.
    @ac.command(
        name="yardım", description="Yetkine uygun komutları ve kullanım örneklerini gösterir."
    )
    async def help_menu(self, interaction):
        """Yetkine uygun komutları ve kullanım örneklerini gösterir."""
        public(interaction)
        view = StartView(interaction)
        await personal(interaction, embed=view.card(), view=view, seconds=MENU)

    # Sürümü ve çalışma süresini gösterir. Kurucu metin yazarsa durumu hemen değiştirir, düzenleme
    # isterse profil düzenleyicisini açar.
    # Çağıran: Discord'da /botbilgi komutu.
    # Kullandığı: public, cogs.bot_profile.quick_set, cogs.bot_profile.open_editor,
    # core.presentation.command_card, cogs.bot_profile.permitted ve 2 yer daha.
    @ac.command(name="botbilgi", description="Sürümü ve çalışma süresini gösterir.")
    @ac.rename(edit="düzenle", kind="tür", text="metin")
    @ac.describe(
        edit="Sunucu sahibi için bot profili düzenleyicisini açar.",
        kind="Botun etkinlik türü. Metinle birlikte kullan.",
        text="Botun durumunda hemen gösterilecek metin.",
    )
    @ac.choices(
        kind=[
            ac.Choice(name=name, value=key)
            for key, (_, name) in KINDS.items()
            if key != "streaming"
        ]
    )
    async def info(
        self,
        interaction,
        edit: bool = False,
        kind: str | None = None,
        text: ac.Range[str, 1, 128] | None = None,
    ):
        """Sürümü ve çalışma süresini gösterir."""
        public(interaction)
        if text:
            return await quick_set(interaction, kind or "custom", text)
        if edit or kind:
            return await open_editor(interaction)
        bot = interaction.client
        elapsed = max(0, int(monotonic() - bot.started))
        started = int(time.time()) - elapsed
        card = command_card(
            interaction,
            BOT_NAME,
            "Oyun arkadaşlarını bul, ses odanı yönet ve Basri Coin kazan.\nKomutları keşfetmek için **/yardım** yaz.",
        )
        if bot.user:
            card.set_thumbnail(url=bot.user.display_avatar.url)
        card.add_field(name="Sürüm", value=f"v{VERSION}")
        card.add_field(name="Başlatıldı", value=f"<t:{started}:R>")
        view = discord.ui.View(timeout=300)
        if permitted(interaction):
            button = discord.ui.Button(label="Profili düzenle", style=discord.ButtonStyle.primary)
            button.callback = open_editor
            view.add_item(button)
        view.add_item(website_button())
        view.add_item(
            discord.ui.Button(
                label="Komut rehberi",
                emoji="📖",
                url="https://hasanbasribot.merd0id.com/#kesfet",
                row=3,
            )
        )
        await personal(interaction, embed=card, view=view, seconds=INFO)

    # Sunucunun üye, kanal ve rol sayılarını tek kartta gösterir.
    # Çağıran: Discord'da /sunucubilgi komutu.
    # Kullandığı: public, core.presentation.command_card, core.screens.personal.
    @ac.command(
        name="sunucubilgi",
        description="Üye, kanal ve rol sayısını, sunucunun kuruluş tarihini gösterir.",
    )
    async def server(self, interaction):
        """Üye, kanal ve rol sayısını, sunucunun kuruluş tarihini gösterir."""
        public(interaction)
        guild = interaction.guild
        card = command_card(interaction, guild.name, None)
        if guild.icon:
            card.set_thumbnail(url=str(guild.icon))
        for label, value in (
            ("👥 Üyeler", guild.member_count if guild.member_count is not None else "—"),
            ("💬 Metin", len(guild.text_channels)),
            ("🔊 Ses", len(guild.voice_channels)),
            ("📁 Tüm kanallar", len(guild.channels)),
            ("🏷️ Roller", len(guild.roles) - 1),
            ("📅 Kuruluş", f"<t:{int(guild.created_at.timestamp())}:D>"),
        ):
            card.add_field(name=label, value=str(value))
        await personal(interaction, embed=card, seconds=INFO)

    # Takviye ayrıcalıklarını, kademeyi ve kişisel rol düğmelerini gösterir.
    # Çağıran: Discord'da /takviye komutu.
    # Kullandığı: public, services.vip.open_status.
    @ac.command(
        name="takviye", description="Nitro takviyesi ayrıcalıklarını gör ve kişisel rolünü kur."
    )
    async def boost(self, interaction):
        """Nitro takviyesi ayrıcalıklarını gör ve kişisel rolünü kur."""
        public(interaction)
        await vip.open_status(interaction)

    # Üyenin profil açıklamasını ve kart zeminini kaydedip profilini açar. Bağlantı, etiket ve
    # uygunsuz sözleri açıklamaya kabul etmez.
    # Çağıran: Discord'da /profil komutu.
    # Kullandığı: public, core.permissions.policy_allows, database.store.Denied,
    # core.security.redact, Community.user_info.
    @ac.command(
        name="profil", description="Kendi profilini aç veya sunucudaki profil açıklamanı değiştir."
    )
    @ac.describe(
        yayıncı="Yayıncı başvurusu, kart önizlemesi ve başvuru durumu.",
        bilgi="Yaş, cinsiyet ve oyunlarını düzenle veya sil. Yalnızca sunucu sahibi görür.",
        tercih="Oyun veya yayın bildirimi rolü seç.",
        kaldır="Seçtiğin tercihi kaldır.",
        sosyal="Twitch, YouTube veya Kick profil bağlantısı. Silmek için - gir.",
        açıklama="Herkese görünen kısa açıklama. Temizlemek için - gir.",
        zemin="Profil kartının arka plan desenini seç.",
    )
    @ac.choices(tercih=[ac.Choice(name=v, value=k) for k, v in club.SELF.items()])
    async def profile(
        self,
        interaction,
        açıklama: ac.Range[str, 1, 120] | None = None,
        zemin: Literal["Halkalar", "Dalgalar", "Izgara"] | None = None,
        tercih: str | None = None,
        kaldır: bool = False,
        sosyal: str | None = None,
        yayıncı: Literal["Başvur", "Kartım", "Geri çek"] | None = None,
        bilgi: Literal["Düzenle", "Sil"] | None = None,
    ):
        from core.permissions import policy_allows
        from core.security import redact
        from database.store import Denied

        store = public(interaction)
        if not policy_allows(interaction, "kullanıcıbilgi"):
            raise Denied("Bu kanalda profil erişimi kapalı.")
        if bilgi:
            if any((açıklama, zemin, tercih, kaldır, sosyal, yayıncı)):
                raise Denied("Profil bilgilerini diğer ayarlardan ayrı düzenle.")
            ids = (store.db, interaction.guild_id, interaction.user.id)
            if bilgi == "Düzenle":
                return await interaction.response.send_modal(member_facts.FactsForm(*ids))
            member_facts.clear(*ids)
            return await reply(
                interaction, "Profil bilgilerin", "Yaş, cinsiyet ve oyun bilgilerin silindi."
            )
        if yayıncı:
            from services import publishers

            if any((açıklama, zemin, tercih, kaldır, sosyal)):
                raise Denied("Yayıncı işlemini diğer profil ayarlarından ayrı kullan.")
            return await publishers.profile(interaction, yayıncı)
        if kaldır and not tercih:
            raise Denied("Kaldırmak istediğin tercihi seç.")
        if sosyal is not None:
            import re

            if sosyal != "-" and not re.fullmatch(
                r"https://(?:www\.)?(?:(?:twitch\.tv|kick\.com)/[a-zA-Z0-9_-]{2,40}|youtube\.com/@[a-zA-Z0-9_.-]{3,40})",
                sosyal,
            ):
                raise Denied(
                    "Twitch, Kick veya YouTube (@kanal) profilinin https bağlantısını gir."
                )
        if açıklama is not None:
            from cogs.nickname import BAD

            bio = " ".join(açıklama.split())
            if BAD.search(bio.casefold()):
                raise Denied("Profilinde uygun bir açıklama kullan.")
            if (
                not bio
                or any(x in bio.lower() for x in ("@", "http", "discord.gg", "www.", "<", "#", "/"))
                or redact(bio) != bio
            ):
                raise Denied("Etiket, bağlantı veya hassas bilgi içermeyen bir açıklama gir.")
        if tercih:
            if tercih not in club.SELF or not club.role_for(store, interaction.guild, tercih):
                raise Denied("Bu tercih henüz sunucuda açılmadı.")
            await interaction.response.defer(ephemeral=True, thinking=True)
            await club.change(
                store, interaction.guild, interaction.user.id, tercih, remove=kaldır, personal=True
            )
            if kaldır:
                ids = (store.db, interaction.guild_id, interaction.user.id)
                member_facts.drop_game(*ids, club.NAMES[tercih])
        if sosyal is not None:
            store.put(
                interaction.guild_id,
                f"social:{interaction.user.id}",
                None if sosyal == "-" else sosyal,
            )
        if açıklama is not None:
            store.put(
                interaction.guild_id, f"bio:{interaction.user.id}", None if bio == "-" else bio
            )
        if zemin:
            store.put(interaction.guild_id, f"background:{interaction.user.id}", zemin)
        return await self.user_info.callback(self, interaction)

    # Seviye, coin, rozet ve üyelik bilgilerini toplayıp profil kartını gönderir. Görsel
    # hazırlanamazsa aynı bilgiler metin kartında kalır.
    # Çağıran: Discord'da /kullanıcıbilgi komutu, Community.profile.
    # Kullandığı: public, core.presentation.command_card, services.ranking.Ranking.scores,
    # services.ranking.Score, services.ranking.level_progress ve 11 yer daha.
    @ac.command(
        name="kullanıcıbilgi",
        description="Profil kartını, avatarı ve sunucudaki ilerlemeyi gösterir.",
    )
    @ac.rename(member="üye")
    @ac.describe(member="Boş bırakırsan kendi profilin açılır")
    async def user_info(self, interaction, member: discord.Member | None = None):
        """Üyenin profil kartını ve sekmelerini yalnızca sorgulayana gönder.

        member boşsa interaction.user kullanılır. Discord yanıtı dışında değer dönmez.
        """
        store = public(interaction)
        member = member or interaction.user
        if (
            not member.bot
            and interaction.app_permissions.attach_files
            and not interaction.response.is_done()
        ):
            await interaction.response.defer(ephemeral=True, thinking=True)
        status = store.get(interaction.guild_id, f"afk:{member.id}")
        card = command_card(
            interaction, member.display_name, "Bot hesabı" if member.bot else "Üye profili"
        )
        avatar = member.display_avatar
        card.set_thumbnail(url=avatar.url)
        if bio := store.get(interaction.guild_id, f"bio:{member.id}"):
            card.description += "\n> " + discord.utils.escape_markdown(bio)
        card.description += f"\n-# Üye `{member.id}`"
        card.url = f"https://discord.com/users/{member.id}"
        card.add_field(name="Hesap açılışı", value=discord.utils.format_dt(member.created_at, "D"))
        card.add_field(
            name="Sunucuya katılım",
            value=discord.utils.format_dt(member.joined_at, "D")
            if member.joined_at
            else "Bilinmiyor",
        )
        if not member.bot:
            count = store.db.execute(
                "SELECT count(*) FROM hb_thanks WHERE guild=? AND target=?",
                (interaction.guild_id, member.id),
            ).fetchone()[0]
            if count:
                card.description += f"\n🤝 **{count}** üyeden teşekkür"
            ranks = interaction.client.get_cog("Ranks")
            scores = ranks.data.scores(interaction.guild_id)
            score = next((s for s in scores if s.user == member.id), Score(member.id))
            earned, required = level_progress(score.xp)
            wallet = store.db.execute(
                "SELECT balance FROM wallet WHERE guild=? AND user=?",
                (interaction.guild_id, member.id),
            ).fetchone()
            coins = wallet[0] if wallet else 0
            card.add_field(
                name="Tüm zamanlar",
                value=f"Seviye **{level(score.xp)}**  ·  **{score.xp} XP**  ·  Sıra **{placement(scores, score)}**\nSonraki seviyeye **{required - earned} XP** kaldı · %{earned * 100 // required}",
                inline=False,
            )
            card.add_field(name="Basri Coin", value=f"🪙 **{coins:,}**".replace(",", "."))
            card.add_field(name="Puanlı mesaj", value=str(score.messages))
            card.add_field(name="Ses süresi", value=duration(score.seconds))
            card.add_field(name="Aktif gün", value=str(score.days))
            card.add_field(
                name="Üyelik süresi",
                value=f"{(discord.utils.utcnow() - member.joined_at).days} gün"
                if member.joined_at
                else "—",
            )
            if social := store.get(interaction.guild_id, f"social:{member.id}"):
                card.add_field(name="Sosyal profil", value=social, inline=False)
            from services import publishers

            publisher = publishers.get(store, interaction.guild_id, member.id)
            if (
                publisher
                and publisher["status"] == "Onaylandı"
                and publishers.active(store, interaction.guild, member)
            ):
                link = publishers.links[publisher["platform"]] + publisher["target"]
                card.add_field(
                    name="Yayıncı",
                    value=f"[{publisher['platform'].title()}]({link}) • "
                    + discord.utils.escape_markdown(publisher["schedule"]),
                    inline=False,
                )
            labels = [
                club.label(store, interaction.guild, key[10:])
                for key, rid in store.db.execute(
                    "SELECT key,value FROM preferences WHERE guild=? AND key GLOB 'club_role:*'",
                    (interaction.guild_id,),
                )
                if key[10:] in club.NAMES and member.get_role(int(rid))
            ]
            if labels:
                card.add_field(name="Topluluk ve tercihler", value=" · ".join(labels), inline=False)
            medals = badges(store.db, interaction.guild_id, member.id)
            for name, value, goal in (
                ("Acemi", score.messages, 100),
                ("Geveze", score.messages, 1000),
                ("Mikrofon ustası", score.seconds, 360000),
                ("Daimi üye", score.days, 30),
                ("Müdavim", score.days, 180),
                ("Sohbet ustası", score.messages, 5000),
            ):
                if value >= goal:
                    medals.append(name)
            if member.joined_at and (discord.utils.utcnow() - member.joined_at).days >= 365:
                medals.append("Kıdemli")
            days, _ = series(store.db, interaction.guild_id, member.id)
            card.add_field(name="Ödül serisi", value=f"{days} gün")
            card.add_field(
                name=f"Rozetler ({len(medals)})",
                value=" · ".join(medals) or "Henüz rozet yok",
                inline=False,
            )
        if status:
            card.add_field(
                name="Uzakta",
                value=discord.utils.escape_markdown(discord.utils.escape_mentions(status)),
                inline=False,
            )
        view = ProfileView(
            interaction,
            member,
            card,
            [] if member.bot else pages(interaction, member, score, medals, coins),
        )
        if not member.bot and interaction.app_permissions.attach_files:
            try:
                photo = None
                if isinstance(avatar, discord.Asset):
                    try:
                        photo = await profile_photo(avatar)
                    except (discord.HTTPException, TimeoutError):
                        pass
                animated = store.get(interaction.guild_id, f"animated:{member.id}") == "1"
                palette = json.loads(store.get(interaction.guild_id, f"palette:{member.id}", "{}"))
                filename = "profil.gif" if animated else "profil.png"
                buf = await asyncio.to_thread(
                    profile_card,
                    member.display_name,
                    score.xp,
                    days,
                    medals,
                    vip.theme(store, interaction.guild_id, member),
                    store.get(interaction.guild_id, f"frame:{member.id}"),
                    coins,
                    photo,
                    animated,
                    palette.get("bar"),
                    store.get(interaction.guild_id, f"honor:{member.id}")
                    or (medals[-1] if medals else None),
                    store.get(interaction.guild_id, f"background:{member.id}", "Halkalar"),
                    vip.badge(store, interaction.guild_id, member),
                )
                with buf, closing(discord.File(buf, filename=filename)) as file:
                    card.set_image(url="attachment://" + filename)
                    await personal(
                        interaction,
                        embed=card,
                        view=view,
                        attachments=[file],
                        mode="original",
                        seconds=INFO,
                    )
                return
            except (OSError, discord.HTTPException):
                card.set_image(url=None)
                await personal(
                    interaction,
                    embed=card,
                    view=view,
                    attachments=[],
                    mode="original",
                    seconds=INFO,
                )
                return
        await personal(
            interaction,
            embed=card,
            view=view,
            seconds=INFO,
            mode="original" if interaction.response.is_done() else "send",
        )

    # Üyenin uzakta notunu kaydeder veya boş metinle siler. Mesaj olayları bu kaydı okuyup
    # etiketleyen kişiye haber verir.
    # Çağıran: Discord'da /afk komutu.
    # Kullandığı: public, core.ui.reply.
    @ac.command(name="afk", description="Uzakta durumunu aç. Boş gönderirsen veya yazınca kalkar.")
    @ac.rename(reason="sebep")
    @ac.describe(reason="Seni etiketleyenlere gösterilecek durum")
    async def set_away(self, interaction, reason: ac.Range[str, 1, 100] | None = None):
        """Uzakta durumunu aç. Boş gönderirsen veya yazınca kalkar."""
        store = public(interaction)
        away.save(store, interaction.guild_id, interaction.user.id, reason)
        await reply(
            interaction,
            "Uzakta",
            f"{discord.utils.escape_markdown(reason)}\n\nSeni etiketleyenlere gösterilecek. "
            "Bir dakika sonra mesaj yazarsan kendiliğinden kalkar."
            if reason
            else "Durum kaldırıldı.",
        )

    # Ekip arama ilanını Lobbies bileşenine yayımlatır. Arka arkaya ilan açılmasını bir dakikalık
    # bekleme sınırlar.
    # Çağıran: Discord'da /oyuncuara komutu.
    # Kullandığı: public.
    @ac.command(
        name="oyuncuara", description="Katılım düğmeli ekip ilanı aç. İstersen ileri bir saat seç."
    )
    @ac.rename(game="oyun", size="kişi")
    @ac.describe(game="Oyun adı", size="Sen dahil toplam oyuncu sayısı")
    @ac.checks.cooldown(1, 60)
    @ac.describe(
        mod="Oyun modu, lig veya tercih edilen rütbe",
        rol="Rol panelindeki bir rolü veya profilde seçtiğin aynı oyunun rolünü kullan.",
        zaman="İleri bir saat için bugün 21:00 veya yarın 20:00 gibi yaz. En fazla 7 gün.",
    )
    async def party(
        self,
        interaction,
        game: ac.Range[str, 1, 60],
        size: ac.Range[int, 2, 25],
        mod: ac.Range[str, 1, 60] = "Serbest",
        rol: discord.Role | None = None,
        zaman: ac.Range[str, 1, 40] | None = None,
    ):
        """Katılım düğmeli ekip ilanı açar. İleri bir saate de planlanabilir."""
        public(interaction)
        start = parse_when(zaman, time.time()) if zaman else None
        if start and start > time.time() + 7 * 86400:
            raise Denied("Ekip ilanı en fazla 7 gün sonrası için açılabilir.")
        await interaction.client.get_cog("Lobbies").publish(
            interaction, game, size, mod, rol, start=start
        )

    party.autocomplete("game")(suggest.games)
    party.autocomplete("size")(suggest.sizes)
    party.autocomplete("zaman")(suggest.times)

    # Verilen seçeneklerle Discord'un kendi oylamasını açar. Oyları Discord saydığı için botta ayrı
    # kayıt tutulmaz.
    # Çağıran: Discord'da /oylama komutu.
    # Kullandığı: public.
    @ac.command(name="oylama", description="İki ile altı seçenekli, süreli bir oylama başlatır.")
    @ac.rename(question="soru", first="birinci", second="ikinci")
    @ac.describe(
        question="Oylama konusu",
        first="İlk seçenek",
        second="İkinci seçenek",
        üçüncü="Üçüncü seçenek",
        dördüncü="Dördüncü seçenek",
        beşinci="Beşinci seçenek",
        altıncı="Altıncı seçenek",
        saat="Oylamanın açık kalacağı süre",
        çoklu="Üyeler birden fazla seçeneğe oy verebilsin",
    )
    @ac.checks.cooldown(1, 120)
    async def poll(
        self,
        interaction,
        question: ac.Range[str, 1, 150],
        first: ac.Range[str, 1, 55],
        second: ac.Range[str, 1, 55],
        üçüncü: ac.Range[str, 1, 55] | None = None,
        dördüncü: ac.Range[str, 1, 55] | None = None,
        beşinci: ac.Range[str, 1, 55] | None = None,
        altıncı: ac.Range[str, 1, 55] | None = None,
        saat: ac.Range[int, 1, 168] = 1,
        çoklu: bool = False,
    ):
        """İki ile altı seçenekli, süreli bir oylama başlatır."""
        public(interaction)
        poll = discord.Poll(question=question, duration=timedelta(hours=saat), multiple=çoklu)
        for text in (first, second, üçüncü, dördüncü, beşinci, altıncı):
            if text:
                poll.add_answer(text=text)
        await interaction.response.send_message(poll=poll)
        try:
            message = await interaction.original_response()
        except discord.HTTPException:
            # Oylama açıldı, yalnızca sonuç özeti gönderilemez.
            return
        if message.id:
            # Discord oyları bitişten kısa süre sonra kesinleştirir.
            due = int(time.time()) + 3600 * saat + 90
            db, gid = interaction.client.store.db, interaction.guild_id
            timers.plan(db, gid, "poll", message.id, due, interaction.channel_id)

    # Etkinlik kartını yayımlar, hatırlatmasını kaydeder ve Discord Etkinlikler'e ekler. Yakın
    # etkinlikte uyarıyı başlangıç anına bırakır.
    # Çağıran: Discord'da /etkinlik komutu.
    # Kullandığı: core.permissions.access, event_card, cogs.board.Ballot,
    # services.schedule.publish, core.ui.reply.
    @ac.command(
        name="etkinlik",
        description="Yetkili, tarihli bir etkinlik duyurur ve Discord Etkinlikler’e ekler.",
    )
    @ac.rename(title="başlık", when="zaman")
    @ac.describe(
        title="Etkinlik adı",
        when="2 saat, yarın 20:00, cuma 21:30 veya 25.12 18:00 gibi yaz",
        açıklama="Etkinlik ayrıntıları",
        süre="Etkinliğin uzunluğu. 90 dakika veya 2 saat gibi yaz, en fazla 1 gün.",
        ses="Etkinliğin yapılacağı ses kanalı",
        haftalık="Discord Etkinlikler’de her hafta aynı gün ve saatte tekrarla",
    )
    async def event(
        self,
        interaction,
        title: ac.Range[str, 1, 80],
        when: ac.Range[str, 1, 40],
        açıklama: ac.Range[str, 1, 900] | None = None,
        süre: ac.Range[str, 1, 40] = "2 saat",
        ses: discord.VoiceChannel | None = None,
        haftalık: bool = False,
    ):
        """Yetkili, tarihli bir etkinlik duyurur ve Discord Etkinlikler’e ekler."""
        from cogs.board import Ballot
        from services.schedule import publish

        access(interaction)
        now = time.time()
        # Web paneli iki alanı da dakika sayısı olarak gönderir.
        start, length = parse_when(str(when), now), minutes_between(süre, 15, 1440)
        card = event_card(interaction, title, start, açıklama, ses)
        await interaction.response.send_message(embed=card, view=Ballot(True))
        message = await interaction.original_response()
        db = interaction.client.store.db
        with db:
            db.execute(
                "INSERT OR REPLACE INTO event_reminders VALUES(?,?,?,?,?,?,?)",
                (
                    interaction.guild_id,
                    interaction.channel_id,
                    message.id,
                    title,
                    start,
                    # Yakın etkinlikte önceden uyarı yerine başlangıçta etiketle.
                    start - 900 if start - now >= 1190 else start,
                    ses.id if ses else None,
                ),
            )
        note = await publish(interaction, title, start, length, açıklama, ses, haftalık)
        await reply(interaction, "Etkinlik", note)

    event.autocomplete("when")(suggest.staff_times)
    event.autocomplete("süre")(suggest.event_lengths)

    # Üyenin gün ve ayını kaydeder, siler veya bugün doğanları listeler. Yıl sorulmaz, bu yüzden
    # yaş bilgisi saklanmaz.
    # Çağıran: Discord'da /doğumgünü komutu.
    # Kullandığı: public, core.ui.reply, database.store.Denied, services.ranking.today.
    @ac.command(
        name="doğumgünü",
        description="Bugün doğum günü olanları listeler veya gün ve ayını kaydeder.",
    )
    @ac.rename(day="gün", month="ay")
    @ac.describe(day="Herkesin görebileceği gün", month="Ay numarası")
    async def birthday(self, interaction, day: int | None = None, month: int | None = None):
        """Bugün doğum günü olanları listeler veya gün ve ayını kaydeder."""
        store = public(interaction)
        key = f"birthday:{interaction.user.id}"
        if day == month == 0:
            store.put(interaction.guild_id, key, None)
            return await reply(interaction, "Doğum günü", "Tarih kaldırıldı.")
        if day is not None or month is not None:
            try:
                value = date(2000, month, day).strftime("%m-%d")
            except (TypeError, ValueError, OverflowError):
                raise Denied("Geçerli bir gün ve ay gir.") from None
            store.put(interaction.guild_id, key, value)
            card = command_card(
                interaction, "Doğum günü", f"{day} {MONTHS[month - 1]} olarak kaydedildi."
            )
            return await personal(interaction, embed=card, view=ForgetBirthday(), seconds=INFO)
        keys = birthdays(today())
        rows = store.db.execute(
            "SELECT key FROM preferences WHERE guild=? AND key LIKE 'birthday:%' AND value IN (?,?)",
            (interaction.guild_id, min(keys), max(keys)),
        )
        body = (
            " ".join(f"<@{row[0].split(':')[1]}>" for row in rows)[:3500]
            or "Bugün kayıtlı doğum günü yok."
        )
        own = store.get(interaction.guild_id, key)
        if own:
            month, day = map(int, own.split("-"))
            body += f"\n\nSenin kaydın · **{day} {MONTHS[month - 1]}**"
        await personal(
            interaction,
            embed=command_card(interaction, "Bugün doğanlar", body),
            **({"view": ForgetBirthday()} if own else {}),
            seconds=INFO,
        )

    # Kurucunun seçilebilir rol listesini düzenler veya rol panelini gönderir. Kabul etmeden önce
    # rolün ek yetki taşımadığını sınar.
    # Çağıran: Discord'da /roltanımla komutu.
    # Kullandığı: core.permissions.access, database.store.Denied, reject_palette_role,
    # Community.validate, core.ui.reply.
    @ac.command(
        name="roltanımla",
        description="Kurucu, seçilebilir rolleri düzenler veya rol panelini yayınlar.",
    )
    @ac.rename(role="rol", enabled="etkin")
    @ac.describe(
        role="Özel kanal erişimi olmayan kozmetik rol",
        enabled="Üyeler bu rolü seçebilsin mi?",
        panel="Yalnızca rol seçim panelini bu kanala gönder",
    )
    async def allow_role(
        self,
        interaction,
        role: discord.Role | None = None,
        enabled: bool | None = None,
        panel: bool = False,
    ):
        """Kurucu, seçilebilir rolleri düzenler veya rol panelini yayınlar."""
        guild, _, roles = access(interaction, True)
        if panel:
            if role is not None or enabled is not None:
                raise Denied("Panel göndermek için yalnızca /roltanımla panel:True kullan.")
            return await interaction.client.get_cog("Automation").panel(interaction)
        if role is None or enabled is None:
            raise Denied(
                "Rol ve etkin alanlarını birlikte doldur veya /roltanımla panel:True kullan."
            )
        if enabled:
            reject_palette_role(interaction.client.store, guild.id, role.id)
            self.validate(guild, role, roles)
        interaction.client.store.put(guild.id, f"role:{role.id}", "1" if enabled else None)
        await reply(interaction, "Rol seçimi", "Liste güncellendi.")

    # Rolün hiyerarşisini, izinlerini ve kanal özel izinlerini denetler. Üyelerin rol seçerek gizli
    # kanala erişmesini önler.
    # Çağıran: cogs.automation.validate, Community.allow_role, Community.toggle,
    # cogs.hub.QuickSetup.apply.
    # Kullandığı: core.permissions.safe_role, database.store.Denied.
    @staticmethod
    def validate(guild, role, roles):
        """Rolün üyeye güvenle verilebildiğini doğrula."""
        safe_role(guild, role)
        if (
            not roles
            or not guild.get_role(roles[1])
            or role >= guild.get_role(roles[1])
            or role.id in roles
            or role.permissions.value
            or any(channel.overwrites_for(role).pair()[0].value for channel in guild.channels)
        ):
            raise Denied("Üye rolünün altında, ek izin taşımayan bir rol seç.")

    # Üyenin izinli rolü almasını veya bırakmasını sağlar. Rol ayarı sonradan değişmiş olabileceği
    # için güvenlik denetimini her seferinde yineler.
    # Çağıran: Discord'da /rol komutu, cogs.automation.Roles.pick.
    # Kullandığı: public, reject_palette_role, database.store.Denied, Community.validate,
    # core.ui.reply.
    @ac.command(
        name="rol",
        description="İzin verilen oyun veya topluluk rolünü alır ya da bırakır.",
    )
    @ac.rename(role="rol")
    @ac.describe(role="Almak veya bırakmak istediğin oyun ya da topluluk rolü")
    async def toggle(self, interaction, role: discord.Role):
        """İzin verilen oyun veya topluluk rolünü alır ya da bırakır."""
        store = public(interaction)
        roles = store.roles(interaction.guild_id)
        reject_palette_role(store, interaction.guild_id, role.id)
        if (
            not store.get(interaction.guild_id, f"role:{role.id}")
            or not roles
            or not interaction.user.get_role(roles[1])
        ):
            raise Denied("Bu rolü seçme yetkin yok.")
        self.validate(interaction.guild, role, roles)
        remove = interaction.user.get_role(role.id)
        await (interaction.user.remove_roles if remove else interaction.user.add_roles)(role)
        await reply(interaction, "Rol seçimi", "Rol kaldırıldı." if remove else "Rol verildi.")
