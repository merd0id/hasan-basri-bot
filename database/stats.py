"""Yıl sonu özetine kaynak olan kalıcı istatistik tabloları. Mesaj metni tutulmaz."""

TABLES = """
CREATE TABLE IF NOT EXISTS stat_text(
  guild INTEGER,user INTEGER,day TEXT,hour INTEGER,channel INTEGER,
  messages INTEGER NOT NULL DEFAULT 0,words INTEGER NOT NULL DEFAULT 0,chars INTEGER NOT NULL DEFAULT 0,
  replies INTEGER NOT NULL DEFAULT 0,files INTEGER NOT NULL DEFAULT 0,links INTEGER NOT NULL DEFAULT 0,
  stickers INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(guild,user,day,hour,channel)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS stat_text_day ON stat_text(guild,day);
CREATE TABLE IF NOT EXISTS stat_voice(
  guild INTEGER,user INTEGER,day TEXT,hour INTEGER,channel INTEGER,
  seconds INTEGER NOT NULL DEFAULT 0,alone INTEGER NOT NULL DEFAULT 0,muted INTEGER NOT NULL DEFAULT 0,
  deaf INTEGER NOT NULL DEFAULT 0,stream INTEGER NOT NULL DEFAULT 0,video INTEGER NOT NULL DEFAULT 0,
  afk INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(guild,user,day,hour,channel)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS stat_voice_day ON stat_voice(guild,day);
CREATE TABLE IF NOT EXISTS stat_pair(
  guild INTEGER,day TEXT,a INTEGER,b INTEGER,seconds INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(guild,day,a,b)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS stat_session(
  guild INTEGER,user INTEGER,started INTEGER,ended INTEGER,seconds INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(guild,user,started)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS stat_session_end ON stat_session(guild,user,ended);
CREATE TABLE IF NOT EXISTS stat_count(
  guild INTEGER,day TEXT,user INTEGER,kind TEXT,item TEXT,n INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(guild,day,user,kind,item)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS stat_channel(
  guild INTEGER,channel INTEGER,name TEXT,kind TEXT,PRIMARY KEY(guild,channel)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS stat_server(
  guild INTEGER,day TEXT,members INTEGER NOT NULL DEFAULT 0,joins INTEGER NOT NULL DEFAULT 0,
  leaves INTEGER NOT NULL DEFAULT 0,voice INTEGER NOT NULL DEFAULT 0,online INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(guild,day)) WITHOUT ROWID;
"""

DAY = "date('now','+3 hours')"
ON = """coalesce((SELECT value FROM preferences WHERE guild=NEW.guild AND key='stats'),'1')='1'"""


# Kayan coin, oyun ve galibiyet tetikleyicilerinin ortak INSERT parçasını üretir. Aynı SQL'in üç
# kez elle yazılmasını önler.
# Çağıran: modül düzeyi.
def _count(user, kind, item, amount):
    """Tetikleyici içinde günlük sayacı artıran SQL."""
    return f"""INSERT INTO stat_count(guild,day,user,kind,item,n)
      SELECT NEW.guild,{DAY},{user},{kind},{item},{amount} WHERE true
      ON CONFLICT(guild,day,user,kind,item) DO UPDATE SET n=n+excluded.n;"""


# Coin hareketleri ve oyun turları 30 günde silinir. Yıllık toplamları yazıldıkları anda biriktir.
TRIGGERS = f"""
CREATE TRIGGER IF NOT EXISTS stat_coins AFTER INSERT ON ledger
WHEN NEW.delta<>0 AND coalesce(NEW.reason,'') NOT IN ('Bankaya yatırma','Bankadan çekme') AND {ON}
BEGIN
  {_count("NEW.user", "CASE WHEN NEW.delta>0 THEN 'coin_in' ELSE 'coin_out' END", "''", "abs(NEW.delta)")}
END;
CREATE TRIGGER IF NOT EXISTS stat_games AFTER INSERT ON hb_rounds WHEN {ON}
BEGIN
  {_count("NEW.user", "'game'", "NEW.kind", "1")}
  {_count("NEW.user", "'win'", "NEW.kind", "NEW.net>0")}
END;
CREATE TRIGGER IF NOT EXISTS stat_online AFTER INSERT ON presence_samples WHEN {ON}
BEGIN
  INSERT INTO stat_server(guild,day,online) SELECT NEW.guild,{DAY},NEW.online WHERE true
  ON CONFLICT(guild,day) DO UPDATE SET online=max(online,excluded.online);
END;
"""


# İstatistik tablolarını ve tetikleyicileri kurar. Tetikleyiciler başka tabloları izlediği için
# Store bunu en son çağırır.
# Çağıran: database.store.Store.
def install(db):
    """Tabloları ve biriktiricileri hazırla. Diğer modüllerin tabloları önce kurulmalıdır."""
    db.executescript(TABLES + TRIGGERS)
