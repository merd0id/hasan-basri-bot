"""Üyelerin yalnızca botun oluşturduğu, yetkisiz renk rollerini değiştirmesini sağla."""

import json
import re
from functools import lru_cache

import discord

from database.store import Denied
from services.canvas import MUTED, PANEL, TRACK, WHITE, Canvas
from services.registration import registration_roles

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
def options(colors=None):
    return [
        discord.SelectOption(label=n, emoji=swatch(v), description=f"#{v:06X}")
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


# Seçilen renk rolünü gerekirse oluşturur, üyeye verir ve eskisini kaldırır. Sunucu başına kilit
# kullanır; görünürlüğü engelleyen daha yüksek renkli rol varsa onu döndürür.
# Çağıran: cogs.registration.ColorPicker.apply, cogs.registration.Registration.resolve.
# Kullandığı: custom_colors, database.store.Denied, services.registration.registration_roles,
# validate.
async def apply_color(cog, guild, user_id, choice):
    async with cog.registry.locks[guild.id, "palette"]:
        colors = PALETTE | custom_colors(cog.bot.store, guild.id)
        if choice not in colors and choice != "Varsayılan":
            raise Denied("Listeden bir renk seç.")
        store = cog.bot.store
        if store.get(guild.id, "registration"):
            member, visitor, staff = registration_roles(cog.bot, guild)
        else:
            # Kayıt paneli olmayan sunucularda /kurulum rolleri sınırı belirler.
            ids = store.roles(guild.id)
            if not ids:
                raise Denied("Sunucu sahibi /kurulum ile Üye ve Moderatör rollerini tanımlamalı.")
            staff, member = map(guild.get_role, ids)
            visitor = None
            if not (
                staff
                and member
                and not member.is_default()
                and not member.managed
                and guild.me.guild_permissions.manage_roles
                and guild.me.top_role > staff > member
            ):
                raise Denied(
                    "Rolleri Yönet iznini ve Hasan Basri > Moderatör > Üye sırasını kontrol et."
                )
        user = await guild.fetch_member(user_id)
        if user.bot or (not user.get_role(member.id) and user_id != guild.owner_id):
            raise Denied("Önce üyeliğini tamamla.")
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
        if choice in colors and not selected:
            selected = await guild.create_role(
                name="🎨 " + choice,
                colour=discord.Colour(colors[choice]),
                permissions=discord.Permissions.none(),
                reason="Üyelik rengi",
            )
            store.put(guild.id, "palette:" + choice, selected.id)
        # Paylaşılan bir rolün üyeyi moderatörlerin üzerine taşımasına izin verme.
        # Üstteki renkli rolleri yalnızca güvenli aralıkta geç.
        blocker = None
        if selected:
            others = [
                r for r in user.roles if r not in old and r.id != selected.id and r.colour.value
            ]
            blocker = max((r for r in others if r >= staff), default=None)
            top = max((r for r in others if r < staff), default=None)
            if top and top > selected:
                # Aşağıdan yukarı taşırken hedefteki rol bir sıra aşağı kayar.
                await selected.edit(position=top.position, reason="İsim rengini görünür yap")
        if selected and not user.get_role(selected.id):
            await user.add_roles(selected, reason="Üye renk tercihi")
        if old:
            await user.remove_roles(*old, reason="Önceki renk tercihini kaldır")
        return blocker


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
