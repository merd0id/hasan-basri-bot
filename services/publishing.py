"""Panel yayınları yalnızca kurucunun seçtiği sunucu ve kanala gider."""

import json
import time

import discord
from aiohttp import web

from core.audit import audit_event
from core.theme import ACCENT


# Botun görebildiği ve yazabildiği metin kanallarını seçer. Zamanı gelen duyuru da göndermeden önce
# aynı listeyi yeniden denetler.
# Çağıran: drafts, schedule, publish_due, services.welcome_center.validate.
def destinations(g):
    """Yayın yapılabilecek metin kanallarını seç."""
    return [
        ch
        for ch in getattr(g, "text_channels", [])
        if ch.permissions_for(g.me).send_messages and ch.permissions_for(g.me).view_channel
    ]


# Yayın sayfasındaki kanalları, karşılama metnini ve bekleyen duyuruları hazırlar. Yalnızca şimdiki
# kurucunun duyurularını gösterir.
# Çağıran: cogs.dashboard.Dashboard.snapshot.
# Kullandığı: destinations.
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


# Duyuru ekleme, iptal etme ve eski karşılama metnini değiştirme isteklerini doğrular. Tekrarlı
# duyuruyu her hafta için ayrı satıra böler.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: destinations.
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
    repeat = data.get("repeat", 1)
    lead = data.get("lead", 0)
    if (
        type(repeat) is not int
        or repeat not in range(1, 5)
        or type(lead) is not int
        or lead not in (0, 15, 60, 1440)
        or due + (repeat - 1) * 604800 > time.time() + 30 * 86400
    ):
        raise web.HTTPBadRequest()
    with db:
        if (
            db.execute("SELECT count(*) FROM announcements WHERE guild=?", (g.id,)).fetchone()[0]
            + repeat
            > 20
        ):
            raise web.HTTPBadRequest()
        for n in range(repeat):
            when = due + n * 604800
            ident = db.execute(
                "INSERT INTO announcements(guild,owner,channel,due,body) VALUES(?,?,?,?,?)",
                (g.id, g.owner_id, channel.id, when, body.strip()),
            ).lastrowid
            if lead:
                db.execute("INSERT INTO event_starts VALUES(?,?)", (ident, when + lead * 60))


# Düz duyuruyu veya etkinlik kartını gönderim seçeneklerine çevirir. Önizleme ile gerçek gönderim
# aynı sonucu kullanır.
# Çağıran: services.previews.announce, publish_due.
# Kullandığı: cogs.board.Ballot.
def announcement(body, starts=None):
    """Planlı duyurunun gönderilecek hali. starts verilirse katılım düğmeli kart olur."""
    if not starts:
        return {"content": body}
    from datetime import UTC, datetime

    from cogs.board import Ballot

    embed = discord.Embed(
        title="📅  Etkinlik",
        description=body + f"\n\nBaşlangıç · <t:{starts}:F> · <t:{starts}:R>",
        timestamp=datetime.fromtimestamp(starts, UTC),
        color=ACCENT,
    )
    return {"embed": embed, "view": Ballot(True)}


# Zamanı gelen ilk duyuruyu kuyruktan alıp gönderir ve sonucu loglar. Bir saatten fazla gecikmişse
# eski haberi yayımlamaz.
# Çağıran: cogs.automation.Automation.announce.
# Kullandığı: destinations, announcement, core.audit.audit_event.
async def publish_due(bot, g):
    """Süresi gelen duyuruları hedef kanala ilet."""
    db = bot.store.db
    # Aynı duyuruyu iki kez göndermemek için işlenmeden önce kuyruktan al.
    with db:
        row = db.execute(
            "SELECT id,owner,channel,body,due,starts FROM announcements LEFT JOIN event_starts ON announcement=id WHERE guild=? AND due<=unixepoch() ORDER BY due,id LIMIT 1",
            (g.id,),
        ).fetchone()
        if row and not db.execute("DELETE FROM announcements WHERE id=?", (row[0],)).rowcount:
            return
    if not row:
        return
    _, owner, cid, body, due, starts = row
    channel = g.get_channel(cid)
    status = "Gönderilemedi"
    if owner == g.owner_id and channel in destinations(g) and time.time() - due < 3600:
        try:
            if starts:
                if starts > time.time():
                    await channel.send(
                        **announcement(body, starts),
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                    status = "Etkinlik gönderildi"
                else:
                    status = "Etkinlik süresi geçti"
            else:
                await channel.send(
                    **announcement(body),
                    allowed_mentions=discord.AllowedMentions.none(),
                    suppress_embeds=True,
                )
                status = "Gönderildi"
        except discord.HTTPException:
            pass
    await audit_event(bot, g, f"Planlı duyuru · <#{cid}> · {status}", "bot", actor_id=owner)
