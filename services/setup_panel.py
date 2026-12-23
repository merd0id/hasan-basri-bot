"""Web panelindeki Kurulum sayfası. Komutla yapılan sunucu ayarlarını tek yerde toplar.

Her grup alanlarını tanımlar, güncel değerlerini okur ve kaydı mevcut komutun denetiminden geçirir.
"""

import json
from dataclasses import dataclass, field

import discord

from core.audit import ROUTES, audit_event, destination, usable
from core.panel_actor import PanelInteraction
from core.permissions import configure_roles
from database.store import Denied
from services.panel_fields import Field, lists, read
from services.ranking import LEVEL_TEXT

LIMITS = ("kanal", "rol", "emoji", "webhook", "ban", "at", "bot")
TICKET_SWITCHES = {
    "üstlen": "Talebi üstlenme",
    "devret": "Başka yetkiliye devretme",
    "aktar": "Konuyu değiştirme",
    "öncelik": "Öncelik verme",
    "uzat": "Süreyi 24 saat uzatma",
    "kilitle": "Üyenin yazmasını durdurma",
    "ekle": "Talebe üye ekleme",
    "çıkar": "Talepten üye çıkarma",
    "ses": "Sesli destek odası açma",
    "dışa-aktar": "Görüşmeyi dosyaya aktarma",
}
COUNTERS = (
    "üye",
    "ses",
    "boost",
    "bot",
    "tag",
    "rol",
    "çevrimiçi",
    "meşgul",
    "boşta",
    "aktif",
    "aktif-toplam",
)
MEASURES = ("seviye", "mesaj", "dakika", "boost", "sezon")
BIRTHDAY_TEXT = "İyi ki doğdun {üye}! 🎂"


def same(values):
    return tuple((v, v[:1].upper() + v[1:]) for v in values)


class Context:
    """Bir grubu okurken veya kaydederken gereken nesneleri taşı."""

    def __init__(self, bot, guild, actor=None):
        self.bot, self.g, self.actor = bot, guild, actor
        self.store, self.db, self.gid = bot.store, bot.store.db, guild.id

    def get(self, key, default=None):
        return self.store.get(self.gid, key, default)

    def put(self, **values):
        for key, value in values.items():
            self.store.put(self.gid, key, value)

    def number(self, key, default=0):
        return int(self.get(key, default) or 0)

    def ident(self, key):
        """Kayıtlı kimliği seçim listesinin beklediği metin olarak ver."""
        value = self.get(key)
        return value if value and value != "0" else ""

    def keyed(self, prefix):
        """Ön ekle saklanan ayarları (ad, değer) olarak listele."""
        rows = self.db.execute(
            "SELECT key,value FROM preferences WHERE guild=? AND substr(key,1,?)=? ORDER BY key",
            (self.gid, len(prefix), prefix),
        )
        return [(key[len(prefix) :], value) for key, value in rows]

    def role(self, rid):
        return getattr(self.g.get_role(int(rid or 0)), "name", "Silinmiş rol")

    def room(self, cid):
        return getattr(self.g.get_channel(int(cid or 0)), "name", "Silinmiş kanal")

    async def run(self, cog, name, *args, channel=None, **kwargs):
        """Mevcut komutun işlevini kurucu adına çağır."""
        module = self.bot.get_cog(cog)
        i = PanelInteraction(self.bot, self.g, self.actor, channel)
        await getattr(module, name).callback(module, i, *args, **kwargs)
        return i.note


@dataclass
class Item:
    """Listelenen kayıtlar: ekleme formu, okuma ve kaldırma işlevi."""

    title: str
    empty: str
    fields: object
    rows: object
    add: object
    remove: object


@dataclass
class Action:
    """Kaydetmeden ayrı çalışan düğme."""

    title: str
    hint: str
    run: object
    fields: object = ()


@dataclass
class Group:
    title: str
    icon: str
    hint: str
    section: str
    module: str = ""
    fields: object = ()
    values: object = None
    save: object = None
    items: dict = field(default_factory=dict)
    actions: dict = field(default_factory=dict)


def resolve(fields, c):
    """Seçenekleri sunucuya göre değişen grupların alanlarını üret."""
    return fields(c) if callable(fields) else fields


# Temel roller


def roles_values(c):
    pair = c.store.roles(c.gid) or ("", "")
    return {"moderator": str(pair[0]), "member": str(pair[1])}


async def roles_save(c, v):
    configure_roles(c.g, c.store, v["moderator"], v["member"])


# Kayıt

REGISTRATION = (
    Field(
        "public", "Başvuru kanalı", "channel", required=True, hint="Kayıt paneli burada görünür."
    ),
    Field("review", "İnceleme kanalı", "channel", required=True, hint="Yetkililere özel olmalı."),
    Field("results", "Sonuç kanalı", "channel", required=True, hint="Yetkililere özel olmalı."),
    Field("rules", "Kurallar kanalı", "channel", required=True),
    Field(
        "staff",
        "Kayıt yetkilisi",
        "role",
        required=True,
        hint="Moderatör rolünün altında, Üye rolünün üstünde olmalı.",
    ),
    Field("visitor", "Kayıtsız rolü", "role", required=True, hint="Üye rolünün altında olmalı."),
    Field(
        "nick",
        "Takma ad şablonu",
        "text",
        1,
        36,
        required=True,
        hint="Onaylanan üyeye verilir. {adı} zorunlu, {yaş} isteğe bağlı.",
    ),
    Field(
        "welcome",
        "Panel giriş metni",
        "area",
        1,
        500,
        hint="Boş bırakırsan hazır metin gösterilir.",
    ),
    Field(
        "reminder",
        "Bekleyen başvuru hatırlatması · saat (0 kapalı)",
        "int",
        0,
        168,
        required=True,
        hint="Süre dolunca kayıt yetkilisi rolü inceleme kanalında bir kez etiketlenir.",
    ),
)


def registration_values(c):
    from services.registration import nick_template

    saved = (c.get("registration") or "").split(",")
    keys = ("public", "review", "results", "rules", "staff", "visitor")
    return dict(zip(keys, saved if len(saved) == 6 else [""] * 6, strict=True)) | {
        "nick": nick_template(c.store, c.gid),
        "welcome": c.get("welcome_text") or "",
        "reminder": c.number("registration_reminder"),
    }


async def registration_save(c, v):
    from services.registration import DEFAULT_NICK, registration_nick

    registration_nick(v["nick"], "Deneme", 18)
    await c.run(
        "Controls",
        "setup_registration",
        v["public"],
        v["review"],
        v["results"],
        v["rules"],
        v["staff"],
        v["visitor"],
        v["welcome"] or None,
    )
    c.put(
        registration_nick=None if v["nick"] == DEFAULT_NICK else v["nick"],
        registration_reminder=v["reminder"] or None,
    )


async def registration_publish(c, v):
    from cogs.registration import publish_panel

    await publish_panel(c.bot, c.g)
    return "Kayıt paneli yayımlandı."


async def registration_auto(c, v):
    from cogs.registration_setup import apply, discover, inspect

    async with c.bot.get_cog("Registration").registry.locks[c.gid, 0]:
        roles, channels, category = discover(c.bot, c.g)
        inspect(c.bot, c.g, roles, channels)
        await apply(c.bot, c.g, roles, channels, category, v["guest"])
    return "Kayıt kanalları ve rolleri hazır. Şimdi kayıt panelini yayımla."


# Log kanalları


def log_fields(c):
    rooms = [(str(ch.id), "#" + ch.name) for ch in c.g.text_channels if usable(ch, c.g, c.store)]
    # Kayıtlı kanal artık uygun değilse de görünsün, yoksa kaydetmek ayarı sessizce siler.
    for key in ["log", *("log:" + k for k in ROUTES)]:
        cid = c.ident(key)
        if cid and cid not in dict(rooms):
            rooms.append((cid, f"⚠️ {c.room(cid)} · izinleri kontrol et"))
    return (
        Field(
            "log",
            "Ortak log kanalı",
            "choice",
            options=(("", "Kapalı"), *rooms),
            hint="Kendi kanalı seçilmeyen kayıtlar buraya gelir. Yalnızca yetkililere özel kanallar listelenir.",
        ),
        *(
            Field(
                "log:" + kind,
                f"{icon} {title}",
                "choice",
                options=(("", "Ortak kanal"), ("0", "Kapalı"), *rooms),
                hint=text,
            )
            for kind, (icon, title, _, text) in ROUTES.items()
        ),
        Field(
            "cache",
            "Kalıcı mesaj önbelleği",
            "bool",
            hint="İzinli metinleri en çok 7 gün, ekleri 24 saat tutar. Kapatmak önbelleği siler.",
        ),
        Field(
            "hour",
            "Günlük rapor saati",
            "choice",
            options=(("-1", "Kapalı"), *((str(h), f"{h:02}.00") for h in range(24))),
            hint="Dünün özeti Bot loguna gönderilir.",
        ),
        Field(
            "digest",
            "Kurucuya özel rapor",
            "choice",
            options=same(("Kapalı", "Günlük", "Haftalık")),
            hint="Saat 09.00’da özel mesajla gelir. Haftalık rapor pazartesi gönderilir.",
        ),
    )


def log_values(c):
    return {
        "log": c.ident("log"),
        **{"log:" + k: c.get("log:" + k) or "" for k in ROUTES},
        "cache": c.get("log_cache") == "1",
        "hour": c.get("log_hour", "-1"),
        "digest": c.get("owner_digest") or "Kapalı",
    }


async def log_save(c, v):
    keys = ["log", *("log:" + k for k in ROUTES)]
    for key in keys:
        # Değişmeyen hedefi yeniden denetleme. Yeni seçim özel ve yazılabilir olmalı.
        if (
            v[key] not in ("", "0")
            and v[key] != c.get(key)
            and not usable(c.g.get_channel(int(v[key])), c.g, c.store)
        ):
            raise Denied("Botun yazabildiği, yalnızca yetkililere açık bir kanal seç.")
    previous = {key: c.get(key) for key in keys}
    c.put(**{key: v[key] or None for key in keys})
    try:
        if int(v["hour"]) >= 0 and not destination(c.bot, c.g, "bot")[0]:
            raise Denied("Günlük rapor için Bot kayıtlarına özel bir kanal seç.")
        if (
            v["cache"]
            and c.get("log_cache") != "1"
            and (
                not c.bot.intents.message_content
                or not destination(c.bot, c.g, "message")[0]
                or c.get("log_preview") != "1"
            )
        ):
            raise Denied(
                "Önbellek için Mesajlar kaydına özel kanal seç, mesaj erişimini ve Ayarlar’daki Log metnini aç."
            )
    except Denied:
        c.put(**previous)
        raise
    c.put(log_cache=int(v["cache"]), log_hour=v["hour"], owner_digest=v["digest"])


# Seviye

XP = (
    Field("xp", "Mesaj başına XP", "int", 1, 100, required=True),
    Field("exempt", "Puan kazanmayacak rol", "role"),
    Field("channel", "Seviye duyuru kanalı", "channel", hint="Boş bırakırsan duyuru yapılmaz."),
    Field("text", "Duyuru metni", "text", 1, 300, required=True, hint="{üye} ve {seviye} kullan."),
    Field("off", "Puan kazanılmayan kanallar", "chats"),
)


def xp_values(c):
    return {
        "xp": c.number("message_xp", 10),
        "exempt": c.ident("xp_exempt"),
        "channel": c.ident("level_channel"),
        "text": c.get("level_text", LEVEL_TEXT),
        "off": [cid for cid, _ in c.keyed("rank_off:") if c.g.get_channel(int(cid))],
    }


async def xp_save(c, v):
    await c.run("Ranks", "xpconfig", v["xp"], v["exempt"], v["channel"], v["text"])
    # Komut yazılmayan alanı korur. Formda boş bırakılan alan ise ayarı kaldırır.
    for key, name in (("xp_exempt", "exempt"), ("level_channel", "channel")):
        if not v[name]:
            c.put(**{key: None})
    chosen = {str(ch.id) for ch in v["off"]}
    for cid in {cid for cid, _ in c.keyed("rank_off:")} | chosen:
        c.put(**{"rank_off:" + cid: "1" if cid in chosen else None})
    c.bot.get_cog("Ranks").refresh(c.g)


def rewards(c):
    rows = []
    for rid, value in c.keyed("reward:"):
        measure, _, amount = value.partition(":")
        rows.append([rid, c.role(rid), f"{measure.capitalize()} · {amount}"])
    return rows


async def reward_add(c, v):
    return await c.run("Automation", "reward", v["role"], v["measure"], v["amount"])


def forget(prefix, label):
    """Ön ekli kaydı, rolü veya kanalı silinmiş olsa bile kaldır."""

    async def remove(c, key):
        if key not in dict(c.keyed(prefix)):
            raise Denied("Kayıt bulunamadı. Sayfayı yenile.")
        c.put(**{prefix + key: None})
        return label

    return remove


# Koruma


def guard_fields(c):
    return (
        Field(
            "protect", "Sohbet koruması", "bool", hint="Davet bağlantısı ve spam mesajlarını siler."
        ),
        Field("mentions", "Bir mesajda en çok etiket", "int", 1, 50, required=True),
        Field("flood", "8 saniyede en çok mesaj", "int", 2, 20, required=True),
        Field("duplicates", "8 saniyede en çok aynı mesaj", "int", 2, 20, required=True),
        Field("caps", "Büyük harf yüzdesi (0 kapalı)", "int", 0, 100, required=True),
        Field("emoji", "Bir mesajda en çok emoji (0 kapalı)", "int", 0, 100, required=True),
        Field("links", "Tüm bağlantıları engelle", "bool"),
        Field("filter_exempt", "Filtrelerden muaf rol", "role"),
        Field(
            "nsfw",
            "Yetişkin ve yasadışı siteler",
            "choice",
            options=(("kapalı", "Kapalı"), ("izle", "İzle, silme"), ("kaldır", "Sil ve kaydet")),
        ),
        Field(
            "nsfw_domains",
            "Ek yasaklı alan adları",
            "area",
            1,
            400,
            hint="Boşlukla ayır. Örnek: site.example",
        ),
        Field(
            "auto_emergency",
            "Yetkili sınırı aşılınca acil durumu aç",
            "bool",
            hint="Moderatör komutları sen kapatana kadar durur.",
        ),
        Field("audit_exempt", "Yetkili sınırından muaf rol", "role"),
        *(
            Field(
                "limit:" + k,
                f"60 saniyede en çok {k} işlemi (0 kapalı)",
                "int",
                0,
                100,
                required=True,
            )
            for k in LIMITS
        ),
    )


def guard_values(c):
    return {
        "protect": c.get("protect") == "1",
        "mentions": c.number("mentions", 5),
        "flood": c.number("flood", 6),
        "duplicates": c.number("duplicates", 3),
        "caps": c.number("caps"),
        "emoji": c.number("emoji"),
        "links": c.get("links") == "1",
        "filter_exempt": c.ident("filter_exempt"),
        "nsfw": c.get("nsfw", "kapalı"),
        "nsfw_domains": c.get("nsfw_domains") or "",
        "auto_emergency": c.get("auto_emergency") == "1",
        "audit_exempt": c.ident("audit_exempt"),
        **{"limit:" + k: c.number("limit:" + k) for k in LIMITS},
    }


async def guard_save(c, v):
    from cogs.content_guard import require_log
    from cogs.filter_panel import domains

    if v["nsfw"] != "kapalı" and v["nsfw"] != c.get("nsfw", "kapalı"):
        require_log(c.bot, c.g)
    if v["protect"] and c.get("protect") != "1" and not c.bot.intents.message_content:
        raise Denied("Mesaj içeriği erişimi kapalı.")
    sites = domains(v["nsfw_domains"])
    changes = {k: v[k] for k in ("mentions", "flood", "duplicates", "caps", "emoji", "nsfw")} | {
        "limit:" + k: v["limit:" + k] for k in LIMITS
    }
    c.put(
        **changes,
        protect=1 if v["protect"] else None,
        links=int(v["links"]),
        nsfw_domains=sites,
        auto_emergency=int(v["auto_emergency"]),
        filter_exempt=v["filter_exempt"].id if v["filter_exempt"] else "0",
        audit_exempt=v["audit_exempt"].id if v["audit_exempt"] else None,
    )


# Destek


def support_topics(c):
    from cogs.ticket_views import TOPICS, topics

    return topics(c.get("topics", ",".join(TOPICS)))


def support_fields(c):
    return (
        Field(
            "claim",
            "Üstlenme süresi · dakika (0 süresiz)",
            "int",
            0,
            1440,
            required=True,
            hint="Yetkili bu sürede yanıt vermezse talep yeniden boşa çıkar.",
        ),
        Field("hours", "Talep kanalının ömrü · saat", "int", 1, 720, required=True),
        *(
            Field(f"staff:{n}", f"{topic} yetkilisi", "role", hint="Bu konudaki talepleri görür.")
            for n, topic in enumerate(support_topics(c))
        ),
        *(Field("on:" + op, label, "bool") for op, label in TICKET_SWITCHES.items()),
    )


def support_values(c):
    return {
        "claim": c.number("claim_minutes"),
        "hours": c.number("support_hours", 48),
        **{f"staff:{n}": c.ident("staff:" + t) for n, t in enumerate(support_topics(c))},
        **{"on:" + op: not c.get("ticket_off:" + op) for op in TICKET_SWITCHES},
    }


async def support_save(c, v):
    events = c.bot.get_cog("Events")
    for n, topic in enumerate(support_topics(c)):
        role = v[f"staff:{n}"]
        if (str(role.id) if role else "") != c.ident("staff:" + topic):
            await events.assign_staff(PanelInteraction(c.bot, c.g, c.actor), topic, role)
    c.put(
        claim_minutes=v["claim"],
        support_hours=v["hours"],
        **{"ticket_off:" + op: None if v["on:" + op] else 1 for op in TICKET_SWITCHES},
    )


def support_publish_fields(c):
    return (
        Field("channel", "Panelin gönderileceği kanal", "channel", required=True),
        Field(
            "topics",
            "Konular · virgülle ayır",
            "area",
            1,
            800,
            required=True,
            default=", ".join(support_topics(c)),
        ),
        Field("text", "Panel başlığı", "text", 1, 400, required=True, default="Destek merkezi"),
    )


async def support_publish(c, v):
    hours = c.number("support_hours", 48)
    channel = sendable(c, v["channel"])
    await c.run("Events", "setup_support", hours, v["topics"], v["text"], channel=channel)
    return "Destek paneli yayımlandı. Eski paneli kanaldan silebilirsin."


def sendable(c, channel):
    perms = channel.permissions_for(c.g.me)
    if not (perms.view_channel and perms.send_messages and perms.embed_links):
        raise Denied("Botun bu kanala mesaj ve bağlantı gönderme izni yok.")
    return channel


# Davet, doğum günü, etiket ve odalar

INVITES = (
    Field("track", "Davet takibi", "bool", hint="Üyenin hangi davetle geldiğini kaydeder."),
    Field("goal", "Ödül için gereken davet (0 kapalı)", "int", 0, 100000, required=True),
    Field("role", "Ödül rolü", "role", hint="Üye rolünün altında, ek izinsiz bir rol seç."),
)


def invites_values(c):
    return {
        "track": c.get("track") == "1",
        "goal": c.number("goal"),
        "role": c.ident("invite_reward"),
    }


async def invites_save(c, v):
    await c.run(
        "Safety",
        "configure",
        v["track"],
        v["goal"],
        ödül=v["role"],
        ödül_kaldır=v["role"] is None,
    )


BIRTHDAY = (
    Field("channel", "Kutlama kanalı", "channel", hint="Boş bırakırsan kutlama yapılmaz."),
    Field("role", "Gün boyu verilecek rol", "role"),
    Field("text", "Kutlama metni", "text", 1, 300, required=True, hint="{üye} kullan."),
)


def birthday_values(c):
    channel, role, text = json.loads(c.get("celebrate") or "null") or (0, 0, BIRTHDAY_TEXT)
    return {
        "channel": str(channel) if channel else "",
        "role": str(role) if role else "",
        "text": text,
    }


async def birthday_save(c, v):
    await c.run("Automation", "birthday", v["channel"], v["role"], v["text"])


TAG = (
    Field("text", "Kullanıcı adında aranacak metin", "text", 2, 20, hint="Boş bırakırsan kapanır."),
    Field("role", "Verilecek rol", "role"),
)


async def tag_save(c, v):
    await c.run("Automation", "tag", v["text"] or None, v["role"])


async def rooms_save(c, v):
    c.put(lobby=v["lobby"].id if v["lobby"] else None)


async def rooms_create(c, v):
    return await c.run("Controls", "lobby", v["category"])


# Sayaçlar


def counters(c):
    rows = []
    for cid, value in c.keyed("counter:"):
        kind, _, rid = value.partition(":")
        rows.append(
            [cid, c.room(cid), kind.capitalize() + (f" · {c.role(rid)}" if kind == "rol" else "")]
        )
    return rows


async def counter_add(c, v):
    return await c.run("Automation", "counter", v["channel"], v["kind"], v["role"])


# Seçilebilir roller


async def selectable_add(c, v):
    return await c.run("Community", "allow_role", v["role"], True)


async def join_save(c, v):
    if (str(v["role"].id) if v["role"] else "") != c.ident("join_role"):
        await c.run("Welcome", "auto", v["role"])


async def role_panel(c, v):
    channel = sendable(c, v["channel"])
    await c.bot.get_cog("Automation").panel(PanelInteraction(c.bot, c.g, c.actor, channel))
    return "Rol seçim paneli gönderildi."


async def bulk_role(c, v):
    mode = "toplu" if v["mode"] == "all" else "rastgele"
    await c.run("Automation", "manage", v["role"], mode, None, v["minutes"], v["count"] or 1)
    return f"{v['role'].name} rolü seçilen üyelere verildi."


# İsim değiştirme ve komut erişimi


async def nickname_save(c, v):
    c.put(nickname_symbol=v["symbol"] or None)


async def nickname_create(c, v):
    return await c.run("Nicknames", "setup_role", c.get("nickname_symbol"))


def policies(c):
    rows = []
    for name, value in c.keyed("policy:"):
        rid, cid = json.loads(value)
        parts = [("@" + c.role(rid)) if rid else "", ("#" + c.room(cid)) if cid else ""]
        rows.append([name, "/" + name, " · ".join(p for p in parts if p)])
    return rows


def policy_fields(c):
    from cogs.policy import editable
    from core.presentation import CATEGORY

    return (
        Field(
            "name",
            "Komut",
            "choice",
            options=tuple((n, "/" + n) for n in sorted(CATEGORY) if editable(n)),
        ),
        Field("role", "Gereken rol", "role"),
        Field("channel", "İzin verilen kanal", "chat"),
    )


async def policy_add(c, v):
    return await c.run("Policy", "policy", v["name"], "ayarla", v["role"], v["channel"])


GROUPS = {
    "roles": Group(
        "Temel roller",
        "👑",
        "Moderatör ve onaylı üye rolünü seç. Diğer ayarların çoğu bu iki role dayanır.",
        "Temel",
        fields=(
            Field("moderator", "Moderatör rolü", "role", required=True),
            Field("member", "Üye rolü", "role", required=True, hint="Onaylanan üyelere verilir."),
        ),
        values=roles_values,
        save=roles_save,
    ),
    "log": Group(
        "Log kanalları ve raporlar",
        "📜",
        "Kayıtların hangi kanala gideceğini ve rapor saatlerini belirle.",
        "Temel",
        fields=log_fields,
        values=log_values,
        save=log_save,
    ),
    "policy": Group(
        "Komut erişimi",
        "🔐",
        "Bir slash komutunu belirli role veya kanala sınırla. Kurucu her zaman muaftır.",
        "Temel",
        items={
            "rules": Item(
                "Sınırlı komutlar",
                "Ek sınır yok.",
                policy_fields,
                policies,
                policy_add,
                forget("policy:", "Komut sınırı kaldırıldı."),
            )
        },
    ),
    "registration": Group(
        "Kayıt sistemi",
        "📝",
        "Başvuru kanallarını, kayıt rollerini ve takma ad şablonunu ayarla.",
        "Üyelik",
        "registration",
        REGISTRATION,
        registration_values,
        registration_save,
        actions={
            "auto": Action(
                "Kanalları ve rolleri otomatik kur",
                "Eksik kayıt kanallarını ve rollerini oluşturur, izinleri düzenler. Var olanlar korunur.",
                registration_auto,
                (Field("guest", "Yeni üyelere Kayıtsız rolü ver", "bool", default=True),),
            ),
            "publish": Action(
                "Kayıt panelini yayımla",
                "Kaydedilmiş ayarlarla başvuru kanalındaki paneli gönderir veya yeniler.",
                registration_publish,
            ),
        },
    ),
    "selectable": Group(
        "Seçilebilir roller",
        "🎭",
        "Üyelerin kendi seçeceği rolleri ve yeni üyelere verilecek rolü belirle.",
        "Üyelik",
        "roles",
        (
            Field(
                "role",
                "Yeni üyelere verilecek rol",
                "role",
                hint="Boş bırakırsan kapanır. Rol, Üye rolünün altında ve ek izinsiz olmalı.",
            ),
        ),
        lambda c: {"role": c.ident("join_role")},
        join_save,
        {
            "roles": Item(
                "Üyelerin seçebildiği roller",
                "Henüz seçilebilir rol yok.",
                (Field("role", "Rol", "role", required=True),),
                lambda c: [[rid, c.role(rid), ""] for rid, on in c.keyed("role:") if on == "1"],
                selectable_add,
                forget("role:", "Rol listeden çıkarıldı."),
            )
        },
        {
            "panel": Action(
                "Rol panelini gönder",
                "Üyeler rollerini bu mesajdaki menüden seçer.",
                role_panel,
                (Field("channel", "Kanal", "channel", required=True),),
            ),
            "bulk": Action(
                "Toplu rol ver",
                "Rolü olmayan onaylı üyelere rol verir. Bir seferde en fazla 50 üye.",
                bulk_role,
                (
                    Field("role", "Rol", "role", required=True),
                    Field(
                        "mode",
                        "Kime",
                        "choice",
                        options=(("all", "Tüm onaylı üyeler"), ("random", "Rastgele üyeler")),
                    ),
                    Field("count", "Rastgele üye sayısı", "int", 1, 50, default=1),
                    Field("minutes", "Süre · dakika (boş: süresiz)", "int", 1, 43200),
                ),
            ),
        },
    ),
    "names": Group(
        "İsim değiştirme",
        "✏️",
        "Seçtiğin üyelere kendi takma adını değiştirme hakkı ver.",
        "Üyelik",
        fields=(
            Field(
                "symbol",
                "Korunacak isim ön eki",
                "text",
                1,
                16,
                hint="Boş bırakırsan baştaki simgeler korunur.",
            ),
        ),
        values=lambda c: {"symbol": c.get("nickname_symbol") or ""},
        save=nickname_save,
        actions={
            "create": Action(
                "İsim Değiştirme rolünü oluştur",
                "Aynı adlı rol varsa onu kullanır, yoksa izinsiz bir rol açar. Rolü istediğin üyelere sen verirsin.",
                nickname_create,
            )
        },
    ),
    "invites": Group(
        "Davet takibi",
        "🔗",
        "Davetleri izle ve hedefe ulaşan üyelere rol ver.",
        "Üyelik",
        "invites",
        INVITES,
        invites_values,
        invites_save,
    ),
    "tag": Group(
        "Etiket rolü",
        "🏷️",
        "Kullanıcı adında etiketini taşıyan üyelere otomatik rol ver.",
        "Üyelik",
        "tag",
        TAG,
        lambda c: {"text": c.get("tag") or "", "role": c.ident("tag_role")},
        tag_save,
    ),
    "birthday": Group(
        "Doğum günü",
        "🎂",
        "Kutlama kanalını, metnini ve o gün verilecek rolü seç.",
        "Üyelik",
        "birthday",
        BIRTHDAY,
        birthday_values,
        birthday_save,
    ),
    "guard": Group(
        "Sohbet koruması ve sınırlar",
        "🛡️",
        "Spam, bağlantı ve site filtrelerini, yetkili işlem sınırlarını ayarla.",
        "Güvenlik",
        "guard",
        guard_fields,
        guard_values,
        guard_save,
    ),
    "support": Group(
        "Destek sistemi",
        "🎫",
        "Talep sürelerini, konu yetkililerini ve yetkililerin yapabileceklerini belirle.",
        "Güvenlik",
        "ticket",
        support_fields,
        support_values,
        support_save,
        actions={
            "publish": Action(
                "Destek panelini gönder",
                "Konuları günceller ve üyelerin talep açacağı mesajı gönderir.",
                support_publish,
                support_publish_fields,
            )
        },
    ),
    "xp": Group(
        "Seviye ve ödüller",
        "🏆",
        "XP miktarını, seviye duyurusunu ve otomatik ödül rollerini ayarla.",
        "Topluluk",
        "rank",
        XP,
        xp_values,
        xp_save,
        {
            "rewards": Item(
                "Ödül rolleri",
                "Henüz ödül rolü yok.",
                (
                    Field("role", "Rol", "role", required=True),
                    Field("measure", "Ölçüt", "choice", options=same(MEASURES)),
                    Field(
                        "amount",
                        "Gereken değer",
                        "int",
                        1,
                        1_000_000,
                        required=True,
                        hint="Sezon için 1, 2 veya 3 yaz.",
                    ),
                ),
                rewards,
                reward_add,
                forget("reward:", "Ödül kaldırıldı."),
            )
        },
    ),
    "rooms": Group(
        "Özel odalar",
        "🎧",
        "Üyelerin kendi ses odasını açacağı giriş kanalını seç.",
        "Topluluk",
        "room",
        (
            Field(
                "lobby",
                "Oda oluşturma kanalı",
                "voice",
                hint="Boş bırakırsan yeni oda açılmaz. Açık odalar korunur.",
            ),
        ),
        lambda c: {"lobby": c.ident("lobby")},
        rooms_save,
        actions={
            "create": Action(
                "Yeni giriş kanalı kur",
                "Seçtiğin kategoride izinleri hazır bir ses kanalı açar.",
                rooms_create,
                (Field("category", "Kategori", "category", required=True),),
            )
        },
    ),
    "counter": Group(
        "Sayaç kanalları",
        "📊",
        "Ses kanalı adında güncel üye, ses veya boost sayısını göster.",
        "Topluluk",
        "counter",
        items={
            "counters": Item(
                "Etkin sayaçlar",
                "Henüz sayaç yok.",
                (
                    Field("channel", "Ses kanalı", "voice", required=True),
                    Field("kind", "Tür", "choice", options=same(COUNTERS)),
                    Field("role", "Rol (yalnızca Rol türünde)", "role"),
                ),
                counters,
                counter_add,
                forget("counter:", "Sayaç durduruldu. Kanal silinmedi."),
            )
        },
    ),
}


def overview(bot, g):
    """Tüm grupların alanlarını ve kayıtlı değerlerini tarayıcı için derle."""
    from cogs.hub import enabled
    from services.previews import SETUP

    c = Context(bot, g)
    groups = []
    for key, group in GROUPS.items():
        fields = resolve(group.fields, c)
        groups.append(
            {
                "id": key,
                "title": group.title,
                "icon": group.icon,
                "hint": group.hint,
                "section": group.section,
                "off": bool(group.module and not enabled(c.store, c.gid, group.module)),
                "module": group.module,
                "fields": [f.view() for f in fields],
                "values": group.values(c) if group.values else {},
                "items": [
                    {
                        "id": name,
                        "title": item.title,
                        "empty": item.empty,
                        "fields": [f.view() for f in resolve(item.fields, c)],
                        "rows": item.rows(c),
                    }
                    for name, item in group.items.items()
                ],
                "actions": [
                    {
                        "id": name,
                        "title": action.title,
                        "hint": action.hint,
                        "fields": [f.view() for f in resolve(action.fields, c)],
                    }
                    for name, action in group.actions.items()
                ],
            }
        )
    return {"groups": groups, "lists": lists(g), "previews": [list(pair) for pair in SETUP]}


async def update(bot, g, actor, data):
    """Tek bir grubu kaydet veya grubun bir işlemini çalıştır. Geçmişe yazılacak özeti döndür."""
    group = GROUPS.get(data.get("group") if isinstance(data.get("group"), str) else None)
    if not group:
        raise Denied("Ayar grubunu seç.")
    c, op, name = Context(bot, g, actor), data.get("op"), data.get("name")
    if op == "save" and group.save:
        await group.save(c, read(g, resolve(group.fields, c), data.get("values")))
        note = "Kaydedildi."
    elif op == "run" and isinstance(name, str) and name in group.actions:
        action = group.actions[name]
        note = await action.run(c, read(g, resolve(action.fields, c), data.get("values", {})))
    elif op in ("add", "remove") and isinstance(name, str) and name in group.items:
        item = group.items[name]
        if op == "add":
            note = await item.add(c, read(g, resolve(item.fields, c), data.get("values")))
        else:
            ident = data.get("id")
            if not isinstance(ident, str) or len(ident) > 60:
                raise Denied("Kaldırılacak kaydı seç.")
            note = await item.remove(c, ident)
    else:
        raise Denied("Geçersiz işlem.")
    note = note or "İşlem tamamlandı."
    await audit_event(
        bot,
        g,
        discord.utils.escape_markdown(note)[:500],
        "bot",
        actor_id=actor,
        title=f"Panel · {group.title}",
    )
    return note
