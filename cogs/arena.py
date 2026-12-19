"""Katılımcıların gizli seçimleriyle ilerleyen tek elemeli turnuva."""

import secrets
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.hub import View, module
from core.ui import reply
from database.store import Denied
from services.ranking import today

MOVES = ("Taş", "Kağıt", "Makas")


def resolve(players, picks):
    """Berabere kalan çiftler aynı turda tekrar oynar."""
    winners = []
    ties = []
    for a, b in zip(players[::2], players[1::2], strict=True):
        if picks[a] == picks[b]:
            ties.extend([a, b])
        else:
            winners.append(a if (picks[a] - picks[b]) % 3 == 1 else b)
    return winners, ties


class Match(View):
    def __init__(self, host, size, target=None):
        """Maç katılımcılarını ve başlangıç durumunu sakla."""
        super().__init__(timeout=300)
        self.players = [host]
        self.size = size
        self.target = target
        self.picks = {}
        self.waiting = []
        self.results = ""
        self.started = False
        self.busy = False
        self.message = None
        self.buttons()

    def buttons(self):
        """Maç durumuna uygun düğmeleri kur."""
        self.clear_items()
        for index, label in enumerate(MOVES if self.started else ("Katıl", "Ayrıl")):
            button = discord.ui.Button(
                label=label,
                custom_id=f"arena:{index}:{secrets.token_hex(6)}",
                style=discord.ButtonStyle.primary,
            )

            async def click(i, choice=index):
                """Seçilen düğmeyi hamle işleyicisine bağla."""
                await self.act(i, choice)

            button.callback = click
            self.add_item(button)

    def text(self):
        """Maç durumunu okunabilir metne dönüştür."""
        if not self.started:
            target = f" • Rakip <@{self.target}>" if self.target else ""
            return (
                f"🏆 Taş • Kağıt • Makas {len(self.players)}/{self.size}{target}\n"
                + " · ".join(f"<@{p}>" for p in self.players)
                + "\nKontenjan dolunca başlar. Beş dakika hareketsizlikte kapanır."
            )
        pairs = "\n".join(
            f"<@{a}> ↔ <@{b}>" for a, b in zip(self.players[::2], self.players[1::2], strict=True)
        )
        return f"{self.results}\n**Eşleşmeler**\n{pairs}\nGizli seçimler • {len(self.picks)}/{len(self.players)}"

    async def on_timeout(self):
        """Yanıtsız maçı sonlandır."""
        if self.message:
            await self.message.edit(
                content="Arena süresi doldu. /arena ile yeniden başlat.", view=None
            )

    async def act(self, i, choice):
        """Oyuncunun seçimini maç kurallarına göre işle."""
        db = module(i, "games").db
        user = i.user.id
        if (
            self.busy
            or self.is_finished()
            or i.data["custom_id"] not in [b.custom_id for b in self.children]
        ):
            raise Denied("Ekran güncellendi, tekrar dene.")
        end = None
        if not self.started:
            if choice == 1:
                if user not in self.players:
                    raise Denied("Oyunda değilsin.")
                if user == self.players[0]:
                    end = "Oyun iptal edildi."
                else:
                    self.players.remove(user)
            else:
                if user in self.players or self.target not in (None, user):
                    raise Denied("Bu oyuna katılamazsın.")
                self.players.append(user)
                if len(self.players) == self.size:
                    secrets.SystemRandom().shuffle(self.players)
                    self.started = True
                    self.buttons()
        else:
            if user not in self.players or user in self.picks:
                raise Denied("Bu turda seçim yapamazsın.")
            self.picks[user] = choice
            if len(self.picks) == len(self.players):
                winners, ties = resolve(self.players, self.picks)
                self.results = " · ".join(f"<@{p}> {MOVES[m]}" for p, m in self.picks.items())
                self.waiting.extend(winners)
                self.picks.clear()
                self.players = ties or self.waiting
                if not ties:
                    self.waiting = []
                else:
                    self.results += "\nBeraberlik • tekrar seçin."
                self.buttons()
                if len(self.players) == 1:
                    champ = self.players[0]
                    points = self.size - 1
                    with db:
                        db.execute(
                            """INSERT INTO arena VALUES(?,?,?,?) ON CONFLICT(guild,season,user)
                         DO UPDATE SET points=points+excluded.points""",
                            (i.guild_id, today().isoformat()[:7], champ, points),
                        )
                    end = f"{self.results}\n🏆 Şampiyon <@{champ}> • +{points} sezon puanı"
        if end:
            self.stop()
        self.busy = True
        try:
            await i.response.edit_message(
                content=end or self.text(),
                view=None if end else self,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        finally:
            self.busy = False


class Arena(commands.Cog):
    @ac.command(name="arena", description="Düello başlat, turnuva kur veya aylık sıralamayı aç.")
    @ac.describe(tür="Oyun biçimi", rakip="Düelloya davet edilecek üye", kişi="Turnuva kapasitesi")
    async def arena(
        self,
        i,
        tür: Literal["düello", "turnuva", "sezon"],
        rakip: discord.Member | None = None,
        kişi: Literal[4, 8] = 4,
    ):
        """Düello başlat, turnuva kur veya aylık sıralamayı aç."""
        db = module(i, "games").db
        if tür == "sezon":
            season = today().isoformat()[:7]
            rows = db.execute(
                "SELECT user,points FROM arena WHERE guild=? AND season=? ORDER BY points DESC,user LIMIT 10",
                (i.guild_id, season),
            )
            return await reply(
                i,
                f"Arena • {season}",
                "\n".join(f"{n}. <@{u}> • {p} puan" for n, (u, p) in enumerate(rows, 1))
                or "İlk maçını oyna.",
            )
        if tür == "düello" and (not rakip or rakip.bot or rakip.id == i.user.id):
            raise Denied("Düello için başka bir üye seç.")
        view = Match(i.user.id, 2, rakip.id) if tür == "düello" else Match(i.user.id, kişi)
        await i.response.send_message(
            view.text(), view=view, allowed_mentions=discord.AllowedMentions.none()
        )
        view.message = await i.original_response()
