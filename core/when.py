"""Üyenin yazdığı süreyi veya tarihi Türkiye saatine göre çöz."""

import re
import unicodedata
from datetime import datetime, timedelta, timezone

from database.store import Denied

TR = timezone(timedelta(hours=3))
LONGEST = 30 * 86400
DAYS = ("pazartesi", "sali", "carsamba", "persembe", "cuma", "cumartesi", "pazar")
DAY_NAMES = ("Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar")
UNITS = {
    "dk": 60,
    "dakika": 60,
    "sa": 3600,
    "saat": 3600,
    "gun": 86400,
    "hafta": 7 * 86400,
    "ay": 30 * 86400,
}
AMOUNT = re.compile(r"(\d{1,5}(?:[.,]\d)?) ?(dakika|dk|saat|sa|gun|hafta|ay)\b")
CLOCK = r"(?:saat )?(\d{1,2})(?:[:.](\d{2}))?"
EXAMPLES = "Örnek • 30 dakika, 2 saat, yarın 20:00, cuma 19:30 veya 25.12 18:00"


# Harfleri sadeleştirir, boşlukları teke indirir. "Yarın", "yarin" ve "YARIN" aynı sonucu verir.
# Çağıran: core.suggest.matching, minutes_of, parse_when.
def fold(text):
    """Büyük harfleri ve Türkçe harf farklarını yok say."""
    text = unicodedata.normalize("NFKD", text.replace("ı", "i").replace("İ", "i").casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return " ".join(text.split())


# "yarım", "bir" ve "buçuk" sözcüklerini sayıya çevirip birimleri toplar. Tanınmayan bir sözcük
# kalırsa None döner, metin tarih olarak denenir.
# Çağıran: minutes_of, parse_when.
def span(text):
    """“1 saat 30 dakika” gibi bir süreyi saniyeye çevir. Süre değilse None döndür."""
    text = re.sub(r"\byarim\b", "0,5", text)
    text = re.sub(r"\bbir\b", "1", text)
    text = re.sub(r"\b(\d+) bucuk\b", r"\1,5", text).removesuffix(" sonra")
    if re.fullmatch(r"\d{1,5}", text):
        return 60 * int(text)
    if not AMOUNT.search(text) or AMOUNT.sub("", text).strip():
        return None
    return int(
        sum(float(n.replace(",", ".")) * UNITS[unit] for n, unit in AMOUNT.findall(text)),
    )


# Süreyi span ile çözer, anlaşılmazsa örnek veren bir Denied yükseltir. Ceza süreleri dakika
# tuttuğu için sonuç dakikadır.
# Çağıran: cogs.moderation.Moderation.timeout, core.suggest.lengths.row, core.suggest.lengths.
# Kullandığı: span, fold, database.store.Denied.
def minutes_of(text):
    """“2 saat” gibi bir süreyi dakikaya çevir. Yalnızca sayı dakika sayılır."""
    seconds = span(fold(str(text)))
    if seconds is None:
        raise Denied("Süreyi anlayamadım. Örnek • 30 dakika, 2 saat veya 1 gün")
    if seconds < 60:
        raise Denied("Süre en az 1 dakika olmalı.")
    return seconds // 60


# minutes_of sonucunu komutun sınırlarıyla denetler. Sınır aşılınca hangi aralığın geçerli olduğunu
# okunur biçimde yazar.
# Çağıran: cogs.admin.Admin.lock, cogs.admin.Admin.slowmode, cogs.automation.Automation.manage,
# cogs.community.Community.event ve 3 yer daha.
# Kullandığı: minutes_of, spell, database.store.Denied.
def minutes_between(text, low, high):
    """Süreyi dakikaya çevir, aralık dışındaysa sınırı göster."""
    minutes = minutes_of(text)
    if not low <= minutes <= high:
        raise Denied(f"Süre {spell(low)} ile {spell(high)} arasında olmalı.")
    return minutes


# Dakikayı gün, saat ve dakika olarak yazar. Sıfır olan birimleri atlar.
# Çağıran: minutes_between, services.moderation.log_action.
def spell(minutes):
    """Dakikayı en büyük birimlerle yaz: 90 → 1 saat 30 dakika."""
    parts = [(minutes // 1440, "gün"), (minutes // 60 % 24, "saat"), (minutes % 60, "dakika")]
    return " ".join(f"{n} {unit}" for n, unit in parts if n)


# Sırayla saat, gün.ay ve gün adı biçimlerini dener. Saati geçmiş bir ifade bir sonraki güne,
# haftaya veya yıla taşınır.
# Çağıran: parse_when.
# Kullandığı: database.store.Denied, word_label.
def moment(text, now):
    """Gün veya saat belirten metni tarihe çevir. Tanınmıyorsa None döndür."""
    # “20:00’de” gibi ekleri at.
    text = re.sub(r"(?<=\d)['’](?:de|da|te|ta)\b", "", text)
    if found := re.fullmatch(r"(?:saat )?(\d{1,2})[:.](\d{2})", text):
        due = now.replace(hour=int(found[1]), minute=int(found[2]))
        return due if due > now else due + timedelta(days=1)
    if found := re.fullmatch(
        rf"(\d{{1,2}})\.(\d{{1,2}})(?:\.(\d{{4}}))? {CLOCK}",
        text,
    ):
        day, month, year, hour, minute = found.groups()
        due = datetime(
            int(year or now.year), int(month), int(day), int(hour), int(minute or 0), tzinfo=TR
        )
        # Yıl yazılmadıysa geçmiş gün gelecek yıla aittir.
        return due if year or due > now else due.replace(year=due.year + 1)
    names = "|".join(("bugun", "yarin", *DAYS))
    if not (found := re.fullmatch(rf"({names})(?: {CLOCK})?", text)):
        return None
    word, hour, minute = found.groups()
    if hour is None:
        raise Denied(f"Saati de yaz. Örnek • {word_label(word)} 20:00")
    due = now.replace(hour=int(hour), minute=int(minute or 0))
    if word == "yarin":
        return due + timedelta(days=1)
    if word != "bugun":
        due += timedelta(days=(DAYS.index(word) - now.weekday()) % 7)
        if due <= now:
            due += timedelta(days=7)
    return due


# Sadeleştirilmiş gün adını yazım kurallarına uygun biçime döndürür. Yalnızca hata metninde
# kullanılır.
# Çağıran: moment.
def word_label(word):
    return {"bugun": "bugün", "yarin": "yarın"}.get(word) or DAY_NAMES[DAYS.index(word)].lower()


# Metni önce süre, olmazsa tarih olarak çözer ve sınırları denetler. Hatırlatıcı, duyuru ve çekiliş
# zamanları aynı yazım kurallarını paylaşsın diye tek yerdedir.
# Çağıran: cogs.welcome.Welcome.remind, core.suggest.times.
# Kullandığı: fold, span, moment, database.store.Denied.
def parse_when(text, now):
    """Metnin gösterdiği anı saniye olarak döndür. En erken 1 dakika, en geç 30 gün."""
    clean = fold(text)
    seconds = span(clean)
    if seconds is not None:
        due = int(now) + seconds
    else:
        start = datetime.fromtimestamp(now, TR).replace(second=0, microsecond=0)
        try:
            found = moment(clean, start)
        except ValueError:
            raise Denied(f"Böyle bir tarih veya saat yok. {EXAMPLES}") from None
        if not found:
            raise Denied(f"Zamanı anlayamadım. {EXAMPLES}")
        due = int(found.timestamp())
        if due <= now:
            raise Denied("Bu saat geçti. Gelecekte bir zaman yaz.")
    if seconds is not None and seconds < 60:
        raise Denied("En az 1 dakika sonrasını seç.")
    if due - now > LONGEST:
        raise Denied("En fazla 30 gün sonrasını seçebilirsin.")
    return due


# Saniyeyi gün, ay, gün adı ve saat olarak yazar. Öneri listesi Discord zaman işaretini
# göstermediği için metin gerekir.
# Çağıran: core.suggest.times, core.suggest.lengths.row, core.suggest.reminders.
def label(due):
    """Seçim listesinde kesin zamanı göster."""
    day = datetime.fromtimestamp(due, TR)
    return f"{day:%d.%m} {DAY_NAMES[day.weekday()]} {day:%H:%M}"
