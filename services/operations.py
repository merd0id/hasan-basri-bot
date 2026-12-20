"""Kurucu panelinin sunucuya bağlı özetleri ve sınırlı ayarları."""

import json
import time

from database.logbook import cleanup
from database.store import Denied

STYLE = ("Resmî", "Samimi", "Eğlenceli")
DEFAULTS = {"casino_cap": 100000, "log_days": 7, "tone": "Resmî", "security_dm": 0}


def settings(store, gid):
    return {k: type(v)(store.get(gid, k, v)) for k, v in DEFAULTS.items()}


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


def differences(store, g):
    snapshot = json.loads(store.get(g.id, "ops_channels", "{}"))
    return [
        [str(c.id), c.name, snapshot[str(c.id)]]
        for c in getattr(g, "channels", [])
        if str(c.id) in snapshot and c.name != snapshot[str(c.id)]
    ]


def summary(store, g):
    db = store.db
    gid = g.id

    def rows(sql):
        return db.execute(sql, (gid,)).fetchall()

    def label(uid):
        user = g.get_member(uid) if uid else None
        return user.display_name if user else str(uid or "Atanmadı")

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
        "changed": differences(store, g),
        "options": settings(store, gid),
        "previous": json.loads(store.get(gid, "ops_before", "null")),
        "games": games,
        "tickets": tickets,
        "cases": cases,
        "cache": [count, total],
        "wallet": [*cash, vault],
        "replies": replies,
        "failures": rows(
            "SELECT kind,status,count(*) FROM hb_failures WHERE guild=? GROUP BY kind,status"
        ),
        "at": int(time.time()),
    }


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
