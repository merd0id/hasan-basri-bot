"""Dönemsel görevlerin tek bir hatada kalıcı olarak durmasını önler."""

import functools
import logging


def resilient(func):
    """Beklenmeyen hatayı günlüğe yaz ve döngünün sonraki turda sürmesine izin ver.

    discord.ext.tasks, döngü gövdesinden kaçan hatada görevi bir daha başlatmaz.
    Bu sarmalayıcı @tasks.loop ile fonksiyon arasına konur. İptal (CancelledError)
    Exception sınıfından türemediği için kapanış akışını engellemez.
    """

    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except Exception:
            logging.getLogger(func.__module__).exception(
                "Dönemsel görev başarısız, sonraki turda yeniden denenecek: %s",
                func.__qualname__,
            )

    return wrapper
