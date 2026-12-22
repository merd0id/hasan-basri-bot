"""Sunucu ayarları ve moderasyon vakaları için SQLite erişimi."""

import json
import sqlite3
import time

from database import logbook, stats

# 12.9.0'da kaldırılan komutlar ve işlevlerini devralanlar.
MERGED = {
    "geçmiş": "sicil",
    "oda": "odapaneli",
    "odadavet": "odapaneli",
    "enler": "sıralama",
    "çekilişşart": "çekilişyönet",
    "puanayar": "xpayar",
    "destekpuan": "destek",
}


class Denied(Exception):
    pass


def move_policies(db):
    """Kaldırılan komutun rol ve kanal sınırını devralan komuta taşı.

    Devralan komutun kendi seçimi korunur, yalnızca boş alanı eski sınırla dolar.
    """
    with db:
        for old, new in MERGED.items():
            rows = db.execute(
                "SELECT guild,value FROM preferences WHERE key=?", ("policy:" + old,)
            ).fetchall()
            for guild, value in rows:
                kept = db.execute(
                    "SELECT value FROM preferences WHERE guild=? AND key=?",
                    (guild, "policy:" + new),
                ).fetchone()
                pairs = zip(json.loads(kept[0]) if kept else (0, 0), json.loads(value))
                db.execute(
                    "INSERT OR REPLACE INTO preferences VALUES(?,?,?)",
                    (guild, "policy:" + new, json.dumps([a or b for a, b in pairs])),
                )
            db.execute("DELETE FROM preferences WHERE key=?", ("policy:" + old,))


class Store:
    def __init__(self, path):
        """SQLite bağlantısını aç, tabloları kur ve eski kayıtları dönüştür."""
        self.db = sqlite3.connect(path)
        from database.modules import install

        install(self.db)
        logbook.install(self.db)
        # settings rol kimliklerini, preferences modül tercihlerini tutar.
        # expiry.id ilgili cases.id değeridir. İki tabloyu birleştirirken bu alanı kullan.
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS settings(
                guild INTEGER PRIMARY KEY, mod INTEGER, member INTEGER);
            CREATE TABLE IF NOT EXISTS cases(
                id INTEGER PRIMARY KEY, guild INTEGER, actor INTEGER,
                target INTEGER, action TEXT, reason TEXT, created REAL, status TEXT);
            CREATE TABLE IF NOT EXISTS preferences(guild INTEGER,key TEXT,value TEXT,PRIMARY KEY(guild,key));
            CREATE TABLE IF NOT EXISTS expiry(id INTEGER PRIMARY KEY,until REAL);
            CREATE INDEX IF NOT EXISTS content_history ON cases(guild,target,action,status);
            CREATE INDEX IF NOT EXISTS recent ON cases(guild, created);
        """)

        # Biriktiriciler preferences, ledger ve hb_rounds tablolarını okur. En son kurulur.
        stats.install(self.db)
        move_policies(self.db)

        # Sınırları uygulamadan önce eski vakaları güncel işlem adlarına dönüştür.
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
        """Moderatör ve üye rol kimliklerini sakla."""
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?,?)", (guild, mod, member))

    def roles(self, guild):
        """Sunucunun kayıtlı rol çiftini getir."""
        return self.db.execute("SELECT mod,member FROM settings WHERE guild=?", (guild,)).fetchone()

    def reserve(self, guild, actor, target, action, reason, owner=False):
        """İşlem sınırlarını yazma kilidi altında denetleyip vaka aç."""
        now = time.time()
        with self.db:
            # Limit kontrolü ile vaka ekleme arasına başka bir yazıcı girmesin.
            self.db.execute("BEGIN IMMEDIATE")
            if not owner:
                # Yeniden başlatma, sonuçlanmamış vaka denemelerini limitten düşürmemeli.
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
        """Vakanın işlem sonucunu güncelle."""
        with self.db:
            self.db.execute("UPDATE cases SET status=? WHERE id=?", (status, case))

    def history(self, guild, target=None):
        """Üyenin vaka geçmişini getir."""
        return self.db.execute(
            """
            SELECT id,actor,target,action,reason,created,status FROM cases
            WHERE guild=? AND (? IS NULL OR target=?) ORDER BY id DESC LIMIT 8
        """,
            (guild, target, target),
        ).fetchall()

    def get(self, guild, key, default=None):
        """Sunucu tercihini veya varsayılan değeri döndür."""
        row = self.db.execute(
            "SELECT value FROM preferences WHERE guild=? AND key=?", (guild, key)
        ).fetchone()
        return row[0] if row else default

    def put(self, guild, key, value):
        """Tercihi yaz, değer None ise kaldır.

        guild ve key birlikte kayıt anahtarını oluşturur. None ile boş metin farklı işlemlerdir.
        """
        with self.db:
            logbook.purge(self.db, guild, key, value)
            if value is None:
                self.db.execute("DELETE FROM preferences WHERE guild=? AND key=?", (guild, key))
            else:
                self.db.execute(
                    "INSERT OR REPLACE INTO preferences VALUES(?,?,?)", (guild, key, str(value))
                )

    def expire(self, case, minutes):
        """Süreli işlem için bitiş zamanını kaydet."""
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO expiry VALUES(?,?)", (case, time.time() + 60 * minutes)
            )

    def revoke(self, guild, actor, case):
        """Tamamlanmış uyarıyı geri alıp hedef hesabı belirle."""
        with self.db:
            row = self.db.execute(
                "UPDATE cases SET status='revoked' WHERE guild=? AND id=? AND action='warn' AND status='completed' RETURNING target",
                (guild, case),
            ).fetchone()
            if not row:
                raise Denied("Aktif uyarı bulunamadı.")
            self.db.execute(
                "INSERT INTO cases VALUES(NULL,?,?,?,?,?,?,'completed')",
                (guild, actor, row[0], "revoke", f"Uyarı #{case}", time.time()),
            )

    def penalties(self, guild):
        """Sunucuya ait uyarı ve geçerli yaptırım kayıtlarını getir."""
        return self.db.execute(
            """
            SELECT id,target,action FROM cases c WHERE guild=? AND status='completed'
            AND (action='warn' OR (action IN ('ban','timeout')
            AND (action='ban' OR EXISTS(SELECT 1 FROM expiry WHERE id=c.id AND until>?))
            AND NOT EXISTS(SELECT 1 FROM cases n WHERE n.guild=c.guild AND n.target=c.target
            AND n.id>c.id AND n.status='completed' AND
            ((c.action='ban' AND n.action='unban') OR
            (c.action='timeout' AND n.action IN ('timeout','untimeout','kick','ban'))))))
            ORDER BY id DESC LIMIT 20""",
            (guild, time.time()),
        ).fetchall()
