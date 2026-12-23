"""Kurucuya ait kısa Markdown notları ve İstanbul saatli hatırlatmalar."""

import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import discord
from cryptography.fernet import Fernet, InvalidToken

from database.store import Denied

TR = timezone(timedelta(hours=3))
CYCLES = {"tek": 0, "günlük": 1, "haftalık": 7, "aylık": None}


# Şifreli notların ve eski sürümlerinin tablolarını kurar. Notlar isteğe bağlı olduğu için her
# kullanımda güvenle yeniden çağrılır.
# Çağıran: cogs.welcome.Welcome, history, notes.
def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS owner_notes(
      id INTEGER PRIMARY KEY, guild INTEGER, owner INTEGER, body BLOB,
      due INTEGER, cycle TEXT, done INTEGER DEFAULT 0, revision INTEGER DEFAULT 1)""")

    db.execute("""CREATE TABLE IF NOT EXISTS owner_versions(
      guild INTEGER, owner INTEGER, note INTEGER, revision INTEGER, body BLOB,
      PRIMARY KEY(guild,owner,note,revision))""")


# Notun son beş sürümünü çözüp döndürür. Yanlış anahtar varsa şifreli veri yerine anlaşılır hata
# gösterir.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: install, vault, database.store.Denied.
def history(db, gid, uid, nid):
    install(db)
    cipher = vault(db)
    try:
        return [
            {"revision": rev, "body": cipher.decrypt(blob).decode()}
            for rev, blob in db.execute(
                "SELECT revision,body FROM owner_versions WHERE guild=? AND owner=? AND note=? ORDER BY revision DESC LIMIT 5",
                (gid, uid, nid),
            )
        ]
    except InvalidToken as exc:
        raise Denied("Not geçmişinin anahtarını kontrol et.") from exc


# Not anahtarını veritabanının yanındaki ayrı dosyadan açar, ilk kullanımda üretir. Not varken
# anahtar eksikse yenisini üretmez, yoksa notlar okunamaz hale gelirdi.
# Çağıran: history, notes.
# Kullandığı: database.store.Denied.
def vault(db):
    filename = db.execute("PRAGMA database_list").fetchone()[2]
    if not filename:
        raise Denied("Kalıcı not deposu gerekli.")
    key = Path(filename).with_suffix(".notes.key")
    try:
        if not key.exists():
            if db.execute("SELECT 1 FROM owner_notes LIMIT 1").fetchone():
                raise Denied("Not anahtarı eksik. Yedekten geri yükle.")
            with os.fdopen(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                f.write(Fernet.generate_key())
        return Fernet(key.read_bytes())
    except (ValueError, OSError) as exc:
        raise Denied("Not anahtarı açılamadı.") from exc


# Not ekleme, düzenleme, tamamlama ve listelemeyi yürütür. Sürüm numarası uyuşmazsa reddeder, iki
# açık sekme birbirinin yazdığını silmez.
# Çağıran: cogs.dashboard.Dashboard.perform, Entry.on_submit.
# Kullandığı: install, vault, database.store.Denied.
def notes(db, gid, uid, data):
    install(db)
    ids = (gid, uid)
    cipher = vault(db)
    with db:
        if data.get("action") == "noteSave":
            body = data.get("body")
            cycle = data.get("cycle", "tek")
            if (
                not isinstance(body, str)
                or not 1 <= len(body.strip()) <= 1000
                or cycle not in tuple(CYCLES)
            ):
                raise Denied("1–1000 karakter ve geçerli bir tekrar seç.")
            due = None
            if data.get("due"):
                try:
                    due = int(
                        datetime.strptime(data["due"], "%Y-%m-%dT%H:%M")
                        .replace(tzinfo=TR)
                        .timestamp()
                    )
                except (ValueError, TypeError, OverflowError) as exc:
                    raise Denied("Tarihi kontrol et.") from exc
                if due <= datetime.now(TR).timestamp():
                    raise Denied("Gelecekte bir saat seç.")
            elif cycle != "tek":
                raise Denied("Tekrar için tarih seç.")
            blob = cipher.encrypt(body.strip().encode())
            if data.get("id"):
                scope = (*ids, data["id"])
                db.execute(
                    """INSERT INTO owner_versions SELECT guild,owner,id,revision,body FROM owner_notes
                    WHERE guild=? AND owner=? AND id=? AND revision=?""",
                    (*scope, data["revision"]),
                )
                db.execute(
                    """DELETE FROM owner_versions WHERE guild=? AND owner=? AND note=? AND revision NOT IN
                    (SELECT revision FROM owner_versions WHERE guild=? AND owner=? AND note=? ORDER BY revision DESC LIMIT 5)""",
                    scope * 2,
                )
                if not db.execute(
                    "UPDATE owner_notes SET body=?,due=?,cycle=?,revision=revision+1 WHERE guild=? AND owner=? AND id=? AND revision=?",
                    (blob, due, cycle, *ids, data["id"], data["revision"]),
                ).rowcount:
                    raise Denied("Not değişti. Yenile.")
            else:
                if (
                    db.execute(
                        "SELECT count(*) FROM owner_notes WHERE guild=? AND owner=?", ids
                    ).fetchone()[0]
                    >= 500
                ):
                    raise Denied("500 not sınırına ulaştın.")
                db.execute(
                    "INSERT INTO owner_notes(guild,owner,body,due,cycle) VALUES(?,?,?,?,?)",
                    (*ids, blob, due, cycle),
                )
        elif (
            data.get("action") == "noteDone"
            and not db.execute(
                "UPDATE owner_notes SET done=1-done,revision=revision+1 WHERE guild=? AND owner=? AND id=? AND revision=?",
                (*ids, data["id"], data["revision"]),
            ).rowcount
        ):
            raise Denied("Not değişti. Yenile.")
        try:
            return [
                {
                    "id": i,
                    "body": cipher.decrypt(b).decode(),
                    "due": t,
                    "cycle": c,
                    "done": bool(d),
                    "revision": r,
                }
                for i, b, t, c, d, r in db.execute(
                    "SELECT id,body,due,cycle,done,revision FROM owner_notes WHERE guild=? AND owner=? ORDER BY done,due IS NULL,due,id DESC",
                    ids,
                )
            ]
        except InvalidToken as exc:
            raise Denied("Not anahtarı eşleşmiyor.") from exc


# Tekrarlayan hatırlatmanın sıradaki zamanını bulur. Bot uzun süre kapalı kalsa da geçmiş tarihleri
# atlar, kısa aylarda son güne çeker.
# Çağıran: deliver.
def next_due(due, cycle):
    if cycle == "tek":
        return None
    dt = datetime.fromtimestamp(due, TR)
    while dt <= datetime.now(TR):
        if cycle == "aylık":
            start = (dt.replace(day=1) + timedelta(days=32)).replace(day=1)
            end = (start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
            dt = start.replace(day=min(dt.day, end.day))
        else:
            dt += timedelta(days=CYCLES[cycle])
    return int(dt.timestamp())


# Zamanı gelen hatırlatmaları kurucuya özel mesajla bildirir. Not metnini mesaja yazmaz, gönderim
# başarısızsa bir saat sonra yeniden dener.
# Çağıran: cogs.welcome.Welcome.deliver.
# Kullandığı: next_due.
async def deliver(bot, db):
    for i, gid, uid, due, cycle, rev in db.execute(
        "SELECT id,guild,owner,due,cycle,revision FROM owner_notes WHERE done=0 AND due<=unixepoch() ORDER BY due LIMIT 10"
    ).fetchall():
        g = bot.get_guild(gid)
        if gid not in bot.allowed or not g or g.unavailable or g.owner_id != uid:
            continue
        try:
            member = g.get_member(uid) or await g.fetch_member(uid)
            if not db.execute(
                "SELECT 1 FROM owner_notes WHERE id=? AND revision=? AND done=0", (i, rev)
            ).fetchone():
                continue
            await member.send(
                f"⏰ **Basri Notes · #{i}** Hatırlatma zamanı geldi. /webpanel → Notlarım"
            )
            following = next_due(due, cycle)
        except discord.HTTPException:
            following = int(datetime.now(TR).timestamp()) + 3600
            logging.getLogger(__name__).warning("Not bildirimi gönderilemedi.")
        with db:
            db.execute(
                "UPDATE owner_notes SET due=?,revision=revision+1 WHERE id=? AND revision=?",
                (following, i, rev),
            )


# Discord'da yeni not yazma penceresidir. Metin, tarih ve tekrar alanlarını toplar.
# Kullanan: Panel.add.
# Temel sınıf: discord.ui.Modal.
class Entry(discord.ui.Modal, title="Basri Notes"):
    body = discord.ui.TextInput(
        label="Markdown notu", style=discord.TextStyle.paragraph, max_length=1000
    )
    due = discord.ui.TextInput(label="İstanbul saati • YYYY-MM-DD HH:MM", required=False)
    cycle = discord.ui.TextInput(label="tek / günlük / haftalık / aylık", default="tek")

    # Formu notes işlevine kaydetme isteği olarak verir. Yetkiyi yeniden denetler ve sonucu
    # yalnızca kurucuya gösterir.
    # Çağıran: form gönderilince discord.py.
    # Kullandığı: permitted, notes, database.store.Denied.
    async def on_submit(self, i):
        if not permitted(i):
            return await i.response.send_message("Yalnızca kurucu.", ephemeral=True)
        try:
            notes(
                i.client.store.db,
                i.guild_id,
                i.user.id,
                {
                    "action": "noteSave",
                    "body": self.body.value,
                    "due": self.due.value.strip().replace(" ", "T"),
                    "cycle": self.cycle.value.strip(),
                },
            )
            message = "Not kaydedildi. /webpanel → Notlarım"
        except Denied as exc:
            message = str(exc)
        await i.response.send_message(message, ephemeral=True)


# Kişinin kurucu olduğunu ve not kanalında bulunduğunu doğrular. Not kanalını gören yöneticiler
# düğmeyi kullanamaz.
# Çağıran: Entry.on_submit, Panel.add.
def permitted(i):
    return (
        i.guild
        and i.guild_id in i.client.allowed
        and i.user.id == i.guild.owner_id
        and str(i.channel_id) == i.client.store.get(i.guild_id, "notes_channel")
    )


# Not kanalındaki kalıcı düğmeyi taşır. Bot açılışında yeniden kaydedildiği için eski mesaj da
# çalışır.
# Kullanan: core.bot.Bot.setup_hook, setup.
# Temel sınıf: discord.ui.View.
class Panel(discord.ui.View):
    # Görünümü süresiz açar. Kalıcı düğme için süre sınırı olmaması zorunludur.
    def __init__(self):
        super().__init__(timeout=None)

    # Düğmeye basan kurucuya not formunu açar. Başkasına yalnızca kişisel bir ret mesajı gösterir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: permitted, Entry.
    @discord.ui.button(
        label="Not veya hatırlatma ekle",
        emoji="📝",
        custom_id="hb:notes:add",
        style=discord.ButtonStyle.primary,
    )
    async def add(self, i, button):
        if not permitted(i):
            return await i.response.send_message("Yalnızca kurucu.", ephemeral=True)
        await i.response.send_modal(Entry())


# Kurucuya özel not kanalını yoksa oluşturur ve paneli gönderir. Kilit, art arda basışlarda iki
# kanal açılmasını önler.
# Çağıran: cogs.welcome.Welcome.remind.
# Kullandığı: database.store.Denied, Panel.
async def setup(i):
    g = i.guild
    if not g or g.id not in i.client.allowed or i.user.id != g.owner_id:
        raise Denied("Yalnızca kurucu.")
    await i.response.defer(ephemeral=True)
    async with i.client.notes_lock:
        channel = g.get_channel(int(i.client.store.get(g.id, "notes_channel", "0")))
        if not channel:
            allow = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            )
            channel = await g.create_text_channel(
                "🧠・notlarım",
                overwrites={
                    g.default_role: discord.PermissionOverwrite(view_channel=False),
                    i.user: allow,
                    g.me: allow,
                },
                reason="Kurucu notları",
            )
            i.client.store.put(g.id, "notes_channel", str(channel.id))
            await channel.send(
                "**Basri Notes**\nNotlar için düğmeyi kullan. Kanalı yöneticiler de görebilir. Notlarını /webpanel → Notlarım bölümünden yönet.",
                view=Panel(),
            )
    await i.followup.send(f"{channel.mention} • Notlarını buradan ekle.", ephemeral=True)
