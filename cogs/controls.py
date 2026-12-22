"""Davet ödülleri ve topluluk ayarları."""

import json
import time
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.hub import enabled, module
from cogs.rooms import RoomControls, current_room
from core.audit import audit_event
from core.permissions import access
from core.screens import SETTINGS, personal
from core.ui import confirm, reply
from database.store import Denied
from services.registration import private_channel, registration_roles


def rules_text(mid, tag, days, messages, voice):
    """Çekilişe eklenen şartların kanal duyurusu."""
    return f"Yeni katılımlar • {mid} • Tag {tag or '—'} • {days} gün • {messages} mesaj • {voice} dakika ses"


class Controls(commands.Cog):
    @ac.command(
        name="odapaneli", description="Özel odanda davetleri yönetir ve üye erişimini düzenler."
    )
    async def room(self, i):
        """Özel odanda davetleri yönetir ve üye erişimini düzenler."""
        room = current_room(i)
        await personal(
            i,
            f"🎧 {room.mention} • İsim, kapasite ve devir için /oda",
            view=RoomControls(room.id),
            seconds=SETTINGS,
        )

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
        if not any(values) and not karşılama:
            from cogs.registration_setup import SetupWizard

            wizard = SetupWizard(i)
            return await i.response.send_message(embed=wizard.card, view=wizard, ephemeral=True)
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
        store.put(g.id, "welcome_text", karşılama)
        await reply(
            i,
            "Kayıt ayarları",
            "Önizleme için /kayıtpaneli kullan. Eski panel başka kanaldaysa kaldır.",
        )
        await audit_event(
            i.client, g, "Kayıt kanalları ve roller güncellendi.", "bot", actor_id=i.user.id
        )

    @ac.command(
        name="çekilişşart",
        description="Aktif çekilişe tag, üyelik yaşı, mesaj ve ses koşulları ekler.",
    )
    @ac.describe(
        kimlik="Çekiliş mesaj kimliği",
        tag="Kullanıcı adında gereken metin",
        gün="Sunucuda geçirilen gün",
        mesaj="Puanlı mesaj sayısı",
        ses="Puanlı ses dakikası",
    )
    async def rules(
        self,
        i,
        kimlik: str,
        tag: ac.Range[str, 1, 20] | None = None,
        gün: ac.Range[int, 0, 3650] = 0,
        mesaj: ac.Range[int, 0, 1000000] = 0,
        ses: ac.Range[int, 0, 1000000] = 0,
    ):
        """Aktif çekilişe tag, üyelik yaşı, mesaj ve ses koşulları ekler."""
        access(i)
        s = module(i, "draw")
        row = s.db.execute(
            "SELECT message,channel FROM giveaways WHERE guild=? AND message=? AND deadline>unixepoch() AND result IS NULL",
            (i.guild_id, kimlik),
        ).fetchone()
        if not row or row[1] != i.channel_id:
            raise Denied("Çekilişin açıldığı kanalda geçerli kimlik kullan.")
        s.put(i.guild_id, f"rules:{row[0]}", json.dumps([tag, gün, mesaj, ses]))
        await i.response.send_message(rules_text(row[0], tag, gün, mesaj, ses))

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
        yetki_al="Limit aşılınca kişinin yetkili rollerini al ve kurucuya sor",
    )
    async def shield(
        self,
        i,
        etiket: ac.Range[int, 1, 50] = 5,
        hız: ac.Range[int, 2, 20] = 6,
        tekrar: ac.Range[int, 2, 20] = 3,
        acil: bool = False,
        muaf: discord.Role | None = None,
        yetki_al: bool | None = None,
    ):
        """Sohbet sınırlarını, yetkili korumasını ve otomatik acil durumu ayarlar."""
        access(i, True)
        s = module(i, "guard")
        if yetki_al is not None and (etiket, hız, tekrar, acil, muaf) == (5, 6, 3, False, None):
            # Yalnızca bu seçenek yazıldıysa kayıtlı sınırları ve muaf rolü sıfırlama.
            s.put(i.guild_id, "auto_strip", int(yetki_al))
            return await reply(
                i,
                "Koruma",
                f"Yetki alma {'açık' if yetki_al else 'kapalı'}. Diğer ayarlar korundu.",
            )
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
            ("auto_emergency", int(acil)),
            ("audit_exempt", muaf.id if muaf else None),
        ]:
            s.put(i.guild_id, key, val)
        # Verilmediğinde korumayı kapatma. Panelden açılmış olabilir.
        if yetki_al is not None:
            s.put(i.guild_id, "auto_strip", int(yetki_al))
        strip = s.get(i.guild_id, "auto_strip") == "1"
        await reply(
            i,
            "Koruma",
            f"Etiket {etiket} • Hız {hız} • Tekrar {tekrar} • Otomatik acil durum {acil} • Yetki alma {'açık' if strip else 'kapalı'}",
        )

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
            await cog.sync_role(g, member, role, f"auto:invite:{member.id}", value >= goal)
