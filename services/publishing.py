"""Panel yayınları yalnızca kurucunun seçtiği sunucu ve kanala gider."""

import json
import time

import discord
from aiohttp import web

from core.audit import audit_event


def destinations(g):
    """Yayın yapılabilecek metin kanallarını seç."""
    return [
        ch
        for ch in getattr(g, "text_channels", [])
        if ch.permissions_for(g.me).send_messages and ch.permissions_for(g.me).view_channel
    ]


def drafts(store, g):
    """Kayıtlı duyuruları listele."""
    raw = store.get(g.id, "greet")
    return {
        "channels": [[str(c.id), c.name] for c in destinations(g)],
        "welcome": json.loads(raw)[1] if raw else "",
        "announcements": [
            [n, str(cid), due, text]
            for n, cid, due, text in store.db.execute(
                "SELECT id,channel,due,body FROM announcements WHERE guild=? AND owner=? ORDER BY due",
                (g.id, g.owner_id),
            )
        ],
    }


def schedule(store, g, action, data):
    """Duyuruyu yayın zamanı ile kaydet."""
    db = store.db
    if action == "cancel":
        with db:
            if (
                type(data.get("id")) is not int
                or not db.execute(
                    "DELETE FROM announcements WHERE id=? AND guild=? AND owner=?",
                    (data["id"], g.id, g.owner_id),
                ).rowcount
            ):
                raise web.HTTPBadRequest()
        return
    body = data.get("body")
    if not isinstance(body, str) or not body.strip() or len(body) > 300:
        raise web.HTTPBadRequest()
    if action == "welcome":
        raw = store.get(g.id, "greet")
        if not raw:
            raise web.HTTPBadRequest()
        cid, _, dm = json.loads(raw)
        store.put(g.id, "greet", json.dumps([cid, body.strip(), dm]))
        return
    channel = next((c for c in destinations(g) if str(c.id) == data.get("channel")), None)
    due = data.get("due")
    if not channel or type(due) is not int or not time.time() < due <= time.time() + 30 * 86400:
        raise web.HTTPBadRequest()
    with db:
        if (
            db.execute("SELECT count(*) FROM announcements WHERE guild=?", (g.id,)).fetchone()[0]
            >= 20
        ):
            raise web.HTTPBadRequest()
        db.execute(
            "INSERT INTO announcements(guild,owner,channel,due,body) VALUES(?,?,?,?,?)",
            (g.id, g.owner_id, channel.id, due, body.strip()),
        )


async def publish_due(bot, g):
    """Süresi gelen duyuruları hedef kanala ilet."""
    db = bot.store.db
    # Aynı duyuruyu iki kez göndermemek için işlenmeden önce kuyruktan al.
    with db:
        row = db.execute(
            "DELETE FROM announcements WHERE id=(SELECT id FROM announcements WHERE guild=? AND due<=unixepoch() ORDER BY due LIMIT 1) RETURNING owner,channel,body,due",
            (g.id,),
        ).fetchone()
    if not row:
        return
    owner, cid, body, due = row
    channel = g.get_channel(cid)
    status = "Gönderilemedi"
    if owner == g.owner_id and channel in destinations(g) and time.time() - due < 3600:
        try:
            await channel.send(
                body, allowed_mentions=discord.AllowedMentions.none(), suppress_embeds=True
            )
            status = "Gönderildi"
        except discord.HTTPException:
            pass
    await audit_event(bot, g, f"Planlı duyuru · <#{cid}> · {status}", "bot", actor_id=owner)
