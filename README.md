# Hasan Basri Bot v1.0.1

[Topluluk sistemleri ve kurulum rehberi](TOPLULUK.md)

[Sürüm geçmişi](CHANGELOG.md)

Discord oyun toplulukları için moderasyon, üye kaydı, seviye takibi ve özel oda botu.

VS Code ile başlamak için [Hasan Basri Bot](Hasan%20Basri%20Bot.code-workspace) çalışma alanını aç.

1. https://discord.com/developers/applications adresinde uygulama oluştur. Bot bölümünden token oluştur. Tokenı yalnızca yerel .env dosyasındaki DISCORD_TOKEN= satırına yaz. Sohbete veya Git'e koyma.
2. Installation bölümünde Guild Install için bot ve applications.commands kapsamlarını seç. Temel moderasyon için View Channels, Send Messages, Manage Roles, Kick Members, Ban Members ve Moderate Members izinlerini seç. Kartlar için Bağlantı Yerleştir (Embed Links) iznini de kontrol et. Administrator verme. Kurulum bağlantısıyla sunucuna ekle. Sadece kendi sunucun için Public Bot ayarını kapalı tutabilirsin.
3. Discord gelişmiş ayarlarında geliştirici modunu aç. Sunucu simgesine sağ tıkla, sunucu kimliğini kopyala ve .env içindeki GUILD_IDS= satırına yaz. Başka sunucu eklemek için virgülle ikinci kimliği ekle, botu oraya da davet et ve yeniden başlat. Her sunucunun kendi sahibi ve ayrı ayarları vardır. Liste dışındaki sunucularda eski komutlar görünse bile işlem reddedilir.
4. Sunucu ayarlarında yukarıdan aşağıya Bot > Moderatör > Üye > @everyone sırasını kur. Moderatör ve Üye için yeni, boş roller oluştur. Moderatör rolünü yalnızca güvendiğin kişilere elle ver. Diğer roller ve kanal izinleri dahil moderatörlere doğrudan yasaklama, atma, zaman aşımı, rol, kanal veya sunucu yönetimi verme. Discord üzerinden doğrudan yapılan işlemlere bot limit uygulayamaz.
5. baslat.bat dosyasını aç. Pencere ve bilgisayar açık kalmalı. Durdurmak için Ctrl+C kullan. Sunucu sahibi olarak /kurulum ile iki rolü seç. Önce özel bir test kanalında /geçmiş ve gönüllü bir üyeyle /onayla komutlarını dene.
6. Yeni arkadaşlarını normal Discord davet bağlantısıyla çağır. /onayla yalnızca Üye rolünü verir. Onay zorunlu olsun istiyorsan oyun kanallarını @everyone için gizleyip Üye ve Moderatör için görünür yap. Bot için gerekli erişimi koru. Üye rolüne özel yönetim kanalı erişimi verme.

## Kullanım

- /uyar, /sustur (1–1440 dakika), /at ve /yasakla tek hedef ve gerekçe ister. Yasak kalıcıdır. Sunucu sahibi /yasakkaldır ile yasağı kaldırabilir.
- /geçmiş son 8 işlemi gösterir. İsteğe bağlı üye_kimliği ile filtreler. Yanıtları yalnızca komutu kullanan görür. Uyarıda ayrıca üyeye özel mesaj gönderilmeye çalışılır. Yasaklama ve atma işlemlerinde 35 saniye içinde onay gerekir.
- Atma, yasaklama ve susturma toplamı moderatör başına 10 dakikada 3, 24 saatte 6. Sunucu genelinde 10 dakikada 5, 24 saatte 10. Kurucu limitlerden muaftır ancak işlemleri toplamda sayılır. Başarısız girişimler de sayılır. Moderatör başına tüm kayıtlı işlemler için dakikada 5 sınırı vardır.
- bot.sqlite3 yerel ayarları, kullanıcı kimliklerini ve işlem gerekçelerini tutar. Otomatik silme yoktur. Hassas bilgi yazma. Bekliyor veya belirsiz durumunda Discord denetim kaydını kontrol et.

## Komutlar ve ek izinler

- Herkes /yardım, /ping, /botbilgi, /sunucubilgi, /kullanıcıbilgi ve /istatistik kullanabilir. Yardım listesinde görünen yönetim komutları çalıştırılırken yetki denetlenir.
- Moderatörler /sicil, /notekle, /cezalar, /susturmakaldır ve /etkinlik kullanabilir. /etkinlik kanala başlangıç zamanı içeren duyuru yollar. /cezalar sadece botun bildiği son 20 aktif kaydı gösterir. Discord üzerinden elle kaldırılan cezalar ve eski sürümün süresiz kaydettiği kısıtlamalar farklı görünebilir.
- Kurucu /uyarısil ile uyarıyı geçmişte iptal edilmiş olarak işaretler. /ayarlar ile özel kayıt kanalını ve oda girişini seçer. Kayıt kanalını yalnızca yetkililerin ve botun görebileceği şekilde düzenle. Bot herkese açık kanala kayıt göndermez.
- /kilitle ve /kilitaç sadece @everyone mesaj iznini değiştirir. Ayrı izin verilen roller yazmaya devam edebilir. /yavaşmod için Kanalları Yönet gerekir. /temizle için Mesaj Geçmişini Oku ve Mesajları Yönet gerekir. Silme kalıcıdır, sabitlenmiş mesajlar atlanır.
- /acildurum etkin:True botun moderatör işlemlerini ve yeni özel oda açılmasını durdurur. Kurucu işlemleri ve Discord üzerinden yapılan işlemler devam eder. Kapatmak için aynı komutta False seç.
- /oyuncuara ekip ilanı açar. Düğmeler 30 dakika hareketsizlik veya botun yeniden başlamasıyla devre dışı kalır. /oylama için Anket Oluştur gerekir. /afk durumu /kullanıcıbilgi üzerinden görünür. /doğumgünü gün ve ayı saklar. İki değer de 0 olursa kaydı siler.
- Kurucu /roltanımla ile Üye rolünün altında yetkisiz oyun ve renk rollerini seçer. Onaylı kişiler /rol ile bu rolleri alıp bırakabilir.
- Özel odalar için botun giriş kategorisinde Kanalları Yönet, Rolleri Yönet, Üyeleri Taşı, Bağlan ve Kanalları Görüntüle izinlerini kontrol et. Onaylı bir üye giriş kanalına katıldığında oda oluşturulur. Oda sahibi /odadavet ile diğer onaylı üyelere erişim verir. Bot açıkken son üye ayrıldığında oda silinir.

## İsteğe bağlı olay takibi

Varsayılan olarak ayrıcalıklı erişimler kapalıdır. Üye ve mesaj olayları için Developer Portal > Bot bölümünde Server Members Intent ve Message Content Intent açıldıktan sonra .env içine ENABLE_EVENTS=1 ekle ve yeniden başlat. Presence Intent gerekmez. Eski .env dosyan otomatik değişmez.

Olay takibi ile üye girişleri, rol değişiklikleri, silinen ve düzenlenen mesaj kimlikleri izlenir. İki günden genç hesaplar ve 30 saniyede 10 katılım için kayıt kanalına uyarı gider. Toplu girişler otomatik yasaklamaya neden olmaz. Ses hareketleri ayrıcalıklı erişim olmadan da izlenir. /istatistik son yedi UTC takvim günündeki mesaj adetlerini ve tamamlanan ses oturumlarını gösterir. Bot kapalıyken veri toplanmaz.

Mesaj silme ayrıca /ayarlar koruma:True ve Mesajları Yönet izni gerektirir. Discord davetleri, en az beş kullanıcı veya rol etiketi, sekiz saniyede üç aynı mesaj veya altı mesaj tetikler. Koruma açıkken bile kurucu ve belirlenen moderatörler muaftır. Önce test sunucusunda dene. Mesaj içeriği veritabanına yazılmaz.

## MacBook ile çalıştırma

1. Terminal’de proje klasörüne gir. [uv](https://docs.astral.sh/uv/) kurulu değilse Homebrew ile `brew install uv` çalıştır.
2. `bash baslat.command` komutunu çalıştır. İlk açılışta eksikse özel bir `.env` dosyası oluşturulur.
3. `nano .env` ile `DISCORD_TOKEN` ve `GUILD_IDS` değerlerini gir. Windows’taki ayarları korumak için mevcut `.env` dosyanı güvenli şekilde doğrudan aktarabilirsin.
4. Windows’ta `durdur.bat` ile botu durdur. Geçmişi korumak istiyorsan bot kapalıyken etkin veri klasöründen `bot.sqlite3` dosyasını Mac’e aktar. Özel `BOT_DATA_DIR` kullanıyorsan yolu Mac’e göre güncelle.
5. `bash baslat.command` ile başlat. Terminal açık kalmalı. Durdurmak için Ctrl+C kullan.

İki cihaz arasında kilit paylaşılmaz. Aynı botu iki cihazda aynı anda çalıştırma. Token ve veritabanını Git’e ekleme.

## Windows geliştirme ortamı

Python 3.13 ve paketleri uv yönetir. Yeni bir bilgisayarda uv kur, proje dizininde
`.\kontrol.bat` çalıştır ve .env.example dosyasını .env olarak kopyala.
Mevcut .env dosyasını koru. Bağımlılıklar pyproject.toml ve uv.lock içindedir.
Paket değiştirirken VS Code terminalinde `uv add paket` kullan.
requirements.txt eski pip kurulumları için doğrudan bağımlılıkları listeler.

- Ctrl+Shift+B ile .runtime ortamını eşitle, Ruff ve pytest çalıştır.
- F5 ile botu başlat. Aynı anda baslat.bat çalıştırma.
- Test için Discord bağlantısı gerekmez. Yorumlayıcı olarak .runtime seçilmelidir.
- Yerel SQLite dosyası bot.sqlite3'tür. Bot kapalıyken yedekle.

## Mac'ten Linux VPS'e yayın

Mac'te `bash kontrol.sh` veya VS Code'da Cmd+Shift+B ile Python 3.13 ortamını
kur ve testleri çalıştır. F5 ile yerelde denemek için ayrı bir Discord uygulaması,
test token'ı ve test sunucusu kullan. Testler için .env gerekmez.

### Ubuntu ve systemd ile yayın

Sunucuda Bash, Git, Python 3.12 ve venv, systemd, DejaVu fontları ve
`discordbot` sistem hesabı gerekir. Yönetici hesabında `~/hb-stage` dizinini
700 izniyle oluştur. Bu dizinde `python3 -m venv tools` ve
`tools/bin/pip install uv==0.13.17` çalıştır. İlk kurulumda proje dosyalarının
bir kopyasını bu dizine açıp `tools/bin/uv sync --locked --python 3.13` çalıştır.
İlk yayından önce üretim ayarlarını SSH üzerinden yalnızca yöneticiye açık
`~/hb-stage/bot.env` dosyasına aktar. DISCORD_TOKEN, GUILD_IDS, ENABLE_EVENTS ve
gerekiyorsa INITIAL_ROLES_ ile başlayan değişkenleri kullan. BOT_DATA_DIR ekleme.
Eski veriler varsa ilk yayından önce aktarımı planla. Aynı token ile iki bot çalıştırma.

Mac'te değişiklikleri inceleyip main dalına commit et. `bash yayinla.sh`
yerel testleri çalıştırır, commit'i GitHub'a gönderir ve Git arşivini
SSH üzerinden aktarır. Başka bir SSH adı için ilk argümanı kullan.
VPS'teki sudo parolasını yalnızca terminal istemine gir.
Yükleyici ilk kurulumda ayarları /etc/hasan-basri-bot/bot.env içine alır.
Her sürüm /opt/hasan-basri-bot/releases altında kendi Python 3.13 ortamını kullanır.
Yükleyici veritabanı kopyasında geçişi sınar. Discord komut eşitlemesi ve bağlantısı 90 saniyede doğrulanmazsa önceki kodu yeniden başlatır.
Bu işlem veri değişikliklerini geri almaz. Başarılı yayından sonra işaretli sürümlerden güncel ve önceki sürüm korunur.
Eski işaretsiz dizinler ve hazırlık kopyaları ayrıca kontrol edilmelidir.

Veriler /var/lib/hasan-basri-bot altında kalır. Yayın öncesi mevcut SQLite
dosyası ve her gün 04.00'te canlı veritabanı /var/backups/hasan-basri-bot
altına yedeklenir. Yedekler en fazla 30 gün ve toplam 2 GiB hedefiyle saklanır.
Yeni yedek doğrulandıktan sonra eski kopyalar temizlenir. Tek kopya 2 GiB’ı
aşarsa veya kopya sonrası 5 GiB kalmayacaksa işlem hata verir. Yayın için
6 GiB boş alan gerekir. Canlı veritabanı otomatik temizlenmez. Sunucu dışı kopya ayrıca gerekir.
Durumu `systemctl status hasan-basri-bot` ve
`sudo journalctl --namespace=hasan-basri -u hasan-basri-bot -n 30` ile inceleyebilirsin.

Botun journal kayıtları için 128 MiB ve 14 gün hedeflenir. Aktif günlük
dosyaları döndürülene kadar sınır geçici olarak aşılabilir. Yoğun mesajlar
hız sınırına takılabilir. bot.log ve üç arşivi toplam yaklaşık 4 MB tutar.
Önceki sürümün kayıtları varsayılan journal içinde kalır.
Disk ve yedek durumunu düzenli kontrol et.

```bash
df -h /var
sudo journalctl --namespace=hasan-basri --disk-usage
sudo du -sh /var/lib/hasan-basri-bot /var/backups/hasan-basri-bot /opt/hasan-basri-bot/releases
systemctl show hasan-basri-backup.service -p Result -p ExecMainStartTimestamp
```

## İsteğe bağlı Docker

Docker Compose kurulu bir sistemde .env bilgilerini doldurup `docker compose up --build`
çalıştır. Durdurmak için `docker compose down` kullan. Docker ayrı ve başlangıçta boş
bir bot-data birimi kullanır. Yerel rol ayarları ve ceza geçmişi otomatik taşınmaz.
Aynı token ile iki kopyayı birlikte çalıştırma.

## Dil kuralı

Python fonksiyonları, değişkenler, veri tabanındaki işlem ve durum kodları İngilizcedir.
Discord komutları, seçenekleri, açıklamaları ve yanıtları Türkçedir. Yeni seçeneklerde
İngilizce parametreyi `@ac.rename` ile Türkçeye eşleştir ve `@ac.describe` ile açıkla.
İlk açılışta eski işlem ve durum kodları dönüştürülür. Geçmiş kayıtları ve limitler korunur.

## Seviye ve yıl özeti

Botu yeniden başlatınca izin verilen sunuculara 39 komut kaydedilir. Mesaj XP için ENABLE_EVENTS=1 ve yukarıdaki iki portal izni gerekir. Ses XP için konuşma kaydı veya ses paketleri gerekmez. Botun ilgili kanalları görebilmesi gerekir. PNG kartları için botun komut kanalında Dosya Ekle yetkisi olmalıdır. Kart gönderilemediğinde metin görünümü kullanılır.

| Komut | Kullanım |
| --- | --- |
| /seviye | Kendi kartın veya üye seçerek başka birinin toplam seviyesi |
| /sıralama | Gün, hafta, ay, yıl veya tüm zamanlarda XP, puanlı mesaj, ses süresi veya aktif gün ilk 10 ve kişisel sıran |
| /enler | Seçilen dönemin liderleri. Eşit puanlar aynı sırayı paylaşır. |
| /yılözeti | Kişiye özel dört sayfa, istenirse geçmiş yıl. Geri ve İleri düğmeleri 5 dakika kullanılabilir. |
| /puanayar | Kurucu, kanal seçerek yeni puan kazanımını kapatabilir veya açabilir. Eski puanlar korunur. |
| /puanbilgi | Üyelere kuralları gösterir. |

Dönemler Türkiye saatiyle gece yarısında başlar. Hafta pazartesi başlar. Örneğin /sıralama dönem:Ay ölçüt:XP tarih:2026-12-01 ile aralık ayı seçilir. Yıl özeti otomatik mesaj göndermez. Önceki yıl yerel veritabanından görüntülenebilir.

- Puan kazandıran mesaj 10 XP verir. Sunucu ve kullanıcı başına 45 saniye bekleme uygulanır. En az üç harf veya rakam gerekir. Bağlantılar, eğik çizgi veya ünlemle başlayan komutlar, bot ve webhook iletileri sayılmaz. Son altı ödüllü metnin tekrarı beş dakika boyunca bellekte kontrol edilir. Bu kontrol yeniden başlatıldığında sıfırlanır, 45 saniyelik sınır korunur.
- Aynı normal ses kanalında en az iki uygun kişi gerekir. Botlar, AFK odası, sağırlaştırılmış veya dinlemesi kapalı kişiler sayılmaz. Mikrofonu kapalı dinleyiciler sayılır. Ses içeriği kaydedilmez. Her 30 saniye 1 XP. Aktif oturumlar 20 saniyede bir ve ses durumu değişimlerinde kaydedilir. Bağlantı kesintileri, uyku ve kapalı süreler puanlanmaz. Ani kapanışta son aralık kaybolabilir.
- Başlangıç seviye 1. Seviye N için toplam 100 × (N−1)² XP gerekir. Dönemler bağımsız hesaplanır. Her dönem içinde 30 saniyeden kısa kalan ses artığı o dönem için aşağı yuvarlanır. Toplam seviye sıfırlanmaz.
- Varsayılan olarak botun erişebildiği kanallar açıktır. İstenmeyen kanalları /puanayar ile kapat. /istatistik eski ham etkinlik sayacıdır, XP kurallarına göre filtrelenmez.
- rank_daily tablosunda sunucu ve üye kimliği, gün, puanlı mesaj adedi ve uygun ses saniyeleri saklanır. rank_last son puanlı mesajın kimliğini ve zamanını tutar. Metin ve ses içeriği saklanmaz. Yıllık karşılaştırma için kayıtlar otomatik silinmez. Eski ham sayımlar XP olarak aktarılmaz. bot.sqlite3 dosyasını bot kapalıyken düzenli olarak yedekle.

## Discord panelleri ve olay kayıtları

- /yardım yalnızca sana görünür. İlk menüden konuyu, ikinci menüden komutu seç. **Ara** ile komut adı, konu veya açıklama içinde arama yapabilirsin. Örneğin `cekilis` yazarsan yetkin varsa `/çekiliş` kartı açılır. **Liste** seçili konuyu gösterir. **Başlangıç** aramayı temizler. Kartta örnek kullanımı, zorunlu ve isteğe bağlı alanları ve ipuçlarını görürsün. Panel her seçimde rolünü ve özel oda ya da talep erişimini yeniden kontrol eder. Beş dakika işlem yapmazsan /yardım ile yeniden aç. Sunucuda kapalı özellikler listede görünebilir. Komutlar çalıştırıldığında kendi izin kontrollerini de yapar.
- /ayarlar komutunu parametresiz kullan. Kayıt türü seçip kanal seçiciden bir metin kanalı belirle. Değişiklik anında kaydedilir. Test gönder yalnızca seçili kanala bir deneme kartı yollar. Bu kaydı kapat o türün ortak kanala düşmesini de önler.
- Üye, moderasyon, mesaj, rol, ses, davet ve bot kayıtlarının hedefleri sunucuya özel olarak SQLite içinde saklanır. Davet olayları bağlantı oluşturma ve silmedir. Mesaj kayıtları içerik yerine kanal ve ileti kimliğini gösterir.
- /ayarlar kayıt_kanalı özel hedef tanımlanmayan türlerin ortak kanalıdır. kayıt_kapat seçeneği tüm hedefleri kaldırır. Kanal silinir veya izinleri uygunsuz hale gelirse ilgili kayıt başka kanala gönderilmez.
- Discord uygulama simgesini gösterir. Komutların anlamını ayırt etmek için açıklama başında, yardım menüsünde ve kartlarda ayrı emoji kullanılır.

## Kayıt merkezi • v0.5.0

- /kayıt kişiye özel giriş veya durum kartı açar. Başvur düğmesi bir oyun adı, isteğe bağlı oyun listesi ve kurallar onayı ister. Üye bekleyen talebini geri çekebilir. Geri çekme ve ret sonrasında beş dakika beklenir.
- /kayıtlar sunucu sahibi, Moderatör ve Kayıt Yetkilisi için sayfalı inceleme ekranıdır. Kayıt Yetkilisi rolü tek başına başka moderasyon komutlarını açmaz. Bekleyen talep varken /onayla yerine inceleme ekranı kullanılır. Doğrudan /onayla sadece moderatör ve kurucuya açıktır.
- /kayıtpaneli kurucu önizlemesidir. yayımla seçeneği mevcut kartı günceller, silinmişse yenisini oluşturur. Sunucuya özel panel ve kanal kimlikleri bot.sqlite3 içinde saklanır. Panel düğmeleri bot yeniden başlatıldığında çalışmaya devam eder. Kişisel ekranlar zaman aşımına uğrarsa komutu yeniden kullan.
- Başvuru ayrıntıları yetkili inceleme ekranında gösterilir. Karardan sonra oyun adı ve oyun listesi veritabanında boşaltılır. Kimlikler, karar, tarihler ve ret gerekçesi saklanır. Ret gerekçesi ilgili üyeye iletilir. Özel mesaj kapalıysa sonuç /kayıt ile görülebilir.
- Onay sadece Üye rolünü ekler ve varsa Kayıtsız rolünü kaldırır. Discord ikinci rol değişikliğini reddederse yetkiliye hata gösterilir. Rol izinlerini düzelttikten sonra bekleyen talep tekrar onaylanabilir. Ret, üyeyi sunucudan çıkarmaz.
- Acil durumda yeni başvuru alınmaz, karar yetkisi kurucuda kalır. İnceleme kartının gönderimi başarısız olsa da kalıcı talep /kayıtlar listesindedir. Kayıt bildirimleri için herkese açık kanal kullanma.

## Yerel çalışma denetimi

v0.5.0 ile aynı veri klasöründe ikinci kopya açılması engellenir. Arka planda çalışan botu durdurmak için durdur.bat dosyasını çalıştır. Bot iki saniyede bir durdurma isteğini kontrol eder. Kapanınca baslat.bat veya VS Code F5 ile yeniden başlatabilirsin. Bilgisayarı yeniden başlatınca bot kendiliğinden açılmaz.
