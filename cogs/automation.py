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
from cogs.duel import refund
from cogs.hub import View, enabled, module
from core import suggest
from core.audit import audit_event
from core.audit_details import permission_name
from core.loops import resilient
from core.permissions import access
from core.theme import RED
from core.ui import confirm, reply
from core.when import minutes_between
from database.release import activity_reward, prune
from database.rewards import award_tags
from database.store import Denied
from services import (
    auto_colors,
    color_access,
    designer,
    member_facts,
    notices,
    staff_team,
    timers,
    vakit,
    vip,
    workflows,
)
from services.avatars import member_photo
from services.cards import birthday_card
from services.insights import record_health
from services.publishing import publish_due
from services.ranking import LEVEL_TEXT, LOCAL, Score, birthdays, level
from services.registration import remind
from services.role_looks import level_settings, tier
from services.social_cards import promotion_card

logger = logging.getLogger(__name__)
BIRTHDAY_TEXT = "İyi ki doğdun {üye}! 🎂"


# Aktif üye sayacının kanal adını üretir. Sayaç önizlemesi de aynı biçimi kullanır.
# Çağıran: Automation.counters, services.previews.counter.show.
# Kullandığı: active_counts.
def active_title(g):
    # Üye listesi eksikken kanal adını düşük bir sayıyla değiştirme.
    """Tüm üyeler yüklenince aktif üye sayısını biçimlendir.

    g bir Discord sunucusudur. Üye önbelleği eksikse None döner.
    """
    counts = active_counts(g)
    if counts is not None:
        return f"🟢 Aktif Üye: {counts[0]}"


# Çevrimiçi, boşta ve meşgul üyeleri sayar, toplam üye sayısıyla döndürür. Üye listesi eksikse
# yanlış düşük sayı vermemek için boş kalır.
# Çağıran: active_title, Automation.active_counter.
def active_counts(g):
    if not g.chunked:
        return None
    members = g.members
    active = sum(
        m.status in (discord.Status.online, discord.Status.idle, discord.Status.dnd)
        for m in members
    )
    return active, len(members)


# Sayaç kanallarının ihtiyaç duyduğu bütün değerleri tek turda hesaplar. Her kanal için üyeler
# yeniden sayılmaz.
# Çağıran: Automation.counters, services.previews.counter.
# Kullandığı: tagged.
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


# Sayaç türünü, isteğe bağlı rolü ve etiketi kanal adına çevirir. Gerçek güncelleme ve önizleme
# aynı adı üretir.
# Çağıran: Automation.counters, services.previews.counter.show.
def counter_title(counts, kind, role=None, label=None):
    """Sayaç kanalının adı. Değer bilinmiyorsa None döner."""
    count = len(role.members) if kind == "rol" and role else counts.get(kind)
    if count is None:
        return None
    label = label or (role.name if role and kind == "rol" else kind.capitalize())
    return f"{label} • {count}"[:100]


# Rol seçim mesajının açıklamasını ve rol etiketlerini hazırlar. Mesaj sınırı aşılmasın diye en çok
# altmış rol yazar.
# Çağıran: Automation.panel, services.previews.role_menu.
def roles_text(ids):
    """Rol seçim panelinin metni."""
    return (
        "**Rol seçimi** • Aynı rolü tekrar seçerek bırak. İsim rengini 🎨 düğmesinden değiştir.\n"
        + " ".join(f"<@&{rid}>" for rid in ids[:60])
    )


# Kurucunun duyuru şablonuna üye etiketini ve seviyeyi yerleştirir. Ranks duyurusu ve önizleme bunu
# kullanır.
# Çağıran: Automation.members, services.previews.promotion.
def level_text(template, member, level):
    """Seviye duyurusunun metni."""
    return template.replace("{üye}", member.mention).replace("{seviye}", str(level))


# Rolün ek yetki taşımadığını ve bot tarafından yönetilebildiğini doğrular. Ödül, market ve süreli
# rol işlemleri vermeden önce bunu çağırır.
# Çağıran: Automation.manage, Automation.tag, Automation.birthday, Automation.reward ve 12 yer
# daha.
# Kullandığı: cogs.community.Community.validate, cogs.community.Community, database.store.Denied.
def validate(store, g, role):
    """Panel rolünün güvenli ve bot rolünün altında olduğunu doğrula."""
    from services.club import reserved

    if reserved(store, g.id, role.id):
        raise Denied("Topluluk rollerini yalnızca kendi panelinden yönet.")
    Community.validate(g, role, store.roles(g.id))
    if role >= g.me.top_role:
        raise Denied("Botun rolü seçtiğin rolden yukarıda olmalı.")


# Üyenin kullanıcı adında ayarlanan etiketi büyük küçük harf ayırmadan arar. Bot hesapları etiket
# rolü almaz.
# Çağıran: count_titles, Automation.tag_list, Automation.members.
def tagged(member, tag):
    """Kozmetik rol için kullanıcı adındaki etiketi ara."""
    return bool(tag and not member.bot and tag.casefold() in member.name.casefold())


# Üyenin sunucu etiketi veya simge ödülüne uygun olup olmadığını bulur. Dönen türler award_tags ile
# bir kez ödenir.
# Çağıran: Automation.grant.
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


# Rol seçme menüsü ve isim rengi düğmesini taşıyan kalıcı görünümdür. Bot yeniden başlasa da eski
# panel mesajı çalışır.
# Kullanan: Automation, Automation.panel, services.previews.role_menu.
# Temel sınıf: View.
class Roles(View):
    # Görünümü süresiz kurar. Kalıcı menü kimliklerinin çalışması için süre sınırı kaldırılır.
    def __init__(self):
        """Kalıcı rol seçim menüsünü hazırla."""
        super().__init__(timeout=None)

    # Üyeye kişisel renk seçme ekranını açar. Renk kuralları kayıt bileşenindeki ortak işlevde
    # kalır.
    # Çağıran: düğmeye basılması.
    # Kullandığı: cogs.hub.module, cogs.registration.show_palette.
    @discord.ui.button(label="İsim rengi", emoji="🎨", custom_id="hb:roles:color", row=1)
    async def color(self, i, button):
        from cogs.registration import show_palette

        module(i, "roles")
        await show_palette(i)

    # Seçilen rolün panelde hâlâ açık olduğunu doğrulayıp Community üzerinden ekler veya kaldırır.
    # Çağıran: menüden seçim.
    # Kullandığı: cogs.hub.module, database.store.Denied, cogs.community.Community.toggle,
    # cogs.community.Community.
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


# Roller, sayaçlar, doğum günleri ve kart ayarları komutlarını yürütür. Dönemsel döngüsü de süresi
# gelen işleri uygular.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Automation(commands.Cog):
    # Bot ve veri deposunu bağlar, kalıcı rol menüsünü kaydeder.
    # Kullandığı: Roles.
    def __init__(self, bot):
        """Dönemsel işlemler için bot ve veri deposunu bağla."""
        self.bot = bot
        self.s = bot.store
        self.db = self.s.db
        bot.add_view(Roles())

    # Bot hazır olduğunda dönemsel döngüyü başlatır. Yeniden bağlanmada ikinci bir döngü açılmasını
    # önler.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: Automation.tick.
    @commands.Cog.listener()
    async def on_ready(self):
        """Bağlantı hazır olduğunda otomasyon döngüsünü başlat."""
        if not self.tick.is_running():
            self.tick.start()

    # Etiket ödülünün gerektirdiği üye olayı, etiket, oyun ve seviye modüllerini birlikte sınar.
    # Çağıran: Automation.on_member_join, Automation.on_member_update, Automation.on_user_update,
    # Automation.members.
    # Kullandığı: cogs.hub.enabled.
    def bonuses_enabled(self, g):
        """Etiket ödülü için gereken modülleri birlikte denetle."""
        return (
            g.id in self.bot.allowed
            and self.bot.intents.members
            and all(enabled(self.s, g.id, k) for k in ("tag", "games", "rank"))
        )

    # Üyenin etiket eşleşmelerini ödül katmanına iletir. Aynı ödülün tekrar verilmemesini
    # veritabanı sağlar.
    # Çağıran: Automation.on_member_join, Automation.on_member_update, Automation.on_user_update,
    # Automation.members.
    # Kullandığı: tag_matches, database.rewards.award_tags.
    def grant(self, g, member):
        """Üyenin uygun olduğu ödülleri tek seferlik ödeme katmanına ilet."""
        if kinds := tag_matches(member, g.id):
            award_tags(self.db, g.id, member.id, kinds)

    # Yeni üyede hesap yaşı kuralını ve etiket ödülünü değerlendirir. Kurucu otomasyonu genç
    # hesapları buradan öğrenir.
    # Çağıran: Discord olayı on_member_join.
    # Kullandığı: services.workflows.fire, Automation.bonuses_enabled, Automation.grant.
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

    # Takma ad değiştiğinde etiket ödülünü yeniden denetler. Diğer üye değişikliklerinde gereksiz
    # iş yapmaz.
    # Çağıran: Discord olayı on_member_update.
    # Kullandığı: Automation.bonuses_enabled, Automation.grant.
    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        """Sunucuya özgü üye değişikliklerinde ödül koşullarını yeniden denetle."""
        if before.nick != after.nick and self.bonuses_enabled(after.guild):
            self.grant(after.guild, after)

    # Kullanıcı adı veya sunucu etiketi değişince ortak sunucularda ödül hakkını denetler. Bu olay
    # sunucuya bağlı gelmediği için bütün sunucular taranır.
    # Çağıran: Discord olayı on_user_update.
    # Kullandığı: Automation.bonuses_enabled, Automation.grant.
    @commands.Cog.listener()
    async def on_user_update(self, before, after):
        """Hesap değişikliğinde ortak sunuculardaki üyelikleri denetle."""
        if after.bot:
            return
        for g in self.bot.guilds:
            if self.bonuses_enabled(g) and (member := g.get_member(after.id)):
                self.grant(g, member)

    # Bileşen kapanırken döngüyü durdurur. Yeniden yüklemede iki döngünün aynı anda çalışmasını
    # önler.
    # Çağıran: modül kaldırılınca discord.py.
    # Kullandığı: Automation.tick.
    def cog_unload(self):
        """Modül kaldırılırken arka plan işlerini sonlandır."""
        self.tick.cancel()

    # Kurucunun izin verdiği rollerle seçim mesajını gönderir. Community komutu ve web paneli bu
    # işlevi çağırır.
    # Kullandığı: core.permissions.access, cogs.hub.module, database.store.Denied, roles_text,
    # Roles.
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

    # Rolün temel bilgilerini ve açık izinlerini gösterir.
    # Çağıran: Discord'da /rolbilgi komutu.
    # Kullandığı: cogs.hub.module, core.ui.reply.
    @ac.command(
        name="rolbilgi",
        description="Rolün rengini, kimliğini, üye sayısını ve yetkilerini gösterir.",
    )
    @ac.describe(rol="İlgili sunucu rolü")
    async def info(self, i, rol: discord.Role):
        """Rolün rengini, kimliğini, üye sayısını ve yetkilerini gösterir."""
        module(i, "roles")
        perms = ", ".join(permission_name(p) for p, v in rol.permissions if v)
        await reply(
            i,
            rol.name,
            f"{rol.id} • {rol.colour} • {len(rol.members)} üye\n<t:{int(rol.created_at.timestamp())}:D>\n{perms or 'Ek izin yok'}",
        )

    # Tek üyeye, rastgele seçilenlere veya gruba kozmetik rol uygular. Süreyi rolden önce kaydeder,
    # böylece kesinti rolün süresiz kalmasına neden olmaz.
    # Çağıran: Discord'da /rolyönet komutu.
    # Kullandığı: core.permissions.access, validate, cogs.hub.module, database.store.Denied,
    # core.ui.confirm ve 2 yer daha.
    @ac.command(
        name="rolyönet",
        description="Kurucu kozmetik rol verir veya kaldırır. Toplu işlemler en fazla 50 üye.",
    )
    @ac.describe(
        rol="İlgili sunucu rolü",
        işlem="Yapılacak işlemi seç",
        üye="İşlem yapılacak sunucu üyesi",
        süre="Rolün kalacağı süre. 2 saat veya 1 hafta gibi yaz, en fazla 30 gün.",
        adet="Rastgele seçilecek üye sayısı",
    )
    async def manage(
        self,
        i,
        rol: discord.Role,
        işlem: Literal["ver", "al", "rastgele", "toplu"],
        üye: discord.Member | None = None,
        süre: ac.Range[str, 1, 40] | None = None,
        adet: ac.Range[int, 1, 50] = 1,
    ):
        """Kurucu kozmetik rol verir veya kaldırır. Toplu işlemler en fazla 50 üye."""
        g, _, roles = access(i, True)
        validate(module(i, "roles"), g, rol)
        # Web paneli dakikayı sayı olarak gönderir.
        dakika = minutes_between(süre, 1, 43200) if süre else None
        if işlem in ("rastgele", "toplu"):
            pool = [
                m
                for m in g.members
                if not m.bot and m.get_role(roles[1]) and not m.get_role(rol.id)
            ]
            if işlem == "rastgele":
                pool = secrets.SystemRandom().sample(pool, min(len(pool), adet))
            if not pool:
                raise Denied("Bu rolü almayan onaylı üye yok.")
            if len(pool) > 50:
                raise Denied(
                    f"{len(pool)} üye uygun. Tek seferde en fazla 50 üyeye verilebilir. Parça parça vermek için rastgele işlemini kullan."
                )
            if not await confirm(i, f"{len(pool)} üyeye {rol.name} rolü verilecek."):
                return
            access(i, True)
        elif üye and not üye.bot:
            pool = [üye]
            if işlem == "ver" and üye.get_role(rol.id):
                raise Denied("Üyede bu rol zaten var.")
        else:
            raise Denied("Bir üye seç.")
        if not i.response.is_done():
            await i.response.defer(ephemeral=True)
        done = failed = 0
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
                except discord.HTTPException as exc:
                    if dakika:
                        with self.db:
                            self.db.execute(
                                "DELETE FROM timed_roles WHERE guild=? AND user=? AND role=?", args
                            )
                    # İzin hatası herkeste yinelenir. Tek üyenin hatası toplu işlemi durdurmaz.
                    if len(pool) == 1 or (isinstance(exc, discord.Forbidden) and not done):
                        raise
                    failed += 1
                    continue
            if işlem == "al" or not dakika:
                with self.db:
                    self.db.execute(
                        "DELETE FROM timed_roles WHERE guild=? AND user=? AND role=?", args
                    )
            done += 1
        await audit_event(
            self.bot, g, f"Rol {rol.id} • {işlem} • {done} üye", "role", actor_id=i.user.id
        )
        await reply(
            i,
            "Rol yönetimi",
            f"{rol.mention} • {done} üye{'den alındı' if işlem == 'al' else 'ye verildi'}."
            + (f"\n{failed} üyeye verilemedi. Yeniden deneyebilirsin." if failed else ""),
        )

    manage.autocomplete("süre")(suggest.role_lengths)

    # Kullanıcı adında aranacak metni ve verilecek rolü ayarlar. Eşleşen üyeler dönemsel döngüde
    # güncellenir.
    # Çağıran: Discord'da /tag komutu.
    # Kullandığı: core.permissions.access, validate, core.ui.reply.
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
        if bool(metin) != bool(rol):
            raise Denied("Metin ve rolü birlikte seç. Kapatmak için ikisini de boş bırak.")
        if metin:
            validate(self.s, g, rol)
        self.s.put(g.id, "tag", metin)
        self.s.put(g.id, "tag_role", rol.id if metin else None)
        await reply(
            i, "Tag", "Kullanıcı adı eşleşmeleri otomatik güncellenecek." if metin else "Kapatıldı."
        )

    # Etiketi taşıyan üyeleri yirmi beşerli sayfalarla gösterir.
    # Çağıran: Discord'da /taglılar komutu.
    # Kullandığı: cogs.hub.module, tagged, core.ui.reply.
    @ac.command(name="taglılar", description="Tag kullanan üyeleri sayfa halinde listeler.")
    @ac.describe(sayfa="Birden başlayan sayfa numarası")
    async def tag_list(self, i, sayfa: ac.Range[int, 1, 10000] = 1):
        """Tag kullanan üyeleri sayfa halinde listeler."""
        tag = module(i, "tag").get(i.guild_id, "tag")
        names = [m.mention for m in i.guild.members if tagged(m, tag)]
        last = max(1, -(-len(names) // 25))
        page = min(sayfa, last)
        await reply(
            i,
            f"Tag • {len(names)} üye",
            (" ".join(names[(page - 1) * 25 : page * 25]) or "Liste boş.")
            + (f"\n\nSayfa {page}/{last}" if last > 1 else ""),
        )

    # Kutlama kanalını, geçici rolü ve metni kaydeder. Kanal verilmezse kutlamayı kapatır.
    # Çağıran: Discord'da /kutlama komutu.
    # Kullandığı: core.permissions.access, validate, core.ui.reply.
    @ac.command(
        name="kutlama", description="Kutlama kanalı ve geçici rol ayarlar. Kanal vermeden kapat."
    )
    @ac.describe(kanal="Hedef kanal", rol="İlgili sunucu rolü", mesaj="Üye yerinde {üye} kullan")
    async def birthday(
        self,
        i,
        kanal: discord.TextChannel | None = None,
        rol: discord.Role | None = None,
        mesaj: ac.Range[str, 1, 300] | None = None,
    ):
        """Kutlama kanalı ve geçici rol ayarlar. Kanal vermeden kapat."""
        g, _, _ = access(i, True)
        # Panel formu kapalıyken de metin yollar. Yalnızca rol seçilip kanal unutulursa durdur.
        if rol and not kanal:
            raise Denied("Kutlama kanalını da seç. Kapatmak için bütün alanları boş bırak.")
        if rol:
            validate(self.s, g, rol)
        if not kanal:
            self.s.put(g.id, "celebrate", None)
            return await reply(i, "Doğum günü", "Kapatıldı.")
        _, role, text = json.loads(self.s.get(g.id, "celebrate", "[0,0,null]"))
        role = rol.id if rol else role
        text = mesaj or text or BIRTHDAY_TEXT
        self.s.put(g.id, "celebrate", json.dumps([kanal.id, role, text]))
        await reply(
            i,
            "Doğum günü",
            f"Kanal • {kanal.mention}\nGeçici rol • {f'<@&{role}>' if role else 'Yok'}\nMesaj • {text}",
        )

    # Kayıtlı doğum günlerini bugünden uzaklığına göre sıralar ve ilk on beşini gösterir.
    # Çağıran: Discord'da /takvim komutu.
    # Kullandığı: cogs.hub.module, core.ui.reply.
    @ac.command(name="takvim", description="Yaklaşan 15 doğum gününü gösterir.")
    async def calendar(self, i):
        """Yaklaşan 15 doğum gününü gösterir."""
        today = datetime.now(LOCAL).date()
        rows = module(i, "birthday").db.execute(
            "SELECT key,value FROM preferences WHERE guild=? AND key LIKE 'birthday:%'",
            (i.guild_id,),
        )
        days = {}
        for n in range(366):
            for key in birthdays(today + timedelta(days=n)):
                days.setdefault(key, n)
        dates = sorted((days[v], k.split(":")[1]) for k, v in rows if v in days)
        await reply(
            i,
            "Yaklaşan doğum günleri",
            "\n".join(f"{(today + timedelta(days=n)):%d.%m} • <@{u}>" for n, u in dates[:15])
            or "Kayıt yok.",
        )

    # Ses kanalını seçilen sayaç türüne bağlar veya bağlantıyı kaldırır. Çevrimiçi sayılarda durum
    # izninin açık olmasını şart koşar.
    # Çağıran: Discord'da /sayaç komutu.
    # Kullandığı: core.permissions.access, database.store.Denied, Automation.active_counter,
    # core.ui.reply.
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
        if tür == "kaldır":
            return await reply(
                i,
                "Sayaç",
                f"{kanal.mention} artık güncellenmeyecek. Kanalın adı olduğu gibi kalır.",
            )
        await reply(
            i,
            "Sayaç",
            f"{kanal.mention} • {tür} • Güncelleme aralığı {5 if tür == 'aktif-toplam' else 10} dakika.",
        )

    # Üyenin kart tema, renk, unvan, çerçeve ve hareket seçimlerini kaydeder. Ücretli tema ve
    # unvanda envanter sahipliğini doğrular.
    # Çağıran: Discord'da /kart komutu.
    # Kullandığı: database.store.Denied, cogs.hub.module, core.ui.reply.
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
        tema: Literal[
            "gece", "orman", "okyanus", "günbatımı", "kutup", "lav", "galaksi", "takviye"
        ],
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
        if tema == "takviye" and not vip.badge(self.s, i.guild_id, i.user):
            raise Denied("Bu tema yalnızca sunucuya takviye yapan üyelere açık.")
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

    card.autocomplete("unvan")(suggest.honors)

    # Seviye, mesaj, ses, boost veya sezon koşuluna bağlı ödül rolü tanımlar. Rolü dönemsel
    # sıralama işlemi dağıtır.
    # Çağıran: Discord'da /seviyeödül komutu.
    # Kullandığı: core.permissions.access, validate, database.store.Denied, core.ui.reply.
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
        await reply(
            i,
            "Otomatik rol",
            f"{rol.mention} • {ölçüt} • {eşik}"
            if eşik
            else f"{rol.mention} artık otomatik verilmeyecek. Rolü almış üyelerde kalır.",
        )

    # Süresi biten rolleri üyelerden alır ve kaydını siler. İzin sorunu varsa bir saat sonra
    # yeniden dener, günlüğü tekrar tekrar doldurmaz.
    # Çağıran: Automation.tick.
    # Kullandığı: validate, database.store.Denied.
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

    # Süreli yasak, kilit, yavaş mod ve oylama özetlerini işler.
    # Çağıran: Automation.tick.
    # Kullandığı: services.timers.run.
    async def timed(self, g):
        """Süresi dolan moderasyon işlerini uygula."""
        await timers.run(self.bot, g)

    # Kabul edilmeyen düelloların bahsini geri verir. Oyunlar kapatılsa da çalışır, para kilitli
    # kalmaz.
    # Çağıran: Automation.tick.
    # Kullandığı: cogs.duel.refund.
    async def duel_refunds(self, g):
        """Süresi dolan düelloları kapat."""
        await refund(self.bot, g)

    # Günlük ödülü hazır olan ve bildirim isteyen üyelere özel mesaj yollar.
    # Çağıran: Automation.tick.
    # Kullandığı: cogs.hub.enabled, services.notices.daily.
    async def daily_ready(self, g):
        """Günlük ödül bildirimlerini gönder."""
        if enabled(self.s, g.id, "games"):
            await notices.daily(self.bot, g)

    # Renk seçme koşulunu karşılamayan üyelerden /renk rolünü alır, yetkili renklerini dağıtır.
    # Çağıran: Automation.tick.
    # Kullandığı: services.color_access.sweep, core.audit.audit_event.
    async def colors(self, g):
        """Rengi kaldırılan üyeleri loga yaz."""
        if dropped := await color_access.sweep(self.bot, g):
            names = ", ".join(f"<@{m.id}>" for m in dropped[:20])
            await audit_event(
                self.bot,
                g,
                f"Renk seçme koşulu • {len(dropped)} üyenin rengi kaldırıldı • {names}",
                "color",
            )

    # Kurucu açtıysa sonradan oluşturulan renksiz rolleri boyar.
    # Çağıran: Automation.tick.
    # Kullandığı: services.auto_colors.paint_new, core.audit.audit_event.
    async def fresh_roles(self, g):
        """Yeni rollere renk ver ve loga yaz."""
        if names := await auto_colors.paint_new(self.bot, g):
            await audit_event(self.bot, g, "Yeni rol boyandı • " + ", ".join(names)[:500], "role")

    # Aktif üye kanalının adını yeniler ve beş dakikalık anonim ölçümü saklar. İlk hatada log
    # yazar, sorun sürerken aynı uyarıyı her turda göndermez.
    # Çağıran: Automation.counter, Automation.tick.
    # Kullandığı: cogs.hub.enabled, active_counts, core.audit.audit_event.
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

    # Üye, rol ve etiket gibi diğer sayaç kanallarını yeniler. Ad aynıysa istek göndermez, çünkü
    # Discord kanal adı değişikliğini sıkı sınırlar.
    # Çağıran: Automation.tick.
    # Kullandığı: cogs.hub.enabled, count_titles, active_title, counter_title.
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
                    await self.rename(channel, name)
                continue
            kind, rid = value.split(":")
            role = g.get_role(int(rid))
            title = counter_title(counts, kind, role, self.s.get(g.id, f"stat_label:{channel.id}"))
            if title and channel.name != title:
                await self.rename(channel, title)

    # Sayaç kanalının adını değiştirir. Bir kanalın izni eksikse diğer sayaçlar güncellenmeye devam
    # eder.
    # Çağıran: Automation.counters.
    async def rename(self, channel, name):
        """Kanal adını yaz, Discord reddederse yalnızca günlüğe kaydet."""
        try:
            await channel.edit(name=name)
        except discord.HTTPException as exc:
            logger.warning("Sayaç güncellenemedi • %s • %s", channel.id, exc.code)

    # Üyenin otomatik rolünü olması gereken duruma getirir. Verdiği rolü kaydeder, bu yüzden elle
    # verilmiş rolleri geri almaz.
    # Çağıran: Automation.members, cogs.controls.invite_rewards.
    # Kullandığı: validate, core.audit.audit_event.
    async def sync_role(self, g, m, role, key, wanted, quiet=False):
        """Üyenin rolünü istenen durumla eşitle. quiet, toplu dağıtımda ayrı log yazmaz."""
        prior = int(self.s.get(g.id, key, 0))
        if prior and (not wanted or not role or prior != role.id):
            old = g.get_role(prior)
            if old and m.get_role(prior):
                validate(self.s, g, old)
                await m.remove_roles(old)
            self.s.put(g.id, key, None)
            if not quiet:
                await audit_event(
                    self.bot, g, f"Otomatik rol kaldırıldı • {m.id} • {prior}", "role"
                )
        if wanted and role and not m.get_role(role.id):
            validate(self.s, g, role)
            await m.add_roles(role)
            self.s.put(g.id, key, role.id)
            if not quiet:
                await audit_event(self.bot, g, f"Otomatik rol verildi • {m.id} • {role.id}", "role")

    # Davet ödüllerini invite_rewards ile işler. Ayrı işlev olması hata çıkarsa diğer dönemsel
    # işlerin sürmesini sağlar.
    # Çağıran: Automation.tick.
    # Kullandığı: cogs.controls.invite_rewards.
    async def invites(self, g):
        """Davet ödüllerini işle."""
        await invite_rewards(self, g)

    # On dakikada bir sunucu sağlık ölçümü kaydeder. Paneldeki geçmiş grafikleri bu kayıtlardan
    # çizilir.
    # Çağıran: Automation.tick.
    # Kullandığı: services.insights.record_health.
    async def sample(self, g):
        """Panel için sunucu sağlık ölçümü kaydet."""
        record_health(self.bot, g)

    # Zamanı gelen planlı duyuruları ve tasarımları yayımlar.
    # Çağıran: Automation.tick.
    # Kullandığı: services.publishing.publish_due, services.designer.publish_due.
    async def announce(self, g):
        """Zamanı gelen duyuruları yayınla."""
        await publish_due(self.bot, g)
        await designer.publish_due(self.bot, g)

    # Pazartesi 09.00'dan sonra önceki haftanın özetini log kanalına yollar. Gönderilen günü
    # kaydederek aynı raporu ikinci kez üretmez.
    # Çağıran: Automation.tick, cogs.ranks.Ranks.credit_message.
    # Kullandığı: core.audit.audit_event.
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

    # Disk doluluğu yeni bir eşiği geçince yetkililere uyarı yollar. Sunucudaki ayrı disk izleyici
    # çalışıyorsa yüzde uyarısını ona bırakır.
    # Çağıran: Automation.tick.
    # Kullandığı: core.audit.audit_event.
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

    # Bugün en az 50 XP toplayan üyelere etkinlik ödülünü işler. Tekrar ödemeyi activity_reward
    # önler.
    # Çağıran: Automation.tick.
    # Kullandığı: cogs.hub.enabled, database.release.activity_reward.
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

    # Takviye kademelerini, hediyeleri, kişisel rolleri ve vitrini günceller.
    # Çağıran: Automation.tick.
    # Kullandığı: services.vip.sweep.
    async def boosters(self, g):
        if self.bot.intents.members:
            await vip.sweep(self.bot, g)

    # Vakit basamaklarını ve haftanın yıldızlarını günceller.
    # Çağıran: Automation.tick.
    # Kullandığı: services.vakit.sweep.
    async def time_steps(self, g):
        if self.bot.intents.members:
            await vakit.sweep(self.bot, g)

    # Sunucudan ayrılan üyelerin istatistik bilgilerini temizler.
    # Çağıran: Automation.tick.
    # Kullandığı: services.member_facts.tidy.
    async def facts(self, g):
        if self.bot.intents.members:
            member_facts.tidy(self.bot, g)

    # Üyeleri tarayıp etiket, doğum günü, seviye ve ödül rollerini tek turda işler. İlgili
    # ayarların tamamı kapalıysa üye listesini boşuna dolaşmaz.
    # Çağıran: Automation.tick.
    # Kullandığı: Automation.bonuses_enabled, Automation.grant, cogs.hub.enabled,
    # services.ranking.Ranking.scores, Automation.sync_role ve 8 yer daha.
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
        tones = level_settings(self.s, g.id)
        ranks = self.bot.get_cog("Ranks")
        level_channel = g.get_channel(int(self.s.get(g.id, "level_channel", 0)))
        rank_enabled = enabled(self.s, g.id, "rank")
        scores = (
            {s.user: s for s in ranks.data.scores(g.id)}
            if (rewards or level_channel or tones["active"]) and rank_enabled
            else {}
        )
        celebrate = enabled(self.s, g.id, "birthday")
        if not (tag or cid or settings or level_channel or tones["active"]):
            return
        previous = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        places = dict(
            self.db.execute(
                "SELECT user,place FROM podium WHERE guild=? AND month=?", (g.id, previous)
            )
        )
        days = birthdays(today)
        failed = set()

        # Tek adımı çalıştırır. İzin hatası bütün üyelerde yineleneceği için o adım bu turda bırakılır,
        # geçici hata ise yalnızca o üyeyi etkiler.
        # Çağıran: Automation.members.
        async def attempt(name, step, *args):
            if name in failed:
                return
            try:
                await step(*args)
            except (Denied, discord.Forbidden) as exc:
                failed.add(name)
                logger.warning("Otomasyon adımı atlandı • %s • %s • %s", g.id, name, exc)
            except discord.HTTPException as exc:
                logger.warning("Otomasyon adımı başarısız • %s • %s • %s", g.id, name, exc.code)

        for m in g.members:
            if m.bot:
                continue
            key = f"auto:tag:{m.id}"
            if tag or key in settings:
                await attempt("tag", self.sync_role, g, m, tagrole, key, tagged(m, tag))
            bday = cid and celebrate and settings.get(f"birthday:{m.id}") in days
            key = f"auto:birth:{m.id}"
            if bday or key in settings:
                await attempt("doğum günü rolü", self.sync_role, g, m, g.get_role(rid), key, bday)
            if bday and self.s.get(g.id, f"wish:{m.id}") != str(today) and g.get_channel(cid):
                await attempt("kutlama", self.wish, g, m, g.get_channel(cid), text, today)
            score = scores.get(m.id, Score(m.id))
            if level_channel and rank_enabled:
                await attempt("seviye duyurusu", self.promote, g, m, level_channel, score)
            key = f"auto:level_color:{m.id}"
            # Seviye modülü geçici kapanınca kazanılmış renkleri geri alma.
            if (tones["active"] and rank_enabled) or (not tones["active"] and key in settings):
                role = tier(self.s, g, tones, level(score.xp)) if tones["active"] else None
                await attempt("seviye rengi", self.sync_role, g, m, role, key, bool(role), True)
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
                    await attempt(
                        f"ödül rolü {role.id}",
                        self.sync_role,
                        g,
                        m,
                        role,
                        f"auto:rank:{m.id}:{role.id}",
                        current == int(n) if metric == "sezon" else current >= int(n),
                    )

    # Doğum günü mesajını kartıyla gönderir ve aynı gün yinelenmesin diye kaydeder.
    # Çağıran: Automation.members.
    # Kullandığı: services.cards.birthday_card, services.avatars.member_photo.
    async def wish(self, g, m, channel, text, today):
        """Üyenin doğum gününü kutlama kanalında duyur."""
        extras = {}
        if hasattr(m, "display_name") and channel.permissions_for(g.me).attach_files:
            try:
                picture = await asyncio.to_thread(
                    birthday_card, m.display_name, await member_photo(m, 256)
                )
                extras["file"] = discord.File(picture, filename="kutlama.png")
            except (ValueError, OSError):
                pass  # Görsel üretilemese de kutlama metni gönderilir.
        await channel.send(
            text.replace("{üye}", m.mention),
            **extras,
            allowed_mentions=discord.AllowedMentions(users=[m]),
        )
        self.s.put(g.id, f"wish:{m.id}", today)

    # Seviyesi artan üyeyi duyurur ve son seviyeyi saklar. İlk ölçümde duyuru yapmaz.
    # Çağıran: Automation.members.
    # Kullandığı: level_text, services.social_cards.promotion_card, services.avatars.member_photo.
    async def promote(self, g, m, channel, score):
        """Üyenin yeni seviyesini duyuru kanalında paylaş."""
        key = f"last_level:{m.id}"
        old = self.s.get(g.id, key)
        current = level(score.xp)
        if old and int(old) < current:
            msg = self.s.get(g.id, "level_text", LEVEL_TEXT)
            extras = {}
            if hasattr(m, "display_name") and channel.permissions_for(g.me).attach_files:
                try:
                    picture = await asyncio.to_thread(
                        promotion_card,
                        m.display_name,
                        int(old),
                        current,
                        score.xp,
                        await member_photo(m, 256),
                    )
                    extras["file"] = discord.File(
                        picture,
                        filename="seviye.png",
                        description=f"Seviye {current} · {score.xp} XP",
                    )
                except (ValueError, OSError):
                    pass  # Görsel üretilemese de duyuru metni gönderilir.
            await channel.send(
                level_text(msg, m, current),
                **extras,
                allowed_mentions=discord.AllowedMentions(users=[m]),
            )
        if old != str(current):
            self.s.put(g.id, key, current)

    # Yanıt bekleyen destek taleplerini workflows üzerinden denetler ve gereken hatırlatmayı
    # gönderir.
    # Çağıran: Automation.tick.
    # Kullandığı: services.workflows.waiting.
    async def pending_tickets(self, g):
        await workflows.waiting(self.bot, g)

    # Bekleyen başvurular için yetkililere hatırlatma gönderme işini remind işlevine verir.
    # Çağıran: Automation.tick.
    # Kullandığı: services.registration.remind.
    async def pending_applications(self, g):
        await remind(self.bot, g)

    # İzni başlayan yetkililerin üstündeki işleri sıraya döndürür.
    # Çağıran: Automation.tick.
    # Kullandığı: services.staff_team.sweep.
    async def resting(self, g):
        await staff_team.sweep(self.bot, g)

    # Her dakika sunucuların sırası gelen işlerini çalıştırır. Seyrek işler tur sayısına göre
    # seçilir ve birinin hatası diğerlerini durdurmaz.
    # Çağıran: zamanlayıcı (minutes=1), Automation.on_ready, Automation.cog_unload.
    # Kullandığı: database.release.prune, Automation.expire, Automation.announce,
    # Automation.pending_tickets, Automation.pending_applications ve 8 yer daha.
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
            jobs = [
                self.expire,
                self.timed,
                self.duel_refunds,
                self.announce,
                self.pending_tickets,
                self.pending_applications,
                self.resting,
            ]
            if self.tick.current_loop % 10 == 0:
                jobs.append(self.sample)
            if self.tick.current_loop % 5 == 0:
                jobs.extend([self.active_counter, self.coins, self.invites, self.daily_ready])
                jobs.extend([self.members, self.boosters, self.time_steps, self.facts])
                jobs.extend([self.fresh_roles, self.colors])
            if self.tick.current_loop % 10 == 0:
                jobs.extend([self.counters, self.storage, self.digest])
            for job in jobs:
                try:
                    await job(g)
                except Exception:
                    logger.exception("Otomasyon • %s • %s", g.id, job.__name__)
