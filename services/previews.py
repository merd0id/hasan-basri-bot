"""Web panelindeki önizlemeler.

Kartlar botun gerçekten gönderdiği işlevlerle üretilir. Hiçbir mesaj gönderilmez, hiçbir ayar
yazılmaz. Boş veya hatalı alanların yerine örnek metin konur ve ilk hata panelde gösterilir.
"""

import asyncio
import base64
import json
import re
import time
from datetime import datetime, timedelta

import discord

from core.panel_actor import PanelInteraction
from core.presentation import warning_card
from database import logbook
from database.store import Denied
from services import live_panel, setup_panel, shop, vip
from services import welcome_center as wc
from services.avatars import member_photo
from services.cards import birthday_card, profile_card, wallet_card
from services.member_panel import avatar, direct_card, score_of
from services.panel_fields import Field, parse, snowflake
from services.ranking import level, placement
from services.social_cards import promotion_card, rank_card

DM = "Özel mesaj"
MENTION = re.compile(r"<(@!?|@&|#)(\d{1,20})>")
SAMPLES = {
    "prize": "Ödülün adı",
    "question": "Sorun burada görünecek",
    "answers": "Birinci seçenek\nİkinci seçenek",
    "title": "Başlık",
    "body": "Mesajın burada görünecek.",
    "text": "Metnin burada görünecek.",
    "reason": "Gerekçen burada görünecek.",
    "nick": "{adı}",
    "name": "Ürün adı",
}


# Bir önizleme isteğinin ortak çalışma alanıdır. Üretici işlevler kanala göndermek yerine add ile
# buraya mesaj bırakır.
# Kullanan: show.
class Sheet:
    """Tek bir önizlemenin örnek üyesini, form değerlerini ve çıkan mesajlarını tut."""

    # Form değerlerini ve örnek üyeyi hazırlar. Üye seçilmemişse kurucuyu örnek olarak kullanır.
    # Kullandığı: services.panel_fields.snowflake, database.store.Denied.
    def __init__(self, bot, g, actor, data):
        self.bot, self.g, self.actor, self.data = bot, g, actor, data
        self.store, self.db = bot.store, bot.store.db
        values = data.get("values")
        self.values = values if isinstance(values, dict) else {}
        # Kayıtlı ayarları gösterirken alanlar formdan değil depodan gelir.
        self.draft = isinstance(values, dict)
        self.member = g.get_member(snowflake(data["member"])) if data.get("member") else None
        self.member = self.member or g.get_member(actor) or g.owner
        if not self.member:
            raise Denied("Örnek üye bulunamadı. Listeden başka bir üye seç.")
        self.messages, self.problem, self.note = [], "", ""

    # Form yarım yazılmışken de önizleme çıkabilsin diye hatalı alanlara örnek değer koyar. İlk
    # gerçek hatayı kullanıcıya göstermek üzere saklar.
    # Çağıran: Sheet.text.
    # Kullandığı: services.panel_fields.parse, database.store.Denied.
    def fill(self, fields, samples=None):
        """Alanları doğrula. Yazılmamış alana örnek koy, hatalı alanın uyarısını sakla."""
        result, samples = {}, SAMPLES | (samples or {})
        for field in fields:
            value = self.values.get(field.key, field.default)
            try:
                result[field.key] = parse(self.g, field, value)
                continue
            except Denied as exc:
                if value not in (None, "", []) and not self.problem:
                    self.problem = str(exc)
            result[field.key] = {
                "int": field.default if field.default is not None else field.low,
                "bool": False,
                "chats": [],
                "choice": field.options[0][0] if field.options else "",
                "text": samples.get(field.key, "") if field.required else "",
                "area": samples.get(field.key, "") if field.required else "",
            }.get(field.kind)
        return result

    # Tek metin alanı olan önizlemelerde Field tanımını tekrar yazmadan fill çağırır.
    # Kullandığı: services.panel_fields.Field, Sheet.fill.
    def text(self, key, limit, sample=None):
        """Tek metin alanını okuyan kısa yol."""
        field = Field(key, "Metin", "area", 1, limit, required=True)
        return self.fill((field,), {key: sample} if sample else None)[key]

    # Kanal kimliğini önizleme başlığında gösterilecek ada çevirir. Kanal seçilmemişse bunu açıkça
    # yazar.
    def room(self, value=None):
        """Mesajın gideceği kanalın adı."""
        value = value or self.data.get("channel") or 0
        channel = self.g.get_channel(int(value)) if str(value).isdecimal() else None
        return "#" + channel.name if channel else "Kanal seçilmedi"

    # Embed, düğme, görsel ve oylamayı JSON'a uygun biçime getirir. Tarayıcı Discord mesajını bu
    # veriden çizer.
    def add(self, to, content=None, embed=None, view=None, file=None, poll=None, **_):
        """Discord’a gidecek mesajı tarayıcının çizebileceği veriye çevir."""
        message = {"to": to, "content": content or ""}
        if embed:
            message["embed"] = embed.to_dict()
        if view:
            message["rows"] = view.to_components()
        if file:
            raw = file.fp if isinstance(file, discord.File) else file
            raw.seek(0)
            message["image"] = base64.b64encode(raw.read()).decode()
        if poll:
            message["poll"] = poll
        self.messages.append(message)

    # Pillow çizimini ayrı iş parçacığında çalıştırır. Çizim başarısızsa metin önizlemesi kalır ve
    # not eklenir.
    async def picture(self, draw, *args):
        """Kart görselini ana döngüyü bekletmeden çiz."""
        try:
            return await asyncio.to_thread(draw, *args)
        except (OSError, ValueError):
            self.note = "Görsel çizilemedi. Discord’da yalnızca metin görünür."

    # Kullanılan üye, rol ve kanal etiketlerinin adlarını bulup yanıtı tamamlar. Tarayıcı ham
    # kimlik yerine okunur ad gösterir.
    # Kullandığı: services.member_panel.avatar.
    def result(self):
        """Metinlerdeki etiketlerin adlarını ekleyip yanıtı hazırla."""
        names = {}
        for kind, ident in MENTION.findall(json.dumps(self.messages, ensure_ascii=False)):
            find = {"#": self.g.get_channel, "@&": self.g.get_role}.get(kind, self.g.get_member)
            found = find(int(ident))
            names[kind.rstrip("!") + ident] = getattr(found, "display_name", None) or getattr(
                found, "name", "bilinmiyor"
            )
        me = self.g.me
        return {
            "bot": [me.display_name, avatar(me)],
            "messages": self.messages,
            "names": names,
            "problem": self.problem,
            "note": self.note,
        }


# Yazdıkça güncellenen form önizlemeleri


# Kanal mesajı formunu gerçek gönderimdeki live_panel.message işleviyle önizler.
# Çağıran: modül düzeyi.
# Kullandığı: services.live_panel.message.
def send(p):
    v = p.fill(live_panel.SEND)
    p.add(p.room(), **live_panel.message(v))


# Oylama sorusunu ve seçeneklerini hazırlar. Seçenek sayısı hatalı olsa da yazılanları göstermeyi
# sürdürür.
# Çağıran: modül düzeyi.
# Kullandığı: services.live_panel.poll_answers, database.store.Denied.
def poll(p):
    v = p.fill(live_panel.POLL)
    try:
        answers = live_panel.poll_answers(v["answers"])
    except Denied as exc:
        p.problem = p.problem or str(exc)
        answers = [a.strip()[:55] for a in v["answers"].splitlines() if a.strip()][:6]
    p.add(p.room(), poll=v | {"answers": answers})


# Etkinlik komutunun gerçek kartını ve katılım düğmelerini örnek değerlerle üretir.
# Çağıran: modül düzeyi.
# Kullandığı: core.panel_actor.PanelInteraction, cogs.community.event_card, cogs.tournament.card,
# cogs.board.Ballot.
def event(p):
    from cogs.board import Ballot
    from cogs.community import event_card

    v = p.fill(live_panel.EVENT)
    start = int(time.time()) + v["minutes"] * 60
    i = PanelInteraction(p.bot, p.g, p.actor)
    card = event_card(i, v["title"], start, v["details"], v["voice"])
    p.add(p.room(), embed=card, view=Ballot(True))


# Yeni çekiliş kartını Events içindeki aynı çizim işleviyle gösterir. Kapasite kazanandan azsa
# uyarı ekler.
# Çağıran: modül düzeyi.
# Kullandığı: cogs.events.drawing, cogs.tournament.card, cogs.events.Join.
def draw(p):
    from cogs.events import Join, drawing

    v = p.fill(live_panel.DRAW)
    if v["capacity"] and v["capacity"] < v["winners"]:
        p.problem = p.problem or "Limit kazanan sayısından küçük olamaz."
    end, role = int(time.time()) + v["minutes"] * 60, v["role"].id if v["role"] else 0
    card = drawing(v["prize"], end, v["winners"], v["capacity"], role, v["xp"])
    p.add(p.room(), embed=card, view=Join())


# Var olan çekilişin değişmeyen değerlerini veritabanından alıp düzenleme sonrası halini gösterir.
# Çağıran: modül düzeyi.
# Kullandığı: services.panel_fields.snowflake, database.store.Denied, cogs.events.drawing,
# cogs.events.Join.
def draw_edit(p):
    from cogs.controls import rule_line
    from cogs.events import Join, drawing

    row = p.db.execute(
        "SELECT channel,deadline,winners,capacity FROM giveaways WHERE guild=? AND message=?",
        (p.g.id, snowflake(p.data.get("id"))),
    ).fetchone()
    if not row:
        raise Denied("Çekiliş sonuçlanmış. Sayfayı yenile.")
    v = p.fill(live_panel.EDIT)
    end = int(time.time()) + v["minutes"] * 60 if v["minutes"] else row[1]
    role = v["role"].id if v["role"] else 0
    card = drawing(v["prize"], end, *row[2:], role, v["xp"])
    if raw := p.store.get(p.g.id, f"rules:{snowflake(p.data.get('id'))}"):
        card.add_field(name="Ek şartlar", value=rule_line(*json.loads(raw)), inline=False)
    p.add(p.room(row[0]), embed=card, view=Join())


# Çekilişin ek şart duyurusunu gösterir. Bütün şartlar boşsa mesaj gönderilmeyeceğini not eder.
# Çağıran: modül düzeyi.
# Kullandığı: services.panel_fields.snowflake, cogs.controls.rules_text.
def draw_rules(p):
    from cogs.controls import rules_text

    v = p.fill(live_panel.RULES)
    if any(v.values()):
        mid = snowflake(p.data.get("id"))
        row = p.db.execute(
            "SELECT channel FROM giveaways WHERE guild=? AND message=?", (p.g.id, mid)
        ).fetchone()
        p.add(
            p.room(row and row[0]), rules_text(mid, v["tag"], v["days"], v["messages"], v["voice"])
        )
    else:
        p.note = "Şartlar kaldırılır. Kanala mesaj gitmez."


# Planlı duyuruyu ve varsa etkinlik başlangıcını önizler. Tarih geçersizken yazı görünmeye devam
# etsin diye geçici saat kullanır.
# Çağıran: modül düzeyi.
# Kullandığı: services.publishing.announcement.
def announce(p):
    from services.publishing import announcement

    body = p.text("body", 300, "Duyurun burada görünecek.")
    due, lead = p.values.get("due"), p.values.get("lead")
    due = due if type(due) is int and 0 < due < 2**40 else int(time.time()) + 3600
    lead = lead if type(lead) is int and 0 <= lead <= 1440 else 0
    p.add(p.room(), **announcement(body, due + lead * 60 if lead else None))


# Talebe yazılacak kurucu yanıtını gerçek biçimiyle gösterir.
# Çağıran: modül düzeyi.
# Kullandığı: services.live_panel.owner_reply.
def reply(p):
    p.add(p.room(), live_panel.owner_reply(p.actor, p.text("body", 1500)))


# Üyeye gidecek özel mesaj kartını gösterir. Gönderimde kullanılan direct_card işlevini çağırır.
# Çağıran: modül düzeyi.
# Kullandığı: services.member_panel.direct_card.
def direct(p):
    p.add(DM, embed=direct_card(p.g, p.text("body", 1500)))


# Uyarı özel mesajını sıradaki tahmini vaka numarasıyla gösterir. Gerçek vaka açmaz.
# Çağıran: modül düzeyi.
# Kullandığı: core.presentation.warning_card.
def warn(p):
    last = p.db.execute("SELECT coalesce(max(id),0) FROM cases").fetchone()[0]
    p.add(DM, embed=warning_card(p.g, last + 1, p.text("reason", 180)))


# Başvuruda düzeltme isteyen özel mesaj kartını gerekçe metniyle gösterir.
# Çağıran: modül düzeyi.
# Kullandığı: cogs.registration.correction_card.
def correction(p):
    from cogs.registration import correction_card

    p.add(DM, embed=correction_card(p.g, p.text("text", 500)))


# Kayıt reddi özel mesajını yazılan gerekçeyle gösterir. Yetkili metni göndermeden kontrol
# edebilir.
# Çağıran: modül düzeyi.
# Kullandığı: cogs.registration.rejection_card.
def rejection(p):
    from cogs.registration import rejection_card

    p.add(DM, embed=rejection_card(p.g, p.text("text", 240)))


# Kayıtlı mesajlar ve kurulum formları


# Karşılama, uğurlama ve onay gibi türler için üretici işlev döndürür. Her tür için aynı kodun
# kopyalanmasını önler.
# Çağıran: modül düzeyi.
def arrival(kind):
    # Seçilen türün kayıtlı ayarını okuyup gerçek mesajı oluşturur. Mesaj kapalıysa bunu not olarak
    # gösterir.
    # Çağıran: arrival.
    # Kullandığı: services.welcome_center.settings, services.welcome_center.payload.
    async def build(p):
        item = wc.settings(p.store, p.g.id, kind)
        if not item["enabled"]:
            p.note = "Bu mesaj şu anda kapalı."
        to = DM if kind in ("approval", "dm") else p.room(item["channel"])
        p.add(to, **await wc.payload(p.store, p.g, p.member, kind, item))

    return build


# Kayıtlı kurulum değerlerini formda yazılanlarla birleştirir. Üretici işlevler kaydedilmiş ve
# taslak durumu aynı kodla işler.
# Çağıran: signup, promotion, birthday, reports.
# Kullandığı: services.setup_panel.Context, services.setup_panel.resolve.
def saved(p, group):
    """Kurulum grubunun kayıtlı değerlerini formdaki taslakla birleştir."""
    c = setup_panel.Context(p.bot, p.g, p.actor)
    item = setup_panel.GROUPS[group]
    p.values = item.values(c) | p.values
    return p.fill(setup_panel.resolve(item.fields, c), {"text": item.values(c).get("text", "")})


# Kayıt panelini ve onay sonrası takma adı örnekler. Kurallar kanalı eksikse nedenini açıklar.
# Çağıran: modül düzeyi.
# Kullandığı: saved, services.registration.Setup, cogs.registration.welcome, cogs.tournament.Entry,
# services.registration.registration_nick ve 1 yer daha.
def signup(p):
    from cogs.registration import Entry, welcome
    from services.registration import Setup, registration_nick

    v = saved(p, "registration")
    keys = ("public", "review", "results", "rules", "staff", "visitor")
    ids = {k: v[k].id if v[k] else 0 for k in keys}
    cfg = Setup(**ids)
    if not cfg.rules:
        p.note = "Kurallar kanalını seçince bağlantısı kartta görünür."
    p.add(
        p.room(cfg.public),
        embed=welcome(p.g, cfg, v["welcome"] or None),
        view=Entry(p.g.id, cfg.rules),
    )
    try:
        p.messages.append(
            {"to": "Onaylanan üyenin adı", "person": registration_nick(v["nick"], "Deniz", 21)}
        )
    except Denied as exc:
        p.problem = p.problem or str(exc)


# Destek panelini konu menüsüyle gösterir. Yazılan konular hatalıysa kayıtlı konularla devam eder
# ve sorunu bildirir.
# Çağıran: modül düzeyi.
# Kullandığı: services.setup_panel.Context, cogs.ticket_views.topics,
# services.setup_panel.support_topics, database.store.Denied, cogs.events.support_text ve 1 yer
# daha.
def support(p):
    from cogs.events import support_text
    from cogs.ticket_views import Open, topics

    c = setup_panel.Context(p.bot, p.g, p.actor)
    # Yayımlama penceresi konu ve başlığı, kurulum formu ise yalnızca süreyi gönderir.
    title, names = p.values.get("text"), p.values.get("topics")
    hours = p.values.get("hours", c.number("support_hours", 48))
    if type(hours) is not int or not 1 <= hours <= 720:
        hours = 48
    try:
        names = topics(names) if isinstance(names, str) else setup_panel.support_topics(c)
    except Denied as exc:
        p.problem, names = str(exc), setup_panel.support_topics(c)
    title = title.strip()[:400] if isinstance(title, str) else ""
    to = p.room()
    p.add(to, support_text(title or "Destek merkezi", hours), view=Open(names))


# Seçilebilir rollerin panelini gösterir. Eklenmek üzere seçilen rolü kaydetmeden listeye katar.
# Çağıran: modül düzeyi.
# Kullandığı: services.setup_panel.Context, services.setup_panel.Context.keyed,
# cogs.automation.roles_text, cogs.automation.Roles.
def role_menu(p):
    from cogs.automation import Roles, roles_text

    c = setup_panel.Context(p.bot, p.g, p.actor)
    ids = [rid for rid, on in c.keyed("role:") if on == "1"]
    extra = str(p.values.get("role") or "")
    if p.data.get("name") == "roles" and extra.isdecimal() and extra not in ids:
        ids.append(extra)
    if not ids:
        p.note = "Listede rol yok. Önce seçilebilir rol ekle."
    p.add(p.room(), roles_text(ids), view=Roles())


# Seviye atlama duyurusunu örnek üyenin gerçek XP değeriyle çizer. Kanal seçilmemişse duyurunun
# gönderilmeyeceğini söyler.
# Çağıran: modül düzeyi.
# Kullandığı: saved, services.ranking.Score.xp, services.member_panel.score_of,
# services.ranking.level, services.avatars.member_photo ve 3 yer daha.
async def promotion(p):
    from cogs.automation import level_text

    v = saved(p, "xp")
    # Birinci seviyede duyuru yapılmaz. Örnek en az ikinci seviyeden başlar.
    xp = max(score_of(p.db, p.g.id, p.member.id).xp, 100)
    now = level(xp)
    photo = await member_photo(p.member, 256)
    card = await p.picture(promotion_card, p.member.display_name, now - 1, now, xp, photo)
    if not v["channel"]:
        p.note = "Duyuru kanalı seçilmediği için bu mesaj şu anda gönderilmez."
    to = "#" + v["channel"].name if v["channel"] else "Kanal seçilmedi"
    p.add(to, level_text(v["text"], p.member, now), file=card)


# Doğum günü metnini ve kartını örnek üyeyle oluşturur. Kutlama kanalı eksikse not ekler.
# Çağıran: modül düzeyi.
# Kullandığı: saved, services.avatars.member_photo, services.cards.birthday_card,
# cogs.tournament.card.
async def birthday(p):
    v = saved(p, "birthday")
    photo = await member_photo(p.member, 256)
    card = await p.picture(birthday_card, p.member.display_name, photo)
    if not v["channel"]:
        p.note = "Kutlama kanalı seçilmediği için bu mesaj şu anda gönderilmez."
    to = "#" + v["channel"].name if v["channel"] else "Kanal seçilmedi"
    p.add(to, v["text"].replace("{üye}", p.member.mention), file=card)


# Günlük log özetini ve kurucu raporunu dünkü gerçek veriden üretir. Kapalı olan raporu da örnek
# olarak gösterir.
# Çağıran: modül düzeyi.
# Kullandığı: saved, database.logbook.day_start, core.log_center.digest,
# core.log_center.digest_text.
async def reports(p):
    from core import log_center

    v = saved(p, "log")
    room = v["log:bot"] if v["log:bot"] not in ("", "0") else v["log"]
    start = logbook.day_start(datetime.now(logbook.TR)) - timedelta(days=1)
    if v["hour"] == "-1":
        p.note = "Günlük log özeti şu anda kapalı."
    p.add(p.room(room), **await log_center.digest(p.bot, p.g, start))
    digest = v["digest"] if v["digest"] != "Kapalı" else "Günlük"
    p.add(
        DM + (" · şu anda kapalı" if v["digest"] == "Kapalı" else ""),
        log_center.digest_text(p.store, p.g, digest),
    )


# Sayaç kanallarının alacağı adları hesaplar. Var olan sayaçları ya da eklenmek istenen tek sayacı
# gösterir.
# Çağıran: modül düzeyi.
# Kullandığı: cogs.automation.count_titles, services.setup_panel.Context,
# services.setup_panel.Context.keyed.
def counter(p):
    from cogs.automation import active_title, count_titles, counter_title

    # Tek sayacın adını türüne göre üretir. Çevrimiçi bilgisi alınamıyorsa boş döner ve üst işlev
    # açıklama ekler.
    # Çağıran: counter.
    # Kullandığı: cogs.automation.active_title, cogs.automation.counter_title.
    def show(kind, rid, label=None):
        if kind == "aktif-toplam":
            return active_title(p.g) if p.bot.intents.presences else None
        role = p.g.get_role(int(rid)) if str(rid or "").isdecimal() else None
        return counter_title(counts, kind, role, label)

    counts = count_titles(p.bot, p.g, p.store.get(p.g.id, "tag"))
    c = setup_panel.Context(p.bot, p.g, p.actor)
    rows = [(cid, *value.partition(":")[::2]) for cid, value in c.keyed("counter:")]
    if p.data.get("name") == "counters":
        rows = [(None, p.values.get("kind"), p.values.get("role"))]
    for cid, kind, rid in rows:
        if kind not in setup_panel.COUNTERS:
            continue
        name = show(kind, rid, cid and p.store.get(p.g.id, f"stat_label:{cid}"))
        if name is None:
            p.note = (
                "Çevrimiçi sayıları için durum izni gerekir. İzin kapalıyken kanal adı değişmez."
            )
        p.messages.append({"to": "Ses kanalı", "room": name or f"{kind.capitalize()} • —"})
    if not p.messages:
        p.note = p.note or "Henüz sayaç yok."


# Kart görselleri ve sunucu sistemleri


# Örnek üyenin gerçek puanı ve kart tercihleriyle seviye kartını çizer.
# Çağıran: modül düzeyi.
# Kullandığı: services.ranking.Ranking.scores, services.member_panel.score_of,
# services.social_cards.rank_card, services.ranking.Score.xp, services.ranking.placement ve 2 yer
# daha.
async def rank(p):
    scores = p.bot.get_cog("Ranks").data.scores(p.g.id)
    score = score_of(p.db, p.g.id, p.member.id)
    colors = json.loads(p.store.get(p.g.id, f"palette:{p.member.id}", "{}"))
    card = await p.picture(
        rank_card,
        p.member.display_name,
        score.xp,
        placement(scores, score),
        await member_photo(p.member, 256),
        vip.theme(p.store, p.g.id, p.member),
        colors,
        vip.badge(p.store, p.g.id, p.member),
    )
    p.add("/seviye yanıtı", file=card)


# Üyenin rozet, seri, coin ve görünüm tercihlerini toplayıp profil kartını çizer.
# Çağıran: modül düzeyi.
# Kullandığı: database.rewards.badges, services.cards.profile_card, services.ranking.Score.xp,
# services.member_panel.score_of, database.rewards.series ve 2 yer daha.
async def profile(p):
    from database.rewards import badges, series

    gid, uid = p.g.id, p.member.id
    medals = badges(p.db, gid, uid)
    row = p.db.execute("SELECT balance FROM wallet WHERE guild=? AND user=?", (gid, uid)).fetchone()

    # Örnek üyeye ait kart tercihini ortak anahtar biçimiyle okur. Tema, çerçeve ve zemin için
    # tekrar eden kodu azaltır.
    # Çağıran: profile.
    def own(key, default=None):
        return p.store.get(gid, f"{key}:{uid}", default)

    card = await p.picture(
        profile_card,
        p.member.display_name,
        score_of(p.db, gid, uid).xp,
        series(p.db, gid, uid)[0],
        medals,
        vip.theme(p.store, gid, p.member),
        own("frame"),
        row[0] if row else 0,
        await member_photo(p.member),
        False,
        json.loads(own("palette", "{}")).get("bar"),
        own("honor") or (medals[-1] if medals else None),
        own("background", "Halkalar"),
        vip.badge(p.store, gid, p.member),
    )
    p.add("/profil yanıtı", file=card)


# Örnek üyenin bakiyesini ve oyun özetini cüzdan kartında gösterir. Cüzdanı yoksa sıfır değerleri
# kullanır.
# Çağıran: modül düzeyi.
# Kullandığı: services.cards.wallet_card.
async def wallet(p):
    row = p.db.execute(
        "SELECT balance,played,won FROM wallet WHERE guild=? AND user=?", (p.g.id, p.member.id)
    ).fetchone()
    p.add("/bakiye yanıtı", file=await p.picture(wallet_card, *(row or (0, 0, 0))))


# Market kartını gerçek ürünlerle, taslak varsa yeni ürünle birlikte gösterir. Ürün veritabanına
# yazılmaz.
# Çağıran: modül düzeyi.
# Kullandığı: services.shop.listing, services.panel_fields.Field, services.shop.Product,
# cogs.arcade.market_card.
def market(p):
    from cogs.arcade import market_card

    products = shop.listing(p.db, p.g.id)
    if p.draft:
        kind = str(p.values.get("kind"))
        kind = kind if kind in shop.KINDS else "role"
        v = p.fill(
            (
                Field("name", "Ürün adı", "text", 2, 40, required=True),
                Field("price", "Fiyat", "int", 1, 1_000_000, required=True, default=250),
                Field("days", "Kullanım süresi", "int", 0, 365, required=True, default=0),
                Field("stock", "Stok", "int", 1, 10_000),
                Field("sale", "Satışta kalma", "int", 1, 365),
            )
        )
        ends = int(time.time()) + v["sale"] * 86400 if v["sale"] else None
        # Kart yalnızca ilk 12 özel ürünü gösterir. Taslak listede kalsın diye yer aç.
        products = products[:11] + [
            shop.Product(0, v["name"], kind, v["price"], None, v["days"], v["stock"], ends)
        ]
    p.add("/market yanıtı", embed=market_card(p.db, p.g.id, p.member.id, products)[0])


# Etkin turnuvanın kartını ya da formdaki taslağı çizer. Açık turnuva yoksa örnek kayıt kartı
# üretir.
# Çağıran: modül düzeyi.
# Kullandığı: database.store.Denied, services.tournament.active, services.tournament.entries,
# services.tournament.roster, services.panel_fields.Field ve 2 yer daha.
def cup(p):
    from cogs.tournament import Entry, card
    from services import tournament as cups

    names, teams = {}, {}
    try:
        if p.draft:
            raise Denied("taslak")
        current = cups.active(p.db, p.g.id)
        names, teams = cups.entries(p.db, current["id"]), cups.roster(p.db, current["id"])
        to = p.room(current["channel"])
    except Denied:
        v = p.fill(
            (
                Field("title", "Başlık", "text", 1, 80, required=True),
                Field("capacity", "Kontenjan", "int", 2, 32, required=True, default=16),
                Field("prize", "Ödül", "int", 0, 100_000, required=True, default=0),
            )
        )
        current = v | {"teams": p.values.get("teams") is True, "state": "kayıt", "rounds": []}
        to = p.room()
        if not p.draft:
            p.note = "Açık turnuva yok. Örnek kayıt kartı gösteriliyor."
    view = Entry() if current["state"] == "kayıt" else None
    p.add(to, embed=card(current, names, teams=teams), view=view)


# Twitch ve YouTube bildirimlerini örnek başlıkla gösterir. Dış servislere istek göndermeden kart
# biçimini sınar.
# Çağıran: modül düzeyi.
# Kullandığı: cogs.streams.feed_card, cogs.tournament.card.
def feed(p):
    from cogs.streams import feed_card

    twitch = p.values.get("platform", "twitch") == "twitch"
    rid = p.values.get("role")
    role = p.g.get_role(int(rid)) if isinstance(rid, str) and rid.isdecimal() else None
    name = str(p.values.get("target") or "").strip()[:60]
    if twitch:
        name = name.rstrip("/").rsplit("/", 1)[-1] or "hesap"
        card = feed_card(
            f"🔴 {name} canlı yayında",
            "Yayın başlığı",
            "https://www.twitch.tv/",
            "Oynanan oyun",
            0x9146FF,
        )
    else:
        card = feed_card(
            "▶️ Kanal adı yeni video yayınladı",
            "Video başlığı",
            "https://www.youtube.com/",
            None,
            0xFF0033,
        )
        p.note = "Discord’da videonun kapak görseli de görünür."
    p.add(p.room(), role.mention if role else None, embed=card)


# Yıldız panosu kartını örnek mesajla gösterir. Gereken yıldız sayısı formdan veya kayıtlı ayardan
# gelir.
# Çağıran: modül düzeyi.
# Kullandığı: cogs.starboard.settings, database.store.Denied, cogs.starboard.star_card,
# cogs.starboard.star_text, cogs.tournament.card.
def star(p):
    from cogs.starboard import settings as board
    from cogs.starboard import star_card, star_text

    target, need = board(p.store, p.g.id)
    count = p.values.get("stars")
    if type(count) is not int or not 1 <= count <= 50:
        count = need or 3
    if not p.draft and not target:
        p.note = "Yıldız panosu şu anda kapalı."
    source = next(iter(p.g.text_channels), None)
    if not source:
        raise Denied("Sunucuda metin kanalı yok.")
    card = star_card(
        p.member,
        "Bu mesaj yeterince ⭐ alınca panoya taşınır.",
        discord.utils.utcnow(),
        f"https://discord.com/channels/{p.g.id}/{source.id}",
    )
    p.add(p.room(p.data.get("channel") or target), star_text(count, source), embed=card)


FORMS = {
    "send": send,
    "poll": poll,
    "event": event,
    "draw": draw,
    "drawEdit": draw_edit,
    "drawRules": draw_rules,
    "announce": announce,
    "reply": reply,
    "dm": direct,
    "warn": warn,
    "correction": correction,
    "reject": rejection,
}
# Kurulum grubu ve pencere adı → önizleme. Boş ad, grubun ana formudur.
SETUP = {
    ("registration", ""): "signup",
    ("registration", "publish"): "signup",
    ("support", ""): "support",
    ("support", "publish"): "support",
    ("selectable", "roles"): "roleMenu",
    ("selectable", "panel"): "roleMenu",
    ("xp", ""): "promotion",
    ("birthday", ""): "birthday",
    ("log", ""): "reports",
    ("counter", "counters"): "counter",
}
# Galeri: başlık, açıklama, düzenleme sayfası (setup: ile başlayan kurulum grubudur) ve işlev
GALLERY = {
    "Karşılama ve üyelik": {
        "join": ("👋", "Karşılama", "Sunucuya katılan üye için", "publish", arrival("join")),
        "leave": ("🚪", "Uğurlama", "Sunucudan ayrılan üye için", "publish", arrival("leave")),
        "hello": ("💌", "Hoş geldin özel mesajı", "Katılan üyeye", "publish", arrival("dm")),
        "intro": ("📌", "Sunucu tanıtımı", "Tanıtım kanalında", "publish", arrival("intro")),
        "signup": ("📝", "Kayıt paneli", "Başvuru kanalında", "setup:registration", signup),
        "approval": ("✅", "Başvuru onayı", "Onaylanan üyeye", "publish", arrival("approval")),
    },
    "Paneller": {
        "support": ("🎫", "Destek paneli", "Konu seçme menüsü", "setup:support", support),
        "roleMenu": ("🎭", "Rol seçim paneli", "Üyeler rol seçer", "setup:selectable", role_menu),
        "cup": ("🏆", "Turnuva kartı", "Kayıt ve eşleşmeler", "systems", cup),
    },
    "Otomatik duyurular": {
        "promotion": ("⬆️", "Seviye atlama", "Metin ve görsel", "setup:xp", promotion),
        "birthday": ("🎂", "Doğum günü", "Metin ve görsel", "setup:birthday", birthday),
        "feed": ("🔴", "Yayın bildirimi", "Twitch ve YouTube", "systems", feed),
        "star": ("⭐", "Yıldız panosu", "Öne çıkan mesaj", "systems", star),
        "reports": ("📊", "Raporlar", "Günlük özet ve kurucu raporu", "setup:log", reports),
        "counter": ("🔢", "Sayaç kanalları", "Kanal adları", "setup:counter", counter),
    },
    "Üye kartları": {
        "rank": ("🎖️", "Seviye kartı", "/seviye", "", rank),
        "profile": ("🪪", "Profil kartı", "/profil", "", profile),
        "wallet": ("🪙", "Cüzdan kartı", "/cüzdan", "", wallet),
        "market": ("🛒", "Market", "/market", "systems", market),
    },
}
KINDS = FORMS | {key: row[-1] for rows in GALLERY.values() for key, row in rows.items()}


# Önizleme bölümlerini işlevleri çıkararak düz listeye çevirir. Tarayıcı menüyü bu listeden
# oluşturur.
# Çağıran: cogs.dashboard.Dashboard.manage.
def gallery():
    """Önizleme sayfasındaki listeyi tarayıcı için derle."""
    return [
        [section, [[key, *row[:-1]] for key, row in rows.items()]]
        for section, rows in GALLERY.items()
    ]


# Önizleme türünü bulur, Sheet kurar ve eşzamanlı ya da eşzamansız üreticiyi çalıştırır. Panel
# sunucusunun tek giriş noktasıdır.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: database.store.Denied, Sheet.
async def show(bot, g, actor, data):
    """İstenen mesajı örnek üyeyle üret."""
    kind = data.get("kind")
    if kind == "setup":
        kind = SETUP.get((str(data.get("group")), str(data.get("name") or "")))
    if not isinstance(kind, str) or kind not in KINDS:
        raise Denied("Bu bölümün önizlemesi yok.")
    sheet = Sheet(bot, g, actor, data)
    made = KINDS[kind](sheet)
    if made is not None:
        await made
    return sheet.result()
