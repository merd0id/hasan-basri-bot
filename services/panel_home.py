"""Genel bakışın dikkat listesi, haftalık karşılaştırmaları, düzeni ve anlık bildirimleri."""

import hashlib
import json
import re
from datetime import timedelta

from database import report_store
from database.store import Denied
from services.ranking import today

KEY = "panel_ui"
# Sıralanabilen ve gizlenebilen kartlar. Tarayıcıdaki data-card adlarıyla aynıdır.
TILES = {
    "members": "Toplam üye",
    "pending": "Kayıt bekleyen",
    "tickets": "Açık talep",
    "draws": "Aktif çekiliş",
    "messages": "Haftalık mesaj",
    "voice": "Haftalık ses",
    "active": "Günlük aktif üye",
}
CARDS = {
    "live": "Canlı şerit",
    "quick": "Hızlı işlemler",
    "chart": "Sunucu etkinliği",
    "modules": "Modüller",
    "leaders": "XP liderleri",
    "health": "Sunucu sağlığı",
    "pulse": "Çevrimiçi hareketi",
    "heatmap": "Mesaj yoğunluğu",
}
PINS = ["applications", "tickets", "roster"]
MAX_PINS = 8


# Kart sırasını, gizlenenleri ve sabit sayfaları kayıtlı tercihten okur. Sürümle eklenen yeni kart
# kayıtta yoksa listenin sonunda görünür.
# Çağıran: cogs.dashboard.Dashboard.snapshot, save.
def layout(store, gid):
    """Kurucunun kart düzeni ve sabitlediği sayfalar."""
    saved = json.loads(store.get(gid, KEY, "{}"))

    # Kayıtlı sıradaki tanınan anahtarları alır, eksikleri sona ekler. Kaldırılmış kartlar
    # kendiliğinden düşer.
    # Çağıran: layout.
    def sort(name, known):
        order = [key for key in saved.get(name, []) if key in known]
        return order + [key for key in known if key not in order]

    return {
        "tiles": [[key, TILES[key]] for key in sort("tiles", TILES)],
        "cards": [[key, CARDS[key]] for key in sort("cards", CARDS)],
        "hidden": saved.get("hidden", []),
        "pins": saved.get("pins", PINS),
    }


# Sürüklenen kart sırasını veya sabitlenen sayfaları doğrulayıp saklar. Yanıt olarak güncel düzeni
# döndürür, tarayıcı da bunu çizer.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: database.store.Denied, layout.
def save(store, gid, data):
    """Yalnızca gönderilen bölümü değiştir. Bilinmeyen kart veya sayfayı reddet."""
    saved = json.loads(store.get(gid, KEY, "{}"))
    known = {"tiles": TILES, "cards": CARDS, "hidden": TILES | CARDS}
    for name in (*known, "pins"):
        if name not in data:
            continue
        rows = data[name]
        if (
            not isinstance(rows, list)
            or any(not isinstance(key, str) for key in rows)
            or len(set(rows)) != len(rows)
            or (
                any(key not in known[name] for key in rows)
                if name in known
                else len(rows) > MAX_PINS
                or any(not re.fullmatch("[a-zA-Z]{2,20}", k) for k in rows)
            )
        ):
            raise Denied(
                f"En fazla {MAX_PINS} sayfa sabitleyebilirsin."
                if name == "pins"
                else "Kart seçimini kontrol et."
            )
        saved[name] = rows
    store.put(gid, KEY, json.dumps(saved))
    return layout(store, gid)


# Üç özet kartının küçük grafikleri için 14 günlük sayıları okur. Günleri sabit sırayla verdiği
# için boş gün kaymaya neden olmaz.
# Çağıran: cogs.dashboard.Dashboard.snapshot.
# Kullandığı: services.ranking.today.
def trends(db, gid):
    """Başvuru, talep ve üye sayısının son 14 günü. Ölçüm olmayan gün None kalır."""
    days = [(today() - timedelta(days=n)).isoformat() for n in reversed(range(14))]

    # Sorgu sonucunu günlere eşler ve eksik güne verilen boş değeri koyar. Üye sayısında ölçüm
    # yokluğu sıfırdan farklı görünür.
    # Çağıran: trends.
    def series(sql, blank=0):
        found = dict(db.execute(sql, (gid, days[0])))
        return [found.get(day, blank) for day in days]

    local = "date({0},'unixepoch','+3 hours')"
    created, opened = local.format("created"), local.format("opened")
    return {
        "members": series("SELECT day,members FROM stat_server WHERE guild=? AND day>=?", None),
        "pending": series(
            f"SELECT {created},count(*) FROM applications WHERE guild=? AND {created}>=? GROUP BY 1"
        ),
        "tickets": series(
            f"SELECT {opened},count(*) FROM hb_support WHERE guild=? AND {opened}>=? GROUP BY 1"
        ),
    }


# Bekleyen işler, gönderilemeyen loglar ve ayar eksiklerini tek listede toplar. Kurucu panel
# açılınca nereye bakacağını buradan görür.
# Çağıran: services.live_panel.counts.
# Kullandığı: database.report_store.pending, services.inspection.inspect_guild.
def attention(bot, g):
    """Şimdi ilgilenilmesi gerekenler: [önem, simge, başlık, açıklama, sayfa, zaman]."""
    from core.audit import LOG_NAMES
    from services import case_panel
    from services.inspection import inspect_guild

    db, rows = bot.store.db, []
    count, oldest = db.execute(
        "SELECT count(*),min(created) FROM applications WHERE guild=? AND state='pending'", (g.id,)
    ).fetchone()
    if count:
        rows.append(
            ["warn", "form", f"{count} başvuru bekliyor", "En eskisi", "applications", oldest]
        )
    count, oldest = db.execute(
        """SELECT count(*),min(s.opened) FROM tickets t LEFT JOIN hb_support s ON s.channel=t.channel
        WHERE t.guild=? AND s.first_reply IS NULL""",
        (g.id,),
    ).fetchone()
    if count:
        rows.append(
            [
                "warn",
                "ticket",
                f"{count} talep yanıt bekliyor",
                "En eskisi" if oldest else "Yetkili yanıtı yok",
                "tickets",
                oldest,
            ]
        )
    count, oldest = report_store.pending(db, g.id)
    if count:
        rows.append(
            ["warn", "alert", f"{count} mesaj bildirimi bekliyor", "En eskisi", "reports", oldest]
        )
    count, oldest = case_panel.pending(db, g.id, g.owner_id)
    if count:
        rows.append(
            ["warn", "gavel", f"{count} içerik kaydı karar bekliyor", "En eskisi", "cases", oldest]
        )
    failed = db.execute(
        """SELECT kind,count(*),max(stamp) FROM hb_failures
        WHERE guild=? AND stamp>unixepoch()-86400 GROUP BY kind ORDER BY 2 DESC""",
        (g.id,),
    ).fetchall()
    if failed:
        names = ", ".join(LOG_NAMES.get(kind, kind) for kind, _, _ in failed[:3])
        total = sum(n for _, n, _ in failed)
        rows.append(
            [
                "bad",
                "alert",
                f"{total} log gönderilemedi",
                f"{names} · Son hata",
                "records",
                max(stamp for _, _, stamp in failed),
            ]
        )
    issues = inspect_guild(bot, g)["issues"]
    for text in issues[:4]:
        head, _, tail = text.partition(" · ")
        rows.append(
            ["warn", "shield", tail or head, head if tail else "Yapılandırma", "inspect", None]
        )
    if len(issues) > 4:
        rows.append(
            ["warn", "shield", f"{len(issues) - 4} ayar daha", "Yapılandırma", "inspect", None]
        )
    return rows


# İtiraz, başvuru, talep ve bildirimlerin son olaylarını zamana göre birleştirir. Tarayıcı satır kimliğiyle
# yeni olanı ayırt eder.
# Çağıran: services.live_panel.counts, services.staff_panel.live.
# Kullandığı: services.member_panel.name_of.
def notices(bot, g, viewer=0):
    """Zil menüsündeki son olaylar, yeniden eskiye."""
    from services.case_panel import OPEN
    from services.member_panel import name_of

    db, rows = bot.store.db, []
    # Kişi kendi itirazına karar veremediği için bildirimi de almaz.
    for ident, uid, at in db.execute(
        f"""SELECT c.id,c.target,c.created FROM cases c JOIN content_reviews r ON r.case_id=c.id
        WHERE c.guild=? AND {OPEN} AND r.appealed=1 AND c.target!=? ORDER BY c.id DESC LIMIT 10""",
        (g.id, viewer or g.owner_id),
    ):
        rows.append([f"appeal:{ident}", int(at), "gavel", "Yeni itiraz", name_of(g, uid), "cases"])
    for ident, uid, at in db.execute(
        "SELECT id,user,created FROM applications WHERE guild=? AND state='pending' ORDER BY id DESC LIMIT 10",
        (g.id,),
    ):
        rows.append([f"app:{ident}", at, "form", "Yeni başvuru", name_of(g, uid), "applications"])
    for channel, uid, topic, at in db.execute(
        """SELECT t.channel,t.user,t.category,s.opened FROM tickets t
        JOIN hb_support s ON s.channel=t.channel WHERE t.guild=? AND s.first_reply IS NULL
        ORDER BY s.opened DESC LIMIT 10""",
        (g.id,),
    ):
        text = f"{topic} · {name_of(g, uid)}"
        rows.append([f"ticket:{channel}", at, "ticket", "Yeni destek talebi", text, "tickets"])
    for ident, author, at in db.execute(
        """SELECT max(id),author,max(created) FROM reports WHERE guild=? AND state='open'
        GROUP BY message ORDER BY 1 DESC LIMIT 10""",
        (g.id,),
    ):
        text = f"{name_of(g, author)} adlı üyenin mesajı"
        rows.append([f"report:{ident}", at, "alert", "Yeni mesaj bildirimi", text, "reports"])
    for ident, author, body, at in db.execute(
        """SELECT id,author,body,created FROM staff_notes WHERE guild=? AND author!=?
        AND (target IS NULL OR target=?) ORDER BY id DESC LIMIT 10""",
        (g.id, viewer or g.owner_id, viewer or g.owner_id),
    ):
        text = f"{name_of(g, author)} · {body[:80]}"
        rows.append([f"note:{ident}", at, "handshake", "Ekip notu", text, "team"])
    return sorted(rows, key=lambda row: -(row[1] or 0))[:12]


# Önemli canlı sayıların kısa özetini üretir. Panel değişiklik bekleyen isteği, özet aynı kaldıkça
# yanıtlamaz.
# Çağıran: services.live_panel.counts.
def mark(live):
    """Bildirim bekleyen isteğin karşılaştırdığı özet. Ses ve çevrimiçi sayıları katılmaz."""
    keys = (
        "pending",
        "tickets",
        "waiting",
        "draws",
        "emergency",
        "attention",
        "notices",
        "workMark",
    )
    return hashlib.sha256(json.dumps([live.get(k) for k in keys]).encode()).hexdigest()[:16]
