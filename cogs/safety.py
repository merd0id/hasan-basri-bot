"""Denetim kayıtları, sohbet filtreleri ve davet eşleştirme."""

import asyncio
import re
import time
from collections import defaultdict, deque
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.content_guard import require_log
from cogs.hub import enabled, module
from core.audit import audit_event, profile
from core.permissions import access
from core.ui import reply
from database.store import Denied


def attribution(before, after):
    """Davet listesi sabitse ve tek kod bir kez kullanılmışsa davet edeni döndür."""
    changes = [
        (uses - before[code][0], owner)
        for code, (uses, owner) in after.items()
        if code in before and uses > before[code][0]
    ]
    if len(changes) == 1 and changes[0][0] == 1 and before.keys() == after.keys():
        return changes[0][1]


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


class Safety(commands.Cog):
    def __init__(self, bot):
        """Davet kullanımını karşılaştırmak için önbellek oluştur."""
        self.bot = bot
        self.s = bot.store
        self.cache = {}
        self.locks = defaultdict(asyncio.Lock)
        self.actions = defaultdict(lambda: deque(maxlen=100))

    @ac.command(
        name="filtre",
        description="Sohbet ve yetişkin içerik filtrelerini ayarlar. NSFW denetimi bağımsızdır.",
    )
    @ac.describe(
        büyükharf="En az 10 harf içeren mesajlarda büyük harf yüzdesi",
        emoji="Mesaj başına engellenecek emoji sayısı",
        bağlantı="Web bağlantılarını engelle",
        muaf="Sohbet filtrelerinden muaf rol, yetişkin içerik denetimini etkilemez",
        nsfw="Normal kanallarda yetişkin bağlantılarını ve görsel eklerini denetle",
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
        guild, _, _ = access(i, True)
        gid = guild.id
        if nsfw in ("izle", "kaldır"):
            require_log(i.client, guild)
        if alanlar is not None:
            domains = [] if alanlar.strip() == "-" else alanlar.lower().split()
            if any(not re.fullmatch(r"(?:[a-z0-9-]{1,63}\.)+[a-z]{2,63}", d) for d in domains):
                raise Denied("Yalnız alan adı gir. Örnek • site.example")
            self.s.put(gid, "nsfw_domains", " ".join(domains))
        if nsfw is not None:
            self.s.put(gid, "nsfw", nsfw)
        if any(v is not None for v in (büyükharf, emoji, bağlantı, muaf)) or (
            nsfw is None and alanlar is None
        ):
            for k, v in [
                ("caps", büyükharf or 0),
                ("emoji", emoji or 0),
                ("links", int(bool(bağlantı))),
                ("filter_exempt", muaf.id if muaf else 0),
            ]:
                self.s.put(gid, k, v)
        mode = self.s.get(gid, "nsfw", "kapalı")
        await reply(
            i,
            "Filtreler",
            f"Yetişkin içerik • {mode} · Ek alan adı {len(self.s.get(gid, 'nsfw_domains', '').split())}\nBüyük harf %{self.s.get(gid, 'caps', 0)} • Emoji {self.s.get(gid, 'emoji', 0)} • Bağlantı {self.s.get(gid, 'links', 0)}",
        )
        if nsfw or alanlar:
            await audit_event(
                i.client, guild, f"İçerik filtresi • {mode}", "bot", actor_id=i.user.id
            )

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

    @commands.Cog.listener()
    async def on_audit_log_entry_create(self, entry):
        """Yeni denetim olayını güvenlik kurallarına göre değerlendir."""
        g = entry.guild
        if g.id not in self.bot.allowed:
            return
        # Discord silme kayıtlarını gruplayabilir. Tek bir mesajla eşleştirme.
        if entry.action.name in ("message_delete", "message_bulk_delete"):
            bulk = entry.action.name == "message_bulk_delete"
            channel = entry.target if bulk else getattr(entry.extra, "channel", None)
            fields = []
            if not bulk:
                fields.append(("Mesaj yazarı", profile(getattr(entry.target, "id", None))))
            if channel:
                fields.append(("Kanal", f"<#{channel.id}>"))
            fields.append(("Mesaj sayısı", getattr(entry.extra, "count", "—")))
            await audit_event(
                self.bot,
                g,
                "Discord denetim kaydı · Tekil mesaj kimliği sağlanmıyor.",
                "message",
                title="Toplu silme kaydı" if bulk else "Yetkili silme kaydı",
                color=0xF59E0B,
                actor_id=entry.user_id,
                fields=fields,
            )
            return
        action = entry.action.name.replace("member_role_update", "role_assignment")
        kind = {
            "channel": "kanal",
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
        await audit_event(
            self.bot,
            g,
            "",
            "role" if action == "role_assignment" else "server",
            actor_id=uid,
            title={
                "role_assignment": "Üye rolleri değişti",
                "ban": "Üye yasaklandı",
                "kick": "Üye atıldı",
                "channel_create": "Kanal oluşturuldu",
                "channel_update": "Kanal güncellendi",
                "channel_delete": "Kanal silindi",
                "role_update": "Rol güncellendi",
                "role_create": "Rol oluşturuldu",
                "role_delete": "Rol silindi",
                "bot_add": "Bot eklendi",
            }.get(action, action.replace("_", " ").capitalize()),
            fields=(
                (
                    "Hedef",
                    profile(entry.target.id)
                    if entry.target and action in ("role_assignment", "ban", "kick", "bot_add")
                    else getattr(entry.target, "id", "—"),
                ),
            ),
        )
        limit = int(self.s.get(g.id, "limit:" + kind, 0))
        actor = g.get_member(uid) if uid else None
        exempt = int(self.s.get(g.id, "audit_exempt", 0))
        if uid in (g.owner_id, self.bot.user.id) or (exempt and actor and actor.get_role(exempt)):
            return
        if uid and limit and enabled(self.s, g.id, "guard"):
            q = self.actions[g.id, uid, kind]
            now = time.monotonic()
            while q and q[0] < now - 60:
                q.popleft()
            q.append(now)
            if len(q) >= limit:
                q.clear()
                if self.s.get(g.id, "auto_emergency") == "1":
                    self.s.put(g.id, "emergency", 1)
                    await audit_event(self.bot, g, "Limit nedeniyle acil durum açıldı • /acildurum")
                await audit_event(
                    self.bot, g, f"⚠️ {uid} • 60 saniyede {limit} {kind} işlemi", "moderation"
                )

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        """Değişen takma adı üye loguna bildir."""
        if before.nick != after.nick and after.guild.id in self.bot.allowed:
            await audit_event(self.bot, after.guild, f"Takma ad değişti • {after.id}", "member")

    def active(self, g):
        """Sunucunun davet takibine uygunluğunu denetle."""
        return (
            g.id in self.bot.allowed
            and enabled(self.s, g.id, "invites")
            and self.s.get(g.id, "track") == "1"
        )

    async def snapshot(self, g):
        """Davet kullanım sayılarını karşılaştırma için al."""
        invites = await g.invites()
        return {v.code: (v.uses or 0, v.inviter.id if v.inviter else None) for v in invites}

    @commands.Cog.listener()
    async def on_ready(self):
        """İlk davet sayılarını yükle."""
        for g in self.bot.guilds:
            if self.active(g):
                try:
                    self.cache[g.id] = await self.snapshot(g)
                except discord.HTTPException:
                    self.cache.pop(g.id, None)

    @ac.command(
        name="davetayar", description="Davet takibini, hedefini ve üyeye ek bonusu düzenler."
    )
    @ac.describe(
        etkin="Davet hareketlerini izle",
        hedef="Üye başına hedeflenen davet sayısı",
        üye="İşlem yapılacak sunucu üyesi",
        bonus="Seçilen üyenin yeni bonus miktarı",
    )
    async def configure(
        self,
        i,
        etkin: bool,
        hedef: ac.Range[int, 0, 100000] = 0,
        üye: discord.Member | None = None,
        bonus: ac.Range[int, 0, 10000] = 0,
    ):
        """Davet takibini, hedefini ve üyeye ek bonusu düzenler."""
        g, _, _ = access(i, True)
        if etkin:
            if not self.bot.intents.members:
                raise Denied("Üye olaylarını etkinleştir.")
            self.cache[g.id] = await self.snapshot(g)
        self.s.put(g.id, "track", int(etkin))
        self.s.put(g.id, "goal", hedef)
        if üye:
            self.s.put(g.id, f"bonus:{üye.id}", bonus)
        await reply(i, "Davet ayarları", f"Etkin • {etkin} / Hedef • {hedef}")

    @commands.Cog.listener()
    async def on_invite_create(self, invite):
        """Yeni daveti takibe al."""
        if invite.guild and invite.guild.id in self.cache:
            self.cache[invite.guild.id][invite.code] = (
                invite.uses or 0,
                invite.inviter.id if invite.inviter else None,
            )

    @commands.Cog.listener()
    async def on_member_join(self, member):
        """Katılımı davet kullanımındaki değişimle eşleştir."""
        g = member.guild
        if not self.active(g) or member.bot:
            return
        async with self.locks[g.id]:
            old = self.cache.pop(g.id, {})
            try:
                new = await self.snapshot(g)
            except discord.HTTPException:
                new = {}
            self.cache[g.id] = new
            uid = attribution(old, new)
            if uid and (discord.utils.utcnow() - member.created_at).days < 2:
                await audit_event(
                    self.bot, g, f"Yeni hesap • {member.id} • Davet ödülüne sayılmadı", "invite"
                )
                uid = None
            if uid and uid != member.id:
                with self.s.db:
                    self.s.db.execute(
                        "INSERT OR REPLACE INTO invitations VALUES(?,?,?,1)", (g.id, member.id, uid)
                    )
            await audit_event(
                self.bot, g, f"Katılım {member.id} • Olası davet eden {uid or 'belirsiz'}", "invite"
            )

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        """Ayrılan üyeyi davet istatistiğine işle."""
        if member.guild.id in self.bot.allowed:
            with self.s.db:
                self.s.db.execute(
                    "UPDATE invitations SET active=0 WHERE guild=? AND user=?",
                    (member.guild.id, member.id),
                )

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
        await reply(
            i,
            "Tahmini davetler",
            f"Toplam {total} • Ayrılan {total - active} • Bonus {bonus} • Net {active + bonus}\nHedef {goal} • Kalan {max(0, goal - active - bonus)}\n\nAktif davet sıralaması\n{board}",
        )
