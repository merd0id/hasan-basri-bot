"""Kanal geçmişinin onaylanan kesitini temizle. Sadece mesaj kimliklerini tut."""

import asyncio
import calendar
import time
from datetime import timedelta
from tempfile import SpooledTemporaryFile

import discord

from core.audit import audit_event
from core.errors import error
from core.permissions import access, policy_allows
from database.store import Denied
from services.ranking import LOCAL

SCOPES = {
    "5": "Son 5 mesaj",
    "10": "Son 10 mesaj",
    "30min": "Son yarım saat",
    "1h": "Son 1 saat",
    "1d": "Son 1 gün",
    "1w": "Son 1 hafta",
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
}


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


def verify(i):
    """Silme yetkilerini ve hedef kanalı denetle."""
    g, _, _ = access(i, True)
    ch = i.channel
    if not isinstance(ch, discord.TextChannel) or not policy_allows(i, "temizle"):
        raise Denied("Yalnızca izin verilen metin kanalında çalışır.")
    perms = ch.permissions_for(g.me)
    if not (perms.view_channel and perms.read_message_history and perms.manage_messages):
        raise Denied(
            "Botun Kanalı Görüntüle, Mesaj Geçmişini Oku ve Mesajları Yönet izinlerini kontrol et."
        )


class ScopeMenu(discord.ui.View):
    def __init__(self, admin, owner):
        """Temizliği başlatan kurucunun kapsam seçeneklerini hazırla."""
        super().__init__(timeout=120)
        self.admin = admin
        self.owner = owner

    async def on_error(self, i, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)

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
        await self.admin.start_cleanup(i, scope, from_menu=True)


class CleanupView(discord.ui.View):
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

    async def interaction_check(self, i):
        """Etkileşimi işleme almadan önce erişimi denetle."""
        return (
            i.user.id == self.job.origin.user.id
            and i.channel_id == self.job.origin.channel_id
            and self.job.view is self
        )

    async def on_error(self, i, exc, item):
        """Etkileşim hatasını kullanıcıya bildir."""
        await error(i, exc)

    @discord.ui.button(label="İncele ve devam et", style=discord.ButtonStyle.primary)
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

    @discord.ui.button(label="Vazgeç")
    async def cancel(self, i, button):
        """Bekleyen işlemi iptal et veya durdurma isteği ver."""
        self.job.cancelled = True
        self.job.approved.set()
        self.stop()
        await i.response.edit_message(embed=self.job.card("Durdurma istendi"), view=None)


class Cleanup:
    def __init__(self, i, scope):
        """Temizlik kapsamını ve ilerleme sayaçlarını başlat."""
        self.origin = self.ui = i
        self.scope = scope
        self.label = SCOPES.get(scope, f"Son {scope} mesaj")
        self.limit, self.start = interval(i.created_at, scope)
        self.end = i.created_at
        self.phase = "scan"
        self.scanned = self.count = self.skipped = self.deleted = self.missing = 0
        self.cancelled = False
        self.approved = asyncio.Event()
        self.view = None
        self.last = 0
        self.started = time.monotonic()

    def card(self, title):
        """Kapsam ve ilerleme bilgilerini karta yerleştir."""
        e = discord.Embed(
            title="🗑️  " + title,
            color={
                "scan": 0x968AFF,
                "review": 0xF8B955,
                "confirm": 0xEF6363,
                "delete": 0xEBA45D,
                "done": 0x36CBAB,
            }.get(self.phase, 0x969BBC),
        )
        e.set_author(name="HASAN BASRİ    /    KANAL TEMİZLİĞİ")
        e.description = f"{self.origin.channel.mention}   ·   **{self.label}**"
        if self.start:
            e.description += (
                f"\n<t:{int(self.start.timestamp())}:f> → <t:{int(self.end.timestamp())}:f>"
            )
        for label, val in (
            ("İncelenen", self.scanned),
            ("Aday", self.count),
            ("Korunan", self.skipped),
        ):
            e.add_field(name=label, value=f"**{val:,}**".replace(",", "."))
        if self.phase in ("delete", "done", "error") and self.count:
            done = self.deleted + self.missing + self.skipped - (self.scanned - self.count)
            pct = 100 * done // self.count
            e.add_field(
                name=f"Silinen {self.deleted}   ·   Bulunamayan {self.missing}",
                value="▰" * (pct // 5) + "▱" * (20 - pct // 5) + f"  %{pct}",
                inline=False,
            )
        if self.phase in ("review", "confirm"):
            e.add_field(
                name="Kalıcı işlem",
                value="Silinen mesajlar geri alınamaz. Sabitlenenler ve yeni mesajlar korunur.",
                inline=False,
            )
        e.set_footer(
            text=f"{int(time.monotonic() - self.started)} sn  ·  Uzun işlemlerde /temizle ile durumu aç."
        )
        return e

    async def show(self, title, *, buttons=True):
        """Temizlik ekranını güncelle."""
        if self.view:
            self.view.stop()
        self.title = title
        self.view = CleanupView(self) if buttons else None
        if not self.ui.is_expired():
            await self.ui.edit_original_response(embed=self.card(title), view=self.view)
        self.last = time.monotonic()

    async def progress(self):
        """Silme sayaçlarını kullanıcıya yansıt."""
        if time.monotonic() - self.last < 5 or self.cancelled:
            return
        self.last = time.monotonic()
        if not self.ui.is_expired():
            await self.ui.edit_original_response(embed=self.card(self.title))

    async def scan(self, ids):
        """Seçim anındaki geçmişi tara ve sabit mesajları koru."""
        async for m in self.origin.channel.history(
            limit=self.limit, before=self.end, after=self.start, oldest_first=False
        ):
            if self.cancelled:
                return
            self.scanned += 1
            if m.pinned or not m.type.is_deletable():
                self.skipped += 1
            else:
                ids.write(m.id.to_bytes(8, "little"))
                self.count += 1
            await self.progress()

    async def ask(self, phase, title):
        """Silmeden önce kapsamı onaya sun."""
        self.phase = phase
        self.approved.clear()
        await self.show(title)
        try:
            await asyncio.wait_for(self.approved.wait(), 90)
        except TimeoutError:
            self.cancelled = True
        return not self.cancelled

    async def delete(self, ids):
        """Mesajları uygun silme yöntemiyle işle."""
        ch = self.origin.channel
        ids.seek(0)
        while not self.cancelled and (chunk := ids.read(800)):
            # Discord toplu silmede eski mesajları kabul etmez. Sınırda güvenlik payı bırak.
            keys = [int.from_bytes(chunk[j : j + 8], "little") for j in range(0, len(chunk), 8)]
            cutoff = discord.utils.time_snowflake(
                discord.utils.utcnow() - timedelta(days=14) + timedelta(minutes=2)
            )
            if keys[0] > cutoff:
                pins = {p.id async for p in ch.pins(limit=None)}
                recent = [discord.Object(id=k) for k in keys if k > cutoff and k not in pins]
                self.skipped += sum(k > cutoff and k in pins for k in keys)
                if recent:
                    verify(self.origin)
                    if self.cancelled:
                        return
                    if len(recent) > 1:
                        self.track(recent)
                        await ch.delete_messages(recent, reason=f"/temizle • {self.origin.user.id}")
                        self.deleted += len(recent)
                    else:
                        await self.single(recent[0].id)
                    await self.progress()
            for key in keys:
                if self.cancelled:
                    return
                if key <= cutoff:
                    await self.single(key)
                    await self.progress()

    def track(self, messages):
        # Tek tek silinen eski mesajlar için yüzlerce ayrı kart yerine sonuç kaydı gönder.
        """Silinen iletileri log tekrarı kontrolüne bildir."""
        admin = self.origin.client.get_cog("Admin")
        if admin:
            admin.track_deleted(messages)

    async def single(self, key):
        """Bir mesajı tek başına sil."""
        try:
            m = await self.origin.channel.fetch_message(key)
            if m.pinned or not m.type.is_deletable():
                self.skipped += 1
                return
            verify(self.origin)
            if self.cancelled:
                return
            self.track([m])
            await m.delete()
            self.deleted += 1
        except discord.NotFound as exc:
            if exc.code != 10008:
                raise
            self.missing += 1

    async def run(self):
        """Tarama, onay ve silme adımlarını yönet."""
        with SpooledTemporaryFile(max_size=1024 * 1024) as ids:
            await self.show("Geçmiş taranıyor")
            await self.scan(ids)
            if self.cancelled or not self.count:
                return await self.show(
                    "İptal edildi" if self.cancelled else "Silinecek mesaj yok", buttons=False
                )
            if not await self.ask("review", "Kapsamı kontrol et") or not await self.ask(
                "confirm", f"{self.count} mesaj silinsin mi?"
            ):
                return await self.show("İptal edildi · Mesaj silinmedi", buttons=False)
            self.phase = "delete"
            title = "İşlem yarıda kaldı"
            try:
                await self.show("Mesajlar siliniyor")
                await self.delete(ids)
                title = "Durduruldu" if self.cancelled else "Temizlik tamamlandı"
                self.phase = "done"
            finally:
                if self.phase == "delete":
                    self.phase = "error"
                await audit_event(
                    self.origin.client,
                    self.origin.guild,
                    f"{self.origin.channel.mention} · {self.label} · {self.deleted} mesaj silindi.",
                    "message",
                    actor_id=self.origin.user.id,
                    title=title,
                )
                await self.show(title, buttons=False)
