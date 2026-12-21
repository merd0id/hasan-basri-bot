"""Tekil silme ve denetim olaylarını geliş sırasından bağımsız eşleştir."""

import asyncio

WINDOW = 2.0


async def match(bot, guild_id, channel_id, author_id, *, audit=None):
    """Tek bir silme ve tek bir denetim varsa yetkili kimliğini iki dinleyiciye döndür."""
    if not channel_id or not author_id:
        return None
    key = guild_id, channel_id, author_id
    pending = vars(bot).setdefault("_pending_message_deletes", {})
    if key not in pending:
        loop = asyncio.get_running_loop()
        result = loop.create_future()
        events = []
        pending[key] = events, result

        def finish():
            del pending[key]
            entries = [item for item in events if item is not None]
            actor = None
            if (
                len(events) == 2
                and len(entries) == 1
                and getattr(entries[0].extra, "count", None) == 1
            ):
                actor = entries[0].user_id
            result.set_result(actor)

        loop.call_later(WINDOW, finish)
    events, result = pending[key]
    events.append(audit)
    return await asyncio.shield(result)
