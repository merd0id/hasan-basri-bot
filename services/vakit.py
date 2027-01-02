"""Sunucuda seste ve yazıda geçirilen vaktin basamakları, ödülleri ve haftanın yıldızları."""

import json
from dataclasses import dataclass
from datetime import timedelta

import discord

from core.presentation import progress
from core.theme import GOLD
from database import programs as ledger
from database.store import Denied
from services import programs
from services.canvas import grouped
from services.ranking import Score, duration, today

STEPS = ("Çırağı", "Dostu", "Müdavimi", "Efsanesi")
NUMBERS = ("🥉", "🥈", "🥇", "👑")


# Ses ve yazı merdiveninin ortak tanımı.
# Kullanan: KINDS.
@dataclass(frozen=True)
class Kind:
    title: str
    emoji: str
    field: str  # Ranking puanındaki alan
    unit: int  # Eşiğin bir biriminin puandaki karşılığı
    star: str  # Haftalık rolün adı
    least: int  # Haftanın yıldızı için en az değer

    # Değeri üyeye gösterilecek birimle yazar.
    def show(self, value):
        return duration(value) if self.field == "seconds" else f"{grouped(value)} mesaj"

    # Eşiği kısa biçimde yazar.
    def goal(self, step):
        return f"{grouped(step)} saat" if self.field == "seconds" else f"{grouped(step)} mesaj"


KINDS = {
    "voice": Kind("Ses", "🎧", "seconds", 3600, "🎙️ Haftanın Sesi", 3600),
    "text": Kind("Sohbet", "💬", "messages", 1, "✍️ Haftanın Kalemi", 20),
}
DEFAULTS = {
    "active": False,
    "channel": None,
    "roles": True,
    "voice": [10, 50, 150, 500],
    "text": [250, 1000, 5000, 15000],
    "coins": [100, 250, 750, 2000],
    "star": 250,
}


# Kayıtlı vakit ayarlarını varsayılanlarla tamamlar.
# Çağıran: sweep, status_card, services.setup_panel.
def program(store, gid):
    return DEFAULTS | json.loads(store.get(gid, "time_program") or "{}")


# Basamağın rol adını verir.
# Çağıran: configure, climb, status_card.
def name(kind, step):
    return f"{NUMBERS[step]} {KINDS[kind].title} {STEPS[step]}"


# Değerin kaç basamağı geçtiğini sayar.
# Çağıran: climb, sweep, status_card.
def reached(kind, settings, value):
    return sum(value >= need * KINDS[kind].unit for need in settings[kind])


# Eşikleri sınar, gerekli rolleri açar ve ayarı kaydeder. Eşik değişirse ilk tarama ödülleri
# yatırır, toplu duyuru yapmaz.
# Çağıran: services.setup_panel.
# Kullandığı: services.programs.ready, services.programs.ensure.
async def configure(bot, g, settings):
    from cogs.hub import enabled

    for kind, label in (("voice", "Ses"), ("text", "Yazı")):
        if settings[kind] != sorted(set(settings[kind])):
            raise Denied(f"{label} basamakları sırayla artmalı.")
    if settings["active"]:
        programs.ready(bot, g)
        if not enabled(bot.store, g.id, "rank"):
            raise Denied("Önce seviye modülünü aç.")
        rows = [(f"time_star:{k}", row.star, GOLD, None) for k, row in KINDS.items()]
        if settings["roles"]:
            rows += [
                (f"time_role:{k}:{n}", name(k, n), 0, None)
                for k in KINDS
                for n in range(len(STEPS))
            ]
        await programs.ensure(bot, g, rows)
    bot.store.put(g.id, "time_program", json.dumps(settings))


# Üyenin yeni geçtiği basamakları işaretler ve ödüllerini yatırır.
# Çağıran: sweep.
# Kullandığı: database.programs.claim.
def climb(db, gid, kind, settings, score, paid):
    """Yeni geçilen en yüksek basamağı ve kazanılan parayı döndür."""
    best, earned = None, 0
    for step in range(reached(kind, settings, getattr(score, KINDS[kind].field))):
        coins = settings["coins"][step] if paid else 0
        if ledger.claim(db, gid, score.user, kind, step, coins):
            best, earned = step, earned + coins
    return best, earned


# Geçen haftanın ses ve yazı birincilerini bir kez seçer.
# Çağıran: sweep.
# Kullandığı: services.ranking.Ranking.scores, database.programs.claim.
def stars(bot, g, settings, members, paid):
    """{tür: (üye kimliği, yeni mi, puan)} sözlüğü."""
    db, last = bot.store.db, today() - timedelta(days=today().weekday() + 7)
    step, found, scores = int(last.strftime("%Y%m%d")), {}, None
    for kind, row in KINDS.items():
        known = db.execute(
            "SELECT user FROM time_claims WHERE guild=? AND kind=? AND step=?",
            (g.id, "week-" + kind, step),
        ).fetchone()
        if known:
            found[kind] = (known[0], False, None)
            continue
        if scores is None:
            scores = bot.get_cog("Ranks").data.scores(g.id, "week", last)
        fit = [s for s in scores if s.user in members and getattr(s, row.field) >= row.least]
        if fit:
            top = min(fit, key=lambda s: (-getattr(s, row.field), s.user))
            ledger.claim(db, g.id, top.user, "week-" + kind, step, settings["star"] if paid else 0)
            found[kind] = (top.user, True, top)
    return found


# Yeni basamak geçen üyelerin duyurusunu yazar. Kalabalık taramada tek mesajda en çok on üye
# gösterilir.
# Çağıran: sweep.
def climbed_card(rows):
    lines = [
        f"{m.mention} **{name(kind, step)}** oldu · {KINDS[kind].goal(need)}"
        + (f" · +{coins} BC" if coins else "")
        for m, kind, step, need, coins in rows[:10]
    ]
    if len(rows) > 10:
        lines.append(f"ve {len(rows) - 10} yeni basamak daha")
    return discord.Embed(title="⏳  Vakit basamağı", description="\n".join(lines), color=GOLD)


# Haftanın ses ve yazı birincilerini duyurur.
# Çağıran: sweep.
def stars_card(g, fresh, coins):
    lines = [
        f"{KINDS[kind].star} · <@{uid}> · **{KINDS[kind].show(getattr(score, KINDS[kind].field))}**"
        for kind, (uid, _, score) in fresh.items()
    ]
    if coins:
        lines.append(f"\nBirincilere **{coins} BC** ve bu hafta boyunca özel rol.")
    return discord.Embed(
        title="🌟  Geçen haftanın yıldızları", description="\n".join(lines), color=GOLD
    )


# Basamakları, haftanın yıldızlarını ve rollerini günceller. Program yeni açıldıysa veya eşik
# değiştiyse geçmişteki basamaklar duyurulmadan ödenir.
# Çağıran: cogs.automation.Automation.programs.
# Kullandığı: climb, stars, services.programs.distribute, services.programs.announce.
async def sweep(bot, g):
    from cogs.hub import enabled

    store, settings = bot.store, program(bot.store, g.id)
    ranks = bot.get_cog("Ranks")
    active = bool(settings["active"] and ranks and enabled(store, g.id, "rank"))
    members, scores, holders = {}, {}, {}
    if active:
        members = {m.id: m for m in programs.registered(store, g)}
        scores = {s.user: s for s in ranks.data.scores(g.id) if s.user in members}
        paid = enabled(store, g.id, "games")
        seal = json.dumps([settings["voice"], settings["text"]])
        # İlk tarama yalnızca üye listesi tamken sayılır, geç yüklenen üyeler duyuru yağdırmaz.
        quiet = store.get(g.id, "time_seeded") != seal
        rows = []
        for uid, score in scores.items():
            for kind in KINDS:
                step, coins = climb(store.db, g.id, kind, settings, score, paid)
                if step is not None and not quiet:
                    rows.append((members[uid], kind, step, settings[kind][step], coins))
        if quiet and g.chunked:
            store.put(g.id, "time_seeded", seal)
        if rows:
            await programs.announce(
                g, settings["channel"], [r[0] for r in rows], embed=climbed_card(rows)
            )
        found = stars(bot, g, settings, members, paid)
        holders = {kind: uid for kind, (uid, _, _) in found.items()}
        fresh = {kind: row for kind, row in found.items() if row[1]}
        if fresh:
            people = [members[row[0]] for row in fresh.values()]
            await programs.announce(
                g,
                settings["channel"],
                people,
                embed=stars_card(g, fresh, settings["star"] if paid else 0),
            )
    for kind, row in KINDS.items():

        def ladder(m, kind=kind, field=row.field):
            score = scores.get(m.id)
            if not (active and settings["roles"] and score):
                return None
            step = reached(kind, settings, getattr(score, field)) - 1
            return programs.role_for(store, g, f"time_role:{kind}:{step}") if step >= 0 else None

        def star(m, kind=kind):
            if holders.get(kind) != m.id:
                return None
            return programs.role_for(store, g, f"time_star:{kind}")

        await programs.distribute(bot, g, f"auto:time:{kind}:", ladder)
        await programs.distribute(bot, g, f"auto:week:{kind}:", star)


# Üyenin bugünkü, haftalık ve toplam vaktini, sıradaki basamağını ve haftanın önde gidenlerini
# gösterir.
# Çağıran: cogs.ranks.Ranks.time.
# Kullandığı: program, reached, services.ranking.Ranking.scores.
def status_card(i, ranking, member):
    from core.presentation import command_card

    store, gid = i.client.store, i.guild_id
    settings = program(store, gid)
    spans = {}
    for period in ("day", "week", "all"):
        found = ranking.scores(gid, period, user=member.id)
        spans[period] = found[0] if found else Score(member.id)
    week = ranking.scores(gid, "week")
    card = command_card(i, f"Vakit  ·  {member.display_name}", "Seste ve yazıda geçen vakit.")
    for kind, row in KINDS.items():
        values = {p: getattr(s, row.field) for p, s in spans.items()}
        lines = [
            f"Bugün **{row.show(values['day'])}**",
            f"Bu hafta **{row.show(values['week'])}**",
            f"Toplam **{row.show(values['all'])}**",
        ]
        if settings["active"]:
            step = reached(kind, settings, values["all"])
            if step:
                lines.append(f"Basamak **{name(kind, step - 1)}**")
            if step < len(STEPS):
                need = settings[kind][step]
                lines.append(
                    f"Sıradaki {name(kind, step)} · {row.goal(need)}\n"
                    f"{progress(values['all'], need * row.unit)}"
                )
        card.add_field(name=f"{row.emoji} {row.title}", value="\n".join(lines))
    for row in KINDS.values():
        top = sorted(
            (s for s in week if getattr(s, row.field)),
            key=lambda s: (-getattr(s, row.field), s.user),
        )[:3]
        card.add_field(
            name=f"{row.emoji} Bu hafta önde",
            value="\n".join(
                f"{n}. <@{s.user}> · {row.show(getattr(s, row.field))}"
                for n, s in enumerate(top, 1)
            )
            or "Henüz kayıt yok.",
            inline=False,
        )
    return card.set_footer(
        text="Mesajlar 45 saniyede bir sayılır. Tek başına veya kulaklığın kapalıyken ses süresi işlemez."
    )
