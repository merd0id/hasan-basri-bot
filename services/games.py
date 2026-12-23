"""Casino kuralları. Görseller yalnızca kesinleşen sonucu gösterir."""

import json
import secrets
from dataclasses import dataclass

from database.release import expire_games, finish_game, record
from database.store import Denied

GAMES = {
    "zar": "🎲 Zar",
    "para": "🪙 Yazı tura",
    "blackjack": "🃏 Blackjack",
    "rulet": "🎡 Rulet",
    "slot": "🎰 Slot",
    "çark": "🎯 Çark",
    "poker": "♠️ Poker",
}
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
OUTSIDE = {
    "Tek": range(1, 37, 2),
    "Çift": range(2, 37, 2),
    "Üst sıra": range(3, 37, 3),
    "Orta sıra": range(2, 37, 3),
    "Alt sıra": range(1, 37, 3),
}
COLORS = ("kırmızı", "siyah", "yeşil")


# Bir oyun adımının sonucunu, ödemesini ve çizilecek görselini taşır. payout boşsa el sürüyordur,
# token doğru elin düğmesini doğrular.
# Kullanan: instant, hand, draw_hand.
@dataclass(frozen=True)
class Turn:
    kind: str
    message: str
    stake: int
    payout: int | None
    asset: str = ""
    token: str = ""


# Rulet sayısının rengini WHEEL sırasından bulur. Çark üzerindeki dizilim ile kazanma kuralı aynı
# veriye dayanır.
# Çağıran: roulette, instant, tools.render_table.board.
def color(n):
    return "yeşil" if n == 0 else "kırmızı" if n in WHEEL[1::2] else "siyah"


# Renk, dış bahis, aralık veya tek sayı tahmininin ödeme katını hesaplar. Tanınmayan sayı bahis
# alınmadan önce hataya dönüşür.
# Çağıran: instant.
# Kullandığı: color, database.store.Denied.
def roulette(pick, n):
    if pick in COLORS:
        return (36 if n == 0 else 2) if pick == color(n) else 0
    if pick in OUTSIDE:
        return 36 // len(OUTSIDE[pick]) if n in OUTSIDE[pick] else 0
    if pick in RANGES:
        return 36 // len(RANGES[pick]) if n in RANGES[pick] else 0
    if pick not in {str(j) for j in WHEEL}:
        raise Denied("0 ile 36 arasında sayı seç.")
    return 36 if int(pick) == n else 0


PRIZES = (0, 1, 0, 2, 0, 1, 0, 4)


# Beş kartı değerlendirip elin adını ve ödeme katını döndürür. A, 2, 3, 4, 5 dizisini de kent
# sayar.
# Çağıran: instant, draw_hand.
def poker(cards):
    ranks = ["23456789TJQKA".index(c[0]) for c in cards]
    counts = sorted([ranks.count(r) for r in set(ranks)], reverse=True)
    flush = len({c[1] for c in cards}) == 1
    straight = len(counts) == 5 and (max(ranks) - min(ranks) == 4 or set(ranks) == {12, 0, 1, 2, 3})
    if flush and straight:
        return "Sıralı renk", 50
    if counts[0] == 4:
        return "Kare", 25
    if counts == [3, 2]:
        return "Ful", 12
    if flush:
        return "Renk", 8
    if straight:
        return "Kent", 6
    if counts[0] == 3:
        return "Üçlü", 4
    if counts[:2] == [2, 2]:
        return "İki çift", 3
    if counts[0] == 2:
        return "Çift", 1
    return "Yüksek kart", 0


# Tek hamlede biten oyunların sonucunu güvenli rastgelelikle üretir. Görsel adı sonuçtan türetilir,
# böylece animasyon ödemeyle çelişmez.
# Çağıran: play.
# Kullandığı: poker, Turn, color, roulette, database.store.Denied.
def instant(kind, pick, stake):
    if pick == "oyna" and kind in ("slot", "çark", "poker"):
        if kind == "slot":
            result = "".join(secrets.choice("ABCDE") for _ in range(3))
            mult = {1: 10, 2: 1, 3: 0}[len(set(result))]
            label = " · ".join(result)
        elif kind == "çark":
            result = str(secrets.randbelow(len(PRIZES)))
            mult = PRIZES[int(result)]
            label = "Çark durdu"
        else:
            cards = secrets.SystemRandom().sample(
                [r + s for r in "23456789TJQKA" for s in "♠♥♣♦"], 5
            )
            label, mult = poker(cards)
            result = " ".join(cards).replace("T", "10")
            label += " · " + result
        return Turn(kind, f"**{label}** · {mult}×", stake, stake * mult, f"{kind}-{result}")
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


# Blackjack elini toplar ve 21 aşılırsa asları 11 yerine 1 sayar. Oyuncu ve krupiye aynı hesabı
# kullanır.
# Çağıran: hand.
def score(cards):
    total = sum(
        11 if c[:-1] == "A" else 10 if c[:-1] in ("J", "Q", "K") else int(c[:-1]) for c in cards
    )
    for c in cards:
        if total > 21 and c.startswith("A"):
            total -= 10
    return total


# Desteyi karıştırıp iki tarafa ikişer kart verir. Kalan desteyi de döndürür ki sonraki kartlar
# veritabanındaki aynı desteden gelsin.
# Çağıran: play.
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


# Kart çekme veya durma hamlesini uygular ve gerekirse krupiyeyi oynatır. Her hamlede token
# değişir, eski düğme ikinci kez kullanılamaz.
# Çağıran: play.
# Kullandığı: score, Turn.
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


# Sunucu ve kişisel bahis sınırları ile bugünkü oyun özetini okur. play kuralları, casino ekranı
# ise gösterimi bu sonuçla yapar.
# Çağıran: cogs.casino.Table.open_limits, cogs.casino.show, play.
def limits(db, gid, uid):
    server = db.execute(
        "SELECT value FROM preferences WHERE guild=? AND key='casino_cap'", (gid,)
    ).fetchone()
    cap = int(server[0]) if server else 100_000
    personal = db.execute(
        "SELECT stake,loss FROM hb_limits WHERE guild=? AND user=?", (gid, uid)
    ).fetchone()
    if personal:
        cap = min(cap, personal[0])
    rounds, net, lost = db.execute(
        """SELECT count(*),coalesce(sum(net),0),coalesce(sum(max(0,-net)),0) FROM hb_rounds WHERE guild=? AND user=? AND stamp>=unixepoch('now','+3 hours','start of day','-3 hours')""",
        (gid, uid),
    ).fetchone()
    return cap, personal[1] if personal else None, rounds, net, lost


# Pokerde seçilen kartları bir kez değiştirip eli sonuçlandırır. Seçim yoksa yalnızca dağıtılan
# kartları gösterir ve elin sürdüğünü bildirir.
# Çağıran: play.
# Kullandığı: database.store.Denied, poker, Turn.
def draw_hand(state, pick):
    cards = state["player"]
    stake = state["stake"]
    if pick:
        if pick != "kal":
            indices = pick.split(",")
            if len(set(indices)) != len(indices) or not set(indices) <= set("12345"):
                raise Denied("Değiştirmek istediğin kartları seç.")
            for index in indices:
                cards[int(index) - 1] = state["deck"].pop()
        label, mult = poker(cards)
    else:
        label, mult = "Değiştirilecek kartları seç veya elini koru", None
    result = " ".join(cards).replace("T", "10")
    return Turn(
        "poker",
        f"**{label}** · {result}",
        stake,
        None if mult is None else stake * mult,
        "poker-" + result,
        state["token"],
    )


# Bütün casino hamlelerinin veritabanı kapısıdır. Süresi dolan eli kapatır, sınırları denetler,
# bahsi düşer ve ödemeyi tek işlemde yazar.
# Çağıran: cogs.casino.Table.history, cogs.casino.Table.choose, cogs.casino.Casino.casino.
# Kullandığı: database.store.Denied, database.release.expire_games, draw_hand, hand, limits ve 4
# yer daha.
def play(db, gid, uid, kind=None, text="", *, stake=5, token=None):
    if type(stake) is not int or not 1 <= stake <= 100000:
        raise Denied("Bahis 1–100.000 Basri Coin arasında olmalı.")
    with db:
        expire_games(db)
    with db:
        row = db.execute("SELECT state FROM games WHERE guild=? AND user=?", (gid, uid)).fetchone()
        if row:
            state = json.loads(row[0])
            if state["kind"] == "poker":
                if kind or token and (token != state["token"] or not text):
                    raise Denied("Güncel elini /casino ile aç.")
                stake = state["stake"]
                turn = draw_hand(state, text if token else "")
                if not token:
                    return turn
            elif state["kind"] != "blackjack":
                raise Denied("Eski oyun oturumu sona erince tekrar dene (en fazla 15 dk).")
            elif kind or token and (token != state["token"] or text not in ("kart", "dur")):
                raise Denied("Güncel elini /casino ile aç.")
            else:
                stake = state["stake"]
                turn = hand(state, text if token else "")
                if not token:
                    return turn
        elif token:
            raise Denied("Bu el sona erdi.")
        elif not kind:
            return None
        else:
            pause = db.execute(
                "SELECT until FROM hb_pause WHERE guild=? AND user=? AND until>unixepoch()",
                (gid, uid),
            ).fetchone()
            if pause:
                raise Denied(f"Oyun molan <t:{pause[0]}:R> bitecek.")
            cap, budget, _, _, lost = limits(db, gid, uid)
            if stake > cap:
                raise Denied(f"Tek bahis sınırın {cap} BC.")
            if budget is not None and lost + stake > budget:
                raise Denied(
                    f"Günlük kayıp sınırına kalan {max(0, budget - lost)} BC. Türkiye saatiyle gece yarısında yenilenir."
                )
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
            if kind == "poker" and text == "dağıt":
                deck = [r + s for r in "23456789TJQKA" for s in "♠♥♣♦"]
                secrets.SystemRandom().shuffle(deck)
                state = {
                    "kind": kind,
                    "stake": stake,
                    "player": deck[:5],
                    "deck": deck[5:],
                    "token": secrets.token_hex(10),
                }
                turn = draw_hand(state, "")
            elif kind == "blackjack":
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
