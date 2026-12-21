"""Turnuva kaydı, eşleşme tablosu ve sonuç komutları."""

import asyncio
import json
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.community import public
from cogs.hub import View, module
from core.audit import audit_event
from core.errors import error
from core.permissions import access
from core.ui import confirm, reply
from database.store import Denied
from services import tournament as cups


def label(names, uid):
    """Üye veya takım adını tabloda göster."""
    return discord.utils.escape_markdown(names.get(uid, "?"))[:40]


def stage(size):
    """Tur adını maç sayısından belirle."""
    return {1: "Final", 2: "Yarı final", 4: "Çeyrek final"}.get(size, f"Son {size * 2}")


def card(cup, names, champion=None):
    """Kayıt listesini veya eşleşme tablosunu çiz."""
    embed = discord.Embed(title="🏆 " + cup["title"], color=0xF2B84B)
    facts = [f"{len(names)}/{cup['capacity']} {'takım' if cup['teams'] else 'oyuncu'}"]
    if cup["prize"]:
        facts.append(f"Ödül {cup['prize']} Basri Coin")
    if champion:
        embed.description = f"👑 Şampiyon **{label(names, champion)}** · <@{champion}>"
    elif cup["state"] == "kayıt":
        embed.description = "Kayıtlar açık. Katılmak için düğmeye bas."
        listed = "\n".join(f"{n}. {label(names, uid)}" for n, uid in enumerate(names, 1))
        embed.add_field(name="Katılanlar", value=listed[:1024] or "Henüz kimse yok.")
    elif cup["state"] == "iptal":
        embed.description = "Turnuva iptal edildi."
    for matches in cup["rounds"]:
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
            embed.add_field(name=stage(len(matches)), value=chunk, inline=False)
    return embed.set_footer(text=" · ".join(facts))


class TeamForm(discord.ui.Modal, title="Takım kaydı"):
    name = discord.ui.TextInput(label="Takım adı", min_length=2, max_length=30)

    async def on_error(self, i, exc):
        await error(i, exc)

    async def on_submit(self, i):
        """Formu gönderen üye takımın kaptanı olur."""
        await i.client.get_cog("Tournaments").enroll(i, " ".join(self.name.value.split()))


class Entry(View):
    def __init__(self):
        """Yeniden başlatmadan sonra da çalışan kayıt düğmeleri."""
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Katıl", emoji="🙋", style=discord.ButtonStyle.success, custom_id="hb:cup:join"
    )
    async def join(self, i, button):
        cup = cups.active(public(i).db, i.guild_id)
        if cup["teams"]:
            return await i.response.send_modal(TeamForm())
        await i.client.get_cog("Tournaments").enroll(i, i.user.display_name)

    @discord.ui.button(label="Ayrıl", custom_id="hb:cup:leave")
    async def leave(self, i, button):
        await i.client.get_cog("Tournaments").enroll(i, None)


class Tournaments(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.store.db
        self.lock = asyncio.Lock()
        cups.install(self.db)
        bot.add_view(Entry())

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
        await i.response.edit_message(embed=card(cup, cups.entries(self.db, cup["id"])))

    async def refresh(self, guild, cup, champion=None):
        """Tablo mesajını yenile. Silindiyse kaydı kaybetmeden devam et."""
        channel = guild.get_channel_or_thread(cup["channel"])
        if not channel or not cup["message"]:
            return False
        try:
            await channel.get_partial_message(cup["message"]).edit(
                embed=card(cup, cups.entries(self.db, cup["id"]), champion),
                view=Entry() if cup["state"] == "kayıt" else None,
            )
        except discord.HTTPException:
            return False
        return True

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
    )
    async def cup(
        self,
        i,
        işlem: Literal["oluştur", "başlat", "sonuç", "tablo", "iptal"],
        başlık: ac.Range[str, 2, 80] | None = None,
        takım: bool = False,
        kontenjan: ac.Range[int, 2, cups.LIMIT] = 16,
        ödül: ac.Range[int, 0, 100000] = 0,
        kazanan: discord.User | None = None,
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
            cid = cups.create(self.db, gid, i.channel_id, başlık, takım, kontenjan, ödül)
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
            await i.response.send_message(
                embed=card(cup, cups.entries(self.db, cup["id"])),
                view=Entry() if cup["state"] == "kayıt" else discord.utils.MISSING,
            )
            message = await i.original_response()
            with self.db:
                self.db.execute(
                    "UPDATE cups SET channel=?,message=? WHERE id=?",
                    (i.channel_id, message.id, cup["id"]),
                )
            return
        champion = None
        names = cups.entries(self.db, cup["id"])
        if işlem == "başlat":
            await i.response.defer(ephemeral=True)
            cups.start(self.db, gid)
            text = "Kura çekildi. Sonuçları /turnuva işlem:sonuç ile gir."
        elif işlem == "iptal":
            if not await confirm(i, f"{cup['title']} iptal edilecek. Ödül verilmez."):
                return
            access(i)
            if cups.active(self.db, gid)["id"] != cup["id"]:
                raise Denied("Turnuva değişti. Tekrar dene.")
            cups.cancel(self.db, gid)
            text = "Turnuva iptal edildi."
        else:
            if not kazanan:
                raise Denied("Kazanan üyeyi veya takım kaptanını seç.")
            match = cups.pending(cup["rounds"], kazanan.id)
            other = next(uid for uid in match[:2] if uid != kazanan.id)
            if not await confirm(
                i,
                f"**{label(names, kazanan.id)}**, {label(names, other)} karşısında kazandı.\nSonuç geri alınamaz.",
            ):
                return
            access(i)
            champion = cups.result(self.db, gid, kazanan.id, match)
            text = f"{label(names, kazanan.id)} " + ("şampiyon!" if champion else "tur atladı.")
        async with self.lock:
            # Eşzamanlı iki sonuçta eski tablo yenisinin üzerine yazılmasın.
            rounds, state = self.db.execute(
                "SELECT rounds,state FROM cups WHERE id=?", (cup["id"],)
            ).fetchone()
            cup |= {"rounds": json.loads(rounds), "state": state}
            shown = await self.refresh(i.guild, cup, champion)
        if not shown and state == "sürüyor":
            text += "\nTablo mesajı güncellenemedi. /turnuva işlem:tablo ile yeniden gönder."
        await reply(i, "Turnuva", text)
        await audit_event(
            self.bot, i.guild, f"Turnuva • {cup['title']} • {text}", "server", actor_id=i.user.id
        )
