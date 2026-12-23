"""Kanal dışına mesaj aktarmayan yıldız panosu ve kalıcı katılım düğmeleri."""

from datetime import timedelta
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.community import public
from cogs.hub import View
from cogs.starboard import configure
from core.permissions import access
from core.theme import GREEN
from core.ui import reply
from database.store import Denied
from services import quests


# Üyenin oyunu yazar, değiştirir veya siler ve güncel sayıları döndürür. Yıldız, öneri ve etkinlik
# katılımı aynı tabloyu kullanır.
# Çağıran: star, Ballot.click.
def vote(db, gid, channel, message, user, kind, value):
    """Üyenin seçeneğini anket kaydına işle."""
    args = (gid, channel, message, user, kind)
    with db:
        if value:
            db.execute(
                "INSERT OR REPLACE INTO votes(guild,channel,message,user,kind,value) VALUES(?,?,?,?,?,?)",
                (*args, value),
            )
        else:
            db.execute(
                "DELETE FROM votes WHERE guild=? AND channel=? AND message=? AND user=? AND kind=?",
                args,
            )
    return dict(
        db.execute(
            "SELECT value,count(*) FROM votes WHERE guild=? AND channel=? AND message=? AND kind=? GROUP BY value",
            (gid, channel, message, kind),
        )
    )


# Mesaja verilen yıldızı açıp kapatır. Sağ tık menüsünden çağrılır ve kişinin kendi mesajını öne
# çıkarmasını engeller.
# Çağıran: cogs.context_menus.give_star.
# Kullandığı: cogs.community.public, database.store.Denied, vote.
def star(i, message):
    """Mesaja yıldız ver. Yıldız zaten varsa geri al."""
    db = public(i).db
    if message.author.id == i.user.id:
        raise Denied("Kendi mesajına yıldız veremezsin.")
    key = (i.guild_id, message.channel.id, message.id, i.user.id, "star")
    given = db.execute(
        "SELECT 1 FROM votes WHERE guild=? AND channel=? AND message=? AND user=? AND kind=?", key
    ).fetchone()
    counts = vote(db, *key, 0 if given else 1)
    return not given, counts.get(1, 0)


# Etkinlik kartına verilen yanıtları kişi kişi getirir. Yalnızca yetkililere açıktır, karttaki
# sayılar kimlikleri göstermez.
# Çağıran: cogs.context_menus.show_answers.
# Kullandığı: core.permissions.access, database.store.Denied.
def answers(i, message):
    """Etkinlik duyurusuna verilen yanıtları yetkiliye getir."""
    access(i)
    if message.author.id != i.client.user.id:
        raise Denied("Bu menüyü botun etkinlik duyurusunda kullan.")
    return i.client.store.db.execute(
        "SELECT user,value FROM votes WHERE guild=? AND channel=? AND message=? AND kind='event' ORDER BY value,user",
        (i.guild_id, message.channel.id, message.id),
    ).fetchall()


# Öneri ve etkinlik kartlarının kalıcı katılım düğmelerini taşır. Sayılar düğmeye basıldıkça kart
# üzerinde güncellenir.
# Kullanan: Board, Board.board, cogs.community.Community.event, services.previews.event ve 1 yer
# daha.
# Temel sınıf: View.
class Ballot(View):
    # Kart türüne göre üç düğmeyi kurar ve her birine kendi oy değerini bağlar.
    def __init__(self, event=False):
        """Etkinlik ve anket için kalıcı oy seçeneklerini hazırla."""
        super().__init__(timeout=None)
        self.kind = "event" if event else "idea"
        for n, label in enumerate(
            ("Geri çek", "Katılacağım", "Belki")
            if event
            else ("Geri çek", "Destekle", "Katılmıyorum")
        ):
            button = discord.ui.Button(
                label=label,
                custom_id=f"hb:{self.kind}:{n}",
                style=discord.ButtonStyle.success if n == 1 else discord.ButtonStyle.secondary,
            )

            # Süreyi denetleyip oyu kaydeder ve kart sayılarını yeniler. Etkinliğe katılım günlük
            # sosyal göreve de sayılır.
            # Çağıran: Ballot.
            # Kullandığı: cogs.community.public, database.store.Denied, vote, services.quests.mark.
            async def click(i, v=n):
                """Düğmedeki seçeneği oy işleyicisine gönder."""
                db = public(i).db
                card = i.message.embeds[0]
                if not card.timestamp or card.timestamp <= discord.utils.utcnow():
                    raise Denied("Katılım süresi doldu.")
                counts = vote(db, i.guild_id, i.channel_id, i.message.id, i.user.id, self.kind, v)
                if self.kind == "event" and v == 1:
                    quests.mark(db, i.guild_id, i.user.id, i.message.id)
                card.clear_fields()
                for k in (1, 2):
                    card.add_field(name=self.children[k].label, value=str(counts.get(k, 0)))
                await i.response.edit_message(embed=card)

            button.callback = click
            self.add_item(button)


# Topluluk önerisi, yıldızlı mesaj listesi ve pano ayarı komutunu sağlar.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Board(commands.Cog):
    # Öneri ve etkinlik düğmelerini açılışta kaydeder. Eski mesajlardaki düğmeler böylece çalışmayı
    # sürdürür.
    # Kullandığı: Ballot.
    def __init__(self, bot):
        """Eski mesajların oy düğmelerini tekrar bota bağla."""
        self.db = bot.store.db
        bot.add_view(Ballot())
        bot.add_view(Ballot(True))

    # Silinen etkinliğin bekleyen hatırlatmalarını kaldırır. Üyeye artık bulunmayan duyuru için
    # mesaj gitmez.
    # Çağıran: Discord olayı on_raw_message_delete.
    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload):
        """Duyurusu silinen etkinlik için hatırlatma gönderme."""
        with self.db:
            self.db.execute("DELETE FROM event_reminders WHERE message=?", (payload.message_id,))

    # Seçime göre öneri yayımlar, yıldızlı mesajları listeler veya pano ayarını açar. Öneri
    # oylaması yedi gün sürer.
    # Çağıran: Discord'da /topluluk komutu.
    # Kullandığı: cogs.community.public, cogs.starboard.configure, database.store.Denied, Ballot,
    # core.ui.reply.
    @ac.command(
        name="topluluk",
        description="Öneri sun, kanalın yıldızlı mesajlarını gör veya panoyu ayarla.",
    )
    @ac.describe(
        işlem="Topluluk işlemi",
        metin="Önerinin içeriği",
        kanal="Kurucu: ⭐ alan mesajların taşınacağı pano. Boş bırakırsan kapanır.",
        eşik="Kurucu: panoya girmek için gereken ⭐ sayısı",
    )
    @ac.checks.cooldown(3, 30)
    async def board(
        self,
        i,
        işlem: Literal["öneri", "pano", "pano-ayar"],
        metin: ac.Range[str, 3, 900] | None = None,
        kanal: discord.TextChannel | None = None,
        eşik: ac.Range[int, 1, 50] = 3,
    ):
        """Öneri sun, kanalın yıldızlı mesajlarını gör veya panoyu ayarla."""
        db = public(i).db
        if işlem == "pano-ayar":
            return await configure(i, kanal, eşik)
        if işlem == "öneri":
            if not metin or not metin.strip():
                raise Denied("Önerini metin alanına yaz.")
            card = discord.Embed(
                title="Topluluk önerisi",
                description=discord.utils.escape_markdown(metin),
                timestamp=discord.utils.utcnow() + timedelta(days=7),
                color=GREEN,
            )
            card.set_footer(text=f"{i.user.display_name} • Oylama bitişi")
            return await i.response.send_message(
                embed=card, view=Ballot(), allowed_mentions=discord.AllowedMentions.none()
            )
        rows = db.execute(
            "SELECT message,count(*) FROM votes WHERE guild=? AND channel=? AND kind='star' GROUP BY message ORDER BY count(*) DESC,message DESC LIMIT 10",
            (i.guild_id, i.channel_id),
        )
        return await reply(
            i,
            "Yıldız panosu • Son 90 gün",
            "\n".join(
                f"⭐ {n} · [Mesaja git](https://discord.com/channels/{i.guild_id}/{i.channel_id}/{mid})"
                for mid, n in rows
            )
            or "Bu kanalda yıldız yok.",
        )
