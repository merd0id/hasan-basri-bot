import json
import secrets
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.hub import module
from core.ui import reply
from database.modules import balance, transfer
from database.store import Denied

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


def new_game(kind):
    state = {"kind": kind, "moves": []}
    if kind == "mayın":
        state["mines"] = RNG.sample(range(1, 26), 4)
    if kind in ("kelime", "asmaca"):
        word = secrets.choice(WORDS)
        state.update(word=word, mix=" ".join(RNG.sample(word, len(word))))
    return state


def move(state, text=""):
    kind = state["kind"]
    moves = state["moves"]
    if kind == "mayın":
        if text:
            if text not in map(str, range(1, 26)) or int(text) in moves:
                raise Denied("Açılmamış bir kare seç (1–25).")
            if int(text) in state["mines"]:
                return "Mayına bastın.", False
            moves.append(int(text))
        cells = [" ·" if n in moves else f"{n:02}" for n in range(1, 26)]
        grid = "\n".join(" ".join(cells[k : k + 5]) for k in range(0, 25, 5))
        return f"10 güvenli kare aç. Dört mayın var.\n```\n{grid}\n```", True if len(
            moves
        ) == 10 else None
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
    options = ["yazı", "tura"] if kind == "para" else ["taş", "kağıt", "makas"]
    if text not in options:
        return "Seç • " + " / ".join(options), None
    rival = secrets.choice(options)
    if kind == "para":
        return f"Sonuç • {rival}", text == rival
    if text == rival:
        return "Berabere, tekrar seç.", None
    return f"Bot • {rival}", (options.index(text) - options.index(rival)) % 3 == 1


def play(db, gid, uid, kind=None, text=""):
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
            state = new_game(kind)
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
            return result + "\n/hamle ile devam et. 15 dakika hareketsizlikte oyun biter."
        db.execute("DELETE FROM games WHERE guild=? AND user=?", (gid, uid))
        db.execute(
            "UPDATE wallet SET played=played+1,won=won+?,balance=balance+? WHERE guild=? AND user=?",
            (int(won), 10 if won else 0, gid, uid),
        )
        return result + (" • Kazandın! +10 Basri Coin" if won else " • Oyun bitti.")


class Arcade(commands.Cog):
    @ac.command(
        name="bakiye",
        description="Basri Coin bakiyeni ve oyun istatistiğini gösterir. Gerçek para değeri yoktur.",
    )
    async def wallet(self, i):
        coins, total, wins = balance(module(i, "games").db, i.guild_id, i.user.id)
        await reply(i, "Cüzdan", f"{coins} Basri Coin • {total} oyun • {wins} galibiyet")

    @ac.command(name="günlük", description="Her 24 saatte bir 50 Basri Coin al.")
    async def daily(self, i):
        coins, *_ = balance(module(i, "games").db, i.guild_id, i.user.id, True)
        await reply(i, "Günlük ödül", f"+50 • Bakiye {coins}")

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
            i, "Basri Coin", "\n".join(f"<@{u}> • {n}" for u, n in rows) or "Henüz kayıt yok."
        )

    @ac.command(
        name="oyun",
        description="5 Basri Coin ile oyna. Kazanan 10 alır. Para oyununda yazı veya tura seç.",
    )
    @ac.describe(tür="Uygulanacak seçenek")
    async def start(self, i, tür: Literal["mayın", "asmaca", "kelime", "taş-kağıt-makas", "para"]):
        await reply(i, tür, play(module(i, "games").db, i.guild_id, i.user.id, tür))

    @ac.command(
        name="hamle", description="Oyuna devam et. Boş göndererek durumu gör veya bırak yaz."
    )
    @ac.describe(seçim="Kare numarası, harf, kelime veya oyun seçimi")
    async def step(self, i, seçim: ac.Range[str, 1, 30] | None = None):
        text = (seçim or "").strip().replace("I", "ı").replace("İ", "i").lower()
        await reply(i, "Oyun", play(module(i, "games").db, i.guild_id, i.user.id, text=text))
