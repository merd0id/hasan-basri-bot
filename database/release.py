"""v1 additions. All wallet mutations share one audited SQLite transaction."""

import json
import secrets

from database import report_store, staff, systems
from database.store import Denied


# Biten eli hem günlük sınır tablosuna hem oyuncunun geçmişine yazar. Cüzdan güncellemesiyle aynı
# işlemde çağrılır, geçmişte yalnızca son on el kalır.
# Çağıran: expire_games, services.games.play.
def finish_game(db, gid, uid, kind, stake, net, stamp=None):
    """Cüzdan işlemiyle aynı transaction içinde son on sonucu tut."""
    db.execute(
        "INSERT INTO hb_rounds VALUES(?,?,?,?,?,COALESCE(?,unixepoch()))",
        (gid, uid, kind, stake, net, stamp),
    )
    db.execute(
        "INSERT INTO casino_history VALUES(NULL,?,?,?,?,?,COALESCE(?,unixepoch()),?)",
        (gid, uid, kind, stake, net, stamp, int(stamp is not None)),
    )
    db.execute(
        """DELETE FROM casino_history WHERE guild=? AND user=? AND id <=
        (SELECT id FROM casino_history WHERE guild=? AND user=? ORDER BY id DESC LIMIT 1 OFFSET 10)""",
        (gid, uid, gid, uid),
    )


# Süresi dolan yarım elleri siler ve bahsi kayıp sayar. Yeni el açılmadan önce ve düzenli bakımda
# çalışır.
# Çağıran: prune, services.games.play.
# Kullandığı: finish_game.
def expire_games(db):
    # Bahis el açılırken düşüldü. Süre dolunca yalnızca istatistiği tamamla.
    for gid, uid, raw, end in db.execute(
        "DELETE FROM games WHERE expires<=unixepoch() RETURNING guild,user,state,expires"
    ).fetchall():
        state = json.loads(raw)
        if state.get("kind") in ("blackjack", "poker"):
            db.execute("UPDATE wallet SET played=played+1 WHERE guild=? AND user=?", (gid, uid))
            finish_game(db, gid, uid, state["kind"], state["stake"], -state["stake"], end)


# Casino geçmişi, cüzdan hareketleri, envanter ve çekiliş arşivi tablolarını ekler. Eski veritabanı
# bu adımla veri kaybetmeden güncel şemaya gelir.
# Çağıran: database.modules.install.
def migrate(db):
    """Sürümle eklenen tablo ve indeksleri hazırla."""
    db.executescript("""
    CREATE TABLE IF NOT EXISTS casino_history(
      id INTEGER PRIMARY KEY, guild INTEGER,user INTEGER,kind TEXT,stake INTEGER,net INTEGER,stamp INTEGER,expired INTEGER);
    CREATE INDEX IF NOT EXISTS casino_players ON casino_history(guild,user,id);
    CREATE TABLE IF NOT EXISTS ledger(
        id INTEGER PRIMARY KEY, guild INTEGER, user INTEGER, delta INTEGER,
        total INTEGER, reason TEXT, created INTEGER DEFAULT (unixepoch()));
    CREATE INDEX IF NOT EXISTS ledger_user ON ledger(guild,user,id);
    CREATE TABLE IF NOT EXISTS inventory(
        guild INTEGER,user INTEGER,item TEXT,PRIMARY KEY(guild,user,item));
    CREATE TABLE IF NOT EXISTS draw_archive(
        guild INTEGER,message INTEGER PRIMARY KEY,channel INTEGER,prize TEXT,
        winners TEXT,participants TEXT,created INTEGER DEFAULT (unixepoch()));
    CREATE TABLE IF NOT EXISTS support_history(
        guild INTEGER,channel INTEGER PRIMARY KEY,user INTEGER,handler INTEGER,
        category TEXT,closed INTEGER,rating INTEGER);
    CREATE INDEX IF NOT EXISTS games_expiry ON games(expires);
    CREATE INDEX IF NOT EXISTS ticket_deadline ON tickets(deadline);
    CREATE INDEX IF NOT EXISTS draw_deadline ON giveaways(deadline);
    CREATE INDEX IF NOT EXISTS role_expiry ON timed_roles(guild,expires);
    INSERT INTO module_versions VALUES('community',2)
    ON CONFLICT(name) DO UPDATE SET version=MAX(version,2);
    """)


# Cüzdanın son bakiyesiyle birlikte bir hareket satırı ekler. Üye geçmiş ekranında paranın nereden
# geldiğini bununla görür.
# Çağıran: database.community.bank, database.community.gift, database.modules.balance,
# database.modules.transfer ve 5 yer daha.
def record(db, guild, user, delta, reason):
    """Bakiye değişimini gerekçesi ve son tutarla kaydet."""
    db.execute(
        """INSERT INTO ledger(guild,user,delta,total,reason)
        SELECT guild,user,?,balance,? FROM wallet WHERE guild=? AND user=?""",
        (delta, reason, guild, user),
    )


# Üyeye coin ekler ve hareketi yazar, cüzdan yoksa açar. İşlemi çağıran açar; ödül ile nedeni
# birlikte kaydolur.
# Çağıran: cogs.arcade.Arcade.work, database.community.bank, activity_reward,
# database.rewards.award_tags ve 6 yer daha.
# Kullandığı: record.
def credit(db, gid, uid, amount, reason):
    """Cüzdanı ve işlem geçmişini güncelle."""
    db.execute(
        """INSERT INTO wallet(guild,user,balance) VALUES(?,?,?)
        ON CONFLICT(guild,user) DO UPDATE SET balance=balance+excluded.balance""",
        (gid, uid, amount),
    )
    record(db, gid, uid, amount, reason)


# Kozmetik ürünün parasını düşer ve envantere koyar. Ürün zaten varsa hata tüm işlemi geri aldırır,
# para eksilmez.
# Çağıran: cogs.arcade.checkout.
# Kullandığı: database.store.Denied, record.
def purchase(db, gid, uid, item, price):
    """Ücreti düşüp ürünü envantere ekle."""
    with db:
        if (
            price <= 0
            or not db.execute(
                "UPDATE wallet SET balance=balance-? WHERE guild=? AND user=? AND balance>=?",
                (price, gid, uid, price),
            ).rowcount
        ):
            raise Denied("Bakiye yetersiz.")
        if not db.execute(
            "INSERT OR IGNORE INTO inventory VALUES(?,?,?)", (gid, uid, item)
        ).rowcount:
            raise Denied("Zaten envanterinde.")
        record(db, gid, uid, -price, "Market • " + item)


# Günlük etkinlik puanını coine çevirir ve yalnızca aradaki farkı öder. Aynı gün defalarca
# çağrılması fazladan ödül üretmez.
# Çağıran: cogs.automation.Automation.coins.
# Kullandığı: credit.
def activity_reward(db, gid, uid, day, points):
    """Günlük etkinlik ödülünü işle."""
    key = f"activity_coin:{uid}"
    row = db.execute("SELECT value FROM preferences WHERE guild=? AND key=?", (gid, key)).fetchone()
    previous, paid = json.loads(row[0]) if row else ("", 0)
    amount = min(50, points // 50)
    if previous != day:
        paid = 0
    if amount <= paid:
        return
    with db:
        credit(db, gid, uid, amount - paid, "Günlük etkinlik")
        db.execute(
            "INSERT OR REPLACE INTO preferences VALUES(?,?,?)",
            (gid, key, json.dumps([day, amount])),
        )


# Biten çekilişi katılımcı listesiyle arşive taşır ve canlı tablolardan siler. Yeniden çekim bu
# arşivi kullanır.
# Çağıran: cogs.events.Events.finish.
def archive(db, gid, mid, channel, prize, result):
    """Çekiliş katılımcılarını ve sonucunu sakla."""
    with db:
        if result:
            users = [u for (u,) in db.execute("SELECT user FROM entries WHERE message=?", (mid,))]
            db.execute(
                "INSERT OR IGNORE INTO draw_archive VALUES(?,?,?,?,?,?,unixepoch())",
                (gid, mid, channel, prize, json.dumps(result), json.dumps(users)),
            )
        db.execute("DELETE FROM entries WHERE message=?", (mid,))
        db.execute("DELETE FROM giveaways WHERE message=? AND guild=?", (mid, gid))


# Önceki kazananları dışarıda bırakıp uygun yeni bir kazanan seçer. Süre yedi gündür çünkü arşiv de
# o kadar tutulur.
# Çağıran: cogs.events.Events.manage.
# Kullandığı: database.store.Denied.
def reroll(db, gid, mid, eligible):
    """Arşivlenen çekilişten yeniden kazanan seç."""
    with db:
        row = db.execute(
            "SELECT winners,participants FROM draw_archive WHERE guild=? AND message=? AND created>=unixepoch()-604800",
            (gid, mid),
        ).fetchone()
        if not row:
            raise Denied("Son 7 güne ait sonuç bulunamadı.")
        past, participants = map(json.loads, row)
        choices = [u for u in participants if u not in past and eligible(u)]
        if not choices:
            raise Denied("Yeni kazanan olabilecek üye yok.")
        winner = secrets.choice(choices)
        db.execute(
            "UPDATE draw_archive SET winners=? WHERE message=?", (json.dumps([*past, winner]), mid)
        )
        return winner


# Süresi geçen kayıtları tek işlemde siler, systems ve report_store temizliklerini de çağırır.
# Veritabanının sürekli büyümesini önler.
# Çağıran: cogs.automation.Automation.tick.
# Kullandığı: expire_games, database.systems.prune, database.report_store.prune.
def prune(db):
    """Saklama süresi dolan geçici kayıtları temizle."""
    with db:
        db.execute("DELETE FROM traffic WHERE day<date('now','+3 hours','-6 days')")
        db.execute("DELETE FROM presence_samples WHERE stamp<unixepoch()-5184000")
        db.execute("DELETE FROM health WHERE stamp<unixepoch()-2592000")
        db.execute("DELETE FROM audit_index WHERE created<unixepoch()-604800")
        db.execute("DELETE FROM draw_archive WHERE created<unixepoch()-604800")
        db.execute("DELETE FROM support_history WHERE closed<unixepoch()-2592000")
        db.execute("DELETE FROM ledger WHERE created<unixepoch()-2592000")
        db.execute("DELETE FROM votes WHERE created<unixepoch()-7776000")
        expire_games(db)
        systems.prune(db)
        report_store.prune(db)
        staff.prune(db)
        db.execute(
            "DELETE FROM preferences WHERE key GLOB 'ticket_cooldown:*' AND CAST(value AS INTEGER)<unixepoch()"
        )
