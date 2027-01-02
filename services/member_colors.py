"""Üyelerin yalnızca botun oluşturduğu, yetkisiz renk rollerini değiştirmesini sağla."""

import json
import re
from functools import lru_cache

import discord

from database.store import Denied
from services.canvas import MUTED, PANEL, TRACK, WHITE, Canvas
from services.registration import registration_roles

# Bu izinlerden birini taşıyan rol yetkili sayılır ve renk rollerinin üstünde kalır.
POWERS = discord.Permissions(
    administrator=True,
    manage_guild=True,
    manage_roles=True,
    manage_channels=True,
    manage_messages=True,
    manage_nicknames=True,
    kick_members=True,
    ban_members=True,
    moderate_members=True,
    mute_members=True,
    deafen_members=True,
    move_members=True,
).value
PALETTE = {
    "Mercan": 0xFF665E,
    "Kehribar": 0xFFAF38,
    "Limon": 0xF5D94B,
    "Zümrüt": 0x25C982,
    "Turkuaz": 0x24C9D2,
    "Mavi": 0x529BFF,
    "Mor": 0xAD80FA,
    "Pembe": 0xF77CB5,
    "Bordo": 0x992442,
    "Yakut": 0xEC174B,
    "Şeftali": 0xFFAB91,
    "Bakır": 0xB86E41,
    "Altın": 0xFFD700,
    "Adaçayı": 0xA9C9A4,
    "Nane": 0x74F9C4,
    "Orman": 0x18844B,
    "Buz": 0xB6E8FF,
    "Okyanus": 0x007EAE,
    "Lacivert": 0x4056A1,
    "Lavanta": 0xC7B4FF,
    "Fuşya": 0xEB30C0,
    "Gül": 0xFB7185,
    "Gümüş": 0xACB6C7,
    "İnci": 0xFFF6EA,
}


# Sunucunun sonradan eklediği renkleri JSON ayarından okur. Ayar yoksa boş sözlük döner ve yalnızca
# hazır palet kullanılır.
# Çağıran: cogs.dashboard.Dashboard.perform, cogs.registration.show_palette,
# cogs.registration.color_log, cogs.registration.SaveColor.on_submit ve 9 yer daha.
def custom_colors(store, gid):
    return json.loads(store.get(gid, "custom_colors", "{}"))


# Yalnızca takviye yapanlara veya belirli seviyeye açık renkleri okur.
# Çağıran: apply_color, drop_boost, set_lock, cogs.registration.ColorPicker.render ve 3 yer daha.
def locks(store, gid):
    """{renk: ["boost", 0] veya ["level", seviye]} sözlüğü."""
    return json.loads(store.get(gid, "palette_locks", "{}"))


# Paletteki renklerin oluşturulmuş rol kimliklerini verir.
# Çağıran: keep_visible, services.vip.set_own.
def palette_ids(store, gid):
    return {int(store.get(gid, "palette:" + n, 0)) for n in PALETTE | custom_colors(store, gid)}


# Kilidin koşulunu üyeye tek cümleyle açıklar.
# Çağıran: apply_color, options, cogs.registration.ColorPicker.render.
def lock_text(rule):
    return "Takviye yapanlara özel" if rule[0] == "boost" else f"Seviye {rule[1]} ile açılır"


# Üyenin kilitli rengi kullanabildiğini denetler. Kurucu bütün renkleri deneyebilir.
# Çağıran: apply_color, cogs.registration.ColorPicker.render.
# Kullandığı: services.ranking.level, services.ranking.Ranking.scores.
def unlocked(bot, guild, user, rule):
    """Üye rengin koşulunu karşılıyor mu?"""
    from services.ranking import level

    if not rule or user.id == guild.owner_id:
        return True
    if rule[0] == "boost":
        return bool(user.premium_since)
    ranks = bot.get_cog("Ranks")
    scores = ranks.data.scores(guild.id, user=user.id) if ranks else []
    return bool(scores) and level(scores[0].xp) >= rule[1]


# Paletteki rengi herkese, takviye yapanlara veya belirli seviyeye açar. Rengi kullananlardan geri
# almaz.
# Çağıran: services.systems_panel.update.
# Kullandığı: custom_colors, locks, database.store.Denied.
def set_lock(store, gid, name, rule, need):
    if not isinstance(name, str) or name not in PALETTE | custom_colors(store, gid):
        raise Denied("Listeden bir renk seç.")
    if rule not in ("open", "boost", "level") or (
        rule == "level" and (type(need) is not int or not 2 <= need <= 1000)
    ):
        raise Denied("Koşulu seç. Seviye 2–1000 arasında olmalı.")
    rules = locks(store, gid)
    rules.pop(name, None)
    if rule != "open":
        rules[name] = [rule, need if rule == "level" else 0]
    store.put(gid, "palette_locks", json.dumps(rules) if rules else None)


# Yeni rengin adını ve HEX kodunu doğrulayıp sunucu paletine yazar. Aynı ad, aynı renk, siyah ve 24
# üstü ek renk reddedilir çünkü menü ve roller karışır.
# Çağıran: cogs.registration.SaveColor.on_submit, manage_color.
# Kullandığı: database.store.Denied, custom_colors.
def add_color(store, gid, name, code):
    name = name.strip()
    if not re.fullmatch(r"[^\W_][\w -]{0,15}", name) or not name[0].isalpha():
        raise Denied("Renk adı harfle başlamalı ve en fazla 16 karakter olmalı.")
    if not re.fullmatch(r"#?[a-fA-F0-9]{6}", code.strip()):
        raise Denied("Altı haneli bir HEX kodu gir. Örneğin #FFAF38")
    rgb = int(code.strip().lstrip("#"), 16)
    custom = custom_colors(store, gid)
    all_colors = PALETTE | custom
    if name.casefold() in {n.casefold() for n in (*all_colors, "Varsayılan")}:
        raise Denied("Bu isim kullanılıyor.")
    if not rgb or rgb in all_colors.values():
        raise Denied("Bu renk zaten var veya Discord varsayılanı. Siyah için #010101 kullan.")
    if len(custom) >= 24:
        raise Denied("Palet dolu (48 renk).")
    custom[name] = rgb
    store.put(gid, "custom_colors", json.dumps(custom))


# Renk adlarını, örneklerini ve kodlarını üç sütunlu bir resme çizer. Aynı palet sık istendiği için
# sonuç lru_cache içinde tutulur.
# Çağıran: cogs.registration.ColorPicker.render, tools.render_guide.main, tools.render_site.main.
# Kullandığı: services.canvas.Canvas, services.canvas.Canvas.box, services.canvas.Canvas.fit.
@lru_cache(maxsize=8)
def palette_png(items=()):
    """Menü sırasındaki gerçek rol renklerini bir kez çiz."""
    items = items or tuple(PALETTE.items())
    card = Canvas(900, 24 + 92 * ((len(items) + 2) // 3))
    for index, (name, rgb) in enumerate(items):
        x = 12 + 292 * (index % 3)
        y = 12 + 92 * (index // 3)
        code = f"#{rgb:06X}"
        # Koyu renkler panelden ayrılsın diye örneğin çevresine ince çizgi çek.
        card.box(x, y, 282, 82, 12, PANEL)
        card.box(x + 12, y + 12, 58, 58, 12, code, TRACK, 1)
        card.fit(x + 86, y + 38, name, 24, limit=184)
        card.text(x + 86, y + 64, code, 18, MUTED, bold=False)
    return card.png().getvalue()


# Verilen renge en yakın simgeyi örnek tablosundan seçer. Seçim menüsü gerçek renk gösteremediği
# için üyeye yaklaşık bir ipucu verir.
# Çağıran: options.
def swatch(rgb):
    # Discord menüsünde gerçek HEX simgesi yok. En yakın örneği renk değerinden seç.
    samples = {
        0xFFAB91: "🍑",
        0xFFD700: "🟡",
        0xA9C9A4: "🌿",
        0xB6E8FF: "🧊",
        0x007EAE: "🌊",
        0xC7B4FF: "🪻",
        0xEB30C0: "🌺",
        0xFB7185: "🌹",
        0xE53935: "🔴",
        0xFF9900: "🟠",
        0xFFE040: "🟡",
        0x29B65A: "🟢",
        0x3380EA: "🔵",
        0xA45AE0: "🟣",
        0x905330: "🟤",
        0xFFFFFF: "⚪",
        0x161616: "⚫",
        0xFF78B7: "🩷",
        0x68DBEF: "🩵",
        0xB5BAC5: "🩶",
        0x992442: "🍷",
        0xEC174B: "❤️",
        0x74F9C4: "🍃",
        0x4056A1: "💙",
        0x18844B: "🌲",
    }

    # İki rengin kırmızı, yeşil ve mavi farklarının karelerini toplar. swatch en küçük sonucu veren
    # simgeyi seçer.
    # Çağıran: swatch.
    def distance(value):
        return sum((((rgb >> n) & 255) - ((value >> n) & 255)) ** 2 for n in (16, 8, 0))

    return samples[min(samples, key=distance)]


# Palet sözlüğünü Discord seçim menüsü satırlarına çevirir. Renk verilmezse hazır PALETTE
# kullanılır.
# Çağıran: cogs.registration.ColorPicker.render, cogs.registration.ColorPicker,
# cogs.registration.ColorForm, cogs.registration.Decision.refresh.
# Kullandığı: swatch.
def options(colors=None, rules=None):
    rules = rules or {}
    return [
        discord.SelectOption(
            label=n,
            emoji=swatch(v),
            description=f"#{v:06X}" + (f" · 🔒 {lock_text(rules[n])}" if n in rules else ""),
        )
        for n, v in (PALETTE if colors is None else colors).items()
    ]


# Rolün yetkisiz, moderatörden düşük ve kanal izni taşımayan bir renk rolü olduğunu denetler. Üye
# renk seçerek gizlice yetki kazanamasın diye her değişiklikten önce çağrılır.
# Çağıran: apply_color, manage_color.
# Kullandığı: database.store.Denied.
def validate(guild, role, staff, member):
    # Renk rolüne sonradan kanal izni tanımlanmışsa kendi kendine rol vermeyi durdur.
    if (
        role.managed
        or role.is_default()
        or role >= staff
        or role.id == member.id
        or role.permissions.value
        or any(not ch.overwrites_for(role).is_empty() for ch in guild.channels)
    ):
        raise Denied("Renk rolü yetki veya hiyerarşi denetiminden geçmedi.")


# Renk rollerinin aşamayacağı yetkili rolünü ve üyelik rollerini bulur. Kayıt sistemi kapalıysa
# sınırı /kurulum rolleri belirler.
# Çağıran: apply_color, keep_visible, services.role_order.plan.
# Kullandığı: services.registration.registration_roles, database.store.Denied.
def bounds(bot, guild):
    """Yetkili, Üye ve varsa Kayıtsız rolünü döndür."""
    if bot.store.get(guild.id, "registration"):
        member, visitor, staff = registration_roles(bot, guild)
        return staff, member, visitor
    ids = bot.store.roles(guild.id)
    if not ids:
        raise Denied("Sunucu sahibi /kurulum ile Üye ve Moderatör rollerini tanımlamalı.")
    staff, member = map(guild.get_role, ids)
    if not (
        staff
        and member
        and not member.is_default()
        and not member.managed
        and guild.me.guild_permissions.manage_roles
        and guild.me.top_role > staff > member
    ):
        raise Denied("Rolleri Yönet iznini ve Hasan Basri > Moderatör > Üye sırasını kontrol et.")
    return staff, member, None


# Üye rolünün üstündeki en alt yetkili rolü bulur. Deneme moderatörü gibi roller de sayılır, yoksa
# renk seçen üye onların üstüne çıkar ve ceza almaz hale gelir.
# Çağıran: apply_color, keep_visible, services.role_order.plan.
def limit(guild, staff, member):
    """Renk rollerinin altında kalması gereken rol."""
    return min(
        (
            r
            for r in guild.roles
            if member < r < staff and not r.managed and r.permissions.value & POWERS
        ),
        default=staff,
    )


# Renk rolünü üyenin diğer renkli rollerinin üstüne taşır. Yetkili sınırını geçmez; sınırın
# üstünde renkli rol varsa onu döndürür.
# Çağıran: apply_color, keep_visible.
async def lift(guild, user, selected, top, ignore=()):
    """Seçilen rengi görünür yap. Engelleyen yetkili rolü varsa döndür."""
    others = [r for r in user.roles if r not in ignore and r.id != selected.id and r.colour.value]
    highest = max((r for r in others if r < top), default=None)
    if highest and highest > selected:
        old = sorted(r for r in guild.roles if not r.is_default())
        if len({r.position for r in old}) == len(old):
            # Aşağıdan yukarı taşırken hedefteki rol bir sıra aşağı kayar.
            await selected.edit(position=highest.position, reason="İsim rengini görünür yap")
        else:
            # Aynı sırayı paylaşan roller varken discord.py tek rolü taşıyamıyor.
            from services.role_order import place

            new = [r for r in old if r != selected]
            new.insert(new.index(highest) + 1, selected)
            await place(guild, old, new, [], "İsim rengini görünür yap")
    return max((r for r in others if r >= top), default=None)


# Üye sonradan daha üstte renkli bir rol alınca seçtiği rengi yeniden görünür yapar. Gereksiz
# istek atmamak için sıra zaten doğruysa hiçbir şey yapmaz.
# Çağıran: cogs.registration.Registration.on_member_update.
# Kullandığı: custom_colors, bounds, limit, validate, lift.
async def keep_visible(cog, user):
    """Yeni gelen rol, üyenin seçtiği rengi ezmesin."""
    guild, store = user.guild, cog.bot.store
    async with cog.registry.locks[guild.id, "palette"]:
        ids = palette_ids(store, guild.id)
        ids.add(int(store.get(guild.id, f"vip_own:{user.id}", 0)))
        mine = [r for r in user.roles if r.id in ids]
        if not mine or not any(r.colour.value and r > max(mine) for r in user.roles):
            return
        staff, member, _ = bounds(cog.bot, guild)
        selected = max(mine)
        validate(guild, selected, staff, member)
        await lift(guild, user, selected, limit(guild, staff, member), mine)


# Seçilen renk rolünü gerekirse oluşturur, üyeye verir ve eskisini kaldırır. Sunucu başına kilit
# kullanır; görünürlüğü engelleyen daha yüksek renkli rol varsa onu döndürür.
# Çağıran: cogs.registration.ColorPicker.apply, cogs.registration.Registration.resolve.
# Kullandığı: custom_colors, database.store.Denied, bounds, validate, limit, lift.
async def apply_color(cog, guild, user_id, choice):
    from services import color_access

    async with cog.registry.locks[guild.id, "palette"]:
        colors = PALETTE | custom_colors(cog.bot.store, guild.id)
        if choice not in colors and choice != "Varsayılan":
            raise Denied("Listeden bir renk seç.")
        store = cog.bot.store
        staff, member, visitor = bounds(cog.bot, guild)
        user = await guild.fetch_member(user_id)
        if user.bot or (not user.get_role(member.id) and user_id != guild.owner_id):
            raise Denied("Önce üyeliğini tamamla.")
        if choice in colors and not color_access.eligible(cog.bot, guild, user):
            raise Denied(color_access.text(color_access.access(store, guild.id)))
        old = []
        selected = None
        for name in colors:
            key = "palette:" + name
            rid = int(store.get(guild.id, key, 0))
            role = guild.get_role(rid)
            if role and (name == choice or user.get_role(role.id)):
                validate(guild, role, staff, member)
                if visitor and role.id == visitor.id:
                    raise Denied("Kayıtsız rolü renk olamaz.")
                if name == choice:
                    selected = role
                else:
                    old.append(role)
        rule = locks(store, guild.id).get(choice)
        # Rengi zaten kullanan üye, kilit sonradan konduysa yeniden seçebilir.
        held = selected and user.get_role(selected.id)
        if rule and not held and not unlocked(cog.bot, guild, user, rule):
            raise Denied(f"{choice} • {lock_text(rule)}. Başka bir renk seç.")
        if choice in colors and not selected:
            selected = await guild.create_role(
                name="🎨 " + choice,
                colour=discord.Colour(colors[choice]),
                permissions=discord.Permissions.none(),
                reason="Üyelik rengi",
            )
            store.put(guild.id, "palette:" + choice, selected.id)
        blocker = None
        if selected:
            blocker = await lift(guild, user, selected, limit(guild, staff, member), old)
        if selected and not user.get_role(selected.id):
            await user.add_roles(selected, reason="Üye renk tercihi")
        if old:
            await user.remove_roles(*old, reason="Önceki renk tercihini kaldır")
        return blocker


# Takviyesi biten üyeden takviyeye özel rengi alır. Böylece rolünün rengi görünür.
# Çağıran: cogs.registration.Registration.on_member_update.
# Kullandığı: locks, bounds, validate.
async def drop_boost(cog, user):
    """Takviye koşulu kalkan rengi üyeden geri al."""
    guild, store = user.guild, cog.bot.store
    if user.id == guild.owner_id:
        return
    async with cog.registry.locks[guild.id, "palette"]:
        names = [n for n, rule in locks(store, guild.id).items() if rule[0] == "boost"]
        ids = {int(store.get(guild.id, "palette:" + n, 0)) for n in names}
        mine = [r for r in user.roles if r.id in ids]
        if not mine:
            return
        staff, member, _ = bounds(cog.bot, guild)
        for role in mine:
            validate(guild, role, staff, member)
        await user.remove_roles(*mine, reason="Takviye bitti")


# Paneldeki renk ekleme, düzenleme, silme ve temizleme isteğini yalnızca kurucu için uygular. Üyesi
# olan rolü silmez, böylece kimsenin rengi habersizce kaybolmaz.
# Çağıran: cogs.dashboard.Dashboard.perform.
# Kullandığı: database.store.Denied, add_color, custom_colors,
# services.registration.registration_roles, validate.
async def manage_color(bot, g, actor, data):
    """Yalnızca açıkça seçilen palet rolünü yönet. Toplu silme yapma."""
    name = data.get("name")
    op = data.get("operation")
    code = data.get("code", "")
    store = bot.store
    if not isinstance(name, str) or not isinstance(code, str):
        raise Denied("Renk adı ve kodunu kontrol et.")
    async with bot.get_cog("Registration").registry.locks[g.id, "palette"]:
        if actor != g.owner_id or g.id not in bot.allowed:
            raise Denied("Yalnızca kurucu renkleri yönetebilir.")
        if op == "add":
            add_color(store, g.id, name, code)
            return
        custom = custom_colors(store, g.id)
        if name not in custom and not (op == "clean" and name in PALETTE):
            raise Denied("Paleti yenile.")
        key = "palette:" + name
        rid = store.get(g.id, key)
        role = g.get_role(int(rid)) if rid else None
        if role:
            ids = store.roles(g.id)
            if not ids or not all(map(g.get_role, ids)):
                raise Denied("Önce /kurulum rollerini denetle.")
            staff, member = map(g.get_role, ids)
            if store.get(g.id, "registration"):
                member, _, staff = registration_roles(bot, g)
            validate(g, role, staff, member)
            if role.name != "🎨 " + name or not role.is_assignable() or role.id in ids:
                raise Denied("Rol bot tarafından güvenle yönetilemiyor.")
        if op == "edit":
            if not re.fullmatch("#[0-9a-fA-F]{6}", code):
                raise Denied("Geçerli HEX rengi seç.")
            rgb = int(code[1:], 16)
            if not rgb or rgb in (PALETTE | custom).values():
                raise Denied("Farklı bir renk seç.")
            if role:
                await role.edit(colour=discord.Colour(rgb), reason="Kurucu palet değişikliği")
            custom[name] = rgb
        elif op in ("delete", "clean"):
            if role:
                if not g.chunked or role.members:
                    raise Denied("Üyesi olan veya boşluğu doğrulanamayan rol silinemez.")
                await role.delete(reason="Kurucu boş renk temizliği")
            store.put(g.id, key, None)
            if op == "delete":
                del custom[name]
                rules = locks(store, g.id)
                if rules.pop(name, None):
                    store.put(g.id, "palette_locks", json.dumps(rules) if rules else None)
        else:
            raise Denied("İşlem tanınmadı.")
        store.put(g.id, "custom_colors", json.dumps(custom))


# Üyenin adını seçtiği renkte, örnek bir sohbet satırıyla çizer. Rolü vermeden önce rengin nasıl
# görüneceğini gösterir.
# Çağıran: cogs.registration.ColorPicker.render.
# Kullandığı: services.canvas.Canvas.
def name_preview(name, rgb):
    """Kişisel önizlemeyi ortak palet önbelleğinin dışında üret."""
    color = f"#{rgb:06X}"
    card = Canvas(840, 138)
    card.panel(12, 12)
    shown = card.name(name)
    card.avatar(32, 31, 76, None, shown, color)
    card.text(130, 63, shown, 30, color, limit=670)
    card.text(130, 98, "Bugün hangi oyuna giriyoruz?", 23, WHITE, bold=False)
    return card.png().getvalue()
