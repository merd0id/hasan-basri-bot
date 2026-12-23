"""Başvurular ve inceleme mesajları arasındaki bağlantı."""

import time
from dataclasses import dataclass, fields
from statistics import median

from database.store import Denied


@dataclass(frozen=True)
class Application:
    id: int
    guild: int
    user: int
    alias: str
    games: str
    created: int
    state: str
    reviewer: int | None
    reason: str
    message: int | None
    resolved: int | None
    age: int | None = None
    gender: str = ""
    birthday: str = ""
    favorite: str = ""


@dataclass(frozen=True)
class Archive:
    """Kişisel form yanıtlarından ayrı tutulan işlem bilgileri. None, kaydı olmayan eski veridir."""

    application_id: int
    claimed_by: int | None = None
    claimed_at: int | None = None
    nickname: str | None = None
    color: str | None = None
    color_applied: str | None = None
    roles_added: str | None = None
    roles_removed: str | None = None
    staff_note: str = ""
    correction: str = ""
    updated_at: int | None = None


@dataclass(frozen=True)
class Event:
    actor: int | None
    event: str
    created: int
    details: str = ""


ARCHIVE = ",".join(field.name for field in fields(Archive))
FINAL = ("approved", "rejected", "cancelled", "left")
# İşlem geçmişine yanıtların kendisi değil, yalnızca değişen alanların adı yazılır.
ANSWERS = {
    "alias": "Kullanıcı adı",
    "age": "Yaş",
    "gender": "Cinsiyet",
    "games": "Oyunlar",
    "birthday": "Doğum tarihi",
    "favorite": "Renk",
}


class Applications:
    def __init__(self, store):
        """Başvuru sorgularını verilen veritabanına bağla."""
        self.db = store.db
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS applications(
        id INTEGER PRIMARY KEY,guild INTEGER,user INTEGER,alias TEXT,games TEXT,created INTEGER,
        state TEXT,reviewer INTEGER,reason TEXT DEFAULT '',message INTEGER,resolved INTEGER);
        CREATE UNIQUE INDEX IF NOT EXISTS active_request ON applications(guild,user) WHERE state='pending';
        CREATE INDEX IF NOT EXISTS request_lookup ON applications(guild,user,id);
        CREATE TABLE IF NOT EXISTS application_events(
        id INTEGER PRIMARY KEY,application_id INTEGER NOT NULL,guild INTEGER NOT NULL,actor INTEGER,
        event TEXT NOT NULL,created INTEGER NOT NULL,details TEXT NOT NULL DEFAULT '');
        CREATE INDEX IF NOT EXISTS application_event_lookup ON application_events(guild,application_id,id);
        CREATE TABLE IF NOT EXISTS application_archive(
        application_id INTEGER PRIMARY KEY,guild INTEGER NOT NULL,claimed_by INTEGER,claimed_at INTEGER,
        nickname TEXT,color TEXT,color_applied TEXT,roles_added TEXT,roles_removed TEXT,
        staff_note TEXT NOT NULL DEFAULT '',correction TEXT NOT NULL DEFAULT '',
        card INTEGER NOT NULL DEFAULT 0,updated_at INTEGER);
        """)

        columns = {r[1] for r in self.db.execute("PRAGMA table_info(applications)")}
        for key in ("age", "gender", "birthday", "favorite"):
            if key not in columns:
                kind = "INTEGER" if key == "age" else "TEXT DEFAULT ''"
                self.db.execute(f"ALTER TABLE applications ADD COLUMN {key} {kind}")

    def latest(self, guild, user):
        """Üyenin son başvurusunu getir."""
        row = self.db.execute(
            "SELECT * FROM applications WHERE guild=? AND user=? ORDER BY id DESC LIMIT 1",
            (guild, user),
        ).fetchone()
        return Application(*row) if row else None

    def get(self, guild, number):
        """Başvuruyu durumundan bağımsız getir."""
        row = self.db.execute(
            "SELECT * FROM applications WHERE guild=? AND id=?", (guild, number)
        ).fetchone()
        if not row:
            raise Denied("Başvuru kaydı bulunamadı.")
        return Application(*row)

    def archive(self, request):
        """Başvurunun işlem bilgilerini getir."""
        row = self.db.execute(
            f"SELECT {ARCHIVE} FROM application_archive WHERE guild=? AND application_id=?",
            (request.guild, request.id),
        ).fetchone()
        return Archive(*row) if row else Archive(request.id)

    def events(self, request):
        """İşlem geçmişini getir. Eski başvuruların bilinen adımlarını ana kayıttan tamamla."""
        items = [
            Event(*row)
            for row in self.db.execute(
                """SELECT actor,event,created,details FROM application_events
                WHERE guild=? AND application_id=? ORDER BY id""",
                (request.guild, request.id),
            )
        ]
        names = {item.event for item in items}
        if "submitted" not in names:
            items.insert(0, Event(request.user, "submitted", request.created))
        if request.state in FINAL and request.resolved and request.state not in names:
            items.append(Event(request.reviewer, request.state, request.resolved))
        return items

    def _log(self, request, actor, event, details=""):
        self.db.execute(
            """INSERT INTO application_events(application_id,guild,actor,event,created,details)
            VALUES(?,?,?,?,?,?)""",
            (request.id, request.guild, actor, event, int(time.time()), details),
        )

    def _store(self, request, **values):
        self.db.execute(
            "INSERT OR IGNORE INTO application_archive(application_id,guild) VALUES(?,?)",
            (request.id, request.guild),
        )
        values["updated_at"] = int(time.time())
        self.db.execute(
            f"UPDATE application_archive SET {','.join(key + '=?' for key in values)} "
            "WHERE guild=? AND application_id=?",
            (*values.values(), request.guild, request.id),
        )

    def _claim(self, request, actor):
        """İlk işlemi yapan yetkiliyi üstlenen olarak yaz."""
        if self.archive(request).claimed_by is None:
            self._store(request, claimed_by=actor, claimed_at=int(time.time()))
            self._log(request, actor, "claimed")

    def log(self, request, actor, event, details=""):
        """Başvuru geçmişine tek bir adım ekle."""
        with self.db:
            self._log(request, actor, event, details)

    def record(self, request, **values):
        """Karar sonrasında kesinleşen işlem sonucunu arşive yaz."""
        with self.db:
            self._store(request, **values)

    def claim(self, request, actor):
        """Başvuruyu üstlen veya başka bir yetkiliden devral."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.open(request.guild, request.id)
            previous = self.archive(request).claimed_by
            if previous == actor:
                raise Denied("Bu başvuruyu zaten sen üstlendin.")
            if previous is None:
                self._claim(request, actor)
            else:
                # Süre ilk üstlenmeden sayılır. Devralan kişi inceleme başlangıcını değiştirmez.
                self._store(request, claimed_by=actor)
                self._log(request, actor, "transferred", f"Önceki yetkili <@{previous}>")

    def annotate(self, request, actor, event, text=""):
        """Yetkili notunu, sesli teyidi veya düzeltme isteğini kaydet."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.open(request.guild, request.id)
            if event == "voice" and self.confirmed(request):
                raise Denied("Sesli teyit zaten kaydedildi.")
            self._claim(request, actor)
            if event == "note":
                self._store(request, staff_note=text)
            elif event == "correction":
                self._store(request, correction=text)
            elif event != "voice":
                raise ValueError(event)
            self._log(request, actor, event)

    def confirmed(self, request):
        """Sesli teyidin kaydedilip kaydedilmediğini bildir."""
        return bool(
            self.db.execute(
                "SELECT 1 FROM application_events WHERE guild=? AND application_id=? AND event='voice'",
                (request.guild, request.id),
            ).fetchone()
        )

    def outdated(self, guild):
        """Yeni düzene geçirilmemiş sonuç kartlarını bul."""
        rows = self.db.execute(
            """SELECT a.* FROM applications a LEFT JOIN application_archive b
            ON b.application_id=a.id AND b.guild=a.guild
            WHERE a.guild=? AND a.state!='pending' AND a.message IS NOT NULL AND coalesce(b.card,0)=0
            ORDER BY a.id DESC""",
            (guild,),
        )
        return [Application(*row) for row in rows]

    def open(self, guild, number):
        """Açık başvuruyu bul."""
        row = self.db.execute(
            "SELECT * FROM applications WHERE guild=? AND id=? AND state='pending'", (guild, number)
        ).fetchone()
        if not row:
            raise Denied("Bu başvuru sonuçlandı veya geri çekildi. Listeyi yenile.")
        return Application(*row)

    def submit(self, guild, user, alias, games, *, age=None, gender="", birthday="", favorite=""):
        """Yeni başvuruyu kaydet."""
        now = int(time.time())
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            last = self.latest(guild, user)
            if last and last.state == "pending":
                raise Denied(f"#{last.id} numaralı başvurun zaten incelemede.")
            if last and last.state in ("cancelled", "rejected") and now - last.resolved < 300:
                raise Denied(f"<t:{last.resolved + 300}:R> tekrar başvurabilirsin.")
            number = self.db.execute(
                """INSERT INTO applications(guild,user,alias,games,created,state,age,gender,birthday,favorite)
            VALUES(?,?,?,?,?,'pending',?,?,?,?)""",
                (guild, user, alias, games, now, age, gender, birthday, favorite),
            ).lastrowid
            self._log(self.open(guild, number), user, "submitted")
        return self.open(guild, number)

    def revise(self, previous, updated, actor):
        """Yanıtları güncelle. Üyenin kendi düzeltmesi yalnızca istek açıkken kabul edilir."""
        own = actor == previous.user
        changed = [
            label
            for key, label in ANSWERS.items()
            if (getattr(previous, key) or "") != (getattr(updated, key) or "")
        ]
        if own and not changed:
            raise Denied("Henüz bir bilgiyi değiştirmedin.")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.open(previous.guild, previous.id) != previous:
                raise Denied("Başvuru değişti. İnceleme ekranını yeniden aç.")
            if own and not self.archive(previous).correction:
                raise Denied("Bu başvuru için açık bir düzeltme isteği yok.")
            if not changed:
                return previous
            self.db.execute(
                """UPDATE applications SET alias=?,age=?,gender=?,games=?,birthday=?,favorite=?
                WHERE guild=? AND id=? AND state='pending'""",
                (
                    updated.alias,
                    updated.age,
                    updated.gender,
                    updated.games,
                    updated.birthday,
                    updated.favorite,
                    previous.guild,
                    previous.id,
                ),
            )
            if own:
                self._store(previous, correction="")
                self._log(previous, actor, "corrected", ", ".join(changed))
            else:
                self._claim(previous, actor)
                event = "color" if changed == ["Renk"] else "edited"
                self._log(
                    previous,
                    actor,
                    event,
                    (updated.favorite or "Varsayılan") if event == "color" else ", ".join(changed),
                )
        return self.open(previous.guild, previous.id)

    def link(self, request, message):
        """Başvuruya inceleme mesajının kimliğini bağla."""
        with self.db:
            self.db.execute(
                "UPDATE applications SET message=? WHERE id=? AND guild=?",
                (message, request.id, request.guild),
            )

    def from_message(self, guild, message, archived=False):
        """İnceleme mesajından başvuruyu bul."""
        row = self.db.execute(
            "SELECT id FROM applications WHERE guild=? AND message=?", (guild, message)
        ).fetchone()
        if not row:
            raise Denied("Başvuruyu /kayıtlar listesinden aç.")
        return self.get(guild, row[0]) if archived else self.open(guild, row[0])

    def position(self, request):
        """Başvurunun kuyruktaki sırasını getir. En eski başvuru birinci sıradadır."""
        return self.db.execute(
            "SELECT count(*) FROM applications WHERE guild=? AND state='pending' AND id<=?",
            (request.guild, request.id),
        ).fetchone()[0]

    def typical(self, guild):
        """Son 30 günde karara bağlanan son 20 başvurunun ortanca süresi. Üçten azsa None."""
        rows = self.db.execute(
            """SELECT resolved-created FROM applications
            WHERE guild=? AND state IN ('approved','rejected') AND resolved>unixepoch()-2592000
            ORDER BY resolved DESC LIMIT 20""",
            (guild,),
        ).fetchall()
        return median(row[0] for row in rows) if len(rows) >= 3 else None

    def overdue(self, guild, hours):
        """Süresi dolan ve henüz hatırlatılmayan başvuruları bul.

        Üyeden düzeltme beklenirken süre işlemez, düzeltme gelince yeniden başlar.
        """
        rows = self.db.execute(
            """SELECT a.* FROM applications a LEFT JOIN application_archive b
            ON b.application_id=a.id AND b.guild=a.guild
            WHERE a.guild=? AND a.state='pending' AND coalesce(b.correction,'')=''
            AND NOT EXISTS(SELECT 1 FROM application_events e
                WHERE e.guild=a.guild AND e.application_id=a.id AND e.event='reminded')
            AND max(a.created,coalesce((SELECT max(e.created) FROM application_events e
                WHERE e.guild=a.guild AND e.application_id=a.id AND e.event='corrected'),0))<=?
            ORDER BY a.id""",
            (guild, int(time.time()) - 3600 * hours),
        )
        return [Application(*row) for row in rows]

    def finish(self, request, state, actor, reason="", *, details="", **result):
        """Başvuruyu nihai duruma geçir. Kişisel yanıtları sil, işlem bilgisini arşivle."""
        if state not in FINAL:
            raise ValueError(state)
        with self.db:
            changed = self.db.execute(
                """UPDATE applications SET state=?,reviewer=?,reason=?,resolved=?,alias='',games='',age=NULL,gender='',birthday='',favorite=''
            WHERE guild=? AND id=? AND user=? AND state='pending'""",
                (state, actor, reason, int(time.time()), request.guild, request.id, request.user),
            ).rowcount
            if not changed:
                raise Denied("Bu başvuru zaten sonuçlandı.")
            self._store(request, color=request.favorite or "", correction="", **result)
            self._log(request, actor, state, details)

    def queue(self, guild, page=0):
        """Bekleyen başvuruları sırayla getir."""
        count = self.db.execute(
            "SELECT count(*) FROM applications WHERE guild=? AND state='pending'", (guild,)
        ).fetchone()[0]
        page = max(0, min(page, (count - 1) // 10))
        rows = self.db.execute(
            "SELECT * FROM applications WHERE guild=? AND state='pending' ORDER BY id LIMIT 10 OFFSET ?",
            (guild, page * 10),
        )
        return [Application(*row) for row in rows], page, count
