"""Discord bağlantısı gerektirmeyen oyun kuralları ve cüzdan işlemleri."""

import json
import secrets
from dataclasses import dataclass

from database.release import record
from database.store import Denied
from services.puzzles import sudoku, sudoku_start, xox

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
    """Seçilen oyun için ilk durumu oluştur."""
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
    """Oyuncu seçimini mevcut duruma uygulayıp sonucu hesapla.

    state oyun durumunu, text oyuncunun hamlesini taşır. Dönen ikilide metne eşlik eden None oyunun sürdüğünü, True galibiyeti, False yenilgiyi belirtir.
    """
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
    stake: int = 5


def play(db, gid, uid, kind=None, text="", difficulty="orta", *, stake=5):
    """Hamleyi ve bakiye değişimini tek işlemde kaydet. Animasyon bu sonucu kullanır."""
    if type(stake) is not int or not 1 <= stake <= 100000 or (kind != "zar" and stake != 5):
        raise Denied("Zar bahsi 1–100.000 Basri Coin arasında olmalı.")
    with db:
        db.execute("DELETE FROM games WHERE expires<=unixepoch()")
        row = db.execute("SELECT state FROM games WHERE guild=? AND user=?", (gid, uid)).fetchone()
        if kind:
            if row:
                raise Denied("Önce /hamle ile devam et veya bırak yaz.")
            rewards = db.execute(
                """SELECT reason FROM ledger WHERE guild=? AND user=? AND delta>0
                AND created>=unixepoch('now','+3 hours','start of day','-3 hours')""",
                (gid, uid),
            )
            if sum(reason in GAMES for (reason,) in rewards) >= 50:
                raise Denied(
                    "Bugün 50 oyun ödülüne ulaştın. Türkiye saatiyle gece yarısında tekrar oyna."
                )
            if not db.execute(
                "UPDATE wallet SET balance=balance-? WHERE guild=? AND user=? AND balance>=?",
                (stake, gid, uid, stake),
            ).rowcount:
                raise Denied(f"{stake} Basri Coin gerekiyor. /günlük ile ödül al.")
            record(db, gid, uid, -stake, kind)
            state = new_game(kind, difficulty)
            if kind == "zar":
                state["stake"] = stake
        elif row:
            state = json.loads(row[0])
            stake = state.get("stake", 5)
        else:
            raise Denied("Aktif oyun yok. /oyun ile başla.")
        result, won = ("Oyunu bıraktın.", False) if text == "bırak" else move(state, text)
        # None devam eden turu, False kesinleşmiş kaybı belirtir.
        if won is None:
            db.execute(
                "INSERT OR REPLACE INTO games VALUES(?,?,?,unixepoch()+900)",
                (gid, uid, json.dumps(state)),
            )
            return Turn(state["kind"], result, None, stake=stake)
        db.execute("DELETE FROM games WHERE guild=? AND user=?", (gid, uid))
        db.execute(
            "UPDATE wallet SET played=played+1,won=won+?,balance=balance+? WHERE guild=? AND user=?",
            (int(won), 2 * stake if won else 0, gid, uid),
        )
        if won:
            record(db, gid, uid, 2 * stake, state["kind"])
        return Turn(
            state["kind"],
            result,
            won,
            state.get("face"),
            state.get("second"),
            state.get("coin"),
            stake,
        )
