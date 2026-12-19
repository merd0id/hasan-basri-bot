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
  <a href="docs/yayin.md">Linux VPS</a> ·
  <a href="CHANGELOG.md">Sürüm geçmişi</a>
</p>

## v3.3.1 • Geliştirici rehberi

[İlk değişikliğini yap](docs/gelistirme.md) · [Mimari şemayı incele](docs/mimari.md) · [SQLite tablolarını bul](docs/veri.md)

### Topluluk

Discord sunucu etiketi için 100 Basri Coin ve 100 XP, adındaki **∮** için 50 Basri Coin, 50 XP ve kalıcı rozet kazan. Her ödül bir kez verilir. [Etiket ödülleri](docs/Hasan-Basri-Kullanim-Kilavuzu.md#etiket-ödülleri)

Kurucu, `/temizle` menüsünden 11 kapsam arasından seçim yapabilir. [Önizleme ve onay adımları](docs/Hasan-Basri-Kullanim-Kilavuzu.md#temizle)

![Örnek animasyonlu profil kartı](docs/assets/profile-v3.gif)

- `/kullanıcıbilgi` ile beş sekmeli profil, aktivite ve sezon ekranlarını aç.
- `/bakiye` ile bankayı yönet. `/market` ile günlük indirimi gör.
- `/oyuncuara` ile yedekli bir kadro kur ve herkes hazır olduğunda özel oda aç.
- `/webpanel` ile yayınları planla, logları filtrele ve sistem sağlığını izle.

[Geçiş ve yayın](docs/yayin.md) · [Özellikler ve örnekler](docs/Hasan-Basri-Kullanim-Kilavuzu.md#v30-ile-başla)

## İçerik denetimi

[Kurucu ve moderatör kılavuzu](docs/icerik-denetimi.md) · [Sunucu kuralları](docs/kurallar.md)

Kurucu, özel moderasyon kanalını ayarladıktan sonra `/filtre nsfw:izle` ile bağlantı ve görsel denetimini deneyebilir. Otomatik kaldırma ayrıca açılır. Üyeler botun özel mesajından karara itiraz edebilir.

## Nereden başlamalıyım?

| Amacım | İlk adım |
| --- | --- |
| Botu Discord’da kullanmak | `/yardım` → **Ara** → `dogum gunu` yazarak örnek bir komut kartı aç. |
| Sunucumu yapılandırmak | `/kurulum` ile rolleri seç, `/panel` ile [topluluk özelliklerini](docs/topluluk.md) yönet. |
| Kendi botumu çalıştırmak | [Discord izinlerini ve ortam değişkenlerini ayarla](docs/kurulum.md). |
| Koda katkıda bulunmak | [Mimariyi incele](docs/mimari.md) ve [katkı rehberini](CONTRIBUTING.md) takip et. |

<a id="kurulum"></a>

## Hızlı başlangıç

[Git](https://git-scm.com/) ve [uv](https://docs.astral.sh/uv/) kurulu bir terminalde depoyu indir. Testler Discord token’ı gerektirmez.

```bash
git clone https://github.com/merd0id/hasan-basri-bot.git
cd hasan-basri-bot
bash kontrol.sh
```

Windows PowerShell’de son satır yerine `.\kontrol.bat` çalıştır. Betik Python 3.13 ortamını hazırlar ve `uv.lock` içindeki sürümleri kurar.

[Kurulum rehberindeki](docs/kurulum.md) adımlarla `.env.example` dosyasından yerel bir `.env` oluştur. Ayrı bir test uygulaması kullan ve token’ı gizli tut. macOS ve Linux’ta `bash baslat.command`, Windows’ta `.\baslat.bat` ile başlat. Discord’da `/ping` ile bağlantıyı doğrula.

Windows’ta yerel botu kapatmak için ikinci bir PowerShell penceresinde proje klasöründen `.\durdur.bat` çalıştır. [Üç Windows betiği neden proje kökünde?](docs/kurulum.md#windows-betikleri)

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

## v2.0.0 • Oyun odaları ve sunucu yönetimi

[Özel Oda 2.0 rehberi](docs/v2.md) ile geçici ses odalarını kur. Oda sahipleri kanal sohbetinden erişim, kapasite ve sahiplik yönetebilir. Arkadaşlarınla `/arena` üzerinden turnuva düzenle veya `/topluluk` ile öneri oylaması aç.

Sunucu sahibiysen `/webpanel` ile tek kullanımlık giriş kodu al. Başvuru ve destek yoğunluğunu gör, sohbet korumasını ve ek özellikleri yönet. VPS bağlantısı için [SSH tüneli ve panel rehberini](docs/v2.md) kullan.

[![Hasan Basri v3.0.0 yönetim paneli, örnek sunucu verileri](docs/assets/panel-v3.png)](docs/Hasan-Basri-Kullanim-Kilavuzu.md#web-paneline-giriş)

## Yayın ve güvenlik

GitHub’a kod göndermek çalışan VPS sürümünü değiştirmez. [Yayın rehberi](docs/yayin.md) kurulum, Docker, günlükler ve yedeklemeyi kapsar. Güvenlik açığı bulduysan [özel bildirim adımlarını](SECURITY.md) izle.

## Lisans

[MIT](LICENSE) kapsamında kullanabilir, değiştirebilir ve dağıtabilirsin. Kopyalarda telif ve lisans bildirimlerini koru.
