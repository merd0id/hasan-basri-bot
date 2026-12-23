"""Silinen mesajı kimin sildiğini denetim kaydındaki sayaçlardan bul.

Discord, aynı yetkilinin aynı kanalda aynı kişiden sildiği sonraki mesajlar için yeni kayıt
açmaz. Var olan kaydın sayacını artırır ve bunun için olay göndermez. Kişi kendi mesajını
silerse hiç kayıt oluşmaz. Bu yüzden her silmeden sonra sayaçlar önceki okumayla karşılaştırılır.
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field

import discord

from services import delete_match

OWN_SECONDS = 60


# Denetim kaydı beklenen tek silmedir; kanal ve yazar eşleştirmede kullanılır. unclear işareti
# birden çok aday olduğunda kesin isim yazılmasını önler.
# Kullanan: identify.
@dataclass(eq=False)
class Pending:
    """Sileni henüz bulunmamış mesaj."""

    channel: int
    author: int | None
    entry: object = None
    unclear: bool = False


# Her sunucu için okuma kilidini, kayıt sayaçlarını ve bekleyen silmeleri bir arada tutar.
# Eşzamanlı silmeler aynı okumayı paylaşır.
# Kullanan: state_of.
@dataclass
class State:
    """Sunucunun son denetim okuması ve sonuç bekleyen silmeleri."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    counts: dict = field(default_factory=dict)
    newest: int | None = None
    started: float = -1.0
    problem: str | None = None
    pending: list = field(default_factory=list)


# identify sonucunun log kartına taşınan biçimidir. Kişi kesin değilse isim yerine veya yanında
# açıklama notu bulunur.
# Kullanan: cogs.guard.message_lead, identify.
@dataclass(frozen=True)
class Result:
    """Silen kişi. Kayıt yoksa note nedenini açıklar."""

    user_id: int | None = None
    target: object = None
    label: str = "🗑️ Silen"
    note: str | None = None


# Sunucunun State nesnesini ilk istekte oluşturur. Durum bot nesnesinde tutulur, testler birbirini
# etkilemez.
# Çağıran: baseline, identify.
# Kullandığı: State.
def state_of(bot, guild_id):
    return vars(bot).setdefault("_delete_actors", {}).setdefault(guild_id, State())


# Bot bir mesajı silmeden önce kimliğini kısa süre işaretler. Logda botun sildiği mesaj yanlışlıkla
# üyeye yazılmaz.
# Çağıran: cogs.content_guard.ContentGuard.check, cogs.guard.Guard.on_message,
# core.shortcuts.Launch.open, core.shortcuts.handle ve 2 yer daha.
def mark_own(bot, message_id):
    """Botun birazdan sileceği mesajı işaretle. Discord bu silmeleri kayda geçirmeyebilir."""
    own = vars(bot).setdefault("_own_deletions", {})
    now = time.monotonic()
    for mid in [mid for mid, until in own.items() if until <= now]:
        del own[mid]
    own[message_id] = now + OWN_SECONDS


# Mesajın az önce mark_own ile işaretlenip işaretlenmediğine bakar. identify bot silmelerini
# bununla ayırır.
# Çağıran: identify.
def is_own(bot, message_id):
    return vars(bot).get("_own_deletions", {}).get(message_id, 0) > time.monotonic()


# Bot kullanıcısının kimliğini, henüz giriş yoksa boş değeri döndürür. Açılış anında hata
# oluşmasını engeller.
# Çağıran: refresh, identify.
def bot_id(bot):
    return getattr(getattr(bot, "user", None), "id", None)


# Denetim kaydındaki sayaç artışını bekleyen silmelerle eşleştirir. Artış birden fazla silmeyi
# açıklayabiliyorsa tahmin yapmaz, belirsiz işaretler.
# Çağıran: baseline, identify.
# Kullandığı: bot_id, cogs.registration.Registration.entry.
async def refresh(bot, guild, state):
    """Sayaçları oku ve artışları bekleyen silmelere dağıt. Kilit altında çağrılır."""
    state.started = asyncio.get_running_loop().time()
    me = getattr(guild, "me", None)
    permissions = getattr(me, "guild_permissions", None)
    if not getattr(permissions, "view_audit_log", False):
        state.problem, state.newest = "Denetim Kaydını Görüntüle izni yok", None
        return
    try:
        entries = [
            entry
            async for entry in guild.audit_logs(
                limit=100, action=discord.AuditLogAction.message_delete
            )
        ]
    except discord.HTTPException:
        logging.getLogger(__name__).warning("Denetim kaydı okunamadı • %s", guild.id)
        state.problem, state.newest = "Denetim kaydı okunamadı", None
        return
    state.problem = None
    changed = []
    for entry in entries:
        channel = getattr(getattr(entry.extra, "channel", None), "id", None)
        target = getattr(entry.target, "id", None)
        if entry.user_id == bot_id(bot):
            continue
        # Önceki okuma yoksa eski sayacın ne zaman arttığı bilinemez.
        known = state.newest is not None
        before = state.counts.get(entry.id, 0)
        growth = entry.extra.count - before if known else None
        if growth is None or growth > 0:
            matching = [
                p for p in state.pending if p.channel == channel and p.author in (None, target)
            ]
            changed.append((entry, growth, matching))
    for item in state.pending:
        options = [row for row in changed if item in row[2]]
        if not options or item.entry or item.unclear:
            continue
        entry, growth, matching = options[0]
        if len(options) == 1 and growth is not None and growth >= len(matching):
            item.entry = entry
        else:
            item.unclear = True
    state.counts = {entry.id: entry.extra.count for entry in entries}
    state.newest = max((entry.id for entry in entries), default=0)


# Yeniden bağlanınca önceki sayaçları geçersiz sayıp yeni başlangıç alır. Olay bileşeni bağlantı
# hazır olduğunda çağırır.
# Çağıran: cogs.guard.Guard.read_deletion_counts.
# Kullandığı: state_of, refresh.
async def baseline(bot, guild):
    """Bağlantı kurulunca sayaçları baştan oku. Kopukken artanlar yeni silmeye yazılmasın."""
    state = state_of(bot, guild.id)
    async with state.lock:
        state.newest = None
        await refresh(bot, guild, state)


# Önce anlık denetim olayını, sonra sayaçları dener. Mesaj silme logu bu sonuca göre yetkiliyi,
# botu veya olası yazarı yazar.
# Çağıran: cogs.guard.Guard.on_raw_message_delete.
# Kullandığı: state_of, is_own, Pending, services.delete_match.match, Result ve 3 yer daha.
async def identify(bot, guild, channel_id, message_id, author_id, webhook_id=None):
    """Mesajı silen kişiyi bul. Kesin değilse nedenini belirt."""
    state = state_of(bot, guild.id)
    own = is_own(bot, message_id)
    item = Pending(channel_id, author_id or webhook_id)
    if not own:
        state.pending.append(item)
    try:
        entry = await delete_match.match(bot, guild.id, channel_id, item.author)
        if entry:
            if (entry_id := getattr(entry, "id", None)) is not None:
                state.counts[entry_id] = max(state.counts.get(entry_id, 0), 1)
            return Result(entry.user_id, entry.target, "🗑️ Silen yetkili")
        if own:
            return Result(bot_id(bot), label="🗑️ Silen bot")
        ready = asyncio.get_running_loop().time()
        async with state.lock:
            # Bekleme sırasında yapılan okuma bu silmeyi de kapsar.
            if state.started < ready:
                await refresh(bot, guild, state)
    finally:
        if item in state.pending:
            state.pending.remove(item)
    if item.entry:
        return Result(item.entry.user_id, item.entry.target, "🗑️ Silen yetkili")
    if state.problem:
        return Result(note=state.problem)
    if item.unclear:
        return Result(note="Birden fazla olasılık var")
    if not author_id:
        return Result()
    return Result(author_id, note="Büyük olasılıkla kendisi")
