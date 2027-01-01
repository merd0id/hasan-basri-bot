"""Mesaj, üye ve ses olaylarının takibi."""

import asyncio
import json
import logging
import re
import time
import unicodedata
from collections import defaultdict, deque
from datetime import datetime

import discord
from discord.ext import commands

from cogs.content_guard import Appeal, ContentGuard
from cogs.hub import enabled
from cogs.rooms import RoomControls, befriend, forget, owned, reconcile, restored, send_panel
from cogs.safety import extra_filter
from core import log_cache
from core.audit import audit_event
from core.log_layout import deleted_texts
from core.permissions import staff_level
from core.theme import ACCENT, GRAY, ORANGE, PURPLE, RED
from core.ui import reply
from database.logbook import TR, merge
from database.store import Denied
from services import away, banter, delete_actor, delete_groups, message_media, voice_log


# Log kartına konacak mesaj metnini hazırlar. Kurucu ayarı, mesaj izni veya yaş sınırı uygun
# değilse metin vermez ve parolaları gizler.
# Çağıran: message_details, Guard.on_raw_bulk_message_delete, Guard.on_raw_message_delete.
# Kullandığı: core.log_cache.masked.
def excerpts(bot, guild, cached, new=None, channel_id=None):
    """Mesaj alıntısı gösterme koşullarını uygula."""
    if (
        (cached is None and (new is None or not channel_id))
        or not getattr(bot, "store", None)
        or not bot.intents.message_content
    ):
        return ()
    if bot.store.get(guild.id, "log_preview") != "1":
        return ()
    channel = getattr(guild, "get_channel_or_thread", guild.get_channel)(
        cached.channel.id if cached else channel_id
    )
    if isinstance(channel, discord.Thread):
        channel = channel.parent
    if not isinstance(
        channel,
        (discord.TextChannel, discord.VoiceChannel, discord.StageChannel, discord.ForumChannel),
    ):
        return ()
    if channel.is_nsfw() and bot.store.get(guild.id, "log_preview_nsfw") != "1":
        return ()
    rows = [
        (
            "Silinen metin" if new is None else "Önce",
            cached.content if cached else "Önceki metin önbellekte yok.",
        )
    ]
    if new is not None:
        rows.append(("Sonra", new))

    return tuple((key, log_cache.masked(value) or "Metin yok") for key, value in rows)


# Silme veya düzenleme kartının iki satırlık özetini yazar. Kesin bilinmeyen yazar ve silen kişi
# açıkça belirtilir.
# Çağıran: Guard.on_raw_message_delete.single, Guard.on_raw_message_edit.
# Kullandığı: deleter_text, services.delete_actor.Result, span.
def message_lead(mid, cid, author_id, *, edited=False, deleter=None):
    """Yer, yazar, silen ve zamanı iki satırda özetle. Tahmini kesin bilgi gibi yazma."""
    sent = discord.utils.snowflake_time(mid)
    elapsed = max(0, int((discord.utils.utcnow() - sent).total_seconds()))
    parts = [f"<#{cid}>", f"Yazar <@{author_id}>" if author_id else "Yazar belirlenemedi"]
    if not edited:
        parts.append(deleter_text(deleter or delete_actor.Result()))
    icon, verb = ("✏️", "düzenlendi") if edited else ("🗑️", "silindi")
    return (
        f"{icon} {' · '.join(parts)}\n"
        f"-# Gönderim <t:{int(sent.timestamp())}:f> · {span(elapsed)} sonra {verb}"
    )


# Silen kişiyi etiketler veya neden bulunamadığını yazar. Tahmini kesin suçlama gibi göstermez.
# Çağıran: message_lead, Guard.on_raw_message_delete.render.
def deleter_text(deleter):
    """Silen kişi kesin değilse etiketlemek yerine nedenini yaz."""
    if deleter.user_id:
        label = deleter.label.partition(" ")[2]
        return f"{deleter.note} sildi" if deleter.note else f"{label} <@{deleter.user_id}>"
    return "Silen belirlenemedi" + (f" ({deleter.note})" if deleter.note else "")


# Metin gösterilebiliyorsa alıntıyı, gösterilemiyorsa nedenini ve ek sayısını döndürür. Kurucu
# eksik bilginin hangi ayardan geldiğini görür.
# Çağıran: Guard.on_raw_message_delete, Guard.on_raw_message_edit.
# Kullandığı: excerpts.
def message_details(bot, guild, payload, new=None, cached=None):
    """Mesaj metnini, metin yoksa nedenini ve ek sayısını döndür."""
    cached = cached or getattr(payload, "cached_message", None)
    rows = excerpts(bot, guild, cached, new, payload.channel_id)
    if not rows:
        if cached is None and new is None:
            reason = "Önbellekte yok · metin alınamadı."
        elif not bot.intents.message_content:
            reason = "Message Content Intent kapalı."
        elif bot.store.get(guild.id, "log_preview") != "1":
            reason = "Kapalı · /ayarlar → Mesajlar → Mesaj metni"
        else:
            reason = "NSFW metni kapalı veya kaynak kanal doğrulanamadı."
        rows = (("İçerik", reason),)
    if cached and (getattr(cached, "attachments", ()) or getattr(cached, "pinned", False)):
        text = f"{len(cached.attachments)}" + (" · Sabitlenmiş" if cached.pinned else "")
        rows = (*rows, ("📎 Ekler", text))
    return rows


# Süreyi en büyük iki birimle kısaca yazar. Log özetinde mesajın ne kadar sonra silindiğini
# anlatır.
# Çağıran: message_lead.
def span(seconds):
    """Süreyi gereksiz sıfırlar olmadan yaz: 5 dk 3 sn, 2 sa 4 dk, 3 gün 1 sa."""
    parts = [
        (seconds // 86400, "gün"),
        (seconds // 3600 % 24, "sa"),
        (seconds // 60 % 60, "dk"),
        (seconds % 60, "sn"),
    ]
    shown = [f"{n} {unit}" for n, unit in parts if n]
    return " ".join(shown[:2]) or "0 sn"


# Mesaj yazarının kimliğini verir. Webhook gönderilerinde kimlik bir üyeye ait olmadığı için boş
# döner.
# Çağıran: Guard.on_raw_bulk_message_delete, Guard.on_raw_message_delete,
# Guard.on_raw_message_edit.
def message_author(message):
    # Webhook kimliği bir Discord kullanıcı profiline ait değildir.
    """Erişilebilir olay verisinden mesaj yazarını belirle."""
    if message is None or getattr(message, "webhook_id", None):
        return None
    return getattr(message.author, "id", None)


# Son katılım zamanlarını sayarak toplu girişi yakalar. Uyarıdan sonra listeyi boşaltır, aynı dalga
# her üyede yeniden uyarı üretmez.
# Çağıran: Guard.on_member_join.
def join_limit(arrivals, now, limit, window):
    """Toplu katılım sınırını denetle."""
    while arrivals and arrivals[0] < now - window:
        arrivals.popleft()
    arrivals.append(now)
    if len(arrivals) < limit:
        return False
    arrivals.clear()
    return True


# Mesajda toplu etiket, davet reklamı, tekrar veya hızlı gönderim arar. Görünmez karakterleri
# temizleyerek filtreyi aşma denemelerini de sayar.
# Çağıran: Guard.on_message.
def violation(history, now, text, mentions, mention_limit=5, duplicate_limit=3, flood=6):
    # Görünmez karakter ve farklı Unicode biçimleriyle yinelenen gönderileri birleştir.
    """Mesajdaki kural ihlalini belirle."""
    cleaned = "".join(
        c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf"
    )
    normalized = " ".join(cleaned.casefold().split()).rstrip("!?., ")
    history.append((now, normalized))
    while history and history[0][0] < now - 8:
        history.popleft()
    if mentions >= mention_limit:
        return "Toplu etiket"
    if re.search(r"(?:discord\.gg/|discord(?:app)?\.com/invite/)", normalized):
        return "Davet reklamı"
    if normalized and sum(value == normalized for _, value in history) >= duplicate_limit:
        return "Tekrarlanan mesaj"
    if len(history) >= flood:
        return "Hızlı mesaj gönderimi"


# Mesaj ve ses etkinliğini günlük sayaçlara ekler. Yedi günden eski sayaçları günde bir kez siler.
# Çağıran: Guard.on_message, Guard.on_voice_state_update.
def register(store, guild, user, kind, amount, channel_id=None):
    """Günlük etkinliği sunucu ve kullanıcı bazında kaydet."""
    day = int(time.time() // 86400)
    key = f"activity:{day}:{kind}:{user}"
    with store.db:
        if channel_id:
            store.db.execute(
                """INSERT INTO traffic VALUES(?,date('now','+3 hours'),CAST(strftime('%H','now','+3 hours') AS INTEGER),?,1)
            ON CONFLICT(guild,day,hour,channel) DO UPDATE SET n=n+1""",
                (guild, channel_id),
            )
        store.db.execute(
            """INSERT INTO preferences VALUES(?,?,?) ON CONFLICT(guild,key)
        DO UPDATE SET value=CAST(value AS INTEGER)+excluded.value""",
            (guild, key, amount),
        )
        if getattr(store, "activity_cleanup", {}).get(guild) != day:
            store.db.execute(
                "DELETE FROM preferences WHERE guild=? AND key LIKE 'activity:%' AND CAST(substr(key,10) AS INTEGER)<?",
                (guild, day - 6),
            )
            if not hasattr(store, "activity_cleanup"):
                store.activity_cleanup = {}
            store.activity_cleanup[guild] = day


# Mesaj, üye, davet ve ses olaylarını ilk karşılayan bileşendir. Filtre, log, seviye ve özel oda
# işlerini doğru sırayla çağırır.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Guard(commands.Cog):
    # Filtre yardımcılarını, son mesaj ve katılım listelerini kurar. Listelerin sınırı olduğu için
    # yoğun sunucuda bellek büyümez.
    # Kullandığı: services.message_media.Previews, cogs.content_guard.ContentGuard,
    # services.banter.Banter.
    def __init__(self, bot):
        """Mesaj ve katılım olaylarının takibini başlat."""
        self.bot = bot
        self.previews = message_media.Previews(bot)
        self.content_guard = ContentGuard(bot)
        self.banter = banter.Banter(bot)
        self.messages = defaultdict(lambda: deque(maxlen=20))
        self.last_cleanup = time.monotonic()
        self.joins = defaultdict(lambda: deque(maxlen=100))
        self.voice = {}
        self.room_locks = defaultdict(asyncio.Lock)

    # Mesajı önce önbelleğe ve filtrelere, sonra kısayol, seviye ve istatistiklere verir. Silinen
    # mesaj sıradaki adımlara geçmediği için puan kazandırmaz.
    # Çağıran: Discord olayı on_message.
    # Kullandığı: core.log_cache.remember, services.message_media.enforce,
    # core.log_cache.permitted, core.permissions.staff_level, violation ve 6 yer daha.
    @commands.Cog.listener()
    async def on_message(self, message):
        """Gelen mesajı filtre ve etkinlik akışına al."""
        guild = message.guild
        if guild and self.bot.store.get(guild.id, "notes_channel") == str(
            getattr(message.channel, "id", None)
        ):
            return
        if (
            guild
            and guild.id in self.bot.allowed
            and self.bot.store.get(guild.id, "log_cache") == "1"
        ):
            log_cache.remember(
                self.bot, guild, message, message.content, message.id, message.channel.id
            )
            self.previews.remember(message)
        if await message_media.enforce(self.bot, message):
            return
        if self.bot.intents.message_content and await self.content_guard.check(message):
            return
        if (
            not self.bot.intents.message_content
            or not guild
            or not isinstance(message.author, discord.Member)
            or message.author.bot
            or guild.id not in self.bot.allowed
        ):
            return
        if self.bot.store.get(guild.id, "log_hour", "-1") != "-1" and log_cache.permitted(
            self.bot, guild, message.channel.id, volume=True
        ):
            with self.bot.store.db:
                self.bot.store.db.execute(
                    """INSERT INTO log_volume VALUES(?,?,date('now','+3 hours'),1)
                 ON CONFLICT(guild,source,day) DO UPDATE SET n=n+1""",
                    (guild.id, message.channel.id),
                )
        if time.monotonic() - self.last_cleanup > 300:
            self.last_cleanup = time.monotonic()
            for key, history in list(self.messages.items()):
                if not history or history[-1][0] < self.last_cleanup - 8:
                    del self.messages[key]
        store = self.bot.store
        if store.get(guild.id, "protect") == "1" and not staff_level(store, guild, message.author):
            problem = violation(
                self.messages[guild.id, message.author.id],
                time.monotonic(),
                message.content,
                len(message.mentions) + len(message.role_mentions),
                int(store.get(guild.id, "mentions", 5)),
                int(store.get(guild.id, "duplicates", 3)),
                int(store.get(guild.id, "flood", 6)),
            )
            problem = problem or extra_filter(store, guild.id, message.author, message.content)
            if problem:
                try:
                    delete_actor.mark_own(self.bot, message.id)
                    await message.delete()
                    status = "Mesaj silindi"
                except discord.HTTPException:
                    status = "Mesaj silinemedi"
                await audit_event(
                    self.bot,
                    guild,
                    f"<@{message.author.id}> · {status} · {problem}",
                    actor_id=guild.me.id,
                    subject_id=message.author.id,
                    message_user=message.author,
                    title="Otomatik koruma",
                    color=ORANGE,
                )
                return
        from core.shortcuts import handle

        if await handle(self.bot, message):
            return
        ranks = self.bot.get_cog("Ranks")
        if ranks:
            ranks.credit_message(message)
        stats = self.bot.get_cog("Stats")
        if stats:
            stats.data.message(message)
        register(store, guild.id, message.author.id, "message", 1, message.channel.id)
        await away.handle(self.bot, message)
        # En sonda çalışır. Filtrelerin sildiği mesaj ve metin komutları buraya ulaşmaz.
        await self.banter.handle(message)

    # Toplu girişi denetler, karşılamayı başlatır ve gerekirse yeni üyeyi kısıtlar. Eşikler
    # kurucunun baskın ayarından okunur.
    # Çağıran: Discord olayı on_member_join.
    # Kullandığı: services.containment.arrived, join_limit, services.containment.raid,
    # core.audit.audit_event, cogs.welcome.Welcome.welcome_member ve 1 yer daha.
    @commands.Cog.listener()
    async def on_member_join(self, member):
        """Katılımı kaydet ve giriş sınırını denetle."""
        guild = member.guild
        if guild.id not in self.bot.allowed:
            return
        arrivals = self.joins[guild.id]
        store = self.bot.store
        from services import containment

        containment.arrived(self.bot, member)
        limit, window, emergency = json.loads(store.get(guild.id, "raid", "[10,30,false]"))
        if join_limit(arrivals, time.monotonic(), limit, window):
            if emergency:
                store.put(guild.id, "emergency", 1)
            state = "Acil durum açıldı" if emergency else "Yalnızca uyarı"
            containment.raid(self.bot, guild, window)
            await audit_event(
                self.bot,
                guild,
                f"Toplu giriş • {window} saniyede {limit} katılım • {state} • /acildurum",
                title="Güvenlik uyarısı",
                color=RED,
            )
        welcome = self.bot.get_cog("Welcome")
        try:
            if welcome:
                await welcome.welcome_member(member)
        finally:
            # Karşılama hata verse de baskındaki yeni hesaplar susturulur.
            await containment.restrict(self.bot, guild)

    # Oluşturulan daveti invite_log ile kaydeder.
    # Çağıran: Discord olayı on_invite_create.
    # Kullandığı: Guard.invite_log.
    @commands.Cog.listener()
    async def on_invite_create(self, invite):
        """Davet oluşturmayı logla."""
        await self.invite_log(invite, "Oluşturuldu")

    # Silinen daveti invite_log ile kaydeder.
    # Çağıran: Discord olayı on_invite_delete.
    # Kullandığı: Guard.invite_log.
    @commands.Cog.listener()
    async def on_invite_delete(self, invite):
        """Davet silmeyi logla."""
        await self.invite_log(invite, "Silindi")

    # Davet kartını hazırlar ve kodun yalnızca son üç harfini gösterir. Log okuyan kişi daveti
    # kullanamaz.
    # Çağıran: Guard.on_invite_create, Guard.on_invite_delete.
    # Kullandığı: core.audit.audit_event.
    async def invite_log(self, invite, status):
        """Davet olayını ilgili log kanalına ilet."""
        if invite.guild and invite.guild.id in self.bot.allowed:
            guild = self.bot.get_guild(invite.guild.id)
            if guild:
                await audit_event(
                    self.bot,
                    guild,
                    f"<#{invite.channel.id}>",
                    "invite",
                    title="Davet " + status.lower(),
                    source_id=invite.channel.id,
                    fields=(
                        ("Bağlantı", f"•••{invite.code[-3:]}" if len(invite.code) > 5 else "Gizli"),
                        ("Kullanım", invite.uses if invite.uses is not None else "Bilinmiyor"),
                        (
                            "Sınır",
                            (
                                "Sınırsız"
                                if invite.max_uses == 0
                                else invite.max_uses or "Bilinmiyor"
                            )
                            if status == "Oluşturuldu"
                            else "Silindi",
                        ),
                        (
                            "Geçerlilik",
                            f"<t:{int(invite.expires_at.timestamp())}:F>"
                            if invite.expires_at
                            else "Süresiz"
                            if status == "Oluşturuldu"
                            else "Sona erdi",
                        ),
                    ),
                    actor_id=getattr(invite.inviter, "id", None)
                    if status == "Oluşturuldu"
                    else None,
                )

    # Toplu silmeyi tek kartta özetler ve bilinen metinleri dosyaya ekler. Botun kendi temizliği
    # zaten loglandığı için atlanır.
    # Çağıran: Discord olayı on_raw_bulk_message_delete.
    # Kullandığı: core.log_cache.restore, excerpts, message_author, core.audit.audit_event.
    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload):
        """Toplu silme olayını tek kayıtta özetle."""
        if payload.guild_id and self.bot.store.get(payload.guild_id, "notes_channel") == str(
            payload.channel_id
        ):
            return
        if payload.guild_id in self.bot.allowed and (guild := self.bot.get_guild(payload.guild_id)):
            admin = self.bot.get_cog("Admin")
            if admin and all(
                admin.recent_deletions.get(mid, 0) > time.monotonic() for mid in payload.message_ids
            ):
                return
            known = {m.id: m for m in getattr(payload, "cached_messages", ())}
            items = []
            from types import SimpleNamespace

            for mid in sorted(payload.message_ids):
                m = known.get(mid) or log_cache.restore(
                    self.bot, guild, SimpleNamespace(channel_id=payload.channel_id, message_id=mid)
                )
                if m and (rows := excerpts(self.bot, guild, m)):
                    items.append((mid, message_author(m) or 0, rows[0][1]))
            body, full = deleted_texts(guild, items)
            await audit_event(
                self.bot,
                guild,
                "",
                "message",
                bulk_text=full,
                title="Toplu silme",
                source_id=payload.channel_id,
                color=ORANGE,
                fields=(
                    *((("Silinen metin", body),) if body else ()),
                    ("Kanal", f"<#{payload.channel_id}>"),
                    ("Silinen mesaj", len(payload.message_ids)),
                    (
                        "En eski mesaj",
                        f"<t:{int(discord.utils.snowflake_time(min(payload.message_ids)).timestamp())}:F>",
                    ),
                    (
                        "En yeni mesaj",
                        f"<t:{int(discord.utils.snowflake_time(max(payload.message_ids)).timestamp())}:F>",
                    ),
                    ("Önbellekteki mesajlar", len(getattr(payload, "cached_messages", ()))),
                    ("🛡️ Silen", "Denetim kaydı varsa ayrı gösterilir."),
                ),
            )

    # Rol değişikliklerini karşılaştırıp loglar. Aynı değişikliği denetim kaydı işlediyse ikinci
    # kart göndermez.
    # Çağıran: Discord olayı on_member_update.
    # Kullandığı: cogs.safety.Safety.audit_received, core.audit.audit_event.
    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        """Üyelik değişikliklerini karşılaştır."""
        if after.guild.id in self.bot.allowed and set(before.roles) != set(after.roles):
            safety = self.bot.get_cog("Safety")
            if safety and await safety.audit_received(
                after,
                "roles",
                (
                    frozenset(r.id for r in set(before.roles) - set(after.roles)),
                    frozenset(r.id for r in set(after.roles) - set(before.roles)),
                ),
            ):
                return
            await audit_event(
                self.bot,
                after.guild,
                "",
                "role",
                title="Üyenin rolleri değişti",
                subject_id=after.id,
                color=PURPLE if set(after.roles) - set(before.roles) else ORANGE,
                message_user=after,
                fields=(
                    (
                        "Rol sayısı",
                        f"{max(0, len(before.roles) - 1)} → {max(0, len(after.roles) - 1)}",
                    ),
                    ("En yüksek rol", after.top_role.mention),
                    (
                        "Eklenen",
                        " ".join(r.mention for r in after.roles if r not in before.roles) or "—",
                    ),
                    (
                        "Kaldırılan",
                        " ".join(r.mention for r in before.roles if r not in after.roles) or "—",
                    ),
                ),
            )

    # Silinen mesajın yazarını, sileni, metnini ve eklerini bulup loglar. Art arda silinen kısa
    # mesajları tek kartta toplar.
    # Çağıran: Discord olayı on_raw_message_delete.
    # Kullandığı: core.log_cache.restore, message_author, services.delete_actor.identify, excerpts,
    # services.message_media.links ve 4 yer daha.
    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload):
        """Önbellekte bulunmayan silmeleri de işle."""
        if payload.guild_id and self.bot.store.get(payload.guild_id, "notes_channel") == str(
            payload.channel_id
        ):
            return
        if payload.guild_id in self.bot.allowed and (guild := self.bot.get_guild(payload.guild_id)):
            admin = self.bot.get_cog("Admin")
            if admin and all(
                admin.recent_deletions.get(mid, 0) > time.monotonic()
                for mid in (payload.message_id,)
            ):
                return
            cached = log_cache.restore(self.bot, guild, payload)
            author = message_author(cached)
            deleter = await delete_actor.identify(
                self.bot,
                guild,
                payload.channel_id,
                payload.message_id,
                author,
                getattr(cached, "webhook_id", None),
            )
            user = getattr(cached, "author", None)
            if deleter.target and cached is None:
                # Mesaj önbellekte yoksa yazar yalnızca denetim kaydından öğrenilir.
                user = deleter.target
                author = getattr(user, "id", None)
            media, extras = [], []
            if excerpts(self.bot, guild, cached):
                media, extras = await self.previews.deleted(guild, payload, cached)
                if excerpts(self.bot, guild, cached):
                    extras += message_media.links(cached)
                else:
                    media, extras = [], []
            rows = message_details(self.bot, guild, payload, cached=cached)
            common = {
                "title": "Mesaj silindi",
                "subject_id": author,
                "source_id": payload.channel_id,
                "url": f"https://discord.com/channels/{guild.id}/{payload.channel_id}",
                "color": GRAY,
                "message_user": user,
            }

            # Tek silme için kartı yollar veya var olan grup kartının yerine yazar.
            # Çağıran: Guard.on_raw_message_delete, Guard.on_raw_message_delete.render.
            # Kullandığı: core.audit.audit_event, message_lead.
            async def single(card=None):
                return await audit_event(
                    self.bot,
                    guild,
                    message_lead(payload.message_id, payload.channel_id, author, deleter=deleter),
                    "message",
                    media=media,
                    original_id=payload.message_id,
                    fields=(*rows, *extras),
                    replace=card,
                    **common,
                )

            plain = len(rows) == 1 and not media and not extras
            edited = log_cache.history(self.bot, guild, payload.channel_id, payload.message_id)
            # Eki veya eski sürümü olan mesajın kendi kartı ve düğmeleri kalsın.
            if not author or not plain or len(edited) > 1:
                await single()
                return

            # Gruptaki mesaj sayısına göre tekli ya da birleşik kart hazırlar. delete_groups yeni
            # silme geldikçe çağırır.
            # Çağıran: Guard.on_raw_message_delete.
            # Kullandığı: Guard.on_raw_message_delete.single, core.audit.audit_event, deleter_text,
            # database.logbook.merge.
            async def render(items, card):
                if len(items) == 1:
                    return await single(card)
                sent = await audit_event(
                    self.bot,
                    guild,
                    f"🗑️ <#{payload.channel_id}> · Yazar <@{author}> · {deleter_text(deleter)}",
                    "message",
                    headline=f"{len(items)} mesaj silindi",
                    fields=(
                        (
                            rows[0][0],
                            "\n".join(
                                f"[{datetime.fromtimestamp(x.sent, TR):%H:%M:%S}] {x.text}"
                                for x in items
                            )
                            if rows[0][0] != "İçerik"
                            else rows[0][1],
                        ),
                    ),
                    replace=card,
                    **common,
                )
                if sent and isinstance(sent.id, int):
                    merge(
                        self.bot.store.db,
                        guild.id,
                        sent.id,
                        [x.mid for x in items if x is not items[0]],
                    )
                return sent

            await delete_groups.post(
                self.bot,
                (guild.id, payload.channel_id, author, deleter.user_id, deleter.note, rows[0][0]),
                delete_groups.Item(
                    payload.message_id,
                    int(discord.utils.snowflake_time(payload.message_id).timestamp()),
                    rows[0][1],
                ),
                render,
            )

    # Düzenlenen mesajı yeniden filtreler, sürümünü saklar ve farkı loglar. Yalnızca bağlantı
    # önizlemesi değiştiyse kart üretmez.
    # Çağıran: Discord olayı on_raw_message_edit.
    # Kullandığı: services.message_media.enforce, core.log_cache.restore, core.log_cache.remember,
    # core.audit.audit_event, message_lead ve 2 yer daha.
    @commands.Cog.listener()
    async def on_raw_message_edit(self, payload):
        """Düzenleme olayını erişilebilen verilerle kaydet."""
        if payload.guild_id and self.bot.store.get(payload.guild_id, "notes_channel") == str(
            payload.channel_id
        ):
            return
        if payload.guild_id in self.bot.allowed and "attachments" in payload.data:
            self.previews.prune(payload)
        if (
            payload.guild_id in self.bot.allowed
            and self.bot.store.get(payload.guild_id, "media_only") == str(payload.channel_id)
            and ("content" in payload.data or "attachments" in payload.data)
        ):
            guild = self.bot.get_guild(payload.guild_id)
            ch = guild.get_channel(payload.channel_id) if guild else None
            if ch:
                try:
                    if await message_media.enforce(
                        self.bot, await ch.fetch_message(payload.message_id)
                    ):
                        return
                except discord.HTTPException:
                    return
        cached = getattr(payload, "cached_message", None)
        if (
            payload.guild_id in self.bot.allowed
            and self.bot.intents.message_content
            and "content" in payload.data
            and (guild := self.bot.get_guild(payload.guild_id))
        ):
            cached = log_cache.restore(self.bot, guild, payload)
            log_cache.remember(
                self.bot,
                guild,
                payload.message,
                payload.data["content"],
                payload.message_id,
                payload.channel_id,
            )
        if (
            self.bot.intents.message_content
            and payload.guild_id in self.bot.allowed
            and ("content" in payload.data or "message_snapshots" in payload.data)
        ):
            await self.content_guard.check(payload.message)
        if (
            payload.guild_id in self.bot.allowed
            and self.bot.intents.message_content
            and "content" in payload.data
            and (guild := self.bot.get_guild(payload.guild_id))
        ):
            if (cached and cached.content == payload.data["content"]) or (
                not cached and not payload.data.get("edited_timestamp")
            ):
                return
            await audit_event(
                self.bot,
                guild,
                message_lead(
                    payload.message_id,
                    payload.channel_id,
                    message_author(payload.message) or message_author(cached),
                    edited=True,
                ),
                "message",
                title="Mesaj düzenlendi ↗",
                headline="Mesaj düzenlendi",
                original_id=payload.message_id,
                subject_id=message_author(payload.message) or message_author(cached),
                source_id=payload.channel_id,
                color=ACCENT,
                url=f"https://discord.com/channels/{guild.id}/{payload.channel_id}/{payload.message_id}",
                actor_id=message_author(payload.message) or message_author(cached),
                message_user=getattr(cached, "author", None)
                if cached
                else getattr(payload.message, "author", None),
                fields=message_details(
                    self.bot,
                    guild,
                    payload,
                    payload.data["content"],
                    cached=cached,
                ),
            )

    # Ses geçişini loglar, süreyi sayaca yazar ve özel odaları günceller. Kaydı oda silinmeden önce
    # hazırlar, yoksa kanal bilgisi kaybolur.
    # Çağıran: Discord olayı on_voice_state_update.
    # Kullandığı: services.voice_log.activity, cogs.rooms.reconcile, services.voice_log.transition,
    # services.workflows.fire, register ve 2 yer daha.
    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        """Ses geçişini kaydet ve oda durumunu güncelle."""
        guild = member.guild
        if (
            guild.id in self.bot.allowed
            and not member.bot
            and before.channel
            and before.channel == after.channel
        ):
            voice_log.activity(self.bot.store, member.id, guild.id, before, after)
        if guild.id not in self.bot.allowed or before.channel == after.channel:
            return
        if member.bot:
            if before.channel:
                async with self.room_locks[guild.id]:
                    await reconcile(self.bot.store, before.channel)
            return
        # Oda taşınmadan veya geçici kanal silinmeden önce olayı kaydet.
        store = self.bot.store
        report = voice_log.transition(store, member.id, guild.id, before, after)
        if after.channel and store.get(guild.id, "v10_rules"):
            from services import workflows

            room = after.channel
            size = len(room.voice_states)
            await workflows.fire(
                self.bot,
                guild,
                "voice",
                size,
                room.id,
                f"<#{room.id}> odasında {size} bağlantı var.",
            )
        key = guild.id, member.id
        now = time.monotonic()
        if key in self.voice:
            register(store, guild.id, member.id, "voice", int(now - self.voice.pop(key)))
        if after.channel:
            self.voice[key] = now
        try:
            async with self.room_locks[guild.id]:
                await self.update_rooms(member, before, after)
        finally:
            if report:
                await audit_event(
                    self.bot,
                    guild,
                    kind="voice",
                    subject_id=member.id,
                    source_id=before.channel.id,
                    message_user=member,
                    **report,
                )

    # Özel oda ve içerik itirazı düğmelerini kaydeder. Yeniden başlatmadan önceki mesajlar
    # çalışmayı sürdürür.
    # Çağıran: modül yüklenince discord.py.
    # Kullandığı: cogs.rooms.RoomControls, cogs.content_guard.Appeal.
    async def cog_load(self):
        """Yeniden başlatma sonrası oda ve itiraz düğmelerini tekrar kaydet."""
        self.bot.add_view(RoomControls())
        self.bot.add_view(Appeal())

    # Denetim kaydındaki silme sayılarını başlangıç değeri olarak okur. Silen kişi sonradan sayının
    # artışından bulunur.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: services.delete_actor.baseline.
    @commands.Cog.listener("on_ready")
    async def read_deletion_counts(self):
        """Silme sayaçlarının başlangıç değerlerini al."""
        for guild in self.bot.guilds:
            if guild.id in self.bot.allowed and not guild.unavailable:
                await delete_actor.baseline(self.bot, guild)

    # Bot kapalıyken boşalan veya silinen özel odaları düzeltir, ses kayıtlarını geri yükler.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: services.voice_log.restore, cogs.rooms.forget, cogs.rooms.reconcile.
    @commands.Cog.listener()
    async def on_ready(self):
        """Bağlantı sonrası oda kayıtlarını denetle."""
        for guild in self.bot.guilds:
            if guild.id not in self.bot.allowed or guild.unavailable:
                continue
            store = self.bot.store
            voice_log.restore(store, guild)
            async with self.room_locks[guild.id]:
                keys = list(
                    store.db.execute(
                        "SELECT key FROM preferences WHERE guild=? AND key GLOB 'room:[0-9]*'",
                        (guild.id,),
                    )
                )
                for (key,) in keys:
                    if not key[5:].isdigit():
                        continue
                    cid = int(key[5:])
                    room = guild.get_channel(cid)
                    if room is None:
                        forget(store, guild.id, cid)
                    elif isinstance(room, discord.VoiceChannel):
                        try:
                            await reconcile(store, room)
                        except discord.HTTPException:
                            logging.getLogger(__name__).warning("Oda kontrol edilemedi • %s", cid)

    # Silinen özel odanın sahiplik kaydını kaldırır.
    # Çağıran: Discord olayı on_guild_channel_delete.
    # Kullandığı: cogs.rooms.forget.
    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        """Silinen odanın kaydını temizle."""
        if channel.guild.id in self.bot.allowed:
            forget(self.bot.store, channel.guild.id, channel.id)

    # Giriş kanalına geçen üyeye oda açar veya var olan odasına taşır. Boş kalan odayı kapatır, üye
    # bu sırada ayrılırsa yeni odayı siler.
    # Çağıran: Guard.on_voice_state_update.
    # Kullandığı: cogs.rooms.reconcile, cogs.hub.enabled, cogs.rooms.owned, cogs.rooms.forget,
    # cogs.rooms.restored ve 1 yer daha.
    async def update_rooms(self, member, before, after):
        """Ses hareketine göre özel odaları yönet."""
        guild = member.guild
        store = self.bot.store
        if before.channel:
            await reconcile(store, before.channel)
        if after.channel and store.get(guild.id, f"room:{after.channel.id}"):
            await reconcile(store, after.channel)
            return
        if not after.channel or str(after.channel.id) != store.get(guild.id, "lobby"):
            return
        roles = store.roles(guild.id)
        if not roles or not member.get_role(roles[1]) or store.get(guild.id, "emergency"):
            return
        if (
            not enabled(store, guild.id, "room")
            or not member.voice
            or member.voice.channel != after.channel
        ):
            return
        for cid in owned(store, guild.id, member.id):
            existing = guild.get_channel(cid)
            if existing:
                await member.move_to(existing)
                return
            forget(store, guild.id, cid)
        options, rules = restored(store, guild, member)
        room = await guild.create_voice_channel(
            **{"name": f"{member.display_name} • Oda"} | options,
            category=after.channel.category,
            overwrites=rules
            | {
                guild.default_role: discord.PermissionOverwrite(view_channel=False, connect=False),
                member: discord.PermissionOverwrite(view_channel=True, connect=True),
                guild.me: discord.PermissionOverwrite(
                    view_channel=True, connect=True, manage_channels=True, move_members=True
                ),
            },
        )
        store.put(guild.id, f"room:{room.id}", member.id)
        try:
            if not member.voice or member.voice.channel != after.channel:
                await room.delete(reason="Girişten ayrıldı")
                forget(store, guild.id, room.id)
                return
            await member.move_to(room)
            await send_panel(room, member)
        except discord.HTTPException:
            if not room.voice_states:
                await room.delete()
                store.put(guild.id, f"room:{room.id}", None)
            raise

    # Oda sahibinin seçtiği onaylı üyeye giriş izni verir. Oda yasağı veya davet kilidi varsa izni
    # değiştirmez.
    # Kullandığı: database.store.Denied, cogs.hub.enabled, cogs.rooms.befriend, core.ui.reply.
    async def invite(self, interaction, member: discord.Member):
        """Kendi özel ses odana onaylı bir üyeyi davet eder."""
        guild = interaction.guild
        room = interaction.user.voice and interaction.user.voice.channel
        store = interaction.client.store
        roles = store.roles(guild.id)
        if (
            guild.id not in interaction.client.allowed
            or not room
            or store.get(guild.id, f"room:{room.id}") != str(interaction.user.id)
            or not roles
            or not member.get_role(roles[1])
        ):
            raise Denied("Kendi odandayken onaylı bir üye seç.")
        if (
            member.bot
            or room.overwrites_for(member).connect is False
            or not enabled(store, guild.id, "room")
        ):
            raise Denied("Özel oda ayarını ve üyenin oda yasağını kontrol et.")
        if store.get(guild.id, f"locked_room:{room.id}"):
            raise Denied("Önce /odapaneli üzerinden davet kilidini aç.")
        await room.set_permissions(member, view_channel=True, connect=True)
        befriend(store, guild.id, interaction.user.id, member.id, True)
        await reply(interaction, "Oda erişimi", f"{member.mention} artık odaya katılabilir.")
