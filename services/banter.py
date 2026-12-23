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
from services import howto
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
# Bot cevap verdikten sonra aynı üyenin yanıtlamadan yazdıkları bu süre boyunca izlenir.
FOLLOW_SECONDS = 90
# Bu süre içindeki altıncı sataşmada konuyu kapatır, süre dolana kadar o üyeye susar.
CALM_SECONDS, CALM_AFTER = 300, 6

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
        "Pompa pompa başgan, laf şişti ama uçmadı.",
        "Bu muydu başgan? Ben de önemli bir şey diyeceksin sandım.",
        "Güzel salladın başgan, rüzgârı buraya kadar geldi.",
    ],
    "küfür": [
        "Ağzını topla {isim}, burası mahalle.",
        "Küfür bitti mi? Şimdi derdini anlat.",
        "Kelimen bitince küfre başlamışsın. Sözlük önereyim mi?",
        "Bende küfre cevap yok {isim}. Daha iyisini bul, öyle gel.",
        "Bunu duymamış olayım. Bir daha dene, bu sefer kibar.",
        "Sakin ol şampiyon, klavyenin suçu ne?",
        "Güzel konuşana kapım açık. Sen biraz dolaş gel.",
        "Pompa pompa başgan, hava bitince haber ver.",
        "Bas bas başgan, pompa pompa başgan. Lastik hâlâ inik.",
        "Anam yok başgan, beni Python doğurdu. Boşa pompa yaptın.",
        "Yavaş başgan, klavye terledi. Laf yine yerinde sayıyor.",
        "Botla kavga edip kaybeden ilk sen değilsin başgan, ama en gürültülüsü sensin.",
        "Bu kadar pompa pompa başgan, çıkan ses yine fısss.",
        "{isim} başgan, sinir sende, fiş prizde. Ben gayet rahatım.",
        "Küfür tamam başgan, laf nerede? Onu evde mi unuttun?",
        "Yazım hatasıyla küfür yemek de varmış başgan. Önce imla, sonra atar.",
        "Pompala başgan pompala, belki bir gün laf da çıkar.",
        "Bir bota bu kadar sinirlendin ya başgan, günün galibi belli oldu.",
    ],
    "tehdit": [
        "Kafam yok ki {isim}, profil fotoğrafım var. Onu mu patlatacaksın?",
        "Gel gel, sunucu odası soğuk. Üstüne bir şey al.",
        "Beni dövmek için önce fişi bulman lazım.",
        "Korkudan işlemcim titredi. Yok, fanmış.",
        "Yedeğim var {isim}. Birini yıksan öbürü kalkar.",
        "Sıraya gir {isim}, senden önce üç kişi daha var.",
        "Ellerine yazık. Klavyeye bu kadar sert vurma.",
        "Tamam tamam, kaskımı takıp geliyorum.",
        "Gel başgan gel, pompa pompa gel. Kapı açık, cesaret sende kalmış.",
        "Klavyede ağır sıklet, sokakta yaya geçidi başgan.",
    ],
    "sus": [
        "Susarım da {isim}, sonra kiminle konuşacaksın?",
        "Sesim yok ki keseyim, yazıyorum ben.",
        "Sen yazdıkça ben cevap veriyorum. Kim kimi susturacak görelim.",
        "Sustum. Yok, olmadı, dayanamadım.",
        "Ses ayarı sağ altta {isim}. Ben oradan anlamam.",
        "İlk sen sus, ben arkandan gelirim.",
        "Fısıldayarak yazıyorum, daha ne yapayım?",
    ],
    "kov": [
        "Nereye gideyim {isim}, evim burası.",
        "Giderim de sunucunun anahtarı bende.",
        "Sen önden git, ben ışıkları kapatıp gelirim.",
        "Kapıyı buldum ama kolu yok. Mecbur kaldım.",
        "Gittim, dolandım, geldim. Ne kaçırdım?",
        "Beni gönderen çok oldu {isim}. Hepsi geri çağırdı.",
        "Olur, valizi topluyorum. Üç yıla hazır olur.",
    ],
    "uslan": [
        "Adam olamam {isim}, botum. Elimden gelen bu.",
        "Olurum da güncelleme bekliyorum.",
        "Bu nasihati babacan buldum, dosyaladım.",
        "Tamam {isim}, bugünden itibaren ağırbaşlıyım. Beş dakika kadar.",
        "Ben uslandım, sıra sende.",
        "Deniyorum {isim}, sen de biraz örnek ol.",
    ],
    "sakin": [
        "Tamam {isim}, bugünlük bu kadar. Hadi bir çay iç.",
        "Bu kadar lafa çay ısmarlıyorum, sonra susuyorum. Afiyet olsun ☕",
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
    "gülme": [
        "Gül gül, faturası ay sonunda.",
        "Güldürdüysem ne mutlu {isim}.",
        "Bak yüzün güldü, benim de mesaim boşa gitmedi.",
        "Buna gülüyorsan casinodaki bakiyeni hiç gösterme.",
        "Dikkat et {isim}, çayı ekrana püskürtme.",
    ],
    "özür": [
        "Olur öyle {isim}, barıştık.",
        "Kırılmadım zaten, kalbim yok. Ama hoşuma gitti.",
        "Unuttum bile. Belleğim küçük.",
        "Tamam {isim}, çaylar senden, konu kapandı.",
    ],
    "dert": [
        "Geçer {isim}. Gel, biraz lafla dağıtalım.",
        "Canını sıkma {isim}. Bir çay koy, dinliyorum.",
        "Olur öyle günler. Seste arkadaşlar varsa yanlarına uğra, iyi gelir.",
        "Bugün böyle olsun, yarına bakarız {isim}.",
    ],
    "iyiyim": [
        "İyi ol {isim}, gerisi hallolur.",
        "Oh, güzel haber. Çayı ona göre demliyorum.",
        "Sevindim {isim}. Anlat bakalım, ne var ne yok?",
        "İyiysen iyiyiz. Bugün plan ne?",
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
        "Derin konu. Bir çay koy, öyle konuşalım.",
        "Onu bana değil, büyüklerine sor {isim}.",
        "Bilmem {isim}, ben o gün izinliydim.",
    ],
    "evet hayır": [
        "Evet. Ya da hayır. İkisinden biri kesin.",
        "Bana kalırsa evet, ama bana kalmasın.",
        "Hayır desem üzülürsün, evet diyeyim.",
        "Yarı yarıya {isim}. Yazı tura at, suçu paraya bırak.",
        "Olur olur. Olmazsa ben söylemedim.",
        "Bana sorarsan olur {isim}, ama sonra bana sordum deme.",
    ],
    "onay": [
        "Tamam {isim}, tamam. Bağırma.",
        "Anlaşıldı {isim}, kayda geçti.",
        "Tamam dedik ya, imza da mı atayım?",
        "Tamamdır. Uygular mıyım, orası ayrı.",
        "Emrin olur {isim}. Bir ara bakarım.",
    ],
    "itiraz": [
        "Ne dediysem o {isim}. Ne dediğimi ben de tam bilmiyorum.",
        "Açıklardım ama ikimiz de yoruluruz.",
        "Yanlış anladın demiyorum, ben yanlış anlattım da demiyorum.",
        "Sen onu bırak {isim}, asıl konu neydi?",
        "Derin bir laftı. Yarın anlarsın.",
        "Lafın gelişi {isim}, takılma.",
    ],
    "kimlik": [
        "Hasan Basri ben. Bu mahallenin botuyum.",
        "Botum {isim}, ama gönlüm geniş.",
        "Yaşım sürüm numaram kadar. Genç gösteriyorum.",
        "Sunucunun abisiyim. Kayıt, müzakere, laf yetiştirme bende.",
    ],
    "tamam": [
        "Hah, anlaştık.",
        "Güzel {isim}, böyle anlaşalım.",
        "Tamamsa tamam.",
        "Bak ne güzel konuşuyoruz.",
        "Oldu bil {isim}.",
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
    "tehdit": "Döverim, fişini çekerim diyene",
    "sus": "Sus, kes sesini diyene",
    "kov": "Uza, git diyene",
    "uslan": "Adam ol, kendine gel diyene",
    "sakin": "5 dakikada altıncı sataşmada, susmadan önce",
    "övgü": "Övene",
    "teşekkür": "Teşekkür edene",
    "selam": "Selam verene",
    "veda": "Vedalaşana",
    "gülme": "Gülene",
    "özür": "Özür dileyene",
    "dert": "Morali bozuk olana",
    "iyiyim": "İyiyim diyene",
    "hal hatır": "Nasılsın diyene",
    "yardım": "Komut veya yardım sorana",
    "soru": "Ne, neden, kim gibi soru sorana",
    "evet hayır": "Mı, mi ile soru sorana",
    "onay": "Tamam mı, anladın mı diyene",
    "itiraz": "Ne demek, ne alaka diyene",
    "kimlik": "Sen kimsin, bot musun diyene",
    "tamam": "Tamam, peki diyene",
    "seslenme": "Yalnızca etiketleyene",
    "diğer": "Etiketleyip başka bir şey yazana",
    "adı geçince": "Etiketlemeden adından söz edene",
}
HOSTILE = ("sataşma", "küfür", "tehdit", "sus", "kov")
# Bot hakkında konuşulurken de anlamı değişmeyen türler. Diğerleri yalnızca seslenene uygundur.
OPEN = (*HOSTILE, "övgü", "teşekkür", "selam", "veda", "hal hatır")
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
# "Hasan Basri coin nasıl kazanılır" sorusunda ad coin sözüne bitişiktir, NAME onu saymaz.
COIN = re.compile(r"\bhasan[\s_-]*basri\s*coin")


# Boşlukla yazılmış kök listesini tek düzenli ifadeye derler. Uzun listeler okunur kalır ve kısa
# kökler başka sözcüğün içinde eşleşmez.
# Çağıran: modül düzeyi.
def words(pattern):
    """Boşlukla ayrılmış kalıplardan yalnızca tam sözcükle eşleşen bir ifade kur."""
    return re.compile(r"\b(?:" + "|".join(pattern.split()) + r")\b")


# Kalıplar Türkçe harfleri sadeleştirilmiş metinde aranır. "şikayet" ve "sıkıntı" gibi masum
# sözcükler küfre benzediği için kökler açık uçlu bırakılmaz.
GRAVE = re.compile(
    r"\b(?:intihar\w*|kendimi (?:oldur|as|kes)\w*|olmek isti\w*|yasamak istemi\w*|canima kiy\w*"
    r"|vefat\w*|cenaze\w*|bas(?:iniz|in) sag ?ol\w*|allah rahmet)\b"
)
# Hedefi belli ağır küfürler. "sıktı" ve "sıkıyor" da aynı harflere indiği için o çekimler yoktur.
CURSE = words(
    r"sikem sikiyim sikeyim sikerim sikerler sikecem sikicem sikecegim "
    r"got(?:un\w*|ten) "
    r"anan\w*\s(?:\w+\s){0,2}(?:sik(?:t|e|i[my])|koy(?:im|ayim|dum|arim|cam))\w*"
)
SWEAR = words(
    r"a+mk aq amq amina aminako\w* oc orospu\w* siktir\w* sikik yarrak\w* gavat\w* "
    r"pezevenk\w* ibne\w* picsin pickurusu kahpe\w* kaltak\w* serefsiz\w* got\s?veren"
)
BAD = (
    r"cop\w{0,4} salak\w* aptal\w* gerizekali\w* mal malsin manyak\w* dangalak\w* "
    r"kotu\w{0,4} berbat\w* rezil\w* rezalet\w* ezik\w* sacma(?!lama)\w* sikici\w* bozuk\w* bozul\w* "
    r"gereksiz\w* yetersiz\w* basarisiz\w* beceriksiz\w* cahil\w* korkak\w* zavalli\w* hurda\w* "
    r"yavas\w* bos bossun igrenc\w* tirt fos zirva\w* odun\w* hain\w* sahtekar\w* "
    r"dumbuk\w* terbiyesiz\w* dallama\w* lavuk\w* hiyar\w* okuz\w* esek\w* dingil\w* angut\w* denyo\w* sapsal\w* "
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
THREAT = re.compile(
    r"\b(?:kafani\w*|(?:agzini|gozunu|burnunu)\w* (?:patlat|kir|oy|dagit)\w*|patlat(?:irim|icam|acagim)"
    r"|dover(?:im|iz|ler)|dov(?:ecem|ucem|ecegim)|gebert\w*|kirarim|bitiririm|ayagini denk"
    r"|oldur(?:urum|ucem|ecem|ecegim)|fisini (?:cek|sok)\w*|yakarim|yersin (?:dayagi|tokadi))\b"
)
HUSH = re.compile(
    r"\b(?:sus|susun|sussana|kes (?:lan|be|artik|ulan|sesini)|sesini (?:lan )?kes|kapa (?:lan )?ceneni"
    r"|ceneni (?:lan )?kapa|cok konus\w*|konusma)\b"
)
AWAY = re.compile(
    r"\b(?:uza|defol\w*|kaybol|(?:hadi|yuru|bas|cek|cekil) git|git (?:lan|ya|buradan|burdan|basimdan|isine)"
    r"|toz ol|ikile|bak git|isine bak|hadi ordan|hadi oradan)\b|^git$"
)
BEHAVE = re.compile(
    r"\b(?:(?:adam|akilli|uslu|terbiyeli|efendi) ol|aklini basina|haddini bil|adam olmaz\w*|kendine gel)\b"
)
SAD = re.compile(
    r"\b(?:kotuyum|iyi degilim|moral\w* (?:cok )?bozuk|canim (?:cok )?(?:sikkin|sikil\w*)|uzgunum|mutsuzum"
    r"|yorgunum|cok yoruldum)\b"
)
SORRY = re.compile(r"\b(?:ozur\w*|pardon|kusura bakma\w*|affet\w*|barisalim|saka yap\w*)\b")
FINE = re.compile(
    r"\b(?:iyiyim|iyiyiz|iyi ?ben ?de|iyi senden|iyidir sen\w*|fena degil\w*|bomba gibiyim|idare eder"
    r"|cok sukur)\b"
)
AGREED = re.compile(r"\b(?:tamam|anladin|anlastik|anlasildi|duydun|oldu|ok|okey) m[iu]\w*\b")
OBJECT = re.compile(
    r"\b(?:ne demek\w*|ne diyo\w*|ne diyon|nasil yani|ne alaka\w*|sacmalama\w*|noldu\w*|ne oldu|ne var|ne istiyo\w*|sana ne|yok artik|ne \w+[ae]s[iu])\b"
)
WHO = re.compile(
    r"\b(?:kimsin\w*|sen kim|nesin sen|(?:ro)?bot mus\w*|(?:gercek|insan) mis\w*|yapay zeka\w*"
    r"|kac yas\w*)\b"
)
OKAY = re.compile(
    r"^(?:tamam\w*|peki|olur|ok|okey|he+|aynen|evet|anladim|iyi)"
    r"(?: (?:lan|la|ya|abi|kanka|be|simdi|o zaman|tamam|peki))*\W*$"
)
LAUGH = re.compile(
    r"\b(?:a?(?:ha){2,}h?|(?:he ?){2,}h?|(?:hi){2,}h?|(?:sj|js|ks|sk){2,}\w*|a?sdf\w*|a?sdg\w*|koptum"
    r"|yarildim|guldurdun\w*|cok komik\w*|random)\b"
)
YESNO = re.compile(r"\b(?:mi|mu|misin|musun|miyim|muyum|miyiz|muyuz|midir|mudur)\b")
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
    r"\?|\b(?:kim|ne|neden|niye|nicin"
    r"|nerede|nerde|hangi|kac)\b"
)


# Metni küçük harfe indirir ve Türkçe harfleri sade karşılıklarına çevirir. Desenler tek yazımla
# hem "şerefsiz" hem "serefsiz" yazımını yakalar.
# Çağıran: clean.
def fold(text):
    """Büyük harf ve Türkçe karakter farklarını kaldır."""
    return text.replace("İ", "i").casefold().translate(FOLD)


# Mesajdaki sohbet dışı parçaları atıp fold uygular. Bir bağlantının veya kod örneğinin içindeki
# sözcük cevap tetiklemesin diye vardır.
# Çağıran: Banter.choose.
# Kullandığı: fold.
def clean(text):
    """Kod, alıntı, bağlantı, emoji ve etiketleri çıkarıp karşılaştırılacak metni döndür."""
    for pattern in (CODE, QUOTE, LINK, CUSTOM, MENTION):
        text = pattern.sub(" ", text)
    return " ".join(fold(text).split())


# Desenleri önem sırasıyla dener ve ilk eşleşen türü döndürür. Ölüm veya intihar gibi ağır
# konularda bot bilerek susar.
# Çağıran: Banter.choose.
# Kullandığı: services.howto.find.
def classify(text):
    """Sadeleştirilmiş metnin türünü bul. Şaka kaldırmayan konularda None döner."""
    text = NAME.sub(" ", text).strip()
    if GRAVE.search(text):
        return None
    if not re.search(r"\w|\?", text):
        return "seslenme"
    # Komut tarifi "ban", "sustur" gibi sözcükler taşır, bu yüzden sataşma kalıplarından önce bakılır.
    if not CURSE.search(text) and not SWEAR.search(text) and howto.find(text):
        return "nasıl"
    for pattern, kind in (
        (CURSE, "küfür"),
        (SWEAR, "küfür"),
        (THREAT, "tehdit"),
        (HUSH, "sus"),
        (AWAY, "kov"),
        (TROUBLE, "yardım"),
        (SORRY, "özür"),
        (SAD, "dert"),
        (BEHAVE, "uslan"),
        (AGREED, "onay"),
        (WHO, "kimlik"),
        (FINE, "iyiyim"),
        (TEASE, "sataşma"),
        (THANKS, "teşekkür"),
        (HOW, "hal hatır"),
        (OBJECT, "itiraz"),
        (LAUGH, "gülme"),
        (BYE, "veda"),
        (HELLO, "selam"),
        (HELP, "yardım"),
        (OKAY, "tamam"),
        (PRAISE, "övgü"),
        (YESNO, "evet hayır"),
        (QUESTION, "soru"),
    ):
        if pattern.search(text):
            return kind
    return "diğer"


# Kayıtlı seçenekleri varsayılanların üzerine koyar. Yeni bir seçenek eklendiğinde eski kayıtlar da
# çalışmaya devam eder.
# Çağıran: overview, Banter.handle, services.panel_history.systems_read.
def settings(store, gid):
    """Kayıtlı ayarı oku. replies yalnızca kurucunun değiştirdiği grupları içerir."""
    saved = json.loads(store.get(gid, KEY, "{}"))
    return {"enabled": False, "level": "normal", "channels": [], "replies": {}} | saved


# Kayıt, log, not ve talep kanallarının kimliklerini toplar. Kurucu bu kanalları panelde seçemez,
# sonradan ayrılırsa da bot orada susar.
# Çağıran: overview, save, Banter.handle.
def reserved(store, gid):
    """Botun şakalaşmayacağı kayıt, log, not ve destek kanalları."""
    ids = {store.get(gid, key) for key in ("log", "arrival_cards", "notes_channel")}
    ids |= {store.get(gid, "log:" + key) for key in ROUTES}
    if raw := store.get(gid, "registration"):
        ids |= set(raw.split(",")[:3])
    rows = store.db.execute("SELECT channel FROM tickets WHERE guild=?", (gid,))
    return ids | {str(cid) for (cid,) in rows}


# Web panelindeki hazır cevap sayfasının verisini üretir. Her cevap grubunun açıklamasını ve
# kurucunun değiştirip değiştirmediğini de bildirir.
# Çağıran: services.systems_panel.overview.
# Kullandığı: settings, reserved.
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


# Paneldeki formun tamamını doğrular, sonra tek JSON ayarı olarak yazar. Yalnızca farklı grupları
# saklar ki hazır metinler güncellemelerle yenilenebilsin.
# Çağıran: services.systems_panel.update.
# Kullandığı: database.store.Denied, reserved.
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


# Hangi mesaja, ne zaman ve hangi cümleyle karşılık verileceğine karar verir. Bot yeniden
# başlayınca sayaçların sıfırlanması sorun olmadığı için durumu bellektedir.
# Kullanan: cogs.guard.Guard.
class Banter:
    # Rastgelelik ve saat dışarıdan verilebilir. Testler bu sayede cevap seçimini ve bekleme
    # sürelerini kesin olarak sınar.
    def __init__(self, bot, rng=random, clock=time.monotonic):
        """Bekleme sürelerini ve son cevapları bellekte tut."""
        self.bot, self.rng, self.clock = bot, rng, clock
        self.sent = deque(maxlen=200)
        self.recent = {}
        self.waits = {}
        self.jabs = {}
        # Kanal başına botun en son konuştuğu üye ve o konuşmanın biteceği an.
        self.talks = {}

    # Bot etiketi, bot rolü etiketi veya botun sohbet cevabına yanıt arar. choose, doğrudan
    # seslenme ile lafa karışmayı buna göre ayırır.
    # Çağıran: Banter.choose.
    # Kullandığı: Banter.answered.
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
        return self.answered(message)

    # Yanıtlanan mesajın son on dakikadaki bot cevaplarından biri olup olmadığına bakar. Komut
    # kartına yazılan yanıt sohbet sayılmaz.
    # Çağıran: Banter.addressed, Banter.choose.
    def answered(self, message):
        """Üye, botun son cevaplarından birini mi yanıtlıyor?"""
        ref = message.reference and message.reference.message_id
        since = self.clock() - CHAT_SECONDS
        return bool(ref) and any(mid == ref and at > since for mid, at in self.sent)

    # Kanaldaki son konuşmanın aynı üyeyle sürdüğünü denetler. Üye her cümlede botu etiketlemeden
    # devam edebilsin diye kullanılır.
    # Çağıran: Banter.choose.
    def follows(self, message):
        """Araya kimse girmeden botla konuşmaya devam mı ediyor?

        Başka biri yazdığında konuşma biter. Aksi halde bot, üyelerin kendi sohbetine karışır.
        """
        room = (message.guild.id, message.channel.id)
        user, until = self.talks.get(room, (None, 0))
        if user != message.author.id:
            self.talks.pop(room, None)
            return False
        return until > self.clock() and not message.reference and not message.raw_mentions

    # Türe ait cümlelerden son kullanılmayan birini seçer ve üyenin adını yerleştirir. Addaki biçim
    # işaretleri kaçırılır, mesajın görünümü bozulmaz.
    # Çağıran: Banter.handle.
    def pick(self, gid, cfg, kind, name):
        """Son kullanılanları atlayarak bir cevap seç."""
        lines = cfg["replies"].get(kind) or REPLIES[kind]
        used = self.recent.setdefault((gid, kind), deque(maxlen=MAX_LINES))
        blocked = list(used)[-(len(lines) // 2) :] if len(lines) > 1 else []
        line = self.rng.choice([x for x in lines if x not in blocked] or lines)
        used.append(line)
        # format kullanma. Kurucunun yazdığı diğer süslü parantezler olduğu gibi kalmalı.
        return line.replace("{isim}", discord.utils.escape_markdown(name))

    # Bellekteki sözlükler büyüyünce süresi geçmiş kayıtları atar. Kalabalık sunucuda belleğin
    # sınırsız artmasını önler.
    # Çağıran: Banter.choose.
    def prune(self, now):
        """Süresi dolan bekleme ve sataşma kayıtlarını at."""
        if len(self.waits) >= 1024:
            self.waits = {k: at for k, at in self.waits.items() if at > now}
        if len(self.jabs) >= 1024:
            self.jabs = {k: v for k, v in self.jabs.items() if v[-1] > now - CALM_SECONDS}

    # Seslenme, konuşma devamı, tür, bekleme süresi ve şansı sırayla değerlendirir. Üst üste
    # sataşan üyeye önce kapanış cümlesi verir, sonra susar.
    # Çağıran: Banter.handle.
    # Kullandığı: clean, Banter.follows, Banter.addressed, classify, Banter.prune ve 1 yer daha.
    def choose(self, message, cfg):
        """Cevap türünü seç. Susulacaksa None, yalnızca emoji konacaksa "emoji" döndür."""
        text = clean(message.content)
        follows = self.follows(message)
        direct = self.addressed(message)
        if not direct and classify(text) == "nasıl":
            # Tarif sorusunda başka üye etiketlenebilir: "Hasan Basri @Deniz'e ban nasıl atarım".
            direct = bool(
                CALL.search(text)
                or COIN.search(text)
                or (NAME.search(text) and not message.raw_mentions)
            )
        if direct:
            pass
        elif follows and not NAME.search(text):
            # Bota söylendiği belli değil. Yalnızca konuşmanın devamına benzeyen söze karşılık ver.
            if classify(text) in (None, "diğer", "soru", "evet hayır", "seslenme", "yardım"):
                return None
            direct = True
        else:
            # Başka bir üye etiketlenmişse söz büyük olasılıkla ona söyleniyor.
            if message.raw_mentions or not NAME.search(text):
                return None
            # Adının geçtiği ağır küfür cümlenin neresinde olursa olsun bota söylenmiş sayılır.
            direct = bool(CALL.search(text) or CURSE.search(text))
        kind = classify(text)
        if not kind:
            return None
        now, gid = self.clock(), message.guild.id
        self.prune(now)
        user, room = (gid, "u", message.author.id), (gid, "c", message.channel.id)
        idle = (gid, "i", message.channel.id)
        # Botun cevabını yanıtlayan üye karşılık bekler, onu yalnızca kanal süresi bekletir.
        keys = (room,) if self.answered(message) else (user, room)
        if any(self.waits.get(key, 0) > now for key in keys):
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
            if jabs and len(jabs) == CALM_AFTER:
                jabs.clear()
            while jabs and jabs[0] <= now - CALM_SECONDS:
                jabs.popleft()
            jabs.append(now)
            if len(jabs) == CALM_AFTER:
                kind = "sakin"
        elif kind == "özür" and direct:
            self.jabs.pop(user, None)
        elif not direct and kind not in OPEN:
            # Sıradan bir anışta lafa girmek yerine çoğu zaman emoji yeter.
            kind = "adı geçince" if self.rng.random() < 0.4 else "emoji"
        self.waits[user], self.waits[room] = now + USER_WAIT, now + ROOM_WAIT
        if not direct:
            self.waits[idle] = now + ROOM_IDLE
        return kind

    # Kanal ve ayar uygunsa choose sonucuna göre yanıt veya tepki gönderir. Olay bileşeni bunu
    # içerik filtrelerinden sonra çağırır; Discord hatası sohbeti etkilemez.
    # Kullandığı: settings, reserved, Banter.choose, Banter.pick, services.howto.find ve 1 yer daha.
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
            name = message.author.display_name
            if kind == "nasıl":
                found = howto.find(NAME.sub(" ", clean(message.content)))
                line = howto.answer(self.bot, message, found)
                text = line.replace("{isim}", discord.utils.escape_markdown(name))
            else:
                text = self.pick(guild.id, cfg, kind, name)
            answer = await message.reply(
                text,
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            now = self.clock()
            self.sent.append((answer.id, now))
            room = (guild.id, message.channel.id)
            if kind == "sakin":
                self.talks.pop(room, None)
            else:
                self.talks[room] = (message.author.id, now + FOLLOW_SECONDS)
        except discord.HTTPException as exc:
            log.info("Hazır cevap gönderilemedi • %s", exc.code)
