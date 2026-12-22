"""Günlük puanlar, ses süresi ve seviye hesabı."""

import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from math import isqrt

LOCAL = timezone(timedelta(hours=3))
LEVEL_TEXT = "🎉 {üye} seviye {seviye} oldu!"
MONTHS = [
    "Ocak",
    "Şubat",
    "Mart",
    "Nisan",
    "Mayıs",
    "Haziran",
    "Temmuz",
    "Ağustos",
    "Eylül",
    "Ekim",
    "Kasım",
    "Aralık",
]
PERIODS = {"day": "Gün", "week": "Hafta", "month": "Ay", "year": "Yıl", "all": "Tüm zamanlar"}
METRICS = {"xp": "XP", "messages": "Puanlı mesaj", "seconds": "Ses süresi", "days": "Aktif gün"}


def today():
    """Botun yerel saat dilimindeki günü döndür."""
    return datetime.now(LOCAL).date()


def bounds(period, anchor):
    """Dönem ve referans tarihten sorgu aralığını hesapla."""
    if period == "day":
        return anchor, anchor + timedelta(days=1)
    if period == "week":
        first = anchor - timedelta(days=anchor.weekday())
        return first, first + timedelta(days=7)
    if period == "month":
        first = anchor.replace(day=1)
        return first, (first + timedelta(days=32)).replace(day=1)
    if period == "year":
        return date(anchor.year, 1, 1), date(anchor.year + 1, 1, 1)
    return date.min, date.max


def duration(seconds):
    """Saniyeyi saat ve dakika metnine çevir."""
    return (
        f"{seconds // 3600} sa {seconds // 60 % 60} dk"
        if seconds >= 3600
        else f"{seconds // 60} dk {seconds % 60} sn"
    )


def level(xp):
    """Tam sayı kareköküyle toplam XP’den seviyeyi bul.

    xp toplam puandır. Örneğin 99 XP için 1, 100 XP için 2 döner.
    """
    return isqrt(xp // 100) + 1


def level_progress(xp):
    """Mevcut seviyede kazanılan XP ve bu seviyeyi tamamlamak için gereken XP."""
    current = level(xp)
    base = 100 * (current - 1) ** 2
    return xp - base, 100 * current**2 - base


def streak(days):
    """Aktif günlerdeki en uzun kesintisiz seriyi döndür."""
    best = current = 0
    last = None
    for day in sorted(days):
        current = current + 1 if last and (day - last).days == 1 else 1
        best = max(best, current)
        last = day
    return best


@dataclass
class Score:
    user: int
    messages: int = 0
    seconds: int = 0
    days: int = 0
    adjustment: int = 0
    bonus: int = 0

    @property
    def xp(self):
        """Mesaj, düzeltme, bonus ve ses puanlarını topla."""
        return self.messages * 10 + self.adjustment + self.bonus + self.seconds // 30


def placement(scores, score, metric="xp"):
    """Seçilen ölçüte göre sıralamadaki yeri hesapla."""
    value = getattr(score, metric)
    if not value:
        return "—"
    return "#" + str(1 + sum(getattr(other, metric) > value for other in scores))


class Ranking:
    def __init__(self, store):
        """Günlük puan tablolarını hazırla ve etkin ses takibini başlat."""
        self.store = store
        self.db = store.db
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS rank_daily(
            guild INTEGER,user INTEGER,day TEXT,messages INTEGER DEFAULT 0,seconds INTEGER DEFAULT 0,
            PRIMARY KEY(guild,user,day));
        CREATE INDEX IF NOT EXISTS rank_period ON rank_daily(guild,day);
        CREATE INDEX IF NOT EXISTS ranking_member ON rank_daily(guild,user);
        CREATE TABLE IF NOT EXISTS rank_last(
            guild INTEGER,user INTEGER,stamp INTEGER,message INTEGER,PRIMARY KEY(guild,user));
        """)
        # CREATE TABLE eski tabloyu değiştirmez. Eksik sütunları veriyi koruyarak ekle.
        if "adjustment" not in {row[1] for row in self.db.execute("PRAGMA table_info(rank_daily)")}:
            with self.db:
                self.db.execute(
                    "ALTER TABLE rank_daily ADD COLUMN adjustment INTEGER NOT NULL DEFAULT 0"
                )
        if "bonus" not in {row[1] for row in self.db.execute("PRAGMA table_info(rank_daily)")}:
            with self.db:
                self.db.execute(
                    "ALTER TABLE rank_daily ADD COLUMN bonus INTEGER NOT NULL DEFAULT 0"
                )
        self.active = {}

    def message(self, guild, user, message, now=None):
        """Mesajın puan koşullarını denetleyip günlük sayacı güncelle."""
        now = int(time.time()) if now is None else now
        day = datetime.fromtimestamp(now, LOCAL).date().isoformat()
        with self.db:
            changed = self.db.execute(
                """INSERT INTO rank_last VALUES(?,?,?,?)
                ON CONFLICT(guild,user) DO UPDATE SET stamp=excluded.stamp,message=excluded.message
                WHERE excluded.stamp>=stamp+45 AND excluded.message>message""",
                (guild, user, now, message),
            ).rowcount
            if changed:
                self.db.execute(
                    """INSERT INTO rank_daily(guild,user,day,messages,adjustment) VALUES(?,?,?,1,?)
                    ON CONFLICT(guild,user,day) DO UPDATE SET messages=messages+1,adjustment=adjustment+excluded.adjustment""",
                    (guild, user, day, int(self.store.get(guild, "message_xp", 10)) - 10),
                )
        return bool(changed)

    def update_voice(self, guild, users, now=None):
        """Önceki ses örneğinden bu yana kazanılan süreyi işle."""
        now = int(time.time()) if now is None else now
        previous, participants = self.active.get(guild, (now, set()))
        # Kesinti veya uyku süresini ses katılımına ekleme.
        if 0 < now - previous <= 60 and participants:
            with self.db:
                while previous < now:
                    current = datetime.fromtimestamp(previous, LOCAL)
                    midnight = current.replace(
                        hour=0, minute=0, second=0, microsecond=0
                    ) + timedelta(days=1)
                    end = min(now, int(midnight.timestamp()))
                    self.db.executemany(
                        """INSERT INTO rank_daily(guild,user,day,seconds) VALUES(?,?,?,?)
                        ON CONFLICT(guild,user,day) DO UPDATE SET seconds=seconds+excluded.seconds""",
                        [
                            (guild, user, current.date().isoformat(), end - previous)
                            for user in participants
                        ],
                    )
                    previous = end
        self.active[guild] = (now, set(users))

    def scores(self, guild, period="all", anchor=None, *, user=None):
        """Sunucunun dönem puanlarını getir."""
        start, end = bounds(period, anchor or today())
        rows = self.db.execute(
            """SELECT user,sum(messages),sum(seconds),sum(messages>0 OR seconds>0),sum(adjustment),sum(bonus) FROM rank_daily
            WHERE guild=? AND day>=? AND day<? """
            + ("AND user=? " if user is not None else "")
            + "GROUP BY user ORDER BY user",
            (guild, start.isoformat(), end.isoformat()) + ((user,) if user is not None else ()),
        )
        return [Score(*row) for row in rows]

    def calendar(self, guild, user, year):
        """Üyenin yıl içindeki günlük etkinliklerini getir."""
        rows = self.db.execute(
            """SELECT day,messages,seconds,adjustment,bonus FROM rank_daily
          WHERE guild=? AND user=? AND day>=? AND day<? ORDER BY day""",
            (guild, user, f"{year}-01-01", f"{year + 1}-01-01"),
        )
        return {
            date.fromisoformat(day): Score(
                user, messages, seconds, int(bool(messages or seconds)), delta, bonus
            )
            for day, messages, seconds, delta, bonus in rows
        }
