"""Günlük seri, haftalık sandık ve kalıcı etiket hakları."""

import secrets
from datetime import datetime, timedelta

from database.release import credit
from services.ranking import LOCAL, today

# Anahtar kalıcı hak kimliğidir. Sıra etiket, Basri Coin, XP. Adı değiştirirken anahtarı koru.
TAG_BONUSES = {
    "server": ("Sunucu etiketi", 100, 100),
    "symbol": ("∮ Herdaim", 50, 50),
}


# Hangi etiket ödüllerinin alındığını küme olarak verir. Ödül ekranı ve rozetler tekrar ödeme
# yapmadan durumu buradan öğrenir.
# Çağıran: cogs.profile.pages, badges.
def tag_claims(db, gid, uid):
    """Üyenin daha önce aldığı etiket ödülü türlerini döndür."""
    return {
        kind
        for (kind,) in db.execute(
            "SELECT kind FROM tag_claims WHERE guild=? AND user=?", (gid, uid)
        )
    }


# Uygun her etiket için bir kerelik coin ve XP verir. Hak satırı benzersiz olduğu için etiket
# çıkarılıp takılsa da ödül yinelenmez.
# Çağıran: cogs.automation.Automation.grant.
# Kullandığı: services.ranking.today, database.release.credit.
def award_tags(db, gid, uid, kinds):
    """Hak kaydı, cüzdan, işlem geçmişi ve XP birlikte yazılır veya birlikte geri alınır.

    gid sunucuyu, uid hesabı, kinds uygun ödül türlerini belirtir. Çakışan hak atlanır. Dönüş değeri yoktur.
    """
    day = today().isoformat()
    with db:
        for kind in kinds:
            label, coins, xp = TAG_BONUSES[kind]
            # Ödeme geçmişi düzenli temizlenir. Kalıcı benzersiz anahtar burada kalır.
            if not db.execute(
                """INSERT INTO tag_claims(guild,user,kind,coins,xp)
                VALUES(?,?,?,?,?) ON CONFLICT(guild,user,kind) DO NOTHING""",
                (gid, uid, kind, coins, xp),
            ).rowcount:
                continue
            credit(db, gid, uid, coins, label)
            db.execute(
                """INSERT INTO rank_daily(guild,user,day,messages,seconds,bonus)
                VALUES(?,?,?,0,0,?) ON CONFLICT(guild,user,day)
                DO UPDATE SET bonus=bonus+excluded.bonus""",
                (gid, uid, day, xp),
            )


# Etiket hakkı ve günlük seri tablolarını kurar. modules.install tarafından çağrılır.
# Çağıran: database.modules.install.
def install(db):
    """Seri ve tek seferlik hak tablolarını hazırla."""
    db.execute("""CREATE TABLE IF NOT EXISTS tag_claims(
        guild INTEGER NOT NULL,user INTEGER NOT NULL,kind TEXT NOT NULL,
        coins INTEGER NOT NULL,xp INTEGER NOT NULL,created INTEGER DEFAULT (unixepoch()),
        PRIMARY KEY(guild,user,kind))""")
    db.execute("""CREATE TABLE IF NOT EXISTS rewards(
    guild INTEGER,user INTEGER,last INTEGER,streak INTEGER DEFAULT 0,best INTEGER DEFAULT 0,
    opened TEXT, PRIMARY KEY(guild,user))""")


# Günlük ödülden sonra seriyi bir artırır ya da ara uzunsa baştan başlatır. Her yedinci günde seri
# bonusunu öder.
# Çağıran: database.modules.balance.
# Kullandığı: series, database.release.credit.
def advance(db, gid, uid, now):
    # Son talebin üzerinden 48 saat geçmeden alınan ödüller seriyi sürdürür.
    """Son talep zamanına göre ödül serisini ilerlet."""
    db.execute(
        """INSERT INTO rewards(guild,user,last,streak,best) VALUES(?,?,?,1,1)
    ON CONFLICT(guild,user) DO UPDATE SET last=excluded.last,
    streak=CASE WHEN excluded.last-last<172800 THEN streak+1 ELSE 1 END""",
        (gid, uid, now),
    )
    db.execute("UPDATE rewards SET best=max(best,streak) WHERE guild=? AND user=?", (gid, uid))
    if series(db, gid, uid)[0] % 7 == 0:
        credit(db, gid, uid, 50, "Seri bonusu")


# Üyenin şimdiki serisini ve en iyisini okur. Arası açılan seri veritabanında dururken bile ekranda
# sıfır görünür.
# Çağıran: cogs.arcade.Arcade.daily, cogs.community.Community.user_info, advance, badges ve 1 yer
# daha.
def series(db, gid, uid):
    """Güncel seri ve rekoru döndür."""
    return db.execute(
        "SELECT CASE WHEN last>unixepoch()-172800 THEN streak ELSE 0 END,best FROM rewards WHERE guild=? AND user=?",
        (gid, uid),
    ).fetchone() or (0, 0)


# Oyun, seri, koleksiyon ve sezon kayıtlarından kazanılan rozetleri hesaplar. Rozetler ayrıca
# saklanmaz, kaynak veriler değişince kendiliğinden güncellenir.
# Çağıran: cogs.arcade.Arcade.quest, cogs.community.Community.user_info, services.previews.profile.
# Kullandığı: series, tag_claims.
def badges(db, gid, uid):
    """Üyenin kazanmış olduğu rozetleri derle."""
    _, best = series(db, gid, uid)
    played, wins = db.execute(
        "SELECT played,won FROM wallet WHERE guild=? AND user=?", (gid, uid)
    ).fetchone() or (0, 0)
    collection = db.execute(
        "SELECT count(*) FROM inventory WHERE guild=? AND user=?", (gid, uid)
    ).fetchone()[0]
    symbol = "symbol" in tag_claims(db, gid, uid)
    champion = db.execute(
        "SELECT 1 FROM podium WHERE guild=? AND user=? AND place=1 LIMIT 1", (gid, uid)
    ).fetchone()
    return [
        name
        for ok, name in [
            (wins >= 1, "İlk zafer"),
            (played >= 25, "Müdavim"),
            (wins >= 10, "Seri galip"),
            (played >= 100, "Deneyimli"),
            (wins >= 50, "Usta"),
            (best >= 7, "Sadık"),
            (best >= 30, "Müdavim +"),
            (wins >= 100, "Oyuncu"),
            (collection >= 20, "Koleksiyoncu"),
            (symbol, TAG_BONUSES["symbol"][0]),
            (champion, "Sezon şampiyonu"),
        ]
        if ok
    ]


# Haftalık hedefleri sayar, tamamlandıysa sandığı açar ve durum metni döndürür. Hafta işareti ile
# ödeme aynı işlemde olduğundan sandık iki kez açılmaz.
# Çağıran: cogs.arcade.Arcade.quest.
# Kullandığı: database.release.credit.
def weekly(db, gid, uid, games):
    """Haftalık sandığın tekrar açılmasını önleyerek ödülü işle."""
    now = datetime.now(LOCAL)
    monday = (now - timedelta(days=now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    week = monday.date().isoformat()
    rows = db.execute(
        "SELECT reason,delta FROM ledger WHERE guild=? AND user=? AND created>=?",
        (gid, uid, int(monday.timestamp())),
    ).fetchall()
    wins = sum(reason in games and delta > 0 for reason, delta in rows)
    days = sum(reason == "Günlük" for reason, _ in rows)
    # Casino oynamayan üye sandığı günlük görevlerle de açabilir.
    wins += db.execute(
        "SELECT count(*) FROM quest_claims WHERE guild=? AND user=? AND day>=? AND quest NOT IN ('win','bonus')",
        (gid, uid, week),
    ).fetchone()[0]
    status = "İki hedefi de tamamlayıp /görev yaz."
    if wins >= 5 and days >= 3:
        # Ödeme ve haftanın işaretlenmesi aynı işlemde gerçekleşir.
        with db:
            changed = db.execute(
                """INSERT INTO rewards(guild,user,opened) VALUES(?,?,?)
            ON CONFLICT(guild,user) DO UPDATE SET opened=excluded.opened WHERE opened IS NOT excluded.opened""",
                (gid, uid, week),
            ).rowcount
            status = "Bu haftanın sandığını açtın."
            if changed:
                amount = secrets.choice([25, 50, 75])
                credit(db, gid, uid, amount, "Haftalık sandık")
                status = f"Sandıktan {amount} Basri Coin çıktı!"
                # Aynı hafta tekrar işlem yapılmaz. Kozmetikler bir kez kazanılır.
                collection = {
                    row[0]
                    for row in db.execute(
                        "SELECT item FROM inventory WHERE guild=? AND user=?", (gid, uid)
                    )
                }
                available = [
                    item
                    for item in (
                        "Kuzey yıldızı",
                        "Ay taşı",
                        "Kızıl şafak",
                        "Gece kuşu",
                        "Yıldız tozu",
                        "Gök taşı",
                        "Gümüş ok",
                        "Sis avcısı",
                        "Turkuaz",
                        "Mercan",
                        "Kutup ışığı",
                        "İpek yolu",
                        "Gün ışığı",
                        "Lacivert",
                        "Şimşek",
                        "Pusula",
                        "Anka",
                        "Zümrüt",
                        "Safir",
                        "Yakut",
                    )
                    if item not in collection
                ]
                if available:
                    item = secrets.choice(available)
                    db.execute("INSERT INTO inventory VALUES(?,?,?)", (gid, uid, item))
                    status += f" Yeni koleksiyon unvanı • {item}"
    return f"**Haftalık sandık** • {min(5, wins)}/5 görev veya galibiyet · {min(3, days)}/3 günlük ödül\n{status} Yenilenme <t:{int(monday.timestamp()) + 604800}:R>"
