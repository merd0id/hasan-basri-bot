"""Log kartlarının ortak düzeni: başlık, alan adları ve alt satırdaki kimlikler."""

import re

from core.config import BOT_NAME
from core.security import redact

# "<@1> · `1`" ve iki satırlı biçimi. Kimlik alt satıra taşınınca yalnızca etiket kalır.
PERSON = re.compile(r"<@!?(\d+)>(?: · |\n)`\1`")

# Veri kaynağında yalın duran adların kartta görünen biçimi.
FIELD_LABELS = {
    "Açan": "👤 Talebi açan",
    "Çıkış": "📤 Çıkış",
    "Gerekçe": "📝 Gerekçe",
    "Giriş": "📥 Giriş",
    "Hedef": "👤 Hedef",
    "İçerik": "💬 İçerik",
    "İşlemi yapan": "🛡️ İşlemi yapan",
    "Kanal": "📍 Kanal",
    "Kategori": "📂 Kategori",
    "Katılan": "👤 Katılan",
    "Mesajın yazarı": "👤 Mesajın yazarı",
    "Oda geçişi": "🎧 Oda geçişi",
    "Oda süreleri": "🎧 Oda süreleri",
    "Olası davet eden": "🤝 Olası davet eden",
    "Önce": "↩️ Eski mesaj",
    "Silinen metin": "💬 Silinen metin",
    "Sonra": "↪️ Yeni mesaj",
    "Sorumlu": "🛡️ Sorumlu",
    "Üye": "👤 Üye",
}


def split_title(text):
    """Başlıksız "Yayın takibi • twitch" metninin ilk parçasını başlık yap."""
    first, mark, rest = text.partition(" • ")
    if not mark or len(first) > 60 or not first[:1].isalpha() or "<" in first or "\n" in first:
        return None, text
    return first, rest


def set_header(embed, person, icon, heading):
    """Kişi biliniyorsa adını ve resmini, bilinmiyorsa yalnızca olayı başa yaz."""
    avatar = getattr(getattr(person, "display_avatar", None), "url", None)
    name = getattr(person, "display_name", None) or getattr(person, "name", None)
    if name:
        embed.set_author(
            name=redact(f"{name} · {heading}")[:256], icon_url=str(avatar) if avatar else None
        )
    else:
        embed.title = f"{icon}  {heading}"[:256]


def without_ids(value, known):
    """Alt satırda yazan kimlikleri alandan çıkar. Diğer hesapların kimliği yerinde kalır."""
    return PERSON.sub(lambda m: f"<@{m[1]}>" if int(m[1]) in known else m[0], str(value))


def footer(label, *, number=None, subject=None, actor=None, message=None, note=None):
    """Kopyalanabilecek numaraları tek satırda topla."""
    parts = [
        f"{name} {value}"
        for name, value in (
            ("Dosya", f"#{number}" if number else None),
            ("Üye", subject),
            ("İşlemi yapan", actor if actor != subject else None),
            ("Mesaj", message),
        )
        if value
    ]
    if note:
        parts.append(note)
    return " · ".join(parts or [BOT_NAME, label])
