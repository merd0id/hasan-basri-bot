"""Discord tarafından engellenen mesajları tekilleştir, bildir ve gerektiğinde sustur."""

import asyncio
import logging
import time
from datetime import timedelta

import discord
from discord.ext import commands, tasks

from core.audit import destination, usable
from core.log_cache import masked, permitted
from core.loops import resilient
from core.permissions import staff_level
from core.theme import ORANGE, RED
from database.store import Denied
from services import automod

log = logging.getLogger(__name__)


# AutoMod kayıtları için yetkililere özel kanal bulur veya oluşturur. Aynı adlı birden çok kanal
# varsa yanlış seçim yapmamak için dokunmaz.
# Çağıran: AutoModerator.refresh.
# Kullandığı: core.audit.usable, core.audit.destination.
async def ensure_log(bot, g):
    store = bot.store
    if store.get(g.id, "automod:log"):
        return
    matches = [c for c in g.text_channels if c.name == "automod-log"]
    if matches:
        if len(matches) == 1 and usable(matches[0], g, store):
            store.put(g.id, "automod:log", str(matches[0].id))
        return
    if not g.me.guild_permissions.manage_channels:
        return
    source, _ = destination(bot, g, "moderation")
    overwrites = {
        g.default_role: discord.PermissionOverwrite(view_channel=False),
        g.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True),
    }
    roles = store.roles(g.id)
    if roles and (mod := g.get_role(roles[0])) and mod != g.default_role:
        overwrites[mod] = discord.PermissionOverwrite(
            view_channel=True, read_message_history=True, send_messages=False
        )
    channel = await g.create_text_channel(
        "automod-log",
        category=source.category if source else None,
        overwrites=overwrites,
        reason="Özel AutoMod ihlal kayıtları",
    )
    store.put(g.id, "automod:log", str(channel.id))


# Engellenen mesajın sahibine uyarı veya kısa susturma uygular ve özel mesaj yollar. Yetkilileri
# cezalandırmaz, susturmayı vaka olarak kaydeder.
# Çağıran: AutoModerator.on_automod_action.
# Kullandığı: core.permissions.staff_level, database.store.Store.reserve, database.store.Denied.
async def respond(store, g, uid, number, kind):
    try:
        member = await g.fetch_member(uid)
    except discord.HTTPException:
        return "Üyeye erişilemedi"
    p = member.guild_permissions
    if (
        member.bot
        or p.manage_guild
        or p.administrator
        or p.moderate_members
        or staff_level(store, g, member)
    ):
        return "Yetkili veya bot · ceza yok"
    minutes = int(store.get(g.id, "automod:minutes", "5"))
    outcome = "Uyarı"
    reason = "AutoMod · " + automod.RULES[kind][0]
    if number >= 2 and minutes:
        if member.is_timed_out():
            return "Mevcut susturma korundu"
        if (
            not g.me.guild_permissions.moderate_members
            or member.top_role >= g.me.top_role
            or store.get(g.id, "emergency")
        ):
            outcome = "Uyarı · yetki veya acil durum sınırı"
        else:
            try:
                case = store.reserve(g.id, g.me.id, uid, "timeout", reason)
            except Denied:
                outcome = "Uyarı · ceza limiti"
            else:
                try:
                    await member.timeout(timedelta(minutes=minutes), reason=f"#{case} · {reason}")
                except (discord.HTTPException, TimeoutError):
                    store.finish(case, "unknown")
                    outcome = "Susturma doğrulanamadı"
                else:
                    store.finish(case, "completed")
                    outcome = f"{minutes} dk susturma"
    try:
        await member.send(
            f"🛡️ **{g.name}** • {reason}\nMesajın engellendi. Son 24 saatte {number} ihlal. {outcome}."
            + (
                f" Tekrarında {minutes} dakika susturma uygulanabilir."
                if minutes and number == 1
                else ""
            ),
            allowed_mentions=discord.AllowedMentions.none(),
        )
    except discord.HTTPException:
        outcome += " · DM iletilemedi"
    return outcome


# Discord AutoMod olaylarını log, uyarı ve ceza kurallarına bağlar. Davet izin listesini de
# sunucunun davetleriyle eşitler.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class AutoModerator(commands.Cog):
    # Yinelenen olayları, üye kilitlerini ve yeniden eşitlenecek sunucuları bellekte tutar.
    def __init__(self, bot):
        self.bot = bot
        self.recent = {}
        self.locks = [asyncio.Lock() for _ in range(32)]
        self.dirty = set()

    # Bileşen kaldırılırken davet eşitleme döngüsünü durdurur.
    # Çağıran: modül kaldırılınca discord.py.
    # Kullandığı: AutoModerator.refresh.
    def cog_unload(self):
        self.refresh.cancel()

    # Bütün etkin sunucuları eşitleme sırasına koyar ve döngüyü bir kez başlatır.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: AutoModerator.refresh.
    @commands.Cog.listener()
    async def on_ready(self):
        self.dirty.update(self.bot.allowed)
        if not self.refresh.is_running():
            self.refresh.start()

    # Yeni davet açılınca sunucuyu eşitleme sırasına koyar. Sunucunun kendi daveti filtreye
    # takılmaz.
    # Çağıran: Discord olayı on_invite_create.
    @commands.Cog.listener()
    async def on_invite_create(self, invite):
        if invite.guild:
            self.dirty.add(invite.guild.id)

    # Silinen daveti izin listesinden çıkarmak için sunucuyu yeniden eşitleme sırasına koyar.
    # Çağıran: Discord olayı on_invite_delete.
    @commands.Cog.listener()
    async def on_invite_delete(self, invite):
        if invite.guild:
            self.dirty.add(invite.guild.id)

    # Bekleyen sunucularda log kanalını ve davet muafiyetini günceller. Değişiklik olmasa da on beş
    # dakikada bir denetler.
    # Çağıran: zamanlayıcı (seconds=30), AutoModerator.cog_unload, AutoModerator.on_ready.
    # Kullandığı: ensure_log, services.automod.find, services.automod.sync_invites.
    @tasks.loop(seconds=30)
    @resilient
    async def refresh(self):
        bot = self.bot
        if not bot.is_ready():
            return
        for gid in bot.allowed:
            if self.refresh.current_loop % 30 and gid not in self.dirty:
                continue
            g = bot.get_guild(gid)
            if not g or g.unavailable or not g.me:
                continue
            self.dirty.discard(gid)
            try:
                await ensure_log(bot, g)
            except (discord.HTTPException, TimeoutError):
                log.warning("AutoMod log kanalı oluşturulamadı · %s", gid)
            try:
                async with bot.automod_lock:
                    rule = automod.find(g, await g.fetch_automod_rules(), "invite")
                    count = await automod.sync_invites(g, bot.store, rule)
                    status = (
                        f"{count} yerel davet bağlantısı muaf"
                        if count is not None
                        else "Davet filtresi kapalı"
                    )
            except (discord.HTTPException, TimeoutError):
                status = "Davetler eşitlenemedi. Bot izinlerini kontrol et."
            if bot.store.get(gid, "automod:sync") != status:
                bot.store.put(gid, "automod:sync", status)

    # Engellenen mesajı bir kez kaydeder, tekrar sayısına göre respond işlevini çağırır ve log
    # kartı yollar. Discord aynı mesaj için birden çok olay gönderebildiğinden tekilleştirme
    # gerekir.
    # Çağıran: Discord olayı on_automod_action.
    # Kullandığı: services.automod.find, core.log_cache.permitted, core.log_cache.masked, respond,
    # core.audit.usable.
    @commands.Cog.listener()
    async def on_automod_action(self, event):
        bot = self.bot
        gid, uid, cid = event.guild_id, event.user_id, event.channel_id
        if (
            gid not in bot.allowed
            or not cid
            or event.action.type != discord.AutoModRuleActionType.block_message
        ):
            return
        g = bot.get_guild(gid)
        if not g or g.unavailable or not g.me or bot.store.get(gid, "notes_channel") == str(cid):
            return
        async with self.locks[uid % len(self.locks)]:
            now = time.monotonic()
            key = (gid, uid, cid, event.message_id or hash(event.content))
            if self.recent.get(key, 0) > now:
                return
            try:
                rule = await g.fetch_automod_rule(event.rule_id)
            except discord.HTTPException:
                return
            kind = next((k for k in automod.RULES if automod.find(g, [rule], k)), None)
            if not kind:
                return
            self.recent = {k: v for k, v in self.recent.items() if v > now}
            self.recent[key] = now + (300 if event.message_id else 3)
            access = permitted(bot, g, cid)
            text = masked(event.content)[:900] if access and event.content else None
            db = bot.store.db
            with db:
                row = db.execute(
                    "INSERT INTO hb_automod(guild,actor,source,kind,body,nsfw) VALUES(?,?,?,?,?,?)",
                    (gid, uid, cid, kind, text, bool(access and access[1])),
                ).lastrowid
                number = db.execute(
                    "SELECT count(*) FROM hb_automod WHERE guild=? AND actor=? AND stamp>unixepoch()-86400",
                    (gid, uid),
                ).fetchone()[0]
            result = await respond(bot.store, g, uid, number, kind)
            with db:
                db.execute("UPDATE hb_automod SET outcome=? WHERE id=?", (result, row))
            target = g.get_channel(int(bot.store.get(gid, "automod:log", "0")))
            if not usable(target, g, bot.store):
                return
            card = discord.Embed(
                title="🛡️ " + automod.RULES[kind][0],
                description=f"<@{uid}> • <#{cid}>",
                colour=ORANGE if number == 1 else RED,
                timestamp=discord.utils.utcnow(),
            )
            if text and permitted(bot, g, cid):
                card.add_field(
                    name="Engellenen mesaj",
                    value=chr(96) * 3 + "\n" + text.replace(chr(96), "ˋ") + "\n" + chr(96) * 3,
                    inline=False,
                )
            card.add_field(name="Son 24 saat", value=f"{number} ihlal")
            card.add_field(name="İşlem", value=result)
            card.set_footer(text=f"Hasan Basri • AutoMod #{row}")
            try:
                await target.send(embed=card, allowed_mentions=discord.AllowedMentions.none())
            except discord.HTTPException:
                log.warning("AutoMod kartı gönderilemedi · %s", gid)
