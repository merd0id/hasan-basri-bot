"""Ceza merkezi. Bütün üye işlemlerini süzer, bekleyen içerik incelemelerini ve itirazları verir."""

import json
import time

from core.panel_actor import plain
from core.permissions import staff_level
from database import staff
from database.logbook import fold
from database.store import Denied
from services.member_panel import avatar, name_of
from services.moderation import ACTION_LABELS, STATUS_LABELS
from services.panel_fields import snowflake

LIMIT = 50
WAITING = 30
# "Cezalar" süzgecinin kapsadığı işlemler. Kalan türler tek tek seçilebilir.
PUNISH = ("warn", "timeout", "kick", "ban", "content")
KINDS = {
    "": ("Tüm işlemler", ()),
    "punish": ("Yalnızca cezalar", PUNISH),
    **{key: (ACTION_LABELS[key], (key,)) for key in PUNISH},
    "note": (ACTION_LABELS["note"], ("note",)),
    "lifted": ("Kaldırılan cezalar", ("untimeout", "unban", "revoke")),
    "member": ("Kayıt kararları", ("approve", "decline")),
}
SELECT = """SELECT c.id,c.actor,c.target,c.action,c.reason,c.created,c.status,
    r.channel,r.message,coalesce(r.appealed,0) FROM cases c
    LEFT JOIN content_reviews r ON r.case_id=c.id WHERE c.guild=?"""
OPEN = "c.action='content' AND (c.status='pending' OR (r.appealed=1 AND c.status='completed'))"


# Arama metnine uyan üyelerin kimliklerini verir. Ayrılan kişi adıyla bulunamayacağı için sayı
# yazılınca kimliğin kendisi de eklenir.
# Çağıran: listing, services.log_search.listing.
# Kullandığı: database.logbook.fold.
def matching(g, query):
    """Ada, kullanıcı adına veya kimliğe uyan kişiler."""
    query = fold(query.strip().lstrip("@"))
    found = {
        m.id
        for m in g.members
        if query
        in fold(f"{m.display_name} {m.name} {getattr(m, 'global_name', None) or ''} {m.id}")
    }
    if query.isascii() and query.isdecimal() and len(query) <= 19 and int(query) < 2**63:
        found.add(int(query))
    return found


# Tarih aralığını ve sayfa numarasını sınırlar içinde okur. Tarayıcı günün başını ve bitişini
# saniye olarak gönderir.
# Çağıran: listing, services.log_search.listing.
# Kullandığı: database.store.Denied.
def span(data):
    """İstekteki başlangıç, bitiş ve sayfa."""
    start, end, page = data.get("start") or 0, data.get("end") or 2**40, data.get("page", 0)
    if (
        any(type(n) is not int or not 0 <= n <= 2**40 for n in (start, end))
        or type(page) is not int
        or not 0 <= page <= 10000
    ):
        raise Denied("Tarih aralığını kontrol et.")
    return start, end, page


# Arama metnini doğrular. Aynı sınır ceza, log ve üye aramasında geçerlidir.
# Çağıran: listing, services.log_search.listing.
# Kullandığı: database.store.Denied.
def phrase(data, key="q"):
    """İstekteki arama metni."""
    value = data.get(key) or ""
    if not isinstance(value, str) or len(value) > 64:
        raise Denied("Aramayı kontrol et.")
    return value.strip()


# Veritabanı satırını adlar ve verilebilecek kararlarla tarayıcı biçimine çevirir. Uyarı silme ve
# inceleme düğmeleri yalnızca sunucunun da kabul edeceği kayıtlarda açılır.
# Çağıran: listing.
# Kullandığı: services.member_panel.name_of, services.member_panel.avatar, core.panel_actor.plain,
# core.permissions.staff_level.
def view(bot, g, row, viewer, can, owners=None):
    """Tek vakanın panelde gösterilen hali."""
    number, actor, target, action, reason, created, status, channel, message, appealed = row
    member = g.get_member(target)
    owner = viewer == g.owner_id
    guarded = owner or not member or staff_level(bot.store, g, member) is None
    decisions = []
    if action == "content" and "review" in can and target != viewer:
        if status == "pending":
            decisions = ["doğrula", "iptal"]
        elif status == "completed":
            decisions = ["itirazı-reddet", "iptal"] if appealed == 1 else ["iptal"]
    return {
        "id": number,
        "actor": name_of(g, actor),
        "actorId": str(actor),
        "target": str(target),
        "name": name_of(g, target),
        "avatar": avatar(member) if member else "",
        "kind": action,
        "action": ACTION_LABELS.get(action, action),
        "reason": plain(g, reason),
        "created": int(created),
        "status": STATUS_LABELS.get(status, "Sonuç belirsiz"),
        "appealed": appealed == 1 and status in ("pending", "completed"),
        "url": f"https://discord.com/channels/{g.id}/{channel}/{message}" if message else "",
        "revoke": action == "warn" and status == "completed" and guarded and "revoke" in can,
        "decisions": decisions,
        "claimed": name_of(g, owners[number]) if owners and number in owners else "",
    }


# Vakaları üye, yetkili, tür, durum ve tarihe göre süzer. own verilirse yalnızca o yetkilinin
# işlemleri döner, istekteki yetkili seçimi dikkate alınmaz.
# Çağıran: cogs.dashboard.Dashboard.manage, services.staff_panel.read.
# Kullandığı: phrase, span, matching, view, services.panel_fields.snowflake,
# database.store.Denied ve 1 yer daha.
def listing(bot, g, viewer, data, can, own=None):
    """Ceza listesinin bir sayfası ile bekleyen incelemeler."""
    db, kind, query = bot.store.db, data.get("kind") or "", phrase(data)
    if not isinstance(kind, str) or kind not in KINDS:
        raise Denied("İşlem türünü kontrol et.")
    start, end, page = span(data)
    who = own or (snowflake(data["who"]) if data.get("who") else None)
    clauses, args = ["c.created>=?", "c.created<?"], [start, end]
    if KINDS[kind][1]:
        clauses.append("c.action IN (SELECT value FROM json_each(?))")
        args.append(json.dumps(KINDS[kind][1]))
    if who:
        clauses.append("c.actor=?")
        args.append(who)
    if query:
        clauses.append(
            "(c.target IN (SELECT value FROM json_each(?)) OR instr(hb_fold(c.reason),?)>0 OR '#'||c.id=?)"
        )
        args += [json.dumps(sorted(matching(g, query))), fold(query), query]
    where = " AND " + " AND ".join(clauses)
    total = db.execute("SELECT count(*) FROM cases c WHERE c.guild=?" + where, (g.id, *args))
    rows = db.execute(
        f"{SELECT}{where} ORDER BY c.id DESC LIMIT ? OFFSET ?",
        (g.id, *args, LIMIT, page * LIMIT),
    ).fetchall()
    result = {
        "rows": [view(bot, g, row, viewer, can) for row in rows],
        "total": total.fetchone()[0],
        "size": LIMIT,
        "own": bool(own),
    }
    if page:
        return result
    waiting = []
    if "review" in can:
        # Kişi kendi kaydına karar veremez, o yüzden bekleyenler arasında görmez.
        waiting = db.execute(
            f"{SELECT} AND {OPEN} AND c.target!=? ORDER BY r.appealed DESC,c.id LIMIT ?",
            (g.id, viewer, WAITING),
        ).fetchall()
    actors, owners = [], staff.claims(db, g.id, "case")
    if not own:
        actors = [
            [str(uid), name_of(g, uid)]
            for (uid,) in db.execute(
                "SELECT actor FROM cases WHERE guild=? GROUP BY actor ORDER BY count(*) DESC LIMIT 100",
                (g.id,),
            )
        ]
    return result | {
        "waiting": [view(bot, g, row, viewer, can, owners) for row in waiting],
        "actors": actors,
        "kinds": [[key, label] for key, (label, _) in KINDS.items()],
        "now": int(time.time()),
    }


# İnceleme veya itiraz bekleyen kayıtları sayar. Menüdeki rozet ve zil bildirimi bunu kullanır.
# Çağıran: services.live_panel.counts, services.staff_panel.live, services.panel_home.attention.
def pending(db, gid, viewer=0):
    """Bekleyen inceleme sayısı ve en eskisinin zamanı. Bakan kişinin kendi kaydı sayılmaz."""
    count, oldest = db.execute(
        f"""SELECT count(*),min(c.created) FROM cases c JOIN content_reviews r ON r.case_id=c.id
        WHERE c.guild=? AND {OPEN} AND c.target!=?""",
        (gid, viewer),
    ).fetchone()
    return count, int(oldest) if oldest else None
