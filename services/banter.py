"""Hasan Basri'ye seslenen veya ondan söz eden mesajlara hazır cevap seçer.

Mesaj metni kaydedilmez. Bekleme süreleri ve sataşma sayıları yalnızca bellekte tutulur.
"""

import json
import logging
import random
import re
import time
from collections import deque

import discord

from core.audit import ROUTES
from database.store import Denied
from services.stats import CUSTOM, LINK, MENTION

log = logging.getLogger(__name__)

KEY = "banter"
LEVELS = {"az": "Az", "normal": "Normal", "çok": "Çok"}
# Etiketlenmeden adı geçtiğinde sırasıyla sataşmaya ve diğer sözlere karışma olasılığı.
CHANCES = {"az": (0.4, 0.05), "normal": (0.7, 0.15), "çok": (1.0, 0.35)}
MAX_LINES, MAX_CHARS = 40, 200
# Saniye. Doğrudan seslenene kısa, lafa karışırken uzun beklenir.
USER_WAIT, ROOM_WAIT, ROOM_IDLE = 5, 2, 45
CHAT_SECONDS = 600
# Bu süre içindeki üçüncü sataşmada konuyu kapatır, süre dolana kadar o üyeye susar.
CALM_SECONDS, CALM_AFTER = 600, 3

REPLIES = {
    "sataşma": [
        "{isim}, bunu yazarken kaç kere sildin baştan yazdın?",
        "Not aldım. Çöpe attığım notların arasına.",
        "Sen konuş {isim}, ben arka planda sunucuyu ayakta tutuyorum.",
        "Ben yedi yirmi dört buradayım. Sen lafı bile yarım gün düşünmüşsün.",
        "Laf güzel de içi boş. Kargo eksik mi geldi?",
        "Bu lafın güncellemesi gelmemiş, eski sürüm kalmış.",
        "Bana laf atan çok oldu {isim}. Hepsi sonra /yardım yazdı.",
        "Eleştirini aldım, sıraya koydum. Sıra numaran 48.217.",
        "Hata bende değil. Loglara baktım, seni gösteriyor.",
        "Bunu diyen de az önce komutu yanlış yazıyordu.",
        "Ağır konuştun. Neyse ki bende duygu modülü kapalı.",
        "Ben botum, bahanem var. Seninki ne {isim}?",
        "Güzel denemeydi. On üzerinden dört, o da emeğe saygıdan.",
        "Lafı bırak {isim}, gel casinoda görüşelim.",
    ],
    "küfür": [
        "Ağzını topla {isim}, burası mahalle.",
        "Küfür bitti mi? Şimdi derdini anlat.",
        "Kelimen bitince küfre başlamışsın. Sözlük önereyim mi?",
        "Bende küfre cevap yok {isim}. Daha iyisini bul, öyle gel.",
        "Bunu duymamış olayım. Bir daha dene, bu sefer kibar.",
        "Sakin ol şampiyon, klavyenin suçu ne?",
        "Güzel konuşana kapım açık. Sen biraz dolaş gel.",
    ],
    "sakin": [
        "Tamam {isim}, bugünlük bu kadar. Hadi bir çay iç.",
        "Üçüncü lafta çay ısmarlıyorum, sonra susuyorum. Afiyet olsun ☕",
        "{isim}, bu kadar ilgi beni şımartır. Ben biraz mola veriyorum.",
        "Sen kazandın {isim}. Kupayı kargoya verdim, bekle.",
    ],
    "övgü": [
        "Estağfurullah {isim}, görevimiz.",
        "Bunu ekran görüntüsü alıp çerçeveletiyorum.",
        "Sağ ol {isim}. Zam isterken bu mesajı göstereceğim.",
        "Zevk sahibi insan hemen belli oluyor.",
        "Utandırma beni {isim}, işlemcim ısındı.",
        "Biliyorum ama senden duymak ayrı güzel.",
        "Eyvallah {isim}. Sen de fena sayılmazsın.",
        "Böyle devam et, seni sevdim.",
    ],
    "teşekkür": [
        "Rica ederim {isim}.",
        "Lafı mı olur, buradayım.",
        "Ne demek {isim}, her zaman.",
        "Teşekkür yeter, çay da olsa hayır demezdim.",
        "Eyvallah. Yine beklerim.",
    ],
    "selam": [
        "Selam {isim}, hoş geldin.",
        "Ooo {isim}, buyur geç.",
        "Selam {isim}. Çay yeni demlendi.",
        "Aleykümselam {isim}, gel otur.",
        "Selam selam. Gözümüz yoldaydı.",
        "Merhaba {isim}, bugün ne yapıyoruz?",
    ],
    "veda": [
        "Görüşürüz {isim}, kendine iyi bak.",
        "Hadi eyvallah {isim}. Işığı ben kapatırım.",
        "Güle güle {isim}, ben buradayım nasılsa.",
        "İyi dinlen {isim}. Nöbet bende.",
    ],
    "hal hatır": [
        "İyiyim {isim}, sunucu ayakta, ben ayakta. Sen nasılsın?",
        "Ne olsun, log okuyorum. Sende ne var?",
        "Çok şükür {isim}, bugün kimse beni yeniden başlatmadı.",
        "Bomba gibiyim. Sen anlat {isim}.",
        "Yuvarlanıp gidiyoruz. Çark gibi, bazen dört kat.",
        "Oturuyoruz öyle, birileri etiketlesin diye. Sen geldin.",
    ],
    "yardım": [
        "İşin düştü demek {isim}. `/yardım` yaz, ne lazımsa orada.",
        "`/yardım` yaz {isim}, komutların hepsi listede.",
        "Ben buradan laf yetiştiriyorum, iş için `/yardım` tarafına alalım.",
    ],
    "soru": [
        "Güzel soru {isim}. Cevabı bilsem burada durur muydum?",
        "Bence sen cevabı biliyorsun, onay arıyorsun.",
        "Duruma göre değişir. Hangi duruma göre, onu da sen bul.",
        "Bunu çark bilir {isim}, ben karışmam.",
        "Evet. Ya da hayır. İkisinden biri kesin.",
        "Derin konu. Bir çay koy, öyle konuşalım.",
        "Bana sorarsan olur {isim}, ama sonra bana sordum deme.",
    ],
    "seslenme": [
        "Buyur {isim}?",
        "Efendim {isim}, dinliyorum.",
        "Biri adımı mı andı?",
        "Buradayım {isim}. Hep buradayım, gidecek yerim yok.",
        "Söyle {isim}, kulağım sende.",
    ],
    "diğer": [
        "Anladım {isim}. Yani anlamadım ama katılıyorum.",
        "Bak bu hiç aklıma gelmemişti.",
        "Doğru söze ne denir?",
        "Sen öyle diyorsan öyledir {isim}.",
        "Dinliyorum, devam et.",
        "Bunu bir düşüneyim, haftaya konuşuruz.",
        "Hmm. Çaylar gelsin, detaya inelim.",
    ],
    "adı geçince": [
        "Adımı duydum, geldim.",
        "Arkamdan mı konuşuyorsunuz? Buradayım, yüzüme söyleyin.",
        "Kulağım çınladı. Hayırdır?",
        "Beni mi konuşuyorsunuz? Devam edin, not alıyorum.",
        "Ben yokmuşum gibi davranın. Ama varım.",
    ],
}
NOTES = {
    "sataşma": "Laf atan üyeye",
    "küfür": "Küfür içeren mesaja",
    "sakin": "10 dakikada üçüncü sataşmada, susmadan önce",
    "övgü": "Övene",
    "teşekkür": "Teşekkür edene",
    "selam": "Selam verene",
    "veda": "Vedalaşana",
    "hal hatır": "Nasılsın diyene",
    "yardım": "Komut veya yardım sorana",
    "soru": "Soru sorana",
    "seslenme": "Yalnızca etiketleyene",
    "diğer": "Etiketleyip başka bir şey yazana",
    "adı geçince": "Etiketlemeden adından söz edene",
}
HOSTILE = ("sataşma", "küfür")
REACTIONS = ("👀", "🍵", "🫡", "🧿")

FOLD = str.maketrans("çğıöşüâîû’", "cgiosuaiu'")
CODE = re.compile(r"```.*?```|`[^`]*`", re.DOTALL)
QUOTE = re.compile(r"^>.*$", re.MULTILINE)
NAME = re.compile(r"\bhasan[\s_-]*basri(?:'?[a-z]{1,6})?\b(?!\s*coin)")

# Adın yalın hâliyle başta veya sonda geçmesi seslenmedir. "Hasan Basri'yi gördüm" değildir.
CALL = re.compile(
    r"^(?:(?:lan|ulan|la|ya|hey|selam|sa|slm|merhaba|abi|kanka)\W+)*hasan[\s_-]*basri(?![\w'])(?!\s*coin)"
    r"|\bhasan[\s_-]*basri(?:\s+(?:abi|abim|bey|reis|kanka|lan|ya))?\W*$"
)


def words(pattern):
    """Boşlukla ayrılmış kalıplardan yalnızca tam sözcükle eşleşen bir ifade kur."""
    return re.compile(r"\b(?:" + "|".join(pattern.split()) + r")\b")


# Kalıplar Türkçe harfleri sadeleştirilmiş metinde aranır. "şikayet" ve "sıkıntı" gibi masum
# sözcükler küfre benzediği için kökler açık uçlu bırakılmaz.
GRAVE = re.compile(
    r"\b(?:intihar\w*|kendimi (?:oldur|as|kes)\w*|olmek isti\w*|yasamak istemi\w*|canima kiy\w*"
    r"|vefat\w*|cenaze\w*|bas(?:iniz|in) sag ?ol\w*|allah rahmet)\b"
)
SWEAR = words(
    r"a+mk aq amq amina aminako\w* oc orospu\w* siktir\w* sikeyim sikerim sikik yarrak\w* gavat\w* "
    r"pezevenk\w* ibne\w* picsin pickurusu kahpe\w* kaltak\w* serefsiz\w* got\s?veren"
)
BAD = (
    r"cop\w{0,4} salak\w* aptal\w* gerizekali\w* mal malsin manyak\w* dangalak\w* "
    r"kotu\w{0,4} berbat\w* rezil\w* rezalet\w* ezik\w* sacma\w* sikici\w* bozuk\w* bozul\w* "
    r"gereksiz\w* yetersiz\w* basarisiz\w* beceriksiz\w* cahil\w* korkak\w* zavalli\w* hurda\w* "
    r"yavas\w* bos bossun igrenc\w* tirt fos sus susar zirva\w* odun\w* hain\w* sahtekar\w* "
    r"yalanci\w*"
)
GOOD = (
    r"iyi iyisin iyidir guzel\w* super\w* kral\w* adamsin adamdir aslan\w* efsane\w* harika\w* "
    r"mukemmel\w* muhtesem\w* basarili\w* helal bravo aferin zeki\w* akilli\w* tatli\w* sahane\w* "
    r"muazzam\w* reis\w* baba babasin"
)
TEASE = re.compile(
    rf"\b(?:(?:{'|'.join(BAD.split())})(?! degil)|(?:{'|'.join(GOOD.split())}) degil\w*"
    r"|ise yarama\w*|bir (?:sey|ise?) (?:bilmiyor|yaramiyor)\w*|calismiyor\w*|sevmiyor\w*"
    r"|nefret\w*|biktik|biktim|kapat(?:in|ilsin|alim)|(?:bot|seni) (?:at|sil)(?:in|alim|acagim)"
    r"|kick\w* yiyecek|kim takar|kafayi yemis|akilsiz\w*|beyinsiz\w*)\b"
)
PRAISE = re.compile(
    rf"\b(?:(?:{'|'.join(GOOD.split())})|(?:{'|'.join(BAD.split())}) degil\w*"
    r"|seviyor\w*|seviyoz|adamin dibi|bir numara\w*|ellerine saglik)\b"
)
THANKS = re.compile(
    r"\b(?:tesekkur\w*|tesekkur ?ler|tsk|tskr\w*|sag ?ol\w*|eyvallah|eyw|minnettar\w*)\b"
)
HOW = re.compile(
    r"\b(?:n[ae]ber|nbr|ne haber|nasilsin\w*|nasil gidiyor|n[ae][pb]iy\w*"
    r"|ne yapi?yo\w*|naptin\w*|ne yaptin\w*"
    r"|iyi misin|keyifler nasil|ne var ne yok)\b"
)
BYE = re.compile(
    r"\b(?:iyi geceler|gule gule|gorusuruz|gorusmek uzere|hosca ?kal\w*|bay bay|bb|kactim|ben kacar)\b"
)
HELLO = re.compile(
    r"\b(?:selam\w*|sea?|slm|sa|merhaba\w*|mrb|gunaydin|hey|hosgeldin|hos geldin"
    r"|iyi (?:gunler|aksamlar))\b"
)
# Arıza bildirimi sataşma değildir, üyeyi yardıma yönlendir.
TROUBLE = re.compile(r"\bkomut\w*\b.*\b(?:calism|bozu|hata)|\bhata (?:veriyor|aliyorum|verdi)")
HELP = re.compile(r"\b(?:yardim\w*|komut\w*|nasil (?:yapilir|yaparim|kullan\w*|aliyorum|alinir))\b")
QUESTION = re.compile(
    r"\?|\b(?:mi|mu|misin|musun|miyim|muyum|miyiz|muyuz|midir|mudur|kim|ne|neden|niye|nicin"
    r"|nerede|nerde|hangi|kac)\b"
)


def fold(text):
    """Büyük harf ve Türkçe karakter farklarını kaldır."""
    return text.replace("İ", "i").casefold().translate(FOLD)


def clean(text):
    """Kod, alıntı, bağlantı, emoji ve etiketleri çıkarıp karşılaştırılacak metni döndür."""
    for pattern in (CODE, QUOTE, LINK, CUSTOM, MENTION):
        text = pattern.sub(" ", text)
    return " ".join(fold(text).split())


def classify(text):
    """Sadeleştirilmiş metnin türünü bul. Şaka kaldırmayan konularda None döner."""
    text = NAME.sub(" ", text).strip()
    if GRAVE.search(text):
        return None
    if not re.search(r"\w|\?", text):
        return "seslenme"
    for pattern, kind in (
        (SWEAR, "küfür"),
        (TROUBLE, "yardım"),
        (TEASE, "sataşma"),
        (THANKS, "teşekkür"),
        (HOW, "hal hatır"),
        (BYE, "veda"),
        (HELLO, "selam"),
        (HELP, "yardım"),
        (PRAISE, "övgü"),
        (QUESTION, "soru"),
    ):
        if pattern.search(text):
            return kind
    return "diğer"


def settings(store, gid):
    """Kayıtlı ayarı oku. replies yalnızca kurucunun değiştirdiği grupları içerir."""
    saved = json.loads(store.get(gid, KEY, "{}"))
    return {"enabled": False, "level": "normal", "channels": [], "replies": {}} | saved


def reserved(store, gid):
    """Botun şakalaşmayacağı kayıt, log, not ve destek kanalları."""
    ids = {store.get(gid, key) for key in ("log", "arrival_cards", "notes_channel")}
    ids |= {store.get(gid, "log:" + key) for key in ROUTES}
    if raw := store.get(gid, "registration"):
        ids |= set(raw.split(",")[:3])
    rows = store.db.execute("SELECT channel FROM tickets WHERE guild=?", (gid,))
    return ids | {str(cid) for (cid,) in rows}


def overview(bot, g, rooms):
    """Panel formunun ihtiyaç duyduğu ayarları derle."""
    cfg = settings(bot.store, g.id)
    closed = reserved(bot.store, g.id)
    return {
        "enabled": cfg["enabled"],
        "level": cfg["level"],
        "levels": list(LEVELS.items()),
        "intent": bool(bot.intents.message_content),
        "rooms": [[cid, name, cid in cfg["channels"]] for cid, name in rooms if cid not in closed],
        "replies": [
            [kind, NOTES[kind], cfg["replies"].get(kind, lines), kind in cfg["replies"]]
            for kind, lines in REPLIES.items()
        ],
    }


def save(bot, g, data, rooms):
    """Panelden gelen ayarı doğrulayıp kaydet ve işlem özetini döndür."""
    on, level, channels, replies = (
        data.get(key) for key in ("active", "level", "channels", "replies")
    )
    if type(on) is not bool or level not in LEVELS:
        raise Denied("Durum ve konuşkanlık seç.")
    if on and not bot.intents.message_content:
        raise Denied("Önce ENABLE_EVENTS ve Discord Message Content Intent ayarlarını aç.")
    free = {cid for cid, _ in rooms} - reserved(bot.store, g.id)
    if (
        not isinstance(channels, list)
        or any(not isinstance(cid, str) or cid not in free for cid in channels)
        or len(set(channels)) != len(channels)
    ):
        raise Denied("Kanal seçimini kontrol et.")
    if on and not channels:
        raise Denied("En az bir kanal seç.")
    if not isinstance(replies, dict) or replies.keys() - REPLIES.keys():
        raise Denied("Cevap gruplarını kontrol et.")
    custom = {}
    for kind, lines in replies.items():
        if not isinstance(lines, list) or any(not isinstance(line, str) for line in lines):
            raise Denied("Cevap gruplarını kontrol et.")
        lines = list(dict.fromkeys(line.strip() for line in lines if line.strip()))
        if len(lines) > MAX_LINES or any(len(line) > MAX_CHARS for line in lines):
            raise Denied(
                f"{kind.capitalize()} için en fazla {MAX_LINES} cevap yaz. "
                f"Her cevap en fazla {MAX_CHARS} karakter olabilir."
            )
        # Boş veya değiştirilmemiş grup, sonraki sürümlerin hazır cevaplarını almaya devam eder.
        if lines and lines != REPLIES[kind]:
            custom[kind] = lines
    cfg = {"enabled": on, "level": level, "channels": channels, "replies": custom}
    bot.store.put(g.id, KEY, json.dumps(cfg, ensure_ascii=False))
    return f"Hazır cevaplar {'açık' if on else 'kapalı'} • {len(channels)} kanal"


class Banter:
    def __init__(self, bot, rng=random, clock=time.monotonic):
        """Bekleme sürelerini ve son cevapları bellekte tut."""
        self.bot, self.rng, self.clock = bot, rng, clock
        self.sent = deque(maxlen=200)
        self.recent = {}
        self.waits = {}
        self.jabs = {}

    def addressed(self, message):
        """Üye bota doğrudan mı sesleniyor?

        Botun kartına yanıt vermek Discord'da etiket sayılır. Bu yüzden message.mentions yerine
        metindeki etikete ve yalnızca sohbet cevaplarına gelen yanıtlara bakılır.
        """
        if self.bot.user.id in message.raw_mentions:
            return True
        # Üyeler otomatik tamamlamada çoğu zaman botun aynı adlı rolünü seçer.
        role = message.guild.self_role
        if role and role.id in message.raw_role_mentions:
            return True
        ref = message.reference and message.reference.message_id
        since = self.clock() - CHAT_SECONDS
        return bool(ref) and any(mid == ref and at > since for mid, at in self.sent)

    def pick(self, gid, cfg, kind, name):
        """Son kullanılanları atlayarak bir cevap seç."""
        lines = cfg["replies"].get(kind) or REPLIES[kind]
        used = self.recent.setdefault((gid, kind), deque(maxlen=MAX_LINES))
        blocked = list(used)[-(len(lines) // 2) :] if len(lines) > 1 else []
        line = self.rng.choice([x for x in lines if x not in blocked] or lines)
        used.append(line)
        # format kullanma. Kurucunun yazdığı diğer süslü parantezler olduğu gibi kalmalı.
        return line.replace("{isim}", discord.utils.escape_markdown(name))

    def prune(self, now):
        """Süresi dolan bekleme ve sataşma kayıtlarını at."""
        if len(self.waits) >= 1024:
            self.waits = {k: at for k, at in self.waits.items() if at > now}
        if len(self.jabs) >= 1024:
            self.jabs = {k: v for k, v in self.jabs.items() if v[-1] > now - CALM_SECONDS}

    def choose(self, message, cfg):
        """Cevap türünü seç. Susulacaksa None, yalnızca emoji konacaksa "emoji" döndür."""
        text = clean(message.content)
        direct = self.addressed(message)
        if not direct:
            # Başka bir üye etiketlenmişse söz büyük olasılıkla ona söyleniyor.
            if message.raw_mentions or not NAME.search(text):
                return None
            direct = bool(CALL.search(text))
        kind = classify(text)
        if not kind:
            return None
        now, gid = self.clock(), message.guild.id
        self.prune(now)
        user, room = (gid, "u", message.author.id), (gid, "c", message.channel.id)
        idle = (gid, "i", message.channel.id)
        if any(self.waits.get(key, 0) > now for key in (user, room)):
            return None
        hostile = kind in HOSTILE
        if not direct:
            if self.waits.get(idle, 0) > now:
                return None
            if self.rng.random() >= CHANCES[cfg["level"]][not hostile]:
                return None
        if hostile:
            jabs = self.jabs.setdefault(user, deque(maxlen=CALM_AFTER))
            if len(jabs) == CALM_AFTER and jabs[-1] > now - CALM_SECONDS:
                return None
            while jabs and jabs[0] <= now - CALM_SECONDS:
                jabs.popleft()
            jabs.append(now)
            if len(jabs) == CALM_AFTER:
                kind = "sakin"
        elif not direct and kind in ("diğer", "soru", "seslenme", "yardım"):
            # Sıradan bir anışta lafa girmek yerine çoğu zaman emoji yeter.
            kind = "adı geçince" if self.rng.random() < 0.4 else "emoji"
        self.waits[user], self.waits[room] = now + USER_WAIT, now + ROOM_WAIT
        if not direct:
            self.waits[idle] = now + ROOM_IDLE
        return kind

    async def handle(self, message):
        """Filtrelerden geçmiş üye mesajına gerekiyorsa cevap ver."""
        store, guild = self.bot.store, message.guild
        cfg = settings(store, guild.id)
        room = str(message.channel.id)
        if (
            not cfg["enabled"]
            or room not in cfg["channels"]
            or store.get(guild.id, "emergency")
            or room in reserved(store, guild.id)
        ):
            return
        kind = self.choose(message, cfg)
        if not kind:
            return
        try:
            if kind == "emoji":
                return await message.add_reaction(self.rng.choice(REACTIONS))
            # Mesaj bu arada silindiyse Discord yanıtı reddeder ve bot sessiz kalır.
            answer = await message.reply(
                self.pick(guild.id, cfg, kind, message.author.display_name),
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            self.sent.append((answer.id, self.clock()))
        except discord.HTTPException as exc:
            log.info("Hazır cevap gönderilemedi • %s", exc.code)
