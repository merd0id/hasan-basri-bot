"""Discord eklerini kısa süreli tut. Harici bağlantı hedeflerine istek gönderme."""

import asyncio
import logging
import re
from urllib.parse import urlsplit

import discord

from core import log_cache
from database.store import Denied
from services.delete_actor import mark_own

LIMIT = 8 * 1024 * 1024
CAP = 64 * 1024 * 1024
EXT = {
    "jpg",
    "jpeg",
    "png",
    "webp",
    "gif",
    "mp4",
    "webm",
    "mov",
    "m4v",
    "ogg",
    "mp3",
    "wav",
    "aac",
    "m4a",
    "flac",
    "opus",
}
log = logging.getLogger(__name__)


# Dosyanın hem uzantısına hem bildirilen türüne bakar. Yalnızca resim, video ve ses kabul edilir,
# uymayan dosyada boş döner.
# Çağıran: enforce, Previews.download, Previews.deleted.
def media_ext(asset):
    ext = asset.filename.rpartition(".")[2].lower()
    mime = (asset.content_type or "").lower()
    return ext if ext in EXT and mime.startswith(("image/", "video/", "audio/")) else None


# Medya kanalını bulup üye rolünün izinlerini ayarlar ve kanalı kaydeder. Eksik izin varsa kanalı
# yarım ayarla bırakmadan durur.
# Çağıran: cogs.registration_setup.SetupWizard.media_rule.
# Kullandığı: database.store.Denied.
async def configure(i):
    g = i.guild
    matches = [c for c in g.text_channels if c.name.replace("\ufe0f", "") == "🤪editli-videolar"]
    roles = i.client.store.roles(g.id)
    if len(matches) != 1 or not roles or not (role := g.get_role(roles[1])) or role.is_default():
        raise Denied("Tek bir 🤪editli-videolar kanalı ve kurulu Üye rolü gerekli.")
    ch = matches[0]
    p = ch.permissions_for(g.me)
    if not i.client.intents.message_content or not (
        p.manage_messages and p.manage_roles and p.view_channel
    ):
        raise Denied("Mesaj içeriği erişimi, kanalı görme, mesaj ve rol yönetimi izinleri gerekli.")
    if not ch.permissions_for(role).view_channel:
        raise Denied("Önce Üye rolünün kanal erişimini kontrol et.")
    ow = ch.overwrites_for(role)
    ow.update(
        send_messages=True,
        attach_files=True,
        add_reactions=True,
        read_message_history=True,
        create_public_threads=False,
        create_private_threads=False,
        send_messages_in_threads=False,
    )
    await ch.set_permissions(role, overwrite=ow, reason="Kurucu onaylı medya ve tepki kanalı")
    i.client.store.put(g.id, "media_only", ch.id)


# Medya kanalında metin veya uygunsuz ek içeren mesajı siler. Doğru döndüğünde olay bileşeni mesaja
# puan ve cevap işlemlerini uygulamaz.
# Çağıran: cogs.guard.Guard.on_message, cogs.guard.Guard.on_raw_message_edit.
# Kullandığı: media_ext, services.delete_actor.mark_own.
async def enforce(bot, msg):
    g = msg.guild
    if not g or g.id not in bot.allowed or bot.store.get(g.id, "media_only") != str(msg.channel.id):
        return False
    if not bot.intents.message_content or msg.author.bot or getattr(msg, "webhook_id", None):
        return False
    if msg.attachments and not msg.content.strip() and all(media_ext(a) for a in msg.attachments):
        return False
    try:
        mark_own(bot, msg.id)
        await msg.delete()
    except discord.NotFound:
        pass
    except discord.HTTPException:
        log.warning("Medya kuralı uygulanamadı • %s", msg.channel.id)
    return True


# Son mesajlardaki medyayı 24 saatliğine saklar. Mesaj silinince Discord dosyayı da kaldırdığı için
# log kartı önizlemeyi buradan alır.
# Kullanan: cogs.guard.Guard.
class Previews:
    # Süren indirmeleri ve düzenlemede kalan ekleri izleyen sözlükleri açar. Aynı anda en çok üç
    # indirme yapılır.
    def __init__(self, bot):
        self.bot = bot
        self.pending = {}
        self.keep = {}
        self.slots = asyncio.Semaphore(3)

    # Uygun mesajın eklerini arka planda indirmeye başlar. İzin, kuyruk sınırı ve yinelenen istek
    # burada elenir, mesaj akışı beklemez.
    # Kullandığı: core.log_cache.history, Previews.download.
    def remember(self, msg):
        if (
            msg.author.bot
            or getattr(msg, "webhook_id", None)
            or not getattr(msg, "attachments", ())
        ):
            return
        key = (msg.guild.id, msg.channel.id, msg.id)
        if (
            not log_cache.history(self.bot, msg.guild, key[1], key[2])
            or key in self.pending
            or len(self.pending) >= 20
        ):
            return
        task = asyncio.create_task(self.download(msg, key))
        self.pending[key] = task

        # İndirme bitince mesajı bekleyenler listesinden çıkarır. Görev hatayla bitse de çalıştığı
        # için kuyruk dolu kalmaz.
        # Çağıran: Previews.remember.
        def finish(_):
            self.pending.pop(key, None)
            self.keep.pop(key, None)

        task.add_done_callback(finish)

    # Mesaj düzenlenip ek kaldırıldığında o eki önbellekten de siler. Üyenin geri çektiği dosya
    # logda yeniden ortaya çıkmaz.
    def prune(self, payload):
        key = (payload.guild_id, payload.channel_id, payload.message_id)
        keep = {int(a["id"]) for a in payload.data["attachments"]}
        if key in self.pending:
            self.keep[key] = keep
        db = self.bot.store.db
        with db:
            for (aid,) in db.execute(
                "SELECT aid FROM log_media WHERE guild=? AND source=? AND original=?", key
            ).fetchall():
                if aid not in keep:
                    db.execute(
                        "DELETE FROM log_media WHERE guild=? AND source=? AND original=? AND aid=?",
                        (*key, aid),
                    )

    # Ekleri boyut ve süre sınırı içinde okuyup veritabanına yazar. Yazmadan önce log iznini
    # yeniden sorar ve toplam alanı CAP altında tutar.
    # Çağıran: Previews.remember.
    # Kullandığı: media_ext, core.log_cache.history.
    async def download(self, msg, key):
        try:
            async with self.slots, asyncio.timeout(15):
                budget = LIMIT
                for a in msg.attachments[:9]:
                    ext = media_ext(a)
                    if not ext or not 0 < a.size <= budget:
                        continue
                    try:
                        raw = await a.read()
                    except discord.HTTPException:
                        continue
                    if len(raw) > budget or not log_cache.history(
                        self.bot, msg.guild, key[1], key[2]
                    ):
                        continue
                    if key in self.keep and a.id not in self.keep[key]:
                        continue
                    budget -= len(raw)
                    db = self.bot.store.db
                    with db:
                        db.execute(
                            "INSERT OR REPLACE INTO log_media(guild,source,original,aid,ext,data) VALUES(?,?,?,?,?,?)",
                            (*key, a.id, ext, raw),
                        )
                        db.execute(
                            """DELETE FROM log_media WHERE rowid IN (
                          SELECT rid FROM (SELECT rowid rid,sum(length(data)) OVER (ORDER BY rowid DESC) size FROM log_media WHERE guild=?) WHERE size>?)""",
                            (key[0], CAP),
                        )
        except TimeoutError:
            log.info("Medya önbelleği zaman aşımı • %s", key[2])
        except Exception:
            log.exception("Medya alınamadı • %s", key[2])

    # Silinen mesajın dosyalarını önbellekten, yoksa Discord'un geçici kopyasından toplar.
    # Alınamayan ek varsa karta açıklama alanı ekler.
    # Kullandığı: core.log_cache.history, core.log_cache.permitted, media_ext.
    async def deleted(self, g, payload, cached):
        key = (g.id, payload.channel_id, payload.message_id)
        if task := self.pending.get(key):
            try:
                await asyncio.wait_for(task, 3)
            except TimeoutError:
                pass
        files = []
        fields = []
        db = self.bot.store.db
        if log_cache.history(self.bot, g, *key[1:]):
            with db:
                rows = db.execute(
                    "SELECT aid,ext,data FROM log_media WHERE guild=? AND source=? AND original=? AND created>unixepoch()-86400",
                    key,
                ).fetchall()
                db.execute("DELETE FROM log_media WHERE guild=? AND source=? AND original=?", key)
            current = getattr(cached, "attachments", None)
            ids = {a.id for a in current} if current is not None else None
            files = [
                (f"medya-{aid}.{ext}", raw) for aid, ext, raw in rows if ids is None or aid in ids
            ]
        # Kalıcı önbellek yoksa Discord'un kalan vekil kopyasını bir kez dene.
        if (
            getattr(cached, "attachments", None)
            and not getattr(cached.author, "bot", False)
            and not getattr(cached, "webhook_id", None)
            and log_cache.permitted(self.bot, g, key[1], volume=True)
        ):
            remaining = LIMIT - sum(len(data) for _, data in files)
            ready = {name for name, _ in files}
            try:
                async with asyncio.timeout(3):
                    for asset in cached.attachments[:9]:
                        ext = media_ext(asset)
                        name = f"medya-{asset.id}.{ext}"
                        if not ext or name in ready or not 0 < asset.size <= remaining:
                            continue
                        try:
                            data = await asset.read(use_cached=True)
                        except (discord.HTTPException, OSError):
                            continue
                        if len(data) <= remaining:
                            files.append((name, data))
                            remaining -= len(data)
            except TimeoutError:
                pass
            if not log_cache.permitted(self.bot, g, key[1], volume=True):
                return [], []
        if getattr(cached, "attachments", None) and len(files) < len(cached.attachments):
            fields.append(
                (
                    "📎 Eksik önizleme",
                    "Bazı ekler alınamadı. Önbellek, dosya türü ve 8 MiB sınırını kontrol et.",
                )
            )
        return files, fields


# Mesajdaki en çok üç bağlantıyı başlık ve kısa açıklamayla yazar. Siteye istek atmaz, yalnızca
# Discord'un hazırladığı önizlemeyi kullanır.
# Çağıran: cogs.guard.Guard.on_raw_message_delete.
# Kullandığı: core.log_cache.masked.
def links(message):
    items = []
    for url in re.findall(r"https?://[^\s<>]+", getattr(message, "content", ""))[:3]:
        try:
            host = urlsplit(url).hostname
        except ValueError:
            continue
        if not host or len(url) > 240 or log_cache.masked(url) != url:
            continue
        title = next(
            (e.title for e in getattr(message, "embeds", ()) if e.url == url and e.title), host
        )
        label = discord.utils.escape_markdown(log_cache.masked(title)[:65]).replace("]", "")
        description = next(
            (
                e.description
                for e in getattr(message, "embeds", ())
                if e.url == url and e.description
            ),
            None,
        )
        items.append(
            f"[{label}](<{url}>)"
            + (
                "\n" + discord.utils.escape_markdown(log_cache.masked(description)[:120])
                if description
                else ""
            )
        )
    return [("🔗 Bağlantı önizlemesi", line) for line in items]
