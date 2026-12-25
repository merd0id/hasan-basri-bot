"""Temizlikte silinecek mesajları üye, tür ve metne göre seç. Mesaj metnini saklamaz."""

import re
import unicodedata

import discord

from database.store import Denied

KINDS = {
    "link": "Bağlantı",
    "file": "Görsel veya dosya",
    "invite": "Discord daveti",
    "bot": "Bot mesajı",
    "mention": "Etiket",
}
INVITE = re.compile(r"(?:discord\.gg|discord(?:app)?\.com/invite)/[\w-]+", re.IGNORECASE)
# Yalnızca açık bağlantı yazımını kabul et. "tamam.olur" gibi metinler yanlışlıkla silinmemeli.
LINK = re.compile(r"https?://\S|\bwww\.\S|" + INVITE.pattern, re.IGNORECASE)


# Metni hem Türkçe hem İngilizce kurala göre küçültür. "ı" ile "i" birleştirilmez, çünkü silme
# geri alınamaz ve farklı bir sözcük eşleşmemelidir.
# Çağıran: MessageMatch, MessageMatch.matches.
def lowered(text):
    """Türkçe ve İngilizce küçük harf karşılıklarını döndür."""
    text = unicodedata.normalize("NFC", text).replace("İ", "i")
    return text.replace("I", "ı").lower(), text.lower()


# Mesajın kendisini ve varsa iletilen mesajın içeriğini birlikte verir. İletilen mesajın metni ve
# dosyaları asıl mesajda boş görünür.
# Çağıran: MessageMatch.matches, excerpt.
def parts(message):
    """Mesajı ve iletilen içeriklerini listele."""
    return [message, *getattr(message, "message_snapshots", ())]


# Mesajdan tek satırlık kısa bir örnek üretir. Biçimlendirme karakterleri etkisizleştirilir.
# Çağıran: cogs.cleanup.Cleanup.scan.
# Kullandığı: parts.
def excerpt(message):
    """Önizleme için yazarı ve kısaltılmış metni hazırla."""
    text = " ".join(" ".join(part.content for part in parts(message)).split())
    if not text:
        names = [file.filename for part in parts(message) for file in part.attachments]
        text = "📎 " + names[0] if names else "Metinsiz mesaj"
    text = text if len(text) <= 80 else text[:79] + "…"
    return f"<@{message.author.id}>: {discord.utils.escape_markdown(text)}"


# Üye, tür ve metin koşullarını birlikte taşır. Boş bırakılan koşul uygulanmaz.
# Kullanan: cogs.admin.Admin.purge.
class MessageMatch:
    # Koşulları doğrular. Mesaj içeriğine erişim yoksa metin ve tür koşulu hiçbir şey bulamayacağı
    # için baştan reddedilir.
    # Kullandığı: lowered, database.store.Denied.
    def __init__(self, user=None, kind=None, text=None, *, content=True):
        """Seçilen koşulları doğrula ve sakla."""
        if kind is not None and kind not in KINDS:
            raise Denied("Geçersiz mesaj türü.")
        if text is not None:
            text = " ".join(text.split())
            if not 2 <= len(text) <= 100:
                raise Denied("Aranacak metin 2–100 karakter olmalı.")
        if not content and (text or kind not in (None, "bot")):
            raise Denied(
                "Bu filtre için mesaj içeriği erişimi gerekli. Yalnızca üye veya bot mesajı seçebilirsin."
            )
        self.user, self.kind, self.text = user, kind, text
        self.needles = lowered(text) if text else ()

    # En az bir koşul seçildiyse doğru döner. Boş filtre eski davranışı korur.
    # Çağıran: cogs.admin.Admin.purge, cogs.cleanup.Cleanup.
    def __bool__(self):
        """Seçili koşul olup olmadığını bildir."""
        return bool(self.user or self.kind or self.text)

    # Seçilen koşulları kartlarda ve logda gösterilecek tek satıra çevirir.
    # Çağıran: cogs.admin.Admin.purge, cogs.cleanup.Cleanup.
    def __str__(self):
        """Koşulları okunur biçimde yaz."""
        rows = []
        if self.user:
            rows.append(f"<@{self.user.id}>")
        if self.kind:
            rows.append(KINDS[self.kind])
        if self.text:
            rows.append(f"“{discord.utils.escape_markdown(self.text)}” geçen")
        return "  ·  ".join(rows)

    # Mesajın bütün koşullara uyup uymadığını söyler.
    # Çağıran: cogs.cleanup.Cleanup.scan.
    # Kullandığı: MessageMatch.has_kind, parts, lowered.
    def matches(self, message):
        """Mesajı seçilen bütün koşullarla karşılaştır."""
        if self.user and message.author.id != self.user.id:
            return False
        if self.kind and not self.has_kind(message):
            return False
        return not self.text or any(
            needle in body
            for part in parts(message)
            for needle, body in zip(
                self.needles, lowered(" ".join(part.content.split())), strict=True
            )
        )

    # Mesajın seçilen türe girip girmediğini denetler. Webhook mesajları bot sayılır. Yanıtın
    # kendiliğinden eklediği bildirim etiket sayılmaz.
    # Çağıran: MessageMatch.matches.
    # Kullandığı: parts.
    def has_kind(self, message):
        """Mesaj türünü denetle."""
        if self.kind == "bot":
            return bool(message.author.bot or message.webhook_id)
        if self.kind == "mention":
            return bool(
                message.raw_mentions or message.raw_role_mentions or message.mention_everyone
            )
        if self.kind == "file":
            return any(part.attachments for part in parts(message))
        pattern = INVITE if self.kind == "invite" else LINK
        return any(pattern.search(part.content) for part in parts(message))
