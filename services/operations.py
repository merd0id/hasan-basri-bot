"""Kurucu panelinin sunucuya bağlı özetleri ve sınırlı ayarları."""

import json
import time

from database.logbook import cleanup
from database.store import Denied

STYLE = ("Resmî", "Samimi", "Eğlenceli")
DEFAULTS = {"casino_cap": 100000, "log_days": 7, "tone": "Resmî", "security_dm": 0}


# Dört işletme ayarını varsayılanlarının türüne çevirerek okur. Veritabanı her değeri metin tuttuğu
# için dönüşüm burada yapılır.
# Çağıran: update, summary.
def settings(store, gid):
    return {k: type(v)(store.get(gid, k, v)) for k, v in DEFAULTS.items()}


# Panel ayarlarını birlikte doğrular ve yazar, değişenleri geçmişe ekler. Log süresi kısaldıysa
# eski içeriği beklemeden temizler.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: database.store.Denied, settings, database.logbook.cleanup.
def update(store, gid, actor, values):
    if (
        not isinstance(values, dict)
        or set(values) != set(DEFAULTS)
        or any(type(values[k]) is not type(v) for k, v in DEFAULTS.items())
    ):
        raise Denied("Ayar alanlarını kontrol et.")
    if not (
        1 <= values["casino_cap"] <= 100000
        and 1 <= values["log_days"] <= 7
        and values["tone"] in STYLE
        and values["security_dm"] in (0, 1)
    ):
        raise Denied("Geçersiz sınır veya konuşma tarzı.")
    db = store.db
    with db:
        old = settings(store, gid)
        db.execute(
            "INSERT OR REPLACE INTO preferences VALUES(?,?,?)", (gid, "ops_before", json.dumps(old))
        )
        for key, value in values.items():
            db.execute("INSERT OR REPLACE INTO preferences VALUES(?,?,?)", (gid, key, str(value)))
            if value != old[key]:
                db.execute(
                    "INSERT INTO panel_history(guild,actor,setting,value) VALUES(?,?,?,?)",
                    (gid, actor, key, str(value)),
                )
    if values["log_days"] < old["log_days"]:
        cleanup(db)


# Kanal adlarını kayıtlı görüntüyle karşılaştırır. Kurucu panelde hangi kanalın adının değiştiğini
# görür.
# Çağıran: cogs.dashboard.Dashboard.perform, summary.
def differences(store, g):
    snapshot = json.loads(store.get(g.id, "ops_channels", "{}"))
    return [
        [str(c.id), c.name, snapshot[str(c.id)]]
        for c in getattr(g, "channels", [])
        if str(c.id) in snapshot and c.name != snapshot[str(c.id)]
    ]


# İşletme sayfasındaki rapor, log hedefi, talep, vaka, oyun ve hata verilerini toplar. Panel bu
# geniş sayfayı tek istekle açar.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: core.audit.usable, report, permission_diff, role_changes, differences ve 1 yer daha.
def summary(store, g):
    db = store.db
    gid = g.id

    # Sorguyu sunucu kimliğiyle çalıştırıp bütün satırları verir. Çok sayıdaki özet sorgusunun kısa
    # yazılmasını sağlar.
    # Çağıran: summary.
    def rows(sql):
        return db.execute(sql, (gid,)).fetchall()

    # Kimliği görünen ada çevirir. Kişi ayrılmışsa kimlik, hiç atanmamışsa "Atanmadı" yazar.
    # Çağıran: summary.
    def label(uid):
        user = g.get_member(uid) if uid else None
        return user.display_name if user else str(uid or "Atanmadı")

    from core.audit import ROUTES, usable

    channels = [c for c in getattr(g, "text_channels", []) if usable(c, g, store)]
    count, total = rows(
        "SELECT count(*),coalesce(sum(length(cast(body as blob))),0) FROM log_body WHERE guild=?"
    )[0]
    games = rows(
        """SELECT kind,count(*),sum(stake),sum(net) FROM hb_rounds WHERE guild=? AND stamp>=unixepoch()-2592000 GROUP BY kind ORDER BY count(*) DESC"""
    )
    tickets = [
        [str(cid), cat, label(uid), label(handler), priority, deadline]
        for cid, cat, uid, handler, priority, deadline in rows(
            "SELECT channel,category,user,handler,priority,deadline FROM tickets WHERE guild=? ORDER BY priority DESC,deadline LIMIT 50"
        )
    ]
    cases = [
        [n, action, label(target), label(actor), status, int(ts)]
        for n, action, target, actor, status, ts in rows(
            "SELECT id,action,target,actor,status,created FROM cases WHERE guild=? ORDER BY id DESC LIMIT 50"
        )
    ]
    cash = rows("SELECT count(*),coalesce(sum(balance),0) FROM wallet WHERE guild=?")[0]
    vault = rows("SELECT coalesce(sum(amount),0) FROM vault WHERE guild=?")[0][0]
    replies = rows(
        "SELECT count(*),round(avg(first_reply-opened)) FROM hb_support WHERE guild=? AND first_reply IS NOT NULL AND opened>=unixepoch()-2592000"
    )[0]
    return {
        "guild": str(gid),
        "report": report(store, g, 30),
        "names": {str(c.id): c.name for c in getattr(g, "channels", [])},
        "history": [
            [str(a), k, str(v), ts]
            for a, k, v, ts in rows(
                "SELECT actor,setting,value,created FROM panel_history WHERE guild=? ORDER BY id DESC LIMIT 30"
            )
        ],
        "targets": [[str(c.id), c.name] for c in channels],
        "routes": [
            [k, v[0] + " " + v[1], str(store.get(gid, "log:" + k, store.get(gid, "log", "0")))]
            for k, v in ROUTES.items()
        ],
        "guest": store.get(gid, "registration_guest", "0") != "0",
        "roleChanges": [[change, permission_diff(change)] for change in role_changes(store, g)],
        "changed": differences(store, g),
        "options": settings(store, gid),
        "previous": json.loads(store.get(gid, "ops_before", "null")),
        "games": games,
        "tickets": tickets,
        "pendingReplies": {
            str(cid): minutes
            for cid, minutes in rows(
                "SELECT channel,(unixepoch()-opened)/60 FROM hb_support WHERE guild=? AND first_reply IS NULL"
            )
        },
        "cases": cases,
        "cache": [count, total],
        "wallet": [*cash, vault],
        "replies": replies,
        "failures": rows(
            "SELECT kind,status,count(*) FROM hb_failures WHERE guild=? GROUP BY kind,status"
        ),
        "at": int(time.time()),
    }


# Rol ve kanal yapısını dışa aktarılacak düz veriye çevirir. Mesaj veya üye bilgisi içermez,
# yalnızca düzen ve izinler yer alır.
# Çağıran: cogs.dashboard.Dashboard.perform.
def structure(g):
    return {
        "guild": str(g.id),
        "created": int(time.time()),
        "roles": [[str(r.id), r.name, r.position, str(r.permissions.value)] for r in g.roles],
        "channels": [
            [
                str(c.id),
                c.name,
                str(c.type),
                str(c.category_id or ""),
                c.position,
                [
                    [str(t.id), str(p.pair()[0].value), str(p.pair()[1].value)]
                    for t, p in c.overwrites.items()
                ],
            ]
            for c in g.channels
        ],
    }


# Mesajı saatlik ve günlük sayaçlara, giriş çıkışı akış tablosuna işler. Raporlar tek tek mesaj
# saklamadan bu sayılardan üretilir.
# Çağıran: cogs.events.Events.on_message, cogs.safety.Safety.on_member_join,
# cogs.safety.Safety.on_raw_member_remove.
def activity(db, gid, uid, channel=None, *, joined=False, stamp=None):
    hour = (int(time.time() if stamp is None else stamp) + 10800) // 3600
    day = hour // 24
    with db:
        if channel is None:
            db.execute(
                "INSERT INTO hb_flow VALUES(?,?,?,?) ON CONFLICT(guild,day) DO UPDATE SET joined=joined+excluded.joined,left_count=left_count+excluded.left_count",
                (gid, day, int(joined), int(not joined)),
            )
        else:
            db.execute("INSERT OR IGNORE INTO hb_active VALUES(?,?,?)", (gid, day, uid))
            db.execute(
                "INSERT INTO hb_hour VALUES(?,?,?,1) ON CONFLICT(guild,hour,channel) DO UPDATE SET n=n+1",
                (gid, hour, channel),
            )


# Verilen gün sayısı için etkinlik, kanal, yetkili ve talep özetini toplar. Haftalık rapor ile
# panel aynı hesabı kullanır.
# Çağıran: cogs.hub.Hub.panel, core.log_center.digest_text, summary.
# Kullandığı: supply.
def report(store, g, days=7):
    db = store.db
    today = (int(time.time()) + 10800) // 86400
    start = today - days + 1

    # Sorguya sunucu ve başlangıç gününü ekler. Rapordaki bütün sayımların aynı tarih aralığını
    # kullanmasını sağlar.
    # Çağıran: report.
    def rows(sql):
        return db.execute(sql, (g.id, start)).fetchall()

    active = dict(rows("SELECT day,count(*) FROM hb_active WHERE guild=? AND day>=? GROUP BY day"))
    msgs = dict(
        rows("SELECT hour/24,sum(n) FROM hb_hour WHERE guild=? AND hour>=?*24 GROUP BY hour/24")
    )
    flow = {
        day: (a, b)
        for day, a, b in rows("SELECT day,joined,left_count FROM hb_flow WHERE guild=? AND day>=?")
    }
    supply = dict(rows("SELECT day,total FROM hb_supply WHERE guild=? AND day>=?"))
    hours = rows(
        "SELECT hour%24,sum(n) FROM hb_hour WHERE guild=? AND hour>=?*24 GROUP BY hour%24 ORDER BY sum(n) DESC LIMIT 5"
    )
    channels = rows(
        "SELECT channel,sum(n) FROM hb_hour WHERE guild=? AND hour>=?*24 GROUP BY channel ORDER BY sum(n) DESC LIMIT 5"
    )
    staff = rows(
        "SELECT actor,count(*) FROM cases WHERE guild=? AND created>=?*86400-10800 GROUP BY actor ORDER BY count(*) DESC LIMIT 5"
    )
    avg = rows(
        "SELECT round(avg(ended-opened)) FROM hb_closed WHERE guild=? AND ended>=?*86400-10800"
    )[0][0]
    return {
        "daily": [
            [d, active.get(d, 0), msgs.get(d, 0), *flow.get(d, (0, 0)), supply.get(d)]
            for d in range(start, today + 1)
        ],
        "voice": [
            [str(cid), n]
            for cid, n in rows(
                "SELECT channel,sum(seconds) FROM hb_room WHERE guild=? AND day>=? GROUP BY channel ORDER BY sum(seconds) DESC LIMIT 5"
            )
        ],
        "hours": hours,
        "channels": [[str(cid), n] for cid, n in channels],
        "staff": [[str(uid), n] for uid, n in staff],
        "avg": avg,
    }


# Sunucudaki cüzdan ve banka toplamını günün satırına yazar. Ekonomi grafiği coin miktarının
# zamanla değişimini buradan alır.
# Çağıran: cogs.events.Events.timer, report.
def supply(db, gid):
    with db:
        db.execute(
            """INSERT OR REPLACE INTO hb_supply SELECT ?,(unixepoch()+10800)/86400,
          (SELECT coalesce(sum(balance),0) FROM wallet WHERE guild=?)+(SELECT coalesce(sum(amount),0) FROM vault WHERE guild=?)""",
            (gid, gid, gid),
        )


# Botun yönetebildiği rollerin adlarını ve kanal izinlerini yakalar. Sonraki karşılaştırma için
# temel görüntüyü üretir.
# Çağıran: cogs.dashboard.Dashboard.perform, role_changes.
def role_snapshot(g):
    import discord

    roles = {
        str(r.id): r.name
        for r in g.roles
        if not r.is_default() and not r.managed and r < g.me.top_role
    }
    permissions = {}
    for c in g.channels:
        for role, override in c.overwrites.items():
            if isinstance(role, discord.Role) and str(role.id) in roles:
                permissions[f"{c.id}/{role.id}"] = [str(p.value) for p in override.pair()]
    return {"roles": roles, "permissions": permissions}


# Kayıtlı rol görüntüsüyle bugünkü durum arasındaki farkları bulur. Yalnızca iki tarafta da bulunan
# kayıtları karşılaştırır.
# Çağıran: cogs.dashboard.Dashboard.perform, summary.
# Kullandığı: role_snapshot.
def role_changes(store, g):
    raw = store.get(g.id, "ops_roles")
    if not raw:
        return []
    old = json.loads(raw)
    current = role_snapshot(g)
    return [
        [key, kind, value, old[kind][key]]
        for kind, items in current.items()
        for key, value in items.items()
        if key in old[kind] and value != old[kind][key]
    ]


# Ham izin sayılarındaki farkı okunur metne çevirir. Kurucu geri alma yapmadan önce hangi iznin
# değişeceğini görür.
# Çağıran: cogs.dashboard.Dashboard.perform, summary.
def permission_diff(change):
    import discord

    _key, kind, current, old = change
    if kind == "roles":
        return f"{current} → {old}"

    # Sayı çiftini Discord izin adlarını içeren sözlüğe açar. Eski ve yeni durum ad ad
    # karşılaştırılabilir.
    # Çağıran: permission_diff.
    def flags(pair):
        obj = discord.PermissionOverwrite.from_pair(*(discord.Permissions(int(v)) for v in pair))
        return dict(obj)

    before, after = flags(current), flags(old)
    label = {True: "izin", False: "ret", None: "devral"}
    return " · ".join(
        f"{k} {label[before[k]]} → {label[v]}" for k, v in sorted(after.items()) if before[k] != v
    )
