"""İstatistik tablolarından sunucu ve üye raporu üret. Yıl özeti de aynı sorguları kullanabilir."""

import asyncio
import sqlite3
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from database.store import Denied
from services.canvas import grouped
from services.panel_fields import snowflake
from services.ranking import MONTHS, PERIODS, bounds, streak, today

# Sıralama ölçütleri. Birim n sayı, time saniye anlamına gelir.
METRICS = {
    "voice": ("Seste geçen süre", "time"),
    "messages": ("Mesaj", "n"),
    "xp": ("XP", "n"),
    "days": ("Aktif gün", "n"),
    "sessions": ("Ses oturumu", "n"),
    "longest": ("En uzun ses oturumu", "time"),
    "nightVoice": ("Gece sesi (00–06)", "time"),
    "nightText": ("Gece mesajı (00–06)", "n"),
    "stream": ("Yayın süresi", "time"),
    "video": ("Kamera süresi", "time"),
    "muted": ("Mikrofonu kapalı süre", "time"),
    "deaf": ("Kulaklığı kapalı süre", "time"),
    "alone": ("Odada tek başına süre", "time"),
    "afk": ("AFK odasında süre", "time"),
    "words": ("Kelime", "n"),
    "chars": ("Karakter", "n"),
    "replies": ("Yanıt", "n"),
    "mentions": ("Üye etiketleme", "n"),
    "files": ("Dosya ve görsel", "n"),
    "links": ("Bağlantı", "n"),
    "stickers": ("Çıkartma", "n"),
    "emoji": ("Mesajda emoji", "n"),
    "reactGiven": ("Verdiği tepki", "n"),
    "reactGot": ("Aldığı tepki", "n"),
    "commands": ("Komut", "n"),
    "games": ("Casino oyunu", "n"),
    "wins": ("Casino galibiyeti", "n"),
    "coinIn": ("Gelen Basri Coin", "n"),
    "coinOut": ("Giden Basri Coin", "n"),
}
COUNTS = {
    "mention": "mentions",
    "emoji": "emoji",
    "react": "reactGiven",
    "loved": "reactGot",
    "command": "commands",
    "game": "games",
    "win": "wins",
    "coin_in": "coinIn",
    "coin_out": "coinOut",
}
ROOMS = "Özel odalar"


# Süreyi saat ve dakika, diğer değerleri binlik ayraçla yazar. Panel ve kart metinleri birimi bu
# işlevle seçer.
# Çağıran: cogs.stats.where, cogs.stats.Stats.server_card, cogs.stats.Stats.member_card.
# Kullandığı: services.canvas.grouped.
def show(value, unit):
    """Değeri birimine göre yaz."""
    if unit != "time":
        return grouped(value)
    hours, minutes = value // 3600, value // 60 % 60
    return f"{grouped(hours)} sa {minutes} dk" if hours else f"{minutes} dk"


# Rapor döneminin sorgu sınırlarını, başlığını ve önceki sonraki tarihlerini taşır. Rapor işlevleri
# tarih hesabını yeniden yapmaz.
# Kullanan: window.
@dataclass
class Window:
    period: str
    start: str
    end: str
    label: str
    before: str | None
    after: str | None
    # Süren dönemi önceki dönemin aynı uzunluktaki bölümüyle karşılaştır.
    compare: tuple | None


# Panelden gelen dönem ve tarihi doğrulayıp Window kurar. Süren ayı önceki ayın aynı gün sayısıyla
# karşılaştırır.
# Çağıran: cogs.stats.Stats.stats, panel.
# Kullandığı: database.store.Denied, services.ranking.today, services.ranking.bounds, Window.
def window(data):
    """İstekteki dönem ve tarihi doğrulayıp sorgu aralığına çevir."""
    period, raw = data.get("period", "month"), data.get("date")
    if not isinstance(period, str) or period not in PERIODS:
        raise Denied("Dönemi listeden seç.")
    now = today()
    try:
        anchor = date.fromisoformat(raw) if raw else now
    except (ValueError, TypeError):
        raise Denied("Tarihi yeniden seç.") from None
    if not 2015 <= anchor.year or anchor > now:
        raise Denied("Gelecekteki bir tarih seçilemez.")
    start, end = bounds(period, anchor)
    if period == "all":
        return Window(period, start.isoformat(), end.isoformat(), PERIODS[period], None, None, None)
    last = end - timedelta(days=1)
    label = {
        "day": f"{start.day} {MONTHS[start.month - 1]} {start.year}",
        "week": f"{start:%d.%m} – {last:%d.%m.%Y}",
        "month": f"{MONTHS[start.month - 1]} {start.year}",
        "year": str(start.year),
    }[period]
    earlier, _ = bounds(period, start - timedelta(days=1))
    until = min(start, earlier + (min(end, now + timedelta(days=1)) - start))
    return Window(
        period,
        start.isoformat(),
        end.isoformat(),
        label,
        earlier.isoformat(),
        end.isoformat() if end <= now else None,
        (earlier.isoformat(), until.isoformat()),
    )


# Açık veritabanının dosya yolunu sorar. Testteki bellek veritabanı ayrı bağlantıyla açılamadığı
# için boş değer döner.
# Çağıran: cogs.stats.Stats.stats, panel.
def location(db):
    """Veritabanı dosyasının yolunu bul. Bellekteki veritabanında boş döner."""
    return db.execute("PRAGMA database_list").fetchone()[2]


# Rapor sorgularını ayrı iş parçacığında ve salt okunur bağlantıda çalıştırır. Büyük geçmişte bile
# bot olaylara yanıt verebilir.
# Çağıran: cogs.stats.Stats.stats, panel.
async def run(db, path, report, *args):
    """Uzun raporu ayrı bir salt okunur bağlantıda üret. Botun olay döngüsü beklemesin."""
    if not path:
        return report(db, *args)

    # İş parçacığının kendi SQLite bağlantısını açıp raporu üretir. Bağlantı rapor bitince kapanır.
    # Çağıran: run.
    def work():
        with closing(sqlite3.connect(Path(path).as_uri() + "?mode=ro", uri=True)) as reader:
            return report(reader, *args)

    return await asyncio.to_thread(work)


# Yazı, ses, oturum, sayaç ve XP tablolarını üye başına birleştirir. Sıralama ve üye raporu aynı
# tam ölçüm listesini kullanır.
# Çağıran: server, member.
def table(db, gid, start, end):
    """Üye başına bütün ölçütleri tek sözlükte topla."""
    people = defaultdict(lambda: dict.fromkeys(METRICS, 0))
    span = (gid, start, end)
    for uid, *values in db.execute(
        """SELECT user,sum(messages),sum(words),sum(chars),sum(replies),sum(files),sum(links),
        sum(stickers),sum(CASE WHEN hour<6 THEN messages ELSE 0 END)
        FROM stat_text WHERE guild=? AND day>=? AND day<? GROUP BY user""",
        span,
    ):
        keys = ["messages", "words", "chars", "replies", "files", "links", "stickers", "nightText"]
        people[uid].update(zip(keys, values, strict=True))
    for uid, *values in db.execute(
        """SELECT user,sum(seconds),sum(alone),sum(muted),sum(deaf),sum(stream),sum(video),sum(afk),
        sum(CASE WHEN hour<6 THEN seconds ELSE 0 END)
        FROM stat_voice WHERE guild=? AND day>=? AND day<? GROUP BY user""",
        span,
    ):
        keys = ["voice", "alone", "muted", "deaf", "stream", "video", "afk", "nightVoice"]
        people[uid].update(zip(keys, values, strict=True))
    for uid, days in db.execute(
        """SELECT user,count(*) FROM (
        SELECT user,day FROM stat_text WHERE guild=? AND day>=? AND day<? UNION
        SELECT user,day FROM stat_voice WHERE guild=? AND day>=? AND day<? AND seconds>0) GROUP BY user""",
        span * 2,
    ):
        people[uid]["days"] = days
    for uid, count, longest in db.execute(
        """SELECT user,count(*),max(seconds) FROM stat_session
        WHERE guild=? AND date(started+10800,'unixepoch')>=? AND date(started+10800,'unixepoch')<?
        GROUP BY user""",
        span,
    ):
        people[uid].update(sessions=count, longest=longest)
    for uid, kind, amount in db.execute(
        "SELECT user,kind,sum(n) FROM stat_count WHERE guild=? AND day>=? AND day<? GROUP BY user,kind",
        span,
    ):
        if kind in COUNTS:
            people[uid][COUNTS[kind]] = amount
    # XP geçmişi ayrıntılı kayıttan eskidir ve kendi tablosunda durur.
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='rank_daily'").fetchone():
        for uid, xp in db.execute(
            """SELECT user,sum(messages*10+adjustment+bonus)+sum(seconds)/30 FROM rank_daily
            WHERE guild=? AND day>=? AND day<? GROUP BY user""",
            span,
        ):
            people[uid]["xp"] = max(0, xp)
    return dict(people)


# Seçilen ölçütün ilk sıralarını döndürür. Eşit değerlerde sabit sıra vererek sayfanın her
# yenilemede değişmesini önler.
# Çağıran: cogs.stats.Stats.server_card.
def leaders(people, key, limit=10):
    """Ölçütün sıfırdan büyük değerlerini sırala. Eşitlikte küçük kimlik öndedir."""
    rows = [(uid, row[key]) for uid, row in people.items() if row[key]]
    return sorted(rows, key=lambda r: (-r[1], r[0]))[:limit]


# Üye satırlarından sunucu toplamını hesaplar. Önceki dönem karşılaştırması aynı alanları kullanır.
# Çağıran: server.
def totals(people):
    """Dönemin sunucu toplamları."""
    keys = ("messages", "voice", "sessions", "words", "reactGiven", "commands")
    result = {key: sum(row[key] for row in people.values()) for key in keys}
    result["people"] = sum(row["days"] > 0 for row in people.values())
    return result


# Yazı veya ses kanallarını toplam, kişi ve birinci üyeyle listeler. Silinen kanalın kayıtlı adını
# kullanır.
# Çağıran: server, member.
def channels(db, gid, start, end, source, user=None):
    """Kanal toplamları ve her kanalın birincisi. Geçici odalar tek satırda birleşir."""
    name, column = ("stat_voice", "seconds") if source == "voice" else ("stat_text", "messages")
    rooms = {}
    for cid, title, kind, uid, amount in db.execute(
        f"""SELECT t.channel,c.name,c.kind,t.user,t.amount FROM (
        SELECT channel,user,sum({column}) AS amount FROM {name}
        WHERE guild=? AND day>=? AND day<? AND (? IS NULL OR user=?) GROUP BY channel,user) t
        LEFT JOIN stat_channel c ON c.guild=? AND c.channel=t.channel WHERE t.amount>0""",
        (gid, start, end, user, user, gid),
    ):
        key = 0 if kind == "room" else cid
        room = rooms.setdefault(key, [title if key else ROOMS, defaultdict(int)])
        room[1][uid] += amount
    rows = []
    for cid, (title, users) in rooms.items():
        top = min(users, key=lambda u: (-users[u], u))
        rows.append(
            {
                "id": str(cid),
                "name": title or "Silinen kanal",
                "value": sum(users.values()),
                "people": len(users),
                "top": [str(top), users[top]],
            }
        )
    return sorted(rows, key=lambda r: (-r["value"], r["id"]))[:100]


# Etkinliği yedi gün ve 24 saatlik tabloya yerleştirir. Panel yoğun saatleri bu iki tablodan çizer.
# Çağıran: server, member.
def heat(db, gid, start, end, user=None):
    """Haftanın günü ve saatine göre mesaj ve ses. İlk satır pazartesidir."""
    result = {}
    for key, name, column in (
        ("messages", "stat_text", "messages"),
        ("voice", "stat_voice", "seconds"),
    ):
        grid = [[0] * 24 for _ in range(7)]
        for weekday, hour, amount in db.execute(
            f"""SELECT CAST(strftime('%w',day) AS INTEGER),hour,sum({column}) FROM {name}
            WHERE guild=? AND day>=? AND day<? AND (? IS NULL OR user=?) GROUP BY 1,2""",
            (gid, start, end, user, user),
        ):
            grid[(weekday + 6) % 7][hour] = amount
        result[key] = grid
    return result


# Dönemi uygun aralıklara bölüp mesaj ve ses değerlerini sıralar. Kayıt olmayan gün veya ay sıfırla
# doldurulur.
# Çağıran: server, member.
# Kullandığı: services.ranking.today.
def trend(db, gid, span, first, user=None):
    """Seçilen dönemin çizgisi. Gün saatlere, yıl aylara, diğerleri günlere bölünür."""
    bucket = {"day": "hour", "year": "substr(day,1,7)", "all": "substr(day,1,7)"}.get(
        span.period, "day"
    )
    sums = {}
    for index, (name, column) in enumerate((("stat_text", "messages"), ("stat_voice", "seconds"))):
        for key, amount in db.execute(
            f"""SELECT {bucket},sum({column}) FROM {name}
            WHERE guild=? AND day>=? AND day<? AND (? IS NULL OR user=?) GROUP BY 1""",
            (gid, span.start, span.end, user, user),
        ):
            sums.setdefault(key, [0, 0])[index] = amount
    if span.period == "day":
        return [[f"{h:02}.00", *sums.get(h, [0, 0])] for h in range(24)]
    now = today()
    start = date.fromisoformat(first or now.isoformat())
    if span.period != "all":
        start = date.fromisoformat(span.start)
    end = min(date.fromisoformat(span.end), now + timedelta(days=1))
    rows, cursor = [], start
    if bucket == "day":
        while cursor < end:
            rows.append([f"{cursor:%d.%m}", *sums.get(cursor.isoformat(), [0, 0])])
            cursor += timedelta(days=1)
        return rows
    cursor = start.replace(day=1)
    while cursor < end:
        label = f"{MONTHS[cursor.month - 1][:3]} {cursor:%y}"
        rows.append([label, *sums.get(cursor.isoformat()[:7], [0, 0])])
        cursor = (cursor + timedelta(days=32)).replace(day=1)
    return rows


# Emoji, tepki, oyun veya komut sayaçlarının en yükseklerini getirir. Üye verilirse yalnızca onun
# değerlerini toplar.
# Çağıran: server, member.
def items(db, gid, start, end, kinds, user=None, limit=15):
    """Emoji, tepki veya komut gibi adlandırılmış sayaçların birincileri."""
    marks = ",".join("?" * len(kinds))
    return [
        list(row)
        for row in db.execute(
            f"""SELECT item,sum(n) AS total FROM stat_count WHERE guild=? AND day>=? AND day<?
            AND kind IN ({marks}) AND (? IS NULL OR user=?)
            GROUP BY item HAVING total>0 ORDER BY total DESC,item LIMIT ?""",
            (gid, start, end, *kinds, user, user, limit),
        )
    ]


# Ayrıntılı kaydın başladığı günü bulur. Rapor daha eski dönemi eksik veriyle karşılaştırmaz.
# Çağıran: server, member.
def since(db, gid):
    """Ayrıntılı kaydın ilk günü."""
    return db.execute(
        """SELECT min(day) FROM (SELECT min(day) AS day FROM stat_text WHERE guild=?
        UNION ALL SELECT min(day) FROM stat_voice WHERE guild=?)""",
        (gid, gid),
    ).fetchone()[0]


# Sunucu sayfasının bütün toplam, kanal, ısı haritası, grafik ve yakınlık verilerini üretir.
# Çağıran: cogs.stats.Stats.stats, panel.
# Kullandığı: since, table, totals, channels, heat ve 2 yer daha.
def server(db, gid, span):
    """Sunucunun dönem raporu."""
    first = since(db, gid)
    limits = (gid, span.start, span.end)
    people = table(db, *limits)
    previous = None
    # Kayıt başlamadan önceki günlerle karşılaştırmak yanıltıcı artış gösterir.
    if span.compare and first and first <= span.compare[0]:
        previous = totals(table(db, gid, *span.compare))
    growth = db.execute(
        """SELECT coalesce(sum(joins),0),coalesce(sum(leaves),0),coalesce(max(voice),0),
        coalesce(max(online),0) FROM stat_server WHERE guild=? AND day>=? AND day<?""",
        limits,
    ).fetchone()
    return {
        "since": first,
        "people": people,
        "totals": totals(people),
        "previous": previous,
        "voiceRooms": channels(db, *limits, "voice"),
        "textRooms": channels(db, *limits, "text"),
        "heat": heat(db, *limits),
        "trend": trend(db, gid, span, first),
        "pairs": [
            list(row)
            for row in db.execute(
                """SELECT a,b,sum(seconds) AS total FROM stat_pair WHERE guild=? AND day>=? AND day<?
                GROUP BY a,b ORDER BY total DESC,a,b LIMIT 15""",
                limits,
            )
        ],
        "emoji": items(db, *limits, ("emoji",)),
        "reactions": items(db, *limits, ("react",)),
        "commands": items(db, *limits, ("command",)),
        "games": items(db, *limits, ("game",)),
        "growth": dict(zip(("joins", "leaves", "peakVoice", "peakOnline"), growth, strict=True)),
    }


# Tek üyenin değerlerini, sıralarını, yoğun saatini, serisini ve sık konuştuğu kişileri hazırlar.
# Sıra için aynı dönemin bütün üyelerini hesaplar.
# Çağıran: cogs.stats.Stats.stats, panel.
# Kullandığı: since, table, heat, channels, trend ve 2 yer daha.
def member(db, gid, span, uid):
    """Üyenin dönem raporu. Sıralamalar aynı dönemdeki bütün üyelere göredir."""
    first = since(db, gid)
    limits = (gid, span.start, span.end)
    people = table(db, *limits)
    values = people.get(uid) or dict.fromkeys(METRICS, 0)
    grid = heat(db, *limits, uid)
    # Bir dakikalık ses bir mesaj kadar etkinlik sayılır.
    hours = [
        sum(grid["messages"][d][h] + grid["voice"][d][h] / 60 for d in range(7)) for h in range(24)
    ]
    daily = db.execute(
        """SELECT day,sum(m),sum(s) FROM (
        SELECT day,messages AS m,0 AS s FROM stat_text WHERE guild=? AND day>=? AND day<? AND user=?
        UNION ALL SELECT day,0,seconds FROM stat_voice WHERE guild=? AND day>=? AND day<? AND user=?)
        GROUP BY day HAVING sum(m)+sum(s)>0""",
        (*limits, uid) * 2,
    ).fetchall()
    best = max(daily, key=lambda r: (r[1] + r[2] / 60, r[0]), default=None)
    longest = db.execute(
        """SELECT started,seconds FROM stat_session WHERE guild=? AND user=?
        AND date(started+10800,'unixepoch')>=? AND date(started+10800,'unixepoch')<?
        ORDER BY seconds DESC,started LIMIT 1""",
        (gid, uid, span.start, span.end),
    ).fetchone()
    return {
        "since": first,
        "values": values,
        "ranks": {k: 1 + sum(r[k] > values[k] for r in people.values()) for k in METRICS},
        "voiceRooms": channels(db, *limits, "voice", uid),
        "textRooms": channels(db, *limits, "text", uid),
        "heat": grid,
        "peak": hours.index(max(hours)) if any(hours) else None,
        "trend": trend(db, gid, span, first, uid),
        "streak": streak(date.fromisoformat(day) for day, *_ in daily),
        "best": list(best) if best else None,
        "longest": list(longest) if longest else None,
        "friends": [
            list(row)
            for row in db.execute(
                """SELECT CASE WHEN a=? THEN b ELSE a END AS other,sum(seconds) AS total FROM stat_pair
                WHERE guild=? AND day>=? AND day<? AND (a=? OR b=?)
                GROUP BY other ORDER BY total DESC,other LIMIT 15""",
                (uid, *limits, uid, uid),
            )
        ],
        "talks": [
            [int(item), n]
            for item, n in items(db, *limits, ("reply", "mention"), uid)
            if item.isdecimal()
        ],
        "emoji": items(db, *limits, ("emoji",), uid),
        "reactions": items(db, *limits, ("react",), uid),
        "commands": items(db, *limits, ("command",), uid),
        "games": items(db, *limits, ("game",), uid),
    }


# İstenen sunucu veya üye raporunu çalıştırıp kimlikleri tarayıcıya uygun hale getirir. Discord
# adlarını ana iş parçacığında ekler.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: window, location, services.panel_fields.snowflake, run, member ve 1 yer daha.
async def panel(bot, g, data):
    """Web paneli isteğini yanıtla. Üye adları güncel sunucu listesinden eklenir."""
    if data.get("view") == "members":
        from services import member_facts

        return member_facts.report(bot, g)
    span = window(data)
    db = bot.store.db
    path = location(db)
    names = {}

    # Hesabın adını names sözlüğüne koyar ve kimliği metin olarak verir. Aynı üyenin adı yanıtta
    # tek kez taşınır.
    # Çağıran: panel.rooms, panel.
    def name(uid):
        """Yanıtta geçen hesabın görünen adını ekle ve kimliğini metin olarak döndür."""
        found = g.get_member(int(uid))
        names[str(uid)] = found.display_name if found else "Ayrılmış üye"
        return str(uid)

    # Kanal satırlarına Discord'daki güncel adı yazar. Kanal silinmişse istatistikte saklanan adı
    # korur.
    # Çağıran: panel.
    # Kullandığı: panel.name.
    def rooms(rows):
        for row in rows:
            channel = g.get_channel(int(row["id"]))
            row["name"] = channel.name if channel else row["name"]
            name(row["top"][0])
        return rows

    if data.get("member") is not None:
        uid = snowflake(data["member"])
        report = await run(db, path, member, g.id, span, uid)
        report["id"] = name(uid)
        report["people"] = None
        for key in ("friends", "talks"):
            report[key] = [[name(other), n] for other, n in report[key]]
    else:
        report = await run(db, path, server, g.id, span)
        rows = sorted(
            report["people"].items(), key=lambda r: (-r[1]["messages"] * 60 - r[1]["voice"], r[0])
        )
        report["people"] = [[name(uid), *row.values()] for uid, row in rows[:3000]]
        report["pairs"] = [[name(a), name(b), n] for a, b, n in report["pairs"]]
    return {
        **report,
        "voiceRooms": rooms(report["voiceRooms"]),
        "textRooms": rooms(report["textRooms"]),
        "metrics": [[key, *info] for key, info in METRICS.items()],
        "names": names,
        "period": span.period,
        "start": span.start,
        "label": span.label,
        "before": span.before,
        "after": span.after,
        "on": bot.store.get(g.id, "stats", "1") == "1",
    }
