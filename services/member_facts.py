"""Üyelerin yaş, cinsiyet ve oyun bilgisi ile kurucuya açık toplu istatistikler."""

import re
import time
from datetime import datetime, timedelta
from statistics import mean, median

import discord

from database.store import Denied
from services import club, programs, vip
from services.ranking import LOCAL, today
from services.registration import nick_template

GENDERS = ("Kadın", "Erkek", "Diğer")
BANDS = (
    ("13 altı", 0, 12),
    ("13–15", 13, 15),
    ("16–17", 16, 17),
    ("18–20", 18, 20),
    ("21–24", 21, 24),
    ("25–29", 25, 29),
    ("30–39", 30, 39),
    ("40+", 40, 200),
)
TENURE = (
    ("1 aydan az", 30),
    ("1–3 ay", 90),
    ("3–6 ay", 180),
    ("6–12 ay", 365),
    ("1–2 yıl", 730),
    ("2 yıl ve üzeri", 10**9),
)
WINDOW = 30


# Verilen alanları kaydeder, verilmeyen alanlara dokunmaz.
# Çağıran: services.registration.Registry.decide, FactsForm.on_submit, cogs.community.
def save(db, gid, uid, **values):
    """values içinde gender, age ve games bulunabilir."""
    old = read(db, gid, uid) or {"gender": None, "age": None, "games": None, "updated": None}
    row = old | values
    if "age" in values or not row["updated"]:
        row["updated"] = int(time.time())
    with db:
        db.execute(
            "INSERT OR REPLACE INTO member_facts(guild,user,gender,age,games,updated) VALUES(?,?,?,?,?,?)",
            (gid, uid, row["gender"], row["age"], row["games"], row["updated"]),
        )


# Üyenin saklanan bilgilerini okur.
# Çağıran: save, FactsForm.__init__, cogs.community.Community.profile.
def read(db, gid, uid):
    row = db.execute(
        "SELECT gender,age,games,updated FROM member_facts WHERE guild=? AND user=?", (gid, uid)
    ).fetchone()
    return dict(zip(("gender", "age", "games", "updated"), row, strict=True)) if row else None


# Onaylanan başvurunun yaş, cinsiyet ve oyun yanıtlarını saklar. Elle kayıtta yalnızca
# yetkilinin yazdığı yaş bulunur.
# Çağıran: services.registration.Registry.decide.
def remember(db, gid, uid, request, age=None):
    answers = {
        "gender": getattr(request, "gender", None),
        "age": getattr(request, "age", None) or age,
        "games": getattr(request, "games", None),
    }
    if answers := {key: value for key, value in answers.items() if value}:
        save(db, gid, uid, **answers)


# Üyenin isteğiyle bilgileri boşaltır. Boş satır kalır, yoksa yaş eski takma addan yeniden
# okunurdu.
# Çağıran: cogs.community.Community.profile.
def clear(db, gid, uid):
    with db:
        db.execute(
            "INSERT OR REPLACE INTO member_facts(guild,user,updated) VALUES(?,?,?)",
            (gid, uid, int(time.time())),
        )


# Üyenin bıraktığı oyun tercihini form yanıtından da çıkarır.
# Çağıran: cogs.community.Community.profile.
def drop_game(db, gid, uid, name):
    old = read(db, gid, uid)
    if old and old["games"]:
        games = [x for x in old["games"].split(", ") if x != name]
        save(db, gid, uid, games=", ".join(games) or None)


# Sunucudan ayrılan üyenin satırını tamamen siler.
# Çağıran: cogs.registration.Registration.on_member_remove, tidy.
def forget(db, gid, uid):
    with db:
        db.execute("DELETE FROM member_facts WHERE guild=? AND user=?", (gid, uid))


# Bot kapalıyken ayrılan üyelerin bilgilerini temizler. Üye listesi eksikse bekler.
# Çağıran: cogs.automation.Automation.programs.
def tidy(bot, g):
    if not g.chunked:
        return
    for (uid,) in bot.store.db.execute(
        "SELECT user FROM member_facts WHERE guild=?", (g.id,)
    ).fetchall():
        if not g.get_member(uid):
            forget(bot.store.db, g.id, uid)


# Yaşın yazıldığı günden bu yana geçen tam yılları ekler.
# Çağıran: people, FactsForm.__init__.
def current_age(age, updated):
    if not age:
        return None
    start, now = datetime.fromtimestamp(updated, LOCAL).date(), today()
    return age + now.year - start.year - ((now.month, now.day) < (start.month, start.day))


# Takma ad şablonunu okunabilir bir desene çevirir.
# Çağıran: nick_parts, nick_ages.
def nick_pattern(template):
    return re.compile(
        re.escape(template)
        .replace(re.escape("{adı}"), "(?P<alias>.+)")
        .replace(re.escape("{yaş}"), r"(?P<age>\d{1,2})")
        .strip()
    )


# Takma adı isim ve yaşa ayırır. Ad şablona uymuyorsa ikisi de bilinmiyor sayılır.
# Çağıran: services.member_record.values.
# Kullandığı: nick_pattern.
def nick_parts(template, nick):
    match = nick_pattern(template).fullmatch(nick or "")
    if not match:
        return "", None
    found = match.groupdict()
    return found["alias"].strip(), int(found.get("age") or 0) or None


# Bilgisi saklanmayan eski üyelerin yaşını onayda verilen takma addan okur. Şablonda {yaş}
# yoksa veya ad uymuyorsa yaş bilinmiyor sayılır.
# Çağıran: people.
# Kullandığı: nick_pattern.
def nick_ages(store, gid):
    """{üye: güncel yaş} sözlüğü."""
    template = nick_template(store, gid)
    if "{yaş}" not in template:
        return {}
    pattern = nick_pattern(template)
    found = {}
    for uid, nick, resolved in store.db.execute(
        """SELECT a.user,r.nickname,a.resolved FROM applications a
        JOIN application_archive r ON r.application_id=a.id
        WHERE a.guild=? AND a.state='approved' AND r.nickname<>'' ORDER BY a.id""",
        (gid,),
    ):
        match = pattern.fullmatch(nick)
        if match and int(match["age"]) >= 13 and resolved:
            found[uid] = current_age(int(match["age"]), resolved)
    return found


# Kayıtlı üyelerin bilgilerini tek listede toplar. Oyunlar form yanıtı ile taşınan oyun
# rollerinin birleşimidir.
# Çağıran: report.
# Kullandığı: nick_ages, current_age, services.programs.registered.
def people(bot, g):
    store = bot.store
    saved = {
        uid: row
        for uid, *row in store.db.execute(
            "SELECT user,gender,age,games,updated FROM member_facts WHERE guild=?", (g.id,)
        )
    }
    ages = nick_ages(store, g.id)
    roles = {
        role.id: game for game in club.GAMES if (role := club.role_for(store, g, "game_" + game))
    }
    rows = []
    for m in programs.registered(store, g):
        gender, age, games, updated = saved.get(m.id) or (None, None, None, 0)
        rows.append(
            {
                "member": m,
                "gender": gender if gender in GENDERS else None,
                "age": current_age(age, updated) if m.id in saved else ages.get(m.id),
                "games": {x for x in (games or "").split(", ") if x}
                | {roles[r.id] for r in m.roles if r.id in roles},
            }
        )
    return rows


# Yaşın hangi aralığa düştüğünü bulur.
# Çağıran: report.
def band(age):
    return next((label for label, low, high in BANDS if age and low <= age <= high), None)


# Üyeleri cinsiyete göre sayar. Son sayı cinsiyetini belirtmeyenlerdir.
# Çağıran: report.
def split(rows):
    return [sum(r["gender"] == x for r in rows) for x in (*GENDERS, None)]


# Grubun üye başına 30 günlük ses ve mesaj ortalamasını hesaplar.
# Çağıran: report.
def habit(label, rows, activity):
    spent = [activity.get(r["member"].id, (0, 0)) for r in rows]
    return [
        label,
        len(rows),
        round(mean(s[0] for s in spent)),
        round(mean(s[1] for s in spent), 1),
    ]


# Kurucu panelindeki üye profili raporunu üretir. Hiçbir satır tek bir üyenin yanıtını
# adıyla göstermez.
# Çağıran: services.stats_report.panel.
# Kullandığı: people, split, habit, services.vip.tier.
def report(bot, g):
    rows = people(bot, g)
    since = (today() - timedelta(days=WINDOW - 1)).isoformat()
    activity = {
        uid: (seconds, messages)
        for uid, seconds, messages in bot.store.db.execute(
            "SELECT user,sum(seconds),sum(messages) FROM rank_daily WHERE guild=? AND day>=? GROUP BY user",
            (g.id, since),
        )
    }
    ages = [r["age"] for r in rows if r["age"]]
    bands = {label: [r for r in rows if band(r["age"]) == label] for label, _, _ in BANDS}
    sexes = {label: [r for r in rows if r["gender"] == label] for label in GENDERS}
    games = {name: [r for r in rows if name in r["games"]] for name in club.GAMES}
    now, tenure, last = discord.utils.utcnow(), [], 0
    days = [(now - r["member"].joined_at).days for r in rows if r["member"].joined_at]
    for label, limit in TENURE:
        tenure.append([label, sum(last <= d < limit for d in days)])
        last = limit
    boosters = [key for r in rows if (key := vip.tier(r["member"]))]
    return {
        "view": "members",
        "total": len(rows),
        "answered": {
            "gender": sum(bool(r["gender"]) for r in rows),
            "age": len(ages),
            "games": sum(bool(r["games"]) for r in rows),
        },
        "genders": [*GENDERS, "Belirtmedi"],
        "gender": split(rows),
        "age": {
            "mean": round(mean(ages), 1),
            "median": round(median(ages), 1),
            "low": min(ages),
            "high": max(ages),
        }
        if ages
        else None,
        "bands": [[label, *split(found)] for label, found in bands.items()],
        "games": sorted(
            ([name, *split(found)] for name, found in games.items() if found),
            key=lambda r: (-sum(r[1:]), r[0]),
        ),
        "habits": {
            "gender": [habit(k, v, activity) for k, v in sexes.items() if v],
            "age": [habit(k, v, activity) for k, v in bands.items() if v],
        },
        "tenure": tenure,
        "boost": {
            "count": g.premium_subscription_count or 0,
            "people": len(boosters),
            "tiers": [[row[1], boosters.count(key)] for key, row in vip.TIERS.items()],
        },
        "window": WINDOW,
    }


# Üyenin yaş, cinsiyet ve oyunlarını değiştirdiği form. Boş bırakılan alan silinir.
# Kullanan: cogs.community.Community.profile.
class FactsForm(discord.ui.Modal, title="Profil bilgilerin"):
    def __init__(self, db, gid, uid):
        super().__init__(timeout=600)
        old = read(db, gid, uid) or {"gender": None, "age": None, "games": None, "updated": 0}
        games = (old["games"] or "").split(", ")
        age = current_age(old["age"], old["updated"])
        self.age = discord.ui.TextInput(
            required=False, max_length=3, default=str(age) if age else None, placeholder="Örn. 24"
        )
        self.gender = discord.ui.Select(
            required=False,
            min_values=0,
            max_values=1,
            options=[discord.SelectOption(label=x, default=x == old["gender"]) for x in GENDERS],
        )
        self.games = discord.ui.Select(
            required=False,
            min_values=0,
            max_values=len(club.GAMES),
            options=[discord.SelectOption(label=x, default=x in games) for x in club.GAMES],
        )
        self.add_item(
            discord.ui.Label(
                text="Yaş",
                description="Üç alanı da yalnızca sunucu sahibi görür ve istatistikte kullanır.",
                component=self.age,
            )
        )
        self.add_item(discord.ui.Label(text="Cinsiyet", component=self.gender))
        self.add_item(discord.ui.Label(text="Oynadığın oyunlar", component=self.games))

    async def on_error(self, i, exc):
        from core.errors import error

        await error(i, exc)

    async def on_submit(self, i):
        from core.ui import reply

        text = self.age.value.strip()
        if text and not (text.isascii() and text.isdecimal() and 1 <= int(text) <= 120):
            raise Denied("Yaşını 1 ile 120 arasında sayı olarak yaz veya boş bırak.")
        save(
            i.client.store.db,
            i.guild_id,
            i.user.id,
            age=int(text) if text else None,
            gender=self.gender.values[0] if self.gender.values else None,
            games=", ".join(self.games.values) or None,
        )
        await reply(i, "Profil bilgilerin", "Kaydedildi. Silmek için **/profil bilgi:Sil** kullan.")
