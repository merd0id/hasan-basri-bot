"""Panel formlarının ortak alan tanımı ve sunucu tarafı doğrulaması."""

from dataclasses import dataclass

import discord

from database.store import Denied

CHATS = (discord.TextChannel, discord.VoiceChannel, discord.StageChannel)


# Bir form alanının adını, türünü ve sınırlarını tek yerde tanımlar. Tarayıcı bu bilgiyle alanı
# çizer, sunucu aynı bilgiyle gelen değeri sınar.
# Kullanan: services.live_panel (modül düzeyi), services.live_panel.application_act,
# services.live_panel.ticket_act, services.live_panel.report_act ve 15 yer daha.
@dataclass(frozen=True)
class Field:
    """Tek form alanı. low ve high sayılarda değer, metinlerde uzunluk sınırıdır."""

    key: str
    label: str
    kind: str
    low: int = 0
    high: int = 0
    hint: str = ""
    options: tuple = ()
    required: bool = False
    default: object = None

    # Alan tanımını JSON'a uygun sözlüğe çevirir. Gereksiz boş özellikleri göndermez.
    def view(self):
        """Tarayıcının alanı çizmesi için gereken bilgileri ver."""
        data = {"key": self.key, "label": self.label, "kind": self.kind}
        for name in ("low", "high", "hint", "required", "default"):
            value = getattr(self, name)
            # Sıfır varsayılanı da gönderilir, yoksa zorunlu sayı alanı boş açılır.
            if value or name == "low" or (name == "default" and value == 0):
                data[name] = value
        if self.options:
            data["options"] = [list(o) for o in self.options]
        return data


# Tarayıcıdan metin olarak gelen Discord kimliğini doğrulayıp sayıya çevirir. JavaScript büyük
# sayıları yuvarladığı için kimlikler metin taşınır.
# Çağıran: cogs.dashboard.Dashboard.manage, services.live_panel.open_ticket,
# services.live_panel.draw_act, services.live_panel.entrants ve 8 yer daha.
# Kullandığı: database.store.Denied.
def snowflake(value):
    """Discord kimliğini metinden güvenle çöz."""
    if (
        not isinstance(value, str)
        or not value.isascii()
        or not value.isdecimal()
        or len(value) > 19
        or not 0 < int(value) < 2**63
    ):
        raise Denied("Listeden bir seçim yap.")
    return int(value)


# Tek değeri alan tanımına göre doğrular. Rol, üye veya kanal silinmişse işlem başlamadan sayfanın
# yenilenmesini ister.
# Çağıran: services.live_panel.application_act, services.live_panel.ticket_act,
# services.live_panel.report_act, services.live_panel.writable ve 6 yer daha.
# Kullandığı: database.store.Denied, snowflake.
def parse(g, field, value):
    """Alan değerini türüne çevir. Kanal ve rol alanları Discord nesnesi döndürür."""
    kind, name = field.kind, field.label
    if kind == "bool":
        if type(value) is not bool:
            raise Denied(f"{name}: durum seç.")
        return value
    if kind == "int":
        if value is None and not field.required:
            return None
        if type(value) is not int or not field.low <= value <= field.high:
            raise Denied(f"{name}: {field.low}–{field.high} arasında sayı gir.")
        return value
    if kind in ("text", "area"):
        if not isinstance(value, str):
            raise Denied(f"{name}: metin gir.")
        value = value.strip()
        if field.required and not value:
            raise Denied(f"{name}: boş bırakılamaz.")
        if value and not field.low <= len(value) <= field.high:
            raise Denied(f"{name}: {max(field.low, 1)}–{field.high} karakter gir.")
        return value
    if kind == "choice":
        if value not in [key for key, _ in field.options]:
            raise Denied(f"{name}: listeden bir seçim yap.")
        return value
    if kind == "chats":
        if not isinstance(value, list) or len(value) > 200:
            raise Denied(f"{name}: kanal seç.")
        found = [g.get_channel(snowflake(v)) for v in value]
        if any(not isinstance(c, CHATS) for c in found):
            raise Denied(f"{name}: kanal bulunamadı. Sayfayı yenile.")
        return found
    if value in ("", None):
        if field.required:
            raise Denied(f"{name}: listeden bir seçim yap.")
        return None
    if kind == "role":
        found = g.get_role(snowflake(value))
        if not found or found.is_default():
            found = None
    elif kind == "member":
        found = g.get_member(snowflake(value))
    else:
        wanted = {
            "channel": discord.TextChannel,
            "voice": discord.VoiceChannel,
            "category": discord.CategoryChannel,
            "chat": CHATS,
        }[kind]
        found = g.get_channel(snowflake(value))
        if not isinstance(found, wanted):
            found = None
    if not found:
        raise Denied(f"{name}: seçim artık yok. Sayfayı yenile.")
    return found


# Formun bütün alanlarını parse ile çözüp anahtarlı sonuç verir. Tanımda olmayan fazladan alanlar
# yok sayılır.
# Çağıran: services.live_panel.draw_act, services.live_panel.channel_act,
# services.setup_panel.update.
# Kullandığı: database.store.Denied, parse.
def read(g, fields, values):
    """Formdaki tüm alanları doğrula."""
    if not isinstance(values, dict):
        raise Denied("Form eksik.")
    return {f.key: parse(g, f, values.get(f.key)) for f in fields}


# Seçim kutularının kanal, ses, kategori ve rol listelerini hazırlar. Yönetilen roller verilemediği
# için listede yer almaz.
# Çağıran: services.live_panel.desk, services.setup_panel.overview.
def lists(g):
    """Formlarda seçilecek kanal ve rolleri Discord sırasıyla ver."""

    # Discord nesnelerini metin kimlik ve ad çiftlerine dönüştürür. Bütün seçim kutuları aynı veri
    # biçimini kullanır.
    # Çağıran: lists.
    def pairs(items):
        return [[str(x.id), x.name] for x in items]

    voice = pairs(g.voice_channels)
    text = pairs(g.text_channels)
    return {
        "channel": text,
        "voice": voice,
        "chat": text + [[i, "🔊 " + n] for i, n in voice],
        "category": pairs(g.categories),
        "role": pairs(r for r in reversed(g.roles) if not r.is_default() and not r.managed),
    }
