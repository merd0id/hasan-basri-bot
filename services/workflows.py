"""Kurucuya özel kurallar, çalışma geçmişi ve sunucu denetimi."""

import json
import time

import discord

from core.audit import destination
from database.store import Denied

# Alt ve üst sınırlar, varsayılan eşik ve birim.
EVENTS = {
    "young": ("Yeni üyenin hesap yaşı", 1, 90, 7, "günden az"),
    "voice": ("Ses odasında katılımcı", 2, 99, 5, "kişi ve üzeri"),
    "ticket": ("İlk yanıt bekleyen talep", 5, 1440, 30, "dakika ve üzeri"),
    "delete": ("Bir yetkilinin 60 saniyedeki silmeleri", 2, 20, 3, "kanal veya rol"),
    "ban": ("Bir yetkilinin 60 saniyedeki yasaklamaları", 2, 20, 3, "üye"),
}
ACTIONS = {
    "owner": "Kurucuya DM",
    "log": "Özel moderasyon logu",
    "emergency": "Acil durumu aç ve kurucuya bildir",
}


# Sunucunun etkin otomasyon kurallarını okur. Olay anahtarı kuralın eşik, işlem ve bekleme
# değerlerine gider.
# Çağıran: services.panel_history.flow_read, update, fire, waiting ve 1 yer daha.
def rules(store, gid):
    return json.loads(store.get(gid, "v10_rules", "{}"))


# Kuralın olayını, eşiğini, beklemesini ve işlemini doğrular. Acil durum açma yalnızca toplu silme
# ve yasaklamada seçilebilir.
# Çağıran: update.
# Kullandığı: database.store.Denied.
def validate(data):
    key = data.get("event")
    if not isinstance(key, str) or key not in EVENTS:
        raise Denied("Bilinmeyen olay.")
    _, low, high, _, _ = EVENTS[key]
    n, mode, wait = data.get("limit"), data.get("mode"), data.get("wait")
    if type(n) is not int or not low <= n <= high or type(wait) is not int or not 1 <= wait <= 1440:
        raise Denied("Eşik veya bekleme süresi geçersiz.")
    if (
        not isinstance(mode, str)
        or mode not in ACTIONS
        or (mode == "emergency" and key not in ("delete", "ban"))
    ):
        raise Denied("Bu olay için işlem uygun değil.")
    return key, {"limit": n, "mode": mode, "wait": wait}


# Ölçülen değerin eşiği karşılayıp karşılamadığını söyler. Hesap yaşında küçük değer, diğerlerinde
# büyük değer eşleşir.
# Çağıran: update, fire.
def matches(key, rule, value):
    return value < rule["limit"] if key == "young" else value >= rule["limit"]


# Kuralı kaydeder, kapatır veya örnek değerle dener. Log seçildiyse özel log kanalını kayıttan önce
# arar.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: rules, validate, database.store.Denied, matches, core.audit.destination.
def update(bot, g, data):
    store = bot.store
    current = rules(store, g.id)
    key, rule = validate(data)
    if data.get("action") == "flowTest":
        sample = data.get("sample")
        if type(sample) is not int or not 0 <= sample <= 100000:
            raise Denied("Örnek değer geçersiz.")
        return ACTIONS[rule["mode"]] if matches(key, rule, sample) else "Eşik karşılanmadı"
    if type(data.get("active")) is not bool:
        raise Denied("Durum seç.")
    if data["active"]:
        if rule["mode"] == "log" and not destination(bot, g, "moderation")[0]:
            raise Denied("Önce yetkililere özel moderasyon logunu ayarla.")
        current[key] = rule
    else:
        current.pop(key, None)
    store.put(g.id, "v10_rules", json.dumps(current))
    return "Kural kaydedildi."


# Olay kuralı karşılıyorsa bildirimi veya acil durumu çalıştırır. Bekleme ve dakikalık sınır, aynı
# olayın mesaj yağmuruna dönüşmesini önler.
# Çağıran: cogs.automation.Automation.on_member_join, cogs.guard.Guard.on_voice_state_update,
# cogs.safety.Safety.on_audit_log_entry_create, waiting.
# Kullandığı: rules, matches, core.audit.destination.
async def fire(bot, g, key, value, subject, detail):
    if g.id not in bot.allowed:
        return
    store = bot.store
    rule = rules(store, g.id).get(key)
    if not rule or not matches(key, rule, value):
        return
    mode = rule["mode"]
    now = int(time.time())
    db = store.db
    with db:
        if db.execute(
            "SELECT 1 FROM hb_runs WHERE guild=? AND event=? AND (subject=? OR ?='emergency') AND stamp>? LIMIT 1",
            (g.id, key, subject, mode, now - 60 * rule["wait"]),
        ).fetchone():
            return
        if (
            db.execute(
                "SELECT count(*) FROM hb_runs WHERE guild=? AND stamp>?", (g.id, now - 60)
            ).fetchone()[0]
            >= 10
            and mode != "emergency"
        ):
            return
        rid = db.execute(
            "INSERT INTO hb_runs(guild,event,subject,stamp,result) VALUES(?,?,?,?,?)",
            (g.id, key, subject, now, "Başlatıldı"),
        ).lastrowid
    result = ACTIONS[mode]
    if mode == "emergency":
        store.put(g.id, "emergency", 1)
        detail += " • Acil durum açıldı. Kontrol için /acildurum"
    try:
        if mode == "log":
            target = destination(bot, g, "moderation")[0]
        else:
            target = g.owner or await g.fetch_member(g.owner_id)
        if target:
            await target.send(
                f"⚡ **{discord.utils.escape_markdown(g.name)}** · {detail}",
                allowed_mentions=discord.AllowedMentions.none(),
            )
        else:
            result += " · Hedef yok"
    except (discord.HTTPException, TimeoutError):
        result += " · Bildirim başarısız"
    with db:
        db.execute("UPDATE hb_runs SET result=? WHERE id=?", (result, rid))


# İlk yanıtı geciken talepleri tarayıp fire işlevine verir. Bu olay kendiliğinden gelmediği için
# dönemsel görevden çağrılır.
# Çağıran: cogs.automation.Automation.pending_tickets.
# Kullandığı: rules, fire.
async def waiting(bot, g):
    rule = rules(bot.store, g.id).get("ticket")
    if not rule:
        return
    for cid, minutes in bot.store.db.execute(
        """SELECT t.channel,(unixepoch()-s.opened)/60 FROM tickets t JOIN hb_support s ON t.guild=s.guild AND s.channel=t.channel WHERE t.guild=? AND s.first_reply IS NULL ORDER BY s.opened""",
        (g.id,),
    ).fetchall():
        if minutes >= rule["limit"]:
            await fire(
                bot, g, "ticket", minutes, cid, f"<#{cid}> {minutes} dakikadır ilk yanıtı bekliyor."
            )


# Otomasyon sayfasındaki kuralları, son çalışmaları, güvenlik denetimini ve kısa sunucu özetini
# hazırlar.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: rules, core.audit.destination.
def overview(bot, g):
    store = bot.store
    db = store.db
    gid = g.id
    current = rules(store, gid)
    runs = [
        [ts, EVENTS[k][0], str(uid), result]
        for ts, k, uid, result in db.execute(
            "SELECT stamp,event,subject,result FROM hb_runs WHERE guild=? AND stamp>unixepoch()-604800 ORDER BY id DESC LIMIT 20",
            (gid,),
        )
    ]
    checks = [
        ("Denetim kaydı erişimi", g.me.guild_permissions.view_audit_log),
        ("Özel moderasyon logu", bool(destination(bot, g, "moderation")[0])),
        ("Kanal geri dönüş noktası", bool(store.get(gid, "ops_channels"))),
        ("Toplu silme kuralı", "delete" in current),
        ("Toplu yasaklama kuralı", "ban" in current),
        ("Baskın eşiği", bool(store.get(gid, "raid"))),
        ("Limitte yetki alma", store.get(gid, "auto_strip") == "1"),
    ]
    rooms = [
        [r.name, len(r.voice_states), r.user_limit]
        for r in [*g.voice_channels, *g.stage_channels]
        if r.voice_states
    ]
    flow = db.execute(
        "SELECT coalesce(sum(joined),0),coalesce(sum(left_count),0) FROM hb_flow WHERE guild=? AND day>=(unixepoch()+10800)/86400-6",
        (gid,),
    ).fetchone()
    amount = db.execute(
        "SELECT count(*),coalesce(sum(balance),0) FROM wallet WHERE guild=?", (gid,)
    ).fetchone()
    stats = db.execute(
        "SELECT count(*),coalesce(sum(stake),0),coalesce(sum(net),0) FROM hb_rounds WHERE guild=? AND stamp>unixepoch()-604800",
        (gid,),
    ).fetchone()
    return {
        "events": EVENTS,
        "actions": ACTIONS,
        "rules": current,
        "runs": runs,
        "checks": checks,
        "rooms": rooms,
        "flow": flow,
        "amount": amount,
        "rounds": stats,
        "emergency": bool(store.get(gid, "emergency")),
    }
