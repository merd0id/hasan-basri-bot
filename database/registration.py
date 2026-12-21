"""Başvurular ve inceleme mesajları arasındaki bağlantı."""

import time
from dataclasses import dataclass

from database.store import Denied


@dataclass(frozen=True)
class Application:
    id: int
    guild: int
    user: int
    alias: str
    games: str
    created: int
    state: str
    reviewer: int | None
    reason: str
    message: int | None
    resolved: int | None
    age: int | None = None
    gender: str = ""
    birthday: str = ""
    favorite: str = ""


class Applications:
    def __init__(self, store):
        """Başvuru sorgularını verilen veritabanına bağla."""
        self.db = store.db
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS applications(
        id INTEGER PRIMARY KEY,guild INTEGER,user INTEGER,alias TEXT,games TEXT,created INTEGER,
        state TEXT,reviewer INTEGER,reason TEXT DEFAULT '',message INTEGER,resolved INTEGER);
        CREATE UNIQUE INDEX IF NOT EXISTS active_request ON applications(guild,user) WHERE state='pending';
        CREATE INDEX IF NOT EXISTS request_lookup ON applications(guild,user,id);
        """)

        columns = {r[1] for r in self.db.execute("PRAGMA table_info(applications)")}
        for key in ("age", "gender", "birthday", "favorite"):
            if key not in columns:
                kind = "INTEGER" if key == "age" else "TEXT DEFAULT ''"
                self.db.execute(f"ALTER TABLE applications ADD COLUMN {key} {kind}")

    def latest(self, guild, user):
        """Üyenin son başvurusunu getir."""
        row = self.db.execute(
            "SELECT * FROM applications WHERE guild=? AND user=? ORDER BY id DESC LIMIT 1",
            (guild, user),
        ).fetchone()
        return Application(*row) if row else None

    def open(self, guild, number):
        """Açık başvuruyu bul."""
        row = self.db.execute(
            "SELECT * FROM applications WHERE guild=? AND id=? AND state='pending'", (guild, number)
        ).fetchone()
        if not row:
            raise Denied("Bu başvuru sonuçlandı veya geri çekildi. Listeyi yenile.")
        return Application(*row)

    def submit(self, guild, user, alias, games, *, age=None, gender="", birthday="", favorite=""):
        """Yeni başvuruyu kaydet."""
        now = int(time.time())
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            last = self.latest(guild, user)
            if last and last.state == "pending":
                raise Denied(f"#{last.id} numaralı başvurun zaten incelemede.")
            if last and last.state in ("cancelled", "rejected") and now - last.resolved < 300:
                raise Denied(f"<t:{last.resolved + 300}:R> tekrar başvurabilirsin.")
            number = self.db.execute(
                """INSERT INTO applications(guild,user,alias,games,created,state,age,gender,birthday,favorite)
            VALUES(?,?,?,?,?,'pending',?,?,?,?)""",
                (guild, user, alias, games, now, age, gender, birthday, favorite),
            ).lastrowid
        return self.open(guild, number)

    def revise(self, previous, updated):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.open(previous.guild, previous.id) != previous:
                raise Denied("Başvuru değişti. İnceleme ekranını yeniden aç.")
            self.db.execute(
                """UPDATE applications SET alias=?,age=?,gender=?,games=?,birthday=?,favorite=?
                WHERE guild=? AND id=? AND state='pending'""",
                (
                    updated.alias,
                    updated.age,
                    updated.gender,
                    updated.games,
                    updated.birthday,
                    updated.favorite,
                    previous.guild,
                    previous.id,
                ),
            )
        return self.open(previous.guild, previous.id)

    def link(self, request, message):
        """Başvuruya inceleme mesajının kimliğini bağla."""
        with self.db:
            self.db.execute(
                "UPDATE applications SET message=? WHERE id=? AND guild=?",
                (message, request.id, request.guild),
            )

    def from_message(self, guild, message):
        """İnceleme mesajından başvuruyu bul."""
        row = self.db.execute(
            "SELECT id FROM applications WHERE guild=? AND message=?", (guild, message)
        ).fetchone()
        if not row:
            raise Denied("Başvuruyu /kayıtlar listesinden aç.")
        return self.open(guild, row[0])

    def finish(self, request, state, actor, reason=""):
        """Başvuruyu nihai duruma geçir."""
        if state not in {"approved", "rejected", "cancelled", "left"}:
            raise ValueError(state)
        with self.db:
            changed = self.db.execute(
                """UPDATE applications SET state=?,reviewer=?,reason=?,resolved=?,alias='',games='',age=NULL,gender='',birthday='',favorite=''
            WHERE guild=? AND id=? AND user=? AND state='pending'""",
                (state, actor, reason, int(time.time()), request.guild, request.id, request.user),
            ).rowcount
            if not changed:
                raise Denied("Bu başvuru zaten sonuçlandı.")

    def queue(self, guild, page=0):
        """Bekleyen başvuruları sırayla getir."""
        count = self.db.execute(
            "SELECT count(*) FROM applications WHERE guild=? AND state='pending'", (guild,)
        ).fetchone()[0]
        page = max(0, min(page, (count - 1) // 10))
        rows = self.db.execute(
            "SELECT * FROM applications WHERE guild=? AND state='pending' ORDER BY id LIMIT 10 OFFSET ?",
            (guild, page * 10),
        )
        return [Application(*row) for row in rows], page, count
