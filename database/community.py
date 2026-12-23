"""Sunucuya özel banka, kozmetik ve aylık sezon kayıtları."""

from datetime import timedelta

from database.release import credit, record
from database.store import Denied
from services.ranking import bounds, today


# Tabloları yoksa oluşturur, varsa dokunmaz. Her açılışta çalışır, bu yüzden yeni sürüm ayrı bir
# geçiş komutu istemez. Tetikleyici, silinen duyurunun etkinlik kaydını da temizler.
# Çağıran: database.modules.install.
def install(db):
    """Topluluk tablolarını hazırla."""
    db.executescript("""
    CREATE TABLE IF NOT EXISTS member_origins(
        guild INTEGER,user INTEGER,joined INTEGER,source TEXT,inviter INTEGER,PRIMARY KEY(guild,user));
    CREATE TABLE IF NOT EXISTS announcements(id INTEGER PRIMARY KEY AUTOINCREMENT,guild INTEGER,owner INTEGER,channel INTEGER,due INTEGER,body TEXT);
    CREATE INDEX IF NOT EXISTS scheduled_due ON announcements(guild,due,id);
    CREATE TABLE IF NOT EXISTS event_starts(announcement INTEGER PRIMARY KEY, starts INTEGER NOT NULL);
    CREATE TRIGGER IF NOT EXISTS remove_event_start AFTER DELETE ON announcements BEGIN
        DELETE FROM event_starts WHERE announcement=OLD.id;
    END;
    CREATE TABLE IF NOT EXISTS traffic(guild INTEGER,day TEXT,hour INTEGER,channel INTEGER,n INTEGER,PRIMARY KEY(guild,day,hour,channel));
    CREATE TABLE IF NOT EXISTS presence_samples(
        guild INTEGER,stamp INTEGER,online INTEGER,total INTEGER,PRIMARY KEY(guild,stamp));
    CREATE TABLE IF NOT EXISTS health(guild INTEGER,stamp INTEGER,ping INTEGER,size INTEGER,members INTEGER,PRIMARY KEY(guild,stamp));
    CREATE TABLE IF NOT EXISTS vault(guild INTEGER,user INTEGER,amount INTEGER NOT NULL DEFAULT 0 CHECK(amount>=0),PRIMARY KEY(guild,user));
    CREATE TABLE IF NOT EXISTS podium(guild INTEGER,month TEXT,place INTEGER,user INTEGER,xp INTEGER,PRIMARY KEY(guild,month,place));
    CREATE TABLE IF NOT EXISTS lobby(guild INTEGER,message INTEGER PRIMARY KEY,channel INTEGER,host INTEGER,expires INTEGER,state TEXT,UNIQUE(guild,host));
    CREATE TABLE IF NOT EXISTS audit_index(guild INTEGER,created INTEGER DEFAULT(unixepoch()),kind TEXT,actor INTEGER,channel INTEGER,message INTEGER PRIMARY KEY);
    CREATE INDEX IF NOT EXISTS audit_recent ON audit_index(guild,created);
    """)


# İki tutarı tek sorguda (cüzdan, banka) olarak döndürür. Hiç kaydı olmayan üyede coalesce sıfır
# verir.
# Çağıran: cogs.arcade.Arcade.wallet, bank.
def funds(db, gid, uid):
    """Cüzdan ve banka tutarlarını sorgula."""
    return db.execute(
        "SELECT coalesce((SELECT balance FROM wallet WHERE guild=? AND user=?),0),coalesce((SELECT amount FROM vault WHERE guild=? AND user=?),0)",
        (gid, uid, gid, uid),
    ).fetchone()


# Kaynaktan düşme ve hedefe ekleme aynı işlem içindedir, biri başarısız olursa ikisi de geri
# alınır. UPDATE içindeki bakiye koşulu eşzamanlı iki çekimde eksiye düşmeyi önler.
# Çağıran: cogs.bank.Amount.on_submit.
# Kullandığı: database.store.Denied, database.release.record, database.release.credit, funds.
def bank(db, gid, uid, amount, deposit):
    """Para yatırma veya çekme işlemini uygula."""
    if type(amount) is not int or not 1 <= amount <= 1000000:
        raise Denied("1 ile 1.000.000 arasında tam sayı gir.")
    with db:
        db.execute("INSERT OR IGNORE INTO vault(guild,user) VALUES(?,?)", (gid, uid))
        if deposit:
            if not db.execute(
                "UPDATE wallet SET balance=balance-? WHERE guild=? AND user=? AND balance>=?",
                (amount, gid, uid, amount),
            ).rowcount:
                raise Denied("Cüzdan bakiyesi yetersiz.")
            db.execute(
                "UPDATE vault SET amount=amount+? WHERE guild=? AND user=?", (amount, gid, uid)
            )
            record(db, gid, uid, -amount, "Bankaya yatırma")
        else:
            if not db.execute(
                "UPDATE vault SET amount=amount-? WHERE guild=? AND user=? AND amount>=?",
                (amount, gid, uid, amount),
            ).rowcount:
                raise Denied("Bankadaki bakiye yetersiz.")
            credit(db, gid, uid, amount, "Bankadan çekme")
    return funds(db, gid, uid)


# Günün sıra numarasına göre üç temadan birine yüzde 20 indirim uygular. Fiyat tarihten
# hesaplandığı için kaydedilmesi gerekmez.
# Çağıran: cogs.arcade.market_card, cogs.arcade.checkout, cogs.arcade.Arcade.products, gift ve 1
# yer daha.
def prices(day):
    """Tarihe göre indirimli ürünün fiyatını hesapla."""
    items = {"kutup": 50, "lav": 75, "galaksi": 100}
    sale = list(items)[day.toordinal() % 3]
    items[sale] = items[sale] * 4 // 5
    items.update({"Kutup Yıldızı": 90, "Gece Kuşu": 75, "Masa Ustası": 120})
    return items, sale


# Ürünü alıcının envanterine ekler ve göndericiden ücretini düşer. Fiyat yeniden karşılaştırılır,
# çünkü gece yarısı indirim değişmiş olabilir. Para yetmezse ekleme de geri alınır.
# Çağıran: cogs.arcade.checkout.
# Kullandığı: prices, services.ranking.today, database.store.Denied, database.release.record.
def gift(db, gid, uid, target, item, cost):
    """Hediyeyi üyeler arasında aktar."""
    if target == uid or item not in prices(today())[0] or cost != prices(today())[0][item]:
        raise Denied("Alıcıyı ve güncel fiyatı kontrol et.")
    with db:
        if not db.execute(
            "INSERT OR IGNORE INTO inventory VALUES(?,?,?)", (gid, target, item)
        ).rowcount:
            raise Denied("Bu tema alıcıda zaten var.")
        if not db.execute(
            "UPDATE wallet SET balance=balance-? WHERE guild=? AND user=? AND balance>=?",
            (cost, gid, uid, cost),
        ).rowcount:
            raise Denied("Yeterli Basri Coin yok.")
        record(db, gid, uid, -cost, "Hediye • " + item)


# Biten ayın ilk üç üyesini podium tablosuna yazar. Ay zaten arşivlenmişse döner, günlük görev
# tekrar çalışsa da kayıt ikilenmez.
# Çağıran: cogs.ranks.Ranks.tick.
# Kullandığı: services.ranking.bounds, services.ranking.Ranking.scores, services.ranking.Score.xp.
def close_month(data, gid, anchor):
    """Dönem sıralamasını arşivle."""
    db = data.db
    first, _ = bounds("month", anchor)
    last = first - timedelta(days=1)
    key = last.strftime("%Y-%m")
    if db.execute("SELECT 1 FROM podium WHERE guild=? AND month=?", (gid, key)).fetchone():
        return
    leaders = sorted(
        (s for s in data.scores(gid, "month", last) if s.xp > 0), key=lambda s: (-s.xp, s.user)
    )[:3]
    with db:
        for place, s in enumerate(leaders, 1):
            db.execute("INSERT INTO podium VALUES(?,?,?,?,?)", (gid, key, place, s.user, s.xp))
