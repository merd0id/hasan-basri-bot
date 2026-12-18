import sqlite3
import time


class Denied(Exception):
    pass


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS settings(
                guild INTEGER PRIMARY KEY, mod INTEGER, member INTEGER);
            CREATE TABLE IF NOT EXISTS cases(
                id INTEGER PRIMARY KEY, guild INTEGER, actor INTEGER,
                target INTEGER, action TEXT, reason TEXT, created REAL, status TEXT);
            CREATE INDEX IF NOT EXISTS recent ON cases(guild, created);
        """)

        # Normalize legacy values before enforcing limits on existing cases.
        if self.db.execute("PRAGMA user_version").fetchone()[0] == 0:
            with self.db:
                self.db.executemany(
                    "UPDATE cases SET action=? WHERE action=?",
                    [
                        ("kick", "at"),
                        ("timeout", "sustur"),
                        ("warn", "uyar"),
                        ("approve", "onayla"),
                    ],
                )
                self.db.executemany(
                    "UPDATE cases SET status=? WHERE status=?",
                    [
                        ("completed", "tamamlandı"),
                        ("pending", "bekliyor"),
                        ("unknown", "belirsiz"),
                        ("rejected", "reddedildi"),
                    ],
                )
                self.db.execute("PRAGMA user_version=1")

    def setup(self, guild, mod, member):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?,?)", (guild, mod, member))

    def roles(self, guild):
        return self.db.execute("SELECT mod,member FROM settings WHERE guild=?", (guild,)).fetchone()

    def reserve(self, guild, actor, target, action, reason, owner=False):
        now = time.time()
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if not owner:
                # Pending attempts count too, including after a restart.
                for seconds, personal, total in [(600, 3, 5), (86400, 6, 10)]:
                    count, mine = self.db.execute(
                        """
                        SELECT count(*), coalesce(sum(actor=?),0) FROM cases
                        WHERE guild=? AND created>? AND action IN ('ban','kick','timeout')
                    """,
                        (actor, guild, now - seconds),
                    ).fetchone()
                    if action in ("ban", "kick", "timeout") and (
                        mine >= personal or count >= total
                    ):
                        raise Denied("Ceza limiti doldu. Sunucu sahibine haber ver.")
                recent = self.db.execute(
                    "SELECT count(*) FROM cases WHERE guild=? AND actor=? AND created>?",
                    (guild, actor, now - 60),
                ).fetchone()[0]
                if recent >= 5:
                    raise Denied("Bir dakika içinde en fazla 5 işlem yapabilirsin.")
            return self.db.execute(
                "INSERT INTO cases VALUES(NULL,?,?,?,?,?,?,?)",
                (guild, actor, target, action, reason, now, "pending"),
            ).lastrowid

    def finish(self, case, status):
        with self.db:
            self.db.execute("UPDATE cases SET status=? WHERE id=?", (status, case))

    def history(self, guild, target=None):
        return self.db.execute(
            """
            SELECT id,actor,target,action,reason,created,status FROM cases
            WHERE guild=? AND (? IS NULL OR target=?) ORDER BY id DESC LIMIT 8
        """,
            (guild, target, target),
        ).fetchall()
