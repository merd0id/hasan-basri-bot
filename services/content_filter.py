"""Yalnız mesaj metnindeki alan adlarını karşılaştırır. Ekleri ve adresleri açmaz."""

import re
import unicodedata
from urllib.parse import urlsplit

ADULT = frozenset(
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
        "xhamster.desi",
        "xhamsterlive.com",
        "beeg.com",
        "eporner.com",
        "hqporner.com",
        "txxx.com",
        "porn.com",
        "motherless.com",
        "thumbzilla.com",
        "rule34video.com",
        "gelbooru.com",
        "nhentai.net",
        "hanime.tv",
        "e-hentai.org",
        "bongacams.com",
        "livejasmin.com",
        "cam4.com",
        "myfreecams.com",
        "onlyfans.com",
        "fansly.com",
        "redgifs.com",
    ]
)
ADULT_TLDS = frozenset(["xxx", "porn", "sex", "adult"])
PIRACY = frozenset(
    [
        "thepiratebay.org",
        "1337x.to",
        "rarbg.to",
        "torrentgalaxy.to",
        "fitgirl-repacks.site",
        "steamunlocked.net",
    ]
)
# Kaçak bahis siteleri sık sık numara değiştirir (ör. marka123.com). Lisanslı siteler listede yoktur.
BETTING = re.compile(
    r"""(?:1xbet|22bet|bets10|betboo|betebet|betist|betpark|betpas|betturkey|casibom|grandpashabet
    |holiganbet|imajbet|jojobet|marsbahis|matbet|melbet|meritking|mobilbahis|mostbet|onwin|restbet
    |sekabet|superbahis|tipobet|vdcasino|sahabet(?=-?\d))(?:-?(?:\d+|tr|giris|guncel|yeni))*""",
    re.VERBOSE,
)
# Hesap çalmak için kullanılan Discord ve Steam taklitleri. Gerçek adlar eşleşmez.
PHISHING = re.compile(
    r"""(?:dlscord|d1scord|disc0rd|discorcl|discrod|dicsord)[a-z0-9-]*
    |(?:discord|steam)-?(?:free-?)?nitro[a-z0-9-]*|free-?nitro[a-z0-9-]*
    |stearncomm?unity|steamcomunity|steamcornmunity|steamconmunity|steamcommunlty|steamcommunitty""",
    re.VERBOSE,
)
LISTED = len(ADULT | PIRACY)
URL = re.compile(r"""https?://[^\s<>()]+|(?<![\w@.-])(?:[\w-]+\.)+[a-z]{2,63}\b""", re.IGNORECASE)


# Alan adını ve üst alanlarını hazır listeler, bahis ve oltalama kalıpları ile kurucunun listesinde
# arar. Eşleşirse yetkiliye gösterilecek nedeni verir.
# Çağıran: blocked.
def classify(host, linked, extra=()):
    """Alan adının engellenme nedenini döndür."""
    labels = host.split(".")
    parents = {".".join(labels[n:]) for n in range(len(labels))}
    # Noktadan sonra boşluk unutulan cümleler site sayılmasın diye uzantıyı yalnızca açık bağlantıda ara.
    if parents & ADULT or (linked and labels[-1] in ADULT_TLDS):
        return "Yetişkin içerik bağlantısı"
    if (
        parents & PIRACY
        or (linked and labels[-1] == "onion")
        or any(BETTING.fullmatch(x) or PHISHING.fullmatch(x) for x in labels[:-1])
    ):
        return "Yasadışı veya dolandırıcı site bağlantısı"
    if parents & set(extra):
        return "Engelli site bağlantısı"
    return None


# Metindeki adresleri bulur, görünmez karakterleri ve benzer Unicode yazımlarını düzeltir. Böylece
# filtre basit gizleme hileleriyle aşılamaz.
# Çağıran: inspect_message.
# Kullandığı: classify.
def blocked(text, extra=()):
    """Metni normalleştirip ilk engelli bağlantının nedenini döndür."""
    text = "".join(
        c for c in unicodedata.normalize("NFKC", text) if unicodedata.category(c) != "Cf"
    )
    for token in URL.findall(text):
        linked = "://" in token
        try:
            host = urlsplit(token if linked else "//" + token).hostname
            if not host:
                continue
            host = host.rstrip(".").encode("idna").decode("ascii").lower()
        except (ValueError, UnicodeError):
            continue
        if why := classify(host, linked, extra):
            return why
    return None


# Kanalın veya konunun yetişkinlere ayrılmış olup olmadığını söyler. İçerik denetimi bu kanallarda
# farklı davranır.
# Çağıran: cogs.content_guard.ContentGuard.check.
def age_restricted(channel):
    # Konu başlıkları üst kanalın yaş kısıtlamasını devralır.
    """Kanalın yaş sınırlamasını denetle."""
    parent = getattr(channel, "parent", None)
    return bool(getattr(parent or channel, "nsfw", False))


# Mesajın kendi metnini ve iletilmiş kopyalarını tarar. Engelli bağlantının başka kanaldan
# iletilerek geçirilmesini önler.
# Çağıran: cogs.content_guard.ContentGuard.check.
# Kullandığı: blocked.
def inspect_message(message, extra=()):
    if why := blocked(message.content, extra):
        return why
    for snapshot in getattr(message, "message_snapshots", ()):
        if why := blocked(snapshot.content, extra):
            return "İletilmiş mesaj · " + why
    return None
