"""Yönetici görünümü. Mesaj içeriği ve özel konuşmalar burada tutulmaz."""

import math
import shutil

from core.audit import ROUTES
from services.ranking import today


# Son yedi günün logları, disk ve veritabanı boyutu, ekonomi toplamları ile üye sıralamasını tek
# sözlükte toplar. Web panelindeki yönetim özeti her bölüm için ayrı istek atmasın diye hepsi
# burada hazırlanır.
# Çağıran: cogs.dashboard.Dashboard.snapshot.
# Kullandığı: services.ranking.today, trends.
def insights(bot, g):
    """Sunucunun yönetim özetini derle."""
    db = bot.store.db
    disk = shutil.disk_usage(bot.stop_file.parent if hasattr(bot, "stop_file") else ".")
    size = (
        db.execute("PRAGMA page_count").fetchone()[0] * db.execute("PRAGMA page_size").fetchone()[0]
    )
    latency = getattr(bot, "latency", math.nan)

    # Verilen toplama sorgusunu bu sunucunun kimliğiyle çalıştırır. Tablo boşken SQL boş değer
    # döndürdüğü için sonucu sıfıra çevirir.
    # Çağıran: insights.
    def total(sql):
        """Sunucuya bağlı sorgunun toplamını boşsa sıfır olarak döndür."""
        return db.execute(sql, (g.id,)).fetchone()[0] or 0

    logs = [
        [
            ts,
            ROUTES[k][1],
            str(uid or ""),
            f"https://discord.com/channels/{g.id}/{cid}/{mid}",
            title or "",
            str(subject or ""),
            str(mid),
            note,
        ]
        for ts, k, uid, cid, mid, title, subject, note in db.execute(
            """SELECT a.created,a.kind,a.actor,a.channel,a.message,d.title,d.subject,r.note FROM audit_index a
            LEFT JOIN log_detail d ON a.guild=d.guild AND a.message=d.message
            LEFT JOIN hb_reviews r ON a.guild=r.guild AND a.message=r.message
            WHERE a.guild=? AND a.created>=unixepoch()-604800 ORDER BY a.created DESC,a.message DESC LIMIT 200""",
            (g.id,),
        )
        if k in ROUTES
    ]
    members = {m.id: m.display_name for m in getattr(g, "members", []) if not m.bot}
    xp = dict(
        db.execute(
            "SELECT user,sum(messages*10+adjustment+bonus)+sum(seconds)/30 FROM rank_daily WHERE guild=? AND day>=? GROUP BY user",
            (g.id, str(today().replace(day=1))),
        )
    )
    wealth = dict(
        db.execute(
            "SELECT user,balance+coalesce(amount,0) FROM wallet LEFT JOIN vault USING(guild,user) WHERE guild=?",
            (g.id,),
        )
    )
    return {
        **trends(db, g.id),
        "health": {
            "commands": [
                [name, ms] for gid, name, ms in getattr(bot, "panel_stats", ()) if gid == g.id
            ][-5:][::-1],
            "errors": [
                [stamp, name]
                for gid, stamp, name in getattr(bot, "panel_errors", ())
                if gid == g.id
            ][-5:][::-1],
            "free": round(disk.free / 1024**3, 1),
            "used": round(100 * disk.used / disk.total),
            "db": round(size / 1024**2, 2),
            "ping": round(latency * 1000) if math.isfinite(latency) else None,
        },
        "economy": {
            "cash": sum(wealth.values()),
            "bank": total("SELECT sum(amount) FROM vault WHERE guild=?"),
            "accounts": len(wealth),
            "items": total("SELECT count(*) FROM inventory WHERE guild=?"),
        },
        "people": [
            [str(uid), members[uid], xp.get(uid, 0), wealth.get(uid, 0)]
            for uid in sorted(members, key=lambda u: -xp.get(u, 0))[:2000]
        ],
        "logs": [row[:4] for row in logs],
        "logDetails": {row[3]: row[4:] for row in logs},
    }


# Çevrimiçi üye örneklerini grafik için aralıklara böler. Yakın geçmiş ayrıntılı, eskisi saatlik
# gelir; böylece 60 günlük veri panele küçük bir yanıtla sığar.
# Çağıran: trends.
def presence(db, gid):
    """Son iki saati beşer dakika, daha eski örnekleri saatlik özetle döndür."""
    end = db.execute("SELECT unixepoch()/300*300").fetchone()[0]
    boundary = (end // 3600 - 2) * 3600
    rows = db.execute(
        """
        WITH buckets AS (SELECT CASE WHEN stamp>=? THEN stamp ELSE stamp/3600*3600 END AS bucket,
               sum(online) AS amount,count(*) AS n,max(online) AS peak,min(stamp) AS lo,max(stamp) AS hi
        FROM presence_samples WHERE guild=? AND stamp>? AND stamp<=?
        GROUP BY bucket)
        SELECT bucket,amount,n,peak,f.total,l.total FROM buckets
        JOIN presence_samples f ON f.guild=? AND f.stamp=lo
        JOIN presence_samples l ON l.guild=? AND l.stamp=hi ORDER BY bucket""",
        (boundary, gid, end - 60 * 86400, end, gid, gid),
    ).fetchall()
    latest = db.execute(
        "SELECT stamp,online,total FROM presence_samples WHERE guild=? ORDER BY stamp DESC LIMIT 1",
        (gid,),
    ).fetchone()
    return {"end": end, "rows": rows, "latest": latest}


# Saatlik mesaj yoğunluğunu, en hareketli kanalları, yetkili işlem sayılarını ve sağlık örneklerini
# okur. Paneldeki eğilim grafikleri bu verilerle çizilir.
# Çağıran: insights.
# Kullandığı: presence.
def trends(db, gid):
    """Etkinlik dönemlerini karşılaştır."""
    hourly = dict(
        db.execute(
            "SELECT hour,sum(n) FROM traffic WHERE guild=? AND day>=date('now','+3 hours','-6 days') GROUP BY hour",
            (gid,),
        )
    )
    return {
        "presence": presence(db, gid),
        "hourly": [hourly.get(h, 0) for h in range(24)],
        "guildId": str(gid),
        "traffic": [
            [str(cid), count]
            for cid, count in db.execute(
                "SELECT channel,sum(n) FROM traffic WHERE guild=? AND day>=date('now','+3 hours','-6 days') GROUP BY channel ORDER BY sum(n) DESC LIMIT 5",
                (gid,),
            )
        ],
        "staff": [
            [str(uid), n]
            for uid, n in db.execute(
                "SELECT actor,count(*) FROM cases WHERE guild=? AND created>=unixepoch()-2592000 GROUP BY actor ORDER BY count(*) DESC LIMIT 10",
                (gid,),
            )
        ],
        "samples": [
            list(row)
            for row in db.execute(
                "SELECT stamp,ping,size,members FROM health WHERE guild=? ORDER BY stamp DESC LIMIT 168",
                (gid,),
            )
        ][::-1],
    }


# Gecikme, veritabanı boyutu ve üye sayısını saat başına bir satır olarak yazar. Aynı saat içinde
# tekrar çağrılırsa kayıt çoğalmaz.
# Çağıran: cogs.automation.Automation.sample.
def record_health(bot, g):
    """Sağlık ölçümünü sunucu için kaydet."""
    db = bot.store.db
    now = db.execute("SELECT unixepoch()/3600*3600").fetchone()[0]
    size = (
        db.execute("PRAGMA page_count").fetchone()[0] * db.execute("PRAGMA page_size").fetchone()[0]
    )
    ping = bot.latency
    with db:
        db.execute(
            "INSERT OR IGNORE INTO health VALUES(?,?,?,?,?)",
            (g.id, now, round(ping * 1000) if math.isfinite(ping) else None, size, g.member_count),
        )
