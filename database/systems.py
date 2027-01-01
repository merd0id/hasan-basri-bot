"""12.0.0 ile gelen koruma, görev, market, turnuva ve etkinlik tabloları."""


# Koruma, görev, market, etkinlik ve lobi tablolarını yoksa oluşturur. Bot açılışında şema
# kurulurken çalışır, tekrar çalışması güvenlidir.
# Çağıran: database.modules.install.
def install(db):
    """Yeni tabloları ekle. Var olan kayıtlara dokunmaz."""
    db.executescript("""
    CREATE TABLE IF NOT EXISTS containments(
        id INTEGER PRIMARY KEY,guild INTEGER,user INTEGER,roles TEXT,reason TEXT,
        state TEXT,created INTEGER DEFAULT(unixepoch()));
    CREATE INDEX IF NOT EXISTS containment_user ON containments(guild,user,state);
    CREATE TABLE IF NOT EXISTS deleted_items(
        guild INTEGER,item INTEGER,kind TEXT,name TEXT,data TEXT,actor INTEGER,
        restored INTEGER,created INTEGER DEFAULT(unixepoch()),PRIMARY KEY(guild,item));
    CREATE TABLE IF NOT EXISTS quest_progress(
        guild INTEGER,user INTEGER,day TEXT,kind TEXT,n INTEGER,PRIMARY KEY(guild,user,day,kind));
    CREATE TABLE IF NOT EXISTS quest_marks(
        guild INTEGER,user INTEGER,ref INTEGER,created INTEGER DEFAULT(unixepoch()),
        PRIMARY KEY(guild,user,ref));
    CREATE TABLE IF NOT EXISTS quest_claims(
        guild INTEGER,user INTEGER,day TEXT,quest TEXT,PRIMARY KEY(guild,user,day,quest));
    CREATE TABLE IF NOT EXISTS shop_items(
        id INTEGER PRIMARY KEY,guild INTEGER,name TEXT COLLATE NOCASE,kind TEXT,price INTEGER,
        role INTEGER,days INTEGER DEFAULT 0,stock INTEGER,ends INTEGER,UNIQUE(guild,name));
    CREATE TABLE IF NOT EXISTS event_reminders(
        guild INTEGER,channel INTEGER,message INTEGER PRIMARY KEY,title TEXT,starts INTEGER,
        due INTEGER,voice INTEGER);
    CREATE TABLE IF NOT EXISTS lobby_past(
        guild INTEGER,message INTEGER PRIMARY KEY,state TEXT,created INTEGER DEFAULT(unixepoch()));
    CREATE TABLE IF NOT EXISTS timers(
        guild INTEGER,kind TEXT,target INTEGER,due INTEGER,data TEXT,PRIMARY KEY(guild,kind,target));
    CREATE TABLE IF NOT EXISTS lobby_games(
        guild INTEGER,game TEXT COLLATE NOCASE,size INTEGER,n INTEGER,last INTEGER,
        PRIMARY KEY(guild,game,size));
    CREATE TABLE IF NOT EXISTS duels(
        id INTEGER PRIMARY KEY,guild INTEGER,channel INTEGER,message INTEGER,host INTEGER,
        rival INTEGER,stake INTEGER,expires INTEGER);
    """)


# Silinen öğe, karantina, görev ve eski lobi kayıtlarını kendi saklama sürelerine göre siler. Bu
# tablolar süresiz büyümesin diye dönemsel bakımda çağrılır.
# Çağıran: database.release.prune.
def prune(db):
    """Kısa ömürlü kayıtları temizle. Çağıran işlem açar."""
    db.execute("DELETE FROM deleted_items WHERE created<unixepoch()-604800")
    db.execute("DELETE FROM containments WHERE created<unixepoch()-7776000")
    db.execute("DELETE FROM quest_progress WHERE day<date('now','+3 hours','-14 days')")
    db.execute("DELETE FROM quest_claims WHERE day<date('now','+3 hours','-14 days')")
    db.execute("DELETE FROM quest_marks WHERE created<unixepoch()-7776000")
    db.execute("DELETE FROM lobby_past WHERE created<unixepoch()-86400")
    db.execute("DELETE FROM lobby_games WHERE last<unixepoch()-7776000")
