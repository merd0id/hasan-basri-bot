"""Kanal geçmişinin onaylanan kesitini temizle. Sadece mesaj kimliklerini tut."""

import asyncio
import calendar
import logging
import time
from datetime import timedelta
from tempfile import SpooledTemporaryFile

import discord

from core.audit import audit_event
from core.errors import error
from core.permissions import owner_channel, policy_allows
from core.presentation import heading
from core.screens import ERROR, SUCCESS, personal
from core.theme import ACCENT, GRAY, GREEN, ORANGE, RED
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
    ch = owner_channel(i)
    if not policy_allows(i, "temizle"):
        raise Denied("Bu kanalda /temizle komutuna izin verilmiyor.")
    perms = ch.permissions_for(i.guild.me)
    if not (perms.view_channel and perms.read_message_history and perms.manage_messages):
        raise Denied(
            "Botun Kanalı Görüntüle, Mesaj Geçmişini Oku ve Mesajları Yönet izinlerini kontrol et."
        )


def bulk_cutoff():
    """Discord’un iki haftalık sınırına yakın mesajları tekli silmeye ayır."""
    return discord.utils.time_snowflake(
        discord.utils.utcnow() - timedelta(days=13, hours=23, minutes=58)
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

    @discord.ui.button(emoji="↩️", label="Vazgeç")
    async def cancel(self, i, button):
        """Bekleyen işlemi iptal et veya durdurma isteği ver."""
        self.job.cancelled = True
        self.job.approved.set()
        self.stop()
        await i.response.edit_message(embed=self.job.card("Durdurma istendi"), view=None)


class StatusView(discord.ui.View):
    """Yeni düğme etkileşimi ile eski ekranı tekrar düzenlenebilir hale getir."""

    def __init__(self, job):
        super().__init__(timeout=3600)
        self.job = job

    @discord.ui.button(emoji="🔄", label="Durumu yenile", style=discord.ButtonStyle.primary)
    async def refresh(self, i, button):
        job = self.job
        if i.user.id != job.origin.user.id or i.channel_id != job.origin.channel_id:
            return await personal(i, "Bu işlem sana ait değil.", seconds=ERROR)
        verify(i)
        if job.phase in ("done", "error"):
            await personal(
                i,
                mode="edit",
                embed=job.card(job.title),
                seconds=ERROR if job.phase == "error" else SUCCESS,
            )
        elif job.ui is job.detached and job.phase == "delete":
            await i.response.defer()
            job.ui = i
            await job.show(job.title, buttons=job.phase == "delete" and not job.cancelled)
        else:
            await personal(
                i, mode="edit", embed=job.card("Durum başka ekranda açıldı"), seconds=SUCCESS
            )
        self.stop()

    async def on_error(self, i, exc, item):
        await error(i, exc)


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
        self.deleted_ids = []
        self.cancelled = False
        self.approved = asyncio.Event()
        self.view = None
        self.last = 0
        self.started = time.monotonic()
        self.scan_time = self.confirm_time = self.delete_time = 0.0
        self.deleting = None
        self.old = self.bulk = self.individual = 0
        self.pin_revision = 0
        self.detached = None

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
            done = self.deleted + self.missing + self.skipped - (self.scanned - self.count)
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
                self.phase == "delete"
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

    async def scan(self, ids):
        """Seçim anındaki geçmişi tara ve sabit mesajları koru."""
        cutoff = bulk_cutoff()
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
                self.old += int(m.id <= cutoff)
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
            pins = await self.read_pins()
            cutoff = bulk_cutoff()
            recent = [discord.Object(id=k) for k in keys if k > cutoff and k not in pins]
            self.skipped += sum(k > cutoff and k in pins for k in keys)
            if len(recent) > 1:
                verify(self.origin)
                if self.cancelled:
                    return
                self.track(recent)
                await ch.delete_messages(recent, reason=f"/temizle • {self.origin.user.id}")
                self.deleted_ids.extend(m.id for m in recent[: max(0, 500 - len(self.deleted_ids))])
                self.bulk += len(recent)
                self.deleted += len(recent)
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

    async def read_pins(self):
        """Tarama sonrası sabitlenenleri koru. Okuma başarısızsa silmeye devam etme."""
        while True:
            revision = self.pin_revision
            pins = {p.id async for p in self.origin.channel.pins(limit=None)}
            if self.cancelled or revision == self.pin_revision:
                self.pins_read = revision
                self.refresh_at = time.monotonic() + 5
                return pins

    def track(self, messages):
        # Tek tek silinen eski mesajlar için yüzlerce ayrı kart yerine sonuç kaydı gönder.
        """Silinen iletileri log tekrarı kontrolüne bildir."""
        admin = self.origin.client.get_cog("Admin")
        if admin:
            admin.track_deleted(messages)

    async def single(self, key):
        """Bir mesajı tek başına sil."""
        try:
            # Türü taramada doğruladık. Kimlikten silmek ayrı bir GET gerektirmez.
            m = self.origin.channel.get_partial_message(key)
            verify(self.origin)
            if self.cancelled:
                return
            self.track([m])
            if not self.individual:
                self.single_started = time.monotonic()
            await m.delete()
            if len(self.deleted_ids) < 500:
                self.deleted_ids.append(m.id)
            self.individual += 1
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
            scanned = time.monotonic()
            self.scan_time = scanned - self.started
            if not await self.ask("review", "Kapsamı kontrol et") or not await self.ask(
                "confirm", f"{self.count} mesaj silinsin mi?"
            ):
                return await self.show("İptal edildi · Mesaj silinmedi", buttons=False)
            self.deleting = time.monotonic()
            self.confirm_time = self.deleting - scanned
            self.phase = "delete"
            title = "İşlem yarıda kaldı"
            try:
                await self.show("Mesajlar siliniyor")
                await self.delete(ids)
                title = "Durduruldu" if self.cancelled else "Temizlik tamamlandı"
                self.phase = "done"
            finally:
                self.delete_time = time.monotonic() - self.deleting
                if self.phase == "delete":
                    self.phase = "error"
                await self.show(title, buttons=False)
                from core.log_cache import history, permitted

                lines = []
                media = []
                remaining = 8 * 1024 * 1024
                bot, guild, cid = self.origin.client, self.origin.guild, self.origin.channel.id
                if (
                    self.deleted_ids
                    and getattr(bot, "intents", None)
                    and permitted(bot, guild, cid)
                ):
                    for mid in self.deleted_ids:
                        rows = history(bot, guild, cid, mid)
                        if rows:
                            uid, body, *_ = rows[0]
                            lines.append(f"{mid} • {uid}\n{body}")
                            db = bot.store.db
                            if len(media) < 9:
                                for aid, ext, raw in db.execute(
                                    "SELECT aid,ext,data FROM log_media WHERE guild=? AND source=? AND original=? AND created>unixepoch()-86400",
                                    (guild.id, cid, mid),
                                ):
                                    if len(media) < 9 and len(raw) <= remaining:
                                        media.append((f"{mid}-{aid}.{ext}", raw))
                                        remaining -= len(raw)
                    with bot.store.db:
                        bot.store.db.executemany(
                            "DELETE FROM log_media WHERE guild=? AND source=? AND original=?",
                            ((guild.id, cid, mid) for mid in self.deleted_ids),
                        )
                await audit_event(
                    self.origin.client,
                    self.origin.guild,
                    f"{self.origin.channel.mention} · {self.label} · {self.deleted} mesaj silindi.",
                    "message",
                    actor_id=self.origin.user.id,
                    source_id=cid,
                    bulk_text="\n\n".join(lines),
                    media=media,
                    title=title,
                )
