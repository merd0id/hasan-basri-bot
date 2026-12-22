"""Panel formlarının ortak alan tanımı ve sunucu tarafı doğrulaması."""

from dataclasses import dataclass

import discord

from database.store import Denied

CHATS = (discord.TextChannel, discord.VoiceChannel, discord.StageChannel)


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


def read(g, fields, values):
    """Formdaki tüm alanları doğrula."""
    if not isinstance(values, dict):
        raise Denied("Form eksik.")
    return {f.key: parse(g, f, values.get(f.key)) for f in fields}


def lists(g):
    """Formlarda seçilecek kanal ve rolleri Discord sırasıyla ver."""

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
