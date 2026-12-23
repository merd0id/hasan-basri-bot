"""Tekil silme ve denetim olaylarını geliş sırasından bağımsız eşleştir."""

import asyncio

WINDOW = 2.0


# Silme olayı ile denetim olayının yazarını karşılaştırır. candidates iki yönlü aramada aynı kuralı
# kullanır.
# Çağıran: match.candidates.
def compatible(delete, audit):
    """Yazarı bilinmeyen silme, aynı kanaldaki her tekil denetim kaydına uyabilir."""
    return delete[0] is None or delete[0] == audit[0]


# Mesaj silme ve denetim olayını kısa süre bekletip birbirine bağlar. Discord olay sırasını garanti
# etmediği için iki taraf da bu işlevi çağırır.
# Çağıran: cogs.safety.Safety.on_audit_log_entry_create, services.delete_actor.identify.
async def match(bot, guild_id, channel_id, author_id, *, audit=None):
    """Silmeye denetim kaydını, denetime True döndür. Tek aday yoksa None döndür."""
    if not channel_id or (audit is not None and not author_id):
        return None
    if audit is not None and getattr(audit.extra, "count", None) != 1:
        return None
    loop = asyncio.get_running_loop()
    key = guild_id, channel_id
    pending = vars(bot).setdefault("_pending_message_deletes", {})
    events = pending.setdefault(key, [])
    event = author_id, audit, loop.create_future()
    events.append(event)

    # Bekleme süresi bitince karşılıklı tek aday varsa iki tarafa da sonucu verir. Birden çok
    # ihtimalde boş bırakır, yanlış kişiyi suçlamaz.
    # Çağıran: match.
    # Kullandığı: match.forget, match.candidates.
    def finish():
        # Sonuçlanan olay bir süre daha kalır. Böylece geç gelen kayıt yanlış silmeye bağlanmaz.
        loop.call_later(WINDOW, forget)
        if event[2].done():
            return
        partners = candidates(event)
        if len(partners) == 1 and not partners[0][2].done() and len(candidates(partners[0])) == 1:
            for item, other in ((event, partners[0]), (partners[0], event)):
                item[2].set_result(other[1] or True)
        else:
            event[2].set_result(None)

    # Olayın karşı türündeki uyumlu olayları listeler. finish eşleşmenin iki taraftan da tek
    # olduğunu bununla doğrular.
    # Çağıran: match.finish.
    # Kullandığı: compatible.
    def candidates(item):
        if item[1] is None:
            return [e for e in events if e[1] is not None and compatible(item, e)]
        return [e for e in events if e[1] is None and compatible(e, item)]

    # Süresi dolan olayı bekleyenlerden çıkarır, kanal boşaldıysa anahtarı siler. Bellekte eski
    # olay birikmesini önler.
    # Çağıran: match.finish.
    def forget():
        events.remove(event)
        if not events:
            pending.pop(key, None)

    loop.call_later(WINDOW, finish)
    return await asyncio.shield(event[2])
