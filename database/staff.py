"""Ekip düzeni: üstlenilen işler, yetkili izinleri ve devir notları."""

import time

# Üstlenilip bırakılan bildirim veya itiraz bu süre sonunda yeniden boşa düşer.
HOLD = 2 * 3600
NOTE_DAYS = 14


# Üstlenme, izin ve not tablolarını yoksa oluşturur. Tekrar çalışması güvenlidir.
# Çağıran: database.modules.install.
def install(db):
    """Yeni tabloları ekle. Var olan kayıtlara dokunmaz."""
    db.executescript("""
    CREATE TABLE IF NOT EXISTS work_claims(
        guild INTEGER,kind TEXT,ref INTEGER,user INTEGER,created INTEGER,
        PRIMARY KEY(guild,kind,ref));
    CREATE TABLE IF NOT EXISTS staff_leave(
        guild INTEGER,user INTEGER,starts INTEGER,ends INTEGER,note TEXT,
        released INTEGER DEFAULT 0,PRIMARY KEY(guild,user));
    CREATE TABLE IF NOT EXISTS staff_notes(
        id INTEGER PRIMARY KEY AUTOINCREMENT,guild INTEGER,author INTEGER,target INTEGER,
        body TEXT,created INTEGER);
    """)


# Süresi dolan kayıtları siler.
# Çağıran: database.release.prune.
def prune(db):
    """Çağıran işlem açar."""
    now = int(time.time())
    # Dakikalık tur süresi dolanı kendisi siler ve kartı yeniler. Burada yalnızca artanlar temizlenir.
    db.execute("DELETE FROM work_claims WHERE created<?", (now - HOLD - 3600,))
    db.execute("DELETE FROM staff_leave WHERE ends<?", (now,))
    db.execute("DELETE FROM staff_notes WHERE created<?", (now - NOTE_DAYS * 86400,))


# Bildirim ve itirazların süresi dolmamış sahiplerini verir.
# Çağıran: services.workload.rows, holder.
def claims(db, gid, kind):
    """İş numarasından üstlenen kişiye eşleme."""
    return dict(
        db.execute(
            "SELECT ref,user FROM work_claims WHERE guild=? AND kind=? AND created>?",
            (gid, kind, int(time.time()) - HOLD),
        )
    )


# Tek işin geçerli sahibini verir.
# Çağıran: services.workload.guard, services.workload.claim ve services.workload.release.
def holder(db, gid, kind, ref):
    return claims(db, gid, kind).get(ref)


# İşi kişiye yazar. Süre her yazışta yeniden başlar.
# Çağıran: services.workload.claim, services.workload.give.
def hold(db, gid, kind, ref, user):
    with db:
        db.execute(
            "INSERT OR REPLACE INTO work_claims VALUES(?,?,?,?,?)",
            (gid, kind, ref, user, int(time.time())),
        )


# İşin sahibini siler. İş sonuçlanınca veya bırakılınca çağrılır.
# Çağıran: services.reports.settle, cogs.content_guard.conclude, services.workload.release.
def drop(db, gid, kind, ref):
    with db:
        db.execute("DELETE FROM work_claims WHERE guild=? AND kind=? AND ref=?", (gid, kind, ref))


# Ekip notunu yazar. Alıcı boşsa not bütün ekibe aittir.
# Çağıran: services.staff_team.note, services.workload.give.
def note(db, gid, author, target, body):
    with db:
        db.execute(
            "INSERT INTO staff_notes(guild,author,target,body,created) VALUES(?,?,?,?,?)",
            (gid, author, target, body, int(time.time())),
        )


# Şu anda izinde olanları dönüş zamanlarıyla verir.
# Çağıran: services.workload.give, services.live_panel.tickets, services.staff_team.overview.
def away(db, gid):
    """İzindeki kişilerin kimliği ve dönüş zamanı."""
    now = int(time.time())
    return dict(
        db.execute(
            "SELECT user,ends FROM staff_leave WHERE guild=? AND starts<=? AND ends>?",
            (gid, now, now),
        )
    )
