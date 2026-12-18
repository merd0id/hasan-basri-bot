# Oyun sunucusu moderasyon botu v0.2.0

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
