"""Çekilişler, destek kanallarının yaşam döngüsü ve zamanlanmış işler."""

import asyncio
import io
import json
import logging
import time
from typing import Literal

import discord
from discord import app_commands as ac
from discord.ext import commands, tasks

from cogs.controls import conditions, merge_rules, rule_line, rules_text
from cogs.hub import View, module
from cogs.ticket_views import (
    TOPICS,
    Close,
    Open,
    Request,
    close_request,
    staff_role,
    ticket_access,
    topics,
)
from core import suggest
from core.audit import audit_event, destination, profile
from core.loops import resilient
from core.permissions import access, staff_level
from core.theme import GOLD, GREEN
from core.ui import confirm, reply
from core.when import parse_when
from database.modules import draw, enter
from database.release import archive, reroll
from database.store import Denied
from services.registration_cards import duration

log = logging.getLogger(__name__)


# Çekilişin ödül, süre ve katılım bilgilerini karta dizer. Açma, düzenleme ve panel önizlemesi aynı
# görünümü kullanır.
# Çağıran: Events.start_draw, Events.manage, services.previews.draw, services.previews.draw_edit.
def drawing(prize, deadline, winners, cap, role, xp):
    """Çekiliş bilgilerini karta dönüştür."""
    return discord.Embed(
        title="🎉 " + prize,
        description=f"Bitiş <t:{deadline}:R> • {winners} kazanan\nKapasite • {cap or 'Sınırsız'}\nXP • {xp}  /  Rol • "
        + (f"<@&{role}>" if role else "Herkes"),
        color=GOLD,
    )


# Destek panelinin üst metnini hazırlar. Üye talep açmadan önce kanalı kimin okuyabileceğini ve ne
# zaman silineceğini görür.
# Çağıran: Events.setup_support, services.previews.support.
def support_text(title, hours):
    """Destek panelinin üst metni."""
    return f"🎫 **{title}**\nTalebini moderatörler ve kategori yetkilileri görür. Yetkililer son 500 mesajı dışa aktarabilir. Kanal {hours} saat sonra silinir."


# Saniyeyi saat ve dakika olarak yazar. Destek raporundaki yanıt süreleri bununla okunur olur.
# Çağıran: Events.report.
def span(seconds):
    """Saniyeyi okunur süreye çevir."""
    if seconds is None:
        return "—"
    minutes = round(seconds / 60)
    if minutes < 1:
        return "1 dakikadan kısa"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} sa {minutes} dk" if hours else f"{minutes} dk"


# Kapanan talep için özel mesajda gönderilen yıldız düğmesidir. Talep bilgisi düğme kimliğinde
# durduğu için bot yeniden başlasa da çalışır.
# Kullanan: Events.ask_rating, core.bot.Bot.setup_hook.
# Temel sınıf: discord.ui.DynamicItem[discord.ui.Button].
class Rating(
    discord.ui.DynamicItem[discord.ui.Button],
    template=r"hb:rate:([0-9]{1,20}):([0-9]{1,20}):([1-5])",
):
    """Özel mesajdaki yıldız düğmesi. Yalnızca talebi açan üye bir kez kullanabilir."""

    # Sunucu, talep ve yıldız sayısını saklayıp bunları taşıyan düğmeyi kurar.
    def __init__(self, gid, cid, stars):
        self.gid, self.cid, self.stars = gid, cid, stars
        super().__init__(
            discord.ui.Button(
                label=str(stars), emoji="⭐", custom_id=f"hb:rate:{gid}:{cid}:{stars}"
            )
        )

    # Eski mesajdaki düğme kimliğinden Rating nesnesini yeniden üretir. discord.py kalıcı düğmeye
    # basılınca çağırır.
    # Çağıran: kalıcı düğmeye basılınca discord.py.
    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(*map(int, match.groups()))

    # Puanı yalnızca talep sahibi için ve bir kez kaydeder. Otuz günü geçmiş taleplerde düğmeyi
    # kapatır.
    # Çağıran: tıklama veya seçim gelince discord.py.
    async def callback(self, i):
        db = i.client.store.db
        with db:
            saved = (
                self.gid in i.client.allowed
                and db.execute(
                    "UPDATE support_history SET rating=? WHERE guild=? AND channel=? AND user=? AND rating IS NULL AND closed>unixepoch()-2592000",
                    (self.stars, self.gid, self.cid, i.user.id),
                ).rowcount
            )
        text = (
            f"{'⭐' * self.stars}  Teşekkürler, puanın kaydedildi."
            if saved
            else "Bu talep zaten puanlandı veya süresi doldu."
        )
        await i.response.edit_message(embed=discord.Embed(description=text, color=GREEN), view=None)


# Çekiliş mesajındaki kalıcı katılım düğmesidir.
# Kullanan: Events, Events.start_draw, services.previews.draw, services.previews.draw_edit.
# Temel sınıf: View.
class Join(View):
    # Görünümü süresiz kurar, açık çekilişler bot yeniden başlayınca da katılım alır.
    def __init__(self):
        """Kalıcı çekiliş katılım düğmesini kur."""
        super().__init__(timeout=None)

    # Şartları conditions ile denetler, kaydı enter ile yapar ve katılımcı sayısını gösterir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: cogs.hub.module, cogs.controls.conditions, database.modules.enter, core.ui.reply.
    @discord.ui.button(
        emoji="🙋", label="Katıl", style=discord.ButtonStyle.success, custom_id="hb:join"
    )
    async def join(self, i, button):
        """Katılım koşullarını denetleyip üyeyi kaydet."""
        db = module(i, "draw").db
        conditions(i.client.store, i)
        xp = db.execute(
            "SELECT coalesce(sum(messages)*10+sum(adjustment+bonus)+sum(seconds)/30,0) FROM rank_daily WHERE guild=? AND user=?",
            (i.guild_id, i.user.id),
        ).fetchone()[0]
        count = enter(db, i.guild_id, i.message.id, i.user.id, {r.id for r in i.user.roles}, xp)
        await reply(i, "Katıldın", f"Katılımcı sayısı • {count}")


# Çekiliş ve destek komutlarını, talep yaşam döngüsünü ve süreli işleri yürütür.
# Kullanan: core.bot.Bot.load_modules.
# Temel sınıf: commands.Cog.
class Events(commands.Cog):
    # Kilitleri kurar ve kalıcı çekiliş ile destek düğmelerini kaydeder.
    # Kullandığı: Join, cogs.ticket_views.Open, cogs.ticket_views.Close.
    def __init__(self, bot):
        """Çekiliş sonuçlandırma kilidini ve bot bağlantısını hazırla."""
        self.bot = bot
        self.db = bot.store.db
        self.ticket_lock = asyncio.Lock()
        self.draw_lock = asyncio.Lock()
        for view in (Join(), Open(), Close()):
            bot.add_view(view)

    # Bot hazır olunca süreli iş döngüsünü başlatır. Yeniden bağlanmada ikinci döngü açılmaz.
    # Çağıran: Discord olayı on_ready.
    # Kullandığı: Events.timer.
    @commands.Cog.listener()
    async def on_ready(self):
        """Bağlantı hazırken olay takibini başlat."""
        if not self.timer.is_running():
            self.timer.start()

    # Bileşen kaldırılırken süreli iş döngüsünü durdurur.
    # Çağıran: modül kaldırılınca discord.py.
    # Kullandığı: Events.timer.
    def cog_unload(self):
        """Modül kaldırılırken arka plan işlerini sonlandır."""
        self.timer.cancel()

    # Çekiliş mesajını yayımlar ve bilgilerini kaydeder. Bitirme işini timer döngüsü üstlenir.
    # Çağıran: Discord'da /çekiliş komutu, cogs.hub.DrawForm.on_submit,
    # services.live_panel.draw_act.
    # Kullandığı: core.permissions.access, cogs.hub.module, database.store.Denied, drawing, Join.
    @ac.command(
        name="çekiliş", description="Ödül, süre ve isteğe bağlı katılım şartlarıyla çekiliş açar."
    )
    @ac.describe(
        ödül="Kazananlara verilecek ödül",
        süre="Bitişi 3 gün, yarın 20:00 veya cuma 21:30 gibi yaz. En fazla 30 gün.",
        kazanan="Seçilecek farklı üye sayısı",
        limit="Üst sınır, sıfır sınırsız",
        rol="İlgili sunucu rolü",
        xp="Katılım için gereken en düşük toplam XP",
        tag="Kullanıcı adında gereken metin",
        gün="Sunucuda geçirilmesi gereken gün",
        mesaj="Gereken puanlı mesaj sayısı",
        ses="Gereken puanlı ses dakikası",
    )
    async def start_draw(
        self,
        i,
        ödül: ac.Range[str, 1, 120],
        süre: ac.Range[str, 1, 40],
        kazanan: ac.Range[int, 1, 20] = 1,
        limit: ac.Range[int, 0, 10000] = 0,
        rol: discord.Role | None = None,
        xp: ac.Range[int, 0, 10000000] = 0,
        tag: ac.Range[str, 1, 20] | None = None,
        gün: ac.Range[int, 0, 3650] = 0,
        mesaj: ac.Range[int, 0, 1000000] = 0,
        ses: ac.Range[int, 0, 1000000] = 0,
    ):
        """Ödül, süre ve isteğe bağlı katılım şartlarıyla çekiliş açar."""
        access(i)
        module(i, "draw")
        if limit and limit < kazanan:
            raise Denied("Limit kazanan sayısından küçük olamaz.")
        args = (ödül, parse_when(str(süre), time.time()), kazanan, limit, rol.id if rol else 0, xp)
        card, tag = drawing(*args), None if tag == "-" else tag
        if any(extra := (tag, gün, mesaj, ses)):
            card.add_field(name="Ek şartlar", value=rule_line(*extra), inline=False)
        await i.response.send_message(embed=card, view=Join())
        msg = await i.original_response()
        # Katılım, çekiliş kaydı yazılınca açılır. Şartlar ondan önce yerinde olmalı.
        if any(extra):
            merge_rules(self.bot.store, i.guild_id, msg.id, extra)
        with self.db:
            self.db.execute(
                "INSERT INTO giveaways VALUES(?,?,?,?,?,?,?,?,?,NULL)",
                (i.guild_id, msg.id, i.channel_id, *args),
            )

    start_draw.autocomplete("süre")(suggest.staff_times)

    # Çekilişi listeler, düzenler, bitirir, iptal eder veya yeni kazanan seçer. Arşivdeki çekiliş
    # yalnızca yapıldığı kanalda yeniden çekilir.
    # Çağıran: Discord'da /çekilişyönet komutu.
    # Kullandığı: core.permissions.access, database.store.Denied, cogs.hub.module, core.ui.confirm,
    # database.release.reroll ve 6 yer daha.
    @ac.command(
        name="çekilişyönet",
        description="Çekilişleri listeler, düzenler, bitirir veya katılımcıları gösterir.",
    )
    @ac.describe(
        işlem="Yapılacak işlemi seç",
        kimlik="Çekiliş mesajının kimliği",
        sayfa="Birden başlayan sayfa numarası",
        süre="Yeni bitiş. 3 gün, yarın 20:00 veya cuma 21:30 gibi yaz.",
        ödül="Kazananlara verilecek ödül",
        xp="Yeni XP şartı. Önceki katılımlar korunur.",
        şart="Sonraki katılımlar için yeni rol şartı",
        kaldır="Rol şartını kaldır",
        tag="Kullanıcı adında gereken metin. Kaldırmak için - gir.",
        gün="Sunucuda geçirilmesi gereken gün. 0 kaldırır.",
        mesaj="Gereken puanlı mesaj sayısı. 0 kaldırır.",
        ses="Gereken puanlı ses dakikası. 0 kaldırır.",
    )
    async def manage(
        self,
        i,
        işlem: Literal["liste", "katılanlar", "bitir", "iptal", "düzenle", "yeniden"],
        kimlik: str = "",
        sayfa: ac.Range[int, 1, 5000] = 1,
        süre: ac.Range[str, 1, 40] | None = None,
        ödül: ac.Range[str, 1, 120] | None = None,
        xp: ac.Range[int, 0, 10000000] | None = None,
        şart: discord.Role | None = None,
        kaldır: bool = False,
        tag: ac.Range[str, 1, 20] | None = None,
        gün: ac.Range[int, 0, 3650] | None = None,
        mesaj: ac.Range[int, 0, 1000000] | None = None,
        ses: ac.Range[int, 0, 1000000] | None = None,
    ):
        """Çekilişleri listeler, düzenler, bitirir veya katılımcıları gösterir."""
        access(i)
        gid = i.guild_id
        given = (tag, gün, mesaj, ses)
        ruled = any(v is not None for v in given)
        if ruled and işlem != "düzenle":
            raise Denied("Tag, gün, mesaj ve ses şartları için işlem:düzenle seç.")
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
                self.bot, i.guild, f"Yeniden çekiliş • {kimlik} • {winner}", actor_id=i.user.id
            )
            return await reply(i, "Yeni kazanan seçildi", f"{row[1]} • <@{winner}>")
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
            deadline = parse_when(str(süre), time.time()) if süre else end
            if end <= time.time():
                raise Denied("Süre doldu.")
            with self.db:
                self.db.execute(
                    "UPDATE giveaways SET prize=?,deadline=?,role=?,minimum=? WHERE message=?",
                    (ödül or prize, deadline, role, xp, mid),
                )
            channel = i.guild.get_channel_or_thread(cid)
            if ruled:
                rules = merge_rules(self.bot.store, gid, mid, given)
            card = drawing(ödül or prize, deadline, n, cap, role, xp)
            if raw := self.bot.store.get(gid, f"rules:{mid}"):
                card.add_field(name="Ek şartlar", value=rule_line(*json.loads(raw)), inline=False)
            await channel.get_partial_message(mid).edit(embed=card)
            if ruled:
                await channel.send(
                    rules_text(mid, *rules), allowed_mentions=discord.AllowedMentions.none()
                )
        else:
            await i.response.defer(ephemeral=True)
            await self.finish(i.guild, mid, işlem == "iptal")
        await reply(i, "Çekiliş", "İşlem tamamlandı.")

    # Çekilişi bir kez sonuçlandırır, mesajını günceller ve arşive alır. Mesaj silinmiş veya izin
    # kapanmışsa sonucu loga yazıp yine kapatır.
    # Çağıran: Events.manage, Events.timer.
    # Kullandığı: database.modules.draw, core.audit.audit_event, database.release.archive.
    async def finish(self, g, mid, cancel=False):
        """Aynı çekilişin iki kez sonuçlanmasını kilitle önle."""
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
            try:
                if not channel:
                    channel = await g.fetch_channel(cid)
                await channel.get_partial_message(mid).edit(
                    embed=discord.Embed(title=prize, description=title), view=None
                )
            except discord.NotFound:
                await audit_event(self.bot, g, f"Çekiliş mesajı silinmiş • {mid} • {title}")
            except discord.Forbidden:
                # İzin geri gelmeden her turda yeniden denemek yalnızca günlüğü doldurur.
                # Sonuç zaten kesinleşti. Arşive al ve kurucuya bir kez bildir.
                await audit_event(
                    self.bot,
                    g,
                    f"Çekiliş mesajı güncellenemedi, kanal izinlerini kontrol et • <#{cid}> • {mid} • {title}",
                )
            archive(self.db, g.id, mid, cid, prize, result)
            self.bot.store.put(g.id, f"rules:{mid}", None)

    manage.autocomplete("kimlik")(suggest.draws)
    manage.autocomplete("süre")(suggest.staff_times)

    # Destek panelini yayımlar, konu listesini ve kapanış süresini kaydeder.
    # Çağıran: Discord'da /destekkur komutu, cogs.hub.Panel.quick.
    # Kullandığı: core.permissions.access, cogs.hub.module, cogs.ticket_views.topics, support_text,
    # cogs.ticket_views.Open.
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
        """Bu kanala destek paneli kurar. Süre bitiminde talep kanalı silinir."""
        access(i, True)
        store = module(i, "ticket")
        choices = topics(kategoriler or ",".join(TOPICS))
        await i.response.send_message(
            support_text(mesaj, saat),
            view=Open(choices),
        )
        store.put(i.guild_id, "support_panel", (await i.original_response()).id)
        store.put(i.guild_id, "support_hours", saat)
        store.put(i.guild_id, "topics", ",".join(choices))

    # Bir destek konusuna ek yetkili rolü bağlar. Açık talep varken değiştirmez, eski konuşmalar
    # yeni role görünmez.
    # Çağıran: cogs.controls.Controls.support_config, services.setup_panel.support_save.
    # Kullandığı: core.permissions.access, cogs.hub.module, cogs.ticket_views.topics,
    # database.store.Denied, core.ui.confirm.
    async def assign_staff(self, i, kategori, rol):
        """/destekayar: yeni taleplere ek kategori yetkilisi tanımla. Vazgeçilirse False döner."""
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
                return False
            access(i, True)
        store.put(i.guild_id, "staff:" + kategori, rol.id if rol else None)
        return True

    # Üyenin talep formunu açar veya son kapanan talebini puanlar. Yeniden açmada eski kaydı bulup
    # yeni talebe bağlar.
    # Çağıran: Discord'da /destek komutu.
    # Kullandığı: cogs.hub.module, database.store.Denied, Events.rate, cogs.ticket_views.topics,
    # cogs.ticket_views.Request.
    @ac.command(
        name="destek", description="Özel destek talebi açar veya son kapanan talebini puanlar."
    )
    @ac.describe(
        konu="Talebin konusu",
        yeniden="Bu konudaki son kapalı talebine bağlı yeni bir kanal aç",
        puan="Talep açmadan, son kapanan talebine 1–5 arası puan ver",
    )
    async def support(
        self,
        i,
        konu: ac.Range[str, 1, 40] | None = None,
        yeniden: bool = False,
        puan: ac.Range[int, 1, 5] | None = None,
    ):
        """Özel bir destek talebi açar veya son kapanan talebi puanlar."""
        store = module(i, "ticket")
        if puan:
            if konu or yeniden:
                raise Denied("Puan verirken konu veya yeniden alanını doldurma.")
            return await self.rate(i, puan)
        if not store.get(i.guild_id, "support_panel"):
            raise Denied("Önce kurucu /destekkur ile bir panel oluşturmalı.")
        names = topics(store.get(i.guild_id, "topics", ",".join(TOPICS)))
        if konu not in names:
            raise Denied("Talebin için bir konu seç • " + ", ".join(names))
        previous = None
        if yeniden:
            previous = store.db.execute(
                "SELECT channel FROM support_history WHERE guild=? AND user=? AND category=? AND closed>unixepoch()-2592000 ORDER BY closed DESC LIMIT 1",
                (i.guild_id, i.user.id, konu),
            ).fetchone()
            if not previous:
                raise Denied("Bu konuda son 30 günde kapanmış talebin bulunamadı.")
        await i.response.send_modal(Request(konu, previous[0] if previous else None))

    support.autocomplete("konu")(suggest.support_topics)

    # Destek kanalında üstlenme, aktarma, kilit, not, döküm ve ses işlemlerini yapar. Yetki isteyen
    # adımları ayrı denetler ve sonucu loglar.
    # Çağıran: Discord'da /talep komutu, cogs.ticket_views.Close.run,
    # services.live_panel.ticket_act.
    # Kullandığı: cogs.ticket_views.close_request, cogs.ticket_views.ticket_access,
    # database.store.Denied, core.permissions.access, core.log_cache.masked ve 8 yer daha.
    @ac.command(name="talep", description="Bu destek kanalını yönetir. Kapatma kanalı siler.")
    @ac.describe(
        işlem="Yapılacak işlemi seç",
        üye="İşlem yapılacak sunucu üyesi",
        kategori="Yeni kategori adı",
        not_metni="Sadece moderatörlerin göreceği kısa not",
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
            "html",
            "notlar",
            "not-ekle",
            "devret",
        ],
        üye: discord.Member | None = None,
        kategori: ac.Range[str, 1, 40] | None = None,
        not_metni: ac.Range[str, 1, 300] | None = None,
    ):
        """Bu destek kanalını yönetir. Kapatma kanalı siler."""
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
        if işlem in ("notlar", "not-ekle"):
            access(i)
            from core.log_cache import masked

            if işlem == "not-ekle":
                if not not_metni or not not_metni.strip():
                    raise Denied("Not metni gir.")
                with self.db:
                    self.db.execute(
                        "INSERT INTO hb_notes(guild,channel,actor,body) VALUES(?,?,?,?)",
                        (i.guild_id, cid, i.user.id, masked(not_metni)),
                    )
            notes = self.db.execute(
                "SELECT actor,body,created FROM hb_notes WHERE guild=? AND channel=? ORDER BY rowid DESC LIMIT 5",
                (i.guild_id, cid),
            )
            return await i.response.send_message(
                (
                    "\n".join(
                        f"<@{uid}> · <t:{ts}:R>\n{discord.utils.escape_markdown(note)}"
                        for uid, note, ts in notes
                    )
                    or "Henüz not yok."
                )[:1950],
                ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        if işlem in ("dışa-aktar", "html"):
            if self.bot.store.get(i.guild_id, "ticket_off:dışa-aktar"):
                raise Denied("Dışa aktarma kapalı.")
            if not self.bot.intents.message_content:
                raise Denied("Mesaj içeriği erişimini etkinleştir.")
            if not i.channel.permissions_for(i.user).read_message_history:
                raise Denied("Mesaj geçmişi izni gerekiyor.")
            await i.response.defer(ephemeral=True)
            from html import escape

            body = await self.transcript(i.channel)
            if işlem == "html":
                body = (
                    '<!doctype html><meta charset="utf-8"><title>Destek</title><style>body{background:#141625;color:#f8f8ff;font:16px system-ui;max-width:900px;margin:auto;padding:32px}pre{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.8}</style><h1>Destek geçmişi</h1><pre>'
                    + escape(body)
                    + "</pre>"
                )
            await i.followup.send(
                "Son 500 mesaj • Dosyayı özel tut.",
                file=discord.File(
                    io.BytesIO(body.encode()),
                    filename="destek.html" if işlem == "html" else "destek.txt",
                ),
                ephemeral=True,
            )
            await audit_event(
                self.bot, i.guild, f"Talep dışa aktarıldı • {cid}", "support", actor_id=i.user.id
            )
            return
        if işlem in ("ekle", "çıkar", "aktar", "devret"):
            access(i)
        if işlem == "aktar" and kategori not in topics(
            self.bot.store.get(i.guild_id, "topics", ",".join(TOPICS))
        ):
            raise Denied("Talebin taşınacağı kategoriyi seç.")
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
                    if not üye or not staff_level(self.bot.store, i.guild, üye):
                        raise Denied("Bir moderatör veya yönetici seç.")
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
        done = {
            "üstlen": f"🙋 Talebinle <@{handler}> ilgileniyor.",
            "devret": f"🙋 Talebinle artık <@{handler}> ilgileniyor.",
            "aktar": f"📂 Talep **{category}** konusuna taşındı. Yeni bir yetkili ilgilenecek.",
            "uzat": "⏳ Kapanış zamanı 1 gün uzatıldı.",
            "öncelik": "🚩 Talep öncelikli oldu." if priority else "🏳️ Talebin önceliği kaldırıldı.",
            "kilitle": "🔒 Talep sahibinin yazması kapatıldı.",
            "aç": "🔓 Talep sahibi yeniden yazabilir.",
        }.get(işlem) or (
            f"➕ {üye.mention} talebe eklendi."
            if işlem == "ekle"
            else f"➖ {üye.mention} çıkarıldı."
        )
        await send(f"{done}\n-# {category} · Kapanış <t:{deadline}:R>")
        await audit_event(
            self.bot,
            i.guild,
            f"<#{cid}>",
            "support",
            actor_id=i.user.id,
            title=f"Talep · {işlem}",
            fields=(
                ("Kategori", category),
                ("Sorumlu", profile(handler) if handler else "Atanmadı"),
                ("Öncelik", "Öncelikli" if priority else "Normal"),
                ("Kapanış", f"<t:{deadline}:F>"),
            ),
        )

    # Kanalın son 500 mesajını metne çevirir. Parola ve belirteçleri dosyaya girmeden gizler.
    # Çağıran: Events.ticket, Events.keep_transcript.
    # Kullandığı: core.log_cache.masked.
    async def transcript(self, channel):
        """Son 500 mesajı, parola ve belirteçleri gizleyerek metne dönüştür."""
        from core.log_cache import masked

        lines = []
        async for msg in channel.history(limit=500):
            part = " ".join(msg.content.split())
            embeds = " ".join(
                e.description or "" for e in msg.embeds if msg.author.id == self.bot.user.id
            )
            lines.append(f"{msg.created_at.isoformat()} • {msg.author.id} • {part} {embeds}"[:2500])
        return masked("\n".join(reversed(lines)))

    # Kanal silinmeden dökümü özel destek loguna yollar. Başarısız olsa da kapanışı durdurmaz,
    # yalnızca durumunu bildirir.
    # Çağıran: Events.end_ticket.
    # Kullandığı: core.audit.destination, Events.transcript.
    async def keep_transcript(self, g, channel, owner):
        """Kanal silinmeden önce dökümü özel destek loguna gönder. Durum metni döndür.

        Döküm alınamaması kapanışı engellemez.
        """
        if self.bot.store.get(g.id, "ticket_transcript") == "0":
            return "Kapalı"
        target = destination(self.bot, g, "support")[0]
        if not target:
            return "Destek logu ayarlı değil"
        if not self.bot.intents.message_content:
            return "Mesaj içeriği erişimi kapalı"
        try:
            body = await self.transcript(channel)
            await target.send(
                f"📄 Talep dökümü · `{channel.id}` · Açan <@{owner}> · Özel tut.",
                file=discord.File(
                    io.BytesIO(body.encode()[:7_000_000]), filename=f"talep-{channel.id}.txt"
                ),
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException:
            log.warning("Talep dökümü kaydedilemedi • %s", channel.id)
            return "Kaydedilemedi"
        return "Kaydedildi"

    # Talebi kapanan üyeye yıldız düğmelerini özel mesajla yollar. Özel mesajı kapalıysa üye
    # komutla puan verebilir.
    # Çağıran: Events.end_ticket.
    # Kullandığı: Rating.
    async def ask_rating(self, g, cid, uid):
        """Üyeye özel mesajla beş yıldızlı puanlama gönder."""
        user = self.bot.get_user(uid)
        if not user:
            return
        view = discord.ui.View(timeout=None)
        for n in range(1, 6):
            view.add_item(Rating(g.id, cid, n))
        try:
            await user.send(
                embed=discord.Embed(
                    title="Destek talebin kapandı",
                    description=f"**{discord.utils.escape_markdown(g.name)}**\nAldığın desteği nasıl buldun? Puanını 30 gün içinde bir kez verebilirsin.",
                    color=GREEN,
                ),
                view=view,
            )
        except discord.HTTPException:
            # Özel mesajı kapalı üye /destek puan: ile puan verebilir.
            log.info("Puanlama mesajı iletilemedi • %s", cid)

    # Dökümü alıp destek kanalını siler, talebi geçmişe taşır ve puan ister. Süre uzatıldıysa eski
    # zamanlayıcı kapatmaz.
    # Çağıran: Events.timer, cogs.ticket_views.close_request.
    # Kullandığı: Events.clear_voice, Events.keep_transcript, core.audit.audit_event,
    # core.audit.profile, Events.ask_rating.
    async def end_ticket(self, g, cid, actor):
        """Destek talebini kapat."""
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
        saved = "Kanal bulunamadı"
        if channel:
            saved = await self.keep_transcript(g, channel, row[0])
            await channel.delete(reason=f"Talep kapandı • {actor}")
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO support_history VALUES(?,?,?,?,?,unixepoch(),NULL)",
                (g.id, cid, *row),
            )
            self.db.execute(
                "INSERT OR IGNORE INTO hb_closed SELECT guild,channel,opened,unixepoch() FROM hb_support WHERE guild=? AND channel=?",
                (g.id, cid),
            )
            self.db.execute("DELETE FROM tickets WHERE guild=? AND channel=?", (g.id, cid))
        await audit_event(
            self.bot,
            g,
            f"Kanal `{cid}`",
            "support",
            actor_id=actor if isinstance(actor, int) else None,
            title="Talep kapandı",
            fields=(
                ("Açan", profile(row[0])),
                ("Sorumlu", profile(row[1]) if row[1] else "Atanmadı"),
                ("Kategori", row[2]),
                ("Kapanış nedeni", "Elle kapatıldı" if isinstance(actor, int) else actor),
                ("Açılış", f"<t:{int(discord.utils.snowflake_time(cid).timestamp())}:F>"),
                (
                    "Açık kaldığı süre",
                    duration(
                        (discord.utils.utcnow() - discord.utils.snowflake_time(cid)).total_seconds()
                    ),
                ),
                ("Döküm", saved),
            ),
        )
        await self.ask_rating(g, cid, row[0])

    # Üyenin son kapanan talebine komutla puan yazar. Koşul sorgunun içinde olduğu için aynı talep
    # iki kez puanlanamaz.
    # Çağıran: Events.support.
    # Kullandığı: database.store.Denied, core.ui.reply.
    async def rate(self, i, puan):
        """Üyenin son 30 gündeki son kapalı talebine bir kez puan ver."""
        with self.db:
            if not self.db.execute(
                """UPDATE support_history SET rating=? WHERE rating IS NULL AND channel=(
              SELECT channel FROM support_history WHERE guild=? AND user=? AND closed>unixepoch()-2592000 ORDER BY closed DESC,channel DESC LIMIT 1)""",
                (puan, i.guild_id, i.user.id),
            ).rowcount:
                raise Denied("Son talebin yok veya zaten puanladın.")
        await reply(i, "Değerlendirme", f"{puan}/5 • Teşekkürler.")

    ticket.autocomplete("kategori")(suggest.support_topics)

    # Yetkili başına kapanan talebi, ortalama puanı ve ilk yanıt süresini gösterir. Süreleri span
    # ile yazar.
    # Çağıran: Discord'da /destekraporu komutu.
    # Kullandığı: core.permissions.access, core.ui.reply, span.
    @ac.command(
        name="destekraporu",
        description="Son 30 günün taleplerini, ilk yanıt süresini ve ortalama puanı gösterir.",
    )
    async def report(self, i):
        """Son 30 günün taleplerini, ilk yanıt süresini ve ortalama puanı gösterir."""
        access(i)
        rows = self.db.execute(
            """SELECT handler,count(*),avg(rating),avg(first_reply-opened) FROM support_history h
            LEFT JOIN hb_support s ON s.guild=h.guild AND s.channel=h.channel
            WHERE h.guild=? AND closed>unixepoch()-2592000 GROUP BY handler ORDER BY count(*) DESC LIMIT 30""",
            (i.guild_id,),
        ).fetchall()
        timed = self.db.execute(
            "SELECT avg(first_reply-opened),count(first_reply) FROM hb_support WHERE guild=? AND opened>unixepoch()-2592000",
            (i.guild_id,),
        ).fetchone()
        await reply(
            i,
            "Destek performansı",
            f"Ortalama ilk yanıt • **{span(timed[0])}** ({timed[1]} talep)\n\n"
            + (
                "\n".join(
                    f"{f'<@{uid}>' if uid else 'Atanmadı'} • {count} talep • ⭐ {round(avg, 2) if avg else '—'} • İlk yanıt {span(first)}"
                    for uid, count, avg, first in rows
                )
                or "Kapanan talep yok."
            ),
        )

    # Talebe bağlı ses kanalını ve kaydını siler. Aktarma, kapatma ve kanal silinmesi bunu ortak
    # kullanır.
    # Çağıran: Events.ticket, Events.end_ticket, Events.on_guild_channel_delete.
    async def clear_voice(self, g, cid):
        """Talebe bağlı ses kanalını temizle."""
        key = f"support_voice:{cid}"
        vid = self.bot.store.get(g.id, key)
        if vid:
            voice = g.get_channel(int(vid))
            if voice:
                await voice.delete(reason="Destek kapandı")
            self.bot.store.put(g.id, key, None)

    # Elle silinen kanaldaki talep ve çekiliş kayıtlarını temizler. Süreli döngü olmayan kanalda
    # işlem denemez.
    # Çağıran: Discord olayı on_guild_channel_delete.
    # Kullandığı: Events.clear_voice.
    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        """Silinen kanalın ilişkili kayıtlarını güncelle."""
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

    # Mesaj etkinliğini anonim sayaca ekler ve yetkilinin talebe ilk yanıt zamanını yazar. Destek
    # raporu bu zamanı kullanır.
    # Çağıran: Discord olayı on_message.
    # Kullandığı: services.operations.activity, cogs.ticket_views.staff_role,
    # core.permissions.staff_level.
    @commands.Cog.listener()
    async def on_message(self, message):
        if not message.guild or message.guild.id not in self.bot.allowed or message.author.bot:
            return
        gid = message.guild.id
        from services.operations import activity

        activity(self.db, gid, message.author.id, message.channel.id)
        row = self.db.execute(
            "SELECT category,user FROM tickets WHERE guild=? AND channel=?",
            (gid, message.channel.id),
        ).fetchone()
        if not row or row[1] == message.author.id:
            return
        try:
            staff = staff_role(message.guild, self.bot.store, row[0])
        except Denied:
            # Kategori rolü silinmiş olabilir. Moderatörün ilk yanıtı yine kaydedilir.
            staff = None
        if staff_level(self.bot.store, message.guild, message.author) or (
            staff and message.author.get_role(staff.id)
        ):
            with self.db:
                self.db.execute(
                    "UPDATE hb_support SET first_reply=unixepoch() WHERE guild=? AND channel=? AND first_reply IS NULL",
                    (gid, message.channel.id),
                )

    # Etkinliğe katılacağını söyleyen üyeleri başlangıca yakın bir kez etiketler. Seksen kişilik
    # parçalar mesaj sınırını korur.
    # Çağıran: Events.timer.
    async def remind(self):
        """Zamanı gelen etkinlikler için "Katılacağım" diyenleri bir kez etiketle."""
        rows = self.db.execute(
            "SELECT guild,channel,message,title,starts,voice FROM event_reminders WHERE due<=unixepoch() LIMIT 10"
        ).fetchall()
        for gid, cid, mid, title, starts, voice in rows:
            # Kayıt gönderimden önce silinir. Kesintide çift etiketleme yapılmaz.
            with self.db:
                self.db.execute("DELETE FROM event_reminders WHERE message=?", (mid,))
            g = self.bot.get_guild(gid)
            channel = g and g.get_channel_or_thread(cid)
            if gid not in self.bot.allowed or not channel or starts < time.time() - 600:
                continue
            users = [
                uid
                for (uid,) in self.db.execute(
                    "SELECT user FROM votes WHERE guild=? AND channel=? AND message=? AND kind='event' AND value=1 ORDER BY user",
                    (gid, cid, mid),
                )
            ]
            head = f"⏰ **{discord.utils.escape_markdown(title)}** <t:{starts}:R> başlıyor."
            if voice:
                head += f" <#{voice}>"
            for n in range(0, len(users), 80):
                part = users[n : n + 80]
                try:
                    await channel.send(
                        (head + "\n" if not n else "") + " ".join(f"<@{uid}>" for uid in part),
                        reference=discord.MessageReference(
                            message_id=mid, channel_id=cid, fail_if_not_exists=False
                        ),
                        allowed_mentions=discord.AllowedMentions(
                            users=[discord.Object(id=uid) for uid in part], replied_user=False
                        ),
                    )
                except discord.HTTPException:
                    log.warning("Etkinlik hatırlatması gönderilemedi • %s", mid)
                    break

    # Yirmi saniyede bir süresi dolan talep, çekiliş, üstlenme ve hatırlatmaları işler. Log
    # bakımını da daha seyrek çalıştırır.
    # Çağıran: zamanlayıcı (seconds=20), Events.on_ready, Events.cog_unload.
    # Kullandığı: Events.remind, services.operations.supply, core.log_center.tick,
    # Events.end_ticket, Events.finish.
    @tasks.loop(seconds=20)
    @resilient
    async def timer(self):
        """Süresi dolan işlemleri denetle."""
        if not self.bot.is_ready():
            return
        with self.db:
            self.db.execute("""UPDATE tickets SET handler=NULL WHERE EXISTS(SELECT 1 FROM preferences p
              WHERE p.guild=tickets.guild AND p.key='claim:'||tickets.channel AND CAST(p.value AS INTEGER)<=unixepoch())""")
            self.db.execute(
                "DELETE FROM preferences WHERE key GLOB 'claim:*' AND CAST(value AS INTEGER)<=unixepoch()"
            )
        try:
            await self.remind()
        except Exception:
            log.exception("Etkinlik hatırlatması başarısız")
        if self.timer.current_loop % 3 == 0:
            from core.log_center import tick

            try:
                if self.timer.current_loop % 180 == 0:
                    from services.operations import supply

                    for gid in self.bot.allowed:
                        supply(self.db, gid)
                await tick(self.bot)
            except Exception:
                log.exception("Log bakımı veya günlük rapor başarısız")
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
