"""Hasan Basri'ye sorulan "nasıl yapılır" sorularını ilgili komuta yönlendirir.

services.banter sadeleştirilmiş metni verir. Kalıplar da Türkçe harfsiz ve küçük yazılır.
"""

import re
from types import SimpleNamespace

from core.help_content import GUIDE
from core.permissions import policy_allows, staff_level
from core.presentation import CATEGORY
from database.store import Denied
from services.registration import staff_access

ASK = re.compile(
    r"\b(?:nasil(?! (?:bi|bir|biri|gidiyor|gecti|oldu\w*|yani|yaa?)\b)|nasi|nerden|nereden"
    r"|nerde|nerede|hangi komut\w*|(?:komut\w*|kodu) (?:ne|neydi|nedir)|ne yaz(?:iyo\w*|cam|acagim|maliyim))\b"
)
REPORT = "mesaja sağ tıkla, **Uygulamalar → Yetkiliye bildir** seç"

# (komut, kalıp, cevap). İlk eşleşen kazanır. "ban nasıl açılır" yasaklama sayılmasın diye
# kaldırma satırları ve dar kalıplar önde durur. Kalıplar tam sözcükle eşleşir.
ROWS = (
    (
        "yasakkaldır",
        r"(?:ban|yasak|yasag)\w* (?:\w+ ){0,2}(?:kaldir|ac(?:il|ar|ma)|geri al)\w*|unban\w*",
        "`/yasakkaldır` yaz {isim}, üyenin Discord kimliğini ve sebebi gir.",
    ),
    (
        "yasakla",
        r"ban(?:i|la\w*)?|yasakla\w*",
        "`/yasakla` yaz {isim}, üyeyi seç, sebebi gir. Süreli olsun istersen `süre` alanına `1 hafta` yaz, `mesajları_sil` ile son mesajlarını da sil.",
    ),
    (
        "susturmakaldır",
        r"(?:mute|sustur)\w* (?:\w+ ){0,2}(?:kaldir|ac(?:il|ar|ma)|geri al)\w*|unmute\w*",
        "`/susturmakaldır` yaz {isim}, üyeyi seç, sebebi gir.",
    ),
    (
        "sustur",
        r"mute\w*|sustur\w*|time ?out\w*|zaman asimi\w*",
        "`/sustur` yaz {isim}, üyeyi seç, süreye `30 dakika` veya `2 saat` yaz, sebebi ekle.",
    ),
    (
        "uyarılarım",
        r"uyarilarim\w*|uyarim\w*",
        "`/uyarılarım` yaz {isim}, listeyi yalnızca sen görürsün. İtiraz da oradan yapılır.",
    ),
    (
        "uyarısil",
        r"uyari\w* (?:\w+ ){0,2}(?:sil|kaldir)\w*|unwarn\w*",
        "`/uyarısil` yaz {isim}, uyarının işlem numarasını gir. Numara `/sicil` kartında yazar.",
    ),
    (
        "uyar",
        r"uyar\w*|warn\w*",
        "`/uyar` yaz {isim}, üyeyi seç, sebebi gir. Mesaja sağ tıklayıp da uyarabilirsin.",
    ),
    (
        "sesyönet",
        (
            r"ses(?:ten|te|e|teki)? (?:\w+ ){0,3}(?:at(?:ar|il|ma)|tasi|cikar)\w*"
            r"|(?:birini|uyeyi) (?:\w+ ){0,2}tasi\w*"
        ),
        "`/sesyönet` yaz {isim}, üyeyi seç, taşı veya bağlantısını kes.",
    ),
    (
        "at",
        r"kick\w*|(?:birini|uyeyi|adami|sunucudan) (?:\w+ ){0,2}at(?:ar|il|ma)\w*",
        "`/at` yaz {isim}, üyeyi seç, sebebi gir. Davetle geri dönebilir.",
    ),
    (
        "sicil",
        r"sicil\w*",
        "`/sicil` yaz {isim}, üyeyi seç. Uyarı, susturma ve notlar aynı kartta.",
    ),
    (
        "temizle",
        r"(?:mesaj|sohbet|chat|kanal)\w* (?:\w+ ){0,2}(?:sil(?:er|in|me)|temizle)\w*|toplu sil\w*",
        "Temizlenecek kanalda `/temizle` yaz {isim}, kapsamı seç ve iki kez onayla. Üye, tür ve kelimeyle filtreleyebilirsin.",
    ),
    (
        "odapaneli",
        r"oda(?:m|mi|min|ma|yi|ya|nin|si|sini|lar\w*)?",
        (
            "Oda kurma ses kanalına gir {isim}, özel odan açılır. Adı, sınırı ve davetleri "
            "`/odapaneli` ile değişir."
        ),
    ),
    (
        "kilitaç",
        r"kilit\w* (?:\w+ ){0,2}(?:kaldir|ac(?:il|ar|ma))\w*",
        "Kilitli kanalda `/kilitaç` yaz {isim}.",
    ),
    (
        "kilitle",
        r"kilit\w*",
        "Kilitlenecek kanalda `/kilitle` yaz {isim}. `süre` yazarsan kendiliğinden açılır.",
    ),
    (
        "yavaşmod",
        r"yavas ?mod\w*|slow ?mod\w*",
        "`/yavaşmod` yaz {isim}, saniyeyi gir. 0 yazarsan kapanır.",
    ),
    ("renk", r"renk\w*|reng\w*", "`/renk` yaz {isim}, rengi seç, **Uygula** de."),
    (
        "isimdeğiştir",
        r"(?:birinin|uyenin|baskasinin) (?:\w+ ){0,2}(?:isim|ism|nick|ad)\w*",
        "`/isimdeğiştir` yaz {isim}, üyeyi ve yeni adı gir.",
    ),
    (
        "ismim",
        r"(?:isim|ismi|nick)\w*|adimi|takma ad\w*",
        "`/ismim` yaz {isim}. İsim Değiştirme rolün olmalı, yoksa yetkiliden iste.",
    ),
    (
        "kayıtlar",
        (
            r"(?:birini|uyeyi) (?:\w+ ){0,2}(?:kayit|kayde|onayla)\w*"
            r"|basvuru\w* (?:\w+ ){0,2}(?:onayla|incele)\w*"
        ),
        "`/kayıtlar` yaz {isim}, bekleyen başvuruyu aç, formu inceleyip karar ver. Form dolduramayan üyeyi `/onayla` ile elle kaydet.",
    ),
    (
        "kayıt",
        r"kayit(?! panel)\w*|kaydol\w*|kaydimi|uye olu\w*|basvur\w*",
        "`/kayıt` yaz {isim}, **Başvur** düğmesine bas ve formu doldur.",
    ),
    (
        "",
        r"(?:sikayet|bildirir|raporla|report)\w*|rapor ed\w*",
        "Şikâyet için " + REPORT + " {isim}. Uzun konuysa `/destek` ile talep aç.",
    ),
    (
        "destek",
        r"destek|destege|destek tale\w*|ticket\w*|talep ac\w*|itiraz\w*|yetkiliye ulas\w*",
        "`/destek` yaz {isim}, konuyu seç. Sana özel bir kanal açılır.",
    ),
    (
        "transfer",
        r"transfer\w*|(?:coin|para)\w* (?:\w+ ){0,2}(?:gonder|yolla|at(?:ar|il)|ver)\w*",
        "`/transfer` yaz {isim}, üyeyi ve miktarı gir.",
    ),
    (
        "günlük",
        r"(?:coin|para|bakiye)(?:m|mi|yi|ler\w*)?|gunluk odul\w*",
        (
            "`/günlük` günde bir, `/çalış` saatte bir coin verir {isim}. `/görev` de ödül dağıtır. "
            "Bakiyen `/bakiye` kartında."
        ),
    ),
    (
        "casino",
        r"casino\w*|kumar\w*|rulet\w*|slot\w*|blackjack\w*|poker\w*|bahis\w*|yazi tura\w*|zar at\w*",
        "`/casino` yaz {isim}, masanı seç, bahsini gir. Kaybedersen ben yokum.",
    ),
    (
        "market",
        r"market\w*|satin al\w*|unvan\w*|tema\w*",
        "`/market` yaz {isim}, menüden ürünü seç. Aldıkların `/envanter` içinde.",
    ),
    (
        "puanbilgi",
        r"level\w*|seviye\w*|xp\w*|puan\w*",
        "Yazdıkça ve seste kaldıkça XP gelir {isim}. Kurallar `/puanbilgi`, seviyen `/seviye` kartında.",
    ),
    (
        "rolyönet",
        r"(?:birine|uyeye) (?:\w+ ){0,2}rol\w*|rol\w* (?:\w+ ){0,2}(?:ver(?:ir|il|me)|dagit)\w*",
        "`/rolyönet` yaz {isim}, rolü, işlemi ve üyeyi seç.",
    ),
    (
        "rol",
        r"rol(?:u|ler\w*|umu)?",
        "`/rol` yaz {isim}, listeden rolünü seç. Aynısını seçersen bırakır.",
    ),
    (
        "oyuncuara",
        r"(?:takim|ekip|oyuncu|squad|oynayacak)\w* (?:\w+ ){0,2}(?:bul|ara|topla)\w*",
        "`/oyuncuara` yaz {isim}, oyunu ve kişi sayısını gir. İlan 30 dakika açık kalır.",
    ),
    (
        "",
        r"(?:cekilis|turnuva|etkinli[kg])\w* (?:\w+ ){0,2}katil\w*",
        "Duyuru kartındaki düğmeye bas {isim}, katılımın oradan yapılır.",
    ),
    (
        "çekiliş",
        r"cekilis\w*",
        "`/çekiliş` yaz {isim}, ödülü gir, süreye `3 gün` veya `yarın 20:00` yaz.",
    ),
    ("turnuva", r"turnuva\w*", "`/turnuva` yaz {isim}, işlemi **oluştur** seç, başlığı gir."),
    (
        "etkinlik",
        r"etkinli[kg]\w*",
        "`/etkinlik` yaz {isim}, başlığı gir, zamana `cuma 21:00` veya `2 saat` yaz.",
    ),
    ("oylama", r"oylama\w*|anket\w*", "`/oylama` yaz {isim}, soruyu ve en az iki seçeneği gir."),
    (
        "hatırlat",
        r"hatirlat\w*|alarm\w*",
        "`/hatırlat` yaz {isim}, zamana `30 dakika` veya `yarın 20:00` yaz.",
    ),
    ("doğumgünü", r"dogum ?gun\w*", "`/doğumgünü` yaz {isim}, gün ve ayı gir. Yıl gerekmez."),
    ("topluluk", r"oneri\w*", "`/topluluk` yaz {isim}, işlemi **öneri** seç, fikrini yaz."),
    ("davetler", r"davet\w*", "`/davetler` yaz {isim}, davetlerin ve sıralama orada."),
)
TOPICS = tuple((name, re.compile(rf"\b(?:{rule})\b"), line) for name, rule, line in ROWS)

FOLD = str.maketrans("çğıöşü", "cgiosu")
# Tabloda olmayan komutlar adından tanınır. "at" ve "log" gibi kısa adlar günlük sözcüklere karışır.
NAMES = {name.translate(FOLD): name for name in GUIDE if len(name) > 3 or name == "afk"}
MODERATION = {"yasakla", "sustur", "uyar", "at", "sicil"}
ADMIN = {"yasakkaldır", "uyarısil"}


# Önce soru kalıbını, sonra konu tablosunu, en son komut adlarını dener. Soru sorulmadıysa veya konu
# bilinmiyorsa None döner ve mesaj olağan cevap gruplarına gider.
# Çağıran: services.banter.classify, services.banter.Banter.choose, services.banter.Banter.handle.
def find(text):
    """Sadeleştirilmiş soruya uyan (komut, cevap) çiftini bul."""
    if not ASK.search(text):
        return None
    for name, rule, line in TOPICS:
        if rule.search(text):
            return name, line
    for word in text.replace("/", " ").split():
        if name := NAMES.get(word.strip("?!.,'\"")):
            return name, f"`/{name}` yaz {{isim}}. Ayrıntısı ve örneği `/yardım` içinde."
    return None


# Komutun yardım ekranındaki grubunu üyenin yetkisiyle karşılaştırır. Yalnızca cevabı seçer, asıl
# yetki denetimi komutun içindedir.
# Çağıran: answer.
# Kullandığı: core.permissions.staff_level, services.registration.staff_access.
def blocked(bot, message, name):
    """Üye komutu kullanamıyorsa kimlerin kullanabildiğini, kullanabiliyorsa None döndür."""
    group = CATEGORY.get(name)
    guild, member = message.guild, message.author
    if group == "registration":
        try:
            staff_access(bot, guild, member)
        except Denied:
            return "kayıt yetkilileri"
        return None
    if group not in ("mod", "owner"):
        return None
    level = staff_level(bot.store, guild, member)
    if name in ADMIN:
        return None if level in ("owner", "admin") else "kurucu ve yönetici"
    if group == "owner":
        return None if level == "owner" else "kurucu"
    return None if level else "yetkililer"


# Yetkisi olmayan üyeye çalışmayacak bir tarif yerine gidebileceği yolu yazar. /komutayar sınırı
# varsa onu da söyler.
# Çağıran: services.banter.Banter.handle.
# Kullandığı: blocked, core.permissions.policy_allows.
def answer(bot, message, found):
    """Bulunan konu için üyenin yetkisine uygun cevabı döndür. {isim} yer tutucusu kalır."""
    name, line = found
    if not name:
        return line
    if who := blocked(bot, message, name):
        text = f"`/{name}` komutunu yalnızca {who} kullanabilir {{isim}}."
        if name in MODERATION:
            return f"{text} Biri rahatsız ediyorsa {REPORT}."
        return f"{text} İhtiyacın varsa `/destek` ile yaz."
    i = SimpleNamespace(
        client=bot,
        guild=message.guild,
        guild_id=message.guild.id,
        user=message.author,
        channel_id=message.channel.id,
    )
    if not policy_allows(i, name):
        return (
            f"`/{name}` bu kanalda veya mevcut rolünle kapalı {{isim}}. "
            "Sana açık komutlar `/yardım` içinde."
        )
    return line
