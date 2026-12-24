"""Denetim kayıtları, sohbet filtreleri ve davet eşleştirme."""

import asyncio
import re
import time
from collections import defaultdict, deque
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.filter_panel import domains, update
from cogs.hub import enabled, module
from core import log_cards
from core.audit import audit_event, destination, profile
from core.audit_details import details, permission_name
from core.permissions import access
from core.screens import INFO, personal
from core.theme import GREEN, ORANGE, RED
from core.ui import reply
from database.store import Denied
from services import containment, delete_match
from services.arrival_cards import post_arrival
from services.member_log import exit_reason, member_report, nick_report


# Denetim kaydındaki hedef gerçek kullanıcı bilgisi taşıyorsa döndürür. Yalnızca kimlik varsa kart
# avatar ve ad çizmeye çalışmaz.
# Çağıran: Safety.on_audit_log_entry_create.
def known_user(target):
    """Denetim kaydındaki hedef yalnızca kimlikten ibaretse adı ve resmi yoktur."""
    return target if getattr(target, "display_name", None) else None


# Katılımdan önceki ve sonraki davet sayılarını karşılaştırır. Yalnızca tek davet bir artmışsa kişi
# döndürür, belirsizlikte tahmin yazmaz.
# Çağıran: Safety.origin.
def attribution(before, after):
    """Davet listesi sabitse ve tek kod bir kez kullanılmışsa davet edeni döndür."""
    changes = [
        (uses - before[code][0], owner)
        for code, (uses, owner) in after.items()
        if code in before and uses > before[code][0]
    ]
    if len(changes) == 1 and changes[0][0] == 1 and before.keys() == after.keys():
        return changes[0][1]


# Ek sohbet kurallarına göre bağlantı, büyük harf ve emoji fazlasını bulur. Muaf roldeki üyeyi
# atlar.
# Çağıran: cogs.guard.Guard.on_message.
# Kullandığı: cogs.hub.enabled.
def extra_filter(store, gid, member, text):
    """Muaf rolü ve etkin sohbet sınırlarını denetle."""
    if not enabled(store, gid, "guard") or member.get_role(int(store.get(gid, "filter_exempt", 0))):
        return
    caps = int(store.get(gid, "caps", 0))
    emoji = int(store.get(gid, "emoji", 0))
    if store.get(gid, "links") == "1" and re.search(r"https?://|www\.", text, re.IGNORECASE):
        return "Bağlantı"
    letters = [c for c in text if c.isalpha()]
    if (
        caps
        and len(letters) >= 10
        and sum(c.isupper() for c in letters) * 100 >= caps * len(letters)
    ):
        return "Büyük harf"
    if emoji and len(re.findall(r"<a?:\w+:\d+>|[\U0001F300-\U0001FAFF]", text)) >= emoji:
        return "Emoji sınırı"


# Denetim kaydı, saldırı koruması ve davet takibini yürütür. Discord'un geç veya eksik verdiği
# bilgileri yakın olaylarla eşleştirir.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Safety(commands.Cog):
    # Kısa süreli olay listelerini, davet sayılarını ve sunucu kilitlerini hazırlar.
    def __init__(self, bot):
        """Davet kullanımını karşılaştırmak için önbellek oluştur."""
        self.bot = bot
        self.s = bot.store
        self.member_audits = deque(maxlen=512)
        self.voice_moves = deque(maxlen=512)
        self.cache = {}
        self.locks = defaultdict(asyncio.Lock)
        self.actions = defaultdict(lambda: deque(maxlen=100))

    # Filtre ayarlarını filter_panel.update ile kaydeder ve güncel ekranı gösterir.
    # Çağıran: Discord'da /filtre komutu.
    # Kullandığı: cogs.filter_panel.update, cogs.filter_panel.domains.
    @ac.command(
        name="filtre",
        description="Sohbet ve yetişkin içerik filtrelerini ayarlar. NSFW denetimi bağımsızdır.",
    )
    @ac.describe(
        büyükharf="En az 10 harf içeren mesajlarda büyük harf yüzdesi",
        emoji="Mesaj başına engellenecek emoji sayısı",
        bağlantı="Web bağlantılarını engelle",
        muaf="Sohbet filtrelerinden muaf rol, yetişkin içerik denetimini etkilemez",
        nsfw="Normal kanallarda yetişkin bağlantılarını denetle",
        alanlar="Ek engelli alan adlarını boşlukla ayır. Sıfırlamak için - gir.",
    )
    async def filters(
        self,
        i,
        büyükharf: ac.Range[int, 0, 100] | None = None,
        emoji: ac.Range[int, 0, 100] | None = None,
        bağlantı: bool | None = None,
        muaf: discord.Role | None = None,
        nsfw: Literal["kapalı", "izle", "kaldır"] | None = None,
        alanlar: ac.Range[str, 1, 400] | None = None,
    ):
        """Sohbet ve yetişkin içerik filtrelerini ayarlar. NSFW denetimi bağımsızdır."""
        await update(
            i,
            {
                "caps": büyükharf,
                "emoji": emoji,
                "links": None if bağlantı is None else int(bağlantı),
                "filter_exempt": muaf.id if muaf else None,
                "nsfw": nsfw,
                "nsfw_domains": domains(alanlar) if alanlar is not None else None,
            },
        )

    # Bir yetkilinin dakikadaki işlem sınırını kaydeder. on_audit_log_entry_create sınır aşılınca
    # uyarı üretir.
    # Çağıran: Discord'da /güvenlik komutu.
    # Kullandığı: core.permissions.access, core.ui.reply.
    @ac.command(
        name="güvenlik",
        description="Bir yetkilinin 60 saniyedeki aynı tür işlem sayısı için uyarı sınırı belirler.",
    )
    @ac.describe(tür="Uygulanacak seçenek", limit="Üst sınır, sıfır sınırsız")
    async def security(
        self,
        i,
        tür: Literal["kanal", "rol", "emoji", "webhook", "ban", "at", "bot"],
        limit: ac.Range[int, 0, 100],
    ):
        """Bir yetkilinin 60 saniyedeki aynı tür işlem sayısı için uyarı sınırı belirler."""
        access(i, True)
        self.s.put(i.guild_id, "limit:" + tür, limit)
        await reply(
            i,
            "Denetim",
            f"{tür} • {limit} • Sıfır kapatır. Denetim kaydını görüntüleme izni gerekir.",
        )

    # Üye olayı ile aynı değişikliğin denetim kaydını üç saniye bekler. Kayıt gelirse ikinci log
    # kartı gönderilmez.
    # Çağıran: cogs.guard.Guard.on_member_update, Safety.on_member_update.
    async def audit_received(self, member, field, change):
        """İki olay farklı sırada gelebilir. Aynı değişikliği yalnızca bir kez eşleştir."""
        start = time.monotonic()
        if member.guild.me.guild_permissions.view_audit_log:
            await asyncio.sleep(3)
        key = (member.guild.id, member.id, field, change)
        for item in self.member_audits:
            if item[0] >= start - 3 and item[1] == key:
                self.member_audits.remove(item)
                return True
        return False

    # Son oda geçişlerini kısa süre tutar. Denetim kaydında yazmayan kaynak oda buradan bulunur.
    # Çağıran: Discord olayı on_voice_state_update.
    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        """Sadece kısa süreli kaynak oda eşleştirmesi için geçişleri tut."""
        if (
            member.guild.id not in self.bot.allowed
            or not before.channel
            or before.channel == after.channel
        ):
            return
        self.voice_moves.append(
            (
                time.time(),
                member.guild.id,
                member.id,
                before.channel.id,
                after.channel.id if after.channel else None,
            )
        )

    # Yetkilinin taşıdığı veya bağlantısını kestiği üyeyi bulur. Kayıt birden çok kişiyi
    # anlatıyorsa kimseyi tahmin etmez.
    # Çağıran: Safety.voice_audit.
    async def voice_subject(self, entry):
        extra = entry.extra
        if int(getattr(extra, "count", 1)) != 1:
            return None
        uid = getattr(extra, "member_id", None) or getattr(
            getattr(entry, "target", None), "id", None
        )
        if uid:
            return int(uid)
        # discord.py 2.7.1, options.member_id alanını dönüştürürken atıyor.
        # Yakın zamandaki başka bir işlemi aynı üyeye mal etme.
        try:
            async with asyncio.timeout(4):
                result = await self.bot.http.get_audit_logs(
                    entry.guild.id, limit=10, before=entry.id + 1, action_type=entry.action.value
                )
        except (discord.HTTPException, TimeoutError, OSError):
            return None
        for row in result["audit_log_entries"]:
            if row["id"] != str(entry.id):
                continue
            options = row.get("options") or {}
            if int(options.get("unique_count", options.get("count", 1))) != 1:
                return None
            value = options.get("member_id") or row.get("target_id")
            if value and str(value).isdecimal():
                return int(value)
        return None

    # Yetkilinin ses işlemini üye ve oda geçişiyle loglar. Eşleşme kesin değilse kartta bunu açıkça
    # yazar.
    # Çağıran: Safety.on_audit_log_entry_create.
    # Kullandığı: Safety.voice_subject, core.audit.profile, core.audit.audit_event.
    async def voice_audit(self, entry):
        g = entry.guild
        move = entry.action.name == "member_move"
        target = getattr(getattr(entry.extra, "channel", None), "id", None)
        count = getattr(entry.extra, "count", 1)
        uid = await self.voice_subject(entry)
        source = None
        if uid and (target or not move):
            # Ses olayı denetim kaydından sonra da gelebilir.
            stamp = entry.created_at.timestamp()
            await asyncio.sleep(max(0, min(1.5, stamp + 1.5 - time.time())))
            matches = [
                v
                for v in self.voice_moves
                if v[1:3] == (g.id, uid) and v[4] == target and abs(v[0] - stamp) <= 3
            ]
            if len(matches) == 1:
                source = matches[0][3]
                self.voice_moves.remove(matches[0])
        fields = []
        if uid:
            fields.append(("Taşınan üye" if move else "Bağlantısı kesilen üye", profile(uid)))
        else:
            fields.append(("Üye bilgisi", f"{count} kişi · Kimlik doğrulanamadı"))
        old = f"<#{source}>" if source else "Kaynak oda doğrulanamadı"
        if move:
            new = f"<#{target}>" if target else "Hedef oda doğrulanamadı"
            fields.append(("Oda geçişi", f"{old} → {new}"))
        else:
            fields.append(("Çıkış odası", old))
        await audit_event(
            self.bot,
            g,
            "",
            "voice",
            actor_id=entry.user_id,
            subject_id=uid,
            title="Yetkili ses taşıması" if move else "Ses bağlantısı kesildi",
            fields=fields,
            event_time=entry.created_at,
        )

    # Silinen kanalın ayarlarını saklar, kurucu saldırıdan sonra geri kurabilir.
    # Çağıran: Discord olayı on_guild_channel_delete.
    # Kullandığı: services.containment.remember, services.containment.channel_data.
    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        """Yeniden kurulabilmesi için silinen kanalın ayarlarını sakla."""
        if channel.guild.id in self.bot.allowed:
            containment.remember(self.s.db, channel.guild.id, containment.channel_data(channel))

    # Silinen rolün izinlerini ve üyelerini geri kurma için saklar.
    # Çağıran: Discord olayı on_guild_role_delete.
    # Kullandığı: services.containment.remember, services.containment.role_data.
    @commands.Cog.listener()
    async def on_guild_role_delete(self, role):
        """Yeniden kurulabilmesi için silinen rolün izinlerini ve üyelerini sakla."""
        if role.guild.id in self.bot.allowed:
            containment.remember(self.s.db, role.guild.id, containment.role_data(role))

    # Yetkilinin yıkıcı işlemleri sınırı aşınca containment.contain ile rollerini aldırır. Olağan
    # düzenlemeleri saldırı saymaz.
    # Çağıran: Safety.on_audit_log_entry_create.
    # Kullandığı: services.containment.blame, cogs.hub.enabled, services.containment.contain.
    async def stop_attack(self, entry, action, kind):
        """Limit aşıldığında kişinin yetkili rollerini al."""
        g, uid = entry.guild, entry.user_id
        if action in ("channel_delete", "role_delete") and uid and entry.target:
            containment.blame(self.s.db, g.id, entry.target.id, uid)
        if (
            not uid
            or self.s.get(g.id, "auto_strip") != "1"
            or not enabled(self.s, g.id, "guard")
            or uid in (g.owner_id, self.bot.user.id)
            # Kanal düzenleme veya üyeye rol verme olağan yetkili işidir, rol kaybettirmez.
            or action not in containment.DESTRUCTIVE
        ):
            return
        actor = g.get_member(uid)
        exempt = int(self.s.get(g.id, "audit_exempt", 0))
        if exempt and actor and actor.get_role(exempt):
            return
        limit = int(self.s.get(g.id, "limit:" + kind, 0)) or containment.DEFAULT_LIMIT
        samples = self.actions[g.id, uid, "strip_" + kind]
        now = time.monotonic()
        while samples and samples[0] < now - 60:
            samples.popleft()
        samples.append(now)
        if len(samples) >= limit:
            samples.clear()
            await containment.contain(self.bot, g, uid, f"60 saniyede {limit} {kind} işlemi")

    # Yeni denetim kaydını türüne göre loglar, silen kişiyle eşleştirir ve güvenlik sınırlarını
    # uygular. Saldırıyı log göndermeden önce durdurur.
    # Çağıran: Discord olayı on_audit_log_entry_create.
    # Kullandığı: Safety.voice_audit, services.delete_match.match, core.audit.profile,
    # core.audit.audit_event, services.member_log.nick_report ve 7 yer daha.
    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry):
        """Yeni denetim olayını güvenlik kurallarına göre değerlendir."""
        g = entry.guild
        if g.id not in self.bot.allowed:
            return
        if entry.action.name in ("member_move", "member_disconnect"):
            await self.voice_audit(entry)
            return
        if entry.action.name in ("message_delete", "message_bulk_delete"):
            bulk = entry.action.name == "message_bulk_delete"
            channel = entry.target if bulk else getattr(entry.extra, "channel", None)
            fields = []
            if not bulk:
                author = getattr(entry.target, "id", None)
                if await delete_match.match(
                    self.bot, g.id, getattr(channel, "id", None), author, audit=entry
                ):
                    return
                fields.append(("Mesaj yazarı", profile(author)))
            if channel:
                fields.append(("Kanal", f"<#{channel.id}>"))
            fields.append(("Mesaj sayısı", getattr(entry.extra, "count", "—")))
            await audit_event(
                self.bot,
                g,
                "Discord denetim kaydı · Tekil mesaj kimliği sağlanmıyor.",
                "message",
                source_id=getattr(channel, "id", None),
                title="Toplu silme kaydı" if bulk else "Yetkili silme kaydı",
                color=ORANGE,
                actor_id=entry.user_id,
                fields=fields,
            )
            return
        action = entry.action.name.replace("member_role_update", "role_assignment")
        if action in ("member_update", "unban", "role_assignment"):
            target = entry.target
            tid = getattr(target, "id", None)
            nick = hasattr(entry.after, "nick") or hasattr(entry.before, "nick")
            timeout = hasattr(entry.after, "timed_out_until") or hasattr(
                entry.before, "timed_out_until"
            )
            if action == "member_update" and not (nick or timeout):
                return
            if nick or action == "role_assignment":
                field = "nick" if nick else "roles"
                change = tuple(
                    getattr(side, "nick", None)
                    if nick
                    else frozenset(r.id for r in getattr(side, "roles", ()))
                    for side in (entry.before, entry.after)
                )
                self.member_audits.append((time.monotonic(), (g.id, tid, field, change)))
            if action != "role_assignment":
                # Komutun kendi vaka kartı gerçek moderatörü içerir.
                if (
                    not nick
                    and entry.user_id == self.bot.user.id
                    and re.match(r"^#\d+ (?:•|\|)", entry.reason or "")
                ):
                    return
                title = "Yasak kaldırıldı" if action == "unban" else "Takma ad değişti"
                if timeout:
                    title = (
                        "İletişim kısıtlaması güncellendi"
                        if getattr(entry.after, "timed_out_until", None)
                        else "İletişim kısıtlaması kaldırıldı"
                    )
                if nick and not timeout and tid:
                    await audit_event(
                        self.bot,
                        g,
                        kind="member",
                        **nick_report(
                            g.get_member(tid) or target,
                            getattr(entry.before, "nick", None),
                            getattr(entry.after, "nick", None),
                            entry.user_id,
                            entry.reason,
                        ),
                    )
                    return
                await audit_event(
                    self.bot,
                    g,
                    "",
                    "moderation",
                    actor_id=entry.user_id,
                    title=title,
                    subject_id=tid,
                    message_user=known_user(target),
                    color=ORANGE
                    if timeout and getattr(entry.after, "timed_out_until", None)
                    else GREEN,
                    fields=details(entry, action),
                )
                if action == "unban" or not getattr(entry.after, "timed_out_until", None):
                    # Ceza Discord üzerinden kaldırıldıysa botun kartı da güncellensin.
                    kind = "ban" if action == "unban" else "timeout"
                    if case := log_cards.active(self.s.db, g.id, tid, kind):
                        await log_cards.settle(self.bot, g, case, entry.user_id)
                return
        kind = {
            "channel": "kanal",
            "overwrite": "kanal",
            "thread": "kanal",
            "guild": "sunucu",
            "role": "rol",
            "emoji": "emoji",
            "webhook": "webhook",
            "ban": "ban",
            "kick": "at",
            "bot": "bot",
        }.get(action.split("_")[0])
        if not kind:
            return
        uid = entry.user_id
        if action == "role_update" and enabled(self.s, g.id, "guard"):
            before = getattr(entry.before, "permissions", None)
            after = getattr(entry.after, "permissions", None)
            sensitive = (
                "administrator",
                "manage_guild",
                "manage_roles",
                "manage_channels",
                "manage_webhooks",
                "ban_members",
            )
            elevated = [
                name
                for name in sensitive
                if before is not None
                and getattr(after, name, False)
                and not getattr(before, name, False)
            ]
            if elevated:
                notice = (
                    f"🛡️ Rol yetkileri genişletildi · Rol {getattr(entry.target, 'id', '—')} · Yetkili {uid} · "
                    + ", ".join(map(permission_name, elevated))
                )
                await audit_event(
                    self.bot,
                    g,
                    notice,
                    "server",
                    actor_id=uid,
                    title="Kritik izin değişikliği",
                    color=RED,
                )
                if self.s.get(g.id, "security_dm") == "1" and g.owner and uid != g.owner_id:
                    try:
                        await g.owner.send(
                            f"{g.name} · {notice}", allowed_mentions=discord.AllowedMentions.none()
                        )
                    except discord.HTTPException:
                        pass
        # Log gönderimi hız sınırına takılabilir. Saldırıyı kayıt yazılmadan önce durdur.
        await self.stop_attack(entry, action, kind)
        counter_id = None
        source_id = None
        if action == "channel_update" and getattr(entry, "target", None):
            from core.log_filters import COUNTER

            cid = entry.target.id
            # İzin veya başka ayar da değiştiyse olay her zaman görünür kalır.
            if set(vars(entry.after)) == {"name"}:
                counter = self.s.get(g.id, f"counter:{cid}") == "aktif-toplam:0"
                if counter and uid == self.bot.user.id and entry.reason == "Aktif üye sayacı":
                    if self.s.get(g.id, COUNTER) != "1":
                        return
                    counter_id = cid
                elif not counter:
                    source_id = cid
        await audit_event(
            self.bot,
            g,
            "",
            "role" if action == "role_assignment" else "server",
            color=(
                ORANGE
                if action == "role_assignment" and not getattr(entry.after, "roles", None)
                else RED
                if action in ("ban", "kick")
                else None
            ),
            actor_id=uid,
            message_user=known_user(entry.target)
            if action in ("role_assignment", "ban", "kick")
            else None,
            subject_id=getattr(entry.target, "id", None)
            if action in ("role_assignment", "ban", "kick")
            else None,
            title={
                "guild_update": "Sunucu ayarları değişti",
                "overwrite_create": "Kanal izni eklendi",
                "overwrite_update": "Kanal izni değişti",
                "overwrite_delete": "Kanal izni kaldırıldı",
                "thread_create": "Başlık açıldı",
                "thread_update": "Başlık düzenlendi",
                "thread_delete": "Başlık silindi",
                "webhook_create": "Webhook oluşturuldu",
                "webhook_update": "Webhook değişti",
                "webhook_delete": "Webhook silindi",
                "emoji_create": "Emoji eklendi",
                "emoji_update": "Emoji değişti",
                "emoji_delete": "Emoji silindi",
                "role_assignment": "Üye rolleri değişti",
                "ban": "Üye yasaklandı",
                "kick": "Üye atıldı",
                "channel_create": "Kanal oluşturuldu",
                "channel_update": "Kanal güncellendi",
                "channel_delete": "⚠️ Aktif üye sayacı silindi"
                if action == "channel_delete"
                and self.s.get(g.id, f"counter:{getattr(entry.target, 'id', None)}")
                == "aktif-toplam:0"
                else "Kanal silindi",
                "role_update": "Rol güncellendi",
                "role_create": "Rol oluşturuldu",
                "role_delete": "Rol silindi",
                "bot_add": "Bot eklendi",
            }.get(action, action.replace("_", " ").capitalize()),
            fields=details(entry, action),
            source_id=source_id,
            counter_id=counter_id,
        )
        # İzin ve başlık olayları kanal koruma sayacını tetiklemesin.
        if action.startswith(("overwrite_", "thread_", "guild_")):
            return
        limit = int(self.s.get(g.id, "limit:" + kind, 0))
        actor = g.get_member(uid) if uid else None
        exempt = int(self.s.get(g.id, "audit_exempt", 0))
        if uid in (g.owner_id, self.bot.user.id) or (exempt and actor and actor.get_role(exempt)):
            return
        if (
            uid
            and action in ("channel_delete", "role_delete", "ban")
            and enabled(self.s, g.id, "guard")
            and self.s.get(g.id, "v10_rules")
        ):
            from services import workflows

            key = "ban" if action == "ban" else "delete"
            samples = self.actions[g.id, uid, "v10_" + key]
            stamp = time.monotonic()
            while samples and samples[0] < stamp - 60:
                samples.popleft()
            samples.append(stamp)
            await workflows.fire(
                self.bot,
                g,
                key,
                len(samples),
                uid,
                f"<@{uid}> · {workflows.EVENTS[key][0]} · {len(samples)}",
            )
        if uid and action in ("channel_delete", "role_delete") and enabled(self.s, g.id, "guard"):
            series = self.actions[g.id, uid, "deletions"]
            stamp = time.monotonic()
            while series and series[0] < stamp - 60:
                series.popleft()
            series.append(stamp)
            if len(series) == 3:
                notice = f"⚠️ {uid} hesabı son 60 saniyede en az üç kanal veya rol sildi."
                await audit_event(
                    self.bot, g, notice, "server", actor_id=uid, title="Toplu silme uyarısı"
                )
                if self.s.get(g.id, "security_dm") == "1" and g.owner:
                    try:
                        await g.owner.send(
                            f"{g.name} · {notice}", allowed_mentions=discord.AllowedMentions.none()
                        )
                    except discord.HTTPException:
                        pass
        if uid and limit and enabled(self.s, g.id, "guard"):
            q = self.actions[g.id, uid, kind]
            now = time.monotonic()
            while q and q[0] < now - 60:
                q.popleft()
            q.append(now)
            if len(q) >= limit:
                q.clear()
                if self.s.get(g.id, "security_dm") == "1" and g.owner:
                    try:
                        await g.owner.send(
                            f"🛡️ {g.name} · {uid} hesabı 60 saniyede {limit} {kind} işlemi yaptı. Sunucu denetim kaydını incele.",
                            allowed_mentions=discord.AllowedMentions.none(),
                        )
                    except discord.HTTPException:
                        pass
                if self.s.get(g.id, "auto_emergency") == "1":
                    self.s.put(g.id, "emergency", 1)
                    await audit_event(
                        self.bot,
                        g,
                        "Limit aşıldı. Kapatmak için /acildurum kullan.",
                        title="Acil durum açıldı",
                        color=RED,
                    )
                await audit_event(
                    self.bot,
                    g,
                    f"⚠️ {uid} • 60 saniyede {limit} {kind} işlemi",
                    "moderation",
                    title="Güvenlik uyarısı",
                    color=RED,
                    actor_id=uid,
                )

    # Takma ad değişikliğini, denetim kaydı zaten işlemediyse loglar.
    # Çağıran: Discord olayı on_member_update.
    # Kullandığı: Safety.audit_received, core.audit.audit_event, services.member_log.nick_report.
    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        """Değişen takma adı üye loguna bildir."""
        if before.nick != after.nick and after.guild.id in self.bot.allowed:
            if await self.audit_received(after, "nick", (before.nick, after.nick)):
                return
            await audit_event(
                self.bot,
                after.guild,
                kind="member",
                **nick_report(after, before.nick, after.nick),
            )

    # Davet istatistiğinin ve ödüllerinin açık olduğunu denetler.
    # Çağıran: Safety.track_source, Safety.on_member_join.
    # Kullandığı: cogs.hub.enabled.
    def active(self, g):
        """Sunucunun davet takibine uygunluğunu denetle."""
        return (
            g.id in self.bot.allowed
            and enabled(self.s, g.id, "invites")
            and self.s.get(g.id, "track") == "1"
        )

    # Katılım kartı için davet kaynağının izlenip izlenmeyeceğine karar verir. Kurucu takibi
    # kapattıysa kapalı kalır.
    # Çağıran: Safety.on_ready, Safety.origin.
    # Kullandığı: Safety.active, cogs.hub.enabled, core.audit.destination.
    def track_source(self, g):
        # Açıkça kapatılmış davet takibine dokunma. Log amaçlı izleme ödül vermez.
        return self.active(g) or (
            self.s.get(g.id, "track") is None
            and enabled(self.s, g.id, "invites")
            and destination(self.bot, g, "member")[0] is not None
        )

    # Sunucudaki davetlerin kullanım sayısını ve sahibini okur.
    # Çağıran: Safety.on_ready, Safety.configure, Safety.origin.
    async def snapshot(self, g):
        """Davet kullanım sayılarını karşılaştırma için al."""
        invites = await g.invites()
        return {v.code: (v.uses or 0, v.inviter.id if v.inviter else None) for v in invites}

    # Davet takibinin başlangıç sayılarını yükler. Okunamazsa sonraki katılım yanlış kişiye
    # yazılmaz.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: Safety.track_source, Safety.snapshot.
    @commands.Cog.listener()
    async def on_ready(self):
        """İlk davet sayılarını yükle."""
        for g in self.bot.guilds:
            if g.id in self.bot.allowed and self.track_source(g):
                async with self.locks[g.id]:
                    try:
                        self.cache[g.id] = await asyncio.wait_for(self.snapshot(g), timeout=5)
                    except (discord.HTTPException, TimeoutError, OSError):
                        self.cache.pop(g.id, None)

    # Davet takibini, hedefi, ek bonusu ve ödül rolünü ayarlar. Rolü kaydetmeden önce ek
    # yetkilerini denetler.
    # Çağıran: Discord'da /davetayar komutu.
    # Kullandığı: core.permissions.access, cogs.automation.validate, cogs.hub.module,
    # database.store.Denied, Safety.snapshot ve 1 yer daha.
    @ac.command(
        name="davetayar", description="Davet takibini, hedefini ve üyeye ek bonusu düzenler."
    )
    @ac.describe(
        etkin="Davet hareketlerini izle",
        hedef="Üye başına hedeflenen davet sayısı",
        üye="İşlem yapılacak sunucu üyesi",
        bonus="Seçilen üyenin yeni bonus miktarı",
        ödül="Hedefe ulaşanlara verilecek kozmetik rol",
        ödül_kaldır="Tanımlı ödül rolünü kaldır",
    )
    async def configure(
        self,
        i,
        etkin: bool,
        hedef: ac.Range[int, 0, 100000] | None = None,
        üye: discord.Member | None = None,
        bonus: ac.Range[int, 0, 10000] | None = None,
        ödül: discord.Role | None = None,
        ödül_kaldır: bool = False,
    ):
        """Davet takibini, hedefini ve üyeye ek bonusu düzenler."""
        g, _, _ = access(i, True)
        if (üye is None) != (bonus is None):
            raise Denied("Bonus vermek için üye ve bonus alanlarını birlikte doldur.")
        goal = int(self.s.get(g.id, "goal", 0)) if hedef is None else hedef
        if ödül:
            from cogs.automation import validate
            from cogs.hub import module

            validate(module(i, "invites"), g, ödül)
            if not goal:
                raise Denied("Ödül için sıfırdan büyük bir hedef gir.")
        if etkin:
            if not self.bot.intents.members:
                raise Denied("Üye olaylarını etkinleştir.")
            await i.response.defer(ephemeral=True)
            try:
                self.cache[g.id] = await self.snapshot(g)
            except discord.Forbidden:
                raise Denied("Davetleri okumak için bota Sunucuyu Yönet izni ver.") from None
        self.s.put(g.id, "track", int(etkin))
        self.s.put(g.id, "goal", goal)
        if üye:
            self.s.put(g.id, f"bonus:{üye.id}", bonus)
        if ödül or ödül_kaldır:
            self.s.put(g.id, "invite_reward", ödül.id if ödül else None)
        reward = self.s.get(g.id, "invite_reward")
        await reply(
            i,
            "Davet ayarları",
            f"Takip • {'Açık' if etkin else 'Kapalı'}\nHedef • {goal or 'Yok'}\n"
            f"Ödül • {f'<@&{reward}>' if reward else 'Yok'}"
            + (f"\nBonus • {üye.mention} · {bonus}" if üye else "")
            + "\n\nYazmadığın ayarlar korunur.",
        )

    # Yeni daveti başlangıç sayısıyla önbelleğe ekler.
    # Çağıran: Discord olayı on_invite_create.
    @commands.Cog.listener()
    async def on_invite_create(self, invite):
        """Yeni daveti takibe al."""
        if invite.guild and invite.guild.id in self.cache:
            self.cache[invite.guild.id][invite.code] = (
                invite.uses or 0,
                invite.inviter.id if invite.inviter else None,
            )

    # Karşılama bileşeninin, aynı katılım için davet eşleştirmesi bitene kadar beklemesini sağlar.
    # Çağıran: cogs.welcome.Welcome.welcome_member.
    async def origin_recorded(self, g):
        """Aynı katılım olayındaki davet kaydının tamamlanmasını bekle."""
        # Guard önce çalışır. Safety dinleyicisinin kilidi alabilmesi için sırayı bırak.
        await asyncio.sleep(0)
        async with self.locks[g.id]:
            pass

    # Üyenin hangi davetle geldiğini sayı farkından bulur. Bulamazsa log kartına yazılacak nedeni
    # döndürür.
    # Çağıran: cogs.cleanup.CleanupView.interaction_check, cogs.cleanup.StatusView.refresh,
    # cogs.cleanup.Cleanup.card, cogs.cleanup.Cleanup.scan ve 9 yer daha.
    # Kullandığı: Safety.track_source, Safety.snapshot, attribution.
    async def origin(self, g, member):
        if member.bot:
            return "Bot hesabı · davet sayacı kullanılmadı", None
        if not self.track_source(g):
            return "Davet takibi kapalı · /davetayar", None
        old = self.cache.pop(g.id, None)
        try:
            new = await asyncio.wait_for(self.snapshot(g), timeout=5)
        except discord.Forbidden:
            return "Davetler okunamadı · Sunucuyu Yönet iznini kontrol et", None
        except (discord.HTTPException, TimeoutError, OSError):
            return "Discord davet sayaçlarına ulaşılamadı", None
        self.cache[g.id] = new
        if old is None:
            return "İlk ölçüm · önceki sayaç yok", None
        uid = attribution(old, new)
        if uid and uid != member.id:
            code = next(k for k in new if new[k][0] > old[k][0])
            suffix = f"`…{code[-3:]}` " if len(code) >= 7 else ""
            return (
                f"Olası davet bağlantısı {suffix}· kullanım {old[code][0]} → {new[code][0]} · sayaç tahmini",
                uid,
            )
        if old.keys() != new.keys():
            return "Davet listesi değişti · bağlantı doğrulanamadı", None
        if old != new:
            return "Sayaçlar tek bir davet edenle eşleşmedi", None
        return "Sayaç artışı yok · giriş yolu belirlenemedi", None

    # Davet kaynağını ve katılımı kaydedip giriş kartlarını yollar. İki günden yeni hesapları davet
    # ödülüne saymaz.
    # Çağıran: Discord olayı on_member_join.
    # Kullandığı: services.operations.activity, Safety.origin, Safety.active,
    # services.member_log.member_report, core.audit.audit_event ve 2 yer daha.
    @commands.Cog.listener()
    async def on_member_join(self, member):
        """Aynı sunucuda davet karşılaştırmasını ve çıkış kaydını sırala."""
        g = member.guild
        if g.id not in self.bot.allowed:
            return
        now = int(time.time())
        from services.operations import activity

        if not member.bot:
            activity(self.s.db, g.id, member.id, joined=True)
        joined = int(member.joined_at.timestamp()) if member.joined_at else now
        async with self.locks[g.id]:
            source, uid = await self.origin(g, member)
            young = now - member.created_at.timestamp() < 172800
            stats = self.active(g) and not member.bot
            with self.s.db:
                self.s.db.execute(
                    "INSERT OR REPLACE INTO member_origins VALUES(?,?,?,?,?)",
                    (g.id, member.id, joined, source, uid),
                )
                self.s.db.execute(
                    "UPDATE invitations SET active=0 WHERE guild=? AND user=?", (g.id, member.id)
                )
                if stats and uid and not young:
                    self.s.db.execute(
                        "INSERT OR REPLACE INTO invitations VALUES(?,?,?,1)", (g.id, member.id, uid)
                    )
            report = member_report(self.s, g, member, joined, now, source, uid)
        await audit_event(self.bot, g, kind="member", **report)
        await post_arrival(self.bot, g, member)
        if stats:
            reason = "Yeni hesap · sayılmadı" if young else "Sayıldı" if uid else "Eşleşme yok"
            await audit_event(
                self.bot,
                g,
                source,
                "invite",
                title="Katılım analizi",
                message_user=member,
                fields=(
                    ("Katılan", profile(member.id)),
                    ("Olası davet eden", profile(uid)),
                    ("Davet istatistiği", reason),
                ),
            )

    # Ayrılanın süresini, davet kaynağını ve çıkış nedenini loglar. Daveti etkin sayıdan düşürür ve
    # veda mesajını başlatır.
    # Çağıran: Discord olayı on_raw_member_remove.
    # Kullandığı: services.operations.activity, services.member_log.exit_reason,
    # services.member_log.member_report, core.audit.audit_event,
    # services.arrival_cards.post_arrival ve 1 yer daha.
    @commands.Cog.listener()
    async def on_raw_member_remove(self, payload):
        """Tek dinleyici, önbellekteki üyeyi de yalnızca bir kez işler."""
        if payload.guild_id not in self.bot.allowed:
            return
        g = self.bot.get_guild(payload.guild_id)
        if not g:
            return
        user = payload.user
        from services.operations import activity

        if not user.bot:
            activity(self.s.db, g.id, user.id)
        reason = await exit_reason(self.bot, g, user.id)
        now = int(time.time())
        stamp = getattr(user, "joined_at", None)
        joined = int(stamp.timestamp()) if stamp else None
        async with self.locks[g.id]:
            args = (g.id, user.id)
            with self.s.db:
                row = self.s.db.execute(
                    "SELECT joined,source,inviter FROM member_origins WHERE guild=? AND user=?",
                    args,
                ).fetchone()
                self.s.db.execute("DELETE FROM member_origins WHERE guild=? AND user=?", args)
                self.s.db.execute("UPDATE invitations SET active=0 WHERE guild=? AND user=?", args)
            source, uid = "Bu giriş için davet kaydı yok", None
            if row and (not joined or row[0] == joined):
                joined, source, uid = row
            report = member_report(self.s, g, user, joined, now, source, uid, True, reason)
        await audit_event(self.bot, g, kind="member", **report)
        await post_arrival(self.bot, g, user, True)
        from services.welcome_center import send_event

        await send_event(self.bot, g, user, "leave", inviter=uid)

    # Üyenin davet sayılarını ve sıralamayı gösterir. Başkasının davet ettiği kişilerin listesi
    # yalnızca yetkililere açıktır.
    # Çağıran: Discord'da /davetler komutu.
    # Kullandığı: cogs.hub.module, core.permissions.access, core.ui.reply, core.audit.profile,
    # core.screens.personal.
    @ac.command(
        name="davetler",
        description="Davet tahminlerini, ayrılanları, hedefi ve sıralamayı gösterir.",
    )
    @ac.describe(
        üye="İşlem yapılacak sunucu üyesi", sayfa="Davet edilenlerin listesi için sayfa numarası"
    )
    async def stats(
        self, i, üye: discord.Member | None = None, sayfa: ac.Range[int, 1, 10000] | None = None
    ):
        """Davet tahminlerini, ayrılanları, hedefi ve sıralamayı gösterir."""
        s = module(i, "invites")
        gid = i.guild_id
        uid = (üye or i.user).id
        if sayfa:
            if uid != i.user.id:
                access(i)
            rows = s.db.execute(
                "SELECT user,active FROM invitations WHERE guild=? AND inviter=? ORDER BY user LIMIT 20 OFFSET ?",
                (gid, uid, 20 * (sayfa - 1)),
            )
            return await reply(
                i,
                "Davet edilenler",
                "\n".join(
                    f"<@{user}> • {'Aktif' if present else 'Ayrıldı'}" for user, present in rows
                )
                or "Liste boş.",
            )
        total, active = s.db.execute(
            "SELECT count(*),coalesce(sum(active),0) FROM invitations WHERE guild=? AND inviter=?",
            (gid, uid),
        ).fetchone()
        bonus = int(s.get(gid, f"bonus:{uid}", 0))
        goal = int(s.get(gid, "goal", 0))
        leaders = s.db.execute(
            "SELECT inviter,sum(active) FROM invitations WHERE guild=? GROUP BY inviter ORDER BY sum(active) DESC LIMIT 10",
            (gid,),
        )
        board = "\n".join(f"<@{u}> • {n}" for u, n in leaders)
        person = üye or i.user
        card = discord.Embed(
            title="🔗 Tahmini davetler",
            description=profile(uid),
            color=GREEN,
            timestamp=discord.utils.utcnow(),
        )
        card.set_author(
            name=person.display_name,
            icon_url=person.display_avatar.url,
            url=f"https://discord.com/users/{uid}",
        )
        card.set_thumbnail(url=person.display_avatar.url)
        for label, value in (
            ("Toplam davet", total),
            ("Ayrılan", total - active),
            ("Sunucuda", active),
            ("Bonus", bonus),
            ("Net", active + bonus),
            ("Hedefe kalan", max(0, goal - active - bonus) if goal else "Hedef yok"),
        ):
            card.add_field(name=label, value=f"**{value}**")
        card.add_field(
            name="🏆 Aktif davet sıralaması", value=board or "Henüz davet yok.", inline=False
        )
        card.set_footer(
            text=f"Sorgulayan · {i.user.display_name}  /  Liste için sayfa seç",
            icon_url=i.user.display_avatar.url,
        )
        await personal(i, embed=card, seconds=INFO)
