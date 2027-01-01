"""Yeni üyelere karşılama iletimi."""

import logging
import time
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands, tasks

from cogs.automation import validate
from cogs.community import public
from core import suggest
from core.audit import audit_event
from core.loops import resilient
from core.permissions import access
from core.screens import SETTINGS, personal
from core.ui import reply
from core.when import parse_when
from database.store import Denied
from services import notebook
from services import welcome_center as wc

log = logging.getLogger(__name__)


DAY = 86400
CYCLES = {DAY: "her gün", 7 * DAY: "her hafta"}


# Hatırlatıcı özel mesajındaki erteleme düğmesidir. Metni mesajın kendisinden okur, bu yüzden
# silinmiş tek seferlik hatırlatıcıda ve bot yeniden başladıktan sonra da çalışır.
# Kullanan: snooze_view, core.bot.Bot.setup_hook.
# Temel sınıf: discord.ui.DynamicItem.
class Snooze(discord.ui.DynamicItem[discord.ui.Button], template=r"hb:snooze:([0-9]{1,20})"):
    """Hatırlatıcıyı 10 dakika sonra bir kez daha gönderir."""

    # Hatırlatıcının sunucusunu düğmenin kimliğine yazar.
    def __init__(self, gid):
        self.gid = gid
        super().__init__(
            discord.ui.Button(label="10 dakika ertele", emoji="💤", custom_id=f"hb:snooze:{gid}")
        )

    # Basılan düğmeyi kimliğinden yeniden kurar.
    # Çağıran: kalıcı düğmeye basılınca discord.py.
    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match[1]))

    # Aynı metni on dakika sonrasına yazar ve düğmeyi kaldırır. Çift tıklama ikinci kayıt açmaz.
    # Çağıran: tıklama gelince discord.py.
    async def callback(self, i):
        body = i.message.content.partition("\n")[2][:500]
        db = i.client.store.db
        if body and not i.guild and self.gid in i.client.allowed:
            row = (self.gid, i.user.id, body)
            with db:
                if not db.execute(
                    """SELECT 1 FROM reminders WHERE guild=? AND user=? AND body=? AND cycle=0
                    AND due BETWEEN unixepoch() AND unixepoch()+600""",
                    row,
                ).fetchone():
                    db.execute(
                        "INSERT INTO reminders(guild,user,body,due) VALUES(?,?,?,unixepoch()+600)",
                        row,
                    )
            note = f"\n💤 <t:{int(time.time()) + 600}:t> itibarıyla yeniden hatırlatacağım."
        else:
            note = "\nBu hatırlatıcı artık ertelenemez."
        await i.response.edit_message(content=(i.message.content + note)[:2000], view=None)


# Erteleme düğmesini taşıyan kalıcı görünümü kurar.
# Çağıran: Welcome.deliver.
# Kullandığı: Snooze.
def snooze_view(gid):
    """Hatırlatıcı mesajının düğmesi."""
    view = discord.ui.View(timeout=None)
    view.add_item(Snooze(gid))
    return view


# Karşılama, katılım rolü ve kişisel hatırlatıcıları yönetir.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Welcome(commands.Cog):
    # Hatırlatıcı ve kişisel not tablolarını hazırlar.
    # Kullandığı: services.notebook.install.
    def __init__(self, bot):
        """Karşılama akışına botu ve sunucu tercihlerini bağla."""
        self.bot = bot
        self.store = bot.store
        self.db = self.store.db
        notebook.install(self.db)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS reminders(
        id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER NOT NULL,user INTEGER NOT NULL,
        due INTEGER NOT NULL,body TEXT NOT NULL,attempt INTEGER NOT NULL DEFAULT 0);
        CREATE INDEX IF NOT EXISTS reminders_due ON reminders(due);
        CREATE INDEX IF NOT EXISTS reminders_owner ON reminders(guild,user);
        """)
        # Yineleme aralığı, saniye. Eski kayıtlar tek seferliktir.
        if "cycle" not in {row[1] for row in self.db.execute("PRAGMA table_info(reminders)")}:
            with self.db:
                self.db.execute("ALTER TABLE reminders ADD COLUMN cycle INTEGER NOT NULL DEFAULT 0")

    # Hatırlatıcı teslim döngüsünü bir kez başlatır.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: Welcome.deliver.
    @commands.Cog.listener()
    async def on_ready(self):
        """Karşılama döngüsünü başlat."""
        if not self.deliver.is_running():
            self.deliver.start()

    # Bileşen kaldırılırken teslim döngüsünü durdurur.
    # Çağıran: modül kaldırılınca discord.py.
    # Kullandığı: Welcome.deliver.
    def cog_unload(self):
        """Modül kaldırılırken arka plan işlerini sonlandır."""
        self.deliver.cancel()

    # Kurucu yetkisini ve üye olaylarının açık olduğunu doğrular. Kapalı olayla çalışmayacak ayarın
    # kaydedilmesini önler.
    # Çağıran: Welcome.greet, Welcome.auto.
    # Kullandığı: core.permissions.access, database.store.Denied.
    def owner(self, i):
        """Sunucu sahibini ve üye olaylarının açık olduğunu doğrula."""
        g, _, _ = access(i, True)
        if not self.bot.intents.members:
            raise Denied("Üye olaylarını etkinleştir ve botu yeniden başlat.")
        return g

    # Karşılama merkezini açar. Kanal verilmişse katılım ve özel mesaj ayarını da kaydeder.
    # Çağıran: Discord'da /karşılama komutu.
    # Kullandığı: Welcome.owner, database.store.Denied, services.welcome_center.save,
    # services.welcome_center.settings, cogs.welcome_editor.Center.
    @ac.command(
        name="karşılama",
        description="Karşılama ve Veda Merkezi’ni aç veya katılım kanalını ayarla.",
    )
    @ac.describe(
        kanal="Üyelerin göreceği giriş kanalı",
        mesaj="Şablon • {üye} ve {sunucu}",
        dm="Ayrıca özel mesaj gönder",
    )
    async def greet(
        self,
        i,
        kanal: discord.TextChannel | None = None,
        mesaj: ac.Range[str, 1, 300] | None = None,
        dm: bool | None = None,
    ):
        """Karşılama ve Veda Merkezi’ni aç veya katılım kanalını ayarla."""
        g = self.owner(i)
        if not kanal and (dm is not None or mesaj):
            raise Denied("Karşılama için bir kanal seç.")
        if kanal and not kanal.permissions_for(g.me).send_messages:
            raise Denied("Bot bu kanala yazamıyor.")
        from cogs.welcome_editor import Center

        if kanal:
            # Yazılmayan alan korunur. Eski biçimdeki DM ayarı ilk kayıttan önce okunur.
            join = wc.settings(self.store, g.id, "join")
            direct = wc.settings(self.store, g.id, "dm")
            wc.save(
                self.store,
                g,
                "join",
                dict(join, enabled=True, channel=str(kanal.id), body=mesaj or join["body"]),
            )
            if dm is not None:
                wc.save(self.store, g, "dm", dict(direct, enabled=dm))
        await personal(
            i,
            "👋 **Karşılama ve Veda Merkezi**\nMesajı ve kanalı seç. Kapatmak için Etkin seçimini kaldır. Önizleme sadece sana görünür. Tanıtım ve sayaç düğmeleri doğrudan sunucuda işlem yapar.",
            view=Center(),
            seconds=SETTINGS,
        )

    # Yeni üyelere verilecek yetkisiz rolü doğrulayıp kaydeder, rol yoksa özelliği kapatır.
    # Çağıran: Discord'da /otorol komutu.
    # Kullandığı: Welcome.owner, cogs.automation.validate, core.ui.reply.
    @ac.command(name="otorol", description="Yeni üyelere kozmetik rol ver. Rol vermeden kapat.")
    @ac.describe(rol="Üye rolünün altında yetkisiz bir rol")
    async def auto(self, i, rol: discord.Role | None = None):
        """Yeni üyelere kozmetik rol ver. Rol vermeden kapat."""
        g = self.owner(i)
        if rol:
            validate(self.store, g, rol)
        self.store.put(g.id, "join_role", rol.id if rol else None)
        await reply(i, "Otomatik rol", rol.mention if rol else "Kapatıldı.")

    # Guard denetiminden geçen üyeye roller ve karşılama mesajı verir. Mesaj davet eden bilgisini
    # istiyorsa o hesap bitene kadar bekler.
    # Çağıran: cogs.guard.Guard.on_member_join.
    # Kullandığı: services.welcome_center.send_event, cogs.registration_setup.assign_guest,
    # cogs.automation.validate, database.store.Denied, core.audit.audit_event ve 2 yer daha.
    async def welcome_member(self, member):
        """Yeni üyeyi karşılama akışına al. Guard, toplu giriş denetiminden sonra çağırır."""
        g = member.guild
        if g.id not in self.bot.allowed or self.store.get(g.id, "emergency"):
            return
        if member.bot:
            await wc.send_event(self.bot, g, member, "join")
            return
        from cogs.registration_setup import assign_guest

        await assign_guest(self.bot, member)
        rid = self.store.get(g.id, "join_role")
        if rid:
            try:
                role = g.get_role(int(rid))
                validate(self.store, g, role)
                await member.add_roles(role, reason="Katılım rolü")
            except (Denied, discord.HTTPException):
                await audit_event(
                    self.bot, g, "Otomatik rol verilemedi. /otorol ayarını denetle.", "role"
                )
        if any(wc.needs_inviter(self.store, g.id, kind) for kind in ("join", "dm")) and (
            safety := self.bot.get_cog("Safety")
        ):
            await safety.origin_recorded(g)
        await wc.send_event(self.bot, g, member, "join")
        await wc.send_event(self.bot, g, member, "dm")

    # Üyenin hatırlatıcılarını kurar, listeler, iptal eder veya not defterini açar. Kişi başına on
    # kayda izin verir.
    # Çağıran: Discord'da /hatırlat komutu.
    # Kullandığı: cogs.community.public, services.notebook.setup, database.store.Denied,
    # core.when.parse_when, core.ui.reply.
    @ac.command(name="hatırlat", description="Özel mesajla hatırlatıcı kur, listele veya iptal et.")
    @ac.describe(
        işlem="Yapılacak işlem",
        zaman="Örneğin 30 dakika, 2 saat, yarın 20:00 veya cuma 19:30",
        mesaj="Özel mesajla gönderilecek metin",
        numara="Listeden hatırlatıcı numarası",
        tekrar="Her gün veya her hafta aynı saatte yinele",
    )
    async def remind(
        self,
        i,
        işlem: Literal["kur", "liste", "iptal", "notlarım"],
        zaman: ac.Range[str, 1, 40] | None = None,
        mesaj: ac.Range[str, 1, 240] | None = None,
        numara: ac.Range[int, 1, 9007199254740991] | None = None,
        tekrar: Literal["her gün", "her hafta"] | None = None,
    ):
        """Özel mesajla hatırlatıcı kur, listele veya iptal et."""
        public(i)
        if işlem == "notlarım":
            return await notebook.setup(i)
        ids = i.guild_id, i.user.id
        with self.db:
            rows = self.db.execute(
                "SELECT id,due,body,cycle FROM reminders WHERE guild=? AND user=? ORDER BY due",
                ids,
            ).fetchall()
            if işlem == "liste":
                text = (
                    "\n".join(
                        f"**#{n}** <t:{due}:R>{f' • 🔁 {CYCLES[cycle]}' if cycle else ''}"
                        f" • {discord.utils.escape_markdown(body[:90])}"
                        for n, due, body, cycle in rows
                    )
                    or "Planlanmış hatırlatıcı yok."
                )
            elif işlem == "iptal":
                if not self.db.execute(
                    "DELETE FROM reminders WHERE guild=? AND user=? AND id=?", (*ids, numara)
                ).rowcount:
                    raise Denied("Kendi listenden geçerli bir numara seç.")
                text = f"#{numara} iptal edildi."
            else:
                if not zaman or not mesaj or not mesaj.strip():
                    raise Denied("Zaman ve mesaj alanlarını doldur.")
                if len(rows) >= 10:
                    raise Denied(
                        "En fazla 10 bekleyen hatırlatıcın olabilir. Önce birini iptal et."
                    )
                due = parse_when(zaman, time.time())
                key = self.db.execute(
                    "INSERT INTO reminders(guild,user,due,body,cycle) VALUES(?,?,?,?,?)",
                    (*ids, due, mesaj, {"her gün": DAY, "her hafta": 7 * DAY}.get(tekrar, 0)),
                ).lastrowid
                text = f"#{key} • <t:{due}:F> özel mesaj göndereceğim. DM erişimini açık tut."
                if tekrar:
                    text += f"\nSonra {tekrar} aynı saatte yinelenecek. Durdurmak için iptal et."
        await reply(i, "Hatırlatıcılar", text)

    remind.autocomplete("zaman")(suggest.times)
    remind.autocomplete("numara")(suggest.reminders)

    # Zamanı gelen hatırlatıcıları özel mesajla yollar. Geçici hatada yeniden dener, kapalı özel
    # mesajda kaydı kaldırır.
    # Çağıran: zamanlayıcı (seconds=20), Welcome.on_ready, Welcome.cog_unload.
    # Kullandığı: services.notebook.deliver.
    @tasks.loop(seconds=20)
    @resilient
    async def deliver(self):
        """Bekleyen karşılama iletilerini işle."""
        if not self.bot.is_ready():
            return
        await notebook.deliver(self.bot, self.db)
        rows = self.db.execute(
            "SELECT id,guild,user,body,attempt,cycle FROM reminders WHERE due<=unixepoch() ORDER BY due LIMIT 20"
        ).fetchall()
        for key, gid, uid, text, attempt, cycle in rows:
            g = self.bot.get_guild(gid)
            if not self.db.execute("SELECT 1 FROM reminders WHERE id=?", (key,)).fetchone():
                continue
            try:
                if gid in self.bot.allowed and (not g or getattr(g, "unavailable", False)):
                    with self.db:
                        self.db.execute(
                            "UPDATE reminders SET due=unixepoch()+60 WHERE id=?", (key,)
                        )
                    continue
                if g and gid in self.bot.allowed:
                    member = g.get_member(uid) or await g.fetch_member(uid)
                    await member.send(
                        f"⏰ **Hatırlatıcı #{key}** • {g.name}\n{text}",
                        view=snooze_view(gid),
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
            except (discord.Forbidden, discord.NotFound):
                # Özel mesajı kapalı veya sunucudan ayrılmış üyede yineleme de durur.
                cycle = 0
            except Exception as exc:
                if not isinstance(exc, discord.HTTPException):
                    log.exception("Hatırlatıcı görevi başarısız.")
                if attempt < 2:
                    with self.db:
                        self.db.execute(
                            "UPDATE reminders SET due=unixepoch()+60,attempt=attempt+1 WHERE id=?",
                            (key,),
                        )
                    continue
            with self.db:
                if cycle:
                    # Bot kapalıyken kaçan günler topluca gönderilmez, sıradaki saate geçilir.
                    self.db.execute(
                        """UPDATE reminders SET attempt=0,
                        due=due+cycle*((unixepoch()-due)/cycle+1) WHERE id=?""",
                        (key,),
                    )
                else:
                    self.db.execute("DELETE FROM reminders WHERE id=?", (key,))
