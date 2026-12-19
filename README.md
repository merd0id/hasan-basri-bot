<p align="center">
  <img src="docs/assets/hasan-basri.png" width="200" height="200" alt="Mor zemin üzerinde gülümseyen Hasan Basri maskotu">
</p>

<h1 align="center">Hasan Basri Bot</h1>

<p align="center">
  Discord oyun toplulukları için Türkçe kayıt, moderasyon ve etkinlik botu.
</p>

<p align="center">
  <strong>Python 3.13</strong> · discord.py · SQLite · 98 komut · 25 yardım konusu
</p>

<p align="center">
  <a href="docs/v1.5.md">v1.5.0 ve web paneli</a> ·
  <a href="#kurulum">Kurulum</a> ·
  <a href="#komutlar">Temel komutlar</a> ·
  <a href="docs/kullanim.md">Kullanım rehberi</a> ·
  <a href="docs/yayin.md">Linux VPS</a> ·
  <a href="CHANGELOG.md">Sürüm geçmişi</a>
</p>

---

## v1.5.0 • Sunucu yönetimi

Sunucu sahibiysen `/webpanel` ile tek kullanımlık giriş kodu al. Başvuru ve destek yoğunluğunu gör, sohbet korumasını ve ek özellikleri yönet. VPS bağlantısı için [SSH tüneli ve panel rehberini](docs/v1.5.md) kullan.

[![Hasan Basri yönetim paneli, örnek sunucu verileri](docs/assets/yonetim-paneli.png)](docs/v1.5.md)

## Bot sunucunda zaten varsa

Discord’da **`/yardım`** yaz ve **Ara** düğmesine bas. Örneğin `dogum gunu` yazdığında `/doğumgünü` kartı açılır. Kartta bir kullanım örneği, zorunlu alanlar ve seçenekler bulunur. **Liste** ile konuya dön, **Başlangıç** ile aramayı temizle. Paneli yalnızca sen görürsün.

| Ne yapmak istiyorsun? | Nereden başlamalısın? |
| --- | --- |
| Sunucuya katılmak | `/kayıt` ile formu aç. Sonucu aynı komuttan takip et. |
| Oyun ekibi kurmak | `/oyuncuara` ile ilan aç. Üyeler düğmeyle katılsın. |
| İlerlemeni görmek | `/seviye` ile kartını aç. `/sıralama` ile dönem ve ölçüt seç. |
| Sunucuyu yönetmek | Sunucu sahibi olarak `/kurulum` ile rolleri belirle, ardından `/panel` ile özellikleri düzenle. |

<a id="kurulum"></a>

## Çalışma ortamını hazırla

[Git](https://git-scm.com/) ve [uv](https://docs.astral.sh/uv/) kurulu olmalı. macOS’ta Homebrew kullanıyorsan `brew install uv` çalıştırabilirsin. Proje Python 3.13 kullanır. Bağımlılıkları `uv.lock` dosyasındaki sürümlerle kurmak için aşağıdaki adımları izle.

```bash
git clone https://github.com/merd0id/hasan-basri-bot.git
cd hasan-basri-bot
```

### 1. Ortamı kur ve test et

**macOS / Linux**

```bash
bash kontrol.sh
(umask 077 && cp -n .env.example .env)
```

**Windows PowerShell**

```powershell
.\kontrol.bat
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Kontrol betiği `.runtime` ortamını hazırlar, Ruff ile kodu denetler ve pytest testlerini çalıştırır. Bu aşamada Discord bağlantısı veya token gerekmez. Kopyalama komutları mevcut `.env` dosyanı korur.

VS Code kullanıyorsan [proje çalışma alanını](Hasan%20Basri%20Bot.code-workspace) aç ve Python yorumlayıcısı olarak `.runtime` ortamını seç.

### 2. Discord uygulamasını bağla

1. [Discord Developer Portal](https://discord.com/developers/applications) üzerinden bir uygulama oluştur. **Bot** bölümünden token al.
2. **Installation → Guild Install** altında `bot` ve `applications.commands` kapsamlarını seç. Kurulum bağlantısıyla botu test sunucuna ekle.
3. Botun kullanacağı kanallarda **Kanalları Görüntüle**, **Mesaj Gönder** ve **Bağlantı Yerleştir** izinlerini aç. Üyelik için **Rolleri Yönet**, seviye kartları için **Dosya Ekle** gerekir. Moderasyon izinlerini kullanacağın işlemlere göre ver. [Ek izinleri incele](docs/kullanim.md).
4. Discord’da geliştirici modunu aç. Sunucu simgesine sağ tıklayıp sunucu kimliğini kopyala.
5. Proje kökündeki `.env` dosyasını yerel editöründe aç. Aşağıdaki örnek değerleri değiştir.

```dotenv
DISCORD_TOKEN=bot_tokenini_buraya_yaz
GUILD_IDS=sunucu_kimligini_buraya_yaz
ENABLE_EVENTS=0
```

Birden fazla sunucu için kimlikleri virgülle ayır. Botu her sunucuya ayrıca davet et. Rol ve kanal ayarları sunucu bazında tutulur.

> [!IMPORTANT]
> Geliştirme için ayrı bir Discord uygulaması ve test sunucusu kullan. Canlı botun token’ıyla ikinci bir kopya başlatma. Token’ı yalnızca `.env` içinde tut. Bu dosyayı, veritabanını ve günlükleri GitHub’a yükleme.

<details>
<summary>Mesaj XP, olay takibi ve aktif üye sayacı nasıl açılır?</summary>

| Özellik | Developer Portal → Bot | Yerel ayar |
| --- | --- | --- |
| Üye olayları, mesaj XP ve filtreler | Server Members Intent ve Message Content Intent | `ENABLE_EVENTS=1` |
| Çevrimiçi üye sayacı | Yukarıdakilere ek olarak Presence Intent | `ENABLE_EVENTS=1` ve `ENABLE_PRESENCES=1` |

Değişikliklerden sonra botu yeniden başlat. Sunucu sahibi olarak `/sayaç` komutunda mevcut ses kanalını ve `aktif-toplam` türünü seç. Kanal adı örneğin **Aktif Üye: 12 / 63** şeklinde güncellenir. Tüm botlar üyelerle aynı kurallara göre sayılır.

</details>

### 3. Botu çalıştır

| Ortam | Başlatma |
| --- | --- |
| macOS / Linux | `bash baslat.command` |
| Windows | `.\baslat.bat` |
| VS Code | Proje çalışma alanında **F5** |

Terminali açık tut. Durdurmak için **Ctrl+C** kullan. Discord’da `/ping` ile bağlantıyı, `/botbilgi` ile sürümü ve çalışma süresini kontrol et.

### 4. Sunucudaki rolleri ayarla

Sunucu ayarlarında rolleri en yüksekten en düşüğe doğru sırala. Kayıt merkezi kullanacaksan **Kayıt Yetkilisi** ve **Ziyaretçi** rollerini de ekle.

```text
Hasan Basri Bot
Moderatör
Kayıt Yetkilisi
Üye
Ziyaretçi
@everyone
```

Sunucu sahibi olarak `/kurulum` yaz. **moderatör** alanında Moderatör, **üye** alanında Üye rolünü seç. Ardından `/ayarlar` ile yalnızca yetkililer ve bot tarafından görülebilen bir kayıt kanalı belirle.

Bot ve üyeler için **Yönetici** izni verme. Botun işlem sınırlarının geçerli olması için moderatörlere doğrudan yasaklama, atma veya rol yönetimi izinleri tanımlama. Üyelik onayı zorunluysa oyun kanallarını `@everyone` rolüne kapat, onaylı üyelerin ve botun erişimini koru.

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

`/bakiye` kişisel kartını gösterir. Aşağıdaki tutar ve oyun istatistikleri örnektir.

<img src="docs/assets/basri-coin.png" width="560" alt="Basri Coin cüzdanı. 12.450 Basri Coin, 126 oyun, 79 galibiyet ve yüzde 63 kazanma oranı.">

Zar atmak için `/oyun` komutunda **tür** olarak **zar**, **tahmin** olarak **tek** veya **çift** seç. Tahmin girmezsen ücret alınmaz. Görseller için botun ilgili kanalda **Dosya Ekle** izni olmalı. Animasyonu oynatmayan istemcilerde de sonuç yazıyla gösterilir.

## Sorun giderme

| Belirti | İlk kontrol |
| --- | --- |
| Komutlar görünmüyor | `GUILD_IDS` değerini, botun sunucu üyeliğini ve `applications.commands` kapsamını doğrula. Ayar değiştiyse botu yeniden başlat. |
| Bot rol veremiyor | Bot rolünün hedef rolden yukarıda olduğunu ve **Rolleri Yönet** iznini kontrol et. |
| Yardım paneli kapandı | Beş dakika işlem yapılmadığında panel kapanır. `/yardım` ile yeniden aç. |
| VPS’te `Permission denied (publickey)` görüyorum | Terminal zaten VPS’e bağlıysa aynı sunucuya tekrar SSH bağlantısı açma. `bash yayinla.sh` yerel bilgisayarda çalışır. |

## Geliştirme ve yayın

Kod değişikliklerinden sonra `bash kontrol.sh` veya `.\kontrol.bat` çalıştır. Yeni komutlarda Python adlarını İngilizce, kullanıcıya görünen metinleri Türkçe tut. Örnekleri [yardım içeriğine](core/help_content.py) ekle.

GitHub’a gönderilen commit çalışan VPS sürümünü kendiliğinden değiştirmez. Yayın öncesinde hedef sunucuyu, üretim ayarlarını ve yedekleri [Linux VPS rehberinden](docs/yayin.md) kontrol et.

- [Topluluk sistemleri](TOPLULUK.md) — çekiliş, destek, ekonomi, roller ve özel odalar
- [Discord kullanım rehberi](docs/kullanim.md) — moderasyon sınırları, kayıt, seviye ve olay takibi
- [Linux VPS ve Docker](docs/yayin.md) — kurulum, yayın, günlükler ve yedekleme
- [Sürüm geçmişi](CHANGELOG.md)
