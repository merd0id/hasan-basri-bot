"""Yalnız mesaj metnindeki alan adlarını karşılaştırır. Ekleri ve adresleri açmaz."""

import re
import unicodedata
from urllib.parse import urlsplit

DOMAINS = frozenset(
    [
        "pornhub.com",
        "xvideos.com",
        "xnxx.com",
        "xhamster.com",
        "redtube.com",
        "youporn.com",
        "pornhub.org",
        "tube8.com",
        "spankbang.com",
        "chaturbate.com",
        "stripchat.com",
        "rule34.xxx",
        "hentaihaven.org",
        "brazzers.com",
        "erome.com",
        "porntrex.com",
        "youjizz.com",
        "sex.com",
    ]
)
URL = re.compile(r"""https?://[^\s<>()]+|(?<![\w@.-])(?:[\w-]+\.)+[a-z]{2,63}\b""", re.IGNORECASE)


def blocked(text, extra=()):
    """Metni normalleştirip engellenen içeriği ara."""
    text = "".join(
        c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf"
    )
    for token in URL.findall(text):
        try:
            host = urlsplit(token if "://" in token else "//" + token).hostname
            if not host:
                continue
            host = host.rstrip(".").encode("idna").decode("ascii").lower()
        except (ValueError, UnicodeError):
            continue
        if any(host == d or host.endswith("." + d) for d in (*DOMAINS, *extra) if d):
            return True
    return False


def age_restricted(channel):
    # Konu başlıkları üst kanalın yaş kısıtlamasını devralır.
    """Kanalın yaş sınırlamasını denetle."""
    parent = getattr(channel, "parent", None)
    return bool(getattr(parent or channel, "nsfw", False))


def inspect_message(message, extra=()):
    if blocked(message.content, extra):
        return "Yetişkin içerik bağlantısı"
    if any(
        blocked(snapshot.content, extra) for snapshot in getattr(message, "message_snapshots", ())
    ):
        return "İletilmiş yetişkin içerik bağlantısı"
