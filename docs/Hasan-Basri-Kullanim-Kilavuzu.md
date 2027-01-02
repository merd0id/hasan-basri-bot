---
title: Hasan Basri Bot Kullanım Kılavuzu
version: "15.4.2"
tags: [discord, hasan-basri, kilavuz]
---

# Hasan Basri Bot • Kullanım kılavuzu

v15.4.2 · 98 komut · 25 konu

## 15.2 üye kartı ve komut kanalı

### Eski üyeleri elle kaydet

1. Panelde **Üyeler** sayfasını aç ve **Kartı boş** süzgecini seç. Yaşı ve cinsiyeti yazılmamış üyeler listelenir.
2. Üyeyi aç, **Kartı düzenle** düğmesine bas. İsim, yaş, cinsiyet, doğum günü, isim rengi ve oyunları doldur.
3. Kaydet. Üye kayıtsızsa Üye rolü de verilir ve Kayıtsız rolü kalkar.

- Discord'da aynı kart `/üyekartı üye:@Deniz` ile açılır. İkisini de yalnızca sunucu sahibi kullanır.
- İsim, sunucunun takma ad biçimiyle yazılır. Boş bırakırsan takma ad değişmez. Diğer alanları boşaltmak o bilgiyi siler.
- Bekleyen başvurusu olan üye için önce `/kayıtlar` ile karar ver.
- Logda yalnızca değişen alanların adı görünür, yazdığın bilgiler görünmez.

### Komut kanalı

**Seviye ve vakit kanallarını kur** ile açılan **komutlar** kanalı metin komutlarına bir kez eklenir. Metin komutları hiç ayarlanmadıysa `!.` ve `.` ön ekleriyle açılır, daha önce seçtiğin ön ekler ve kapalı durum korunur. **Komut yönetimi** sayfasından değiştirebilirsin. `/yardım` kanalı ve geçerli ön ekleri en üstte gösterir.

## 15.0 takviye, vakit ve üye profili

Takviye ve vakit programları kapalı gelir. Kurucu web panelinde **Ayarlar → Sunucu ayarları** sayfasından açar. Açmadan önce Üye rolünün tanımlı, botun rolünün Üye rolünden yukarıda olduğunu kontrol et.

### Takviye programı

- Nitro takviyesi yapan üye süresine göre **Takviyeci**, 3. aydan sonra **Sadık**, 6. aydan sonra **Elit**, 12. aydan sonra **Efsane** kademesini taşır. Bir ay 30 gün sayılır. Kademe üye listesinde ayrı başlıkta görünür.
- Ek XP yazıda ve seste işler. Aylık Basri Coin hediyesi her takvim ayında bir kez yatar, takviyeyi bırakıp yeniden yapmak ikinci hediye vermez. Günlük etkinlik parası ek XP’den etkilenmez.
- Üye `/takviye` ile kendi adını ve rengini taşıyan kişisel bir rol kurar. Geçişli renk ve rol simgesi, sunucunun takviye düzeyi izin verdiğinde açılır. Yetkili gibi görünen adlar ve var olan rol adları kabul edilmez. Takviye bitince veya üye ayrılınca rol silinir.
- Profil ve seviye kartına pembe çerçeve ve süre etiketi eklenir. `/kart tema:takviye` yalnızca takviyecilere açıktır. Eski görünümü isteyen üye `tema:gece` seçebilir.
- **Takviye vitrinini gönder** ayrıcalıkları, sunucu düzeyini ve takviyecileri tek kartta yayımlar. Kart değişiklik oldukça güncellenir.
- Renklerin doğru görünmesi için programı açtıktan sonra panelde rol sırasını yeniden incele.

### Vakit programı

- Ses ve yazı için dörder basamak vardır: Çırak, Dost, Müdavim ve Efsane. Saatleri, mesaj sayılarını ve ödülleri kurucu belirler.
- Ses süresi için odada en az iki uygun kişi gerekir. Kulaklığı kapalı veya AFK odasında geçen süre ile 45 saniyeden sık yazılan mesajlar sayılmaz.
- Program ilk açıldığında geçmişte kazanılmış basamakların ödülleri de yatar, toplu duyuru yapılmaz. Bir basamağın ödülü bir kez verilir.
- Pazartesi günü geçen haftanın ses ve yazı birincileri seçilir. En az 1 saat ses veya 20 puanlı mesaj gerekir. **Haftanın Sesi** ve **Haftanın Kalemi** rolleri bir hafta taşınır.
- `/vakit` bugünkü, haftalık ve toplam vakti, sıradaki basamağı ve haftanın ilk üçünü gösterir.

### Seviye ve vakit kanalları

**Seviye ve ödüller** veya **Vakit programı** sayfasındaki **Seviye ve vakit kanallarını kur** düğmesi üç kanal açar.

- **seviye** kanalında seviye atlayanlar, **vakit** kanalında basamaklar ve haftanın yıldızları duyurulur. İkisine yalnızca bot yazar. **komutlar** kanalında üyeler komut kullanır.
- Mevcut bir kategori seç veya boş bırak. Boş bırakınca **Seviye ve Vakit** kategorisi açılır.
- Duyuruya önceden bağladığın kanal varsa yenisi açılmaz. **Bağlı kanalları da taşı** ile o kanalı aynı kategoriye alabilirsin.
- Vakit duyuruları için vakit programının açık olması gerekir. Düğme programı açmaz.

### Üye profili istatistikleri

- Kurucu panelinde **İstatistikler → Üye profili** cinsiyet, yaş aralığı, en çok oynanan oyunlar, gruplara göre ortalama vakit, üyelik süresi ve takviyeci dağılımını gösterir. Bu raporda yalnızca toplamlar görünür, tek bir üyenin bilgisi üye kartındadır.
- Başvurusu onaylanan üyenin yaşı, cinsiyeti ve oyunları bu rapor ve üye kartı için saklanır. Başvuru formu bunu üyeye söyler. Üye `/profil bilgi:Düzenle` ile değiştirir, `/profil bilgi:Sil` ile siler. Ayrılan üyenin bilgisi silinir.
- Bu sürümden önce kaydolanların cinsiyeti bilinmez, `/profil` ile yazdıklarında rapora girer. Yaşları, takma ad şablonunda `{yaş}` varsa onayda verilen takma addan okunur.

## 14.0 topluluk kurulumu

1. Kurucu hesabıyla web panelinde Ayarlar → Sunucu ayarları → Sunucu sistemleri → Topluluk rolleri bölümünü aç. Üye rolünün kayıt ayarlarında doğru olduğunu kontrol et. Botun rol ve kanal yönetebilmesi gerekir.
2. Yayıncı ve Partner Yayıncı rollerini oluştur. Aynı isimde mevcut roller otomatik bağlanmaz. Üyeye statü vermek için Discord kimliğini ve gün sayısını gir. Sıfır süresizdir. Misafir 1–365 gün alabilir. Süreler yaklaşık beş dakikada bir kontrol edilir.
3. Yayın Merkezi kurulumunu onayla. Üyeler duyuruları ve takvimi okur, klipler ve sohbete yazabilir, ses odasında dinleyebilir. Yayıncılar konuşabilir ve kulisi görebilir. Mevcut kanalların izinleri değişmez.
4. Canlı Yayında ve Yayın Bildirimi rollerini oluştur. Yayın bildirimlerinden takibi ekle, duyuru kanalını ve isteğe bağlı bildirim rolünü seç. Canlı rolü için Twitch veya Kick hesabını ilgili yayıncının kimliğine bağla. İlk takip sırasında süren yayın duyurulmaz. Kick için bot.env içinde KICK_ACCESS_TOKEN gerekir. Süresi dolarsa yenile. YouTube takibi yeni videolar içindir.
5. Kayıt formundan verilmesini istediğin oyun rollerini aç. Onaylanan yeni başvurularda seçimler işlenir. Önceden kayıtlı üyeler /profil üzerinden tercih yapabilir.
   Kendi açtığın rolleri kullanmak için **Rol eşleştirme** bölümünden her statünün rolünü seç. Rolün üyelerden fazla sunucu izni olmamalı ve başka bir özellikte kullanılmamalıdır. Kanal erişimi verebilir, yönetim izni veremez. Eski roller silinmez.
6. Statü renkleri bölümünden Canlı, Pastel veya Neon temayı uygula ya da rolleri tek tek boya. **Üye listesinde ayrı göster** açıksa rol, üye kendi rengini seçmiş olsa da listede ayrı başlıkta görünür.
7. Rol sırası bölümünde önerilen sırayı incele ve **Rol sırasını düzenle** ile onayla. Yetkili rolleri en üstte kalır. Altında sırayla /renk seçimleri, market renkleri ve statü renkleri gelir. Üye rolünü renksiz bırak, yoksa market ve statü renkleri görünmez.

### Seviye, geçişli ve özel renkler

- **Otomatik renklendir** · Renksiz rollerin önerilen renklerini incele, istemediklerinin işaretini kaldır ve uygula. Üye, Kayıtsız, oyun, bildirim ve vakit rolleri renksiz kalır. Aynı kayıtta yedi seviye kademesini açabilirsin. Ardından rol sırasını incele.
- **Bütün roller** · Yetkili rolleri dahil botun altındaki rollerin rengini tek listeden değiştir. İzinler ve üyeler aynı kalır. Botun üstündeki roller ile /renk paletinin rolleri buradan değişmez.
- **Seviye renkleri** · Demir, Bronz, Gümüş, Altın, Platin, Zümrüt ve Elmas için gereken seviyeyi gir ve aç. Boş bıraktığın kademe kullanılmaz. Üye yalnızca ulaştığı en yüksek kademeyi taşır. Statü rolü varsa onun rengi, /renk seçimi varsa üyenin rengi önce gelir. Dağıtım birkaç dakika sürebilir. Açtıktan sonra rol sırasını yeniden incele.
- **Geçişli renk** · Statü rolü veya market rengi iki renkli olabilir. Discord bu özelliği sunucunun takviye düzeyine göre açar. Kapalıysa panel seçeneği kullandırmaz.
- **Kimler renk seçebilir?** · /renk kullanımını yetkililere, takviye yapanlara veya belirli bir seviyeye ayır. Koşullardan birini karşılamak yeter. Yetkili seçeneği, yetkili renklerini yetkisiz ayrı rollere taşır, böylece yetkilinin seçtiği renk görünür. Koşul dışındaki üyelerin seçtiği renk birkaç dakika içinde kalkar. **Herkese aç** yetkili rollerinin rengini geri verir.
- **Özel palet renkleri** · Bir /renk seçeneğini yalnızca takviye yapanlara veya belirli bir seviyeye aç. Koşulu koyduğunda rengi kullananlarda kalır. Takviyeye özel renk, takviye bitince kalkar. Bot o sırada kapalıysa renk üyede kalır.

Tema, rol rengi, seviye ve koşul değişiklikleri işlem geçmişinden geri alınabilir. Seviye renkleri geri alınınca roller sunucuda kalır, üyelerden kaldırılır.

## 12.0 yenilikleri

- **Sunucu sistemleri** sayfası koruma, uyarı kademeleri, market, turnuva, yayın bildirimi, yıldız panosu ve talep dökümünü tek yerde toplar.
- Yetkili koruması ve toplu girişte susturma ilk kurulumda kapalıdır. Botun rolünü yetkili rollerinin üstüne taşıyıp sayfadan aç.
- Ayrıntılar için [Discord kullanım rehberi](kullanim.md) belgesine bak.

## 9.1 AutoMod

- Web panelinde AutoMod bölümünden her kural için muaf rol ve kanalları seçip kaydet. Davet filtresi sunucunun etkin davetlerini üç bağlantı biçiminde eşitler. Elle eklenen istisnalar korunur. Discord’un 100 giriş sınırına sığmayan kodlar eklenmez.
- Hasan Basri’nin engellediği ilk mesajda DM ile uyarı gönderilir. Aynı üyenin 24 saat içindeki tekrarında varsayılan 5 dakika susturma uygulanır. Panelde yalnızca uyarı veya 1, 5, 10, 30, 60 dakika seçilebilir. Mevcut susturma ve ceza limitleri korunur.
- Özel automod-log kanalında ihlal kartları, kurucu panelinde son 7 günün sayıları ve en yeni 30 olay bulunur. Metinler mesaj önbelleği, gizlilik ve saklama ayarlarına bağlıdır. Discord kanalındaki kartlar ayrıca silinene kadar kalır.

## 9.0 yenilikleri

- Discord komutları global kaydolur. Yalnızca izinli sunucularda çalışır. Sunucuya özel Discord komut izinlerini geçişten sonra kontrol et.
- Kurucu, web panelindeki AutoMod bölümünden spam, davet, kelime ve etiket filtrelerini yönetir. Bot için Sunucuyu Yönet gerekir. Tek sunuculu canlı kurulumda ilk bağlantıda yer varsa kapalı davet kuralı oluşturulur. Etkinleştirilene kadar mesaj engellemez.
- `/botbilgi` → Profili düzenle ile en fazla 10 etkinlik ekranı hazırla. Birini sabitle veya Dönüşüm ile sırayla göster. Web panelinde Bot durumu sayfasını kullan. `{üye}`, `{ses}`, `{sunucu}` ve `{sürüm}` kullanılabilir.
- `/hatırlat işlem:notlarım` kurucuya not kanalı açar. Yöneticiler kanalı görebildiği için notları düğmeyle gir. Notlarım sayfasından düzenle, tarihe göre süz veya tamamla. Tarihler İstanbul saatindedir. DM sadece not numarasını bildirir.
- Not metinleri şifrelidir. Veritabanının yanındaki `bot.notes.key` dosyasını ayrı ve güvenli yedekle. Anahtar kaybolursa notlar okunamaz. Markdown dışa aktarımları düz metindir. Destekleyen tarayıcılarda Obsidian klasörüne tek yönlü aktarım, açık oturumda not listesini güncelledikçe yenilenir. Dosya elle değişirse aktarım durur.

## İçindekiler

- [Hızlı başlangıç](#hızlı-başlangıç)

- [Discord’da ilk adımlar](#discordda-ilk-adımlar)
- [Sunucuyu hazırlama](#sunucuyu-hazırlama)
- [Web paneline giriş](#web-paneline-giriş)
- [Paneli okuma](#paneli-okuma)
- [Panel ayarları ve OAuth2](#panel-ayarları-ve-oauth2)
- [Log kanallarını doğrulama](#log-kanallarını-doğrulama)
- [Özel oda ve takım oyunları](#özel-oda-ve-takım-oyunları)
- [Ödüller ve topluluk](#ödüller-ve-topluluk)
- [Sorun giderme](#sorun-giderme)
- [Komut dizini](#komut-dizini)

## Hızlı başlangıç

**Üye deneyimi** · `/renk` menüsünde adını önizle, favorilerini belirle ve **Uygula** ile kaydet. `/envanter` üzerinden tema ve unvanını seç. `/görev` günün üç görevini gösterir. `/oyuncuara` ilanında kadro dolunca lider takımları dağıtabilir.

**Kurucu araçları** · `/panel denetim:True` rol ve log ayarlarını inceler. Web panelinde renk seçiciyle renk ekleyebilir, değiştirebilir ve kullanılmayan renk rollerini tek tek temizleyebilirsin. Duyuruları 30 gün içinde en fazla dört hafta için planla. Etkinlik bildirimi için 15 dakika, 1 saat veya 1 gün öncesini seçebilirsin.

![Örnek profil kartı](assets/profile-current.gif)

### Etiket ödülleri

Discord profilinde bu sunucunun gerçek etiketini etkinleştirince **100 Basri Coin ve 100 XP** kazanırsın. Kullanıcı adında, genel görünen adında veya sunucu takma adında **∮** varsa ayrıca **50 Basri Coin, 50 XP ve ∮ Herdaim rozeti** alırsın. İki ödül birbirinden bağımsızdır. Aynı simgeyi birden çok ad alanına koymak fazladan ödül vermez.

Her ödül sunucu ve Discord hesabı başına bir kez verilir. Etiketi kaldırıp yeniden takmak, ayrılıp geri dönmek veya botun yeniden başlaması ödülü yenilemez. Kazandığın rozet kalır. Durumu `/kullanıcıbilgi` içindeki **Rozetler** sekmesinde görebilirsin.

Bot açılışta ve yaklaşık beş dakikada bir mevcut üyeleri kontrol eder. Üye olayları ve Tag, Oyunlar, Seviye modülleri açık olmalıdır. `/tag` ile kozmetik rol tanımlamak gerekmez. Ödül XP’si sezon sıralamasına eklenir. Tek başına etkin gün veya günlük etkinlik ödemesi oluşturmaz.

### Profil ve ödüller

`/kullanıcıbilgi` ile kendi profilini aç. Profil, Aktivite, Rozetler, Sezon ve Ekonomi sekmeleri beş dakika boyunca kullanılabilir. Aylık sıralama kalıcı XP’yi değiştirmez. Eşit puanda küçük kullanıcı ID’si kürsüde önce gelir. Önceki ayın ilk üçü arşivlenir.

`/kart tema:orman hareketli:True çerçeve:neon` ile GIF’i aç. Haftalık sandıktan çıkan unvanı /envanter ile bul. /kart içindeki unvan alanına adını yaz. Otomatiğe dönmek için - gir. GIF yerine PNG için hareketli seçeneğini kapat.

`/bakiye` ekranında Yatır ve Çek ile cüzdan ve banka arasında para taşı. Banka faiz vermez. /zenginler dönem:hafta veya dönem:ay son 7 ya da 30 günlük brüt kazancı gösterir. Transfer ve bankadan çekme bu hesaba katılmaz.

`/satınal tema:lav alıcı:@Deniz` bir temayı hediye eder. Onaydan önce fiyatı ve alıcıyı kontrol et. Her gün bir tema %20 indirimlidir. Gün içinde 50 oyun ödülüne ulaşınca yeni ücretli oyun ertesi gün açılır.

### Ekip ve sezon

`/oyuncuara oyun:Valorant kişi:5 mod:Rekabetçi` ile 30 dakikalık ilan aç. Bot yeniden başlasa da süre bitene kadar düğmeler çalışır. İlan sahibi ayrılırsa liderlik sıradaki oyuncuya geçer. Lider ilanı uzatabilir veya kapatabilir. Tam kadro hazır olunca ilan sahibi bir ses kanalından ekip odası açabilir. Önce /odakur yapılandırılmalı, tüm oyuncular onaylı olmalı ve ilan sahibinin başka özel odası olmamalı. Diğer oyuncular oda bağlantısına kendileri tıklar.

Kurucu, `/seviyeödül rol:@Şampiyon ölçüt:sezon eşik:1` ile geçen ayın birincisine otomatik rol tanımlayabilir. İkinci ve üçüncü için ayrı roller ve 2 veya 3 kullan. Üye erişimi ve gerekli rol izinleri açık olmalı.

## Discord’da ilk adımlar

### Üye olarak başla

Komut kanalında / yaz, uygulamalar arasından Hasan Basri’yi seç. /ping ile bağlantıyı, /botbilgi ile çalışan sürümü kontrol et. Kılavuzun hangi sürüme ait olduğu ilk sayfada yazar. Daha eski sürümlerde bazı düğmeler görünmeyebilir.

~~~text
/yardım
~~~

Ara düğmesine basıp dogum gunu yaz. Komut kartında örneği ve zorunlu alanları incele. Liste ile geri dön. Yardım paneli beş dakika işlem yapılmazsa kapanır.

### Örnekleri Discord’da kullan

Komutu seçtikten sonra seçenekleri Discord’un açtığı alanlara gir. @Deniz yerine üyeyi, #sohbet yerine kanalı listeden seç. True açar, False kapatır. Bir kimlik gerekiyorsa Discord ayarlarında Gelişmiş bölümünden Geliştirici Modu’nu açıp ilgili öğenin kimliğini kopyala.

~~~text
/oyuncuara oyun:Valorant kişi:5
~~~

İlanın düğmeleriyle ekibe katılabilir veya ayrılabilirsin. Takım odası için herkes Hazırım düğmesine bassın. İlan sahibi bir ses kanalına bağlanıp Ekip odası aç seçeneğini kullanabilir.

### Kim ne yapabilir?

Komut dizinindeki rol, başlangıç yetkisini gösterir. Kurucunun /komutayar ile koyduğu ek kanal ve rol koşulları, modül anahtarları ve Discord izinleri de geçerlidir. /yardım kişiye göre filtrelenir.

~~~text
/kayıt
~~~

Sunucuda kayıt gerekiyorsa formu doldur. Aynı komutla durumunu kontrol et. Bir sorun yaşarsan /destek ile özel talep oluştur.

## Sunucuyu hazırlama

### 1   Botu davet et

Discord Developer Portal’da uygulamayı seç. Botu bot ve applications.commands kapsamlarıyla sunucuya ekle. Kanalları Görüntüle, Mesaj Gönder ve Bağlantı Yerleştir izinlerini ver. Görseller için Dosya Ekle gerekir. Botun izinlerini kullandığın özelliklerle sınırla.

### 2   Rolleri sırala

Yukarıdan aşağıya bot, Moderatör, Kayıt Yetkilisi, Üye, Kayıtsız ve @everyone sırasını kullan. Kayıt merkezi kullanmıyorsan ilgili ek rolleri atlayabilirsin. Botun rol verebilmesi için Rolleri Yönet izni ve hedef rolden yüksek bir rol gerekir.

~~~text
/kurulum moderatör:@Moderatör üye:@Deniz
~~~

Sunucu sahibi olarak çalıştır. Kurulum sonrasında /panel ile özelliklere, /ayarlar ile olay kayıtlarına ve özel oda girişine eriş.

### 3   Olayları ve sayacı etkinleştir

Üye olayları, mesaj puanı ve sohbet filtreleri için Portal’da Server Members Intent ve Message Content Intent seçeneklerini, bot ortamında ENABLE_EVENTS=1 ayarını aç. Çevrimiçi sayaç için Presence Intent ve ENABLE_PRESENCES=1 de gerekir. Ayarlar değiştiyse botu yeniden başlat.

~~~text
/sayaç kanal:Aktif Üye tür:aktif-toplam
~~~

Mevcut ses kanalını seç. Botun Kanalları Yönet izni olmalı. Çevrimiçi, boşta ve rahatsız etmeyin durumları aktiftir. Tüm botlar sayıma dahildir. Kanal adının yenilenmesi yaklaşık on dakika sürebilir.

## Web paneline giriş

### Telefonda ve bilgisayarda Discord ile giriş

Web sitesi kurulduğunda https://hasanbasribot.merd0id.com adresinden **Discord ile giriş** seç. Sunucu sahibi hesabını onayla. Oturum işlem yapmazsan 15 dakikada, her durumda 8 saatte kapanır. Diğer hesaplar tanıtım sayfasını kullanabilir. Yerel erişim gerekiyorsa aşağıdaki adımları izle.

### 1   Mac’te tüneli aç

Bot VPS’te çalışıyorsa Mac’te yeni bir Terminal penceresi aç. Aşağıdaki örnekte hasan-basri-bot bir SSH takma adıdır. Kendi bağlantı tanımın farklıysa son kelimeyi değiştir.

~~~bash
ssh -o ExitOnForwardFailure=yes -N -L 127.0.0.1:8765:127.0.0.1:8765 hasan-basri-bot
~~~

Pencere sessiz kalabilir. İşin bitene kadar açık tut. Bot aynı bilgisayarda doğrudan çalışıyorsa bu adımı atla. Docker ağ ayarları farklı olabilir.

**Telefondan erişim** · Telefonundaki SSH uygulamasında VPS bağlantısına local port forwarding ekle. Dinleme adresi ve uzak hedef için `127.0.0.1`, her iki port için `8765` kullan. Tünel açıkken aynı telefonda `http://127.0.0.1:8765` adresine git. Mac’teki tünel telefona aktarılmaz. SSH uygulamasının arka planda bağlantıyı koruması gerekir. VPS’te 8765 portunu internete açma.

### 2   Discord’da kod al

Sunucu sahibi olarak yönetmek istediğin sunucuda şu komutu çalıştır.

~~~text
/webpanel yerel:True
~~~

Bot yerel dinleyiciyi başlatır. Yalnızca sana gösterilen kod iki dakika geçerlidir. Yeni kod bu sunucudaki önceki kodunu ve oturumunu geçersiz kılar.

### 3   Tarayıcıda oturum aç

Mac’te aşağıdaki adresi aç. Giriş alanına yalnızca Discord’un ürettiği tek kullanımlık kodu yapıştır. Paneli aç düğmesine bas. OAuth2 etkinse komutu kullandığın hesapla onay ver.

~~~text
http://127.0.0.1:8765/
~~~

Sunucu adını kontrol et. Oturum işlem yapmazsan 15 dakikada, her durumda 8 saatte kapanır. Kalan süre üst çubukta görünür. Üstüne basıp Süreyi uzat’ı seçebilir veya son iki dakikada çıkan uyarıda Devam et’i kullanabilirsin. Sayfayı yenilemek yerine paneldeki Yenile düğmesini kullan. Bitirirken Çıkış’a bas, ardından tünel penceresinde Ctrl+C tuşlarına bas.

### Güvenlik

8765 portunu internete açma. Bot token’ını, OAuth uygulama sırrını veya SSH parolanı panele girme. Ekran görüntülerinde giriş kodunu gizle.

## Panelden yönetim

**Canlı durum** sayfası seste kimlerin olduğunu, hangi kanalda ne kadar kaldıklarını ve üyelerin aktif, boşta veya çevrimdışı olduğunu gösterir. Sayfa açıkken 10 saniyede bir yenilenir. Çevrimiçi bilgisi için Developer Portal’da Presence Intent, bot ortamında ENABLE_PRESENCES=1 açık olmalı. Ses süresi için Ayarlar’daki Ayrıntılı istatistik açık olmalı.

**Önizleme** sayfasında bir mesaj veya kart seç, istersen örnek üyeyi değiştir. Kimseye mesaj gitmez. Mesaj, çekiliş, uyarı ve kurulum formlarında önizleme yazdıkça yenilenir. Duyuru, talep yanıtı ve sunucu sistemlerinde Önizle düğmesine bas. Üstteki düğmelerle telefon veya masaüstü genişliğini, koyu veya açık Discord temasını seç.

**Site görünümü** sayfasında tanıtım sitesi için bir palet seç veya renkleri kendin ayarla. RGB paletinde renkler sürekli döner. Yazıları, soruları ve görünen bölümleri aynı sayfadan değiştir. Önizleme sen yazdıkça yenilenir, Kaydet’e basınca siteye geçer. Eski görünümler bölümünden önceki kayda dönebilirsin. Cihaza uy seçiliyken site ve panel, bilgisayarın veya telefonun açık ya da koyu temasını izler.

**Üyeler** sayfasında adı, kullanıcı adını veya kimliği yaz. Listeyi role göre süzebilir, katılım tarihine veya ada göre sıralayabilirsin. **Rol ver veya al** ile üyeyi ve rolü listeden seç. Üyeye dokununca sicili, rolleri ve işlemleri açılır. Ceza işlemleri için sebep gerekir, sunucuda sık yazılan sebepler alanın altında düğme olarak çıkar ve her işlem panel geçmişine yazılır.

**İş kuyruğu** mesaj bildirimlerini, destek taleplerini, içerik kayıtlarını ve başvuruları tek listede toplar. Geciken ve öncelikli işler üstte durur. Bildirim 2 saat, talep 12 saat, kayıt ve başvuru 24 saat içinde ele alınmazsa gecikmiş sayılır. İşi üstlenince ekip kimin ilgilendiğini görür, moderatör başkasının bildirimini veya kaydını sonuçlandıramaz. Bildirim ve kayıtta üstlenme 2 saat sonra kendiliğinden düşer. Klavyede J ve K satır değiştirir, Enter işi açar, U üstlenir, B bırakır.

**Ekip** sayfasında izin gir, işlerini başka bir yetkiliye devret veya not bırak. İzin başlayınca kişinin üstündeki işler sıraya döner ve izin bitene kadar kimse ona iş devredemez. Kurucu ve yönetici burada kişi başına açık işi, ortalama ilk yanıtı ve son 30 günün işlem sayılarını da görür.

**Ceza merkezi** bütün cezaları tek listede toplar. Üyeye, yetkiliye, türe ve tarihe göre süz. Karar bekleyen içerik kayıtları ve itirazlar sayfanın üstünde durur, kararın üyeye özel mesajla gider. Uyarıyı satırındaki düğmeyle silebilirsin.

**Başvurular**, **Destek talepleri**, **Mesaj bildirimleri** ve **Çekilişler** bekleyen işleri gösterir. Yeni başvuru veya talep gelince panel kendiliğinden haber verir. Destek görüşmesini okumak için mesaj içeriği erişimi açık olmalı. Görüşmede kullandığın hazır yanıtları **Destek talepleri** sayfasından ekle veya düzenle, en fazla 20 yanıt saklanır.

**Kanallar ve mesajlar** sayfasında kanal kilitle, yavaş mod ayarla, son mesajları temizle veya mesaj, oylama ve etkinlik gönder. Temizliği üye, tür ve geçen kelimeyle sınırlayabilirsin. Sabitlenen ve 14 günden eski mesajlar silinmez. Filtrede en çok son 2.000 mesaj taranır.

**Mesaj tasarımcısı** sayfasında düzenlemek istediğin yazıya önizleme üzerinde dokun. Renk, görsel, en fazla 10 alan ve https adresine giden en fazla 5 düğme ekleyebilirsin. Kanalı seçip gönder veya **Şablonu kaydet**’e bas. En fazla 25 şablon saklanır. **İleri tarihe planla** kartı takvime ekler. Etiketler bildirim göndermez.

**Yayın takvimi** duyuruları, planlı kartları, çekiliş bitişlerini ve Discord etkinliklerini aynı ayda gösterir. Duyuru ve kartın zamanını değiştirebilir veya yayını iptal edebilirsin.

**Panel işlemleri** sayfasında kayıtları bölüme, kişiye veya değere göre süz. Geri alınabilen ayarlarda **Geri al** düğmesi görünür ve önceki değer onayından sonra kaydedilir. Aynı ayar sonradan değiştiyse önce en yeni değişikliği geri al. Üye işlemleri, gönderilmiş mesajlar ve profil açıklaması geri alınamaz.

**Zil** düğmesi ekip notlarını, yeni itirazları, bekleyen başvuruları, yanıtsız talepleri ve mesaj bildirimlerini listeler. Buradan masaüstü bildirimini açarsan panel başka bir sekmenin arkasındayken de haber alırsın. Panel sekmesi veya oturum kapalıysa bildirim gelmez.

**Kurulum** sayfasında bir ayar grubu seç, alanları değiştir ve **Kaydet**’e bas. Bot, komutlardaki rol ve kanal denetimlerini burada da uygular.

Birbirine yakın sayfalar menüde tek satırda durur, aralarında sayfanın üstündeki sekmelerle geçersin.

Telefonda alt menüyü, bilgisayarda **Ara** düğmesini veya ⌘K ile Ctrl+K kısayolunu kullan. Yönetici ve moderatör de aynı kısayolla üye, işlem ve sayfa arar.

## Paneli okuma

### Örnek sunucu

**Şimdi ilgilen** bölümü bekleyen işleri listeler. Altındaki kartlar üye, başvuru, talep, çekiliş ve haftalık etkinlik sayılarını geçen haftayla karşılaştırır. **Kartları düzenle** ile sırayı değiştir veya kart gizle. Aşağıdaki görünüm örnek verilerle hazırlanmıştır.

![Örnek sunucuyla web yönetim paneli](https://raw.githubusercontent.com/merd0id/hasan-basri-bot/main/docs/assets/dashboard-1366.png)

### Panel bölümleri

- **Modüller** özellikleri Üyelik, Yönetim ve güvenlik, Topluluk ve eğlence başlıklarında toplar. Anahtar modülü açar. Kapatırken onay istenir. Karta dokununca modülün ayarları, ilgili sayfaları ve komutları açılır. Sayfaların üstündeki **Sabitle** düğmesi, sık kullandığın en fazla 8 sayfayı menünün başına ekler.
- Bir formu değiştirdiğinde altta kaydetme çubuğu çıkar. **Farkları gör** eski ve yeni değerleri yan yana gösterir. Başka sayfaya geçmeden önce **Kaydet** veya **Vazgeç** seç.
- **Genel bakış** altında aktivite, XP liderleri, saatlik mesaj yoğunluğu ve sunucu sağlığı yer alır. Saat hücresine dokunarak son yedi gündeki toplamı gör. Sistem ölçümleri saatte bir kaydedilir ve 30 gün tutulur. Haftalık rapor isteğe bağlıdır. Pazartesi 09.00 sonrasında bot loguna gider.
- **İstatistik ve ekonomi → Sıralama ve ekonomi** bölümünde ad veya ID ile ara. Aylık XP ve toplam varlık sıralamalarını karşılaştır. Liste en fazla 2.000 kişiyi gösterir.
- **Log ve işlem kaydı** son yedi günün bütün loglarında arar. Üye, yetkili, işlem, not veya mesaj metni yazabilirsin. Mesaj metni yalnızca Log metni açıkken aranır. Ayrıntılar Discord’da açılır. Log kanallarını da bu sayfadan yönlendir. Yetkili özeti son 30 günlük işlem sayılarını gösterir.
- **Yayın takvimi** sayfasında duyurunun kanalını, Türkiye saatini ve metnini seç. Önizlemeyi onayla. Tek sunucuda 20 duyuru ve 20 kart, en fazla 30 gün ileriye planlanır. Dakikada bir duyuru işlenir. Bir saatten fazla gecikmiş yayın veya kurucusu değişen sunucudaki yayın atlanır. Otomatik tekrar yoktur. Etiketler bildirim göndermez. Karşılama ve veda için **Bot mesajları** sayfasında kanalı seç, kartını tasarla ve kaydet.
- **Sunucu sistemleri** altında yetkili koruması, uyarı kademeleri, market, turnuva, yayın bildirimi, yıldız panosu, talep dökümü ve [hazır cevapları](kullanim.md#hazır-cevaplar) yönet.
- **Sunucu ayarları → Tercihler ve yedek** sayfasında koruma, gizlilik, rapor ve casino sınırını yönet. Kanal ve rol yedeği de burada.

### Yönetici ve moderatör girişi

Yetkililer panele kendi Discord hesaplarıyla girer. İki rolün ekranı ayrıdır ve ikisi de sunucu ayarlarına, kanallara, rollere, ekonomiye, içeriğe ve siteye dokunamaz. Girişler ilk kurulumda kapalıdır.

1. **Ayarlar → Panel erişimi** sayfasını aç.
2. **Yönetici rolünü** seç. Rol, moderatör rolünün üstünde olmalı.
3. **Yönetici girişi** veya **Moderatör girişi** anahtarını aç, alttaki çubuktan **Kaydet**’e bas.
4. Yetkiliye panel adresini ver veya Discord’da /webpanel yazmasını söyle.

| İşlem | Moderatör | Yönetici |
|---|---|---|
| Üye arama, sicil, uyarı, not, takma ad | Var | Var |
| Susturma | En fazla 1 gün | En fazla 7 gün |
| Sesten çıkarma ve taşıma | Var | Var |
| Mesaj bildirimleri | Var | Var |
| Talep üstlenme, yanıtlama, kapatma | Var | Var |
| İş kuyruğu, kendi işini devretme, kendi iznini girme, not bırakma | Var | Var |
| Başkasının işini devralma veya devretme, ekibin iş yükü ve izinleri | Yok | Var |
| Talebin konusunu değiştirme, talebe üye ekleme | Yok | Var |
| Üyelik başvurusuna karar verme | Yok | Var |
| Atma, yasaklama, yasak kaldırma, uyarı silme | Yok | Var |
| İçerik kaydına ve itiraza karar verme | Var | Var |
| İşlem kayıtları | Yalnızca kendisininkiler | Bütün ekip |

Yetkililer kurucuya, birbirlerine ve üst rollere işlem yapamaz. Ceza sınırları ve /komutayar ile konan rol şartları panelde de geçerlidir. Rol alınınca, giriş kapatılınca veya acil durum açılınca açık oturum kapanır. Aynı sayfada panelde kimin olduğunu görür ve oturumunu kapatabilirsin. Yapılan işlemler **Panel işlemleri → Yetkililer** altında kişinin adıyla görünür.

Bir role Discord’un kendi Yönetici veya Sunucuyu Yönet iznini verdiysen, kişi ayarları Discord içinde yine değiştirebilir. Sayfa bu izinleri bulunca uyarı gösterir.

**Moderatör özeti** varsayılan olarak kapalıdır. Kurucu Ayarlar bölümünden açabilir. OAuth2, tanımlı moderatör rolü ve panele ağ erişimi gerekir. Moderatör sadece toplam sayıları ve aktivite özetini görür. Acil durumda erişimi durur. SSH parolanı veya anahtarını paylaşma.

### Log merkezi ve raporlar

- Kurucu `/log` ile kanalları, filtreleri, istatistikleri ve test gönderimini yönetir. Eksik logları bağla, Loglar kategorisindeki güvenli ve benzersiz kanalları kullanır.
- `/log önbellek:True` için önce Mesajlar hedefini ve mesaj metnini aç. Botun bundan sonra gördüğü izinli üye mesajlarının maskelenmiş metinleri SQLite içinde en fazla 7 gün ve sunucu başına 100.000 sürüm tutulur. Bot ve webhook mesajları diske alınmaz. Sürümler düğmesi en son 20 kaydı kişisel dosya olarak verir. Kapatınca etkin önbellek temizlenir. Önceki yedekler kendi süreleri dolana kadar kayıt içerebilir.
- `/logara` ile kurucu ve moderatörler son yedi günlük logları üye, yetkili, kanal, kategori, tam kart başlığı ve tarihe göre arar. Metin için kaynak kanal seç. Sonuçlar yalnızca okunabilen güncel log kanallarına bağlantı verir.
- `/log rapor_saati:9` önceki takvim gününün özetini Türkiye saatiyle 09.00 itibarıyla Bot loguna yollar. -1 ile kapatılır. Kartta önceki günle karşılaştırma ve saatlik yoğunluk grafiği vardır. Grafik için botun Dosya Ekle izni gerekir. Rapor ve disk önbelleği başlangıçta kapalıdır.
- Ceza kartlarındaki işlemlerde komut izinleri yeniden kontrol edilir. Uyarı iptalinde vaka numarasını yaz. Mesaj silme kartında yetkili kaydı yoksa silen kişi *Büyük olasılıkla kendisi* olarak gösterilir.

**Log metni** kapalı başlar. Özel kanallar, botlar ve webhook’lar dahil önbellekteki tekil silme ve düzenlemelerin tam metni yetkili loguna gider. **NSFW içerik göster** varsayılan olarak kapalıdır ve yalnızca metni kapsar. Kart sınırı aşılırsa tam metin için Dosya Ekle izni gerekir. Log erişimi olanlar kaynak kanalı göremeseler de metni okuyabilir. Hassas bilgi filtresi kusursuz değildir. Discord’a gönderilen içerik panel dizini temizlendiğinde silinmez. Panel dizini mesaj gövdesi içermez.

## Panel ayarları ve OAuth2

### İstatistikler sayfası

**İstatistikler** sayfasında gün, hafta, ay, yıl veya tüm zamanları seç, oklarla geçmiş dönemlere git. 29 ölçütün sıralaması, kanal toplamları, yoğun saatler, seste birlikte olan üyeler, emojiler ve komutlar aynı sayfadadır. Üyenin adına basınca hangi kanalda ne kadar kaldığı ve her ölçütteki sırası açılır. **CSV indir** bütün üyelerin değerlerini verir, süreler saniyedir.

Ayrıntılı kayıt 12.3.0 ile başlar, önceki aylar için yalnızca XP vardır. Mesaj metni kaydedilmez. **Ayarlar → Ayrıntılı istatistik** kaydı durdurur, eski veriler silinmez.

### Etkinliği karşılaştır

Sunucu etkinliği bölümünden Puanlı mesajlar, Ses dakikası veya Aktif üyeler ölçütünü seç. Dönemi 7 veya 30 güne ayarla. Günlük ortalama ve zirve seçtiğin döneme göre hesaplanır. Aktif üyeler günlük puan kayıtlarındaki farklı üyeleri gösterir. Anlık çevrimiçi sayısı için /sayaç kullan.

### Koruma ve ek özellikler

**Ayarlar** bölümündeki anahtara bas, değişiklik penceresini oku ve onayla. Modüller **Modüller** sayfasından tek dokunuşla açılır, kapatırken onay istenir. Koruma için mesaj içeriği erişimi gerekir. Acil durum moderasyon ve yeni oda açma gibi işlemleri sınırlar. Mevcut talepler ve bazı temel komutlar modül kapalıyken devam edebilir.

### Mesaj XP değerini değiştir

**Modüller → Seviye** sayfasında 1 ile 100 arasında bir tam sayı girip Kaydet’e bas. Bu değer sonraki uygun mesajlara uygulanır. Muaf rol ve duyuru kanalını Discord’dan /xpayar ile yönet. Sunucu başına son 300 panel işlemi tutulur.

### İsteğe bağlı ikinci doğrulama

Uygulama yöneticisi Discord Developer Portal içinde OAuth2 yönlendirme adreslerine http://127.0.0.1:8765/ adresini son eğik çizgiyle kaydeder. Client Secret değerini DISCORD_OAUTH_SECRET adıyla yalnızca yerel .env veya VPS’te /etc/hasan-basri-bot/bot.env içinde saklar.

~~~bash
sudo systemctl restart hasan-basri-bot
~~~

Bu komutu yalnızca VPS’te ayar değişikliğinden sonra çalıştır. Sonraki girişte kodun ardından Discord identify iznini onayla. Hesap kodu isteyen kişiyle eşleşmelidir.

### Sistem ve entegrasyonlar

Kurucu olarak /ayarlar → Entegrasyonlar ile bağımsız izleyiciyi aç. CPU, RAM ve disk kartlarında kullanım ile uyarı ve kritik eşiklerini gör. İlgili eşik düğmesiyle iki yüzdeyi birlikte güncelle. Kritik değer uyarı değerinden büyük olmalı.

Aynı kart DNS, Discord API ve eklediğin site adreslerinin durumunu, başarısız servisleri ve bekleyen yeniden başlatmayı da gösterir. Son 24 saatin grafiği web panelindeki Sunucu sayfasındadır.

Sistem, Yedekleme ve Güvenlik için hazırlanmış hedefleri ayrı açıp kapatabilirsin. Test düğmesi gerçek mesaj gönderir. Aynı hedef için 60 saniye bekle. Kapatılan hedefin kuyruğu temizlenir. GitHub tarafını yalnızca GitHub üzerinden yönet. İzleyici bağlantı hatasında VPS üzerinde hb-monitor ve hb-signals servislerini kontrol et.

VPS, bot, yedek veya site kesintilerini Telegram’dan almak için [Telegram bildirimlerini](entegrasyonlar.md#telegram-bildirimleri) kur.

### Yetki denetimi

Kurucu olarak /ayarlar menüsünden Yetki denetimi seç. Botun genel izinlerini, izin listesi dışındaki sunucu sayısını ve son bağlantıda görülen uygulama ayarlarını incele. Bu ekran değişiklik yapmaz. Eksik görünen izinleri yalnızca ilgili özelliği kullanıyorsan değerlendir. Kanal izinlerini ve rol sırasını Discord’da ayrıca kontrol et.

### Sunucu ve disk bakımı

Kurucu olarak /webpanel ile giriş yapıp Sunucu sekmesini aç. Ölçümler sekme görünürken 15 saniyede bir yenilenir. Disk yüzdesi ayrılmış alanı dışarıda bırakır. Yedekler ayrı bir diskteyse boyutları veri diskinin kullanımına dahil olmayabilir. Boş alan 6 GiB altına düşerse yeni yayın durur. Yedek için ayrıca veritabanı boyutuna ek olarak 5 GiB boşluk bırak.

Temizliği önizle ile eski yayın paketlerinin tahmini boyutunu gör. Onay 60 saniye geçerli. SSH üzerinden sudo kullanmadan önce hb-temizle, ardından hb-temizle --uygula çalıştır. Yalnızca hb-stage altındaki doğrulanmış paketler temizlenir. Çalışan sürüm, en yeni üç paket ve son bir saatte değişenler korunur. Veritabanı, yedekler ve canlı kurulum bu işlemin dışındadır.

Gateway gecikmesi bağlantıyı gösterir. Komut medyanı ve P95 bot açıldıktan sonra tamamlanan son 100 başarılı komutu kapsar. P95, ölçümlerin en az yüzde 95’inin tamamlandığı süreyi gösterir. Veri yoksa çizgi görünür.

## Log kanallarını doğrulama

**Ses oturumu** · Üye sesten tamamen ayrıldığında tek kart gönderilir. Kartta üye profili, giriş ve çıkış zamanı, toplam süre ve oda süreleri bulunur. **Durum süreleri** mikrofonun ve kulaklığın ne kadar kapalı, yayının ve kameranın ne kadar açık kaldığını yazar. **Son hareketler** her değişikliğin süresini gösterir. Aynı odaya dönüşler birleştirilir. Mikrofon değişiklikleri oturumu bölmez. Bot açıldığında zaten seste olanların giriş zamanı bilinmiyorsa yalnızca gözlenen süre gösterilir. Bu süre XP hesabından bağımsızdır.

**Bot bağlantısı** · İlk açılışta önceki kayıt yoksa süre alanında takibin başladığı belirtilir. Bot logu açıkken bağlantı kesildiğinde kırmızı, yeniden bağlandığında yeşil kart gönderilir. Dönüş kartında gün, saat, dakika ve saniye yer alır. Ağ veya VPS erişilemiyorsa anlık bildirim ulaşmayabilir. Kesinti başlangıcı kaydedilemediyse son bağlantı örneğine göre tahmini süre gösterilir.

### 1   Özel kanalları hazırla

loglar kategorisinde yalnızca ilgili yetkililerin görebildiği metin kanalları oluştur. @everyone ve normal üye rollerinin kanalı göremediğini doğrula. Botun görüntüleme, mesaj gönderme ve bağlantı yerleştirme izinleri olmalı.

### 2   Hedefleri bağla

~~~text
/ayarlar
~~~

Eksik logları bağla düğmesine bas. Önizlemeyi inceleyip onayla. Aynı adlı birden fazla kanal, elle kapatılmış kayıt türü veya mevcut geçerli hedef varsa otomatik eşleştirme atlanır. Türü seçip hedefi elle değiştirebilirsin.

Önerilen kanal adları mesaj-log, üye-log, rol-log, ses-log, davet-log, bot-log, ticket-log, moderasyon-log ve sunucu-log.

### 3   İki aşamada test et

Yenile → Mesajlar → Test gönder yolunu izle. Test mesajı hedefe ulaştıysa botun görebildiği bir sohbet kanalında normal bir mesaj gönderip sil. Yalnızca sana görünen komut yanıtları bu test için uygun değildir.

### 4   Sonucu yorumla

Tekli silme kayıtlarında kanal ve mesaj kimliği, toplu silmede kanal ve adet görünür. Varsayılan ayarda silinen metin kopyalanmaz. Geçmiş olaylar sonradan eklenmez. Silme bildirimleri içerik izninden bağımsızdır. Düzenleme takibi için ENABLE_EVENTS=1 gerekir.

Test bile gitmiyorsa hedefi ve izinleri kontrol et. Test gidiyor ama olay görünmüyorsa çalışan sürümü, kaynak kanal erişimini ve bot günlüğünü incele.

## Özel oda ve takım oyunları

### Geçici ses odası aç

Kurucu, var olan kategoriyi seçerek giriş kanalını bir kez kurar. Kanal zaten varsa /ayarlar üzerinden kontrol eder. Botta Kanalları Yönet, Üyeleri Taşı, Rolleri Yönet, Bağlan, Kanalları Görüntüle ve Mesaj Gönder izinleri gerekir.

~~~text
/odakur kategori:Oyun Odaları
~~~

Onaylı üye “Özel oda oluştur” kanalına girdiğinde kendi odasına taşınır. Yönetim paneli ses kanalının sohbetinde açılır. Tekrar erişmek için /odapaneli yaz.

### Arkadaşlarını davet et

~~~text
/odapaneli
~~~

İsim ve limit düğmesiyle adı ve kişi sınırını değiştir, 0 sınırı kaldırır. Davet et menüsünden arkadaşını seç. Açık mod onaylı üyelere erişim verir. Davet kilidi yeni davetleri durdurur. Çıkar işlemi açık odaya dönüşü engellemez. Bunun için oda yasağını kullan. Yasak listesini panelden görebilirsin.

### Odadan ayrıl

Sahip çıktığında içeride başka odası olmayan, uygun bir onaylı üye varsa yönetim ona geçer. Uygun kişi yoksa sahiplik korunur. Son bağlantı kesilince oda silinir. Sil düğmesi ise onaydan sonra odayı hemen kapatır.

## Ödüller ve topluluk

### Basri Coin kazan

/günlük her 24 saatte 50 Coin verir. 48 saat dolmadan yeniden alırsan seri devam eder. Her yedinci ödülde fazladan 50 Coin kazanırsın. /bakiye ile kalan süreyi ve yerel saati gör. Coinlerin gerçek para değeri yoktur.

~~~text
/casino oyun:zar tahmin:tek
~~~

Zar oyununa giriş 5 Coin, kazanç 10 Coin. Her gün üç farklı görev gelir. Bitirdiklerinin ödülünü aynı gün /görev ile al, üçünü de tamamlarsan 20 Coin daha kazan. Pazartesi 00.00’dan itibaren beş görev veya galibiyet ve üç günlük ödül topladıysan aynı komut haftalık sandığı açar. Sandık 25, 50 veya 75 Coin verir. Dönemler Türkiye saatine göredir.

### Profilini kişiselleştir

~~~text
/kart tema:orman çerçeve:neon
~~~

/kullanıcıbilgi ile sonucu gör. Kutup, lav ve galaksi temaları için önce /market ve /satınal kullan. İlk galibiyet, 25 oyun, 50 galibiyet ve yedi günlük seri farklı rozetler kazandırır.

### Öneri ve etkinlik oluştur

~~~text
/topluluk işlem:öneri metin:Cumartesi oyun gecesi
~~~

Oylama yedi gün açık kalır. Yetkili /etkinlik ile duyuru açabilir. Üyeler başlangıca kadar Katılacağım veya Belki seçebilir. Duyuruya sağ tıklayınca Uygulamalar → Etkinlik yanıtları toplam yanıtı ve ilk 80 kişiyi gösterir. Bu liste katılım niyetini yansıtır.

### Yıldız panosu

Başka bir üyenin mesajına sağ tıkla, telefonda basılı tut. Uygulamalar → Yıldız ver / geri al seç. Yeniden seçince yıldız geri alınır.

~~~text
/topluluk işlem:pano
~~~

Pano o kanaldaki ilk on mesajın bağlantısını gösterir. Oylar ve yanıtlar 90 günlük temizliğe dahildir.

## Sorun giderme

### Komut görünmüyor

Önce /botbilgi ve /yardım ile sürümü ve yetkini kontrol et. Kurucu /komutayar kısıtlarını, /panel anahtarlarını ve botun komut kanalını görebildiğini doğrulasın. Görsel eksikse Dosya Ekle iznini kontrol et.

### Panel açılmıyor

Mac’te SSH tüneli açıkken /webpanel komutunu çalıştır. Tarayıcıda 127.0.0.1 adresini kullan. Port meşgulse eski tüneli açtığın terminalde Ctrl+C ile kapat. Permission denied (publickey) görürsen VPS içinden tekrar SSH açmadığından emin ol.

### Kod reddedildi veya oturum kapandı

Doğru sunucu sahibinin hesabıyla yeni kod al. En son oluşturulan kodu iki dakika içinde kullan. OAuth2 etkinse adresin sonundaki / işaretini ve Discord hesabını kontrol et.

### VPS üzerinde kontrol

~~~bash
systemctl is-active hasan-basri-bot hasan-basri-backup.timer
~~~

~~~bash
sudo journalctl --namespace=hasan-basri -u hasan-basri-bot -n 30
~~~

~~~bash
df -h /var
~~~

İlk komut iki satırda active döndürmelidir. Yedekleme zamanlayıcısının çalışması son yedeğin başarılı olduğunu kanıtlamaz. Aşağıdaki komutla en son sonucu ayrıca kontrol et.

~~~bash
systemctl show hasan-basri-backup.service -p Result -p ExecMainStartTimestamp
~~~

Hata bildirirken komut adını, zamanı, sürümü ve hata türünü belirt. Token, parola, oturum kodu, tam günlük veya veritabanı paylaşma.

## Komut dizini

Yıldız (*) zorunlu alanı gösterir. Diğer alanlar isteğe bağlıdır. İlgili sunucunun ek kuralları geçerlidir.

### İlk adımlar

#### /yardım

**Üye** · Yetkine uygun komutları ve kullanım örneklerini gösterir.

`/yardım`

Konu ve komut seç veya Ara ile örnek bul. Kısayollar düğmesi ! ile yazılan komutları listeler. Onaylı üyeler İsim rengi düğmesinden paleti açabilir.

#### /ping

**Üye** · Discord bağlantısının gecikmesini gösterir.

`/ping`

Yanıt gecikiyorsa ilk kontrolü bununla yap.

#### /botbilgi

**Üye** · Sürümü ve çalışma süresini gösterir.

`/botbilgi`

Alanlar · `düzenle · tür · metin`

Tek sunucuda kurucu, tür ve metinle durumu hemen değiştirir. Profili düzenle ile ekranları ve açıklamayı yönetir.

#### /sunucubilgi

**Üye** · Üye, kanal ve rol sayısını, sunucunun kuruluş tarihini gösterir.

`/sunucubilgi`

Üye sayısı botları da içerir.

#### /kullanıcıbilgi

**Üye** · Profil kartını, avatarı ve sunucudaki ilerlemeyi gösterir.

`/kullanıcıbilgi üye:@Deniz`

Alanlar · `üye`

Kendi profilin için üye seçme. Avatarı aç düğmesi görseli Discord içinde tam boyutta gösterir.

#### /profil

**Üye** · Kendi profilini aç veya sunucudaki profil açıklamanı değiştir.

`/profil açıklama:Kahve ve oyun`

Alanlar · `açıklama · zemin · tercih · kaldır · sosyal · yayıncı · bilgi`

`/profil bilgi:Düzenle` yaşını, cinsiyetini ve oyunlarını açar. Bu üç bilgiyi yalnızca sunucu sahibi görür ve istatistikte kullanır. `bilgi:Sil` hepsini siler.

Kayıtlı üyeler `/profil yayıncı:Başvur` ile Twitch veya Kick kanal adını ya da YouTube UC kimliğini, tanıtımı, yayın saatlerini ve renk seçimini iletir. `Kartım` ile sonucu görür, `Geri çek` ile bekleyen başvuruyu iptal eder. Kurucu Sunucu sistemleri → Yayıncı başvuruları bölümünden kanal sahipliğini kontrol eder. Takip için ilgili platformun erişim ayarları hazır olmalıdır. Onay yeni bir Yayıncı rolü atayabilir, Partner Yayıncı vermez. Canlı yayınlar ve yeni YouTube videoları bildirim rolüyle duyurulur.

Kurucunun açtığı oyunları ve Yayın Bildirimi rolünü tek tek seç. Aynı tercihi kaldır seçeneğiyle bırakabilirsin. Sosyal alanına herkese açık Twitch, Kick veya YouTube (@kanal) bağlantını yaz. Silmek için - gir.

Kendi profilini aç. Açıklaman sunucudaki diğer üyelere görünür. Silmek için - yaz.

### Sohbet ve etkinlik

#### /topluluk

**Üye** · Öneri sun, kanalın yıldızlı mesajlarını gör veya panoyu ayarla.

`/topluluk işlem:öneri metin:Oyun gecesi yapalım`

Alanlar · `işlem* · metin · kanal · eşik`

Yıldız vermek için mesaja sağ tıkla, telefonda basılı tut, ardından Uygulamalar menüsünü aç. Pano yalnızca bulunduğun kanalı gösterir. Kurucu pano-ayar ile ⭐ alan mesajları bir kanala taşır.

#### /hatırlat

**Üye** · Özel mesajla hatırlatıcı kur, listele veya iptal et.

`/hatırlat işlem:kur zaman:yarın 20:00 mesaj:Etkinlik`

Alanlar · `işlem* · zaman · mesaj · numara · tekrar`

Zamana 30 dakika, 2 saat, cuma 19:30 veya 25.12 18:00 da yazabilirsin. Saatler Türkiye saatidir, en geç 30 gün sonrası seçilir. tekrar ile her gün veya her hafta yinele. Gelen mesajdaki düğme 10 dakika erteler. DM açık olmalı. İptal için numara alanındaki listeden seç. Kurucu notlarım seçeneğiyle özel not kanalını kurabilir.

#### /afk

**Üye** · Uzakta durumunu aç. Boş gönderirsen veya yazınca kalkar.

`/afk sebep:Moladayım`

Alanlar · `sebep`

Seni etiketleyen kişi durumunu görür. Bir dakika sonra mesaj yazınca kendiliğinden kalkar, sebep girmeden çalıştırınca hemen kalkar.

#### /oyuncuara

**Üye** · Katılım düğmeli ekip ilanı aç. İstersen ileri bir saat seç.

`/oyuncuara oyun:Valorant kişi:5 zaman:bugün 21:00`

Alanlar · `oyun* · kişi* · mod · rol · zaman`

zaman yazmazsan ilan 30 dakika açık kalır, yazarsan kadro o saatte etiketlenir. rol ile rol panelindeki bir oyun rolünü haberdar et. Lider ilanı uzatır, takımları böler ve oda açar. Lider ayrılırsa sıradaki oyuncu lider olur. Kapanan ilandaki Aynı ekiple tekrar düğmesi bir gün çalışır.

#### /oylama

**Üye** · İki ile altı seçenekli, süreli bir oylama başlatır.

`/oylama soru:Ne zaman oynayalım? birinci:20.00 ikinci:21.00 saat:24`

Alanlar · `soru* · birinci* · ikinci* · üçüncü · dördüncü · beşinci · altıncı · saat · çoklu`

En fazla altı seçenek ekle. Süre 1–168 saat, varsayılan 1. Birden fazla oy için çoklu:True seç. Bitince sonuç kartı oylamaya yanıt olarak gelir.

#### /etkinlik

**Moderatör veya kurucu** · Yetkili, tarihli bir etkinlik duyurur ve Discord Etkinlikler’e ekler.

`/etkinlik başlık:Oyun gecesi zaman:cuma 21:00`

Alanlar · `başlık* · zaman* · açıklama · süre · ses · haftalık`

Zamana 2 saat, yarın 20:00 veya 25.12 18:00 da yazabilirsin. Katılacağım diyenler başlangıçtan 15 dakika önce kanalda etiketlenir. Discord Etkinlikler için botun Etkinlik Oluştur izni gerekir. haftalık:True yalnızca Discord etkinliğini tekrarlar. Yanıtları görmek için duyuruya sağ tıkla ve Uygulamalar → Etkinlik yanıtları seç.

#### /turnuva

**Moderatör veya kurucu** · Kayıtlı, eşleşme tablolu ve ödüllü bir turnuva yönetir.

`/turnuva işlem:oluştur başlık:Hafta sonu kupası kontenjan:16`

Alanlar · `işlem* · başlık · takım · kontenjan · ödül · kazanan · üçüncülük · oda`

Üyeler düğmeyle katılır, kaptan Kadro ile takımını seçer. Başlat kurayı çeker ve maç odalarını açar. Kazanan bildirir, rakip onaylar. Anlaşmazlıkta sonuç, yanlışta düzelt işlemini kullan. Ödülü yalnızca kurucu belirler.

#### /yayınbildir

**Sunucu sahibi** · Twitch ve Kick yayınlarını, YouTube videolarını kanala duyurur.

`/yayınbildir işlem:ekle platform:youtube hesap:UC… kanal:#duyurular`

Alanlar · `işlem* · platform · hesap · kanal · rol`

Beş dakikada bir denetlenir. YouTube için UC ile başlayan kanal kimliği gerekir. Twitch için bot.env içinde uygulama anahtarları olmalı.

### Üyelik başvuruları

#### /kayıt

**Başvuru sahibi** · Üyeliğe başvur veya başvuru durumunu takip et.

`/kayıt`

Uygulamaya katıl ile kuralları kabul et. Kullanıcı adı, yaş ve cinsiyet zorunlu. Oyunlar, doğum tarihi ve renk isteğe bağlı. Onaydan sonra /renk ile paletten bir renk seç veya Varsayılan seç. Daha üstteki renkli roller önceliklidir. Şifre veya kişisel iletişim bilgisi yazma. Başvurunu /kayıt ile takip et.

#### /kayıtlar

**Kayıt ekibi** · Yetkili kayıt masasını aç ve bekleyen başvuruları incele.

`/kayıtlar`

Bekleyen başvuruyu açıp formu incele. Karar vermeden önce doğru üyeyi seçtiğini kontrol et. Üstlen, sesli teyit, not ve düzeltme isteği işlem geçmişine yazılır.

#### /onayla

**Kayıt ekibi** · Üyeyi formsuz, elle kaydeder. Üye rolünü verir, istersen takma adını ayarlar.

`/onayla üye:@Deniz isim:Deniz yaş:24 not:Form açılmadı`

Alanlar · `üye* · isim · yaş · not`

Formu dolduramayan üyeyi buradan kaydet. İsim yazarsan takma adı sunucu biçimine göre ayarlanır. Yazdığın not logda görünür. Bekleyen form varsa başvuruyu /kayıtlar üzerinden değerlendir.

#### /üyekartı

**Sunucu sahibi** · Üyenin isim, yaş, cinsiyet, doğum günü, oyun ve rengini elle düzenle.

`/üyekartı üye:@Deniz`

Alanlar · `üye*`

Düzenle ile isim, yaş, cinsiyet, doğum günü ve oyunları, menüden rengi değiştir. Kayıtsız üye kart kaydedilince üye olur, sunucudan çıkıp girmesi gerekmez. Panelde Üyeler → Kartı boş süzgeci eksikleri listeler.

#### /kayıtraporu

**Moderatör veya kurucu** · Onaylanan kayıtları yetkiliye göre sıralar veya üye geçmişini gösterir.

`/kayıtraporu üye:@Deniz`

Alanlar · `üye`

Yetkililerin onay sayılarını karşılaştırmak için üyeyi boş bırak.

### Sunucu ayarları

#### /log

**Sunucu sahibi** · Log merkezini aç, kalıcı önbelleği ve günlük rapor saatini ayarla.

`/log rapor_saati:21`

Alanlar · `önbellek · rapor_saati`

Kurucu log hedeflerini, filtreleri ve bugünün istatistiklerini görür. Saat Türkiye saatidir. -1 raporu kapatır.

#### /webpanel

**Kurucu veya giriş izni verilen yetkili** · Yönetim paneli bağlantısını veya yerel giriş kodunu gösterir.

`/webpanel`

Alanlar · `yerel`

Yedek erişim için /webpanel yerel:True ile tünelden yerel paneli aç. Tek kullanımlık kod iki dakika, işlem yapılmayan oturum 15 dakika geçerlidir. Kodu paylaşma.

#### /komutayar

**Sunucu sahibi** · Slash komutuna ek rol veya kanal sınırı koy. Kurucu muaftır.

`/komutayar komut:casino işlem:ayarla kanal:#oyun`

Alanlar · `komut* · işlem* · rol · kanal`

Komutun mevcut izinlerini daraltır. Rol ve kanal birlikte seçilirse ikisi de gerekir. Sıfırla ile kaldır.

#### /kurulum

**Sunucu sahibi** · Sunucu sahibi moderatör ve onaylı üye rollerini belirler.

`/kurulum moderatör:@Moderatör üye:@Deniz`

Alanlar · `moderatör* · üye*`

Rol sırasını yukarıdan aşağıya Bot > Moderatör > Kayıt yetkilisi > Üye > Kayıtsız olarak düzenle.

#### /ayarlar

**Sunucu sahibi** · Sunucu sahibi bot ayarlarını görüntüler veya değiştirir.

`/ayarlar kayıt_kanalı:#özel-log koruma:True`

Alanlar · `kayıt_kanalı · koruma · oda_girişi · kayıt_kapat`

Önce boş çalıştırarak ayarları gör. İşlem kayıtları için yalnızca yetkililerin okuyabildiği bir kanal seç.

#### /panel

- `/panel görünüm:Haftalık` ile etkinliği, `/panel görünüm:İşlem geçmişi` ile ayar değişikliklerini incele. `/panel denetim:True` izinleri ve log hedeflerini denetler.
- `/panel özet:Haftalık` pazartesi 09.00 TSİ itibarıyla kurucuya önceki yedi günün özetini gönderir. Günlük ve Kapalı seçenekleri de var. DM kapalıysa o gün tekrar denenmez.
- `/profil zemin:Dalgalar` ile arka plan seç. Başka bir üyenin profilinde bir kez teşekkür edebilirsin.
- `/casino oyun:poker` ile beş kart al. Değiştireceklerini tek seferde seç veya elini koru. 15 dakika hareketsizlikte bahis kaybedilir. Yarım kalan el için `/casino` kullan. Sınırlar menüsünde 1–168 saatlik mola başlatabilirsin. Başlayan mola kısaltılamaz.
- Web panelinin Log ve işlem kaydı sayfasında her log türünün satırından özel kanalı seçip Değiştir’e bas. Kayıtsız rolünü otomatik atama, Tercihler ve yedek sayfasındadır. Üye altındaki ek izinsiz rolleri Üyeler sayfasından verip alabilirsin.
- Geri dönüş noktası mevcut kanal adlarını, botun altındaki yönetilmeyen rol adlarını ve bu rollere ait mevcut kanal izinlerini kapsar. Her farkı ayrı onayla. Silinen nesneler ve kaldırılmış izin satırları yeniden oluşturulmaz.
- Etkinlik sayaçları v8 ile başlar. Mesaj sayısı kanal ve saat bazında, mesaj yazan üyelerin kimlikleri gün bazında tutulur. Sayaçlar mesaj metnini içermez. Yaklaşık 31 gün sonra temizlenir. Ses süresi odadan çıkıldığı güne yazılır. BC toplamı saatlik örneklenir.

**Sunucu sahibi** · Sunucu sahibi sistemleri ve ek özellikleri yönetir.

`/panel`

Alanlar · `denetim · özet · görünüm`

Kurucu denetim:True ile rol, izin ve log hedeflerini kontrol edebilir. Görünüm ile günlük, haftalık, aylık raporları, işlem geçmişini veya komut kullanımını aç.

### Kayıt kurulumu

#### /karşılama

**Sunucu sahibi** · Karşılama ve Veda Merkezi’ni aç veya katılım kanalını ayarla.

`/karşılama kanal:#giriş dm:True`

Alanlar · `kanal · mesaj · dm`

Kanal vermeden merkezi aç. Yazmadığın mesaj ve DM ayarı korunur. Mesaj ve kanal menüsünde Etkin seçimini kaldırarak kapat.

#### /kayıtkur

**Sunucu sahibi** · Kayıt sihirbazını açar veya seçilen kanal ve rolleri elle bağlar.

`/kayıtkur`

Alanlar · `başvuru · inceleme · sonuç · kurallar · yetkili · kayıtsız · karşılama`

Parametresiz aç ve listelenen kaynakları denetle. Yeni gelenlere Kayıtsız seçeneğini ayarla. **Kur / Onar** sonrasında kuralları yaz ve **Kayıt panelini yayımla** düğmesine bas.

Elle kurulum için önce `/kurulum` kullan. Ardından dört kanal ve iki rol seç. Karşılama metni isteğe bağlıdır. Kurulumdan sonra metni değiştirmek için yalnızca `karşılama` alanını yaz.

`/kayıtkur başvuru:#kayıt-talep inceleme:#kayıt-işlemleri sonuç:#kayıt-bildirim kurallar:#kurallar yetkili:@Kayıt Yetkilisi kayıtsız:@Kayıtsız`

#### /kayıtpaneli

**Sunucu sahibi** · Kurucu, kayıt panelini önizler veya kayıt kanalında yayımlar.

`/kayıtpaneli yayımla:True`

Alanlar · `yayımla`

Önce /kayıtpaneli ile önizle. Örneği yalnızca yayıma hazır olduğunda kullan. Kayıtsız hesabıyla /kayıt akışını dene.

### Uyarı ve kısıtlama

#### /uyar

**Moderatör veya kurucu** · Uyarıyı kaydeder ve üyeye özel mesaj göndermeyi dener.

`/uyar üye:@Deniz sebep:Tekrarlanan reklam`

Alanlar · `üye* · sebep*`

Sebep alanı sunucuda sık yazılanları önerir. Özel mesaj kapalı olabilir. Kurucu kademe tanımladıysa uyarı otomatik ceza getirebilir. Kaydı /sicil ile kontrol et.

#### /uyarısil

**Kurucu veya yönetici** · Kurucu veya yönetici bir uyarıyı geçmişi koruyarak iptal eder.

`/uyarısil işlem:42`

Alanlar · `işlem*`

Örnekteki sayıyı ilgili uyarının işlem numarasıyla değiştir. Üye kimliği kullanma.

#### /sustur

**Moderatör veya kurucu** · Üyeyi kısıtlar. Doğrulanmış tekrarlı içerik ihlalinde 7 gün seçilebilir.

`/sustur üye:@Deniz süre:2 saat sebep:Sohbette taşkınlık`

Alanlar · `üye* · süre* · sebep* · karantina`

Moderatör en fazla 1 gün, yönetici ve kurucu 7 gün verebilir. 30 dakika veya 2 saat gibi yaz, yalnızca sayı dakika sayılır. Üyeye bitiş zamanı özel mesajla gider. Devam eden işlemleri /cezalar ile kontrol et.

#### /susturmakaldır

**Moderatör veya kurucu** · Üyenin iletişim kısıtlamasını kaldırır.

`/susturmakaldır üye:@Deniz sebep:İtiraz kabul edildi`

Alanlar · `üye* · sebep*`

Erken kaldırma gerekçesini kayda geçir.

### Üyelik yaptırımları

#### /at

**Moderatör veya kurucu** · Üyeyi sunucudan çıkarır.

`/at üye:@Deniz sebep:Tekrarlanan kural ihlali`

Alanlar · `üye* · sebep*`

Üye geçerli bir davetle geri dönebilir. İşlemden önce hedefi doğrula.

#### /yasakla

**Moderatör veya kurucu** · Üyeyi süreli veya süresiz yasaklar. İstersen mesajlarını siler.

`/yasakla üye:@Deniz sebep:Israrlı spam süre:1 hafta`

Alanlar · `üye* · sebep* · mesajları_sil · süre`

süre yazarsan yasak 10 dakika ile 365 gün arasında kendiliğinden kalkar, boşsa kalıcıdır. Erken kaldırmak için /yasakkaldır kullan. mesajları_sil alanı son 1 saat, 1 gün veya 7 günün mesajlarını bütün kanallardan siler. Boş bırakırsan mesajlar kalır.

#### /yasakkaldır

**Kurucu veya yönetici** · Kurucu veya yönetici bir kullanıcının yasağını kaldırır.

`/yasakkaldır üye_kimliği:123456789012345678 sebep:İtiraz kabul edildi`

Alanlar · `üye_kimliği* · sebep*`

Gerçek kullanıcı kimliğini gir. Yasağın kalkması üyeyi kendiliğinden sunucuya geri getirmez.

### Moderasyon kayıtları

#### /logara

**Moderatör veya kurucu** · Erişebildiğin son 7 günlük kayıtları filtrele ve log kartlarını aç.

`/logara tür:Mesajlar`

Alanlar · `üye · yetkili · kanal · tür · işlem · metin · başlangıç · bitiş`

Son 7 günü tara. Tarihi GG.AA.YYYY biçiminde yaz. Metin araması için kalıcı önbellek açık olmalı.

#### /ismimkur

**Sunucu sahibi** · İsim Değiştirme rolünü oluştur veya mevcut rolü kullan. Rolü üyelere elle ver.

Alanlar · `sembol`

Kurucu `/ismimkur sembol:★` ile izinleri boş **İsim Değiştirme** rolünü oluşturur, aynı adlı rol varsa onu kullanır ve seçtiği üyelere elle verir. Bot için Rolleri Yönet ve Takma Adları Yönet izinleri gerekir. Bot rolü üyelerin üzerinde olmalıdır. Diğer üyelerin Discord üzerinden adını değiştirememesi için @everyone ve diğer üye rollerinde Takma Adı Değiştir iznini kapatın.

#### /ismim

**İsim Değiştirme rolü olan üye** · Kendi takma adını değiştir veya sıfırla. İsim Değiştirme rolü gerekir.

Yeni adını yaz veya profil adına dönmek için boş gönder. Bekleme süresi yoktur. Mevcut ön ek korunur. Sembol belirtilmediyse baştaki simgeler korunur. Sembol korunarak sıfırlandığında o anki profil adı takma ada kopyalanır. Değişiklikler üye logunda görünür.

#### /isimdeğiştir

**Moderatör veya kurucu** · Üyenin bu sunucudaki takma adını onayla değiştir.

`/isimdeğiştir üye:@Deniz isim:Deniz sebep:Üye talebi`

Alanlar · `üye* · isim* · sebep*`

Takma adı değiştirmeden önce hedefi doğrula. Botun Takma Adları Yönet izni gerekir.

#### /yetkili

**Moderatör veya kurucu** · Bekleyen işleri gösterir, üstlenmeni ve bitirmeni sağlar.

`/yetkili`

Bildirim, destek talebi, itiraz ve başvurular en acili üstte sıralanır. İşi seç, üstlen, sonuçlandır veya devret. İzin girersen üstündeki işler sıraya döner. Moderatör başvuruları görmez ve başkasının işini alamaz. Web panelinde aynı liste İş kuyruğu sayfasındadır.

#### /sicil

**Moderatör veya kurucu** · Üyenin, ayrılan birinin veya sunucunun son sekiz işlemini gösterir.

`/sicil üye:@Deniz tür:Uyarı`

Alanlar · `üye · vaka · karar · üye_kimliği · tür`

Kartın altındaki menüyle türü, oklarla sayfayı değiştir. Düğmelerle üyeyi uyar, sustur veya not ekle. Boş çalıştırırsan sunucunun son işlemleri gelir. Ayrılmış biri için üye_kimliği alanına Discord kimliğini yaz. İçerik incelemesinde vaka ve karar alanlarını birlikte seç. İptal edilen kayıtlar tekrara sayılmaz.

#### /notekle

**Moderatör veya kurucu** · Üyenin siciline sadece yetkililerin görebileceği bir not ekler.

`/notekle üye:@Deniz not:İtiraz incelendi`

Alanlar · `üye* · not*`

Yalnızca gerekli bilgileri kaydet. Özel yazışmaları veya kişisel verileri ekleme.

#### /cezalar

**Moderatör veya kurucu** · Devam eden son 20 cezayı gösterir. Kurucu uyarı kademelerini de ayarlar.

`/cezalar`

Alanlar · `uyarı · süre · ceza · geçerlilik`

Listede sebep, yetkili ve bitiş zamanı yazar. Kurucu uyarı:3 süre:1 saat ile susturma, uyarı:5 ceza:yasakla ile yasaklama kademesi tanımlar, süre:0 kademeyi kaldırır. geçerlilik:30 uyarıları 30 gün sonra saymaz. Tek bir üyenin geçmişi için /sicil kullan.

#### /uyarılarım

**Üye** · Aldığın uyarıları gösterir, itiraz etmeni kolaylaştırır.

`/uyarılarım`

Listeyi yalnızca sen görürsün. Haksız bulduğun uyarıyı menüden seçersen itiraz talebi açılır. Menü, destek paneli kurulu ve Ceza itirazı konusu açıksa görünür.

### Kanal yönetimi

#### /kilitle

**Sunucu sahibi** · Bu kanalda herkes rolünün mesaj gönderme iznini kapatır.

`/kilitle süre:30 dakika sebep:Duyuru hazırlığı`

Alanlar · `süre · sebep`

Hedef kanalda çalıştır. Süre yazarsan kanal kendiliğinden açılır, sebep kanalda görünür. Özel rol izinleri olanlar hâlâ yazabilir.

#### /kilitaç

**Sunucu sahibi** · Botun değiştirdiği mesaj iznini eski durumuna döndürür.

`/kilitaç`

Kilitlediğin kanalda çalıştır. Ardından normal bir üyeyle yazma iznini kontrol et.

#### /yavaşmod

**Sunucu sahibi** · Metin, ses veya sahne kanalındaki mesajların gönderim aralığını ayarlar.

`/yavaşmod saniye:10 süre:1 saat`

Alanlar · `saniye* · süre`

Örnekte üyeler bir saat boyunca iki mesaj arasında 10 saniye bekler, sonra önceki ayar döner. Süre yazmazsan ayar kalıcıdır. Kapatmak için 0 gir.

#### /temizle

Uzun silmelerde Durumu yenile ile canlı takibi uzat. /temizle ile devam eden işi veya bot yeniden başlatılana kadar son işlem özetini görebilirsin.

**Sunucu sahibi** · Metin, ses veya sahne kanalındaki mesajları önizle ve iki onayla temizle.

`/temizle` · `/temizle kapsam:Son 1 hafta` · `/temizle adet:25` · `/temizle üye:@Deniz tür:Bağlantı`

Alanlar · `kapsam · adet · üye · tür · içeren · yer`

**Kapsam** · Son 5 veya 10 mesaj, yarım saat, 1 saat, 1 gün, 1 hafta, 14 gün, 1, 3, 6 veya 12 ay ya da tüm geçmiş. Ay hesabı Türkiye saatinde aynı güne, o gün yoksa ay sonuna gider. Özel adet 1–50 olabilir. Kapsam ve adet birlikte kullanılamaz.

**Filtre** · `üye` yalnızca o kişinin mesajlarını seçer. Sunucudan ayrılan biri için Discord kimliğini yapıştır. `tür` bağlantı, görsel veya dosya, Discord daveti, bot mesajı ya da etiket olabilir. `içeren` yazdığın kelimeyi veya ifadeyi arar, büyük ve küçük harfi ayırmaz. Kelimenin parçası da eşleşir. Birden çok filtre seçersen hepsine uyan mesajlar silinir.

Filtre varken adet eşleşenleri sayar. `üye:@Deniz adet:10` o kişinin son 10 mesajını bulana kadar geçmişe gider. Kapsam seçmezsen menü açılır. Önizleme en eski ve en yeni eşleşmeyi, en çok üç örnek mesajı gösterir. Bot mesajı dışındaki türler ve `içeren` için mesaj içeriği erişimi gerekir.

**Tüm kanallar** · `üye` ile birlikte `yer:Tüm kanallar` seçersen o kişinin mesajları bütün metin, ses ve sahne kanallarında ve açık konularda aranır. Kapsam seçmezsen son 14 güne bakılır. Önizleme kanal başına sayıyı ve botun izni olmadığı için atlanan kanalları gösterir. Arşivlenmiş konular ve özel not kanalı taranmaz. Bu sürerken sunucuda başka temizlik başlatılamaz.

**Sağ tık menüsü** · Üyeye sağ tıkla, telefonda basılı tut, Uygulamalar → Mesajlarını temizle seç. Bu kanal dersen kapsam menüsü açılır, Tüm kanallar dersen son 14 güne bakılır. Mesaja sağ tıklayıp Buradan sonrasını temizle seçersen o mesaj ve sonrası sayılır. İkisi de iki onay ister ve yalnızca kurucuya açıktır.

Önizlemede kanalı ve aday sayısını kontrol et. Filtresiz temizlikte son 5 seçilirse beş ileti incelenir. Sabitlenenlerin yerine daha eski iletiler alınmaz. Kapsam seçildikten sonra gelen mesajlar korunur. Her onay için 90 saniyen var. Silme kalıcıdır.

Önizleme toplu ve tekli silme sayılarını tahmin eder. İki haftalık sınıra yakın ve daha eski iletiler tek tek silinir. Sabitleme olayları gecikebileceğinden işlem sırasında mesaj sabitleme. Sonuç kartında tarama, onay ve silme süreleri ayrıdır. Aynı kanalda tekrar /temizle yazarak durumu aç. Durdur düğmesi devam eden isteğin ardından işlemi keser. Önceki silmeleri geri almaz.

### Koruma ve acil durum

#### /baskın

**Sunucu sahibi** · Toplu giriş eşiğini, acil durumu ve yeni hesap susturmasını ayarla.

`/baskın eşik:10 saniye:30 acil:False`

Alanlar · `eşik* · saniye · acil · sustur`

Önce sustur:0 ile dene. sustur:60 eşik aşıldığında ve sonraki 10 dakikada katılan, 7 günden yeni hesapları bir saat susturur. Acil durumdan çıkmak için /acildurum etkin:False kullan.

#### /filtre

**Sunucu sahibi** · Sohbet ve yetişkin içerik filtrelerini ayarlar. NSFW denetimi bağımsızdır.

`/filtre büyükharf:80 emoji:8 bağlantı:True`

Alanlar · `büyükharf · emoji · bağlantı · muaf · nsfw · alanlar`

Yalnız yetişkin ve yasadışı siteler için özel moderasyon kanalını bağla ve Kaldır seç. Genel bağlantı engelini kapalı tut. Görsel ve video taranmaz. Belirtilmeyen ayarlar korunur.

#### /güvenlik

**Sunucu sahibi** · Bir yetkilinin 60 saniyedeki aynı tür işlem sayısı için uyarı sınırı belirler.

`/güvenlik tür:kanal limit:3`

Alanlar · `tür* · limit*`

Botun denetim kaydını okuyabilmesi gerekir. 0 seçilen türün uyarısını kapatır. /korumaayar yetki_al açıksa kanal, rol, atma ve yasaklama için sınır yine 3 olur.

#### /korumaayar

**Sunucu sahibi** · Sohbet sınırlarını, yetkili korumasını ve otomatik acil durumu ayarlar.

`/korumaayar etiket:5 hız:6 tekrar:3 acil:False`

Alanlar · `etiket · hız · tekrar · acil · muaf · yetki_al · muaf_kaldır`

Yalnızca yazdığın ayar değişir. Muaf rolü silmek için muaf_kaldır:True gönder. yetki_al:True yaparsan 60 saniyede üç silme, atma veya yasaklama yapan yetkilinin rolleri alınır ve sana karar düğmeleri gelir. Botun rolü yetkili rollerinin üstünde olmalı. Sınırları /güvenlik ile değiştir.

#### /acildurum

**Sunucu sahibi** · Bot üzerinden yeni üye onayını ve moderatör işlemlerini durdurur veya açar.

`/acildurum etkin:True`

Alanlar · `etkin*`

Yeni başvurular ve özel oda açılışları da etkilenir. Durum düzelince /acildurum etkin:False kullan.

### Seviye ve kart

#### /puanbilgi

**Üye** · XP kazanma ve seviye kurallarını gösterir.

`/puanbilgi`

Özgün mesajlarda 45 saniyelik aralığı gözet. Seste en az iki aktif, sağırlaştırılmamış katılımcı gerekir.

#### /seviye

**Üye** · Seviyeni, XP ilerlemeni ve sunucu sıranı gösterir.

`/seviye üye:@Deniz karşılaştır:@Ada`

Alanlar · `üye · karşılaştır`

Kendi kartını görmek için üye seçmeden çalıştır. karşılaştır ile iki üyenin seviye, XP, mesaj ve sesini yan yana gör.

#### /vakit

**Üye** · Seste ve yazıda geçirdiğin vakti ve basamaklarını gösterir.

`/vakit üye:@Deniz`

Alanlar · `üye`

Bugün, bu hafta ve toplam değerleri gösterir. Kurucu vakit programını açtıysa sıradaki basamağı da görürsün.

#### /kart

**Üye** · Seviye kartının temasını, renklerini, çerçevesini ve unvanını seçer.

`/kart tema:orman çerçeve:neon xp:#FFD580 çubuk:#99FFCC`

Alanlar · `tema* · hareketli · unvan · xp · çubuk · sıra · çerçeve`

Tema değişince özel renklerin korunur. Tema rengine dönmek için o renge - yaz. Kutup, lav ve galaksi için önce /satınal kullan. Takviye teması sunucuya takviye yapanlara açıktır. Profil kartını /kullanıcıbilgi ile gör.

### Sıralamalar

#### /grafik

**Üye** · Son 7 veya 30 günün XP, mesaj veya ses grafiğini gösterir.

`/grafik gün:7 ölçüt:XP`

Alanlar · `gün · ölçüt · sunucu · üye`

Son 7 veya 30 gün için kendini, üye ile başka birini ya da sunucu toplamını incele. Bugün henüz tamamlanmadı.

#### /sıralama

**Üye** · Dönemin ilk 10’unu ve kendi sıranı gösterir.

`/sıralama dönem:Hafta ölçüt:Ses süresi tarih:2026-12-18`

Alanlar · `dönem · ölçüt · tarih`

Haftalık XP varsayılandır. Kart ilk 10 kişiyi gösterir, listede değilsen sıran ve puanın altta yazar. Düğmelerle XP, mesaj, ses ve aktif gün arasında geç. ölçüt:Hepsinin liderleri her türün birincisini avatarıyla tek görselde gösterir. Tarihi YYYY-AA-GG biçiminde, istediğin dönem içinden seç.

#### /istatistik

**Üye** · Ses ve mesaj liderlerini, kanal sürelerini veya bir üyenin ayrıntılarını gösterir.

`/istatistik üye:@Deniz dönem:Ay`

Alanlar · `üye · dönem`

Üye seçmezsen sunucu liderleri gelir. Üye seçince hangi kanalda ne kadar kaldığını, mikrofon, kulaklık, yayın ve kamera sürelerini görürsün. Göremediğin kanallar listelenmez. Mesajların tamamı sayılır, XP kuralları uygulanmaz.

#### /yılözeti

**Üye** · Dört kartta kendi yılını keşfet. Sadece sana görünür.

`/yılözeti yıl:2026`

Alanlar · `yıl`

Başka bir yıl için dört basamaklı yıl gir.

### Puan ve ödül ayarları

#### /xpayar

**Sunucu sahibi** · Mesaj XP’sini, muaf rolü, seviye duyurusunu ve puan kanallarını ayarlar.

`/xpayar puan:10 muaf:@Muaf kanal:#seviye mesaj:Tebrikler {üye}, seviye {seviye}!`

Alanlar · `puan · muaf · kanal · mesaj · kaldır · puan_kanalı · puan_açık`

Yalnızca yazdığın ayar değişir, önceki XP korunur. kaldır:muaf veya kaldır:kanal o ayarı siler. Bir kanalda puanı kapatmak için puan_kanalı seçip puan_açık:False yaz. Boş gönderirsen güncel ayarları görürsün.

#### /seviyeödül

**Sunucu sahibi** · Seviye, mesaj, ses, boost veya sezon için kozmetik rol tanımlar. 0 kaldırır.

`/seviyeödül rol:@Deneyimli ölçüt:seviye eşik:10`

Alanlar · `rol* · ölçüt* · eşik*`

Sezon için geçen ayın sırasını (1–3), boost için 1 seç. Kaldırmak için 0 gir.

### Rol seçimi

#### /otorol

**Sunucu sahibi** · Yeni üyelere kozmetik rol ver. Rol vermeden kapat.

`/otorol rol:@Yeni`

Alanlar · `rol`

Yalnızca Üye altında yetkisiz bir rol seç. Rol vermeden kapat.

#### /rolbilgi

**Üye** · Rolün rengini, kimliğini, üye sayısını ve yetkilerini gösterir.

`/rolbilgi rol:@Mavi`

Alanlar · `rol*`

Üyelere açmadan önce rolün yönetim izni taşımadığını kontrol et.

#### /roltanımla

**Sunucu sahibi** · Kurucu, seçilebilir rolleri düzenler veya rol panelini yayınlar.

`/roltanımla rol:@Valorant etkin:True`

Alanlar · `rol · etkin · panel`

Listeden kaldırmak için etkin:False kullan. Paneli göndermek için yalnızca `/roltanımla panel:True` yaz.

#### /renk

**Onaylı üye** · İsim rengini seç, değiştir veya varsayılana dön.

`/renk`

24 seçenekten birini seç. Varsayılan ile renk tercihini kaldır. Seçtiğin renk rol renklerinden önce gelir. Varsayılan seçiliyken rolünün rengi görünür. Sunucu sahibi renk seçimini yetkililere, takviye yapanlara veya belirli bir seviyeye ayırabilir.

#### /rol

**Onaylı üye** · İzin verilen oyun veya topluluk rolünü alır ya da bırakır.

`/rol rol:@Valorant`

Alanlar · `rol*`

Aynı rolü tekrar seçerek bırakabilirsin.

#### /takviye

**Üye** · Nitro takviyesi ayrıcalıklarını gör ve kişisel rolünü kur.

`/takviye`

Kademeni, sunucunun takviye düzeyini ve ayrıcalıkları gösterir. Takviyen varsa **Kişisel rol oluştur** ile adını ve rengini seç. Kurucunun takviye programını açmış olması gerekir.

### Rol dağıtımı ve tag

#### /rolyönet

**Sunucu sahibi** · Kurucu kozmetik rol verir veya kaldırır. Toplu işlemler en fazla 50 üye.

`/rolyönet rol:@Mavi işlem:ver üye:@Deniz süre:1 hafta`

Alanlar · `rol* · işlem* · üye · süre · adet`

Süre yazarsan rol bitişte geri alınır, en fazla 30 gün. Tek kişide dene. Toplu dağıtımda onaydan önce rolü ve kişi sayısını doğrula.

#### /tag

**Sunucu sahibi** · Kullanıcı adında belirli metin olanlara kozmetik rol verir. Boş göndererek kapat.

`/tag metin:HB rol:@HB`

Alanlar · `metin · rol`

Kullanıcı adındaki metin eşleşir. Discord sunucu etiketi bu ayardan bağımsızdır.

#### /taglılar

**Üye** · Tag kullanan üyeleri sayfa halinde listeler.

`/taglılar sayfa:1`

Alanlar · `sayfa`

Diğer üyeler için sayfa numarasını artır.

### Ses odaları

#### /sesyönet

**Moderatör veya kurucu** · Üyeyi veya bir kanaldaki herkesi taşı, bağlantısını kes.

`/sesyönet işlem:taşı sebep:Üye talebi üye:@Deniz kanal:Oyun`

Alanlar · `işlem* · sebep* · üye · kanal · kaynak`

Bir kanaldaki herkesi taşımak için işlem:herkesi taşı seç, kaynak boşsa bulunduğun kanal kullanılır. İşlem yapamayacağın veya hedefe giremeyen üyeler yerinde kalır. Bütün işlemler onay ister.

#### /odakur

**Sunucu sahibi** · Özel oda oluşturma kanalını seçilen kategoriye kurar.

`/odakur kategori:Oyun Odaları`

Alanlar · `kategori*`

Kurulan giriş kanalına katılarak özel odanı oluştur.

#### /odapaneli

**Oda sahibi** · Özel odanın adını, kişi sınırını, davetlerini ve sahibini yönetir.

`/odapaneli`

Adı, kişi sınırını, davetleri ve oda sahibini buradan değiştir. Oda adı, kişi sınırı, erişim ve davetli arkadaşların sonraki odanda da kullanılır. Bir arkadaşı listeden çıkarmak için Çıkar ve daveti kaldır menüsünü seç. Davet kilidi mevcut erişimleri kaldırmaz.

### Üye sayacı

#### /sayaç

**Sunucu sahibi** · Otomatik adlandırılacak ses kanalını seç. Kaldır ile güncellemeyi durdur.

`/sayaç kanal:Aktif Üye tür:aktif-toplam`

Alanlar · `kanal* · tür* · rol`

Mevcut ses kanalını seç. Örneğin 🟢 Aktif Üye: 12 görünür. Sayı çevrimiçi, boşta ve meşgul kişileri kapsar. Tüm botlar üyelerle aynı kurallara göre sayılır. Güncelleme yaklaşık 5 dakikada bir yapılır. Diğer türlerde yaklaşık 10 dakika bekle. Rol sayacı için rolü de seç. Otomatik adlandırmayı durdurmak için aynı kanalda kaldır seç.

### Davetler

#### /davetayar

**Sunucu sahibi** · Davet takibini, hedefini ve üyeye ek bonusu düzenler.

`/davetayar etkin:True hedef:5 ödül:@Davetçi`

Alanlar · `etkin* · hedef · üye · bonus · ödül · ödül_kaldır`

Ödül rolü için sıfırdan büyük hedef gir. Davet takibi için botun sunucuyu yönetme iznini ve üye olaylarına erişimini kontrol et. Yazmadığın hedef ve ödül korunur.

#### /davetler

**Üye** · Davet tahminlerini, ayrılanları, hedefi ve sıralamayı gösterir.

`/davetler`

Alanlar · `üye · sayfa`

Eşleşmeler tahminidir. Başka bir üyeyi sorgulamak yetkili erişimi gerektirir.

### Doğum günleri

#### /doğumgünü

**Üye** · Bugün doğum günü olanları listeler veya gün ve ayını kaydeder.

`/doğumgünü gün:14 ay:5`

Alanlar · `gün · ay`

14 Mayıs için yıl gerekmez. Sadece listeyi görmek için boş çalıştır. Kartındaki Tarihimi sil düğmesi kaydı kaldırır.

#### /kutlama

**Sunucu sahibi** · Kutlama kanalı ve geçici rol ayarlar. Kanal vermeden kapat.

`/kutlama kanal:#kutlama rol:@Bugün mesaj:İyi ki doğdun {üye}!`

Alanlar · `kanal · rol · mesaj`

Geçici rolü botun rolünün altında tut. Kanal seçince yazmadığın rol ve mesaj korunur. Boş çalıştırmak kutlamayı kapatır. 29 Şubat doğumlular artık olmayan yılda 28 Şubat’ta kutlanır.

#### /takvim

**Üye** · Yaklaşan 15 doğum gününü gösterir.

`/takvim`

Bugünkü liste için /doğumgünü kullan.

### Çekiliş

#### /çekiliş

**Moderatör veya kurucu** · Ödül, süre ve isteğe bağlı katılım şartlarıyla çekiliş açar.

`/çekiliş ödül:Oyun kodu süre:yarın 20:00 kazanan:2 gün:7`

Alanlar · `ödül* · süre* · kazanan · limit · rol · xp · tag · gün · mesaj · ses`

Süreye 3 gün veya cuma 21:30 da yazabilirsin. tag, gün, mesaj ve ses katılım şartı ekler. Örnekte en az 7 günlük üyeler katılır. limit:0 katılımcı sınırını kaldırır.

#### /çekilişyönet

**Moderatör veya kurucu** · Çekilişleri listeler, düzenler, bitirir veya katılımcıları gösterir.

`/çekilişyönet işlem:katılanlar kimlik:123456789012345678`

Alanlar · `işlem* · kimlik · sayfa · süre · ödül · xp · şart · kaldır · tag · gün · mesaj · ses`

Kimliği bulmak için işlem:liste seç. işlem:düzenle ile tag, gün, mesaj ve ses şartı eklenir. Yazmadığın şart korunur, sayıda 0 ve tagda - kaldırır. Yeniden seçim aynı kanalda 7 gün içinde yapılır. Önceki kazananlar dışarıda kalır.

### Destek kurulumu

#### /destekkur

**Sunucu sahibi** · Bu kanala destek paneli kurar. Süre bitiminde talep kanalı silinir.

`/destekkur saat:48 kategoriler:Teknik destek,Öneri`

Alanlar · `saat · kategoriler · mesaj`

Paneli hedef metin kanalında kur. 1–20 kategoriyi virgülle ayır. Varsayılan süre 48 saattir. Süre dolunca mesajlar da silinir.

#### /destekayar

**Sunucu sahibi** · Yetkili üstlenme süresi ve talep yönetim seçeneklerini düzenler.

`/destekayar dakika:15 kategori:Teknik destek rol:@Teknik`

Alanlar · `dakika · işlem · etkin · kategori · rol`

Dakika üstlenme süresidir. 0 süre sınırını kaldırır. Kanal ömrü için /destekkur kullan. Kategoriye ek yetkili için paneldeki adı aynen yaz, rolü Üye rolünün üstüne taşı.

### Destek talepleri

#### /destek

**Üye** · Özel destek talebi açar veya son kapanan talebini puanlar.

`/destek konu:Teknik destek`

Alanlar · `konu · yeniden · puan`

Paneldeki kategori adını kullan. Açık talebin varsa önce o kanala dön. puan:5 son kapanan talebini puanlar. Her talep bir kez puanlanır.

#### /talep

**Talep sahibi veya yetkili** · Bu destek kanalını yönetir. Kapatma kanalı siler.

`/talep işlem:kapat`

Alanlar · `işlem* · üye · kategori · not_metni`

Üstlen, Öncelik ve 1 gün uzat düğmeleri talebin ilk mesajında da bulunur. Kapatmayı onaylarsan kanal ve mesajları silinir. Destek logu ayarlıysa dökümü yetkili loguna eklenir ve üyeye özel mesajla puan düğmeleri gider. Talep sahibi kapatabilir. Diğer işlemler yetkililere ayrılmıştır.

#### /destekraporu

**Moderatör veya kurucu** · Son 30 günün taleplerini, ilk yanıt süresini ve ortalama puanı gösterir.

`/destekraporu`

Ortalama ilk yanıt süresini, puanı ve kapanan talep sayısını birlikte değerlendir.

### Basri Coin

#### /görev

**Üye** · Günün üç görevini, haftalık sandığı ve rozetlerini gösterir.

`/görev`

Her gün mesaj, ses, ekip, etkinlik ve Basri Coin görevlerinden üçü gelir. Ödülünü almak için aynı gün /görev yaz. Üçünü de bitirince ek ödül var. Haftalık sandık için beş görev veya galibiyet ve üç günlük ödül topla.

#### /bakiye

**Üye** · Basri Coin bakiyeni ve oyun istatistiğini gösterir. Gerçek para değeri yoktur.

`/bakiye`

Yatır ve Çek ile bankanı yönet. Hesap hareketleri son 10 işlemi gösterir. Bildirimler ile günlük ödül ve transfer özel mesajlarını aç veya kapat.

#### /günlük

**Üye** · Her 24 saatte bir 50 Basri Coin al.

`/günlük`

Son ödülünden 24 saat sonra tekrar alabilirsin. Kalan süreyi saat, dakika ve saniye olarak görmek için /günlük yaz.

#### /çalış

**Üye** · Saatte bir çalış, mesleğine göre Basri Coin kazan.

`/çalış meslek:Balıkçı`

Alanlar · `meslek`

Mesleğin hatırlanır. Ortalama kazanç hepsinde 15 Basri Coin, oynaklık farklıdır. Günlük ödülden ayrıdır. Kalan süreyi görmek için /çalış yaz.

#### /transfer

**Üye** · Sunucudaki başka bir üyeye Basri Coin gönderir.

`/transfer üye:@Deniz miktar:25 not:Teşekkürler`

Alanlar · `üye* · miktar* · not`

Alıcıya notunla birlikte özel mesaj gider. Göndermeden önce alıcıyı ve miktarı doğrula.

#### /zenginler

**Üye** · En zengin on üyeyi veya haftanın ve ayın en çok kazananlarını gösterir.

`/zenginler`

Alanlar · `dönem`

Toplam varlık bankayı da içerir. dönem ile son 7 veya 30 günün brüt kazancını gör. Kendi bakiyen için /bakiye kullan.

### Tema mağazası

#### /market

**Üye** · Kart temalarını, unvanları, sunucuya özel ürünleri ve günün indirimini gösterir.

`/market`

Hazır temaların yanında sunucuya özel roller, renkler ve unvanlar bulunur. Menüden seçip al. Kurucu ürünleri web panelindeki Sunucu sistemleri sayfasından ekler.

#### /satınal

**Üye** · Marketten kendine ürün al veya bir üyeye hediye et.

`/satınal tema:kutup`

Alanlar · `tema* · alıcı`

Ürün adını yazarken önerilerden seç. Tema ve unvanı alıcı ile hediye edebilirsin. Süreli rolü tekrar alırsan süresi uzar. Temayı /envanter ile etkinleştir.

#### /envanter

**Üye** · Temalarını ve unvanlarını, son on bakiye işlemini görüntüler.

`/envanter`

Tema ve sandık unvanını menüden seç. Son on hareketini incele.

### Casino

#### /casino

**Üye** · Yedi masadan birini seç veya bir üyeyle düello yap. Sınırlarını da ayarla.

Alanlar · `oyun · bahis · tahmin · rakip`

`/casino bahis:20` ile masa seç. Bahis 1–100.000 Basri Coin, varsayılan 5. Ödemeler bahsi içerir. Gerçek paraya çevrilemez.

- **Düello** · `/casino rakip:@Deniz bahis:50` bir üyeyi zar atmaya çağırır. İki bahis de ayrılır, toplamı yüksek olan ikisini alır. Teklif 5 dakikada kabul edilmezse bahis geri gelir. İki tarafın mola, bahis ve kayıp sınırları geçerlidir.
- **Zar** · `/casino oyun:zar tahmin:tek bahis:20` görünen üç yüzün toplamına oynar. Doğru tahmin 2×.
- **Yazı tura** · Sayılı yüz yazı, ay yıldız tura. Doğru tahmin 2×.
- **Blackjack** · Kart al veya dur. As 1 veya 11 sayılır. Masa 17’de durur. Kazanç 2×, eşitlikte iade. İlk iki kartta 21 oyunu bitirir. /casino ile devam et. 15 dakika hamle yapmazsan bahis kaybolur.
- **Rulet** · Kırmızı, siyah veya 18 sayılık aralık 2×, düzine 3×, yeşil veya belirli bir sayı 36× öder. Sıfır hiçbir aralığa girmez.
- **Poker** · Beş kart gelir, bir kez kart değiştirebilirsin. Çift 1×, sıralı renk 50× öder. Yarım kalan ele /casino ile dön.
- **Slot** · Üç aynı simge 10× öder, iki aynı simge bahsi geri verir.
- **Çark** · Bir dilimde durur ve en fazla 4× öder.

## Kurucu için kaynak takibi

Web panelinde Sunucu durumu ekranındaki zaman çubuğunu sürükleyerek son 24 saatin CPU, RAM ve disk ortalamalarını incele. Grafikte boşluk varsa ölçüm alınmamıştır. Disk tahmini için en az 49 saatlik ölçüm noktası gerekir. Komut süresi bölümünde son 100 başarılı çalıştırmadan medyan süresi en yüksek beş komutu görebilirsin. Animasyon süreleri de hesaba katılır.

## v10.0.0 kurucu paneli

Otomasyonlar sayfasında hesap yaşı, ses odası doluluğu, ilk yanıt süresi, kanal veya rol silme ve yasaklama için birer kural kurabilirsin. Başlangıçta tüm kurallar kapalıdır. Örneğin ilk yanıt eşiğini 30 dakika seçip 29 ve 30 ile dene. Deneme bildirim göndermez. Kurucu mesajı veya özel moderasyon logunu seçip etkinleştir. Bekleme süresi aynı konuya ait tekrarları sınırlar. Son yedi gündeki en yeni 20 çalışmayı panelde inceleyebilirsin.

Silme ve yasaklama kuralları Koruma açıkken aynı yetkilinin son 60 saniyedeki işlemlerini sayar. Acil durum seçeneği yalnızca bu iki kuralda kullanılabilir. Durumu /acildurum ile kontrol et.

Log kayıtlarında son yedi günün en yeni 200 işlemini süz. İnceleme notunu temizlemek için boş kaydet. Notlarım bölümünde tarihsiz, planlı ve tamamlanan notları ayrı listeleyebilirsin. Geçmiş üzerinden önceki metni taslağa alıp kontrol ettikten sonra kaydet. Tarih ve tekrar ayarları güncel kalır. Yedek alırken not anahtarını ayrıca koru.

## Metin komutları

Kurucu olarak `/webpanel` ile giriş yap. **Komut yönetimi** sayfasında Etkin kutusunu işaretle, örneğin #bot-komut kanalını seç ve kaydet. Mesaj içeriği erişimi gerekir. Metin komutları ilk kurulumda kapalıdır. Discord'un komut bazlı entegrasyon ayarları metin mesajlarına uygulanmaz. Erişimi botun komut kuralları ve izin verilen kanallarla sınırla.

- `!` yardım menüsünü açar. `!yardım casino` ilgili örneği getirir. `!.yardim casino` da kullanılabilir.
- `!sıralama` (`!top`), `!seviye` ve `!zenginler` sonucu doğrudan kanala yazar. Kartı herkes görür ve silinmez. Ölçüt düğmelerini yalnızca komutu yazan kullanır, 5 dakika basılmazsa düğmeler kalkar. Aynı komutların slash hâli kişisel açılır.
- `!ping` kanalda gecikmeyi gösterir. Diğer komutlar için çıkan düğmeyi yalnızca mesajı yazan kişi kullanabilir. Komutun kendisi ve açma kartı kanalda görünür.
- `!bilgi @üye` ve `!seviye @üye` üye etiketi alır. Diğer seçenekler için slash komutlarını kullan. Geçerli kısayolların tamamı `/yardım` → **Kısayollar** düğmesindedir.
- Varsayılan bekleme süresi kişi başına 3 saniye, açma kartının ömrü 60 saniyedir. Kişisel ekranların kendi süreleri korunur. İsteğe bağlı komut silme için Mesajları Yönet izni gerekir. Ekli mesajlar silinmez.
- Kullanım sayaçları bot yeniden başladığında sıfırlanır. Yönetim, para transferi ve moderasyon işlemleri yalnızca slash komutlarıyla yapılır.
