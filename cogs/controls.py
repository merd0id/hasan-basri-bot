"""Davet ödülleri ve topluluk ayarları."""

import json
import logging
import time
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.hub import enabled, module
from cogs.rooms import RoomControls, current_room
from core import suggest
from core.audit import audit_event
from core.permissions import access
from core.screens import SETTINGS, personal
from core.ui import confirm, reply
from database.store import Denied
from services.registration import private_channel, registration_roles

log = logging.getLogger(__name__)


# Çekiliş şartlarını tek satırlık duyuruya çevirir. Üyeler katılmadan önce koşulları aynı yazımla
# görür.
# Çağıran: cogs.events.Events.manage, services.previews.draw_rules.
def rule_line(tag, days, messages, voice):
    """Yalnızca istenen şartları yaz."""
    parts = [
        f"Kullanıcı adında {discord.utils.escape_markdown(tag)}" if tag else "",
        f"{days} gün üyelik" if days else "",
        f"{messages} puanlı mesaj" if messages else "",
        f"{voice} dakika puanlı ses" if voice else "",
    ]
    return " · ".join(p for p in parts if p) or "Yok"


# Sonradan değişen şartları kanala duyuran metni kurar.
# Çağıran: cogs.events.Events.manage.
def rules_text(mid, tag, days, messages, voice):
    """Çekilişe eklenen şartların kanal duyurusu."""
    return f"Yeni katılımlar • {mid} • Tag {tag or '—'} • {days} gün • {messages} mesaj • {voice} dakika ses"


# Yeni çekiliş şartlarını eskilerle birleştirip kaydeder. Yazılmayan alan korunur, bütün şartlar
# kalkarsa kayıt silinir.
# Çağıran: cogs.events.Events.manage.
def merge_rules(store, gid, mid, given):
    """Yazılan ek şartları kaydet, yazılmayanları koru. Sayıda 0, tagda - şartı kaldırır."""
    key = f"rules:{mid}"
    old = json.loads(store.get(gid, key) or "[null, 0, 0, 0]")
    new = [before if v is None else v for v, before in zip(given, old)]
    if new[0] == "-":
        new[0] = None
    store.put(gid, key, json.dumps(new) if any(new) else None)
    return new


# Oda, kayıt, koruma ve destek kurulum komutlarını toplar.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Controls(commands.Cog):
    # Üyenin bulunduğu özel oda için RoomControls düğmelerini açar.
    # Çağıran: Discord'da /odapaneli komutu.
    # Kullandığı: cogs.rooms.current_room, core.screens.personal, cogs.rooms.RoomControls.
    @ac.command(
        name="odapaneli",
        description="Özel odanın adını, kişi sınırını, davetlerini ve sahibini yönetir.",
    )
    async def room(self, i):
        """Özel odanın adını, kişi sınırını, davetlerini ve sahibini yönetir."""
        room = current_room(i)
        await personal(
            i,
            f"🎧 {room.mention} • Ad, kişi sınırı, davet ve devir aşağıda",
            view=RoomControls(room.id),
            seconds=SETTINGS,
        )

    # Üyelerin girince kendi odasını oluşturduğu ses kanalını kurar. Aynı anda ikinci giriş kanalı
    # açılmasına izin vermez.
    # Çağıran: Discord'da /odakur komutu.
    # Kullandığı: core.permissions.access, cogs.hub.module, database.store.Denied, core.ui.reply.
    @ac.command(name="odakur", description="Özel oda oluşturma kanalını seçilen kategoriye kurar.")
    @ac.describe(kategori="Yeni geçici odaların oluşturulacağı kategori")
    async def lobby(self, i, kategori: discord.CategoryChannel):
        """Özel oda oluşturma kanalını seçilen kategoriye kurar."""
        g, _, roles = access(i, True)
        store = module(i, "room")
        if not roles or not g.get_role(roles[1]):
            raise Denied("Önce /kurulum kullan.")
        if g.get_channel(int(store.get(g.id, "lobby", 0))):
            raise Denied("Bir giriş zaten var. Değiştirmek için /ayarlar kullan.")
        channel = await g.create_voice_channel(
            "➕ Özel oda oluştur",
            category=kategori,
            overwrites={
                g.default_role: discord.PermissionOverwrite(connect=False),
                g.get_role(roles[1]): discord.PermissionOverwrite(view_channel=True, connect=True),
                g.me: discord.PermissionOverwrite(
                    view_channel=True, connect=True, move_members=True
                ),
            },
        )
        store.put(g.id, "lobby", channel.id)
        await reply(i, "Özel oda", channel.mention)

    # Seçenek verilmezse kayıt sihirbazını açar, verilirse kanal ve rolleri bağlar. Denetim
    # başarısız olursa önceki ayarı geri yazar.
    # Çağıran: Discord'da /kayıtkur komutu.
    # Kullandığı: core.permissions.access, cogs.hub.module, cogs.registration_setup.SetupWizard,
    # database.store.Denied, services.registration.registration_roles ve 3 yer daha.
    @ac.command(
        name="kayıtkur",
        description="Kayıt sihirbazını açar veya seçilen kanal ve rolleri elle bağlar.",
    )
    @ac.describe(
        başvuru="Panelin görüneceği kanal",
        inceleme="Yetkililere özel başvuru kanalı",
        sonuç="Yetkililere özel sonuçlar",
        kurallar="Sunucu kuralları",
        yetkili="Moderatör altında kayıt yetkilisi",
        kayıtsız="Üye rolünün altında geçici rol",
        karşılama="Kayıt paneli giriş metni",
    )
    async def setup_registration(
        self,
        i,
        başvuru: discord.TextChannel | None = None,
        inceleme: discord.TextChannel | None = None,
        sonuç: discord.TextChannel | None = None,
        kurallar: discord.TextChannel | None = None,
        yetkili: discord.Role | None = None,
        kayıtsız: discord.Role | None = None,
        karşılama: ac.Range[str, 1, 500] | None = None,
    ):
        """Kayıt sihirbazını açar veya seçilen kanal ve rolleri elle bağlar."""
        g, _, _ = access(i, True)
        store = module(i, "registration")
        values = (başvuru, inceleme, sonuç, kurallar, yetkili, kayıtsız)
        if karşılama and not any(values) and store.get(g.id, "registration"):
            store.put(g.id, "welcome_text", karşılama)
            return await reply(
                i,
                "Kayıt ayarları",
                "Karşılama metni kaydedildi. Önizleme için /kayıtpaneli kullan.",
            )
        if not any(values) and not karşılama:
            from cogs.registration_setup import SetupWizard

            wizard = SetupWizard(i)
            return await personal(i, embed=wizard.card, view=wizard, seconds=SETTINGS)
        if not all(values):
            raise Denied("Sihirbaz için /kayıtkur yaz. Elle kurulumda dört kanal ve iki rol seç.")
        if {başvuru.id, kurallar.id} & {inceleme.id, sonuç.id}:
            raise Denied("İnceleme ve sonuçlar özel kanallarda kalmalı.")
        previous = store.get(g.id, "registration")
        cfg = ",".join(str(v.id) for v in [başvuru, inceleme, sonuç, kurallar, yetkili, kayıtsız])
        store.put(g.id, "registration", cfg)
        try:
            registration_roles(i.client, g)
            for key in ("review", "results"):
                private_channel(i.client, g, key)
        except Exception:
            store.put(g.id, "registration", previous)
            raise
        if store.get(g.id, "registration_guest") != str(kayıtsız.id):
            store.put(g.id, "registration_guest", None)
        # Komutta yazılmayan metin korunur. Panel, silmek için boş metin yollar.
        if karşılama is not None:
            store.put(g.id, "welcome_text", karşılama or None)
        await reply(
            i,
            "Kayıt ayarları",
            "Önizleme için /kayıtpaneli kullan. Eski panel başka kanaldaysa kaldır.",
        )
        await audit_event(
            i.client, g, "Kayıt kanalları ve roller güncellendi.", "bot", actor_id=i.user.id
        )

    # Mesaj sınırlarını ve yetkili korumasını değiştirir. Yazılmayan alanları korur ve otomatik
    # acil durum açılmadan önce onay ister.
    # Çağıran: Discord'da /korumaayar komutu.
    # Kullandığı: core.permissions.access, cogs.hub.module, core.ui.confirm, core.ui.reply.
    @ac.command(
        name="korumaayar",
        description="Sohbet sınırlarını, yetkili korumasını ve otomatik acil durumu ayarlar.",
    )
    @ac.describe(
        etiket="Toplu etiket sınırı",
        hız="Sekiz saniyede mesaj sayısı",
        tekrar="Sekiz saniyede aynı mesaj sayısı",
        acil="Yetkili limiti aşılınca botun acil durumunu aç",
        muaf="Yetkili işlem limitinden muaf rol",
        muaf_kaldır="Muaf rolü ayardan çıkar",
        yetki_al="Limit aşılınca kişinin yetkili rollerini al ve kurucuya sor",
    )
    async def shield(
        self,
        i,
        etiket: ac.Range[int, 1, 50] | None = None,
        hız: ac.Range[int, 2, 20] | None = None,
        tekrar: ac.Range[int, 2, 20] | None = None,
        acil: bool | None = None,
        muaf: discord.Role | None = None,
        yetki_al: bool | None = None,
        muaf_kaldır: bool = False,
    ):
        """Sohbet sınırlarını, yetkili korumasını ve otomatik acil durumu ayarlar."""
        access(i, True)
        s = module(i, "guard")
        if acil and not await confirm(
            i,
            "Limitte moderatör komutları ve yeni odalar kurucu /acildurum ile açana kadar duracak.",
        ):
            return
        access(i, True)
        for key, val in [
            ("mentions", etiket),
            ("flood", hız),
            ("duplicates", tekrar),
            ("auto_emergency", None if acil is None else int(acil)),
            ("audit_exempt", muaf.id if muaf else None),
            ("auto_strip", None if yetki_al is None else int(yetki_al)),
        ]:
            # Yazılmayan alan kayıtlı değerini korur. Panelden açılmış olabilir.
            if val is not None:
                s.put(i.guild_id, key, val)
        if muaf_kaldır:
            s.put(i.guild_id, "audit_exempt", None)

        # Kayıtlı ayarı veya varsayılanını okur. Özet, yalnızca yazılan değerleri değil geçerli
        # bütün sınırları gösterir.
        # Çağıran: Controls.shield.
        def saved(key, default=None):
            return s.get(i.guild_id, key) or default

        exempt = saved("audit_exempt")
        await reply(
            i,
            "Koruma",
            f"Etiket {saved('mentions', 5)} • Hız {saved('flood', 6)} • Tekrar {saved('duplicates', 3)}\n"
            f"Otomatik acil durum {'açık' if saved('auto_emergency') == '1' else 'kapalı'} • "
            f"Yetki alma {'açık' if saved('auto_strip') == '1' else 'kapalı'}\n"
            f"Muaf rol • {f'<@&{exempt}>' if exempt and exempt != '0' else 'Yok'}\n\n"
            "Yazmadığın ayarlar korunur.",
        )

    # Talep üstlenme süresini, açık işlemleri ve kategori yetkilisini ayarlar.
    # Çağıran: Discord'da /destekayar komutu.
    # Kullandığı: core.permissions.access, cogs.hub.module, database.store.Denied,
    # cogs.events.Events.assign_staff, core.ui.reply.
    @ac.command(
        name="destekayar",
        description="Yetkili üstlenme süresi ve talep yönetim seçeneklerini düzenler.",
    )
    @ac.describe(
        dakika="Üstlenme geçerliliği, sıfır süresiz",
        işlem="Değiştirilecek talep işlemi",
        etkin="Seçilen işlemi aç veya kapat",
        kategori="Ek yetkilisi değişecek paneldeki kategori",
        rol="Kategoriyi görecek ekip. Boş bırakırsan kategorinin yetkilisi kaldırılır.",
    )
    async def support_config(
        self,
        i,
        dakika: ac.Range[int, 0, 1440] | None = None,
        işlem: Literal[
            "ses",
            "uzat",
            "ekle",
            "çıkar",
            "kilitle",
            "öncelik",
            "aktar",
            "üstlen",
            "devret",
            "dışa-aktar",
        ]
        | None = None,
        etkin: bool = True,
        kategori: ac.Range[str, 1, 40] | None = None,
        rol: discord.Role | None = None,
    ):
        """Yetkili üstlenme süresi ve talep yönetim seçeneklerini düzenler."""
        access(i, True)
        s = module(i, "ticket")
        if rol and not kategori:
            raise Denied("Rol için paneldeki kategori adını da yaz.")
        if kategori and not await i.client.get_cog("Events").assign_staff(i, kategori, rol):
            return
        if dakika is not None:
            s.put(i.guild_id, "claim_minutes", dakika)
        if işlem:
            s.put(i.guild_id, "ticket_off:" + işlem, None if etkin else 1)
        await reply(
            i,
            "Destek ayarları",
            f"Üstlenme süresi • {s.get(i.guild_id, 'claim_minutes', 0)} dk (0 süresiz)"
            + (f"\n{işlem} • {'Açık' if etkin else 'Kapalı'}" if işlem else "")
            + (f"\n{kategori} • {rol.mention if rol else 'Ek yetkili yok'}" if kategori else ""),
        )

    support_config.autocomplete("kategori")(suggest.staff_topics)


# Üyenin çekiliş şartlarını karşıladığını denetler. Karşılamıyorsa bütün şartları gösteren bir ret
# verir.
# Çağıran: cogs.events.Join.join.
# Kullandığı: database.store.Denied.
def conditions(s, i):
    """Çekilişe katılım için etiket, kıdem, mesaj ve ses koşullarını denetle."""
    raw = s.get(i.guild_id, f"rules:{i.message.id}")
    if not raw:
        return
    tag, days, messages, voice = json.loads(raw)
    m = i.user
    counts = s.db.execute(
        "SELECT coalesce(sum(messages),0),coalesce(sum(seconds),0) FROM rank_daily WHERE guild=? AND user=?",
        (i.guild_id, m.id),
    ).fetchone()
    if (
        (tag and tag.casefold() not in m.name.casefold())
        or (days and (not m.joined_at or time.time() - m.joined_at.timestamp() < days * 86400))
        or counts[0] < messages
        or counts[1] < voice * 60
    ):
        raise Denied(f"Şartlar • {tag or '—'} • {days} gün • {messages} mesaj • {voice} dakika ses")


# Davet hedefini geçen üyelere ödül rolünü verir, altına düşenlerden alır. Automation bunu beş
# dakikada bir çağırır.
# Çağıran: cogs.automation.Automation.invites.
# Kullandığı: cogs.hub.enabled, cogs.automation.Automation.sync_role.
async def invite_rewards(cog, g):
    """Davet hedeflerine ulaşan üyelerin ödülünü işle."""
    s = cog.s
    role = g.get_role(int(s.get(g.id, "invite_reward", 0)))
    goal = int(s.get(g.id, "goal", 0))
    if not role or not goal or not enabled(s, g.id, "invites") or s.get(g.id, "track") != "1":
        return
    counts = dict(
        s.db.execute(
            "SELECT inviter,sum(active) FROM invitations WHERE guild=? GROUP BY inviter", (g.id,)
        )
    )
    for member in g.members:
        if not member.bot:
            value = counts.get(member.id, 0) + int(s.get(g.id, f"bonus:{member.id}", 0))
            try:
                await cog.sync_role(g, member, role, f"auto:invite:{member.id}", value >= goal)
            except discord.Forbidden:
                raise  # Rol izni eksik, kalan üyelerde de aynı hata çıkar.
            except discord.HTTPException as exc:
                log.warning("Davet ödülü verilemedi • %s • %s", g.id, exc.code)
