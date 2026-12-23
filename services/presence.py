"""Botun Discord durumunda gösterdiği ekranlar. Discord kartı ve web paneli aynı kaydı kullanır."""

import json
import re
import time

import discord

from core.config import VERSION
from database.store import Denied

KEY = "profile_show"
LIMIT = 10
TEXT = 128
DEFAULT = "🌐 Web sitesi • /botbilgi"
STATES = {
    "online": "🟢 Çevrimiçi",
    "idle": "🌙 Boşta",
    "dnd": "⛔ Rahatsız etmeyin",
    "invisible": "⚪ Görünmez",
}
KINDS = {
    "custom": ("💬", "Özel durum"),
    "playing": ("🎮", "Oynuyor"),
    "listening": ("🎧", "Dinliyor"),
    "watching": ("📺", "İzliyor"),
    "competing": ("🏆", "Yarışıyor"),
    "streaming": ("🔴", "Yayında"),
}
# Dönüşüm aralığı dakika cinsindendir.
EVERY = (1, 5, 10, 15, 30, 60)
STREAM = re.compile(r"https://(www\.)?(twitch\.tv|youtube\.com)/[\w\-./?=&%@]+", re.ASCII)
PRESETS = [
    {"kind": kind, "text": text, "detail": detail, "url": ""}
    for kind, text, detail in (
        ("custom", "❓ /yardım • /botbilgi", ""),
        ("playing", "Basri Coin masası", "/casino ile katıl"),
        ("playing", "Ekip aranıyor", "/oyuncuara ile ilan aç"),
        ("listening", "{ses} kişi seste", "Odana katılmayı bekliyor"),
        ("watching", "{üye} üye", "{sunucu}"),
        ("competing", "Aylık XP sezonu", "/sıralama ile yerini gör"),
    )
]


# Durum ekranının türünü, metnini ve yayın adresini doğrular. Gizlenen alanları temizleyerek
# geçersiz adresin kayıtta kalmasını önler.
# Çağıran: cogs.bot_profile.quick_set, cogs.bot_profile.EditScreen.on_submit, clean.
# Kullandığı: database.store.Denied.
def clean_item(raw):
    """Tek ekranı doğrula ve yalnızca bilinen alanları döndür."""
    if not isinstance(raw, dict) or raw.get("kind") not in KINDS:
        raise Denied("Geçerli bir etkinlik türü seç.")
    item = {"kind": raw["kind"]}
    for key, size in (("text", TEXT), ("detail", TEXT), ("url", 200)):
        value = raw.get(key, "")
        if not isinstance(value, str):
            raise Denied("Metinleri kontrol et.")
        item[key] = " ".join(value.split())
        if len(item[key]) > size:
            raise Denied(f"Her metin en fazla {size} karakter olabilir.")
    if not item["text"]:
        raise Denied("Ekran metni boş olamaz.")
    # Gizli kalan alanlar aynı görünen iki ekran oluşturmasın.
    if item["kind"] == "custom":
        item["detail"] = ""
    if item["kind"] != "streaming":
        item["url"] = ""
    elif not STREAM.fullmatch(item["url"]):
        raise Denied("Yayında türü için https:// ile başlayan Twitch veya YouTube bağlantısı gir.")
    return item


# Ekran listesi, durum, dönüşüm ve seçim alanlarının tamamını sınar. Hem panel kaydı hem
# veritabanından okuma bu denetimden geçer.
# Çağıran: load, update.
# Kullandığı: database.store.Denied, clean_item.
def clean(raw):
    """Ekran kaydının tamamını doğrula."""
    if (
        not isinstance(raw, dict)
        or not isinstance(raw.get("items"), list)
        or not isinstance(raw.get("status"), str)
        or raw["status"] not in STATES
        or type(raw.get("rotate")) is not bool
        or type(raw.get("every")) is not int
        or raw["every"] not in EVERY
        or type(raw.get("pick")) is not int
    ):
        raise Denied("Bot durumu seçimlerini kontrol et.")
    if len(raw["items"]) > LIMIT:
        raise Denied(f"En fazla {LIMIT} ekran ekleyebilirsin.")
    items = [clean_item(item) for item in raw["items"]]
    if any(item in items[:n] for n, item in enumerate(items)):
        raise Denied("Aynı ekran iki kez eklenemez.")
    if not 0 <= raw["pick"] < max(1, len(items)):
        raise Denied("Gösterilecek ekranı seç.")
    return {"items": items, **{k: raw[k] for k in ("status", "rotate", "every", "pick")}}


# Tek yetkili sunucunun kayıtlı ekranlarını getirir. Kayıt bozuksa bot yine açılsın diye varsayılan
# ekrana döner.
# Çağıran: cogs.bot_profile.Editor, cogs.bot_profile.Editor.draw, cogs.bot_profile.EditRotation,
# core.bot.Bot.rotate_profile ve 3 yer daha.
# Kullandığı: clean, database.store.Denied.
def load(store, allowed):
    """Kaydı oku. Eski tek türlü, çok satırlı durum metnini ekranlara çevir."""
    blank = {"status": "online", "rotate": False, "every": 5, "pick": 0}
    first = {"kind": "custom", "text": DEFAULT, "detail": "", "url": ""}
    if len(allowed) != 1:
        return {"items": [first], **blank}
    gid = next(iter(allowed))
    if saved := store.get(gid, KEY):
        try:
            return clean(json.loads(saved))
        except (ValueError, Denied):
            return {"items": [first], **blank}
    status = store.get(gid, "profile_status", "online")
    kind = store.get(gid, "profile_kind", "custom")
    rows = dict.fromkeys(
        " ".join(r.split())[:TEXT]
        for r in store.get(gid, "profile_text", DEFAULT).splitlines()
        if r.strip()
    )
    items = [
        {**first, "kind": kind if kind in KINDS and kind != "streaming" else "custom", "text": r}
        for r in rows
    ][:LIMIT]
    return {
        **blank,
        "items": items,
        "status": status if status in STATES else "online",
        "rotate": len(items) > 1,
    }


# Dönüşüm açıksa saate göre, kapalıysa seçilen ekranı verir. Saat hesabı sayesinde ayrı bir sayaç
# tutulmaz.
# Çağıran: cogs.bot_profile.Editor, cogs.bot_profile.Editor.draw, cogs.bot_profile.Editor.preview,
# core.bot.Bot.rotate_profile ve 3 yer daha.
def current(show, now=None):
    """Şu anda gösterilecek ekran. Sıra saatten hesaplanır, yeniden başlatmada kaybolmaz."""
    items = show["items"]
    if not items:
        return None
    if show["rotate"]:
        now = time.time() if now is None else now
        return items[int(now // (show["every"] * 60)) % len(items)]
    return items[show["pick"]]


# Metinlerde kullanılan sürüm, sunucu, üye ve ses değerlerini üretir. Panel aynı değerlerle canlı
# önizleme çizer.
# Çağıran: fill, panel.
def tokens(guild):
    """Metinlerde kullanılabilen değerler."""
    values = {"sürüm": VERSION}
    if guild:
        values["sunucu"] = guild.name
        values["üye"] = str(guild.member_count or 0)
        values["ses"] = str(sum(len(c.voice_states) for c in guild.voice_channels))
    return values


# Süslü parantezli değişkenlerin yerine gerçek değeri koyar. Son metni Discord sınırında keser.
# Çağıran: cogs.bot_profile.Editor.preview, activity.
# Kullandığı: tokens.
def fill(text, guild=None):
    """Değişkenleri doldur ve Discord sınırına kısalt."""
    if "{" in text:
        for key, value in tokens(guild).items():
            text = text.replace("{" + key + "}", value)
    return text[:TEXT]


# Kayıtlı ekranı discord.py etkinlik nesnesine dönüştürür. Özel durum farklı bir sınıf gerektirdiği
# için ayrılır.
# Çağıran: core.bot.Bot.rotate_profile, core.bot.create_bot, send.
# Kullandığı: fill.
def activity(item, guild=None):
    """Ekranı Discord etkinliğine çevir."""
    if not item:
        return None
    name = fill(item["text"], guild)
    if item["kind"] == "custom":
        return discord.CustomActivity(name=name)
    return discord.Activity(
        type=discord.ActivityType[item["kind"]],
        name=name,
        state=fill(item["detail"], guild) or None,
        url=item["url"] or None,
    )


# Yeni durumu Discord'a yollar ve bot nesnesinde saklar. Yeniden bağlanmada eski durumun geri
# gelmesini önler.
# Çağıran: core.bot.Bot.rotate_profile, update.
# Kullandığı: activity, current.
async def send(bot, guild, show):
    """Durumu gönder. Yeni Gateway oturumunda IDENTIFY da son seçimi taşımalı."""
    status, value = discord.Status(show["status"]), activity(current(show), guild)
    await bot.change_presence(status=status, activity=value)
    bot.status = status
    bot.activity = value
    bot.shown = value and value.to_dict()


# Kurucunun değişikliğini kilit altında uygular ve ancak Discord kabul ederse kaydeder. Discord
# kartı ve web paneli bu ortak yolu kullanır.
# Çağıran: cogs.bot_profile.quick_set, cogs.bot_profile.Editor.save,
# cogs.dashboard.Dashboard.perform.
# Kullandığı: database.store.Denied, clean, load, send.
async def update(bot, guild, actor, change):
    """Kilit altında son kaydı değiştir, Discord'a gönder ve sakla."""
    async with bot.profile_lock:
        # Profil her sunucuda değişir. Birden fazla kurucuya yetki devretme.
        if bot.allowed != {guild.id} or guild.owner_id != actor:
            raise Denied("Bot durumunu yalnızca tek yetkili sunucunun sahibi değiştirebilir.")
        show = clean(change(load(bot.store, bot.allowed)))
        try:
            await send(bot, guild, show)
        except (discord.DiscordException, OSError, RuntimeError) as exc:
            raise Denied("Discord değişikliği doğrulamadı. Biraz sonra yeniden dene.") from exc
        bot.store.put(guild.id, KEY, json.dumps(show, ensure_ascii=False))
        return show


# Durum ayarını geçmiş satırına sığacak kısa metne çevirir. Dönüşümde ekran sayısını, tek ekranda
# metnini yazar.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: current.
def summary(show):
    """İşlem geçmişi için kısa özet."""
    if not show["items"]:
        return "Etkinlik yok"
    if show["rotate"] and len(show["items"]) > 1:
        return f"{len(show['items'])} ekran · {show['every']} dakikada bir"
    item = current(show)
    return f"{KINDS[item['kind']][1]} · {item['text']}"


# Durum düzenleyicisinin seçeneklerini, sınırlarını ve kayıtlı halini toplar. Tarayıcı bu değerleri
# kendi içinde ayrıca tanımlamaz.
# Çağıran: cogs.dashboard.Dashboard.profile.
# Kullandığı: load, tokens.
def panel(bot, guild):
    """Web panelindeki düzenleyicinin verisi."""
    show = load(bot.store, bot.allowed)
    return {
        "config": show,
        "states": STATES,
        "kinds": KINDS,
        "every": EVERY,
        "limit": LIMIT,
        "presets": PRESETS,
        "values": tokens(guild),
        "name": bot.user.name if bot.user else "Hasan Basri",
    }
