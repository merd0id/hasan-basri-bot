"""Web panelinin işlem geçmişi ve ayar değişikliklerini geri alma.

Kaydedilen her ayar için önceki değeri geri getirecek panel isteği saklanır. Geri alma bu isteği
olağan kaydetme yolundan geçirir. Böylece silinmiş kanal veya yetersiz izin gibi durumlar her
kayıtta olduğu gibi denetlenir ve ayar doğrudan veritabanına yazılmaz.
"""

import hashlib
import json
from dataclasses import dataclass

from database.store import Denied

# Sunucu başına saklanan geçmiş ve geri alınabilen kayıt sayısı. Karşılama fonları büyük
# olduğu için eski değerler geçmişin tamamında tutulmaz.
KEEP, UNDO = 300, 30
LONGEST = 200
BLANK = "—"
SWITCHES = {
    "emergency": "Acil durum",
    "protect": "Sohbet koruması",
    "weekly_report": "Haftalık rapor",
    "reader": "Moderatör özeti",
    "log_preview": "Log metni",
    "log_preview_nsfw": "NSFW içerik göster",
    "stats": "Ayrıntılı istatistik",
}
TITLES = SWITCHES | {
    "message_xp": "Mesaj XP",
    "systems": "Sunucu sistemleri",
    "presence": "Bot durumu",
    "bio": "Profil açıklaması",
    "shortcuts": "Komut yönetimi",
    "arrival": "Karşılama merkezi",
    "flows": "Otomasyon",
    "registration_guest": "Kayıtsız rolünü otomatik ver",
    "casino_cap": "En yüksek bahis",
    "log_days": "Mesaj önbelleği",
    "tone": "Konuşma tarzı",
    "security_dm": "Güvenlik uyarıları",
    "options": "Sunucu tercihleri",
    "designs": "Mesaj tasarımı",
    "Site": "Site görünümü",
}
# Geçmiş sayfasındaki süzgeç
SCOPES = {
    "member": ("Üyeler", {"Üye"}),
    "desk": ("Günlük yönetim", {"Yönetim", "designs"}),
    "setup": ("Kurulum", {"Kurulum"}),
    "staff": ("Yetkililer", {"Yönetici", "Moderatör", "Panel girişi", "Panel erişimi"}),
    "content": ("İçerik ve görünüm", {"arrival", "presence", "bio", "Site"}),
}
WORDS = {
    "main": "Ana renk",
    "second": "İkinci renk",
    "hoist": "Ayrı göster",
    "follow": "Yeni rolleri boya",
    "levels": "Seviyeler",
    "rule": "Koşul",
    "staff": "Yetkililer",
    "boost": "Takviye yapanlar",
    "need": "En az seviye",
    "active": "Etkin",
    "enabled": "Etkin",
    "prefix": "Ön ek",
    "alt": "Alternatif ön ek",
    "fold": "Türkçe harf alternatifleri",
    "delete": "Komut mesajını sil",
    "wait": "Bekleme",
    "ttl": "Kart ömrü",
    "channels": "Kanallar",
    "disabled": "Kapalı komutlar",
    "aliases": "Kısayollar",
    "channel": "Kanal",
    "body": "Mesaj metni",
    "embed": "Embed mesajı",
    "card": "Görsel kart",
    "theme": "Tema",
    "title": "Başlık",
    "subtitle": "Alt başlık",
    "color": "Yazı rengi",
    "ring": "Çerçeve rengi",
    "bold": "Kalın başlık",
    "skip": "Botları atla",
    "background": "Özel fon",
    "count": "Sayı",
    "seconds": "Süre · saniye",
    "emergency": "Acil durumu aç",
    "timeout": "Susturma · dakika",
    "penalty": "Ceza",
    "days": "Gün",
    "stars": "Gereken yıldız",
    "level": "Konuşkanlık",
    "replies": "Cevaplar",
    "limit": "Eşik",
    "mode": "İşlem",
    "items": "Etkinlikler",
    "status": "Durum",
    "rotate": "Dönüşüm",
    "every": "Dönüşüm aralığı",
    "pick": "Sabit ekran",
    "palette": "Palet",
    "rgb": "Renkler dönsün",
    "colors": "Renk",
    "texts": "Yazı",
    "hide": "Gizli bölümler",
    "faq": "Sorular",
    "panel": "Paleti panelde kullan",
    "panelMode": "Panel teması",
}


# Kaydedilebilen her panel bölümü için okuma ve geri yükleme işlevlerini tutar. track ile prepare
# bu tanım sayesinde bölümlerin ayrıntısını bilmeden çalışır.
# Kullanan: modül düzeyi.
@dataclass(frozen=True)
class Area:
    """Bir kaydetme isteğinin ayarı nasıl okuyacağı ve eski haline nasıl döneceği."""

    # Geçmiş satırının adı. İşlemi yapan bölüm kendi satırını yazdıysa bu adla bulunur.
    names: object
    # Kayıtlı ayarı tarayıcı isteğiyle aynı biçimde okur. None geri alınamaz demektir.
    read: object
    # Ayarı verilen değere döndüren istek
    request: object


# Açma kapama ve mesaj XP ayarının şu anki değerini okur. Bilinmeyen anahtarda boş döner ve o işlem
# geri alınamaz sayılır.
# Çağıran: modül düzeyi.
# Kullandığı: cogs.hub.enabled.
def switch_read(bot, g, d):
    from cogs.hub import SWITCHES as MODULES
    from cogs.hub import enabled

    key, store = d.get("key"), bot.store
    if key == "message_xp":
        return int(store.get(g.id, key, 10))
    if key in MODULES:
        return enabled(store, g.id, key)
    if key == "emergency":
        return bool(store.get(g.id, key))
    return store.get(g.id, key, "1" if key == "stats" else "0") == "1" if key in SWITCHES else None


# İstekteki kurulum grubunu ve okuma bağlamını hazırlar. Kurulum için okuma ve karşılaştırma aynı
# başlangıcı kullanır.
# Çağıran: setup_read, compare.
# Kullandığı: services.setup_panel.Context.
def setup_parts(bot, g, d):
    from services.setup_panel import GROUPS, Context

    return GROUPS.get(d.get("group") if isinstance(d.get("group"), str) else ""), Context(bot, g)


# Kurulum formunun değerlerini ya da liste kayıtlarını okur. Kaydetme öncesi ve sonrası çağrılıp
# fark bulunur.
# Çağıran: modül düzeyi.
# Kullandığı: setup_parts.
def setup_read(bot, g, d):
    group, c = setup_parts(bot, g, d)
    if not group:
        return None
    if d.get("op") == "save":
        return group.values(c) if group.values else None
    if d.get("op") == "add" and isinstance(d.get("name"), str) and d["name"] in group.items:
        rows = {row[0]: " · ".join(row[1:3]) for row in group.items[d["name"]].rows(c)}
        return {d["id"]: rows.get(d["id"])} if "id" in d else rows
    return None


# Kurulum değişikliğini tersine çevirecek isteği üretir. Eklenen kaydı kaldırma isteğine çevirir,
# kesin bilinemeyen durumda boş döner.
# Çağıran: modül düzeyi.
def setup_request(d, before, after):
    if d["op"] == "save":
        return {"values": before}
    # Eklenen kayıt kaldırılır. Var olan bir kaydın üzerine yazıldıysa eskisi bilinemez.
    new = after.keys() - before.keys()
    if len(new) != 1 or any(after.get(key) != value for key, value in before.items()):
        return None
    return {"op": "remove", "id": next(iter(new))}


# Karşılama mesajının ayarını ve özel arka planını birlikte okur. Mesaj türü geçersizse geçmişe
# değer yazılmaz.
# Çağıran: modül düzeyi.
# Kullandığı: services.welcome_center.settings.
def arrival_read(bot, g, d):
    from services import welcome_center as wc

    kind = d.get("kind")
    if not isinstance(kind, str) or kind not in wc.LABELS:
        return None
    background = bot.store.get(g.id, "bg:" + kind) or ""
    return {**wc.settings(bot.store, g.id, kind), "background": background}


# Karşılama ayarını eski haline getirecek isteği kurar. Arka plan değişmediyse büyük görseli isteğe
# eklemez.
# Çağıran: modül düzeyi.
def arrival_request(d, before, after):
    item = {key: value for key, value in before.items() if key != "background"}
    same = before["background"] == after["background"]
    return {"item": item} | ({} if same else {"background": before["background"]})


# Koruma, uyarı, yıldız panosu ve hazır cevap ayarlarını istekle aynı alan adlarıyla okur. Böylece
# eski değer doğrudan geri gönderilebilir.
# Çağıran: modül düzeyi.
# Kullandığı: services.warnings.steps, services.warnings.valid_days, services.banter.settings.
def systems_read(bot, g, d):
    from services import (
        auto_colors,
        banter,
        club,
        color_access,
        member_colors,
        role_links,
        role_looks,
        warnings,
    )

    store, gid, op = bot.store, g.id, d.get("op")
    if op == "strip":
        return {"active": store.get(gid, "auto_strip") == "1"}
    if op == "raid":
        rule = json.loads(store.get(gid, "raid", "null"))
        if not rule:
            return {"active": False}
        return {
            "active": True,
            "count": rule[0],
            "seconds": rule[1],
            "emergency": bool(rule[2]),
            "timeout": int(store.get(gid, "raid_timeout", 0)),
        }
    if op == "warnStep":
        return {"penalty": warnings.steps(store, gid).get(d.get("count"), 0)}
    if op == "warnDays":
        return {"days": warnings.valid_days(store, gid)}
    if op == "star":
        star = json.loads(store.get(gid, "starboard", "null"))
        if not star:
            return {"active": False}
        return {"active": True, "channel": str(star[0]), "stars": star[1]}
    if op == "transcript":
        return {"active": store.get(gid, "ticket_transcript") != "0"}
    if op == "clubLink":
        # Geri alma yalnızca bağlantıyı döndürür, üyelerin rollerine dokunmaz.
        return {"links": role_links.links(store, g), "move": False}
    if op == "clubStyle":
        code = d.get("code")
        role = club.role_for(store, g, code) if isinstance(code, str) else None
        if not role:
            return None
        main, second = role_looks.hexes(role)
        return {"main": main, "second": second, "hoist": role.hoist}
    if op == "clubTheme":
        return {"looks": role_looks.looks(store, g)}
    if op == "roleColors":
        return {"colors": role_looks.every(store, g)}
    if op == "autoColors":
        return {
            "colors": role_looks.every(store, g),
            **role_looks.level_settings(store, gid),
            "follow": auto_colors.following(store, gid),
        }
    if op == "colorAccess":
        rule = color_access.access(store, gid)
        return {"active": bool(rule), **(rule or {})}
    if op == "levelColors":
        return role_looks.level_settings(store, gid)
    if op == "paletteLock":
        name = d.get("name")
        rules = member_colors.locks(store, gid)
        rule, need = rules.get(name, ["open", 0]) if isinstance(name, str) else ["open", 0]
        return {"rule": rule, "level": need}
    if op == "banter":
        cfg = banter.settings(store, gid)
        return {"active": cfg["enabled"], **{k: cfg[k] for k in ("level", "channels", "replies")}}
    return None


# Seçilen otomasyon olayının kuralını ve açık olup olmadığını okur. Kural yoksa kapalı kabul
# edilir.
# Çağıran: modül düzeyi.
# Kullandığı: services.workflows.rules.
def flow_read(bot, g, d):
    from services.workflows import rules

    key = d.get("event")
    rule = rules(bot.store, g.id).get(key) if isinstance(key, str) else None
    return {"active": bool(rule), **(rule or {})}


# Eski kuralı yeni kuralın üstüne koyarak tam bir istek üretir. Kaydetme yolu eksik alanı
# reddettiği için birleştirme gerekir.
# Çağıran: modül düzeyi.
def flow_request(d, before, after):
    # Kapatma isteği de geçerli bir kural bekler. Eski kural yoksa yenisinin değerleri gider.
    return {**after, **before}


# İşletme tercihlerinin dördünü birlikte okur. Tek formda değişen değerler tek geri alma satırında
# tutulur.
# Çağıran: modül düzeyi.
# Kullandığı: core.shortcuts.settings.
def options_read(bot, g, d):
    from services.operations import settings

    return settings(bot.store, g.id)


# Bot durumunun ekranlarını ve dönüşüm ayarını okur. Geri alma aynı yapıyı durum kaydetme işlemine
# verir.
# Çağıran: modül düzeyi.
# Kullandığı: services.site_look.load.
def presence_read(bot, g, d):
    from services.presence import load

    return load(bot.store, bot.allowed)


# Metin komutu ve kısayol ayarını okur. Değişiklik karşılaştırması ve geri alma için kullanılır.
# Çağıran: modül düzeyi.
# Kullandığı: core.shortcuts.settings.
def shortcut_read(bot, g, d):
    from core.shortcuts import settings

    return settings(bot.store, g.id)


# Site görünümünün kayıtlı halini okur. Eski renk ve yazılar geri alma isteğine buradan geçer.
# Çağıran: modül düzeyi.
# Kullandığı: services.site_look.load.
def site_read(bot, g, d):
    from services.site_look import load

    return load(bot.store, g.id)


# Kayıtsız rolünün otomatik verilip verilmediğini okur. Saklanan rol kimliğini sade açık veya
# kapalı değerine çevirir.
# Çağıran: modül düzeyi.
def guest_read(bot, g, d):
    return bot.store.get(g.id, "registration_guest", "0") != "0"


AREAS = {
    "set": Area(lambda d: {d.get("key")}, switch_read, lambda d, old, new: {"value": old}),
    "setupSave": Area(lambda d: {"Kurulum"}, setup_read, setup_request),
    "arrivalSave": Area(lambda d: {"arrival"}, arrival_read, arrival_request),
    "opsSave": Area(
        lambda d: {"casino_cap", "log_days", "tone", "security_dm"},
        options_read,
        lambda d, old, new: {"options": old},
    ),
    "siteSave": Area(
        lambda d: {"Site"}, site_read, lambda d, old, new: {"op": "save", "look": old}
    ),
    "presenceSave": Area(
        lambda d: {"presence"}, presence_read, lambda d, old, new: {"config": old}
    ),
    "shortcutsSave": Area(
        lambda d: {"shortcuts"}, shortcut_read, lambda d, old, new: {"config": old}
    ),
    "systemsSave": Area(lambda d: {"systems"}, systems_read, lambda d, old, new: old),
    "flowSave": Area(lambda d: {"flows"}, flow_read, flow_request),
    "guestAuto": Area(
        lambda d: {"registration_guest"}, guest_read, lambda d, old, new: {"active": old}
    ),
}
# İsteğin hangi ayarı değiştirdiğini belirleyen alanlar. Değerler ayrıca saklanır.
SELECT = ("action", "key", "group", "op", "name", "kind", "event", "count", "code")
# Kendi geçmiş satırını yazmayan kayıtların başlığı
NOTES = {"arrivalSave": "arrival", "shortcutsSave": "shortcuts", "flowSave": "flows"}


# Geçmiş tablosunda eksik olan geri alma sütunlarını ekler. Eski kurulumun satırları korunur.
# Çağıran: database.modules.install.
def install(db):
    """Eski kurulumdaki tabloya geri alma sütunlarını ekle."""
    found = {row[1] for row in db.execute("PRAGMA table_info(panel_history)")}
    for name, kind in (
        ("undo", "TEXT"),
        ("changes", "TEXT"),
        ("origin", "INTEGER"),
        ("undone", "INTEGER"),
    ):
        if name not in found:
            db.execute(f"ALTER TABLE panel_history ADD COLUMN {name} {kind}")


# Yeni panel işlemini geçmişe yazar ve KEEP sınırını aşan eski satırları atar. Kendi kaydını
# oluşturan bütün bölümler bunu kullanır.
# Çağıran: cogs.dashboard.Dashboard.remember, track.
def add(db, gid, actor, name, value):
    """Geçmişe satır ekle ve en eski kayıtları temizle."""
    with db:
        ident = db.execute(
            "INSERT INTO panel_history(guild,actor,setting,value) VALUES(?,?,?,?)",
            (gid, actor, name, value),
        ).lastrowid
        db.execute(
            "DELETE FROM panel_history WHERE guild=? AND id NOT IN (SELECT id FROM panel_history WHERE guild=? ORDER BY id DESC LIMIT ?)",
            (gid, gid, KEEP),
        )
    return ident


# Ayarın sıralı JSON özetini üretir. prepare, ayarın o zamandan beri değişip değişmediğini bununla
# anlar.
# Çağıran: track, prepare.
def fingerprint(state):
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


# İsteğe uygun Area tanımını bulup okuma işlevini çalıştırır. Geri alma desteği olmayan işlemde boş
# döner.
# Çağıran: cogs.dashboard.Dashboard.tracked, track, prepare.
def read(bot, g, data):
    """İsteğin değiştireceği ayarın şu anki hali."""
    area = AREAS.get(data.get("action"))
    return area.read(bot, g, data) if area else None


# Sunucunun son geçmiş numarasını verir. track, kaydetme sırasında eklenen satırları bu sınırdan
# sonrasına bakarak bulur.
# Çağıran: cogs.dashboard.Dashboard.tracked.
def last(db, gid):
    return db.execute(
        "SELECT coalesce(max(id),0) FROM panel_history WHERE guild=?", (gid,)
    ).fetchone()[0]


# Kaydetmeden önceki ve sonraki değeri karşılaştırıp geçmişe fark ile geri alma isteğini ekler.
# Yalnızca son UNDO kayıt geri alınabilir tutulur.
# Çağıran: cogs.dashboard.Dashboard.tracked.
# Kullandığı: read, compare, add, summary, fingerprint.
def track(bot, g, actor, data, before, since, origin=None):
    """Kayıt başarılıysa eski değeri, yapılan işlemin geçmiş satırına bağla."""
    after = read(bot, g, data)
    if before is None or after is None or before == after:
        if origin:
            # Eklenen kaydın kaldırılması yeniden geri alınamaz ama eski satır işaretlenir.
            with bot.store.db as db:
                db.execute("UPDATE panel_history SET undone=1,undo=NULL WHERE id=?", (origin,))
                db.execute(
                    "UPDATE panel_history SET origin=? WHERE guild=? AND actor=? AND id>?",
                    (origin, g.id, actor, since),
                )
        return
    db, area, action = bot.store.db, AREAS[data["action"]], data["action"]
    names = tuple(area.names(data))
    rows = [
        ident
        for (ident,) in db.execute(
            f"SELECT id FROM panel_history WHERE guild=? AND actor=? AND id>? AND setting IN ({','.join('?' * len(names))}) ORDER BY id",
            (g.id, actor, since, *names),
        )
    ]
    changes = compare(bot, g, data, before, after)
    if not rows:
        rows = [add(db, g.id, actor, NOTES.get(action, names[0]), summary(g, data, changes))]
    request = area.request(data, before, after)
    undo = None
    if request is not None:
        source = {k: data[k] for k in SELECT if type(data.get(k)) in (str, int)}
        state = after
        if action == "setupSave" and request.get("op") == "remove":
            source["id"], state = request["id"], {request["id"]: after[request["id"]]}
        undo = json.dumps(
            {"source": source, "after": fingerprint(state), "request": source | request},
            ensure_ascii=False,
        )
    with db:
        if len(rows) > 1:
            # Tek formda birden fazla tercih değiştiyse geri alma da tek satırdan yapılır.
            db.executemany("DELETE FROM panel_history WHERE id=?", [(n,) for n in rows[:-1]])
            db.execute(
                "UPDATE panel_history SET setting='options',value=? WHERE id=?",
                (f"{len(rows)} tercih değişti", rows[-1]),
            )
        db.execute(
            "UPDATE panel_history SET undo=?,changes=?,origin=? WHERE id=?",
            (undo, json.dumps(changes, ensure_ascii=False), origin, rows[-1]),
        )
        if origin:
            db.execute("UPDATE panel_history SET undone=1,undo=NULL WHERE id=?", (origin,))
        db.execute(
            """UPDATE panel_history SET undo=NULL WHERE guild=? AND undo IS NOT NULL AND id NOT IN
            (SELECT id FROM panel_history WHERE guild=? AND undo IS NOT NULL ORDER BY id DESC LIMIT ?)""",
            (g.id, g.id, UNDO),
        )


# Geri al düğmesinin saklanan isteğini verir. Ayar arada değiştiyse yeni değerin üzerine yazmamak
# için işlemi reddeder.
# Çağıran: cogs.dashboard.Dashboard.tracked.
# Kullandığı: database.store.Denied, fingerprint, read.
def prepare(bot, g, ident):
    """Geri alınacak kaydın isteğini hazırla. Ayar sonradan değiştiyse reddet."""
    row = (
        bot.store.db.execute(
            "SELECT undo FROM panel_history WHERE guild=? AND id=?", (g.id, ident)
        ).fetchone()
        if type(ident) is int and 0 < ident < 2**53
        else None
    )
    if not row or not row[0]:
        raise Denied("Bu işlem geri alınamaz. Sayfayı yenile.")
    saved = json.loads(row[0])
    if fingerprint(read(bot, g, saved["source"])) != saved["after"]:
        raise Denied("Bu ayar daha sonra yeniden değişti. Önce en yeni değişikliği geri al.")
    return saved["request"]


# Okunur eski ve yeni değerler


# Metindeki satır ve boşlukları sadeleştirip kısaltır. Uzun mesajlar geçmiş ekranını taşırmaz.
# Çağıran: show, compare.
def cut(text):
    text = " ".join(str(text).split())
    return text if len(text) <= LONGEST else text[: LONGEST - 1] + "…"


# Kimlik, liste, açık kapalı ve metin değerlerini okunur yapar. Kurucu geçmişte kanal numarası
# yerine kanal adını görür.
# Çağıran: compare, site_rows, overview.
# Kullandığı: cut.
def show(g, value, kind=""):
    """Kayıtlı değeri kurucunun okuyacağı metne çevir."""
    if value in (None, "", [], {}):
        return BLANK
    if isinstance(value, bool):
        return "Açık" if value else "Kapalı"
    if isinstance(value, dict):
        if "text" in value:
            return cut(value["text"])
        return cut(" · ".join(f"{k}: {show(g, v)}" for k, v in value.items()))
    if isinstance(value, list | tuple):
        return cut(", ".join(show(g, v) for v in value))
    if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) > 15:
        kind = kind or "id"
    if kind and str(value).isdecimal():
        for find, mark in ((g.get_channel, "#"), (g.get_role, "@")):
            if found := find(int(value)):
                return mark + found.name
        return "Silinmiş kayıt"
    return cut(value)


# İki ayar sözlüğü arasında yalnızca değişen alanları bulur ve Türkçe adlarıyla yazar. Bölümün form
# tanımı varsa etiketi oradan alır.
# Çağıran: track.
# Kullandığı: title, show, setup_parts, cut, services.setup_panel.resolve ve 1 yer daha.
def compare(bot, g, data, before, after):
    """Değişen alanları [ad, eski, yeni] satırlarına ayır."""
    if not isinstance(before, dict):
        return [[title(data), show(g, before), show(g, after)]]
    fields = {}
    if data["action"] == "setupSave":
        from services.setup_panel import resolve

        group, c = setup_parts(bot, g, data)
        if data["op"] == "add":
            return [
                [group.items[data["name"]].title, cut(before.get(k) or BLANK), cut(v)]
                for k, v in after.items()
                if before.get(k) != v
            ]
        fields = {f.key: f for f in resolve(group.fields, c)}
    if data["action"] == "opsSave":
        fields = dict.fromkeys(before)
    rows = []
    for key in dict.fromkeys([*before, *after]):
        old, new = before.get(key), after.get(key)
        if old == new:
            continue
        if key == "links" and data["action"] == "systemsSave":
            from services.club import NAMES

            names = {str(r.id): r.name for r in g.roles}
            rows += [
                [NAMES[code], *(show(g, names.get(side.get(code), "")) for side in (old, new))]
                for code in new
                if old.get(code) != new[code]
            ]
            continue
        if key in ("looks", "colors") and data["action"] == "systemsSave":
            from services.club import label as club_label

            rows += [
                [
                    club_label(bot.store, g, code)
                    if key == "looks"
                    else getattr(g.get_role(int(code)), "name", code),
                    *(show(g, [c for c in side.get(code, []) if c]) for side in (old, new)),
                ]
                for code in new
                if old.get(code) != new[code]
            ]
            continue
        found = fields.get(key)
        label = found.label if found else TITLES.get(key) if key in fields else WORDS.get(key, key)
        if data["action"] == "siteSave" and isinstance(old, dict) and isinstance(new, dict):
            rows += site_rows(g, key, label, old, new)
        elif key == "background":
            rows.append([label, "Özel görsel" if old else "Tema", "Özel görsel" if new else "Tema"])
        elif found and found.options:
            names = dict(found.options)
            rows.append([label, show(g, names.get(old, old)), show(g, names.get(new, new))])
        else:
            kind = getattr(found, "kind", "")
            kind = kind if kind not in ("int", "text", "area", "bool", "choice") else ""
            kind = "id" if key in ("channel", "channels") and not kind else kind
            old, new = (
                [show(g, v, "id") for v in value] if kind and isinstance(value, list) else value
                for value in (old, new)
            )
            rows.append([label, show(g, old, kind), show(g, new, kind)])
    return rows[:40]


# Site renk ve yazı sözlüklerinin içindeki farkları ayrı satırlara böler. Kurucu hangi yazının
# değiştiğini tek tek görür.
# Çağıran: compare.
# Kullandığı: show.
def site_rows(g, key, label, old, new):
    from services.site_look import COLORS, FIELDS

    names = COLORS if key == "colors" else {k: row[0] for k, row in FIELDS.items()}
    return [
        [f"{label} · {names.get(k, k)}", show(g, old.get(k)), show(g, new.get(k))]
        for k in dict.fromkeys([*old, *new])
        if old.get(k) != new.get(k)
    ]


# İstekten geçmiş satırının okunur başlığını bulur. Modül adları için cogs.hub tablosuna bakar.
# Çağıran: compare.
def title(data):
    from cogs.hub import MODULES

    key = data.get("key") or data["action"]
    return TITLES.get(key) or (MODULES[key][1] if key in MODULES else key)


# Kaydın kısa açıklamasını bölüm adı ve değişen alanlardan üretir. Kendi özetini yazmayan üç işlem
# bunu kullanır.
# Çağıran: track.
def summary(g, data, changes):
    """Kendi özetini yazmayan bölümler için kısa açıklama."""
    from services import welcome_center as wc
    from services.workflows import EVENTS

    head = {
        "arrivalSave": lambda: wc.LABELS[data["kind"]],
        "flowSave": lambda: EVENTS[data["event"]][0],
    }.get(data["action"], str)()
    fields = ", ".join(row[0] for row in changes[:4]) + (" …" if len(changes) > 4 else "")
    return " · ".join(part for part in (head, fields) if part)[:LONGEST]


# Geçmiş satırlarını kişi adı, süzgeç ve değişikliklerle birlikte panele hazırlar. Geri alma
# isteğinin içeriğini tarayıcıya göndermez, yalnızca mümkün olduğunu bildirir.
# Çağıran: cogs.dashboard.Dashboard.manage, cogs.dashboard.Dashboard.tracked.
# Kullandığı: show.
def overview(bot, g):
    """Geçmiş sayfasının satırları ve süzgeç adları."""
    from cogs.hub import MODULES

    result = []
    for ident, ts, actor, name, value, undo, changes, origin, undone in bot.store.db.execute(
        "SELECT id,created,actor,setting,value,undo IS NOT NULL,changes,origin,undone FROM panel_history WHERE guild=? ORDER BY id DESC LIMIT ?",
        (g.id, KEEP),
    ):
        scope = next((key for key, (_, names) in SCOPES.items() if name in names), "settings")
        label = TITLES.get(name) or (MODULES[name][1] if name in MODULES else name)
        if name in SWITCHES or name in MODULES:
            value = "Açık" if str(value) == "1" else "Kapalı"
        elif name.startswith("log:"):
            from core.audit import ROUTES

            label = "Log hedefi · " + ROUTES.get(name[4:], ("", name[4:]))[1]
            value = show(g, str(value), "id")
        elif name == "registration_guest":
            value = "Kapalı" if str(value) == "0" else "Açık"
        elif name == "security_dm":
            value = "Log ve kurucuya DM" if str(value) == "1" else "Sadece log"
        member = g.get_member(actor)
        result.append(
            {
                "id": ident,
                "at": ts,
                "who": member.display_name if member else str(actor),
                "scope": scope,
                "title": label,
                "value": str(value),
                "changes": json.loads(changes) if changes else [],
                "undo": bool(undo),
                "undone": bool(undone),
                "back": bool(origin),
            }
        )
    scopes = [[key, name] for key, (name, _) in SCOPES.items()] + [["settings", "Ayarlar"]]
    return {"rows": result, "scopes": scopes, "keep": KEEP, "undo": UNDO}
