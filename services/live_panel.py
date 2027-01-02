"""Web panelinde başvuru, çekiliş, destek talebi ve kanal yönetimi."""

import hashlib
import json
import time
from datetime import timedelta

import discord

from core.audit import audit_event
from core.panel_actor import PanelInteraction, plain
from core.permissions import admin_role
from core.suggest import common_reasons
from database import report_store, staff
from database.store import Denied
from services import case_panel, live_status, panel_home, reports, setup_guide, workload
from services.member_panel import avatar, name_of
from services.message_match import KINDS, MessageMatch
from services.panel_fields import CHATS, Field, lists, parse, read, snowflake

DRAW = (
    Field("prize", "Ödül", "text", 1, 120, required=True),
    Field("minutes", "Süre · dakika", "int", 1, 43200, required=True, default=60),
    Field("winners", "Kazanan sayısı", "int", 1, 20, required=True, default=1),
    Field("capacity", "Katılım sınırı (0 sınırsız)", "int", 0, 10000, required=True, default=0),
    Field("role", "Katılım için gereken rol", "role"),
    Field("xp", "Katılım için gereken XP", "int", 0, 10_000_000, required=True, default=0),
)
EDIT = (
    Field("prize", "Ödül", "text", 1, 120, required=True),
    Field("minutes", "Şu andan itibaren süre · dakika (boş: aynı kalır)", "int", 1, 43200),
    Field("role", "Katılım için gereken rol", "role"),
    Field("xp", "Katılım için gereken XP", "int", 0, 10_000_000, required=True, default=0),
)
RULES = (
    Field("tag", "Kullanıcı adında geçmesi gereken metin", "text", 1, 20),
    Field("days", "Sunucuda geçirilen gün", "int", 0, 3650, required=True, default=0),
    Field("messages", "Puanlı mesaj", "int", 0, 1_000_000, required=True, default=0),
    Field("voice", "Puanlı ses dakikası", "int", 0, 1_000_000, required=True, default=0),
)
SEND = (
    Field("body", "Mesaj", "area", 1, 2000, required=True),
    Field("card", "Kart olarak gönder", "bool", default=False),
    Field("title", "Kart başlığı", "text", 1, 200),
)
POLL = (
    Field("question", "Soru", "text", 1, 150, required=True),
    Field("answers", "Seçenekler · her satıra bir tane (2–6)", "area", 1, 400, required=True),
    Field("hours", "Süre · saat", "int", 1, 168, required=True, default=24),
    Field("multiple", "Birden fazla seçim", "bool", default=False),
)
EVENT = (
    Field("title", "Etkinlik adı", "text", 1, 80, required=True),
    Field("minutes", "Kaç dakika sonra başlasın?", "int", 1, 43200, required=True, default=60),
    Field("length", "Etkinlik süresi · dakika", "int", 15, 1440, required=True, default=120),
    Field("details", "Açıklama", "area", 1, 900),
    Field("voice", "Ses kanalı", "voice"),
    Field("weekly", "Her hafta tekrarla", "bool", default=False),
)
FORMS = {
    "draw": DRAW,
    "drawEdit": EDIT,
    "drawRules": RULES,
    "send": SEND,
    "poll": POLL,
    "event": EVENT,
}
MAX_PRESETS = 20
# Kurucu kendi listesini yazana kadar görünen hazır yanıtlar.
PRESETS = [
    [1, "Talep alındı", "Talebini aldık. İnceleme bitince bu kanaldan haber vereceğiz."],
    [
        2,
        "Ayrıntı iste",
        (
            "Sorunu inceleyebilmemiz için karşılaştığın hatayı ve saatini paylaşabilir misin? "
            "Lütfen özel bilgilerini gizle."
        ),
    ],
    [3, "Tamamlandı", "İşlemi tamamladık. Sorun devam ederse bu talebe yanıt verebilirsin."],
]
# Filtreli panel temizliğinde tek istekte bakılacak en fazla mesaj.
PURGE_SCAN = 2000
# Panel düğmesi → /talep işlemi
TICKET_OPS = {
    "claim": "üstlen",
    "extend": "uzat",
    "priority": "öncelik",
    "lock": "kilitle",
    "unlock": "aç",
    "transfer": "aktar",
    "assign": "devret",
    "add": "ekle",
    "remove": "çıkar",
    "voice": "ses",
}


# Bekleyen başvuru, talep, çekiliş, bildirim ve sesteki üye sayılarını toplar. Panel bu yanıtı sık
# istediği için ağır listeler yerine yalnızca sayım sorguları çalışır.
# Çağıran: cogs.dashboard.Dashboard.wait, cogs.dashboard.Dashboard.manage.
# Kullandığı: database.report_store.pending, services.live_status.tally,
# services.setup_guide.steps, services.panel_home.attention, services.panel_home.notices ve 1 yer
# daha.
def counts(bot, g):
    """Canlı rozetlerin sayıları. Oturum süresini uzatmayan hafif istekte kullanılır."""
    db = bot.store.db

    # Tek sayı döndüren sorguyu bu sunucunun kimliğiyle çalıştırır. Aynı okuma kalıbının her rozet
    # için tekrar yazılmasını önler.
    # Çağıran: counts.
    def one(query):
        return db.execute(query, (g.id,)).fetchone()[0]

    data = {
        "pending": one("SELECT count(*) FROM applications WHERE guild=? AND state='pending'"),
        "tickets": one("SELECT count(*) FROM tickets WHERE guild=?"),
        "waiting": one(
            """SELECT count(*) FROM tickets t LEFT JOIN hb_support s ON s.channel=t.channel
            WHERE t.guild=? AND s.first_reply IS NULL AND t.handler IS NULL"""
        ),
        "draws": one("SELECT count(*) FROM giveaways WHERE guild=? AND result IS NULL"),
        "reports": report_store.pending(db, g.id)[0],
        "appeals": case_panel.pending(db, g.id, g.owner_id)[0],
        "members": getattr(g, "member_count", None),
        "voice": sum(
            not m.bot for c in getattr(g, "voice_channels", []) for m in getattr(c, "members", [])
        ),
        "rooms": [
            [c.name, len(c.members)]
            for c in getattr(g, "voice_channels", [])
            if getattr(c, "members", [])
        ],
        "states": live_status.tally(bot, g),
        "emergency": bool(bot.store.get(g.id, "emergency")),
        "setup": [
            [step.icon, step.title, step.hint, step.target, step.done]
            for step in setup_guide.steps(bot, g)
        ],
        "attention": panel_home.attention(bot, g),
        "notices": panel_home.notices(bot, g),
        **workload.summary(bot, g, g.owner_id, "owner"),
    }
    return {**data, "mark": panel_home.mark(data)}


# Başvuru satırından kısa bir özet kodu üretir. Panel bu kodu kararla geri yollar; satır arada
# değiştiyse karar reddedilir.
# Çağıran: applications, application_act.
def revision(row):
    """Başvurunun incelenen sürümü. Karar, ekrandaki bilgilerle aynı sürüme verilmeli."""
    return hashlib.sha256(repr(row).encode()).hexdigest()[:24]


# Bekleyen başvuruları üye, yaş, not ve inceleme durumu ile birlikte hazırlar. Yanına son
# sonuçlanan 30 başvuruyu da ekler ki yetkili geçmişi aynı sayfada görsün.
# Çağıran: modül düzeyi.
# Kullandığı: database.registration.Applications.archive, revision, services.member_panel.name_of,
# services.member_panel.avatar, cogs.registration.ColorPicker.favorite ve 2 yer daha.
def applications(bot, g):
    cog = bot.get_cog("Registration")
    requests = cog.requests
    db = bot.store.db
    ids = [
        n
        for (n,) in db.execute(
            "SELECT id FROM applications WHERE guild=? AND state='pending' ORDER BY id LIMIT 50",
            (g.id,),
        )
    ]
    waiting = []
    for number in ids:
        row = requests.get(g.id, number)
        extra, member = requests.archive(row), g.get_member(row.user)
        waiting.append(
            {
                "id": row.id,
                "rev": revision(row),
                "user": str(row.user),
                "name": name_of(g, row.user),
                "avatar": avatar(member),
                "account": int(member.created_at.timestamp()) if member else None,
                "alias": row.alias,
                "age": row.age,
                "gender": row.gender,
                "games": row.games,
                "birthday": row.birthday,
                "color": row.favorite,
                "created": row.created,
                "claimed": name_of(g, extra.claimed_by) if extra.claimed_by else "",
                "note": extra.staff_note,
                "correction": extra.correction,
                "voice": requests.confirmed(row),
            }
        )
    states = {
        "approved": "Onaylandı",
        "rejected": "Reddedildi",
        "cancelled": "Geri çekildi",
        "left": "Ayrıldı",
    }
    recent = [
        [n, str(uid), name_of(g, uid), states.get(state, state), name_of(g, who), reason, when]
        for n, uid, state, who, reason, when in db.execute(
            """SELECT id,user,state,reviewer,reason,resolved FROM applications
            WHERE guild=? AND state!='pending' ORDER BY resolved DESC LIMIT 30""",
            (g.id,),
        )
    ]
    return {"waiting": waiting, "recent": recent}


# Süren çekilişleri şartları ve katılımcı sayısıyla, biten son 20 çekilişi kazananlarıyla döndürür.
# Süresi dolup henüz sonuçlanmayanları ayrıca işaretler.
# Çağıran: modül düzeyi.
# Kullandığı: services.member_panel.name_of.
def draws(bot, g):
    db, now = bot.store.db, time.time()
    active = []
    for mid, cid, prize, end, winners, cap, role, minimum, joined in db.execute(
        """SELECT message,channel,prize,deadline,winners,capacity,role,minimum,
        (SELECT count(*) FROM entries WHERE entries.message=giveaways.message)
        FROM giveaways WHERE guild=? AND result IS NULL ORDER BY deadline""",
        (g.id,),
    ):
        rules = json.loads(bot.store.get(g.id, f"rules:{mid}", "null"))
        found = g.get_role(role) if role else None
        active.append(
            {
                "id": str(mid),
                "channel": str(cid),
                "room": getattr(g.get_channel(cid), "name", "Silinmiş kanal"),
                "prize": prize,
                "deadline": end,
                "winners": winners,
                "capacity": cap,
                "role": str(role) if found else "",
                "roleName": found.name if found else "",
                "xp": minimum,
                "joined": joined,
                "rules": rules,
                "over": end <= now,
            }
        )
    past = [
        [
            str(mid),
            prize,
            [name_of(g, u) for u in json.loads(winners)],
            len(json.loads(users)),
            created,
        ]
        for mid, prize, winners, users, created in db.execute(
            """SELECT message,prize,winners,participants,created FROM draw_archive
            WHERE guild=? ORDER BY created DESC LIMIT 20""",
            (g.id,),
        )
    ]
    return {"active": active, "past": past}


# Hazır destek yanıtlarını okur. Kurucu listeyi değiştirmediyse ilk üç metin gelir, hepsini
# sildiyse liste boş kalır.
# Çağıran: tickets, preset_act.
def presets(store, gid):
    """Hazır yanıtlar: [kimlik, başlık, metin]."""
    raw = store.get(gid, "ticket_presets")
    return PRESETS if raw is None else json.loads(raw)


# Hazır yanıtı ekler, değiştirir veya siler. Yetkili panelinin izin listesinde olmadığı için
# yalnızca kurucu kullanabilir.
# Çağıran: ticket_act.
# Kullandığı: presets, services.panel_fields.parse, services.panel_fields.Field,
# database.store.Denied.
def preset_act(store, g, op, data):
    """Hazır yanıt listesini değiştir."""
    rows, number = [list(row) for row in presets(store, g.id)], data.get("id")
    at = next((n for n, row in enumerate(rows) if row[0] == number), None)
    if number is not None and at is None:
        raise Denied("Hazır yanıt bulunamadı. Sayfayı yenile.")
    if op == "presetDelete":
        if at is None:
            raise Denied("Hazır yanıtı seç.")
        title = rows.pop(at)[1]
        note = f"Hazır yanıt silindi · {title}"
    else:
        title = parse(g, Field("title", "Başlık", "text", 1, 60, required=True), data.get("title"))
        body = parse(g, Field("text", "Metin", "area", 1, 1500, required=True), data.get("text"))
        if at is None:
            if len(rows) >= MAX_PRESETS:
                raise Denied(f"En fazla {MAX_PRESETS} hazır yanıt saklanır. Önce birini sil.")
            rows.append([max((row[0] for row in rows), default=0) + 1, title, body])
        else:
            rows[at] = [number, title, body]
        note = f"Hazır yanıt kaydedildi · {title}"
    store.put(g.id, "ticket_presets", json.dumps(rows, ensure_ascii=False))
    return note + "."


# Açık talepleri öncelik sırasıyla, kapananları puanlarıyla listeler. Devretme menüsü için yetkili
# rollerindeki üyeleri ve talep konularını da ekler.
# Çağıran: modül düzeyi, services.staff_panel.home.
# Kullandığı: services.member_panel.name_of, services.member_panel.avatar,
# core.permissions.admin_role, cogs.ticket_views.topics.
def tickets(bot, g):
    from cogs.ticket_views import TOPICS, topics

    db, store = bot.store.db, bot.store
    rows = []
    for cid, uid, category, handler, deadline, priority, opened, answered in db.execute(
        """SELECT t.channel,t.user,t.category,t.handler,t.deadline,t.priority,s.opened,s.first_reply
        FROM tickets t LEFT JOIN hb_support s ON s.channel=t.channel
        WHERE t.guild=? ORDER BY t.priority DESC,t.channel""",
        (g.id,),
    ):
        rows.append(
            {
                "id": str(cid),
                "user": str(uid),
                "name": name_of(g, uid),
                "avatar": avatar(g.get_member(uid)),
                "category": category,
                "handler": name_of(g, handler) if handler else "",
                "deadline": deadline,
                "priority": bool(priority),
                "opened": opened or int(discord.utils.snowflake_time(cid).timestamp()),
                "answered": bool(answered),
            }
        )
    roles = store.roles(g.id)
    teams = [g.get_role(roles[0]) if roles else None, admin_role(store, g)]
    people = {m.id: m for role in teams for m in getattr(role, "members", [])}
    resting = staff.away(db, g.id)
    return {
        "open": rows,
        "topics": [[t, t] for t in topics(store.get(g.id, "topics", ",".join(TOPICS)))],
        "staff": [
            [str(m.id), m.display_name + (" · izinli" if m.id in resting else "")]
            for m in list(people.values())[:100]
        ],
        "presets": presets(store, g.id),
        # Son otuz günde ilk yanıt verilen talep sayısı ve ortalama bekleme, saniye.
        "replies": db.execute(
            """SELECT count(*),round(avg(first_reply-opened)) FROM hb_support WHERE guild=?
            AND first_reply IS NOT NULL AND opened>=unixepoch()-2592000""",
            (g.id,),
        ).fetchone(),
        "closed": [
            [str(cid), name_of(g, uid), name_of(g, who) if who else "—", category, when, stars]
            for cid, uid, who, category, when, stars in db.execute(
                """SELECT channel,user,handler,category,closed,rating FROM support_history
                WHERE guild=? ORDER BY closed DESC LIMIT 20""",
                (g.id,),
            )
        ],
    }


# Botun kanal başına neler yapabildiğini izinlerden okur. Panel, yetkisi olmayan kanalda kilitleme
# veya temizleme düğmesini bu bilgiyle kapatır; sesteki üyeler ve etkinlikler de buradan gelir.
# Çağıran: modül düzeyi.
# Kullandığı: services.member_panel.avatar.
def channels(bot, g):
    rows, talking = [], []
    for channel in g.channels:
        if not isinstance(channel, CHATS):
            continue
        perms = channel.permissions_for(g.me)
        voice = not isinstance(channel, discord.TextChannel)
        rows.append(
            {
                "id": str(channel.id),
                "name": channel.name,
                "voice": voice,
                "category": channel.category.name if channel.category else "Kategorisiz",
                "locked": bool(bot.store.get(g.id, f"lock:{channel.id}")),
                "slow": channel.slowmode_delay,
                "write": perms.view_channel and perms.send_messages,
                "clean": perms.view_channel
                and perms.read_message_history
                and perms.manage_messages,
                "manage": perms.manage_channels or perms.manage_roles,
            }
        )
        if voice and channel.members:
            talking.append(
                [channel.name, [[str(m.id), m.display_name, avatar(m)] for m in channel.members]]
            )
    events = [
        [e.name, int(e.start_time.timestamp()), e.url]
        for e in sorted(getattr(g, "scheduled_events", []), key=lambda e: e.start_time)[:10]
    ]
    return {"rows": rows, "talking": talking, "events": events}


# Bekleyen mesaj bildirimlerini mesaj kimliğine göre gruplar ve bildirenleri aynı satıra ekler.
# Sonuçlananları ayrı listede verir, böylece aynı mesaj için iki kez işlem yapılmaz.
# Çağıran: modül düzeyi.
# Kullandığı: database.report_store.rows, services.member_panel.name_of,
# services.member_panel.avatar.
def report_rows(bot, g):
    """Aynı mesajın bildirimlerini tek satırda topla. Mesaj metni saklanmaz, Discord’da açılır."""
    waiting, owners = {}, staff.claims(bot.store.db, g.id, "report")
    for row in report_store.rows(bot.store.db, g.id, True):
        entry = waiting.setdefault(
            row.message,
            {
                "id": row.id,
                "user": str(row.author),
                "name": name_of(g, row.author),
                "avatar": avatar(g.get_member(row.author)),
                "present": bool(g.get_member(row.author)),
                "room": getattr(g.get_channel_or_thread(row.channel), "name", "Silinmiş kanal"),
                "url": f"https://discord.com/channels/{g.id}/{row.channel}/{row.message}",
                "deleted": bool(row.deleted),
                "created": row.created,
                "message": str(row.message),
                "claimed": name_of(g, owners[row.message]) if row.message in owners else "",
                "by": [],
            },
        )
        entry["by"].append([name_of(g, row.reporter), row.reason, row.created])
    recent = [
        [
            row.id,
            str(row.author),
            name_of(g, row.author),
            report_store.OUTCOMES[row.state],
            name_of(g, row.handler),
            row.reason,
            row.closed,
        ]
        for row in report_store.rows(bot.store.db, g.id, False)
    ]
    reasons = {op: common_reasons(bot, g.id, op) for op in ("warn", "timeout")}
    return {"waiting": list(waiting.values()), "recent": recent, "reasons": reasons}


VIEWS = {
    "applications": applications,
    "draws": draws,
    "tickets": tickets,
    "channels": channels,
    "reports": report_rows,
}


# Sayfa adını VIEWS tablosunda bulur, verisini üretir ve form tanımlarını ekler. Tanınmayan sayfa
# adı veri okunmadan reddedilir.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: database.store.Denied, services.panel_fields.lists.
def desk(bot, g, view):
    """Sayfanın verisini seçim listeleri ve form alanlarıyla birlikte ver."""
    if view not in VIEWS:
        raise Denied("Geçersiz sayfa.")
    return {
        "view": view,
        "data": VIEWS[view](bot, g),
        "lists": lists(g),
        "forms": {key: [f.view() for f in fields] for key, fields in FORMS.items()},
    }


# Panelden gelen kanal kimliğini tickets tablosunda ve sunucuda arar. Kaydı kapanmış ya da kanalı
# silinmiş talepte işlem yapılmasını engeller.
# Çağıran: conversation, ticket_act, services.staff_panel.ticket_channel.
# Kullandığı: services.panel_fields.snowflake, database.store.Denied.
def open_ticket(bot, g, data):
    """Kayıtlı ve hâlâ özel olan talep kanalını bul."""
    cid = snowflake(data.get("channel"))
    row = bot.store.db.execute(
        "SELECT user FROM tickets WHERE guild=? AND channel=?", (g.id, cid)
    ).fetchone()
    channel = g.get_channel(cid)
    if not row:
        raise Denied("Bu talep kapanmış. Listeyi yenile.")
    if not isinstance(channel, discord.TextChannel):
        raise Denied("Talep kanalı silinmiş. Süresi dolunca kayıt kapanır.")
    return channel, row[0]


# Talep kanalının son mesajlarını ve yetkili notlarını panel için düzenler. Kanal herkese açılmışsa
# veya mesaj içeriği izni yoksa okumayı reddeder, parola benzeri metinleri de maskeler.
# Çağıran: cogs.dashboard.Dashboard.manage, services.staff_panel.read.
# Kullandığı: open_ticket, database.store.Denied, message, services.member_panel.avatar,
# core.panel_actor.plain ve 2 yer daha.
async def conversation(bot, g, data):
    """Talebin son 40 mesajını parola ve belirteçleri gizleyerek getir."""
    from core.log_cache import masked

    channel, uid = open_ticket(bot, g, data)
    if not bot.intents.message_content:
        raise Denied("Görüşmeyi okumak için mesaj içeriği erişimini aç.")
    if channel.permissions_for(g.default_role).view_channel:
        raise Denied("Bu kanal artık özel değil. İzinlerini kontrol et.")
    lines = []
    async for message in channel.history(limit=40):
        body = message.content or " ".join(e.description or "" for e in message.embeds)
        lines.append(
            {
                "id": str(message.author.id),
                "name": message.author.display_name,
                "avatar": avatar(message.author),
                "mine": message.author.id != uid,
                "at": int(message.created_at.timestamp()),
                "text": plain(g, masked(body))[:1800],
                "files": len(message.attachments),
            }
        )
    notes = bot.store.db.execute(
        "SELECT actor,body,created FROM hb_notes WHERE guild=? AND channel=? ORDER BY rowid DESC LIMIT 10",
        (g.id, channel.id),
    )
    return {
        "channel": str(channel.id),
        "messages": lines[::-1],
        "notes": [[name_of(g, a), body, at] for a, body, at in notes],
    }


# Panelden gelen onay, ret, not, üstlenme ve düzeltme isteğini Registration bileşenine iletir.
# Kilit altında satırı yeniden okur; iki yetkilinin aynı başvuruya çelişen karar vermesini önler.
# Çağıran: modül düzeyi.
# Kullandığı: database.store.Denied, revision, core.panel_actor.PanelInteraction,
# services.panel_fields.parse, services.panel_fields.Field ve 3 yer daha.
async def application_act(bot, g, actor, op, data):
    """Başvuru kararını veya inceleme adımını uygula."""
    cog = bot.get_cog("Registration")
    number = data.get("id")
    if type(number) is not int or not 0 < number < 2**53:
        raise Denied("Başvuru seç.")
    row = cog.requests.open(g.id, number)
    if revision(row) != data.get("rev"):
        raise Denied("Başvuru değişti. Güncel bilgileri inceleyip yeniden dene.")
    i = PanelInteraction(bot, g, actor)
    text = ""
    if op in ("reject", "correction", "note"):
        limit = 240 if op == "reject" else 500
        text = parse(g, Field("text", "Metin", "area", 3, limit, required=True), data.get("text"))
    if op in ("approve", "reject"):
        await cog.resolve(i, number, op == "approve", text, expected=row)
        return i.note
    async with cog.registry.locks[g.id, row.user]:
        if cog.requests.open(g.id, number) != row:
            raise Denied("Başvuru değişti. Sayfayı yenile.")
        if op == "claim":
            cog.requests.claim(row, actor)
        elif op in ("note", "voice", "correction"):
            cog.requests.annotate(row, actor, op, text)
        else:
            raise Denied("Geçersiz işlem.")
        await cog.refresh_card(g, row)
    if op == "correction" and not await cog.notify_correction(g, row, text):
        return "Düzeltme isteği kaydedildi ancak özel mesaj iletilemedi."
    return {
        "claim": "Başvuru üstlenildi.",
        "note": "Not kaydedildi.",
        "voice": "Sesli teyit kaydedildi.",
        "correction": "Düzeltme isteği üyeye gönderildi.",
    }[op]


# Panel formunu doğrulayıp Events bileşenindeki çekiliş komutlarını çağırır. Kurallar tek yerde
# kalsın diye çekiliş mantığı burada yeniden yazılmaz.
# Çağıran: modül düzeyi.
# Kullandığı: writable, services.panel_fields.read, core.panel_actor.PanelInteraction,
# cogs.events.Events.start_draw, core.audit.audit_event ve 2 yer daha.
async def draw_act(bot, g, actor, op, data):
    """Çekilişi aç, düzenle, sonuçlandır veya yeniden çek."""
    cog = bot.get_cog("Events")
    if op == "create":
        channel = writable(g, data)
        v = read(g, DRAW, data.get("values"))
        i = PanelInteraction(bot, g, actor, channel)
        await cog.start_draw.callback(
            cog, i, v["prize"], v["minutes"], v["winners"], v["capacity"], v["role"], v["xp"]
        )
        await audit_event(
            bot, g, f"{channel.mention} · Çekiliş açıldı", "bot", actor_id=actor, title=v["prize"]
        )
        return "Çekiliş yayımlandı."
    mid = snowflake(data.get("id"))
    table = "draw_archive" if op == "reroll" else "giveaways"
    row = bot.store.db.execute(
        f"SELECT channel FROM {table} WHERE guild=? AND message=?", (g.id, mid)
    ).fetchone()
    channel = g.get_channel_or_thread(row[0]) if row else None
    if not channel:
        raise Denied("Çekiliş veya kanalı bulunamadı. Sayfayı yenile.")
    i = PanelInteraction(bot, g, actor, channel)
    if op == "edit":
        v = read(g, EDIT, data.get("values"))
        await cog.manage.callback(
            cog,
            i,
            "düzenle",
            str(mid),
            süre=v["minutes"],
            ödül=v["prize"],
            xp=v["xp"],
            şart=v["role"],
            kaldır=v["role"] is None,
        )
        return "Çekiliş güncellendi."
    if op == "rules":
        v = read(g, RULES, data.get("values"))
        if not any(v.values()):
            bot.store.put(g.id, f"rules:{mid}", None)
            return "Ek şartlar kaldırıldı."
        await cog.manage.callback(
            cog,
            i,
            "düzenle",
            str(mid),
            tag=v["tag"] or "-",
            gün=v["days"],
            mesaj=v["messages"],
            ses=v["voice"],
        )
        return "Ek şartlar kaydedildi ve kanalda duyuruldu."
    if op not in ("finish", "cancel", "reroll"):
        raise Denied("Geçersiz işlem.")
    mode = {"finish": "bitir", "cancel": "iptal", "reroll": "yeniden"}[op]
    await cog.manage.callback(cog, i, mode, str(mid))
    return {
        "finish": "Çekiliş sonuçlandı.",
        "cancel": "Çekiliş iptal edildi.",
        "reroll": "Yeni kazanan kanalda duyuruldu.",
    }[op]


# Süren çekilişin en çok 500 katılımcısını ad ve avatarla döndürür. Sonuçlanmış çekilişte boş liste
# göstermek yerine sayfanın yenilenmesini ister.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: services.panel_fields.snowflake, database.store.Denied,
# services.member_panel.name_of, services.member_panel.avatar.
def entrants(bot, g, data):
    mid = snowflake(data.get("id"))
    if not bot.store.db.execute(
        "SELECT 1 FROM giveaways WHERE guild=? AND message=?", (g.id, mid)
    ).fetchone():
        raise Denied("Çekiliş sonuçlanmış. Sayfayı yenile.")
    rows = bot.store.db.execute(
        "SELECT user FROM entries WHERE message=? ORDER BY user LIMIT 500", (mid,)
    )
    return [[str(u), name_of(g, u), avatar(g.get_member(u))] for (u,) in rows]


# Paneldeki düğmeyi TICKET_OPS üzerinden komut işlemine çevirir. Gereken üye, konu veya not alanını
# doğrular ve Events bileşenindeki talep komutunu çalıştırır.
# Çağıran: modül düzeyi.
# Kullandığı: open_ticket, core.panel_actor.PanelInteraction, cogs.ticket_views.close_request,
# services.panel_fields.parse, services.panel_fields.Field ve 2 yer daha.
async def ticket_act(bot, g, actor, op, data):
    """/talep işlemlerini seçilen talep kanalında uygula."""
    if op in ("presetSave", "presetDelete"):
        return preset_act(bot.store, g, op, data)
    channel, _ = open_ticket(bot, g, data)
    cog = bot.get_cog("Events")
    i = PanelInteraction(bot, g, actor, channel)
    if op == "close":
        from cogs.ticket_views import close_request

        await close_request(i)
        return "Talep kapatıldı."
    if op == "note":
        body = parse(g, Field("text", "Not", "area", 1, 300, required=True), data.get("text"))
        await cog.ticket.callback(cog, i, "not-ekle", not_metni=body)
        return "Yetkili notu eklendi."
    if op not in TICKET_OPS:
        raise Denied("Geçersiz işlem.")
    member = topic = None
    if op in ("assign", "add", "remove"):
        member = parse(g, Field("member", "Üye", "member", required=True), data.get("member"))
    if op == "transfer":
        topic = parse(
            g, Field("topic", "Kategori", "text", 1, 40, required=True), data.get("topic")
        )
    await cog.ticket.callback(cog, i, TICKET_OPS[op], üye=member, kategori=topic)
    return "Talep güncellendi."


# Uyarı, susturma, mesaj silme veya kapatma isteğini services.reports işlevlerine yollar. Discord
# kartı ile panel aynı yolu kullandığı için iki taraf farklı sonuç üretmez.
# Çağıran: modül düzeyi.
# Kullandığı: services.panel_fields.parse, services.panel_fields.Field,
# core.panel_actor.PanelInteraction, services.reports.punish, services.reports.remove ve 2 yer
# daha.
async def report_act(bot, g, actor, op, data):
    """Bildirimi log kartındaki düğmelerle aynı kurallara göre sonuçlandır."""
    number = parse(g, Field("id", "Bildirim", "int", 1, 2**53, required=True), data.get("id"))
    i = PanelInteraction(bot, g, actor)
    if op in ("warn", "timeout"):
        reason = parse(
            g, Field("reason", "Sebep", "text", 1, 180, required=True), data.get("reason")
        )
        minutes = None
        if op == "timeout":
            field = Field("minutes", "Süre · dakika", "int", 1, 1440, required=True)
            minutes = str(parse(g, field, data.get("minutes")))
        await reports.punish(i, number, op, reason, minutes)
        return ("Üye uyarıldı" if op == "warn" else "Üye susturuldu") + " ve bildirim kapandı."
    if op == "delete":
        return await reports.remove(i, number) + "."
    if op == "close":
        return f"Bildirim kapandı · {await reports.finish(i, number)}."
    raise Denied("Geçersiz işlem.")


# Kart seçilmediyse düz metin, seçildiyse Embed içeren gönderim ayarlarını döndürür. channel_act bu
# sözlüğü doğrudan kanal gönderimine açar.
# Çağıran: conversation, channel_act, services.previews.send.
def message(v):
    """Formdaki mesajı veya kartı gönderilecek hale getir."""
    if not v["card"]:
        return {"content": v["body"]}
    return {
        "embed": discord.Embed(
            title=v["title"] or None, description=v["body"], color=discord.Color.blurple()
        )
    }


# Metin kutusundaki satırları seçeneklere ayırır, boş satırları atar. Discord oylamayı reddetmeden
# önce sayı ve uzunluk sınırını anlaşılır bir hatayla bildirir.
# Çağıran: channel_act, services.previews.poll.
# Kullandığı: database.store.Denied.
def poll_answers(text):
    """Her satırdaki seçeneği ayır ve Discord sınırlarını denetle."""
    answers = [a.strip() for a in text.splitlines() if a.strip()]
    if not 2 <= len(answers) <= 6 or any(len(a) > 55 for a in answers):
        raise Denied("2–6 seçenek yaz. Her seçenek en fazla 55 karakter olabilir.")
    return answers


# Yanıt metninin başına kurucunun etiketini koyar. Mesaj bot hesabından gittiği için kimin yazdığı
# ancak bu satırla anlaşılır.
# Çağıran: cogs.dashboard.Dashboard.perform, services.previews.reply.
def owner_reply(actor, body):
    """Kurucunun destek talebine panelden yazdığı yanıt."""
    return f"**🛟 Kurucu yanıtı · <@{actor}>**\n{body.strip()}"


# Form alanındaki kanalı çözer ve görme, yazma, bağlantı izinlerini sınar. Çekiliş, oylama ve mesaj
# gönderimi yarıda kalmasın diye işlemden önce çağrılır.
# Çağıran: services.designer.act, draw_act, channel_act.
# Kullandığı: services.panel_fields.parse, services.panel_fields.Field, database.store.Denied.
def writable(g, data):
    """Botun mesaj ve kart gönderebildiği sohbeti doğrula."""
    channel = parse(g, Field("channel", "Kanal", "chat", required=True), data.get("channel"))
    perms = channel.permissions_for(g.me)
    if not (perms.view_channel and perms.send_messages and perms.embed_links):
        raise Denied("Botun bu kanala mesaj ve bağlantı gönderme izni yok.")
    return channel


# Kanal sayfasındaki tüm işlemleri dallandırır; kilit ve yavaş mod Admin, oylama ve etkinlik
# Community komutlarına gider. Temizlik toplu silme sınırında kalır ve denetim kaydı bırakır.
# Çağıran: modül düzeyi.
# Kullandığı: writable, services.panel_fields.read, core.panel_actor.PanelInteraction, message,
# poll_answers ve 7 yer daha.
async def channel_act(bot, g, actor, op, data):
    """Kanalı kilitle, yavaşlat, temizle veya kanala içerik gönder."""
    admin, community = bot.get_cog("Admin"), bot.get_cog("Community")
    if op in ("send", "poll", "event"):
        channel = writable(g, data)
        v = read(g, FORMS[op], data.get("values"))
        i = PanelInteraction(bot, g, actor, channel)
        if op == "send":
            await channel.send(**message(v), allowed_mentions=discord.AllowedMentions.none())
            label = "Mesaj gönderildi"
        elif op == "poll":
            answers = poll_answers(v["answers"])
            await community.poll.callback(
                community,
                i,
                v["question"],
                *(answers + [None] * (6 - len(answers))),
                v["hours"],
                v["multiple"],
            )
            label = "Oylama açıldı"
        else:
            await community.event.callback(
                community,
                i,
                v["title"],
                v["minutes"],
                v["details"] or None,
                v["length"],
                v["voice"],
                v["weekly"],
            )
            label = "Etkinlik duyuruldu"
        await audit_event(
            bot, g, f"{channel.mention} · {label}", "bot", actor_id=actor, title="Web paneli"
        )
        return i.note if op == "event" else label + "."
    channel = parse(g, Field("channel", "Kanal", "chat", required=True), data.get("channel"))
    i = PanelInteraction(bot, g, actor, channel)
    if op in ("lock", "unlock"):
        await getattr(admin, op).callback(admin, i)
        return f"#{channel.name} " + ("kilitlendi." if op == "lock" else "açıldı.")
    if op == "slow":
        field = Field("seconds", "Yavaş mod · saniye", "int", 0, 21600, required=True)
        seconds = parse(g, field, data.get("seconds"))
        await admin.slowmode.callback(admin, i, seconds)
        return f"#{channel.name} yavaş mod · {seconds} saniye."
    if op == "purge":
        from cogs.cleanup import verify

        verify(i)
        field = Field("count", "Mesaj sayısı", "int", 1, 100, required=True)
        count = parse(g, field, data.get("count"))
        person = data.get("member")
        kinds = Field("kind", "Tür", "choice", options=(("", "Hepsi"), *KINDS.items()))
        kind = parse(g, kinds, data.get("kind") or "")
        text = parse(g, Field("text", "Geçen kelime", "text", 2, 100), data.get("text") or "")
        # Ayrılan üyenin mesajları da silinebilsin diye kimlik yeterli.
        match = MessageMatch(
            discord.Object(id=snowflake(person)) if person else None,
            kind or None,
            text or None,
            content=bot.intents.message_content,
        )
        if admin.busy(g.id, channel.id):
            raise Denied("Bu kanalda bir temizlik sürüyor.")
        # Eski mesajlar tek tek silinir ve isteği uzatır. Toplu silme sınırında dur.
        since = discord.utils.utcnow() - timedelta(days=13, hours=23)
        # Filtrede eşleşme ararken istek uzamasın diye tarama da sınırlı.
        limit = PURGE_SCAN if match else count
        chosen, scanned = [], 0
        async for m in channel.history(limit=limit, after=since, oldest_first=False):
            scanned += 1
            if m.pinned or not m.type.is_deletable() or (match and not match.matches(m)):
                continue
            chosen.append(m)
            if len(chosen) == count:
                break
        admin.track_deleted(chosen)
        if chosen:
            await channel.delete_messages(chosen, reason=f"Web paneli • {actor}")
        await audit_event(
            bot,
            g,
            f"{channel.mention} · {len(chosen)} mesaj silindi"
            + (f" · Filtre: {match}" if match else ""),
            "message",
            actor_id=actor,
            title="Panelden temizlik",
        )
        if match and scanned == PURGE_SCAN and len(chosen) < count:
            return f"{len(chosen)} mesaj silindi. Son {PURGE_SCAN} mesaj tarandı, daha eskisi için Discord’da /temizle kullan."
        return f"{len(chosen)} mesaj silindi. Sabitlenen ve 14 günden eski mesajlar korundu."
    raise Denied("Geçersiz işlem.")


ACTS = {
    "applications": application_act,
    "draws": draw_act,
    "tickets": ticket_act,
    "channels": channel_act,
    "reports": report_act,
}


# İstekteki sayfa adına göre ACTS tablosundan doğru işleyiciyi seçer. Web panelinin yazma işlemleri
# bu tek kapıdan geçer, bilinmeyen sayfa burada elenir.
# Çağıran: services.staff_panel.desk_act.
# Kullandığı: database.store.Denied.
async def act(bot, g, actor, data):
    """İşlemi ilgili sayfanın kurallarıyla uygula."""
    view, op = data.get("view"), data.get("op")
    if view not in ACTS or not isinstance(op, str):
        raise Denied("Geçersiz işlem.")
    return await ACTS[view](bot, g, actor, op, data)
