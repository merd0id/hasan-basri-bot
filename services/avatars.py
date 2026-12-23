"""Kartlarda kullanılan Discord avatarlarını kısa süreli önbellekle indir."""

import asyncio
from time import monotonic

import discord

_photos = {}


# Avatarı PNG olarak iki saniye sınırıyla indirir ve beş dakika bellekte tutar. Art arda çizilen
# kartlar aynı resmi yeniden indirmez.
# Çağıran: cogs.community.Community.user_info, member_photo.
async def profile_photo(avatar, size=128):
    """Yeni Discord avatarı farklı URL alır. En çok 64 küçük PNG sakla."""
    asset = avatar.with_size(size).with_format("png")
    expires, photo = _photos.get(asset.url, (0, None))
    if expires > monotonic():
        return photo
    photo = await asyncio.wait_for(asset.read(), timeout=2)
    if len(photo) <= 131072:
        if len(_photos) >= 64:
            del _photos[next(iter(_photos))]
        _photos[asset.url] = (monotonic() + 300, photo)
    return photo


# Üyenin görünen avatarını profile_photo ile ister, ağ hatasını yutar. Avatar sunucusundaki sorun
# kart üretimini durdurmasın diye vardır.
# Çağıran: cogs.automation.Automation.members, cogs.ranks.Leaderboard.picture,
# cogs.ranks.Ranks.profile, cogs.ranks.Ranks.send_recap ve 5 yer daha.
# Kullandığı: profile_photo.
async def member_photo(member, size=128):
    """Avatar alınamazsa None döndür. Kart bu durumda baş harfi çizer."""
    avatar = getattr(member, "display_avatar", None)
    if not isinstance(avatar, discord.Asset):
        return None
    try:
        return await profile_photo(avatar, size)
    except (discord.DiscordException, OSError, TimeoutError):
        return None
