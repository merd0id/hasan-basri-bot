"""Zamanlanmış sunucu işleri ve üyelik ödülleri."""

import asyncio
import json
import logging
import os
import re
import secrets
import shutil
import time
from datetime import datetime, timedelta
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands, tasks

from cogs.community import Community
from cogs.controls import invite_rewards
from cogs.hub import View, enabled, module
from cogs.rooms import save, transfer_room
from core.audit import audit_event
from core.loops import resilient
from core.permissions import access
from core.theme import RED
from core.ui import confirm, reply
from database.release import activity_reward, prune
from database.rewards import award_tags
from database.store import Denied
from services import workflows
from services.avatars import member_photo
from services.cards import birthday_card
from services.insights import record_health
from services.publishing import publish_due
from services.ranking import LEVEL_TEXT, LOCAL, Score, level
from services.social_cards import promotion_card

logger = logging.getLogger(__name__)


def active_title(g):
    # Üye listesi eksikken kanal adını düşük bir sayıyla değiştirme.
    """Tüm üyeler yüklenince aktif üye sayısını biçimlendir.

    g bir Discord sunucusudur. Üye önbelleği eksikse None döner.
    """
    counts = active_counts(g)
    if counts is not None:
        return f"🟢 Aktif Üye: {counts[0]}"


def active_counts(g):
    if not g.chunked:
        return None
    members = g.members
    active = sum(
        m.status in (discord.Status.online, discord.Status.idle, discord.Status.dnd)
        for m in members
    )
    return active, len(members)


def count_titles(bot, g, tag):
    """Sayaç türlerinin o andaki değerleri. Durum izni yoksa çevrimiçi sayıları verilmez."""
    counts = {
        "üye": g.member_count,
        "ses": sum(len(c.members) for c in g.voice_channels),
        "boost": g.premium_subscription_count,
        "bot": sum(m.bot for m in g.members),
        "tag": sum(tagged(m, tag) for m in g.members),
    }
    if bot.intents.presences:
        for name, status in [("çevrimiçi", "online"), ("meşgul", "dnd"), ("boşta", "idle")]:
            counts[name] = sum(str(m.status) == status for m in g.members)
        counts["aktif"] = sum(counts[k] for k in ("çevrimiçi", "meşgul", "boşta"))
    return counts


def counter_title(counts, kind, role=None, label=None):
    """Sayaç kanalının adı. Değer bilinmiyorsa None döner."""
    count = len(role.members) if kind == "rol" and role else counts.get(kind)
    if count is None:
        return None
    label = label or (role.name if role and kind == "rol" else kind.capitalize())
    return f"{label} • {count}"[:100]


def roles_text(ids):
    """Rol seçim panelinin metni."""
    return (
        "**Rol seçimi** • Aynı rolü tekrar seçerek bırak. İsim rengini 🎨 düğmesinden değiştir.\n"
        + " ".join(f"<@&{rid}>" for rid in ids[:60])
    )


def level_text(template, member, level):
    """Seviye duyurusunun metni."""
    return template.replace("{üye}", member.mention).replace("{seviye}", str(level))


def validate(store, g, role):
    """Panel rolünün güvenli ve bot rolünün altında olduğunu doğrula."""
    Community.validate(g, role, store.roles(g.id))
    if role >= g.me.top_role:
        raise Denied("Botun rolü seçtiğin rolden yukarıda olmalı.")


def tagged(member, tag):
    """Kozmetik rol için kullanıcı adındaki etiketi ara."""
    return bool(tag and not member.bot and tag.casefold() in member.name.casefold())


def tag_matches(member, gid):
    """Sunucu simgesini metinden değil Discord kimliğinden doğrula."""
    if member.bot:
        return []
    primary = getattr(member, "primary_guild", None)
    matches = []
    if primary and primary.id == gid and primary.identity_enabled is True and primary.tag:
        matches.append("server")
    if any("∮" in (getattr(member, key, None) or "") for key in ("name", "global_name", "nick")):
        matches.append("symbol")
    return matches


class Roles(View):
    def __init__(self):
        """Kalıcı rol seçim menüsünü hazırla."""
        super().__init__(timeout=None)

    @discord.ui.button(label="İsim rengi", emoji="🎨", custom_id="hb:roles:color", row=1)
    async def color(self, i, button):
        from cogs.registration import show_palette

        module(i, "roles")
        await show_palette(i)

    @discord.ui.select(
        cls=discord.ui.RoleSelect, placeholder="Oyun veya topluluk rolü seç", custom_id="hb:roles"
    )
    async def pick(self, i, select):
        """Panelde hâlâ etkin olan rolü üyenin seçimine göre güncelle."""
        store = module(i, "roles")
        role = select.values[0]
        if store.get(i.guild_id, f"role:{role.id}") != "1":
            raise Denied("Bu rol panelde etkin değil.")
        await Community.toggle.callback(i.client.get_cog("Community"), i, role)


class Automation(commands.Cog):
    def __init__(self, bot):
        """Dönemsel işlemler için bot ve veri deposunu bağla."""
        self.bot = bot
        self.s = bot.store
        self.db = self.s.db
        bot.add_view(Roles())

    @commands.Cog.listener()
    async def on_ready(self):
        """Bağlantı hazır olduğunda otomasyon döngüsünü başlat."""
        if not self.tick.is_running():
            self.tick.start()

    def bonuses_enabled(self, g):
        """Etiket ödülü için gereken modülleri birlikte denetle."""
        return (
            g.id in self.bot.allowed
            and self.bot.intents.members
            and all(enabled(self.s, g.id, k) for k in ("tag", "games", "rank"))
        )

    def grant(self, g, member):
        """Üyenin uygun olduğu ödülleri tek seferlik ödeme katmanına ilet."""
        if kinds := tag_matches(member, g.id):
            award_tags(self.db, g.id, member.id, kinds)

    @commands.Cog.listener()
    async def on_member_join(self, member):
        """Üye katıldığında etiket ve isim ödüllerini denetle."""
        if (
            not member.bot
            and member.guild.id in self.bot.allowed
            and self.bot.store.get(member.guild.id, "v10_rules")
        ):
            age = (discord.utils.utcnow() - member.created_at).days
            await workflows.fire(
                self.bot,
                member.guild,
                "young",
                age,
                member.id,
                f"<@{member.id}> sunucuya katıldı. Hesap yaşı {age} gün.",
            )
        if self.bonuses_enabled(member.guild):
            self.grant(member.guild, member)

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        """Sunucuya özgü üye değişikliklerinde ödül koşullarını yeniden denetle."""
        if before.nick != after.nick and self.bonuses_enabled(after.guild):
            self.grant(after.guild, after)

    @commands.Cog.listener()
    async def on_user_update(self, before, after):
        """Hesap değişikliğinde ortak sunuculardaki üyelikleri denetle."""
        if after.bot:
            return
        for g in self.bot.guilds:
            if self.bonuses_enabled(g) and (member := g.get_member(after.id)):
                self.grant(g, member)

    def cog_unload(self):
        """Modül kaldırılırken arka plan işlerini sonlandır."""
        self.tick.cancel()

    async def panel(self, i):
        """İzin verilen oyun rolleri ve isim renkleri için kalıcı bir panel gönderir."""
        access(i, True)
        rows = module(i, "roles").db.execute(
            "SELECT key FROM preferences WHERE guild=? AND key LIKE 'role:%' AND value='1'",
            (i.guild_id,),
        )
        names = [k.split(":")[1] for (k,) in rows]
        if not names:
            raise Denied("Önce /roltanımla kullan.")
        await i.response.send_message(
            roles_text(names),
            view=Roles(),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @ac.command(
        name="rolbilgi",
        description="Rolün rengini, kimliğini, üye sayısını ve yetkilerini gösterir.",
    )
    @ac.describe(rol="İlgili sunucu rolü")
    async def info(self, i, rol: discord.Role):
        """Rolün rengini, kimliğini, üye sayısını ve yetkilerini gösterir."""
        module(i, "roles")
        perms = ", ".join(p for p, v in rol.permissions if v)
        await reply(
            i,
            rol.name,
            f"{rol.id} • {rol.colour} • {len(rol.members)} üye\n<t:{int(rol.created_at.timestamp())}:D>\n{perms or 'Ek izin yok'}",
        )

    @ac.command(
        name="rolyönet",
        description="Kurucu kozmetik rol verir veya kaldırır. Toplu işlemler en fazla 50 üye.",
    )
    @ac.describe(
        rol="İlgili sunucu rolü",
        işlem="Yapılacak işlemi seç",
        üye="İşlem yapılacak sunucu üyesi",
        dakika="Şu andan itibaren dakika cinsinden süre",
        adet="Rastgele seçilecek üye sayısı",
    )
    async def manage(
        self,
        i,
        rol: discord.Role,
        işlem: Literal["ver", "al", "rastgele", "toplu"],
        üye: discord.Member | None = None,
        dakika: ac.Range[int, 1, 43200] | None = None,
        adet: ac.Range[int, 1, 50] = 1,
    ):
        """Kurucu kozmetik rol verir veya kaldırır. Toplu işlemler en fazla 50 üye."""
        g, _, roles = access(i, True)
        validate(module(i, "roles"), g, rol)
        if işlem in ("rastgele", "toplu"):
            pool = [
                m
                for m in g.members
                if not m.bot and m.get_role(roles[1]) and not m.get_role(rol.id)
            ]
            if işlem == "rastgele":
                pool = secrets.SystemRandom().sample(pool, min(len(pool), adet))
            if not 1 <= len(pool) <= 50:
                raise Denied("Uygun üye sayısı 1–50 olmalı.")
            if not await confirm(i, f"{len(pool)} üyeye {rol.name} rolü verilecek."):
                return
            access(i, True)
        elif üye and not üye.bot:
            pool = [üye]
        else:
            raise Denied("Bir üye seç.")
        if not i.response.is_done():
            await i.response.defer(ephemeral=True)
        done = 0
        for m in pool:
            validate(self.s, g, rol)
            args = (g.id, m.id, rol.id)
            if işlem == "al":
                await m.remove_roles(rol)
            else:
                if m.get_role(rol.id):
                    continue
                if dakika:
                    with self.db:
                        self.db.execute(
                            "INSERT OR REPLACE INTO timed_roles VALUES(?,?,?,?)",
                            (*args, int(time.time()) + 60 * dakika),
                        )
                try:
                    await m.add_roles(rol)
                except discord.HTTPException:
                    if dakika:
                        with self.db:
                            self.db.execute(
                                "DELETE FROM timed_roles WHERE guild=? AND user=? AND role=?", args
                            )
                    raise
            if işlem == "al" or not dakika:
                with self.db:
                    self.db.execute(
                        "DELETE FROM timed_roles WHERE guild=? AND user=? AND role=?", args
                    )
            done += 1
        await audit_event(
            self.bot, g, f"Rol {rol.id} • {işlem} • {done} üye", "role", actor_id=i.user.id
        )
        await reply(i, "Rol yönetimi", f"{done} işlem tamamlandı.")

    @ac.command(
        name="oda",
        description="Sahibi olduğun ses odasının adını, kapasitesini veya sahibini değiştirir.",
    )
    @ac.describe(
        isim="Yeni oda adı", limit="Üst sınır, sıfır sınırsız", devret="Odanın yeni sahibi"
    )
    async def room(
        self,
        i,
        isim: ac.Range[str, 1, 70] | None = None,
        limit: ac.Range[int, 0, 99] | None = None,
        devret: discord.Member | None = None,
    ):
        """Sahibi olduğun ses odasının adını, kapasitesini veya sahibini değiştirir."""
        s = module(i, "room")
        room = i.user.voice and i.user.voice.channel
        if not room or s.get(i.guild_id, f"room:{room.id}") != str(i.user.id):
            raise Denied("Kendi özel odanda olmalısın.")
        args = {}
        if isim:
            args["name"] = isim
        if limit is not None:
            args["user_limit"] = limit
        if devret:
            await transfer_room(s, room, devret)
        if args:
            await room.edit(**args)
            # /odapaneli gibi sonraki oda için de sakla. Yazılmayan tercih değişmez.
            keep = {"name": isim, "limit": limit}
            save(s, i.guild_id, i.user.id, **{k: v for k, v in keep.items() if v is not None})
        await reply(
            i, "Özel oda", f"{room.mention} • Sahip <@{s.get(i.guild_id, f'room:{room.id}')}>"
        )

    @ac.command(
        name="tag",
        description="Kullanıcı adında belirli metin olanlara kozmetik rol verir. Boş göndererek kapat.",
    )
    @ac.describe(metin="Kullanıcı adında aranacak metin", rol="İlgili sunucu rolü")
    async def tag(
        self, i, metin: ac.Range[str, 2, 20] | None = None, rol: discord.Role | None = None
    ):
        """Kullanıcı adında belirli metin olanlara kozmetik rol verir. Boş göndererek kapat."""
        g, _, _ = access(i, True)
        if metin:
            validate(self.s, g, rol)
        self.s.put(g.id, "tag", metin)
        self.s.put(g.id, "tag_role", rol.id if metin else None)
        await reply(
            i, "Tag", "Kullanıcı adı eşleşmeleri otomatik güncellenecek." if metin else "Kapatıldı."
        )

    @ac.command(name="taglılar", description="Tag kullanan üyeleri sayfa halinde listeler.")
    @ac.describe(sayfa="Birden başlayan sayfa numarası")
    async def tag_list(self, i, sayfa: ac.Range[int, 1, 10000] = 1):
        """Tag kullanan üyeleri sayfa halinde listeler."""
        tag = module(i, "tag").get(i.guild_id, "tag")
        names = [m.mention for m in i.guild.members if tagged(m, tag)]
        await reply(
            i,
            f"Tag • {len(names)} üye",
            " ".join(names[(sayfa - 1) * 25 : sayfa * 25]) or "Liste boş.",
        )

    @ac.command(
        name="kutlama", description="Kutlama kanalı ve geçici rol ayarlar. Kanal vermeden kapat."
    )
    @ac.describe(kanal="Hedef kanal", rol="İlgili sunucu rolü", mesaj="Üye yerinde {üye} kullan")
    async def birthday(
        self,
        i,
        kanal: discord.TextChannel | None = None,
        rol: discord.Role | None = None,
        mesaj: ac.Range[str, 1, 300] = "İyi ki doğdun {üye}! 🎂",
    ):
        """Kutlama kanalı ve geçici rol ayarlar. Kanal vermeden kapat."""
        g, _, _ = access(i, True)
        if rol:
            validate(self.s, g, rol)
        self.s.put(
            g.id,
            "celebrate",
            json.dumps([kanal.id, rol.id if rol else 0, mesaj]) if kanal else None,
        )
        await reply(i, "Doğum günü", kanal.mention if kanal else "Kapatıldı.")

    @ac.command(name="takvim", description="Yaklaşan 15 doğum gününü gösterir.")
    async def calendar(self, i):
        """Yaklaşan 15 doğum gününü gösterir."""
        today = datetime.now(LOCAL).date()
        rows = module(i, "birthday").db.execute(
            "SELECT key,value FROM preferences WHERE guild=? AND key LIKE 'birthday:%'",
            (i.guild_id,),
        )
        days = {(today + timedelta(days=n)).strftime("%m-%d"): n for n in reversed(range(366))}
        dates = sorted((days[v], k.split(":")[1]) for k, v in rows if v in days)
        await reply(
            i,
            "Yaklaşan doğum günleri",
            "\n".join(f"{(today + timedelta(days=n)):%d.%m} • <@{u}>" for n, u in dates[:15])
            or "Kayıt yok.",
        )

    @ac.command(
        name="sayaç",
        description="Otomatik adlandırılacak ses kanalını seç. Kaldır ile güncellemeyi durdur.",
    )
    @ac.describe(kanal="Hedef kanal", tür="Uygulanacak seçenek", rol="İlgili sunucu rolü")
    async def counter(
        self,
        i,
        kanal: discord.VoiceChannel,
        tür: Literal[
            "üye",
            "ses",
            "boost",
            "bot",
            "tag",
            "rol",
            "çevrimiçi",
            "meşgul",
            "boşta",
            "aktif",
            "aktif-toplam",
            "kaldır",
        ],
        rol: discord.Role | None = None,
    ):
        """Otomatik adlandırılacak ses kanalını seç. Kaldır ile güncellemeyi durdur."""
        access(i, True)
        if (
            tür in ("çevrimiçi", "meşgul", "boşta", "aktif", "aktif-toplam")
            and not self.bot.intents.presences
        ):
            raise Denied("Önce Presence Intent ve ENABLE_PRESENCES=1 etkinleştirilmeli.")
        if tür == "rol" and not rol:
            raise Denied("Rol seç.")
        self.s.put(
            i.guild_id,
            f"counter:{kanal.id}",
            None if tür == "kaldır" else f"{tür}:{rol.id if rol else 0}",
        )
        self.s.put(i.guild_id, f"stat_label:{kanal.id}", None)
        if tür == "aktif-toplam":
            await i.response.defer(ephemeral=True)
            await self.active_counter(i.guild)
        await reply(
            i,
            "Sayaç",
            f"{kanal.mention} • {tür} • Güncelleme aralığı {5 if tür == 'aktif-toplam' else 10} dakika.",
        )

    @ac.command(
        name="kart",
        description="Seviye kartının temasını, renklerini, çerçevesini ve unvanını seçer.",
    )
    @ac.describe(
        unvan="Envanterindeki unvanı gir. Otomatiğe dönmek için - kullan.",
        hareketli="Profilde hareketli ışık efektini aç veya kapat",
        tema="Kartın teması. Özel renklerin korunur.",
        çerçeve="Profil kartının kenar süslemesi",
        xp="XP rengi • #FFD580 · Tema rengine dönmek için -",
        çubuk="XP çubuğunun dış çerçevesi • #99FFCC · Tema rengi için -",
        sıra="Sıralama rengi • #FFFFFF · Tema rengi için -",
    )
    async def card(
        self,
        i,
        tema: Literal["gece", "orman", "okyanus", "günbatımı", "kutup", "lav", "galaksi"],
        hareketli: bool | None = None,
        unvan: ac.Range[str, 1, 40] | None = None,
        xp: str | None = None,
        çubuk: str | None = None,
        sıra: str | None = None,
        çerçeve: Literal["yok", "altın", "buz", "neon"] | None = None,
    ):
        """Seviye kartının temasını, renklerini, çerçevesini ve unvanını seçer."""
        colors = json.loads(self.bot.store.get(i.guild_id, f"palette:{i.user.id}") or "{}")
        for key, value in (("xp", xp), ("bar", çubuk), ("rank", sıra)):
            if value == "-":
                colors.pop(key, None)
            elif value is not None:
                if not re.fullmatch("#?[a-fA-F0-9]{6}", value):
                    raise Denied("Renk için altı haneli bir kod gir. Örneğin #FFDA88.")
                colors[key] = "#" + value.lstrip("#").upper()
        if (
            tema in ("kutup", "lav", "galaksi")
            and not self.db.execute(
                "SELECT 1 FROM inventory WHERE guild=? AND user=? AND item=?",
                (i.guild_id, i.user.id, tema),
            ).fetchone()
        ):
            raise Denied("Önce /market üzerinden bu temayı edin.")
        if (
            unvan
            and unvan != "-"
            and (
                unvan in ("kutup", "lav", "galaksi")
                or not self.db.execute(
                    "SELECT 1 FROM inventory WHERE guild=? AND user=? AND item=?",
                    (i.guild_id, i.user.id, unvan),
                ).fetchone()
            )
        ):
            raise Denied("Envanterinden bir sandık unvanı seç.")
        module(i, "rank").put(i.guild_id, f"theme:{i.user.id}", tema)
        self.bot.store.put(
            i.guild_id, f"palette:{i.user.id}", json.dumps(colors) if colors else None
        )
        if unvan:
            self.bot.store.put(i.guild_id, f"honor:{i.user.id}", None if unvan == "-" else unvan)
        if hareketli is not None:
            self.bot.store.put(i.guild_id, f"animated:{i.user.id}", int(hareketli))
        if çerçeve:
            self.bot.store.put(i.guild_id, f"frame:{i.user.id}", çerçeve)
        await reply(
            i,
            "Kart ayarları",
            f"{tema} • /kullanıcıbilgi ile profilini, /seviye ile seviye kartını gör.",
        )

    @ac.command(
        name="seviyeödül",
        description="Seviye, mesaj, ses, boost veya sezon için kozmetik rol tanımlar. 0 kaldırır.",
    )
    @ac.describe(
        rol="İlgili sunucu rolü",
        ölçüt="Ödülün kazanılma koşulu",
        eşik="Ödül için gereken değer, kaldırmak için sıfır",
    )
    async def reward(
        self,
        i,
        rol: discord.Role,
        ölçüt: Literal["seviye", "mesaj", "dakika", "boost", "sezon"],
        eşik: ac.Range[int, 0, 1000000],
    ):
        """Seviye, mesaj, ses, boost veya sezon için kozmetik rol tanımlar. 0 kaldırır."""
        g, _, _ = access(i, True)
        if eşik:
            validate(self.s, g, rol)
        if ölçüt == "sezon" and eşik > 3:
            raise Denied("Sezon sırası için 1, 2 veya 3 seç.")
        self.s.put(g.id, f"reward:{rol.id}", f"{ölçüt}:{eşik}" if eşik else None)
        await reply(i, "Otomatik rol", f"{rol.mention} • {ölçüt} • {eşik}")

    async def expire(self, g):
        """Süresi dolan geçici rolleri kaldır."""
        for uid, rid in self.db.execute(
            "SELECT user,role FROM timed_roles WHERE guild=? AND expires<=unixepoch()", (g.id,)
        ).fetchall():
            member = g.get_member(uid)
            role = g.get_role(rid)
            if not member and not g.chunked:
                try:
                    member = await g.fetch_member(uid)
                except discord.NotFound:
                    pass
            if member and role and member.get_role(rid):
                try:
                    validate(self.s, g, role)
                    await member.remove_roles(role)
                except (Denied, discord.Forbidden):
                    # Rol sırası veya izin elle düzeltilmeden sonuç değişmez. Dakikada bir
                    # denemek günlüğü doldurur. Saatte bir yeniden dene.
                    logger.warning(
                        "Süreli rol kaldırılamadı, 1 saat sonra yeniden denenecek • %s • %s",
                        g.id,
                        rid,
                    )
                    with self.db:
                        self.db.execute(
                            "UPDATE timed_roles SET expires=unixepoch()+3600 WHERE guild=? AND user=? AND role=? AND expires<=unixepoch()",
                            (g.id, uid, rid),
                        )
                    continue
                except discord.HTTPException:
                    logger.warning("Süreli rol kaldırılamadı • %s • %s", g.id, rid)
                    continue
            with self.db:
                self.db.execute(
                    "DELETE FROM preferences WHERE guild=? AND key=? AND value=?",
                    (g.id, f"quarantine:{uid}", str(rid)),
                )
                self.db.execute(
                    "DELETE FROM timed_roles WHERE guild=? AND user=? AND role=?", (g.id, uid, rid)
                )

    async def active_counter(self, g):
        """Aktif üye kanalını güncelle."""
        if not enabled(self.s, g.id, "counter") or not self.bot.intents.presences:
            return
        raw = os.getenv("ACTIVE_MEMBER_CHANNEL", "")
        if raw.isdecimal() and isinstance(g.get_channel(int(raw)), discord.VoiceChannel):
            marker = f"active_configured:{int(raw)}"
            if not self.s.get(g.id, marker):
                with self.db:
                    self.db.executemany(
                        "INSERT OR REPLACE INTO preferences VALUES(?,?,?)",
                        [(g.id, f"counter:{int(raw)}", "aktif-toplam:0"), (g.id, marker, "1")],
                    )
        rows = self.db.execute(
            "SELECT key FROM preferences WHERE guild=? AND key GLOB 'counter:*' AND value='aktif-toplam:0'",
            (g.id,),
        ).fetchall()
        if not rows:
            return
        counts = active_counts(g)
        if counts is None:
            return
        title = f"🟢 Aktif Üye: {counts[0]}"
        # Kanal adı değişmese de her beş dakikada tek anonim ölçüm tut.
        with self.db:
            self.db.execute(
                "INSERT OR REPLACE INTO presence_samples VALUES(?,unixepoch()/300*300,?,?)",
                (g.id, *counts),
            )
        for (key,) in rows:
            channel = g.get_channel(int(key.split(":")[1]))
            if isinstance(channel, discord.VoiceChannel) and channel.name != title:
                error_key = "counter_error:" + key
                try:
                    await channel.edit(name=title, reason="Aktif üye sayacı")
                except discord.HTTPException as exc:
                    if not self.s.get(g.id, error_key):
                        sent = await audit_event(
                            self.bot,
                            g,
                            f"<#{channel.id}> · Discord hata kodu {exc.code} · Kanalı Yönet iznini kontrol et.",
                            "server",
                            title="Aktif üye sayacı güncellenemedi",
                            color=RED,
                        )
                        if sent:
                            self.s.put(g.id, error_key, 1)
                    continue
                self.s.put(g.id, error_key, None)

    async def counters(self, g):
        """Yapılandırılmış sayaçları yenile."""
        if not enabled(self.s, g.id, "counter"):
            return
        rows = self.db.execute(
            "SELECT key,value FROM preferences WHERE guild=? AND key LIKE 'counter:%' AND value!='aktif-toplam:0'",
            (g.id,),
        ).fetchall()
        if not rows:
            return
        tag = self.s.get(g.id, "tag")
        counts = count_titles(self.bot, g, tag)
        for key, value in rows:
            channel = g.get_channel(int(key.split(":")[1]))
            if not isinstance(channel, discord.VoiceChannel):
                continue
            if value == "aktif:0":
                if (
                    self.bot.intents.presences
                    and (name := active_title(g))
                    and channel.name != name
                ):
                    await channel.edit(name=name)
                continue
            kind, rid = value.split(":")
            role = g.get_role(int(rid))
            title = counter_title(counts, kind, role, self.s.get(g.id, f"stat_label:{channel.id}"))
            if title and channel.name != title:
                await channel.edit(name=title)

    async def sync_role(self, g, m, role, key, wanted):
        """Üyenin rolünü istenen durumla eşitle."""
        prior = int(self.s.get(g.id, key, 0))
        if prior and (not wanted or not role or prior != role.id):
            old = g.get_role(prior)
            if old and m.get_role(prior):
                validate(self.s, g, old)
                await m.remove_roles(old)
            self.s.put(g.id, key, None)
            await audit_event(self.bot, g, f"Otomatik rol kaldırıldı • {m.id} • {prior}", "role")
        if wanted and role and not m.get_role(role.id):
            validate(self.s, g, role)
            await m.add_roles(role)
            self.s.put(g.id, key, role.id)
            await audit_event(self.bot, g, f"Otomatik rol verildi • {m.id} • {role.id}", "role")

    async def invites(self, g):
        """Davet ödüllerini işle."""
        await invite_rewards(self, g)

    async def sample(self, g):
        """Panel için sunucu sağlık ölçümü kaydet."""
        record_health(self.bot, g)

    async def announce(self, g):
        """Zamanı gelen duyuruları yayınla."""
        await publish_due(self.bot, g)

    async def digest(self, g):
        """Açık sunucularda pazartesi raporunu hazırla."""
        if self.s.get(g.id, "weekly_report") != "1":
            return
        now = datetime.now(LOCAL)
        if now.weekday() != 0 or now.hour < 9:
            return
        day = now.date().isoformat()
        if self.s.get(g.id, "report_sent") == day:
            return
        active, messages, seconds = self.db.execute(
            "SELECT count(distinct CASE WHEN messages>0 OR seconds>0 THEN user END),coalesce(sum(messages),0),coalesce(sum(seconds),0) FROM rank_daily WHERE guild=? AND day>=date(?,'-7 days') AND day<?",
            (g.id, day, day),
        ).fetchone()
        prev = self.db.execute(
            "SELECT coalesce(sum(messages),0) FROM rank_daily WHERE guild=? AND day>=date(?,'-14 days') AND day<date(?,'-7 days')",
            (g.id, day, day),
        ).fetchone()[0]
        peak = self.db.execute(
            "SELECT day,sum(messages) FROM rank_daily WHERE guild=? AND day>=date(?,'-7 days') AND day<? GROUP BY day ORDER BY sum(messages) DESC,day LIMIT 1",
            (g.id, day, day),
        ).fetchone()
        if await audit_event(
            self.bot,
            g,
            "Önceki hafta · Pazartesi – Pazar",
            "bot",
            title="Haftalık topluluk raporu",
            fields=(
                ("Aktif üye", active),
                ("Puanlı mesaj", messages),
                ("Önceki haftaya göre", f"{messages - prev:+} mesaj"),
                ("En hareketli gün", f"{peak[0]} · {peak[1]} mesaj" if peak and peak[1] else "—"),
                ("Ses süresi", f"{seconds // 3600} sa {seconds % 3600 // 60} dk"),
            ),
        ):
            self.s.put(g.id, "report_sent", day)

    async def storage(self, g):
        """Disk doluluğunu denetle."""
        disk = shutil.disk_usage(
            self.bot.stop_file.parent if hasattr(self.bot, "stop_file") else "."
        )
        percent = 100 * disk.used // max(1, disk.used + disk.free)
        threshold = max(n for n in (0, 70, 80, 90) if percent >= n)
        # İzleyici yanıt vermezse botun önceki uyarıları otomatik olarak geri gelir.
        try:
            if time.time() - os.stat("/run/hb-monitor/disk-watch").st_mtime < 95:
                threshold = 0
        except OSError:
            pass
        if disk.free < 6 * 1024**3:
            threshold += 100
        if int(self.s.get(g.id, "disk_alert", 0)) == threshold:
            return
        if not threshold or await audit_event(
            self.bot, g, f"Disk kullanımı %{percent} • Boş {disk.free // (1024**3)} GiB", "bot"
        ):
            self.s.put(g.id, "disk_alert", threshold)

    async def coins(self, g):
        """Günlük etkinlikten doğan ödemeleri işle."""
        if not enabled(self.s, g.id, "games"):
            return
        day = datetime.now(LOCAL).date().isoformat()
        for uid, xp in self.db.execute(
            "SELECT user,messages*10+adjustment+seconds/30 FROM rank_daily WHERE guild=? AND day=?",
            (g.id, day),
        ).fetchall():
            if xp >= 50:
                activity_reward(self.db, g.id, uid, day, xp)

    async def members(self, g):
        """Mevcut üyeleri ödül ve rol koşulları için tara."""
        if not self.bot.intents.members:
            return
        # İlk açılışta mevcut üyeleri de tara. Kozmetik rol yapılandırması zorunlu değil.
        if self.bonuses_enabled(g):
            for member in g.members:
                self.grant(g, member)
        tag = self.s.get(g.id, "tag") if enabled(self.s, g.id, "tag") else None
        tagrole = g.get_role(int(self.s.get(g.id, "tag_role", 0)))
        cid, rid, text = json.loads(self.s.get(g.id, "celebrate", "[0,0,null]"))
        today = datetime.now(LOCAL).date()
        settings = dict(
            self.db.execute(
                "SELECT key,value FROM preferences WHERE guild=? AND (key LIKE 'birthday:%' OR key LIKE 'reward:%' OR key LIKE 'auto:%')",
                (g.id,),
            )
        )
        rewards = [
            (g.get_role(int(k[7:])), v.split(":"))
            for k, v in settings.items()
            if k.startswith("reward:")
        ]
        ranks = self.bot.get_cog("Ranks")
        level_channel = g.get_channel(int(self.s.get(g.id, "level_channel", 0)))
        rank_enabled = enabled(self.s, g.id, "rank")
        scores = (
            {s.user: s for s in ranks.data.scores(g.id)}
            if (rewards or level_channel) and rank_enabled
            else {}
        )
        celebrate = enabled(self.s, g.id, "birthday")
        if not (tag or cid or settings or level_channel):
            return
        previous = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        places = dict(
            self.db.execute(
                "SELECT user,place FROM podium WHERE guild=? AND month=?", (g.id, previous)
            )
        )
        for m in g.members:
            if m.bot:
                continue
            key = f"auto:tag:{m.id}"
            if tag or key in settings:
                await self.sync_role(g, m, tagrole, key, tagged(m, tag))
            bday = cid and celebrate and settings.get(f"birthday:{m.id}") == today.strftime("%m-%d")
            key = f"auto:birth:{m.id}"
            if bday or key in settings:
                await self.sync_role(g, m, g.get_role(rid), key, bday)
            if bday and self.s.get(g.id, f"wish:{m.id}") != str(today) and g.get_channel(cid):
                channel = g.get_channel(cid)
                extras = {}
                if hasattr(m, "display_name") and channel.permissions_for(g.me).attach_files:
                    picture = await asyncio.to_thread(
                        birthday_card, m.display_name, await member_photo(m, 256)
                    )
                    extras["file"] = discord.File(picture, filename="kutlama.png")
                await channel.send(
                    text.replace("{üye}", m.mention),
                    **extras,
                    allowed_mentions=discord.AllowedMentions(users=[m]),
                )
                self.s.put(g.id, f"wish:{m.id}", today)
            score = scores.get(m.id, Score(m.id))
            if level_channel and rank_enabled:
                key = f"last_level:{m.id}"
                old = self.s.get(g.id, key)
                current_level = level(score.xp)
                if old and int(old) < current_level:
                    msg = self.s.get(g.id, "level_text", LEVEL_TEXT)
                    extras = {}
                    if (
                        hasattr(m, "display_name")
                        and level_channel.permissions_for(g.me).attach_files
                    ):
                        try:
                            picture = await asyncio.to_thread(
                                promotion_card,
                                m.display_name,
                                int(old),
                                current_level,
                                score.xp,
                                await member_photo(m, 256),
                            )
                            extras["file"] = discord.File(
                                picture,
                                filename="seviye.png",
                                description=f"Seviye {current_level} · {score.xp} XP",
                            )
                        except (ValueError, OSError):
                            pass  # Görsel üretilemese de duyuru metni gönderilir.
                    await level_channel.send(
                        level_text(msg, m, current_level),
                        **extras,
                        allowed_mentions=discord.AllowedMentions(users=[m]),
                    )
                if old != str(current_level):
                    self.s.put(g.id, key, current_level)
            if (rewards or level_channel) and rank_enabled:
                for role, (metric, n) in rewards:
                    if not role:
                        continue
                    current = {
                        "seviye": level(score.xp),
                        "mesaj": score.messages,
                        "dakika": score.seconds // 60,
                        "boost": int(bool(m.premium_since)),
                        "sezon": places.get(m.id, 0),
                    }[metric]
                    await self.sync_role(
                        g,
                        m,
                        role,
                        f"auto:rank:{m.id}:{role.id}",
                        current == int(n) if metric == "sezon" else current >= int(n),
                    )

    async def pending_tickets(self, g):
        await workflows.waiting(self.bot, g)

    @tasks.loop(minutes=1)
    @resilient
    async def tick(self):
        """Sunucu başına dönemsel görevleri çalıştır."""
        if not self.bot.is_ready():
            return
        if self.tick.current_loop % 60 == 0:
            try:
                prune(self.db)
            except Exception:
                logger.exception("Süreli kayıt temizliği başarısız.")
        for g in self.bot.guilds:
            if g.unavailable or g.id not in self.bot.allowed:
                continue
            jobs = [self.expire, self.announce, self.pending_tickets]
            if self.tick.current_loop % 10 == 0:
                jobs.append(self.sample)
            if self.tick.current_loop % 5 == 0:
                jobs.extend([self.active_counter, self.coins, self.invites])
                jobs.append(self.members)
            if self.tick.current_loop % 10 == 0:
                jobs.extend([self.counters, self.storage, self.digest])
            for job in jobs:
                try:
                    await job(g)
                except Exception:
                    logger.exception("Otomasyon • %s • %s", g.id, job.__name__)
