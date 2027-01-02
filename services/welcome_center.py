"""Kurucu paneli ve Discord için ortak karşılama düzenleyicisi."""

import asyncio
import base64
import json
import logging
import re
from datetime import timedelta
from io import BytesIO

import discord
from PIL import Image, ImageDraw, ImageOps

from core.audit import ROUTES
from database.store import Denied
from services.canvas import font, has_glyph, runs, symbols
from services.publishing import destinations

THEMES = {
    "Ottoman": ("#471929", "#b87b39"),
    "Galaksi": ("#322064", "#6773dd"),
    "Okyanus": ("#115076", "#1ab8ab"),
    "Neon": ("#66208d", "#146dba"),
    "Sakura": ("#842959", "#eb98ab"),
    "Gaming": ("#18294b", "#138473"),
    "Minimal": ("#262834", "#505667"),
}
LABELS = {
    "join": "Karşılama",
    "leave": "Veda",
    "dm": "Katılım DM’si",
    "approval": "Onay DM’si",
    "intro": "Sunucu tanıtımı",
}
DEFAULTS = {
    "join": "Hoş geldin {üye}! {kurallar} kanalını oku ve {kayıt} üzerinden başvur.",
    "leave": "Görüşmek üzere, {isim}! 👋",
    "dm": "{isim}, {sunucu} sunucusuna hoş geldin! Başlamak için {kayıt} kanalını aç.",
    "approval": "{üye}, {sunucu} sunucusuna hoş geldin! Üye kanalları artık sana açık.",
    "intro": "**{sunucu} topluluğuna hoş geldin!**\n📖 {kurallar} kanalını oku.\n📝 {kayıt} üzerinden başvur.\n❓ Komutlar için /yardım yaz.",
}
TITLES = {
    "join": "Hoş geldin, {isim}",
    "leave": "Görüşmek üzere, {isim}",
    "dm": "Hoş geldin, {isim}",
    "approval": "Başvurun onaylandı",
    "intro": "{sunucu}",
}
COUNTERS = {
    "üye": "👥 Üyeler",
    "ses": "🎙️ Seste",
    "boost": "💎 Takviyeler",
    "bot": "🤖 Botlar",
    "aktif": "🟢 Aktif",
    "rol": "🏷️ Kayıtsız",
}
locks = {}


# Mesaj türünün varsayılanlarını kayıtlı ayarla birleştirir. Eski karşılama ve onay kayıtlarını da
# yeni biçimde okur.
# Çağıran: cogs.dashboard.Dashboard.perform, cogs.registration.Registration.resolve,
# cogs.welcome.Welcome.greet, cogs.welcome_editor.Edit ve 12 yer daha.
# Kullandığı: database.store.Denied.
def settings(store, gid, kind):
    if kind not in LABELS:
        raise Denied("Geçersiz mesaj türü.")
    item = {
        "enabled": kind == "approval",
        "channel": "",
        "body": DEFAULTS[kind],
        "embed": True,
        "card": kind == "intro",
        "theme": "Ottoman",
        "title": TITLES[kind],
        "subtitle": "{sunucu} · {üye_sayısı} üye" if kind != "intro" else "Topluluk rehberi",
        "color": "#FFFFFF",
        "ring": "#FFD68B",
        "bold": True,
        "skip": True,
    }
    saved = store.get(gid, "arrival:" + kind)
    if saved:
        item.update(json.loads(saved))
    elif kind in ("join", "dm") and (raw := store.get(gid, "greet")):
        cid, body, dm = json.loads(raw)
        item.update(
            channel=str(cid) if kind == "join" else "",
            body=body,
            enabled=kind == "join" or dm,
            embed=False,
        )
    if kind == "approval":
        item["body"] = store.get(gid, "approval_dm") or DEFAULTS[kind]
    return item


# Beş mesaj türünün ayarını birlikte getirir. Panel sayfası bütün düzenleyicileri tek istekle
# doldurur.
# Çağıran: cogs.dashboard.Dashboard.snapshot.
# Kullandığı: settings.
def snapshot(store, gid):
    return {k: settings(store, gid, k) for k in LABELS}


# Mesajın bütün alanlarını, renklerini ve hedef kanal izinlerini sınar. Yalnızca bilinen alanları
# döndürür, fazladan veri kaydedilmez.
# Çağıran: save, publish.
# Kullandığı: database.store.Denied, services.publishing.destinations.
def validate(g, kind, item):
    if not isinstance(item, dict) or kind not in LABELS:
        raise Denied("Geçersiz ayarlar.")
    for k in ("enabled", "embed", "card", "bold", "skip"):
        if type(item.get(k)) is not bool:
            raise Denied("Açma kapama seçimi eksik.")
    for k, n in (
        ("title", 50),
        ("subtitle", 50),
        ("body", 1000),
        ("theme", 20),
        ("channel", 22),
        ("color", 7),
        ("ring", 7),
    ):
        if not isinstance(item.get(k), str) or len(item[k]) > n:
            raise Denied("Alan uzunluğunu kontrol et.")
    if (
        not item["body"].strip()
        or item["theme"] not in THEMES
        or not all(re.fullmatch("#[0-9a-fA-F]{6}", item[k]) for k in ("color", "ring"))
    ):
        raise Denied("Metni, renkleri ve temayı kontrol et.")
    if item["enabled"] and kind in ("join", "leave", "intro"):
        ch = next((ch for ch in destinations(g) if str(ch.id) == item["channel"]), None)
        if not ch:
            raise Denied("Botun yazabildiği bir kanal seç.")
        p = ch.permissions_for(g.me)
        if (
            (item["embed"] and not p.embed_links)
            or (item["card"] and not p.attach_files)
            or (kind == "intro" and not p.read_message_history)
        ):
            raise Denied("Kanalın bağlantı, dosya ve geçmiş izinlerini denetle.")
    return {
        k: item[k]
        for k in (
            "enabled",
            "embed",
            "card",
            "bold",
            "skip",
            "title",
            "subtitle",
            "body",
            "theme",
            "channel",
            "color",
            "ring",
        )
    }


# Doğrulanmış mesajı saklar. Onay metni eski komutla uyumlu kalsın diye kendi anahtarına yazılır.
# Çağıran: cogs.dashboard.Dashboard.perform, cogs.welcome.Welcome.greet,
# cogs.welcome_editor.Edit.on_submit, intro_channel.
# Kullandığı: validate.
def save(store, g, kind, item):
    item = validate(g, kind, item)
    if kind == "approval":
        store.put(g.id, "approval_dm", item.pop("body"))
    store.put(g.id, "arrival:" + kind, json.dumps(item))


# Yüklenen arka planı 900 x 400 JPEG'e çevirir. Büyük veya bozuk görsel, kart çiziminden önce
# reddedilir.
# Çağıran: cogs.dashboard.Dashboard.perform, cogs.welcome_editor.Edit.on_submit.
# Kullandığı: database.store.Denied, services.canvas.Canvas.fit.
def normalize(raw):
    try:
        with Image.open(BytesIO(raw), formats=("PNG", "JPEG", "WEBP")) as src:
            if src.width * src.height > 6000000:
                raise Denied("Görsel en fazla 6 MP olabilir.")
            img = ImageOps.fit(src.convert("RGB"), (900, 400))
            out = BytesIO()
            img.save(out, "JPEG", quality=82)
            return base64.b64encode(out.getvalue()).decode()
    except (Image.DecompressionBombError, OSError, ValueError) as exc:
        raise Denied("PNG, JPEG veya WebP görseli seç.") from exc


# Etkin metnin daveti kullanıp kullanmadığına bakar. Gerekmediğinde ayrılan üye için ek davet
# sorgusu yapılmaz.
# Çağıran: cogs.welcome.Welcome.welcome_member.
# Kullandığı: settings.
def needs_inviter(store, gid, kind):
    """Etkin şablonun davet bilgisi kullanıp kullanmadığını bildir."""
    item = settings(store, gid, kind)
    return item["enabled"] and any("{davet_" in item[k] for k in ("title", "subtitle", "body"))


# Metindeki {isim}, {sunucu} ve davet gibi değişkenleri doldurur. Görsel içinde Discord etiketi
# çalışmadığı için düz metin seçeneği vardır.
# Çağıran: payload.
def expand(store, g, user, text, kind, plain=False, inviter_id=None):
    uid = getattr(user, "id", 0)
    name = getattr(user, "display_name", str(user))
    rules, signup = "#kurallar", "/kayıt"
    if raw := store.get(g.id, "registration"):
        public, _, _, rid, *_ = raw.split(",")
        rules, signup = f"<#{rid}>", f"<#{public}>"
    inviter = "Bilinmiyor"
    invites = "—"
    if (
        "{davet_" in text
        and store.db.execute("SELECT 1 FROM sqlite_master WHERE name='member_origins'").fetchone()
    ):
        record = store.db.execute(
            "SELECT inviter FROM member_origins WHERE guild=? AND user=?", (g.id, uid)
        ).fetchone()
        # Ayrılan üyenin kaydı mesajdan önce silinir. Bu durumda kimlik çağırandan gelir.
        inviter_id = inviter_id or (record[0] if record else None)
        if inviter_id and (person := g.get_member(inviter_id)):
            inviter = person.display_name
            invites = str(
                store.db.execute(
                    "SELECT count(*) FROM invitations WHERE guild=? AND inviter=? AND active=1",
                    (g.id, person.id),
                ).fetchone()[0]
            )
    now = discord.utils.utcnow()
    age = (now - user.created_at).days if getattr(user, "created_at", None) else None

    # Discord mesajında adı biçim işaretlerinden arındırır. Görsel metninde ise adı değiştirmeden
    # kullanır.
    # Çağıran: expand.
    def safe(v):
        return v if plain else discord.utils.escape_markdown(v)

    member = safe(name)
    if not plain and kind == "join":
        member = user.mention
    elif not plain and kind == "leave":
        # Discord ayrılan üyenin etiketini bazı kişilere kimlik numarası olarak gösterir. Yanındaki
        # ad okunur kalır.
        member = f"{user.mention} ({member})"

    values = {
        "isim": safe(name),
        "sunucu": safe(g.name),
        "üye": member,
        "üye_sayısı": str(getattr(g, "member_count", None) or "—"),
        "tarih": (now + timedelta(hours=3)).strftime("%d.%m.%Y"),
        "hesap_yaşı": f"{age} gün" if age is not None else "—",
        "kurallar": "#kurallar" if plain else rules,
        "kayıt": "#kayıt-talep" if plain else signup,
        "davet_eden": safe(inviter),
        "davet_sayısı": invites,
    }
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]), text)[:1800]


# Satırı Inter ve yedek yazı tipi parçalarına ayırıp her parçanın genişliğini ölçer. Ölçüm ve çizim
# aynı parçaları kullanır, böylece ortalama kaymaz.
# Çağıran: graphic.
# Kullandığı: services.canvas.runs, services.canvas.symbols, services.canvas.font.
def segments(draw, text, size, bold=True):
    """Metnin (parça, yazı tipi, genişlik) listesi."""
    faces = [(part, (symbols if spare else font)(size, bold)) for spare, part in runs(text)]
    return [(part, face, draw.textlength(part, font=face)) for part, face in faces]


# Tema veya özel fon üzerine avatar, başlık ve alt başlığı çizer. Uzun başlığı önce küçültür, sonra
# kısaltır.
# Çağıran: payload.
# Kullandığı: services.canvas.has_glyph, segments, services.canvas.Canvas.fit.
def graphic(item, title, subtitle, avatar, background):
    a, b = THEMES[item["theme"]]
    base = ImageOps.colorize(
        Image.linear_gradient("L").rotate(45).crop((39, 39, 217, 217)).resize((900, 400)), a, b
    )
    if background:
        with Image.open(BytesIO(base64.b64decode(background))) as src:
            base = src.convert("RGB")
    overlay = Image.new("RGBA", base.size)
    d = ImageDraw.Draw(overlay)
    d.rounded_rectangle(
        (21, 21, 878, 378), 24, fill=(10, 13, 30, 163), outline=(255, 255, 255, 65), width=2
    )
    image = Image.alpha_composite(base.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(image)
    ring = item["ring"]
    draw.ellipse((362, 49, 538, 225), fill="#191c32", outline=ring, width=6)

    # Hiçbir yazı tipinde olmayan simgeyi kutu olarak çizmek yerine atlar.
    # Çağıran: graphic.
    # Kullandığı: services.canvas.has_glyph.
    def clean(text):
        return " ".join("".join(c for c in text if has_glyph(c) or has_glyph(c, True)).split())

    # Metnin parçalarını toplam genişliğe göre ortalayıp yan yana yazar.
    # Çağıran: graphic.
    # Kullandığı: segments.
    def centered(y, text, size, bold, fill):
        parts = segments(draw, text, size, bold)
        x = 450 - sum(width for *_, width in parts) / 2
        for part, face, width in parts:
            draw.text((x, y), part, font=face, anchor="lm", fill=fill)
            x += width

    title, subtitle = clean(title), clean(subtitle)
    centered(137, title[:1], 58, True, ring)
    if avatar:
        try:
            with Image.open(BytesIO(avatar)) as src:
                face = ImageOps.fit(src.convert("RGB"), (156, 156))
            mask = Image.new("L", face.size)
            ImageDraw.Draw(mask).ellipse((0, 0, 155, 155), fill=255)
            image.paste(face, (372, 59), mask)
        except OSError:
            pass
    for value, y, size, bold in [(title, 272, 40, item["bold"]), (subtitle, 327, 25, False)]:
        value = value[:100]
        while size > 20 and sum(w for *_, w in segments(draw, value, size, bold)) > 790:
            size -= 2
        while sum(w for *_, w in segments(draw, value, size, bold)) > 790:
            value = value[:-2] + "…"
        centered(y, value, size, bold, item["color"])
    out = BytesIO()
    image.save(out, "PNG")
    out.seek(0)
    return out


# Mesaj ayarını Discord'un göndereceği metin, kart, görsel ve düğmelere çevirir. Gerçek gönderim ve
# önizleme aynı işlevi kullanır.
# Çağıran: cogs.dashboard.Dashboard.perform, cogs.registration.Registration.resolve,
# cogs.welcome_editor.Center.preview, services.previews.arrival.build ve 2 yer daha.
# Kullandığı: expand, graphic.
async def payload(store, g, user, kind, item, inviter=None):
    body = expand(store, g, user, item["body"], kind, inviter_id=inviter)
    if kind == "approval":
        body += "\n\n🚀 Sunucuda **/kayıt** yaz. Rengini seç, oyun rolünü al, ekip kur.\n❓ Bütün komutlar için **/yardım** kullan."
    title = expand(store, g, user, item["title"], kind, True, inviter)
    if kind == "approval":
        title = "✅ Başvurun onaylandı"
    data = {"allowed_mentions": discord.AllowedMentions.none()}
    if item["embed"]:
        data["embed"] = discord.Embed(
            title=title[:256], description=body, color=int(item["ring"][1:], 16)
        )
    else:
        data["content"] = ("✅ **Başvurun onaylandı**\n" if kind == "approval" else "") + body
        if kind == "join":
            data["allowed_mentions"] = discord.AllowedMentions(
                everyone=False, roles=False, users=[user]
            )
    if item["card"]:
        asset = g.icon if kind == "intro" else user.display_avatar
        avatar = None
        if asset:
            try:
                avatar = await asyncio.wait_for(asset.replace(size=256, format="png").read(), 4)
            except (discord.HTTPException, TimeoutError):
                pass
        subtitle = expand(store, g, user, item["subtitle"], kind, True, inviter)
        file = await asyncio.to_thread(
            graphic,
            item,
            title.removeprefix("✅ "),
            subtitle,
            avatar,
            store.get(g.id, "bg:" + kind),
        )
        data["file"] = discord.File(file, filename="basri.png")
        if "embed" in data:
            data["embed"].set_image(url="attachment://basri.png")
    if kind in ("approval", "intro", "dm") and (raw := store.get(g.id, "registration")):
        view = discord.ui.View(timeout=None)
        ids = raw.split(",")
        for label, cid in (
            [("Sunucuya git", ids[3])]
            if kind == "approval"
            else [("Kurallar", ids[3]), ("Kayıt paneli", ids[0])]
        ):
            view.add_item(
                discord.ui.Button(label=label, url=f"https://discord.com/channels/{g.id}/{cid}")
            )
        data["view"] = view
    return data


# Katılma, ayrılma veya özel mesajı ayara göre gönderir. Karşılama hatasının üye olayındaki diğer
# işleri durdurmasına izin vermez.
# Çağıran: cogs.safety.Safety.on_raw_member_remove, cogs.welcome.Welcome.welcome_member.
# Kullandığı: settings, payload.
async def send_event(bot, g, user, kind, inviter=None):
    item = settings(bot.store, g.id, kind)
    if not item["enabled"] or (item["skip"] and user.bot) or bot.store.get(g.id, "emergency"):
        return
    dest = user if kind == "dm" else g.get_channel(int(item["channel"]))
    if dest:
        try:
            data = await payload(bot.store, g, user, kind, item, inviter)
            await dest.send(data.pop("content", None), **data)
        except Exception:
            logging.getLogger(__name__).warning(
                "Karşılama iletilemedi • %s • %s", g.id, kind, exc_info=True
            )


# Sunucu tanıtımını gönderir, daha önce gönderildiyse aynı mesajı düzenler. Kilit çift tanıtım
# mesajını önler.
# Çağıran: cogs.dashboard.Dashboard.perform, cogs.welcome_editor.Center.intro.
# Kullandığı: validate, settings, database.store.Denied, payload.
async def publish(bot, g):
    async with locks.setdefault(g.id, asyncio.Lock()):
        item = validate(g, "intro", settings(bot.store, g.id, "intro"))
        if not item["enabled"]:
            raise Denied("Önce tanıtım kanalını seçip etkinleştir ve kaydet.")
        ch = g.get_channel(int(item["channel"]))
        data = await payload(bot.store, g, g.me, "intro", item)
        key = f"intro_post:{ch.id}"
        if mid := bot.store.get(g.id, key):
            try:
                msg = await ch.fetch_message(int(mid))
                if msg.author.id != bot.user.id:
                    raise Denied("Tanıtım mesajı doğrulanamadı.")
                file = data.pop("file", None)
                await msg.edit(
                    content=data.pop("content", None),
                    embed=data.pop("embed", None),
                    view=data.pop("view", None),
                    attachments=[file] if file else [],
                    **data,
                )
                return
            except discord.NotFound:
                pass
        msg = await ch.send(**data)
        bot.store.put(g.id, key, msg.id)


# Karşılama veya veda kanalı için yeni izin tablosunu hesaplar. Başka işlerde kullanılan kanalı
# değiştirmeyi reddeder.
# Çağıran: visibility_plan.
# Kullandığı: database.store.Denied, settings.
def audience(bot, g, kind, channel):
    """Karşılamayı herkese, vedayı yalnızca üyelere göster. Diğer izinlere dokunma."""
    store = bot.store
    pair = store.roles(g.id)
    mod, member = map(g.get_role, pair) if pair else (None, None)
    if not member:
        raise Denied("Önce /kurulum ile Üye rolünü seç.")
    reserved = {store.get(g.id, "log"), store.get(g.id, "arrival_cards")}
    reserved |= {store.get(g.id, "log:" + key) for key in ROUTES}
    staff = visitor = None
    if raw := store.get(g.id, "registration"):
        public, review, results, rules, staff, visitor = raw.split(",")
        reserved |= {public, review, results}
        staff, visitor = g.get_role(int(staff)), g.get_role(int(visitor))
        if kind == "leave":
            reserved.add(rules)
    if kind == "leave":
        reserved.add(settings(store, g.id, "intro")["channel"])
    if str(channel.id) in reserved:
        raise Denied(
            f"{channel.mention} kayıt, kurallar, tanıtım veya log için kullanılıyor. {LABELS[kind]} için ayrı bir kanal seç."
        )
    overwrites = channel.overwrites
    everyone = kind == "join"
    for target in (g.default_role, visitor, member, mod, staff, g.me):
        if not target:
            continue
        rule = overwrites.setdefault(target, discord.PermissionOverwrite())
        rule.view_channel = everyone or target not in (g.default_role, visitor)
        if rule.view_channel:
            rule.read_message_history = True
        if target == g.me:
            rule.update(send_messages=True, embed_links=True, attach_files=True)
    return overwrites


# Değiştirilecek kanalları ve izinlerini önceden hazırlar. Kurucu onayından önce eksik ayar ve
# yetkileri gösterir.
# Çağıran: cogs.welcome_editor.Center.visibility, set_visibility.
# Kullandığı: settings, database.store.Denied, audience.
def visibility_plan(bot, g):
    """Etkin karşılama ve veda kanallarını değişiklik yapmadan denetle."""
    channels = {}
    for kind in ("join", "leave"):
        item = settings(bot.store, g.id, kind)
        if not item["enabled"]:
            continue
        channel = g.get_channel(int(item["channel"] or 0))
        if not channel:
            raise Denied(f"{LABELS[kind]} kanalı bulunamadı. Mesaj ve kanal ekranından seç.")
        channels[kind] = channel
    if not channels:
        raise Denied("Önce Karşılama veya Veda mesajını etkinleştirip kanalını seç.")
    if len({ch.id for ch in channels.values()}) != len(channels):
        raise Denied("Veda yalnızca üyelere görünecek. Karşılama ve veda için ayrı kanallar seç.")
    perms = g.me.guild_permissions
    if not perms.manage_channels or not perms.manage_roles:
        raise Denied("Bota Rolleri Yönet ve Kanalları Yönet izinlerini ver.")
    return {kind: (ch, audience(bot, g, kind, ch)) for kind, ch in channels.items()}


# Hazırlanan kanal izinlerini uygular ve sonucu satır satır verir. Hata olursa o ana kadar
# tamamlananları da bildirir.
# Çağıran: cogs.dashboard.Dashboard.perform, cogs.welcome_editor.Center.visibility.
# Kullandığı: visibility_plan, database.store.Denied.
async def set_visibility(bot, g):
    """Kanal görünürlüğünü uygula ve sonucu kısa satırlarla döndür."""
    async with locks.setdefault(g.id, asyncio.Lock()):
        lines = []
        for kind, (channel, overwrites) in visibility_plan(bot, g).items():
            if overwrites != channel.overwrites:
                try:
                    await channel.edit(
                        overwrites=overwrites, reason="Kurucu onaylı karşılama ve veda izinleri"
                    )
                except discord.HTTPException as exc:
                    done = "\n".join(lines)
                    raise Denied(
                        f"{channel.mention} izinleri değiştirilemedi. Botun bu kanaldaki izinlerini kontrol et."
                        + (f"\nTamamlanan:\n{done}" if done else "")
                    ) from exc
            scope = "herkes görebilir" if kind == "join" else "yalnızca üyeler görebilir"
            lines.append(f"{LABELS[kind]} · {channel.mention} · {scope}")
        return "\n".join(lines)


# Sunucu Bilgileri kategorisinde eksik sayaç kanallarını oluşturur. Var olanları yalnızca
# kategoriye taşır.
# Çağıran: cogs.dashboard.Dashboard.perform, cogs.welcome_editor.Center.counters.
# Kullandığı: cogs.hub.enabled, database.store.Denied.
async def install_counters(bot, g):
    from cogs.hub import enabled

    if not enabled(bot.store, g.id, "counter") or not g.me.guild_permissions.manage_channels:
        raise Denied("Sayaç modülünü ve Kanal Yönetimi iznini kontrol et.")
    async with locks.setdefault(g.id, asyncio.Lock()):
        category = discord.utils.get(g.categories, name="Sunucu Bilgileri")
        if category is None:
            raise Denied("Önce 'Sunucu Bilgileri' kategorisini oluştur.")

        rows = bot.store.db.execute(
            "SELECT key,value FROM preferences WHERE guild=? AND key LIKE 'counter:%'", (g.id,)
        ).fetchall()
        existing = set()
        for key, value in rows:
            channel = g.get_channel(int(key.split(":")[1]))
            if channel:
                existing.add(value)
                if channel.category_id != category.id:
                    await channel.edit(
                        category=category,
                        reason="İstatistik kanallarını Sunucu Bilgileri altında topla",
                    )

        for kind, label in COUNTERS.items():
            if kind == "aktif" and not bot.intents.presences:
                continue
            rid = 0
            if kind == "rol":
                raw = bot.store.get(g.id, "registration")
                if not raw:
                    continue
                rid = int(raw.split(",")[-1])
                if not g.get_role(rid):
                    continue
            if kind == "aktif" and "aktif:0" in existing:
                continue
            value = "aktif-toplam:0" if kind == "aktif" else f"{kind}:{rid}"
            if value in existing:
                continue
            ch = await g.create_voice_channel(
                label + " • …",
                overwrites={g.default_role: discord.PermissionOverwrite(connect=False)},
                category=category,
                reason="Kurucu istatistik kanalları",
            )
            bot.store.put(g.id, f"counter:{ch.id}", value)
            bot.store.put(g.id, f"stat_label:{ch.id}", label)


# Üyelerin yazamadığı bir tanıtım kanalı açar ve mesaj ayarına bağlar. Aynı işlemin ikinci kanal
# oluşturmasını engeller.
# Çağıran: cogs.dashboard.Dashboard.perform, cogs.welcome_editor.Center.create_intro.
# Kullandığı: database.store.Denied, settings, save.
async def intro_channel(bot, g):
    """Mevcut kanallara dokunmadan salt okunur bir tanıtım kanalı aç."""
    async with locks.setdefault(g.id, asyncio.Lock()):
        name = "sunucu-tanıtımı"
        if (
            any(ch.name == name for ch in g.text_channels)
            or bot.store.get(g.id, "intro_created")
            and g.get_channel(int(bot.store.get(g.id, "intro_created")))
        ):
            raise Denied("Tanıtım kanalı zaten var. Kanal listesinden seç.")
        channel = await g.create_text_channel(
            name,
            overwrites={
                g.default_role: discord.PermissionOverwrite(
                    view_channel=True,
                    read_message_history=True,
                    send_messages=False,
                    create_public_threads=False,
                    create_private_threads=False,
                    send_messages_in_threads=False,
                ),
                g.me: discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    read_message_history=True,
                    attach_files=True,
                    embed_links=True,
                ),
            },
            reason="Kurucu onaylı sunucu tanıtımı",
        )
        bot.store.put(g.id, "intro_created", channel.id)
        item = settings(bot.store, g.id, "intro")
        item.update(enabled=True, channel=str(channel.id))
        save(bot.store, g, "intro", item)
