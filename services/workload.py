"""Tek iş kuyruğu. Bildirim, talep, başvuru ve itirazları önceliğe göre sıralar, sahiplerini yönetir.

Web paneli ve /yetkili ekranı aynı işlevleri çağırır. Talep ve başvurunun sahibi kendi tablosunda,
bildirim ve itirazın sahibi work_claims tablosunda durur.
"""

import hashlib
import json
import time
from contextlib import suppress
from dataclasses import dataclass

import discord

from core.audit import audit_event
from core.panel_actor import PanelInteraction, plain
from core.permissions import staff_level
from database import staff
from database.store import Denied
from services.case_panel import OPEN
from services.member_panel import avatar, name_of

HOUR = 3600


# Bir iş türünün sayfasını, simgesini, adını ve en geç ne zaman ele alınması gerektiğini tutar.
# Kullanan: KINDS.
@dataclass(frozen=True)
class Kind:
    page: str
    icon: str
    label: str
    limit: int


KINDS = {
    "report": Kind("reports", "alert", "Mesaj bildirimi", 2 * HOUR),
    "ticket": Kind("tickets", "ticket", "Destek talebi", 12 * HOUR),
    "case": Kind("cases", "gavel", "İçerik kaydı", 24 * HOUR),
    "application": Kind("applications", "form", "Üyelik başvurusu", 24 * HOUR),
}


# Kuyruktaki tek iş. rank 0 ilgilenilmesi gereken, 1 üyeyi bekleyen, 2 başkasının baktığı iştir.
# Kullanan: reports, tickets, cases, applications.
@dataclass
class Work:
    kind: str
    ref: int
    title: str
    detail: str
    user: int
    created: int
    owner: int | None = None
    number: int = 0
    priority: bool = False
    waiting: bool = False
    tags: tuple = ()
    url: str = ""
    left: bool = False

    @property
    def due(self):
        """Ele alınması gereken son an."""
        return self.created + KINDS[self.kind].limit

    @property
    def late(self):
        return not self.waiting and self.due <= time.time()

    # Başkasının işi sona iner. Kalanlar gecikme, öncelik ve süreye göre dizilir.
    # Çağıran: rows.
    def order(self, viewer):
        rank = 2 if self.owner and self.owner != viewer else int(self.waiting)
        return rank, not self.late, not self.priority, self.due, self.ref


# İş türüyle ilgilenmek için gereken yetki.
NEEDS = {
    "report": ("reports", "claim"),
    "ticket": ("tickets", "claim"),
    "case": ("member", "review"),
    "application": ("applications", "claim"),
}


# Yetkilinin kuyrukta görebildiği iş türlerini verir. /komutayar ile konan rol şartı da sayılır.
# Çağıran: rows, entry, give.
# Kullandığı: services.staff_panel.rights.
def visible(bot, g, actor, level):
    """Düzeye açık iş türleri."""
    from services.staff_panel import rights

    can = rights(bot, g, actor, level)
    return {kind for kind, (area, op) in NEEDS.items() if op in can[area]}


# Aynı mesajın bildirimlerini tek iş sayar. Kişi kendi mesajının bildirimini görmez, kurucu görür.
# Çağıran: rows.
def reports(bot, g, viewer, level):
    db, owners = bot.store.db, staff.claims(bot.store.db, g.id, "report")
    for number, count, message, author, channel, reason, created, deleted in db.execute(
        """SELECT min(id),count(*),message,author,channel,reason,created,deleted FROM reports
        WHERE guild=? AND state='open' GROUP BY message""",
        (g.id,),
    ):
        if author == viewer and level != "owner":
            continue
        room = getattr(g.get_channel_or_thread(channel), "name", "Silinmiş kanal")
        yield Work(
            "report",
            message,
            reason,
            f"#{room}",
            author,
            created,
            owners.get(message),
            number,
            count > 1,
            tags=(*([f"{count} kişi bildirdi"] if count > 1 else []),),
            url="" if deleted else f"https://discord.com/channels/{g.id}/{channel}/{message}",
        )


# İlk yanıtı bekleyen talepleri ve kişinin üstlendiği yanıtlanmış talepleri verir.
# Çağıran: rows.
def tickets(bot, g, viewer, level):
    for channel, user, topic, handler, priority, opened, answered in bot.store.db.execute(
        """SELECT t.channel,t.user,t.category,t.handler,t.priority,s.opened,s.first_reply
        FROM tickets t LEFT JOIN hb_support s ON s.channel=t.channel WHERE t.guild=?""",
        (g.id,),
    ):
        if answered and handler != viewer:
            continue
        yield Work(
            "ticket",
            channel,
            topic,
            "Yanıtlandı" if answered else "İlk yanıtı bekliyor",
            user,
            opened or int(discord.utils.snowflake_time(channel).timestamp()),
            handler,
            priority=bool(priority),
            waiting=bool(answered),
            url=f"https://discord.com/channels/{g.id}/{channel}",
        )


# Karar bekleyen içerik kayıtlarını ve itirazları verir. Kişinin kendi kaydı listelenmez.
# Çağıran: rows.
def cases(bot, g, viewer, level):
    db, owners = bot.store.db, staff.claims(bot.store.db, g.id, "case")
    for number, target, reason, created, appealed, channel, message in db.execute(
        f"""SELECT c.id,c.target,c.reason,c.created,r.appealed,r.channel,r.message
        FROM cases c JOIN content_reviews r ON r.case_id=c.id
        WHERE c.guild=? AND {OPEN} AND c.target!=?""",
        (g.id, viewer),
    ):
        yield Work(
            "case",
            number,
            plain(g, reason),
            "İtiraz" if appealed == 1 else "İçerik incelemesi",
            target,
            int(created),
            owners.get(number),
            number,
            appealed == 1,
            url=f"https://discord.com/channels/{g.id}/{channel}/{message}" if message else "",
        )


# Bekleyen başvuruları verir. Üyeden düzeltme beklenen başvuru gecikmiş sayılmaz.
# Çağıran: rows.
def applications(bot, g, viewer, level):
    for number, user, alias, created, owner, correction in bot.store.db.execute(
        """SELECT a.id,a.user,a.alias,a.created,x.claimed_by,x.correction FROM applications a
        LEFT JOIN application_archive x ON x.application_id=a.id
        WHERE a.guild=? AND a.state='pending'""",
        (g.id,),
    ):
        yield Work(
            "application",
            number,
            alias,
            "Üyeden düzeltme bekleniyor" if correction else "Karar bekliyor",
            user,
            created,
            owner,
            number,
            waiting=bool(correction),
        )


SOURCES = {"report": reports, "ticket": tickets, "case": cases, "application": applications}


# Kişinin görebildiği bütün işleri sıralı verir. İş başkasındaysa listenin sonuna iner.
# Çağıran: listing, summary, entry, upcoming, services.staff_team.load.
def rows(bot, g, viewer, level):
    """Öncelik sırasına dizilmiş iş listesi."""
    kinds = visible(bot, g, viewer, level)
    found = []
    for key in KINDS:
        if key in kinds:
            found += SOURCES[key](bot, g, viewer, level)
    for work in found:
        # Ekipten ayrılan kişinin işi sahipsiz sayılır.
        holder = g.get_member(work.owner) if work.owner else None
        if work.owner and not (holder and staff_level(bot.store, g, holder)):
            work.owner, work.left = None, True
    return sorted(found, key=lambda w: w.order(viewer))


# İşi adlarla birlikte tarayıcı biçimine çevirir.
# Çağıran: listing, services.staff_panel.home.
def view(g, work, viewer):
    kind, mine = KINDS[work.kind], work.owner == viewer
    return {
        "kind": work.kind,
        "ref": str(work.ref),
        "number": work.number,
        "page": kind.page,
        "icon": kind.icon,
        "label": kind.label,
        "title": work.title,
        "detail": work.detail,
        "user": str(work.user),
        "name": name_of(g, work.user),
        "avatar": avatar(g.get_member(work.user)),
        "created": work.created,
        "due": work.due,
        "late": work.late,
        "waiting": work.waiting,
        "priority": work.priority,
        "tags": list(work.tags),
        "owner": name_of(g, work.owner) if work.owner else "",
        "mine": mine,
        "url": work.url,
    }


# Kuyruk sayfasının verisini hazırlar. Devretme menüsü için ekibi de ekler.
# Çağıran: cogs.dashboard.Dashboard.manage, services.staff_panel.read.
# Kullandığı: rows, view, colleagues.
def listing(bot, g, viewer, level):
    found = rows(bot, g, viewer, level)
    return {
        "rows": [view(g, work, viewer) for work in found[:200]],
        "total": len(found),
        "staff": colleagues(bot, g, viewer),
        "manage": level != "mod",
    }


# Menü rozetini ve listenin özet kodunu verir. Kod değişince açık kuyruk sayfası yenilenir.
# Çağıran: services.live_panel.counts, services.staff_panel.live.
def summary(bot, g, viewer, level):
    found = rows(bot, g, viewer, level)
    state = [(w.kind, w.ref, w.owner, w.late, w.priority, w.waiting) for w in found]
    return {
        "work": sum(w.order(viewer)[0] == 0 for w in found),
        "workMark": hashlib.sha256(json.dumps(state).encode()).hexdigest()[:16],
    }


# Ekipteki diğer kişileri verir. İzindekiler adının yanında belirtilir ve iş devralamaz.
# Çağıran: listing, services.staff_team.overview, cogs.staff.
def colleagues(bot, g, viewer=0):
    """[kimlik, görünen ad] çiftleri."""
    resting = staff.away(bot.store.db, g.id)
    return [
        [str(m.id), m.display_name + (" · izinli" if m.id in resting else "")]
        for m in members(bot, g)
        if m.id != viewer
    ]


# Kurucu, yönetici ve moderatörleri tek listede toplar.
# Çağıran: colleagues, services.staff_team.overview.
# Kullandığı: core.permissions.admin_role.
def members(bot, g):
    from core.permissions import admin_role

    roles, found = bot.store.roles(g.id), {}
    if owner := g.get_member(g.owner_id):
        found[owner.id] = owner
    for role in (admin_role(bot.store, g), g.get_role(roles[0]) if roles else None):
        for member in getattr(role, "members", []):
            if not member.bot:
                found.setdefault(member.id, member)
    return list(found.values())[:100]


# Başka yetkilinin üstlendiği bildirim veya itiraza moderatörün karışmasını engeller. Kurucu ve
# yönetici devralmadan da sonuçlandırabilir, yetkiden düşen kişinin üstlenmesi sayılmaz.
# Çağıran: services.reports.find, cogs.content_guard.conclude.
def guard(store, g, kind, ref, user):
    """İş başka bir yetkilideyse Denied yükselt."""
    owner = staff.holder(store.db, g.id, kind, ref)
    if not owner or owner == user.id or staff_level(store, g, user) in ("owner", "admin"):
        return
    member = g.get_member(owner)
    if member and staff_level(store, g, member):
        raise Denied(f"Bu işle {member.display_name} ilgileniyor. Bitince listeden düşer.")


# Kimliği verilen işi kişinin kendi kuyruğunda arar. Görmediği işe dokunamaz.
# Çağıran: claim, release, give, cogs.staff.
def entry(bot, g, actor, level, kind, ref):
    """Kuyruktaki güncel iş."""
    for work in rows(bot, g, actor, level):
        if work.kind == kind and str(work.ref) == str(ref):
            return work
    raise Denied("Bu iş sonuçlanmış veya sana kapalı. Listeyi yenile.")


# Kişinin talep işlemini komutla aynı kurallardan geçirir.
# Çağıran: claim, give.
# Kullandığı: services.staff_panel.ticket_channel, cogs.events.Events.ticket.
async def ticket(bot, g, actor, work, operation, member=None):
    from services.staff_panel import ticket_channel

    channel = ticket_channel(bot, g, actor, {"channel": str(work.ref)})
    cog = bot.get_cog("Events")
    await cog.ticket.callback(cog, PanelInteraction(bot, g, actor, channel), operation, üye=member)


# Başvurunun sahibini kilit altında değiştirir ve Discord kartını yeniler.
# Çağıran: claim, release, give.
# Kullandığı: database.registration.Applications.assign, cogs.registration.Registration.refresh_card.
async def application(bot, g, actor, work, user):
    cog = bot.get_cog("Registration")
    async with cog.registry.locks[g.id, work.user]:
        row = cog.requests.open(g.id, work.ref)
        if user == actor:
            cog.requests.claim(row, actor)
        else:
            cog.requests.assign(row, actor, user)
        await cog.refresh_card(g, row)


# Bildirimin Discord kartındaki sahibini yeniler ve işlemi loga yazar.
# Çağıran: claim, release, give.
# Kullandığı: services.reports.mark_owner, core.audit.audit_event.
async def mark(bot, g, actor, work, note):
    from services.reports import mark_owner

    if work.kind == "report":
        await mark_owner(bot, g, work.ref)
    await audit_event(
        bot,
        g,
        f"{KINDS[work.kind].label} · #{work.number} · {note}",
        "moderation",
        actor_id=actor,
        title="İş sahibi değişti",
    )


# İşi kişinin üstüne yazar. Moderatör başkasının işini alamaz, kurucu ve yönetici devralabilir.
# Çağıran: act, cogs.staff, services.reports.ReportAction.
# Kullandığı: entry, ticket, application, mark.
async def claim(bot, g, actor, level, kind, ref, take=False):
    """İşi üstlen. Başkasının işi yalnızca take açıkken alınır."""
    work = entry(bot, g, actor, level, kind, ref)
    if work.owner == actor:
        raise Denied("Bu iş zaten sende.")
    if work.owner and (level == "mod" or not take):
        # Liste açıkken başkası üstlenmiş olabilir. İş farkında olmadan elinden alınmaz.
        raise Denied(f"Bu işle {name_of(g, work.owner)} ilgileniyor.")
    if kind == "ticket":
        operation = "devret" if work.owner or work.left else "üstlen"
        await ticket(bot, g, actor, work, operation, g.get_member(actor))
    elif kind == "application":
        await application(bot, g, actor, work, actor)
    else:
        staff.hold(bot.store.db, g.id, kind, work.ref, actor)
        await mark(bot, g, actor, work, "Üstlenildi")
    return "İş sende."


# Kişinin kendi işini, yönetici ve kurucuda herkesin işini sıraya geri koyar.
# Çağıran: act, hand_over, cogs.staff, services.reports.ReportAction.
# Kullandığı: entry, owned, drop_owner.
async def release(bot, g, actor, level, kind, ref):
    """İşi bırak."""
    work = entry(bot, g, actor, level, kind, ref)
    owned(work, actor, level)
    await drop_owner(bot, g, actor, work)
    return "İş sıraya döndü."


# Sahibi olmayan iş bırakılamaz. Moderatör yalnızca kendi işine dokunur.
# Çağıran: release, give.
def owned(work, actor, level):
    if level == "mod" and work.owner != actor:
        raise Denied("Yalnızca kendi işini bırakabilir veya devredebilirsin.")


# İşin sahibini yetki denetimi olmadan siler. İzne çıkan kişinin işleri de buradan boşa düşer.
# Çağıran: release, services.staff_team.empty.
async def drop_owner(bot, g, actor, work):
    db = bot.store.db
    if not work.owner:
        raise Denied("Bu işi üstlenen yok.")
    if work.kind == "ticket":
        with db:
            db.execute(
                "UPDATE tickets SET handler=NULL WHERE guild=? AND channel=?", (g.id, work.ref)
            )
        bot.store.put(g.id, f"claim:{work.ref}", None)
        if channel := g.get_channel(work.ref):
            with suppress(discord.HTTPException):
                await channel.send("↩️ Talebin sırada. Boştaki bir yetkili ilgilenecek.")
    elif work.kind == "application":
        await application(bot, g, actor, work, None)
        return
    else:
        staff.drop(db, g.id, work.kind, work.ref)
    await mark(bot, g, actor, work, "Sıraya döndü")


# İşi başka yetkiliye verir. Alacak kişinin yetkisi, izni ve işin konusu olup olmadığı denetlenir.
# Çağıran: act, hand_over, cogs.staff.
# Kullandığı: entry, owned, visible, ticket, application, mark,
# database.staff.note.
async def give(bot, g, actor, level, kind, ref, uid, announce=True):
    """İşi devret. announce kapalıysa alıcıya not bırakılmaz."""
    work = entry(bot, g, actor, level, kind, ref)
    owned(work, actor, level)
    member = g.get_member(uid)
    target = staff_level(bot.store, g, member) if member and not member.bot else None
    if not target or uid == work.user:
        raise Denied("Ekipten uygun bir yetkili seç.")
    if uid == work.owner:
        raise Denied("Bu iş zaten o kişide.")
    if uid in staff.away(bot.store.db, g.id):
        raise Denied(f"{member.display_name} şu anda izinde. Başka birini seç.")
    if kind not in visible(bot, g, uid, target):
        raise Denied(f"{member.display_name} bu tür işlere bakamıyor.")
    if kind == "ticket":
        await ticket(bot, g, actor, work, "devret", member)
    elif kind == "application":
        await application(bot, g, actor, work, uid)
    else:
        staff.hold(bot.store.db, g.id, kind, work.ref, uid)
        await mark(bot, g, actor, work, f"Yeni sahibi <@{uid}>")
    if announce:
        text = f"{KINDS[kind].label} sana devredildi: {work.title}"
        staff.note(bot.store.db, g.id, actor, uid, text[:500])
    return f"İş {member.display_name} adlı yetkiliye geçti."


# Paneldeki kuyruk düğmelerini ilgili işleve yönlendirir.
# Çağıran: cogs.dashboard.Dashboard.manage, services.staff_panel.act.
# Kullandığı: claim, release, give, services.panel_fields.snowflake.
async def act(bot, g, actor, level, data):
    """Kuyruktaki tek işin sahibini değiştir."""
    from services.panel_fields import snowflake

    op, kind, ref = data.get("op"), data.get("kind"), data.get("ref")
    if kind not in KINDS or not isinstance(ref, str):
        raise Denied("Listeden bir iş seç.")
    if op == "claim":
        return await claim(bot, g, actor, level, kind, ref, data.get("take") is True)
    if op == "release":
        return await release(bot, g, actor, level, kind, ref)
    if op == "give":
        uid = snowflake(data.get("member"))
        return await give(bot, g, actor, level, kind, ref, uid)
    raise Denied("Geçersiz işlem.")
