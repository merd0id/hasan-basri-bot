"""Sunucu kapsamlı, süre ve kapasite sınırlı log verileri."""

import time
from datetime import datetime, timedelta, timezone

TR = timezone(timedelta(hours=3))
WEEK = 7 * 86400
LIMIT = 100_000


# Türkçe büyük-küçük harf farkını kaldırır. SQLite bunu bilmediği için install içinde hb_fold
# adıyla sorgulara eklenir.
# Çağıran: cogs.arcade.checkout, cogs.arcade.Arcade.products, install, services.shop.find ve 1 yer
# daha.
def fold(value):
    return value.translate(str.maketrans("İIı", "iii")).casefold()


# Arama işlevini, log ve istatistik tablolarını, sayaçları güncel tutan tetikleyicileri kurar.
# log_size sayacı, her kayıtta tüm tabloyu saymayı gereksiz kılar.
# Çağıran: database.store.Store.
# Kullandığı: fold.
def install(db):
    db.create_function("hb_fold", 1, fold, deterministic=True)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS hb_runs(id INTEGER PRIMARY KEY,guild INTEGER,event TEXT,subject INTEGER,stamp INTEGER,result TEXT);
    CREATE INDEX IF NOT EXISTS hb_runs_stamp ON hb_runs(guild,stamp);
    CREATE TABLE IF NOT EXISTS hb_reviews(guild INTEGER,message INTEGER,reviewer INTEGER,note TEXT,PRIMARY KEY(guild,message));
    CREATE TABLE IF NOT EXISTS hb_automod(
        id INTEGER PRIMARY KEY, guild INTEGER NOT NULL, actor INTEGER NOT NULL,
        source INTEGER NOT NULL, kind TEXT NOT NULL, stamp INTEGER NOT NULL DEFAULT(unixepoch()),
        outcome TEXT NOT NULL DEFAULT 'Engellendi', body TEXT, nsfw INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS hb_automod_user ON hb_automod(guild,actor,stamp);
    CREATE INDEX IF NOT EXISTS hb_automod_time ON hb_automod(guild,stamp);
    CREATE TABLE IF NOT EXISTS hb_room(guild INTEGER,day INTEGER,channel INTEGER,seconds INTEGER,PRIMARY KEY(guild,day,channel));
    CREATE TABLE IF NOT EXISTS hb_thanks(guild INTEGER,actor INTEGER,target INTEGER,PRIMARY KEY(guild,actor,target));
    CREATE INDEX IF NOT EXISTS hb_thanks_target ON hb_thanks(guild,target);
    CREATE TABLE IF NOT EXISTS hb_closed(guild INTEGER,channel INTEGER PRIMARY KEY,opened INTEGER,ended INTEGER);
    CREATE TABLE IF NOT EXISTS hb_pause(guild INTEGER,user INTEGER,until INTEGER,PRIMARY KEY(guild,user));
    CREATE TABLE IF NOT EXISTS hb_hour(guild INTEGER,hour INTEGER,channel INTEGER,n INTEGER,PRIMARY KEY(guild,hour,channel));
    CREATE TABLE IF NOT EXISTS hb_active(guild INTEGER,day INTEGER,user INTEGER,PRIMARY KEY(guild,day,user));
    CREATE TABLE IF NOT EXISTS hb_flow(guild INTEGER,day INTEGER,joined INTEGER,left_count INTEGER,PRIMARY KEY(guild,day));
    CREATE TABLE IF NOT EXISTS hb_supply(guild INTEGER,day INTEGER,total INTEGER,PRIMARY KEY(guild,day));
    CREATE TABLE IF NOT EXISTS hb_limits(guild INTEGER,user INTEGER,stake INTEGER,loss INTEGER,PRIMARY KEY(guild,user));
    CREATE TABLE IF NOT EXISTS hb_rounds(guild INTEGER,user INTEGER,kind TEXT,stake INTEGER,net INTEGER,stamp INTEGER);
    CREATE INDEX IF NOT EXISTS hb_round_date ON hb_rounds(guild,user,stamp);
    CREATE TABLE IF NOT EXISTS hb_notes(guild INTEGER,channel INTEGER,actor INTEGER,body TEXT,created INTEGER DEFAULT(unixepoch()));
    CREATE TABLE IF NOT EXISTS hb_support(guild INTEGER,channel INTEGER PRIMARY KEY,opened INTEGER,first_reply INTEGER);
    CREATE TABLE IF NOT EXISTS hb_failures(guild INTEGER,kind TEXT,status INTEGER,stamp INTEGER DEFAULT(unixepoch()));
    CREATE TABLE IF NOT EXISTS log_detail(
        message INTEGER PRIMARY KEY, guild INTEGER, subject INTEGER, source INTEGER,
        original INTEGER, title TEXT, created INTEGER DEFAULT(unixepoch()));
    CREATE TABLE IF NOT EXISTS log_cards(
        case_id INTEGER PRIMARY KEY, guild INTEGER, channel INTEGER, message INTEGER,
        created INTEGER DEFAULT(unixepoch()));
    CREATE TABLE IF NOT EXISTS log_merged(
        message INTEGER, guild INTEGER, original INTEGER, created INTEGER DEFAULT(unixepoch()),
        PRIMARY KEY(message,original));
    CREATE INDEX IF NOT EXISTS log_merged_day ON log_merged(guild,created);
    CREATE INDEX IF NOT EXISTS log_detail_age ON log_detail(created);
    CREATE TABLE IF NOT EXISTS log_body(
        seq INTEGER PRIMARY KEY, guild INTEGER, source INTEGER, original INTEGER,
        author INTEGER, body TEXT, nsfw INTEGER, created INTEGER DEFAULT(unixepoch()));
    CREATE INDEX IF NOT EXISTS body_lookup ON log_body(guild,source,original,seq);
    CREATE INDEX IF NOT EXISTS body_age ON log_body(created);
    CREATE INDEX IF NOT EXISTS body_limit ON log_body(guild,seq);
    CREATE TABLE IF NOT EXISTS log_media(guild INTEGER,source INTEGER,original INTEGER,aid INTEGER,ext TEXT,data BLOB,created INTEGER DEFAULT(unixepoch()),UNIQUE(guild,source,original,aid));
    CREATE TRIGGER IF NOT EXISTS log_media_purge AFTER DELETE ON log_body BEGIN
        DELETE FROM log_media WHERE guild=OLD.guild AND source=OLD.source AND original=OLD.original;
    END;
    CREATE TABLE IF NOT EXISTS log_size(guild INTEGER PRIMARY KEY,n INTEGER);
    CREATE TRIGGER IF NOT EXISTS log_increment AFTER INSERT ON log_body BEGIN
        INSERT INTO log_size VALUES(NEW.guild,1) ON CONFLICT(guild) DO UPDATE SET n=n+1;
    END;
    CREATE TRIGGER IF NOT EXISTS log_decrement AFTER DELETE ON log_body BEGIN
        UPDATE log_size SET n=n-1 WHERE guild=OLD.guild;
    END;
    CREATE TABLE IF NOT EXISTS log_volume(guild INTEGER,source INTEGER,day TEXT,n INTEGER,PRIMARY KEY(guild,source,day));
    CREATE TABLE IF NOT EXISTS log_members(
        guild INTEGER,user INTEGER,joins INTEGER,seconds INTEGER,PRIMARY KEY(guild,user));
    CREATE TABLE IF NOT EXISTS log_voice(
        guild INTEGER,user INTEGER,day TEXT,seconds INTEGER,PRIMARY KEY(guild,user,day));
    """)


# Önbellek veya metin ayarı kapatıldığında saklanmış metinleri siler. Ayarı kapatmak yalnızca yeni
# kaydı durdurmaz, eskisini de yok eder. store.put içinde çağrılır.
# Çağıran: database.store.Store.put.
def purge(db, gid, key, value):
    if key in ("log_cache", "log_preview", "log:message", "log") and (
        not value or str(value) == "0"
    ):
        if (
            key == "log"
            and db.execute(
                "SELECT 1 FROM preferences WHERE guild=? AND key='log:message' AND value!='0'",
                (gid,),
            ).fetchone()
        ):
            return
        db.execute("UPDATE hb_automod SET body=NULL WHERE guild=?", (gid,))
        db.execute("DELETE FROM log_body WHERE guild=?", (gid,))
    if key == "log_preview_nsfw" and str(value) != "1":
        db.execute("UPDATE hb_automod SET body=NULL WHERE guild=? AND nsfw=1", (gid,))
        db.execute("DELETE FROM log_body WHERE guild=? AND nsfw=1", (gid,))
    if key.startswith("mute:message:") and str(value) == "1":
        db.execute(
            "UPDATE hb_automod SET body=NULL WHERE guild=? AND source=?", (gid, key.split(":")[-1])
        )
        db.execute("DELETE FROM log_body WHERE guild=? AND source=?", (gid, key.split(":")[-1]))


# Her tabloyu kendi saklama süresine göre temizler. Süreler gizlilik sözüyle ilgilidir: metinler en
# çok 7 gün, istatistikler 31 gün, ceza kartı eşlemeleri 90 gün kalır.
# Çağıran: core.log_center.tick, services.operations.update.
def cleanup(db):
    with db:
        for table, unit, period in (
            ("hb_hour", "hour", 3600),
            ("hb_active", "day", 86400),
            ("hb_flow", "day", 86400),
            ("hb_room", "day", 86400),
            ("hb_supply", "day", 86400),
        ):
            db.execute(
                f"DELETE FROM {table} WHERE {unit} < (unixepoch()+10800)/{period}-?",
                (31 * 86400 // period,),
            )
        db.execute("DELETE FROM hb_pause WHERE until<=unixepoch()")

        db.execute("DELETE FROM hb_runs WHERE stamp<=unixepoch()-604800")
        db.execute(
            "DELETE FROM hb_reviews WHERE NOT EXISTS (SELECT 1 FROM audit_index a WHERE a.guild=hb_reviews.guild AND a.message=hb_reviews.message AND a.created>unixepoch()-604800)"
        )
        db.execute("DELETE FROM hb_automod WHERE stamp<=unixepoch()-604800")
        db.execute(
            """UPDATE hb_automod SET body=NULL WHERE body IS NOT NULL AND stamp<=unixepoch()-86400*coalesce((SELECT CAST(value AS INTEGER) FROM preferences WHERE guild=hb_automod.guild AND key='log_days'),7)"""
        )
        db.execute("DELETE FROM hb_closed WHERE ended<unixepoch()-2678400")
        db.execute("DELETE FROM hb_rounds WHERE stamp<unixepoch()-2592000")
        db.execute("DELETE FROM hb_notes WHERE created<unixepoch()-2592000")
        db.execute("DELETE FROM hb_support WHERE opened<unixepoch()-2592000")
        db.execute("DELETE FROM log_media WHERE created<=unixepoch()-86400")
        db.execute("DELETE FROM hb_failures WHERE stamp<unixepoch()-604800")
        db.execute(
            """DELETE FROM log_body WHERE created<=unixepoch()-86400*coalesce((SELECT CAST(value AS INTEGER) FROM preferences WHERE guild=log_body.guild AND key='log_days'),7)"""
        )
        for table in ("log_detail", "log_merged", "audit_index"):
            db.execute(f"DELETE FROM {table} WHERE created <= unixepoch()-604800")
        db.execute("DELETE FROM log_cards WHERE created<=unixepoch()-7776000")
        db.execute("DELETE FROM log_volume WHERE day < date('now','+3 hours','-1 day')")
        db.execute("DELETE FROM log_voice WHERE day < date('now','+3 hours')")


# Bir mesajın son 7 gündeki en çok 20 sürümünü yeniden eskiye döndürür.
# Çağıran: core.log_cache.history.
def versions(db, gid, cid, mid):
    return db.execute(
        """SELECT author,body,created,nsfw FROM log_body
      WHERE guild=? AND source=? AND original=? AND created>unixepoch()-604800
      ORDER BY seq DESC LIMIT 20""",
        (gid, cid, mid),
    ).fetchall()


# Metin son sürümle aynıysa yazmaz. Sunucu LIMIT sınırını aşarsa en eski kaydı siler, veritabanı
# sınırsız büyümez.
# Çağıran: core.log_cache.remember.
def save(db, gid, cid, mid, author, body, nsfw):
    with db:
        last = db.execute(
            "SELECT body,nsfw FROM log_body WHERE guild=? AND source=? AND original=? ORDER BY seq DESC LIMIT 1",
            (gid, cid, mid),
        ).fetchone()
        if last == (body, int(nsfw)):
            return
        db.execute(
            "INSERT INTO log_body(guild,source,original,author,body,nsfw) VALUES(?,?,?,?,?,?)",
            (gid, cid, mid, author, body, int(nsfw)),
        )
        if db.execute("SELECT n FROM log_size WHERE guild=?", (gid,)).fetchone()[0] > LIMIT:
            db.execute(
                "DELETE FROM log_body WHERE seq=(SELECT min(seq) FROM log_body WHERE guild=?)",
                (gid,),
            )


# Kartın kimliğiyle sonradan eklenen mesajları eşler. INSERT OR IGNORE sayesinde aynı mesaj iki kez
# sayılmaz.
# Çağıran: cogs.guard.Guard.on_raw_message_delete.render.
def merge(db, gid, card, originals):
    """Karta sonradan eklenen mesajları kaydet. Arama ve günlük sayım bunları da kapsar."""
    with db:
        db.executemany(
            "INSERT OR IGNORE INTO log_merged(message,guild,original) VALUES(?,?,?)",
            [(card, gid, mid) for mid in originals],
        )


# Giriş sayısını veya ayrılırken geçirilen süreyi toplar ve güncel toplamı döndürür. Üye logundaki
# "kaçıncı katılım" bilgisi buradan gelir.
# Çağıran: services.member_log.member_report.
def member_stats(db, gid, uid, joined, now, leaving):
    elapsed = max(0, now - joined) if leaving and joined else 0
    with db:
        db.execute(
            """INSERT INTO log_members VALUES(?,?,?,?) ON CONFLICT(guild,user)
          DO UPDATE SET joins=joins+excluded.joins,seconds=seconds+excluded.seconds""",
            (gid, uid, int(not leaving), elapsed),
        )
        return db.execute(
            "SELECT joins,seconds FROM log_members WHERE guild=? AND user=?", (gid, uid)
        ).fetchone()


# Türkiye saatine göre günün başlangıcını verir. Sunucu başka bir saat diliminde olsa da günlük
# sayılar aynı kalır.
# Çağıran: core.audit.dashboard, core.audit.SettingsView.stats, core.log_center.tick,
# services.previews.reports ve 1 yer daha.
def day_start(now=None):
    return (now or datetime.now(TR)).replace(hour=0, minute=0, second=0, microsecond=0)


# Yalnızca verilen (tür, kanal) çiftlerinde arar, çünkü çağıran üyenin göremediği kanalları listeye
# koymaz. Değerler parametre olarak bağlanır. Sayfa sınırını anlamak için altı satır döndürür.
# Çağıran: core.log_center.Results.card.
def search(
    db,
    gid,
    channels,
    *,
    start=0,
    end=None,
    subject=None,
    actor=None,
    source=None,
    kind=None,
    query=None,
    action=None,
    offset=0,
):
    if not channels:
        return []
    clauses = ["a.guild=?", "a.created>unixepoch()-604800", "a.created>=?", "a.created<?"]
    args = [gid, start, end if end is not None else int(time.time()) + 1]
    clauses.append("(" + " OR ".join("(a.kind=? AND a.channel=?)" for _ in channels) + ")")
    for pair in channels.items():
        args.extend(pair)
    for col, val in (
        ("d.subject", subject),
        ("a.actor", actor),
        ("d.source", source),
        ("a.kind", kind),
        ("d.title", action),
    ):
        if val is not None:
            clauses.append(col + "=?")
            args.append(val)
    if query:
        clauses.append("""a.kind='message' AND EXISTS(SELECT 1 FROM log_body b WHERE b.guild=a.guild
        AND b.source=d.source AND b.created>unixepoch()-604800
        AND ((b.original=d.original AND b.created<=a.created) OR EXISTS(SELECT 1 FROM log_merged m
        WHERE m.message=a.message AND m.guild=a.guild AND m.original=b.original AND b.created<=m.created))
        AND instr(hb_fold(b.body),hb_fold(?))>0)""")
        args.append(query)
    return db.execute(
        """SELECT a.created,a.kind,a.channel,a.message,d.title,d.subject,d.source,d.original,a.actor
       FROM audit_index a LEFT JOIN log_detail d ON d.message=a.message AND a.guild=d.guild
       WHERE """
        + " AND ".join(clauses)
        + " ORDER BY a.created DESC,a.message DESC LIMIT 6 OFFSET ?",
        [*args, offset],
    ).fetchall()
