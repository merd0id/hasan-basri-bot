<p align="center">
  <img src="docs/assets/hasan-basri.png" width="200" height="200" alt="Mor zemin üzerinde gülümseyen Hasan Basri maskotu">
</p>

<h1 align="center">Hasan Basri Bot</h1>

<p align="center">
  Discord oyun toplulukları için Türkçe kayıt, moderasyon ve etkinlik botu.
</p>

<p align="center">
  <strong>Python 3.13</strong> · discord.py · SQLite · 100 komut · 25 yardım konusu · <a href="LICENSE">MIT</a>
</p>

<p align="center">
  <a href="docs/Hasan-Basri-Kullanim-Kilavuzu.pdf">PDF kılavuz</a> ·
  <a href="docs/Hasan-Basri-Kullanim-Kilavuzu.md">100 komut ve web paneli</a> ·
  <a href="docs/kurulum.md">Kurulum</a> ·
  <a href="#komutlar">Temel komutlar</a> ·
  <a href="docs/kullanim.md">Kullanım rehberi</a> ·
  <a href="docs/entegrasyonlar.md">Entegrasyonlar ve CI/CD</a> ·
  <a href="docs/yayin.md">Linux VPS</a> ·
  <a href="CHANGELOG.md">Sürüm geçmişi</a>
</p>

## Hasan Basri neler yapar?

Hasan Basri, Discord oyun topluluklarının kendi sunucularında çalıştırabileceği açık kaynaklı bir bottur. Üyeler kayıt başvurusu yapabilir, oyun için takım bulabilir ve geçici ses odalarını yönetebilir. Moderatörler başvuruları, destek taleplerini ve ihlalleri Discord üzerinden takip eder. Sunucu sahibi aynı verileri web panelinde inceleyebilir.

| Alan | Öne çıkan işlevler | Başlangıç |
| --- | --- | --- |
| Üyelik | Başvuru kuyruğu, rol atama, karşılama mesajı | `/kayıt` · `/kayıtlar` |
| Oyun odaları | Takım ilanı, hazır kontrolü, özel oda ve erişim izinleri | `/oyuncuara` · `/odapaneli` |
| Moderasyon | Vaka geçmişi, içerik filtresi, itiraz ve kanal temizliği | `/sicil` · `/filtre` · `/temizle` |
| Etkinlik | Anket, çekiliş, etkinlik duyurusu ve katılım takibi | `/oylama` · `/çekiliş` |
| Profil ve ekonomi | XP, sezon sıralaması, rozetler, Basri Coin ve banka | `/kullanıcıbilgi` · `/bakiye` |
| Yönetim | Modül ayarları, log yönlendirme, bağlantı durumu ve yayın takvimi | `/panel` · `/ayarlar` · `/webpanel` |

### Üye deneyimi

`/yardım` üyeye yetkisi dahilindeki komutları ve örnekleri gösterir. Örneğin `/oyuncuara oyun:Valorant kişi:5` ile ilan açıldığında oyuncular düğmelerle takıma katılır. Ekip hazır olduğunda ilan sahibi takım odasını açabilir. [Oda yönetimi](docs/v2.md)

Profil kartında seviye, XP ilerlemesi ve Basri Coin bakiyesi yer alır. Üyeler sekmelerden etkinliklerini, rozetlerini ve sezon sıralamasını inceleyebilir.

![Örnek animasyonlu profil kartı](docs/assets/profile-v3.gif)

### Web paneli

Kurucu, `/webpanel` ile tek kullanımlık kod alır. Panelde üye araması, log filtreleri, etkinlik grafikleri, sistem sağlığı ve duyuru planlama bulunur. İsteğe bağlı OAuth2 ile moderatörlere salt okunur bir özet açılabilir. Panel varsayılan olarak `127.0.0.1:8765` üzerinden çalışır. VPS'e bilgisayardan veya telefondan [SSH tüneliyle bağlan](docs/Hasan-Basri-Kullanim-Kilavuzu.md#web-paneline-giriş).

[![Örnek sunucu verileriyle yönetim paneli](docs/assets/panel-v3.png)](docs/Hasan-Basri-Kullanim-Kilavuzu.md#web-paneline-giriş)

### Teknik mimari

Discord Gateway olaylarını ve slash komutlarını **discord.py** işler. Komutlar `cogs/`, iş kuralları `services/`, yetki ve bağlantı yönetimi `core/` altında bulunur. Sunucu ayarları, üyelik kayıtları ve ekonomi hareketleri **SQLite** üzerinde saklanır. **aiohttp** web panelini sunar, **Pillow** profil kartlarını üretir.

[Mimari şema](docs/mimari.md) · [Veri modeli](docs/veri.md) · [Geliştirici rehberi](docs/gelistirme.md) · [Katkıda bulun](CONTRIBUTING.md)

<a id="kurulum"></a>

## Hızlı başlangıç

[Git](https://git-scm.com/) ve [uv](https://docs.astral.sh/uv/) kurulu bir terminalde depoyu indir. Testler Discord token’ı gerektirmez.

```bash
git clone https://github.com/merd0id/hasan-basri-bot.git
cd hasan-basri-bot
bash kontrol.sh
```

Windows PowerShell için `bash kontrol.sh` yerine `.\kontrol.bat` çalıştır. Bu adım Python 3.13 ortamını hazırlar, `uv.lock` ile bağımlılıkları eşitler ve testleri çalıştırır.

Tek sunuculu kurulum varsayılandır. Kurucu, `/ayarlar → Yetki denetimi` üzerinden botun genel izinlerini görebilir. [Özel kurulum ve yedek provası](docs/guvenli-kurulum.md)

[Kurulum rehberine](docs/kurulum.md) göre ayrı bir Discord test uygulaması oluştur ve `.env.example` dosyasını yerel `.env` dosyana kopyala. Token’ı Git’e ekleme.

| Platform | Başlat | Durdur |
| --- | --- | --- |
| macOS ve Linux | `bash baslat.command` | `Ctrl+C` |
| Windows PowerShell | `.\baslat.bat` | İkinci terminalden `.\durdur.bat` |

Discord’da `/ping` ile bağlantıyı doğrula. `/kurulum` ile moderatör ve üye rollerini seç. Log kanallarını `/ayarlar` üzerinden yapılandır. [İçerik denetimi](docs/icerik-denetimi.md) ve [sunucu kuralları](docs/kurallar.md) için ilgili rehberlere bak.

<a id="komutlar"></a>

## Temel komutlar

Örneklerdeki alanları Discord’un komut menüsünden doldur. `@Deniz` gibi adlar yerine sunucundaki gerçek üyeyi veya rolü seç.

| Komut örneği | Kim kullanabilir? | Sonuç |
| --- | --- | --- |
| `/yardım` | Herkes | Yetkine göre konu ve komutları listeler. |
| `/oyun tür:zar tahmin:tek` | Oyunlar açıkken herkes | Tek veya çift seç. Giriş 5 Basri Coin, doğru tahminin ödülü 10. Animasyon için botun Dosya Ekle izni gerekir. |
| `/kullanıcıbilgi` | Herkes | Kendi profilini aç. Başka bir üye için üye alanını doldur. **Avatarı aç** ile görseli büyüt. |
| `/afk sebep:Moladayım` | Herkes | Uzakta durumunu açar. Kaldırmak için `/afk` yaz. |
| `/oyuncuara oyun:Valorant kişi:5` | Herkes | Beş kişilik ekip ilanı açar. |
| `/sıralama dönem:Hafta ölçüt:Ses süresi` | Herkes | Haftalık ses sıralamasında gezin. Birden fazla sayfa varsa **Sıram** ile yerini bul. |
| `/rol rol:@Mavi` | Onaylı üye | İzin verilen renk rolünü alır veya bırakır. |
| `/kayıtlar` | Kayıt yetkilisi, moderatör veya kurucu | Bekleyen başvuruları açar. |
| `/sicil üye:@Deniz` | Moderatör veya kurucu | Son sekiz işlemi gerekçeleriyle gösterir. |
| `/etkinlik başlık:Oyun gecesi dakika:60` | Moderatör veya kurucu | Bir saat sonra başlayacak etkinliği duyurur. |
| `/panel` | Kurucu | Sistemleri ve ek özellikleri yönetir. |

### Basri Coin cüzdanı

`/bakiye` kişisel kartını ve günlük ödül durumunu gösterir. Ödül hazırsa `/günlük` ile 50 Basri Coin alabilirsin. Bekleme süresinde kartta geri sayım ve yerel saat görünür. Aşağıdaki tutar ve oyun istatistikleri örnektir.

<img src="docs/assets/basri-coin.png" width="560" alt="Basri Coin cüzdanı. 12.450 Basri Coin, 126 oyun, 79 galibiyet ve yüzde 63 kazanma oranı.">

Zar atmak için `/oyun` komutunda **tür** olarak **zar**, **tahmin** olarak **tek** veya **çift** seç. Tahmin girmezsen ücret alınmaz. Görseller için botun ilgili kanalda **Dosya Ekle** izni olmalı. Animasyonu oynatmayan istemcilerde de sonuç yazıyla gösterilir.

## Yayın ve güvenlik

GitHub’a kod göndermek çalışan VPS sürümünü değiştirmez. [Yayın rehberi](docs/yayin.md) kurulum, Docker, günlükler ve yedeklemeyi kapsar. Güvenlik açığı bulduysan [özel bildirim adımlarını](SECURITY.md) izle.

## Lisans

[MIT](LICENSE) kapsamında kullanabilir, değiştirebilir ve dağıtabilirsin. Kopyalarda telif ve lisans bildirimlerini koru.
