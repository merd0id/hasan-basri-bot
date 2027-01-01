"""Yayın takvimi. Duyuru, etkinlik, tasarım ve çekiliş tarihlerini tek listede birleştirir."""

import time

from database.store import Denied
from services.member_panel import name_of

# Duyurular ile tasarımlar en fazla bu kadar ileriye planlanır.
AHEAD = 30 * 86400
TABLES = {"announce": "announcements", "design": "planned_designs"}


# Planlanan zamanın gelecekte ve otuz gün içinde olduğunu doğrular.
# Çağıran: act, services.designer.act.
# Kullandığı: database.store.Denied.
def moment(value):
    """Yayın zamanı, saniye olarak."""
    now = time.time()
    if type(value) is not int or not now < value <= now + AHEAD:
        raise Denied("Önümüzdeki 30 gün içinde bir zaman seç.")
    return value


# Dört kaynaktaki tarihleri aynı biçime çevirip sıraya koyar. Tarayıcı ay görünümünü ve günün
# listesini bundan çizer.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: services.member_panel.name_of.
def overview(bot, g):
    """Bekleyen yayınlar, etkinlikler ve çekiliş bitişleri."""
    db, items = bot.store.db, []

    # Kanalın adını verir, silinmişse bunu yazar.
    # Çağıran: overview.
    def room(cid):
        channel = g.get_channel(cid)
        return channel.name if channel else "silinmiş kanal"

    for number, cid, due, body, starts in db.execute(
        """SELECT id,channel,due,body,starts FROM announcements
        LEFT JOIN event_starts ON announcement=id WHERE guild=? AND owner=?""",
        (g.id, g.owner_id),
    ):
        items.append(
            {
                "kind": "announce",
                "id": number,
                "at": due,
                "title": body,
                "room": room(cid),
                "starts": starts,
                "editable": True,
            }
        )
    for number, cid, due, name in db.execute(
        "SELECT id,channel,due,name FROM planned_designs WHERE guild=? AND owner=?",
        (g.id, g.owner_id),
    ):
        items.append(
            {
                "kind": "design",
                "id": number,
                "at": due,
                "title": name,
                "room": room(cid),
                "editable": True,
            }
        )
    for message, cid, due, prize in db.execute(
        "SELECT message,channel,deadline,prize FROM giveaways WHERE guild=? AND result IS NULL",
        (g.id,),
    ):
        items.append(
            {
                "kind": "draw",
                "id": str(message),
                "at": due or int(time.time()),
                "title": prize,
                "room": room(cid),
                "url": f"https://discord.com/channels/{g.id}/{cid}/{message}",
            }
        )
    for event in getattr(g, "scheduled_events", []):
        items.append(
            {
                "kind": "event",
                "id": str(event.id),
                "at": int(event.start_time.timestamp()),
                "title": event.name,
                "room": getattr(getattr(event, "channel", None), "name", "") or "",
                "by": name_of(g, getattr(event, "creator_id", None)),
                "url": event.url,
            }
        )
    return {"items": sorted(items, key=lambda i: i["at"]), "until": int(time.time()) + AHEAD}


# Planlı duyuruyu veya tasarımı iptal eder ya da başka zamana alır. Çekiliş ve Discord etkinliği
# kendi sayfalarından yönetildiği için burada kabul edilmez.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: database.store.Denied, moment.
async def act(bot, g, actor, data):
    """Bekleyen yayını iptal et veya ertele."""
    db, table, number = bot.store.db, TABLES.get(str(data.get("kind"))), data.get("id")
    if not table or type(number) is not int or data.get("op") not in ("cancel", "move"):
        raise Denied("Geçersiz işlem.")
    where = f"{table} WHERE id=? AND guild=? AND owner=?"
    key = (number, g.id, g.owner_id)
    due = moment(data.get("due")) if data["op"] == "move" else None
    with db:
        row = db.execute(f"SELECT due FROM {where}", key).fetchone()
        if not row:
            raise Denied("Bu yayın gönderilmiş veya iptal edilmiş. Takvimi yenile.")
        if due is None:
            db.execute(f"DELETE FROM {where}", key)
            return "Yayın iptal edildi."
        db.execute(f"UPDATE {table} SET due=? WHERE id=?", (due, number))
        if table == "announcements":
            # Etkinliğin başlangıcı da yayınla aynı süre kayar.
            db.execute(
                "UPDATE event_starts SET starts=starts+? WHERE announcement=?",
                (due - row[0], number),
            )
    return "Yayın zamanı değişti."
