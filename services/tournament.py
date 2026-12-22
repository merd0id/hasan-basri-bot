"""Tek maç eleme usulü turnuva tablosu. Discord nesnesi kullanmaz."""

import json
import secrets

from database.release import credit
from database.store import Denied

LIMIT = 32


def install(db):
    """Turnuva tablolarını hazırla."""
    db.executescript("""
    CREATE TABLE IF NOT EXISTS cups(
      id INTEGER PRIMARY KEY,guild INTEGER,channel INTEGER,message INTEGER,title TEXT,
      teams INTEGER,capacity INTEGER,prize INTEGER,state TEXT,rounds TEXT DEFAULT '[]',
      created INTEGER DEFAULT(unixepoch()));
    CREATE UNIQUE INDEX IF NOT EXISTS cup_active ON cups(guild) WHERE state IN ('kayıt','sürüyor');
    CREATE TABLE IF NOT EXISTS cup_entries(
      cup INTEGER,user INTEGER,name TEXT,PRIMARY KEY(cup,user));
    CREATE TABLE IF NOT EXISTS cup_roster(
      cup INTEGER,captain INTEGER,user INTEGER,PRIMARY KEY(cup,user));
    CREATE TABLE IF NOT EXISTS cup_rooms(
      cup INTEGER,a INTEGER,b INTEGER,channel INTEGER,message INTEGER PRIMARY KEY,claim INTEGER,
      UNIQUE(cup,a,b));
    """)
    columns = {row[1] for row in db.execute("PRAGMA table_info(cups)")}
    with db:
        # third: [oyuncu, oyuncu, kazanan]. İstenmediyse NULL, yarı final bekleniyorsa [].
        if "third" not in columns:
            db.execute("ALTER TABLE cups ADD COLUMN third TEXT")
        if "rooms" not in columns:
            db.execute("ALTER TABLE cups ADD COLUMN rooms INTEGER NOT NULL DEFAULT 0")


def active(db, guild):
    """Sunucunun açık turnuvasını sözlük olarak döndür."""
    row = db.execute(
        "SELECT id FROM cups WHERE guild=? AND state IN ('kayıt','sürüyor')", (guild,)
    ).fetchone()
    if not row:
        raise Denied("Açık turnuva yok.")
    return load(db, row[0])


KEYS = (
    "id",
    "channel",
    "message",
    "title",
    "teams",
    "capacity",
    "prize",
    "state",
    "rounds",
    "third",
    "rooms",
)


def load(db, cup):
    """Turnuvayı durumundan bağımsız oku."""
    row = db.execute(f"SELECT {','.join(KEYS)} FROM cups WHERE id=?", (cup,)).fetchone()
    data = dict(zip(KEYS, row, strict=True))
    data["rounds"] = json.loads(data["rounds"])
    data["third"] = json.loads(data["third"]) if data["third"] else None
    return data


def entries(db, cup):
    """Katılımcı kimliklerini görünen adlarıyla döndür."""
    return dict(db.execute("SELECT user,name FROM cup_entries WHERE cup=? ORDER BY rowid", (cup,)))


def create(db, guild, channel, title, teams, capacity, prize, third=False, rooms=False):
    """Sunucuda aynı anda yalnızca bir turnuva aç."""
    with db:
        row = db.execute(
            "INSERT OR IGNORE INTO cups(guild,channel,title,teams,capacity,prize,state,third,rooms) VALUES(?,?,?,?,?,?,'kayıt',?,?) RETURNING id",
            (
                guild,
                channel,
                title,
                int(teams),
                capacity,
                prize,
                "[]" if third else None,
                int(rooms),
            ),
        ).fetchone()
    if not row:
        raise Denied("Önce açık turnuvayı bitir veya iptal et.")
    return row[0]


def join(db, guild, message, user, name):
    """Kaydı, kontenjan ve durum denetimiyle aynı işlemde yap."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        cup = active(db, guild)
        if cup["message"] != message or cup["state"] != "kayıt":
            raise Denied("Bu turnuvanın kayıtları kapandı.")
        current = entries(db, cup["id"])
        if user in current:
            raise Denied("Zaten kayıtlısın.")
        if len(current) >= cup["capacity"]:
            raise Denied("Kontenjan doldu.")
        if name.casefold() in {n.casefold() for n in current.values()} and cup["teams"]:
            raise Denied("Bu takım adı alınmış.")
        if db.execute(
            "SELECT 1 FROM cup_roster WHERE cup=? AND user=?", (cup["id"], user)
        ).fetchone():
            raise Denied("Başka bir takımın kadrosundasın. Önce Ayrıl düğmesini kullan.")
        db.execute("INSERT INTO cup_entries VALUES(?,?,?)", (cup["id"], user, name))


def leave(db, guild, message, user):
    """Yalnızca kayıt aşamasında ayrılmaya izin ver."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        cup = active(db, guild)
        if cup["message"] != message or cup["state"] != "kayıt":
            raise Denied("Turnuva başladı. Yetkiliye haber ver.")
        key = (cup["id"], user)
        if db.execute("DELETE FROM cup_entries WHERE cup=? AND user=?", key).rowcount:
            db.execute("DELETE FROM cup_roster WHERE cup=? AND captain=?", key)
        elif not db.execute("DELETE FROM cup_roster WHERE cup=? AND user=?", key).rowcount:
            raise Denied("Kayıtlı değilsin.")


def roster(db, cup):
    """Kaptan kimliğine göre takım arkadaşlarını getir."""
    teams = {}
    for captain, user in db.execute(
        "SELECT captain,user FROM cup_roster WHERE cup=? ORDER BY rowid", (cup,)
    ):
        teams.setdefault(captain, []).append(user)
    return teams


def set_roster(db, guild, message, captain, users):
    """Kaptanın seçtiği kadroyu kaydet. Üye aynı anda iki takımda olamaz."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        cup = active(db, guild)
        if cup["message"] != message or cup["state"] != "kayıt":
            raise Denied("Kadro yalnızca kayıtlar açıkken değişir.")
        captains = entries(db, cup["id"])
        if not cup["teams"] or captain not in captains:
            raise Denied("Kadroyu yalnızca kayıtlı takım kaptanı düzenler.")
        db.execute("DELETE FROM cup_roster WHERE cup=? AND captain=?", (cup["id"], captain))
        for user in users:
            if user in captains:
                raise Denied("Kaptanlar başka bir takımın kadrosuna eklenemez.")
            if not db.execute(
                "INSERT OR IGNORE INTO cup_roster VALUES(?,?,?)", (cup["id"], captain, user)
            ).rowcount:
                raise Denied("Seçtiğin bir üye başka bir takımda.")


def bracket(players):
    """İlk turu kur. Boş yerler en çok bir tur atlatır, iki boş yer eşleşmez."""
    size = 2
    while size < len(players):
        size *= 2
    half = size // 2
    # İlk yarı her maçın birinci oyuncusudur. Eksikler yalnızca ikinci sıraya düşer.
    second = players[half:] + [None] * (size - len(players))
    return [[a, b, None if b else a] for a, b in zip(players[:half], second, strict=True)]


def advance(rounds):
    """Tur bittiyse sonraki turu ekle. Şampiyon belliyse kimliğini döndür."""
    winners = [match[2] for match in rounds[-1]]
    if None in winners:
        return None
    if len(winners) == 1:
        return winners[0]
    rounds.append([[a, b, None] for a, b in zip(winners[::2], winners[1::2], strict=True)])
    return None


def start(db, guild):
    """Kayıtları kapat ve kurayı çek."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        cup = active(db, guild)
        if cup["state"] != "kayıt":
            raise Denied("Turnuva zaten başladı.")
        players = list(entries(db, cup["id"]))
        if len(players) < 2:
            raise Denied("Başlatmak için en az iki katılımcı gerekli.")
        secrets.SystemRandom().shuffle(players)
        rounds = [bracket(players)]
        advance(rounds)
        db.execute(
            "UPDATE cups SET state='sürüyor',rounds=? WHERE id=?", (json.dumps(rounds), cup["id"])
        )


def pending(rounds, user, third=None):
    """Oyuncunun sonuç bekleyen maçını bul. Üçüncülük maçı son turla birlikte sürer."""
    matches = (rounds[-1] if rounds else []) + ([third] if third else [])
    match = next((m for m in matches if user in m[:2] and not m[2]), None)
    if not match:
        raise Denied("Bu üyenin sonuç bekleyen maçı yok.")
    return match


def losers(matches):
    return [b if w == a else a for a, b, w in matches if b is not None and w]


def settle(db, guild, cup):
    """Turu ilerlet, bitince ödülü aynı işlemde bir kez öde. Şampiyonu döndür."""
    rounds, third = cup["rounds"], cup["third"]
    champion = advance(rounds)
    if third == [] and len(rounds) > 1 and len(rounds[-1]) == 1:
        beaten = losers(rounds[-2])
        # Üç katılımcıda tek yarı finalist elenir. Maçsız üçüncü olur.
        third = [*beaten, None] if len(beaten) == 2 else None
    done = champion and not (third and not third[2])
    db.execute(
        "UPDATE cups SET rounds=?,third=?,state=? WHERE id=?",
        (
            json.dumps(rounds),
            None if third is None else json.dumps(third),
            "bitti" if done else "sürüyor",
            cup["id"],
        ),
    )
    if done and cup["prize"]:
        credit(db, guild, champion, cup["prize"], "Turnuva • " + cup["title"])
    return champion if done else None


def result(db, guild, winner, expected):
    """Sonucu yaz. Son maçta ödülü aynı işlemde bir kez öde.

    expected onaylanan eşleşmedir. Onay beklerken tablo değiştiyse sonuç yazılmaz.
    """
    with db:
        db.execute("BEGIN IMMEDIATE")
        cup = active(db, guild)
        match = pending(cup["rounds"], winner, cup["third"])
        if match != expected or cup["state"] != "sürüyor":
            raise Denied("Tablo değişti. Tekrar dene.")
        match[2] = winner
        return settle(db, guild, cup)


def mistake(cup, winner):
    """Yanlış girilen son maçı bul. Rakibin sonraki maçı oynandıysa düzeltilemez.

    (tur, sıra) döndürür. Üçüncülük maçında tur None olur.
    """
    rounds, third = cup["rounds"], cup["third"]
    if cup["state"] != "sürüyor":
        raise Denied("Yalnızca süren turnuvada sonuç düzeltilebilir.")
    if third and winner in third[:2] and third[2] and third[2] != winner:
        return None, 0
    for turn in range(len(rounds) - 1, -1, -1):
        for index, (a, b, w) in enumerate(rounds[turn]):
            if winner not in (a, b) or not w or w == winner:
                continue
            if turn + 1 < len(rounds) and rounds[turn + 1][index // 2][2]:
                raise Denied("Sonraki maç oynandığı için bu sonuç değiştirilemez.")
            if turn == len(rounds) - 2 and third and third[2]:
                raise Denied("Üçüncülük maçı oynandığı için bu sonuç değiştirilemez.")
            return turn, index
    raise Denied("Bu üyenin düzeltilebilecek bir yenilgisi yok.")


def correct(db, guild, winner, expected):
    """Onaylanan yanlış sonucu çevir ve sonraki turdaki yeri yeni kazanana ver."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        cup = active(db, guild)
        turn, index = mistake(cup, winner)
        if (turn, index) != expected:
            raise Denied("Tablo değişti. Tekrar dene.")
        rounds, third = cup["rounds"], cup["third"]
        if turn is None:
            third[2] = winner
        else:
            match = rounds[turn][index]
            old, match[2] = match[2], winner
            if turn + 1 < len(rounds):
                following = rounds[turn + 1][index // 2]
                following[following.index(old)] = winner
            if turn == len(rounds) - 2 and third:
                third[third.index(winner)] = old
        db.execute(
            "UPDATE cups SET rounds=?,third=? WHERE id=?",
            (json.dumps(rounds), json.dumps(third) if third is not None else None, cup["id"]),
        )


def waiting(cup):
    """Oynanabilir maçları döndür."""
    matches = (cup["rounds"][-1] if cup["rounds"] else []) + (
        [cup["third"]] if cup["third"] else []
    )
    return [m for m in matches if m[1] is not None and not m[2]]


def claim(db, guild, message, user, own):
    """Maç odasından gelen bildirimi işle.

    Kazandığını söyleyen taraf rakibini bekler. Rakibin kazandığını söylemek sonucu kesinleştirir.
    ('bekliyor' | 'anlaşmazlık' | 'sonuç', kazanan, maç) döndürür.
    """
    with db:
        db.execute("BEGIN IMMEDIATE")
        cup = active(db, guild)
        row = db.execute(
            "SELECT a,b,claim FROM cup_rooms WHERE cup=? AND message=?", (cup["id"], message)
        ).fetchone()
        match = row and next((m for m in waiting(cup) if set(m[:2]) == set(row[:2])), None)
        if not match:
            raise Denied("Bu maç bitti veya eşleşme değişti.")
        if user not in match[:2]:
            raise Denied("Sonucu yalnızca maçtaki oyuncular veya takım kaptanları bildirir.")
        other = next(uid for uid in match[:2] if uid != user)
        if not own:
            return "sonuç", other, match
        if row[2] == other:
            return "anlaşmazlık", None, match
        db.execute("UPDATE cup_rooms SET claim=? WHERE message=?", (user, message))
        return "bekliyor", user, match


def cancel(db, guild):
    """Açık turnuvayı ödül vermeden kapat."""
    with db:
        db.execute("UPDATE cups SET state='iptal' WHERE id=?", (active(db, guild)["id"],))
