import asyncio
import io
import logging
import time
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands, tasks

from cogs.controls import conditions
from cogs.hub import View, module
from core.audit import audit_event
from core.errors import error
from core.permissions import access
from core.ui import confirm, reply
from database.modules import draw, enter
from database.release import archive, reroll
from database.store import Denied

log = logging.getLogger(__name__)
TOPICS = ["Başvuru", "Teknik destek", "Şikayet", "Ceza itirazı", "Öneri", "Diğer"]


def topics(value):
    result = list(dict.fromkeys(p.strip() for p in value.split(",") if p.strip()))
    if not 1 <= len(result) <= 20 or any(len(p) > 40 for p in result):
        raise Denied("Virgülle ayırarak 1–20 kategori gir. Her ad en çok 40 karakter olabilir.")
    return result


def staff_role(g, s, category):
    rid = int(s.get(g.id, "staff:" + category, 0))
    if not rid:
        return None
    role = g.get_role(rid)
    roles = s.roles(g.id)
    if (
        not role
        or role.is_default()
        or role.managed
        or not roles
        or not g.get_role(roles[1])
        or role <= g.get_role(roles[1])
    ):
        raise Denied("Kategori yetkilisi rolünü yeniden ayarla.")
    return role


def ticket_access(i):
    try:
        access(i)
    except Denied:
        store = module(i, "ticket")
        row = store.db.execute(
            "SELECT category FROM tickets WHERE guild=? AND channel=?", (i.guild_id, i.channel_id)
        ).fetchone()
        staff = row and staff_role(i.guild, store, row[0])
        if (
            not staff
            or not i.user.get_role(staff.id)
            or store.get(i.guild_id, "emergency")
            or not i.channel.overwrites_for(staff).view_channel
        ):
            raise


def drawing(prize, deadline, winners, cap, role, xp):
    return discord.Embed(
        title="🎉 " + prize,
        description=f"Bitiş <t:{deadline}:R> • {winners} kazanan\nKapasite • {cap or 'Sınırsız'}\nXP • {xp}  /  Rol • "
        + (f"<@&{role}>" if role else "Herkes"),
        color=0xF2B84B,
    )


class Join(View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Katıl", style=discord.ButtonStyle.success, custom_id="hb:join")
    async def join(self, i, button):
        db = module(i, "draw").db
        conditions(i.client.store, i)
        xp = db.execute(
            "SELECT coalesce(sum(messages)*10+sum(adjustment)+sum(seconds)/30,0) FROM rank_daily WHERE guild=? AND user=?",
            (i.guild_id, i.user.id),
        ).fetchone()[0]
        count = enter(db, i.guild_id, i.message.id, i.user.id, {r.id for r in i.user.roles}, xp)
        await reply(i, "Katıldın", f"Katılımcı sayısı • {count}")


class Request(discord.ui.Modal, title="Destek talebi"):
    subject = discord.ui.TextInput(
        label="Konuyu kısaca anlat. Parola paylaşma.",
        style=discord.TextStyle.paragraph,
        max_length=1000,
    )

    def __init__(self, category):
        super().__init__()
        self.category = category

    async def on_error(self, i, exc):
        await error(i, exc)

    async def on_submit(self, i):
        store = module(i, "ticket")
        g = i.guild
        roles = store.roles(g.id)
        staff = roles and g.get_role(roles[0])
        if not staff or staff.is_default() or not store.get(g.id, "support_panel"):
            raise Denied("Önce /kurulum ve /destekkur gerekli.")
        if store.get(g.id, "emergency"):
            raise Denied("Acil durumda yeni talep açılamaz.")
        await i.response.defer(ephemeral=True)
        lock = i.client.get_cog("Events").ticket_lock
        async with lock:
            if self.category not in topics(store.get(g.id, "topics", ",".join(TOPICS))):
                raise Denied("Kategori değişti. Yeni paneli kullan.")
            if store.db.execute(
                "SELECT 1 FROM tickets WHERE guild=? AND user=?", (g.id, i.user.id)
            ).fetchone():
                raise Denied("Zaten açık bir talebin var.")
            if (
                store.db.execute("SELECT count(*) FROM tickets WHERE guild=?", (g.id,)).fetchone()[
                    0
                ]
                >= 50
            ):
                raise Denied("Destek kuyruğu dolu.")
            now = int(time.time())
            if int(store.get(g.id, f"ticket_cooldown:{i.user.id}", 0)) > now:
                raise Denied("Yeni bir talep için beş dakika bekle.")
            allow = discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            )
            extra = staff_role(g, store, self.category)
            channel = await g.create_text_channel(
                f"destek-{i.user.id}",
                overwrites={
                    g.default_role: discord.PermissionOverwrite(view_channel=False),
                    g.me: discord.PermissionOverwrite(
                        view_channel=True,
                        send_messages=True,
                        manage_channels=True,
                        manage_roles=True,
                    ),
                    i.user: allow,
                    staff: allow,
                    **({extra: allow} if extra else {}),
                },
            )
            deadline = int(time.time()) + 3600 * int(store.get(g.id, "support_hours", "48"))
            with store.db:
                store.db.execute(
                    "INSERT INTO tickets VALUES(?,?,?,?,NULL,?,0)",
                    (g.id, channel.id, i.user.id, self.category, deadline),
                )
            store.put(g.id, f"ticket_cooldown:{i.user.id}", now + 300)
            await channel.send(
                embed=discord.Embed(
                    title=self.category,
                    description=f"{i.user.mention}\n{self.subject.value}\n\nKapanış <t:{deadline}:R> • /talep",
                ),
                view=Close(),
            )
            await reply(i, "Talep oluşturuldu", channel.mention)
            await audit_event(
                i.client,
                g,
                f"Talep açıldı • {channel.id} • {self.category} • {i.user.id}",
                "support",
            )


class Open(View):
    def __init__(self, options=None):
        super().__init__(timeout=None)
        if options:
            self.choose.options = [discord.SelectOption(label=name) for name in options]

    @discord.ui.select(
        custom_id="hb:ticket",
        placeholder="Destek konusu seç",
        options=[
            discord.SelectOption(label=s)
            for s in ["Başvuru", "Teknik destek", "Şikayet", "Ceza itirazı", "Öneri", "Diğer"]
        ],
    )
    async def choose(self, i, select):
        store = module(i, "ticket")
        if str(i.message.id) != store.get(i.guild_id, "support_panel"):
            raise Denied("Güncel destek panelini kullan.")
        if select.values[0] not in topics(store.get(i.guild_id, "topics", ",".join(TOPICS))):
            raise Denied("Geçersiz kategori.")
        await i.response.send_modal(Request(select.values[0]))


class Close(View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Talebi kapat", custom_id="hb:close", style=discord.ButtonStyle.danger)
    async def close_ticket(self, i, button):
        await close_request(i)


async def close_request(i):
    row = i.client.store.db.execute(
        "SELECT user FROM tickets WHERE guild=? AND channel=?", (i.guild_id, i.channel_id)
    ).fetchone()
    if not row:
        raise Denied("Açık talep bulunamadı.")
    if row[0] != i.user.id:
        ticket_access(i)
    if await confirm(i, "Özel kanal ve mesajları silinecek."):
        if row[0] != i.user.id:
            ticket_access(i)
        await i.client.get_cog("Events").end_ticket(i.guild, i.channel_id, i.user.id)


class Events(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.store.db
        self.ticket_lock = asyncio.Lock()
        self.draw_lock = asyncio.Lock()
        for view in (Join(), Open(), Close()):
            bot.add_view(view)

    @commands.Cog.listener()
    async def on_ready(self):
        if not self.timer.is_running():
            self.timer.start()

    def cog_unload(self):
        self.timer.cancel()

    @ac.command(
        name="çekiliş", description="Ödül, süre ve isteğe bağlı katılım şartlarıyla çekiliş açar."
    )
    @ac.describe(
        ödül="Kazananlara verilecek ödül",
        dakika="Şu andan itibaren dakika cinsinden süre",
        kazanan="Seçilecek farklı üye sayısı",
        limit="Üst sınır, sıfır sınırsız",
        rol="İlgili sunucu rolü",
        xp="Katılım için gereken en düşük toplam XP",
    )
    async def start_draw(
        self,
        i,
        ödül: ac.Range[str, 1, 120],
        dakika: ac.Range[int, 1, 43200],
        kazanan: ac.Range[int, 1, 20] = 1,
        limit: ac.Range[int, 0, 10000] = 0,
        rol: discord.Role | None = None,
        xp: ac.Range[int, 0, 10000000] = 0,
    ):
        access(i)
        module(i, "draw")
        if limit and limit < kazanan:
            raise Denied("Limit kazanan sayısından küçük olamaz.")
        args = (ödül, int(time.time()) + 60 * dakika, kazanan, limit, rol.id if rol else 0, xp)
        await i.response.send_message(embed=drawing(*args), view=Join())
        msg = await i.original_response()
        with self.db:
            self.db.execute(
                "INSERT INTO giveaways VALUES(?,?,?,?,?,?,?,?,?,NULL)",
                (i.guild_id, msg.id, i.channel_id, *args),
            )

    @ac.command(
        name="çekilişyönet",
        description="Çekilişleri listeler, düzenler, bitirir veya katılımcıları gösterir.",
    )
    @ac.describe(
        işlem="Yapılacak işlemi seç",
        kimlik="Çekiliş mesajının kimliği",
        sayfa="Birden başlayan sayfa numarası",
        dakika="Şu andan itibaren dakika cinsinden süre",
        ödül="Kazananlara verilecek ödül",
        xp="Yeni XP şartı. Önceki katılımlar korunur.",
        şart="Sonraki katılımlar için yeni rol şartı",
        kaldır="Rol şartını kaldır",
    )
    async def manage(
        self,
        i,
        işlem: Literal["liste", "katılanlar", "bitir", "iptal", "düzenle", "yeniden"],
        kimlik: str = "",
        sayfa: ac.Range[int, 1, 5000] = 1,
        dakika: ac.Range[int, 1, 43200] | None = None,
        ödül: ac.Range[str, 1, 120] | None = None,
        xp: ac.Range[int, 0, 10000000] | None = None,
        şart: discord.Role | None = None,
        kaldır: bool = False,
    ):
        access(i)
        gid = i.guild_id
        if işlem == "yeniden":
            module(i, "draw")
            row = self.db.execute(
                "SELECT channel,prize FROM draw_archive WHERE guild=? AND message=?", (gid, kimlik)
            ).fetchone()
            if not row or row[0] != i.channel_id:
                raise Denied("Çekilişin yapıldığı kanalda geçerli bir mesaj kimliği gir.")
            if not i.guild.chunked:
                raise Denied("Üye listesi hazır değil.")
            if not await confirm(i, f"{row[1]} için yeni bir kazanan seçilecek."):
                return
            access(i)
            winner = reroll(self.db, gid, kimlik, i.guild.get_member)
            await i.channel.send(
                f"🎉 {row[1]} • Yeni kazanan <@{winner}>",
                allowed_mentions=discord.AllowedMentions.none(),
            )
            await audit_event(
                self.bot, i.guild, f"Yeniden çekiliş • {kimlik} • {winner} • {i.user.id}"
            )
            return
        if işlem == "liste":
            rows = self.db.execute(
                "SELECT message,prize FROM giveaways WHERE guild=? ORDER BY message DESC LIMIT 10 OFFSET ?",
                (gid, (sayfa - 1) * 10),
            )
            return await reply(
                i, "Çekilişler", "\n".join(f"`{m}` • {p}" for m, p in rows) or "Liste boş."
            )
        row = self.db.execute(
            "SELECT message,channel,prize,deadline,winners,capacity,role,minimum FROM giveaways WHERE guild=? AND message=? AND result IS NULL",
            (gid, kimlik),
        ).fetchone()
        if not row:
            raise Denied("Listeden aktif bir mesaj kimliği gir.")
        mid, cid, prize, end, n, cap, role, minimum = row
        xp = minimum if xp is None else xp
        role = 0 if kaldır else şart.id if şart else role
        if işlem == "katılanlar":
            rows = self.db.execute(
                "SELECT user FROM entries WHERE message=? ORDER BY user LIMIT 25 OFFSET ?",
                (mid, (sayfa - 1) * 25),
            )
            return await reply(
                i, "Katılımcılar", "\n".join(f"<@{u}>" for (u,) in rows) or "Liste boş."
            )
        if işlem == "düzenle":
            module(i, "draw")
            deadline = int(time.time()) + dakika * 60 if dakika else end
            if end <= time.time():
                raise Denied("Süre doldu.")
            with self.db:
                self.db.execute(
                    "UPDATE giveaways SET prize=?,deadline=?,role=?,minimum=? WHERE message=?",
                    (ödül or prize, deadline, role, xp, mid),
                )
            await (
                i.guild.get_channel_or_thread(cid)
                .get_partial_message(mid)
                .edit(embed=drawing(ödül or prize, deadline, n, cap, role, xp))
            )
        else:
            await i.response.defer(ephemeral=True)
            await self.finish(i.guild, mid, işlem == "iptal")
        await reply(i, "Çekiliş", "İşlem tamamlandı.")

    async def finish(self, g, mid, cancel=False):
        async with self.draw_lock:
            row = self.db.execute(
                "SELECT channel,prize FROM giveaways WHERE guild=? AND message=?", (g.id, mid)
            ).fetchone()
            if not row:
                return
            cid, prize = row
            result = draw(self.db, g.id, mid, cancel, g.get_member if g.chunked else None)
            title = (
                "İptal edildi"
                if result is None
                else ", ".join(f"<@{u}>" for u in result) or "Katılım yok"
            )
            channel = g.get_channel_or_thread(cid)
            if not channel:
                try:
                    channel = await g.fetch_channel(cid)
                except discord.NotFound:
                    with self.db:
                        self.db.execute("DELETE FROM entries WHERE message=?", (mid,))
                        self.db.execute("DELETE FROM giveaways WHERE message=?", (mid,))
                    return
            try:
                await channel.get_partial_message(mid).edit(
                    embed=discord.Embed(title=prize, description=title), view=None
                )
            except discord.NotFound:
                await audit_event(self.bot, g, f"Çekiliş mesajı silinmiş • {mid} • {title}")
            archive(self.db, g.id, mid, cid, prize, result)
            self.bot.store.put(g.id, f"rules:{mid}", None)

    @ac.command(
        name="destekkur",
        description="Bu kanala destek paneli kurar. Süre bitiminde talep kanalı silinir.",
    )
    @ac.describe(
        saat="Talep kanalının otomatik silinmesine kadar geçecek saat",
        kategoriler="Virgülle ayrılmış kategori adları",
        mesaj="Panel üst metni",
    )
    async def setup_support(
        self,
        i,
        saat: ac.Range[int, 1, 720] = 48,
        kategoriler: ac.Range[str, 1, 800] | None = None,
        mesaj: ac.Range[str, 1, 400] = "Destek merkezi",
    ):
        access(i, True)
        store = module(i, "ticket")
        choices = topics(kategoriler or ",".join(TOPICS))
        await i.response.send_message(
            f"🎫 **{mesaj}**\nTalebini moderatörler ve kategori yetkilileri görür. Yetkililer son 500 mesajı dışa aktarabilir. Kanal {saat} saat sonra silinir.",
            view=Open(choices),
        )
        store.put(i.guild_id, "support_panel", (await i.original_response()).id)
        store.put(i.guild_id, "support_hours", saat)
        store.put(i.guild_id, "topics", ",".join(choices))

    @ac.command(
        name="destekrol",
        description="Yeni taleplere ek kategori yetkilisi tanımlar. Rolü boş bırakarak kaldır.",
    )
    @ac.describe(kategori="Paneldeki kategori adı", rol="Özel talepleri görebilecek destek ekibi")
    async def staff(self, i, kategori: ac.Range[str, 1, 40], rol: discord.Role | None = None):
        access(i, True)
        store = module(i, "ticket")
        if kategori not in topics(store.get(i.guild_id, "topics", ",".join(TOPICS))):
            raise Denied("Paneldeki kategori adını kullan.")
        if store.db.execute(
            "SELECT 1 FROM tickets WHERE guild=? AND category=?", (i.guild_id, kategori)
        ).fetchone():
            raise Denied("Önce bu kategorideki talepleri kapat veya aktar.")
        if rol:
            roles = store.roles(i.guild_id)
            if (
                not roles
                or not i.guild.get_role(roles[1])
                or rol <= i.guild.get_role(roles[1])
                or rol.managed
            ):
                raise Denied("Üye rolünün üzerinde ayrı bir yetkili rolü seç.")
            if not await confirm(
                i, f"{rol.name} rolü {kategori} taleplerini okuyup yönetebilecek."
            ):
                return
            access(i, True)
        store.put(i.guild_id, "staff:" + kategori, rol.id if rol else None)
        await reply(i, "Destek yetkisi", "Yeni talepler için güncellendi.")

    @ac.command(
        name="destek", description="Özel bir destek talebi açar. Süre sonunda kanal silinir."
    )
    @ac.describe(konu="Talebin konusu")
    async def support(
        self,
        i,
        konu: ac.Range[str, 1, 40],
    ):
        store = module(i, "ticket")
        if not store.get(i.guild_id, "support_panel"):
            raise Denied("Önce kurucu /destekkur ile bir panel oluşturmalı.")
        names = topics(store.get(i.guild_id, "topics", ",".join(TOPICS)))
        if konu not in names:
            raise Denied("Kategoriler • " + ", ".join(names))
        await i.response.send_modal(Request(konu))

    @ac.command(name="talep", description="Bu destek kanalını yönetir. Kapatma kanalı siler.")
    @ac.describe(
        işlem="Yapılacak işlemi seç",
        üye="İşlem yapılacak sunucu üyesi",
        kategori="Yeni kategori adı",
    )
    async def ticket(
        self,
        i,
        işlem: Literal[
            "üstlen",
            "uzat",
            "öncelik",
            "kilitle",
            "aç",
            "kapat",
            "ekle",
            "çıkar",
            "aktar",
            "ses",
            "dışa-aktar",
            "devret",
        ],
        üye: discord.Member | None = None,
        kategori: ac.Range[str, 1, 40] | None = None,
    ):
        if işlem == "kapat":
            return await close_request(i)
        ticket_access(i)
        row = self.db.execute(
            "SELECT user FROM tickets WHERE guild=? AND channel=?", (i.guild_id, i.channel_id)
        ).fetchone()
        if not row:
            raise Denied("Bir destek kanalında kullan.")
        cid = i.channel_id
        if self.bot.store.get(i.guild_id, "ticket_off:" + işlem):
            raise Denied("Kurucu bu işlemi devre dışı bıraktı.")
        if işlem == "dışa-aktar":
            if not self.bot.intents.message_content:
                raise Denied("Mesaj içeriği erişimini etkinleştir.")
            if not i.channel.permissions_for(i.user).read_message_history:
                raise Denied("Mesaj geçmişi izni gerekiyor.")
            await i.response.defer(ephemeral=True)
            lines = []
            async for msg in i.channel.history(limit=500):
                part = " ".join(msg.content.split())
                embeds = " ".join(
                    e.description or "" for e in msg.embeds if msg.author.id == self.bot.user.id
                )
                lines.append(
                    f"{msg.created_at.isoformat()} • {msg.author.id} • {part} {embeds}"[:2500]
                )
            await i.followup.send(
                "Son 500 mesaj • Dosyayı özel tut.",
                file=discord.File(
                    io.BytesIO("\n".join(reversed(lines)).encode()), filename="destek.txt"
                ),
                ephemeral=True,
            )
            await audit_event(
                self.bot, i.guild, f"Talep dışa aktarıldı • {cid} • {i.user.id}", "support"
            )
            return
        if işlem in ("ekle", "çıkar", "aktar", "devret"):
            access(i)
        if işlem == "aktar" and not await confirm(
            i, "Bu kanalın geçmişi yeni kategori yetkililerine açılacak."
        ):
            return
        if işlem == "aktar":
            access(i)
            store = self.bot.store
            if kategori not in topics(store.get(i.guild_id, "topics", ",".join(TOPICS))):
                raise Denied("Paneldeki kategori adını seç.")
            before = self.db.execute(
                "SELECT category FROM tickets WHERE channel=?", (cid,)
            ).fetchone()[0]
            old = staff_role(i.guild, store, before)
            new = staff_role(i.guild, store, kategori)
            await self.clear_voice(i.guild, i.channel_id)
            if old != new:
                if old and old.id != store.roles(i.guild_id)[0]:
                    await i.channel.set_permissions(old, overwrite=None)
                if new:
                    await i.channel.set_permissions(
                        new, view_channel=True, send_messages=True, read_message_history=True
                    )
        if işlem == "ses":
            store = self.bot.store
            voice = i.guild.get_channel(int(store.get(i.guild_id, f"support_voice:{cid}", 0)))
            if not voice:
                owner = i.guild.get_member(row[0])
                if not owner:
                    raise Denied("Talep sahibi bulunamadı.")
                allow = discord.PermissionOverwrite(view_channel=True, connect=True, speak=True)
                voice = await i.guild.create_voice_channel(
                    f"destek-{cid}",
                    overwrites={
                        i.guild.default_role: discord.PermissionOverwrite(
                            view_channel=False, connect=False
                        ),
                        owner: allow,
                        i.user: allow,
                        i.guild.me: allow,
                    },
                )
                store.put(i.guild_id, f"support_voice:{cid}", voice.id)
            return await i.response.send_message(f"Sesli destek • {voice.mention}")
        if işlem in ("kilitle", "aç", "ekle", "çıkar"):
            target = i.guild.get_member(row[0]) if işlem in ("kilitle", "aç") else üye
            if not target or target.bot or (işlem in ("ekle", "çıkar") and target.id == row[0]):
                raise Denied("Geçerli bir üye seç.")
            overwrite = (
                None
                if işlem == "çıkar"
                else discord.PermissionOverwrite(
                    view_channel=True, send_messages=işlem != "kilitle", read_message_history=True
                )
            )
            await i.channel.set_permissions(target, overwrite=overwrite)
        else:
            with self.db:
                if işlem == "üstlen":
                    if not self.db.execute(
                        "UPDATE tickets SET handler=? WHERE channel=? AND handler IS NULL",
                        (i.user.id, cid),
                    ).rowcount:
                        raise Denied("Talep zaten üstlenilmiş.")
                elif işlem == "devret":
                    roles = self.bot.store.roles(i.guild_id)
                    if not üye or not roles or not üye.get_role(roles[0]):
                        raise Denied("Bir moderatör seç.")
                    self.db.execute("UPDATE tickets SET handler=? WHERE channel=?", (üye.id, cid))
                elif işlem == "uzat":
                    self.db.execute(
                        "UPDATE tickets SET deadline=deadline+86400 WHERE channel=?", (cid,)
                    )
                elif işlem == "öncelik":
                    self.db.execute(
                        "UPDATE tickets SET priority=1-priority WHERE channel=?", (cid,)
                    )
                elif kategori:
                    self.db.execute(
                        "UPDATE tickets SET category=?,handler=NULL WHERE channel=?",
                        (kategori, cid),
                    )
                else:
                    raise Denied("Kategori gir.")
        if işlem in ("üstlen", "devret", "aktar"):
            minutes = int(self.bot.store.get(i.guild_id, "claim_minutes", 0))
            self.bot.store.put(
                i.guild_id,
                f"claim:{cid}",
                int(time.time()) + minutes * 60 if minutes and işlem != "aktar" else None,
            )
        category, handler, deadline, priority = self.db.execute(
            "SELECT category,handler,deadline,priority FROM tickets WHERE channel=?", (cid,)
        ).fetchone()
        send = i.followup.send if i.response.is_done() else i.response.send_message
        await send(
            f"{category} • {işlem} • Yetkili {handler or '—'} • Öncelik {priority} • <t:{deadline}:R>"
        )
        await audit_event(self.bot, i.guild, f"Talep {cid} • {işlem} • {i.user.id}", "support")

    async def end_ticket(self, g, cid, actor):
        if (
            actor == "Süre doldu"
            and not self.db.execute(
                "SELECT 1 FROM tickets WHERE channel=? AND deadline<=unixepoch()", (cid,)
            ).fetchone()
        ):
            return
        row = self.db.execute(
            "SELECT user,handler,category FROM tickets WHERE channel=? AND guild=?", (cid, g.id)
        ).fetchone()
        if not row:
            return
        await self.clear_voice(g, cid)
        channel = g.get_channel(cid)
        if channel:
            await channel.delete(reason=f"Talep kapandı • {actor}")
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO support_history VALUES(?,?,?,?,?,unixepoch(),NULL)",
                (g.id, cid, *row),
            )
            self.db.execute("DELETE FROM tickets WHERE guild=? AND channel=?", (g.id, cid))
        await audit_event(self.bot, g, f"Talep kapandı • {cid} • {actor}", "support")

    @ac.command(
        name="destekpuan", description="Son 30 gündeki son kapalı talebine bir kez puan ver."
    )
    @ac.describe(puan="1 en düşük, 5 en yüksek")
    async def rate(self, i, puan: ac.Range[int, 1, 5]):
        module(i, "ticket")
        with self.db:
            if not self.db.execute(
                """UPDATE support_history SET rating=? WHERE rating IS NULL AND channel=(
              SELECT channel FROM support_history WHERE guild=? AND user=? AND closed>unixepoch()-2592000 ORDER BY closed DESC,channel DESC LIMIT 1)""",
                (puan, i.guild_id, i.user.id),
            ).rowcount:
                raise Denied("Son talebin yok veya zaten puanladın.")
        await reply(i, "Değerlendirme", f"{puan}/5 • Teşekkürler.")

    @ac.command(
        name="destekraporu",
        description="Son 30 gündeki kapatılan talepleri ve ortalama puanı gösterir.",
    )
    async def report(self, i):
        access(i)
        rows = self.db.execute(
            "SELECT handler,count(*),avg(rating) FROM support_history WHERE guild=? AND closed>unixepoch()-2592000 GROUP BY handler ORDER BY count(*) DESC LIMIT 30",
            (i.guild_id,),
        )
        await reply(
            i,
            "Destek performansı",
            "\n".join(
                f"{uid or 'Atanmadı'} • {count} talep • {round(avg, 2) if avg else '—'}"
                for uid, count, avg in rows
            )
            or "Kayıt yok.",
        )

    async def clear_voice(self, g, cid):
        key = f"support_voice:{cid}"
        vid = self.bot.store.get(g.id, key)
        if vid:
            voice = g.get_channel(int(vid))
            if voice:
                await voice.delete(reason="Destek kapandı")
            self.bot.store.put(g.id, key, None)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        if channel.guild.id not in self.bot.allowed:
            return
        await self.clear_voice(channel.guild, channel.id)
        with self.db:
            self.db.execute("DELETE FROM tickets WHERE channel=?", (channel.id,))
            for (mid,) in self.db.execute(
                "SELECT message FROM giveaways WHERE channel=?", (channel.id,)
            ).fetchall():
                self.db.execute("DELETE FROM entries WHERE message=?", (mid,))
            self.db.execute("DELETE FROM giveaways WHERE channel=?", (channel.id,))

    @tasks.loop(seconds=20)
    async def timer(self):
        if not self.bot.is_ready():
            return
        with self.db:
            self.db.execute("""UPDATE tickets SET handler=NULL WHERE EXISTS(SELECT 1 FROM preferences p
              WHERE p.guild=tickets.guild AND p.key='claim:'||tickets.channel AND CAST(p.value AS INTEGER)<=unixepoch())""")
            self.db.execute(
                "DELETE FROM preferences WHERE key GLOB 'claim:*' AND CAST(value AS INTEGER)<=unixepoch()"
            )
        for table, field in (("tickets", "channel"), ("giveaways", "message")):
            for gid, key in self.db.execute(
                f"SELECT guild,{field} FROM {table} WHERE deadline<=unixepoch()"
            ).fetchall():
                g = self.bot.get_guild(gid)
                if not g or g.unavailable or gid not in self.bot.allowed:
                    continue
                try:
                    if table == "tickets":
                        await self.end_ticket(g, key, "Süre doldu")
                    else:
                        await self.finish(g, key)
                except Exception:
                    log.exception("Zamanlanmış işlem başarısız • %s", key)
