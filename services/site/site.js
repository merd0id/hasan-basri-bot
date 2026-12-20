"use strict";
const categories=[
  [["yardım","Komut rehberi","Komutları konuya göre gez ve kullanım örneklerini gör."],["kayıt","Topluluğa katıl","Başvurunu gönder, durumunu takip et ve isim rengini seç."],["kullanıcıbilgi","Profiline bak","XP ilerlemeni, sunucu sıranı ve Basri Coin bakiyeni gör."]],
  [["oyuncuara","Takımını kur","Oyun arkadaşları aradığını sunucuya duyur."],["oda","Odanı yönet","Özel ses odanın ayarlarını düzenle."],["odadavet","Arkadaşını çağır","Arkadaşını özel odana davet et."]],
  [["seviye","İlerlemeni izle","Sıradaki seviyeye kaç XP kaldığını gör."],["günlük","Günlük ödül","Ödülünü al veya yeni ödüle kalan süreyi öğren."],["market","Marketi gez","Basri Coin ile alabileceğin ürünleri incele."]],
  [["kayıtlar","Başvuruları incele","Bekleyen başvuruları kayıt masasında değerlendir."],["filtre","Filtreleri yönet","Sohbet kurallarını ve engellenen alan adlarını düzenle."],["ayarlar","Kayıtları bağla","Log kanallarını seç ve izinleri denetle."]]
];
const cards=document.querySelector("#cards"), buttons=[...document.querySelectorAll(".tabs button")];
function show(n){
  buttons.forEach((b,i)=>b.setAttribute("aria-pressed",String(i===n)));
  cards.replaceChildren(...categories[n].map(([cmd,title,text])=>{
    const card=document.createElement("article");
    for(const [tag,val] of [["code","/"+cmd],["h3",title],["p",text]]){
      const node=document.createElement(tag);node.textContent=val;card.append(node);
    }
    return card;
  }));
}
buttons.forEach((b,i)=>b.addEventListener("click",()=>show(i)));show(0);
// catalog:start
const guide = [
  [
    "kur",
    "İlk adımlar",
    "Dolar, euro, Bitcoin ve altın onsu için tarihli günlük TL değerleri.",
    "",
    "USD, EUR, BTC ve altın onsu için günlük TL karşılığını gösterir. Kaynağın tarihini kontrol et."
  ],
  [
    "qr",
    "İlk adımlar",
    "Yazdığın metni QR kodlu bir PNG dosyasına dönüştürür.",
    "metin:Oyun gecesi",
    "Kod botta üretilir. Özel bilgileri veya parolaları Discord’a yazma."
  ],
  [
    "hesap",
    "İlk adımlar",
    "Ondalık sayılar ve parantezlerle işlem yapar.",
    "ifade:(50 + 25) * 3",
    "Dört işlem, parantez, yüzde işaretiyle kalan ve çift yıldızla tam sayı üssü kullan."
  ],
  [
    "yardım",
    "İlk adımlar",
    "Yetkine uygun komutları ve kullanım örneklerini gösterir.",
    "",
    "Konu ve komut seç veya Ara ile örnek bul. Onaylı üyeler İsim rengi düğmesinden paleti açabilir."
  ],
  [
    "ping",
    "İlk adımlar",
    "Discord bağlantısının gecikmesini gösterir.",
    "",
    "Yanıt gecikiyorsa ilk kontrolü bununla yap."
  ],
  [
    "botbilgi",
    "İlk adımlar",
    "Sürümü ve çalışma süresini gösterir.",
    "[düzenle]",
    "Tek sunucuda kurucu, Profili düzenle ile durumu, durum metnini ve açıklamayı değiştirebilir."
  ],
  [
    "sunucubilgi",
    "İlk adımlar",
    "Üye ve kanal sayısını gösterir.",
    "",
    "Aktif üye sayacındaki toplam, botları da içerir."
  ],
  [
    "kullanıcıbilgi",
    "İlk adımlar",
    "Profil kartını, avatarı ve sunucudaki ilerlemeyi gösterir.",
    "üye:@Deniz",
    "Profilde Aktivite, Rozetler, Sezon ve Ekonomi sekmelerini kullan. /kart ile animasyonu aç."
  ],
  [
    "topluluk",
    "Sohbet ve etkinlik",
    "Öneri sun, bu kanaldaki mesajları yıldızla veya etkinlik katılımını incele.",
    "işlem:öneri metin:Oyun gecesi yapalım",
    "Yıldız ve katılım için mesaj kimliğini gir. Pano yalnızca bulunduğun kanalı gösterir."
  ],
  [
    "hatırlat",
    "Sohbet ve etkinlik",
    "Özel mesajla hatırlatıcı kur, listele veya iptal et.",
    "işlem:kur dakika:30 mesaj:Etkinlik",
    "DM açık olmalı. Liste ile numarayı bul, iptal ile sil."
  ],
  [
    "afk",
    "Sohbet ve etkinlik",
    "Uzakta durumunu kaydeder. Boş gönderirsen kaldırır.",
    "sebep:Moladayım",
    "Döndüğünde /afk komutunu sebep girmeden çalıştır."
  ],
  [
    "oyuncuara",
    "Sohbet ve etkinlik",
    "30 dakika boyunca katılım düğmeli ekip ilanı açar.",
    "oyun:Valorant kişi:5",
    "Kadro dolunca ilan sahibi takım dağıtabilir. Katıl ve Hazırım düğmelerini kullan. Herkes hazır olunca ilan sahibi ekip odası açabilir."
  ],
  [
    "oylama",
    "Sohbet ve etkinlik",
    "İki seçenekli bir saatlik oylama başlatır.",
    "soru:Ne zaman oynayalım? birinci:20.00 ikinci:21.00",
    "İki seçeneğe de aynı saat dilimini uygula."
  ],
  [
    "etkinlik",
    "Sohbet ve etkinlik",
    "Yetkili, bu kanalda tarihli bir oyun etkinliği duyurur.",
    "başlık:Oyun gecesi dakika:60",
    "Katılım yanıtlarını /topluluk işlem:katılım ile kontrol et."
  ],
  [
    "kayıt",
    "Üyelik başvuruları",
    "Üyeliğe başvur veya başvuru durumunu takip et.",
    "",
    "Oyun adı ve kural onayı zorunlu. Oyunlar, platformlar ve renk isteğe bağlı. Onaydan sonra /renk ile renk seç."
  ],
  [
    "kayıtlar",
    "Üyelik başvuruları",
    "Yetkili kayıt masasını aç ve bekleyen başvuruları incele.",
    "",
    "Bekleyen başvuruyu açıp formu incele. Karar vermeden önce doğru üyeyi seçtiğini kontrol et."
  ],
  [
    "onayla",
    "Üyelik başvuruları",
    "Sunucudaki üyeye önceden belirlenmiş Üye rolünü verir.",
    "üye:@Deniz",
    "Bekleyen form varsa başvuruyu /kayıtlar üzerinden değerlendir."
  ],
  [
    "kayıtraporu",
    "Üyelik başvuruları",
    "Onaylanan kayıtları yetkiliye göre sıralar veya üye geçmişini gösterir.",
    "üye:@Deniz",
    "Yetkililerin onay sayılarını karşılaştırmak için üyeyi boş bırak."
  ],
  [
    "webpanel",
    "Sunucu ayarları",
    "Yönetim paneli bağlantısını veya yerel giriş kodunu gösterir.",
    "",
    "Kurucu HTTPS paneline Discord ile girebilir. Yerel erişim için SSH tünelini kullan. Tek kullanımlık kod iki dakika, oturum 15 dakika geçerlidir. Kodu paylaşma."
  ],
  [
    "komutayar",
    "Sunucu ayarları",
    "Slash komutuna ek rol veya kanal sınırı koy. Kurucu muaftır.",
    "komut:oyun işlem:ayarla kanal:#oyun",
    "Komutun mevcut izinlerini daraltır. Rol ve kanal birlikte seçilirse ikisi de gerekir. Sıfırla ile kaldır."
  ],
  [
    "kurulum",
    "Sunucu ayarları",
    "Sunucu sahibi moderatör ve onaylı üye rollerini belirler.",
    "moderatör:@Moderatör üye:@Üye",
    "Rol sırasını yukarıdan aşağıya Bot > Moderatör > Kayıt yetkilisi > Üye > Kayıtsız olarak düzenle."
  ],
  [
    "ayarlar",
    "Sunucu ayarları",
    "Sunucu sahibi bot ayarlarını görüntüler veya değiştirir.",
    "kayıt_kanalı:#özel-log koruma:True",
    "Önce boş çalıştırarak ayarları gör. İşlem kayıtları için yalnızca yetkililerin okuyabildiği bir kanal seç."
  ],
  [
    "panel",
    "Sunucu ayarları",
    "Sunucu sahibi sistemleri ve ek özellikleri yönetir.",
    "",
    "Kurucu denetim:True ile rol, izin ve log hedeflerini kontrol edebilir. Ek özellik anahtarları temel komutları kapatmaz."
  ],
  [
    "karşılama",
    "Kayıt kurulumu",
    "Katılım mesajını ve özel mesajı ayarla. Kanal vermeden kapat.",
    "kanal:#giriş dm:True",
    "Metinde {üye} ve {sunucu} kullan. Kapatmak için kanal vermeden çalıştır."
  ],
  [
    "kayıtkur",
    "Kayıt kurulumu",
    "Kayıt sihirbazını açar veya seçilen kanal ve rolleri elle bağlar.",
    "",
    "Parametresiz aç, rolleri ve kanal izinlerini incele. Yeni gelenlere Kayıtsız seçeneğini ayarla, Kur / Onar ile uygula ve paneli yayımla. Elle kurulum için /kurulum sonrası dört kanal ve iki rol seç."
  ],
  [
    "kayıtpaneli",
    "Kayıt kurulumu",
    "Kurucu, kayıt panelini önizler veya kayıt kanalında yayımlar.",
    "yayımla:True",
    "Önce /kayıtpaneli ile önizle. Örneği yalnızca yayıma hazır olduğunda kullan. Kayıtsız hesabıyla /kayıt akışını dene."
  ],
  [
    "uyar",
    "Uyarı ve kısıtlama",
    "Uyarıyı kaydeder ve üyeye özel mesaj göndermeyi dener.",
    "üye:@Deniz sebep:Tekrarlanan reklam",
    "Özel mesaj kapalı olabilir. Kaydı /sicil ile kontrol et."
  ],
  [
    "uyarısil",
    "Uyarı ve kısıtlama",
    "Sunucu sahibi bir uyarıyı geçmişi koruyarak iptal eder.",
    "işlem:42",
    "Örnekteki sayıyı ilgili uyarının işlem numarasıyla değiştir. Üye kimliği kullanma."
  ],
  [
    "sustur",
    "Uyarı ve kısıtlama",
    "Üyeyi kısıtlar. Doğrulanmış tekrarlı içerik ihlalinde 7 gün seçilebilir.",
    "üye:@Deniz dakika:15 sebep:Sohbette taşkınlık",
    "Süre dakika cinsindendir. Devam eden işlemleri /cezalar ile kontrol et."
  ],
  [
    "susturmakaldır",
    "Uyarı ve kısıtlama",
    "Üyenin iletişim kısıtlamasını kaldırır.",
    "üye:@Deniz sebep:İtiraz kabul edildi",
    "Erken kaldırma gerekçesini kayda geçir."
  ],
  [
    "at",
    "Üyelik yaptırımları",
    "Üyeyi sunucudan çıkarır.",
    "üye:@Deniz sebep:Tekrarlanan kural ihlali",
    "Üye geçerli bir davetle geri dönebilir. İşlemden önce hedefi doğrula."
  ],
  [
    "yasakla",
    "Üyelik yaptırımları",
    "Üyeyi mesajlarını silmeden yasaklar.",
    "üye:@Deniz sebep:Israrlı spam",
    "Üyenin geri dönüşü için yasağın kaldırılması gerekir. Eski mesajlar kalır."
  ],
  [
    "yasakkaldır",
    "Üyelik yaptırımları",
    "Sunucu sahibi bir kullanıcının yasağını kaldırır.",
    "üye_kimliği:123456789012345678 sebep:İtiraz kabul edildi",
    "Gerçek kullanıcı kimliğini gir. Yasağın kalkması üyeyi kendiliğinden sunucuya geri getirmez."
  ],
  [
    "isimdeğiştir",
    "Moderasyon kayıtları",
    "Üyenin bu sunucudaki takma adını onayla değiştir.",
    "üye:@Deniz isim:Deniz sebep:Üye talebi",
    "Takma adı değiştirmeden önce hedefi doğrula. Botun Takma Adları Yönet izni gerekir."
  ],
  [
    "geçmiş",
    "Moderasyon kayıtları",
    "Son 8 işlemi gösterir. Ayrılan üyeler için kimlik numarası girilebilir.",
    "üye_kimliği:123456789012345678",
    "Genel geçmiş için boş çalıştır. Ayrılmış birini ararken Discord kullanıcı kimliğini kullan."
  ],
  [
    "sicil",
    "Moderasyon kayıtları",
    "Üye için son sekiz işlem ve gerekçelerini gösterir.",
    "üye:@Deniz",
    "İçerik incelemesi için vaka ve karar alanlarını birlikte seç. İptal edilen kayıtlar tekrara sayılmaz."
  ],
  [
    "notekle",
    "Moderasyon kayıtları",
    "Üyenin siciline sadece yetkililerin görebileceği bir not ekler.",
    "üye:@Deniz not:İtiraz incelendi",
    "Yalnızca gerekli bilgileri kaydet. Özel yazışmaları veya kişisel verileri ekleme."
  ],
  [
    "cezalar",
    "Moderasyon kayıtları",
    "Bot kayıtlarına göre devam eden son 20 cezayı gösterir.",
    "",
    "Tek bir üyenin geçmişi için /sicil kullan."
  ],
  [
    "kilitle",
    "Kanal yönetimi",
    "Bu kanalda herkes rolünün mesaj gönderme iznini kapatır.",
    "",
    "Hedef metin kanalında çalıştır. Özel rol izinleri olanlar hâlâ yazabilir."
  ],
  [
    "kilitaç",
    "Kanal yönetimi",
    "Botun değiştirdiği mesaj iznini eski durumuna döndürür.",
    "",
    "Kilitlediğin kanalda çalıştır. Ardından normal bir üyeyle yazma iznini kontrol et."
  ],
  [
    "yavaşmod",
    "Kanal yönetimi",
    "Metin kanalının mesaj aralığını ayarlar.",
    "saniye:10",
    "Örnekte üyeler iki mesaj arasında 10 saniye bekler. Kapatmak için 0 gir."
  ],
  [
    "temizle",
    "Kanal yönetimi",
    "Kapsama göre kanal geçmişini önizle ve iki onayla temizle.",
    "",
    "Kapsam seç, sayıyı incele ve iki kez onayla. Sabitlenmiş mesajlar korunur. Tekrar /temizle ile ilerlemeyi aç veya durdur."
  ],
  [
    "baskın",
    "Koruma ve acil durum",
    "Toplu giriş uyarısının eşiğini ve isteğe bağlı acil durumu ayarla.",
    "eşik:10 saniye:30 acil:False",
    "Toplu katılımda önce uyarı ile dene. Acil durumdan çıkmak için /acildurum etkin:False kullan."
  ],
  [
    "filtre",
    "Koruma ve acil durum",
    "Sohbet ve yetişkin içerik filtrelerini ayarlar. NSFW denetimi bağımsızdır.",
    "büyükharf:80 emoji:8 bağlantı:True",
    "Parametresiz /filtre paneli açar. Yetişkin sitelerini engellemek için özel moderasyon kanalını bağla ve Kaldır seç. Görsel ve video taranmaz."
  ],
  [
    "güvenlik",
    "Koruma ve acil durum",
    "Bir yetkilinin 60 saniyedeki aynı tür işlem sayısı için uyarı sınırı belirler.",
    "tür:kanal limit:3",
    "Botun denetim kaydını okuyabilmesi gerekir. 0 seçilen türün uyarısını kapatır."
  ],
  [
    "korumaayar",
    "Koruma ve acil durum",
    "Sohbet sınırlarını ve yetkili limitinde botun acil duruma geçmesini ayarlar.",
    "etiket:5 hız:6 tekrar:3 acil:False",
    "Otomatik acil durum seçeneğini açmadan önce /güvenlik sınırlarını gözlemle."
  ],
  [
    "acildurum",
    "Koruma ve acil durum",
    "Bot üzerinden yeni üye onayını ve moderatör işlemlerini durdurur veya açar.",
    "etkin:True",
    "Yeni başvurular ve özel oda açılışları da etkilenir. Durum düzelince /acildurum etkin:False kullan."
  ],
  [
    "puanbilgi",
    "Seviye ve kart",
    "XP kazanma ve seviye kurallarını gösterir.",
    "",
    "Özgün mesajlarda 45 saniyelik aralığı gözet. Seste en az iki aktif, sağırlaştırılmamış katılımcı gerekir."
  ],
  [
    "seviye",
    "Seviye ve kart",
    "Seviyeni, XP ilerlemeni ve sunucu sıranı gösterir.",
    "üye:@Deniz",
    "Kendi kartını görmek için üye seçmeden çalıştır."
  ],
  [
    "kart",
    "Seviye ve kart",
    "Seviye kartının renk temasını seçer.",
    "tema:orman çerçeve:neon xp:#FFD580 çubuk:#99FFCC",
    "Kutup, lav ve galaksi için önce /satınal kullan. Profil kartını /kullanıcıbilgi ile gör."
  ],
  [
    "grafik",
    "Sıralamalar",
    "Son 7 veya 30 günün XP, mesaj veya ses grafiğini gösterir.",
    "gün:7 ölçüt:XP",
    "Son 7 veya 30 gün için kişisel ya da sunucu toplamlarını incele. Bugün henüz tamamlanmadı."
  ],
  [
    "sıralama",
    "Sıralamalar",
    "Dönem ve ölçüt seç, sıralamada gez veya kendi sırana git.",
    "dönem:Hafta ölçüt:Ses süresi tarih:2026-12-18",
    "Haftalık XP varsayılandır. Çok sayfalı listede Sıram ile yerini bul. Tarihi YYYY-AA-GG biçiminde, istediğin dönem içinden seç."
  ],
  [
    "enler",
    "Sıralamalar",
    "Dönemin XP, mesaj, ses ve aktif gün liderlerini gösterir.",
    "dönem:Gün tarih:2026-12-18",
    "Tarih seçmeden günlük liderlere bakabilirsin."
  ],
  [
    "istatistik",
    "Sıralamalar",
    "Son yedi günün mesaj ve tamamlanan ses oturumu sıralamasını gösterir.",
    "",
    "Son yedi UTC takvim günündeki ham sayılar, puanlı mesaj sıralamasından farklı olabilir."
  ],
  [
    "yılözeti",
    "Sıralamalar",
    "Dört kartta kendi yılını keşfet. Sadece sana görünür.",
    "yıl:2026",
    "Başka bir yıl için dört basamaklı yıl gir."
  ],
  [
    "puanayar",
    "Puan ve ödül ayarları",
    "Kurucu bir sohbet veya ses kanalında puan kazanımını açar ya da kapatır.",
    "kanal:#sohbet etkin:True",
    "Puan kazanılmasını istemediğin kanallarda False seç."
  ],
  [
    "xpayar",
    "Puan ve ödül ayarları",
    "Sonraki mesajların XP miktarını, muaf rolü ve seviye duyurularını ayarlar.",
    "puan:10 muaf:@Muaf kanal:#seviye mesaj:Tebrikler {üye}, seviye {seviye}!",
    "Önceki XP korunur. Ayarların tamamı yenilenir. Korumak istediğin alanları da doldur."
  ],
  [
    "seviyeödül",
    "Puan ve ödül ayarları",
    "Seviye, mesaj, ses dakikası veya boost için kozmetik rol tanımlar. Sıfırla kaldır.",
    "rol:@Deneyimli ölçüt:seviye eşik:10",
    "Sezon için geçen ayın sırasını (1–3), boost için 1 seç. Kaldırmak için 0 gir."
  ],
  [
    "otorol",
    "Roller ve isim rengi",
    "Yeni üyelere kozmetik rol ver. Rol vermeden kapat.",
    "rol:@Yeni",
    "Yalnızca Üye altında yetkisiz bir rol seç. Rol vermeden kapat."
  ],
  [
    "rolbilgi",
    "Roller ve isim rengi",
    "Rolün rengini, kimliğini, üye sayısını ve yetkilerini gösterir.",
    "rol:@Mavi",
    "Üyelere açmadan önce rolün yönetim izni taşımadığını kontrol et."
  ],
  [
    "roltanımla",
    "Roller ve isim rengi",
    "Kurucu, seçilebilir rolleri düzenler veya rol panelini yayınlar.",
    "rol:@Valorant etkin:True",
    "Kaldırmak için etkin:False kullan. Panel yayınlamak için yalnızca /roltanımla panel:True yaz."
  ],
  [
    "renk",
    "Roller ve isim rengi",
    "İsim rengini seç, değiştir veya varsayılana dön.",
    "",
    "İsim önizlemesini kontrol et, Uygula ile kaydet. Favorilerine renk ekleyebilirsin. Varsayılan ile renk tercihini kaldır. Daha üstteki renkli roller önceliklidir."
  ],
  [
    "rol",
    "Roller ve isim rengi",
    "İzin verilen oyun veya topluluk rolünü alır ya da bırakır.",
    "rol:@Valorant",
    "Aynı rolü tekrar seçerek bırakabilirsin."
  ],
  [
    "rolyönet",
    "Rol dağıtımı ve tag",
    "Kurucu kozmetik rol verir veya kaldırır. Toplu işlemler en fazla 50 üye.",
    "rol:@Mavi işlem:ver üye:@Deniz",
    "Tek kişide dene. Toplu dağıtımda onaydan önce rolü ve kişi sayısını doğrula."
  ],
  [
    "tag",
    "Rol dağıtımı ve tag",
    "Kullanıcı adında belirli metin olanlara kozmetik rol verir. Boş göndererek kapat.",
    "metin:HB rol:@HB",
    "Kullanıcı adındaki metin eşleşir. Discord sunucu etiketi bu ayardan bağımsızdır."
  ],
  [
    "taglılar",
    "Rol dağıtımı ve tag",
    "Tag kullanan üyeleri sayfa halinde listeler.",
    "sayfa:1",
    "Diğer üyeler için sayfa numarasını artır."
  ],
  [
    "sesyönet",
    "Ses odaları",
    "Ses kanalındaki üyeyi taşı veya bağlantısını kes.",
    "üye:@Deniz işlem:taşı kanal:Oyun sebep:Üye talebi",
    "Üye ve yetkili hedef kanalı görebilmeli ve bağlanabilmeli. Taşıma veya bağlantı kesme onay ister."
  ],
  [
    "odakur",
    "Ses odaları",
    "Özel oda oluşturma kanalını seçilen kategoriye kurar.",
    "kategori:Oyun Odaları",
    "Kurulan giriş kanalına katılarak özel odanı oluştur."
  ],
  [
    "oda",
    "Ses odaları",
    "Sahibi olduğun ses odasının adını, kapasitesini veya sahibini değiştirir.",
    "isim:Takım odası limit:5",
    "Sahipliği aktarırken devret alanından yeni sahibini seç."
  ],
  [
    "odadavet",
    "Ses odaları",
    "Kendi özel ses odana onaylı bir üyeyi davet eder.",
    "üye:@Deniz",
    "Hedef üyenin kayıt onayını kontrol et."
  ],
  [
    "odapaneli",
    "Ses odaları",
    "Özel odanda davetleri yönetir ve üye erişimini düzenler.",
    "",
    "Davetleri kilitlemek mevcut erişimleri kaldırmaz. Gerekirse üye erişimini ayrıca düzenle."
  ],
  [
    "sayaç",
    "Üye sayacı",
    "Otomatik adlandırılacak ses kanalını seç. Kaldır ile güncellemeyi durdur.",
    "kanal:Aktif Üye tür:aktif-toplam",
    "Mevcut ses kanalını seç. Örneğin Aktif Üye: 12 / 63 görünür. İlk sayı çevrimiçi, boşta ve meşgul kişileri kapsar. Tüm botlar üyelerle aynı kurallara göre sayılır. Güncelleme yaklaşık 5 dakikada bir yapılır. Diğer türlerde yaklaşık 10 dakika bekle. Rol sayacı için rolü de seç. Otomatik adlandırmayı durdurmak için aynı kanalda kaldır seç."
  ],
  [
    "davetayar",
    "Davetler",
    "Davet takibini, hedefini ve üyeye ek bonusu düzenler.",
    "etkin:True hedef:5",
    "Davet takibi için botun sunucuyu yönetme iznini ve üye olaylarına erişimini kontrol et."
  ],
  [
    "davetödül",
    "Davetler",
    "Net davet hedefine ulaşan üyelere otomatik kozmetik rol tanımlar.",
    "rol:@Davetçi",
    "Önce sıfırdan büyük hedef tanımla. Ödülü kaldırmak için rolü boş bırak."
  ],
  [
    "davetler",
    "Davetler",
    "Davet tahminlerini, ayrılanları, hedefi ve sıralamayı gösterir.",
    "",
    "Eşleşmeler tahminidir. Başka bir üyeyi sorgulamak yetkili erişimi gerektirir."
  ],
  [
    "doğumgünü",
    "Doğum günleri",
    "Bugün doğum günü olanları listeler veya gün ve ayını kaydeder. Silmek için 0 ve 0 gir.",
    "gün:14 ay:5",
    "14 Mayıs için yıl gerekmez. Sadece listeyi görmek için boş çalıştır."
  ],
  [
    "kutlama",
    "Doğum günleri",
    "Kutlama kanalı ve geçici rol ayarlar. Kanal vermeden kapat.",
    "kanal:#kutlama rol:@Bugün mesaj:İyi ki doğdun {üye}!",
    "Geçici rolü botun rolünün altında tut. Kanalı boş bırakmak kutlamayı kapatır."
  ],
  [
    "takvim",
    "Doğum günleri",
    "Yaklaşan 15 doğum gününü gösterir.",
    "",
    "Bugünkü liste için /doğumgünü kullan."
  ],
  [
    "çekiliş",
    "Çekiliş",
    "Ödül, süre ve isteğe bağlı katılım şartlarıyla çekiliş açar.",
    "ödül:Oyun kodu dakika:60 kazanan:2 limit:0",
    "Bir saat sonra iki kazanan seçilir. 0 katılımcı sınırını kaldırır."
  ],
  [
    "çekilişşart",
    "Çekiliş",
    "Aktif çekilişe tag, üyelik yaşı, mesaj ve ses koşulları ekler.",
    "kimlik:123456789012345678 tag:HB gün:7",
    "Çekilişin açıldığı kanalda gerçek kimliği gir. Yeni şartlar sonraki katılımları etkiler."
  ],
  [
    "çekilişyönet",
    "Çekiliş",
    "Çekilişleri listeler, düzenler, bitirir veya katılımcıları gösterir.",
    "işlem:katılanlar kimlik:123456789012345678",
    "Kimliği bulmak için işlem:liste seç. Yeniden seçim aynı kanalda 7 gün içinde yapılır. Önceki kazananlar dışarıda kalır."
  ],
  [
    "destekkur",
    "Destek kurulumu",
    "Bu kanala destek paneli kurar. Süre bitiminde talep kanalı silinir.",
    "saat:48 kategoriler:Teknik destek,Öneri",
    "Paneli hedef metin kanalında kur. 1–20 kategoriyi virgülle ayır. Varsayılan süre 48 saattir. Süre dolunca mesajlar da silinir."
  ],
  [
    "destekrol",
    "Destek kurulumu",
    "Yeni taleplere ek kategori yetkilisi tanımlar. Rolü boş bırakarak kaldır.",
    "kategori:Teknik destek rol:@Teknik",
    "Paneldeki kategori adını aynen yaz. Yetkili rolünü Üye rolünün üstüne taşı."
  ],
  [
    "destekayar",
    "Destek kurulumu",
    "Yetkili üstlenme süresi ve talep yönetim seçeneklerini düzenler.",
    "dakika:15 işlem:uzat etkin:True",
    "Dakika üstlenme süresidir. 0 süre sınırını kaldırır. Kanal ömrü için /destekkur kullan."
  ],
  [
    "destek",
    "Destek talepleri",
    "Özel bir destek talebi açar. Süre sonunda kanal silinir.",
    "konu:Teknik destek",
    "Paneldeki kategori adını kullan. Açık talebin varsa önce o kanala dön."
  ],
  [
    "talep",
    "Destek talepleri",
    "Bu destek kanalını yönetir. Kapatma kanalı siler.",
    "işlem:kapat",
    "Kapatmayı onaylarsan kanal ve mesajları silinir. Talep sahibi kapatabilir. Diğer işlemler yetkililere ayrılmıştır."
  ],
  [
    "destekpuan",
    "Destek talepleri",
    "Son 30 gündeki son kapalı talebine bir kez puan ver.",
    "puan:5",
    "Talep kapandıktan sonra 1 ile 5 arasında puan seç."
  ],
  [
    "destekraporu",
    "Destek talepleri",
    "Son 30 gündeki kapatılan talepleri ve ortalama puanı gösterir.",
    "",
    "Puan ortalamasını kapanan talep sayısıyla birlikte değerlendir."
  ],
  [
    "görev",
    "Basri Coin",
    "Bugünkü üç galibiyet görevini kontrol et ve 25 Basri Coin al.",
    "",
    "Günde üç galibiyet kazan. Haftalık sandık için beş galibiyet ve üç günlük ödül topla."
  ],
  [
    "bakiye",
    "Basri Coin",
    "Basri Coin bakiyeni ve oyun istatistiğini gösterir. Gerçek para değeri yoktur.",
    "",
    "Yatır ve Çek ile bankanı yönet. Hesap hareketleri son 10 işlemi gösterir."
  ],
  [
    "günlük",
    "Basri Coin",
    "Her 24 saatte bir 50 Basri Coin al.",
    "",
    "Son ödülünden 24 saat sonra tekrar alabilirsin. Kalan süreyi görmek için /günlük yaz."
  ],
  [
    "çalış",
    "Basri Coin",
    "Saatte bir 15 Basri Coin kazan.",
    "",
    "Günlük ödülden ayrı olarak kullanabilirsin."
  ],
  [
    "transfer",
    "Basri Coin",
    "Sunucudaki başka bir üyeye Basri Coin gönderir.",
    "üye:@Deniz miktar:25",
    "Göndermeden önce alıcıyı ve miktarı doğrula."
  ],
  [
    "zenginler",
    "Basri Coin",
    "Sunucunun en yüksek on bakiyesini gösterir.",
    "",
    "Kendi bakiyen için /bakiye kullan."
  ],
  [
    "market",
    "Tema mağazası",
    "Kart temalarını ve fiyatlarını gösterir.",
    "",
    "Satın almadan önce fiyatı /bakiye ile karşılaştır."
  ],
  [
    "satınal",
    "Tema mağazası",
    "Kendine veya başka bir üyeye marketten kart teması al.",
    "tema:kutup",
    "Güncel indirim için /market yaz. Hediye etmek için alıcı seç. /kart ile etkinleştir."
  ],
  [
    "envanter",
    "Tema mağazası",
    "Sahip olduğun temaları ve son on bakiye işlemini görüntüler.",
    "",
    "Tema ve sandık unvanını menüden seç. Son on hareketini incele."
  ],
  [
    "oyun",
    "Oyunlar",
    "Zarda tek veya çift seç, bahsini belirle. Doğru tahminde bahsin iki katını al.",
    "tür:zar tahmin:tek bahis:20",
    "Zarda tek veya çift seç. Bahis 1–100.000 Basri Coin, varsayılan 5. Doğru tahminde ödeme 2 kat. İki zar için toplam 2–12 seç. XOX için kareye bas. Sudoku için zorluk seç. Oyuna /hamle ile devam et. 15 dakika hareketsiz kalırsan oyun sona erer."
  ],
  [
    "hamle",
    "Oyunlar",
    "Oyuna devam et. Boş göndererek durumu gör veya bırak yaz.",
    "seçim:tek",
    "Zar için tek veya çift, para için yazı veya tura, asmaca için tek harf, kelime için tam tahmin gir. Taş-kağıt-makas için taş, kağıt veya makas yaz. Sudoku için satır sütun rakam gir (2 3 7). Mayında 1–25 veya 1–100 arasında kare seç ve 10 güvenli kare aç. Çıkmak için /hamle seçim:bırak kullan."
  ],
  [
    "arena",
    "Oyunlar",
    "Düello başlat, turnuva kur veya aylık sıralamayı aç.",
    "tür:düello rakip:@Deniz",
    "Turnuva için 4 veya 8 kişi seç. Sezon puanları her ay yenilenir."
  ]
];
// catalog:end
const input=document.querySelector("#lookup"), results=document.querySelector("#results");
const normalize=s=>s.toLocaleLowerCase("tr").normalize("NFD").replace(/[\u0300-\u036f]/g,"").replaceAll("ı","i").replace(/[^a-z0-9]/g,"");
function lookup(){
  const q=normalize(input.value);
  results.replaceChildren();
  if(!q)return;
  const exact=name=>normalize(name)===q||(name==="renk"&&["renk","renkal","isimrengi"].includes(q));
  const matches=guide.filter(([name,topic,desc])=>exact(name)||normalize(name+" "+topic+" "+desc).includes(q));
  matches.sort(([a],[b])=>Number(exact(b))-Number(exact(a)));
  results.textContent=matches.length?matches.length+" komut bulundu. Kullanım için birini aç.":"Komut bulunamadı. Örneğin renk veya ses yaz.";
  for(const [name,topic,desc,args,tip] of matches){
    const item=document.createElement("details");
    for(const [tag,value] of [["summary","/"+name+" · "+topic],["p",desc],["code",("/"+name+" "+args).trim()],["p",tip]]){
      const node=document.createElement(tag);node.textContent=value;item.append(node);
    }
    results.append(item);
  }
}
input.addEventListener("input",lookup);
const login=new URLSearchParams(location.search).get("login");
if(login){
  const notice=document.querySelector("#notice");
  notice.textContent=login==="denied"?"Bu panel yalnızca Discord sunucusunun sahibine açık.":"Oturum sona erdi veya giriş tamamlanamadı. Discord ile tekrar giriş yapabilirsin.";
  notice.hidden=false;history.replaceState(null,"","/");
}
