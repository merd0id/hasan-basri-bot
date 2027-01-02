"""Takviye hediyeleri, vakit ödülleri ve istatistik için tutulan üye bilgileri."""

from database.release import credit


# Üç tabloyu hazırlar. Var olan kayıtlara dokunmaz.
# Çağıran: database.modules.install.
def install(db):
    """Yeni tabloları ekle."""
    db.executescript("""
    CREATE TABLE IF NOT EXISTS boost_gifts(
        guild INTEGER,user INTEGER,month TEXT,kind TEXT,coins INTEGER,
        PRIMARY KEY(guild,user,month,kind));
    CREATE TABLE IF NOT EXISTS time_claims(
        guild INTEGER,user INTEGER,kind TEXT,step INTEGER,created INTEGER DEFAULT(unixepoch()),
        PRIMARY KEY(guild,user,kind,step));
    CREATE TABLE IF NOT EXISTS member_facts(
        guild INTEGER,user INTEGER,gender TEXT,age INTEGER,games TEXT,updated INTEGER,
        PRIMARY KEY(guild,user));
    """)


# Ayın hediyesini veya teşekkürünü bir kez işaretler. Aynı ay içinde takviyeyi bırakıp yeniden
# yapan üye ikinci kez ödül almaz.
# Çağıran: services.vip.reward, services.vip.thank.
# Kullandığı: database.release.credit.
def gift(db, gid, uid, month, kind, coins=0):
    """Kayıt yeniyse parayı aynı işlemde yatır ve True döndür."""
    with db:
        fresh = db.execute(
            "INSERT OR IGNORE INTO boost_gifts VALUES(?,?,?,?,?)", (gid, uid, month, kind, coins)
        ).rowcount
        if fresh and coins:
            credit(db, gid, uid, coins, "Takviye hediyesi")
    return bool(fresh)


# Vakit basamağını veya haftanın ödülünü bir kez işaretler.
# Çağıran: services.vakit.climb, services.vakit.stars.
# Kullandığı: database.release.credit.
def claim(db, gid, uid, kind, step, coins=0):
    """Basamak ilk kez geçildiyse parayı aynı işlemde yatır ve True döndür."""
    with db:
        fresh = db.execute(
            "INSERT OR IGNORE INTO time_claims(guild,user,kind,step) VALUES(?,?,?,?)",
            (gid, uid, kind, step),
        ).rowcount
        if fresh and coins:
            credit(db, gid, uid, coins, "Vakit ödülü")
    return bool(fresh)
