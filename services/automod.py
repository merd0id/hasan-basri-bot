"""Discord'un yerleşik filtreleri. Başka uygulamaların kuralları salt okunur."""

import discord

from database.store import Denied

Kind = discord.AutoModRuleTriggerType
RULES = {
    "invite": ("Discord davetleri", Kind.keyword),
    "words": ("Yasaklı kelimeler", Kind.keyword),
    "spam": ("Spam", Kind.spam),
    "mentions": ("Toplu etiket", Kind.mention_spam),
}
PREFIX = "Hasan Basri · "
INVITES = ["*discord.gg/*", "*discord.com/invite/*", "*discordapp.com/invite/*"]


# Panelden gelen ayarı Discord AutoMod tetikleyicisine çevirir. Etiket sınırı ve kelime listesi
# burada doğrulanır, böylece Discord'a geçersiz kural gitmez.
# Çağıran: create, panel.
# Kullandığı: database.store.Denied.
def trigger(key, data):
    kind = RULES[key][1]
    if key == "mentions":
        n = data.get("limit", 5)
        if type(n) is not int or not 1 <= n <= 50:
            raise Denied("Etiket sınırı 1 ile 50 arasında olmalı.")
        return discord.AutoModTrigger(type=kind, mention_limit=n)
    if key == "spam":
        return discord.AutoModTrigger(type=kind)
    words = INVITES
    if key == "words":
        raw = data.get("words")
        if not isinstance(raw, str):
            raise Denied("Kelime listesi gerekli.")
        words = list(dict.fromkeys(w.strip() for w in raw.splitlines() if w.strip()))
        if not 1 <= len(words) <= 100 or any(len(w) > 60 or "*" in w for w in words):
            raise Denied(
                "1–100 satır gir. Her satır en fazla 60 karakter olmalı ve yıldız içermemeli."
            )
    return discord.AutoModTrigger(type=kind, keyword_filter=words)


# Kural listesinde bu botun oluşturduğu eşleşen kuralı arar. Oluşturan, ad ve tür birlikte
# bakıldığı için başka uygulamanın kuralı değiştirilmez.
# Çağıran: cogs.automod.AutoModerator.refresh, cogs.automod.AutoModerator.on_automod_action, setup,
# panel.
def find(g, rules, key):
    title, kind = RULES[key]
    return next(
        (
            r
            for r in rules
            if r.creator_id == g.me.id and r.name == PREFIX + title and r.trigger.type == kind
        ),
        None,
    )


# Aynı türden kural sayısının Discord kotasına ulaşıp ulaşmadığını söyler. Yeni kural denemeden
# önce anlaşılır bir hata vermek için kullanılır.
# Çağıran: setup, panel.
def blocked(rules, key):
    kind = RULES[key][1]
    return sum(r.trigger.type == kind for r in rules) >= (6 if kind == Kind.keyword else 1)


# Panelde seçilen rol ve kanalları doğrulayıp AutoMod istisnalarına çevirir. Alan hiç
# gönderilmediyse boş döner ve var olan istisnalar korunur.
# Çağıran: create, panel.
# Kullandığı: database.store.Denied.
def exemptions(g, data):
    if "roles" not in data and "channels" not in data:
        return {}
    options = {}
    for field, cap, lookup in (("roles", 20, g.get_role), ("channels", 50, g.get_channel)):
        if field not in data:
            continue
        values = data[field]
        if not isinstance(values, list) or len(values) > cap:
            raise Denied(f"En fazla {cap} seçim yapabilirsin.")
        selected = []
        for value in values:
            if (
                not isinstance(value, str)
                or not value.isascii()
                or not value.isdecimal()
                or len(value) > 20
            ):
                raise Denied("Geçersiz istisna.")
            target = lookup(int(value))
            if not target or target.id == g.id or target in selected:
                raise Denied("Rol veya kanal değişti. Yenile.")
            selected.append(target)
        options["exempt_" + field] = selected
    return options


# Seçilen türde mesaj engelleyen yeni AutoMod kuralı oluşturur. İlk kurulum ve panel aynı ad ile
# ayarları kullansın diye ortaktır.
# Çağıran: setup, panel.
# Kullandığı: trigger, exemptions.
async def create(g, key, data):
    return await g.create_automod_rule(
        name=PREFIX + RULES[key][0],
        event_type=discord.AutoModRuleEventType.message_send,
        trigger=trigger(key, data),
        actions=[discord.AutoModRuleAction(type=discord.AutoModRuleActionType.block_message)],
        enabled=data["enabled"],
        reason="Hasan Basri AutoMod",
        **exemptions(g, data),
    )


# Sunucuda davet filtresi yoksa bir kez, kapalı durumda oluşturur. Yaptığını ayara yazar; kurucu
# kuralı silerse bot onu geri getirmez.
# Çağıran: core.bot.Bot.on_ready.
# Kullandığı: find, blocked, create.
async def setup(g, store):
    marker = "automod:initial"
    if store.get(g.id, marker) or not g.me.guild_permissions.manage_guild:
        return
    rules = await g.fetch_automod_rules()
    if not find(g, rules, "invite") and not blocked(rules, "invite"):
        await create(g, "invite", {"enabled": False})
    store.put(g.id, marker, "1")


# Kuralları listeler ve autoSave isteğinde seçilen kuralı oluşturur ya da günceller. Kimlik
# uyuşmazlığını reddederek sayfadaki eski bilgiyle değişiklik yapılmasını önler.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: database.store.Denied, find, blocked, create, exemptions ve 1 yer daha.
async def panel(g, data, owner):
    if not g.me.guild_permissions.manage_guild:
        raise Denied("Bota Sunucuyu Yönet izni ver ve yenile.")
    rules = await g.fetch_automod_rules()
    if data["action"] == "autoSave":
        key = data.get("key")
        enabled = data.get("enabled")
        if (
            not isinstance(key, str)
            or key not in RULES
            or type(enabled) is not bool
            or g.owner_id != owner
        ):
            raise Denied("Geçersiz kural veya yetki.")
        rule = find(g, rules, key)
        if data.get("id") != (str(rule.id) if rule else ""):
            raise Denied("Kural değişti. Sayfayı yenile.")
        if not rule:
            if blocked(rules, key):
                raise Denied("Discord kural kotası dolu.")
            rules.append(await create(g, key, data))
        else:
            opts = exemptions(g, data) if enabled else {}
            if enabled and key in ("words", "mentions"):
                opts["trigger"] = trigger(key, data)
            updated = await rule.edit(enabled=enabled, reason=f"Kurucu paneli · {owner}", **opts)
            rules[rules.index(rule)] = updated
    cards = []
    for key, (title, _) in RULES.items():
        rule = find(g, rules, key)
        cards.append(
            {
                "key": key,
                "title": title,
                "id": str(rule.id) if rule else "",
                "enabled": bool(rule and rule.enabled),
                "roles": [str(i) for i in getattr(rule, "exempt_role_ids", ())],
                "channels": [str(i) for i in getattr(rule, "exempt_channel_ids", ())],
                "full": not rule and blocked(rules, key),
                "words": "\n".join(rule.trigger.keyword_filter or [])
                if rule and key == "words"
                else "",
                "limit": rule.trigger.mention_limit if rule and key == "mentions" else 5,
            }
        )
    return cards


# Geçerli davet kodları için izin verilen bağlantı kalıplarını hesaplar. 100 kayıt sınırına uyar ve
# bota ait olanları ayrı döndürür ki sonradan yalnızca onlar silinsin.
# Çağıran: sync_invites.
def invite_patterns(codes, existing, managed):
    """Elle girilen istisnaları koru ve her kod için üç bağlantıyı birlikte ekle."""
    items = [s for s in existing if s not in managed]
    own = []
    for code in sorted(set(codes)):
        if not code or not all(c.isalnum() or c in "-_" for c in code):
            continue
        urls = [url.strip("*") + code for url in INVITES]
        missing = [s for s in urls if s not in items]
        if len(items) + len(missing) > 100 or any(len(s) > 60 for s in missing):
            continue
        items.extend(missing)
        own.extend(missing)
    return items, own


# Sunucunun kendi davetlerini davet filtresinin izin listesine işler. Böylece filtre açıkken üyeler
# kendi sunucularının bağlantısını paylaşabilir.
# Çağıran: cogs.automod.AutoModerator.refresh.
# Kullandığı: invite_patterns.
async def sync_invites(g, store, rule):
    import json

    if not rule or not rule.enabled:
        return
    codes = [
        i.code
        for i in await g.invites()
        if not i.expires_at or i.expires_at > discord.utils.utcnow()
    ]
    if g.vanity_url_code:
        codes.append(g.vanity_url_code)
    key = f"automod:own:{rule.id}"
    before = rule.trigger.allow_list
    managed = json.loads(store.get(g.id, key, "[]"))
    items, own = invite_patterns(codes, before, managed)
    if set(items) != set(before):
        t = rule.trigger
        await rule.edit(
            trigger=discord.AutoModTrigger(
                type=Kind.keyword,
                keyword_filter=t.keyword_filter,
                regex_patterns=t.regex_patterns,
                allow_list=items,
            ),
            reason="Sunucunun geçerli davetlerini eşitle",
        )
    if managed != own:
        store.put(g.id, key, json.dumps(own))
    return len(own)


# Son yedi günün AutoMod olaylarını, toplamlarını ve ayarlarını panele hazırlar. Saklama süresi
# geçmiş ya da görülmesi uygun olmayan mesaj metnini çıkarır.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: core.log_cache.permitted, core.audit.usable.
def summary(bot, g):
    from core.audit import usable
    from core.log_cache import permitted

    store = bot.store
    channel = g.get_channel(int(store.get(g.id, "automod:log", "0")))
    days = int(store.get(g.id, "log_days", "7"))
    rows = store.db.execute(
        """SELECT actor,source,kind,stamp,outcome,
        CASE WHEN stamp>unixepoch()-86400*? THEN body END, nsfw FROM hb_automod
        WHERE guild=? AND stamp>unixepoch()-604800 ORDER BY id DESC LIMIT 30""",
        (days, g.id),
    )
    recent = []
    for uid, cid, kind, stamp, result, body, nsfw in rows:
        if body and (
            not permitted(bot, g, cid) or (nsfw and store.get(g.id, "log_preview_nsfw") != "1")
        ):
            body = None
        member = g.get_member(uid)
        source = g.get_channel_or_thread(cid)
        recent.append(
            [
                stamp,
                RULES[kind][0],
                member.display_name if member else str(uid),
                source.name if source else str(cid),
                result,
                body,
            ]
        )
    totals = store.db.execute(
        """SELECT count(*),count(distinct actor),coalesce(sum(stamp>unixepoch()-86400),0) FROM hb_automod WHERE guild=? AND stamp>unixepoch()-604800""",
        (g.id,),
    ).fetchone()
    return {
        "roles": [[str(r.id), r.name] for r in g.roles if r.id != g.id],
        "channels": [[str(c.id), c.name] for c in g.channels],
        "minutes": int(store.get(g.id, "automod:minutes", "5")),
        "log": channel.name if usable(channel, g, store) else None,
        "recent": recent,
        "totals": totals,
        "sync": store.get(g.id, "automod:sync", "Davetler kontrol ediliyor"),
    }
