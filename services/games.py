"""Casino kuralları. Görseller yalnızca kesinleşen sonucu gösterir."""

import json
import secrets
from dataclasses import dataclass

from database.release import expire_games, finish_game, record
from database.store import Denied

GAMES = {"zar": "🎲 Zar", "para": "🪙 Yazı tura", "blackjack": "🃏 Blackjack", "rulet": "🎡 Rulet"}
# Her GIF'in son karesinde görünen üç yüz. Sekiz köşe eşit olasılıklı.
CORNERS = ((1, 4, 5), (1, 4, 2), (1, 3, 5), (6, 4, 5), (1, 3, 2), (6, 3, 5), (6, 3, 2), (6, 4, 2))
WHEEL = (
    0,
    32,
    15,
    19,
    4,
    21,
    2,
    25,
    17,
    34,
    6,
    27,
    13,
    36,
    11,
    30,
    8,
    23,
    10,
    5,
    24,
    16,
    33,
    1,
    20,
    14,
    31,
    9,
    22,
    18,
    29,
    7,
    28,
    12,
    35,
    3,
    26,
)
RANGES = {
    "1–18": range(1, 19),
    "19–36": range(19, 37),
    "1–12": range(1, 13),
    "13–24": range(13, 25),
    "25–36": range(25, 37),
}
COLORS = ("kırmızı", "siyah", "yeşil")


@dataclass(frozen=True)
class Turn:
    kind: str
    message: str
    stake: int
    payout: int | None
    asset: str = ""
    token: str = ""


def color(n):
    return "yeşil" if n == 0 else "kırmızı" if n in WHEEL[1::2] else "siyah"


def roulette(pick, n):
    if pick in COLORS:
        return (36 if n == 0 else 2) if pick == color(n) else 0
    if pick in RANGES:
        return 36 // len(RANGES[pick]) if n in RANGES[pick] else 0
    if pick not in {str(j) for j in WHEEL}:
        raise Denied("0 ile 36 arasında sayı seç.")
    return 36 if int(pick) == n else 0


def instant(kind, pick, stake):
    if kind == "zar" and pick in ("tek", "çift"):
        idx = secrets.randbelow(8)
        faces = CORNERS[idx]
        total = sum(faces)
        result = "tek" if total % 2 else "çift"
        label = f"{' + '.join(map(str, faces))} = {total} · {result}"
        asset = f"die-{idx + 1}"
        mult = 2 if result == pick else 0
    elif kind == "para" and pick in ("yazı", "tura"):
        label = secrets.choice(("yazı", "tura"))
        asset = "coin-Y" if label == "yazı" else "coin-T"
        mult = 2 if label == pick else 0
    elif kind == "rulet":
        n = secrets.randbelow(37)
        label = f"{n} · {color(n)}"
        asset = f"wheel-{n}"
        mult = roulette(pick, n)
    else:
        raise Denied("Geçerli bir tahmin seç.")
    return Turn(kind, f"**{label}**\nTahminin · {pick}", stake, mult * stake, asset)


def score(cards):
    total = sum(
        11 if c[:-1] == "A" else 10 if c[:-1] in ("J", "Q", "K") else int(c[:-1]) for c in cards
    )
    for c in cards:
        if total > 21 and c.startswith("A"):
            total -= 10
    return total


def deal(stake):
    deck = [
        r + s
        for r in ["A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K"]
        for s in "♠♥♦♣"
    ]
    secrets.SystemRandom().shuffle(deck)
    return {
        "kind": "blackjack",
        "player": deck[:2],
        "dealer": deck[2:4],
        "deck": deck[4:],
        "stake": stake,
    }


def hand(state, action):
    player, dealer, deck = state["player"], state["dealer"], state["deck"]
    stake = state["stake"]
    if action == "kart":
        player.append(deck.pop())
    p, d = score(player), score(dealer)
    payout = None
    if action == "başla" and 21 in (p, d):
        payout = stake if p == d else 2 * stake if p == 21 else 0
    elif action == "dur" or p >= 21 or d == 21:
        while p <= 21 and score(dealer) < 17:
            dealer.append(deck.pop())
        d = score(dealer)
        payout = 0 if p > 21 else stake * 2 if d > 21 or p > d else stake if p == d else 0
    shown = dealer if payout is not None else dealer[:1]
    if action:
        state["token"] = secrets.token_hex(12)
    msg = f"**Masa · {score(shown)}{' + ?' if payout is None else ''}**\n{'  '.join(shown)}{'  🂠' if payout is None else ''}\n\n**Sen · {p}**\n{'  '.join(player)}"
    return Turn("blackjack", msg, stake, payout, "cards", state["token"])


def play(db, gid, uid, kind=None, text="", *, stake=5, token=None):
    if type(stake) is not int or not 1 <= stake <= 100000:
        raise Denied("Bahis 1–100.000 Basri Coin arasında olmalı.")
    with db:
        expire_games(db)
        row = db.execute("SELECT state FROM games WHERE guild=? AND user=?", (gid, uid)).fetchone()
        if row:
            state = json.loads(row[0])
            if state["kind"] != "blackjack":
                raise Denied("Eski oyun oturumu sona erince tekrar dene (en fazla 15 dk).")
            if kind or token and (token != state["token"] or text not in ("kart", "dur")):
                raise Denied("Güncel elini /casino ile aç.")
            stake = state["stake"]
            turn = hand(state, text if token else "")
            if not token:
                return turn
        elif token:
            raise Denied("Bu el sona erdi.")
        elif not kind:
            return None
        else:
            rewards = db.execute(
                """SELECT reason FROM ledger WHERE guild=? AND user=? AND delta>0
   AND created>=unixepoch('now','+3 hours','start of day','-3 hours')""",
                (gid, uid),
            )
            if sum(reason in GAMES for (reason,) in rewards) >= 50:
                raise Denied("Bugün 50 oyun ödülüne ulaştın.")
            if not db.execute(
                "UPDATE wallet SET balance=balance-? WHERE guild=? AND user=? AND balance>=?",
                (stake, gid, uid, stake),
            ).rowcount:
                raise Denied(f"{stake} Basri Coin gerekiyor. /günlük ile ödül al.")
            record(db, gid, uid, -stake, kind)
            if kind == "blackjack":
                state = deal(stake)
                turn = hand(state, "başla")
            else:
                turn = instant(kind, text, stake)
        if turn.payout is None:
            db.execute(
                "INSERT OR REPLACE INTO games VALUES(?,?,?,unixepoch()+900)",
                (gid, uid, json.dumps(state)),
            )
        else:
            db.execute("DELETE FROM games WHERE guild=? AND user=?", (gid, uid))
            finish_game(db, gid, uid, turn.kind, stake, turn.payout - stake)
            win = turn.payout > stake
            db.execute(
                "UPDATE wallet SET played=played+1,won=won+?,balance=balance+? WHERE guild=? AND user=?",
                (int(win), turn.payout, gid, uid),
            )
            if turn.payout:
                record(db, gid, uid, turn.payout, turn.kind if win else "Bahis iadesi")
    return turn
