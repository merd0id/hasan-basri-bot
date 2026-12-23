# Hasan Basri · Web sitesi ve Discord girişi

Tanıtım sayfası herkese açık. Yönetim paneli tek sunuculu kurulumda yalnızca Discord sunucu sahibine açılır. Ziyaretçi girişi yönetici yetkisi vermez. Botun public olması gerekmez.

[Masaüstü görünümü](assets/web-1366.png) · [Telefon görünümü](assets/web-390.png)

## İlk kurulum

1. DNS sağlayıcında `hasanbasribot` alt alanı için VPS'in IPv4 adresine bir A kaydı ekle. Kullanılmayan bir IPv6 adresine AAAA kaydı ekleme. Bu kurulum, doğrudan VPS'e giden DNS kaydı kullanır.
2. [Discord Developer Portal](https://discord.com/developers/applications) içinde Hasan Basri → OAuth2 → Redirects bölümüne `https://hasanbasribot.merd0id.com/auth/callback` ekle ve kaydet. Yerel yedek erişim için `http://127.0.0.1:8765/` adresini de tut. İstenen kapsam yalnızca `identify`.
3. GitHub production yayınını onayla. VPS sağlayıcısında TCP 80 ve 443 erişimini kontrol et. 8765 ve 8766 yalnızca localhost üzerinde kalmalı.
4. Aşağıdaki komutu VPS terminalinde çalıştır. Betik Ubuntu'da Caddy kurar, etkin UFW'de 80 ve 443 TCP erişimini açar, web dosyalarını kopyalar ve botu yeniden başlatır. Discord OAuth2 Client Secret değerini yalnızca gizli terminal isteminde gir. Bot token'ı kullanma. Sır VPS'te yalnızca root'un okuyabildiği ayrı bir systemd ortam dosyasında tutulur.

~~~bash
bash /opt/hasan-basri-bot/current/deploy/setup-site.sh
~~~

5. Telefonda ana sayfayı aç, sağ üstten Discord ile giriş yap. Yetkilendirmeden sonra panel açılır. Çıkıştan sonra /panel tekrar Discord onayına yönlendirmeli. Farklı hesapla yapılan giriş paneli açmamalı.

## Oyunlar ve görseller

Oyun salonu `services/site/gallery/games.js` içinde çalışır ve `services/games.py` ile aynı kuralları kullanır. `tests/test_site.py` iki tarafı karşılaştırır, bir oranı değiştirirsen ikisini birlikte güncelle. Deneme coin’i ziyaretçinin tarayıcısında durur, siteden bota istek gitmez.

Kart görsellerini `.runtime/bin/python -m tools.render_site` üretir ve numpy ister. `panel-*.webp` ekran görüntüleri örnek verilerle elle alınır. Yeni dosyalar Caddy’nin zaten izin verdiği `/gallery/` altında durur.

## Erişim ve bakım

Caddy HTTPS'i sonlandırır. Tanıtım sayfası bot durduğunda da /srv/hasan-basri üzerinden çalışır. Panel yalnızca 127.0.0.1:8766 adresinde dinler. Yerel tünel ve tek kullanımlık kod için `/webpanel yerel:True` kullanılabilir. Web oturumları bellektedir. İşlem yapılmazsa 15 dakikada, her durumda 8 saatte veya bot yeniden başladığında sona erer. Panel profil görsellerini yalnızca cdn.discordapp.com adresinden yükler. Oturum çerezi Secure, HttpOnly ve SameSite=Lax kullanır. POST istekleri tam HTTPS origin ile sınırlandırılır. Discord erişim anahtarı kalıcı olarak saklanmaz. OAuth dönüş sorgularını erişim günlüklerine ekleme.

Tanıtım sayfası değiştiğinde dosyaları güncellemek için aşağıdaki komutu çalıştır. Bu adım botu yeniden başlatmaz.

~~~bash
bash /opt/hasan-basri-bot/current/deploy/setup-site.sh --static
~~~

### Panelden renk ve yazı düzenleme

Web panelindeki **Site görünümü** sayfasının siteyi değiştirebilmesi için aşağıdaki komutu bir kez çalıştır. Betik, botun yazabildiği `/srv/hasan-basri/live` klasörünü açar, Caddy yapılandırmasını günceller ve botu yeniden başlatır.

~~~bash
bash /opt/hasan-basri-bot/current/deploy/setup-site.sh --tema
~~~

Bundan sonra kaydettiğin görünüm hemen siteye geçer. Yeni sürümün site dosyaları da yayınla birlikte yenilenir, `--static` gerekmez. Bot kapalıyken site son kaydedilen görünümle açılır. Caddy önce `live` klasörüne, orada yoksa `/srv/hasan-basri` içindeki dosyalara bakar.

Bağlantıyı kaldırmak için `/etc/systemd/system/hasan-basri-bot.service.d/site.conf` dosyasını ve `/srv/hasan-basri/live` klasörünü sil, `sudo systemctl daemon-reload` çalıştır ve botu yeniden başlat.

Mevcut bir Caddy kurulumunda yalnızca statik dosyaları kur. deploy/HasanBasri.Caddyfile içindeki alan adı bloğunu kendi yapılandırmana ekle. systemd bot servisine ayrı bir EnvironmentFile ile HB_PUBLIC_PANEL=1 ve DISCORD_OAUTH_SECRET tanımla. Farklı alan adı kullanacaksan cogs/dashboard.py içindeki DOMAIN, Caddy, kurulum betiği ve Discord dönüş adresi birlikte değişmeli.

Dış paneli devreden çıkarmak için sudoedit ile /etc/hasan-basri-bot/public-panel.env içinde HB_PUBLIC_PANEL=0 yap ve botu yeniden başlat. Web sunucusundan panel rotalarını kaldır. Tanıtım sayfası çalışmaya devam eder.

## DNS beklerken GoDaddy üzerinde yayın

Aşağıdaki iki yöntemden birini kullan. Mevcut WordPress kurulumunu korumak için yeni bir sayfa veya boş bir klasör seç. Bu paketler yalnızca tanıtım sayfasını içerir. Discord girişi her iki pakette de VPS üzerindeki `https://hasanbasribot.merd0id.com/panel` adresine yönlenir. DNS ve HTTPS kurulana kadar bu bağlantı çalışmaz.

### WordPress ve Elementor

Eklenti **2.2.0**, Hasan Basri **v12.13.0** tanıtımını ve yedi oyunu içerir. Eski sürüm kuruluysa yeni ZIP’i yükleyip mevcut eklentiyi yüklenenle değiştir. Sayfadaki `[hasan_basri]` kısa kodunu koru. Önbellek kullanıyorsan güncellemeden sonra sayfa önbelleğini temizle.

1. [Eklenti ZIP dosyasını](downloads/hasan-basri-wordpress.zip) açmadan WordPress yönetiminde Eklentiler → Yeni eklenti ekle → Eklenti yükle ile kur ve etkinleştir.
2. Sayfalar → Yeni sayfa ile Hasan Basri sayfasını oluştur. Kalıcı bağlantı kısa adını `hasan-basri` yap.
3. Elementor ile düzenle. Sayfa düzeni olarak Elementor Canvas seç. Tam genişlikte bir kapsayıcı ekle. İç boşlukları ve dış kenar boşluklarını sıfırla.
4. Shortcode (Kısa kod) bileşenine `[hasan_basri]` yaz. Önizlemede bir oyun ve komut araması dene, sonra yayınla.

   | Kısa kod | Ne ekler? |
   | --- | --- |
   | `[hasan_basri]` | Bütün tanıtım sayfası |
   | `[hasan_basri menu="hayir"]` | Aynı sayfa, kendi üst menüsü olmadan |
   | `[hasan_basri_oyun]` | Yalnızca oyun salonu, rulet açık |
   | `[hasan_basri_oyun oyun="blackjack"]` | Seçilen masa. Diğer adlar: `rulet`, `poker`, `slot`, `zar`, `yazi-tura`, `cark` |

5. Eklenti kendi tasarımını iframe içinde gösterir. Elementor sayfa yerleşimini yönetir. İç kartları değiştirmek için services/site kaynaklarını güncelle ve `.runtime/bin/python tools/package_site.py` ile paketleri yeniden oluştur.

### cPanel ile bağımsız sayfa

Domains ekranında mevcut alan adının belge kökünü bul. File Manager içinde bu kökün altında boş bir `hasan-basri` dizini oluştur. [Statik ZIP dosyasını](downloads/hasan-basri-cpanel.zip) buraya yükle ve Extract ile aç. index.html dosyası doğrudan bu dizinde olmalı. Yüklenen ZIP dosyasını kaldır. WordPress ana dizinindeki index.php ve .htaccess dosyalarını değiştirme. Aynı yolu hem WordPress sayfası hem fiziksel klasör olarak kullanma.

WordPress veya cPanel'e bot token'ı, OAuth secret ya da .env yükleme. Alt alan adını VPS'e yönlendirdiğinde ana alan adının DNS kaydını değiştirme.
