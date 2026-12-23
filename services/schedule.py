"""Discord sunucu etkinliği oluşturma."""

from datetime import UTC, datetime

import discord
from discord.http import Route


# Etkinliğin ad, zaman, yer ve tekrar bilgisini Discord API biçiminde hazırlar. Ağ isteğinden ayrı
# olduğu için kolayca sınanır.
# Çağıran: publish.
def payload(title, start, minutes, details, voice, weekly, place):
    """Etkinlik isteğini hazırla. discord.py tekrar kuralını desteklemediği için ham gövde kullanılır."""
    begin = datetime.fromtimestamp(start, UTC)
    data = {
        "name": title,
        "privacy_level": 2,
        "scheduled_start_time": begin.isoformat(),
        "scheduled_end_time": datetime.fromtimestamp(start + minutes * 60, UTC).isoformat(),
        "description": details or "",
        "entity_type": 2 if voice else 3,
    }
    if voice:
        data["channel_id"] = str(voice.id)
    else:
        data["entity_metadata"] = {"location": place[:100]}
    if weekly:
        # frequency 2 haftalık tekrar demektir. Gün, UTC başlangıç gününden alınır.
        data["recurrence_rule"] = {
            "start": begin.isoformat(),
            "frequency": 2,
            "interval": 1,
            "by_weekday": [begin.weekday()],
        }
    return data


# Duyurudan sonra Discord'un Etkinlikler bölümüne kayıt açar. Bu adım başarısız olsa da duyuru
# kalır ve yetkili nedenini görür.
# Çağıran: cogs.community.Community.event.
# Kullandığı: payload.
async def publish(i, title, start, minutes, details, voice, weekly):
    """Etkinliği oluştur ve yetkiliye gösterilecek sonucu döndür. Kart zaten yayımlandı."""
    perms = i.app_permissions
    if not (perms.create_events or perms.manage_events):
        return "Duyuru gönderildi. Discord Etkinlikler için bota Etkinlik Oluştur izni ver."
    place = "#" + getattr(i.channel, "name", "sohbet")
    try:
        event = await i.client.http.request(
            Route("POST", "/guilds/{guild_id}/scheduled-events", guild_id=i.guild_id),
            json=payload(title, start, minutes, details, voice, weekly, place),
            reason=f"/etkinlik | {i.user.id}",
        )
    except discord.HTTPException as exc:
        return f"Duyuru gönderildi ancak Discord etkinliği oluşturulamadı (kod {exc.code}). Botun izinlerini kontrol et."
    return f"Duyuru gönderildi. [Discord etkinliğini aç](https://discord.com/events/{i.guild_id}/{event['id']})"
