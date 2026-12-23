"""Aynı kişinin art arda silinen mesajlarını tek kartta topla.

İlk kart hemen gönderilir, sonraki silmeler onu günceller. Böylece bot kapanırsa bekleyen kayıt
kaybolmaz. Metinler yalnızca bir dakikalık süre boyunca bellekte tutulur.
"""

import asyncio
import time
from dataclasses import dataclass, field

WINDOW = 60
LIMIT = 10


# Log kartında gösterilecek silinmiş mesajın kimliği, zamanı ve metnidir. shown alanı aynı satırın
# yeniden çizilmesini engeller.
# Kullanan: cogs.guard.Guard.on_raw_message_delete.
@dataclass(eq=False)
class Item:
    """Silinen tek mesaj."""

    mid: int
    sent: int
    text: str
    shown: bool = False


# Aynı kart altında birleşen silmeleri, son kabul anını ve kart mesajını tutar. Kilidi sayesinde
# kart aynı anda iki kez güncellenmez.
# Kullanan: post.
@dataclass(eq=False)
class Group:
    until: float = 0
    items: list = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    card: object = None


# Silmeyi anahtarına uygun gruba ekler ve gerekirse kartı günceller. Yetkili çok mesaj sildiğinde
# log kanalı kart yığınıyla dolmaz.
# Çağıran: cogs.guard.Guard.on_raw_message_delete.
# Kullandığı: Group.
async def post(bot, key, item, render):
    """Mesajı açık karta ekle, yoksa yeni kart başlat.

    render(items, card), kartı gönderir veya günceller. Sıradaki silmeler tek güncellemede birleşir.
    """
    groups = vars(bot).setdefault("_delete_groups", {})
    now = time.monotonic()
    for old in [k for k, g in groups.items() if g.until <= now]:
        del groups[old]
    group = groups.get(key)
    if not group or len(group.items) >= LIMIT or any(i.mid == item.mid for i in group.items):
        group = groups[key] = Group()
    group.items.append(item)
    group.until = now + WINDOW
    async with group.lock:
        if item.shown:
            return
        batch = list(group.items)
        card = await render(batch, group.card)
        if not card:
            # Kart gönderilemediyse sonraki silme baştan denesin.
            if groups.get(key) is group:
                del groups[key]
            return
        group.card = card
        for entry in batch:
            entry.shown = True
