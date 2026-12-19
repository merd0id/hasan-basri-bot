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

## Erişim ve bakım

Caddy HTTPS'i sonlandırır. Tanıtım sayfası bot durduğunda da /srv/hasan-basri üzerinden çalışır. Panel yalnızca 127.0.0.1:8766 adresinde dinler. Yerel tünel ve tek kullanımlık kod için `/webpanel yerel:True` kullanılabilir. Web oturumları bellektedir. 15 dakika sonra veya bot yeniden başladığında sona erer. Oturum çerezi Secure, HttpOnly ve SameSite=Lax kullanır. POST istekleri tam HTTPS origin ile sınırlandırılır. Discord erişim anahtarı kalıcı olarak saklanmaz. OAuth dönüş sorgularını erişim günlüklerine ekleme.

Tanıtım sayfası değiştiğinde dosyaları güncellemek için aşağıdaki komutu çalıştır. Bu adım botu yeniden başlatmaz.

~~~bash
bash /opt/hasan-basri-bot/current/deploy/setup-site.sh --static
~~~

Mevcut bir Caddy kurulumunda yalnızca statik dosyaları kur. deploy/HasanBasri.Caddyfile içindeki alan adı bloğunu kendi yapılandırmana ekle. systemd bot servisine ayrı bir EnvironmentFile ile HB_PUBLIC_PANEL=1 ve DISCORD_OAUTH_SECRET tanımla. Farklı alan adı kullanacaksan cogs/dashboard.py içindeki DOMAIN, Caddy, kurulum betiği ve Discord dönüş adresi birlikte değişmeli.

Dış paneli devreden çıkarmak için sudoedit ile /etc/hasan-basri-bot/public-panel.env içinde HB_PUBLIC_PANEL=0 yap ve botu yeniden başlat. Web sunucusundan panel rotalarını kaldır. Tanıtım sayfası çalışmaya devam eder.
