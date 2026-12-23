"""Mesaj bildirimlerinin SQLite kayıtları. Şema kurulumu Discord modüllerini yüklemesin diye ayrıdır."""

from collections import namedtuple

FIELDS = (
    "id guild channel message author reporter reason created state handler closed deleted room card"
)
Report = namedtuple("Report", FIELDS)
COLUMNS = ",".join(Report._fields)
OUTCOMES = {"acted": "İşlem yapıldı", "dismissed": "İhlal bulunmadı"}


def install(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS reports(
        id INTEGER PRIMARY KEY AUTOINCREMENT,guild INTEGER,channel INTEGER,message INTEGER,
        author INTEGER,reporter INTEGER,reason TEXT,created INTEGER DEFAULT(unixepoch()),
        state TEXT DEFAULT 'open',handler INTEGER,closed INTEGER,deleted INTEGER DEFAULT 0,
        room INTEGER,card INTEGER);
    CREATE INDEX IF NOT EXISTS reports_state ON reports(guild,state,message);
    """)


def prune(db):
    """Çağıran işlem açar."""
    db.execute("DELETE FROM reports WHERE created<unixepoch()-7776000")


def add(db, message, gid, reporter, reason):
    with db:
        return db.execute(
            "INSERT INTO reports(guild,channel,message,author,reporter,reason) VALUES(?,?,?,?,?,?)",
            (gid, message.channel.id, message.id, message.author.id, reporter, reason),
        ).lastrowid


def attach(db, number, card):
    """Sonucun işleneceği log kartını kaydet."""
    with db:
        db.execute(
            "UPDATE reports SET room=?,card=? WHERE id=?", (card.channel.id, card.id, number)
        )


def discard(db, number):
    with db:
        db.execute("DELETE FROM reports WHERE id=?", (number,))


def pending(db, gid):
    """Bekleyen mesaj sayısı ve en eski bildirimin zamanı. Aynı mesaj bir kez sayılır."""
    return db.execute(
        "SELECT count(DISTINCT message),min(created) FROM reports WHERE guild=? AND state='open'",
        (gid,),
    ).fetchone()


def rows(db, gid, is_open):
    """Açık bildirimler eskiden yeniye, sonuçlananların son 30 kaydı yeniden eskiye."""
    query = f"SELECT {COLUMNS} FROM reports WHERE guild=? AND state"
    query += (
        "='open' ORDER BY id LIMIT 200"
        if is_open
        else "!='open' ORDER BY closed DESC,id DESC LIMIT 30"
    )
    return [Report(*row) for row in db.execute(query, (gid,))]
