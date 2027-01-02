# Discord kullanım rehberi

[← Ana sayfa](../README.md) · [Topluluk sistemleri](topluluk.md)

## Kullanım

- /uyar, /sustur (moderatör için en fazla 1 gün, [tekrarlı içerik ihlalinde](icerik-denetimi.md) 1 hafta, yönetici ve kurucu için 1 hafta), /at ve /yasakla tek hedef ve gerekçe ister. /yasakla süre ile geçici yasak verir, süre yazılmazsa yasak kalıcıdır. Kurucu veya yönetici /yasakkaldır ile yasağı kaldırabilir. Panelden yönetici rolü seçilen sunucuda /at ve /yasakla moderatöre kapanır.
- /sicil işlemleri sekizerli sayfalarla gösterir, menüden tür seçilir. Üye seçerek veya ayrılan kişinin kimliğini üye_kimliği alanına yazarak filtrele. Yanıtları yalnızca komutu kullanan görür. Uyarıda ayrıca üyeye özel mesaj gönderilmeye çalışılır. Yasaklama ve atma işlemlerinde 35 saniye içinde onay gerekir.
- Atma, yasaklama ve susturma toplamı moderatör başına 10 dakikada 3, 24 saatte 6. Sunucu genelinde 10 dakikada 5, 24 saatte 10. Kurucu limitlerden muaftır ancak işlemleri toplamda sayılır. Başarısız girişimler de sayılır. Moderatör başına tüm kayıtlı işlemler için dakikada 5 sınırı vardır.
- bot.sqlite3 yerel ayarları, kullanıcı kimliklerini ve işlem gerekçelerini tutar. Otomatik silme yoktur. Hassas bilgi yazma. Bekliyor veya belirsiz durumunda Discord denetim kaydını kontrol et.

## Komutlar ve ek izinler

- Herkes /yardım, /ping, /botbilgi, /sunucubilgi, /kullanıcıbilgi ve /istatistik kullanabilir. Yardım listesinde görünen yönetim komutları çalıştırılırken yetki denetlenir.
- /yetkili bekleyen bildirimleri, talepleri, itirazları ve başvuruları tek listede gösterir. İş menüden seçilir, aynı ekranda üstlenilir, sonuçlandırılır veya devredilir. Aynı ekrandan izin girilir ve ekibe not bırakılır. Bildirim kartındaki Üstlen düğmesi de aynı kaydı kullanır.
- Moderatörler /yetkili, /sicil, /notekle, /cezalar, /susturmakaldır ve /etkinlik kullanabilir. /etkinlik kanala başlangıç zamanı içeren duyuru yollar. /cezalar botun bildiği son 20 aktif kaydı sebep, yetkili ve bitiş zamanıyla gösterir. Discord üzerinden elle kaldırılan cezalar ve eski sürümün süresiz kaydettiği kısıtlamalar farklı görünebilir.
- Kurucu veya yönetici /uyarısil ile uyarıyı geçmişte iptal edilmiş olarak işaretler. Yetkililerin uyarılarını yalnızca kurucu siler. Kurucu /ayarlar ile özel kayıt kanalını ve oda girişini seçer. Kayıt kanalını yalnızca yetkililerin ve botun görebileceği şekilde düzenle. Bot herkese açık kanala kayıt göndermez.
- /kilitle ve /kilitaç sadece @everyone mesaj iznini değiştirir. Ayrı izin verilen roller yazmaya devam edebilir. /kilitle ve /yavaşmod süre alırsa bitişte önceki duruma döner. /yavaşmod için Kanalları Yönet gerekir. /temizle için Mesaj Geçmişini Oku ve Mesajları Yönet gerekir. Silme kalıcıdır, sabitlenmiş mesajlar atlanır. `/temizle` ile önizleme menüsünü aç. Son 5 veya 10 mesaj, yarım saat, 1 saat, 1 gün, 1 hafta, 1/3/6/12 ay veya tüm geçmiş seçeneklerinden birini seç. `üye`, `tür` ve `içeren` alanlarıyla yalnızca eşleşen mesajları silebilirsin. `üye` ile `yer:Tüm kanallar` seçersen bütün kanallar taranır. İki onay gerekir. Devam eden işlemi aynı komutla görüntüleyip durdurabilirsin.
- /acildurum etkin:True botun moderatör işlemlerini ve yeni özel oda açılmasını durdurur. Kurucu işlemleri ve Discord üzerinden yapılan işlemler devam eder. Kapatmak için aynı komutta False seç.
- /oyuncuara ekip ilanı açar. İlan 30 dakika açık kalır, lider uzatabilir. `zaman` yazılırsa kadro o saatte etiketlenir. Düğmeler bot yeniden başlasa da çalışır. /oylama için Anket Oluştur gerekir. /afk durumu üyeyi etiketleyene ve /kullanıcıbilgi kartında görünür, üye mesaj yazınca kalkar. /doğumgünü gün ve ayı saklar. Karttaki **Tarihimi sil** kaydı kaldırır.
- Kurucu /roltanımla ile Üye rolünün altında yetkisiz oyun ve topluluk rollerini seçer. Onaylı kişiler /rol ile bu rolleri alıp bırakabilir. İsim rengini değiştirmek için /renk komutunu kullan veya /yardım → Tüm komutlar → İsim rengi düğmesini seç.
- Özel odalar için botun giriş kategorisinde Kanalları Yönet, Rolleri Yönet, Üyeleri Taşı, Bağlan ve Kanalları Görüntüle izinlerini kontrol et. Onaylı bir üye giriş kanalına katıldığında oda oluşturulur. Oda sahibi /odapaneli ile diğer onaylı üyelere erişim verir. Bot açıkken son üye ayrıldığında oda silinir.

## Sağ tık menüsü

Bilgisayarda üyeye veya mesaja sağ tıkla, telefonda basılı tut ve **Uygulamalar** bölümünü aç.

| Menü | Nerede? | Kim kullanabilir? | Sonuç |
| --- | --- | --- | --- |
| **Profili gör** | Üye | Herkes | `/kullanıcıbilgi` kartını açar. |
| **Sicili aç** | Üye | Moderatör veya kurucu | İşlem geçmişini sayfalarla gösterir. Sunucudan ayrılmış kişilerde de çalışır. |
| **Uyar** | Üye | Moderatör veya kurucu | Sebep sorar ve `/uyar` ile aynı kaydı açar. |
| **Sustur** | Üye | Moderatör veya kurucu | Süre ve sebep sorar, `/sustur` ile aynı kaydı açar. |
| **Yetkiliye bildir** | Mesaj | Herkes | Sebep sorar. Mesajın bağlantısını ve içeriğini moderasyon loguna gönderir. Sonuç bildirene özel mesajla gider. |
| **Yıldız ver / geri al** | Mesaj | Herkes | Başkasının mesajına yıldız verir, yeniden seçince geri alır. |
| **Etkinlik yanıtları** | Etkinlik duyurusu | Moderatör veya kurucu | Yanıt sayısını ve ilk 80 kişiyi gösterir. |

Discord menüleri herkese gösterir, yetki tıklandığında denetlenir. `/komutayar` ile `/uyar`, `/sustur`, `/sicil`, `/kullanıcıbilgi` veya `/topluluk` için koyduğun sınırlar karşılık gelen menüde de geçerlidir. Menüleri belirli rollerden gizlemek için **Sunucu Ayarları → Entegrasyonlar** bölümünü kullan.

**Yetkiliye bildir** için `/ayarlar` içinde özel bir moderasyon log kanalı seç. Bildirenin adı kartta görünür. Log erişimi olanlar kaynak kanalı göremeseler de metni okuyabilir. Yaş sınırlı kanalların metni, **NSFW içerik göster** kapalıysa karta eklenmez. Aynı mesaj bir kez, saatte en fazla 5 mesaj bildirilebilir.

### Bildirimi sonuçlandırma

Bildirim kartındaki düğmeleri moderatörler ve kurucu kullanır. Kurucu aynı işlemleri web panelindeki **Mesaj bildirimleri** sayfasından da yapabilir.

- **Uyar** ve **Sustur** formu açar, işlemden sonra bildirimi kapatır. Komutların yetki, hedef ve ceza sınırları geçerlidir.
- **Mesajı sil** bildirimi kapatmaz, ardından ceza verebilirsin. Botun o kanalda Mesajları Yönet izni gerekir. Moderatör, yetkililerin mesajını silemez.
- **Bildirimi kapat** ceza vermeden sonuçlandırır. Mesaj silindiyse sonuç *İşlem yapıldı*, silinmediyse *İhlal bulunmadı* olur.

Aynı mesajı birden fazla kişi bildirdiyse hepsi birlikte kapanır. Bildirenler sonucu özel mesajla öğrenir, verilen ceza yazılmaz. Moderatör kendi mesajıyla ilgili bildirimi sonuçlandıramaz. 12.16.0 öncesindeki kartlarda bu düğmeler yoktur.

## Turnuva, yayın bildirimi ve otomatik kurallar

**Turnuva** · Moderatör `/turnuva işlem:oluştur başlık:Hafta sonu kupası` ile kaydı açar. Takımlar için `takım:True` seç. Formu dolduran üye takım kaptanı sayılır. Kaptan **Kadro** düğmesiyle en fazla 9 takım arkadaşı ekler. `işlem:başlat` kura çeker ve her maç için özel başlık açar. Bunun için bota **Özel Alt Başlık Oluştur** ve **Alt Başlıklarda Mesaj Gönder** izinlerini ver. İzin yoksa veya `oda:False` seçildiyse maçlar aynı kanalda duyurulur. Kazanan **Biz kazandık**, rakibi **Rakip kazandı** düğmesine basar. İki taraf da kazandığını bildirirse yetkili `işlem:sonuç kazanan:@Deniz` ile karar verir. Yanlış sonuç, sonraki maç oynanana kadar `işlem:düzelt` ile değişir. Turnuva bittikten sonra değişmez. `üçüncülük:True` yarı finalde elenenleri eşleştirir ve ödül iki maç da bitince ödenir. En fazla 32 katılımcı ve sunucuda aynı anda bir turnuva olur. Basri Coin ödülünü yalnızca kurucu belirler ve şampiyona otomatik ödenir.

**Yayın bildirimi** · Kurucu `/yayınbildir işlem:ekle` ile en fazla 20 hesap ekler. Beş dakikada bir denetlenir, eski yayınlar duyurulmaz. YouTube için UC ile başlayan kanal kimliği gerekir. Twitch için [Twitch geliştirici konsolunda](https://dev.twitch.tv/console) uygulama oluştur, `TWITCH_CLIENT_ID` ve `TWITCH_CLIENT_SECRET` değerlerini yerelde `.env`, VPS’te `/etc/hasan-basri-bot/bot.env` dosyasına ekle ve botu yeniden başlat.

**Uyarı kademesi** · Kurucu `/cezalar uyarı:3 süre:1 saat` ile üçüncü uyarıda bir saatlik susturma tanımlar. `uyarı:5 ceza:yasakla` veya `ceza:çıkar` daha ağır bir kademe ekler. İptal edilmemiş uyarılar sayılır. `geçerlilik:30` ile 30 günden eski uyarılar sayılmaz, kayıtları silinmez. Tanımdan önceki uyarılar da dahildir. `süre:0` kademeyi kaldırır. Süren daha uzun kısıtlama değişmez. Otomatik susturma bot adına kaydedilir ve sunucunun toplam ceza sınırında sayılır.

**Yıldız panosu** · Kurucu `/topluluk işlem:pano-ayar kanal:#pano eşik:3` ile açar. Yazarın kendi yıldızı ve botlar sayılmaz. Panoyu görebilen bir rolün göremediği kanallar, özel konular ve yaş sınırlı kanallar atlanır. Kaynak mesaj silinince panodaki kart da silinir.

**Etkinlik** · `/etkinlik` duyurusu Discord Etkinlikler’e de eklenir. Bunun için bota **Etkinlik Oluştur** izni ver. İzin yoksa yalnızca kart gönderilir. `haftalık:True` yalnızca Discord etkinliğini tekrarlar, kart ve hatırlatma her hafta yeniden gönderilmez. **Katılacağım** diyenler başlangıçtan 15 dakika önce kanalda etiketlenir. 20 dakikadan yakın etkinlikte etiketleme başlangıçta yapılır.

**Yetkili koruması** · Kurucu `/korumaayar yetki_al:True` ile açar. 60 saniyede üç kanal veya rol silme, atma ya da yasaklama yapan yetkilinin yönetim izni veren rolleri alınır. `/güvenlik` ile başka sınır seçebilirsin. Sunucu sahibi ve `muaf` rolü etkilenmez. Botun **Rolleri Yönet** ve **Denetim Kaydını Gör** izinleri olmalı, rolü yetkili rollerinin üstünde durmalı. Kurucuya özel mesajla **Yetkileri geri ver**, **Yasakla** ve **Silinenleri geri kur** düğmeleri gelir. Geri kurulan kanallarda eski mesajlar bulunmaz.

**Market** · Kurucu, web panelindeki **Sunucu sistemleri** sayfasından en fazla 20 ürün ekler. Yalnızca yetki vermeyen, Üye rolünün altındaki roller satılabilir. Süreli rol bitince alınır, tekrar satın alınırsa süresi uzar.

## Log kanalları

1. Sunucu sahibi olarak `/ayarlar` yaz. **Kayıt kanalları** bölümünü kontrol et. Kanal oluşturmak tek başına bot ayarını değiştirmez.
2. **Eksik logları bağla** düğmesi `loglar` kategorisindeki `mesaj-log`, `üye-log`, `rol-log`, `ses-log`, `davet-log`, `bot-log`, `moderasyon-log`, `ticket-log` ve `sunucu-log` kanallarını arar. Önerileri inceleyip onayla. Aynı isimde birden fazla hedef, herkese açık kanallar, mevcut hedefler ve elle kapatılan türler atlanır.
3. **Yenile → Mesajlar → Test gönder** ile hedefe yazılabildiğini doğrula. Tür kapalıysa veya yanlış yere gidiyorsa **Mesajlar** altında özel metin kanalını elle seç.
4. Botun görebildiği normal bir kanalda örnek bir mesaj gönderip sil. Yalnız sana görünen komut yanıtlarını bu test için kullanma. Tekli silmede kanal ve mesaj kimliği, toplu silmede kanal ve adet kaydedilir. Metin önizlemesi için kurucu `/ayarlar → Mesajlar → Mesaj metni` seçeneğini açabilir. Önceki silmeler geriye dönük alınmaz.

Ayrılma kartındaki **Çıkış nedeni** botun kendi atma ve yasak işlemlerinden veya Discord denetim kaydından okunur. Son bir dakikada atma ya da yasak kaydı yoksa *Kendi ayrıldı* yazar. Yetkili ve varsa sebep de gösterilir. Bunun için botun **Denetim Kaydını Görüntüle** izni olmalıdır. İzin yoksa neden *Belirlenemedi* olarak görünür.

Log kartları olayı üstte tek cümleyle özetler, kısa bilgileri üç sütunda, uzun metinleri tam genişlikte gösterir. Üye, yetkili, mesaj ve dosya numaraları kartın alt satırında durur, oradan kopyalanabilir. Profil **Profil** düğmesiyle açılır. Kaydın zamanı alt satırda Discord'un kendi saatiyle görünür. Üye kartının başlığında üyenin adı ve resmi, altında kişi, zaman, kayıt, davet ve rol bilgileri bulunur. Boş bilgiler katılma kartında gösterilmez.

**Renkler** · Kırmızı yasaklama, atma ve güvenlik uyarısı, turuncu uyarı ve susturma, yeşil onay ve ceza kaldırma, gri silinen mesaj ve kapanmış ceza anlamına gelir.

**Birleşen silmeler** · Aynı kişinin aynı kanaldaki mesajları bir dakikadan kısa aralarla silinirse kayıtlar tek kartta toplanır. Bir kart en fazla 10 mesaj tutar. Eki veya eski sürümü olan mesajlar ayrı kart alır. Birleşen mesajlar `/logara` ile metninden bulunur.

**Toplu silmeler** · `/temizle` ve toplu silme kartı silinen metni kartın içinde gösterir. Metin sığmazsa kartta baş kısmı kalır, tamamı `mesaj.txt` olarak eklenir. Önbellekte metni bulunmayan mesajların sayısı ayrıca yazılır.

**Kaldırılan ceza** · Susturma, yasak veya uyarı kaldırılınca ilk kartı griye döner, başına kaldıran kişi ve zaman yazılır. Botun log kanalında **Mesaj Geçmişini Oku** izni olmalıdır. 90 günden eski ve 12.18.0 öncesindeki kartlar güncellenmez.

Silme bildirimleri için `ENABLE_EVENTS=1` gerekmez. Hedef kanal yalnızca yetkililere açık olmalı. Botun kanalı görme, mesaj gönderme ve bağlantı yerleştirme izinleri gerekir.

## İsteğe bağlı olay takibi

Varsayılan olarak ayrıcalıklı erişimler kapalıdır. Üye ve mesaj olayları için Developer Portal > Bot bölümünde Server Members Intent ve Message Content Intent açıldıktan sonra .env içine ENABLE_EVENTS=1 ekle ve yeniden başlat. Çevrimiçi üye sayaçları için ayrıca Presence Intent ve `ENABLE_PRESENCES=1` gerekir. Eski .env dosyan otomatik değişmez.

Olay takibi ile üye girişleri, rol değişiklikleri, silinen ve düzenlenen mesaj kimlikleri izlenir. İki günden genç hesaplar ve 30 saniyede 10 katılım için kayıt kanalına uyarı gider. Toplu girişler otomatik yasaklamaya neden olmaz. Ses hareketleri ayrıcalıklı erişim olmadan da izlenir. /istatistik son yedi UTC takvim günündeki mesaj adetlerini ve tamamlanan ses oturumlarını gösterir. Bot kapalıyken veri toplanmaz.

Mesaj silme ayrıca /ayarlar koruma:True ve Mesajları Yönet izni gerektirir. Discord davetleri, en az beş kullanıcı veya rol etiketi, sekiz saniyede üç aynı mesaj veya altı mesaj tetikler. Koruma açıkken bile kurucu ve belirlenen moderatörler muaftır. Önce test sunucusunda dene. Mesaj içeriği veritabanına yazılmaz.

## Seviye ve yıl özeti

Mesaj XP için ENABLE_EVENTS=1 ve yukarıdaki iki portal izni gerekir. Ses XP için konuşma kaydı veya ses paketleri gerekmez. Botun ilgili kanalları görebilmesi gerekir. PNG kartları için botun komut kanalında Dosya Ekle yetkisi olmalıdır. Kart gönderilemediğinde metin görünümü kullanılır.

| Komut | Kullanım |
| --- | --- |
| /seviye | Kendi kartın veya üye seçerek başka birinin toplam seviyesi |
| /sıralama | Gün, hafta, ay, yıl veya tüm zamanlarda XP, puanlı mesaj, ses süresi veya aktif gün sıralamasının ilk 10’u. İlk 10’da değilsen kendi sıran altta görünür, düğmelerle ölçüt değişir. ölçüt:Hepsinin liderleri her türün birincisini avatarıyla tek görselde gösterir, eşit puanlar aynı sırayı paylaşır |
| /yılözeti | Kişiye özel dört sayfa, istenirse geçmiş yıl. Geri ve İleri düğmeleri 5 dakika kullanılabilir. |
| /xpayar | Kurucu, puan_kanalı ve puan_açık alanlarıyla yeni puan kazanımını kapatabilir veya açabilir. Eski puanlar korunur. |
| /vakit | Seste ve yazıda bugün, bu hafta ve toplam geçen vakit, sıradaki basamak ve haftanın ilk üçü |
| /takviye | Nitro takviyesi kademesi, ayrıcalıklar ve kişisel rol |
| /puanbilgi | Üyelere kuralları gösterir. |

Dönemler Türkiye saatiyle gece yarısında başlar. Hafta pazartesi başlar. Örneğin /sıralama dönem:Ay ölçüt:XP tarih:2026-12-01 ile aralık ayı seçilir. Yıl özeti otomatik mesaj göndermez. Önceki yıl yerel veritabanından görüntülenebilir.

- Puan kazandıran mesaj 10 XP verir. Sunucu ve kullanıcı başına 45 saniye bekleme uygulanır. En az üç harf veya rakam gerekir. Bağlantılar, eğik çizgi veya ünlemle başlayan komutlar, bot ve webhook iletileri sayılmaz. Son altı ödüllü metnin tekrarı beş dakika boyunca bellekte kontrol edilir. Bu kontrol yeniden başlatıldığında sıfırlanır, 45 saniyelik sınır korunur.
- Aynı normal ses kanalında en az iki uygun kişi gerekir. Botlar, AFK odası, sağırlaştırılmış veya dinlemesi kapalı kişiler sayılmaz. Mikrofonu kapalı dinleyiciler sayılır. Ses içeriği kaydedilmez. Her 30 saniye 1 XP. Aktif oturumlar 20 saniyede bir ve ses durumu değişimlerinde kaydedilir. Bağlantı kesintileri, uyku ve kapalı süreler puanlanmaz. Ani kapanışta son aralık kaybolabilir.
- Başlangıç seviye 1. Seviye N için toplam 100 × (N−1)² XP gerekir. Dönemler bağımsız hesaplanır. Her dönem içinde 30 saniyeden kısa kalan ses artığı o dönem için aşağı yuvarlanır. Toplam seviye sıfırlanmaz.
- Varsayılan olarak botun erişebildiği kanallar açıktır. İstenmeyen kanalları /xpayar puan_kanalı:#kanal puan_açık:False ile kapat. /istatistik bütün mesajları ve ses süresini sayar, XP kurallarına göre filtrelenmez.
- rank_daily tablosunda sunucu ve üye kimliği, gün, puanlı mesaj adedi ve uygun ses saniyeleri saklanır. rank_last son puanlı mesajın kimliğini ve zamanını tutar. Metin ve ses içeriği saklanmaz. Yıllık karşılaştırma için kayıtlar otomatik silinmez. Eski ham sayımlar XP olarak aktarılmaz. bot.sqlite3 dosyasını bot kapalıyken düzenli olarak yedekle.

## Discord panelleri ve olay kayıtları

- /yardım yalnızca sana görünür. İlk ekranda yapmak istediğin işi seç, kalan adımları bot gösterir. Komut listesi için **Tüm komutlar** düğmesini aç. Orada ilk menüden konuyu, ikinci menüden komutu seç. **Ara** ile komut adı, konu veya açıklama içinde arama yapabilirsin. Örneğin `cekilis` yazarsan yetkin varsa `/çekiliş` kartı açılır. **Liste** seçili konuyu gösterir. **Başlangıç** ilk ekrana döner. **Kısayollar** düğmesi `!` ile yazabileceğin komutları, izinli kanalları ve sonucu kimin gördüğünü listeler. Metin komutları kapalıysa düğme görünmez. Kartta örnek kullanımı, zorunlu ve isteğe bağlı alanları ve ipuçlarını görürsün. Panel her seçimde rolünü ve özel oda ya da talep erişimini yeniden kontrol eder. Beş dakika işlem yapmazsan /yardım ile yeniden aç. Sunucuda kapalı özellikler listede görünebilir. Komutlar çalıştırıldığında kendi izin kontrollerini de yapar.
- /ayarlar komutunu parametresiz kullan. Kayıt türü seçip kanal seçiciden bir metin kanalı belirle. Değişiklik anında kaydedilir. Test gönder yalnızca seçili kanala bir deneme kartı yollar. Bu kaydı kapat o türün ortak kanala düşmesini de önler.
- Üye, moderasyon, mesaj, rol, ses, davet ve bot kayıtlarının hedefleri sunucuya özel olarak SQLite içinde saklanır. Davet olayları bağlantı oluşturma ve silmedir. Mesaj kayıtları içerik yerine kanal ve ileti kimliğini gösterir.
- /ayarlar kayıt_kanalı özel hedef tanımlanmayan türlerin ortak kanalıdır. kayıt_kapat seçeneği tüm hedefleri kaldırır. Kanal silinir veya izinleri uygunsuz hale gelirse ilgili kayıt başka kanala gönderilmez.
- Discord uygulama simgesini gösterir. Komutların anlamını ayırt etmek için açıklama başında, yardım menüsünde ve kartlarda ayrı emoji kullanılır.

## Kayıt merkezi

- Discord’un Sunucu Rehberi metinlerini bu akışa göre [Sunucu Rehberi metinleri](sunucu-rehberi.md) ile güncelle.
- /kayıt kişiye özel giriş veya durum kartı açar. Başvur düğmesiyle kurallar kabul edilir. Kullanıcı adı, yaş ve cinsiyet zorunludur. Oyunlar listeden seçilir. Oyun ve doğum tarihi isteğe bağlıdır. Birinci sayfadan sonra özet ekranındaki Devam et düğmesi ikinci sayfayı açar. Discord, bir form gönderildiğinde ikinci formu kendiliğinden açmaya izin vermez. İkinci sayfada isim rengi isteğe bağlı seçilir ve Gönder kayıt yetkilisi rolünü etiketler. Bildirim için rol etiketlenebilir olmalı veya botun bu kanalda rol etiketleme izni olmalıdır. Üye bekleyen talebini geri çekebilir. Geri çekme ve ret sonrasında beş dakika beklenir.
- Formda hata varsa Düzelt düğmesi yazılanları koruyarak formu yeniden açar. Bekleyen üye /kayıt ile sırasını ve olağan yanıt süresini görür. Onaylı üye aynı komutla renk, oyun rolü ve ekip düğmelerini açar.
- Kurucu /kayıtkur → Hatırlatma ile 1–168 saat seçer, 0 kapatır. Süresi dolan her başvuru için kayıt yetkilisi rolü inceleme kanalında bir kez etiketlenir. Düzeltme beklenen başvurular ve acil durum bunun dışındadır.
- /kayıtlar sunucu sahibi, Moderatör ve Kayıt Yetkilisi için sayfalı inceleme ekranıdır. Kayıt Yetkilisi rolü tek başına başka moderasyon komutlarını açmaz. Bekleyen talep varken /onayla yerine inceleme ekranı kullanılır.
- /üyekartı eski üyelerin isim, yaş, cinsiyet, doğum günü, oyun ve rengini elle yazar. Yalnızca sunucu sahibi kullanır. Kayıtsız üye kart kaydedilince üye olur. Panelde aynı form üye penceresindeki **Kartı düzenle** düğmesindedir.
- /onayla formu dolduramayan üyeyi elle kaydeder. Kayıt Yetkilisi, Moderatör ve sunucu sahibi kullanabilir. isim ve yaş takma adı ayarlar, not yalnızca yetkili kayıtlarında görünür. Kayıt; üye logunda, sonuç kanalında ve /kayıtraporu içinde yer alır. Rolü Kayıt Yetkilisiyle aynı veya daha üstte olan üyeyi yalnızca moderatör ya da sunucu sahibi kaydedebilir. Rol işlemi yarım kalırsa izni düzeltip komutu yeniden çalıştır.
- Rol sırası veya kurulum yüzünden başvuramayan üye, nedeniyle birlikte üye loguna yazılır. Aynı üye on dakikada bir kez loglanır.
- /kayıtpaneli kurucu önizlemesidir. yayımla seçeneği mevcut kartı günceller, silinmişse yenisini oluşturur. Sunucuya özel panel ve kanal kimlikleri bot.sqlite3 içinde saklanır. Panel düğmeleri bot yeniden başlatıldığında çalışmaya devam eder. Kişisel ekranlar zaman aşımına uğrarsa komutu yeniden kullan.
- Kurucu /kayıtkur → Onay DM’si ile {üye} ve {sunucu} içeren metni düzenler. /yardım otomatik eklenir. Giriş-çıkış logunu aç düğmesi yetkililere özel giriş-çıkış-log kanalını oluşturur veya mevcut güvenli kanalı kullanır. Üye denetim kayıtları devam eder.
- Başvuru ayrıntıları yetkili inceleme ekranında gösterilir. Onayda doğum tarihinin yalnızca gün ve ayı doğum günü takvimine (/doğumgünü ile aynı kayıt) eklenir. Kutlama için /kutlama ile kanal seçilmiş olmalıdır. Karardan sonra kullanıcı adı, yaş, cinsiyet, doğum tarihi, renk tercihi ve oyun listesi başvuru kaydından boşaltılır. Onaylanan üyenin yaşı, cinsiyeti ve oyunları kurucunun toplu istatistiği için member_facts tablosunda tutulur. Üye /profil bilgi:Sil ile siler, sunucudan ayrılınca da silinir. Kimlikler, karar, tarihler ve ret gerekçesi saklanır. Ret gerekçesi ilgili üyeye iletilir. Özel mesaj kapalıysa sonuç /kayıt ile görülebilir.
- Onay sadece Üye rolünü ekler ve varsa Kayıtsız rolünü kaldırır. Discord ikinci rol değişikliğini reddederse yetkiliye hata gösterilir. Rol izinlerini düzelttikten sonra bekleyen talep tekrar onaylanabilir. Ret, üyeyi sunucudan çıkarmaz.
- Acil durumda yeni başvuru alınmaz, karar yetkisi kurucuda kalır. İnceleme kartının gönderimi başarısız olsa da kalıcı talep /kayıtlar listesindedir. Kayıt bildirimleri için herkese açık kanal kullanma.

## Karşılama ve Veda Merkezi · v11

Kurucu `/karşılama` komutunu seçenek vermeden açar veya web panelinden **Bot mesajları** bölümüne girer. Önce mesaj türünü seç. **Mesaj ve kanal** bölümünde Etkin seçimini kaldırarak sadece o akışı durdurabilirsin. Eski karşılama kanalı ve mesajı yeni ayar kaydedilene kadar kullanılır. Kayıtsız rolü /kayıtkur üzerinden yönetilir. Yetkili giriş-çıkış kayıtları genel mesajlardan bağımsızdır.

- Karşılama ve veda için ayrı kanallar belirle. Katılım DM’si sunucuya girildiğinde, onay DM’si üyelik kabul edildiğinde gönderilir. Onay mesajında /yardım ve /renk bulunur.
- **Kanal izinlerini ayarla** düğmesi etkin karşılama kanalını herkese, veda kanalını yalnızca Üye rolüne, moderatöre ve kayıt yetkilisine açar. Üye, kaydı onaylanınca veda kanalını görür. İki mesaj için ayrı kanal gerekir. Log, başvuru ve inceleme kanalları kullanılamaz. Yazma izinleri değişmez. Botun **Kanalları Yönet** ve **Rolleri Yönet** izinleri olmalıdır.
- Metinde ve kartta `{üye}`, `{isim}`, `{sunucu}`, `{üye_sayısı}`, `{tarih}`, `{hesap_yaşı}`, `{davet_eden}`, `{davet_sayısı}`, `{kurallar}` ve `{kayıt}` kullanılabilir. `{üye}` karşılamada üyeyi etiketler, vedada etiketin yanına adını da yazar. Diğer mesajlarda, başlıkta ve kartta düz ad olur. Davet bilgisi eşleşmediyse bilinmiyor olarak gösterilir. Başvuru bilgileri genel kartlara eklenmez.
- Discord’da Kart tasarımı ile renk, tema ve başlıkları düzenle. Özel fonu Mesaj ve kanal ekranına yükle. Web önizlemesinde örnek değerler kullanılır. Kaydettikten sonra DM ile dene.
- Tanıtım için mevcut kanalı seç veya salt okunur bir kanal kur. Önizle ve yayımla. Aynı kanala tekrar yayımlarsan bot önceki mesajını günceller. Kanal değişirse eski mesaj yerinde kalır.
- Sayaçları kur düğmesi eksik istatistik kanallarını oluşturur. Aktif sayısı için Presence Intent ve ENABLE_PRESENCES=1, Kayıtsız sayısı için kayıt kurulumu gerekir. Güncelleme aralığı 10 dakikadır. /sayaç ile tek tek durdurabilirsin.

## Mesajı kim sildi

Silme kartındaki **Silen** alanı Discord denetim kaydından okunur. Botun **Denetim Kaydını Görüntüle** izni olmalıdır.

- *Silen yetkili* · Başkasının mesajını silen kişi.
- *Büyük olasılıkla kendisi* · Yetkili kaydı yok. Discord, kendi mesajını silenleri kaydetmez. Başka bir botun sildiği mesaj da böyle görünebilir.
- *Belirlenemedi* · İzin eksik, mesajın yazarı bilinmiyor veya aynı anda birden fazla silme var.

## Hazır cevaplar

Hasan Basri, etiketlendiğinde veya adı geçtiğinde hazır listelerden cevap verir. İlk kurulumda kapalıdır ve mesaj içeriği erişimi ister.

- Kurucu, web panelinde **Sunucu sistemleri** → **Hazır cevaplar** kartından kanalları seçer, **Etkin** kutusunu işaretler ve kaydeder.
- `@Hasan Basri` etiketi ve botun sohbet cevabına 10 dakika içinde yazılan yanıt her zaman seslenme sayılır. Log veya çekiliş kartına yanıt yazmak sayılmaz.
- “Hasan Basri nabıyon” gibi adıyla başlayan veya biten mesajlar da seslenme sayılır.
- Adının geçtiği ağır küfür, ad cümlenin neresinde olursa olsun seslenme sayılır.
- “Hasan Basri birine ban nasıl atarım” gibi sorularda bot ilgili komutu tarif eder. Üyenin yetkisi yoksa komutu kimin kullanabildiğini ve ne yapabileceğini yazar. Bu cevaplar panelden düzenlenmez.
- Etiketsiz anışta adın tamamı aranır. “Basri Coin” ve yalnızca “Basri” botu çağırmaz. Mesajda başka bir üye etiketliyse bot karışmaz.
- Bot cevap verdikten sonra aynı üyenin sonraki sözlerini 90 saniye izler ve yalnızca konuşmanın devamına benzeyenlere karşılık verir. Araya başka biri girince konuşma biter.
- Aynı üyeye 5, aynı kanala 2 saniyede bir cevap verilir. Botun cevabını yanıtlayan üyede yalnızca kanal süresi geçerlidir. Etiketsiz lafa karışma kanal başına 45 saniyede birdir.
- Bir üyenin 5 dakikadaki altıncı sataşmasında konu kapanır. Sonraki 5 dakika sataşmalarına cevap verilmez. Özür dilerse bu süre sıfırlanır.
- Listeler panelden düzenlenir. Grup başına en fazla 40 cevap, cevap başına 200 karakter yazılabilir. Boş bırakılan grup hazır listeye döner.
- Mesaj metni kaydedilmez. Bekleme süreleri bot yeniden başlayınca sıfırlanır.

## Medya kanalı ve silinen ekler

- Kurucu `/kayıtkur` ekranında **🤪 editli-videolar · Medya kuralını kur** düğmesine basar. Bot yalnızca bu adı taşıyan tek metin kanalında mevcut Üye rolünü düzenler. Kanalı zaten görebilen üyeler açıklamasız resim, ses ve video yükleyebilir, mesaj geçmişini okuyabilir ve tepki verebilir. Bot normal kullanıcılardan gelen diğer iletileri gönderildikten sonra siler. Eski mesajları taramaz. Botun mesaj içeriğine erişimi, mesaj ve rol yönetimi izinleri olmalıdır.
- Özel mesaj logunda içerik gösterimini ve `/log önbellek:True` seçeneğini aç. İzinli ekler en fazla 24 saat, sunucu başına 64 MiB ile sınırlı olarak veritabanında bekler. Tek logda en fazla 9 ek ve toplam 8 MiB gönderilir. Moderasyon kanalına gönderilen kopyalar kanalın geçmişinde kalır. NSFW ayarı geçerlidir. Önceden silinmiş ekler geri getirilemez.
- Bağlantılarda Discord’dan gelen başlık ve açıklama kullanılır. Bunlar yoksa alan adı ve bağlantı gösterilir. Ses oturumlarında kesinti sırasında oda değişmişse son doğrulanmış zamandan yeniden gözleme kadar olan aralık ayrı gösterilir.
