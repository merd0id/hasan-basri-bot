"""Sunucuya Nitro takviyesi yapan üyelerin kademeleri, hediyeleri ve kişisel rolü."""

import asyncio
import hashlib
import json
import logging
import re
import unicodedata
from datetime import datetime

import discord

from core.permissions import policy_allows
from core.presentation import progress
from core.theme import BOOST
from database import programs as ledger
from database.store import Denied
from services import member_colors, programs
from services.ranking import today
from services.role_looks import gradients, hexes, paint, parse

log = logging.getLogger(__name__)
# Anahtar: (gereken ay, rol adı, ana renk, ikinci renk). Ay, kesintisiz 30 gün sayılır.
TIERS = {
    "destekci": (0, "💜 Takviyeci", 0xF47FFF, None),
    "sadik": (3, "💜 Sadık Takviyeci", 0xE15CFF, 0xFF9AD5),
    "elit": (6, "💎 Elit Takviyeci", 0xB65CFF, 0xFF73FA),
    "efsane": (12, "👑 Efsane Takviyeci", 0xFF4FD8, 0x8A5CFF),
}
LEVELS = (2, 7, 14)
TEXT = "{üye} sunucumuza takviye yaptı. Teşekkürler! 💜"
DEFAULTS = {"active": False, "xp": 20, "coins": 500, "channel": None, "text": TEXT}
ROLE_ROOM = 240  # Discord'un 250 rol sınırında kurucuya yer bırakır.
STAFF_WORDS = re.compile(
    r"yönetici|yonetici|moderat|kurucu|admin|yetkili|owner|staff|sahib|sahip|founder|\bmod\b|discord|nitro"
)


# Kayıtlı takviye ayarlarını varsayılanlarla tamamlar.
# Çağıran: rate, sweep, services.setup_panel.
def program(store, gid):
    return DEFAULTS | json.loads(store.get(gid, "boost_program") or "{}")


# Üyenin takviyeye başladığı tarihi verir.
# Çağıran: months, tier, cogs.registration.Registration.on_member_update.
def since(member):
    found = getattr(member, "premium_since", None)
    return found if isinstance(found, datetime) else None


# Kesintisiz takviye süresini 30 günlük aylara çevirir.
# Çağıran: tier, badge, showcase, services.member_facts.report.
def months(member):
    start = since(member)
    return max(0, (discord.utils.utcnow() - start).days // 30) if start else 0


# Üyenin ulaştığı en yüksek kademeyi bulur.
# Çağıran: sweep, status_card, services.member_facts.report.
def tier(member):
    if not since(member):
        return None
    return [key for key, row in TIERS.items() if months(member) >= row[0]][-1]


# Takviye yapan üyenin XP bonusunu yüzde olarak verir.
# Çağıran: cogs.ranks.Ranks.credit_message, cogs.ranks.Ranks.refresh.
def rate(store, gid, member):
    if not since(member):
        return 0
    settings = program(store, gid)
    return settings["xp"] if settings["active"] else 0


# Profil ve seviye kartındaki takviye etiketini hazırlar. Program kapalıysa kart değişmez.
# Çağıran: cogs.community.Community.user_info, cogs.ranks.Ranks.profile.
def badge(store, gid, member):
    if not since(member) or not program(store, gid)["active"]:
        return None
    count = months(member)
    return f"TAKVİYE · {count} AY" if count else "TAKVİYE"


# Üyenin seçtiği kart temasını okur. Takviyesi biten üye takviye temasını kullanamaz.
# Çağıran: cogs.community.Community.user_info, cogs.ranks.Ranks, services.previews.
def theme(store, gid, member):
    saved = store.get(gid, f"theme:{member.id}")
    return None if saved == "takviye" and not badge(store, gid, member) else saved


# Ayarları kaydeder. Program açılıyorsa kademe rollerini önce oluşturur, yarım kalan kurulum
# etkin görünmez.
# Çağıran: services.setup_panel.
# Kullandığı: services.programs.ready, services.programs.ensure.
async def configure(bot, g, settings):
    if settings["active"]:
        programs.ready(bot, g)
        await programs.ensure(
            bot, g, [(f"vip_role:{k}", *row[1:]) for k, row in TIERS.items()], hoist=True
        )
    bot.store.put(g.id, "boost_program", json.dumps(settings))


# Ayın hediyesini yatırır. Ekonomi kapalıysa beklenir, ay bitmeden açılırsa ödenir.
# Çağıran: sweep, thank.
def reward(bot, g, member, settings):
    from cogs.hub import enabled

    if settings["coins"] and enabled(bot.store, g.id, "games"):
        month = today().strftime("%Y-%m")
        ledger.gift(bot.store.db, g.id, member.id, month, "gift", settings["coins"])


# Yeni takviyeyi ayda en fazla bir kez duyurur ve hediyesini hemen verir.
# Çağıran: cogs.registration.Registration.on_member_update.
# Kullandığı: services.programs.announce, reward.
async def thank(bot, member):
    g, settings = member.guild, program(bot.store, member.guild.id)
    if not settings["active"] or member not in programs.registered(bot.store, g):
        return
    reward(bot, g, member, settings)
    if not settings["channel"] or not ledger.gift(
        bot.store.db, g.id, member.id, today().strftime("%Y-%m"), "thanks"
    ):
        return
    card = discord.Embed(
        title="💜  Yeni takviye",
        description=settings["text"].replace("{üye}", member.mention)
        + "\n\nAyrıcalıklarını görmek ve kişisel rolünü kurmak için **/takviye** yaz.",
        color=BOOST,
    )
    card.set_thumbnail(url=member.display_avatar.url)
    await programs.announce(g, settings["channel"], [member], content=member.mention, embed=card)


# Kişisel rol adını doğrular. Yetkili gibi görünen ve var olan bir rolü taklit eden adları
# kabul etmez.
# Çağıran: set_own.
def own_name(g, text, current=None):
    from cogs.nickname import BAD

    name = " ".join(unicodedata.normalize("NFKC", text).split())
    plain = name.casefold().replace("i\u0307", "i")
    if not 2 <= len(name) <= 24 or not any(c.isalnum() for c in name):
        raise Denied("Rol adı 2–24 karakter olmalı ve harf veya sayı içermeli.")
    if any(not c.isprintable() or c in "@#:`<>" for c in name) or "http" in plain:
        raise Denied("Rol adında etiket, bağlantı veya özel işaret kullanma.")
    if BAD.search(plain):
        raise Denied("Uygun bir rol adı yaz.")
    if STAFF_WORDS.search(plain) or STAFF_WORDS.search(plain.replace("ı", "i")):
        raise Denied("Yetkili gibi görünen bir ad kullanılamaz.")
    if any(r != current and r.name.casefold().replace("i\u0307", "i") == plain for r in g.roles):
        raise Denied("Bu adla bir rol zaten var. Başka bir ad yaz.")
    return name


# Rol simgesini doğrular. Simge, sunucu takviye düzeyi 2 olduğunda açılır.
# Çağıran: set_own.
def own_icon(g, text):
    from services.stats import emojis

    icon = (text or "").strip()
    if not icon:
        return None
    if "ROLE_ICONS" not in g.features:
        raise Denied("Rol simgesi bu sunucuda açık değil. Simge alanını boş bırak.")
    if list(emojis(icon).items()) != [(icon, 1)] or icon.startswith("<"):
        raise Denied("Simge olarak tek bir standart emoji yaz.")
    return icon


# Takviyecinin kişisel rolünü açar veya günceller. Aynı anda gelen iki istek ikinci bir rol
# açmasın diye renk kilidi altında çalışır.
# Çağıran: OwnRole.on_submit.
# Kullandığı: services.member_colors.bounds, services.member_colors.validate,
# services.member_colors.lift, own_name, own_icon.
async def set_own(bot, g, uid, name, first, second="", icon=""):
    """Rolü ve varsa rengi kapatan daha üstteki rolü döndür."""
    store, key = bot.store, f"vip_own:{uid}"
    async with bot.get_cog("Registration").registry.locks[g.id, "palette"]:
        if not program(store, g.id)["active"]:
            raise Denied("Takviye programı kapalı.")
        staff, member, _ = member_colors.bounds(bot, g)
        user = await g.fetch_member(uid)
        if not since(user):
            raise Denied("Kişisel rol yalnızca sunucuya takviye yapan üyelere açık.")
        if not user.get_role(member.id):
            raise Denied("Önce üyeliğini tamamla.")
        role = programs.role_for(store, g, key)
        fields = paint(g, parse(first), parse(second)) | {"name": own_name(g, name, role)}
        if "ROLE_ICONS" in g.features or icon:
            fields["display_icon"] = own_icon(g, icon)
        if role:
            member_colors.validate(g, role, staff, member)
            await role.edit(**fields, reason="Takviyeci kişisel rolü")
        else:
            if len(g.roles) >= ROLE_ROOM:
                raise Denied("Sunucuda yeni rol için yer kalmadı. Kurucuya haber ver.")
            if fields.get("display_icon", 1) is None:
                del fields["display_icon"]
            role = await g.create_role(
                **fields,
                permissions=discord.Permissions.none(),
                reason="Takviyeci kişisel rolü",
            )
            store.put(g.id, key, role.id)
            # Yeni rol önbelleğe olayla gelir. Kilit erken bırakılırsa ikinci istek rolü göremez.
            for _ in range(30):
                if g.get_role(role.id):
                    break
                await asyncio.sleep(0.1)
        palette = member_colors.palette_ids(store, g.id)
        old = [r for r in user.roles if r.id in palette]
        blocker = await member_colors.lift(
            g, user, role, member_colors.limit(g, staff, member), old
        )
        if not user.get_role(role.id):
            await user.add_roles(role, reason="Takviyeci kişisel rolü")
        if old:
            await user.remove_roles(*old, reason="Kişisel rol rengi seçildi")
        return role, blocker


# Kişisel rolü siler. Elle yetki verilmiş veya botun üstüne taşınmış role dokunmaz.
# Çağıran: clean, Perks.remove, cogs.registration.Registration.
async def drop_own(bot, g, uid):
    """Silinecek rol kaydı varsa True döndür."""
    store, key = bot.store, f"vip_own:{uid}"
    async with bot.get_cog("Registration").registry.locks[g.id, "palette"]:
        if not store.get(g.id, key):
            return False
        role = programs.role_for(store, g, key)
        if role:
            if role.managed or role.permissions.value or role >= g.me.top_role:
                raise Denied("Kişisel rolün yetkisi veya sırası değişmiş. Kurucuya haber ver.")
            await role.delete(reason="Takviyeci kişisel rolü kaldırıldı")
        store.put(g.id, key, None)
        return True


# Takviyesi biten veya ayrılan üyelerin kişisel rollerini kaldırır. Üye listesi eksikse
# ayrıldığı kesin olmayan kimsenin rolü silinmez.
# Çağıran: sweep.
async def clean(bot, g):
    for (key,) in bot.store.db.execute(
        "SELECT key FROM preferences WHERE guild=? AND key GLOB 'vip_own:*'", (g.id,)
    ).fetchall():
        uid = int(key.split(":")[1])
        member = g.get_member(uid)
        if (member and since(member)) or (not member and not g.chunked):
            continue
        try:
            await drop_own(bot, g, uid)
        except (Denied, discord.HTTPException) as exc:
            log.warning("Kişisel rol silinemedi • %s • %s", g.id, exc)


# Takviyecilere açık ayrıcalıkları ayarlara göre yazar.
# Çağıran: showcase, status_card.
def perks(store, g, settings):
    from services import color_access

    lines = [
        "🎨 **Kişisel rol** · Adını ve rengini sen seç"
        + (", iki renkli geçiş kullan" if gradients(g) else "")
        + (", simge ekle" if "ROLE_ICONS" in g.features else ""),
        "👑 **Üye listesinde ayrı yer** · Süre uzadıkça 4 kademe",
        "🖼️ **Özel kart** · Profil ve seviye kartında takviye çerçevesi ve teması",
    ]
    if settings["xp"]:
        lines.append(f"⚡ **%{settings['xp']} fazla XP** · Yazıda ve seste")
    if settings["coins"]:
        lines.append(f"🪙 **Her ay {settings['coins']} BC**")
    locked = [n for n, rule in member_colors.locks(store, g.id).items() if rule[0] == "boost"]
    rule = color_access.access(store, g.id)
    if rule and rule["boost"]:
        lines.append("🖌️ **İsim rengi** · /renk ile istediğin rengi seç")
    if locked:
        lines.append(f"🔓 **{len(locked)} özel isim rengi** · /renk")
    return "\n".join(lines)


# Sunucunun takviye düzeyini ve sonraki düzeye kalan sayıyı gösterir.
# Çağıran: showcase, status_card.
def server_line(g):
    count = g.premium_subscription_count or 0
    goal = next((n for n in LEVELS if n > count), None)
    if not goal:
        return f"**{count} takviye** · En yüksek düzey açık"
    return f"**{count}/{goal} takviye** · {LEVELS.index(goal) + 1}. düzeye {goal - count} kaldı\n{progress(count, goal)}"


# Takviye vitrininin kartını hazırlar.
# Çağıran: publish, refresh.
# Kullandığı: perks, server_line.
def showcase(bot, g):
    settings = program(bot.store, g.id)
    people = sorted(
        (m for m in programs.registered(bot.store, g) if since(m)), key=lambda m: (since(m), m.id)
    )
    card = discord.Embed(
        title="💜  Sunucumuza takviye yap",
        description="Nitro takviyen sunucunun ses kalitesini, emoji ve rol seçeneklerini artırır. "
        "Karşılığında sana şunlar açılır.\n\n" + perks(bot.store, g, settings),
        color=BOOST,
    )
    card.add_field(name="Sunucu düzeyi", value=server_line(g), inline=False)
    card.add_field(
        name="Kademeler",
        value="\n".join(
            f"{name} · {f'{need}. aydan sonra' if need else 'İlk günden'}"
            for need, name, _, _ in TIERS.values()
        ),
        inline=False,
    )
    names = " ".join(m.mention for m in people[:20])
    if len(people) > 20:
        names += f" ve {len(people) - 20} kişi"
    card.add_field(name="Takviyecilerimiz", value=names or "İlk takviyeci sen ol.", inline=False)
    return card.set_footer(text="Sunucu adına dokun → Sunucu Takviyesi")


# Kartın içeriğini kısa bir özete çevirir. Değişmeyen vitrin yeniden düzenlenmez.
# Çağıran: publish, refresh.
def digest(card):
    return hashlib.sha256(json.dumps(card.to_dict(), sort_keys=True).encode()).hexdigest()[:16]


# Vitrini seçilen kanala gönderir ve eskisini kaldırır.
# Çağıran: services.setup_panel.
async def publish(bot, g, channel):
    if not program(bot.store, g.id)["active"]:
        raise Denied("Önce takviye programını aç ve kaydet.")
    perms = channel.permissions_for(g.me)
    if not (perms.view_channel and perms.send_messages and perms.embed_links):
        raise Denied("Botun bu kanalda Mesaj Gönder ve Bağlantı Yerleştir izni olmalı.")
    old = json.loads(bot.store.get(g.id, "boost_panel") or "null")
    card = showcase(bot, g)
    message = await channel.send(
        embed=card, view=Showcase(), allowed_mentions=discord.AllowedMentions.none()
    )
    bot.store.put(g.id, "boost_panel", json.dumps([channel.id, message.id, digest(card)]))
    if old and (room := g.get_channel(old[0])):
        try:
            await room.get_partial_message(old[1]).delete()
        except discord.HTTPException:
            log.warning("Eski takviye vitrini silinemedi • %s", g.id)


# Yayındaki vitrini içerik değiştiğinde yeniler. Mesaj silinmişse kaydı bırakır.
# Çağıran: sweep.
async def refresh(bot, g):
    saved = json.loads(bot.store.get(g.id, "boost_panel") or "null")
    if not saved:
        return
    room, card = g.get_channel(saved[0]), showcase(bot, g)
    if room and digest(card) == saved[2]:
        return
    try:
        if room:
            await room.get_partial_message(saved[1]).edit(embed=card, view=Showcase())
    except discord.NotFound:
        room = None
    except discord.HTTPException as exc:
        log.warning("Takviye vitrini yenilenemedi • %s • %s", g.id, exc.code)
        return
    value = json.dumps([*saved[:2], digest(card)]) if room else None
    bot.store.put(g.id, "boost_panel", value)


# Kademe rollerini, aylık hediyeleri, kişisel rolleri ve vitrini güncel tutar.
# Çağıran: cogs.automation.Automation.programs.
# Kullandığı: services.programs.distribute, clean, refresh, reward.
async def sweep(bot, g):
    store, settings = bot.store, program(bot.store, g.id)
    await clean(bot, g)
    await programs.distribute(
        bot,
        g,
        "auto:vip:",
        lambda m: (
            programs.role_for(store, g, f"vip_role:{key}")
            if settings["active"] and (key := tier(m))
            else None
        ),
    )
    if not settings["active"]:
        return
    for member in programs.registered(store, g):
        if since(member):
            reward(bot, g, member, settings)
    await refresh(bot, g)


# Üyenin takviye durumunu ve açık ayrıcalıkları gösterir.
# Çağıran: open_status, Perks.
def status_card(i):
    from core.presentation import command_card

    store, g, member = i.client.store, i.guild, i.user
    settings = program(store, g.id)
    if start := since(member):
        key = tier(member)
        rest = [row for row in TIERS.values() if row[0] > months(member)]
        body = (
            f"Kademen **{TIERS[key][1]}** · {discord.utils.format_dt(start, 'D')} tarihinden beri"
        )
        if rest:
            when = start.timestamp() + rest[0][0] * 30 * 86400
            body += f"\nSonraki kademe **{rest[0][1]}** · <t:{int(when)}:R>"
    else:
        body = "Henüz takviyen yok. Sunucu adına dokun, **Sunucu Takviyesi** seç."
    card = command_card(i, "Takviye", body)
    card.color = BOOST
    card.add_field(name="Ayrıcalıklar", value=perks(store, g, settings), inline=False)
    card.add_field(name="Sunucu düzeyi", value=server_line(g), inline=False)
    if role := programs.role_for(store, g, f"vip_own:{member.id}"):
        card.add_field(name="Kişisel rolün", value=role.mention, inline=False)
    return card


# Takviye ekranını açar. Komut ve vitrin düğmesi aynı ekranı kullanır.
# Çağıran: cogs.community.Community.boost, Showcase.open.
async def open_status(i):
    from core.screens import MENU, personal

    if not program(i.client.store, i.guild_id)["active"]:
        raise Denied("Takviye programı bu sunucuda henüz açılmadı.")
    await personal(i, embed=status_card(i), view=Perks(i), seconds=MENU)


# Kişisel rolün adını, renklerini ve simgesini alan form.
# Kullanan: Perks.edit.
class OwnRole(discord.ui.Modal, title="Kişisel rolün"):
    def __init__(self, i, role=None):
        super().__init__(timeout=600)
        colors = hexes(role) if role else ["#F47FFF", ""]
        self.name_input = discord.ui.TextInput(
            min_length=2, max_length=24, default=role.name if role else None
        )
        self.first = discord.ui.TextInput(
            min_length=7, max_length=7, default=colors[0].upper() or "#F47FFF"
        )
        self.second = self.icon = None
        self.add_item(discord.ui.Label(text="Rol adı", component=self.name_input))
        self.add_item(
            discord.ui.Label(
                text="Renk", description="HEX kodu. Örneğin #F47FFF", component=self.first
            )
        )
        if gradients(i.guild):
            self.second = discord.ui.TextInput(
                required=False, max_length=7, default=colors[1].upper()
            )
            self.add_item(
                discord.ui.Label(
                    text="İkinci renk",
                    description="Geçişli görünüm için. Tek renk istersen boş bırak.",
                    component=self.second,
                )
            )
        if "ROLE_ICONS" in i.guild.features:
            shown = getattr(role, "unicode_emoji", None) if role else None
            self.icon = discord.ui.TextInput(required=False, max_length=12, default=shown)
            self.add_item(
                discord.ui.Label(
                    text="Simge", description="İsteğe bağlı tek emoji.", component=self.icon
                )
            )

    async def on_submit(self, i):
        from core.audit import audit_event
        from core.screens import MENU, personal

        await i.response.defer()
        role, blocker = await set_own(
            i.client,
            i.guild,
            i.user.id,
            self.name_input.value,
            self.first.value.strip(),
            self.second.value.strip() if self.second else "",
            self.icon.value if self.icon else "",
        )
        card = status_card(i)
        note = f"✅ {role.mention} hazır."
        if blocker:
            note += f" Rengin {blocker.mention} rolünün altında kaldığı için görünmüyor."
        card.description = note + "\n\n" + card.description
        await personal(i, mode="original", embed=card, view=Perks(i), seconds=MENU)
        await audit_event(
            i.client, i.guild, f"Kişisel rol • {role.name}", "role", actor_id=i.user.id
        )


# Takviyecinin kişisel rol düğmeleri. Takviyesi olmayan üye yalnızca bilgileri görür.
# Kullanan: open_status.
class Perks(discord.ui.View):
    def __init__(self, i):
        super().__init__(timeout=300)
        role = programs.role_for(i.client.store, i.guild, f"vip_own:{i.user.id}")
        if not since(i.user):
            self.clear_items()
            return
        self.edit.label = "Rolümü düzenle" if role else "Kişisel rol oluştur"
        if not role:
            self.remove_item(self.remove)

    @discord.ui.button(label="Kişisel rol oluştur", emoji="🎨", style=discord.ButtonStyle.primary)
    async def edit(self, i, button):
        from core.screens import screen_modal

        role = programs.role_for(i.client.store, i.guild, f"vip_own:{i.user.id}")
        await i.response.send_modal(screen_modal(self, OwnRole(i, role)))

    @discord.ui.button(label="Rolü sil", emoji="🗑️")
    async def remove(self, i, button):
        from core.screens import MENU, personal

        await i.response.defer()
        await drop_own(i.client, i.guild, i.user.id)
        card = status_card(i)
        await personal(i, mode="original", embed=card, view=Perks(i), seconds=MENU)


# Vitrinin altındaki kalıcı düğme. Bot yeniden başlasa da çalışır.
# Kullanan: publish, refresh, core.bot.Bot.setup_hook.
class Showcase(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def on_error(self, i, exc, item):
        from core.errors import error

        await error(i, exc)

    @discord.ui.button(
        label="Ayrıcalıklarım", emoji="💜", custom_id="vip:open", style=discord.ButtonStyle.primary
    )
    async def open(self, i, button):
        if i.guild_id not in i.client.allowed or not policy_allows(i, "takviye"):
            raise Denied("Bu kanalda takviye ekranı kullanılamıyor.")
        await open_status(i)
