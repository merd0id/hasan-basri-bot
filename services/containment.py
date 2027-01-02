"""Saldıran yetkiliyi durdurma, silinenleri geri kurma ve toplu girişte yeni hesapları susturma."""

import asyncio
import json
import logging
import time
from collections import defaultdict, deque
from datetime import timedelta

import discord

from core.audit import audit_event, destination, profile
from core.screens import personal
from core.theme import ORANGE, RED
from core.ui import confirm
from database.store import Denied

log = logging.getLogger(__name__)
DESTRUCTIVE = ("channel_delete", "role_delete", "ban", "kick")
DEFAULT_LIMIT = 3
SENSITIVE = discord.Permissions(
    administrator=True,
    manage_guild=True,
    manage_roles=True,
    manage_channels=True,
    manage_webhooks=True,
    manage_messages=True,
    manage_threads=True,
    manage_expressions=True,
    manage_nicknames=True,
    manage_events=True,
    ban_members=True,
    kick_members=True,
    moderate_members=True,
    mention_everyone=True,
    move_members=True,
    mute_members=True,
    deafen_members=True,
).value
YOUNG = timedelta(days=7)
RAID_SECONDS = 600
LABELS = {
    "restore": ("Yetkileri geri ver", "↩️", discord.ButtonStyle.success),
    "ban": ("Yasakla", "🔨", discord.ButtonStyle.danger),
    "rebuild": ("Silinenleri geri kur", "🧱", discord.ButtonStyle.primary),
}
_locks = defaultdict(asyncio.Lock)


# Yetki alma


# Rolün kendi izinlerine ve kanal bazlı izinlerine bakar. contain, saldırganın elinde yönetim yolu
# bırakmamak için bu rolleri toplar.
# Çağıran: contain.
def risky(guild, role, moderator):
    """Rol, sunucu veya kanal düzeyinde yönetim izni veriyor mu?"""
    return (
        role.id == moderator
        or bool(role.permissions.value & SENSITIVE)
        or any(c.overwrites_for(role).pair()[0].value & SENSITIVE for c in guild.channels)
    )


# Silme veya yasaklama sınırını aşan yetkilinin rollerini alır ve olayı kaydeder. Kurucuya ve bota
# dokunmaz; alınamayan yetkileri bildirimde açıkça sayar.
# Çağıran: cogs.safety.Safety.stop_attack.
# Kullandığı: risky, notify.
async def contain(bot, guild, uid, reason):
    """Yetkili rollerini al, kaydı sakla ve kurucuya karar düğmeleri gönder.

    Kayıt Discord isteğinden önce yazılır. Süreç arada kapansa bile roller geri verilebilir.
    """
    if uid in (guild.owner_id, bot.user.id):
        return None
    db = bot.store.db
    async with _locks[guild.id, uid]:
        try:
            member = await guild.fetch_member(uid)
        except discord.NotFound:
            member = None
        mods = bot.store.roles(guild.id)
        roles = [
            r
            for r in (member.roles if member else ())
            if not r.is_default() and risky(guild, r, mods and mods[0])
        ]
        top = guild.me.top_role
        taken = [r for r in roles if not r.managed and r < top]
        # Bot hesabının kendi rolü alınamaz. Bunun yerine rolün izinleri sıfırlanır.
        muted = [r for r in roles if r.is_bot_managed() and r < top]
        blocked = [r for r in roles if r not in taken and r not in muted]
        saved = [[r.id, None] for r in taken] + [[r.id, r.permissions.value] for r in muted]
        # Aynı saldırının geç gelen kayıtları yeni bildirim üretmesin.
        if (
            not saved
            and db.execute(
                "SELECT 1 FROM containments WHERE guild=? AND user=? AND state='active' AND created>unixepoch()-300",
                (guild.id, uid),
            ).fetchone()
        ):
            return None
        with db:
            case = db.execute(
                "INSERT INTO containments(guild,user,roles,reason,state) VALUES(?,?,?,?,'active')",
                (guild.id, uid, json.dumps(saved), reason),
            ).lastrowid
        problems = [f"{r.name} botun rolünün üstünde" for r in blocked]
        audit = f"Koruma #{case} • {reason}"
        try:
            if taken:
                # Rolleri tek tek değil, tek istekte al. Arada yeni silme yapılamasın.
                keep = [r for r in member.roles if r not in taken and not r.is_default()]
                await member.edit(roles=keep, reason=audit)
        except discord.HTTPException:
            problems.append("Roller alınamadı. Rolleri Yönet iznini kontrol et")
        for role in muted:
            try:
                await role.edit(permissions=discord.Permissions.none(), reason=audit)
            except discord.HTTPException:
                problems.append(f"{role.name} izinleri kapatılamadı")
    await notify(bot, guild, case, uid, reason, taken + muted, problems, member)
    return case


# Olay kartını hazırlayıp kurucunun özel mesajına ve moderasyon loguna yollar. Biri iletilmezse
# diğeri yine denenir.
# Çağıran: contain.
# Kullandığı: core.audit.profile, core.audit.destination, verdicts.
async def notify(bot, guild, case, uid, reason, roles, problems, member):
    """Kartı kurucuya ve özel moderasyon loguna gönder."""
    stopped = bool(roles) and not problems
    card = discord.Embed(
        title="🛡️ Yetkili durduruldu" if stopped else "🚨 Yetkili durdurulamadı",
        description=f"**{discord.utils.escape_markdown(guild.name)}** · {profile(uid)}\n{reason}",
        color=ORANGE if stopped else RED,
        timestamp=discord.utils.utcnow(),
    )
    card.add_field(
        name="Alınan yetkiler",
        value=", ".join(discord.utils.escape_markdown(r.name) for r in roles)[:1000]
        or ("Yetkili rolü yok" if member else "Kişi sunucudan ayrılmış"),
        inline=False,
    )
    if problems:
        card.add_field(name="Hemen kontrol et", value="\n".join(problems)[:1000], inline=False)
    card.set_footer(
        text="Silinen kanalların mesajları geri gelmez. Düğmeleri yalnızca kurucu kullanır."
    )
    options = {"embed": card, "allowed_mentions": discord.AllowedMentions.none()}
    target = destination(bot, guild, "moderation")[0]
    for place in (guild.owner, target):
        if not place:
            continue
        try:
            await place.send(view=verdicts(case), **options)
        except discord.HTTPException:
            log.warning("Koruma bildirimi iletilemedi • %s", guild.id)


# Olay numarasına bağlı üç karar düğmesini süresiz görünüme ekler. Bot yeniden başlasa da düğmeler
# numaradan tanınır.
# Çağıran: notify.
# Kullandığı: Verdict.
def verdicts(case):
    view = discord.ui.View(timeout=None)
    for action in LABELS:
        view.add_item(Verdict(action, case))
    return view


# Olay numarasını düğme kimliğinde taşıyan kalıcı düğmedir. Bot açılışta bu sınıfı kaydettiği için
# eski kartlar da çalışır.
# Kullanan: core.bot.Bot.setup_hook, verdicts.
# Temel sınıf: discord.ui.DynamicItem[discord.ui.Button].
class Verdict(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"hb:contain:(restore|ban|rebuild):([0-9]{1,18})",
):
    """Kurucunun özel mesajda da çalışan karar düğmeleri."""

    # İşleme göre yazı, simge ve rengi LABELS tablosundan alır. Kimliğe işlemi ve olay numarasını
    # yazar.
    def __init__(self, action, case):
        self.action, self.case = action, case
        label, emoji, style = LABELS[action]
        super().__init__(
            discord.ui.Button(
                label=label, emoji=emoji, style=style, custom_id=f"hb:contain:{action}:{case}"
            )
        )

    # Discord'dan gelen düğme kimliğini yeniden Verdict nesnesine çevirir. Kalıcı düğmelerin
    # yeniden başlatma sonrasında çalışmasını sağlar.
    # Çağıran: kalıcı düğmeye basılınca discord.py.
    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match[1], int(match[2]))

    # Düğmeye basılınca decide işlevini çalıştırır. Dinamik düğmede genel hata yakalayıcı devreye
    # girmediği için beklenen hataları burada yanıtlar.
    # Çağıran: tıklama veya seçim gelince discord.py.
    # Kullandığı: Verdict.decide, database.store.Denied, core.errors.error.
    async def callback(self, i):
        from core.errors import error

        try:
            await self.decide(i)
        except (Denied, discord.HTTPException) as exc:
            await error(i, exc)

    # Kayıttan sunucuyu, hesabı ve durumu okur; basan kişinin hâlâ kurucu olduğunu doğrular. decide
    # bunu onay öncesi ve sonrası iki kez çağırır.
    # Çağıran: Verdict.decide.
    # Kullandığı: database.store.Denied.
    def authorize(self, i):
        """Özel mesajda i.guild boştur. Sunucuyu kayıttan bul ve kurucuyu yeniden doğrula."""
        row = i.client.store.db.execute(
            "SELECT guild,user,state FROM containments WHERE id=?", (self.case,)
        ).fetchone()
        guild = row and i.client.get_guild(row[0])
        if not guild or guild.id not in i.client.allowed or i.user.id != guild.owner_id:
            raise Denied("Bu kararı yalnızca sunucu sahibi verebilir.")
        return guild, row[1], row[2]

    # Kurucudan onay alır, sonra geri verme, yasaklama veya yeniden kurma işlemini yürütür. Sonucu
    # kurucuya ve moderasyon loguna yazar.
    # Çağıran: Verdict.callback.
    # Kullandığı: Verdict.authorize, database.store.Denied, core.ui.confirm, rebuild, Verdict.close
    # ve 3 yer daha.
    async def decide(self, i):
        guild, uid, state = self.authorize(i)
        if self.action != "rebuild" and state != "active":
            raise Denied("Bu olay için karar zaten verildi.")
        question = {
            "restore": f"<@{uid}> yetkili rollerini geri alacak.",
            "ban": f"<@{uid}> sunucudan yasaklanacak.",
            "rebuild": f"<@{uid}> hesabının sildiği kanal ve roller yeniden oluşturulacak. Mesajlar geri gelmez.",
        }[self.action]
        if not await confirm(i, question):
            return
        guild, uid, state = self.authorize(i)
        if self.action == "rebuild":
            text = await rebuild(i.client, guild, uid)
        elif state != "active":
            raise Denied("Bu olay için karar zaten verildi.")
        elif self.action == "ban":
            await guild.ban(
                discord.Object(id=uid),
                reason=f"Koruma #{self.case} • Kurucu kararı",
                delete_message_seconds=0,
            )
            self.close(i.client.store.db, "banned")
            text = f"<@{uid}> yasaklandı."
        else:
            text = await restore(i.client, guild, self.case)
        await personal(i, text, mode="followup", seconds=0)
        await audit_event(
            i.client,
            guild,
            text,
            "moderation",
            title="Koruma kararı",
            actor_id=i.user.id,
            subject_id=uid,
        )

    # Olay kaydının durumunu değiştirir. Aynı olay için ikinci bir karar verilmesini durdurur.
    # Çağıran: Verdict.decide.
    def close(self, db, state):
        with db:
            db.execute("UPDATE containments SET state=? WHERE id=?", (state, self.case))


# contain sırasında kaydedilen rolleri ve bot izinlerini geri yükler. Artık bulunmayan rol sayısını
# söyleyerek önce yeniden kurmayı önerir.
# Çağıran: Verdict.decide.
# Kullandığı: database.store.Denied.
async def restore(bot, guild, case):
    """Alınan rolleri ve sıfırlanan bot izinlerini geri ver."""
    db = bot.store.db
    uid, raw = db.execute("SELECT user,roles FROM containments WHERE id=?", (case,)).fetchone()
    rows = [(guild.get_role(rid), perms) for rid, perms in json.loads(raw)]
    top = guild.me.top_role
    reason = f"Koruma #{case} • Kurucu geri verdi"
    given = [r for r, perms in rows if r and perms is None and r < top]
    if given:
        try:
            member = await guild.fetch_member(uid)
        except discord.NotFound:
            raise Denied("Kişi sunucuda değil. Döndüğünde tekrar dene.") from None
        await member.add_roles(*given, reason=reason, atomic=False)
    for role, perms in rows:
        if role and perms is not None and role < top:
            await role.edit(permissions=discord.Permissions(perms), reason=reason)
    with db:
        db.execute("UPDATE containments SET state='restored' WHERE id=?", (case,))
    lost = sum(role is None for role, _ in rows)
    return f"<@{uid}> yetkilerini geri aldı." + (
        f" {lost} rol artık yok. Önce silinenleri geri kur." if lost else ""
    )


# Silinenleri geri kurma


# İzin nesnesinin izin ve engel kısmını iki sayıya çevirir. Kanal ve rol ayarları bu sayede JSON
# olarak saklanabilir.
# Çağıran: channel_data, role_data.
def pair(overwrite):
    return [p.value for p in overwrite.pair()]


# Silinen kanalın türünü, yerini, izinlerini ve ayarlarını kaydedilecek biçime getirir. Sonradan
# create_channel bu veriden aynı kanalı kurar.
# Çağıran: cogs.safety.Safety.on_guild_channel_delete.
# Kullandığı: pair.
def channel_data(channel):
    """Kanalı yeniden oluşturmaya yetecek ayarları topla. Mesaj içeriği alınmaz."""
    data = {
        "type": channel.type.name,
        "position": channel.position,
        "category": channel.category_id,
        "overwrites": [
            [
                target.id,
                isinstance(target, discord.Role) or getattr(target, "type", None) is discord.Role,
                *pair(rule),
            ]
            for target, rule in channel.overwrites.items()
        ],
    }
    for key in ("topic", "nsfw", "slowmode_delay", "bitrate", "user_limit"):
        value = getattr(channel, key, None)
        if value:
            data[key] = value
    if isinstance(channel, discord.CategoryChannel):
        data["children"] = [c.id for c in channel.channels]
    return channel.id, "channel", channel.name, data


# Silinen rolün iznini, rengini, üyelerini ve kanal kurallarını toplar. create_role geri kurarken
# bu paketi okur.
# Çağıran: cogs.safety.Safety.on_guild_role_delete.
# Kullandığı: pair.
def role_data(role):
    channels = {c.id: pair(c.overwrites_for(role)) for c in role.guild.channels}
    return (
        role.id,
        "role",
        role.name,
        {
            "permissions": role.permissions.value,
            "color": role.colour.value,
            "blend": [c.value if c else 0 for c in (role.secondary_colour, role.tertiary_colour)],
            "hoist": role.hoist,
            "mentionable": role.mentionable,
            "position": role.position,
            "managed": role.managed,
            "members": [m.id for m in role.members][:200],
            "channels": {str(cid): v for cid, v in channels.items() if any(v)},
        },
    )


# Silinen öğenin ayarlarını deleted_items tablosuna yazar. Silen kişiyi içeren satır önce gelmişse
# o bilgiyi korur.
# Çağıran: cogs.safety.Safety.on_guild_channel_delete, cogs.safety.Safety.on_guild_role_delete.
def remember(db, gid, record):
    """Silme olayı ile denetim kaydı farklı sırada gelebilir. Birinin yazdığını diğeri ezmesin."""
    item, kind, name, data = record
    with db:
        db.execute(
            """INSERT INTO deleted_items(guild,item,kind,name,data) VALUES(?,?,?,?,?)
            ON CONFLICT(guild,item) DO UPDATE SET kind=excluded.kind,name=excluded.name,data=excluded.data""",
            (gid, item, kind, name, json.dumps(data)),
        )


# Silme kaydına işlemi yapan hesabı ekler. rebuild yalnızca bu hesabın sildiklerini geri kurabilir.
# Çağıran: cogs.safety.Safety.stop_attack.
def blame(db, gid, item, uid):
    with db:
        db.execute(
            """INSERT INTO deleted_items(guild,item,actor) VALUES(?,?,?)
            ON CONFLICT(guild,item) DO UPDATE SET actor=excluded.actor""",
            (gid, item, uid),
        )


# Yeniden kurulan kanal veya rolün yeni kimliğini bot ayarlarına işler. Yoksa log, kayıt ve rol
# bağlantıları silinen kimlikte takılı kalırdı.
# Çağıran: rebuild.
def remap(db, gid, old, new):
    """Silinen kimliğe bağlı bot ayarlarını yeni kimliğe taşı."""
    with db:
        db.execute(
            "UPDATE preferences SET value=? WHERE guild=? AND value=?", (str(new), gid, str(old))
        )
        db.execute(
            "UPDATE OR IGNORE preferences SET key=replace(key,?,?) WHERE guild=? AND key GLOB ?",
            (str(old), str(new), gid, f"*:{old}"),
        )
        for column in ("mod", "member"):
            db.execute(
                f"UPDATE settings SET {column}=? WHERE guild=? AND {column}=?", (new, gid, old)
            )


# Kaydedilen öğeleri sırayla kurar, başarısız olanları atlayıp raporlar. Rol ve kategori önce gelir
# çünkü kanal izinleri onlara bağlıdır.
# Çağıran: Verdict.decide.
# Kullandığı: database.store.Denied, create_role, create_channel, remap.
async def rebuild(bot, guild, uid):
    """Kişinin sildiği rolleri, kategorileri ve kanalları bu sırayla yeniden oluştur."""
    db = bot.store.db
    async with _locks[guild.id, "rebuild"]:
        rows = [
            (item, kind, name, json.loads(data))
            for item, kind, name, data in db.execute(
                "SELECT item,kind,name,data FROM deleted_items WHERE guild=? AND actor=? AND restored IS NULL AND data IS NOT NULL",
                (guild.id, uid),
            )
        ]
        if not rows:
            raise Denied("Bu hesabın sildiği, geri kurulabilir kayıt yok.")
        rows.sort(key=lambda r: (r[1] != "role", r[3].get("type") != "category", r[3]["position"]))
        done, failed, ids = [], [], {}
        for item, kind, name, data in rows:
            if data.get("managed"):
                failed.append(name)
                continue
            try:
                make = create_role if kind == "role" else create_channel
                new = await make(guild, name, data, ids, uid)
            except discord.HTTPException:
                log.warning("Geri kurulamadı • %s • %s", guild.id, item, exc_info=True)
                failed.append(name)
                continue
            ids[item] = new.id
            remap(db, guild.id, item, new.id)
            with db:
                db.execute(
                    "UPDATE deleted_items SET restored=? WHERE guild=? AND item=?",
                    (new.id, guild.id, item),
                )
                if kind == "role":
                    # Alınan yetkiler geri verilirken yeni rol bulunabilsin.
                    for case, raw in db.execute(
                        "SELECT id,roles FROM containments WHERE guild=? AND state='active'",
                        (guild.id,),
                    ).fetchall():
                        moved = [[ids.get(r, r), p] for r, p in json.loads(raw)]
                        db.execute(
                            "UPDATE containments SET roles=? WHERE id=?", (json.dumps(moved), case)
                        )
            done.append(name)
    text = f"{len(done)} kanal veya rol geri kuruldu."
    if failed:
        text += f" Kurulamayan: {', '.join(failed)}"[:900]
    return text


# Rolü izin, renk, sıra ve üyeleriyle geri getirir. Botun sahip olmadığı izinleri vermez ve rolü
# saldırgana dağıtmaz.
# Çağıran: rebuild.
# Kullandığı: overwrite.
async def create_role(guild, name, data, ids, uid):
    me = guild.me
    allowed = discord.Permissions(data["permissions"])
    if not me.guild_permissions.administrator:
        # Bot kendinde olmayan izni veremez.
        allowed = discord.Permissions(allowed.value & me.guild_permissions.value)
    extra = {}
    # Eski kayıtlarda geçiş bilgisi yok. Özellik kapandıysa Discord geçişli rengi reddeder.
    if any(data.get("blend", ())) and "ENHANCED_ROLE_COLORS" in guild.features:
        second, third = data["blend"]
        extra = {"secondary_color": second or None, "tertiary_color": third or None}
    role = await guild.create_role(
        name=name,
        permissions=allowed,
        colour=discord.Colour(data["color"]),
        **extra,
        hoist=data["hoist"],
        mentionable=data["mentionable"],
        reason="Koruma • Silinen rol",
    )
    try:
        await role.edit(position=max(1, min(data["position"], me.top_role.position - 1)))
    except discord.HTTPException:
        log.warning("Rol sırası geri alınamadı • %s", role.id)
    for cid, values in data["channels"].items():
        channel = guild.get_channel(int(cid))
        if channel:
            try:
                await channel.set_permissions(role, overwrite=overwrite(values))
            except discord.HTTPException:
                log.warning("Kanal izni geri alınamadı • %s", cid)
    for mid in data["members"]:
        member = guild.get_member(mid)
        if member and mid != uid:
            try:
                await member.add_roles(role, reason="Koruma • Silinen rol")
            except discord.HTTPException:
                log.warning("Rol üyeye geri verilemedi • %s", role.id)
    return role


# pair ile saklanan iki sayıyı yeniden Discord izin nesnesine çevirir. Rol ve kanal kurulumunda
# ortak kullanılır.
# Çağıran: create_role, create_channel.
def overwrite(values):
    return discord.PermissionOverwrite.from_pair(*(discord.Permissions(v) for v in values))


# Kanalı türüne uygun Discord isteğiyle ve eski izinleriyle kurar. İzinler tam uygulanamazsa gizli
# kanal kazara herkese açılmasın diye yalnızca bota açar.
# Çağıran: rebuild.
# Kullandığı: overwrite, private.
async def create_channel(guild, name, data, ids, uid):
    rules, incomplete = {}, False
    for target, is_role, *values in data["overwrites"]:
        target = ids.get(target, target)
        found = guild.get_role(target) if is_role else guild.get_member(target)
        if found:
            rules[found] = overwrite(values)
        elif values[1]:
            # Engeli uygulanamayan bir hedef varsa kanalı açıkta bırakma.
            incomplete = incomplete or is_role
    if incomplete:
        rules = private(guild)
    kind = data["type"]
    options = {
        "overwrites": rules,
        "position": data["position"],
        "reason": "Koruma • Silinen kanal",
    }
    if kind != "category":
        parent = guild.get_channel(ids.get(data["category"], data["category"] or 0))
        options["category"] = parent
    if kind in ("text", "news", "forum"):
        options |= {k: data[k] for k in ("topic", "nsfw", "slowmode_delay") if k in data}
    elif kind == "voice":
        options |= {k: data[k] for k in ("user_limit",) if k in data}
        if "bitrate" in data:
            options["bitrate"] = min(data["bitrate"], int(guild.bitrate_limit))
    make = {
        "category": guild.create_category,
        "voice": guild.create_voice_channel,
        "stage_voice": guild.create_stage_channel,
        "forum": guild.create_forum,
    }.get(kind, guild.create_text_channel)
    try:
        channel = await make(name, **options)
    except discord.Forbidden:
        # İzinler uygulanamadıysa kanalı herkese açma. Yalnızca bot görsün.
        channel = await make(name, **options | {"overwrites": private(guild)})
    for cid in data.get("children", ()):
        child = guild.get_channel(cid)
        if child:
            try:
                await child.edit(category=channel)
            except discord.HTTPException:
                log.warning("Kanal kategorisine dönemedi • %s", cid)
    return channel


# Yalnızca botun görebildiği kanal izinlerini üretir. create_channel güvenli yedek seçenek olarak
# kullanır.
# Çağıran: create_channel.
def private(guild):
    return {
        guild.default_role: discord.PermissionOverwrite(view_channel=False),
        guild.me: discord.PermissionOverwrite(view_channel=True),
    }


# Toplu giriş


# Sunucunun son girişlerini ve susturma sırasını bot nesnesinde tutar. Veritabanına yazılmaz çünkü
# birkaç dakikalık bilgidir.
# Çağıran: arrived, raid, restrict.
def _state(bot, gid):
    if not hasattr(bot, "_raids"):
        bot._raids = {}
    return bot._raids.setdefault(gid, {"seen": deque(maxlen=200), "until": 0, "queue": []})


# Her yeni üyeyi zamanıyla kaydeder. Baskın süresi açıksa üyeyi restrict için sıraya koyar.
# Çağıran: cogs.guard.Guard.on_member_join.
# Kullandığı: _state.
def arrived(bot, member):
    """Son katılanları tut. Baskın sürerken gelenleri doğrudan sıraya al."""
    state, now = _state(bot, member.guild.id), time.monotonic()
    if now < state["until"]:
        state["queue"].append(member)
    else:
        state["seen"].append((now, member))


# Toplu giriş algılandığında izleme süresini başlatır. Eşikten hemen önce girenleri de sıraya alır,
# ilk gelenler kaçmaz.
# Çağıran: cogs.guard.Guard.on_member_join.
# Kullandığı: _state.
def raid(bot, guild, window):
    """Eşik aşıldığında penceredeki hesapları sıraya al, 10 dakika izlemeyi sürdür."""
    state, now = _state(bot, guild.id), time.monotonic()
    state["until"] = now + RAID_SECONDS
    state["queue"] += [m for stamp, m in state["seen"] if stamp >= now - window]
    state["seen"].clear()


# Sıradaki yedi günden genç hesaplara vaka açıp zaman aşımı uygular. Sonuç sayısını loga yazar; bot
# kapanırsa vaka durumu belirsiz kalmaz.
# Çağıran: cogs.guard.Guard.on_member_join.
# Kullandığı: _state, database.store.Store.reserve, core.audit.audit_event.
async def restrict(bot, guild):
    """Sıradaki yeni hesapları sustur. Eski hesaplara dokunma."""
    state = _state(bot, guild.id)
    queue, state["queue"] = state["queue"], []
    minutes = int(bot.store.get(guild.id, "raid_timeout", 0))
    now = discord.utils.utcnow()
    targets = [m for m in queue if not m.bot and now - m.created_at < YOUNG]
    if not minutes or not targets:
        return
    done = 0
    for member in targets:
        reason = f"{minutes} dk • Toplu giriş koruması"
        case = bot.store.reserve(guild.id, bot.user.id, member.id, "timeout", reason, True)
        try:
            await member.timeout(
                discord.utils.utcnow() + timedelta(minutes=minutes), reason=f"#{case} | {reason}"
            )
        except discord.HTTPException as exc:
            bot.store.finish(case, "rejected" if 400 <= exc.status < 500 else "unknown")
            continue
        bot.store.finish(case, "completed")
        bot.store.expire(case, minutes)
        done += 1
    await audit_event(
        bot,
        guild,
        f"{done}/{len(targets)} yeni hesap {minutes} dakika susturuldu. Yanlış kişi varsa /susturmakaldır kullan.",
        title="Toplu giriş koruması",
        color=RED,
    )
