# Entegrasyonlar ve onaylı yayın

Yeni özellikler ayrı ayrı açılır. Normal kurulum mevcut dokuz Discord log hedefini korur. Varsayılan kurulum webhook oluşturmaz, GitHub’a anahtar göndermez veya canlı yayın başlatmaz.

## 1. VPS izleyicisi

Ubuntu ve systemd için, v4 manuel olarak kurulduktan sonra VPS’te çalıştır.

```bash
sudo bash /opt/hasan-basri-bot/current/deploy/install-monitor.sh
systemctl is-active hb-monitor hb-signals
sudo journalctl -u hb-monitor -u hb-signals -n 30 --no-pager
```

İzleyici sabit bir sürüme bağlanır. Yeni sürüme taşımak için aynı kurucuyu tekrar çalıştır. Başarılı olunca `İzleyici güncellendi` ve sürüm numarasını yazar. Onaylı yayında dosyaların kopyası `/opt/hasan-basri-bot/monitors` altında tutulur. Eski sürüm otomatik disk temizliğinden korunur. Sinyal servisi systemd journal okur. Ağ erişimi sınırlıdır ve yalnızca son beş dakikanın toplu sayaçlarını aktarır. ssh.service için Failed password ve Failed publickey, bot için SQLite ve kritik hata kalıpları izlenir. Tarama her kaynakta son 1000 satırla sınırlıdır. Kayıt sayıları benzersiz olay sayıları olmayabilir.

### Ağ kontrolleri

İzleyici DNS’i ve Discord API’yi 60 saniyede bir dener. Kendi siteni ve panelini eklemek için VPS’te `/etc/hasan-basri-bot/monitor.env` dosyasına boşlukla ayrılmış en fazla beş HTTPS adresi yaz.

```ini
HB_PROBE_URLS="https://hasanbasribot.merd0id.com/ https://hasanbasribot.merd0id.com/panel"
```

```bash
sudo systemctl restart hb-monitor
```

- 400 altındaki yanıtlar başarılı sayılır. Oturumsuz `/panel` isteği girişe yönlenir, bu da panelin çalıştığını gösterir. Yönlendirme izlenmez. Discord API için 500 altı yeterlidir.
- Üç ardışık hatada Sistem kanalına uyarı, iki ardışık başarıda kesinti süresi gelir. Adreslerin sertifikası için 10 ve 3 günden az kalınca uyarı gönderilir.
- İnternet veya Discord kesikken webhook iletilemez. Uyarılar 24 saat kuyrukta bekler ve bağlantı dönünce gider. Tam kesintiyi anında görmek için aşağıdaki dış erişim işini aç.
- TCP yeniden gönderim oranı kurulmuş bağlantılardaki kaybın göstergesidir. Port taramasında artan bağlantı kurma (SYN) tekrarları sayılmaz. Dakikada 500 segmentten az trafikte hesaplanmaz.
- Adres hatalıysa site kontrolü kapanır, diğer ölçümler sürer. Hatayı `journalctl -u hb-monitor` gösterir.

İzleyici ayrıca başarısız olan diğer systemd servislerini ve Linux’un bellek yetersizliğinde kapattığı süreçleri bildirir.

Örnekler 30 saniyede bir alınır. CPU ve RAM uyarıları %80 ve %95, disk uyarıları %80 ve %90 seviyesinde başlar. Üç ardışık ölçüm, beş puanlık geri dönüş farkı ve yinelenen uyarılar için 15 dakika bekleme uygulanır. Kritik seviyeye geçiş bekleme süresinden muaftır. CPU kısa ölçüm aralığındaki ortalamadır. Disk örnekleri /var/lib ve ayrı bir dosya sistemindeyse /var/backups içindir. Botun 6 GiB uyarısı korunur.

İzleyici bot çalışmasa bile systemd durumunu, yeniden başlamaları, VPS açılışını ve yerel yedek sonucunu takip eder. İki ölçüm arasında tamamlanmış çok kısa kesintiler kaçabilir. Sonuçlar 200 olay ve 24 saat ile sınırlıdır. 26 saat başarılı yedek gözlenmezse uyarı üretilir. Ağ kesintisinde kesin tek teslim garantisi yoktur. Makine tamamen durursa bildirim için başka bir makineden erişilebilirlik kontrolü gerekir. Bunun için aşağıdaki Telegram bildirimlerini açabilirsin.

### Telegram bildirimleri

İzleyici [healthchecks.io](https://healthchecks.io/) hizmetine 30 saniyede bir sinyal gönderebilir. Sinyal kesilince uyarıyı healthchecks.io Telegram'a iletir. VPS tamamen kapansa veya Discord çalışmasa da haber gelir.

1. healthchecks.io üzerinde aşağıdaki kontrolleri **Simple** zamanlamayla oluştur. İstemediğin kontrolü atla.

| Ayar | Sinyal ne zaman gider? | Period | Grace |
| --- | --- | --- | --- |
| `HB_PING_VPS` | İzleyici çalışıyor ve internete çıkabiliyorsa | 1 dakika | 1 dakika |
| `HB_PING_BOT` | Bot servisi çalışıyor ve Discord'a bağlıysa | 1 dakika | 1 dakika |
| `HB_PING_BACKUP` | Yerel yedek bittiğinde. Başarısız sonuç hemen bildirilir | 1 gün | 2 saat |
| `HB_PING_SITE` | `HB_PROBE_URLS` içindeki **ilk** adres yanıt veriyorsa | 1 dakika | 1 dakika |

2. **Integrations** sayfasında Telegram'ı ekle. Açılan yönergeyle `@HealthchecksBot` hesabını kendi sohbetine veya grubuna bağla. Entegrasyonun dört kontrolde de açık olduğunu kontrol et.
3. VPS'te `sudoedit /etc/hasan-basri-bot/monitor.env` ile kontrollerin `https://hc-ping.com/` ile başlayan UUID adreslerini ekle. Mevcut satırları koru. `HB_PROBE_URLS` zaten varsa ikinci kez yazma, yalnızca sitenin ilk sırada olduğunu kontrol et.

```ini
HB_PROBE_URLS="https://hasanbasribot.merd0id.com/ https://hasanbasribot.merd0id.com/panel"
HB_PING_VPS=https://hc-ping.com/UUID
HB_PING_BOT=https://hc-ping.com/UUID
HB_PING_BACKUP=https://hc-ping.com/UUID
HB_PING_SITE=https://hc-ping.com/UUID
```

4. Bot bu sürüme geçtikten sonra izleyiciyi de taşı. Kurucu servisi yeniden başlatır.

```bash
sudo bash /opt/hasan-basri-bot/current/deploy/install-monitor.sh
sudo journalctl -u hb-monitor -n 20 --no-pager
```

Günlükte `Healthchecks açık • vps, bot, backup, site` satırını ara. Bir iki dakika içinde VPS, bot ve site kontrolleri yeşile döner. Yedek kontrolü ilk yedekten sonra başlar. Beklememek için `sudo systemctl start hasan-basri-backup.service` çalıştır.

Uyarıyı denemek için `sudo systemctl stop hb-monitor` ile izleyiciyi durdur. Yaklaşık iki dakika sonra Telegram'a VPS, bot ve site uyarıları gelmelidir. Ardından `sudo systemctl start hb-monitor` ile yeniden başlat.

- Period ve Grace en az 1 dakika olabilir. Bu yüzden VPS uyarısı yaklaşık 2 dakikada gelir. Bot ve sitede kesintinin fark edilmesi süreyi 2–4 dakikaya çıkarabilir.
- Yeni sürüm yayınlanırken veya VPS yeniden başlarken kesinti iki dakikayı aşarsa uyarı gelir. Rahatsız ederse ilgili kontrolün Grace değerini 3–5 dakikaya çıkar.
- VPS kapanırsa bot ve site sinyalleri de kesilir. Üç uyarının birlikte gelmesi beklenen davranıştır.
- Site VPS üzerinden denenir. DNS, Caddy, sertifika ve HTTP hataları yakalanır. Yalnızca dışarıdan gelen bağlantıları etkileyen bir engel için aşağıdaki dış erişim işini de açık tut.
- Sinyal adresini bilen herkes sahte sinyal gönderebilir. Adresleri Git'e veya sohbete kopyalama. İzleyici yalnızca sinyal gönderir, sunucu veya üye verisi eklemez.
- CPU, RAM, disk uyarıları ve günlük özet Discord'da kalır.

## 2. Özel kanallar ve sırlar

İstersen Discord’dan elle özel kanallar ve webhook oluşturabilirsin. Yalnızca ilgili yöneticilerin görmesine izin ver. Botun webhook yönetimi iznini sürekli açık bırakma.

Otomatik kurulum için botun tek bir GUILD_IDS değeri, mevcut Loglar kategorisinin kimliği ve kurulum süresince Kanalları Yönet, Rolleri Yönet ve Webhook’ları Yönet yetkileri gerekir. Kendi Mac hesabında, proje kökünde ve yerel bot ayarlarınla önce önizleme yap. İkinci komut gerçek kanallar ve webhook’lar oluşturur.

```bash
.runtime/bin/python -m deploy.provision_logs KATEGORI_ID
.runtime/bin/python -m deploy.provision_logs KATEGORI_ID --apply
```

Kategori ve yedi ana logun izinlerini aynen kopyalamak için hem önizlemede hem kurulumda hem de tekrar çalıştırırken `--match-logs` ekle. Bu seçenek yalnızca herkese kapalı ve yedi kanalla eşleşen kategoride çalışır. Güvenlik ve yedek bildirimlerini de aynı yetkililer görür.

Kurucu aynı makinede kilit kullanır. Birden fazla makineden eşzamanlı çalıştırma. Kimlik, başlık, sahip veya izin uyuşmazlığında durur. Eski kanalları otomatik sahiplenmez. Varsayılan modda oluşturulan kanallarda @everyone görünürlüğü kapalıdır. Sunucu sahibi, yöneticiler ve bot erişebilir. routes.json kimlikleri, monitor.env ve github.key sırları sadece yerel ~/.hb-integrations dizinindedir. Bu dosyaların içeriğini terminale, Git’e veya sohbete kopyalama.

İlk kurulumda, VPS’te aynı adlı mevcut ayar dosyasını ezmeden aşağıdaki adımları uygula. SSH takma adını kendi kurulumuna göre değiştir.

```bash
ssh hasan-basri-bot 'umask 077; set -C; cat > ~/hb-monitor-initial.env' < ~/.hb-integrations/monitor.env
ssh -t hasan-basri-bot 'sudo test ! -e /etc/hasan-basri-bot/monitor.env && sudo install -m600 ~/hb-monitor-initial.env /etc/hasan-basri-bot/monitor.env && unlink ~/hb-monitor-initial.env && sudo systemctl restart hb-monitor'
```

Her hedef için HB_SYSTEM_WEBHOOK, HB_BACKUP_WEBHOOK veya HB_SECURITY_WEBHOOK tanımlanabilir. Aynı önekle NAME ve AVATAR isteğe bağlıdır. Avatar yalnızca Discord CDN adreslerini kabul eder. ENABLED=1 ilk varsayılanı açar. Kayıtlı panel tercihi sonraki açılışlarda önceliklidir. Devre dışı bırakılan hedefin bekleyen bildirimleri düşer.

## 3. Kurucu paneli

Discord’da /ayarlar → Entegrasyonlar üzerinden CPU, RAM, disk, son başarılı yerel yedek, sayaçlar ve kuyruk durumunu kontrol et. Hedefi aç, ardından Test düğmesini kullan. Test gerçek mesaj gönderir. Aynı hedefte en az 60 saniye bekle. Kritik eşik uyarıdan büyük olmalıdır. Çoklu sunucuda HOST_ADMIN_ID ile izinli kurucu kimliğini sınırla.

İzleyici durursa bu ekran erişim hatası verir. Eski Discord kayıtları çalışmaya devam eder. GitHub bağlantılarını göstermek için bot ortamında HB_GITHUB_REPOSITORY değerine kullanıcı/depo yaz. GitHub sırları botta saklanmaz.

## 4. GitHub

Mac’te doğru GitHub deposunda çalıştığını doğrula. Geliştirme kanalının özel adresini Actions secret olarak ekle. Actions bildirimlerini değişkenle aç.

```bash
gh secret set HB_DEVELOPMENT_WEBHOOK < ~/.hb-integrations/github.key
gh variable set HB_NOTIFICATIONS --body 1
gh workflow run notifications.yml --ref main
```

Kapatmak için HB_NOTIFICATIONS değerini 0 yap. Push, son beş commit özeti, PR, issue, release, seçilmiş Actions sonuçları ve deployment_status olayları desteklenir. Bildirim kodu her zaman main dalından alınır. Fork ve Dependabot PR’ları secret alamadığı için bildirim göndermez. Discord’a gönderilen başlıklar ve yazar bilgileri görünür olacağından hedefi özel tut. GitHub’ın başka bir iş akışından üretilen olayları sınırladığı durumlarda yayın sonucu workflow_run üzerinden izlenebilir. İnternete açık bir gelen webhook noktası yoktur.

## 5. Yedekler

Yerel saklama için /etc/hasan-basri-bot/backup.env içinde yalnızca HB_BACKUP_DAYS=30 ve HB_BACKUP_GIB=2 biçiminde tam sayılar kullan. Gün aralığı 1–365, toplam GiB bütçesi 1–1024. Disk bütçesi daha kısa geçmişe neden olabilir. Manuel yedek için sudo systemctl start hasan-basri-backup.service kullan. [Yedek provası](guvenli-kurulum.md) canlı DB’yi değiştirmez.

Son 3 günün bütün yedekleri kalır. Daha eski günlerden yalnızca en yeni yedek tutulur.

Zamanlanmış veya elle başlatılmış yedek başarılı olunca #yedek-log bildiriminde **Yedeği indir** düğmesi çıkar. Yayın öncesi yedekler bildirim göndermez. Düğme yalnızca VPS yöneticisine beş dakikalık bağlantı verir ve dış adresteki web panelinin açık olmasını gerektirir. Webhook bu bota ait değilse düğme görünmez. İndirilen dosya şifresizdir ve bütün üye verilerini içerir, şifreli diskte sakla. Not anahtarı `bot.notes.key` dosyada bulunmaz, ayrıca yedekle. İzleme servisi ayrı kurulduğundan düğme için install-monitor.sh yeniden çalıştırılmalıdır.

Makine dışına aktarım isteğe bağlıdır. Restic paketini kur, ayrı bir uzak depo başlat ve geri okuma denemesi yap. Mümkünse yalnızca eklemeye izin veren kimlik seç. Root erişimiyle /etc/hasan-basri-bot/restic.env içinde RESTIC_REPOSITORY ile sağlayıcı ayarlarını, restic.password içinde parolayı 0600 modunda sakla. Parolayı ayrıca bağımsız güvenli yerde koru. Uzak saklama ve silme politikasını ayrı yönet. Servis yerel yedeklerin sahibi discordbot hesabıyla çalışır. Bu hesabın ele geçirilmesine karşı bağımsız bir saklama politikası önemlidir.

```bash
cd /opt/hasan-basri-bot/current
sudo install -m644 deploy/offsite.service deploy/offsite.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start offsite.service
sudo systemctl enable --now offsite.timer
```

04.30 zamanlayıcısı tamamlanmış kopyaları aktarır. Yerel yedek başarısı uzak aktarımın kanıtı değildir. Uzak erişimi systemctl status offsite.service ve izole bir Restic restore denemesiyle doğrula.

## 6. Onaylı CI/CD

İlk olarak GitHub Actions → Onaylı yayın → Run workflow içinde main seç. publish kapalıyken yalnızca test, şema provası ve bağımlılık taraması çalışır. Bir production onayı istenmez.

**Ön koşul** — Önce ayrı bir test VPS’inde aşağıdaki kurulumu ve hatalı sürümden geri dönüşü doğrula. Manuel v4 kurulumu, systemd, polkit, git, OpenSSH ve root sahipli /usr/local/bin/uv gerekir. GitHub’ın erişebildiği mevcut SSH bağlantısını kullan. Ek port açılmaz. Aşağıdaki tek seferlik geçiş manuel install.sh yöntemini kapatır. İlk denemeden önce current hedefini ve birim dosyalarını kaydet.

1. Sadece bu işlem için ayrı bir Ed25519 anahtarı hazırla. Açık anahtarı test VPS’ine taşı. Kişisel SSH anahtarını GitHub’a yükleme.
2. VPS’te sudo bash /opt/hasan-basri-bot/current/deploy/install-delivery.sh KULLANICI/DEPO /tam/yol/yayin.pub çalıştır. Bu ayrı yönetici kurulumudur. Sonraki yayınlar root veya sudo kullanmaz. hb-trigger yalnızca tam commit kimliğini kabul eder. hb-release sabit ana depodan main’i getirir. Bu hesap yalnızca gerekli systemd birimlerinde belirli işlemleri yapabilir.
3. GitHub production ortamında yalnızca main, zorunlu onaycı ve HB_DEPLOY_HOST, HB_KNOWN_HOSTS, HB_DEPLOY_KEY ortam sırlarını tanımla. Sunucu anahtarını bağımsız olarak doğrula. Özel anahtar yalnızca bu ortamda bulunsun. Repo değişkeni HB_DEPLOY ilk etapta 0 kalsın.
4. Hazır olduğunda HB_DEPLOY=1 yap. main güncellenince doğrulama otomatik başlar. Production onayı gerekir. Elle başlatmak için Run workflow → publish seç. SSH üzerinden SHA iletilir. VPS’te kilitli bağımlılıklar hazırlanır ve main SHA’sı yeniden kontrol edilir. Sonra bot durur, yedek alınır, sürüm bağlantısı değişir, geçiş provası yapılır ve servis başlatılır. Gerçek şema güncellemesi bot açılırken gerçekleşir.
5. Başarılı yayında systemd InvocationID ile botun Discord hazır kaydı eşleşir. Başarısızlıkta önceki koda dönülür. DB otomatik geri yüklenmez. Geriye uyumsuz veri değişikliklerini bu akışla yayımlama. Sonuç için journalctl -u hb-delivery@TAM_SHA.service kullan.

**Acil durdurma** — HB_DEPLOY=0 yap, tetikleyici anahtarını iptal et ve devam eden systemd işini kontrol et. GitHub işini iptal etmek VPS’teki işi otomatik durdurmaz. Manuel yönteme dönüş için bakım penceresinde botu durdur, /opt/hasan-basri-bot/current bağlantısını kaydettiğin root sahipli sürüme geri yönlendir, /var/lib/hb-delivery/current bağlantısını ayrı adla sakla. Polkit kuralını ve tetikleyici erişimini devreden çıkar. Önceki sürümün veri uyumluluğunu doğrulayarak botu başlat.

## Dış erişim ve günlük özet

GitHub Actions için HB_UPTIME_HOST sırrına VPS adresini kaydet ve HB_UPTIME değişkenini 1 yap. VPS dış erişim işini elle de çalıştırabilirsin. GitHub yaklaşık on dakikada bir SSH portuna oturum açmadan bağlanmayı dener. Zamanlama gecikebilir. Üç deneme başarısız olduğunda ve erişim geri geldiğinde geliştirme kanalını kontrol et. SSH erişim kısıtları yanlış alarm üretebilir. Bu kontrol botun Discord durumunu ölçmez. Siteyi de denemek için HB_UPTIME_URL değişkenine `https://hasanbasribot.merd0id.com/` yaz. SSH açık, site kapalıysa bildirim bunu ayrıca belirtir.

Sistem hedefi açıkken izleyici her gün Türkiye saatiyle 09.00 sonrasındaki ilk geçerli ölçümde özet gönderir. İlk rapor kısmi olabilir. Beş dakikalık ortalamalar 24 saat, saatlik boş alan yedi gün tutulur. En az 49 saatlik örnek noktasından sonra günlük değişimlerin medyanı üzerinden tahmin yapılır. Yedekleme hedefleri değişmez.
