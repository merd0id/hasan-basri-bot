"""Konu sırası, örnek seçenekler ve kullanım ipuçları."""

# Menü sırasını koru. Komut adlarını simge ve kategori tablolarıyla birlikte güncelle.
TOPICS = {
    "İlk adımlar": [
        "yardım",
        "ping",
        "botbilgi",
        "sunucubilgi",
        "kullanıcıbilgi",
        "profil",
        "ismim",
    ],
    "Sohbet ve etkinlik": [
        "topluluk",
        "hatırlat",
        "afk",
        "oyuncuara",
        "oylama",
        "etkinlik",
        "turnuva",
        "yayınbildir",
    ],
    "Üyelik başvuruları": ["kayıt", "kayıtlar", "onayla", "kayıtraporu"],
    "Sunucu ayarları": ["log", "webpanel", "komutayar", "kurulum", "ayarlar", "panel", "ismimkur"],
    "Kayıt kurulumu": ["karşılama", "kayıtkur", "kayıtpaneli"],
    "Uyarı ve kısıtlama": ["uyar", "uyarısil", "sustur", "susturmakaldır"],
    "Üyelik yaptırımları": ["at", "yasakla", "yasakkaldır"],
    "Moderasyon kayıtları": ["logara", "isimdeğiştir", "geçmiş", "sicil", "notekle", "cezalar"],
    "Kanal yönetimi": ["kilitle", "kilitaç", "yavaşmod", "temizle"],
    "Koruma ve acil durum": ["baskın", "filtre", "güvenlik", "korumaayar", "acildurum"],
    "Seviye ve kart": ["puanbilgi", "seviye", "kart"],
    "Sıralamalar": ["grafik", "sıralama", "enler", "istatistik", "yılözeti"],
    "Puan ve ödül ayarları": ["puanayar", "xpayar", "seviyeödül"],
    "Roller ve isim rengi": ["otorol", "rolbilgi", "roltanımla", "renk", "rol"],
    "Rol dağıtımı ve tag": ["rolyönet", "tag", "taglılar"],
    "Ses odaları": ["sesyönet", "odakur", "oda", "odadavet", "odapaneli"],
    "Üye sayacı": ["sayaç"],
    "Davetler": ["davetayar", "davetler"],
    "Doğum günleri": ["doğumgünü", "kutlama", "takvim"],
    "Çekiliş": ["çekiliş", "çekilişşart", "çekilişyönet"],
    "Destek kurulumu": ["destekkur", "destekayar"],
    "Destek talepleri": ["destek", "talep", "destekpuan", "destekraporu"],
    "Basri Coin": ["görev", "bakiye", "günlük", "çalış", "transfer", "zenginler"],
    "Tema mağazası": ["market", "satınal", "envanter"],
    "Casino": ["casino"],
}

GUIDE = {
    "profil": (
        "açıklama:Kahve ve oyun",
        "Kendi profilini aç. Açıklaman sunucudaki diğer üyelere görünür. Silmek için - yaz.",
    ),
    "log": (
        "rapor_saati:21",
        "Kurucu log hedeflerini, filtreleri ve bugünün istatistiklerini görür. Saat Türkiye saatidir. -1 raporu kapatır.",
    ),
    "logara": (
        "tür:Mesajlar",
        "Son 7 günü tara. Tarihi GG.AA.YYYY biçiminde yaz. Metin araması için kalıcı önbellek açık olmalı.",
    ),
    "ismim": (
        "",
        "İsim Değiştirme rolü gerekir. Sıfırlamak için boş gönder. Bekleme süresi yoktur.",
    ),
    "ismimkur": (
        "sembol:★",
        "Aynı adlı rol varsa onu kullanır, yoksa izinleri boş bir rol oluşturur. Kurucu rolü seçtiği üyelere elle verir.",
    ),
    "casino": (
        "oyun:zar tahmin:tek",
        "Zarda üç yüzün toplamı için tek veya çift seç. Yazı turada 1 TL yüzü yazı, ay yıldız tura. Rulette renk, sayı ya da aralık seç. Pokerde bir kez kart değiştir veya elini koru. Blackjack ve poker eline /casino ile dön. Sınırlar ekranından 1–168 saat mola al. Bahis girmezsen 5 Basri Coin kullanılır (1–100.000). Sonuçta bakiyeni gör, aynı seçimle tekrar oyna veya bahsi değiştir.",
    ),
    "topluluk": (
        "işlem:öneri metin:Oyun gecesi yapalım",
        "Yıldız ve katılım için mesaj kimliğini gir. Pano yalnızca bulunduğun kanalı gösterir. Kurucu pano-ayar ile ⭐ alan mesajları bir kanala taşır.",
    ),
    "webpanel": (
        "",
        "Kurucu HTTPS paneline Discord ile girebilir. Yerel erişim için SSH tünelini kullan. Tek kullanımlık kod iki dakika, işlem yapılmayan oturum 15 dakika geçerlidir. Kodu paylaşma.",
    ),
    "sesyönet": (
        "üye:@Deniz işlem:taşı kanal:Oyun sebep:Üye talebi",
        "Üye ve yetkili hedef kanalı görebilmeli ve bağlanabilmeli. Taşıma veya bağlantı kesme onay ister.",
    ),
    "isimdeğiştir": (
        "üye:@Deniz isim:Deniz sebep:Üye talebi",
        "Takma adı değiştirmeden önce hedefi doğrula. Botun Takma Adları Yönet izni gerekir.",
    ),
    "baskın": (
        "eşik:10 saniye:30 acil:False",
        "Önce sustur:0 ile dene. sustur:60 eşik aşıldığında ve sonraki 10 dakikada katılan, 7 günden yeni hesapları bir saat susturur. Acil durumdan çıkmak için /acildurum etkin:False kullan.",
    ),
    "komutayar": (
        "komut:casino işlem:ayarla kanal:#oyun",
        "Komutun mevcut izinlerini daraltır. Rol ve kanal birlikte seçilirse ikisi de gerekir. Sıfırla ile kaldır.",
    ),
    "görev": (
        "",
        "Her gün mesaj, ses, ekip, etkinlik ve Basri Coin görevlerinden üçü gelir. Ödülünü almak için aynı gün /görev yaz. Üçünü de bitirince ek ödül var. Haftalık sandık için beş görev veya galibiyet ve üç günlük ödül topla.",
    ),
    "grafik": (
        "gün:7 ölçüt:XP",
        "Son 7 veya 30 gün için kişisel ya da sunucu toplamlarını incele. Bugün henüz tamamlanmadı.",
    ),
    "hatırlat": (
        "işlem:kur dakika:30 mesaj:Etkinlik",
        "DM açık olmalı. Liste ile numarayı bul, iptal ile sil. Kurucu notlarım seçeneğiyle özel not kanalını kurabilir.",
    ),
    "otorol": ("rol:@Yeni", "Yalnızca Üye altında yetkisiz bir rol seç. Rol vermeden kapat."),
    "karşılama": (
        "kanal:#giriş dm:True",
        "Kanal vermeden merkezi aç. Mesaj ve kanal menüsünde Etkin seçimini kaldırarak kapat.",
    ),
    "yardım": (
        "",
        "Konu ve komut seç veya Ara ile örnek bul. Onaylı üyeler İsim rengi düğmesinden paleti açabilir.",
    ),
    "ping": ("", "Yanıt gecikiyorsa ilk kontrolü bununla yap."),
    "botbilgi": (
        "[düzenle] tür:Oynuyor metin:Valorant",
        "Tek sunucuda kurucu, tür ve metinle durumu hemen değiştirir. Profili düzenle ile ekranları ve açıklamayı yönetir.",
    ),
    "sunucubilgi": (
        "",
        "Üye sayısı botları da içerir.",
    ),
    "kullanıcıbilgi": (
        "üye:@Deniz",
        "Profilde Aktivite, Rozetler, Sezon ve Ekonomi sekmelerini kullan. /kart ile animasyonu aç.",
    ),
    "afk": ("sebep:Moladayım", "Döndüğünde /afk komutunu sebep girmeden çalıştır."),
    "oyuncuara": (
        "oyun:Valorant kişi:5",
        "rol ile rol panelindeki bir oyun rolünü haberdar et. Lider ilanı uzatır, takımları böler ve oda açar. Lider ayrılırsa sıradaki oyuncu lider olur. Kapanan ilandaki Aynı ekiple tekrar düğmesi bir gün çalışır.",
    ),
    "oylama": (
        "soru:Ne zaman oynayalım? birinci:20.00 ikinci:21.00 saat:24",
        "En fazla altı seçenek ekle. Süre 1–168 saat, varsayılan 1. Birden fazla oy için çoklu:True seç.",
    ),
    "etkinlik": (
        "başlık:Oyun gecesi dakika:60",
        "Katılacağım diyenler başlangıçtan 15 dakika önce kanalda etiketlenir. Discord Etkinlikler için botun Etkinlik Oluştur izni gerekir. haftalık:True yalnızca Discord etkinliğini tekrarlar. Yanıtları /topluluk işlem:katılım ile gör.",
    ),
    "turnuva": (
        "işlem:oluştur başlık:Hafta sonu kupası kontenjan:16",
        "Üyeler düğmeyle katılır, kaptan Kadro ile takımını seçer. Başlat kurayı çeker ve maç odalarını açar. Kazanan bildirir, rakip onaylar. Anlaşmazlıkta sonuç, yanlışta düzelt işlemini kullan. Ödülü yalnızca kurucu belirler.",
    ),
    "yayınbildir": (
        "işlem:ekle platform:youtube hesap:UC… kanal:#duyurular",
        "Beş dakikada bir denetlenir. YouTube için UC ile başlayan kanal kimliği gerekir. Twitch için bot.env içinde uygulama anahtarları olmalı.",
    ),
    "kayıt": (
        "",
        "Başvur düğmesiyle kuralları kabul et. Kullanıcı adı, yaş ve cinsiyet zorunlu. Oyunlar, doğum tarihi ve renk isteğe bağlı. Doğum günün onaydan sonra takvime eklenir. Renk ikinci sayfada seçilir, sonra /renk ile değişir.",
    ),
    "kayıtlar": (
        "",
        "Bekleyen başvuruyu açıp formu incele. Karar vermeden önce doğru üyeyi seçtiğini kontrol et. Üstlen, sesli teyit, not ve düzeltme isteği işlem geçmişine yazılır.",
    ),
    "onayla": ("üye:@Deniz", "Bekleyen form varsa başvuruyu /kayıtlar üzerinden değerlendir."),
    "kayıtraporu": (
        "üye:@Deniz",
        "Yetkililerin onay sayılarını karşılaştırmak için üyeyi boş bırak.",
    ),
    "kurulum": (
        "moderatör:@Moderatör üye:@Üye",
        "Rol sırasını yukarıdan aşağıya Bot > Moderatör > Kayıt yetkilisi > Üye > Kayıtsız olarak düzenle.",
    ),
    "ayarlar": (
        "kayıt_kanalı:#özel-log koruma:True",
        "Önce boş çalıştırarak ayarları gör. İşlem kayıtları için yalnızca yetkililerin okuyabildiği bir kanal seç.",
    ),
    "panel": (
        "",
        "Kurucu denetim:True ile rol, izin ve log hedeflerini kontrol edebilir. Görünüm ile günlük, haftalık, aylık raporları veya işlem geçmişini aç.",
    ),
    "kayıtkur": (
        "",
        "Parametresiz aç, rolleri ve kanal izinlerini incele. Yeni gelenlere Kayıtsız seçeneğini ayarla, Kur / Onar ile uygula ve paneli yayımla. Elle kurulum için /kurulum sonrası dört kanal ve iki rol seç.",
    ),
    "kayıtpaneli": (
        "yayımla:True",
        (
            "Önce /kayıtpaneli ile önizle. Örneği yalnızca yayıma hazır olduğunda kullan. Kayıtsız hesabıyla /kayıt "
            "akışını dene."
        ),
    ),
    "uyar": (
        "üye:@Deniz sebep:Tekrarlanan reklam",
        "Özel mesaj kapalı olabilir. Kurucu kademe tanımladıysa uyarı otomatik ceza getirebilir. Kaydı /sicil ile kontrol et.",
    ),
    "uyarısil": (
        "işlem:42",
        "Örnekteki sayıyı ilgili uyarının işlem numarasıyla değiştir. Üye kimliği kullanma.",
    ),
    "sustur": (
        "üye:@Deniz dakika:15 sebep:Sohbette taşkınlık",
        "Süre dakika cinsindendir. Devam eden işlemleri /cezalar ile kontrol et.",
    ),
    "susturmakaldır": (
        "üye:@Deniz sebep:İtiraz kabul edildi",
        "Erken kaldırma gerekçesini kayda geçir.",
    ),
    "at": (
        "üye:@Deniz sebep:Tekrarlanan kural ihlali",
        "Üye geçerli bir davetle geri dönebilir. İşlemden önce hedefi doğrula.",
    ),
    "yasakla": (
        "üye:@Deniz sebep:Israrlı spam",
        "Üyenin geri dönüşü için yasağın kaldırılması gerekir. Eski mesajlar kalır.",
    ),
    "yasakkaldır": (
        "üye_kimliği:123456789012345678 sebep:İtiraz kabul edildi",
        "Gerçek kullanıcı kimliğini gir. Yasağın kalkması üyeyi kendiliğinden sunucuya geri getirmez.",
    ),
    "geçmiş": (
        "üye_kimliği:123456789012345678",
        "Genel geçmiş için boş çalıştır. Ayrılmış birini ararken Discord kullanıcı kimliğini kullan.",
    ),
    "sicil": (
        "üye:@Deniz",
        "İçerik incelemesi için vaka ve karar alanlarını birlikte seç. İptal edilen kayıtlar tekrara sayılmaz.",
    ),
    "notekle": (
        "üye:@Deniz not:İtiraz incelendi",
        "Yalnızca gerekli bilgileri kaydet. Özel yazışmaları veya kişisel verileri ekleme.",
    ),
    "cezalar": (
        "",
        "Kurucu uyarı:3 dakika:60 ile susturma, uyarı:5 ceza:yasakla ile yasaklama kademesi tanımlar. geçerlilik:30 uyarıları 30 gün sonra saymaz. Tek bir üyenin geçmişi için /sicil kullan.",
    ),
    "kilitle": ("", "Hedef metin kanalında çalıştır. Özel rol izinleri olanlar hâlâ yazabilir."),
    "kilitaç": (
        "",
        "Kilitlediğin kanalda çalıştır. Ardından normal bir üyeyle yazma iznini kontrol et.",
    ),
    "yavaşmod": (
        "saniye:10",
        "Örnekte üyeler iki mesaj arasında 10 saniye bekler. Kapatmak için 0 gir.",
    ),
    "temizle": (
        "",
        "Metin kanalında veya ses ve sahne kanallarının sohbetinde kapsam seç, sayıyı incele ve iki kez onayla. Sabitlenmiş mesajlar korunur. Tekrar /temizle ile ilerlemeyi aç veya durdur.",
    ),
    "filtre": (
        "büyükharf:80 emoji:8 bağlantı:True",
        (
            "Parametresiz /filtre paneli açar. Yetişkin ve yasadışı siteleri engellemek için özel moderasyon kanalını bağla ve Kaldır seç. Görsel ve video taranmaz."
        ),
    ),
    "güvenlik": (
        "tür:kanal limit:3",
        "Botun denetim kaydını okuyabilmesi gerekir. 0 seçilen türün uyarısını kapatır. /korumaayar yetki_al açıksa kanal, rol, atma ve yasaklama için sınır yine 3 olur.",
    ),
    "korumaayar": (
        "etiket:5 hız:6 tekrar:3 acil:False",
        "Yalnızca yazdığın ayar değişir. Muaf rolü silmek için muaf_kaldır:True gönder. yetki_al:True yaparsan 60 saniyede üç silme, atma veya yasaklama yapan yetkilinin rolleri alınır ve sana karar düğmeleri gelir. Botun rolü yetkili rollerinin üstünde olmalı. Sınırları /güvenlik ile değiştir.",
    ),
    "acildurum": (
        "etkin:True",
        "Yeni başvurular ve özel oda açılışları da etkilenir. Durum düzelince /acildurum etkin:False kullan.",
    ),
    "puanbilgi": (
        "",
        "Özgün mesajlarda 45 saniyelik aralığı gözet. Seste en az iki aktif, sağırlaştırılmamış katılımcı gerekir.",
    ),
    "seviye": ("üye:@Deniz", "Kendi kartını görmek için üye seçmeden çalıştır."),
    "kart": (
        "tema:orman çerçeve:neon xp:#FFD580 çubuk:#99FFCC",
        "Tema değişince özel renklerin korunur. Tema rengine dönmek için o renge - yaz. Kutup, lav ve galaksi için önce /satınal kullan. Profil kartını /kullanıcıbilgi ile gör.",
    ),
    "sıralama": (
        "dönem:Hafta ölçüt:Ses süresi tarih:2026-12-18",
        "Haftalık XP varsayılandır. Çok sayfalı listede Sıram ile yerini bul. Tarihi YYYY-AA-GG biçiminde, istediğin dönem içinden seç.",
    ),
    "enler": ("dönem:Gün tarih:2026-12-18", "Tarih seçmeden günlük liderlere bakabilirsin."),
    "istatistik": (
        "üye:@Deniz dönem:Ay",
        "Üye seçmezsen sunucu liderleri gelir. Üye seçince hangi kanalda ne kadar kaldığını görürsün. Göremediğin kanallar listelenmez. Mesajların tamamı sayılır, XP kuralları uygulanmaz.",
    ),
    "yılözeti": ("yıl:2026", "Başka bir yıl için dört basamaklı yıl gir."),
    "puanayar": (
        "kanal:#sohbet etkin:True",
        "Puan kazanılmasını istemediğin kanallarda False seç.",
    ),
    "xpayar": (
        "puan:10 muaf:@Muaf kanal:#seviye mesaj:Tebrikler {üye}, seviye {seviye}!",
        "Yalnızca yazdığın ayar değişir, önceki XP korunur. kaldır:muaf veya kaldır:kanal o ayarı siler. Boş gönderirsen güncel ayarları görürsün.",
    ),
    "seviyeödül": (
        "rol:@Deneyimli ölçüt:seviye eşik:10",
        "Sezon için geçen ayın sırasını (1–3), boost için 1 seç. Kaldırmak için 0 gir.",
    ),
    "rolbilgi": ("rol:@Mavi", "Üyelere açmadan önce rolün yönetim izni taşımadığını kontrol et."),
    "roltanımla": (
        "rol:@Valorant etkin:True",
        "Kaldırmak için etkin:False kullan. Panel yayınlamak için yalnızca /roltanımla panel:True yaz.",
    ),
    "renk": (
        "",
        "İsim önizlemesini kontrol et, Uygula ile kaydet. Favorilerine renk ekleyebilirsin. Varsayılan ile renk tercihini kaldır. Daha üstteki renkli roller önceliklidir.",
    ),
    "rol": ("rol:@Valorant", "Aynı rolü tekrar seçerek bırakabilirsin."),
    "rolyönet": (
        "rol:@Mavi işlem:ver üye:@Deniz",
        "Tek kişide dene. Toplu dağıtımda onaydan önce rolü ve kişi sayısını doğrula.",
    ),
    "tag": (
        "metin:HB rol:@HB",
        "Kullanıcı adındaki metin eşleşir. Discord sunucu etiketi bu ayardan bağımsızdır.",
    ),
    "taglılar": ("sayfa:1", "Diğer üyeler için sayfa numarasını artır."),
    "odakur": ("kategori:Oyun Odaları", "Kurulan giriş kanalına katılarak özel odanı oluştur."),
    "oda": (
        "isim:Takım odası limit:5",
        "Ad ve kişi sınırı sonraki odanda da kullanılır. Sahipliği aktarırken devret alanından yeni sahibini seç.",
    ),
    "odadavet": ("üye:@Deniz", "Hedef üyenin kayıt onayını kontrol et."),
    "odapaneli": (
        "",
        "Oda adı, kişi sınırı, erişim ve davetli arkadaşların sonraki odanda da kullanılır. Bir arkadaşı listeden çıkarmak için Çıkar ve daveti kaldır menüsünü seç. Davet kilidi mevcut erişimleri kaldırmaz.",
    ),
    "sayaç": (
        "kanal:Aktif Üye tür:aktif-toplam",
        (
            "Mevcut ses kanalını seç. Örneğin 🟢 Aktif Üye: 12 görünür. Sayı çevrimiçi, boşta ve meşgul kişileri "
            "kapsar. Tüm botlar üyelerle aynı kurallara göre sayılır. Güncelleme yaklaşık 5 dakikada bir yapılır. Diğer türlerde yaklaşık 10 "
            "dakika bekle. Rol sayacı için rolü de seç. Otomatik adlandırmayı durdurmak için aynı kanalda kaldır seç."
        ),
    ),
    "davetayar": (
        "etkin:True hedef:5 ödül:@Davetçi",
        "Ödül rolü için sıfırdan büyük hedef gir. Davet takibi için botun sunucuyu yönetme iznini ve üye olaylarına erişimini kontrol et.",
    ),
    "davetler": (
        "",
        "Eşleşmeler tahminidir. Başka bir üyeyi sorgulamak yetkili erişimi gerektirir.",
    ),
    "doğumgünü": (
        "gün:14 ay:5",
        "14 Mayıs için yıl gerekmez. Sadece listeyi görmek için boş çalıştır.",
    ),
    "kutlama": (
        "kanal:#kutlama rol:@Bugün mesaj:İyi ki doğdun {üye}!",
        "Geçici rolü botun rolünün altında tut. Kanalı boş bırakmak kutlamayı kapatır.",
    ),
    "takvim": ("", "Bugünkü liste için /doğumgünü kullan."),
    "çekiliş": (
        "ödül:Oyun kodu dakika:60 kazanan:2 limit:0",
        "Bir saat sonra iki kazanan seçilir. 0 katılımcı sınırını kaldırır.",
    ),
    "çekilişşart": (
        "kimlik:123456789012345678 tag:HB gün:7",
        "Çekilişin açıldığı kanalda gerçek kimliği gir. Yazmadığın şartlar korunur. Sayıyı kaldırmak için 0, tag için - gir. Yeni şartlar sonraki katılımları etkiler.",
    ),
    "çekilişyönet": (
        "işlem:katılanlar kimlik:123456789012345678",
        (
            "Kimliği bulmak için işlem:liste seç. Yeniden seçim aynı kanalda 7 gün içinde yapılır. Önceki kazananlar "
            "dışarıda kalır."
        ),
    ),
    "destekkur": (
        "saat:48 kategoriler:Teknik destek,Öneri",
        (
            "Paneli hedef metin kanalında kur. 1–20 kategoriyi virgülle ayır. Varsayılan süre 48 saattir. Süre dolunca "
            "mesajlar da silinir."
        ),
    ),
    "destekayar": (
        "dakika:15 kategori:Teknik destek rol:@Teknik",
        "Dakika üstlenme süresidir. 0 süre sınırını kaldırır. Kanal ömrü için /destekkur kullan. Kategoriye ek yetkili için paneldeki adı aynen yaz, rolü Üye rolünün üstüne taşı.",
    ),
    "destek": (
        "konu:Teknik destek",
        "Paneldeki kategori adını kullan. Açık talebin varsa önce o kanala dön.",
    ),
    "talep": (
        "işlem:kapat",
        "Kapatmayı onaylarsan kanal ve mesajları silinir. Destek logu ayarlıysa dökümü yetkili loguna eklenir ve üyeye özel mesajla puan düğmeleri gider. Talep sahibi kapatabilir. Diğer işlemler yetkililere ayrılmıştır.",
    ),
    "destekpuan": (
        "puan:5",
        "Talep kapanınca gelen özel mesajdaki yıldızları da kullanabilirsin. Her talep bir kez puanlanır.",
    ),
    "destekraporu": (
        "",
        "Ortalama ilk yanıt süresini, puanı ve kapanan talep sayısını birlikte değerlendir.",
    ),
    "bakiye": (
        "",
        "Yatır ve Çek ile bankanı yönet. Hesap hareketleri son 10 işlemi gösterir.",
    ),
    "günlük": (
        "",
        "Son ödülünden 24 saat sonra tekrar alabilirsin. Kalan süreyi saat, dakika ve saniye olarak görmek için /günlük yaz.",
    ),
    "çalış": ("", "Günlük ödülden ayrıdır. Kalan süreyi görmek için /çalış yaz."),
    "transfer": ("üye:@Deniz miktar:25", "Göndermeden önce alıcıyı ve miktarı doğrula."),
    "zenginler": (
        "",
        "Toplam varlık bankayı da içerir. dönem ile son 7 veya 30 günün brüt kazancını gör. Kendi bakiyen için /bakiye kullan.",
    ),
    "market": (
        "",
        "Hazır temaların yanında sunucuya özel roller, renkler ve unvanlar bulunur. Menüden seçip al. Kurucu ürünleri web panelindeki Sunucu sistemleri sayfasından ekler.",
    ),
    "satınal": (
        "tema:kutup",
        "Ürün adını yazarken önerilerden seç. Tema ve unvanı alıcı ile hediye edebilirsin. Süreli rolü tekrar alırsan süresi uzar. Temayı /envanter ile etkinleştir.",
    ),
    "envanter": ("", "Tema ve sandık unvanını menüden seç. Son on hareketini incele."),
}
