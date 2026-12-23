"""Turnuva kaydı, eşleşme tablosu ve sonuç komutları."""

import asyncio
import logging
from time import monotonic
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.community import public
from cogs.hub import View, module
from core.audit import audit_event
from core.errors import error
from core.permissions import access
from core.screens import INFO, personal
from core.theme import GOLD
from core.ui import confirm, reply
from database.store import Denied
from services import tournament as cups
from services.bracket_card import bracket_card

log = logging.getLogger(__name__)


# Oyuncu veya takım adını tabloya sığacak ve biçimi bozmayacak hâle getirir.
# Çağıran: card, Tournaments.open_rooms, Tournaments.report, Tournaments.cup.
def label(names, uid):
    """Üye veya takım adını tabloda göster."""
    return discord.utils.escape_markdown(names.get(uid, "?"))[:40]


# Turdaki maç sayısını final, yarı final gibi okunur ada çevirir.
# Çağıran: card, Tournaments.open_rooms.
def stage(size):
    """Tur adını maç sayısından belirle."""
    return {1: "Final", 2: "Yarı final", 4: "Çeyrek final"}.get(size, f"Son {size * 2}")


# Turnuvanın kayıt listesini veya maç tablosunu gösterir. Görsel eklendiyse aynı turları metinde
# yinelemez.
# Çağıran: Tournaments.enroll, Tournaments.refresh, Tournaments.launch, Tournaments.cup ve 9 yer
# daha.
# Kullandığı: label, stage.
def card(cup, names, champion=None, teams=None, image=False):
    """Kayıt listesini veya eşleşme tablosunu çiz. Görsel varsa yalnızca süren tur yazılır."""
    embed = discord.Embed(title="🏆 " + cup["title"], color=GOLD)
    facts = [f"{len(names)}/{cup['capacity']} {'takım' if cup['teams'] else 'oyuncu'}"]
    if cup["prize"]:
        facts.append(f"Ödül {cup['prize']} Basri Coin")
    if champion:
        embed.description = f"👑 Şampiyon **{label(names, champion)}** · <@{champion}>"
    elif cup["state"] == "kayıt":
        embed.description = "Kayıtlar açık. Katılmak için düğmeye bas."
        teams = teams or {}
        listed = "\n".join(
            f"{n}. {label(names, uid)}" + (f" · {len(teams[uid]) + 1} kişi" if uid in teams else "")
            for n, uid in enumerate(names, 1)
        )
        embed.add_field(name="Katılanlar", value=listed[:1024] or "Henüz kimse yok.")
    elif cup["state"] == "iptal":
        embed.description = "Turnuva iptal edildi."
    rounds, third = cup["rounds"], cup.get("third")
    sections = [(stage(len(matches)), matches) for matches in rounds]
    if third:
        sections.append(("Üçüncülük", [third]))
    if image:
        embed.set_image(url="attachment://turnuva.png")
        sections = sections[len(rounds) - 1 :]
    for heading, matches in sections:
        lines = []
        for a, b, winner in matches:
            sides = [
                f"**{label(names, uid)}**" if uid == winner else label(names, uid) for uid in (a, b)
            ]
            if b is None:
                lines.append(f"⏭️ {sides[0]} · tur atladı")
            else:
                lines.append(f"{'✅' if winner else '⚔️'} {sides[0]} – {sides[1]}")
        # Uzun adlı ilk turda yarım satır bırakmadan alan sınırına uy.
        chunks = [""]
        for line in lines:
            if len(chunks[-1]) + len(line) > 1000:
                chunks.append("")
            chunks[-1] += line + "\n"
        for chunk in chunks:
            embed.add_field(name=heading, value=chunk, inline=False)
    return embed.set_footer(text=" · ".join(facts))


# Takımlı turnuvada kaptanın takım adını yazdığı formdur.
# Kullanan: Entry.join.
# Temel sınıf: discord.ui.Modal.
class TeamForm(discord.ui.Modal, title="Takım kaydı"):
    name = discord.ui.TextInput(label="Takım adı", min_length=2, max_length=30)

    # Form hatasını üyeye gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc):
        await error(i, exc)

    # Takım adını temizleyip Tournaments.enroll ile kaydeder.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: Tournaments.enroll.
    async def on_submit(self, i):
        """Formu gönderen üye takımın kaptanı olur."""
        await i.client.get_cog("Tournaments").enroll(i, " ".join(self.name.value.split()))


# Turnuva kartındaki katılma, kadro ve ayrılma düğmelerini taşır.
# Kullanan: Tournaments, Tournaments.refresh, Tournaments.launch, Tournaments.cup ve 2 yer daha.
# Temel sınıf: View.
class Entry(View):
    # Düğmeleri süresiz kurar, kayıtlar bot yeniden başlasa da sürer.
    def __init__(self):
        """Yeniden başlatmadan sonra da çalışan kayıt düğmeleri."""
        super().__init__(timeout=None)

    # Bireysel turnuvada üyeyi hemen kaydeder, takımlı turnuvada ad formunu açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: services.tournament.active, cogs.community.public, TeamForm, Tournaments.enroll.
    @discord.ui.button(
        label="Katıl", emoji="🙋", style=discord.ButtonStyle.success, custom_id="hb:cup:join"
    )
    async def join(self, i, button):
        cup = cups.active(public(i).db, i.guild_id)
        if cup["teams"]:
            return await i.response.send_modal(TeamForm())
        await i.client.get_cog("Tournaments").enroll(i, i.user.display_name)

    # Kayıtlı kaptana takım arkadaşlarını seçeceği kişisel ekranı açar.
    # Çağıran: düğmeye basılması.
    # Kullandığı: services.tournament.active, cogs.community.public, services.tournament.entries,
    # database.store.Denied, core.screens.personal ve 1 yer daha.
    @discord.ui.button(label="Kadro", emoji="👥", custom_id="hb:cup:roster")
    async def roster(self, i, button):
        """Kaptana takım arkadaşlarını seçtir."""
        cup = cups.active(public(i).db, i.guild_id)
        if not cup["teams"] or i.user.id not in cups.entries(i.client.store.db, cup["id"]):
            raise Denied("Kadroyu yalnızca kayıtlı takım kaptanı düzenler.")
        await personal(
            i,
            "Takım arkadaşlarını seç. Yeni seçim öncekinin yerine geçer.",
            view=Roster(i.message.id),
            seconds=INFO,
        )

    # Üyeyi veya kaptanın takımını kayıttan çıkarır.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Tournaments.enroll.
    @discord.ui.button(label="Ayrıl", custom_id="hb:cup:leave")
    async def leave(self, i, button):
        await i.client.get_cog("Tournaments").enroll(i, None)


# Kaptanın takım üyelerini seçtiği menüdür.
# Kullanan: Entry.roster.
# Temel sınıf: View.
class Roster(View):
    # Seçimin ait olduğu turnuva mesajını saklar.
    def __init__(self, message):
        super().__init__(timeout=INFO)
        self.message = message

    # Botları ve kaptanı eleyip kadroyu kaydeder, kayıt kartını yeniler.
    # Çağıran: menüden seçim.
    # Kullandığı: database.store.Denied, cogs.community.public, services.tournament.set_roster,
    # core.ui.reply, services.tournament.active.
    @discord.ui.select(
        cls=discord.ui.UserSelect, placeholder="Kendin hariç en fazla 9 kişi", max_values=9
    )
    async def pick(self, i, select):
        """Seçimi kaydet ve kayıt kartını yenile."""
        users = [u.id for u in select.values if not u.bot and u.id != i.user.id]
        if not users:
            raise Denied("En az bir takım arkadaşı seç.")
        db = public(i).db
        cups.set_roster(db, i.guild_id, self.message, i.user.id, users)
        await reply(i, "Kadro kaydedildi", " ".join(f"<@{uid}>" for uid in users))
        await i.client.get_cog("Tournaments").refresh(i.guild, cups.active(db, i.guild_id))


# Maç odasında sonucu bildirme ve yetkili çağırma düğmeleridir.
# Kullanan: Tournaments, Tournaments.open_rooms.
# Temel sınıf: View.
class MatchRoom(View):
    # Düğmeleri süresiz kurar, süren maçlar yeniden başlatmadan sonra bitirilebilir.
    def __init__(self):
        """Maç odasında yeniden başlatmadan sonra da çalışan sonuç düğmeleri."""
        super().__init__(timeout=None)

    # Basan tarafın kazandığını report işlevine bildirir.
    # Çağıran: düğmeye basılması.
    @discord.ui.button(
        label="Biz kazandık",
        emoji="🏆",
        style=discord.ButtonStyle.success,
        custom_id="hb:cup:won",
    )
    async def won(self, i, button):
        await i.client.get_cog("Tournaments").report(i, True)

    # Rakibin kazandığını report işlevine bildirir.
    # Çağıran: düğmeye basılması.
    @discord.ui.button(label="Rakip kazandı", emoji="🤝", custom_id="hb:cup:lost")
    async def lost(self, i, button):
        await i.client.get_cog("Tournaments").report(i, False)

    # Maç için summon üzerinden yetkili çağırır.
    # Çağıran: düğmeye basılması.
    # Kullandığı: Tournaments.summon.
    @discord.ui.button(label="Yetkili çağır", emoji="🛎️", custom_id="hb:cup:help")
    async def call(self, i, button):
        await i.client.get_cog("Tournaments").summon(i)


# Turnuva komutlarını, maç odalarını ve Discord mesajlarını yönetir. Tablo ve sonuç kuralları
# services.tournament içindedir.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Tournaments(commands.Cog):
    # Turnuva tablolarını ve kalıcı düğmeleri hazırlar, eşzamanlı güncelleme için kilit tutar.
    # Kullandığı: services.tournament.install, Entry, MatchRoom.
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.store.db
        self.lock = asyncio.Lock()
        cups.install(self.db)
        bot.add_view(Entry())
        bot.add_view(MatchRoom())
        self.calls = {}

    # Kaydı ekler veya ad boşsa siler, ardından bütün katılanları kartta gösterir.
    # Çağıran: TeamForm.on_submit, Entry.join, Entry.leave.
    # Kullandığı: cogs.community.public, services.tournament.leave, database.store.Denied,
    # services.tournament.join, services.tournament.active ve 3 yer daha.
    async def enroll(self, i, name):
        """Kaydı ekle veya name None ise kaldır, ardından kartı yenile."""
        public(i)
        if name is None:
            cups.leave(self.db, i.guild_id, i.message.id, i.user.id)
        else:
            if not name:
                raise Denied("Takım adı boş olamaz.")
            cups.join(self.db, i.guild_id, i.message.id, i.user.id, name)
        cup = cups.active(self.db, i.guild_id)
        await i.response.edit_message(
            embed=card(cup, cups.entries(self.db, cup["id"]), teams=cups.roster(self.db, cup["id"]))
        )

    # Turnuva mesajını güncel görselle düzenler. Mesaj silindiyse sonucu kaybetmeden hatayı
    # bildirir.
    # Çağıran: Tournaments.sync.
    # Kullandığı: services.tournament.entries, Tournaments.picture, card,
    # services.tournament.roster, Entry.
    async def refresh(self, guild, cup, champion=None):
        """Tablo mesajını yenile. Silindiyse kaydı kaybetmeden devam et."""
        channel = guild.get_channel_or_thread(cup["channel"])
        if not channel or not cup["message"]:
            return False
        names = cups.entries(self.db, cup["id"])
        file = await self.picture(guild, channel, cup, names)
        try:
            await channel.get_partial_message(cup["message"]).edit(
                embed=card(
                    cup, names, champion, cups.roster(self.db, cup["id"]), image=file is not None
                ),
                view=Entry() if cup["state"] == "kayıt" else None,
                attachments=[file] if file else [],
            )
        except discord.HTTPException:
            return False
        return True

    # Eşleşme tablosunu ayrı iş parçacığında çizer. Dosya izni veya çizim yoksa metin tablosuna
    # dönülür.
    # Çağıran: Tournaments.refresh.
    # Kullandığı: services.bracket_card.bracket_card.
    async def picture(self, guild, channel, cup, names):
        """Eşleşme tablosunu çiz. İzin yoksa veya çizim başarısızsa metin tablosu kalır."""
        if not cup["rounds"] or not channel.permissions_for(guild.me).attach_files:
            return None
        try:
            image = await asyncio.to_thread(
                bracket_card, cup["title"], cup["rounds"], names, cup["third"]
            )
        except (OSError, ValueError):
            log.warning("Turnuva tablosu çizilemedi", exc_info=True)
            return None
        return discord.File(image, filename="turnuva.png", description=cup["title"])

    # Sonuçtan sonra tabloyu, biten odaları ve yeni maçları sırayla günceller. Kilit, eski tablonun
    # yenisini ezmesini önler.
    # Çağıran: Tournaments.report, Tournaments.cup.
    # Kullandığı: services.tournament.load, Tournaments.refresh, Tournaments.close_rooms,
    # Tournaments.open_rooms.
    async def sync(self, guild, cid, champion=None):
        """Tabloyu yenile, biten maç odalarını kapat ve sıradaki maçları duyur."""
        async with self.lock:
            # Eşzamanlı iki sonuçta eski tablo yenisinin üzerine yazılmasın.
            cup = cups.load(self.db, cid)
            shown = await self.refresh(guild, cup, champion)
            await self.close_rooms(guild, cup)
            if cup["state"] == "sürüyor":
                await self.open_rooms(guild, cup)
        return cup, shown

    # Artık beklenmeyen maçların düğmelerini kaldırır ve özel başlıklarını kapatır.
    # Çağıran: Tournaments.sync.
    # Kullandığı: services.tournament.waiting.
    async def close_rooms(self, guild, cup):
        live = {frozenset(m[:2]) for m in cups.waiting(cup)} if cup["state"] == "sürüyor" else set()
        for a, b, cid, mid in self.db.execute(
            "SELECT a,b,channel,message FROM cup_rooms WHERE cup=?", (cup["id"],)
        ).fetchall():
            if frozenset((a, b)) in live:
                continue
            with self.db:
                self.db.execute("DELETE FROM cup_rooms WHERE message=?", (mid,))
            place = guild.get_channel_or_thread(cid)
            if not place:
                continue
            try:
                await place.get_partial_message(mid).edit(view=None)
                if isinstance(place, discord.Thread) and cid != cup["channel"]:
                    await place.edit(archived=True, locked=True, reason="Maç bitti")
            except discord.HTTPException:
                log.warning("Maç odası kapatılamadı • %s", cid)

    # Yeni maçın oyuncularını etiketler ve özel başlık açar. İzin yoksa ana kanalda duyurur, aynı
    # maçı iki kez açmaz.
    # Çağıran: Tournaments.sync.
    # Kullandığı: services.tournament.entries, services.tournament.roster,
    # services.tournament.waiting, stage, label ve 1 yer daha.
    async def open_rooms(self, guild, cup):
        """Her yeni maç için oyuncuları etiketle. Özel oda açılamazsa ana kanalda duyur."""
        channel = guild.get_channel_or_thread(cup["channel"])
        if not channel:
            return
        names = cups.entries(self.db, cup["id"])
        teams = cups.roster(self.db, cup["id"])
        perms = channel.permissions_for(guild.me)
        private = (
            cup["rooms"]
            and isinstance(channel, discord.TextChannel)
            and perms.create_private_threads
            and perms.send_messages_in_threads
        )
        for match in cups.waiting(cup):
            a, b = match[:2]
            if self.db.execute(
                "SELECT 1 FROM cup_rooms WHERE cup=? AND a=? AND b=?", (cup["id"], a, b)
            ).fetchone():
                continue
            turn = "Üçüncülük maçı" if match is cup["third"] else stage(len(cup["rounds"][-1]))
            text = "\n".join(
                f"**{label(names, uid)}** · "
                + " ".join(f"<@{u}>" for u in (uid, *teams.get(uid, [])))
                for uid in (a, b)
            )
            text = f"⚔️ **{turn}**\n{text}\nMaçtan sonra kazanan taraf bildirir, rakip onaylar."
            try:
                place = channel
                if private:
                    place = await channel.create_thread(
                        name=f"{names.get(a, '?')} – {names.get(b, '?')}"[:100],
                        type=discord.ChannelType.private_thread,
                        invitable=False,
                    )
                message = await place.send(
                    text,
                    view=MatchRoom(),
                    allowed_mentions=discord.AllowedMentions(
                        users=True, roles=False, everyone=False
                    ),
                )
            except discord.HTTPException:
                log.warning("Maç duyurulamadı • %s", cup["id"])
                continue
            with self.db:
                self.db.execute(
                    "INSERT OR REPLACE INTO cup_rooms VALUES(?,?,?,?,?,NULL)",
                    (cup["id"], a, b, place.id, message.id),
                )

    # Oyuncunun sonuç bildirimini rakibin yanıtıyla eşleştirir. Taraflar anlaşırsa turu ilerletir,
    # anlaşmazlıkta yetkili çağırır.
    # Kullandığı: cogs.community.public, core.ui.confirm, services.tournament.active,
    # services.tournament.claim, Tournaments.alert ve 5 yer daha.
    async def report(self, i, own):
        """Oyuncunun bildirdiği sonucu işle."""
        public(i)
        ref = i.message.id
        if not own and not await confirm(i, "Rakibin kazandığını onaylıyorsun. Sen elenirsin."):
            return
        if not i.response.is_done():
            await i.response.defer(ephemeral=True)
        cup = cups.active(self.db, i.guild_id)
        state, winner, match = cups.claim(self.db, i.guild_id, ref, i.user.id, own)
        other = next(uid for uid in match[:2] if uid != i.user.id)
        only = discord.AllowedMentions(users=[discord.Object(id=other)], roles=False)
        if state == "bekliyor":
            await i.channel.send(
                f"🏆 <@{i.user.id}> kazandığını bildirdi. <@{other}>, doğruysa **Rakip kazandı** düğmesine bas.",
                allowed_mentions=only,
            )
            return
        if state == "anlaşmazlık":
            await i.channel.send("⚠️ İki taraf da kazandığını bildirdi. Kararı yetkili verecek.")
            await self.alert(i, cup, "Sonuç anlaşmazlığı")
            return
        champion = cups.result(self.db, i.guild_id, winner, match)
        names = cups.entries(self.db, cup["id"])
        text = f"{label(names, winner)} " + ("şampiyon!" if champion else "kazandı.")
        await i.channel.send(f"✅ {text}", allowed_mentions=discord.AllowedMentions.none())
        await self.sync(i.guild, cup["id"], champion)
        await audit_event(
            self.bot, i.guild, f"Turnuva • {cup['title']} • {text}", "server", actor_id=i.user.id
        )

    # Çağıranın bu maçın oyuncusu olduğunu doğrulayıp yetkililere haber verir.
    # Çağıran: MatchRoom.call.
    # Kullandığı: cogs.community.public, services.tournament.active, database.store.Denied,
    # Tournaments.alert, core.ui.reply.
    async def summon(self, i):
        """Maçtaki oyuncunun yetkili çağrısını beş dakikada bir ilet."""
        public(i)
        cup = cups.active(self.db, i.guild_id)
        row = self.db.execute(
            "SELECT a,b FROM cup_rooms WHERE message=?", (i.message.id,)
        ).fetchone()
        if not row or i.user.id not in row:
            raise Denied("Yetkiliyi yalnızca maçtaki oyuncular çağırabilir.")
        await i.response.defer(ephemeral=True)
        await self.alert(i, cup, "Yetkili çağrısı")
        await reply(i, "Yetkili çağrıldı", "Moderatörlere haber verildi.")

    # Maç başına beş dakikada en çok bir moderatör etiketi ve log gönderir.
    # Çağıran: Tournaments.report, Tournaments.summon.
    # Kullandığı: core.audit.audit_event.
    async def alert(self, i, cup, title):
        now = monotonic()
        if self.calls.get(i.message.id, 0) > now:
            return
        self.calls = {k: v for k, v in self.calls.items() if v > now} | {i.message.id: now + 300}
        mods = self.bot.store.roles(i.guild_id)
        role = mods and i.guild.get_role(mods[0])
        if role:
            await i.channel.send(
                f"🛎️ {role.mention} · {title}",
                allowed_mentions=discord.AllowedMentions(roles=[role], users=False),
            )
        await audit_event(
            self.bot,
            i.guild,
            f"{cup['title']} · <#{i.channel_id}> · /turnuva işlem:sonuç ile karar ver.",
            title="Turnuva • " + title,
            actor_id=i.user.id,
        )

    # Panelden istenen turnuvayı kurup kayıt kartını yollar. Kart gönderilemezse etkin turnuva
    # kaydını iptal eder.
    # Çağıran: services.systems_panel.update.
    # Kullandığı: services.tournament.create, card, services.tournament.active, Entry,
    # services.tournament.cancel.
    async def launch(self, channel, title, teams, capacity, prize, third, rooms):
        """Web panelinden seçilen kanalda kayıt aç."""
        gid = channel.guild.id
        cid = cups.create(self.db, gid, channel.id, title, teams, capacity, prize, third, rooms)
        try:
            message = await channel.send(embed=card(cups.active(self.db, gid), {}), view=Entry())
        except discord.HTTPException:
            cups.cancel(self.db, gid)
            raise
        with self.db:
            self.db.execute("UPDATE cups SET message=? WHERE id=?", (message.id, cid))

    # Turnuva komutunun oluşturma, başlatma, sonuç, düzeltme, tablo ve iptal seçeneklerini yürütür.
    # Ödülü yalnızca kurucu belirler.
    # Çağıran: Discord'da /turnuva komutu.
    # Kullandığı: core.permissions.access, database.store.Denied, cogs.hub.module,
    # services.tournament.create, card ve 15 yer daha.
    @ac.command(
        name="turnuva", description="Kayıtlı, eşleşme tablolu ve ödüllü bir turnuva yönetir."
    )
    @ac.describe(
        işlem="Yapılacak işlem",
        başlık="Yeni turnuvanın adı",
        takım="Katılımcılar takım adıyla kaydolsun",
        kontenjan="En fazla katılımcı veya takım",
        ödül="Şampiyona verilecek Basri Coin. Yalnızca kurucu belirler.",
        kazanan="Maçı kazanan oyuncu veya takım kaptanı",
        üçüncülük="Yarı finalde elenenler üçüncülük maçı oynasın",
        oda="Her maç için özel başlık aç. Kapalıysa maçlar bu kanalda duyurulur.",
    )
    async def cup(
        self,
        i,
        işlem: Literal["oluştur", "başlat", "sonuç", "düzelt", "tablo", "iptal"],
        başlık: ac.Range[str, 2, 80] | None = None,
        takım: bool = False,
        kontenjan: ac.Range[int, 2, cups.LIMIT] = 16,
        ödül: ac.Range[int, 0, 100000] = 0,
        kazanan: discord.User | None = None,
        üçüncülük: bool = False,
        oda: bool = True,
    ):
        """Kayıtlı, eşleşme tablolu ve ödüllü bir turnuva yönetir."""
        _, owner, _ = access(i)
        gid = i.guild_id
        if işlem == "oluştur":
            if not başlık:
                raise Denied("Turnuva için başlık yaz.")
            if ödül:
                module(i, "games")
                if not owner:
                    raise Denied("Basri Coin ödülünü yalnızca sunucu sahibi belirleyebilir.")
            cid = cups.create(
                self.db, gid, i.channel_id, başlık, takım, kontenjan, ödül, üçüncülük, oda
            )
            try:
                await i.response.send_message(
                    embed=card(cups.active(self.db, gid), {}), view=Entry()
                )
                message = await i.original_response()
            except discord.HTTPException:
                cups.cancel(self.db, gid)
                raise
            with self.db:
                self.db.execute("UPDATE cups SET message=? WHERE id=?", (message.id, cid))
            return
        cup = cups.active(self.db, gid)
        if işlem == "tablo":
            names = cups.entries(self.db, cup["id"])
            await i.response.send_message(
                embed=card(cup, names, teams=cups.roster(self.db, cup["id"])),
                view=Entry() if cup["state"] == "kayıt" else discord.utils.MISSING,
            )
            message = await i.original_response()
            with self.db:
                self.db.execute(
                    "UPDATE cups SET channel=?,message=? WHERE id=?",
                    (i.channel_id, message.id, cup["id"]),
                )
            # Yeni mesaja görsel tabloyu ekle ve eksik maç duyurularını tamamla.
            await self.sync(i.guild, cup["id"])
            return
        champion = None
        names = cups.entries(self.db, cup["id"])
        if işlem == "başlat":
            await i.response.defer(ephemeral=True)
            cups.start(self.db, gid)
            text = "Kura çekildi. Oyuncular sonucu maç duyurusundan bildirir. Gerekirse /turnuva işlem:sonuç kullan."
        elif işlem == "iptal":
            if not await confirm(i, f"{cup['title']} iptal edilecek. Ödül verilmez."):
                return
            access(i)
            if cups.active(self.db, gid)["id"] != cup["id"]:
                raise Denied("Turnuva değişti. Tekrar dene.")
            cups.cancel(self.db, gid)
            text = "Turnuva iptal edildi."
        elif not kazanan:
            raise Denied("Kazanan üyeyi veya takım kaptanını seç.")
        elif işlem == "düzelt":
            spot = cups.mistake(cup, kazanan.id)
            if not await confirm(
                i,
                f"Son maçın kazananı **{label(names, kazanan.id)}** olarak değişecek ve sonraki eşleşme güncellenecek.",
            ):
                return
            access(i)
            cups.correct(self.db, gid, kazanan.id, spot)
            text = f"Sonuç düzeltildi. {label(names, kazanan.id)} tur atladı."
        else:
            match = cups.pending(cup["rounds"], kazanan.id, cup["third"])
            other = next(uid for uid in match[:2] if uid != kazanan.id)
            if not await confirm(
                i,
                f"**{label(names, kazanan.id)}**, {label(names, other)} karşısında kazandı.\nSonraki maç oynanana kadar /turnuva işlem:düzelt ile değiştirebilirsin.",
            ):
                return
            access(i)
            champion = cups.result(self.db, gid, kazanan.id, match)
            text = f"{label(names, kazanan.id)} " + ("şampiyon!" if champion else "tur atladı.")
        cup, shown = await self.sync(i.guild, cup["id"], champion)
        if not shown and cup["state"] == "sürüyor":
            text += "\nTablo mesajı güncellenemedi. /turnuva işlem:tablo ile yeniden gönder."
        await reply(i, "Turnuva", text)
        await audit_event(
            self.bot, i.guild, f"Turnuva • {cup['title']} • {text}", "server", actor_id=i.user.id
        )
