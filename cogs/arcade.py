import asyncio
import json
import secrets
from contextlib import ExitStack, closing
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.hub import View, module
from core.config import BOT_NAME
from core.ui import reply
from database.modules import DailyCooldown, balance, transfer
from database.release import credit, purchase, record
from database.store import Denied
from services.cards import wallet_card
from services.puzzles import sudoku, sudoku_start, xox

WORDS = (
    "gezegen",
    "orman",
    "bilgisayar",
    "bulut",
    "kaptan",
    "yolculuk",
    "liman",
    "yaprak",
    "okyanus",
    "lavanta",
    "merdiven",
    "pencere",
    "karavan",
    "kelebek",
    "gitar",
    "buzdolabı",
)
RNG = secrets.SystemRandom()


def new_game(kind, difficulty="orta"):
    state = {"kind": kind, "moves": [], "id": secrets.token_hex(8)}
    if kind == "sudoku":
        state.update(sudoku_start(difficulty))
    if kind == "mayın10":
        state["mines"] = RNG.sample(range(1, 101), 16)
    if kind == "mayın":
        state["mines"] = RNG.sample(range(1, 26), 4)
    if kind in ("kelime", "asmaca"):
        word = secrets.choice(WORDS)
        state.update(word=word, mix=" ".join(RNG.sample(word, len(word))))
    return state


def move(state, text=""):
    kind = state["kind"]
    moves = state["moves"]
    if kind in ("xox", "xox5"):
        return xox(state, text)
    if kind == "sudoku":
        return sudoku(state, text)
    if kind == "iki-zar":
        if text not in map(str, range(2, 13)):
            raise Denied("Toplam tahminini 2 ile 12 arasında seç.")
        first = state["face"] = secrets.randbelow(6) + 1
        second = state["second"] = secrets.randbelow(6) + 1
        return (
            f"**{first} + {second} = {first + second}**  •  Tahminin {text}",
            first + second == int(text),
        )
    if kind in ("mayın", "mayın10"):
        n = 10 if kind == "mayın10" else 5
        if text:
            if text not in map(str, range(1, n * n + 1)) or int(text) in moves:
                raise Denied("Açılmamış bir kare seç (tahtadaki numaralardan).")
            if int(text) in state["mines"]:
                return "Mayına bastın.", False
            moves.append(int(text))
        cells = [" ·" if j in moves else f"{j:02}" for j in range(1, n * n + 1)]
        grid = "\n".join(" ".join(cells[k : k + n]) for k in range(0, n * n, n))
        return (
            f"10 güvenli kare aç. {len(state['mines'])} mayın var.\n```\n{grid}\n```",
            True if len(moves) == 10 else None,
        )
    if kind in ("kelime", "asmaca"):
        word = state["word"]
        if text:
            if not text.isalpha() or text in moves or (kind == "asmaca" and len(text) != 1):
                raise Denied("Yeni bir harf veya kelime gir.")
            moves.append(text)
        if kind == "kelime":
            left = 3 - len(moves)
            prompt = state["mix"]
            won = text == word
        else:
            left = 6 - sum(x not in word for x in moves)
            prompt = " ".join(c if c in moves else "_" for c in word)
            won = "_" not in prompt
        if won or not left:
            return f"Kelime • {word}", won
        return f"`{prompt}` • Kalan hak {left}\nDenenenler • {', '.join(moves)}", None
    if kind == "zar":
        if not text:
            return "Zar hangi gruba düşecek?\n\n**Tek**  1 · 3 · 5\n**Çift**  2 · 4 · 6", None
        if text not in ("tek", "çift"):
            raise Denied("Tek veya çift seç.")
        face = state["face"] = secrets.randbelow(6) + 1
        parity = "tek" if face % 2 else "çift"
        return f"**Zar {face} geldi**  •  {parity}\nTahminin  ·  {text}", text == parity
    options = ["yazı", "tura"] if kind == "para" else ["taş", "kağıt", "makas"]
    if text not in options:
        return "Seç • " + " / ".join(options), None
    rival = secrets.choice(options)
    if kind == "para":
        state["coin"] = "Y" if rival == "yazı" else "T"
        return f"Sonuç • {rival}", text == rival
    if text == rival:
        return "Berabere, tekrar seç.", None
    return f"Bot • {rival}", (options.index(text) - options.index(rival)) % 3 == 1


@dataclass(frozen=True)
class Turn:
    kind: str
    message: str
    won: bool | None
    face: int | None = None
    second: int | None = None
    coin: str | None = None


def play(db, gid, uid, kind=None, text="", difficulty="orta"):
    with db:
        db.execute("DELETE FROM games WHERE expires<=unixepoch()")
        row = db.execute("SELECT state FROM games WHERE guild=? AND user=?", (gid, uid)).fetchone()
        if kind:
            if row:
                raise Denied("Önce /hamle ile devam et veya bırak yaz.")
            if not db.execute(
                "UPDATE wallet SET balance=balance-5 WHERE guild=? AND user=? AND balance>=5",
                (gid, uid),
            ).rowcount:
                raise Denied("5 Basri Coin gerekiyor. /günlük ile ödül al.")
            record(db, gid, uid, -5, kind)
            state = new_game(kind, difficulty)
        elif row:
            state = json.loads(row[0])
        else:
            raise Denied("Aktif oyun yok. /oyun ile başla.")
        result, won = ("Oyunu bıraktın.", False) if text == "bırak" else move(state, text)
        if won is None:
            db.execute(
                "INSERT OR REPLACE INTO games VALUES(?,?,?,unixepoch()+900)",
                (gid, uid, json.dumps(state)),
            )
            return Turn(state["kind"], result, None)
        db.execute("DELETE FROM games WHERE guild=? AND user=?", (gid, uid))
        db.execute(
            "UPDATE wallet SET played=played+1,won=won+?,balance=balance+? WHERE guild=? AND user=?",
            (int(won), 10 if won else 0, gid, uid),
        )
        if won:
            record(db, gid, uid, 10, state["kind"])
        return Turn(
            state["kind"], result, won, state.get("face"), state.get("second"), state.get("coin")
        )


class GameControls(View):
    def __init__(self, user, state):
        super().__init__(timeout=900)
        self.actor = user
        self.snapshot = state
        self.busy = False
        game = json.loads(state)
        kind = game["kind"]
        if kind == "mayın":
            options = [str(n) for n in range(1, 26)]
        elif kind in ("xox", "xox5"):
            options = [str(j + 1) for j in range(len(game["cells"]))]
        elif kind == "zar":
            options = ["tek", "çift"]
        elif kind == "para":
            options = ["yazı", "tura"]
        elif kind == "taş-kağıt-makas":
            options = ["taş", "kağıt", "makas"]
        else:
            options = ["bırak"]
        for idx, text in enumerate(options):
            mark = game["cells"][idx] if kind in ("xox", "xox5") else ""
            button = discord.ui.Button(
                label=mark
                or {"tek": "Tek  •  1, 3, 5", "çift": "Çift  •  2, 4, 6"}.get(
                    text, text.capitalize()
                ),
                row=idx // (3 if kind == "xox" else 5),
                disabled=bool(mark) or kind == "mayın" and int(text) in game["moves"],
                style=discord.ButtonStyle.primary
                if kind == "zar"
                else discord.ButtonStyle.secondary,
            )

            async def press(i, pick=text):
                await self.play_move(i, pick)

            button.callback = press
            self.add_item(button)

    async def play_move(self, i, pick):
        db = module(i, "games").db
        row = db.execute(
            "SELECT state FROM games WHERE guild=? AND user=? AND expires>unixepoch()",
            (i.guild_id, i.user.id),
        ).fetchone()
        if i.user.id != self.actor or self.busy or not row or row[0] != self.snapshot:
            raise Denied("Bu ekran eski. Güncel oyun için /hamle kullan.")
        self.busy = True
        result = play(db, i.guild_id, i.user.id, text=pick)
        await show_game(i, db, result, update=True)


def game_view(db, i):
    row = db.execute(
        "SELECT state FROM games WHERE guild=? AND user=?", (i.guild_id, i.user.id)
    ).fetchone()
    return GameControls(i.user.id, row[0]) if row else None


DICE = Path(__file__).resolve().parents[1] / "services" / "assets"
GAMES = {
    "iki-zar": "🎲  İki zar",
    "mayın10": "💣  Mayın • 10×10",
    "sudoku": "🔢  Sudoku",
    "xox": "⭕  XOX • 3×3",
    "xox5": "⭕  XOX • 5×5",
    "zar": "🎲  Zar",
    "para": "🪙  Yazı tura",
    "mayın": "💣  Mayın",
    "asmaca": "🔤  Adam asmaca",
    "kelime": "🧩  Kelime",
    "taş-kağıt-makas": "✂️  Taş • Kağıt • Makas",
}


def game_card(turn, coins):
    status, color = "Sıra sende", 0x9574FA
    if turn.won is not None:
        status, color = (
            ("Kazandın  •  +10 Basri Coin", 0x26BD96) if turn.won else ("Oyun bitti", 0xEB846F)
        )
    card = discord.Embed(title=GAMES[turn.kind], description=turn.message, color=color)
    card.set_author(name=f"{BOT_NAME}   /   Oyun salonu")
    card.add_field(name=status, value=f"Bakiye  ·  **{coins} Basri Coin**", inline=False)
    return card.set_footer(
        text="Devam etmek için /hamle  •  Süre 15 dakika"
        if turn.won is None
        else "Yeni oyun için /oyun  •  Giriş 5 Basri Coin"
    )


async def show_game(i, db, turn, *, update=False):
    coins = balance(db, i.guild_id, i.user.id)[0]
    card = game_card(turn, coins)
    view = game_view(db, i) if turn.won is None else None

    if not turn.face and not turn.coin:
        if update:
            await i.response.edit_message(embed=card, view=view)
        else:
            await i.response.send_message(embed=card, view=view, ephemeral=True)
        return

    # The transaction is already complete. Never replay it on a failed upload.
    if update:
        await i.response.defer()
    else:
        await i.response.defer(ephemeral=True, thinking=True)
    await roll_animation(i, turn.face, card, turn.second, turn.coin)


async def roll_animation(i, face, card, second=None, coin=None):
    async def frame(embed, extension):
        with ExitStack() as stack:
            files = []
            embeds = [embed]
            for idx, value in enumerate((coin or face, second)):
                if not value or not i.app_permissions.attach_files:
                    continue
                prefix = "coin" if coin else "die"
                path = DICE / f"{prefix}-{value}.{extension}"
                if not path.is_file():
                    continue
                filename = f"{prefix}-{idx}.{extension}"
                files.append(stack.enter_context(closing(discord.File(path, filename=filename))))
                if len(files) > 1:
                    embeds.append(discord.Embed(color=0x9574FA))
                embeds[-1].set_image(url=f"attachment://{filename}")
            visual = {"embeds": embeds} if len(embeds) > 1 else {"embed": embed}
            await i.edit_original_response(content=None, view=None, attachments=files, **visual)

    try:
        rolling = discord.Embed(
            title="🎲  Zar dönüyor…", description="⚁   ·   ·   ·   ·", color=0x9574FA
        )
        if coin:
            rolling = discord.Embed(title="🪙  Basri Coin havada…", color=0xF3B64A)
        await frame(rolling, "gif")
        # Update only text so the client keeps the same GIF, even on slow links.
        await asyncio.sleep(1.35)
        await i.edit_original_response(
            content="🪙 Para düşüyor…" if coin else "·   ·   🎲   ·   ·    Zar yavaşlıyor…"
        )
        await asyncio.sleep(1.45)
        await frame(card, "png")
    except (OSError, discord.HTTPException):
        card.set_image(url=None)
        try:
            await i.edit_original_response(content=None, embed=card, view=None, attachments=[])
        except discord.HTTPException:
            await i.followup.send(embed=card, ephemeral=True)


class Arcade(commands.Cog):
    @ac.command(
        name="bakiye",
        description="Basri Coin bakiyeni ve oyun istatistiğini gösterir. Gerçek para değeri yoktur.",
    )
    async def wallet(self, i):
        coins, total, wins = balance(module(i, "games").db, i.guild_id, i.user.id)
        rate = f"%{100 * wins / total:.0f}" if total else "—"
        amount = f"{coins:,}".replace(",", ".")
        summary = f"{amount} Basri Coin • {total} oyun • {wins} galibiyet • Kazanma oranı {rate}"
        card = discord.Embed(color=0xF3B64A)
        card.set_author(name=i.user.display_name, icon_url=str(i.user.display_avatar))
        card.set_footer(text="/günlük  •  Ödül al     /market  •  Temaları keşfet")
        await i.response.defer(ephemeral=True, thinking=True)
        if i.app_permissions.attach_files:
            try:
                buf = await asyncio.to_thread(wallet_card, coins, total, wins)
                with closing(
                    discord.File(buf, filename="basri-coin.png", description=summary)
                ) as file:
                    card.set_image(url="attachment://basri-coin.png")
                    await i.edit_original_response(embed=card, attachments=[file])
                return
            except (OSError, discord.HTTPException):
                card.set_image(url=None)
        card.title = "🪙  Basri Coin"
        card.description = summary
        await i.edit_original_response(embed=card, attachments=[])

    @ac.command(name="günlük", description="Her 24 saatte bir 50 Basri Coin al.")
    async def daily(self, i):
        try:
            coins, *_ = balance(module(i, "games").db, i.guild_id, i.user.id, True)
        except DailyCooldown as wait:
            return await reply(
                i,
                "Günlük ödülünü zaten aldın",
                f"**Sonraki 50 Basri Coin**  •  <t:{wait.available_at}:R>\n"
                f"<t:{wait.available_at}:f> itibarıyla yeniden **/günlük** yazabilirsin.",
            )
        await reply(i, "Günlük ödül", f"+50 Basri Coin • Bakiye {coins} Basri Coin")

    @ac.command(name="transfer", description="Sunucudaki başka bir üyeye Basri Coin gönderir.")
    @ac.describe(üye="İşlem yapılacak sunucu üyesi", miktar="Gönderilecek Basri Coin miktarı")
    async def send(self, i, üye: discord.Member, miktar: ac.Range[int, 1, 100000]):
        if üye.bot:
            raise Denied("Bir kullanıcı seç.")
        transfer(module(i, "games").db, i.guild_id, i.user.id, üye.id, miktar)
        await reply(i, "Transfer", f"{üye.mention} • {miktar} Basri Coin")

    @ac.command(name="zenginler", description="Sunucunun en yüksek on bakiyesini gösterir.")
    async def top(self, i):
        rows = module(i, "games").db.execute(
            "SELECT user,balance FROM wallet WHERE guild=? ORDER BY balance DESC LIMIT 10",
            (i.guild_id,),
        )
        await reply(
            i,
            "Basri Coin",
            "\n".join(f"{rank}. <@{u}>  ·  **{n}**" for rank, (u, n) in enumerate(rows, 1))
            or "Henüz kayıt yok.",
        )

    @ac.command(
        name="oyun",
        description="Giriş 5 Basri Coin, ödül 10. Zar oyununda tek veya çift seç.",
    )
    @ac.describe(
        tür="Oyun seç",
        tahmin="Zar için zorunlu • Tek mi çift mi?",
        toplam="İki zar için toplam tahmini",
        zorluk="Sudoku • varsayılan orta",
    )
    async def start(
        self,
        i,
        tür: Literal[
            "iki-zar",
            "sudoku",
            "xox",
            "xox5",
            "mayın10",
            "zar",
            "mayın",
            "asmaca",
            "kelime",
            "taş-kağıt-makas",
            "para",
        ],
        tahmin: Literal["tek", "çift"] | None = None,
        toplam: ac.Range[int, 2, 12] | None = None,
        zorluk: Literal["kolay", "orta", "zor"] | None = None,
    ):
        db = module(i, "games").db
        if tür == "zar" and tahmin not in ("tek", "çift"):
            raise Denied(
                "Tek mi çift mi? Komutta tahmin alanını seç. Örnek • `/oyun tür:zar tahmin:tek`. Bakiyen değişmedi."
            )
        if tür != "zar" and tahmin is not None:
            raise Denied("Tahmin alanı yalnızca zar oyununda kullanılır.")
        if (tür == "iki-zar") != (toplam is not None):
            raise Denied("Yalnızca iki zar için toplam seç. Örnek • /oyun tür:iki-zar toplam:7")
        if zorluk and tür != "sudoku":
            raise Denied("Zorluk yalnızca Sudoku için geçerli.")
        await show_game(
            i,
            db,
            play(
                db,
                i.guild_id,
                i.user.id,
                tür,
                text=str(toplam) if toplam else tahmin or "",
                difficulty=zorluk or "orta",
            ),
        )

    @ac.command(
        name="hamle", description="Oyuna devam et. Boş göndererek durumu gör veya bırak yaz."
    )
    @ac.describe(seçim="Kare numarası, harf, kelime veya oyun seçimi")
    async def step(self, i, seçim: ac.Range[str, 1, 30] | None = None):
        text = (seçim or "").strip().replace("I", "ı").replace("İ", "i").lower()
        db = module(i, "games").db
        await show_game(i, db, play(db, i.guild_id, i.user.id, text=text))

    @ac.command(name="çalış", description="Saatte bir 15 Basri Coin kazan.")
    async def work(self, i):
        store = module(i, "games")
        key = f"work:{i.user.id}"
        with store.db:
            if not store.db.execute(
                """INSERT INTO preferences VALUES(?,?,unixepoch())
              ON CONFLICT(guild,key) DO UPDATE SET value=unixepoch()
              WHERE CAST(value AS INTEGER)<=unixepoch()-3600""",
                (i.guild_id, key),
            ).rowcount:
                raise Denied("Saatte bir çalışabilirsin.")
            credit(store.db, i.guild_id, i.user.id, 15, "Çalışma")
        await reply(i, "Çalışma tamamlandı", "+15 Basri Coin")

    @ac.command(name="market", description="Kart temalarını ve fiyatlarını gösterir.")
    async def shop(self, i):
        module(i, "games")
        await reply(
            i,
            "Basri Coin • Kozmetik market",
            "Kutup • 50\nLav • 75\nGalaksi • 100\n/satınal ile aç, /kart ile kullan.",
        )

    @ac.command(name="satınal", description="Basri Coin karşılığında seviye kartı teması alır.")
    @ac.describe(tema="Envantere eklenecek kart teması")
    async def buy(self, i, tema: Literal["kutup", "lav", "galaksi"]):
        price = {"kutup": 50, "lav": 75, "galaksi": 100}[tema]
        purchase(module(i, "games").db, i.guild_id, i.user.id, tema, price)
        await reply(i, "Satın alındı", f"{tema} • /kart ile etkinleştir.")

    @ac.command(
        name="envanter", description="Sahip olduğun temaları ve son on bakiye işlemini görüntüler."
    )
    async def inventory(self, i):
        db = module(i, "games").db
        args = (i.guild_id, i.user.id)
        items = ", ".join(
            item
            for (item,) in db.execute("SELECT item FROM inventory WHERE guild=? AND user=?", args)
        )
        history = "\n".join(
            f"<t:{ts}:R> • {why} • {n:+} → {total}"
            for ts, why, n, total in db.execute(
                "SELECT created,reason,delta,total FROM ledger WHERE guild=? AND user=? ORDER BY id DESC LIMIT 10",
                args,
            )
        )
        await reply(i, "Envanter", f"{items or 'Henüz tema yok'}\n\n{history}")

    @ac.command(
        name="görev", description="Bugünkü üç galibiyet görevini kontrol et ve 25 Basri Coin al."
    )
    async def quest(self, i):
        db = module(i, "games").db
        gid, uid = i.guild_id, i.user.id
        with db:
            start = db.execute(
                "SELECT unixepoch('now','+3 hours','start of day','-3 hours')"
            ).fetchone()[0]
            rows = db.execute(
                "SELECT reason FROM ledger WHERE guild=? AND user=? AND created>=? AND delta=10",
                (gid, uid, start),
            )
            wins = sum(r in GAMES for (r,) in rows)
            paid = db.execute(
                "SELECT 1 FROM ledger WHERE guild=? AND user=? AND reason='Günlük görev' AND created>=?",
                (gid, uid, start),
            ).fetchone()
            result = "Üç oyun kazanıp tekrar /görev yaz."
            if paid:
                result = "Bugünkü ödülü aldın."
            elif wins >= 3:
                credit(db, gid, uid, 25, "Günlük görev")
                result = "Ödülün • +25 Basri Coin"
        await reply(
            i,
            "Günlük görev",
            f"**{min(wins, 3)} / 3 galibiyet** • {result}\nYenilenme <t:{start + 86400}:R>",
        )
