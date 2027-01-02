"""Yönetici ve moderatörün web panelindeki ekranları.

Burada adı geçmeyen her istek reddedilir. Sunucu ayarı, kanal, rol, ekonomi, içerik ve site
işlemleri bilerek listeye alınmadı. Bunlar yalnızca kurucunun panelindedir.
"""

import json
import time

import discord

from core.audit import audit_event
from core.panel_actor import PanelInteraction, plain
from core.permissions import admin_role, check_target, staff_level
from database.store import Denied
from services import case_panel, live_panel, member_panel, panel_home, staff_team, workload
from services.moderation import ACTION_LABELS, STATUS_LABELS
from services.panel_fields import Field, parse, snowflake

LEVELS = {"mod": "Moderatör", "admin": "Yönetici"}
TITLES = {**LEVELS, "owner": "Kurucu"}
SWITCH = {"mod": "panel_mod", "admin": "panel_admin"}
PAGES = {
    "mod": ("staffHome", "work", "roster", "reports", "tickets", "cases", "team"),
    "admin": (
        "staffHome",
        "work",
        "applications",
        "reports",
        "tickets",
        "roster",
        "banned",
        "cases",
        "team",
    ),
}
# İşlem ve karşılık gelen komut. /komutayar ile konan rol şartı panelde de geçerlidir.
MOD = {
    "member": {
        "warn": "uyar",
        "note": "notekle",
        "nick": "isimdeğiştir",
        "timeout": "sustur",
        "untimeout": "susturmakaldır",
        "move": "sesyönet",
        "disconnect": "sesyönet",
        "review": "sicil",
    },
    "tickets": dict.fromkeys(
        ("claim", "extend", "priority", "lock", "unlock", "note", "close", "reply"), "talep"
    ),
    "reports": {
        "warn": "uyar",
        "timeout": "sustur",
        "delete": None,
        "close": None,
        "claim": None,
    },
    "applications": {},
}
ADMIN = {
    "member": MOD["member"]
    | {
        "approve": "onayla",
        "kick": "at",
        "ban": "yasakla",
        "unban": "yasakkaldır",
        "revoke": "uyarısil",
    },
    "tickets": MOD["tickets"] | dict.fromkeys(("assign", "transfer", "add", "remove"), "talep"),
    "reports": MOD["reports"],
    "applications": dict.fromkeys(
        ("approve", "reject", "correction", "note", "voice", "claim"), "kayıtlar"
    ),
}
# Kurucu kendi panelini kullanır. Buradaki satırı yalnızca /yetkili ekranı ve iş kuyruğu okur.
RIGHTS = {"mod": MOD, "admin": ADMIN, "owner": ADMIN}
MINUTES = {"mod": 1440, "admin": 10080, "owner": 40320}
READS = {"live", "home", "members", "member", "desk", "conversation", "cases", "work", "team"}
WRITES = {"memberAct", "deskAct", "ticketReply", "workAct", "teamAct"}
ACTIONS = READS | WRITES
# Üye kartında yetkiliye giden alanlar. Bakiye ve davet bilgileri gönderilmez.
CARD = [
    "id",
    "name",
    "username",
    "avatar",
    "bot",
    "created",
    "present",
    "banned",
    "level",
    "messages",
    "voiceHours",
    "days",
    "warnings",
    "reasons",
    "cases",
    "joined",
    "timeout",
    "voice",
    "owner",
    "nick",
    "registered",
    "staff",
    "roles",
]
FIELDS = ("op", "member", "reason", "minutes", "name", "channel", "case", "erase", "decision")
MONTH = 30 * 86400


# Kişinin panel düzeyini güncel rol ve ayarlara göre bulur. Rolü alınan veya acil durumda erişimi
# duran yetkili eski oturumla devam edemez.
# Çağıran: cogs.dashboard.Dashboard.level.
# Kullandığı: core.permissions.staff_level.
def level_of(store, g, uid):
    """Panele girebilen yetkilinin düzeyi. Her istekte yeniden hesaplanır."""
    if uid == g.owner_id:
        return "owner"
    member = g.get_member(uid)
    if not member or getattr(member, "bot", False) or store.get(g.id, "emergency"):
        return None
    level = staff_level(store, g, member)
    if level and store.get(g.id, SWITCH[level]) == "1":
        return level
    # Yönetici girişi kapalıysa kişi, ayrıca taşıdığı moderatör rolüyle girebilir.
    roles = store.roles(g.id)
    if level == "admin" and member.get_role(roles[0]) and store.get(g.id, SWITCH["mod"]) == "1":
        return "mod"
    return None


# Düzeye ait işlemleri komut sınırlarına göre süzer. Tarayıcı yalnızca izinli düğmeleri gösterir,
# sunucu da aynı listeyle karar verir.
# Çağıran: require, state, member_card.
def rights(bot, g, actor, level):
    """Yetkilinin o anda kullanabildiği işlemler."""
    member = None if level == "owner" else g.get_member(actor)

    # Komuta özel rol şartı varsa kişinin o rolü taşıdığını doğrular. Şart yoksa işlem serbesttir.
    # Çağıran: rights.
    def free(command):
        if level == "owner" or not command:
            return True
        raw = bot.store.get(g.id, f"policy:{command}")
        role = json.loads(raw)[0] if raw else None
        return not role or bool(member and member.get_role(role))

    return {
        area: [op for op, command in ops.items() if free(command)]
        for area, ops in RIGHTS[level].items()
    }


# İşlem yetkilinin güncel listesinde değilse reddeder. Tarayıcıda gizli düğmenin elle çağrılmasını
# engeller.
# Çağıran: reply, member_act, desk_act.
# Kullandığı: rights, database.store.Denied.
def require(bot, g, actor, level, area, op):
    if not isinstance(op, str) or op not in rights(bot, g, actor, level).get(area, ()):
        raise Denied("Bu işlem için yetkin yok.")


# Yetkili paneli açılırken kişi, sayfa, işlem ve süre sınırlarını hazırlar. Kurucuya özel ayarları
# yanıta koymaz.
# Çağıran: cogs.dashboard.Dashboard.staff, cogs.dashboard.Dashboard.api.
# Kullandığı: rights, services.member_panel.avatar, live.
def state(bot, g, actor, level):
    member = g.get_member(actor)
    return {
        "name": g.name,
        "guildId": str(g.id),
        "level": level,
        "title": LEVELS[level],
        "pages": PAGES[level],
        "can": rights(bot, g, actor, level),
        "maxMinutes": MINUTES[level],
        "me": {
            "id": str(actor),
            "name": member.display_name,
            "avatar": member_panel.avatar(member),
        },
        "live": live(bot, g, actor, level),
    }


# Yetkilinin rozet sayılarını ve bildirimlerini toplar. Kendi mesajı hakkındaki şikâyet, bildireni
# açığa çıkarmasın diye ayıklanır.
# Çağıran: cogs.dashboard.Dashboard.staff, state, home, read.
# Kullandığı: services.panel_home.notices.
def live(bot, g, actor, level):
    """Rozet sayıları ve zil. Yetkilinin açamadığı sayfalar hiç gönderilmez."""
    db = bot.store.db

    # Sunucu kimliğini sorguya ekleyip tek sayı döndürür. Rozet sayımlarında aynı okuma kodunun
    # yazılmasını önler.
    # Çağıran: live.
    def one(query, *args):
        return db.execute(query, (g.id, *args)).fetchone()[0]

    # Yetkili, kendi mesajı hakkındaki bildirimi ve bildireni görmez.
    own = {
        f"report:{ident}"
        for (ident,) in db.execute(
            "SELECT id FROM reports WHERE guild=? AND state='open' AND author=?", (g.id, actor)
        )
    }
    data = {
        "tickets": one("SELECT count(*) FROM tickets WHERE guild=?"),
        "waiting": one(
            """SELECT count(*) FROM tickets t LEFT JOIN hb_support s ON s.channel=t.channel
            WHERE t.guild=? AND s.first_reply IS NULL"""
        ),
        "reports": one(
            """SELECT count(DISTINCT message) FROM reports
            WHERE guild=? AND state='open' AND author!=?""",
            actor,
        ),
        "appeals": case_panel.pending(db, g.id, actor)[0],
        **workload.summary(bot, g, actor, level),
        "notices": [
            row
            for row in panel_home.notices(bot, g, actor)
            if row[5] in PAGES[level] and row[0] not in own
        ],
    }
    if level == "admin":
        data["pending"] = one("SELECT count(*) FROM applications WHERE guild=? AND state='pending'")
    return data


# Vaka satırlarını kişi adı, Türkçe işlem ve sonuçla tarayıcı biçimine çevirir. Ana sayfadaki son
# işlemler bundan çizilir.
# Çağıran: home.
# Kullandığı: services.member_panel.name_of, core.panel_actor.plain.
def case_rows(g, rows):
    name = member_panel.name_of
    return [
        {
            "id": cid,
            "actor": name(g, actor),
            "target": str(target),
            "name": name(g, target),
            "action": ACTION_LABELS.get(action, action),
            "reason": plain(g, reason),
            "created": int(created),
            "status": STATUS_LABELS.get(status, "Sonuç belirsiz"),
        }
        for cid, actor, target, action, reason, created, status in rows
    ]


CASES = "SELECT id,actor,target,action,reason,created,status FROM cases WHERE guild=?"


# Yetkililerin son bir aydaki ceza, bildirim, talep ve başvuru sayılarını birleştirir. Yönetici
# ekipteki iş dağılımını buradan görür.
# Çağıran: services.staff_team.load.
# Kullandığı: core.permissions.admin_role, core.permissions.staff_level,
# services.member_panel.name_of, services.member_panel.avatar.
def team(bot, g):
    """Yetkililerin son 30 gündeki işlem sayıları."""
    db, since, totals = bot.store.db, int(time.time()) - MONTH, {}
    sources = (
        (
            "punish",
            """SELECT actor,count(*) FROM cases WHERE guild=? AND created>? AND status='completed'
            AND action IN ('warn','timeout','kick','ban') GROUP BY actor""",
        ),
        (
            "reports",
            """SELECT handler,count(DISTINCT message) FROM reports
            WHERE guild=? AND closed>? AND handler IS NOT NULL GROUP BY handler""",
        ),
        (
            "tickets",
            """SELECT handler,count(*) FROM support_history
            WHERE guild=? AND closed>? AND handler IS NOT NULL GROUP BY handler""",
        ),
        (
            "applications",
            """SELECT reviewer,count(*) FROM applications WHERE guild=? AND resolved>?
            AND state IN ('approved','rejected') AND reviewer IS NOT NULL GROUP BY reviewer""",
        ),
    )
    for key, query in sources:
        for uid, count in db.execute(query, (g.id, since)):
            totals.setdefault(uid, {})[key] = count
    # İşlemi olmayan yetkili de listede görünür. Rolü alınanların kayıtları kalır.
    roles = bot.store.roles(g.id)
    for role in (g.get_role(roles[0]) if roles else None, admin_role(bot.store, g)):
        for member in getattr(role, "members", []):
            totals.setdefault(member.id, {})
    totals.pop(getattr(g.me, "id", None), None)
    rows = []
    for uid, counts in totals.items():
        member = g.get_member(uid)
        level = staff_level(bot.store, g, member) if member else None
        rows.append(
            {
                "id": str(uid),
                "name": member_panel.name_of(g, uid),
                "avatar": member_panel.avatar(member) if member else "",
                "title": TITLES.get(level, "Eski yetkili"),
                **{key: counts.get(key, 0) for key, _ in sources},
            }
        )
    keys = [key for key, _ in sources]
    return sorted(rows, key=lambda r: -sum(r[k] for k in keys))[:50]


# Moderatöre üstlendiği işleri, yöneticiye ekipteki son cezaları hazırlar. İkisi de sıradaki
# sahipsiz işleri görür.
# Çağıran: read.
# Kullandığı: live, services.workload.rows, services.workload.view, case_rows.
def home(bot, g, actor, level):
    """Açılış ekranı. Moderatör kendi işlerini, yönetici ekibin durumunu görür."""
    db, now = bot.store.db, int(time.time())
    data = live(bot, g, actor, level)
    found = workload.rows(bot, g, actor, level)
    queue = [workload.view(g, work, actor) for work in found if not work.owner][:8]

    # Ana sayfadaki sayım sorgusuna sunucuyu ekler ve sonucu verir.
    # Çağıran: home.
    def one(query, *args):
        return db.execute(query, (g.id, *args)).fetchone()[0]

    if level == "mod":
        mine = [work for work in found if work.owner == actor]
        used = one(
            """SELECT count(*) FROM cases WHERE guild=? AND actor=? AND created>?
            AND action IN ('ban','kick','timeout')""",
            actor,
            now - 86400,
        )
        week = one(
            "SELECT count(*) FROM cases WHERE guild=? AND actor=? AND created>?",
            actor,
            now - 7 * 86400,
        )
        recent = db.execute(f"{CASES} AND actor=? ORDER BY id DESC LIMIT 5", (g.id, actor))
        return {
            "tiles": [
                ["Bekleyen bildirim", data["reports"], "reports"],
                ["Bekleyen iş", data["work"], "work"],
                ["Üstündeki iş", len(mine), "work"],
                ["Bu haftaki işlemin", week, "cases"],
            ],
            "mine": [workload.view(g, work, actor) for work in mine],
            "queue": queue,
            "left": max(0, 6 - used),
            "cases": case_rows(g, recent),
        }
    late = sum(work.late for work in found)
    punished = one(
        """SELECT count(*) FROM cases WHERE guild=? AND created>? AND status='completed'
        AND action IN ('warn','timeout','kick','ban')""",
        now - 7 * 86400,
    )
    recent = db.execute(
        f"{CASES} AND action IN ('warn','timeout','kick','ban') ORDER BY id DESC LIMIT 8", (g.id,)
    )
    return {
        "tiles": [
            ["Bekleyen başvuru", data["pending"], "applications"],
            ["Geciken iş", late, "work"],
            ["Bekleyen bildirim", data["reports"], "reports"],
            ["Bu haftaki ceza", punished, "cases"],
        ],
        "queue": queue,
        "cases": case_rows(g, recent),
    }


# Yetkilinin göremediği özel ses kanalının adını gizler. Panel, Discord izinlerinden daha fazla
# bilgi vermemiş olur.
# Çağıran: members, member_card.
def visible_voice(g, actor, uid, name):
    """Yetkilinin Discord’da göremediği ses odasının adı panelde de görünmez."""
    member, viewer = g.get_member(uid), g.get_member(actor)
    voice = getattr(member, "voice", None)
    if not name or not voice or not voice.channel:
        return ""
    return name if voice.channel.permissions_for(viewer).view_channel else ""


# Üye aramasını member_panel işlevine verir, sonra ses odası adlarını yetkiliye göre süzer.
# Yasaklılar listesi yöneticiye özeldir.
# Çağıran: read.
# Kullandığı: database.store.Denied, services.member_panel.search, visible_voice.
async def members(bot, g, actor, level, data):
    if data.get("filter") == "nocard" or (data.get("filter") == "banned" and level != "admin"):
        raise Denied("Bu işlem için yetkin yok.")
    found = await member_panel.search(bot, g, data)
    for row in found["rows"]:
        if "voice" in row:
            row["voice"] = visible_voice(g, actor, int(row["id"]), row["voice"])
    return found


# Kurucu kartından yalnızca CARD listesindeki alanları alır ve hedef üzerindeki yetkiyi hesaplar.
# Bakiye gibi bilgiler sızmaz.
# Çağıran: read.
# Kullandığı: services.member_panel.card, rights, visible_voice, core.permissions.check_target,
# database.store.Denied ve 1 yer daha.
async def member_card(bot, g, actor, level, uid):
    full = await member_panel.card(bot, g, uid)
    can = rights(bot, g, actor, level)["member"]
    card = {key: full[key] for key in CARD if key in full}
    member = g.get_member(uid)
    card["manageable"] = False
    if member:
        card["voice"] = visible_voice(g, actor, uid, card["voice"])
        try:
            roles = bot.store.roles(g.id)
            check_target(g, g.get_member(actor), member, False, roles[0])
            card["manageable"] = True
        except Denied:
            pass
        for role in card["roles"]:
            role["removable"] = False
    guarded = not member or staff_level(bot.store, g, member) is None
    for case in card["cases"]:
        case["revoke"] = case["revoke"] and guarded and "revoke" in can
    viewer = g.get_member(actor)
    card["rooms"] = [
        [str(c.id), c.name]
        for c in g.voice_channels
        if card["manageable"]
        and card["voice"]
        and (perms := c.permissions_for(viewer)).view_channel
        and perms.connect
    ]
    return card


# Bildirim, talep veya başvuru sayfasını getirir. Yetkilinin kendi mesajıyla ilgili bildirimleri
# çıkarır.
# Çağıran: read.
# Kullandığı: database.store.Denied.
def desk(bot, g, actor, level, view):
    if view not in PAGES[level] or view not in ("reports", "tickets", "applications"):
        raise Denied("Bu sayfa için yetkin yok.")
    data = live_panel.VIEWS[view](bot, g)
    if view == "reports":
        data["waiting"] = [r for r in data["waiting"] if r["user"] != str(actor)]
        data["recent"] = [r for r in data["recent"] if r[1] != str(actor)]
    if view == "tickets" and level != "admin":
        data["staff"] = data["topics"] = []
    return {"view": view, "data": data}


# Talebin kanalını bulur ve Discord'daki talep erişimiyle aynı denetimi yapar. Panel konu yetkisini
# aşmak için kullanılamaz.
# Çağıran: reply, desk_act, read.
# Kullandığı: services.live_panel.open_ticket, cogs.ticket_views.ticket_access,
# core.panel_actor.PanelInteraction.
def ticket_channel(bot, g, actor, data):
    """Yetkilinin bu talebe Discord’da da erişebildiğini doğrula."""
    from cogs.ticket_views import ticket_access

    channel, _ = live_panel.open_ticket(bot, g, data)
    ticket_access(PanelInteraction(bot, g, actor, channel))
    return channel


# Yetkilinin yanıtını talep kanalına gönderir ve ilk yanıt zamanını yazar. Kanal herkese açılmışsa
# mesaj göndermeden durur.
# Çağıran: act.
# Kullandığı: require, ticket_channel, database.store.Denied, services.panel_fields.parse,
# services.panel_fields.Field ve 1 yer daha.
async def reply(bot, g, actor, level, data):
    require(bot, g, actor, level, "tickets", "reply")
    channel = ticket_channel(bot, g, actor, data)
    if channel.permissions_for(g.default_role).view_channel:
        raise Denied("Bu kanal artık özel değil. İzinlerini kontrol et.")
    body = parse(g, Field("body", "Yanıt", "area", 1, 1500, required=True), data.get("body"))
    await channel.send(
        f"**🛟 {TITLES[level]} yanıtı · <@{actor}>**\n{body.strip()}",
        allowed_mentions=discord.AllowedMentions.none(),
        suppress_embeds=True,
    )
    db = bot.store.db
    with db:
        db.execute(
            """UPDATE hb_support SET first_reply=unixepoch()
            WHERE guild=? AND channel=? AND first_reply IS NULL""",
            (g.id, channel.id),
        )
    await audit_event(
        bot,
        g,
        f"Destek talebine panelden yanıt verildi · <#{channel.id}>",
        "support",
        actor_id=actor,
    )
    return "Yanıt gönderildi."


# Üye işlemini yetki listesinden geçirip member_panel.act işlevine verir. Kurucuya özel alanları
# istekten çıkarır.
# Çağıran: act.
# Kullandığı: require, limit, services.member_panel.act.
async def member_act(bot, g, actor, level, data):
    op = data.get("op")
    require(bot, g, actor, level, "member", op)
    # Karantina gibi yalnızca kurucuya açık alanlar burada düşer.
    clean = {key: data[key] for key in FIELDS if key in data}
    if op == "timeout":
        limit(level, clean.get("minutes"))
    return await member_panel.act(bot, g, actor, clean)


# Susturma süresini yetkilinin düzeyine göre sınırlar. Moderatör bir, yönetici yedi gün verebilir.
# Çağıran: member_act.
# Kullandığı: database.store.Denied.
def limit(level, minutes):
    if type(minutes) is not int or not 0 < minutes <= MINUTES[level]:
        raise Denied(f"En fazla {MINUTES[level] // 1440} gün susturabilirsin.")


# Bildirim, talep ve başvuru işlemlerini denetleyip live_panel.act işlevine aktarır. Yanıt gönderme
# ayrı istekle yapılır.
# Çağıran: act.
# Kullandığı: database.store.Denied, require, ticket_channel, services.live_panel.act.
async def desk_act(bot, g, actor, level, data):
    view, op = data.get("view"), data.get("op")
    if view not in ("reports", "tickets", "applications"):
        raise Denied("Bu işlem için yetkin yok.")
    require(bot, g, actor, level, view, op)
    if view == "tickets":
        if op == "reply":
            raise Denied("Geçersiz işlem.")
        ticket_channel(bot, g, actor, data)
    return await live_panel.act(bot, g, actor, data)


# Yazma isteğini üye, masa veya talep yanıtı işlevine yönlendirir. Panel sunucusu dönen kısa sonucu
# geçmişe yazar.
# Çağıran: cogs.dashboard.Dashboard.staff.
# Kullandığı: member_act, desk_act, reply, services.workload.act, services.staff_team.act.
async def act(bot, g, actor, level, data):
    """Yazan istekler. Dönen metin işlem geçmişine de yazılır."""
    run = {
        "memberAct": member_act,
        "deskAct": desk_act,
        "ticketReply": reply,
        "workAct": workload.act,
        "teamAct": staff_team.act,
    }[data["action"]]
    return await run(bot, g, actor, level, data)


# Yalnızca okuma yapan yetkili isteklerini ilgili ekrana yönlendirir. Talep görüşmesinde kanal
# erişimini ayrıca doğrular.
# Çağıran: cogs.dashboard.Dashboard.staff.
# Kullandığı: live, home, members, services.panel_fields.snowflake, member_card ve 4 yer daha.
async def read(bot, g, actor, level, data):
    action = data["action"]
    if action == "live":
        return {"live": live(bot, g, actor, level)}
    if action == "home":
        return {"home": home(bot, g, actor, level)}
    if action == "members":
        return {"members": await members(bot, g, actor, level, data)}
    if action == "member":
        uid = snowflake(data.get("id"))
        return {"member": await member_card(bot, g, actor, level, uid)}
    if action == "desk":
        return {"desk": desk(bot, g, actor, level, data.get("view"))}
    if action == "cases":
        # Moderatör yalnızca kendi işlemlerini görür. İstekteki yetkili seçimi onu değiştirmez.
        own = actor if level == "mod" else None
        can = rights(bot, g, actor, level)["member"]
        return {"cases": case_panel.listing(bot, g, actor, data, can, own)}
    if action == "work":
        return {"work": workload.listing(bot, g, actor, level)}
    if action == "team":
        return {"team": staff_team.overview(bot, g, actor, level)}
    ticket_channel(bot, g, actor, data)
    return {"conversation": await live_panel.conversation(bot, g, data)}


# Kurucunun Panel erişimi sayfası
# Yönetici rolü olarak seçilebilecek rolleri verir. Moderatörden aşağıdaki rolün daha geniş panel
# yetkisi almasını önler.
# Çağıran: access_view, access_save.
def choices(bot, g):
    """Yönetici olabilecek roller. Moderatör rolünün üstünde olmalı."""
    roles = bot.store.roles(g.id)
    moderator = g.get_role(roles[0]) if roles else None
    return [
        role
        for role in reversed(g.roles)
        if moderator and not role.is_default() and not role.managed and role > moderator
    ]


# Rolün Discord'daki güçlü izinlerini listeler. Kurucu paneli kısıtlasa bile kişinin Discord'da
# neler yapabildiğini görür.
# Çağıran: access_view.side.
def powerful(role):
    """Discord içinde sunucu ayarlarını değiştirmeye yeten izinler."""
    p = role.permissions
    names = {
        "Yönetici": p.administrator,
        "Sunucuyu yönet": p.manage_guild,
        "Kanalları yönet": p.manage_channels,
        "Rolleri yönet": p.manage_roles,
    }
    return [name for name, on in names.items() if on]


# Panel erişimi sayfasının rol, kişi, açık durum ve oturum bilgilerini toplar.
# Çağıran: cogs.dashboard.Dashboard.access_view.
# Kullandığı: core.permissions.admin_role, choices.
def access_view(bot, g, ready, url, sessions):
    store = bot.store
    roles = store.roles(g.id)
    moderator, admin = g.get_role(roles[0]) if roles else None, admin_role(store, g)

    # Yönetici veya moderatör sütunu için rolü taşıyan kişileri ve güçlü izinleri hazırlar. İki
    # sütunun aynı kodu kullanmasını sağlar.
    # Çağıran: access_view.
    # Kullandığı: services.member_panel.avatar, powerful.
    def side(level, role):
        return {
            "on": store.get(g.id, SWITCH[level]) == "1",
            "role": role.name if role else "",
            "people": [
                [str(m.id), m.display_name, member_panel.avatar(m)]
                for m in getattr(role, "members", [])
                if not m.bot and m.id != g.owner_id
            ][:50],
            "powers": powerful(role) if role else [],
        }

    return {
        "ready": ready,
        "url": url,
        "roles": [[str(r.id), r.name] for r in choices(bot, g)],
        "chosen": str(admin.id) if admin else "",
        "admin": side("admin", admin),
        "mod": side("mod", moderator),
        "sessions": sessions,
    }


# Yönetici rolünü ve panel girişlerini doğrulayıp birlikte kaydeder. Değişikliği sunucu loguna
# işler.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: database.store.Denied, choices, core.audit.audit_event.
async def access_save(bot, g, actor, data):
    """Yönetici rolünü ve iki girişi birlikte kaydet."""
    chosen = data.get("role")
    flags = {level: data.get(level) for level in SWITCH}
    if any(type(value) is not bool for value in flags.values()) or not isinstance(chosen, str):
        raise Denied("Seçimleri kontrol et.")
    role = next((r for r in choices(bot, g) if str(r.id) == chosen), None)
    if chosen and not role:
        raise Denied("Moderatör rolünün üstünde duran normal bir rol seç.")
    if flags["admin"] and not role:
        raise Denied("Yönetici girişini açmak için önce yönetici rolünü seç.")
    if flags["mod"] and not bot.store.roles(g.id):
        raise Denied("Önce Kurulum sayfasında temel rolleri seç.")
    store = bot.store
    store.put(g.id, "admin_role", str(role.id) if role else None)
    for level, value in flags.items():
        store.put(g.id, SWITCH[level], "1" if value else None)
    note = (
        f"Yönetici girişi {'açık' if flags['admin'] else 'kapalı'}"
        f" · Moderatör girişi {'açık' if flags['mod'] else 'kapalı'}"
        f" · Yönetici rolü {role.name if role else 'seçilmedi'}"
    )
    await audit_event(
        bot,
        g,
        discord.utils.escape_markdown(note),
        "server",
        actor_id=actor,
        title="Panel erişimi değişti",
    )
    return note
