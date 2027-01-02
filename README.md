<p align="center">
  <img src="docs/assets/hasan-basri.png" width="200" height="200" alt="Mor zemin üzerinde gülümseyen Hasan Basri maskotu">
</p>

<h1 align="center">Hasan Basri Bot · v15.4.3</h1>

<p align="center">
  Discord oyun toplulukları için Türkçe kayıt, moderasyon, özel ses odaları ve etkinlik yönetimi.
</p>

<p align="center">
  <strong><a href="https://hasanbasribot.merd0id.com/">Tanıtım sitesini aç ↗</a></strong> &nbsp; · &nbsp;
  <a href="https://hasanbasribot.merd0id.com/#kesfet">Komutları keşfet</a> &nbsp; · &nbsp;
  <a href="docs/web-site.md">Web kurulumu</a>
</p>

<p align="center">
  <strong>Python 3.13</strong> · discord.py · SQLite · 98 slash komutu · 26 metin komutu · 7 oyun · <a href="LICENSE">MIT</a>
</p>

<p align="center">
  <a href="docs/Hasan-Basri-Kullanim-Kilavuzu.pdf">PDF kılavuz</a> ·
  <a href="docs/Hasan-Basri-Kullanim-Kilavuzu.md">98 komut ve web paneli</a> ·
  <a href="docs/kurulum.md">Kurulum</a> ·
  <a href="#komutlar">Temel komutlar</a> ·
  <a href="docs/kullanim.md">Kullanım rehberi</a> ·
  <a href="docs/entegrasyonlar.md">Entegrasyonlar ve CI/CD</a> ·
  <a href="docs/yayin.md">Linux VPS</a> ·
  <a href="CHANGELOG.md">Sürüm geçmişi</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/site-acik.webp">
    <img src="docs/assets/site-koyu.webp" alt="Tanıtım sitesinin ana sayfası, Takım hazır mı? Basri hazır.">
  </picture>
</p>

**İçindekiler** · [Neler yapar?](#neler-yapar) · [Ekran görüntüleri](#ekran-görüntüleri) · [Proje yapısı](#proje-yapısı) · [Hızlı başlangıç](#hızlı-başlangıç) · [Temel komutlar](#temel-komutlar) · [Basri Coin ve casino](#basri-coin-ve-casino) · [Belgeler](#belgeler)

## Neler yapar?

Hasan Basri, Discord oyun topluluklarının kendi sunucularında çalıştırabileceği açık kaynaklı bir bottur. Üyeler kayıt başvurusu yapar, oyun için takım bulur ve geçici ses odalarını yönetir. Moderatörler başvuruları, destek taleplerini ve ihlalleri Discord üzerinden takip eder. Sunucu sahibi hepsini web panelinden de yönetir.

| Alan | Öne çıkan işlevler | Başlangıç |
| --- | --- | --- |
| Üyelik | Başvuru kuyruğu, rol atama, karşılama ve veda mesajları | `/kayıt` · `/kayıtlar` · `/karşılama` |
| Oyun odaları | Takım ilanı, hazır kontrolü, özel oda ve erişim izinleri | `/oyuncuara` · `/odapaneli` |
| Moderasyon | Vaka geçmişi, içerik filtresi, uyarı kademeleri ve yetkili koruması | `/sicil` · `/filtre` · `/korumaayar` |
| Destek | Özel talep kanalı, yetkili atama, puanlama ve rapor | `/destek` · `/talep` |
| Etkinlik | Turnuva, anket, çekiliş, etkinlik duyurusu ve hatırlatma | `/turnuva` · `/etkinlik` · `/çekiliş` |
| Profil ve ekonomi | XP, sezon sıralaması, rozetler, Basri Coin, market ve casino | `/kullanıcıbilgi` · `/bakiye` · `/casino` |
| Takviye ve vakit | Nitro takviyesi kademeleri, kişisel rol, ses ve yazı basamakları, haftanın yıldızları | `/takviye` · `/vakit` |
| İstatistik | Kalıcı mesaj ve ses kayıtları, üye profili dağılımları, grafikler, yıl özeti | `/istatistik` · `/yılözeti` |
| Yönetim | Modül ayarları, log yönlendirme, bağlantı durumu ve yayın takvimi | `/panel` · `/ayarlar` · `/webpanel` |

## Ekran görüntüleri

Panel ve site görüntüleri v12.8.2 sürümünden alındı. Sunucu, üyeler ve sayılar örnektir.

### Web paneli

<p align="center">
  <a href="docs/assets/dashboard-1366.png"><img src="docs/assets/dashboard-1366.png" width="74%" alt="Genel bakış sayfası, masaüstü"></a>
  <a href="docs/assets/dashboard-390.png"><img src="docs/assets/dashboard-390.png" width="22.5%" alt="Genel bakış sayfası, telefon"></a>
</p>

<table>
  <tr>
    <td width="50%" align="center"><a href="docs/assets/panel-canli.webp"><img src="docs/assets/panel-canli.webp" alt="Canlı durum sayfasında ses kanalları ve aktif üyeler"></a><br><strong>Canlı durum</strong><br>Seste ve çevrimiçi olanlar, 10 saniyede bir yenilenir.</td>
    <td width="50%" align="center"><a href="docs/assets/panel-istatistik.webp"><img src="docs/assets/panel-istatistik.webp" alt="İstatistikler sayfasında aylık toplamlar ve sıralama"></a><br><strong>İstatistikler</strong><br>Ses, mesaj ve kanal liderleri. Liste CSV olarak iner.</td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="docs/assets/panel-uyeler.webp"><img src="docs/assets/panel-uyeler.webp" alt="Üyeler sayfasında arama, filtreler ve üye listesi"></a><br><strong>Üyeler</strong><br>Üye ara, sicilini incele, işlem yap.</td>
    <td width="50%" align="center"><a href="docs/assets/panel-moduller.webp"><img src="docs/assets/panel-moduller.webp" alt="Modüller sayfasında açma ve kapama anahtarları"></a><br><strong>Modüller</strong><br>Özellikleri tek tek açıp kapat.</td>
  </tr>
  <tr>
    <td width="50%" align="center"><a href="docs/assets/panel-onizleme.webp"><img src="docs/assets/panel-onizleme.webp" alt="Önizleme sayfasında örnek seviye kartı"></a><br><strong>Önizleme</strong><br>Botun mesajlarını kimseye göndermeden gör.</td>
    <td width="50%" align="center"><a href="docs/assets/panel-site.webp"><img src="docs/assets/panel-site.webp" alt="Site görünümü sayfasında paletler ve önizleme"></a><br><strong>Site görünümü</strong><br>Palet ve yazıları canlı önizlemeyle düzenle.</td>
  </tr>
</table>

<p align="center">
  <img src="docs/assets/mobil-canli.webp" width="30%" alt="Telefonda canlı durum">
  <img src="docs/assets/mobil-uyeler.webp" width="30%" alt="Telefonda üye listesi">
  <img src="docs/assets/mobil-istatistik.webp" width="30%" alt="Telefonda istatistikler">
</p>

Paneli yalnızca bağlı Discord sunucusunun mevcut sahibi **Discord ile giriş** üzerinden açabilir. Kurucu veya yönetici adlı bir rol tek başına erişim sağlamaz. Oturum işlem yapmazsan 15 dakikada, her durumda 8 saatte kapanır. Çevrimiçi bilgisi için Presence Intent ve `ENABLE_PRESENCES=1` gerekir.

[Kendi alan adında Discord OAuth2 kurulumu](docs/web-site.md) · [SSH tüneliyle yerel erişim](docs/Hasan-Basri-Kullanim-Kilavuzu.md#web-paneline-giriş)

### Discord kartları

Bot bu kartları kendisi çizer. Üye temasını, çerçevesini ve renklerini `/kart` ile seçer.

| Profil · `/kullanıcıbilgi` | Seviye · `/seviye` |
| --- | --- |
| ![Örnek animasyonlu profil kartı](docs/assets/profile-current.gif) | ![Örnek seviye kartı](services/site/gallery/kart-seviye.webp) |
| **Cüzdan** · `/bakiye` | **Sıralama** · `/sıralama` |
| ![Örnek Basri Coin cüzdanı](docs/assets/basri-coin.png) | ![Örnek haftalık ses sıralaması](services/site/gallery/kart-siralama.webp) |
| **Turnuva** · `/turnuva` | **Grafik** · `/grafik` |
| ![Örnek turnuva eşleşme tablosu](services/site/gallery/kart-turnuva.webp) | ![Örnek haftalık mesaj grafiği](services/site/gallery/kart-grafik.webp) |

### Tanıtım sitesi

[Oyunları tarayıcıda dene](https://hasanbasribot.merd0id.com/#oyunlar) veya [komut rehberinde ara](https://hasanbasribot.merd0id.com/#kesfet). Site ve panel cihazın açık ya da koyu temasını izler.

<p align="center">
  <img src="docs/assets/casino.webp" width="48%" alt="Tarayıcıda oynanan rulet masası">
  <img src="docs/assets/guide-search.png" width="50%" alt="Komut rehberinde renk araması">
</p>

## Proje yapısı

Discord olaylarını ve komutlarını **discord.py**, web panelini **aiohttp**, görsel kartları **Pillow** üretir. Bütün veriler tek bir **SQLite** dosyasında durur. Bot ve panel aynı süreçte çalışır.

```mermaid
flowchart LR
    U["Discord üyeleri"] -->|Komut, düğme, olay| C
    O["Sunucu sahibi"] -->|Tarayıcı| D
    subgraph BOT["Bot süreci"]
        P["core<br>bağlantı ve yetki"] --> C["cogs<br>komutlar ve olaylar"]
        D["cogs/dashboard.py<br>web paneli"] --> S
        C --> S["services<br>iş kuralları ve kartlar"]
        S --> B["database<br>şema ve sorgular"]
        C --> B
    end
    B --> Q[(SQLite)]
    S -->|Site renkleri ve yazıları| W["Tanıtım sitesi"]
```

```text
hasan-basri-bot/
├── main.py              Başlangıç noktası
├── core/                Bağlantı, yapılandırma, yetki, yardım ve log merkezi
├── cogs/                Slash komutları, düğmeler ve olay dinleyicileri
│   ├── registration.py  Üyelik başvuruları
│   ├── moderation.py    Moderasyon komutları
│   ├── casino.py        Casino masası
│   ├── rooms.py         Geçici ses odaları
│   └── dashboard.py     Web panelinin sunucusu, oturumlar ve API
├── services/            Komut ve panelin ortak iş kuralları
│   ├── canvas.py        Kartların ortak zemini ve yazı tipi
│   ├── stats_report.py  İstatistik raporları
│   ├── panel/           Web panelinin HTML, CSS ve JavaScript dosyaları
│   ├── site/            Tanıtım sitesi ve tarayıcı oyunları
│   └── assets/          Oyun görselleri ve Inter yazı tipi
├── database/            SQLite tabloları, sorgular ve işlem sınırları
├── deploy/              VPS kurulumu, systemd, yedek, izleme, WordPress
├── tools/               Görsel, rehber ve site paketi üreticileri
├── tests/               Discord bağlantısı gerektirmeyen testler
├── docs/                Kılavuzlar ve ekran görüntüleri
└── .github/workflows/   Kontrol, yayın, bildirim ve erişim takibi
```

| Değiştirmek istediğin | Bakacağın yer |
| --- | --- |
| Bir komutun davranışı | `cogs/` içindeki ilgili dosya, kuralları için `services/` |
| Yardım metni ve komut konusu | `core/help_content.py` |
| Kart renkleri | `core/theme.py` |
| Casino kuralları ve ödemeler | `services/games.py` |
| Panel sayfası | `services/panel/` ve `cogs/dashboard.py` |
| Tablo veya sorgu | `database/` ve [veri sözlüğü](docs/veri.md) |

[Ayrıntılı kod haritası](docs/mimari.md) · [Geliştirici rehberi](docs/gelistirme.md) · [Katkıda bulun](CONTRIBUTING.md)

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
| `/yardım` | Herkes | Yapmak istediğin işi sorar, yetkine uygun komutları listeler. |
| `/casino oyun:zar tahmin:tek bahis:20` | Casino açıkken üyeler | Üç yüzün toplamını tahmin et. |
| `/kullanıcıbilgi` | Herkes | Kendi profilini aç. Başka bir üye için üye alanını doldur. **Avatarı aç** ile görseli Discord içinde tam boyutta gör. |
| `/afk sebep:Moladayım` | Herkes | Seni etiketleyenlere durumunu gösterir. Mesaj yazınca kalkar. |
| `/oyuncuara oyun:Valorant kişi:5` | Herkes | Beş kişilik ekip ilanı açar. |
| `/sıralama dönem:Hafta ölçüt:Ses süresi` | Herkes | Haftalık ses sıralamasının ilk 10’unu ve kendi sıranı gör. Düğmelerle ölçüt değiştir. |
| `/rol rol:@Mavi` | Onaylı üye | İzin verilen renk rolünü alır veya bırakır. |
| `/kayıtlar` | Kayıt yetkilisi, moderatör veya kurucu | Bekleyen başvuruları açar. |
| `/onayla üye:@Deniz isim:Deniz yaş:24` | Kayıt yetkilisi, moderatör veya kurucu | Formu dolduramayan üyeyi elle kaydeder. |
| `/üyekartı üye:@Deniz` | Kurucu | Üyenin yaş, cinsiyet, doğum günü, oyun ve rengini elle yazar, kayıtsızsa kaydeder. |
| `/yetkili` | Moderatör veya kurucu | Bekleyen işleri tek listede gösterir. Üstlenir, sonuçlandırır veya devredersin. |
| `/sicil üye:@Deniz` | Moderatör veya kurucu | İşlemleri gerekçeleriyle sayfa sayfa gösterir, türe göre süzer. |
| Üyeye sağ tık → **Uygulamalar** | Menüye göre değişir | Profili veya sicili açar, uyarı verir. Mesajda **Yetkiliye bildir**, **Yıldız ver / geri al** ve **Etkinlik yanıtları** çıkar. [Ayrıntılar](docs/kullanim.md#sağ-tık-menüsü) |
| `/etkinlik başlık:Oyun gecesi zaman:cuma 21:00` | Moderatör veya kurucu | Etkinliği duyurur, katılacakları başlangıçtan önce etiketler. |
| `/panel` | Kurucu | Sistemleri ve ek özellikleri yönetir. |

[98 komutun tamamı](docs/Hasan-Basri-Kullanim-Kilavuzu.md#komut-dizini)

### Metin komutları

`/yardım` rolüne ve kanalına uygun komutları gösterir. Kurucu metin komutlarını açtıysa aynı kanalda `!` yazarak da rehbere ulaşabilirsin. **Kısayollar** düğmesi bütün `!` komutlarını tek kartta gösterir.

| Ne yapmak istiyorsun? | Slash komutu | Varsayılan metin kısayolu |
| --- | --- | --- |
| Bağlantı gecikmesini ölç | `/ping` | `!ping` |
| Bir üyenin profiline bak | `/kullanıcıbilgi` | `!bilgi @Deniz` |
| Cüzdanını aç | `/bakiye` | `!b` |
| Sunucu sıralamasını gör | `/sıralama` | `!top` |
| Bu ayın ses sıralamasını gör | `/sıralama` | `!top ses ay` |
| Uzakta olduğunu bildir | `/afk` | `!afk yemekteyim` |
| Casino kullanımını öğren | `/yardım` → Ara | `!.yardim casino` |

**Gizlilik.** Metin komutu ve açma düğmesi kanalda görünür. Düğmeyi yalnızca isteği gönderen üye kullanabilir. Sonuç o üyeye özel açılır. `!sıralama`, `!seviye`, `!zenginler`, `!afk` ve `!ping` düğme beklemez, sonucu herkesin göreceği şekilde kanala yazar. Sıralamanı yalnız kendin görmek için slash komutunu kullan.

Metin komutları ilk kurulumda kapalıdır. Mesaj içeriği erişimini ve `ENABLE_EVENTS=1` ayarını doğrula. `/webpanel` → **Komut yönetimi** ekranında kanalları seç, **Etkin** kutusunu işaretle ve kaydet. Varsayılan ön ekler `!` ve `!.`, kişi başına bekleme 3 saniye, açma kartının ömrü 60 saniyedir. Kısayolları komut bazında değiştirebilirsin.

![Komut yönetimi sayfasında ön ekler, kısayollar ve kullanım sayaçları](docs/assets/command-panel.png)

## Basri Coin ve casino

`/bakiye` kişisel kartını ve günlük ödül durumunu gösterir. Ödül hazırsa `/günlük` ile 50 Basri Coin alabilirsin. Bekleme süresinde kartta geri sayım ve yerel saat görünür.

`/casino bahis:20` ile yedi masadan birini seç. Bahis 1–100.000 Basri Coin, varsayılan 5. Ödemeler bahsi içerir. Gerçek paraya çevrilemez.

| Yazı tura · `/casino oyun:yazı-tura` | Zar · `/casino oyun:zar` |
| --- | --- |
| ![Yazıda duran 1 TL](services/assets/coin-Y.gif) | ![Zarın üç görünür yüzü](services/assets/die-1.gif) |

- **Zar** · `/casino oyun:zar tahmin:tek bahis:20` görünen üç yüzün toplamına oynar. Doğru tahmin 2×.
- **Yazı tura** · `/casino oyun:yazı-tura bahis:20 tahmin:yazı` · Para yavaşlayarak sonuç yüzünde durur. Sayılı yüz yazı, ay yıldız tura. Doğru tahmin 2×.
- **Blackjack** · Kart al veya dur. As 1 veya 11 sayılır. Masa 17’de durur. Kazanç 2×, eşitlikte iade. İlk iki kartta 21 oyunu bitirir. /casino ile devam et. 15 dakika hamle yapmazsan bahis kaybolur.
- **Rulet** · Kırmızı, siyah veya 18 sayılık aralık 2×, düzine 3×, yeşil veya belirli bir sayı 36× öder. Sıfır hiçbir aralığa girmez.
- **Poker** · Beş kart gelir, bir kez kart değiştirebilirsin. Çift 1×, sıralı renk 50× öder.
- **Slot** · Üç aynı simge 10× öder, iki aynı simge bahsi geri verir.
- **Çark** · Bir dilimde durur ve en fazla 4× öder.

1 TL görselleri · TCMB, Wikimedia Commons [ön yüz](https://commons.wikimedia.org/wiki/File:1TL_obverse.png) ve [arka yüz](https://commons.wikimedia.org/wiki/File:1TL_reverse.png).

## Ayrıntılı davranışlar

<details>
<summary><strong>Üye deneyimi, kişisel ekranlar ve isim rengi</strong></summary>

Botun durumunda görünen `/botbilgi` komutu sürümü, başlangıç zamanını ve site bağlantılarını gösterir. `/yardım` kartındaki **Web sitesini ziyaret et** düğmesi de tanıtım sayfasını açar.

Tek sunucu yapılandırmasında sunucu sahibi `/botbilgi düzenle:True` ile veya **Profili düzenle** düğmesinden botun çevrimiçi durumunu, etkinlik ekranlarını ve Discord uygulama açıklamasını değiştirebilir. `/botbilgi tür:Dinliyor metin:Lo-fi` ekranı hemen gösterir. Aynı ayarlar web panelindeki **Bot durumu** sayfasında da vardır. Değişiklikler tüm sunucularda görünür.

Kişisel ekranı **❌ Kapat** ile silebilirsin. Aynı sunucuda komutu tekrar kullandığında önceki ekranın silinir. Her etkileşim süreyi yeniler. Yardım ve casino sonuçları 5 dakika, kullanıcı bilgisi, bakiye ve seviye 2 dakika, ayarlar 10 dakika sonra silinir. Başarı bildirimleri 30 saniye, hatalar 1 dakika kalır. Devam eden oyun ve işlemler, log kayıtları, kayıt ve destek panelleri bu temizliğin dışındadır.

**Üye deneyimi** · `/renk` menüsünde adını önizle, favorilerini belirle ve **Uygula** ile kaydet. `/envanter` üzerinden tema ve unvanını seç. `/görev` günün üç görevini gösterir. `/oyuncuara` ilanında kadro dolunca lider takımları dağıtabilir.

**İsim rengi** için onaylı üyeler `/renk` komutunu kullanır veya `/yardım → Tüm komutlar → İsim rengi` düğmesini açar. Tek paletteki renklerden birini seçebilir ya da **Varsayılan** ile renk rolünü kaldırabilirler. `/rol rol:@Valorant` ise izin verilen oyun rolünü alır veya bırakır. Kurucu, rol seçim menüsünü `/roltanımla panel:True` ile yayınlar. Sunucu sahibi panelden renk seçimini yetkililere, takviye yapanlara veya belirli bir seviyeye ayırabilir.

Sunucu sahibi `/renk → Renk ekle` üzerinden ad ve HEX kodu girer. **Web renk seçici** ile tonu görerek de ekleyebilir. Palet 24 renk ile başlar, toplam 48 renk destekler. Renk rolleri kayıt yetkilisi veya moderatör sınırının altında kalır. Daha üstteki bir rol rengi engellerse kartta rolün adı görünür. Bu rolün rengini Varsayılan yapmak rolü taşıyan herkesi etkiler.

</details>

<details>
<summary><strong>Loglar, başvuru arşivi ve kurucu araçları</strong></summary>

**Log filtreleri** · Sunucu sahibi yeni mesaj, davet ve kanal adı değişikliği kartlarından kaynak kanal için ilgili kayıt türünü onayla susturabilir. `/ayarlar` → **Log filtreleri** ekranında tüm kuralları inceleyebilir, seçtiğin kaydı yeniden açabilir ve otomatik sayaç loglarını yönetebilirsin. Sayaç varsayılan olarak sessizdir. Elle yapılan sayaç değişiklikleri, kanal silme ve izin olayları görünür kalır.

**Mesaj ve renk kayıtları** · Kurucu `/ayarlar → Mesajlar → Mesaj metni` üzerinden önizlemeyi açabilir. Varsayılan olarak kapalıdır. Özel kanallar, botlar ve webhook’lar dahil önbellekteki tekil silme ve düzenlemelerin tam metni yetkili loguna gider. **NSFW içerik göster** varsayılan olarak kapalıdır ve yalnızca metni kapsar. Kart sınırı aşılırsa tam metin için Dosya Ekle izni gerekir. Log erişimi olanlar kaynak kanalı göremeseler de metni okuyabilir. Hassas metin filtresi her şeyi yakalayamaz. Discord’a gönderilen kopya ayar kapanınca silinmez. Renk işlemleri için `/ayarlar → Renkler` menüsünden yetkililere özel `#renk-log` kanalını seç. Kanal yoksa **renk-log oluştur** düğmesi Roller logunun izinlerini kopyalar.

**Üye ve davet kayıtları** · `/ayarlar` → **Üyeler** bölümünden yalnızca yetkililerin görebildiği bir kanal seç. Giriş ve çıkışlar için Server Members Intent ve `ENABLE_EVENTS=1` gerekir. Davet modülü açıkken botun Sunucuyu Yönet izni varsa üye logu davet sayaçlarını karşılaştırır. `/davetayar` ile takibi açıkça kapatmak eşleştirmeyi de kapatır. Davet eden tahminidir. Eşleşmeyen girişlerde kart nedenini gösterir. Bot, aktif üyelik boyunca giriş zamanını, kaynak özetini ve varsa olası davet edenin kimliğini tutar. Tam davet bağlantısını ve başvuru metnini karta eklemez.

**Başvuru arşivi** · Sonuçlanan başvurular inceleme kanalında kalıcı karta dönüşür. Kart üstlenen ve karar veren yetkiliyi, süreleri, rolleri, takma adı, rengi ve yetkili notunu gösterir. **Başvuru detayları** ve **İşlem geçmişi** yalnızca kayıt ekibine açılır. Form yanıtları karar sonrasında silinir. Takma ad şablonunda `{yaş}` varsa yaş, takma adla birlikte kartta görünür. Kurucu, eski kartları `/kayıtlar` → **Eski kartları güncelle** ile yeni düzene geçirebilir.

**Çevrimiçi hareketi** · Aktif üye sayacı ve Presence Intent açıkken yönetim panelinde son 1 saat, 24 saat, 7 gün veya 30 günü incele. Botlar dahil çevrimiçi ve toplam üye sayıları beş dakikalık aralıklarla 60 gün saklanır. Ölçümler kullanıcı kimliği içermez. Karşılaştırmalar mevcut örnekleri kullanır.

**Kurucu araçları** · `/panel denetim:True` rol ve log ayarlarını inceler. Web panelinde renk seçiciyle renk ekleyebilir, değiştirebilir ve kullanılmayan renk rollerini tek tek temizleyebilirsin. Duyuruları 30 gün içinde en fazla dört hafta için planla. Etkinlik bildirimi için 15 dakika, 1 saat veya 1 gün öncesini seçebilirsin.

**Otomasyonlar** bölümünde hesap yaşı, ses odası doluluğu, ilk destek yanıtı, toplu silme ve yasaklama kurallarını örnek değerlerle dene. **Notlarım** bölümünde son beş metin sürümünü inceleyip eski bir sürümü taslağa alabilirsin.

</details>

<details>
<summary><strong>WordPress ve Elementor</strong></summary>

[WordPress eklentisini indir](https://github.com/merd0id/hasan-basri-bot/raw/refs/heads/main/docs/downloads/hasan-basri-wordpress.zip) · [Kurulum rehberi](docs/web-site.md)

ZIP’i açmadan WordPress’e yükle, etkinleştir ve tam genişlikte bir sayfanın kısa kod bloğuna `[hasan_basri]` ekle. Yalnızca oyun salonu için `[hasan_basri_oyun]` kullan. Sayfa oyunları, komut rehberini ve görselleri kendi dosyalarından yükler. Discord girişi botun harici paneline yönlendirir.

</details>

## Belgeler

| Belge | İçerik |
| --- | --- |
| [Kullanım kılavuzu](docs/Hasan-Basri-Kullanim-Kilavuzu.md) · [PDF](docs/Hasan-Basri-Kullanim-Kilavuzu.pdf) | 98 komut ve web paneli |
| [Kurulum](docs/kurulum.md) · [Güvenli kurulum](docs/guvenli-kurulum.md) | Discord uygulaması, izinler ve yedek provası |
| [Kullanım rehberi](docs/kullanim.md) | Günlük kullanım, loglar, kayıt ve karşılama merkezi |
| [İçerik denetimi](docs/icerik-denetimi.md) · [Sunucu kuralları](docs/kurallar.md) | Filtreler, inceleme ve itiraz |
| [Web sitesi ve Discord girişi](docs/web-site.md) | Alan adı, OAuth2, WordPress ve cPanel |
| [Linux VPS ve Docker](docs/yayin.md) · [Entegrasyonlar](docs/entegrasyonlar.md) | Yayın, yedekleme, izleme ve CI/CD |
| [Kod haritası](docs/mimari.md) · [Veri sözlüğü](docs/veri.md) · [Geliştirme](docs/gelistirme.md) | Mimari ve kod değişiklikleri |
| [Sürüm geçmişi](CHANGELOG.md) | Yenilikler ve düzeltmeler |

## Yayın ve güvenlik

GitHub’a kod göndermek, onaylı CI/CD kurulmadıysa çalışan VPS sürümünü değiştirmez. [Yayın rehberi](docs/yayin.md) kurulum, Docker, günlükler ve yedeklemeyi, [entegrasyon rehberi](docs/entegrasyonlar.md) onaylı yayını kapsar. Güvenlik açığı bulduysan [özel bildirim adımlarını](SECURITY.md) izle.

## Lisans

[MIT](LICENSE) kapsamında kullanabilir, değiştirebilir ve dağıtabilirsin. Kopyalarda telif ve lisans bildirimlerini koru.
