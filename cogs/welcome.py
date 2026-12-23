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
from core.ui import reply
from core.when import parse_when
from database.store import Denied
from services import notebook
from services import welcome_center as wc

log = logging.getLogger(__name__)


class Welcome(commands.Cog):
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

    @commands.Cog.listener()
    async def on_ready(self):
        """Karşılama döngüsünü başlat."""
        if not self.deliver.is_running():
            self.deliver.start()

    def cog_unload(self):
        """Modül kaldırılırken arka plan işlerini sonlandır."""
        self.deliver.cancel()

    def owner(self, i):
        """Sunucu sahibini ve üye olaylarının açık olduğunu doğrula."""
        g, _, _ = access(i, True)
        if not self.bot.intents.members:
            raise Denied("Üye olaylarını etkinleştir ve botu yeniden başlat.")
        return g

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
        dm: bool = False,
    ):
        """Karşılama ve Veda Merkezi’ni aç veya katılım kanalını ayarla."""
        g = self.owner(i)
        if not kanal and (dm or mesaj):
            raise Denied("Karşılama için bir kanal seç.")
        if kanal and not kanal.permissions_for(g.me).send_messages:
            raise Denied("Bot bu kanala yazamıyor.")
        from cogs.welcome_editor import Center

        if kanal:
            body = mesaj or wc.DEFAULTS["join"]
            wc.save(
                self.store,
                g,
                "join",
                dict(
                    wc.settings(self.store, g.id, "join"),
                    enabled=True,
                    channel=str(kanal.id),
                    body=body,
                ),
            )
            wc.save(self.store, g, "dm", dict(wc.settings(self.store, g.id, "dm"), enabled=dm))
        await i.response.send_message(
            "👋 **Karşılama ve Veda Merkezi**\nMesajı ve kanalı seç. Kapatmak için Etkin seçimini kaldır. Önizleme sadece sana görünür. Tanıtım ve sayaç düğmeleri doğrudan sunucuda işlem yapar.",
            view=Center(timeout=300),
            ephemeral=True,
        )

    @ac.command(name="otorol", description="Yeni üyelere kozmetik rol ver. Rol vermeden kapat.")
    @ac.describe(rol="Üye rolünün altında yetkisiz bir rol")
    async def auto(self, i, rol: discord.Role | None = None):
        """Yeni üyelere kozmetik rol ver. Rol vermeden kapat."""
        g = self.owner(i)
        if rol:
            validate(self.store, g, rol)
        self.store.put(g.id, "join_role", rol.id if rol else None)
        await reply(i, "Otomatik rol", rol.mention if rol else "Kapatıldı.")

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

    @ac.command(name="hatırlat", description="Özel mesajla hatırlatıcı kur, listele veya iptal et.")
    @ac.describe(
        işlem="Yapılacak işlem",
        zaman="Örneğin 30 dakika, 2 saat, yarın 20:00 veya cuma 19:30",
        mesaj="Özel mesajla gönderilecek metin",
        numara="Listeden hatırlatıcı numarası",
    )
    async def remind(
        self,
        i,
        işlem: Literal["kur", "liste", "iptal", "notlarım"],
        zaman: ac.Range[str, 1, 40] | None = None,
        mesaj: ac.Range[str, 1, 240] | None = None,
        numara: ac.Range[int, 1, 9007199254740991] | None = None,
    ):
        """Özel mesajla hatırlatıcı kur, listele veya iptal et."""
        public(i)
        if işlem == "notlarım":
            return await notebook.setup(i)
        ids = i.guild_id, i.user.id
        with self.db:
            rows = self.db.execute(
                "SELECT id,due,body FROM reminders WHERE guild=? AND user=? ORDER BY due", ids
            ).fetchall()
            if işlem == "liste":
                text = (
                    "\n".join(
                        f"**#{n}** <t:{due}:R> • {discord.utils.escape_markdown(body[:90])}"
                        for n, due, body in rows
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
                    "INSERT INTO reminders(guild,user,due,body) VALUES(?,?,?,?)", (*ids, due, mesaj)
                ).lastrowid
                text = f"#{key} • <t:{due}:F> özel mesaj göndereceğim. DM erişimini açık tut."
        await reply(i, "Hatırlatıcılar", text)

    remind.autocomplete("zaman")(suggest.times)
    remind.autocomplete("numara")(suggest.reminders)

    @tasks.loop(seconds=20)
    @resilient
    async def deliver(self):
        """Bekleyen karşılama iletilerini işle."""
        if not self.bot.is_ready():
            return
        await notebook.deliver(self.bot, self.db)
        rows = self.db.execute(
            "SELECT id,guild,user,body,attempt FROM reminders WHERE due<=unixepoch() ORDER BY due LIMIT 20"
        ).fetchall()
        for key, gid, uid, text, attempt in rows:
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
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
            except (discord.Forbidden, discord.NotFound):
                pass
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
                self.db.execute("DELETE FROM reminders WHERE id=?", (key,))
