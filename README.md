<p align="center">
  <img src="docs/assets/hasan-basri.png" width="200" height="200" alt="Mor zemin üzerinde gülümseyen Hasan Basri maskotu">
</p>

<h1 align="center">Hasan Basri Bot · v12.8.2</h1>

<p align="center">
  Discord oyun toplulukları için Türkçe kayıt, moderasyon, özel ses odaları ve etkinlik yönetimi.
</p>

<p align="center">
  <strong><a href="https://hasanbasribot.merd0id.com/">Tanıtım sitesini aç ↗</a></strong> &nbsp; · &nbsp;
  <a href="https://hasanbasribot.merd0id.com/#kesfet">Komutları keşfet</a> &nbsp; · &nbsp;
  <a href="docs/web-site.md">Web kurulumu</a>
</p>

<p align="center">
  <strong>Python 3.13</strong> · discord.py · SQLite · 100 slash komutu · 23 metin komutu · 25 yardım konusu · <a href="LICENSE">MIT</a>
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

## Karşılama ve Veda Merkezi

Kurucu olarak `/karşılama` komutunu aç veya web panelinde **Yayınlar** bölümüne git. Karşılama, veda, katılım DM’si, üyelik onayı ve sunucu tanıtımı için ayrı şablonlar oluştur. Örnek kartı kontrol et ve kayıtlı sürümü kendine gönder. [Kurulum ve değişkenler](docs/kullanim.md)

## Discord’da ilk komutunu dene

`/yardım` ile rolüne ve kanalına uygun komutları bul. Kurucu metin komutlarını açtıysa aynı kanalda `!` yazarak da rehbere ulaşabilirsin.

| Ne yapmak istiyorsun? | Slash komutu | Varsayılan metin kısayolu |
| --- | --- | --- |
| Bağlantı gecikmesini ölç | `/ping` | `!ping` |
| Bir üyenin profiline bak | `/kullanıcıbilgi` | `!bilgi @Deniz` |
| Cüzdanını aç | `/bakiye` | `!b` |
| Sunucu sıralamasını gör | `/sıralama` | `!top` |
| Casino kullanımını öğren | `/yardım` → Ara | `!.yardim casino` |

**Gizlilik.** Metin komutu ve açma düğmesi kanalda görünür. Düğmeyi yalnızca isteği gönderen üye kullanabilir. Sonuç o üyeye özel açılır. `!ping` gecikmeyi doğrudan kanala yazar.

### Kurucu için komut yönetimi

Metin komutları ilk kurulumda kapalıdır. Mesaj içeriği erişimini ve `ENABLE_EVENTS=1` ayarını doğrula. `/webpanel` → **Komut yönetimi** ekranında kanalları seç, **Etkin** kutusunu işaretle ve kaydet. Varsayılan ön ekler `!` ve `!.`, kişi başına bekleme 3 saniye, açma kartının ömrü 60 saniyedir. Kısayolları komut bazında değiştirebilirsin.

![Örnek verilerle komut yönetimi, ön ekler ve kullanım sayaçları](docs/assets/command-panel.png)

**Otomasyonlar** bölümünde hesap yaşı, ses odası doluluğu, ilk destek yanıtı, toplu silme ve yasaklama kurallarını örnek değerlerle dene. **Notlarım** bölümünde son beş metin sürümünü inceleyip eski bir sürümü taslağa alabilirsin.

### WordPress ve Elementor

[WordPress eklentisini indir](https://github.com/merd0id/hasan-basri-bot/raw/refs/heads/main/docs/downloads/hasan-basri-wordpress.zip) · [Kurulum rehberi](docs/web-site.md)

ZIP’i açmadan WordPress’e yükle, etkinleştir ve tam genişlikte bir sayfanın kısa kod bloğuna `[hasan_basri]` ekle. Yalnızca oyun salonu için `[hasan_basri_oyun]` kullan. Sayfa oyunları, komut rehberini ve görselleri kendi dosyalarından yükler. Discord girişi botun harici paneline yönlendirir.

## Sistemleri keşfet

[Oyunları tarayıcıda dene](https://hasanbasribot.merd0id.com/#oyunlar) · [Örnek ekranlar](https://hasanbasribot.merd0id.com/#ekranlar) · [Aranabilir komut kataloğu](https://hasanbasribot.merd0id.com/#kesfet)

| Yazı tura · `/casino oyun:yazı-tura` | Zar · `/casino oyun:zar` |
| --- | --- |
| ![Yazıda duran 1 TL](services/assets/coin-Y.gif) | ![Zarın üç görünür yüzü](services/assets/die-1.gif) |

## Hasan Basri neler yapar?

Hasan Basri, Discord oyun topluluklarının kendi sunucularında çalıştırabileceği açık kaynaklı bir bottur. Üyeler kayıt başvurusu yapabilir, oyun için takım bulabilir ve geçici ses odalarını yönetebilir. Moderatörler başvuruları, destek taleplerini ve ihlalleri Discord üzerinden takip eder. Sunucu sahibi aynı verileri web panelinde inceleyebilir.

| Alan | Öne çıkan işlevler | Başlangıç |
| --- | --- | --- |
| Üyelik | Başvuru kuyruğu, rol atama, karşılama mesajı | `/kayıt` · `/kayıtlar` |
| Oyun odaları | Takım ilanı, hazır kontrolü, özel oda ve erişim izinleri | `/oyuncuara` · `/odapaneli` |
| Moderasyon | Vaka geçmişi, içerik filtresi, uyarı kademeleri ve yetkili koruması | `/sicil` · `/filtre` · `/korumaayar` |
| Etkinlik | Turnuva, anket, çekiliş, etkinlik duyurusu ve hatırlatma | `/turnuva` · `/etkinlik` |
| Profil ve ekonomi | XP, sezon sıralaması, rozetler, Basri Coin ve banka | `/kullanıcıbilgi` · `/bakiye` |
| Yönetim | Modül ayarları, log yönlendirme, bağlantı durumu ve yayın takvimi | `/panel` · `/ayarlar` · `/webpanel` |

### Üye deneyimi

Botun durumunda görünen `/botbilgi` komutu sürümü, başlangıç zamanını ve site bağlantılarını gösterir. `/yardım` kartındaki **Web sitesini ziyaret et** düğmesi de tanıtım sayfasını açar.

Tek sunucu yapılandırmasında sunucu sahibi `/botbilgi düzenle:True` ile veya **Profili düzenle** düğmesinden botun çevrimiçi durumunu, etkinlik ekranlarını ve Discord uygulama açıklamasını değiştirebilir. `/botbilgi tür:Dinliyor metin:Lo-fi` ekranı hemen gösterir. Aynı ayarlar web panelindeki **Bot durumu** sayfasında da vardır. Değişiklikler tüm sunucularda görünür.

Kişisel ekranı **❌ Kapat** ile silebilirsin. Aynı sunucuda komutu tekrar kullandığında önceki ekranın silinir. Her etkileşim süreyi yeniler. Yardım ve casino sonuçları 5 dakika, kullanıcı bilgisi, bakiye ve seviye 2 dakika, ayarlar 10 dakika sonra silinir. Başarı bildirimleri 30 saniye, hatalar 1 dakika kalır. Devam eden oyun ve işlemler, log kayıtları, kayıt ve destek panelleri bu temizliğin dışındadır.

`/yardım` üyeye yetkisi dahilindeki komutları ve örnekleri gösterir. Örneğin `/oyuncuara oyun:Valorant kişi:5` ile ilan açıldığında oyuncular düğmelerle takıma katılır. Ekip hazır olduğunda ilan sahibi takım odasını açabilir. [Oda yönetimi](docs/v2.md)

**Üye deneyimi** · `/renk` menüsünde adını önizle, favorilerini belirle ve **Uygula** ile kaydet. `/envanter` üzerinden tema ve unvanını seç. `/görev` günün üç görevini gösterir. `/oyuncuara` ilanında kadro dolunca lider takımları dağıtabilir.

**Log filtreleri** · Sunucu sahibi yeni mesaj, davet ve kanal adı değişikliği kartlarından kaynak kanal için ilgili kayıt türünü onayla susturabilir. `/ayarlar` → **Log filtreleri** ekranında tüm kuralları inceleyebilir, seçtiğin kaydı yeniden açabilir ve otomatik sayaç loglarını yönetebilirsin. Sayaç varsayılan olarak sessizdir. Elle yapılan sayaç değişiklikleri, kanal silme ve izin olayları görünür kalır.

**Çevrimiçi hareketi** · Aktif üye sayacı ve Presence Intent açıkken yönetim panelinde son 1 saat, 24 saat, 7 gün veya 30 günü incele. Botlar dahil çevrimiçi ve toplam üye sayıları beş dakikalık aralıklarla 60 gün saklanır. Ölçümler kullanıcı kimliği içermez. Karşılaştırmalar mevcut örnekleri kullanır.

**Mesaj ve renk kayıtları** · Kurucu `/ayarlar → Mesajlar → Mesaj metni` üzerinden önizlemeyi açabilir. Varsayılan olarak kapalıdır. Özel kanallar, botlar ve webhook’lar dahil önbellekteki tekil silme ve düzenlemelerin tam metni yetkili loguna gider. **NSFW içerik göster** varsayılan olarak kapalıdır ve yalnızca metni kapsar. Kart sınırı aşılırsa tam metin için Dosya Ekle izni gerekir. Log erişimi olanlar kaynak kanalı göremeseler de metni okuyabilir. Hassas metin filtresi her şeyi yakalayamaz. Discord’a gönderilen kopya ayar kapanınca silinmez. Renk işlemleri için `/ayarlar → Renkler` menüsünden yetkililere özel `#renk-log` kanalını seç. Kanal yoksa **renk-log oluştur** düğmesi Roller logunun izinlerini kopyalar.

**Başvuru arşivi** · Sonuçlanan başvurular inceleme kanalında kalıcı karta dönüşür. Kart üstlenen ve karar veren yetkiliyi, süreleri, rolleri, takma adı, rengi ve yetkili notunu gösterir. **Başvuru detayları** ve **İşlem geçmişi** yalnızca kayıt ekibine açılır. Form yanıtları karar sonrasında silinir. Takma ad şablonunda `{yaş}` varsa yaş, takma adla birlikte kartta görünür. Kurucu, eski kartları `/kayıtlar` → **Eski kartları güncelle** ile yeni düzene geçirebilir.

**Üye ve davet kayıtları** · `/ayarlar` → **Üyeler** bölümünden yalnızca yetkililerin görebildiği bir kanal seç. Giriş ve çıkışlar için Server Members Intent ve `ENABLE_EVENTS=1` gerekir. Davet modülü açıkken botun Sunucuyu Yönet izni varsa üye logu davet sayaçlarını karşılaştırır. `/davetayar` ile takibi açıkça kapatmak eşleştirmeyi de kapatır. Davet eden tahminidir. Eşleşmeyen girişlerde kart nedenini gösterir. Bot, aktif üyelik boyunca giriş zamanını, kaynak özetini ve varsa olası davet edenin kimliğini tutar. Tam davet bağlantısını ve başvuru metnini karta eklemez.

**Kurucu araçları** · `/panel denetim:True` rol ve log ayarlarını inceler. Web panelinde renk seçiciyle renk ekleyebilir, değiştirebilir ve kullanılmayan renk rollerini tek tek temizleyebilirsin. Duyuruları 30 gün içinde en fazla dört hafta için planla. Etkinlik bildirimi için 15 dakika, 1 saat veya 1 gün öncesini seçebilirsin.

**İsim rengi** için onaylı üyeler `/renk` komutunu kullanır veya `/yardım → İsim rengi` düğmesini açar. Tek paletteki renklerden birini seçebilir ya da **Varsayılan** ile renk rolünü kaldırabilirler. `/rol rol:@Valorant` ise izin verilen oyun rolünü alır veya bırakır. Kurucu, rol seçim menüsünü `/roltanımla panel:True` ile yayınlar.

Sunucu sahibi `/renk → Renk ekle` üzerinden ad ve HEX kodu girer. **Web renk seçici** ile tonu görerek de ekleyebilir. Palet 24 renk ile başlar, toplam 48 renk destekler. Renk rolleri kayıt yetkilisi veya moderatör sınırının altında kalır. Daha üstteki bir rol rengi engellerse kartta rolün adı görünür. Bu rolün rengini Varsayılan yapmak rolü taşıyan herkesi etkiler.

[Web komut rehberinde](https://hasanbasribot.merd0id.com/#kesfet) komut, konu veya açıklamaya göre ara. Discord’daki yardım menüsü yalnızca sana açık komutları gösterir.

![Renk araması ve kullanım örneği](docs/assets/guide-search.png)

Profil kartı seçilen temayı, avatarı, Basri Coin bakiyesini ve seviye ilerledikçe renk değiştiren XP çubuğunu gösterir. Üyeler sekmelerden etkinliklerini, rozetlerini ve sezon sıralamasını inceleyebilir.

![Örnek animasyonlu profil kartı](docs/assets/profile-current.gif)

### Web paneli

[Tanıtım sitesinde](https://hasanbasribot.merd0id.com/) herkes komutları inceleyebilir. **Discord ile giriş** üzerinden web panelini yalnızca bağlı Discord sunucusunun mevcut sahibi açabilir. Kurucu veya yönetici adlı bir rol tek başına erişim sağlamaz. Oturum işlem yapmazsan 15 dakikada, her durumda 8 saatte kapanır.

**Üyeler**, **Başvurular**, **Destek talepleri**, **Çekilişler** ve **Kanallar** sayfaları günlük işleri toplar. **Kurulum** sayfasında komutla yapılan sunucu ayarlarını düzenleyebilirsin. **Ara** düğmesi üye, ayar ve sayfa bulur.

**İstatistikler** sayfasında kimin hangi kanalda ne kadar kaldığını, mesaj ve ses liderlerini, yoğun saatleri ve geçmiş dönemleri incele. Kayıtlar yıl özeti için saklanır, mesaj metni tutulmaz.

**Canlı durum** sayfasında seste kimlerin olduğunu ve üyelerin çevrimiçi durumunu izle. **Önizleme** sayfasında botun gönderdiği mesajları ve kartları kimseye göndermeden gör. Çevrimiçi bilgisi için Presence Intent ve `ENABLE_PRESENCES=1` gerekir, ses kanalları bu izin olmadan da görünür.

**Site görünümü** sayfasında tanıtım sitesinin paletini, yazılarını ve bölümlerini düzenle, sonucu kaydetmeden gör. Site ve panel cihazın açık veya koyu temasını izler. [Site bağlantısı](docs/web-site.md#panelden-renk-ve-yazı-düzenleme) bir kez kurulur.

**Modüller** sayfasında özellikleri kategoriye göre açıp kapatabilir, her modülün ayarlarını ve komutlarını kendi sayfasında görebilirsin. **Sunucu sistemleri** sayfası koruma, uyarı, market, turnuva ve duyuru ayarlarını toplar. Panelden sunucu etkinliğini ve disk kullanımını takip edebilir, üye arayabilir, logları filtreleyebilir ve duyuruları planlayabilirsin. Aşağıdaki masaüstü ve telefon görüntülerinde örnek veriler kullanıldı.

<p align="center">
  <a href="docs/assets/dashboard-1366.png"><img src="docs/assets/dashboard-1366.png" width="74%" alt="Örnek topluluğun etkinlik grafiği ve yönetim paneli, masaüstü"></a>
  <a href="docs/assets/dashboard-390.png"><img src="docs/assets/dashboard-390.png" width="21%" alt="Örnek topluluğun etkinlik grafiği ve yönetim paneli, telefon"></a>
</p>

[Kendi alan adında Discord OAuth2 kurulumu](docs/web-site.md) · [SSH tüneliyle yerel erişim](docs/Hasan-Basri-Kullanim-Kilavuzu.md#web-paneline-giriş)

Yerel panel ayrı çalışır. İsteğe bağlı salt okunur erişim etkinleştirilirse yetkili kullanıcılar SSH tüneli üzerinden sınırlı bir özet görebilir.


### Teknik mimari

Discord Gateway olaylarını, metin kısayollarını ve slash komutlarını **discord.py** işler. Komutlar `cogs/`, iş kuralları `services/`, yetki ve bağlantı yönetimi `core/` altında bulunur. Sunucu ayarları, üyelik kayıtları ve ekonomi hareketleri **SQLite** üzerinde saklanır. **aiohttp** web panelini sunar, **Pillow** profil kartlarını üretir.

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
| `/casino oyun:zar tahmin:tek bahis:20` | Casino açıkken üyeler | Üç yüzün toplamını tahmin et. |
| `/kullanıcıbilgi` | Herkes | Kendi profilini aç. Başka bir üye için üye alanını doldur. **Avatarı aç** ile görseli Discord içinde tam boyutta gör. |
| `/afk sebep:Moladayım` | Herkes | Uzakta durumunu açar. Kaldırmak için `/afk` yaz. |
| `/oyuncuara oyun:Valorant kişi:5` | Herkes | Beş kişilik ekip ilanı açar. |
| `/sıralama dönem:Hafta ölçüt:Ses süresi` | Herkes | Haftalık ses sıralamasında gezin. Birden fazla sayfa varsa **Sıram** ile yerini bul. |
| `/rol rol:@Mavi` | Onaylı üye | İzin verilen renk rolünü alır veya bırakır. |
| `/kayıtlar` | Kayıt yetkilisi, moderatör veya kurucu | Bekleyen başvuruları açar. |
| `/sicil üye:@Deniz` | Moderatör veya kurucu | Son sekiz işlemi gerekçeleriyle gösterir. |
| Üyeye sağ tık → **Uygulamalar** | Menüye göre değişir | Profili veya sicili açar, uyarı verir. Mesajda **Yetkiliye bildir** çıkar. [Ayrıntılar](docs/kullanim.md#sağ-tık-menüsü) |
| `/etkinlik başlık:Oyun gecesi dakika:60` | Moderatör veya kurucu | Bir saat sonra başlayacak etkinliği duyurur. |
| `/panel` | Kurucu | Sistemleri ve ek özellikleri yönetir. |

### Basri Coin cüzdanı

`/bakiye` kişisel kartını ve günlük ödül durumunu gösterir. Ödül hazırsa `/günlük` ile 50 Basri Coin alabilirsin. Bekleme süresinde kartta geri sayım ve yerel saat görünür. Aşağıdaki tutar ve oyun istatistikleri örnektir.

<img src="docs/assets/basri-coin.png" width="560" alt="Basri Coin cüzdanı. 12.450 Basri Coin, 126 oyun, 79 galibiyet ve yüzde 63 kazanma oranı.">

`/casino bahis:20` ile masa seç. Bahis 1–100.000 Basri Coin, varsayılan 5. Ödemeler bahsi içerir. Gerçek paraya çevrilemez.

- **Zar** · `/casino oyun:zar tahmin:tek bahis:20` görünen üç yüzün toplamına oynar. Doğru tahmin 2×.
- **Yazı tura** · `/casino oyun:yazı-tura bahis:20 tahmin:yazı` · Para yavaşlayarak sonuç yüzünde durur. Sayılı yüz yazı, ay yıldız tura. Doğru tahmin 2×.
- **Blackjack** · Kart al veya dur. As 1 veya 11 sayılır. Masa 17’de durur. Kazanç 2×, eşitlikte iade. İlk iki kartta 21 oyunu bitirir. /casino ile devam et. 15 dakika hamle yapmazsan bahis kaybolur.
- **Rulet** · Kırmızı, siyah veya 18 sayılık aralık 2×, düzine 3×, yeşil veya belirli bir sayı 36× öder. Sıfır hiçbir aralığa girmez.

1 TL görselleri · TCMB, Wikimedia Commons [ön yüz](https://commons.wikimedia.org/wiki/File:1TL_obverse.png) ve [arka yüz](https://commons.wikimedia.org/wiki/File:1TL_reverse.png).

## Yayın ve güvenlik

GitHub’a kod göndermek çalışan VPS sürümünü değiştirmez. [Yayın rehberi](docs/yayin.md) kurulum, Docker, günlükler ve yedeklemeyi kapsar. Güvenlik açığı bulduysan [özel bildirim adımlarını](SECURITY.md) izle.

## Lisans

[MIT](LICENSE) kapsamında kullanabilir, değiştirebilir ve dağıtabilirsin. Kopyalarda telif ve lisans bildirimlerini koru.
