import json
import time
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands

from cogs.hub import View, enabled, module
from core.audit import audit_event
from core.permissions import access
from core.ui import confirm, reply
from database.store import Denied
from services.registration import private_channel, registration_roles


def current_room(i):
    s = module(i, "room")
    room = i.user.voice and i.user.voice.channel
    if not room or s.get(i.guild_id, f"room:{room.id}") != str(i.user.id):
        raise Denied("Yalnızca bulunduğun odanın sahibi yönetebilir.")
    return room


class RoomControls(View):
    async def interaction_check(self, i):
        current_room(i)
        return True

    @discord.ui.button(label="Davetleri kilitle", emoji="🔒")
    async def lock(self, i, button):
        room = current_room(i)
        i.client.store.put(i.guild_id, f"locked_room:{room.id}", 1)
        await reply(i, "Oda kilitli", "Yeni davetler durduruldu. Mevcut üyeler erişimi korur.")

    @discord.ui.button(label="Kilidi aç", emoji="🔓")
    async def unlock(self, i, button):
        room = current_room(i)
        i.client.store.put(i.guild_id, f"locked_room:{room.id}", None)
        await reply(i, "Özel oda", "Yeni davetlere açık.")

    @discord.ui.select(cls=discord.ui.UserSelect, placeholder="Onaylı üyeyi davet et")
    async def invite(self, i, select):
        guard = i.client.get_cog("Guard")
        await guard.invite.callback(guard, i, select.values[0])

    @discord.ui.select(cls=discord.ui.UserSelect, placeholder="Bir üyenin oda erişimini kaldır")
    async def revoke(self, i, select):
        room = current_room(i)
        user = select.values[0]
        if (
            user.bot
            or user.id in (i.user.id, i.guild.owner_id)
            or not isinstance(user, discord.Member)
            or not room.overwrites_for(user).connect
        ):
            raise Denied("Bu odanın davetlilerinden birini seç.")
        await room.set_permissions(user, overwrite=None)
        if user.voice and user.voice.channel == room:
            await user.move_to(None, reason="Özel oda daveti kaldırıldı")
        await reply(i, "Özel oda", "Üyenin daveti kaldırıldı.")


class Controls(commands.Cog):
    @ac.command(
        name="odapaneli", description="Özel odanda davetleri yönetir ve üye erişimini düzenler."
    )
    async def room(self, i):
        room = current_room(i)
        await i.response.send_message(
            f"🎧 {room.mention} • İsim, kapasite ve devir için /oda",
            view=RoomControls(timeout=180),
            ephemeral=True,
        )

    @ac.command(name="odakur", description="Özel oda oluşturma kanalını seçilen kategoriye kurar.")
    @ac.describe(kategori="Yeni geçici odaların oluşturulacağı kategori")
    async def lobby(self, i, kategori: discord.CategoryChannel):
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
        description="Kayıt panelinin kanallarını, yetkilisini ve ziyaretçi rolünü ayarlar.",
    )
    @ac.describe(
        başvuru="Panelin görüneceği kanal",
        inceleme="Yetkililere özel başvuru kanalı",
        sonuç="Yetkililere özel sonuçlar",
        kurallar="Sunucu kuralları",
        yetkili="Moderatör altında kayıt yetkilisi",
        ziyaretçi="Üye rolünün altında geçici rol",
        karşılama="Kayıt paneli giriş metni",
    )
    async def setup_registration(
        self,
        i,
        başvuru: discord.TextChannel,
        inceleme: discord.TextChannel,
        sonuç: discord.TextChannel,
        kurallar: discord.TextChannel,
        yetkili: discord.Role,
        ziyaretçi: discord.Role,
        karşılama: ac.Range[str, 1, 500] | None = None,
    ):
        g, _, _ = access(i, True)
        store = module(i, "registration")
        if {başvuru.id, kurallar.id} & {inceleme.id, sonuç.id}:
            raise Denied("İnceleme ve sonuçlar özel kanallarda kalmalı.")
        previous = store.get(g.id, "registration")
        cfg = ",".join(str(v.id) for v in [başvuru, inceleme, sonuç, kurallar, yetkili, ziyaretçi])
        store.put(g.id, "registration", cfg)
        try:
            registration_roles(i.client, g)
            for key in ("review", "results"):
                private_channel(i.client, g, key)
        except Exception:
            store.put(g.id, "registration", previous)
            raise
        store.put(g.id, "welcome_text", karşılama)
        await reply(
            i,
            "Kayıt ayarları",
            "Önizleme için /kayıtpaneli kullan. Eski panel başka kanaldaysa kaldır.",
        )
        await audit_event(i.client, g, "Kayıt kanalları ve roller güncellendi.", "bot")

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
        access(i)
        s = module(i, "draw")
        row = s.db.execute(
            "SELECT message,channel FROM giveaways WHERE guild=? AND message=? AND deadline>unixepoch() AND result IS NULL",
            (i.guild_id, kimlik),
        ).fetchone()
        if not row or row[1] != i.channel_id:
            raise Denied("Çekilişin açıldığı kanalda geçerli kimlik kullan.")
        s.put(i.guild_id, f"rules:{row[0]}", json.dumps([tag, gün, mesaj, ses]))
        await i.response.send_message(
            f"Yeni katılımlar • {row[0]} • Tag {tag or '—'} • {gün} gün • {mesaj} mesaj • {ses} dakika ses"
        )

    @ac.command(
        name="davetödül",
        description="Net davet hedefine ulaşan üyelere otomatik kozmetik rol tanımlar.",
    )
    @ac.describe(rol="Kozmetik rol. Boş bırakarak kaldır.")
    async def reward(self, i, rol: discord.Role | None = None):
        from cogs.automation import validate

        access(i, True)
        s = module(i, "invites")
        if rol:
            validate(s, i.guild, rol)
            if not int(s.get(i.guild_id, "goal", 0)):
                raise Denied("Önce /davetayar ile pozitif hedef gir.")
        s.put(i.guild_id, "invite_reward", rol.id if rol else None)
        await reply(i, "Davet ödülü", "Beş dakikada bir güncellenir. Davetler tahminidir.")

    @ac.command(
        name="korumaayar",
        description="Sohbet sınırlarını ve yetkili limitinde botun acil duruma geçmesini ayarlar.",
    )
    @ac.describe(
        etiket="Toplu etiket sınırı",
        hız="Sekiz saniyede mesaj sayısı",
        tekrar="Sekiz saniyede aynı mesaj sayısı",
        acil="Yetkili limiti aşılınca botun acil durumunu aç",
        muaf="Yetkili işlem limitinden muaf rol",
    )
    async def shield(
        self,
        i,
        etiket: ac.Range[int, 1, 50] = 5,
        hız: ac.Range[int, 2, 20] = 6,
        tekrar: ac.Range[int, 2, 20] = 3,
        acil: bool = False,
        muaf: discord.Role | None = None,
    ):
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
            ("auto_emergency", int(acil)),
            ("audit_exempt", muaf.id if muaf else None),
        ]:
            s.put(i.guild_id, key, val)
        await reply(
            i,
            "Koruma",
            f"Etiket {etiket} • Hız {hız} • Tekrar {tekrar} • Otomatik acil durum {acil}",
        )

    @ac.command(
        name="destekayar",
        description="Yetkili üstlenme süresi ve talep yönetim seçeneklerini düzenler.",
    )
    @ac.describe(
        dakika="Üstlenme geçerliliği, sıfır süresiz",
        işlem="Değiştirilecek talep işlemi",
        etkin="Seçilen işlemi aç veya kapat",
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
    ):
        access(i, True)
        s = module(i, "ticket")
        if dakika is not None:
            s.put(i.guild_id, "claim_minutes", dakika)
        if işlem:
            s.put(i.guild_id, "ticket_off:" + işlem, None if etkin else 1)
        await reply(
            i,
            "Destek ayarları",
            f"Üstlenme süresi • {s.get(i.guild_id, 'claim_minutes', 0)} dk (0 süresiz)\n{işlem or '—'} • {'Açık' if etkin else 'Kapalı'}",
        )


def conditions(s, i):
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
