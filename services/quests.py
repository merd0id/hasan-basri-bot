"""Her üyeye günde üç farklı görev. Sohbet, ses, ekip, etkinlik ve ekonomiden seçilir."""

import random
from datetime import datetime, time, timedelta

from database.release import credit
from services.games import GAMES
from services.ranking import LOCAL, today

BONUS = 20
# Anahtar kalıcı hak kimliğidir. Seçenekler (hedef, ödül) çiftidir.
POOL = {
    "messages": ("{n} puanlı mesaj yaz", [(10, 10), (20, 15), (30, 20)]),
    "seconds": ("{n} dakika seste kal", [(15, 10), (30, 15), (60, 25)]),
    "social": ("Bir ekibe katıl veya bir etkinliğe katılacağını bildir", [(1, 15)]),
    "win": ("{n} oyun kazan", [(1, 5), (2, 10), (3, 15)]),
    "work": ("{n} kez /çalış kullan", [(2, 5), (3, 10)]),
    "daily": ("Günlük ödülünü al", [(1, 5)]),
}


# Sunucu, üye ve günden rastgelelik tohumu üretip üç görev seçer. Üye ekranı yenileyerek daha kolay
# görev alamaz.
# Çağıran: settle.
def pick(gid, uid, day, ranked=True):
    """Günün görevlerini seç. Aynı gün hep aynı sonuç döner, kayıt gerekmez."""
    rng = random.Random(f"{gid}:{uid}:{day}")
    active = ["messages", "seconds"] if ranked else []
    chosen = rng.sample(active, 1) if active else []
    # En az bir sohbet veya ses görevi garanti. Kalanlar diğer alanlardan gelir.
    rest = [k for k in POOL if k not in ("messages", "seconds")]
    chosen += rng.sample(rest, 3 - len(chosen))
    return [(kind, *rng.choice(POOL[kind][1])) for kind in chosen]


# Türkiye saatine göre sonraki gece yarısını verir. Görev ekranı yenilenme zamanını bununla yazar.
# Çağıran: cogs.arcade.Arcade.quest.
# Kullandığı: services.ranking.today.
def tomorrow():
    return int(datetime.combine(today() + timedelta(days=1), time(), LOCAL).timestamp())


# Mesaj, ses, ödül, çalışma ve sosyal katılımı ilgili tablolardan okur. Ayrı ilerleme sayacı
# gerekmediği için kayıtlar birbirinden kopmaz.
# Çağıran: settle.
def counts(db, gid, uid, day):
    """Bugünkü ilerlemeyi mevcut kayıtlardan topla."""
    start = int(datetime.combine(day, time(), LOCAL).timestamp())
    reasons = [
        r
        for (r,) in db.execute(
            "SELECT reason FROM ledger WHERE guild=? AND user=? AND created>=? AND delta>0",
            (gid, uid, start),
        )
    ]
    result = {
        "win": sum(r in GAMES for r in reasons),
        "work": reasons.count("Çalışma"),
        "daily": reasons.count("Günlük"),
        "messages": 0,
        "seconds": 0,
    }
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='rank_daily'").fetchone():
        row = db.execute(
            "SELECT messages,seconds FROM rank_daily WHERE guild=? AND user=? AND day=?",
            (gid, uid, str(day)),
        ).fetchone()
        if row:
            result["messages"], result["seconds"] = row[0], row[1] // 60
    row = db.execute(
        "SELECT n FROM quest_progress WHERE guild=? AND user=? AND day=? AND kind='social'",
        (gid, uid, str(day)),
    ).fetchone()
    result["social"] = row[0] if row else 0
    return result


# Görevlerin ilerlemesini hesaplar, bitenleri öder ve gösterilecek satırları hazırlar. Yazma kilidi
# eşzamanlı iki komutun çift ödeme yapmasını önler.
# Çağıran: cogs.arcade.Arcade.quest.
# Kullandığı: services.ranking.today, pick, counts.
def settle(db, gid, uid, ranked=True, day=None):
    """Biten görevleri bir kez öde. Satırları ve bu çağrıda kazanılan toplamı döndür."""
    day = day or today()
    plan = pick(gid, uid, day, ranked)
    paid, rows = 0, []
    with db:
        db.execute("BEGIN IMMEDIATE")
        have = counts(db, gid, uid, day)

        # Görev hakkını ekleyebilirse coin verir, daha önce alınmışsa sıfır döner. Üç görev bonusu
        # da aynı yolu kullanır.
        # Çağıran: settle.
        # Kullandığı: database.release.credit.
        def claim(quest, coins, reason):
            """Hak kaydı ve ödeme aynı işlemde. Çakışan hak ödenmez."""
            if db.execute(
                "INSERT OR IGNORE INTO quest_claims VALUES(?,?,?,?)", (gid, uid, str(day), quest)
            ).rowcount:
                credit(db, gid, uid, coins, reason)
                return coins
            return 0

        for kind, goal, coins in plan:
            text = POOL[kind][0].format(n=goal)
            rows.append((text, have[kind], goal, coins))
            if have[kind] >= goal:
                paid += claim(kind, coins, "Günlük görev")
        if all(have[kind] >= goal for kind, goal, _ in plan):
            paid += claim("bonus", BONUS, "Günlük görev")
    return rows, paid


# Üyenin ekip veya etkinlik katılımını günün sosyal sayacına ekler. Mesaj kimliği sayesinde çıkıp
# yeniden katılmak ilerleme kazandırmaz.
# Çağıran: cogs.board.Ballot.click, cogs.lobby.LobbyView.press.
# Kullandığı: services.ranking.today.
def mark(db, gid, uid, ref):
    """Ekip veya etkinlik katılımını say. Aynı mesaj ikinci kez sayılmaz."""
    with db:
        if db.execute(
            "INSERT OR IGNORE INTO quest_marks(guild,user,ref) VALUES(?,?,?)", (gid, uid, ref)
        ).rowcount:
            db.execute(
                """INSERT INTO quest_progress VALUES(?,?,?,'social',1)
                ON CONFLICT(guild,user,day,kind) DO UPDATE SET n=n+1""",
                (gid, uid, str(today())),
            )
