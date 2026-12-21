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
    """)


def active(db, guild):
    """Sunucunun açık turnuvasını sözlük olarak döndür."""
    row = db.execute(
        "SELECT id,channel,message,title,teams,capacity,prize,state,rounds FROM cups WHERE guild=? AND state IN ('kayıt','sürüyor')",
        (guild,),
    ).fetchone()
    if not row:
        raise Denied("Açık turnuva yok.")
    keys = ("id", "channel", "message", "title", "teams", "capacity", "prize", "state", "rounds")
    return dict(zip(keys, row, strict=True)) | {"rounds": json.loads(row[-1])}


def entries(db, cup):
    """Katılımcı kimliklerini görünen adlarıyla döndür."""
    return dict(db.execute("SELECT user,name FROM cup_entries WHERE cup=? ORDER BY rowid", (cup,)))


def create(db, guild, channel, title, teams, capacity, prize):
    """Sunucuda aynı anda yalnızca bir turnuva aç."""
    with db:
        row = db.execute(
            "INSERT OR IGNORE INTO cups(guild,channel,title,teams,capacity,prize,state) VALUES(?,?,?,?,?,?,'kayıt') RETURNING id",
            (guild, channel, title, int(teams), capacity, prize),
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
        db.execute("INSERT INTO cup_entries VALUES(?,?,?)", (cup["id"], user, name))


def leave(db, guild, message, user):
    """Yalnızca kayıt aşamasında ayrılmaya izin ver."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        cup = active(db, guild)
        if cup["message"] != message or cup["state"] != "kayıt":
            raise Denied("Turnuva başladı. Yetkiliye haber ver.")
        if not db.execute(
            "DELETE FROM cup_entries WHERE cup=? AND user=?", (cup["id"], user)
        ).rowcount:
            raise Denied("Kayıtlı değilsin.")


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


def pending(rounds, user):
    """Oyuncunun sonuç bekleyen maçını bul."""
    match = next((m for m in rounds[-1] if user in m[:2] and not m[2]), None) if rounds else None
    if not match:
        raise Denied("Bu üyenin sonuç bekleyen maçı yok.")
    return match


def result(db, guild, winner, expected):
    """Sonucu yaz. Son maçta ödülü aynı işlemde bir kez öde.

    expected onaylanan eşleşmedir. Onay beklerken tablo değiştiyse sonuç yazılmaz.
    """
    with db:
        db.execute("BEGIN IMMEDIATE")
        cup = active(db, guild)
        rounds = cup["rounds"]
        match = pending(rounds, winner)
        if match != expected or cup["state"] != "sürüyor":
            raise Denied("Tablo değişti. Tekrar dene.")
        match[2] = winner
        champion = advance(rounds)
        db.execute(
            "UPDATE cups SET rounds=?,state=? WHERE id=?",
            (json.dumps(rounds), "bitti" if champion else "sürüyor", cup["id"]),
        )
        if champion and cup["prize"]:
            credit(db, guild, champion, cup["prize"], "Turnuva • " + cup["title"])
    return champion


def cancel(db, guild):
    """Açık turnuvayı ödül vermeden kapat."""
    with db:
        db.execute("UPDATE cups SET state='iptal' WHERE id=?", (active(db, guild)["id"],))
