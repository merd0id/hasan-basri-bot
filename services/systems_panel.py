"""Web panelindeki koruma, uyarı, market, turnuva, yayın ve yıldız panosu ayarları."""

import json

from core.audit import destination
from database.store import Denied
from services import (
    auto_colors,
    banter,
    club,
    color_access,
    feeds,
    member_colors,
    role_links,
    role_looks,
    role_order,
    shop,
    warnings,
)
from services import tournament as cups


# Botun kart gönderebildiği metin kanallarını seçim listesine çevirir. İzni yetersiz kanal hiç
# gösterilmez.
# Çağıran: overview, channel_of, update.
def rooms(g):
    """Botun mesaj ve bağlantı gönderebildiği metin kanalları."""
    result = []
    for channel in g.text_channels:
        perms = channel.permissions_for(g.me)
        if perms.view_channel and perms.send_messages and perms.embed_links:
            result.append([str(channel.id), channel.name])
    return result


# Markette satılması güvenli rolleri verir. Yetki taşıyan veya botun yönetemediği rol listeye
# girmez.
# Çağıran: overview.
# Kullandığı: cogs.automation.validate, database.store.Denied.
def sellable(bot, g):
    """Markette satılabilecek kozmetik roller."""
    from cogs.automation import validate

    result = []
    for role in reversed(g.roles):
        try:
            validate(bot.store, g, role)
        except Denied:
            continue
        result.append([str(role.id), role.name])
    return result


# Sistemler sayfasındaki bütün modüllerin güncel ayarını toplar. Turnuva yoksa sayfanın kalanı yine
# açılır.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: services.tournament.active, database.store.Denied, services.tournament.entries,
# services.tournament.waiting, services.warnings.label ve 8 yer daha.
def overview(bot, g):
    """Sayfadaki güncel ayarları derle. Kimlikler tarayıcı için metne çevrilir."""
    store = bot.store
    db, gid = store.db, g.id
    raid = json.loads(store.get(gid, "raid", "null"))
    star = json.loads(store.get(gid, "starboard", "null"))
    try:
        cup = cups.active(db, gid)
    except Denied:
        cup = None
    if cup:
        names = cups.entries(db, cup["id"])
        cup = {
            "title": cup["title"],
            "state": cup["state"],
            "count": len(names),
            "capacity": cup["capacity"],
            "matches": [
                [str(a), names.get(a, "?"), str(b), names.get(b, "?")]
                for a, b, _ in cups.waiting(cup)
            ],
            "players": [[str(uid), name] for uid, name in names.items()],
        }
    notify = store.get(gid, "club_role:notify")
    return {
        "strip": store.get(gid, "auto_strip") == "1",
        "club": [
            [k, club.label(store, g, k), bool(club.role_for(store, g, k)), k in club.SPECIAL]
            for k in club.NAMES
        ],
        "looks": role_looks.overview(store, g),
        "links": role_links.overview(store, g),
        "auto": auto_colors.overview(bot, g),
        "order": role_order.overview(bot, g),
        "access": color_access.overview(bot, g),
        "raid": raid and {"count": raid[0], "seconds": raid[1], "emergency": bool(raid[2])},
        "raidTimeout": int(store.get(gid, "raid_timeout", 0)),
        "steps": [[n, m, warnings.label(m)] for n, m in sorted(warnings.steps(store, gid).items())],
        "warnDays": warnings.valid_days(store, gid),
        "shop": [
            [p.id, p.name, p.price, shop.KINDS[p.kind][0], plain(p)] for p in shop.listing(db, gid)
        ],
        "cup": cup,
        "feeds": [
            [ident, platform, name, getattr(g.get_channel(cid), "name", "Silinmiş kanal")]
            for ident, platform, name, cid in db.execute(
                "SELECT id,platform,name,channel FROM feeds WHERE guild=? ORDER BY id", (gid,)
            )
        ],
        "star": star and [str(star[0]), star[1]],
        "transcript": store.get(gid, "ticket_transcript") != "0",
        "transcriptReady": bool(bot.intents.message_content and destination(bot, g, "support")[0]),
        "channels": rooms(g),
        "banter": banter.overview(bot, g, rooms(g)),
        "roles": sellable(bot, g),
        "mentions": [
            [str(r.id), r.name] for r in reversed(g.roles) if r.mentionable or str(r.id) == notify
        ],
    }


# Market ürününün açıklamasındaki Discord tarih etiketini normal tarihe çevirir. Web sayfası
# Discord biçimini göstermediği için gerekir.
# Çağıran: overview.
# Kullandığı: services.shop.describe.
def plain(p):
    """Ürün özetini Discord zaman etiketi olmadan yaz."""
    from datetime import datetime

    from services.ranking import LOCAL

    ends, p.ends = p.ends, None
    text = shop.describe(p)
    p.ends = ends
    if ends:
        text += f" · {datetime.fromtimestamp(ends, LOCAL):%d.%m.%Y %H:%M} kalkar"
    return text


# Sistem formundaki tam sayıyı sınırlarıyla doğrular. update içindeki bütün işlemler aynı hata
# metnini kullanır.
# Çağıran: update.
# Kullandığı: database.store.Denied.
def number(data, key, low, high):
    value = data.get(key)
    if type(value) is not int or not low <= value <= high:
        raise Denied(f"Alanları kontrol et: {low}–{high} arasında sayı gir.")
    return value


# Açma kapama değerinin gerçekten doğru veya yanlış olduğunu denetler. Metin olarak gelen değer
# yanlışlıkla açık sayılmaz.
# Çağıran: update.
# Kullandığı: database.store.Denied.
def flag(data, key):
    if type(data.get(key)) is not bool:
        raise Denied("Durum seç.")
    return data[key]


# Seçim kutusundan gelen Discord kimliğini güvenle sayıya çevirir. Beklenmeyen metni arama yapmadan
# reddeder.
# Çağıran: channel_of, update.
# Kullandığı: database.store.Denied.
def snowflake(data, key):
    value = data.get(key)
    if (
        not isinstance(value, str)
        or not value.isascii()
        or not value.isdecimal()
        or len(value) > 19
    ):
        raise Denied("Listeden bir seçim yap.")
    return int(value)


# Seçilen kanalın sunucuda bulunduğunu ve gönderime uygun olduğunu doğrular. Liste açıldıktan sonra
# izin değişmiş olabilir.
# Çağıran: update.
# Kullandığı: snowflake, rooms, database.store.Denied.
def channel_of(g, data):
    channel = g.get_channel(snowflake(data, "channel"))
    if not channel or str(channel.id) not in dict(rooms(g)):
        raise Denied("Botun mesaj ve bağlantı gönderebildiği bir kanal seç.")
    return channel


# Sistemler sayfasındaki tek işlemi doğrular ve ilgili servise uygular. Dönen metin panel
# geçmişinde özet olur.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: flag, database.store.Denied, number, services.warnings.configure,
# services.warnings.label ve 17 yer daha.
async def update(bot, g, data):
    """Tek bir ayarı doğrula ve uygula. İşlem geçmişine yazılacak özeti döndür."""
    from cogs.hub import enabled

    store, gid, op = bot.store, g.id, data.get("op")
    db = store.db
    if op == "publisherReview":
        from services import publishers

        return await publishers.review(
            store, g, snowflake(data, "uid"), data.get("ticket"), flag(data, "approve")
        )
    if op == "clubBind":
        fid = number(data, "id", 1, 2**53 - 1)
        row = db.execute(
            "SELECT platform,target FROM feeds WHERE guild=? AND id=?", (gid, fid)
        ).fetchone()
        if not row or row[0] not in ("kick", "twitch"):
            raise Denied("Twitch veya Kick takibi seç.")
        uid = snowflake(data, "uid") if data.get("uid") != "" else None
        if uid is not None:
            user = await g.fetch_member(uid)
            if not any(
                (r := club.role_for(store, g, k)) and user.get_role(r.id) for k in club.PUBLISHERS
            ):
                raise Denied("Önce yayıncı statüsü ver.")
        store.put(gid, f"club_bind:{row[0]}:{row[1]}", uid)
        return f"{row[1]} • Yayıncı {uid or 'bağlantısı kaldırıldı'}"
    if op == "autoColors":
        # Geri alma, seçim yerine önceki renkleri ve ayarları gönderir.
        if "colors" in data:
            return await auto_colors.restore(bot, g, data)
        return await auto_colors.apply(
            bot, g, data.get("picks"), flag(data, "open"), flag(data, "follow")
        )
    if op == "colorAccess":
        if not flag(data, "active"):
            return await color_access.configure(bot, g, False)
        return await color_access.configure(
            bot, g, True, flag(data, "staff"), flag(data, "boost"), data.get("need")
        )
    if op == "clubLink":
        count, given = await role_links.link(store, g, data.get("links"), flag(data, "move"))
        return f"Rol eşleştirme • {count} statü" + (f" • {given} üyeye verildi" if given else "")
    if op == "clubStyle":
        code, main, second = (data.get(k) for k in ("code", "main", "second"))
        if not isinstance(code, str):
            raise Denied("Listeden bir rol seç.")
        hoist = flag(data, "hoist")
        await role_looks.style(store, g, code, main, hoist, second)
        tone = " → ".join(c for c in (main, second) if c) or "renksiz"
        return f"{club.label(store, g, code)} • {tone}" + (" • ayrı gösterilir" if hoist else "")
    if op == "clubTheme":
        # Geri alma, tema adı yerine rollerin önceki renklerini gönderir.
        if "looks" in data:
            return f"Önceki renkler • {await role_looks.apply(store, g, data['looks'])} rol"
        looks = role_looks.themed(g, data.get("theme"), flag(data, "blend"))
        name = role_looks.THEMES[data["theme"]][0] + " teması"
        return f"{name} • {await role_looks.apply(store, g, looks, name)} rol"
    if op == "roleColors":
        return f"Rol renkleri • {await role_looks.recolor(store, g, data.get('colors'))} rol"
    if op == "levelColors":
        active, levels = flag(data, "active"), data.get("levels")
        await role_looks.set_levels(bot, g, active, levels)
        return "Seviye renkleri " + (
            "açık • " + " / ".join("–" if n is None else str(n) for n in levels)
            if active
            else "kapalı"
        )
    if op == "paletteLock":
        name, rule = data.get("name"), data.get("rule")
        member_colors.set_lock(store, gid, name, rule, data.get("level"))
        text = {"open": "herkese açık", "boost": "takviye yapanlara özel"}
        return f"{name} • " + text.get(rule, f"seviye {data.get('level')}")
    if op == "roleOrder":
        await role_order.arrange(bot, g, data.get("stamp"))
        return "Rol sırası düzenlendi"
    if op == "clubHub":
        await club.hub(store, g)
        return "Yayın Merkezi hazır"
    if op in ("clubCreate", "clubGrant", "clubRemove"):
        code = data.get("code")
        if not isinstance(code, str) or code not in club.NAMES:
            raise Denied("Listeden bir rol seç.")
        if op == "clubCreate":
            await club.create(store, g, code)
            return "Topluluk rolü açıldı • " + club.NAMES[code]
        uid = snowflake(data, "uid")
        days = number(data, "days", 0, 365)
        await club.change(store, g, uid, code, days, remove=op == "clubRemove")
        return f"{uid} • {club.label(store, g, code)} • " + (
            "kaldırıldı" if op == "clubRemove" else f"{days} gün" if days else "süresiz"
        )
    if op == "strip":
        on = flag(data, "active")
        if on and not (
            g.me.guild_permissions.manage_roles and g.me.guild_permissions.view_audit_log
        ):
            raise Denied("Bota Rolleri Yönet ve Denetim Kaydını Gör izinlerini ver.")
        store.put(gid, "auto_strip", int(on))
        return f"Limitte yetki alma {'açık' if on else 'kapalı'}"
    if op == "raid":
        if not flag(data, "active"):
            store.put(gid, "raid", None)
            store.put(gid, "raid_timeout", None)
            return "Toplu giriş varsayılana döndü"
        if not bot.intents.members:
            raise Denied("Önce üye olaylarını etkinleştir.")
        rule = [
            number(data, "count", 2, 100),
            number(data, "seconds", 5, 300),
            flag(data, "emergency"),
        ]
        minutes = number(data, "timeout", 0, 1440)
        store.put(gid, "raid", json.dumps(rule))
        store.put(gid, "raid_timeout", minutes or None)
        if guard := bot.get_cog("Guard"):
            guard.joins.pop(gid, None)
        return f"Toplu giriş {rule[1]} saniyede {rule[0]} katılım"
    if op == "warnStep":
        count, penalty = number(data, "count", 2, 20), data.get("penalty")
        warnings.configure(store, gid, count, penalty)
        return f"{count}. uyarı → {warnings.label(penalty) if penalty else 'kaldırıldı'}"
    if op == "warnDays":
        days = number(data, "days", 0, 365)
        store.put(gid, warnings.DAYS, days or None)
        return f"Uyarı geçerliliği {f'{days} gün' if days else 'süresiz'}"
    if op == "shopAdd":
        return "Market ürünü eklendi • " + await shop.add(store, g, data)
    if op == "shopRemove":
        return "Market ürünü kaldırıldı • " + shop.remove(db, gid, number(data, "id", 1, 2**53))
    if op == "feedAdd":
        channel = channel_of(g, data)
        role = g.get_role(snowflake(data, "role")) if data.get("role") else None
        if not isinstance(data.get("target"), str) or data.get("platform") not in (
            "twitch",
            "kick",
            "youtube",
        ):
            raise Denied("Platform ve hesap alanlarını doldur.")
        name = await feeds.follow(db, g, data["platform"], data["target"][:120], channel, role)
        return f"Yayın takibi • {name}"
    if op == "feedRemove":
        with db:
            row = db.execute(
                "DELETE FROM feeds WHERE guild=? AND id=? RETURNING name",
                (gid, number(data, "id", 1, 2**53)),
            ).fetchone()
        if not row:
            raise Denied("Bu takip zaten kaldırılmış.")
        return f"Yayın takibi kaldırıldı • {row[0]}"
    if op == "star":
        if not flag(data, "active"):
            store.put(gid, "starboard", None)
            return "Yıldız panosu kapalı"
        channel, stars = channel_of(g, data), number(data, "stars", 1, 50)
        store.put(gid, "starboard", json.dumps([channel.id, stars]))
        return f"Yıldız panosu • #{channel.name} • {stars} ⭐"
    if op == "banter":
        return banter.save(bot, g, data, rooms(g))
    if op == "transcript":
        on = flag(data, "active")
        store.put(gid, "ticket_transcript", None if on else "0")
        return f"Talep dökümü {'açık' if on else 'kapalı'}"
    if op not in ("cupCreate", "cupStart", "cupResult", "cupFix", "cupCancel"):
        raise Denied("Bilinmeyen işlem.")
    cog = bot.get_cog("Tournaments")
    if op == "cupCreate":
        title, prize = data.get("title"), number(data, "prize", 0, 100_000)
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 80:
            raise Denied("Başlık 1–80 karakter olmalı.")
        if prize and not enabled(store, gid, "games"):
            raise Denied("Basri Coin ödülü için oyun modülünü aç.")
        await cog.launch(
            channel_of(g, data),
            title.strip(),
            flag(data, "teams"),
            number(data, "capacity", 2, 32),
            prize,
            flag(data, "third"),
            flag(data, "rooms"),
        )
        return f"Turnuva oluşturuldu • {title.strip()}"
    cup, champion = cups.active(db, gid), None
    names = cups.entries(db, cup["id"])
    if op == "cupStart":
        cups.start(db, gid)
        text = "Kura çekildi"
    elif op == "cupCancel":
        cups.cancel(db, gid)
        text = "İptal edildi"
    else:
        uid = snowflake(data, "winner")
        name = names.get(uid, "?")
        if op == "cupFix":
            cups.correct(db, gid, uid, cups.mistake(cup, uid))
            text = f"Sonuç düzeltildi • {name}"
        else:
            champion = cups.result(db, gid, uid, cups.pending(cup["rounds"], uid, cup["third"]))
            text = f"{name} {'şampiyon' if champion else 'kazandı'}"
    await cog.sync(g, cup["id"], champion)
    return f"Turnuva • {cup['title']} • {text}"
