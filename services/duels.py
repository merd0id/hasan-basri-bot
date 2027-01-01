"""Üyeler arası Basri Coin düellosunun para ve sonuç kuralları.

Teklif açılınca meydan okuyanın bahsi ayrılır. Kabul, ret ve süre aşımı aynı satırı siler, bu yüzden
bahis yalnızca bir kez sonuçlanır.
"""

import secrets

from database.release import credit, finish_game, record
from database.store import Denied
from services.games import limits

WAIT = 300


# Oyuncunun molasını, bahis sınırını ve günlük kayıp sınırını denetler. Casino masasındaki sınırlar
# düelloda da geçerlidir.
# Çağıran: propose, accept.
# Kullandığı: services.games.limits, database.store.Denied.
def check(db, gid, uid, stake, own=True):
    """Oyuncu bu bahse giremiyorsa reddet. own=False rakibin ayarını açıklamaz."""
    paused = db.execute(
        "SELECT 1 FROM hb_pause WHERE guild=? AND user=? AND until>unixepoch()", (gid, uid)
    ).fetchone()
    cap, budget, _, _, lost = limits(db, gid, uid)
    if paused or stake > cap or budget is not None and lost + stake > budget:
        raise Denied(
            "Oyun molan, bahis veya günlük kayıp sınırın bu düelloya izin vermiyor."
            if own
            else "Karşı taraf şu anda bu düelloya giremiyor."
        )


# Bahsi cüzdandan ayırır ve hareketi yazar. Transaction çağırandadır.
# Çağıran: propose, accept.
# Kullandığı: database.release.record, database.store.Denied.
def hold(db, gid, uid, stake):
    """Bahsi cüzdandan düş."""
    if not db.execute(
        "UPDATE wallet SET balance=balance-? WHERE guild=? AND user=? AND balance>=?",
        (stake, gid, uid, stake),
    ).rowcount:
        raise Denied(f"Bu düello için cüzdanında {stake} Basri Coin olmalı.")
    record(db, gid, uid, -stake, "Düello")


# Teklifi açar ve meydan okuyanın bahsini ayırır. Kişi başına tek açık teklif vardır.
# Çağıran: cogs.duel.challenge.
# Kullandığı: check, hold, database.store.Denied.
def propose(db, gid, channel, host, rival, stake):
    """Düello numarasını döndür."""
    if type(stake) is not int or not 1 <= stake <= 100000:
        raise Denied("Bahis 1–100.000 Basri Coin arasında olmalı.")
    if host == rival:
        raise Denied("Başka bir üye seç.")
    with db:
        if db.execute("SELECT 1 FROM duels WHERE guild=? AND host=?", (gid, host)).fetchone():
            raise Denied("Açık bir düello teklifin var. Önce onu iptal et veya bitmesini bekle.")
        check(db, gid, host, stake)
        hold(db, gid, host, stake)
        return db.execute(
            """INSERT INTO duels(guild,channel,host,rival,stake,expires)
            VALUES(?,?,?,?,?,unixepoch()+?)""",
            (gid, channel, host, rival, stake, WAIT),
        ).lastrowid


# Kabul edilen düelloyu tek işlemde sonuçlandırır. Herhangi bir denetim geçmezse hiçbir tarafın
# parası değişmez ve teklif açık kalır.
# Çağıran: cogs.duel.DuelButton.callback.
# Kullandığı: check, hold, database.release.credit, database.release.finish_game,
# database.store.Denied.
def accept(db, gid, key, uid):
    """(meydan okuyan, rakip, bahis, zarları, zarları, kazanan) döndür."""
    with db:
        row = db.execute(
            "SELECT host,rival,stake FROM duels WHERE id=? AND guild=? AND expires>unixepoch()",
            (key, gid),
        ).fetchone()
        if not row:
            raise Denied("Bu düello teklifi sona erdi.")
        host, rival, stake = row
        if uid != rival:
            raise Denied("Bu teklif sana yapılmadı.")
        check(db, gid, rival, stake)
        check(db, gid, host, stake, own=False)
        hold(db, gid, rival, stake)
        first = second = (0, 0)
        while sum(first) == sum(second):
            first, second = (tuple(secrets.randbelow(6) + 1 for _ in "12") for _ in "12")
        winner = host if sum(first) > sum(second) else rival
        credit(db, gid, winner, 2 * stake, "Düello kazancı")
        for player in (host, rival):
            finish_game(db, gid, player, "düello", stake, stake if player == winner else -stake)
        db.execute("DELETE FROM duels WHERE id=?", (key,))
    return host, rival, stake, first, second, winner


# Teklifi kapatır ve ayrılan bahsi geri verir. Silinen satır ikinci iadeyi önler.
# Çağıran: cogs.duel.DuelButton.callback, cogs.duel.challenge.
# Kullandığı: database.release.credit, database.store.Denied.
def cancel(db, gid, key, uid):
    """Teklifi taraflardan biri kapatır."""
    with db:
        row = db.execute(
            "DELETE FROM duels WHERE id=? AND guild=? AND ? IN (host,rival) RETURNING host,stake",
            (key, gid, uid),
        ).fetchone()
        if not row:
            raise Denied("Bu düello senin değil veya sona erdi.")
        credit(db, gid, row[0], row[1], "Düello iadesi")
    return row


# Süresi dolan teklifleri kapatıp bahisleri geri verir. Bot kapalıyken dolanlar da ilk turda döner.
# Çağıran: cogs.duel.refund.
# Kullandığı: database.release.credit.
def expire(db, gid):
    """Kapatılan tekliflerin kanal ve mesajlarını döndür."""
    with db:
        rows = db.execute(
            """DELETE FROM duels WHERE guild=? AND expires<=unixepoch()
            RETURNING channel,message,host,stake""",
            (gid,),
        ).fetchall()
        for _, _, host, stake in rows:
            credit(db, gid, host, stake, "Düello iadesi")
    return rows
