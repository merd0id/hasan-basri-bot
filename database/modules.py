"""Additive community schema. The original cases migration owns user_version."""

import json
import secrets
import time

from database import community, content_cases, report_store, rewards, systems
from database.release import migrate, record
from database.store import Denied


def install(db):
    """Modüllerin kullandığı tabloları hazırla."""
    community.install(db)
    rewards.install(db)
    content_cases.install(db)
    systems.install(db)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS panel_history(
      id INTEGER PRIMARY KEY,guild INTEGER,actor INTEGER,setting TEXT,value INTEGER,created INTEGER DEFAULT(unixepoch()));
    CREATE INDEX IF NOT EXISTS history_guild ON panel_history(guild,id);
    CREATE TABLE IF NOT EXISTS votes(guild INTEGER,channel INTEGER,message INTEGER,user INTEGER,
      kind TEXT,value INTEGER,created INTEGER DEFAULT(unixepoch()),PRIMARY KEY(guild,channel,message,user,kind));
    CREATE TABLE IF NOT EXISTS arena(guild INTEGER,season TEXT,user INTEGER,points INTEGER,PRIMARY KEY(guild,season,user));
    CREATE TABLE IF NOT EXISTS module_versions(name TEXT PRIMARY KEY, version INTEGER);
    CREATE TABLE IF NOT EXISTS giveaways(
      guild INTEGER, message INTEGER PRIMARY KEY, channel INTEGER, prize TEXT, deadline INTEGER,
      winners INTEGER, capacity INTEGER, role INTEGER, minimum INTEGER, result TEXT);
    CREATE TABLE IF NOT EXISTS entries(
      message INTEGER, user INTEGER, PRIMARY KEY(message,user));
    CREATE TABLE IF NOT EXISTS tickets(
      guild INTEGER, channel INTEGER PRIMARY KEY, user INTEGER, category TEXT, handler INTEGER,
      deadline INTEGER, priority INTEGER DEFAULT 0, UNIQUE(guild,user));
    CREATE TABLE IF NOT EXISTS wallet(
      guild INTEGER,user INTEGER,balance INTEGER DEFAULT 0 CHECK(balance>=0),daily INTEGER,
      played INTEGER DEFAULT 0,won INTEGER DEFAULT 0,PRIMARY KEY(guild,user));
    CREATE TABLE IF NOT EXISTS games(
      guild INTEGER,user INTEGER,state TEXT,expires INTEGER,PRIMARY KEY(guild,user));
    CREATE TABLE IF NOT EXISTS invitations(
      guild INTEGER,user INTEGER,inviter INTEGER,active INTEGER,PRIMARY KEY(guild,user));
    CREATE INDEX IF NOT EXISTS invite_owner ON invitations(guild,inviter);
    CREATE TABLE IF NOT EXISTS timed_roles(
      guild INTEGER,user INTEGER,role INTEGER,expires INTEGER,PRIMARY KEY(guild,user,role));
    INSERT OR IGNORE INTO module_versions VALUES('community',1);
    """)
    migrate(db)
    from services import designer, panel_history

    panel_history.install(db)
    designer.install(db)
    report_store.install(db)


def enter(db, guild, message, user, roles, xp):
    """Süre, kapasite, rol ve XP koşullarını denetleyerek katılımı kaydet."""
    with db:
        row = db.execute(
            """SELECT deadline,capacity,role,minimum FROM giveaways
            WHERE guild=? AND message=? AND result IS NULL""",
            (guild, message),
        ).fetchone()
        if not row or row[0] <= time.time():
            raise Denied("Çekiliş sona erdi.")
        _, cap, role, minimum = row
        if role and role not in roles or xp < minimum:
            raise Denied("Katılım için gereken rol veya XP eksik.")
        count = db.execute("SELECT count(*) FROM entries WHERE message=?", (message,)).fetchone()[0]
        if cap and count >= cap:
            raise Denied("Katılım sınırına ulaşıldı.")
        if not db.execute("INSERT OR IGNORE INTO entries VALUES(?,?)", (message, user)).rowcount:
            raise Denied("Zaten katıldın.")
        if cap == count + 1:
            db.execute("UPDATE giveaways SET deadline=0 WHERE message=?", (message,))
        return count + 1


def draw(db, guild, message, cancel=False, eligible=None):
    """Çekilişi sonuçlandır veya iptal et."""
    with db:
        row = db.execute(
            "SELECT winners,result FROM giveaways WHERE guild=? AND message=?", (guild, message)
        ).fetchone()
        if not row:
            raise Denied("Çekiliş bulunamadı.")
        if row[1] is not None:
            return json.loads(row[1])
        users = [
            u
            for (u,) in db.execute("SELECT user FROM entries WHERE message=?", (message,))
            if eligible is None or eligible(u)
        ]
        result = None if cancel else secrets.SystemRandom().sample(users, min(row[0], len(users)))
        db.execute(
            "UPDATE giveaways SET result=?,deadline=0 WHERE message=?",
            (json.dumps(result), message),
        )
        return result


DAILY_SECONDS = 24 * 60 * 60


class DailyCooldown(Denied):
    def __init__(self, claimed_at):
        """Bir sonraki günlük ödül zamanını hata üzerinde taşı."""
        self.available_at = claimed_at + DAILY_SECONDS
        super().__init__("Günlük ödülünü zaten aldın.")


def daily_deadline(db, guild, user):
    """Ödül hazırsa None döndür. Hak kazanma anını ödeme ile aynı SQLite saatinden al."""
    row = db.execute(
        "SELECT daily FROM wallet WHERE guild=? AND user=? AND daily>unixepoch()-?",
        (guild, user, DAILY_SECONDS),
    ).fetchone()
    return row[0] + DAILY_SECONDS if row else None


def balance(db, guild, user, daily=False):
    """Eksik cüzdanı oluşturup bakiyeyi oku.

    daily etkinse ödülü de işle. Bekleme süresi dolmamışsa DailyCooldown yükselt.
    Sonuç sırasıyla bakiye, oynanan oyun ve galibiyet sayısıdır.
    """
    with db:
        db.execute("INSERT OR IGNORE INTO wallet(guild,user) VALUES(?,?)", (guild, user))
        if (
            daily
            and not db.execute(
                """UPDATE wallet SET balance=balance+50,daily=unixepoch()
              WHERE guild=? AND user=? AND (daily IS NULL OR daily<=unixepoch()-?)""",
                (guild, user, DAILY_SECONDS),
            ).rowcount
        ):
            claimed_at = db.execute(
                "SELECT daily FROM wallet WHERE guild=? AND user=?", (guild, user)
            ).fetchone()[0]
            raise DailyCooldown(claimed_at)
        if daily:
            record(db, guild, user, 50, "Günlük")
            rewards.advance(
                db,
                guild,
                user,
                db.execute(
                    "SELECT daily FROM wallet WHERE guild=? AND user=?", (guild, user)
                ).fetchone()[0],
            )
        return db.execute(
            "SELECT balance,played,won FROM wallet WHERE guild=? AND user=?", (guild, user)
        ).fetchone()


def transfer(db, guild, user, target, amount):
    """Gönderenin bakiyesini denetleyip aktarımı uygula."""
    if amount <= 0 or user == target:
        raise Denied("Başka bir üye ve pozitif bir tutar seç.")
    with db:
        if not db.execute(
            "UPDATE wallet SET balance=balance-? WHERE guild=? AND user=? AND balance>=?",
            (amount, guild, user, amount),
        ).rowcount:
            raise Denied("Bakiyen yetersiz.")
        db.execute(
            """INSERT INTO wallet(guild,user,balance) VALUES(?,?,?)
            ON CONFLICT(guild,user) DO UPDATE SET balance=balance+excluded.balance""",
            (guild, target, amount),
        )
        record(db, guild, user, -amount, f"Transfer → {target}")
        record(db, guild, target, amount, f"Transfer ← {user}")
