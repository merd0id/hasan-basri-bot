"""Ekip düzeni. Yetkili izinleri, devir notları ve ekibin iş durumu.

Web panelindeki Ekip sayfası ile /yetkili ekranı aynı işlevleri çağırır.
"""

import time

from core.audit import audit_event
from core.permissions import staff_level
from database import staff
from database.store import Denied
from services import workload
from services.member_panel import avatar, name_of
from services.panel_fields import Field, parse, snowflake

LONGEST = 90 * 86400
NOTE = Field("body", "Not", "area", 1, 500, required=True)
REASON = Field("note", "Not", "text", 0, 120)
TITLES = {"owner": "Kurucu", "admin": "Yönetici", "mod": "Moderatör"}


# Kişinin güncel yetkisini bulur. Ayrılan veya rolü alınan kişi için izin ve devir yapılmaz.
# Çağıran: leave, note, hand_over.
# Kullandığı: core.permissions.staff_level, database.store.Denied.
def colleague(bot, g, uid):
    """Ekipteki kişi."""
    member = g.get_member(uid)
    if not member or member.bot or not staff_level(bot.store, g, member):
        raise Denied("Ekipten bir yetkili seç.")
    return member


# İşlemin kimin izni için yapıldığını bulur. Başkasının iznini yalnızca yönetici ve kurucu değiştirir.
# Çağıran: leave, back.
def subject(bot, g, actor, level, data):
    uid = snowflake(data["user"]) if data.get("user") else actor
    if uid != actor and level == "mod":
        raise Denied("Yalnızca kendi iznini değiştirebilirsin.")
    return uid


# İzni kaydeder. İzin hemen başlıyorsa kişinin üstündeki işler aynı anda sıraya döner.
# Çağıran: act, cogs.staff.
# Kullandığı: subject, colleague, empty, core.audit.audit_event.
async def leave(bot, g, actor, level, data):
    """İzin tarihlerini kaydet."""
    uid, now = subject(bot, g, actor, level, data), int(time.time())
    member = colleague(bot, g, uid)
    start, end = data.get("start"), data.get("end")
    if type(start) is not int or type(end) is not int:
        raise Denied("Başlangıç ve dönüş zamanını seç.")
    start = max(start, now)
    if end < start + 3600 or end > now + LONGEST:
        raise Denied("Dönüş, başlangıçtan en az 1 saat sonra ve en geç 90 gün içinde olmalı.")
    text = parse(g, REASON, data.get("note") or "") or ""
    with bot.store.db as db:
        db.execute(
            "INSERT OR REPLACE INTO staff_leave VALUES(?,?,?,?,?,0)", (g.id, uid, start, end, text)
        )
    await audit_event(
        bot,
        g,
        f"<@{uid}> · <t:{start}:f> – <t:{end}:f>",
        "moderation",
        actor_id=actor,
        title="Yetkili izni",
    )
    if start > now:
        return f"{member.display_name} için izin kaydedildi."
    count = await empty(bot, g, uid, actor)
    return f"{member.display_name} izinde." + (f" {count} iş sıraya döndü." if count else "")


# İzni siler. Kişi yeniden iş devralabilir.
# Çağıran: act, cogs.staff.
# Kullandığı: subject, core.audit.audit_event.
async def back(bot, g, actor, level, data):
    """İzni bitir."""
    uid = subject(bot, g, actor, level, data)
    with bot.store.db as db:
        found = db.execute("DELETE FROM staff_leave WHERE guild=? AND user=?", (g.id, uid))
    if not found.rowcount:
        raise Denied("Kayıtlı izin yok.")
    await audit_event(bot, g, f"<@{uid}>", "moderation", actor_id=actor, title="Yetkili izni bitti")
    return f"{name_of(g, uid)} için izin bitti."


# Kişinin üstündeki bütün işleri sıraya döndürür. Biri başarısız olsa da kalanlar sürer.
# Çağıran: leave, sweep.
# Kullandığı: services.workload.rows, services.workload.drop_owner.
async def empty(bot, g, uid, actor):
    """Sıraya dönen iş sayısı. İzin kaydını da işlenmiş sayar."""
    count = 0
    for work in workload.rows(bot, g, uid, "owner"):
        if work.owner != uid:
            continue
        try:
            await workload.drop_owner(bot, g, actor, work)
            count += 1
        except Denied:
            # İş bu sırada sonuçlanmış olabilir.
            continue
    with bot.store.db as db:
        db.execute("UPDATE staff_leave SET released=1 WHERE guild=? AND user=?", (g.id, uid))
    return count


# Başlama zamanı gelen izinlerde işleri sıraya döndürür. Süresi dolan üstlenmeyi siler ve bildirim
# kartındaki adı kaldırır.
# Çağıran: cogs.automation.Automation.resting.
# Kullandığı: empty, database.staff.drop, services.reports.mark_owner.
async def sweep(bot, g):
    """Başlayan izinleri ve süresi dolan üstlenmeleri işle."""
    from services.reports import mark_owner

    now = int(time.time())
    for kind, ref in bot.store.db.execute(
        "SELECT kind,ref FROM work_claims WHERE guild=? AND created<=?", (g.id, now - staff.HOLD)
    ).fetchall():
        staff.drop(bot.store.db, g.id, kind, ref)
        if kind == "report":
            await mark_owner(bot, g, ref)
    for (uid,) in bot.store.db.execute(
        """SELECT user FROM staff_leave WHERE guild=? AND released=0 AND starts<=? AND ends>?""",
        (g.id, now, now),
    ).fetchall():
        await empty(bot, g, uid, g.me.id)


# Notu kaydeder. Alıcı seçilmezse bütün ekip görür.
# Çağıran: act, hand_over, cogs.staff.
# Kullandığı: colleague, services.panel_fields.parse, database.staff.note.
def note(bot, g, actor, data):
    """Devir notu bırak."""
    target = snowflake(data["target"]) if data.get("target") else None
    if target:
        colleague(bot, g, target)
    staff.note(bot.store.db, g.id, actor, target, parse(g, NOTE, data.get("body")).strip())
    return "Not bırakıldı."


# Notu siler. Yazan, alıcı, yönetici ve kurucu silebilir.
# Çağıran: act, cogs.staff.
def done(bot, g, actor, level, data):
    """Notu tamamlandı say."""
    ident = data.get("id")
    if type(ident) is not int:
        raise Denied("Listeden bir not seç.")
    with bot.store.db as db:
        found = db.execute(
            "DELETE FROM staff_notes WHERE guild=? AND id=? AND (? OR author=? OR target=?)",
            (g.id, ident, level != "mod", actor, actor),
        )
    if not found.rowcount:
        raise Denied("Bu not silinmiş veya sana ait değil.")
    return "Not kaldırıldı."


# Kişinin bütün işlerini seçtiği yetkiliye veya sıraya verir. Alıcının bakamadığı işler sıraya döner.
# Çağıran: act, cogs.staff.
# Kullandığı: colleague, services.workload.rows, services.workload.give, services.workload.release,
# note.
async def hand_over(bot, g, actor, level, data):
    """İşlerimi devret."""
    target = snowflake(data["target"]) if data.get("target") else None
    if target == actor:
        raise Denied("Kendinden başka birini seç.")
    member = colleague(bot, g, target) if target else None
    if target in staff.away(bot.store.db, g.id):
        raise Denied(f"{member.display_name} şu anda izinde. Başka birini seç.")
    body = data.get("body") or ""
    if body:
        parse(g, NOTE, body)
    given = released = 0
    for work in workload.rows(bot, g, actor, level):
        if work.owner != actor:
            continue
        if target:
            try:
                await workload.give(
                    bot, g, actor, level, work.kind, work.ref, target, announce=False
                )
                given += 1
                continue
            except Denied:
                # Alıcı bu işe bakamıyorsa iş sahipsiz kalmaz, sıraya döner.
                pass
        try:
            await workload.release(bot, g, actor, level, work.kind, work.ref)
            released += 1
        except Denied:
            continue
    if not given and not released and not body:
        raise Denied("Üstünde devredilecek iş yok.")
    if body or given:
        note(
            bot, g, actor, {"target": data.get("target"), "body": body or f"{given} iş sana geçti."}
        )
    parts = [f"{given} iş {member.display_name} adlı yetkiliye geçti"] if given else []
    parts += [f"{released} iş sıraya döndü"] if released else []
    return (" · ".join(parts) or "Not bırakıldı") + "."


# Kişinin görebileceği notları yeniden eskiye verir.
# Çağıran: overview, services.panel_home.notices, cogs.staff.
def notes(bot, g, viewer, level):
    """Bana, ekibe veya benim yazdığım notlar."""
    return [
        {
            "id": ident,
            "author": name_of(g, author),
            "mine": author == viewer,
            "target": name_of(g, target) if target else "",
            "body": body,
            "created": created,
            "removable": level != "mod" or viewer in (author, target),
        }
        for ident, author, target, body, created in bot.store.db.execute(
            """SELECT id,author,target,body,created FROM staff_notes WHERE guild=?
            AND (target IS NULL OR target=? OR author=?) ORDER BY id DESC LIMIT 50""",
            (g.id, viewer, viewer),
        )
    ]


# Kayıtlı izinleri başlangıç sırasıyla verir.
# Çağıran: overview, cogs.staff.
def leaves(bot, g, viewer, level):
    """Süren ve yaklaşan izinler."""
    now = int(time.time())
    return [
        {
            "user": str(uid),
            "name": name_of(g, uid),
            "avatar": avatar(g.get_member(uid)),
            "start": start,
            "end": end,
            "note": text,
            "now": start <= now,
            "mine": uid == viewer,
            "editable": level != "mod" or uid == viewer,
        }
        for uid, start, end, text in bot.store.db.execute(
            """SELECT user,starts,ends,note FROM staff_leave
            WHERE guild=? AND ends>? ORDER BY starts""",
            (g.id, now),
        )
    ]


# Talebi üstlenen kişiye göre ortalama ilk yanıt süresini verir. Kayıtlar 30 gün saklanır.
# Çağıran: load.
def replies(db, gid):
    """Kişiden [toplam saniye, talep sayısı] eşlemesi."""
    return {
        uid: (total, count)
        for uid, total, count in db.execute(
            """SELECT handler,sum(first_reply-opened),count(*) FROM (
                SELECT t.handler,s.first_reply,s.opened FROM tickets t
                JOIN hb_support s ON s.channel=t.channel AND s.guild=t.guild WHERE t.guild=?
                UNION ALL
                SELECT h.handler,s.first_reply,s.opened FROM support_history h
                JOIN hb_support s ON s.channel=h.channel AND s.guild=h.guild WHERE h.guild=?)
            WHERE handler IS NOT NULL AND first_reply IS NOT NULL GROUP BY handler""",
            (gid, gid),
        )
    }


# Yönetici ve kurucuya kişi başına iş yükünü, üstte de ekibin özetini hazırlar.
# Çağıran: overview.
# Kullandığı: services.staff_panel.team, services.workload.rows, replies, database.staff.away.
def load(bot, g, viewer, level):
    """Ekip tablosu ve özet kutular."""
    from services.staff_panel import team

    db = bot.store.db
    found, speed, resting = (
        workload.rows(bot, g, viewer, level),
        replies(db, g.id),
        staff.away(db, g.id),
    )
    opened = {}
    for work in found:
        if work.owner and work.kind != "ticket":
            opened[work.owner] = opened.get(work.owner, 0) + 1
    for uid, count in db.execute(
        "SELECT handler,count(*) FROM tickets WHERE guild=? AND handler IS NOT NULL GROUP BY handler",
        (g.id,),
    ):
        opened[uid] = opened.get(uid, 0) + count
    rows = team(bot, g)
    for row in rows:
        uid = int(row["id"])
        total, count = speed.get(uid, (0, 0))
        row |= {
            "open": opened.get(uid, 0),
            "reply": round(total / count) if count else None,
            "away": resting.get(uid),
        }
    total, count = (sum(v[n] for v in speed.values()) for n in (0, 1))
    return {
        "team": rows,
        "stats": {
            "late": sum(w.late for w in found),
            "unclaimed": sum(not w.owner and not w.waiting for w in found),
            "reply": round(total / count) if count else None,
            "away": len(resting),
        },
    }


# Ekip sayfasının verisini hazırlar. Kişi başına iş sayıları moderatöre gönderilmez.
# Çağıran: cogs.dashboard.Dashboard.manage, services.staff_panel.read.
# Kullandığı: leaves, notes, load, services.workload.colleagues.
def overview(bot, g, viewer, level):
    """İzinler, notlar ve yetkiye göre ekip tablosu."""
    return {
        "leaves": leaves(bot, g, viewer, level),
        "notes": notes(bot, g, viewer, level),
        "staff": workload.colleagues(bot, g, viewer),
        "manage": level != "mod",
        "mine": sum(w.owner == viewer for w in workload.rows(bot, g, viewer, level)),
        **(load(bot, g, viewer, level) if level != "mod" else {}),
    }


# Ekip sayfasındaki düğmeleri ilgili işleve yönlendirir.
# Çağıran: cogs.dashboard.Dashboard.manage, services.staff_panel.act.
# Kullandığı: leave, back, note, done, hand_over.
async def act(bot, g, actor, level, data):
    """İzin, not ve devir işlemleri."""
    op = data.get("op")
    if op == "leave":
        return await leave(bot, g, actor, level, data)
    if op == "back":
        return await back(bot, g, actor, level, data)
    if op == "note":
        return note(bot, g, actor, data)
    if op == "done":
        return done(bot, g, actor, level, data)
    if op == "handover":
        return await hand_over(bot, g, actor, level, data)
    raise Denied("Geçersiz işlem.")
