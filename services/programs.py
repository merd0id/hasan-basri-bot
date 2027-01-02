"""Takviye ve vakit programlarının ortak rol işleri."""

import logging

import discord

from database.store import Denied
from services import club
from services.role_looks import gradients, paint

log = logging.getLogger(__name__)


# Programın rol dağıtabilmesi için gereken koşulları sınar.
# Çağıran: services.vip.configure, services.vakit.configure.
def ready(bot, g):
    """Üye olayları veya Üye rolü eksikse nedenini söyle."""
    if not bot.intents.members:
        raise Denied("Önce üye olaylarını etkinleştir.")
    ids = bot.store.roles(g.id)
    if not ids or not g.get_role(ids[1]):
        raise Denied("Önce /kurulum ile Üye rolünü tanımla.")


# Tercihte kimliği saklanan rolü bulur.
# Çağıran: services.vip, services.vakit, services.role_order.
def role_for(store, g, key):
    return g.get_role(int(store.get(g.id, key) or 0))


# Eksik program rollerini yetkisiz olarak açar. Silinen rol yeniden oluşturulur, duran role
# dokunulmaz.
# Çağıran: services.vip.configure, services.vakit.configure.
# Kullandığı: role_for, services.role_looks.paint.
async def ensure(bot, g, rows, hoist=False):
    """rows öğeleri (tercih anahtarı, ad, ana renk, ikinci renk) biçimindedir."""
    async with club.locks[g.id]:
        for key, name, first, second in rows:
            if role_for(bot.store, g, key):
                continue
            role = await g.create_role(
                name=name,
                permissions=discord.Permissions.none(),
                hoist=hoist,
                reason="Hasan Basri • Topluluk programı",
                **paint(g, first, second if second and gradients(g) else 0),
            )
            bot.store.put(g.id, key, role.id)


# Bot olmayan ve Üye rolünü taşıyan hesapları verir. Programlar yalnızca kaydı onaylananları
# kapsar.
# Çağıran: distribute, services.vip, services.vakit, services.member_facts.
def registered(store, g):
    ids = store.roles(g.id)
    return [m for m in g.members if ids and not m.bot and m.get_role(ids[1])]


# Her üyeyi seçilen role geçirir, hak etmeyenden eski program rolünü alır. Yetki sorunu çıkarsa
# kalan üyelerde aynı hatayı yinelememek için durur.
# Çağıran: services.vip.sweep, services.vakit.sweep.
# Kullandığı: cogs.automation.Automation.sync_role.
async def distribute(bot, g, prefix, pick):
    """pick(üye) verilecek rolü veya None döndürür."""
    automation, store = bot.get_cog("Automation"), bot.store
    held = {
        key
        for (key,) in store.db.execute(
            "SELECT key FROM preferences WHERE guild=? AND substr(key,1,?)=?",
            (g.id, len(prefix), prefix),
        )
    }
    allowed = {m.id for m in registered(store, g)}
    for m in g.members:
        key = f"{prefix}{m.id}"
        role = pick(m) if m.id in allowed else None
        if not role and key not in held:
            continue
        try:
            await automation.sync_role(g, m, role, key, bool(role), True)
        except (Denied, discord.Forbidden) as exc:
            log.warning("Program rolü verilemedi • %s • %s • %s", g.id, prefix, exc)
            return
        except discord.HTTPException as exc:
            log.warning("Program rolü atlandı • %s • %s • %s", g.id, prefix, exc.code)


# Duyuruyu seçilen kanala gönderir. Kanal yoksa veya izin eksikse yalnızca günlüğe yazar.
# Çağıran: services.vip.thank, services.vakit.sweep.
async def announce(g, channel_id, members, **message):
    channel = g.get_channel(int(channel_id or 0))
    if not channel:
        return
    try:
        await channel.send(**message, allowed_mentions=discord.AllowedMentions(users=members))
    except discord.HTTPException as exc:
        log.warning("Program duyurusu gönderilemedi • %s • %s", g.id, exc.code)
