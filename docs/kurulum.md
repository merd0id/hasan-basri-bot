# Geliştirme ortamı ve Discord kurulumu

[← Ana sayfa](../README.md) · [VPS kurulumu](yayin.md)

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

Kontrol scripti `.runtime` ortamını hazırlar, Ruff ile kodu denetler ve pytest testlerini çalıştırır. Bu aşamada Discord bağlantısı veya token gerekmez. Kopyalama komutları mevcut `.env` dosyanı korur.

VS Code kullanıyorsan proje klasörünü aç ve Python yorumlayıcısı olarak `.runtime` ortamını seç.

### 2. Discord uygulamasını bağla

1. [Discord Developer Portal](https://discord.com/developers/applications) üzerinden bir uygulama oluştur. **Bot** bölümünden token al.
2. **Installation → Guild Install** altında `bot` ve `applications.commands` kapsamlarını seç. Kurulum bağlantısıyla botu test sunucuna ekle.
3. Botun kullanacağı kanallarda **Kanalları Görüntüle**, **Mesaj Gönder** ve **Bağlantı Yerleştir** izinlerini aç. Üyelik için **Rolleri Yönet**, seviye kartları için **Dosya Ekle** gerekir. Moderasyon izinlerini kullanacağın işlemlere göre ver. [Ek izinleri incele](kullanim.md).
4. Discord’da geliştirici modunu aç. Sunucu simgesine sağ tıklayıp sunucu kimliğini kopyala.
5. Proje kökündeki `.env` dosyasını yerel editöründe aç. Aşağıdaki örnek değerleri değiştir.

```dotenv
DISCORD_TOKEN=bot_tokenini_buraya_yaz
GUILD_IDS=sunucu_kimligini_buraya_yaz
ENABLE_EVENTS=0
```

Varsayılan olarak yalnızca tek sunucu kabul edilir. Çoklu kurulumlarda önce `ALLOW_MULTIPLE_GUILDS=1` ayarla ve kimlikleri virgülle ayır. Botu her sunucuya ayrıca davet et. Rol ve kanal ayarları sunucu bazında tutulur.

> [!IMPORTANT]
> Geliştirme için ayrı bir Discord uygulaması ve test sunucusu kullan. Canlı botun token’ıyla ikinci bir kopya başlatma. Token’ı yalnızca `.env` içinde tut. Bu dosyayı, veritabanını ve günlükleri GitHub’a yükleme.

<details>
<summary>Mesaj XP, olay takibi ve aktif üye sayacı nasıl açılır?</summary>

| Özellik | Developer Portal → Bot | Yerel ayar |
| --- | --- | --- |
| Üye olayları, mesaj XP ve filtreler | Server Members Intent ve Message Content Intent | `ENABLE_EVENTS=1` |
| Çevrimiçi üye sayacı | Yukarıdakilere ek olarak Presence Intent | `ENABLE_EVENTS=1` ve `ENABLE_PRESENCES=1` |

Değişikliklerden sonra botu yeniden başlat. Sunucu sahibi olarak `/sayaç` komutunda mevcut ses kanalını ve `aktif-toplam` türünü seç. Kanal adı örneğin **🟢 Aktif Üye: 12** şeklinde güncellenir. Tüm botlar üyelerle aynı kurallara göre sayılır.

</details>

### 3. Botu çalıştır

| Ortam | Başlatma |
| --- | --- |
| macOS / Linux | `bash baslat.command` |
| Windows | `.\baslat.bat` |
| VS Code | Proje çalışma alanında **F5** |

Terminali açık tut. Durdurmak için **Ctrl+C** kullan. Discord’da `/ping` ile bağlantıyı, `/botbilgi` ile sürümü ve çalışma süresini kontrol et.

### 4. Sunucudaki rolleri ayarla

**Otomatik kurulum** · Sunucu sahibi olarak `/kayıtkur` komutunu parametresiz çalıştır. Botun Rolleri Yönet ve Kanalları Yönet izinleri olmalı. Önizlemede mevcut kanalları ve geçmişlerinin kimlere açılacağını kontrol et. Yeni katılanlara **Kayıtsız** rolü verilecekse Server Members Intent ve `ENABLE_EVENTS=1` gerekli. Mevcut üyeler topluca değiştirilmez. **Kur / Onar** eksikleri oluşturur ve kayıt izinlerini düzenler. Discord işlemi yarıda kalırsa yeniden denetle. Kuralları yazdıktan sonra **Kayıt panelini yayımla** seçeneğini kullan.

**Elle kurulum** · Sunucu ayarlarında rolleri en yüksekten en düşüğe doğru sırala. Kayıt merkezi kullanacaksan **Kayıt Yetkilisi** ve **Kayıtsız** rollerini de ekle.

```text
Hasan Basri Bot
Moderatör
Kayıt Yetkilisi
Üye
Kayıtsız
@everyone
```

Sunucu sahibi olarak `/kurulum` yaz. **moderatör** alanında Moderatör, **üye** alanında Üye rolünü seç. Ardından `/ayarlar` ile yalnızca yetkililer ve bot tarafından görülebilen bir kayıt kanalı belirle.

**Kalan adımlar** · Roller, kayıt, log, karşılama ve destek adımlarının durumu web panelinin genel bakışında ve `/yardım` → **Sunucuyu kur ve yönet** altında görünür.

Bot ve üyeler için **Yönetici** izni verme. Botun işlem sınırlarının geçerli olması için moderatörlere doğrudan yasaklama, atma veya rol yönetimi izinleri tanımlama. Üyelik onayı zorunluysa oyun kanallarını `@everyone` rolüne kapat, onaylı üyelerin ve botun erişimini koru.

<a id="windows-betikleri"></a>

## Windows batch dosyaları

Bu üç dosya Windows’ta yerel geliştirme için kısayoldur. Her biri önce kendi klasörüne geçer (`cd /d "%~dp0"`). Böylece Dosya Gezgini’nden çift tıklandığında da `main.py`, `pyproject.toml` ve `.runtime` için göreli yollar doğru çalışır. Dosyaları alt klasöre taşımak bu yolların ve VS Code’daki kontrol görevinin güncellenmesini gerektirir.

| PowerShell komutu | Ne zaman kullanılır? | Ne yapar? |
| --- | --- | --- |
| [`.\kontrol.bat`](../kontrol.bat) | İlk kurulumda ve kod değişikliklerinden sonra | uv ile kilitli bağımlılıkları `.runtime` ortamına kurar. Ruff ile kodu ve biçimi denetler, ardından pytest testlerini çalıştırır. Botu başlatmaz. |
| [`.\baslat.bat`](../baslat.bat) | Kontroller geçip `.env` hazır olduğunda | Yerel Python ile `main.py` dosyasını çalıştırır. Bot kapandıktan sonra çıktıyı okuyabilmen için tuşa basmanı bekler. |
| [`.\durdur.bat`](../durdur.bat) | Bot çalışırken ikinci bir terminalden veya çift tıklayarak | Yapılandırılan veri klasörüne `.bot.stop` dosyası bırakır. Bot iki saniyede bir bu dosyayı kontrol eder, isteği gördüğünde dosyayı siler ve bağlantıyı kapatır. |

Durdurma isteğinin ulaşması için aynı veri klasörünü kullan. Başlatma terminalinde **Ctrl+C** de kullanabilirsin. Bu scriptler VPS’e bağlanmaz. Linux sunucusundaki servisi yönetmek için [VPS rehberine](yayin.md) bak.

## Sorun giderme

| Belirti | İlk kontrol |
| --- | --- |
| Komutlar görünmüyor | `GUILD_IDS` değerini, botun sunucu üyeliğini ve `applications.commands` kapsamını doğrula. Ayar değiştiyse botu yeniden başlat. |
| Bot rol veremiyor | Bot rolünün hedef rolden yukarıda olduğunu ve **Rolleri Yönet** iznini kontrol et. |
| Yardım paneli kapandı | Beş dakika işlem yapılmadığında panel kapanır. `/yardım` ile yeniden aç. |
| VPS’te `Permission denied (publickey)` görüyorum | Terminal zaten VPS’e bağlıysa aynı sunucuya tekrar SSH bağlantısı açma. `bash yayinla.sh` yerel bilgisayarda çalışır. |
