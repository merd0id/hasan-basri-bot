"use strict";
// shortcuts:start
const aliases = {"yardım": ["y"], "ping": [], "botbilgi": [], "sunucubilgi": [], "profil": ["p"], "kullanıcıbilgi": ["bilgi", "i"], "seviye": ["level"], "sıralama": ["top"], "yılözeti": [], "puanbilgi": [], "grafik": [], "istatistik": [], "renk": ["r"], "bakiye": ["b"], "günlük": ["daily"], "zenginler": [], "market": [], "envanter": [], "görev": [], "casino": ["c"], "davetler": [], "takvim": [], "afk": [], "çalış": [], "vakit": [], "takviye": []};
// catalog:start
const guide = [
  [
    "yardım",
    "İlk adımlar",
    "Yetkine uygun komutları ve kullanım örneklerini gösterir.",
    "",
    "Konu ve komut seç veya Ara ile örnek bul. Komut kanalı ve orada yazacağın ön ekler en üstte görünür. Kısayollar düğmesi bu komutları listeler. Onaylı üyeler İsim rengi düğmesinden paleti açabilir.",
    []
  ],
  [
    "ping",
    "İlk adımlar",
    "Discord bağlantısının gecikmesini gösterir.",
    "",
    "Yanıt gecikiyorsa ilk kontrolü bununla yap.",
    []
  ],
  [
    "botbilgi",
    "İlk adımlar",
    "Sürümü ve çalışma süresini gösterir.",
    "[düzenle] tür:Oynuyor metin:Valorant",
    "Tek sunucuda kurucu, tür ve metinle durumu hemen değiştirir. Profili düzenle ile ekranları ve açıklamayı yönetir.",
    [
      [
        "🔘 düzenle • İsteğe bağlı",
        "Sunucu sahibi için bot profili düzenleyicisini açar.",
        "Evet (True) veya hayır (False)"
      ],
      [
        "📋 tür • İsteğe bağlı",
        "Botun etkinlik türü. Metinle birlikte kullan.",
        "Özel durum, Oynuyor, Dinliyor, İzliyor, Yarışıyor"
      ],
      [
        "✏️ metin • İsteğe bağlı",
        "Botun durumunda hemen gösterilecek metin.",
        "Metin • 1–128 karakter"
      ]
    ]
  ],
  [
    "sunucubilgi",
    "İlk adımlar",
    "Üye, kanal ve rol sayısını, sunucunun kuruluş tarihini gösterir.",
    "",
    "Üye sayısı botları da içerir.",
    []
  ],
  [
    "kullanıcıbilgi",
    "İlk adımlar",
    "Profil kartını, avatarı ve sunucudaki ilerlemeyi gösterir.",
    "üye:@Deniz",
    "Profilde Aktivite, Rozetler, Sezon ve Ekonomi sekmelerini kullan. /kart ile animasyonu aç.",
    [
      [
        "👤 üye • İsteğe bağlı",
        "Boş bırakırsan kendi profilin açılır",
        "Üye"
      ]
    ]
  ],
  [
    "profil",
    "İlk adımlar",
    "Kendi profilini aç veya sunucudaki profil açıklamanı değiştir.",
    "açıklama:Kahve ve oyun",
    "Kendi profilini aç. Açıklaman sunucudaki diğer üyelere görünür. Silmek için - yaz.",
    [
      [
        "✏️ açıklama • İsteğe bağlı",
        "Herkese görünen kısa açıklama. Temizlemek için - gir.",
        "Metin • 1–120 karakter"
      ],
      [
        "📋 zemin • İsteğe bağlı",
        "Profil kartının arka plan desenini seç.",
        "Halkalar, Dalgalar, Izgara"
      ],
      [
        "📋 tercih • İsteğe bağlı",
        "Oyun veya yayın bildirimi rolü seç.",
        "Yayın Bildirimi, Valorant, CS2, Minecraft, GTA V, FiveM, Rust, PUBG, PUBG Mobile, League of Legends, Fortnite, Dota 2, Apex Legends, Path of Exile 2, World of Warcraft, EA Sports FC, Rocket League, Roblox, Overwatch 2, Call of Duty, Teamfight Tactics"
      ],
      [
        "🔘 kaldır • İsteğe bağlı",
        "Seçtiğin tercihi kaldır.",
        "Evet (True) veya hayır (False)"
      ],
      [
        "✏️ sosyal • İsteğe bağlı",
        "Twitch, YouTube veya Kick profil bağlantısı. Silmek için - gir.",
        "Metin"
      ],
      [
        "📋 yayıncı • İsteğe bağlı",
        "Yayıncı başvurusu, kart önizlemesi ve başvuru durumu.",
        "Başvur, Kartım, Geri çek"
      ],
      [
        "📋 bilgi • İsteğe bağlı",
        "Yaş, cinsiyet ve oyunlarını düzenle veya sil. Yalnızca sunucu sahibi görür.",
        "Düzenle, Sil"
      ]
    ]
  ],
  [
    "ismim",
    "İlk adımlar",
    "Kendi takma adını değiştir veya sıfırla. İsim Değiştirme rolü gerekir.",
    "",
    "İsim Değiştirme rolü gerekir. Sıfırlamak için boş gönder. Bekleme süresi yoktur.",
    []
  ],
  [
    "uyarılarım",
    "İlk adımlar",
    "Aldığın uyarıları gösterir, itiraz etmeni kolaylaştırır.",
    "",
    "Listeyi yalnızca sen görürsün. Haksız bulduğun uyarıyı menüden seçersen itiraz talebi açılır. Menü, destek paneli kurulu ve Ceza itirazı konusu açıksa görünür.",
    []
  ],
  [
    "topluluk",
    "Sohbet ve etkinlik",
    "Öneri sun, kanalın yıldızlı mesajlarını gör veya panoyu ayarla.",
    "işlem:öneri metin:Oyun gecesi yapalım",
    "Yıldız vermek için mesaja sağ tıkla, telefonda basılı tut, ardından Uygulamalar menüsünü aç. Pano yalnızca bulunduğun kanalı gösterir. Kurucu pano-ayar ile ⭐ alan mesajları bir kanala taşır.",
    [
      [
        "📋 işlem • Zorunlu",
        "Topluluk işlemi",
        "öneri, pano, pano-ayar"
      ],
      [
        "✏️ metin • İsteğe bağlı",
        "Önerinin içeriği",
        "Metin • 3–900 karakter"
      ],
      [
        "#️⃣ kanal • İsteğe bağlı",
        "Kurucu: ⭐ alan mesajların taşınacağı pano. Boş bırakırsan kapanır.",
        "Kanal"
      ],
      [
        "🔢 eşik • İsteğe bağlı",
        "Kurucu: panoya girmek için gereken ⭐ sayısı",
        "Tam sayı • 1–50"
      ]
    ]
  ],
  [
    "hatırlat",
    "Sohbet ve etkinlik",
    "Özel mesajla hatırlatıcı kur, listele veya iptal et.",
    "işlem:kur zaman:yarın 20:00 mesaj:Etkinlik",
    "Zamana 30 dakika, 2 saat, cuma 19:30 veya 25.12 18:00 da yazabilirsin. Saatler Türkiye saatidir, en geç 30 gün sonrası seçilir. tekrar ile her gün veya her hafta yinele. Gelen mesajdaki düğme 10 dakika erteler. DM açık olmalı. İptal için numara alanındaki listeden seç. Kurucu notlarım seçeneğiyle özel not kanalını kurabilir.",
    [
      [
        "📋 işlem • Zorunlu",
        "Yapılacak işlem",
        "kur, liste, iptal, notlarım"
      ],
      [
        "✏️ zaman • İsteğe bağlı",
        "Örneğin 30 dakika, 2 saat, yarın 20:00 veya cuma 19:30",
        "Metin • 1–40 karakter"
      ],
      [
        "✏️ mesaj • İsteğe bağlı",
        "Özel mesajla gönderilecek metin",
        "Metin • 1–240 karakter"
      ],
      [
        "🔢 numara • İsteğe bağlı",
        "Listeden hatırlatıcı numarası",
        "Tam sayı • 1–9007199254740991"
      ],
      [
        "📋 tekrar • İsteğe bağlı",
        "Her gün veya her hafta aynı saatte yinele",
        "her gün, her hafta"
      ]
    ]
  ],
  [
    "afk",
    "Sohbet ve etkinlik",
    "Uzakta durumunu aç. Boş gönderirsen veya yazınca kalkar.",
    "sebep:Moladayım",
    "Seni etiketleyen kişi durumunu görür. Bir dakika sonra mesaj yazınca kendiliğinden kalkar, sebep girmeden çalıştırınca hemen kalkar.",
    [
      [
        "✏️ sebep • İsteğe bağlı",
        "Seni etiketleyenlere gösterilecek durum",
        "Metin • 1–100 karakter"
      ]
    ]
  ],
  [
    "oyuncuara",
    "Sohbet ve etkinlik",
    "Katılım düğmeli ekip ilanı aç. İstersen ileri bir saat seç.",
    "oyun:Valorant kişi:5 zaman:bugün 21:00",
    "zaman yazmazsan ilan 30 dakika açık kalır, yazarsan kadro o saatte etiketlenir. rol ile rol panelindeki bir oyun rolünü haberdar et. Lider ilanı uzatır, takımları böler ve oda açar. Lider ayrılırsa sıradaki oyuncu lider olur. Kapanan ilandaki Aynı ekiple tekrar düğmesi bir gün çalışır.",
    [
      [
        "✏️ oyun • Zorunlu",
        "Oyun adı",
        "Metin • 1–60 karakter"
      ],
      [
        "🔢 kişi • Zorunlu",
        "Sen dahil toplam oyuncu sayısı",
        "Tam sayı • 2–25"
      ],
      [
        "✏️ mod • İsteğe bağlı",
        "Oyun modu, lig veya tercih edilen rütbe",
        "Metin • 1–60 karakter"
      ],
      [
        "🏷️ rol • İsteğe bağlı",
        "Rol panelindeki bir rolü veya profilde seçtiğin aynı oyunun rolünü kullan.",
        "Rol"
      ],
      [
        "✏️ zaman • İsteğe bağlı",
        "İleri bir saat için bugün 21:00 veya yarın 20:00 gibi yaz. En fazla 7 gün.",
        "Metin • 1–40 karakter"
      ]
    ]
  ],
  [
    "oylama",
    "Sohbet ve etkinlik",
    "İki ile altı seçenekli, süreli bir oylama başlatır.",
    "soru:Ne zaman oynayalım? birinci:20.00 ikinci:21.00 saat:24",
    "En fazla altı seçenek ekle. Süre 1–168 saat, varsayılan 1. Birden fazla oy için çoklu:True seç. Bitince sonuç kartı oylamaya yanıt olarak gelir.",
    [
      [
        "✏️ soru • Zorunlu",
        "Oylama konusu",
        "Metin • 1–150 karakter"
      ],
      [
        "✏️ birinci • Zorunlu",
        "İlk seçenek",
        "Metin • 1–55 karakter"
      ],
      [
        "✏️ ikinci • Zorunlu",
        "İkinci seçenek",
        "Metin • 1–55 karakter"
      ],
      [
        "✏️ üçüncü • İsteğe bağlı",
        "Üçüncü seçenek",
        "Metin • 1–55 karakter"
      ],
      [
        "✏️ dördüncü • İsteğe bağlı",
        "Dördüncü seçenek",
        "Metin • 1–55 karakter"
      ],
      [
        "✏️ beşinci • İsteğe bağlı",
        "Beşinci seçenek",
        "Metin • 1–55 karakter"
      ],
      [
        "✏️ altıncı • İsteğe bağlı",
        "Altıncı seçenek",
        "Metin • 1–55 karakter"
      ],
      [
        "🔢 saat • İsteğe bağlı",
        "Oylamanın açık kalacağı süre",
        "Tam sayı • 1–168"
      ],
      [
        "🔘 çoklu • İsteğe bağlı",
        "Üyeler birden fazla seçeneğe oy verebilsin",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "etkinlik",
    "Sohbet ve etkinlik",
    "Yetkili, tarihli bir etkinlik duyurur ve Discord Etkinlikler’e ekler.",
    "başlık:Oyun gecesi zaman:cuma 21:00",
    "Zamana 2 saat, yarın 20:00 veya 25.12 18:00 da yazabilirsin. Katılacağım diyenler başlangıçtan 15 dakika önce kanalda etiketlenir. Discord Etkinlikler için botun Etkinlik Oluştur izni gerekir. haftalık:True yalnızca Discord etkinliğini tekrarlar. Yanıtları görmek için duyuruya sağ tıkla ve Uygulamalar → Etkinlik yanıtları seç.",
    [
      [
        "✏️ başlık • Zorunlu",
        "Etkinlik adı",
        "Metin • 1–80 karakter"
      ],
      [
        "✏️ zaman • Zorunlu",
        "2 saat, yarın 20:00, cuma 21:30 veya 25.12 18:00 gibi yaz",
        "Metin • 1–40 karakter"
      ],
      [
        "✏️ açıklama • İsteğe bağlı",
        "Etkinlik ayrıntıları",
        "Metin • 1–900 karakter"
      ],
      [
        "✏️ süre • İsteğe bağlı",
        "Etkinliğin uzunluğu. 90 dakika veya 2 saat gibi yaz, en fazla 1 gün.",
        "Metin • 1–40 karakter"
      ],
      [
        "#️⃣ ses • İsteğe bağlı",
        "Etkinliğin yapılacağı ses kanalı",
        "Kanal"
      ],
      [
        "🔘 haftalık • İsteğe bağlı",
        "Discord Etkinlikler’de her hafta aynı gün ve saatte tekrarla",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "turnuva",
    "Sohbet ve etkinlik",
    "Kayıtlı, eşleşme tablolu ve ödüllü bir turnuva yönetir.",
    "işlem:oluştur başlık:Hafta sonu kupası kontenjan:16",
    "Üyeler düğmeyle katılır, kaptan Kadro ile takımını seçer. Başlat kurayı çeker ve maç odalarını açar. Kazanan bildirir, rakip onaylar. Anlaşmazlıkta sonuç, yanlışta düzelt işlemini kullan. Ödülü yalnızca kurucu belirler.",
    [
      [
        "📋 işlem • Zorunlu",
        "Yapılacak işlem",
        "oluştur, başlat, sonuç, düzelt, tablo, iptal"
      ],
      [
        "✏️ başlık • İsteğe bağlı",
        "Yeni turnuvanın adı",
        "Metin • 2–80 karakter"
      ],
      [
        "🔘 takım • İsteğe bağlı",
        "Katılımcılar takım adıyla kaydolsun",
        "Evet (True) veya hayır (False)"
      ],
      [
        "🔢 kontenjan • İsteğe bağlı",
        "En fazla katılımcı veya takım",
        "Tam sayı • 2–32"
      ],
      [
        "🔢 ödül • İsteğe bağlı",
        "Şampiyona verilecek Basri Coin. Yalnızca kurucu belirler.",
        "Tam sayı • 0–100000"
      ],
      [
        "👤 kazanan • İsteğe bağlı",
        "Maçı kazanan oyuncu veya takım kaptanı",
        "Üye"
      ],
      [
        "🔘 üçüncülük • İsteğe bağlı",
        "Yarı finalde elenenler üçüncülük maçı oynasın",
        "Evet (True) veya hayır (False)"
      ],
      [
        "🔘 oda • İsteğe bağlı",
        "Her maç için özel başlık aç. Kapalıysa maçlar bu kanalda duyurulur.",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "yayınbildir",
    "Sohbet ve etkinlik",
    "Twitch ve Kick yayınlarını, YouTube videolarını kanala duyurur.",
    "işlem:ekle platform:youtube hesap:UC… kanal:#duyurular",
    "Beş dakikada bir denetlenir. YouTube için UC ile başlayan kanal kimliği gerekir. Twitch için bot.env içinde uygulama anahtarları olmalı.",
    [
      [
        "📋 işlem • Zorunlu",
        "Takip ekle, kaldır veya listele",
        "ekle, kaldır, liste"
      ],
      [
        "📋 platform • İsteğe bağlı",
        "Yayının bulunduğu platform",
        "twitch, youtube, kick"
      ],
      [
        "✏️ hesap • İsteğe bağlı",
        "Twitch adı veya YouTube kanal kimliği (UC…)",
        "Metin • 3–120 karakter"
      ],
      [
        "#️⃣ kanal • İsteğe bağlı",
        "Duyuruların gönderileceği kanal",
        "Kanal"
      ],
      [
        "🏷️ rol • İsteğe bağlı",
        "Duyuruda etiketlenecek rol",
        "Rol"
      ]
    ]
  ],
  [
    "kayıt",
    "Üyelik başvuruları",
    "Üyeliğe başvur veya başvuru durumunu takip et.",
    "",
    "Başvur düğmesiyle kuralları kabul et. Kullanıcı adı, yaş ve cinsiyet zorunlu. Oyunlar, doğum tarihi ve renk isteğe bağlı. Doğum günün onaydan sonra takvime eklenir. Renk ikinci sayfada seçilir, sonra /renk ile değişir.",
    []
  ],
  [
    "kayıtlar",
    "Üyelik başvuruları",
    "Yetkili kayıt masasını aç ve bekleyen başvuruları incele.",
    "",
    "Bekleyen başvuruyu açıp formu incele. Karar vermeden önce doğru üyeyi seçtiğini kontrol et. Üstlen, sesli teyit, not ve düzeltme isteği işlem geçmişine yazılır.",
    []
  ],
  [
    "onayla",
    "Üyelik başvuruları",
    "Üyeyi formsuz, elle kaydeder. Üye rolünü verir, istersen takma adını ayarlar.",
    "üye:@Deniz isim:Deniz yaş:24 not:Form açılmadı",
    "Formu dolduramayan üyeyi buradan kaydet. İsim yazarsan takma adı sunucu biçimine göre ayarlanır. Yazdığın not logda görünür. Bekleyen form varsa başvuruyu /kayıtlar üzerinden değerlendir.",
    [
      [
        "👤 üye • Zorunlu",
        "Kaydedilecek üye",
        "Üye"
      ],
      [
        "✏️ isim • İsteğe bağlı",
        "Takma ada yazılacak isim. Boş bırakırsan takma ad değişmez.",
        "Metin • 2–32 karakter"
      ],
      [
        "🔢 yaş • İsteğe bağlı",
        "Takma ada yazılacak yaş",
        "Tam sayı • 1–120"
      ],
      [
        "✏️ not • İsteğe bağlı",
        "Elle kaydın nedeni. Logda görünür, üyeye gönderilmez.",
        "Metin • 1–180 karakter"
      ]
    ]
  ],
  [
    "üyekartı",
    "Üyelik başvuruları",
    "Üyenin isim, yaş, cinsiyet, doğum günü, oyun ve rengini elle düzenle.",
    "üye:@Deniz",
    "Düzenle ile isim, yaş, cinsiyet, doğum günü ve oyunları, menüden rengi değiştir. Kayıtsız üye kart kaydedilince üye olur, sunucudan çıkıp girmesi gerekmez. Panelde Üyeler → Kartı boş süzgeci eksikleri listeler.",
    [
      [
        "👤 üye • Zorunlu",
        "Kartı düzenlenecek üye. Kayıtsızsa kaydı da yapılır.",
        "Üye"
      ]
    ]
  ],
  [
    "kayıtraporu",
    "Üyelik başvuruları",
    "Onaylanan kayıtları yetkiliye göre sıralar veya üye geçmişini gösterir.",
    "üye:@Deniz",
    "Yetkililerin onay sayılarını karşılaştırmak için üyeyi boş bırak.",
    [
      [
        "👤 üye • İsteğe bağlı",
        "İşlem yapılacak sunucu üyesi",
        "Üye"
      ]
    ]
  ],
  [
    "log",
    "Sunucu ayarları",
    "Log merkezini aç, kalıcı önbelleği ve günlük rapor saatini ayarla.",
    "rapor_saati:21",
    "Kurucu log hedeflerini, filtreleri ve bugünün istatistiklerini görür. Saat Türkiye saatidir. -1 raporu kapatır.",
    [
      [
        "🔘 önbellek • İsteğe bağlı",
        "İzinli metinleri en çok 7 gün, medya eklerini 24 saat tut. Kapatmak önbelleği siler.",
        "Evet (True) veya hayır (False)"
      ],
      [
        "🔢 rapor_saati • İsteğe bağlı",
        "Dünün özetini bot loguna gönder. Türkiye saati 0–23, kapatmak için -1.",
        "Tam sayı • -1–23"
      ]
    ]
  ],
  [
    "webpanel",
    "Sunucu ayarları",
    "Yönetim paneli bağlantısını veya yerel giriş kodunu gösterir.",
    "",
    "Kurucu HTTPS paneline Discord ile girebilir. Yerel erişim için SSH tünelini kullan. Tek kullanımlık kod iki dakika, işlem yapılmayan oturum 15 dakika geçerlidir. Kodu paylaşma.",
    [
      [
        "🔘 yerel • İsteğe bağlı",
        "SSH tüneli için yerel giriş kodu oluştur",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "komutayar",
    "Sunucu ayarları",
    "Slash komutuna ek rol veya kanal sınırı koy. Kurucu muaftır.",
    "komut:casino işlem:ayarla kanal:#oyun",
    "Komutun mevcut izinlerini daraltır. Rol ve kanal birlikte seçilirse ikisi de gerekir. Sıfırla ile kaldır.",
    [
      [
        "✏️ komut • Zorunlu",
        "Komut adı",
        "Metin • 1–40 karakter"
      ],
      [
        "📋 işlem • Zorunlu",
        "Göster, değiştir veya kaldır",
        "göster, ayarla, sıfırla"
      ],
      [
        "🏷️ rol • İsteğe bağlı",
        "Gerekli ek rol",
        "Rol"
      ],
      [
        "#️⃣ kanal • İsteğe bağlı",
        "İzin verilen metin, ses veya sahne kanalı",
        "Kanal"
      ]
    ]
  ],
  [
    "kurulum",
    "Sunucu ayarları",
    "Sunucu sahibi moderatör ve onaylı üye rollerini belirler.",
    "moderatör:@Moderatör üye:@Üye",
    "Rol sırasını yukarıdan aşağıya Bot > Moderatör > Kayıt yetkilisi > Üye > Kayıtsız olarak düzenle.",
    [
      [
        "🏷️ moderatör • Zorunlu",
        "Moderasyon komutlarını kullanacak rol",
        "Rol"
      ],
      [
        "🏷️ üye • Zorunlu",
        "Onaylanan kişilere verilecek rol",
        "Rol"
      ]
    ]
  ],
  [
    "ayarlar",
    "Sunucu ayarları",
    "Sunucu sahibi bot ayarlarını görüntüler veya değiştirir.",
    "kayıt_kanalı:#özel-log koruma:True",
    "Önce boş çalıştırarak ayarları gör. İşlem kayıtları için yalnızca yetkililerin okuyabildiği bir kanal seç.",
    [
      [
        "#️⃣ kayıt_kanalı • İsteğe bağlı",
        "Özel hedefi olmayan olaylar için ortak kanal",
        "Kanal"
      ],
      [
        "🔘 koruma • İsteğe bağlı",
        "Spam ve reklam mesajlarını otomatik sil",
        "Evet (True) veya hayır (False)"
      ],
      [
        "#️⃣ oda_girişi • İsteğe bağlı",
        "Özel oda oluşturmak için girilecek ses kanalı",
        "Kanal"
      ],
      [
        "🔘 kayıt_kapat • İsteğe bağlı",
        "Tüm kayıt hedeflerini kaldır",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "panel",
    "Sunucu ayarları",
    "Sunucu sahibi sistemleri ve ek özellikleri yönetir.",
    "",
    "Kurucu denetim:True ile rol, izin ve log hedeflerini kontrol edebilir. Görünüm ile günlük, haftalık, aylık raporları, işlem geçmişini veya komut kullanımını aç.",
    [
      [
        "🔘 denetim • İsteğe bağlı",
        "Rol sırasını, izinleri ve log hedeflerini denetle",
        "Evet (True) veya hayır (False)"
      ],
      [
        "📋 özet • İsteğe bağlı",
        "Kurucuya saat 09.00 TSİ özel rapor gönder. Haftalık rapor pazartesi gelir.",
        "Günlük, Haftalık, Kapalı"
      ],
      [
        "📋 görünüm • İsteğe bağlı",
        "Etkinlik raporu veya son ayar değişiklikleri",
        "Günlük, Haftalık, Aylık, İşlem geçmişi, Komut kullanımı"
      ]
    ]
  ],
  [
    "ismimkur",
    "Sunucu ayarları",
    "İsim Değiştirme rolünü oluştur veya mevcut rolü kullan. Rolü üyelere elle ver.",
    "sembol:★",
    "Aynı adlı rol varsa onu kullanır, yoksa izinleri boş bir rol oluşturur. Kurucu rolü seçtiği üyelere elle verir.",
    [
      [
        "✏️ sembol • İsteğe bağlı",
        "Varsa korunacak mevcut isim ön eki. Boş bırakırsan baştaki simgeler korunur.",
        "Metin • 1–16 karakter"
      ]
    ]
  ],
  [
    "karşılama",
    "Kayıt kurulumu",
    "Karşılama ve Veda Merkezi’ni aç veya katılım kanalını ayarla.",
    "kanal:#giriş dm:True",
    "Kanal vermeden merkezi aç. Yazmadığın mesaj ve DM ayarı korunur. Mesaj ve kanal menüsünde Etkin seçimini kaldırarak kapat.",
    [
      [
        "#️⃣ kanal • İsteğe bağlı",
        "Üyelerin göreceği giriş kanalı",
        "Kanal"
      ],
      [
        "✏️ mesaj • İsteğe bağlı",
        "Şablon • {üye} ve {sunucu}",
        "Metin • 1–300 karakter"
      ],
      [
        "🔘 dm • İsteğe bağlı",
        "Ayrıca özel mesaj gönder",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "kayıtkur",
    "Kayıt kurulumu",
    "Kayıt sihirbazını açar veya seçilen kanal ve rolleri elle bağlar.",
    "",
    "Parametresiz aç, rolleri ve kanal izinlerini incele. Yeni gelenlere Kayıtsız seçeneğini ayarla, Kur / Onar ile uygula ve paneli yayımla. Elle kurulum için /kurulum sonrası dört kanal ve iki rol seç.",
    [
      [
        "#️⃣ başvuru • İsteğe bağlı",
        "Panelin görüneceği kanal",
        "Kanal"
      ],
      [
        "#️⃣ inceleme • İsteğe bağlı",
        "Yetkililere özel başvuru kanalı",
        "Kanal"
      ],
      [
        "#️⃣ sonuç • İsteğe bağlı",
        "Yetkililere özel sonuçlar",
        "Kanal"
      ],
      [
        "#️⃣ kurallar • İsteğe bağlı",
        "Sunucu kuralları",
        "Kanal"
      ],
      [
        "🏷️ yetkili • İsteğe bağlı",
        "Moderatör altında kayıt yetkilisi",
        "Rol"
      ],
      [
        "🏷️ kayıtsız • İsteğe bağlı",
        "Üye rolünün altında geçici rol",
        "Rol"
      ],
      [
        "✏️ karşılama • İsteğe bağlı",
        "Kayıt paneli giriş metni",
        "Metin • 1–500 karakter"
      ]
    ]
  ],
  [
    "kayıtpaneli",
    "Kayıt kurulumu",
    "Kurucu, kayıt panelini önizler veya kayıt kanalında yayımlar.",
    "yayımla:True",
    "Önce /kayıtpaneli ile önizle. Örneği yalnızca yayıma hazır olduğunda kullan. Kayıtsız hesabıyla /kayıt akışını dene.",
    [
      [
        "🔘 yayımla • İsteğe bağlı",
        "Mevcut paneli güncelle veya silindiyse tekrar oluştur.",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "uyar",
    "Uyarı ve kısıtlama",
    "Uyarıyı kaydeder ve üyeye özel mesaj göndermeyi dener.",
    "üye:@Deniz sebep:Tekrarlanan reklam",
    "Sebep alanı sunucuda sık yazılanları önerir. Özel mesaj kapalı olabilir. Kurucu kademe tanımladıysa uyarı otomatik ceza getirebilir. Kaydı /sicil ile kontrol et.",
    [
      [
        "👤 üye • Zorunlu",
        "Uyarılacak üye",
        "Üye"
      ],
      [
        "✏️ sebep • Zorunlu",
        "İşlemin gerekçesi (en fazla 180 karakter)",
        "Metin • 1–180 karakter"
      ]
    ]
  ],
  [
    "uyarısil",
    "Uyarı ve kısıtlama",
    "Kurucu veya yönetici bir uyarıyı geçmişi koruyarak iptal eder.",
    "işlem:42",
    "Örnekteki sayıyı ilgili uyarının işlem numarasıyla değiştir. Üye kimliği kullanma.",
    [
      [
        "🔢 işlem • Zorunlu",
        "Uyarının işlem numarası",
        "Tam sayı • en az 1"
      ]
    ]
  ],
  [
    "sustur",
    "Uyarı ve kısıtlama",
    "Üyeyi kısıtlar. Doğrulanmış tekrarlı içerik ihlalinde 7 gün seçilebilir.",
    "üye:@Deniz süre:2 saat sebep:Sohbette taşkınlık",
    "Moderatör en fazla 1 gün, yönetici ve kurucu 7 gün verebilir. 30 dakika veya 2 saat gibi yaz, yalnızca sayı dakika sayılır. Üyeye bitiş zamanı özel mesajla gider. Devam eden işlemleri /cezalar ile kontrol et.",
    [
      [
        "👤 üye • Zorunlu",
        "İletişimi kısıtlanacak üye",
        "Üye"
      ],
      [
        "✏️ süre • Zorunlu",
        "30 dakika, 2 saat veya 1 gün gibi yaz. Yalnızca sayı dakika sayılır.",
        "Metin • 1–40 karakter"
      ],
      [
        "✏️ sebep • Zorunlu",
        "İşlemin gerekçesi (en fazla 180 karakter)",
        "Metin • 1–180 karakter"
      ],
      [
        "🔘 karantina • İsteğe bağlı",
        "Kurucu, izinleri boş Karantina rolünü kısıtlama boyunca ekler.",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "susturmakaldır",
    "Uyarı ve kısıtlama",
    "Üyenin iletişim kısıtlamasını kaldırır.",
    "üye:@Deniz sebep:İtiraz kabul edildi",
    "Erken kaldırma gerekçesini kayda geçir.",
    [
      [
        "👤 üye • Zorunlu",
        "Kısıtlaması kaldırılacak üye",
        "Üye"
      ],
      [
        "✏️ sebep • Zorunlu",
        "İşlemin gerekçesi",
        "Metin • 1–180 karakter"
      ]
    ]
  ],
  [
    "at",
    "Üyelik yaptırımları",
    "Üyeyi sunucudan çıkarır.",
    "üye:@Deniz sebep:Tekrarlanan kural ihlali",
    "Üye geçerli bir davetle geri dönebilir. İşlemden önce hedefi doğrula.",
    [
      [
        "👤 üye • Zorunlu",
        "Sunucudan çıkarılacak üye",
        "Üye"
      ],
      [
        "✏️ sebep • Zorunlu",
        "İşlemin gerekçesi (en fazla 180 karakter)",
        "Metin • 1–180 karakter"
      ]
    ]
  ],
  [
    "yasakla",
    "Üyelik yaptırımları",
    "Üyeyi süreli veya süresiz yasaklar. İstersen mesajlarını siler.",
    "üye:@Deniz sebep:Israrlı spam süre:1 hafta",
    "süre yazarsan yasak 10 dakika ile 365 gün arasında kendiliğinden kalkar, boşsa kalıcıdır. Erken kaldırmak için /yasakkaldır kullan. mesajları_sil alanı son 1 saat, 1 gün veya 7 günün mesajlarını bütün kanallardan siler. Boş bırakırsan mesajlar kalır.",
    [
      [
        "👤 üye • Zorunlu",
        "Yasaklanacak üye",
        "Üye"
      ],
      [
        "✏️ sebep • Zorunlu",
        "İşlemin gerekçesi (en fazla 180 karakter)",
        "Metin • 1–180 karakter"
      ],
      [
        "📋 mesajları_sil • İsteğe bağlı",
        "Seçmezsen üyenin mesajları kalır",
        "Son 1 saat, Son 1 gün, Son 7 gün"
      ],
      [
        "✏️ süre • İsteğe bağlı",
        "1 gün veya 2 hafta gibi yaz, en fazla 365 gün. Boş bırakırsan süresizdir.",
        "Metin • 1–40 karakter"
      ]
    ]
  ],
  [
    "yasakkaldır",
    "Üyelik yaptırımları",
    "Kurucu veya yönetici bir kullanıcının yasağını kaldırır.",
    "üye_kimliği:123456789012345678 sebep:İtiraz kabul edildi",
    "Gerçek kullanıcı kimliğini gir. Yasağın kalkması üyeyi kendiliğinden sunucuya geri getirmez.",
    [
      [
        "✏️ üye_kimliği • Zorunlu",
        "Yasaklanan kişinin sayısal kimliği",
        "Metin • 16–19 karakter"
      ],
      [
        "✏️ sebep • Zorunlu",
        "İşlemin gerekçesi",
        "Metin • 1–180 karakter"
      ]
    ]
  ],
  [
    "yetkili",
    "Moderasyon kayıtları",
    "Bekleyen işleri gösterir, üstlenmeni ve bitirmeni sağlar.",
    "",
    "Bildirim, destek talebi, itiraz ve başvurular en acili üstte sıralanır. İşi seç, üstlen, sonuçlandır veya devret. İzin girersen üstündeki işler sıraya döner. Moderatör başvuruları görmez ve başkasının işini alamaz. Web panelinde aynı liste İş kuyruğu sayfasındadır.",
    []
  ],
  [
    "logara",
    "Moderasyon kayıtları",
    "Erişebildiğin son 7 günlük kayıtları filtrele ve log kartlarını aç.",
    "tür:Mesajlar",
    "Son 7 günü tara. Tarihi GG.AA.YYYY biçiminde yaz. Metin araması için kalıcı önbellek açık olmalı.",
    [
      [
        "👤 üye • İsteğe bağlı",
        "İşlem yapılan üye veya mesaj sahibi",
        "Üye"
      ],
      [
        "👤 yetkili • İsteğe bağlı",
        "İşlemi yapan kişi",
        "Üye"
      ],
      [
        "#️⃣ kanal • İsteğe bağlı",
        "Kaynak kanal. Metin ararken zorunlu.",
        "Kanal"
      ],
      [
        "📋 tür • İsteğe bağlı",
        "Log kategorisi",
        "Destek, Sunucu, Üyeler, Moderasyon, Mesajlar, Renkler, Roller, Ses, Davetler, Bot"
      ],
      [
        "✏️ işlem • İsteğe bağlı",
        "Kart başlığı, örneğin Mesaj silindi veya Yasaklama",
        "Metin • 1–100 karakter"
      ],
      [
        "✏️ metin • İsteğe bağlı",
        "Maskelenmiş mesaj sürümlerinde aranacak ifade",
        "Metin • 1–100 karakter"
      ],
      [
        "✏️ başlangıç • İsteğe bağlı",
        "İlk gün, GG.AA.YYYY",
        "Metin"
      ],
      [
        "✏️ bitiş • İsteğe bağlı",
        "Son gün dahil, GG.AA.YYYY",
        "Metin"
      ]
    ]
  ],
  [
    "isimdeğiştir",
    "Moderasyon kayıtları",
    "Üyenin bu sunucudaki takma adını onayla değiştir.",
    "üye:@Deniz isim:Deniz sebep:Üye talebi",
    "Takma adı değiştirmeden önce hedefi doğrula. Botun Takma Adları Yönet izni gerekir.",
    [
      [
        "👤 üye • Zorunlu",
        "Hedef üye",
        "Üye"
      ],
      [
        "✏️ isim • Zorunlu",
        "Yeni takma ad",
        "Metin • 1–32 karakter"
      ],
      [
        "✏️ sebep • Zorunlu",
        "Denetim kaydı gerekçesi",
        "Metin • 1–150 karakter"
      ]
    ]
  ],
  [
    "sicil",
    "Moderasyon kayıtları",
    "Üyenin, ayrılan birinin veya sunucunun son sekiz işlemini gösterir.",
    "üye:@Deniz tür:Uyarı",
    "Kartın altındaki menüyle türü, oklarla sayfayı değiştir. Düğmelerle üyeyi uyar, sustur veya not ekle. Boş çalıştırırsan sunucunun son işlemleri gelir. Ayrılmış biri için üye_kimliği alanına Discord kimliğini yaz. İçerik incelemesinde vaka ve karar alanlarını birlikte seç. İptal edilen kayıtlar tekrara sayılmaz.",
    [
      [
        "👤 üye • İsteğe bağlı",
        "İşlemleri görüntülenecek üye. Boş bırakırsan sunucunun son işlemleri gelir.",
        "Üye"
      ],
      [
        "🔢 vaka • İsteğe bağlı",
        "İçerik incelemesi numarası",
        "Tam sayı • en az 1"
      ],
      [
        "📋 karar • İsteğe bağlı",
        "Sicil kararı, ayrıca ceza uygulamaz",
        "doğrula, iptal, itirazı-reddet"
      ],
      [
        "✏️ üye_kimliği • İsteğe bağlı",
        "Sunucudan ayrılan kişinin Discord kullanıcı kimliği",
        "Metin"
      ],
      [
        "📋 tür • İsteğe bağlı",
        "Yalnızca bu tür işlemleri göster",
        "Uyarı, Susturma, Atma, Yasaklama, Yasak kaldırma, Yetkili notu, Üye onayı"
      ]
    ]
  ],
  [
    "notekle",
    "Moderasyon kayıtları",
    "Üyenin siciline sadece yetkililerin görebileceği bir not ekler.",
    "üye:@Deniz not:İtiraz incelendi",
    "Yalnızca gerekli bilgileri kaydet. Özel yazışmaları veya kişisel verileri ekleme.",
    [
      [
        "👤 üye • Zorunlu",
        "Hakkında not yazılacak üye",
        "Üye"
      ],
      [
        "✏️ not • Zorunlu",
        "Yetkili notu",
        "Metin • 1–180 karakter"
      ]
    ]
  ],
  [
    "cezalar",
    "Moderasyon kayıtları",
    "Devam eden son 20 cezayı gösterir. Kurucu uyarı kademelerini de ayarlar.",
    "",
    "Listede sebep, yetkili ve bitiş zamanı yazar. Kurucu uyarı:3 süre:1 saat ile susturma, uyarı:5 ceza:yasakla ile yasaklama kademesi tanımlar, süre:0 kademeyi kaldırır. geçerlilik:30 uyarıları 30 gün sonra saymaz. Tek bir üyenin geçmişi için /sicil kullan.",
    [
      [
        "🔢 uyarı • İsteğe bağlı",
        "Kurucu: kaçıncı uyarıda otomatik ceza verilsin?",
        "Tam sayı • 2–20"
      ],
      [
        "✏️ süre • İsteğe bağlı",
        "Otomatik susturma süresi. 1 saat veya 2 gün gibi yaz, 0 kademeyi kaldırır.",
        "Metin • 1–40 karakter"
      ],
      [
        "📋 ceza • İsteğe bağlı",
        "Kurucu: susturma yerine uygulanacak ceza",
        "çıkar, yasakla"
      ],
      [
        "🔢 geçerlilik • İsteğe bağlı",
        "Kurucu: uyarılar kaç gün sayılsın? 0 süresizdir.",
        "Tam sayı • 0–365"
      ]
    ]
  ],
  [
    "kilitle",
    "Kanal yönetimi",
    "Bu kanalda herkes rolünün mesaj gönderme iznini kapatır.",
    "süre:30 dakika sebep:Duyuru hazırlığı",
    "Hedef kanalda çalıştır. Süre yazarsan kanal kendiliğinden açılır, sebep kanalda görünür. Özel rol izinleri olanlar hâlâ yazabilir.",
    [
      [
        "✏️ süre • İsteğe bağlı",
        "30 dakika veya 2 saat gibi yaz, süre dolunca kanal açılır. En fazla 7 gün.",
        "Metin • 1–40 karakter"
      ],
      [
        "✏️ sebep • İsteğe bağlı",
        "Kanalda gösterilecek açıklama",
        "Metin • 1–180 karakter"
      ]
    ]
  ],
  [
    "kilitaç",
    "Kanal yönetimi",
    "Botun değiştirdiği mesaj iznini eski durumuna döndürür.",
    "",
    "Kilitlediğin kanalda çalıştır. Ardından normal bir üyeyle yazma iznini kontrol et.",
    []
  ],
  [
    "yavaşmod",
    "Kanal yönetimi",
    "Metin, ses veya sahne kanalındaki mesajların gönderim aralığını ayarlar.",
    "saniye:10 süre:1 saat",
    "Örnekte üyeler bir saat boyunca iki mesaj arasında 10 saniye bekler, sonra önceki ayar döner. Süre yazmazsan ayar kalıcıdır. Kapatmak için 0 gir.",
    [
      [
        "🔢 saniye • Zorunlu",
        "Kapatmak için sıfır gir.",
        "Tam sayı • 0–21600"
      ],
      [
        "✏️ süre • İsteğe bağlı",
        "1 saat gibi yaz, süre dolunca önceki ayar geri gelir. En fazla 7 gün.",
        "Metin • 1–40 karakter"
      ]
    ]
  ],
  [
    "temizle",
    "Kanal yönetimi",
    "Metin, ses veya sahne kanalındaki mesajları önizle ve iki onayla temizle.",
    "üye:@Deniz tür:Bağlantı",
    "Metin kanalında veya ses ve sahne kanallarının sohbetinde kapsam seç, sayıyı incele ve iki kez onayla. İstersen üye, mesaj türü veya geçen kelimeyle filtrele. Üye seçip yer:Tüm kanallar dersen bütün sunucuda çalışır. Sabitlenmiş mesajlar korunur. Tekrar /temizle ile ilerlemeyi aç veya durdur.",
    [
      [
        "📋 kapsam • İsteğe bağlı",
        "Son mesajlar, zaman aralığı veya tüm geçmiş",
        "Son 5 mesaj, Son 10 mesaj, Son yarım saat, Son 1 saat, Son 1 gün, Son 1 hafta, Son 14 gün, Son 1 ay, Son 3 ay, Son 6 ay, Son 12 ay, Tümünü temizle"
      ],
      [
        "🔢 adet • İsteğe bağlı",
        "Özel sayı (1–50), kapsam ile birlikte kullanılmaz",
        "Tam sayı • 1–50"
      ],
      [
        "👤 üye • İsteğe bağlı",
        "Yalnızca bu kişinin mesajları. Ayrılan üye için kimliğini yapıştır",
        "Üye"
      ],
      [
        "📋 tür • İsteğe bağlı",
        "Yalnızca bu türdeki mesajlar",
        "Bağlantı, Görsel veya dosya, Discord daveti, Bot mesajı, Etiket"
      ],
      [
        "✏️ içeren • İsteğe bağlı",
        "Yalnızca bu kelime veya ifade geçen mesajlar",
        "Metin • 2–100 karakter"
      ],
      [
        "📋 yer • İsteğe bağlı",
        "Tüm kanallar yalnızca üye seçiliyken çalışır",
        "Bu kanal, Tüm kanallar"
      ]
    ]
  ],
  [
    "baskın",
    "Koruma ve acil durum",
    "Toplu giriş eşiğini, acil durumu ve yeni hesap susturmasını ayarla.",
    "eşik:10 saniye:30 acil:False",
    "Önce sustur:0 ile dene. sustur:60 eşik aşıldığında ve sonraki 10 dakikada katılan, 7 günden yeni hesapları bir saat susturur. Acil durumdan çıkmak için /acildurum etkin:False kullan.",
    [
      [
        "🔢 eşik • Zorunlu",
        "Katılan hesap sayısı",
        "Tam sayı • 2–100"
      ],
      [
        "🔢 saniye • İsteğe bağlı",
        "İzlenen süre",
        "Tam sayı • 5–300"
      ],
      [
        "🔘 acil • İsteğe bağlı",
        "Eşikte botun acil durumunu aç",
        "Evet (True) veya hayır (False)"
      ],
      [
        "🔢 sustur • İsteğe bağlı",
        "Eşikte 7 günden yeni hesapları kaç dakika sustur? 0 kapatır.",
        "Tam sayı • 0–1440"
      ]
    ]
  ],
  [
    "filtre",
    "Koruma ve acil durum",
    "Sohbet ve yetişkin içerik filtrelerini ayarlar. NSFW denetimi bağımsızdır.",
    "büyükharf:80 emoji:8 bağlantı:True",
    "Parametresiz /filtre paneli açar. Yetişkin ve yasadışı siteleri engellemek için özel moderasyon kanalını bağla ve Kaldır seç. Görsel ve video taranmaz.",
    [
      [
        "🔢 büyükharf • İsteğe bağlı",
        "En az 10 harf içeren mesajlarda büyük harf yüzdesi",
        "Tam sayı • 0–100"
      ],
      [
        "🔢 emoji • İsteğe bağlı",
        "Mesaj başına engellenecek emoji sayısı",
        "Tam sayı • 0–100"
      ],
      [
        "🔘 bağlantı • İsteğe bağlı",
        "Web bağlantılarını engelle",
        "Evet (True) veya hayır (False)"
      ],
      [
        "🏷️ muaf • İsteğe bağlı",
        "Sohbet filtrelerinden muaf rol, yetişkin içerik denetimini etkilemez",
        "Rol"
      ],
      [
        "📋 nsfw • İsteğe bağlı",
        "Normal kanallarda yetişkin bağlantılarını denetle",
        "kapalı, izle, kaldır"
      ],
      [
        "✏️ alanlar • İsteğe bağlı",
        "Ek engelli alan adlarını boşlukla ayır. Sıfırlamak için - gir.",
        "Metin • 1–400 karakter"
      ]
    ]
  ],
  [
    "güvenlik",
    "Koruma ve acil durum",
    "Bir yetkilinin 60 saniyedeki aynı tür işlem sayısı için uyarı sınırı belirler.",
    "tür:kanal limit:3",
    "Botun denetim kaydını okuyabilmesi gerekir. 0 seçilen türün uyarısını kapatır. /korumaayar yetki_al açıksa kanal, rol, atma ve yasaklama için sınır yine 3 olur.",
    [
      [
        "📋 tür • Zorunlu",
        "Uygulanacak seçenek",
        "kanal, rol, emoji, webhook, ban, at, bot"
      ],
      [
        "🔢 limit • Zorunlu",
        "Üst sınır, sıfır sınırsız",
        "Tam sayı • 0–100"
      ]
    ]
  ],
  [
    "korumaayar",
    "Koruma ve acil durum",
    "Sohbet sınırlarını, yetkili korumasını ve otomatik acil durumu ayarlar.",
    "etiket:5 hız:6 tekrar:3 acil:False",
    "Yalnızca yazdığın ayar değişir. Muaf rolü silmek için muaf_kaldır:True gönder. yetki_al:True yaparsan 60 saniyede üç silme, atma veya yasaklama yapan yetkilinin rolleri alınır ve sana karar düğmeleri gelir. Botun rolü yetkili rollerinin üstünde olmalı. Sınırları /güvenlik ile değiştir.",
    [
      [
        "🔢 etiket • İsteğe bağlı",
        "Toplu etiket sınırı",
        "Tam sayı • 1–50"
      ],
      [
        "🔢 hız • İsteğe bağlı",
        "Sekiz saniyede mesaj sayısı",
        "Tam sayı • 2–20"
      ],
      [
        "🔢 tekrar • İsteğe bağlı",
        "Sekiz saniyede aynı mesaj sayısı",
        "Tam sayı • 2–20"
      ],
      [
        "🔘 acil • İsteğe bağlı",
        "Yetkili limiti aşılınca botun acil durumunu aç",
        "Evet (True) veya hayır (False)"
      ],
      [
        "🏷️ muaf • İsteğe bağlı",
        "Yetkili işlem limitinden muaf rol",
        "Rol"
      ],
      [
        "🔘 yetki_al • İsteğe bağlı",
        "Limit aşılınca kişinin yetkili rollerini al ve kurucuya sor",
        "Evet (True) veya hayır (False)"
      ],
      [
        "🔘 muaf_kaldır • İsteğe bağlı",
        "Muaf rolü ayardan çıkar",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "acildurum",
    "Koruma ve acil durum",
    "Bot üzerinden yeni üye onayını ve moderatör işlemlerini durdurur veya açar.",
    "etkin:True",
    "Yeni başvurular ve özel oda açılışları da etkilenir. Durum düzelince /acildurum etkin:False kullan.",
    [
      [
        "🔘 etkin • Zorunlu",
        "Açıkken sadece kurucu üye işlemi yapabilir.",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "puanbilgi",
    "Seviye ve kart",
    "XP kazanma ve seviye kurallarını gösterir.",
    "",
    "Özgün mesajlarda 45 saniyelik aralığı gözet. Seste en az iki aktif, sağırlaştırılmamış katılımcı gerekir.",
    []
  ],
  [
    "seviye",
    "Seviye ve kart",
    "Seviyeni, XP ilerlemeni ve sunucu sıranı gösterir.",
    "üye:@Deniz karşılaştır:@Ada",
    "Kendi kartını görmek için üye seçmeden çalıştır. karşılaştır ile iki üyenin seviye, XP, mesaj ve sesini yan yana gör.",
    [
      [
        "👤 üye • İsteğe bağlı",
        "Kartını görmek istediğin üye",
        "Üye"
      ],
      [
        "👤 karşılaştır • İsteğe bağlı",
        "Yan yana karşılaştırılacak ikinci üye",
        "Üye"
      ]
    ]
  ],
  [
    "vakit",
    "Seviye ve kart",
    "Seste ve yazıda geçirdiğin vakti ve basamaklarını gösterir.",
    "üye:@Deniz",
    "Seste ve yazıda bugün, bu hafta ve toplam ne kadar vakit geçirdiğini gör. Kurucu vakit programını açtıysa sıradaki basamağın da görünür.",
    [
      [
        "👤 üye • İsteğe bağlı",
        "Boş bırakırsan kendi vaktin açılır",
        "Üye"
      ]
    ]
  ],
  [
    "kart",
    "Seviye ve kart",
    "Seviye kartının temasını, renklerini, çerçevesini ve unvanını seçer.",
    "tema:orman çerçeve:neon xp:#FFD580 çubuk:#99FFCC",
    "Tema değişince özel renklerin korunur. Tema rengine dönmek için o renge - yaz. Kutup, lav ve galaksi için önce /satınal kullan. Takviye teması sunucuya takviye yapanlara açıktır. Profil kartını /kullanıcıbilgi ile gör.",
    [
      [
        "📋 tema • Zorunlu",
        "Kartın teması. Özel renklerin korunur.",
        "gece, orman, okyanus, günbatımı, kutup, lav, galaksi, takviye"
      ],
      [
        "🔘 hareketli • İsteğe bağlı",
        "Profilde hareketli ışık efektini aç veya kapat",
        "Evet (True) veya hayır (False)"
      ],
      [
        "✏️ unvan • İsteğe bağlı",
        "Envanterindeki unvanı gir. Otomatiğe dönmek için - kullan.",
        "Metin • 1–40 karakter"
      ],
      [
        "✏️ xp • İsteğe bağlı",
        "XP rengi • #FFD580 · Tema rengine dönmek için -",
        "Metin"
      ],
      [
        "✏️ çubuk • İsteğe bağlı",
        "XP çubuğunun dış çerçevesi • #99FFCC · Tema rengi için -",
        "Metin"
      ],
      [
        "✏️ sıra • İsteğe bağlı",
        "Sıralama rengi • #FFFFFF · Tema rengi için -",
        "Metin"
      ],
      [
        "📋 çerçeve • İsteğe bağlı",
        "Profil kartının kenar süslemesi",
        "yok, altın, buz, neon"
      ]
    ]
  ],
  [
    "grafik",
    "Sıralamalar",
    "Son 7 veya 30 günün XP, mesaj veya ses grafiğini gösterir.",
    "gün:7 ölçüt:XP",
    "Son 7 veya 30 gün için kendini, üye ile başka birini ya da sunucu toplamını incele. Bugün henüz tamamlanmadı.",
    [
      [
        "📋 gün • İsteğe bağlı",
        "Bugün dahil dönem",
        "7, 30"
      ],
      [
        "📋 ölçüt • İsteğe bağlı",
        "Grafikte gösterilecek değer",
        "XP, mesaj, ses"
      ],
      [
        "🔘 sunucu • İsteğe bağlı",
        "Kişisel veriler yerine sunucu toplamını göster",
        "Evet (True) veya hayır (False)"
      ],
      [
        "👤 üye • İsteğe bağlı",
        "Grafiğini görmek istediğin üye",
        "Üye"
      ]
    ]
  ],
  [
    "sıralama",
    "Sıralamalar",
    "Dönemin ilk 10’unu ve kendi sıranı gösterir.",
    "dönem:Hafta ölçüt:Ses süresi tarih:2026-12-18",
    "Haftalık XP varsayılandır. Kart ilk 10 kişiyi gösterir, listede değilsen sıran ve puanın altta yazar. Düğmelerle XP, mesaj, ses ve aktif gün arasında geç. ölçüt:Hepsinin liderleri her türün birincisini avatarıyla tek görselde gösterir. Tarihi YYYY-AA-GG biçiminde, istediğin dönem içinden seç.",
    [
      [
        "📋 dönem • İsteğe bağlı",
        "Takvim dönemi",
        "Gün, Hafta, Ay, Yıl, Tüm zamanlar"
      ],
      [
        "📋 ölçüt • İsteğe bağlı",
        "Sıralama türü",
        "XP, Puanlı mesaj, Ses süresi, Aktif gün, Hepsinin liderleri"
      ],
      [
        "✏️ tarih • İsteğe bağlı",
        "Geçmiş bir dönemi seçmek için YYYY-AA-GG",
        "Metin"
      ]
    ]
  ],
  [
    "istatistik",
    "Sıralamalar",
    "Ses ve mesaj liderlerini, kanal sürelerini veya bir üyenin ayrıntılarını gösterir.",
    "üye:@Deniz dönem:Ay",
    "Üye seçmezsen sunucu liderleri gelir. Üye seçince hangi kanalda ne kadar kaldığını, mikrofon, kulaklık, yayın ve kamera sürelerini görürsün. Göremediğin kanallar listelenmez. Mesajların tamamı sayılır, XP kuralları uygulanmaz.",
    [
      [
        "👤 üye • İsteğe bağlı",
        "Kanal kanal süresini görmek istediğin üye",
        "Üye"
      ],
      [
        "📋 dönem • İsteğe bağlı",
        "Takvim dönemi, varsayılan hafta",
        "Gün, Hafta, Ay, Yıl, Tüm zamanlar"
      ]
    ]
  ],
  [
    "yılözeti",
    "Sıralamalar",
    "Dört kartta kendi yılını keşfet. Sadece sana görünür.",
    "yıl:2026",
    "Başka bir yıl için dört basamaklı yıl gir.",
    [
      [
        "🔢 yıl • İsteğe bağlı",
        "Boş bırakırsan bu yılın şu ana kadarki özeti",
        "Tam sayı • 2000–9998"
      ]
    ]
  ],
  [
    "xpayar",
    "Puan ve ödül ayarları",
    "Mesaj XP’sini, muaf rolü, seviye duyurusunu ve puan kanallarını ayarlar.",
    "puan:10 muaf:@Muaf kanal:#seviye mesaj:Tebrikler {üye}, seviye {seviye}!",
    "Yalnızca yazdığın ayar değişir, önceki XP korunur. kaldır:muaf veya kaldır:kanal o ayarı siler. Bir kanalda puanı kapatmak için puan_kanalı seçip puan_açık:False yaz. Boş gönderirsen güncel ayarları görürsün.",
    [
      [
        "🔢 puan • İsteğe bağlı",
        "Mesaj başına XP",
        "Tam sayı • 1–100"
      ],
      [
        "🏷️ muaf • İsteğe bağlı",
        "Puan kazanmayacak rol",
        "Rol"
      ],
      [
        "#️⃣ kanal • İsteğe bağlı",
        "Seviye duyuru kanalı",
        "Kanal"
      ],
      [
        "✏️ mesaj • İsteğe bağlı",
        "Şablon içinde {üye} ve {seviye} kullan",
        "Metin • 1–300 karakter"
      ],
      [
        "📋 kaldır • İsteğe bağlı",
        "Muaf rolü veya duyuru kanalını ayardan çıkar",
        "muaf, kanal"
      ],
      [
        "#️⃣ puan_kanalı • İsteğe bağlı",
        "Puan kazanımı açılacak veya kapatılacak kanal",
        "Kanal"
      ],
      [
        "🔘 puan_açık • İsteğe bağlı",
        "Seçtiğin kanalda puan kazanılsın mı?",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "seviyeödül",
    "Puan ve ödül ayarları",
    "Seviye, mesaj, ses, boost veya sezon için kozmetik rol tanımlar. 0 kaldırır.",
    "rol:@Deneyimli ölçüt:seviye eşik:10",
    "Sezon için geçen ayın sırasını (1–3), boost için 1 seç. Kaldırmak için 0 gir.",
    [
      [
        "🏷️ rol • Zorunlu",
        "İlgili sunucu rolü",
        "Rol"
      ],
      [
        "📋 ölçüt • Zorunlu",
        "Ödülün kazanılma koşulu",
        "seviye, mesaj, dakika, boost, sezon"
      ],
      [
        "🔢 eşik • Zorunlu",
        "Ödül için gereken değer, kaldırmak için sıfır",
        "Tam sayı • 0–1000000"
      ]
    ]
  ],
  [
    "otorol",
    "Roller ve isim rengi",
    "Yeni üyelere kozmetik rol ver. Rol vermeden kapat.",
    "rol:@Yeni",
    "Yalnızca Üye altında yetkisiz bir rol seç. Rol vermeden kapat.",
    [
      [
        "🏷️ rol • İsteğe bağlı",
        "Üye rolünün altında yetkisiz bir rol",
        "Rol"
      ]
    ]
  ],
  [
    "rolbilgi",
    "Roller ve isim rengi",
    "Rolün rengini, kimliğini, üye sayısını ve yetkilerini gösterir.",
    "rol:@Mavi",
    "Üyelere açmadan önce rolün yönetim izni taşımadığını kontrol et.",
    [
      [
        "🏷️ rol • Zorunlu",
        "İlgili sunucu rolü",
        "Rol"
      ]
    ]
  ],
  [
    "roltanımla",
    "Roller ve isim rengi",
    "Kurucu, seçilebilir rolleri düzenler veya rol panelini yayınlar.",
    "rol:@Valorant etkin:True",
    "Kaldırmak için etkin:False kullan. Panel yayınlamak için yalnızca /roltanımla panel:True yaz.",
    [
      [
        "🏷️ rol • İsteğe bağlı",
        "Özel kanal erişimi olmayan kozmetik rol",
        "Rol"
      ],
      [
        "🔘 etkin • İsteğe bağlı",
        "Üyeler bu rolü seçebilsin mi?",
        "Evet (True) veya hayır (False)"
      ],
      [
        "🔘 panel • İsteğe bağlı",
        "Yalnızca rol seçim panelini bu kanala gönder",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "renk",
    "Roller ve isim rengi",
    "İsim rengini seç, değiştir veya varsayılana dön.",
    "",
    "İsim önizlemesini kontrol et, Uygula ile kaydet. Favorilerine renk ekleyebilirsin. Varsayılan ile renk tercihini kaldır. Seçtiğin renk rol renklerinden önce gelir. Sunucu sahibi renk seçimini yetkililere, takviye yapanlara veya belirli bir seviyeye ayırabilir.",
    []
  ],
  [
    "rol",
    "Roller ve isim rengi",
    "İzin verilen oyun veya topluluk rolünü alır ya da bırakır.",
    "rol:@Valorant",
    "Aynı rolü tekrar seçerek bırakabilirsin.",
    [
      [
        "🏷️ rol • Zorunlu",
        "Almak veya bırakmak istediğin oyun ya da topluluk rolü",
        "Rol"
      ]
    ]
  ],
  [
    "takviye",
    "Roller ve isim rengi",
    "Nitro takviyesi ayrıcalıklarını gör ve kişisel rolünü kur.",
    "",
    "Nitro takviyesi yapanların kademelerini ve ayrıcalıklarını gör. Takviyen varsa buradan adını ve rengini seçtiğin kişisel bir rol kur.",
    []
  ],
  [
    "rolyönet",
    "Rol dağıtımı ve tag",
    "Kurucu kozmetik rol verir veya kaldırır. Toplu işlemler en fazla 50 üye.",
    "rol:@Mavi işlem:ver üye:@Deniz süre:1 hafta",
    "Süre yazarsan rol bitişte geri alınır, en fazla 30 gün. Tek kişide dene. Toplu dağıtımda onaydan önce rolü ve kişi sayısını doğrula.",
    [
      [
        "🏷️ rol • Zorunlu",
        "İlgili sunucu rolü",
        "Rol"
      ],
      [
        "📋 işlem • Zorunlu",
        "Yapılacak işlemi seç",
        "ver, al, rastgele, toplu"
      ],
      [
        "👤 üye • İsteğe bağlı",
        "İşlem yapılacak sunucu üyesi",
        "Üye"
      ],
      [
        "✏️ süre • İsteğe bağlı",
        "Rolün kalacağı süre. 2 saat veya 1 hafta gibi yaz, en fazla 30 gün.",
        "Metin • 1–40 karakter"
      ],
      [
        "🔢 adet • İsteğe bağlı",
        "Rastgele seçilecek üye sayısı",
        "Tam sayı • 1–50"
      ]
    ]
  ],
  [
    "tag",
    "Rol dağıtımı ve tag",
    "Kullanıcı adında belirli metin olanlara kozmetik rol verir. Boş göndererek kapat.",
    "metin:HB rol:@HB",
    "Kullanıcı adındaki metin eşleşir. Discord sunucu etiketi bu ayardan bağımsızdır.",
    [
      [
        "✏️ metin • İsteğe bağlı",
        "Kullanıcı adında aranacak metin",
        "Metin • 2–20 karakter"
      ],
      [
        "🏷️ rol • İsteğe bağlı",
        "İlgili sunucu rolü",
        "Rol"
      ]
    ]
  ],
  [
    "taglılar",
    "Rol dağıtımı ve tag",
    "Tag kullanan üyeleri sayfa halinde listeler.",
    "sayfa:1",
    "Diğer üyeler için sayfa numarasını artır.",
    [
      [
        "🔢 sayfa • İsteğe bağlı",
        "Birden başlayan sayfa numarası",
        "Tam sayı • 1–10000"
      ]
    ]
  ],
  [
    "sesyönet",
    "Ses odaları",
    "Üyeyi veya bir kanaldaki herkesi taşı, bağlantısını kes.",
    "işlem:taşı sebep:Üye talebi üye:@Deniz kanal:Oyun",
    "Bir kanaldaki herkesi taşımak için işlem:herkesi taşı seç, kaynak boşsa bulunduğun kanal kullanılır. İşlem yapamayacağın veya hedefe giremeyen üyeler yerinde kalır. Bütün işlemler onay ister.",
    [
      [
        "📋 işlem • Zorunlu",
        "Ses işlemi",
        "taşı, kes, herkesi taşı"
      ],
      [
        "✏️ sebep • Zorunlu",
        "Gerekçe",
        "Metin • 1–150 karakter"
      ],
      [
        "👤 üye • İsteğe bağlı",
        "Ses kanalında bulunan üye",
        "Üye"
      ],
      [
        "#️⃣ kanal • İsteğe bağlı",
        "Taşıma hedefi",
        "Kanal"
      ],
      [
        "#️⃣ kaynak • İsteğe bağlı",
        "Herkes taşınacaksa şu anki kanal. Boş bırakırsan bulunduğun kanal kullanılır.",
        "Kanal"
      ]
    ]
  ],
  [
    "odakur",
    "Ses odaları",
    "Özel oda oluşturma kanalını seçilen kategoriye kurar.",
    "kategori:Oyun Odaları",
    "Kurulan giriş kanalına katılarak özel odanı oluştur.",
    [
      [
        "#️⃣ kategori • Zorunlu",
        "Yeni geçici odaların oluşturulacağı kategori",
        "Kanal"
      ]
    ]
  ],
  [
    "odapaneli",
    "Ses odaları",
    "Özel odanın adını, kişi sınırını, davetlerini ve sahibini yönetir.",
    "",
    "Adı, kişi sınırını, davetleri ve oda sahibini buradan değiştir. Oda adı, kişi sınırı, erişim ve davetli arkadaşların sonraki odanda da kullanılır. Bir arkadaşı listeden çıkarmak için Çıkar ve daveti kaldır menüsünü seç. Davet kilidi mevcut erişimleri kaldırmaz.",
    []
  ],
  [
    "sayaç",
    "Üye sayacı",
    "Otomatik adlandırılacak ses kanalını seç. Kaldır ile güncellemeyi durdur.",
    "kanal:Aktif Üye tür:aktif-toplam",
    "Mevcut ses kanalını seç. Örneğin 🟢 Aktif Üye: 12 görünür. Sayı çevrimiçi, boşta ve meşgul kişileri kapsar. Tüm botlar üyelerle aynı kurallara göre sayılır. Güncelleme yaklaşık 5 dakikada bir yapılır. Diğer türlerde yaklaşık 10 dakika bekle. Rol sayacı için rolü de seç. Otomatik adlandırmayı durdurmak için aynı kanalda kaldır seç.",
    [
      [
        "#️⃣ kanal • Zorunlu",
        "Hedef kanal",
        "Kanal"
      ],
      [
        "📋 tür • Zorunlu",
        "Uygulanacak seçenek",
        "üye, ses, boost, bot, tag, rol, çevrimiçi, meşgul, boşta, aktif, aktif-toplam, kaldır"
      ],
      [
        "🏷️ rol • İsteğe bağlı",
        "İlgili sunucu rolü",
        "Rol"
      ]
    ]
  ],
  [
    "davetayar",
    "Davetler",
    "Davet takibini, hedefini ve üyeye ek bonusu düzenler.",
    "etkin:True hedef:5 ödül:@Davetçi",
    "Ödül rolü için sıfırdan büyük hedef gir. Davet takibi için botun sunucuyu yönetme iznini ve üye olaylarına erişimini kontrol et. Yazmadığın hedef ve ödül korunur.",
    [
      [
        "🔘 etkin • Zorunlu",
        "Davet hareketlerini izle",
        "Evet (True) veya hayır (False)"
      ],
      [
        "🔢 hedef • İsteğe bağlı",
        "Üye başına hedeflenen davet sayısı",
        "Tam sayı • 0–100000"
      ],
      [
        "👤 üye • İsteğe bağlı",
        "İşlem yapılacak sunucu üyesi",
        "Üye"
      ],
      [
        "🔢 bonus • İsteğe bağlı",
        "Seçilen üyenin yeni bonus miktarı",
        "Tam sayı • 0–10000"
      ],
      [
        "🏷️ ödül • İsteğe bağlı",
        "Hedefe ulaşanlara verilecek kozmetik rol",
        "Rol"
      ],
      [
        "🔘 ödül_kaldır • İsteğe bağlı",
        "Tanımlı ödül rolünü kaldır",
        "Evet (True) veya hayır (False)"
      ]
    ]
  ],
  [
    "davetler",
    "Davetler",
    "Davet tahminlerini, ayrılanları, hedefi ve sıralamayı gösterir.",
    "",
    "Eşleşmeler tahminidir. Başka bir üyeyi sorgulamak yetkili erişimi gerektirir.",
    [
      [
        "👤 üye • İsteğe bağlı",
        "İşlem yapılacak sunucu üyesi",
        "Üye"
      ],
      [
        "🔢 sayfa • İsteğe bağlı",
        "Davet edilenlerin listesi için sayfa numarası",
        "Tam sayı • 1–10000"
      ]
    ]
  ],
  [
    "doğumgünü",
    "Doğum günleri",
    "Bugün doğum günü olanları listeler veya gün ve ayını kaydeder.",
    "gün:14 ay:5",
    "14 Mayıs için yıl gerekmez. Sadece listeyi görmek için boş çalıştır. Kartındaki Tarihimi sil düğmesi kaydı kaldırır.",
    [
      [
        "🔢 gün • İsteğe bağlı",
        "Herkesin görebileceği gün",
        "Tam sayı"
      ],
      [
        "🔢 ay • İsteğe bağlı",
        "Ay numarası",
        "Tam sayı"
      ]
    ]
  ],
  [
    "kutlama",
    "Doğum günleri",
    "Kutlama kanalı ve geçici rol ayarlar. Kanal vermeden kapat.",
    "kanal:#kutlama rol:@Bugün mesaj:İyi ki doğdun {üye}!",
    "Geçici rolü botun rolünün altında tut. Kanal seçince yazmadığın rol ve mesaj korunur. Boş çalıştırmak kutlamayı kapatır. 29 Şubat doğumlular artık olmayan yılda 28 Şubat’ta kutlanır.",
    [
      [
        "#️⃣ kanal • İsteğe bağlı",
        "Hedef kanal",
        "Kanal"
      ],
      [
        "🏷️ rol • İsteğe bağlı",
        "İlgili sunucu rolü",
        "Rol"
      ],
      [
        "✏️ mesaj • İsteğe bağlı",
        "Üye yerinde {üye} kullan",
        "Metin • 1–300 karakter"
      ]
    ]
  ],
  [
    "takvim",
    "Doğum günleri",
    "Yaklaşan 15 doğum gününü gösterir.",
    "",
    "Bugünkü liste için /doğumgünü kullan.",
    []
  ],
  [
    "çekiliş",
    "Çekiliş",
    "Ödül, süre ve isteğe bağlı katılım şartlarıyla çekiliş açar.",
    "ödül:Oyun kodu süre:yarın 20:00 kazanan:2 gün:7",
    "Süreye 3 gün veya cuma 21:30 da yazabilirsin. tag, gün, mesaj ve ses katılım şartı ekler. Örnekte en az 7 günlük üyeler katılır. limit:0 katılımcı sınırını kaldırır.",
    [
      [
        "✏️ ödül • Zorunlu",
        "Kazananlara verilecek ödül",
        "Metin • 1–120 karakter"
      ],
      [
        "✏️ süre • Zorunlu",
        "Bitişi 3 gün, yarın 20:00 veya cuma 21:30 gibi yaz. En fazla 30 gün.",
        "Metin • 1–40 karakter"
      ],
      [
        "🔢 kazanan • İsteğe bağlı",
        "Seçilecek farklı üye sayısı",
        "Tam sayı • 1–20"
      ],
      [
        "🔢 limit • İsteğe bağlı",
        "Üst sınır, sıfır sınırsız",
        "Tam sayı • 0–10000"
      ],
      [
        "🏷️ rol • İsteğe bağlı",
        "İlgili sunucu rolü",
        "Rol"
      ],
      [
        "🔢 xp • İsteğe bağlı",
        "Katılım için gereken en düşük toplam XP",
        "Tam sayı • 0–10000000"
      ],
      [
        "✏️ tag • İsteğe bağlı",
        "Kullanıcı adında gereken metin",
        "Metin • 1–20 karakter"
      ],
      [
        "🔢 gün • İsteğe bağlı",
        "Sunucuda geçirilmesi gereken gün",
        "Tam sayı • 0–3650"
      ],
      [
        "🔢 mesaj • İsteğe bağlı",
        "Gereken puanlı mesaj sayısı",
        "Tam sayı • 0–1000000"
      ],
      [
        "🔢 ses • İsteğe bağlı",
        "Gereken puanlı ses dakikası",
        "Tam sayı • 0–1000000"
      ]
    ]
  ],
  [
    "çekilişyönet",
    "Çekiliş",
    "Çekilişleri listeler, düzenler, bitirir veya katılımcıları gösterir.",
    "işlem:katılanlar kimlik:123456789012345678",
    "Kimliği bulmak için işlem:liste seç. işlem:düzenle ile tag, gün, mesaj ve ses şartı eklenir. Yazmadığın şart korunur, sayıda 0 ve tagda - kaldırır. Yeniden seçim aynı kanalda 7 gün içinde yapılır. Önceki kazananlar dışarıda kalır.",
    [
      [
        "📋 işlem • Zorunlu",
        "Yapılacak işlemi seç",
        "liste, katılanlar, bitir, iptal, düzenle, yeniden"
      ],
      [
        "✏️ kimlik • İsteğe bağlı",
        "Çekiliş mesajının kimliği",
        "Metin"
      ],
      [
        "🔢 sayfa • İsteğe bağlı",
        "Birden başlayan sayfa numarası",
        "Tam sayı • 1–5000"
      ],
      [
        "✏️ süre • İsteğe bağlı",
        "Yeni bitiş. 3 gün, yarın 20:00 veya cuma 21:30 gibi yaz.",
        "Metin • 1–40 karakter"
      ],
      [
        "✏️ ödül • İsteğe bağlı",
        "Kazananlara verilecek ödül",
        "Metin • 1–120 karakter"
      ],
      [
        "🔢 xp • İsteğe bağlı",
        "Yeni XP şartı. Önceki katılımlar korunur.",
        "Tam sayı • 0–10000000"
      ],
      [
        "🏷️ şart • İsteğe bağlı",
        "Sonraki katılımlar için yeni rol şartı",
        "Rol"
      ],
      [
        "🔘 kaldır • İsteğe bağlı",
        "Rol şartını kaldır",
        "Evet (True) veya hayır (False)"
      ],
      [
        "✏️ tag • İsteğe bağlı",
        "Kullanıcı adında gereken metin. Kaldırmak için - gir.",
        "Metin • 1–20 karakter"
      ],
      [
        "🔢 gün • İsteğe bağlı",
        "Sunucuda geçirilmesi gereken gün. 0 kaldırır.",
        "Tam sayı • 0–3650"
      ],
      [
        "🔢 mesaj • İsteğe bağlı",
        "Gereken puanlı mesaj sayısı. 0 kaldırır.",
        "Tam sayı • 0–1000000"
      ],
      [
        "🔢 ses • İsteğe bağlı",
        "Gereken puanlı ses dakikası. 0 kaldırır.",
        "Tam sayı • 0–1000000"
      ]
    ]
  ],
  [
    "destekkur",
    "Destek kurulumu",
    "Bu kanala destek paneli kurar. Süre bitiminde talep kanalı silinir.",
    "saat:48 kategoriler:Teknik destek,Öneri",
    "Paneli hedef metin kanalında kur. 1–20 kategoriyi virgülle ayır. Varsayılan süre 48 saattir. Süre dolunca mesajlar da silinir.",
    [
      [
        "🔢 saat • İsteğe bağlı",
        "Talep kanalının otomatik silinmesine kadar geçecek saat",
        "Tam sayı • 1–720"
      ],
      [
        "✏️ kategoriler • İsteğe bağlı",
        "Virgülle ayrılmış kategori adları",
        "Metin • 1–800 karakter"
      ],
      [
        "✏️ mesaj • İsteğe bağlı",
        "Panel üst metni",
        "Metin • 1–400 karakter"
      ]
    ]
  ],
  [
    "destekayar",
    "Destek kurulumu",
    "Yetkili üstlenme süresi ve talep yönetim seçeneklerini düzenler.",
    "dakika:15 kategori:Teknik destek rol:@Teknik",
    "Dakika üstlenme süresidir. 0 süre sınırını kaldırır. Kanal ömrü için /destekkur kullan. Kategoriye ek yetkili için paneldeki adı aynen yaz, rolü Üye rolünün üstüne taşı.",
    [
      [
        "🔢 dakika • İsteğe bağlı",
        "Üstlenme geçerliliği, sıfır süresiz",
        "Tam sayı • 0–1440"
      ],
      [
        "📋 işlem • İsteğe bağlı",
        "Değiştirilecek talep işlemi",
        "ses, uzat, ekle, çıkar, kilitle, öncelik, aktar, üstlen, devret, dışa-aktar"
      ],
      [
        "🔘 etkin • İsteğe bağlı",
        "Seçilen işlemi aç veya kapat",
        "Evet (True) veya hayır (False)"
      ],
      [
        "✏️ kategori • İsteğe bağlı",
        "Ek yetkilisi değişecek paneldeki kategori",
        "Metin • 1–40 karakter"
      ],
      [
        "🏷️ rol • İsteğe bağlı",
        "Kategoriyi görecek ekip. Boş bırakırsan kategorinin yetkilisi kaldırılır.",
        "Rol"
      ]
    ]
  ],
  [
    "destek",
    "Destek talepleri",
    "Özel destek talebi açar veya son kapanan talebini puanlar.",
    "konu:Teknik destek",
    "Paneldeki kategori adını kullan. Açık talebin varsa önce o kanala dön. puan:5 son kapanan talebini puanlar. Her talep bir kez puanlanır.",
    [
      [
        "✏️ konu • İsteğe bağlı",
        "Talebin konusu",
        "Metin • 1–40 karakter"
      ],
      [
        "🔘 yeniden • İsteğe bağlı",
        "Bu konudaki son kapalı talebine bağlı yeni bir kanal aç",
        "Evet (True) veya hayır (False)"
      ],
      [
        "🔢 puan • İsteğe bağlı",
        "Talep açmadan, son kapanan talebine 1–5 arası puan ver",
        "Tam sayı • 1–5"
      ]
    ]
  ],
  [
    "talep",
    "Destek talepleri",
    "Bu destek kanalını yönetir. Kapatma kanalı siler.",
    "işlem:kapat",
    "Üstlen, Öncelik ve 1 gün uzat düğmeleri talebin ilk mesajında da bulunur. Kapatmayı onaylarsan kanal ve mesajları silinir. Destek logu ayarlıysa dökümü yetkili loguna eklenir ve üyeye özel mesajla puan düğmeleri gider. Talep sahibi kapatabilir. Diğer işlemler yetkililere ayrılmıştır.",
    [
      [
        "📋 işlem • Zorunlu",
        "Yapılacak işlemi seç",
        "üstlen, uzat, öncelik, kilitle, aç, kapat, ekle, çıkar, aktar, ses, dışa-aktar, html, notlar, not-ekle, devret"
      ],
      [
        "👤 üye • İsteğe bağlı",
        "İşlem yapılacak sunucu üyesi",
        "Üye"
      ],
      [
        "✏️ kategori • İsteğe bağlı",
        "Yeni kategori adı",
        "Metin • 1–40 karakter"
      ],
      [
        "✏️ not_metni • İsteğe bağlı",
        "Sadece moderatörlerin göreceği kısa not",
        "Metin • 1–300 karakter"
      ]
    ]
  ],
  [
    "destekraporu",
    "Destek talepleri",
    "Son 30 günün taleplerini, ilk yanıt süresini ve ortalama puanı gösterir.",
    "",
    "Ortalama ilk yanıt süresini, puanı ve kapanan talep sayısını birlikte değerlendir.",
    []
  ],
  [
    "görev",
    "Basri Coin",
    "Günün üç görevini, haftalık sandığı ve rozetlerini gösterir.",
    "",
    "Her gün mesaj, ses, ekip, etkinlik ve Basri Coin görevlerinden üçü gelir. Ödülünü almak için aynı gün /görev yaz. Üçünü de bitirince ek ödül var. Haftalık sandık için beş görev veya galibiyet ve üç günlük ödül topla.",
    []
  ],
  [
    "bakiye",
    "Basri Coin",
    "Basri Coin bakiyeni ve oyun istatistiğini gösterir. Gerçek para değeri yoktur.",
    "",
    "Yatır ve Çek ile bankanı yönet. Hesap hareketleri son 10 işlemi gösterir. Bildirimler ile günlük ödül ve transfer özel mesajlarını aç veya kapat.",
    []
  ],
  [
    "günlük",
    "Basri Coin",
    "Her 24 saatte bir 50 Basri Coin al.",
    "",
    "Son ödülünden 24 saat sonra tekrar alabilirsin. Kalan süreyi saat, dakika ve saniye olarak görmek için /günlük yaz.",
    []
  ],
  [
    "çalış",
    "Basri Coin",
    "Saatte bir çalış, mesleğine göre Basri Coin kazan.",
    "meslek:Balıkçı",
    "Mesleğin hatırlanır. Ortalama kazanç hepsinde 15 Basri Coin, oynaklık farklıdır. Günlük ödülden ayrıdır. Kalan süreyi görmek için /çalış yaz.",
    [
      [
        "📋 meslek • İsteğe bağlı",
        "Seçimin hatırlanır. Ortalama kazanç aynı, risk farklıdır.",
        "🍽️ Garson, 🛵 Kurye, 🎣 Balıkçı, 🎸 Sokak müzisyeni"
      ]
    ]
  ],
  [
    "transfer",
    "Basri Coin",
    "Sunucudaki başka bir üyeye Basri Coin gönderir.",
    "üye:@Deniz miktar:25 not:Teşekkürler",
    "Alıcıya notunla birlikte özel mesaj gider. Göndermeden önce alıcıyı ve miktarı doğrula.",
    [
      [
        "👤 üye • Zorunlu",
        "İşlem yapılacak sunucu üyesi",
        "Üye"
      ],
      [
        "🔢 miktar • Zorunlu",
        "Gönderilecek Basri Coin miktarı",
        "Tam sayı • 1–100000"
      ],
      [
        "✏️ not • İsteğe bağlı",
        "Alıcının göreceği kısa not",
        "Metin • 1–100 karakter"
      ]
    ]
  ],
  [
    "zenginler",
    "Basri Coin",
    "En zengin on üyeyi veya haftanın ve ayın en çok kazananlarını gösterir.",
    "",
    "Toplam varlık bankayı da içerir. dönem ile son 7 veya 30 günün brüt kazancını gör. Kendi bakiyen için /bakiye kullan.",
    [
      [
        "📋 dönem • İsteğe bağlı",
        "Toplam varlık veya son 7 ve 30 günün brüt kazancı",
        "toplam, hafta, ay"
      ]
    ]
  ],
  [
    "market",
    "Tema mağazası",
    "Kart temalarını, unvanları, sunucuya özel ürünleri ve günün indirimini gösterir.",
    "",
    "Hazır temaların yanında sunucuya özel roller, renkler ve unvanlar bulunur. Menüden seçip al. Kurucu ürünleri web panelindeki Sunucu sistemleri sayfasından ekler.",
    []
  ],
  [
    "satınal",
    "Tema mağazası",
    "Marketten kendine ürün al veya bir üyeye hediye et.",
    "tema:kutup",
    "Ürün adını yazarken önerilerden seç. Tema ve unvanı alıcı ile hediye edebilirsin. Süreli rolü tekrar alırsan süresi uzar. Temayı /envanter ile etkinleştir.",
    [
      [
        "✏️ tema • Zorunlu",
        "Marketteki ürünün adı",
        "Metin • 1–40 karakter"
      ],
      [
        "👤 alıcı • İsteğe bağlı",
        "Hediye edilecek üye, boşsa kendine alırsın",
        "Üye"
      ]
    ]
  ],
  [
    "envanter",
    "Tema mağazası",
    "Temalarını ve unvanlarını, son on bakiye işlemini görüntüler.",
    "",
    "Tema ve sandık unvanını menüden seç. Son on hareketini incele.",
    []
  ],
  [
    "casino",
    "Casino",
    "Yedi masadan birini seç veya bir üyeyle düello yap. Sınırlarını da ayarla.",
    "oyun:zar tahmin:tek",
    "Zarda üç yüzün toplamı için tek veya çift seç. Yazı turada 1 TL yüzü yazı, ay yıldız tura. Rulette renk, sayı ya da aralık seç. Pokerde bir kez kart değiştir veya elini koru. Blackjack ve poker eline /casino ile dön. rakip ile bir üyeyi zar düellosuna çağır, bahsin teklif açılınca ayrılır ve 5 dakikada kabul edilmezse geri gelir. Sınırlar ekranından 1–168 saat mola al. Bahis girmezsen 5 Basri Coin kullanılır (1–100.000).",
    [
      [
        "📋 oyun • İsteğe bağlı",
        "Masa seç veya menüyü aç",
        "zar, yazı-tura, blackjack, rulet, slot, çark, poker"
      ],
      [
        "🔢 bahis • İsteğe bağlı",
        "Basri Coin miktarı (varsayılan 5)",
        "Tam sayı • 1–100000"
      ],
      [
        "✏️ tahmin • İsteğe bağlı",
        "Önce oyunu seç, ardından masanın önerilerinden birini seç.",
        "Metin"
      ],
      [
        "👤 rakip • İsteğe bağlı",
        "Bahis için zar düellosuna çağıracağın üye",
        "Üye"
      ]
    ]
  ]
];
// catalog:end
const palette = {"Mercan":"#ff665e","Kehribar":"#ffaf38","Limon":"#f5d94b","Zümrüt":"#25c982","Turkuaz":"#24c9d2","Mavi":"#529bff","Mor":"#ad80fa","Pembe":"#f77cb5","Bordo":"#992442","Yakut":"#ec174b","Şeftali":"#ffab91","Bakır":"#b86e41","Altın":"#ffd700","Adaçayı":"#a9c9a4","Nane":"#74f9c4","Orman":"#18844b","Buz":"#b6e8ff","Okyanus":"#007eae","Lacivert":"#4056a1","Lavanta":"#c7b4ff","Fuşya":"#eb30c0","Gül":"#fb7185","Gümüş":"#acb6c7","İnci":"#fff6ea"};
// Sayfadaki ilk uygun öğeyi seçen kısa yoldur.
// Çağıran: sayfa açılışı, lookup, paint.
const pick=s=>document.querySelector(s);
// Türkçe harfleri, boşlukları ve işaretleri sadeleştirir. Böylece aksansız yazılan komut da
// bulunur.
// Çağıran: shortcut, lookup, exact, answer ve 1 yer daha.
const normalize=s=>s.toLocaleLowerCase("tr").normalize("NFD").replace(/[\u0300-\u036f]/g,"").replaceAll("ı","i").replace(/[^a-z0-9]/g,"");
// Metni güvenle taşıyan yeni sayfa öğesi kurar.
// Çağıran: entryCard, line, answer, hints ve 1 yer daha.
function make(tag,text="",cls=""){
  const node=document.createElement(tag);
  node.textContent=text;
  if(cls)node.className=cls;
  return node;
}
// !b, !.b ve !bakiye aynı komuta gider.
// Yazılan ünlemli kısayolun ait olduğu komutu bulur.
// Çağıran: lookup, answer.
// Kullandığı: normalize.
function shortcut(raw){
  const token=normalize(raw.replace(/^!\.?/,"").split(/\s+/)[0]);
  return Object.keys(aliases).find(n=>normalize(n)===token||aliases[n].some(a=>normalize(a)===token));
}

// WordPress kısa kodu menüyü gizleyebilir veya yalnızca oyunları gösterebilir.
const query=new URLSearchParams(location.search), embedded=window.self!==window.top;
document.documentElement.classList.toggle("only-games",query.get("gorunum")==="oyun");
document.documentElement.classList.toggle("no-menu",query.get("menu")==="0");

// ---- Komut rehberi
const input=pick("#lookup"), results=pick("#results"), topicFilter=pick("#topic"), shortOnly=pick("#shortOnly"), allCommands=pick("#all");
const FIRST=12;
let everything=false;
for(const topic of new Set(guide.map(entry=>entry[1])))topicFilter.add(new Option(topic,topic));
// Komutu kullanımı, ipucu ve seçenekleriyle açılır karta çevirir.
// Çağıran: lookup.
function entryCard([name,topic,desc,args,tip,options]){
  const item=make("details"), summary=make("summary"), inside=make("div","","inside");
  summary.append(make("b","/"+name),make("span",desc),make("small",topic));
  const usage=make("div","","usage");
  usage.append(make("code",("/"+name+" "+args).trim()));
  if(name==="casino"){
    const link=make("a","Masaları burada dene");
    link.href="#oyunlar";usage.append(link);
  }
  inside.append(usage,make("p",tip));
  if(Object.hasOwn(aliases,name))inside.append(make("p","Varsayılan kısayollar: "+["!"+name,"!."+name,...aliases[name].map(a=>"!"+a)].join(", ")));
  if(options.length){
    const list=make("div","","args");
    for(const [label,hint,values] of options){
      const field=make("div");
      field.append(make("strong",label),make("span",hint),make("small",values));
      list.append(field);
    }
    inside.append(list);
  }
  item.append(summary,inside);
  return item;
}
// Komutları metin, konu ve kısayol durumuna göre arar. Tam eşleşmeyi başa alıp kartını açar.
// Çağıran: sayfa açılışı, answer.
// Kullandığı: normalize, shortcut, entryCard.
function lookup(){
  const raw=input.value.trim(), text=raw.startsWith("!"), target=text?shortcut(raw):null;
  const q=normalize(target||raw);
  // Komut adının aramayla tam eşleştiğini denetler. Renk komutunun sık yazılan adlarını da tanır.
  // Çağıran: lookup.
  // Kullandığı: normalize.
  const exact=name=>normalize(name)===q||(name==="renk"&&["renk","renkal","isimrengi"].includes(q));
  const matches=guide.filter(([name])=>(!text&&!shortOnly.checked)||Object.hasOwn(aliases,name))
    .filter(entry=>!target||target===entry[0])
    .filter(entry=>!topicFilter.value||entry[1]===topicFilter.value)
    .filter(entry=>exact(entry[0])||normalize(entry.flat(2).join(" ")).includes(q));
  matches.sort(([a],[b])=>Number(exact(b))-Number(exact(a)));
  const shown=everything||q?matches:matches.slice(0,FIRST);
  results.replaceChildren(...shown.map(entryCard));
  if(target||(q&&matches.length&&exact(matches[0][0])))results.firstElementChild.open=true;
  pick("#found").textContent=!matches.length?"Komut bulunamadı. Örneğin renk veya ses yaz.":matches.length+" komut"+(shown.length<matches.length?", ilk "+shown.length+" tanesi görünüyor":"");
  allCommands.hidden=shown.length===matches.length;
  allCommands.textContent="Tümünü göster ("+matches.length+")";
}
input.addEventListener("input",lookup);
topicFilter.addEventListener("change",lookup);
shortOnly.addEventListener("change",lookup);
allCommands.addEventListener("click",()=>{everything=true;lookup();});
lookup();

// ---- Örnek sohbet. Kart görselleri tools/render_site.py çıktısıdır.
const replies={
  "kullanıcıbilgi":["kart-profil",960,340,"Seviye 7, 12.450 Basri Coin ve 3 rozetli örnek profil kartı"],
  "profil":["kart-profil",960,340,"Seviye 7, 12.450 Basri Coin ve 3 rozetli örnek profil kartı"],
  "seviye":["kart-seviye",934,282,"Seviye 14, sunucuda üçüncü sırada"],
  "sıralama":["kart-siralama",934,510,"Haftanın ses sıralaması, ilk beş üye"],
  "bakiye":["kart-cuzdan",1000,442,"12.450 Basri Coin, 126 oyun, 79 galibiyet"],
  "grafik":["kart-grafik",1000,490,"Son yedi günün mesaj grafiği"],
  "turnuva":["kart-turnuva",726,414,"Sekiz kişilik turnuva eşleşmeleri"],
  "renk":["kart-renkler",900,760,"24 renkli isim paleti"],
  "puanbilgi":["kart-terfi",934,282,"12. seviyeye geçen üyenin kartı"],
};
const words={
  "ping":"Buradayım. Discord’da bu komut gerçek gecikmeyi yazar.",
  "günlük":"Günlük ödülün 50 Basri Coin. 24 saat sonra yeniden alabilirsin.",
};
const chatLog=pick("#chatLog"), chatInput=pick("#chatInput"), chatHints=pick("#chatHints");
const STARTERS=["/kullanıcıbilgi","/bakiye","!top","/turnuva","/grafik","/renk","/casino"];
// Örnek sohbete ziyaretçi veya bot mesajı ekler. Sohbet uzamasın diye son 12 mesajı tutar.
// Çağıran: answer.
function line(bot,...content){
  const row=make("div","","msg"), body=make("div");
  if(bot){
    const face=make("img");
    face.src="gallery/icon.png";face.alt="";row.append(face);
  }else row.append(make("span","S","dot"));
  body.append(make("b",bot?"Hasan Basri":"Sen"));
  if(bot)body.append(make("span","Bot","tag"));
  for(const part of content)body.append(part);
  row.append(body);
  chatLog.append(row);
  while(chatLog.children.length>12)chatLog.firstChild.remove();
}
// Yazılan komuta örnek yanıt verir. Discord'a istek göndermez.
// Çağıran: hints, sayfa açılışı.
// Kullandığı: normalize, shortcut, lookup, line.
function answer(raw){
  const typed=raw.trim();
  if(!typed)return;
  line(false,make("div",typed));
  const token=normalize(typed.split(/\s+/)[0]);
  const name=typed.startsWith("!")?shortcut(typed):guide.find(([n])=>normalize(n)===token)?.[0];
  if(!name)line(true,make("div",typed.startsWith("!")?"Bu kısayolu tanımıyorum. !yardım veya !top dene.":"Bu komutu tanımıyorum. /yardım yazıp hepsine bakabilirsin."));
  else if(replies[name]){
    const [file,width,height,alt]=replies[name], image=make("img","","reply");
    Object.assign(image,{src:"gallery/"+file+".webp",width,height,alt});
    line(true,image);
  }else{
    const [,,desc,args]=guide.find(([n])=>n===name), link=make("a",name==="casino"?"Masaya otur":"Rehberde aç");
    link.href=name==="casino"?"#oyunlar":"#kesfet";
    if(name!=="casino")link.addEventListener("click",()=>{topicFilter.value="";shortOnly.checked=false;input.value="/"+name;lookup();});
    const example=make("div");
    example.append(make("code",("/"+name+" "+args).trim())," ",link);
    line(true,make("div",words[name]||desc),example);
  }
  chatLog.scrollTop=chatLog.scrollHeight;
}
// Sohbet kutusunun altında yazıya uyan komutları önerir.
// Çağıran: sayfa açılışı.
// Kullandığı: normalize, answer.
function hints(){
  const raw=chatInput.value.trim(), q=normalize(raw);
  const names=!q?STARTERS:raw.startsWith("!")?Object.keys(aliases).filter(n=>normalize(n).startsWith(q)||aliases[n].some(a=>a.startsWith(q))).map(n=>"!"+n):guide.map(([n])=>"/"+n).filter(n=>normalize(n).startsWith(q));
  chatHints.replaceChildren(...names.slice(0,7).map(name=>{
    const button=make("button",name);
    button.type="button";
    button.addEventListener("click",()=>{answer(name);chatInput.value="";hints();});
    return button;
  }));
}
pick("#chatForm").addEventListener("submit",e=>{e.preventDefault();answer(chatInput.value);chatInput.value="";hints();});
chatInput.addEventListener("input",hints);
hints();answer("/kullanıcıbilgi");answer("!b");
chatLog.scrollTop=0;

// ---- İsim rengi
const paintName=pick("#paintName"), paintShow=pick("#paintShow"), swatches=pick("#swatches");
// Seçilen isim rengini örnek ada uygular ve kodunu yazar.
// Çağıran: sayfa açılışı.
function paint(name){
  paintShow.style.color=palette[name];
  for(const button of swatches.children)button.setAttribute("aria-pressed",String(button.title===name));
  pick("#paintInfo").textContent=name+", "+palette[name].toUpperCase();
}
for(const [name,code] of Object.entries(palette)){
  const button=make("button");
  button.type="button";button.title=name;button.setAttribute("aria-label",name);
  button.style.setProperty("--c",code);
  button.addEventListener("click",()=>paint(name));
  swatches.append(button);
}
paintName.addEventListener("input",()=>{paintShow.textContent=paintName.value.trim()||"Deniz";});
paint("Turkuaz");

// ---- Panel ekranları
const shot=pick("#shot"), shotLink=pick("#shotLink"), viewer=pick("#viewer");
for(const button of document.querySelectorAll("#shots button")){
  button.addEventListener("click",()=>{
    for(const other of button.parentElement.children)other.setAttribute("aria-pressed",String(other===button));
    shotLink.href=shot.src="gallery/panel-"+button.dataset.shot+".webp";
    shot.alt="Web paneli, "+button.querySelector("b").textContent;
  });
}
// Uzun iframe içinde pencere ekranın dışında açılırdı. Orada bağlantı yeni sekmeye gider.
if(!embedded&&viewer.showModal){
  shotLink.addEventListener("click",e=>{
    if(e.ctrlKey||e.metaKey||e.shiftKey)return;
    e.preventDefault();
    pick("#viewerImage").src=shot.src;pick("#viewerImage").alt=shot.alt;viewer.showModal();
  });
  viewer.addEventListener("click",e=>{if(e.target===viewer)viewer.close();});
  pick("#viewerClose").addEventListener("click",()=>viewer.close());
}

// Panellerin içindeki ışık imleci izler. Dokunmatik ekranda çalışmaz.
if(matchMedia("(hover:hover)").matches)document.addEventListener("pointermove",e=>{
  const panel=e.target.closest?.(".lit");
  if(!panel)return;
  const box=panel.getBoundingClientRect();
  panel.style.setProperty("--x",e.clientX-box.left+"px");
  panel.style.setProperty("--y",e.clientY-box.top+"px");
});

const login=query.get("login");
if(login){
  const notice=pick("#notice");
  notice.textContent=login==="denied"?"Bu hesabın panel erişimi yok. Girişi sunucu sahibi açar.":"Oturum sona erdi veya giriş tamamlanamadı. Discord ile tekrar giriş yapabilirsin.";
  notice.hidden=false;history.replaceState(null,"","/");
}
