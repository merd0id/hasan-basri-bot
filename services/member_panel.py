"""Web panelinde üye arama, üye kartı ve üyeye uygulanan işlemler."""

import time

import discord

from core.audit import audit_event
from core.panel_actor import PanelInteraction, plain
from core.permissions import staff_level
from core.suggest import ACTIONS, common_reasons
from database.logbook import fold
from database.release import credit, record
from database.store import Denied
from services import club, member_facts, member_record, warnings
from services.member_colors import PALETTE, custom_colors
from services.moderation import ACTION_LABELS, STATUS_LABELS
from services.panel_fields import Field, parse, snowflake
from services.ranking import Score, level, level_progress, today

LIMIT = 60
PAGES = 200
WEEK = 7 * 86400
REASON = Field("reason", "Sebep", "text", 1, 180, required=True)
FILTERS = (
    "all",
    "online",
    "offline",
    "timeout",
    "voice",
    "new",
    "guest",
    "nocard",
    "staff",
    "banned",
)
SORTS = ("new", "old", "name", "account")
DECISIONS = ("doğrula", "iptal", "itirazı-reddet")


# Kurucunun panelden yazdığı metni sunucu adıyla kart yapar. Gönderim ve önizleme aynı işlevi
# kullandığı için üyeye giden mesaj panelde görülenle aynıdır.
# Çağıran: act, services.previews.direct.
def direct_card(g, body):
    """Panelden üyeye giden özel mesaj kartı."""
    return discord.Embed(title=f"📩  {g.name}", description=body)


# Discord tarihini saniye cinsinden sayıya çevirir. Tarih yoksa boş bırakır, tarayıcı da o alanı
# göstermez.
# Çağıran: limited, brief, search, card.
def stamp(value):
    return int(value.timestamp()) if value else None


# Üyenin profil resmini 128 piksellik adrese çevirir. Uzun listelerde sayfanın gereksiz büyük resim
# indirmesini önler.
# Çağıran: cogs.dashboard.Dashboard.access_view, services.live_panel.applications,
# services.live_panel.tickets, services.live_panel.channels ve 11 yer daha.
def avatar(user):
    """Tarayıcının indireceği küçük profil görselinin adresi."""
    image = getattr(user, "display_avatar", None)
    if not image:
        return ""
    return str(image.replace(size=128, static_format="png").url)


# Kimlikten görünen adı bulur. Ayrılan üyede kimliği, hiç değer yoksa çizgi yazar.
# Çağıran: cogs.dashboard.Dashboard.access_view, cogs.dashboard.Dashboard.manage,
# cogs.dashboard.Dashboard.staff, services.live_panel.applications ve 9 yer daha.
def name_of(g, uid):
    member = g.get_member(uid) if uid else None
    return member.display_name if member else str(uid or "—")


# Susturmanın hâlâ geçerli olup olmadığına bakar. Discord süresi geçmiş tarihi de döndürebildiği
# için şimdiki zamanla karşılaştırır.
# Çağıran: brief, search, card.
# Kullandığı: stamp.
def limited(member):
    """Kısıtlama sürüyorsa bitiş zamanını döndür."""
    until = getattr(member, "timed_out_until", None)
    return stamp(until) if until and until > discord.utils.utcnow() else None


# Üye nesnesinden listede gereken az sayıda alanı alır. search her sonucu bu biçimde tarayıcıya
# yollar.
# Çağıran: search.
# Kullandığı: avatar, stamp, limited.
def brief(member, state=None):
    """Liste satırında gösterilecek üye özeti. state bilinmiyorsa durum noktası çizilmez."""
    voice = getattr(member, "voice", None)
    return {
        "id": str(member.id),
        "name": member.display_name,
        "username": member.name,
        "avatar": avatar(member),
        "joined": stamp(member.joined_at),
        "timeout": limited(member),
        "voice": voice.channel.name if voice and voice.channel else "",
        "bot": member.bot,
        "state": state,
    }


# Üyeleri istenen sıraya koyar. Arama varken adı aramayla başlayan öne geçer, böylece tam eşleşen
# kişi sayfalar arasında kaybolmaz.
# Çağıran: search.
# Kullandığı: stamp, database.logbook.fold.
def ordered(found, sort, query):
    """Üye listesini seçilen ölçüte göre sırala."""
    keys = {
        "new": lambda m: -(stamp(m.joined_at) or 0),
        "old": lambda m: stamp(m.joined_at) or 2**40,
        "name": lambda m: fold(m.display_name),
        "account": lambda m: -(stamp(m.created_at) or 0),
    }
    return sorted(
        found,
        key=lambda m: (
            not (query and m.display_name.casefold().startswith(query)),
            keys[sort](m),
            m.id,
        ),
    )


# Metni, süzgeci ve rolü birlikte uygular, sonucu LIMIT kişilik sayfalara böler. Yasaklıları
# Discord'dan, diğerlerini bellekteki üye listesinden arar.
# Çağıran: cogs.dashboard.Dashboard.manage, services.staff_panel.members.
# Kullandığı: database.store.Denied, avatar, services.live_status.known,
# services.live_status.state, limited ve 3 yer daha.
async def search(bot, g, data):
    """Üyeleri ada, kimliğe ve duruma göre bul."""
    query, kind = data.get("q", ""), data.get("filter", "all")
    sort, page, role = data.get("sort", "new"), data.get("page", 0), data.get("role")
    if (
        not isinstance(query, str)
        or len(query) > 64
        or kind not in FILTERS
        or sort not in SORTS
        or type(page) is not int
        or not 0 <= page <= PAGES
    ):
        raise Denied("Aramayı kontrol et.")
    part = slice(page * LIMIT, (page + 1) * LIMIT)
    query = query.strip().casefold().lstrip("@")
    if kind == "banned":
        rows = [
            {
                "id": str(entry.user.id),
                "name": getattr(entry.user, "global_name", None) or entry.user.name,
                "username": entry.user.name,
                "avatar": avatar(entry.user),
                "banned": entry.reason or "Gerekçe yazılmamış",
            }
            async for entry in g.bans(limit=1000)
            if query in f"{entry.user.name} {entry.user.id}".casefold()
        ]
        return {"rows": rows[part], "total": len(rows)}
    role = parse(g, Field("role", "Rol", "role"), role)
    from services import live_status

    visible = live_status.known(bot, g)
    if kind in ("online", "offline") and not visible:
        raise Denied("Çevrimiçi bilgisi için durum izni gerekir. Adımlar Canlı durum sayfasında.")
    roles = bot.store.roles(g.id)
    now = time.time()
    filled = {
        uid
        for (uid,) in bot.store.db.execute(
            "SELECT user FROM member_facts WHERE guild=? AND (age IS NOT NULL OR gender IS NOT NULL)",
            (g.id,),
        )
    }
    tests = {
        "all": lambda m: True,
        "online": lambda m: live_status.state(m) != "offline" and not m.bot,
        "offline": lambda m: live_status.state(m) == "offline" and not m.bot,
        "timeout": limited,
        "voice": lambda m: m.voice and m.voice.channel,
        "new": lambda m: m.joined_at and m.joined_at.timestamp() > now - WEEK,
        "guest": lambda m: roles and not m.bot and not m.get_role(roles[1]),
        # Yaşı da cinsiyeti de yazılmamış üyeler, elle doldurulacak kartlardır.
        "nocard": lambda m: not m.bot and m.id not in filled,
        "staff": lambda m: staff_level(bot.store, g, m),
    }
    found = [
        m
        for m in g.members
        if tests[kind](m)
        and (not role or m.get_role(role.id))
        and query
        in f"{m.display_name} {m.name} {getattr(m, 'global_name', '') or ''} {m.id}".casefold()
    ]
    rows = [
        brief(m, live_status.state(m) if visible else None)
        for m in ordered(found, sort, query)[part]
    ]
    return {
        "rows": rows,
        "total": len(found),
        "roles": [[str(r.id), r.name] for r in reversed(g.roles) if not r.is_default()],
    }


# Üyenin tüm zamanlardaki etkinliğini Score nesnesi olarak toplar. Üye kartı ve XP düzenleme aynı
# hesabı kullanır.
# Çağıran: card, act, services.previews.promotion, services.previews.rank ve 1 yer daha.
# Kullandığı: services.ranking.Score.
def score_of(db, gid, uid):
    row = db.execute(
        """SELECT user,coalesce(sum(messages),0),coalesce(sum(seconds),0),
        coalesce(sum(messages>0 OR seconds>0),0),coalesce(sum(adjustment),0),coalesce(sum(bonus),0)
        FROM rank_daily WHERE guild=? AND user=?""",
        (gid, uid),
    ).fetchone()
    return Score(uid, *row[1:])


# Rolleri tek tek automation.validate ile sınar ve geçenleri verir. Panelde yetki kazandıran rol
# hiç seçenek olarak görünmez.
# Çağıran: card.
# Kullandığı: cogs.automation.validate, database.store.Denied.
def assignable(bot, g):
    """Panelden verilebilen, ek izni olmayan roller."""
    from cogs.automation import validate

    result = []
    for role in reversed(g.roles):
        try:
            validate(bot.store, g, role)
        except Denied:
            continue
        result.append(role)
    return result


# Cüzdan ve banka tutarını okur, kayıt yoksa sıfır verir. Üye kartının ekonomi bölümünde
# kullanılır.
# Çağıran: card.
def money(db, gid, uid):
    one = "SELECT coalesce((SELECT {} FROM {} WHERE guild=? AND user=?),0)"
    return [
        db.execute(one.format(*pair), (gid, uid)).fetchone()[0]
        for pair in (("balance", "wallet"), ("amount", "vault"))
    ]


# Üye ayrıntı penceresinin tüm verisini toplar. Sunucudan ayrılmış kişide yasak bilgisi ve geçmiş
# gösterilir, rol gibi canlı alanlar atlanır.
# Çağıran: cogs.dashboard.Dashboard.manage, services.staff_panel.member_card.
# Kullandığı: database.store.Denied, score_of, services.ranking.level_progress,
# services.ranking.Score.xp, money ve 9 yer daha.
async def card(bot, g, uid):
    """Üyenin durumunu, etkinliğini ve sicilini derle. Ayrılan üyeler için kayıtlar açılır."""
    store, db, gid = bot.store, bot.store.db, g.id
    member = g.get_member(uid)
    user = member
    banned = None
    if not member:
        try:
            banned = (await g.fetch_ban(discord.Object(id=uid))).reason or "Gerekçe yazılmamış"
        except discord.HTTPException:
            pass
        try:
            user = bot.get_user(uid) or await bot.fetch_user(uid)
        except discord.HTTPException:
            raise Denied("Bu kimlikle bir hesap bulunamadı.") from None
    score = score_of(db, gid, uid)
    earned, needed = level_progress(score.xp)
    wallet, bank = money(db, gid, uid)
    invited = db.execute(
        "SELECT count(*),coalesce(sum(active),0) FROM invitations WHERE guild=? AND inviter=?",
        (gid, uid),
    ).fetchone()
    inviter = db.execute(
        "SELECT inviter FROM invitations WHERE guild=? AND user=?", (gid, uid)
    ).fetchone()
    cases = db.execute(
        "SELECT id,actor,action,reason,created,status FROM cases WHERE guild=? AND target=? ORDER BY id DESC LIMIT 30",
        (gid, uid),
    ).fetchall()
    result = {
        "id": str(uid),
        "name": user.display_name,
        "username": user.name,
        "avatar": avatar(user),
        "bot": user.bot,
        "created": stamp(user.created_at),
        "present": bool(member),
        "banned": banned,
        "level": level(score.xp),
        "xp": score.xp,
        "progress": [earned, needed],
        "messages": score.messages,
        "voiceHours": round(score.seconds / 3600, 1),
        "days": score.days,
        "wallet": wallet,
        "bank": bank,
        "warnings": warnings.count(store, gid, uid),
        "reasons": {op: common_reasons(bot, gid, op) for op in ACTIONS.values()},
        "invites": [invited[0], invited[1], int(store.get(gid, f"bonus:{uid}", 0))],
        "inviter": [str(inviter[0]), name_of(g, inviter[0])] if inviter and inviter[0] else None,
        "cases": [
            {
                "id": cid,
                "action": ACTION_LABELS.get(action, action),
                "actor": name_of(g, actor),
                "reason": plain(g, reason),
                "created": int(created),
                "status": STATUS_LABELS.get(status, "Sonuç belirsiz"),
                "revoke": action == "warn" and status == "completed",
            }
            for cid, actor, action, reason, created, status in cases
        ],
    }
    if member:
        roles = store.roles(gid)
        allowed = assignable(bot, g)
        ids = {r.id for r in allowed}
        timed = dict(
            db.execute("SELECT role,expires FROM timed_roles WHERE guild=? AND user=?", (gid, uid))
        )
        result |= {
            "joined": stamp(member.joined_at),
            "timeout": limited(member),
            "voice": member.voice.channel.name if member.voice and member.voice.channel else "",
            "owner": uid == g.owner_id,
            "nick": member.nick or "",
            "registered": bool(roles and member.get_role(roles[1])),
            "staff": staff_level(store, g, member) in ("mod", "admin"),
            # Botun üstündeki rollere ve kurucuya Discord işlem yapılmasına izin vermez.
            "manageable": bool(
                roles and not member.bot and uid != g.owner_id and member.top_role < g.me.top_role
            ),
            "roles": [
                {
                    "id": str(r.id),
                    "name": r.name,
                    "color": f"#{r.colour.value:06x}" if r.colour.value else "",
                    "removable": r.id in ids,
                    "until": timed.get(r.id),
                }
                for r in reversed(member.roles)
                if not r.is_default()
            ],
            "assign": [[str(r.id), r.name] for r in allowed if not member.get_role(r.id)],
        }
        if not member.bot:
            # Yetkili paneli bu alanı CARD listesinde olmadığı için almaz.
            result["record"] = {
                "values": member_record.values(store, g, member),
                "genders": member_facts.GENDERS,
                "games": club.GAMES,
                "colors": [member_record.NO_COLOR, *(PALETTE | custom_colors(store, gid))],
            }
    return result


# İstekteki sayıyı verilen sınırlar içinde doğrular. act, vaka, süre, coin ve XP alanlarında aynı
# kuralı kullanır.
# Çağıran: act.
# Kullandığı: services.panel_fields.parse, services.panel_fields.Field.
def whole(data, key, low, high):
    return parse(None, Field(key, "Miktar", "int", low, high, required=True), data.get(key))


# Üye penceresindeki düğmeleri ilgili komutun işlevine bağlar. Discord komutu ile panel aynı yetki,
# vaka ve log kurallarından geçsin diye işlem yeniden yazılmaz.
# Çağıran: services.staff_panel.member_act.
# Kullandığı: core.panel_actor.PanelInteraction, whole, services.panel_fields.snowflake,
# services.panel_fields.parse, database.store.Denied ve 9 yer daha.
async def act(bot, g, actor, data):
    """Üyeye tek bir işlem uygula ve sonuç metnini döndür."""
    op = data.get("op")
    db, store = bot.store.db, bot.store
    i = PanelInteraction(bot, g, actor)
    mod = bot.get_cog("Moderation")
    if op == "revoke":
        case = whole(data, "case", 1, 2**53)
        await mod.revoke.callback(mod, i, case)
        return i.note
    uid = snowflake(data.get("member"))
    if op == "review":
        from cogs.content_guard import conclude, notify

        number, decision = whole(data, "case", 1, 2**53), data.get("decision")
        if decision not in DECISIONS:
            raise Denied("Kararı seç.")
        _, total = await conclude(i, uid, number, decision)
        await notify(g, g.get_member(uid), number, decision)
        done = {"doğrula": "İhlal doğrulandı", "iptal": "Kayıt iptal edildi"}
        return f"{done.get(decision, 'İtiraz reddedildi')} · #{number} · Doğrulanmış ihlal {total}"
    if op == "unban":
        await mod.unban.callback(mod, i, str(uid), parse(g, REASON, data.get("reason")))
        return f"{ACTION_LABELS[op]} · {i.note}"
    member = g.get_member(uid)
    if not member:
        raise Denied("Üye sunucuda değil. Listeyi yenile.")
    if op in ("warn", "note", "kick", "ban", "untimeout"):
        command = getattr(mod, op)
        extra = {"erase": data.get("erase", 0)} if op == "ban" else {}
        await command.callback(mod, i, member, parse(g, REASON, data.get("reason")), **extra)
        return f"{ACTION_LABELS[op]} · {i.note}"
    if op == "timeout":
        minutes = whole(data, "minutes", 1, 10080)
        reason = parse(g, REASON, data.get("reason"))
        quarantine = data.get("quarantine") is True
        await mod.timeout.callback(mod, i, member, str(minutes), reason, quarantine)
        return f"{ACTION_LABELS[op]} · {i.note}"
    if op == "approve":
        await mod.approve.callback(mod, i, member)
        return i.note
    policy = bot.get_cog("Policy")
    if op == "nick":
        name = parse(g, Field("name", "Takma ad", "text", 1, 32), data.get("name"))
        if name:
            await policy.nickname.callback(policy, i, member, name, "Web paneli")
        else:
            from cogs.policy import target

            target(i, member)
            await member.edit(nick=None, reason=f"{actor} • Web paneli")
        await audit_event(
            bot,
            g,
            f"<@{uid}> · {discord.utils.escape_markdown(name) or 'Takma ad kaldırıldı'}",
            "member",
            actor_id=actor,
            subject_id=uid,
            title="Takma ad değişti",
        )
        return "Takma ad güncellendi." if name else "Takma ad kaldırıldı."
    if op in ("move", "disconnect"):
        channel = None
        if op == "move":
            channel = parse(
                g, Field("channel", "Hedef kanal", "voice", required=True), data.get("channel")
            )
        mode = "taşı" if op == "move" else "kes"
        await policy.voice.callback(policy, i, mode, "Web paneli", member, channel)
        await audit_event(
            bot,
            g,
            f"<@{uid}> · " + (channel.mention if channel else "Bağlantı kesildi"),
            "voice",
            actor_id=actor,
            subject_id=uid,
            title="Panelden ses işlemi",
        )
        return i.note
    if op in ("roleAdd", "roleRemove"):
        role = parse(g, Field("role", "Rol", "role", required=True), data.get("role"))
        minutes = parse(g, Field("minutes", "Süre", "int", 1, 43200), data.get("minutes"))
        cog = bot.get_cog("Automation")
        mode = "ver" if op == "roleAdd" else "al"
        await cog.manage.callback(cog, i, role, mode, member, minutes)
        return f"{role.name} rolü {'verildi' if op == 'roleAdd' else 'kaldırıldı'}."
    if member.bot:
        raise Denied("Bot hesaplarında bu işlem kullanılamaz.")
    if op == "card":
        return await member_record.apply(i, member, data)
    if op == "coins":
        amount = whole(data, "amount", -10_000_000, 10_000_000)
        reason = parse(
            g, Field("reason", "Sebep", "text", 1, 100, required=True), data.get("reason")
        )
        if not amount:
            raise Denied("Sıfırdan farklı bir tutar gir.")
        with db:
            if amount > 0:
                credit(db, g.id, uid, amount, "Kurucu • " + reason)
            else:
                if not db.execute(
                    "UPDATE wallet SET balance=balance+? WHERE guild=? AND user=? AND balance>=?",
                    (amount, g.id, uid, -amount),
                ).rowcount:
                    raise Denied("Cüzdanda bu kadar Basri Coin yok.")
                record(db, g.id, uid, amount, "Kurucu • " + reason)
        text = f"{amount:+,} BC".replace(",", ".")
        title = "Bakiye düzenlendi"
        detail = [("Sebep", discord.utils.escape_markdown(reason))]
    elif op == "xp":
        amount = whole(data, "amount", -10_000_000, 10_000_000)
        if not amount or score_of(db, g.id, uid).xp + amount < 0:
            raise Denied("Toplam XP sıfırın altına inemez. Sıfırdan farklı bir miktar gir.")
        with db:
            db.execute(
                """INSERT INTO rank_daily(guild,user,day,bonus) VALUES(?,?,?,?)
                ON CONFLICT(guild,user,day) DO UPDATE SET bonus=bonus+excluded.bonus""",
                (g.id, uid, today().isoformat(), amount),
            )
        text, title, detail = f"{amount:+,} XP".replace(",", "."), "XP düzenlendi", []
    elif op == "invites":
        amount = whole(data, "amount", 0, 10000)
        store.put(g.id, f"bonus:{uid}", amount or None)
        text, title, detail = f"Ek davet {amount}", "Davet bonusu değişti", []
    elif op == "dm":
        body = parse(g, Field("body", "Mesaj", "area", 1, 1500, required=True), data.get("body"))
        try:
            await member.send(
                embed=direct_card(g, body),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.Forbidden:
            raise Denied("Üyenin özel mesajları kapalı.") from None
        # Özel mesajın metni kayda yazılmaz.
        text, title, detail = "Özel mesaj gönderildi", "Panelden özel mesaj", []
    else:
        raise Denied("Geçersiz işlem.")
    await audit_event(
        bot,
        g,
        f"<@{uid}> · {text}",
        "member",
        actor_id=actor,
        subject_id=uid,
        title=title,
        fields=detail,
    )
    return text + "."
