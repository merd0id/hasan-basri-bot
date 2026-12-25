"""Bir kanalın veya sunucunun onaylanan kesitini temizle. Silinecekler için sadece mesaj kimliklerini tut."""

import asyncio
import calendar
import logging
import time
from collections import Counter
from datetime import timedelta
from tempfile import SpooledTemporaryFile

import discord

from core.audit import audit_event
from core.errors import error
from core.log_layout import deleted_texts
from core.permissions import access, owner_channel, policy_allows
from core.presentation import heading
from core.screens import ERROR, SUCCESS, personal
from core.theme import ACCENT, GRAY, GREEN, ORANGE, RED
from database.store import Denied
from services.message_match import MessageMatch, excerpt
from services.ranking import LOCAL

SCOPES = {
    "5": "Son 5 mesaj",
    "10": "Son 10 mesaj",
    "30min": "Son yarım saat",
    "1h": "Son 1 saat",
    "1d": "Son 1 gün",
    "1w": "Son 1 hafta",
    "2w": "Son 14 gün",
    "1m": "Son 1 ay",
    "3m": "Son 3 ay",
    "6m": "Son 6 ay",
    "12m": "Son 12 ay",
    "all": "Tümünü temizle",
}
WINDOWS = {
    "30min": timedelta(minutes=30),
    "1h": timedelta(hours=1),
    "1d": timedelta(days=1),
    "1w": timedelta(weeks=1),
    "2w": timedelta(weeks=2),
}


# Temizlik seçimini mesaj sayısı veya başlangıç zamanına çevirir. Ay hesabını Türkiye takvimine
# göre yaparak ay uzunluklarını doğru kullanır.
# Çağıran: Cleanup.
# Kullandığı: database.store.Denied.
def interval(end, scope):
    """Kapsamdan (adet sınırı, başlangıç zamanı) üret. None o sınırı kaldırır."""
    if scope.isdecimal() and 1 <= int(scope) <= 50:
        return int(scope), None
    if scope == "all":
        return None, None
    if scope in WINDOWS:
        return None, end - WINDOWS[scope]
    if scope not in SCOPES:
        raise Denied("Geçersiz kapsam.")
    local = end.astimezone(LOCAL)
    year, month = divmod(local.year * 12 + local.month - 1 - int(scope[:-1]), 12)
    day = min(local.day, calendar.monthrange(year, month + 1)[1])
    return None, local.replace(year=year, month=month + 1, day=day)


# Sunucu genelinde temizlikte tek kanalın kapandığını bildirir. İş durmaz, sıradaki kanala geçer.
# Kullanan: Cleanup.recheck, Cleanup.delete.
# Temel sınıf: database.store.Denied.
class ChannelBlocked(Denied):
    """Bu kanalda silme izni kalmadı."""


# Botun kanalı okuyup mesaj silebildiğini söyler.
# Çağıran: verify, targets, Cleanup.recheck.
def cleanable(channel, me):
    """Temizlik için gereken bot izinlerini denetle."""
    perms = channel.permissions_for(me)
    return perms.view_channel and perms.read_message_history and perms.manage_messages


# Sunucu genelinde taranacak kanalları ve açık konuları bulur. Özel not kanalı ve botun izni
# olmayan kanallar ayrı listelenir, böylece önizleme neyin atlandığını gösterir.
# Çağıran: Cleanup.
# Kullandığı: cleanable.
def targets(guild, notes=None):
    """(taranacak, atlanan) kanallarını döndür. Arşivlenmiş konular alınmaz."""
    found, blocked = [], []
    threads = [t for t in guild.threads if t.parent and not t.archived]
    for channel in (
        *guild.text_channels,
        *guild.voice_channels,
        *guild.stage_channels,
        *threads,
    ):
        usable = str(channel.id) != str(notes) and cleanable(channel, guild.me)
        (found if usable else blocked).append(channel)
    return found, blocked


# Kurucu yetkisini, komut sınırını ve botun silme izinlerini birlikte denetler. Her onay adımında
# yeniden çağrılır.
# Çağıran: cogs.admin.Admin.purge, ScopeMenu.pick, CleanupView.accept, StatusView.refresh ve 3 yer
# daha.
# Kullandığı: core.permissions.owner_channel, core.permissions.policy_allows,
# database.store.Denied.
def verify(i):
    """Silme yetkilerini ve hedef kanalı denetle."""
    ch = owner_channel(i)
    if not policy_allows(i, "temizle"):
        raise Denied("Bu kanalda /temizle komutuna izin verilmiyor.")
    if not cleanable(ch, i.guild.me):
        raise Denied(
            "Botun Kanalı Görüntüle, Mesaj Geçmişini Oku ve Mesajları Yönet izinlerini kontrol et."
        )


# Filtre seçiliyken adet ve tüm geçmiş kapsamlarının neyi saydığını açıkça yazar.
# Çağıran: ScopeMenu, Cleanup.
def matched(scope):
    """Filtreli temizlikte kapsamın görünen adını döndür."""
    if scope == "all":
        return "Eşleşenlerin tümü"
    return f"Eşleşen son {scope} mesaj" if scope.isdecimal() else SCOPES[scope]


# Discord'un toplu silemediği iki haftalık sınır için mesaj kimliği üretir. İki dakikalık pay,
# işlem sürerken sınırın aşılmasını önler.
# Çağıran: Cleanup.scan, Cleanup.delete.
def bulk_cutoff():
    """Discord’un iki haftalık sınırına yakın mesajları tekli silmeye ayır."""
    return discord.utils.time_snowflake(
        discord.utils.utcnow() - timedelta(days=13, hours=23, minutes=58)
    )


# Temizlenecek mesaj sayısını veya süreyi seçtiren kişisel menüdür.
# Kullanan: cogs.admin.Admin.purge.
# Temel sınıf: discord.ui.View.
class ScopeMenu(discord.ui.View):
    # Menüyü Admin bileşenine ve açan kurucuya bağlar, iki dakika sonra kapatır.
    def __init__(self, admin, owner, match=None):
        """Temizliği başlatan kurucunun kapsam seçeneklerini hazırla."""
        super().__init__(timeout=120)
        self.admin = admin
        self.owner = owner
        self.match = match
        if match:
            # Seçenekler sınıfla paylaşılır. Bu menüye özel yazılar için yeni liste kur.
            self.pick.options = [
                discord.SelectOption(label=matched(key), value=key, emoji=opt.emoji)
                for key, opt in zip(SCOPES, self.pick.options, strict=True)
            ]

    # Menü hatasını ortak error işleviyle kullanıcıya gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)

    # Seçen kişiyi ve yetkileri denetleyip Admin.start_cleanup ile önizlemeyi başlatır.
    # Çağıran: menüden seçim.
    # Kullandığı: database.store.Denied, verify, cogs.admin.Admin.start_cleanup.
    @discord.ui.select(
        placeholder="Mesaj sayısı veya süre seç",
        options=[
            discord.SelectOption(
                label=label,
                value=key,
                emoji="⚠️" if key == "all" else "💬" if key.isdecimal() else "🕒",
            )
            for key, label in SCOPES.items()
        ],
    )
    async def pick(self, i, select):
        """Seçilen kapsamla önizlemeyi başlat."""
        if i.user.id != self.owner:
            raise Denied("Bu menü sana ait değil.")
        verify(i)
        scope = select.values[0]
        self.stop()
        await self.admin.start_cleanup(i, scope, from_menu=True, match=self.match)


# Üyenin sağ tık menüsünde temizliğin yerini sorar. Seçim yapılmadan hiçbir kanal taranmaz.
# Kullanan: cogs.context_menus.clean_member.
# Temel sınıf: discord.ui.View.
class PlaceMenu(discord.ui.View):
    # Menüyü açan kurucuya ve seçilen üyeye bağlar. Botun mesajları paneller ve loglar olduğu için
    # sunucu genelinde silinemez.
    # Kullandığı: PlaceMenu.everywhere.
    def __init__(self, admin, owner, match, *, everywhere=True):
        """Bu kanal ve tüm kanallar düğmelerini hazırla."""
        super().__init__(timeout=120)
        self.admin, self.owner, self.match = admin, owner, match
        self.everywhere.disabled = not everywhere

    # Menü hatasını ortak error işleviyle kullanıcıya gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)

    # Düğmeye basanın menüyü açan kurucu olduğunu ve yetkilerin sürdüğünü denetler.
    # Çağıran: PlaceMenu.here, PlaceMenu.everywhere.
    # Kullandığı: database.store.Denied, verify.
    def claim(self, i):
        """Seçimi doğrula ve menüyü kapat."""
        if i.user.id != self.owner:
            raise Denied("Bu menü sana ait değil.")
        verify(i)
        self.stop()

    # Bulunulan kanal için kapsam menüsüne geçer.
    # Çağıran: düğmeye basılması.
    # Kullandığı: PlaceMenu.claim, cogs.admin.Admin.scope_menu.
    @discord.ui.button(emoji="💬", label="Bu kanal", style=discord.ButtonStyle.primary)
    async def here(self, i, button):
        """Yalnızca bu kanalı temizle."""
        self.claim(i)
        await self.admin.scope_menu(i, self.match, mode="edit")

    # Son 14 gün için sunucu genelinde önizleme başlatır.
    # Çağıran: düğmeye basılması, PlaceMenu.
    # Kullandığı: PlaceMenu.claim, cogs.admin.Admin.start_cleanup.
    @discord.ui.button(emoji="🌐", label="Tüm kanallar")
    async def everywhere(self, i, button):
        """Üyenin mesajlarını bütün kanallarda ara."""
        self.claim(i)
        await self.admin.start_cleanup(i, "2w", from_menu=True, match=self.match, server=True)


# Süren temizliğin onay ve durdurma düğmelerini taşır. Görevin aşamasına göre düğme yazısı değişir.
# Kullanan: Cleanup.show.
# Temel sınıf: discord.ui.View.
class CleanupView(discord.ui.View):
    # Aşamaya göre onay düğmesini kaldırır veya kalıcı silme uyarısına çevirir.
    # Kullandığı: CleanupView.accept, CleanupView.cancel.
    def __init__(self, job):
        """Durdurma ve onay düğmelerini çalışan temizlik görevine bağla."""
        super().__init__(timeout=None)
        self.job = job
        if job.phase not in ("review", "confirm"):
            self.remove_item(self.accept)
            self.cancel.label = "Durdur"
        elif job.phase == "confirm":
            self.accept.label = "Kalıcı olarak sil"
            self.accept.style = discord.ButtonStyle.danger

    # Düğmeyi yalnızca temizliği başlatan kişi, aynı kanalda ve en güncel ekranda kullanabilir.
    # Çağıran: her tıklamadan önce discord.py.
    # Kullandığı: cogs.safety.Safety.origin.
    async def interaction_check(self, i):
        """Etkileşimi işleme almadan önce erişimi denetle."""
        return (
            i.user.id == self.job.origin.user.id
            and i.channel_id == self.job.origin.channel_id
            and self.job.view is self
        )

    # Düğme hatasını kullanıcıya kişisel yanıt olarak gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)

    # Yetkileri yeniden denetleyip görevi bir sonraki onay adımına geçirir. Güncel olmayan
    # ekrandaki onay sayılmaz.
    # Çağıran: düğmeye basılması, CleanupView.
    # Kullandığı: verify.
    @discord.ui.button(emoji="🔍", label="İncele ve devam et", style=discord.ButtonStyle.primary)
    async def accept(self, i, button):
        """Geçerli onay adımını ilerlet."""
        verify(i)
        if self.job.view is not self or self.job.cancelled:
            return
        self.stop()
        self.job.view = None
        await i.response.defer()
        self.job.ui = i
        self.job.approved.set()

    # Görevi iptal edildi olarak işaretler ve bekleyen onayı serbest bırakır. Süren silme bir
    # sonraki adımda durur.
    # Çağıran: düğmeye basılması, CleanupView.
    @discord.ui.button(emoji="↩️", label="Vazgeç")
    async def cancel(self, i, button):
        """Bekleyen işlemi iptal et veya durdurma isteği ver."""
        self.job.cancelled = True
        self.job.approved.set()
        self.stop()
        await i.response.edit_message(embed=self.job.card("Durdurma istendi"), view=None)


# On iki dakikayı aşan temizlikte canlı ekranın yerine geçen durum düğmesidir. Discord'un geçici
# mesaj düzenleme süresi dolduğu için gerekir.
# Kullanan: Cleanup.progress.
# Temel sınıf: discord.ui.View.
class StatusView(discord.ui.View):
    """Yeni düğme etkileşimi ile eski ekranı tekrar düzenlenebilir hale getir."""

    # Düğmeyi temizlik görevine bağlar ve bir saat açık tutar.
    def __init__(self, job):
        super().__init__(timeout=3600)
        self.job = job

    # Yeni etkileşimle ilerleme kartını yeniden canlı yapar veya biten işin sonucunu gösterir.
    # Yalnızca işlemi başlatan kurucu kullanabilir.
    # Çağıran: düğmeye basılması.
    # Kullandığı: cogs.safety.Safety.origin, core.screens.personal, verify.
    @discord.ui.button(emoji="🔄", label="Durumu yenile", style=discord.ButtonStyle.primary)
    async def refresh(self, i, button):
        job = self.job
        if i.user.id != job.origin.user.id or i.channel_id != job.origin.channel_id:
            return await personal(i, "Bu işlem sana ait değil.", seconds=ERROR)
        verify(i)
        if job.over or job.phase in ("done", "error"):
            await personal(
                i,
                mode="edit",
                embed=job.card(job.title),
                seconds=ERROR if job.phase == "error" else SUCCESS,
            )
        elif job.ui is job.detached:
            await i.response.defer()
            job.ui = i
            await job.show(job.title, buttons=not job.cancelled)
        else:
            await personal(
                i, mode="edit", embed=job.card("Durum başka ekranda açıldı"), seconds=SUCCESS
            )
        self.stop()

    # Durum düğmesindeki hatayı kullanıcıya kişisel yanıt olarak gösterir.
    # Çağıran: hata oluşunca discord.py.
    # Kullandığı: core.errors.error.
    async def on_error(self, i, exc, item):
        await error(i, exc)


# Bir kanalın veya bütün sunucunun temizliğini tarama, iki onay ve silme adımlarıyla yürütür. Admin görevi izler,
# CleanupView onayları iletir.
# Kullanan: cogs.admin.Admin.start_cleanup.
class Cleanup:
    # Kapsamı ve sayaçları başlatır, bitiş zamanını komut anına sabitler. Sonradan yazılan mesajlar
    # bu yüzden silinmez.
    # Kullandığı: interval, matched, services.message_match.MessageMatch.
    def __init__(self, i, scope, match=None, *, after=None, server=False):
        """Temizlik kapsamını ve ilerleme sayaçlarını başlat."""
        self.origin = self.ui = i
        self.scope = scope
        self.match = match or MessageMatch()
        self.label = matched(scope) if self.match else SCOPES.get(scope, f"Son {scope} mesaj")
        self.limit, self.start = interval(i.created_at, scope)
        self.end = i.created_at
        self.after = self.start
        if after:
            # Seçilen mesaj da silinsin diye sınırı bir önceki kimliğe koy.
            self.after = discord.Object(id=after.id - 1)
            self.start = after.created_at
            self.label = "Seçilen mesaj ve sonrası"
        self.server = server
        self.channel = i.channel
        self.targets, self.blocked = [i.channel], []
        if server:
            notes = i.client.store.get(i.guild.id, "notes_channel")
            self.targets, self.blocked = targets(i.guild, notes)
        self.position = 0
        # Kanal başına aday sayısı. Kimlikler dosyada aynı sırayla durur.
        self.segments = []
        self.done = Counter()
        self.phase = "scan"
        self.scanned = self.count = self.skipped = self.deleted = self.missing = 0
        self.deleted_ids = {}
        self.cancelled = False
        self.approved = asyncio.Event()
        self.view = None
        self.last = 0
        self.started = time.monotonic()
        self.scan_time = self.confirm_time = self.delete_time = 0.0
        self.deleting = None
        # Taramada korunanlar. Silme yüzdesi yalnızca adayları saymalı.
        self.kept = 0
        self.newest = self.oldest = None
        self.samples = []
        self.old = self.bulk = self.individual = 0
        self.pin_revision = 0
        self.detached = None
        # Biten iş yeniden açılınca onay düğmesi göstermesin.
        self.over = False

    # Her silmeden önce yetkiyi yeniler. Sunucu genelinde kurucu yetkisi ile kanal izni ayrı
    # denetlenir, izin kaybı yalnızca o kanalı atlatır.
    # Çağıran: Cleanup.delete_channel, Cleanup.single.
    # Kullandığı: verify, core.permissions.access, cleanable, ChannelBlocked.
    def recheck(self):
        """Üzerinde çalışılan kanal için silme yetkisini doğrula."""
        if not self.server:
            return verify(self.origin)
        access(self.origin, True)
        if not cleanable(self.channel, self.origin.guild.me):
            raise ChannelBlocked("Bu kanalda silme izni kalmadı.")

    # Açılamayan veya silinen kanalı bir kez listeye ekler.
    # Çağıran: Cleanup.scan, Cleanup.delete.
    def block(self):
        """Üzerinde çalışılan kanalı atlananlara ekle."""
        if self.channel not in self.blocked:
            self.blocked.append(self.channel)

    # Kanal sayılarını çoktan aza sıralar. Kart sınırı için ilk on beş kanalı ayrı yazar.
    # Çağıran: Cleanup.card, Cleanup.record.
    def spread(self, counts):
        """Kanal başına mesaj sayılarını yaz."""
        rows = sorted(((n, ch.mention) for ch, n in counts if n), reverse=True)
        lines = [f"{mention} · **{n}**" for n, mention in rows[:15]]
        if len(rows) > 15:
            lines.append(f"ve {len(rows) - 15} kanal daha · {sum(n for n, _ in rows[15:])}")
        return "\n".join(lines)

    # Görevin aşamasını, sayılarını ve kalan süre tahminini karta yazar. Tahmini yalnızca tek tek
    # silme hızından hesaplar.
    # Çağıran: Cleanup.show, Cleanup.progress.
    # Kullandığı: core.presentation.heading, cogs.safety.Safety.origin.
    def card(self, title):
        """Kapsam ve ilerleme bilgilerini karta yerleştir."""
        e = discord.Embed(
            title="🗑️  " + title,
            color={
                "scan": ACCENT,
                "review": ORANGE,
                "confirm": RED,
                "delete": ORANGE,
                "done": GREEN,
            }.get(self.phase, GRAY),
        )
        e.set_author(name=heading("Moderasyon", "/temizle"))
        place = "🌐 Tüm kanallar" if self.server else self.origin.channel.mention
        e.description = f"{place}   ·   **{self.label}**"
        if self.start:
            e.description += (
                f"\n<t:{int(self.start.timestamp())}:f> → <t:{int(self.end.timestamp())}:f>"
            )
        if self.match:
            e.add_field(name="Filtre", value=str(self.match), inline=False)
        if self.server and self.phase in ("scan", "delete"):
            total = len(self.targets if self.phase == "scan" else self.segments)
            e.add_field(
                name="Kanal",
                value=f"{self.position}/{total} · {self.channel.mention}",
                inline=False,
            )
        for label, val in (
            ("İncelenen", self.scanned),
            ("Eşleşen" if self.match else "Aday", self.count),
            ("Korunan", self.skipped),
        ):
            e.add_field(name=label, value=f"**{val:,}**".replace(",", "."))
        if self.phase in ("delete", "done", "error") and self.count:
            done = self.deleted + self.missing + self.skipped - self.kept
            pct = 100 * done // self.count
            e.add_field(
                name=f"Silinen {self.deleted}   ·   Bulunamayan {self.missing}",
                value="▰" * (pct // 5) + "▱" * (20 - pct // 5) + f"  %{pct}",
                inline=False,
            )
        if self.phase in ("review", "confirm") and self.match and self.count:
            dates = [
                f"<t:{int(discord.utils.snowflake_time(key).timestamp())}:f>"
                for key in dict.fromkeys((self.oldest, self.newest))
            ]
            if self.server:
                e.add_field(name="Kanallar", value=self.spread(self.segments), inline=False)
            e.add_field(name="Eşleşme aralığı", value=" → ".join(dates), inline=False)
            e.add_field(name="Örnek mesajlar", value="\n".join(self.samples), inline=False)
        if self.blocked and self.phase != "scan":
            names = " ".join(ch.mention for ch in self.blocked[:10])
            more = f" ve {len(self.blocked) - 10} kanal daha" if len(self.blocked) > 10 else ""
            e.add_field(name="Atlanan kanallar", value=names + more, inline=False)
        if self.phase in ("review", "confirm"):
            e.add_field(
                name="Kalıcı işlem",
                value="Silinen mesajlar geri alınamaz. Sabitlenenler ve yeni mesajlar korunur.",
                inline=False,
            )
        if self.phase in ("review", "confirm") and self.count:
            recent = self.count - self.old
            single = self.old + int(recent == 1)
            e.add_field(
                name="Tahmini silme yöntemi",
                value=f"Toplu {self.count - single}  ·  Tek tek {single}"
                + (
                    "\nEski mesajlar Discord sınırları nedeniyle uzun sürebilir."
                    if self.old
                    else ""
                ),
                inline=False,
            )
        if self.deleting is not None:
            elapsed = (
                self.delete_time
                if self.phase in ("done", "error")
                else time.monotonic() - self.deleting
            )
            info = f"Toplu {self.bulk}  ·  Tek tek {self.individual}"
            done = self.deleted + self.missing + self.skipped - self.kept
            # Toplu silme hızından eski iletilere süre tahmini çıkarmak yanıltıcıdır.
            if self.phase == "delete" and self.individual >= 3 and done < self.count:
                remaining = round(
                    (time.monotonic() - self.single_started) * (self.count - done) / self.individual
                )
                info += f"  ·  Yaklaşık {remaining // 60} dk {remaining % 60} sn kaldı"
            e.add_field(name="Silme yöntemi", value=info, inline=False)
            footer = f"Tarama {self.scan_time:.1f} sn  ·  Onay {self.confirm_time:.1f} sn  ·  Silme {elapsed:.1f} sn"
        else:
            footer = f"{int(time.monotonic() - self.started)} sn  ·  Durumu açmak için /temizle"
        e.set_footer(text=footer)
        return e

    # Kartı yeni aşama ve düğmelerle gösterir. Silme sırasında ekran güncellenemezse yalnızca uyarı
    # yazar, onaylanan işlem kesilmez.
    # Çağıran: Cleanup.ask, Cleanup.run.
    # Kullandığı: CleanupView, Cleanup.card, core.screens.personal.
    async def show(self, title, *, buttons=True):
        """Temizlik ekranını güncelle."""
        if self.view:
            self.view.stop()
        self.title = title
        self.view = CleanupView(self) if buttons else None
        if (not buttons or self.ui is not self.detached) and not self.ui.is_expired():
            try:
                if buttons:
                    await self.ui.edit_original_response(embed=self.card(title), view=self.view)
                else:
                    await personal(
                        self.ui,
                        mode="original",
                        embed=self.card(title),
                        seconds=ERROR if self.phase == "error" else SUCCESS,
                    )
            except discord.HTTPException:
                if self.phase not in ("delete", "done", "error"):
                    raise
                logging.getLogger(__name__).warning("Temizlik kartı güncellenemedi")
        self.last = time.monotonic()

    # Kartı en çok beş saniyede bir yeniler. Uzun işlerde ekran süresi dolmadan StatusView
    # düğmesine geçer.
    # Çağıran: Cleanup.scan, Cleanup.delete.
    # Kullandığı: StatusView, Cleanup.card.
    async def progress(self):
        """Geçici mesajın düzenleme süresi dolmadan donmuş sayaçları kaldır."""
        if time.monotonic() - self.last < 5 or self.cancelled:
            return
        self.last = time.monotonic()
        ui = self.ui
        if ui is self.detached or ui.is_expired():
            return
        try:
            if (
                self.phase in ("scan", "delete")
                and (discord.utils.utcnow() - ui.created_at).total_seconds() >= 720
            ):
                handoff = discord.Embed(
                    title="🗑️  Uzun temizlik · durum takibi",
                    description="Canlı takip süresi doldu. **Durumu yenile** ile ilerlemeyi veya sonucu göster. Düğme kapanırsa **/temizle** kullan.",
                    color=ACCENT,
                )
                await ui.edit_original_response(embed=handoff, view=StatusView(self))
                self.detached = ui
                return
            await ui.edit_original_response(embed=self.card(self.title))
        except discord.HTTPException:
            # İlerleme ekranının kapanması onaylanmış silmeyi kesmemeli.
            logging.getLogger(__name__).warning("Temizlik ilerlemesi gösterilemedi")

    # Hedef kanalları sırayla tarar. Sunucu genelinde açılamayan kanal işi durdurmaz.
    # Çağıran: Cleanup.run.
    # Kullandığı: Cleanup.scan_channel, Cleanup.block.
    async def scan(self, ids):
        """Bütün hedefleri tara ve kanal başına aday sayısını tut."""
        for number, channel in enumerate(self.targets, 1):
            self.position, self.channel = number, channel
            before = self.count
            last = getattr(channel, "last_message_id", None) if self.server else None
            # Son mesajı aralıktan eski olan kanal için Discord'a istek gönderme.
            if last and self.start and discord.utils.snowflake_time(last) < self.start:
                continue
            try:
                await self.scan_channel(ids)
            except (discord.Forbidden, discord.NotFound):
                if not self.server:
                    raise
                self.block()
            if self.cancelled:
                return
            if self.count > before:
                self.segments.append((channel, self.count - before))

    # Kapsamdaki mesaj kimliklerini geçici dosyaya yazar. Sabitlenen ve silinemeyen mesajları
    # atlar, böylece bellek büyük kanallarda dolmaz. Filtre varsa yalnızca eşleşenleri aday yapar.
    # Çağıran: Cleanup.scan.
    # Kullandığı: services.message_match.excerpt, bulk_cutoff, cogs.safety.Safety.origin,
    # Cleanup.progress.
    async def scan_channel(self, ids):
        """Seçim anındaki geçmişi tara ve sabit mesajları koru."""
        cutoff = bulk_cutoff()
        # Filtrede adet eşleşenleri sayar. Yeterli eşleşme bulunana kadar geçmişe devam et.
        limit = None if self.match else self.limit
        async for m in self.channel.history(
            limit=limit, before=self.end, after=self.after, oldest_first=False
        ):
            if self.cancelled:
                return
            self.scanned += 1
            if self.match and not self.match.matches(m):
                pass
            elif m.pinned or not m.type.is_deletable():
                self.skipped += 1
                self.kept += 1
            else:
                ids.write(m.id.to_bytes(8, "little"))
                self.count += 1
                self.old += int(m.id <= cutoff)
                if self.match:
                    self.newest = max(self.newest or m.id, m.id)
                    self.oldest = min(self.oldest or m.id, m.id)
                    if len(self.samples) < 3:
                        self.samples.append(excerpt(m))
                    if self.count == self.limit:
                        return
            await self.progress()

    # Onay ekranını gösterip doksan saniye bekler. Uzun taramada canlı ekran kapandıysa kurucu
    # durumu yeniden açana kadar bir saat bekler. Yanıt gelmezse silmeden iptal eder.
    # Çağıran: Cleanup.run.
    # Kullandığı: Cleanup.show.
    async def ask(self, phase, title):
        """Silmeden önce kapsamı onaya sun."""
        self.phase = phase
        self.approved.clear()
        await self.show(title)
        try:
            closed = self.ui is self.detached or self.ui.is_expired()
            await asyncio.wait_for(self.approved.wait(), 3600 if closed else 90)
        except TimeoutError:
            self.cancelled = True
        return not self.cancelled

    # Onaylanan adayları kanal kanal siler. Sunucu genelinde izni kalkan veya silinen kanalı atlar.
    # Çağıran: Cleanup.run.
    # Kullandığı: Cleanup.delete_channel, Cleanup.block.
    async def delete(self, ids):
        """Bütün hedeflerdeki adayları sil."""
        offset = 0
        for number, (channel, total) in enumerate(self.segments, 1):
            if self.cancelled:
                return
            self.position, self.channel = number, channel
            ids.seek(offset)
            offset += total * 8
            try:
                await self.delete_channel(ids, total * 8)
            except (ChannelBlocked, discord.Forbidden, discord.NotFound):
                if not self.server:
                    raise
                self.block()

    # Silinen mesajları sonuç ve log için sayar. Metin dökümü en çok 500 mesajı kapsar.
    # Çağıran: Cleanup.delete_channel, Cleanup.single.
    def note(self, keys):
        """Silinen kimlikleri kanalıyla birlikte kaydet."""
        room = 500 - sum(map(len, self.deleted_ids.values()))
        self.deleted_ids.setdefault(self.channel.id, []).extend(keys[: max(0, room)])
        self.done[self.channel] += len(keys)
        self.deleted += len(keys)

    # Yeni mesajları toplu, iki haftayı aşanları tek tek siler. Her grupta yetkiyi ve sabitlenen
    # mesajları yeniden denetler.
    # Çağıran: Cleanup.run.
    # Kullandığı: cogs.safety.Safety.origin, Cleanup.read_pins, bulk_cutoff, verify, Cleanup.track
    # ve 2 yer daha.
    async def delete_channel(self, ids, left):
        """Kanaldaki mesajları uygun silme yöntemiyle işle."""
        ch = self.channel
        while not self.cancelled and left and (chunk := ids.read(min(800, left))):
            left -= len(chunk)
            # Discord toplu silmede eski mesajları kabul etmez. Sınırda güvenlik payı bırak.
            keys = [int.from_bytes(chunk[j : j + 8], "little") for j in range(0, len(chunk), 8)]
            pins = await self.read_pins()
            cutoff = bulk_cutoff()
            recent = [discord.Object(id=k) for k in keys if k > cutoff and k not in pins]
            self.skipped += sum(k > cutoff and k in pins for k in keys)
            if len(recent) > 1:
                self.recheck()
                if self.cancelled:
                    return
                self.track(recent)
                await ch.delete_messages(recent, reason=f"/temizle • {self.origin.user.id}")
                self.note([m.id for m in recent])
                self.bulk += len(recent)
                await self.progress()
            singles = [k for k in keys if k <= cutoff]
            if len(recent) == 1:
                singles.insert(0, recent[0].id)
            for key in singles:
                if self.cancelled:
                    return
                # Sabitleme değiştiğinde veya uzun bir API beklemesinden sonra listeyi yenile.
                if self.pin_revision != self.pins_read or time.monotonic() >= self.refresh_at:
                    pins = await self.read_pins()
                if key in pins:
                    self.skipped += 1
                else:
                    await self.single(key)
                await self.progress()

    # Kanalın sabitlenen mesajlarını okur. Okuma sürerken sabitleme değişirse baştan alır, böylece
    # yeni sabitlenen mesaj silinmez.
    # Çağıran: Cleanup.delete.
    # Kullandığı: cogs.safety.Safety.origin.
    async def read_pins(self):
        """Tarama sonrası sabitlenenleri koru. Okuma başarısızsa silmeye devam etme."""
        while True:
            revision = self.pin_revision
            pins = {p.id async for p in self.channel.pins(limit=None)}
            if self.cancelled or revision == self.pin_revision:
                self.pins_read = revision
                self.refresh_at = time.monotonic() + 5
                return pins

    # Silinecek mesajları Admin bileşenine bildirir. Log kanalı yüzlerce ayrı silme kartıyla
    # dolmaz.
    # Çağıran: Cleanup.delete, Cleanup.single.
    # Kullandığı: cogs.safety.Safety.origin, cogs.admin.Admin.track_deleted.
    def track(self, messages):
        # Tek tek silinen eski mesajlar için yüzlerce ayrı kart yerine sonuç kaydı gönder.
        """Silinen iletileri log tekrarı kontrolüne bildir."""
        admin = self.origin.client.get_cog("Admin")
        if admin:
            admin.track_deleted(messages)

    # Eski bir mesajı yetkiyi son kez denetleyerek siler. Daha önce silinmiş mesajı hata değil
    # bulunamayan olarak sayar.
    # Çağıran: Cleanup.delete.
    # Kullandığı: cogs.safety.Safety.origin, verify, Cleanup.track.
    async def single(self, key):
        """Bir mesajı tek başına sil."""
        try:
            # Türü taramada doğruladık. Kimlikten silmek ayrı bir GET gerektirmez.
            m = self.channel.get_partial_message(key)
            self.recheck()
            if self.cancelled:
                return
            self.track([m])
            if not self.individual:
                self.single_started = time.monotonic()
            await m.delete()
            self.note([m.id])
            self.individual += 1
        except discord.NotFound as exc:
            if exc.code != 10008:
                raise
            self.missing += 1

    # Tarama, onay, silme ve sonuç kaydını sırayla yürütür. Hata olsa da sonucu gösterir ve
    # silinenlerin özetini log kanalına gönderir.
    # Kullandığı: Cleanup.show, Cleanup.scan, Cleanup.ask, Cleanup.delete,
    # cogs.safety.Safety.origin ve 3 yer daha.
    async def run(self):
        """Tarama, onay ve silme adımlarını yönet."""
        with SpooledTemporaryFile(max_size=1024 * 1024) as ids:
            await self.show("Geçmiş taranıyor")
            await self.scan(ids)
            if self.cancelled or not self.count:
                self.over = True
                return await self.show(
                    "İptal edildi"
                    if self.cancelled
                    else "Eşleşen mesaj yok"
                    if self.match and not self.skipped
                    else "Silinecek mesaj yok",
                    buttons=False,
                )
            scanned = time.monotonic()
            self.scan_time = scanned - self.started
            if not await self.ask("review", "Kapsamı kontrol et") or not await self.ask(
                "confirm", f"{self.count} mesaj silinsin mi?"
            ):
                self.over = True
                return await self.show("İptal edildi · Mesaj silinmedi", buttons=False)
            self.deleting = time.monotonic()
            self.confirm_time = self.deleting - scanned
            self.phase = "delete"
            title = "İşlem yarıda kaldı"
            try:
                await self.show("Mesajlar siliniyor")
                await self.delete(ids)
                title = "Durduruldu" if self.cancelled else "Temizlik tamamlandı"
                if not self.cancelled and any(ch in self.blocked for ch, _ in self.segments):
                    title = "Tamamlandı · Bazı kanallar atlandı"
                self.phase = "done"
            finally:
                self.samples = []
                self.delete_time = time.monotonic() - self.deleting
                if self.phase == "delete":
                    self.phase = "error"
                await self.show(title, buttons=False)
                await self.record(title)

    # Sonucu log kanalına yazar. Sunucu genelinde önce kanal sayılarını, ardından metni bulunan en
    # çok on kanalın kartını gönderir. Her metin kendi kanalıyla kaydedilir ki log aramasındaki
    # kanal izni korunsun.
    # Çağıran: Cleanup.run.
    # Kullandığı: Cleanup.collect, Cleanup.spread, core.log_layout.deleted_texts,
    # core.audit.audit_event.
    async def record(self, title):
        """Silinen mesajların özetini ve metinlerini logla."""
        bot, guild, actor = self.origin.client, self.origin.guild, self.origin.user.id
        chosen = f" · Filtre: {self.match}" if self.match else ""
        if self.server:
            await audit_event(
                bot,
                guild,
                f"Tüm kanallar · {self.label}{chosen} · {self.deleted} mesaj silindi",
                "message",
                actor_id=actor,
                fields=[("Kanallar", self.spread(self.done.items()))] if self.deleted else [],
                title=title,
            )
        sent = 0
        for channel in [ch for ch, _ in self.done.most_common()] if self.server else [self.channel]:
            items, media = self.collect(channel.id)
            if self.server:
                if not items or sent == 10:
                    continue
                sent += 1
            count = self.done[channel]
            body, full = deleted_texts(guild, items)
            authors = {uid for _, uid, _ in items}
            missing = count - len(items)
            fields = [("Silinen metin", body)] if items else []
            if missing:
                fields.append(("Metni alınamayan", f"{missing} mesaj"))
            # Eksik metin varken tek yazar varsaymak yanlış kişiyi gösterebilir.
            writer = f" · Yazar <@{authors.pop()}>" if len(authors) == 1 and not missing else ""
            await audit_event(
                bot,
                guild,
                f"{channel.mention} · {self.label}{chosen} · {count} mesaj silindi{writer}",
                "message",
                actor_id=actor,
                source_id=channel.id,
                bulk_text=full,
                fields=fields,
                media=media,
                title=title,
            )

    # Silinen mesajların önbellekteki metnini ve görsellerini toplar, görselleri önbellekten siler.
    # Çağıran: Cleanup.record.
    # Kullandığı: core.log_cache.history, core.log_cache.permitted.
    def collect(self, cid):
        """Kanaldaki silinen mesajların (metinler, dosyalar) kaydını döndür."""
        from core.log_cache import history, permitted

        bot, guild = self.origin.client, self.origin.guild
        keys = self.deleted_ids.get(cid)
        items, media = [], []
        if not keys or not getattr(bot, "intents", None) or not permitted(bot, guild, cid):
            return items, media
        remaining = 8 * 1024 * 1024
        db = bot.store.db
        for mid in keys:
            rows = history(bot, guild, cid, mid)
            if not rows:
                continue
            uid, body, *_ = rows[0]
            items.append((mid, uid, body))
            if len(media) == 9:
                continue
            for aid, ext, raw in db.execute(
                "SELECT aid,ext,data FROM log_media WHERE guild=? AND source=? AND original=? AND created>unixepoch()-86400",
                (guild.id, cid, mid),
            ):
                if len(media) < 9 and len(raw) <= remaining:
                    media.append((f"{mid}-{aid}.{ext}", raw))
                    remaining -= len(raw)
        with db:
            db.executemany(
                "DELETE FROM log_media WHERE guild=? AND source=? AND original=?",
                ((guild.id, cid, mid) for mid in keys),
            )
        return items, media
