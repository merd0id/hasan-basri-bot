"""Görsel mesaj tasarımcısı: şablonları doğrular, saklar ve kanala gönderir."""

import asyncio
import base64
import binascii
import json
import re
import time
from io import BytesIO
from urllib.parse import urlsplit

import discord
from PIL import Image, ImageOps

from core.audit import audit_event
from database.store import Denied
from services.calendar_panel import moment
from services.live_panel import writable

MAX_PLANNED = 20
MAX_DESIGNS, MAX_FIELDS, MAX_BUTTONS = 25, 10, 5
# Discord bir kartın toplam metnini 6000 karakterle sınırlar.
MAX_CARD = 6000
IMAGE_BYTES = 180_000
SIZES = {"content": 2000, "title": 256, "description": 4000, "footer": 300}
NAMES = {
    "content": "Mesaj",
    "title": "Başlık",
    "description": "Açıklama",
    "footer": "Alt yazı",
}


# Alanın metin olduğunu, uzunluğunu ve zorunluluğunu denetler. Bütün tasarım alanları aynı hata
# biçimini kullansın diye ortaktır.
# Çağıran: address, clean, act.
# Kullandığı: database.store.Denied.
def text(value, label, limit, required=False):
    if not isinstance(value, str) or len(value) > limit:
        raise Denied(f"{label} en fazla {limit} karakter olabilir.")
    if required and not value.strip():
        raise Denied(f"{label} boş bırakılamaz.")
    return value.strip()


# Alan veya düğme listesinin türünü ve sayısını denetler. clean satırları güvenle okuyabilsin diye
# önce çağrılır.
# Çağıran: clean.
# Kullandığı: database.store.Denied.
def rows(value, label, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise Denied(f"En fazla {limit} {label} ekleyebilirsin.")
    if any(not isinstance(row, dict) for row in value):
        raise Denied(f"{label.capitalize()} okunamadı.")
    return value


# Bağlantı düğmesinin adresini çözümler, boşluk ve eksik alan adını reddeder. Discord'un kabul
# etmeyeceği adres gönderim öncesi yakalanır.
# Çağıran: clean.
# Kullandığı: text, database.store.Denied.
def address(value):
    """Düğme yalnızca https adresine gider."""
    url = text(value, "Düğme bağlantısı", 512, True)
    try:
        parts = urlsplit(url)
        valid = parts.scheme == "https" and "." in (parts.hostname or "")
    except ValueError:
        valid = False
    if not valid or re.search(r"\s", url):
        raise Denied("Düğme bağlantısı https:// ile başlayan geçerli bir adres olmalı.")
    return url


# Gelen veriden yalnızca bilinen alanları alıp yeni bir sözlük kurar. Beklenmeyen alan veritabanına
# veya mesaja geçmez, toplam metin sınırı da burada sınanır.
# Çağıran: act.
# Kullandığı: database.store.Denied, text, rows, address.
def clean(data):
    """Tarayıcıdan gelen tasarımı Discord sınırlarına göre doğrula."""
    if not isinstance(data, dict):
        raise Denied("Tasarım okunamadı.")
    design = {key: text(data.get(key, ""), NAMES[key], size) for key, size in SIZES.items()}
    color = data.get("color", "")
    if not isinstance(color, str) or (color and not re.fullmatch("#[0-9a-fA-F]{6}", color)):
        raise Denied("Kart rengini yeniden seç.")
    design["color"] = color.lower()
    if type(data.get("card")) is not bool:
        raise Denied("Kart seçimini kontrol et.")
    design["card"] = data["card"]
    design["fields"] = [
        {
            "name": text(row.get("name"), "Alan başlığı", 256, True),
            "value": text(row.get("value"), "Alan metni", 1024, True),
            "inline": row.get("inline") is True,
        }
        for row in rows(data.get("fields", []), "alan", MAX_FIELDS)
    ]
    design["buttons"] = [
        {"label": text(row.get("label"), "Düğme yazısı", 80, True), "url": address(row.get("url"))}
        for row in rows(data.get("buttons", []), "düğme", MAX_BUTTONS)
    ]
    size = sum(len(design[key]) for key in ("title", "description", "footer"))
    size += sum(len(row["name"]) + len(row["value"]) for row in design["fields"])
    if size > MAX_CARD:
        raise Denied(f"Kart metni en fazla {MAX_CARD} karakter olabilir. Şu an {size}.")
    return design


# Base64 görseli açar, küçültür ve JPEG olarak yeniden yazar. Çok büyük resim ve zararlı dosya
# sunucuyu yormadan reddedilir.
# Çağıran: act.
# Kullandığı: database.store.Denied.
def picture(raw):
    """Görseli denetle ve yeniden kaydet. Konum gibi gizli bilgiler silinir."""
    if raw in (None, ""):
        return ""
    if not isinstance(raw, str) or len(raw) > IMAGE_BYTES:
        raise Denied("Görsel çok büyük. Daha küçük bir dosya seç.")
    try:
        with Image.open(
            BytesIO(base64.b64decode(raw, validate=True)), formats=("PNG", "JPEG", "WEBP")
        ) as src:
            if src.width * src.height > 6_000_000:
                raise Denied("Görsel en fazla 6 MP olabilir.")
            img = ImageOps.exif_transpose(src).convert("RGB")
            img.thumbnail((1280, 1280))
            out = BytesIO()
            img.save(out, "JPEG", quality=84)
    except (Image.DecompressionBombError, OSError, ValueError, binascii.Error) as exc:
        raise Denied("PNG, JPEG veya WebP görseli seç.") from exc
    return base64.b64encode(out.getvalue()).decode()


# Tasarımda gönderilebilecek bir metin, kart veya görsel bulunduğunu söyler. act boş mesajı bununla
# erken durdurur.
# Çağıran: act.
def visible(design, image):
    """Discord boş mesajı kabul etmez."""
    card = design["card"] and any((design["title"], design["description"], design["fields"], image))
    return bool(design["content"] or card or image)


# Doğrulanmış tasarımdan metin, kart, dosya ve bağlantı düğmelerini hazırlar. act dönen seçenekleri
# channel.send çağrısına verir.
# Çağıran: act.
def message(design, image=""):
    """Tasarımı discord.py gönderim seçeneklerine çevir."""
    options = {"content": design["content"] or None}
    if image:
        options["file"] = discord.File(BytesIO(base64.b64decode(image)), "gorsel.jpg")
    if design["card"]:
        embed = discord.Embed(
            title=design["title"] or None,
            description=design["description"] or None,
            color=int(design["color"][1:], 16) if design["color"] else None,
        )
        for row in design["fields"]:
            embed.add_field(**row)
        if design["footer"]:
            embed.set_footer(text=design["footer"])
        if image:
            embed.set_image(url="attachment://gorsel.jpg")
        # Yalnızca alt yazısı olan kart boş görünür, gönderilmez.
        if design["title"] or design["description"] or design["fields"] or image:
            options["embed"] = embed
    if design["buttons"]:
        view = discord.ui.View(timeout=None)
        for row in design["buttons"]:
            view.add_item(discord.ui.Button(label=row["label"], url=row["url"]))
        options["view"] = view
    return options


# Şablon ve planlı tasarım tablolarını yoksa oluşturur. Aynı sunucuda aynı şablon adı iki kez
# kullanılamaz.
# Çağıran: database.modules.install.
def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS panel_designs(
      id INTEGER PRIMARY KEY,guild INTEGER,name TEXT,body TEXT,image TEXT DEFAULT '',
      updated INTEGER DEFAULT(unixepoch()),UNIQUE(guild,name))""")
    db.execute("""CREATE TABLE IF NOT EXISTS planned_designs(
      id INTEGER PRIMARY KEY AUTOINCREMENT,guild INTEGER,owner INTEGER,channel INTEGER,
      due INTEGER,name TEXT,body TEXT,image TEXT DEFAULT '')""")


# Kayıtlı şablonları, gönderim yapılabilen kanalları ve sınırları tasarım sayfasına verir. Liste
# küçük kalsın diye görselin kendisini göndermez.
# Çağıran: cogs.dashboard.Dashboard.manage.
def overview(bot, g):
    from services.live_panel import CHATS

    targets = []
    for channel in g.channels:
        perms = channel.permissions_for(g.me) if isinstance(channel, CHATS) else None
        if perms and perms.view_channel and perms.send_messages and perms.embed_links:
            targets.append([str(channel.id), channel.name, bool(perms.attach_files)])
    return {
        "bot": [bot.user.display_name, bot.user.display_avatar.url]
        if getattr(bot, "user", None)
        else ["Hasan Basri", ""],
        "templates": [
            {"id": n, "name": name, "updated": at, "image": bool(image), **json.loads(body)}
            for n, name, body, image, at in bot.store.db.execute(
                "SELECT id,name,body,length(image),updated FROM panel_designs WHERE guild=? ORDER BY updated DESC,id DESC",
                (g.id,),
            )
        ],
        "targets": targets,
        "limits": {**SIZES, "fields": MAX_FIELDS, "buttons": MAX_BUTTONS, "templates": MAX_DESIGNS},
    }


# Şablonu yalnızca kendi sunucusunda arar ve kimliği doğrular. Kaydetme, silme ve görseli koruma
# işlemleri bunu kullanır.
# Çağıran: cogs.dashboard.Dashboard.manage, act.
# Kullandığı: database.store.Denied.
def template(db, gid, ident):
    if type(ident) is not int or not 0 < ident < 2**53:
        raise Denied("Şablonu seç.")
    row = db.execute(
        "SELECT name,image FROM panel_designs WHERE guild=? AND id=?", (gid, ident)
    ).fetchone()
    if not row:
        raise Denied("Şablon bulunamadı. Sayfayı yenile.")
    return row


# Paneldeki kaydet, sil ve gönder isteklerini işler. Resim işleme ayrı iş parçacığında yapılır, bot
# bu sırada olaylara yanıt vermeyi sürdürür.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: template, database.store.Denied, clean, picture, visible ve 4 yer daha.
async def act(bot, g, actor, data):
    """Şablonu kaydet, sil veya tasarımı kanala gönder."""
    db, op = bot.store.db, data.get("op")
    if op == "delete":
        name, _ = template(db, g.id, data.get("id"))
        with db:
            db.execute("DELETE FROM panel_designs WHERE guild=? AND id=?", (g.id, data["id"]))
        return f"Şablon silindi • {name}", None
    if op not in ("save", "send", "plan"):
        raise Denied("Bilinmeyen işlem.")
    design = clean(data.get("design"))
    # Değişmeyen görsel yeniden yüklenmez, kayıtlı şablondan alınır.
    if data.get("keep") is True:
        image = template(db, g.id, data.get("id"))[1]
    else:
        image = await asyncio.to_thread(picture, data.get("image"))
    if not visible(design, image):
        raise Denied("Mesaj boş. Metin, kart içeriği veya görsel ekle.")
    if op in ("send", "plan"):
        channel = writable(g, data)
        if image and not channel.permissions_for(g.me).attach_files:
            raise Denied("Botun bu kanala dosya gönderme izni yok.")
    if op == "plan":
        due = moment(data.get("due"))
        title = text(data.get("name"), "Takvimdeki ad", 60, True)
        with db:
            total = db.execute(
                "SELECT count(*) FROM planned_designs WHERE guild=?", (g.id,)
            ).fetchone()[0]
            if total >= MAX_PLANNED:
                raise Denied(f"En fazla {MAX_PLANNED} tasarım planlanır. Önce birini iptal et.")
            db.execute(
                "INSERT INTO planned_designs(guild,owner,channel,due,name,body,image) VALUES(?,?,?,?,?,?,?)",
                (
                    g.id,
                    g.owner_id,
                    channel.id,
                    due,
                    title,
                    json.dumps(design, ensure_ascii=False),
                    image,
                ),
            )
        return f"Tasarım planlandı • {title} • #{channel.name}", None
    if op == "send":
        await channel.send(
            **message(design, image), allowed_mentions=discord.AllowedMentions.none()
        )
        await audit_event(
            bot,
            g,
            f"{channel.mention} · Tasarım gönderildi",
            "bot",
            actor_id=actor,
            title="Web paneli",
        )
        return f"Tasarım #{channel.name} kanalına gönderildi", None
    name = text(data.get("name"), "Şablon adı", 60, True)
    ident = data.get("id")
    if ident is not None:
        template(db, g.id, ident)
    twin = db.execute(
        "SELECT id FROM panel_designs WHERE guild=? AND name=?", (g.id, name)
    ).fetchone()
    if twin and twin[0] != ident:
        raise Denied("Bu adla bir şablon var. Başka bir ad yaz.")
    body = json.dumps(design, ensure_ascii=False)
    with db:
        if ident is not None:
            db.execute(
                "UPDATE panel_designs SET name=?,body=?,image=?,updated=unixepoch() WHERE id=?",
                (name, body, image, ident),
            )
        else:
            total = db.execute(
                "SELECT count(*) FROM panel_designs WHERE guild=?", (g.id,)
            ).fetchone()[0]
            if total >= MAX_DESIGNS:
                raise Denied(f"En fazla {MAX_DESIGNS} şablon saklanır. Önce birini sil.")
            ident = db.execute(
                "INSERT INTO panel_designs(guild,name,body,image) VALUES(?,?,?,?)",
                (g.id, name, body, image),
            ).lastrowid
    return f"Şablon kaydedildi • {name}", ident


# Zamanı gelen ilk planlı tasarımı kuyruktan alıp gönderir ve sonucu loglar. Bir saatten fazla
# gecikmişse, sahip değişmişse veya kanal izni kalkmışsa göndermez.
# Çağıran: cogs.automation.Automation.announce.
# Kullandığı: services.live_panel.writable, message, core.audit.audit_event,
# database.store.Denied.
async def publish_due(bot, g):
    """Süresi gelen tasarımı hedef kanala ilet."""
    db = bot.store.db
    # Aynı tasarım iki kez gitmesin diye gönderilmeden önce kuyruktan alınır.
    with db:
        row = db.execute(
            """SELECT id,owner,channel,due,name,body,image FROM planned_designs
            WHERE guild=? AND due<=unixepoch() ORDER BY due,id LIMIT 1""",
            (g.id,),
        ).fetchone()
        if row and not db.execute("DELETE FROM planned_designs WHERE id=?", (row[0],)).rowcount:
            return
    if not row:
        return
    _, owner, cid, due, name, body, image = row
    status = "Gönderilemedi"
    if owner == g.owner_id and time.time() - due < 3600:
        try:
            channel = writable(g, {"channel": str(cid)})
            await channel.send(
                **message(json.loads(body), image),
                allowed_mentions=discord.AllowedMentions.none(),
            )
            status = "Gönderildi"
        except (Denied, discord.HTTPException):
            pass
    title = discord.utils.escape_markdown(name)
    await audit_event(
        bot, g, f"Planlı tasarım · {title} · <#{cid}> · {status}", "bot", actor_id=owner
    )
