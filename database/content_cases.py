"""İçeriğin kendisi yerine Discord kimlikleri ve inceleme kararı tutulur."""

from database.store import Denied


# Mesaj, vaka ve itiraz bilgisini bağlayan tabloyu açar. Mesaj metni saklanmaz.
# Çağıran: database.modules.install.
def install(db):
    """İnceleme tablosunu oluştur."""
    db.executescript("""
    CREATE TABLE IF NOT EXISTS content_reviews(
      message INTEGER PRIMARY KEY, channel INTEGER NOT NULL, case_id INTEGER UNIQUE NOT NULL,
      dm INTEGER UNIQUE, appealed INTEGER NOT NULL DEFAULT 0, reviewer INTEGER);
    """)


# cases tablosuna "pending" vaka açar ve mesajla eşler. Mesaj daha önce işlendiyse None döner.
# Çağıran: cogs.content_guard.ContentGuard.check.
def flag(db, gid, actor, uid, cid, mid, reason):
    """Aynı mesajın iki kez işlenmesini önleyerek vaka aç."""
    with db:
        if db.execute("SELECT 1 FROM content_reviews WHERE message=?", (mid,)).fetchone():
            return None
        number = db.execute(
            "INSERT INTO cases VALUES(NULL,?,?,?,'content',?,unixepoch(),'pending')",
            (gid, actor, uid, reason),
        ).lastrowid
        db.execute(
            "INSERT INTO content_reviews(message,channel,case_id) VALUES(?,?,?)", (mid, cid, number)
        )
        return number


# Yalnızca onaylanmış vakaları sayar. İnceleme bekleyen kayıt üyenin aleyhine kullanılmaz.
# Çağıran: cogs.content_guard.ContentGuard.check, cogs.moderation.Moderation.timeout, decide.
def count(db, gid, uid):
    """Üyenin tamamlanmış içerik ihlallerini say."""
    return db.execute(
        """SELECT count(*) FROM cases WHERE guild=? AND target=? AND action='content' AND status='completed'""",
        (gid, uid),
    ).fetchone()[0]


# Üyenin yanıtladığı özel mesajı vakayla eşleştirir ve itirazı bir kez kabul eder. Sunucu izinli
# listede değilse işlem yapmaz.
# Çağıran: cogs.content_guard.Appeal.appeal.
def appeal(db, dm, uid, allowed):
    """Vakayla bağlantılı itirazı kaydet."""
    with db:
        row = db.execute(
            """SELECT guild,id FROM cases JOIN content_reviews ON cases.id=case_id
        WHERE dm=? AND target=? AND appealed=0 AND status IN ('pending','completed')""",
            (dm, uid),
        ).fetchone()
        if not row or row[0] not in allowed:
            return None
        db.execute("UPDATE content_reviews SET appealed=1 WHERE dm=?", (dm,))
        return row


# İptal, doğrulama ve itiraz reddi kararlarını vakanın durumuna göre uygular. Uygunsuz geçişler
# reddedilir, kişi kendi kaydını inceleyemez. Üyenin güncel ihlal sayısını döndürür.
# Çağıran: cogs.content_guard.review.
# Kullandığı: database.store.Denied, count.
def decide(db, gid, uid, number, actor, decision):
    """İnceleme sonucunu kaydet."""
    if uid == actor:
        raise Denied("Kendi kaydını inceleyemezsin.")
    with db:
        row = db.execute(
            """SELECT status,appealed FROM cases JOIN content_reviews ON cases.id=case_id
        WHERE guild=? AND target=? AND id=? AND action='content'""",
            (gid, uid, number),
        ).fetchone()
        if not row or row[0] not in ("pending", "completed"):
            raise Denied("Bu üyeye ait açık bir inceleme bulunamadı.")
        status, appealed = row
        if decision == "iptal":
            status = "revoked"
        elif decision == "doğrula" and status == "pending":
            status = "completed"
        elif decision != "itirazı-reddet" or appealed != 1 or status != "completed":
            raise Denied("Bu karar mevcut inceleme durumuna uygun değil.")
        db.execute("UPDATE cases SET status=? WHERE id=?", (status, number))
        db.execute(
            "UPDATE content_reviews SET reviewer=?,appealed=? WHERE case_id=?",
            (actor, 2 if appealed else 0, number),
        )
    return count(db, gid, uid)
