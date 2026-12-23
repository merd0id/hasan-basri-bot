"""Dönemsel görevlerin tek bir hatada kalıcı olarak durmasını önler."""

import functools
import logging


# Döngü gövdesini try bloğuna alan bir sarmalayıcı döndürür. Tek bir ağ hatası görevi kalıcı
# durdurmasın diye bütün dönemsel görevlerde kullanılır.
# Çağıran: cogs.automation.Automation, cogs.automod.AutoModerator, cogs.events.Events,
# cogs.lobby.Lobbies ve 5 yer daha.
def resilient(func):
    """Beklenmeyen hatayı günlüğe yaz ve döngünün sonraki turda sürmesine izin ver.

    discord.ext.tasks, döngü gövdesinden kaçan hatada görevi bir daha başlatmaz.
    Bu sarmalayıcı @tasks.loop ile fonksiyon arasına konur. İptal (CancelledError)
    Exception sınıfından türemediği için kapanış akışını engellemez.
    """

    # Asıl işlevi çalıştırır, hatayı görevin adıyla günlüğe yazar. functools.wraps özgün adı korur,
    # günlükte hangi görevin bozulduğu görünür.
    # Çağıran: resilient.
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
