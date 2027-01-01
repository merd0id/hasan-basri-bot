"""Log kayıtlarında sunucu tarafı arama. Son yedi günün tamamını sayfa sayfa verir."""

import json
import time

from core.audit import ROUTES
from core.log_cache import masked
from core.panel_actor import plain
from database.logbook import WEEK, fold
from database.store import Denied
from services.case_panel import matching, phrase, span
from services.member_panel import name_of

LIMIT = 100
# Metni aranan söze uyan kartlar. Mesaj önbelleği bir kez taranır, sonuç kartlarla eşleştirilir.
# Her kart için ayrı tarama yapılsa yüz bin mesajlık önbellekte bot dakikalarca yanıt vermezdi.
MATCHED = """WITH hits AS MATERIALIZED (SELECT source,original,min(created) AS at FROM log_body
    WHERE guild=? AND instr(hb_fold(body),?)>0 GROUP BY source,original)
    SELECT d.message FROM log_detail d JOIN audit_index x ON x.message=d.message AND x.guild=d.guild
    JOIN hits h ON h.source=d.source AND h.original=d.original
    WHERE d.guild=? AND h.at<=x.created
    UNION SELECT m.message FROM log_merged m JOIN log_detail d ON d.message=m.message
    JOIN hits h ON h.source=d.source AND h.original=m.original
    WHERE m.guild=? AND h.at<=m.created"""
SNIPPET = 300
# Karta bağlı mesaj sürümleri. Tek kartta birleşen silmeler log_merged üzerinden bulunur.
# Kart atıldıktan sonra yazılan sürüm o karta ait sayılmaz.
BODIES = """SELECT b.body,b.seq FROM log_body b INDEXED BY body_lookup WHERE b.guild=a.guild AND b.source=d.source
    AND b.original=d.original AND b.created<=a.created
    UNION ALL SELECT b.body,b.seq FROM log_merged m CROSS JOIN log_body b INDEXED BY body_lookup ON b.guild=m.guild
    AND b.source=d.source AND b.original=m.original AND b.created<=m.created
    WHERE m.message=a.message AND m.guild=a.guild"""


# Arama eşleşmeleri arasından karta ait mesaj metnini seçer. Aranan söz geçiyorsa o sürümü, yoksa
# en yenisini verir ve parola benzeri değerleri gizler.
# Çağıran: listing.
# Kullandığı: core.log_cache.masked, core.panel_actor.plain.
def snippet(db, g, message, query):
    """Kartta adı geçen mesajın kısa metni. Önbellek kapalıysa boş kalır."""
    row = db.execute(
        f"""SELECT (SELECT body FROM ({BODIES}) ORDER BY instr(hb_fold(body),?)>0 DESC,seq DESC
        LIMIT 1) FROM audit_index a JOIN log_detail d ON d.message=a.message
        WHERE a.guild=? AND a.message=?""",
        (query, g.id, message),
    ).fetchone()
    return plain(g, masked(row[0]))[:SNIPPET] if row and row[0] else ""


# Metni başlıkta, kurucu notunda, kişilerde ve saklanan mesajlarda arar. Mesaj metinleri yalnızca
# log metni açıkken bulunur, çünkü ayar kapanınca önbellek silinir.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: services.case_panel.phrase, services.case_panel.span, services.case_panel.matching,
# snippet, services.member_panel.name_of ve 2 yer daha.
def listing(bot, g, data):
    """Süzülen log kayıtlarının bir sayfası."""
    db, kind, state = bot.store.db, data.get("kind") or "", data.get("state") or ""
    if kind and kind not in ROUTES or state not in ("", "open", "done"):
        raise Denied("Log süzgecini kontrol et.")
    query, (start, end, page) = phrase(data), span(data)
    clauses = ["a.created>=?", "a.created<?"]
    args = [max(start, int(time.time()) - WEEK), end]
    if kind:
        clauses.append("a.kind=?")
        args.append(kind)
    if state:
        clauses.append("r.note IS " + ("NULL" if state == "open" else "NOT NULL"))
    needle = fold(query)
    if query:
        people = json.dumps(sorted(matching(g, query)))
        clauses.append(
            f"""(instr(hb_fold(coalesce(d.title,'')),?)>0 OR instr(hb_fold(coalesce(r.note,'')),?)>0
            OR a.actor IN (SELECT value FROM json_each(?))
            OR d.subject IN (SELECT value FROM json_each(?)) OR CAST(a.message AS TEXT)=?
            OR (a.kind='message' AND a.message IN ({MATCHED})))"""
        )
        args += [needle, needle, people, people, query, g.id, needle, g.id, g.id]
    tables = """ FROM audit_index a LEFT JOIN log_detail d ON d.guild=a.guild AND d.message=a.message
        LEFT JOIN hb_reviews r ON r.guild=a.guild AND r.message=a.message
        WHERE a.guild=? AND """ + " AND ".join(clauses)
    bound = (g.id, *args)
    total = db.execute("SELECT count(*)" + tables, bound).fetchone()[0]
    rows = db.execute(
        "SELECT a.created,a.kind,a.actor,a.channel,a.message,d.title,d.subject,r.note,d.source"
        + tables
        + " ORDER BY a.created DESC,a.message DESC LIMIT ? OFFSET ?",
        (*bound, LIMIT, page * LIMIT),
    ).fetchall()
    return {
        "rows": [
            {
                "id": str(mid),
                "at": at,
                "kind": ROUTES[route][1] if route in ROUTES else route,
                "title": title or "",
                "actor": [str(actor), name_of(g, actor)] if actor else None,
                "subject": [str(subject), name_of(g, subject)] if subject else None,
                "room": getattr(g.get_channel(source), "name", "") if source else "",
                "url": f"https://discord.com/channels/{g.id}/{cid}/{mid}",
                "note": note or "",
                "text": snippet(db, g, mid, needle) if route == "message" else "",
            }
            for at, route, actor, cid, mid, title, subject, note, source in rows
        ],
        "total": total,
        "size": LIMIT,
        "kinds": [[key, value[1]] for key, value in ROUTES.items()],
        "texts": bot.store.get(g.id, "log_preview") == "1",
    }
