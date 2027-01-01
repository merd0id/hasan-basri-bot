# Linux VPS ve Docker ile çalıştırma

[← Ana sayfa](../README.md)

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

[Entegrasyonlar ve onaylı yayın](entegrasyonlar.md) ayrı bir kurulum seçeneğidir. Manuel akış için GitHub CLI ile giriş yap. Yeni commit önce geçici bir ci dalında kontrol edilir. GitHub testi başarılı olursa main güncellenir.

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
Son 3 günün bütün yedekleri, daha eski günlerin yalnızca en yeni yedeği kalır.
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


## v3.0 geçişi

Mac’te proje kökünde `bash yayinla.sh --stage` çalıştırmak son commit’i gönderir ve iki ortamda test eder. Komut sonunda yazdırılan `sudo bash ~/hb-stage/…/deploy/install.sh` satırını VPS terminalinde çalıştır. Kurulum öncesi prova yeni banka, sezon, ilan ve duyuru tablolarındaki satır sayılarını da kontrol eder. Eski sürüme dönmeden önce bekleyen duyuruları iptal et ve bankadaki bakiyeleri dikkate al. Eski kod banka tutarlarını cüzdan bakiyesine dahil etmez.

Yayın sonrasında /botbilgi, /kullanıcıbilgi, /bakiye ve /webpanel ekranlarını kontrol et. Haftalık raporlar, log metni, moderatör özeti ve hareketli profil ilk kurulumda kapalıdır.

## Bağımlılık açığı yayını durdurursa

Yayın akışındaki **Bağımlılık güvenliği** adımı nedeni yazar.

- **Düzeltme çıktı** ise paketi güncelle ve `uv.lock` dosyasını yenile.
- **Düzeltme yok** ise açığın hangi bölümü etkilediğini resmi duyurudan oku. Bot o bölümü kullanmıyorsa `tools/audit_deps.py` içindeki `ACCEPTED` listesine açık kimliğini, bölüm adını ve gerekçeyi ekle. Kullanıyorsa düzeltmeyi bekle.

İstisna, düzeltme çıktığında veya bot o bölümü kullanmaya başladığında kendiliğinden geçersiz olur.

## Bot logu ve bağlantı takibi

`/ayarlar` içinde Bot kategorisine özel bir log kanalı bağla. Gateway koptuğunda ve servis normal kapandığında bot, Discord REST API üzerinden çevrimdışı kartı göndermeye çalışır. systemd servisinde `ExecStopPost` işlemi kapanış kaydı yoksa aynı kanalın güncel izinlerini kontrol eder ve bildirimi göndermeyi dener. Bu işlem ikinci bir Gateway bağlantısı kurmaz.

Her sunucu için `preferences` tablosundaki `bot_availability` kaydı 30 saniyede bir güncellenir. Bir kesintide ilk kopma zamanı korunur. Kesintinin başlangıcı kaydedilemeden VPS kapanırsa geri dönüşte son örnekten hesaplanan yaklaşık süre gösterilir. Ağ, Discord veya VPS tamamen erişilemezken anlık uyarı garanti edilemez. Makine dışından izleme ayrı bir servis gerektirir.

İlk kurulumda önceki sürümün kesinti kaydı olmadığı için süre alanında takibin başladığı belirtilir. Bir sonraki planlı bakım sırasında bot logunda kapanış ve dönüş kartlarını kontrol et.

### Sunucu ve disk bakımı

Kurucu olarak /webpanel ile giriş yapıp Sunucu sekmesini aç. Ölçümler sekme görünürken 15 saniyede bir yenilenir. Disk yüzdesi ayrılmış alanı dışarıda bırakır. Yedekler ayrı bir diskteyse boyutları veri diskinin kullanımına dahil olmayabilir. Boş alan 6 GiB altına düşerse yeni yayın durur. Yedek için ayrıca veritabanı boyutuna ek olarak 5 GiB boşluk bırak.

Bağlantı kontrolleri, ağ geçmişi ve servis bilgisi [VPS izleyicisinden](entegrasyonlar.md#ağ-kontrolleri) gelir. İzleyici kurulu değilse veya eski sürümdeyse bu alanlar boş kalır.

Temizliği önizle ile eski yayın paketlerinin tahmini boyutunu gör. Onay 60 saniye geçerli. SSH üzerinden sudo kullanmadan önce hb-temizle, ardından hb-temizle --uygula çalıştır. Yalnızca hb-stage altındaki doğrulanmış paketler temizlenir. Çalışan sürüm, en yeni üç paket ve son bir saatte değişenler korunur. Veritabanı, yedekler ve canlı kurulum bu işlemin dışındadır.

Gateway gecikmesi bağlantıyı gösterir. Komut medyanı ve P95 bot açıldıktan sonra tamamlanan son 100 başarılı komutu kapsar. P95, ölçümlerin en az yüzde 95’inin tamamlandığı süreyi gösterir. Veri yoksa çizgi görünür.

Standart /home dizinindeki yayın kullanıcısıyla kurulum, hasan-basri-stage.socket ve hasan-basri-stage@.service birimlerini kurar. Bakım servisi yayın hesabıyla çalışır. Sorun halinde systemctl status hasan-basri-stage.socket ile kontrol et. Tek sunucuda kurucu erişebilir. Birden fazla sunucuda ALLOW_MULTIPLE_GUILDS=1 ayarla ve HOST_ADMIN_ID ile izin verilen kurucu kimliğini belirt. Bu kimlik Discord sunucusunun sahibi olmalıdır.

### Bot logunda kesintiyi okuma

- systemd kapanışta çalışan yayın birimini görürse **Planlı bakım** kartına hedef commit'i ekler. **Güncelleme tamamlandı** botun yeni kodla Discord'a bağlandığını gösterir. Yayının son sağlık kontrolünü GitHub Actions üzerinden takip et. Hedef ve çalışan commit farklıysa geri dönüş uyarısı görünür.
- Kapanış sırasında Ubuntu'nun otomatik güncellemesi (`apt-daily-upgrade.service`) çalışıyorsa **Sistem güncellemesi** kartı gelir. Dönüş kartı nedeni ve `/var/log/apt/history.log` içindeki güncellenen paketleri gösterir. Bir şey yapman gerekmez.
- Discord Gateway kesintilerinde 15 saniye beklenir. Kesinti devam ederse ilk kopma saatiyle bildirilir. Bu olay tek başına ağ sorununun kaynağını göstermez.
- systemd hata bildirirse kartta servis sonucu ve varsa çıkış kodu gösterilir. Başarılı bir duruş için yayın veya sistem güncellemesi bilgisi yoksa servis duruşu bildirilir.
- Linux açılış kimliği değiştiyse dönüş kartı VPS'in yeniden başladığını belirtir. Duruş anı yoksa süre son canlılık ölçümünden tahmin edilir. Kimlik değişimi yeniden başlatmanın sebebini göstermez.
