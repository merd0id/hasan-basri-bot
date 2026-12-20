"""Kişisel Casino masası. Her seçim en fazla bir kez harcama yapar."""

import asyncio
from contextlib import closing
from pathlib import Path
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.hub import View, module
from core.errors import error
from database.store import Denied
from services.casino_art import animation
from services.games import COLORS, GAMES, RANGES, play

DICE = Path(__file__).resolve().parents[1] / "services" / "assets"


class Number(discord.ui.Modal, title="Tek sayı · 36 kat ödeme"):
    number = discord.ui.TextInput(label="Sayı (0–36)", max_length=2)

    def __init__(self, table):
        super().__init__()
        self.table = table

    async def on_submit(self, i):
        await self.table.choose(i, "rulet", self.number.value.strip())

    async def on_error(self, i, exc):
        await error(i, exc)


class Table(View):
    def __init__(self, stake, kind=None, token=None):
        super().__init__(timeout=900)
        self.stake, self.token, self.used = stake, token, False

        def add(label, game, pick="", style=discord.ButtonStyle.secondary, row=0):
            b = discord.ui.Button(label=label, style=style, row=row)

            async def click(i):
                if pick == "sayı":
                    await i.response.send_modal(Number(self))
                else:
                    await self.choose(i, game, pick)

            b.callback = click
            self.add_item(b)

        if kind == "rulet":
            for pick, style in zip(
                COLORS,
                [
                    discord.ButtonStyle.danger,
                    discord.ButtonStyle.secondary,
                    discord.ButtonStyle.success,
                ],
            ):
                add(pick.capitalize(), kind, pick, style)
            add("Sayı gir", kind, "sayı", discord.ButtonStyle.primary)
            for pick in RANGES:
                add(pick, kind, pick, row=1)
        elif kind:
            for pick in {
                "zar": ["tek", "çift"],
                "para": ["yazı", "tura"],
                "blackjack": ["kart", "dur"],
            }[kind]:
                add(pick.capitalize(), kind, pick)
        else:
            for key, label in GAMES.items():
                add(label, key)

        if kind in ("zar", "para", "rulet"):
            add("↩ Masalara dön", None, row=2)

    async def choose(self, i, kind, pick):
        if self.used:
            raise Denied("Bu seçim işlendi. /casino ile tekrar aç.")
        db = module(i, "games").db
        if not pick and kind != "blackjack":
            self.used = True
            await i.response.edit_message(**menu(self.stake, kind))
            return
        turn = play(
            db,
            i.guild_id,
            i.user.id,
            kind if not self.token else None,
            pick,
            stake=self.stake,
            token=self.token,
        )
        self.used = True
        await show(i, turn)


def menu(stake, kind):
    text = {
        None: "Bir masa seç.",
        "zar": "Görünen üç yüzün toplamı tek mi çift mi? · 2×",
        "para": "Yazı (1 TL) veya tura (portre) · 2×",
        "rulet": "Kırmızı, siyah veya 18 sayı · 2×\n12 sayı · 3×  •  Yeşil (0) veya tek sayı · 36×",
    }
    card = discord.Embed(
        title=GAMES.get(kind, "🎰 Casino"),
        description=f"**{stake} Basri Coin**\n{text[kind]}",
        color=0x19B58C,
    )
    card.set_footer(
        text="Ödemeye bahis dahil • Blackjack’te 15 dk hareketsizlik bahsi kaybettirir."
    )
    return {"embed": card, "view": Table(stake, kind)}


async def show(i, turn):
    await i.response.defer(ephemeral=True)
    net = turn.payout - turn.stake if turn.payout is not None else None
    card = discord.Embed(
        title=GAMES[turn.kind],
        description=turn.message,
        color=0xE8B656 if not net else 0x19B58C if net > 0 else 0xED5466,
    )
    card.add_field(name="Bahis", value=f"{turn.stake} Basri Coin")
    card.add_field(
        name="Net sonuç", value=f"{net:+} Basri Coin" if net is not None else "Kart al veya dur"
    )
    view = None
    if net is None:
        view = Table(turn.stake, turn.kind, turn.token)
        card.set_footer(
            text="15 dk içinde oyna, aksi halde bahis kaybolur. Devam etmek için /casino"
        )

    async def send(embed, source, name, controls=None):
        with closing(discord.File(source, filename=name)) as file:
            embed.set_image(url="attachment://" + name)
            await i.edit_original_response(embed=embed, attachments=[file], view=controls)

    if i.app_permissions.attach_files:
        try:
            if turn.kind in ("zar", "para"):
                await send(
                    discord.Embed(title=GAMES[turn.kind]),
                    DICE / (turn.asset + ".gif"),
                    "spin.gif",
                )
                if turn.kind == "para":
                    await asyncio.sleep(3.24)
                    # Aynı eki koru, sonucu açıklarken animasyonu yeniden yükleme.
                    card.set_image(url="attachment://spin.gif")
                    await i.edit_original_response(embed=card, view=None)
                    return
                await asyncio.sleep(2.8)
                await send(card, DICE / (turn.asset + ".png"), "result.png")
            else:
                await send(card, await asyncio.to_thread(animation, turn), "table.gif", view)
            return
        except (discord.HTTPException, OSError, ValueError):
            card.set_image(url=None)
    await i.edit_original_response(embed=card, view=view, attachments=[])


PICKS = {"zar": ("tek", "çift"), "yazı-tura": ("yazı", "tura")}


class Casino(commands.Cog):
    @ac.command(
        name="casino", description="Basri Coin ile zar, yazı tura, blackjack veya rulet oyna."
    )
    @ac.describe(
        oyun="Masa seç veya menüyü aç",
        bahis="Basri Coin miktarı (varsayılan 5)",
        tahmin="Önce oyunu seç, ardından masanın önerilerinden birini seç.",
    )
    @ac.guild_only()
    async def casino(
        self,
        i: discord.Interaction,
        oyun: Literal["zar", "yazı-tura", "blackjack", "rulet"] | None = None,
        bahis: ac.Range[int, 1, 100000] = 5,
        tahmin: str | None = None,
    ):
        db = module(i, "games").db
        kind = "para" if oyun == "yazı-tura" else oyun
        if tahmin and kind not in ("zar", "para"):
            raise Denied("Tahmin için zar veya yazı-tura seç.")
        if tahmin and tahmin not in PICKS[oyun]:
            raise Denied("Geçerli tahminler • " + " veya ".join(PICKS[oyun]))
        turn = play(db, i.guild_id, i.user.id)
        if not turn and (kind == "blackjack" or tahmin):
            turn = play(db, i.guild_id, i.user.id, kind, tahmin or "", stake=bahis)
        if turn:
            await show(i, turn)
        else:
            await i.response.send_message(**menu(bahis, kind), ephemeral=True)

    @casino.autocomplete("tahmin")
    async def predictions(self, i: discord.Interaction, current: str):
        return [
            ac.Choice(name=v, value=v)
            for v in PICKS.get(i.namespace.oyun, ())
            if v.startswith(current.lower())
        ]
