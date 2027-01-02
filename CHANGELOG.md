# Sürüm geçmişi

## 15.4.3

- **Üye etiketi** · `{üye}` artık veda, katılım DM'si, onay DM'si ve tanıtım metninde de üyeyi etiketler. Vedada yanına adını da yazar, Discord etiketi gösteremezse kimin ayrıldığı yine okunur. Ayrılan üyeye bildirim gitmez.

## 15.4.2

- **Karşılama ve veda kartı** · İsimdeki veya sunucu adındaki `∮` gibi işaretlerin kartta boş kutu olarak çıkması düzeltildi. Kartın çizemediği emojiler kutu bırakmadan atlanır.

## 15.4.1

- **Renk seçme koşulu** · Koşul ilk kez uygulanırken botun üstündeki Kurucu rolüne dokunulup 50013 hatası alınması düzeltildi.

## 15.4.0

- **Kimler renk seçebilir?** · `/renk` yetkililere, takviye yapanlara veya belirli bir seviyeye ayrılabilir. Koşulu karşılamayan üyenin seçtiği renk kalkar, isminde rolünün rengi görünür. Kayıt formu renk sormaz.
- **Yetkilinin rengi** · Koşul açıkken yetkilinin seçtiği renk de görünür. Yetkili renkleri bunun için yetkisiz ayrı rollere taşınır, izinler ve yetki sırası değişmez.
- **Renk rolü sırası** · Aynı sırayı paylaşan roller varken yeni seçilen rengin altta kalıp görünmemesi düzeltildi.

## 15.3.2

- **Rol sırası** · Discord'da aynı sırada duran roller varken sıralamanın reddedilmesi düzeltildi. Bot hiçbir rolü kendi sırasına veya üstüne taşımaz.
- **Hata kodu** · Discord, Sunucu sistemleri sayfasındaki bir işlemi reddederse panel hata kodunu da gösterir.

## 15.3.1

- **Sunucu sistemleri düzeni** · Rol ve renk bölümleri iki sütuna dağıldı, geniş ekranda sol taraf boş kalmıyor.
- **Tema uyarısı** · Seçtiğin tema zaten uygulanmışsa panel bunu söyler. Henüz statü rolün yoksa nereden oluşturacağını gösterir.

## 15.3.0

- **Otomatik renklendir** · Panel, renksiz yetkili, statü ve kendi rollerin için renk önerir. Listeyi onaylayınca hepsi birlikte boyanır, işlem geçmişinden geri alınır. İstersen sonradan açtığın renksiz roller de boyanır.
- **Yedi seviye kademesi** · Demir, Bronz, Gümüş, Altın, Platin, Zümrüt ve Elmas. Boş bırakılan kademe kullanılmaz. Seviye renklerini önceden açtıysan eski dört kademen aynen çalışır.

## 15.2.0

- **Üye kartı** · Kurucu bir üyenin ismini, yaşını, cinsiyetini, doğum gününü, oyunlarını ve rengini panelden veya `/üyekartı` ile elle yazar. Üye kayıtsızsa kart kaydedilince üyeliği de açılır, sunucudan çıkıp girmesi veya form doldurması gerekmez.
- **Kartı boş süzgeci** · Paneldeki üye listesi, yaşı ve cinsiyeti yazılmamış üyeleri ayrı gösterir.
- **Komut kanalı** · Panelin açtığı komutlar kanalı metin komutlarına kendiliğinden eklenir. Metin komutları hiç ayarlanmadıysa `!.` ve `.` ile açılır. `/yardım` bu kanalı ve geçerli ön ekleri en üstte gösterir.
- **Yeni metin komutları** · `vakit` ve `takviye` artık ön ekle de yazılır.
- **Saklanan bilgiler değişti** · Yaş, cinsiyet ve oyunlar yalnızca toplu rapora girmez, sunucu sahibi bunları üyenin kartında da görür. Başvuru formu ve `/profil` bunu söyler.

## 15.1.1

- **Rulet masası** · Sitede renk, sıra, düzine veya başka bir grup seçince kazandıran bütün sayılar masada ışıklanır.

## 15.1.0

- **Seviye ve vakit kanalları** · Panel, seviye, vakit ve komut kanallarını seçtiğin kategoride açar ve duyuruları bağlar. Kategori seçmezsen yenisini oluşturur. Kanalları yalnızca onaylı üyeler görür. Önceden bağlı kanallar korunur, istersen aynı kategoriye taşınır.

## 15.0.0

- **Takviye programı** · Nitro takviyesi yapan üye süresine göre dört kademeden birini taşır, ek XP ve aylık Basri Coin alır. `/takviye` ile kendi adını ve rengini taşıyan kişisel bir rol kurar. Profil ve seviye kartı pembe çerçeve ve süre etiketi kazanır.
- **Takviye vitrini** · Ayrıcalıklar, sunucu düzeyi ve takviyeciler tek kartta yayımlanır, kendiliğinden güncellenir. Yeni takviye seçilen kanalda duyurulur.
- **Vakit programı** · Seste ve yazıda geçen vakit dörder basamak, rol ve ödül kazandırır. Her pazartesi geçen haftanın ses ve yazı birincileri seçilir. `/vakit` bugünü, haftayı ve sıradaki basamağı gösterir.
- **Üye profili istatistikleri** · Kurucu paneli cinsiyet, yaş aralığı, en çok oynanan oyunlar, gruplara göre ortalama vakit, üyelik süresi ve takviyeci dağılımını gösterir.
- **Saklanan bilgiler değişti** · Onaylanan üyenin yaşı, cinsiyeti ve oyunları artık toplu istatistik için tutulur. Form bunu söyler, üye `/profil bilgi` ile değiştirir veya siler.
- İki program da kapalı gelir. Kurucu web panelinde **Ayarlar → Sunucu ayarları** sayfasından açar.

## 14.5.0

- **Rol eşleştirme** · Yayıncı, Partner ve diğer statüler için botun açtığı rol yerine kendi rolün kullanılabilir. Eski rolü taşıyan üyelere yenisi de verilir. Bağlantı işlem geçmişinden geri alınır.

## 14.4.1

- **Gerçek rol adları** · Panel, işlem geçmişi ve /profil topluluk rollerini Discord’daki güncel adıyla gösterir. Rolün adını değiştirmek bağlantısını bozmaz.

## 14.4.0

- **Bütün roller** · Botun altındaki her rol panelde tek listeden boyanır. Yalnızca renk değişir, işlem geçmişinden geri alınır. Yönetici, Moderatör ve Kayıt Yetkilisi için hazır öneri vardır.

## 14.3.0

- **Renk temaları** · Canlı, Pastel veya Neon tema bütün statü rollerini birlikte boyar. Önizlenir, işlem geçmişinden geri alınır.
- **Seviye renkleri** · Üye ilerledikçe Bronz, Gümüş, Altın ve Elmas rengi kazanır. Yalnızca en yüksek kademeyi taşır.
- **Geçişli renkler** · Statü rolleri ve market renkleri iki renkli olabilir. Sunucuda Discord’un geçişli rol özelliği açık olmalıdır.
- **Özel palet renkleri** · Seçilen /renk seçenekleri takviye yapanlara veya belirli bir seviyeye açılır.
- Koruma, silinen geçişli rolü iki rengiyle geri kurar.

## 14.2.0

- Statü rolleri hazır renkle açılır. Renk ve **Üye listesinde ayrı göster** ayarı panelden değişir.
- Üyenin /renk seçimi statü ve market renklerinden önce gelir. Sonradan renkli bir rol alınca da korunur. **Varsayılan** rolün rengini gösterir.
- Panel doğru rol sırasını önizler ve onayla tek seferde düzenler.
- Yönetim veya moderasyon izni taşıyan roller, üye renklerinin her zaman üstünde kalır.

## 14.1.0

- /profil üzerinden yayıncı başvurusu, kart önizlemesi ve geri çekme eklendi.
- Kurucu onayında takip ve yayıncı erişimi bağlanır. Yayıncı kartları tanıtım, avatar, renk ve program içerir.
- Yayın Merkezi kanallarına simgeler eklendi.

## 14.0.0

- Kurucu paneline süreli topluluk statüleri ve isteğe bağlı Yayın Merkezi kurulumu eklendi.
- Kayıt formundaki oyun seçimleri açılan rollere bağlandı. /profil ile tercihler ve sosyal bağlantı düzenlenebilir.
- Kick takibi, Twitch ve Kick yayın sonu kartları, yayıncı bağlantıları ve canlı rolü eklendi.
- Özel ses odaları ses kalitesini hatırlar. Profilde iki yeni etkinlik rozeti bulunur.

## 12.37.0

Panelin özet, liste ve kurulum ekranları toparlandı.

- **Genel bakış** · Kurulum adımları yan yana kutulara dizildi, **Kartları düzenle** üst banta taşındı. Sayı kartları aynı zeminde, kart yükseklikleri eşit.
- **İstatistikler** · “Dönemin enleri” listesi artık kesilmiyor. Sunucu hareketi kartının seçimleri başlığın yanına geldi, veri yoksa boş çubuk yerine bunu yazar.
- **Ceza merkezi** · Kayıtlar küçük bir kutunun içinde kaymak yerine sayfanın tamamını kullanır. Yetkili ana sayfasında cezalar kısa satırlarda ve renkli etiketle görünür.
- **Panel işlemleri** · İşlem ve yeni değeri aynı satırda durur, listede daha çok kayıt görünür.
- **Kurulum** · Kısa alanlar yan yana dizilir. Log ve destek ayarları daha az kaydırma ister.
- **Destek talebi** · Görüşme penceresinde en sık kullanılan işlemler önde durur, diğerleri **Diğer işlemler** düğmesiyle açılır.

## 12.36.0

Panelin kalabalık ekranları sadeleşti.

- **AutoMod** · Dört kural ikişerli dizilir, durumları renkli etikette görünür. Son ihlaller kutu yerine kısa satırlardır.
- **Denetim ve renkler** · Palet renk kutularına dönüştü, eklediğin renkler başta durur. Bir renge basınca kodu seçiciye gelir.
- **Log yönlendirme** · Her log türünün kanalı kendi satırından seçilir. Sürükleyip bırakma kaldırıldı.
- **Notlarım** · Arama ve süzgeçler tek satırda. Zamanı geçen not işaretlenir, hangi notu düzenlediğin başlıkta yazar.
- **Yayın takvimi** · Duyuru formu iki sütuna ayrıldı, daha az kaydırma ister.

## 12.35.0

Panelden çıkış düzeldi, formlar ve listeler yenilendi.

- **Çıkış** · **Çıkış** düğmesi paneli artık kapatır ve giriş sayfasına döner. Önceden ekran yarım kalıyor, sonraki her işlem “Önceki işlem sürüyor” uyarısı veriyordu. Oturum süresi dolunca da aynı takılma oluyordu. Bağlantı yoksa panel bunu söyler ve açık kalır.
- **Açılır listeler** · Bütün listeler panelin görünümünde açılır. Sekizden uzun rol ve kanal listelerinde arama kutusu çıkar. Ok tuşları, Enter ve Escape çalışır. Telefonda cihazın kendi seçicisi kalır.
- **Panel erişimi** · Yönetici ve moderatör ayrı kartlarda. Giriş anahtarı, roldeki kişiler ve yetkiler aynı yerde durur. Değişiklik diğer ayarlardaki gibi alttaki çubuktan kaydedilir.
- **Ekran düzeni** · Yazı alanları ve listeler aynı yükseklikte hizalanır. Geniş ekranda içerik daha fazla yer kullanır, Sunucu sistemleri dengeli iki sütuna ayrıldı.

## 12.34.0

Yetkililerin işleri tek listede toplandı. Yeni komut `/yetkili`, toplam 95 komut.

- **İş kuyruğu** · Mesaj bildirimleri, destek talepleri, içerik kayıtları ve başvurular panelde tek sayfada, en acili üstte. Bildirim ve içerik kaydı da artık üstlenilir. Moderatör başkasının üstlendiği bildirimi veya kaydı sonuçlandıramaz.
- **Hızlı işlem** · Ctrl+K araması yönetici ve moderatöre açıldı. Ceza formlarında sunucuda sık yazılan sebepler, bildirimde hazır süreler tek dokunuşla girilir. Kuyrukta J, K, Enter, U ve B tuşları çalışır.
- **Discord’da yetkili ekranı** · `/yetkili` aynı kuyruğu telefonda açar. Bildirim, talep, kayıt ve başvuru oradan sonuçlanır. Yetki sınırları panelle aynıdır. Bildirim kartına **Üstlen** düğmesi geldi.
- **Ekip** · Yetkili izin girer, işlerini devreder ve not bırakır. İzin başlayınca işleri sıraya döner. Kurucu ve yönetici geciken işi, ortalama ilk yanıtı ve kişi başına iş yükünü görür.

## 12.33.0

Komutlar geliştirildi. Yeni slash komutu yok, sayı 94.

- **Süreli ceza ve kanal** · `/yasakla`, `/kilitle` ve `/yavaşmod` süre alır, bitince kendiliğinden geri döner. Bot kapalıyken süresi dolan iş açılıştan sonra yapılır. Elle yenilenen yasağa dokunulmaz.
- **Moderasyon ekranları** · `/cezalar` sebep, yetkili ve bitişi yazar. `/sicil` sayfalanır ve türe göre süzülür. Ceza komutları sunucuda sık yazılan sebepleri önerir. `/sesyönet` bir kanaldaki herkesi taşır.
- **Ortak zaman yazımı** · `/etkinlik` (`zaman`), `/çekiliş`, `/çekilişyönet`, `/rolyönet` ve `/cezalar` (`süre`) artık dakika yerine `yarın 20:00`, `cuma 21:30` veya `2 saat` gibi yazımları alır. Yalnızca sayı yazılırsa dakika sayılır.
- **AFK** · Uzaktaki üyeyi etiketleyen durumu görür. Üye yazınca durum kendiliğinden kalkar.
- **Hatırlatıcı** · Her gün veya her hafta yinelenebilir, mesajdaki düğmeyle 10 dakika ertelenir.
- **Basri Coin** · `/çalış` dört meslekten biriyle yapılır, ortalama kazanç aynıdır. `/transfer` not alır ve alıcıya haber verir. `/bakiye` içinden günlük ödül bildirimi açılır. `/casino rakip` ile üyeler zar düellosu yapar.
- **Topluluk** · `/oyuncuara` ileri bir saate kurulur ve kadroyu o saatte etiketler. `/çekiliş` katılım şartlarını açılışta alır. Biten oylamanın sonuç kartı gelir. `/doğumgünü` kaydı düğmeyle silinir.
- **Seviye** · `/seviye karşılaştır` iki üyeyi yan yana gösterir, `/grafik üye` başka üyenin grafiğini açar.
- **Metin komutları** · `!sıralama ses ay`, `!zenginler hafta` ve `!grafik 30 mesaj` seçenek alır. `!afk` ve `!çalış` eklendi.
- **Komut kullanımı** · `/panel görünüm:Komut kullanımı` son 30 günün kullanımını ve hiç kullanılmayan komutları listeler.

## 12.32.0

- **Yedek indirme** · Başarılı yedek bildiriminde `Yedeği indir` düğmesi var. Yalnızca VPS yöneticisine beş dakikalık bağlantı verir. Dosya Discord’a yüklenmez, indirme isteği loga yazılır. İzleme servisini bu sürüme yenilemek gerekir.
- **Daha az yedek** · Son 3 günün bütün yedekleri, daha eski günlerin yalnızca en yeni yedeği saklanır. 30 gün ve 2 GiB sınırları değişmedi.

## 12.31.0

Web paneline ceza merkezi, yayın takvimi ve tam log araması geldi.

- **Ceza merkezi** · Bütün cezalar tek listede. Üye, yetkili, tür ve tarihe göre süzülür. Karar bekleyen içerik kayıtları ve itirazlar üstte durur. Yönetici bütün ekibi, moderatör yalnızca kendi işlemlerini görür.
- **Yayın takvimi** · Duyurular, etkinlikler, planlı kartlar ve çekiliş bitişleri aynı ayda görünür. Duyuru ve kart takvimden ertelenir veya iptal edilir. Duyuru saati artık Türkiye saatiyle yazılır.
- **Kart planlama** · Mesaj tasarımcısında hazırlanan kart ileri bir tarihe bırakılabilir.
- **Log araması** · Son 7 günün tamamında arar, log metni açıksa mesajların içinde de bulur. CSV dosyası süzgece uyan bütün kayıtları içerir.
- **Üyeler** · Liste 60 kişide bitmez. Role göre süzülür, katılıma, ada veya hesap yaşına göre sıralanır. Rol, üye ve rol listeden seçilerek verilir.
- **Hazır yanıtlar** · Destek görüşmesindeki metinler panelden eklenir, düzenlenir ve silinir.
- **Kısa menü** · Yakın sayfalar tek satırda toplandı, aralarında sekmelerle geçilir. İşlem merkezinin içeriği ilgili sayfalara dağıtıldı.

## 12.30.0

Başvuru formunu kullanamayan üye elle kaydedilebilir.

- **Elle kayıt** · `/onayla` komutuna `isim`, `yaş` ve `not` alanları eklendi. Kayıt Yetkilisi rolü de kullanabilir.
- **Tam kayıt izi** · Elle kayıt; üye logunda, sonuç kanalında, üye geçmişinde ve `/kayıtraporu` sayılarında görünür. Onay DM’si açıksa üyeye gider.
- **Başvuru engeli logu** · Rol sırası veya kurulum yüzünden başvuramayan üye, nedeniyle birlikte loga yazılır.
- **Yüksek rollü üyeler** · Rolü Kayıt Yetkilisiyle aynı veya daha üstte olan üyeyi moderatör elle kaydedebilir.
- **Yarım kalan kayıt** · Rol işlemi tamamlanamazsa loga düşer. Komut yeniden çalıştırılınca kalan Kayıtsız rolü kaldırılır.

## 12.29.0

- **Kısayollar düğmesi** · `/yardım` ekranı `!` ile yazabileceğin bütün komutları tek kartta gösterir. Hangi kanalda çalıştıkları ve sonucu kimin gördüğü de yazar. Kart her kanalda açılır.

## 12.28.0

- **Herkese açık sıralama** · İzin verilen kanalda `!sıralama` (`!top`), `!seviye` ve `!zenginler` sonucu doğrudan kanala yazılır, düğmeye basmak gerekmez. Kart silinmez, herkes görür.
- **Kişisel kalanlar** · Slash komutlarının sonucu ve `!bakiye` gibi diğer metin komutları eskisi gibi yalnızca yazana açılır.

## 12.27.2

- **TCP yeniden gönderim uyarısı** · Port taramalarının ve yanıtsız adreslerin bağlantı kurma tekrarları artık orana katılmaz. Uyarı yalnızca kurulmuş bağlantılardaki kayıpta gelir.

## 12.27.1

- **Kayıtsız rolü uyarısı** · Otomatik Kayıtsız rolünde fazladan izin varsa `/kayıtkur` ve web paneli sorunlu kanalı, kategoriyi ve izni adıyla gösterir.
- **Karşılama kanalı** · Botun karşılama kanalında Kayıtsız rolüne verdiği görme izni artık kayıt kurulumunu durdurmaz. @everyone rolünde zaten olan izinler ek izin sayılmaz.

## 12.27.0

- **Enler kartı** · `/sıralama ölçüt:Hepsinin liderleri` her ölçütün birincisini avatarıyla tek görselde gösterir. Eşitlikte birlikte birinci olanlar kartın üstünde yazar.

## 12.26.0

`/sıralama` tek kartta ilk 10’u gösterir.

- **Ölçüt düğmeleri** · XP, puanlı mesaj, ses süresi ve aktif gün arasında komutu yeniden yazmadan geç.
- **Kendi sıran** · İlk 10’da değilsen sıran ve puanın listenin altında görünür. Sayfa düğmeleri ve **Sıram** kalktı.

## 12.25.1

- **Üyenin mesajlarını temizle** · Sağ tık menüsü önce yeri sorar. “Bu kanal” kapsam menüsünü açar, “Tüm kanallar” son 14 güne bakar.

## 12.25.0

Bir üyenin mesajları bütün kanallardan tek seferde temizlenebilir.

- **Tüm kanallar** · `/temizle` komutunda `üye` ile `yer:Tüm kanallar` seç. Önizleme kanal başına sayıyı ve atlanan kanalları gösterir. Kapsam seçmezsen son 14 güne bakar.
- **Sağ tık menüsü** · Üyede “Mesajlarını temizle”, mesajda “Buradan sonrasını temizle” seçenekleri açıldı.
- **Yasaklarken silme** · `/yasakla` ve web paneli, üyenin son 1 saat, 1 gün veya 7 gündeki mesajlarını da silebilir. Seçmezsen mesajlar kalır.
- **Panelde filtre** · Web panelindeki kanal temizliği üye, tür ve kelimeyle sınırlanabilir.
- **Uzun tarama** · Tarama uzun sürerse ekran donmaz, “Durumu yenile” ile onaya devam edilir.

## 12.24.0

`/temizle` artık yalnızca seçtiğin mesajları silebilir.

- **Üye** · `üye` alanıyla bir kişinin mesajlarını temizle. Sunucudan ayrılanlar için Discord kimliği yeterli.
- **Tür** · Bağlantı, görsel veya dosya, Discord daveti, bot mesajı ve etiket içerenleri ayrı ayrı seç.
- **Kelime** · `içeren` alanı yazdığın kelimenin veya ifadenin geçtiği mesajları bulur.
- **Eşleşen adet** · Filtre varken son 10 mesaj, eşleşen son 10 mesajdır.
- **Örnekli önizleme** · Onay kartı filtreyi, en eski ve en yeni eşleşmeyi ve örnek mesajları gösterir.

## 12.23.0

Bot logu, sistem güncellemesinden kaynaklanan kısa kesintileri nedeniyle birlikte gösterir.

- **Sistem güncellemesi kartı** · Ubuntu’nun otomatik güncellemesi botu yeniden başlatınca “Servis durduruldu” yerine “Sistem güncellemesi” yazar.
- **Kesinti ayrıntısı** · Dönüş kartı nedeni, güncellenen paketleri ve sürümlerini gösterir.

## 12.22.3

Ayar komutları ve arka plandaki otomatik işler hatalardan arındırıldı.

- **Ayarlar silinmez** · `/davetayar`, `/karşılama`, `/kayıtkur` ve `/kutlama` yazmadığın alanları korur. Üyeye bonus vermek davet hedefini, kanal değiştirmek karşılama metnini sıfırlamaz.
- **Kesintisiz otomasyon** · Bir üyede veya kanalda çıkan izin hatası diğer üyelerin rolünü, doğum günü kutlamasını, seviye duyurusunu ve sayaçları durdurmaz.
- **29 Şubat** · Bu tarihte doğanlar takvimde görünür ve artık olmayan yıllarda 28 Şubat’ta kutlanır.
- **Baskın koruması** · Karşılama adımı hata verse de yeni hesapların susturulması çalışır.
- **Toplu rol** · Bir üyeye rol verilemezse işlem yarıda kalmaz. Sonuç kaç üyeye verildiğini ve verilemediğini yazar.
- **Kanal kilidi** · Kilidi Discord ayarlarından açılmış kanal `/kilitle` ile yeniden kilitlenir.
- **Okunur yanıtlar** · Rol kartı ve loglar izinleri Türkçe yazar. Sayaç, seviye ödülü, yavaş mod ve davet yanıtları neyin değiştiğini açıkça söyler.
- **Yarım ayar uyarısı** · `/tag` ve `/kutlama` eksik alanla çalıştırılınca özelliği sessizce kapatmak yerine eksiği söyler.

## 12.22.2

Discord’daki bot ekranları hatalardan arındırıldı.

- **Yanıtsız düğmeler** · Kayıt masası, kayıt kurulumu ve karşılama merkezi süresi dolunca kendiliğinden kapanır. Başvuru ekranında düğmeler kalkar ve nasıl devam edileceği yazar.
- **Hata nedeni** · Sıralama, log ayarları, log arama ve bot profili ekranları “Etkileşim başarısız” yerine nedeni yazar.
- **Ekip ilanı** · Son oyuncu ayrılınca kapanan ilan kartı artık güncellenir.
- **Tutar yazımı** · Banka, casino, çekiliş ve oda formları `1.000` biçimindeki sayıyı da kabul eder.
- **Envanter ve oyun rolleri** · Seçim yapınca kart ve menü güncel durumu gösterir.
- **Yönetim paneli** · Sonuç vermeyen düğmeler kapalı durur. Log ayarlarında “Yenile” açık olan kayıt türünde kalır.
- **Okunur bilgiler** · Kayıt raporu durumları Türkçe yazar, kayıt masası menüsü üye adını gösterir. Destek logunda süre ve öncelik okunur biçimdedir.
- **Destek talebi** · Kategori rolü silinmiş taleplerde moderatörün ilk yanıt süresi kaydedilir. Aktarmada kategori seçilmemişse onay istenmeden söylenir.

## 12.22.1

Web panelindeki ekranlar hatalardan arındırıldı.

- **Üye listesi** · Üyeler sayfasında satıra basınca üye kartı yeniden açılıyor.
- **Kaydolmayan formlar** · Hazır cevaplar, otomasyon ve kısayol formları içerik uzun olduğunda da kaydedilir. Sınır aşılırsa panel nedenini yazar.
- **Hızlı geçiş** · Bir sayfa yüklenirken başka sayfaya geçince sayfa boş kalmaz. Yüklenemeyen sayfada “Yeniden dene” düğmesi çıkar.
- **Yazdıkların silinmez** · Sunucu sistemlerinde bir bölümü kaydetmek diğer bölümlere yazdıklarını sıfırlamaz. Kaydedilmemiş not için önce onay istenir.
- **Uyarılar** · Eski hata mesajı sonraki sayfada asılı kalmaz. İptal edilen işlem yeni açılan pencereyi kapatmaz.
- **Oturum süresi** · Sunucu sağlığı sayfası açık kaldığında oturum artık kendiliğinden uzamaz.
- **Okunur geçmiş** · Ayar geçmişi ve işlem merkezi ID yerine bilinen üye, kanal ve rol adlarını yazar.

## 12.22.0

- **Nasıl yapılır soruları** · “Hasan Basri birine ban nasıl atarım” gibi sorulara bot ilgili komutu ve ne yazılacağını söyler. Ceza, kayıt, oda, rol, coin, çekiliş ve destek dahil 30’dan fazla konuyu tanır, diğer komutları adından bulur.
- **Yetkiye göre cevap** · Komutu kullanamayan üyeye kimin kullanabildiğini yazar, bildirim veya destek yolunu gösterir.

## 12.21.0

- **Canlı geri sayım** · `/günlük` ve `/çalış` sayacı kart açıkken 14 dakikaya kadar saniye saniye ilerler. Önceden kart bir dakikada kapanıyordu. Kısa bağlantı hataları sayacı durdurmaz.
- **Temizlik logu** · `/temizle` ve toplu silme kartı silinen metni kartın içinde gösterir. `mesaj.txt` yalnızca metin karta sığmazsa eklenir.

## 12.20.0

- **Başganlı cevaplar** · Küfür, sataşma ve tehdide laf sokan yeni hazır cevaplar eklendi. Pompa pompa başgan.
- **Kaçan küfürler** · Bot daha önce tanımadığı ağır küfürleri de anlar. Adı cümlenin ortasında geçse de cevap verir.

## 12.19.0

- **Durum süreleri** · Ses kartı mikrofonun ve kulaklığın ne kadar kapalı, yayının ve kameranın ne kadar açık kaldığını yazar. Sunucu susturması ve sağırlaştırması da dahildir.
- **Son hareketler** · Kapanan her durumun yanında ne kadar sürdüğü görünür.
- **/istatistik** · Üye kartı seçilen dönemin mikrofon, kulaklık, yayın ve kamera sürelerini gösterir. Önceden biriken kayıtlar da sayılır.

## 12.18.1

- **Ses logu** · 12.18.0 ile gönderilmeyen ses oturumu kartları yeniden çalışıyor. Kart üyenin adı ve resmiyle açılır.

## 12.18.0

Log kartları kısaldı ve hepsi aynı düzene geçti.

- **Tek cümlelik özet** · Ceza kartı kimin kime ne yaptığını tek cümleyle yazar, gerekçe hemen altındadır. Üye, yetkili, mesaj ve dosya numaraları kartın alt satırına taşındı.
- **Anlamlı renkler** · Kırmızı yalnızca yasaklama, atma ve güvenlik uyarısında. Uyarı ve susturma turuncu, onay ve ceza kaldırma yeşil, silinen mesaj ve yetkili notu gri.
- **Ortak düzen** · Ses, rol, sunucu, davet ve destek kartları da üyenin adı ve resmiyle açılır. Yasak kaldırma ve uyarı iptali artık düğmeli bir kart.
- **Düğme sırası** · **Cezayı kaldır** ve **Konuma git** başta. Kaydı kapatan düğme **Logu sustur** adıyla sona geçti.
- **Kaldırılan ceza** · Susturma, yasak veya uyarı kaldırılınca ilk kart griye döner ve kaldıran kişiyi yazar. Discord üzerinden kaldırılanlar da dahildir.
- **Birleşen silmeler** · Aynı kişinin art arda silinen en fazla 10 mesajı tek kartta toplanır.
- **Günlük özet** · Sayılar önceki günle karşılaştırılır, saatlik yoğunluk grafikte görünür.

## 12.17.0

Yönetici ve moderatörler panele kendi Discord hesaplarıyla girebilir. İki rolün ekranı ayrıdır ve ikisi de sunucu ayarlarını değiştiremez.

- **Panel erişimi** · Kurucu **Ayarlar → Panel erişimi** sayfasından yönetici rolünü seçer, iki girişi ayrı ayrı açar. Panelde kimin olduğunu görür ve oturumunu kapatabilir. Girişler kapalı başlar.
- **Yönetici ekranı** · Ekip durumu, başvurular, bildirimler, talepler, üyeler, yasaklılar ve ekip işlemleri. Atma, yasaklama, yasak kaldırma, uyarı silme ve 7 güne kadar susturma buradadır.
- **Moderatör ekranı** · Kendi işleri, üyeler, bildirimler, talepler ve kendi işlemleri. Uyarı, not, takma ad ve en fazla 1 gün susturma verebilir.
- **Yetki sınırı** · Rol her istekte yeniden denetlenir. Rolü alınan, girişi kapatılan veya acil durumda kalan kişinin oturumu kapanır. Yetkililer kurucuya ve birbirlerine işlem yapamaz.
- **Atma ve yasaklama** · Yönetici rolü seçilince `/at` ve `/yasakla` moderatöre kapanır. Rol seçilmeyen sunucuda bir şey değişmez.
- **Yönetici komutları** · Yönetici, moderatör komutlarının yanında `/yasakkaldır` ve `/uyarısil` kullanabilir.
- **7 güne kadar susturma** · Kurucu ve yönetici `/sustur` ile 7 güne kadar süre verebilir. Moderatörde sınır değişmedi.

## 12.16.0

Bildirim, ceza ve destek akışları baştan sona tamamlandı.

- **Bildirimden sonuca** · **Yetkiliye bildir** kartına **Uyar**, **Sustur**, **Mesajı sil** ve **Bildirimi kapat** düğmeleri geldi. Sonuç karta yazılır, bildiren üyeye özel mesajla haber gider. Verilen ceza bildirene yazılmaz.
- **Mesaj bildirimleri sayfası** · Kurucu bekleyen bildirimleri web panelinden de sonuçlandırır. Yeni bildirim zilde ve **Şimdi ilgilen** listesinde görünür.
- **`/uyarılarım`** · Üye geçerli uyarılarını ve sebeplerini görür. Menüden seçtiği uyarı için **Ceza itirazı** talebi açar.
- **Susturma mesajı** · Susturulan üyeye sebep ve bitiş zamanı özel mesajla gider.
- **`/sustur` süresi** · `dakika` alanının yerini `süre` aldı. `30 dakika`, `2 saat` veya `1 gün` yaz. Yalnızca sayı yazarsan dakika sayılır.
- **Sağ tıkla sustur** · Üye menüsüne **Sustur** eklendi.
- **Sicilden işlem** · `/sicil` geçerli uyarı ve ceza sayılarını üstte gösterir. Altındaki düğmelerle üyeyi uyar, sustur veya not ekle.
- **Destek düğmeleri** · Yeni taleplerin ilk mesajında **Üstlen**, **Öncelik** ve **1 gün uzat** da var. `/talep` yanıtları kimlik numarası yerine ne yapıldığını yazar.

## 12.15.1

- **İzleyici güncellemesi** · `install-monitor.sh`, GitHub üzerinden onaylı yayınla gelen sürümlerde hiçbir şey yazmadan duruyordu. Artık sürümün root sahipli bir kopyasını kurar. Sonraki yayınlar bu kopyayı silmez.
- **Anlaşılır sonuç** · Betik başarıda `İzleyici güncellendi` ve sürüm numarasını, hatada nedenini yazar. Yeni kopya açılmazsa çalışan izleyiciye dokunmaz.

## 12.15.0

- **Telegram'dan kesinti uyarısı** · VPS izleyicisi healthchecks.io'ya sinyal gönderebilir. Sinyal kesilince uyarı Discord'dan bağımsız olarak Telegram'a gelir. Varsayılan olarak kapalıdır.
- **Dört ayrı kontrol** · VPS, bot, yedek ve site. Bot kontrolü servisin çalışmasının yanında Discord bağlantısını da arar. Site kontrolü `HB_PROBE_URLS` içindeki ilk adresi izler. Başarısız yedek beklemeden bildirilir.
- **Kurulum** · Adımlar [entegrasyon rehberinde](docs/entegrasyonlar.md#telegram-bildirimleri). İzleyiciyi yeni sürüme taşımak için `install-monitor.sh` yeniden çalıştırılmalıdır.

## 12.14.0

- **Şimdi ilgilen** · Genel bakışın başında bekleyen başvurular, yanıtsız talepler, gönderilemeyen loglar ve eksik ayarlar listelenir. Satıra basınca ilgili sayfa açılır.
- **Düzenlenebilir genel bakış** · Sayı kartlarında geçen haftayla karşılaştırma ve 14 günlük küçük grafik var. **Kartları düzenle** ile sırayı değiştirebilir, kullanmadıklarını gizleyebilirsin.
- **Sade menü** · Sayfalar Topluluk, İçerik, Ayarlar ve Kayıtlar altında toplandı. Sık kullandığın en fazla 8 sayfayı **Sabitle** ile menünün üstüne al. Emoji simgelerin yerini tek bir çizgi ikon seti aldı.
- **Anlık bildirimler** · Yeni başvuru veya talep gelince sayfayı yenilemeden haber verir. Zil düğmesi bekleyen olayları gösterir. Panel başka bir sekmenin arkasındayken masaüstü bildirimi de açabilirsin.
- **Kaydetmeden önce farkı gör** · Alttaki çubuk kaç ayarı değiştirdiğini yazar. **Farkları gör** eski ve yeni değeri yan yana gösterir.
- **Geri al** · Yeni **İşlem geçmişi** sayfasında işlemleri bölüme, kişiye veya değere göre süz. Son 30 geri alınabilir ayar değişikliğinde tek dokunuşla önceki değere dön. Ayar sonradan yeniden değiştiyse geri alma reddedilir. Üye işlemleri, gönderilmiş mesajlar ve profil açıklaması geri alınamaz.
- **Önizleme seçenekleri** · Bütün mesaj önizlemelerini telefon veya masaüstü genişliğinde, koyu veya açık Discord temasıyla görebilirsin.
- **Mesaj tasarımcısı** · Başlığı, metni, alanları, rengi, görseli ve bağlantı düğmelerini doğrudan önizleme üzerinde düzenle. Mesajı kanala gönder veya şablon olarak sakla. En fazla 25 şablon tutulur.
- **Oturum süresi** · Panelin üst çubuğunda kalan süre sürekli görünür. Üstüne basınca 15 dakikalık süre, 8 saatlik sınır ve en geç kapanış saati açılır. **Süreyi uzat** bu süreyi yeniden 15 dakikaya tamamlar. Sayaç kendi başına oturumu uzatmaz. Son iki dakikada rengi değişir, önceki uyarı penceresi de açılır.

## 12.13.0

Hazır cevaplar gerçek sohbet akışına uyduruldu.

- **Sohbeti sürdürür** · Bot cevap verdikten sonra 90 saniye boyunca “iyi bende” veya “kes sesini” gibi sözlere, yanıtla ya da etiketle yazılmasa da karşılık verir. Araya başka biri girince veya konu değişince karışmaz.
- **13 yeni grup** · Tehdit, sus, kov, uslan, gülme, özür, dert, iyiyim, evet hayır, onay, itiraz, kimlik ve tamam. Hepsi panelden düzenlenir.
- **Daha uzun atışma** · Konuyu 10 dakikada üçüncü yerine 5 dakikada altıncı sataşmada kapatır ve 5 dakika susar. Özür dileyenle hemen barışır.
- **Seri yanıt** · Botun cevabını yanıtlayan üye 5 saniye beklemez.

## 12.12.1

- **Adıyla seslenince cevap** · “Hasan Basri nabıyon” gibi adıyla başlayan veya biten mesajlar artık etiket gibi sayılır ve şansa bırakılmaz. Adın cümle içinde geçmesi yine **Konuşkanlık** ayarına bağlıdır.
- **Günlük konuşma** · “nabıyon”, “napıyosun”, “naptın” gibi yazımlar hal hatır sorusu olarak tanınır.

## 12.12.0

Hasan Basri artık kendisine laf atanlara cevap veriyor. **Varsayılan olarak kapalıdır.** Web panelinde **Sunucu sistemleri** → **Hazır cevaplar** kartından kanalları seçip aç.

- **Ne zaman konuşur?** · Etiketlendiğinde veya cevabına yanıt yazıldığında. Yalnızca adı geçtiğinde ara sıra lafa karışır ya da emoji bırakır. Sıklığını **Konuşkanlık** belirler.
- **Duruma göre cevap** · Sataşma, küfür, övgü, teşekkür, selam, veda, hal hatır, yardım ve soru için ayrı listeler var. Komut arızası yazanı `/yardım` komutuna yönlendirir.
- **Uzatmaz** · 10 dakikada üçüncü sataşmada konuyu kapatır, sonraki 10 dakika o üyenin sataşmalarına cevap vermez. Ceza vermez, kimseyi etiketlemez.
- **Karışmadığı yerler** · Destek, kayıt, log ve not kanalları ile acil durum. Vefat veya kendine zarar verme gibi konularda sessiz kalır.
- **Kendi cevapların** · Her listeyi panelden değiştirebilirsin. `{isim}` yerine üyenin adı yazılır.

## 12.11.0

VPS izleyicisi artık ağı da takip ediyor. **Yeni ölçümler için VPS’te `install-monitor.sh` dosyasını bir kez yeniden çalıştır.**

- **Bağlantı kontrolleri** · İzleyici DNS’i ve Discord API’yi 60 saniyede bir dener. `HB_PROBE_URLS` ile sitenin ve panelin adresini de ekleyebilirsin. Üç ardışık hatada bildirim, düzelince kesinti süresi gelir. DNS çalışmıyorsa tek uyarı gönderilir.
- **Sertifika uyarısı** · Eklediğin sitelerin sertifikasına 10 ve 3 günden az kalınca haber verir.
- **Ağ geçmişi** · Panelin Sunucu sayfasında son 24 saatin Discord API süresi, gelen ve giden trafiği görünür. TCP yeniden gönderim oranı %10 ve %25 eşiklerinde uyarır.
- **Sistem olayları** · Başarısız olan diğer systemd servisleri ve belleğin yetmediği için kapatılan süreçler bildirilir. Panel, VPS çalışma süresini ve yeniden başlatma gerekip gerekmediğini gösterir.
- **Dıştan site kontrolü** · GitHub’daki erişim işi, `HB_UPTIME_URL` tanımlıysa SSH portundan sonra siteyi de dener. Bildirim hangisinin çalışmadığını yazar.
- **Doğru trafik** · Docker ve köprü arayüzleri artık trafiğe ikinci kez eklenmez.

## 12.10.0

Kayıt akışı kolaylaştı, `/yardım` yapmak istediğin işi soruyor, panel oturumu habersiz kapanmaz, hata mesajları sadeleşti, komutlarda elle numara yazma azaldı.

- **Form silinmez** · Yaş veya doğum tarihi hatalıysa **Düzelt** düğmesi formu yazdıklarınla açar. Göndermeden önce özet ekranındaki **Bilgileri düzelt** ile yanıtlarını değiştirebilirsin. Seçtiğin renk korunur.
- **Başvuru durumu** · Bekleyen üye sırasını, başvurusunun incelenip incelenmediğini ve olağan yanıt süresini görür. Süre, son 30 günde karara bağlanan en fazla 20 başvurunun ortancasıdır. Üçten az karar varsa yazılmaz.
- **Bekleyen başvuru hatırlatması** · Seçtiğin saat dolunca kayıt yetkilisi rolü inceleme kanalında her başvuru için bir kez etiketlenir. Üyeden düzeltme beklenirken süre işlemez. **Varsayılan olarak kapalıdır.** `/kayıtkur` → **Hatırlatma** veya web panelindeki **Kayıt sistemi** ayarından aç.
- **İlk adımlar** · Onaylı üye `/kayıt` yazınca **Renk seç**, **Oyun rolü al** ve **Ekip bul** düğmelerini görür. Onay mesajı bu ekrana yönlendirir.
- **Yeni `/yardım` girişi** · İlk ekran **Ne yapmak istiyorsun?** diye sorar. Ekip bulma, özel oda, profil, coin, seviye ve destek işlemleri menüden seçilir, çoğu düğmeyle başlar. Yalnızca o anda kullanabildiğin işler görünür. Komut listesi **Tüm komutlar** düğmesinde, arama ise iki ekranda da var.
- **Kurulum listesi** · Kurucu, web panelinin genel bakışında roller, kayıt, log, karşılama ve destek adımlarını yüzdesiyle görür. **Ayarla** ilgili sayfayı açar. Liste kurulum bitince kaybolur, istersen gizleyebilirsin. Aynı liste `/yardım` → **Sunucuyu kur ve yönet** altında da var.
- **`/hatırlat` zamanı** · `dakika` alanının yerini `zaman` aldı. `30 dakika`, `2 saat`, `yarın 20:00`, `cuma 19:30` veya `25.12 18:00` yaz. Yazarken karşılığındaki tarih görünür. Yalnızca sayı yazarsan dakika sayılır.
- **Sağ tıkla yıldız ve katılım** · Mesaj menüsüne **Yıldız ver / geri al** ve **Etkinlik yanıtları** eklendi. `/topluluk` artık mesaj kimliği istemez. `yıldız`, `kaldır` ve `katılım` işlemleri kaldırıldı.
- **Daha çok öneri** · Hatırlatıcı, çekiliş, uyarı, yasak, destek konusu ve kart unvanı alanlarında liste çıkar. Listeler yetkine göre gelir.
- **Tek onay kartı** · Onayladığın işlemin sonucu yeni mesaj açmaz, onay kartında görünür.
- **Panel oturum uyarısı** · Son iki dakikada geri sayım açılır. **Devam et** oturumu 15 dakika uzatır, yazdıkların silinmez. 8 saat sınırı yaklaşınca panel bunu söyler, bu sınır uzatılamaz.
- **Anlaşılır hatalar** · Discord hata kodları yerine sorun ve çözüm yazar. Botun izni eksikse kurucu **Yetki denetimi** düğmesini görür. Tanınmayan hatalarda destek için kod kalır.

## 12.9.0

Aynı işi yapan 7 komut kaldırıldı, işlevleri başka komutlara taşındı. Slash komutu sayısı 100’den 93’e indi.

- **`/geçmiş` → `/sicil`** · Boş çalıştırınca sunucunun son işlemleri gelir. Ayrılmış biri için `üye_kimliği` yaz.
- **`/oda` ve `/odadavet` → `/odapaneli`** · Ad, kişi sınırı, devir ve davet aynı panelde.
- **`/enler` → `/sıralama`** · `ölçüt:Hepsinin liderleri` seç.
- **`/çekilişşart` → `/çekilişyönet`** · `işlem:düzenle` ile tag, gün, mesaj ve ses şartı ekle. Şartlar çekilişin kanalında duyurulur.
- **`/puanayar` → `/xpayar`** · `puan_kanalı` ve `puan_açık` alanlarını birlikte doldur. Puansız kanallar ayar kartında listelenir.
- **`/destekpuan` → `/destek`** · `puan:5` son kapanan talebini puanlar.
- **Komut sınırları** · `/komutayar` ile kaldırılan komutlara koyduğun rol ve kanal sınırları yeni komuta taşınır. Yeni komutun kendi rolü veya kanalı varsa o korunur. Güncellemeden sonra `/komutayar` listesini kontrol et.

## 12.8.5

- **Yazmadığın ayar korunur** · `/xpayar`, `/korumaayar` ve `/çekilişşart` artık yalnızca yazdığın alanı değiştirir. Önceden diğer ayarlar varsayılana dönüyordu.
- **Ayarı kaldırma** · `/xpayar kaldır:` muaf rolü veya duyuru kanalını, `/korumaayar muaf_kaldır:True` muaf rolü siler. Çekiliş şartında sayılar için 0, tag için - gir. `/xpayar` ve `/korumaayar` boş gönderilince güncel ayarları gösterir.
- **Kart renkleri** · `/kart` ile tema değiştirince özel renklerin korunur. Tema rengine dönmek için o renge - yaz.
- **Oda tercihleri** · `/oda` ile verdiğin ad ve kişi sınırı, `/odapaneli` gibi sonraki odanda da kullanılır.

## 12.8.4

- **Kendi adını değiştir** · `/ismim` komutunda 24 saat bekleme kalktı. İsim Değiştirme rolü olan üye adını istediği zaman değiştirir veya sıfırlar.
- **Elle açılan rol** · Bot, adı *İsim Değiştirme* olan mevcut rolü de tanır. `/ismimkur` aynı adlı rol varsa yenisini istemez, onu kullanır.

## 12.8.3

- **Sitede yazı tura** · Safari’de para artık sonuçta yazan yüzde durur. Önceden dönüş bitince hep yazıya dönüyordu. Rulet ve çark da doğru yerde kalır.

## 12.8.2

- **Mesajı silen** · Silme kartı, aynı yetkilinin art arda sildiği mesajlarda da silen kişiyi gösterir. Discord’da yetkili kaydı yoksa kartta *Büyük olasılıkla kendisi* yazar. Hasan Basri’nin kurala göre sildiği mesajlarda bot görünür.

## 12.8.1

- **Avatarı aç** · `/kullanıcıbilgi` kartındaki düğme avatarı tarayıcı yerine Discord içinde, tam boyutta ve yalnızca sana görünen bir mesajda açar. Hareketli avatarlar GIF olarak gelir.

## 12.8.0

- **RGB teması** · Site görünümü sayfasında yeni palet. Düğmeler, çizgiler, ışıklar ve oyun masaları sürekli renk değiştirir.
- **Renkler dönsün** · RGB’yi başka bir paletin zeminiyle veya web panelinde de kullanabilirsin. Cihazda hareketi azalt ayarı açıksa renkler sabit kalır.

## 12.7.0

- **Site görünümü** · Web panelinde yeni sayfa. Tanıtım sitesi için sekiz hazır paletten birini seç veya beş rengi kendin ayarla. Yazı renkleri zeminde okunacak şekilde ayarlanır.
- **Site yazıları** · Başlıkları, açıklamaları, düğmeleri, menüyü ve sık sorulan soruları panelden değiştir. İstemediğin bölümü gizle.
- **Canlı önizleme ve geri alma** · Değişikliği kaydetmeden bilgisayar, telefon, açık ve koyu görünümde gör. Son beş görünüm saklanır.
- **Açık ve koyu tema** · Tanıtım sitesi ve web paneli cihazın temasını izler. Açık temada zemin beyazdır. İkisini ayrı ayrı hep açık veya hep koyu yapabilirsin.
- **Güncel site** · Bağlantı kurulduktan sonra site dosyaları her yayında kendiliğinden yenilenir. Bir kez `setup-site.sh --tema` çalıştırılır.
- **WordPress eklentisi 2.2.0** · Açık ve koyu temayı içerir. Panelden seçilen palet ve yazılar WordPress kopyasına geçmez.

## 12.6.0

- **Karanlık site teması** · Tanıtım sitesi siyah zemin ve LED çizgilerle yenilendi. Düğmelerin üzerine gelince çevrelerinde ışık döner. Rulet, zar, kartlar ve slot aynı temaya geçti.
- **Tek yazı tura** · Ana sayfanın üstündeki ikinci yazı tura kaldırıldı. Oyun yalnızca oyun salonunda durur.
- **WordPress eklentisi 2.1.0** · Yeni temayı içerir. Kısa kodlar değişmedi.

## 12.5.0

- **Canlı durum** · Web panelinde aktif, boşta, rahatsız etme ve çevrimdışı üye sayılarını gör. Ses kanallarında kimlerin olduğu, ne kadar kaldığı, mikrofonu, kamerası ve yayını 10 saniyede bir yenilenir.
- **Önizleme** · Karşılama, kayıt paneli, destek paneli, seviye, doğum günü, rapor, market ve üye kartları dahil 19 mesajı tek sayfada, seçtiğin üyeyle gör.
- **Yazarken önizleme** · Mesaj, oylama, etkinlik, çekiliş, uyarı, özel mesaj, başvuru yanıtı, talep yanıtı, duyuru, market ürünü ve kurulum formları göndermeden önce Discord’daki görünümünü gösterir.
- **Üyeler** · Avatarlarda durum noktası, listede Aktif ve Çevrimdışı filtreleri var.
- **Düzeltmeler** · Çekiliş penceresinde sıfır olan alanlar artık boş açılmaz. Aramadan başka bir ayar grubuna geçince kaydedilmemiş değişiklik uyarısı takılı kalmaz.

## 12.4.0

- **Yeni tanıtım sitesi** · Rulet, blackjack, poker, slot, zar, yazı tura ve çark tarayıcıda oynanır. Kurallar ve ödeme oranları Discord’dakiyle aynıdır. 500 deneme coin’i yalnızca tarayıcıda durur, Discord bakiyesini etkilemez.
- **Deneme sohbeti ve isim rengi** · Ziyaretçi komut yazıp botun örnek kartını görür, 24 renkli paleti kendi adıyla dener.
- **Güncel ekranlar** · Web panelinin yedi masaüstü ve üç telefon görüntüsü örnek verilerle yenilendi. Görseller WebP oldu, ana sayfa artık 2 MB’lık maskot dosyasını indirmez.
- **WordPress eklentisi 2.0.0** · `[hasan_basri_oyun oyun="rulet"]` yalnızca oyun salonunu, `[hasan_basri menu="hayir"]` menüsüz sayfayı ekler.

## 12.3.0

- **İstatistikler sayfası** · Web panelinde ses, mesaj ve kanal liderlerini gün, hafta, ay, yıl veya tüm zamanlar için incele. 29 ölçüt, yoğun saatler, seste birlikte olan üyeler, emojiler ve komutlar var. Üyenin adına basınca hangi kanalda ne kadar kaldığı açılır. Liste CSV olarak iner.
- **/istatistik** · Dönem ve üye seçilebilir. Üye kartı kanal kanal ses süresini ve mesaj sayısını gösterir. Göremediğin kanallar listelenmez.
- **Yıl özeti için kayıt** · Üye, kanal, gün ve saat bazındaki sayılar kalıcı olarak saklanır. Mesaj metni kaydedilmez. Kayıt bu sürümle başlar, **Ayarlar → Ayrıntılı istatistik** ile durdurulabilir.

## 12.2.0

- **Üyeler** · Web panelinde üyeleri ada veya duruma göre bul. Üye kartında sicil, rol, seviye, coin ve davet bilgileri tek ekranda durur. Uyarma, susturma, atma, yasaklama, not, takma ad, ses, süreli rol, coin, XP ve özel mesaj işlemleri buradan yapılır.
- **Başvurular** · Bekleyen üyelik başvurularını panelden onayla, reddet, düzeltme iste veya üstlen.
- **Destek talepleri** · Görüşmeyi panelden oku ve yanıtla. Talebi yetkiliye ver, konusunu değiştir, uzat veya kapat.
- **Çekilişler** · Panelden çekiliş aç, düzenle, ek şart koy, bitir ve yeniden kazanan seç.
- **Kanallar ve mesajlar** · Kanalı kilitle, yavaşlat veya temizle. Mesaj, oylama ve etkinlik gönder. Seste kimlerin olduğunu gör.
- **Kurulum** · Roller, kayıt, loglar, koruma, destek, seviye, davet, doğum günü, özel oda, sayaç ve komut erişimi ayarları tek sayfada toplandı.
- **Telefon ve hız** · Telefonda alt menü ve bekleyen iş sayıları görünür. **Ara** düğmesi veya ⌘K ile üye, ayar ve sayfa bulunur. Sayılar 30 saniyede bir yenilenir.
- **Oturum** · İşlem yaptıkça panel oturumu uzar. İşlem yapmazsan 15 dakikada, her durumda 8 saatte kapanır.

## 12.1.0

- **Ortak kart teması** · Profil, cüzdan, grafik, yıl özeti, doğum günü, turnuva, renk paleti ve casino görselleri seviye kartının koyu panel ve açık mavi düzenine geçti. Üyenin `/kart` ile seçtiği tema, çerçeve, zemin ve renkler çalışmaya devam eder.
- **Daha anlaşılır bilgiler** · Profilde seviye, coin, seri ve rozet ayrı kutularda durur. Grafik toplamı ve en yüksek günü yazar, ses süresini saniye yerine saat ve dakikayla gösterir. Seviye atlama kartı sonraki seviyeye kalan XP'yi yazar. Doğum günü ve yıl özeti kartlarında üyenin avatarı görünür.
- **Kart renkleri** · Discord kartlarının şeritleri tek palete indi. Mavi bilgi, yeşil başarılı işlem, turuncu uyarı, kırmızı hata ve ceza, altın ödül anlamına gelir.
- **Yazı tipi** · Görseller her sunucuda aynı görünen Inter yazı tipini kullanır.

## 12.0.3

- **Karşılama ve veda kanalları** · `/karşılama` ve web panelindeki **Kanal izinlerini ayarla** düğmesi karşılama kanalını herkese, veda kanalını yalnızca Üye rolüne ve yetkililere açar. Yazma izinleri ve diğer rollerin erişimi korunur.
- **Üye kartları** · Katılma, ayrılma, takma ad ve kayıt kartları mesaj kartlarıyla aynı düzene geçti. Üyenin adı ve resmi başlıkta, bilgiler simgeli üç sütunda durur. Yeni hesaplar üstte uyarıyla, yasaklamalar kırmızıyla görünür.

## 12.0.2

- **Mesaj kartları** · Silinen ve düzenlenen mesaj kartlarında yazar, kanal, zaman ve kimlik bilgileri üç sütunda yan yana durur.

## 12.0.1

- **Geri sayım** · `/günlük` ve `/çalış` kalan süreyi saat, dakika ve saniye olarak canlı gösterir. Ödülü alınca da sonraki zaman yazar. `/bakiye` kalan süreyi saat ve dakika olarak gösterir.
- **Simgeler** · `/yardım` kırmızı soru işareti, **Kapat** kırmızı çarpı kullanır. Her komutun kendine ait, konusuna uygun bir simgesi var. Koyu temada görünmeyen simgeler değişti.
- **Açıklamalar** · 100 komutun açıklaması denetlendi. Aktif üye sayacı örneği düzeltildi, eksik kalan seçenekler eklendi.
- `/doğumgünü` bugünü Türkiye saatine göre hesaplar.
- **Mesaj logu** · Bir yetkili önbellekte olmayan eski bir mesajı sildiğinde iki kart yerine tek kart gelir. Yazar ve silen yetkili bu kartta görünür.

## 12.0.0

- **Yetkili koruması** · `/korumaayar yetki_al:True` ile kısa sürede çok sayıda silme, atma veya yasaklama yapan yetkilinin rolleri alınır. Kurucuya **Yetkileri geri ver**, **Yasakla** ve **Silinenleri geri kur** düğmeleri gelir. İlk kurulumda kapalıdır.
- **Silinenleri geri kurma** · Silinen kanal ve rollerin ayarları 7 gün saklanır. İzinler, sıra, rol üyeleri ve bağlı bot ayarları yeni kopyaya taşınır. Mesajlar geri gelmez.
- **Toplu giriş** · `/baskın sustur:60` eşik aşıldığında ve sonraki 10 dakikada katılan, 7 günden yeni hesapları susturur.
- **Görevler** · Üç galibiyet görevi yerine her üyeye mesaj, ses, ekip, etkinlik ve oyundan her gün üç görev gelir. Haftalık sandıkta görevler de sayılır.
- **Market** · Kurucu panelden süreli rol, özel renk ve unvan satar. Stok ve satış süresi belirleyebilir. Rol verilemezse ücret iade edilir.
- **Turnuva** · Oyuncular sonucu bildirir, rakip onaylar, anlaşmazlık yetkiliye gider. Takım kadrosu, maç odaları, üçüncülük maçı, görsel eşleşme tablosu ve `işlem:düzelt` eklendi.
- **Destek** · Kapanan talebin dökümü özel destek loguna eklenir, üyeye özel mesajla yıldızlı puanlama gider. `/destekraporu` ilk yanıt süresini gösterir. Döküm panelden kapatılabilir.
- **Ekip arama** · Oyun rolünü etiketleme, süre uzatma, liderlik devri, kadro dolunca bildirim ve **Aynı ekiple tekrar** eklendi.
- **Uyarılar** · Kademelere sunucudan çıkarma ve yasaklama eklendi. `/cezalar geçerlilik:30` eski uyarıları saymaz.
- **Özel oda** · Oda adı, sınırı, erişimi ve davetli arkadaşlar sonraki odada hatırlanır.
- **Etkinlik** · **Katılacağım** diyenler başlangıçtan 15 dakika önce etiketlenir.
- **Web paneli** · Yeni **Sunucu sistemleri** sayfası koruma, uyarı, market, turnuva, yayın bildirimi, yıldız panosu ve talep dökümünü yönetir.
- Ekip ilanında yedek kadro açıklamasının görünmemesi düzeltildi.
- **Site filtresi** · `/filtre nsfw:kaldır` artık yetişkin sitelerinin yanında kaçak bahis, korsan ve sahte Discord/Steam sitelerini de kaldırır. GIF ve diğer bağlantılar serbesttir, yaş kısıtlı kanallar muaftır.
- **Bot durumu** · Oynuyor, Dinliyor, İzliyor, Yarışıyor, Yayında ve özel durum için en fazla 10 ekran hazırla. Birini sabitle veya hepsini 1–60 dakikada bir sırayla göster. Eski durum metnin otomatik aktarılır.
- Ekranlar `/botbilgi düzenle:True` kartından ve web panelindeki **Bot durumu** sayfasından canlı önizlemeyle düzenlenir. `/botbilgi tür:Oynuyor metin:Valorant` ekranı hemen gösterir.
- **Turnuva** · `/turnuva` ile düğmeli kayıt, otomatik kura, eşleşme tablosu ve isteğe bağlı Basri Coin ödülü.
- **Yayın bildirimi** · `/yayınbildir` yeni YouTube videolarını ve Twitch yayınlarını seçilen kanala duyurur.
- **Uyarı kademesi** · Kurucu `/cezalar uyarı:3 dakika:60` ile belirli sayıda uyarıda otomatik susturma tanımlar. İlk kurulumda kapalıdır.
- **Yıldız panosu** · `/topluluk işlem:pano-ayar` ile yeterli ⭐ alan mesajlar seçilen kanala taşınır.
- `/etkinlik` Discord Etkinlikler’e de eklenir. Açıklama, süre, ses kanalı ve haftalık tekrar seçilebilir.
- `/oylama` en fazla altı seçenek, 1–168 saat süre ve çoklu oy destekler.
- Discord’un 100 komut sınırı nedeniyle `/destekrol` artık `/destekayar` içinde (kategori, rol), `/davetödül` ise `/davetayar` içinde (ödül). Kayıtlı ayarlar korunur.
- Üyeye sağ tıklayıp **Uygulamalar** menüsünden profili ve sicili açabilir, uyarı verebilirsin. Uyarı ve sicil moderatör yetkisi ister.
- Mesaja sağ tıklayıp **Yetkiliye bildir** ile şikâyet gönderilebilir. Bildirimler moderasyon loguna düşer.
- /seviye, /sıralama, seviye atlama ve katılım/ayrılma kartları koyu zeminli, avatarlı yeni görünüme geçti.
- /sıralama ilk on kişiyi avatarlarıyla tek görselde gösterir. Dosya Ekle izni yoksa metin listesi kullanılır.
- Yazılı komut kartları sadeleşti: üstteki bot ve komut satırı ile sürümlü alt bilgi kaldırıldı.
- Moderasyon sonuçları üyenin avatarını, sebebi, yetkiliyi ve dosya numarasını ayrı alanlarda gösterir. Uyarı DM’i de karta geçti.
- Hata kartları kırmızı, bekleme uyarıları turuncu şerit kullanır.
- Karşılama mesajı ve katılım DM’si artık her yeni üyeye bir kez gönderilir.
- `{davet_eden}` ve `{davet_sayısı}` veda mesajında da çalışır. Karşılama, davet kaydı tamamlanmadan gönderilmez.
- Web panelinde modüller kategorilere ayrıldı. Her modülün anahtar, ayar, ilgili sayfa ve komut listesi içeren kendi sayfası var.
- Modül tek dokunuşla açılır. Kapatırken onay istenir.
- Kaydedilmemiş değişiklikler alt çubukta gösterilir. Kaydetmeden veya vazgeçmeden başka sayfaya geçilmez.
- Koruma ve gizlilik seçenekleri Genel bakış’tan Ayarlar’a, mesaj başına XP Seviye modülüne taşındı.

## 11.0.0

- Karşılama, veda, katılım ve onay DM’leri ile sunucu tanıtımı Discord’dan ve kurucu panelinden ayrı ayrı yönetilebilir.
- Yedi tema, özel arka plan, yazı ve çerçeve renkleri, canlı örnek ve kurucuya test DM’si eklendi.
- İstatistik kanalları ve salt okunur sunucu tanıtımı isteğe bağlı kurulabilir.
- /karşılama artık boş çalıştırıldığında editörü açar. Mesajları kapatmak için ilgili türün Etkin seçimini kaldır.

## 10.2.0

- Kurucu panelinden seçilen kanallarda 23 metin komutu etkinleştirilebilir. İlk kurulumda kapalıdır.
- İki ön ek, özel kısayollar, Türkçe harf alternatifleri, yazım önerileri ve komut başına açma seçeneği eklendi.
- Kişisel sonuçlar tek kullanımlık düğmeyle açılır. Ping doğrudan yanıt verir. Kartlar varsayılan olarak 60 saniye sonra silinir.
- Slash ve metin kullanımları botun çalışma süresi boyunca sunucu bazında ayrı sayılır.

## 10.1.0

- Discord komut kartları bölüm renkleri, yeni simgeler ve ortak başlıklarla güncellendi.
- /yardım örnekleri kod bloğunda gösterilir. /panel ve /ayarlar etkin sistem ve bağlı kanal oranlarını özetler.
- /sunucubilgi, profil, cüzdan, casino, kayıt kurulumu ve filtre kartları yeniden düzenlendi.
- Kişisel kartlarda Kapat düğmesi nötr renkte. Onay gerektiren işlemler ayrı bir uyarı kartında gösterilir.

## 10.0.0

- Kurucu paneline sayfa araması, otomasyonlar, güvenlik kontrolleri ve son çalışma sonuçları eklendi.
- Log merkezine tarih ve üye filtreleri, inceleme notları ve kart bağlantıları eklendi.
- Not defteri son beş metin sürümünü şifreli saklar. Önceki metin düzenleme alanına alınabilir.
- Destek ekranı ilk yanıtı bekleyen talepleri gösterir. Profilde aktiflik serisi ve yeni hedefler yer alır.
- Ekip ilanlarında hazır durumu, panelde ses odaları ve haftalık ekonomi özeti gösterilir.

## 9.1.0

- Web panelinde AutoMod bölümünden her kural için muaf rol ve kanalları seçip kaydet. Davet filtresi sunucunun etkin davetlerini üç bağlantı biçiminde eşitler. Elle eklenen istisnalar korunur. Discord’un 100 giriş sınırına sığmayan kodlar eklenmez.
- Hasan Basri’nin engellediği ilk mesajda DM ile uyarı gönderilir. Aynı üyenin 24 saat içindeki tekrarında varsayılan 5 dakika susturma uygulanır. Panelde yalnızca uyarı veya 1, 5, 10, 30, 60 dakika seçilebilir. Mevcut susturma ve ceza limitleri korunur.
- Özel automod-log kanalında ihlal kartları, kurucu panelinde son 7 günün sayıları ve en yeni 30 olay bulunur. Metinler mesaj önbelleği, gizlilik ve saklama ayarlarına bağlıdır. Discord kanalındaki kartlar ayrıca silinene kadar kalır.

## 9.0.0

- Discord komutları global kaydolur. Yalnızca izinli sunucularda çalışır. Sunucuya özel Discord komut izinlerini geçişten sonra kontrol et.
- Kurucu, web panelindeki AutoMod bölümünden spam, davet, kelime ve etiket filtrelerini yönetir. Bot için Sunucuyu Yönet gerekir. Tek sunuculu canlı kurulumda ilk bağlantıda yer varsa kapalı davet kuralı oluşturulur. Etkinleştirilene kadar mesaj engellemez.
- `/botbilgi` → Profili düzenle ile etkinlik türünü seç. Birden fazla satır yazarsan her beş dakikada bir değişir. `{üye}`, `{ses}`, `{sunucu}` ve `{sürüm}` kullanılabilir.
- `/hatırlat işlem:notlarım` kurucuya not kanalı açar. Yöneticiler kanalı görebildiği için notları düğmeyle gir. Notlarım sayfasından düzenle, tarihe göre süz veya tamamla. Tarihler İstanbul saatindedir. DM sadece not numarasını bildirir.
- Not metinleri şifrelidir. Veritabanının yanındaki `bot.notes.key` dosyasını ayrı ve güvenli yedekle. Anahtar kaybolursa notlar okunamaz. Markdown dışa aktarımları düz metindir. Destekleyen tarayıcılarda Obsidian klasörüne tek yönlü aktarım, açık oturumda not listesini güncelledikçe yenilenir. Dosya elle değişirse aktarım durur.

## 8.0.0

- `/panel görünüm:Haftalık` ile etkinliği, `/panel görünüm:İşlem geçmişi` ile ayar değişikliklerini incele. `/panel denetim:True` izinleri ve log hedeflerini denetler.
- `/panel özet:Haftalık` pazartesi 09.00 TSİ itibarıyla kurucuya önceki yedi günün özetini gönderir. Günlük ve Kapalı seçenekleri de var. DM kapalıysa o gün tekrar denenmez.
- `/profil zemin:Dalgalar` ile arka plan seç. Başka bir üyenin profilinde bir kez teşekkür edebilirsin.
- `/casino oyun:poker` ile beş kart al. Değiştireceklerini tek seferde seç veya elini koru. 15 dakika hareketsizlikte bahis kaybedilir. Yarım kalan el için `/casino` kullan. Sınırlar menüsünde 1–168 saatlik mola başlatabilirsin. Başlayan mola kısaltılamaz.
- Web panelinin İşlem merkezinde log türünü uygun özel kanala sürükle veya listeden seç. Kurucu açık destek taleplerine yanıt verebilir, Kayıtsız rolünü otomatik atamayı açabilir ve Üye altındaki ek izinsiz rolleri yönetebilir.
- Geri dönüş noktası mevcut kanal adlarını, botun altındaki yönetilmeyen rol adlarını ve bu rollere ait mevcut kanal izinlerini kapsar. Her farkı ayrı onayla. Silinen nesneler ve kaldırılmış izin satırları yeniden oluşturulmaz.
- Etkinlik sayaçları v8 ile başlar. Mesaj sayısı kanal ve saat bazında, mesaj yazan üyelerin kimlikleri gün bazında tutulur. Sayaçlar mesaj metnini içermez. Yaklaşık 31 gün sonra temizlenir. Ses süresi odadan çıkıldığı güne yazılır. BC toplamı saatlik örneklenir.
- Toplu silme ve kritik rol izin değişiklikleri için uyarılar eklendi. Kişisel ekranlarda eşzamanlı işlemler engellendi.

## 7.0.0

5.8.0 sonrasındaki değişiklikler tek sürümde toplandı.

- Profil ve ekonomi — `/profil`, sekmeli üye kartı, hediye unvanlar ve CSV hesap dökümü.
- Casino — animasyonlu slot, çark ve tek dağıtımlı poker. Kişisel bahis ve günlük kayıp sınırları, sunucu bahis tavanı ve 30 günlük tur geçmişi.
- Moderasyon — kurucu için isteğe bağlı `/sustur karantina:True`. Önceden oluşturulmuş boş Karantina rolü gerekir.
- Loglar — Türkçe arama, mesaj sürümleri, indirme ve gönderim hatası istatistikleri.
- Destek — notlar, HTML dökümü, ilk yanıt ölçümü ve 30 gün içinde bağlantılı yeni talep açma.
- Kurucu paneli — İşlem merkezi, yanıt tarzı, mesaj önbelleği süresi (1–7 gün), yapı dışa aktarma ve mevcut kanalların kayıtlı adlarını tek tek geri yükleme. Silinen kanallar ve izinler geri yüklenmez.

## 5.8.0

- Günlük yönetici raporları, kanal hareketleri ve kategori istatistikleri eklendi.

## 5.7.0

- /logara ile yetki denetimli arama, sayfalama, sicil, not ve aktif ceza işlemleri eklendi.

## 5.6.0

- /log ile kanal, filtre, test, bağlantı ve rapor ayarları tek merkezde toplandı.

## 5.5.1

- İsteğe bağlı yedi günlük SQLite önbelleği ve son 20 mesaj sürümünü görüntüleme eklendi.

## 5.5.0

- Mesaj farkları, olay renkleri, üyelik sayaçları ve ses oturumu hareketleri eklendi.

## 5.4.0

- Kurucu /ismimkur ile izinleri boş İsim Değiştirme rolünü oluşturabilir. Rolü olan üyeler /ismim ile 24 saatte bir kendi adını değiştirebilir veya sıfırlayabilir. Mevcut ön ek korunur, küfür ve bağlantılar denetlenir.

## 5.3.0

- Casino son 10 eli ve net sonucu gösterir. Blackjack için el başlatma onayı ve süre sonu takibi eklendi.
- Önbellekte eski metin yoksa izin verilen düzenlemelerde yeni metin gösterilir.
- Panel son komut sürelerini ve beklenmeyen hata türlerini sunucuya göre gösterir. Bu ölçümler yeniden başlatmada sıfırlanır.

## 5.2.0

- Özel kanallar, botlar ve webhook’lar dahil önbellekteki tekil silme ve düzenlemelerin tam metni yetkili loguna gider. **NSFW içerik göster** varsayılan olarak kapalıdır ve yalnızca metni kapsar. Kart sınırı aşılırsa tam metin için Dosya Ekle izni gerekir. Log erişimi olanlar kaynak kanalı göremeseler de metni okuyabilir. Discord ve web panelinden yönetilir.

## 5.1.0

- Mesaj önizlemesi bağlantı ve etiketleri maskeler. Parola veya token şüphesinde alıntının tamamını gizler.
- Takma ad, manuel timeout ve yasak kaldırma kartlarına Discord denetim bilgileri eklendi. Rol ve takma ad değişiklikleri üç saniyelik eşleştirme penceresinde tek karta indirilir.
- Log gönderim hatalarında kanal ve hata kodu kaydedilir. Discord en fazla 30 saniyelik bekleme bildirirse 429 yanıtından sonra bir kez daha denenir.


- Parametresiz `/kayıtkur` ile kurucu rol ve kanalları denetleyebilir, eksikleri oluşturabilir, izinleri onarabilir ve kayıt panelini yayımlayabilir. Yeni gelenlere Kayıtsız rolü verme seçeneği eklendi.

- Otomatik sayaç logları varsayılan olarak sessiz. Sunucu sahibi kartlardan kanal bazlı filtre ekleyip /ayarlar üzerinden geri alabilir. Yönetim paneline çevrimiçi ve toplam üye grafikleri eklendi.

- Üye giriş ve çıkış kartlarında hesap yaşı, roller, kayıt kararı, yetkili ve davet eşleşmesi gösterilir. Önbellekte olmayan çıkışlar da işlenir.
- Log kartlarına zaman, profil ve olaya özgü ayrıntılar eklendi. Güvenlik bildirimleri kalkan simgesi taşır.

## v5.0.0

Bu sürümde birleştirilen geliştirmeler

- **4.4–4.5** · İsim rengini uygulamadan önce önizle, favorilerine ekle. Kurucu özel renkleri web panelinde yönetebilir.
- **4.6** · `/panel denetim:True` ile rol, izin ve log hedeflerini kontrol et. Web panelinden servis geçmişini incele.
- **4.7** · Duyuru şablonları, haftalık tekrar ve erken etkinlik bildirimi eklendi.
- **4.8** · `/envanter` ile tema ve unvan seçimi, `/görev` ile zafer hedefleri eklendi.
- **4.9** · Dolu ekipleri takımlara ayırma ve haftalık karşılaştırma eklendi.
- **5.0** · Duyuru kuyruğu indekslendi. Yardım ve kullanım kılavuzu güncellendi.

## v4.3.0

- Mobil tanıtım sitesi, örnek komutlar ve Discord ile sunucu sahibi girişi eklendi. HTTPS kurulumu isteğe bağlıdır.
- Denetim kartları işlem zamanı, hedef kimliği, gerekçe ve Discord'un sağladığı değişiklikleri gösterir.
- Kayıt formu ve başvuru paneli zorunlu ve opsiyonel alanları belirtir. İsim rengi seçenekleri 24'e çıktı.

## v4.2.0

- /filtre ayarları değiştirmeden açılır. Yetişkin sitesi denetimi yalnızca alan adlarını inceler. Yerel görüntü modeli ve bağımlılıkları çıkarıldı.
- Profil ve seviye kartlarında ilerlemeye göre renk değiştiren cam çubuk kullanılır.
- /temizle uzun işlemlerde canlı görünümü yeniler ve son sonucu gösterir.
- Kayıt paneli ve kanal açıklamasına başvuru rehberi eklendi. İsim rengi formda seçilip /kayıt ile değiştirilebilir.

## v4.1.0

- Kurucu panelinde dokunmatik 24 saat grafikleri, disk eğilimi ve komut bazında medyan süreler gösterilir.
- Discord kartları renkli göstergeler, Türkçe servis durumları ve dört webhook simgesi kullanır. Sistem özeti her gün İstanbul saatiyle 09.00 sonrasında gönderilir.
- GitHub Actions üzerinden isteğe bağlı dış erişim kontrolü ve main güncellendiğinde production onayına giden yayın akışı eklendi.

## v4.0.0

- Manuel Actions yayını için korumalı ortam, bağımlılık taraması ve yalnızca onaylı main SHA’sını kabul eden ayrıcalıksız kurulum eklendi.
- Yeni systemd oturumu ve Discord hazırlığı doğrulanamazsa önceki sürüme geri dönülür. Veritabanı otomatik geri sarılmaz.
- Canlı yayın ve harici hedefler opt-in kalır. [Kurulum ve geri dönüş](docs/entegrasyonlar.md)

## v3.9.0

- /ayarlar menüsüne sistem sağlığı, hedef testi ve bildirim eşikleri eklendi.
- Özel operasyon kanalları için önizlemeli kurulum, GitHub Actions bildirimleri, yapılandırılabilir yedek bütçesi ve isteğe bağlı Restic aktarımı eklendi.

## v3.8.0

- Bağımsız systemd izleyicisi, sınırlı bildirim kuyruğu, SSH ve hata sayaçları eklendi.
- Discord webhook gönderimleri için hedef doğrulama, hız sınırları, kontrollü tekrar deneme ve mention engeli eklendi. Hedefler varsayılan olarak kapalıdır.

## v3.7.0

- Tek sunucu varsayılan oldu. Çoklu kurulumlarda güncellemeden önce `ALLOW_MULTIPLE_GUILDS=1` ayarla.
- Kurucu için /ayarlar menüsüne salt okunur yetki denetimi eklendi.
- Bot günlüklerinde sır maskeleme, Git indeksinde özel dosya kontrolü ve kurulumdan önce SQLite yedeğini açma provası eklendi.

## v3.6.0

- Web panelindeki Sunucu sekmesi disk, yedek, işlemci, RAM, trafik ve Discord yanıt sürelerini gösterir. 6 GiB altına düşen boş alan bot loguna bildirilir.
- Kurucu eski yayın paketlerini önizleyip temizleyebilir. SSH için aynı kuralları kullanan hb-temizle eklendi.
- Profildeki haftalık sorgular üyeyle sınırlandı. Avatar indirmeleri kısa süreli önbellekle azaltıldı.

## v3.5.0

- Ses kanalına giriş ve oda değişimi bildirimleri tek çıkış kartında birleştirildi. Kartta oda bazında süre, toplam süre ve üye profili gösterilir.
- Bot bağlantı kartlarına saniye hassasiyetinde zamanlar ve önceki kaydın bulunmadığı durumlar için açıklama eklendi. Geç hazır olan sunucularda bağlantı bildirimi tamamlanır.

## v3.4.0

- Bot loguna çevrimdışı ve yeniden bağlantı kartları, kesinti süresi ve systemd duruş bildirimi eklendi.
- Mobil panelde navigasyon, dokunma alanları, filtreler ve onay ekranı güncellendi.
- README, proje tanıtımı ve teknik mimariye göre düzenlendi.

## v3.3.1

- `/temizle` eski mesajları kimlikleriyle siler. Sabitlenenler liste üzerinden kontrol edilir ve sabitleme olayı geldiğinde liste yenilenir.
- Önizlemede toplu ve tekli işlem sayıları, ilerlemede tekli silme tahmini, sonuçta ayrı tarama, onay ve silme süreleri gösterilir.

## v3.3.0

- Bot koduna Türkçe işlev açıklamaları, web paneline bakım notları eklendi.
- Geliştirme örnekleri, mimari şema ve SQLite veri sözlüğü eklendi. Komutlar ve ödül kuralları aynı kaldı.

## v3.2.0

- Discord sunucu etiketi ve ∮ simgesi için birbirinden bağımsız tek seferlik ödüller eklendi. Mevcut üyeler de otomatik taranır.
- Ödeme kaydı, bakiye ve bonus XP tek veritabanı işlemiyle güncellenir. Profilin Rozetler sekmesi iki ödülün durumunu gösterir.

## v3.1.0

- Kurucu için `/temizle` menüsü, 11 kapsam, çift onay, ilerleme ve durdurma desteği eklendi.
- Sayı seçiminde incelenen aralık korunur. Sabitlenmiş mesajlar ve seçimden sonraki mesajlar atlanır. Eski iletiler tek tek işlenir.
- Temizlik işlemi için özet log oluşturulur. Mevcut `adet` parametresi kullanılabilir.

## v3.0.0

Bu sürümde birlikte yayımlanan geliştirme aşamaları

- 2.2 • Beş sekmeli profil, avatar, animasyon, renk ve unvan desteği
- 2.3 • Banka, hediye, indirim, günlük bonus ve dönemsel kazanç listesi
- 2.4 • Aylık kürsü arşivi, sezon rolleri ve sandık koleksiyonu
- 2.5 • Kalıcı oyun ilanları, hazır kontrolü, yedekler ve takım odası
- 2.6 • Haftalık karşılaştırma, saatlik yoğunluk ve kanal istatistikleri
- 2.7 • Unicode spam kontrolü, rol farkı ve isteğe bağlı metin önizlemesi
- 2.8 • Üye arama, kayıt dizini, yayın planlama ve OAuth2 ile sınırlı moderatör görünümü
- 2.9 • Sağlık ölçümleri, haftalık rapor, ayrı hazırlama adımı ve geçiş testleri

## v2.1.0

- [Yetişkin içerik denetimi](docs/icerik-denetimi.md) için isteğe bağlı izleme ve kaldırma modları, yerel görsel modeli ve özel moderasyon bildirimleri eklendi.
- İçerik incelemeleri, DM üzerinden itiraz ve doğrulanmış tekrarlar için ayrı yaptırım seçeneği eklendi.
- [Sunucu kuralları](docs/kurallar.md) iki mesaj halinde hazırlandı.

## v2.0.2

- Tekli ve toplu silme kayıtları mesaj içeriği izninden ayrıldı. XP, filtre ve içerik düzenleme takibi mevcut ayarlarını korur.
- Kurucu, `/ayarlar` içinden [eksik log hedeflerini](docs/kullanim.md#log-kanalları) önizleyip topluca bağlayabilir.

## v2.0.1

- Dosya Ekle izni açıkken `/kullanıcıbilgi` komutunun profil görselini gönderememesine yol açan hata giderildi.
- Profil, seviye, yıl özeti, grafik ve QR komutlarının dosya gönderme yolları için testler eklendi.

## v2.0.0

[Kurulum, komutlar ve geçiş](docs/v2.md) · 100 komut, 25 yardım konusu.

- Özel Oda 2.0 için kalıcı yönetim paneli, erişim, otomatik devir ve boş oda temizliği eklendi.
- Web paneline isteğe bağlı Discord OAuth2 doğrulaması, etkinlik grafikleri, XP ayarı ve işlem geçmişi geldi.

Bu pakette birleştirilen geliştirme aşamaları

- **1.9** · Öneri oylaması, etkinlik yanıtları ve kanal yıldız panosu.
- **1.8** · Düellolar, 4 ve 8 kişilik turnuvalar, aylık sezon sıralaması.
- **1.7** · Profil kartları, tema zeminleri, rozetler ve çerçeveler.
- **1.6** · Günlük ödül serisi, haftalık görevler, başarımlar ve sandıklar.

## v1.5.1

- `/bakiye` kartı günlük ödülün hazır olduğunu veya kalan süreyi ve alınabileceği saati gösterir. Dosya ekleme izni yoksa aynı bilgi metinle sunulur.

## v1.5.0

- 98 slash komutu ve 25 yardım konusu. [Uygulamalı geçiş rehberi](docs/v1.5.md).
- Yerel kurucu paneli, tek kullanımlık giriş, sunucu özeti, modül ve koruma ayarları.
- Hesap makinesi, QR kartı ve kaynak tarihli günlük kur özeti.

## v1.4.0

- Komut bazında ek rol ve kanal denetimi, ayarlanabilir toplu giriş eşiği ve acil durum.
- Onaylı takma ad düzenleme ve ses kanalı yönetimi.

## v1.3.0

- XOX, Sudoku, 10×10 mayın tarlası, iki zarın toplamı, para animasyonu ve günlük görev.

## v1.2.0

- Özel kart renkleri ve 7 veya 30 günlük kişisel ve sunucu aktivite grafikleri.

## v1.1.0

- Profil ve avatar görünümü, sayfalı sıralama, karşılama mesajları, otomatik kozmetik rol ve kalıcı hatırlatıcılar.

## v1.0.1

- Aktif ve toplam insan üye sayısını aynı ses kanalında gösteren beş dakikalık sayaç eklendi.

## v1.0.0 – 18 Aralık 2026

- 85 komut. Kayıt kurulumu, platform seçimi, özel oda paneli ve denetim limitlerine bağlı acil durum eklendi.
- Talep devri, dışa aktarma, süreli üstlenme, puanlama, çekiliş şartları, yeniden çekim ve davet ödülleri eklendi.
- Kart marketi, envanter, işlem geçmişi, düğmeli oyunlar, canlı durum sayaçları ve doğum günü kartı eklendi.
- Disk uyarıları, veritabanı geçiş provası ve Discord eşitlemesini denetleyen yayın kontrolü eklendi.

## v0.6.0 – 18 Aralık 2026

- 13 sistem için kurucu paneli, 30 yeni komut ve kalıcı Discord bileşenleri eklendi.
- Destek, çekiliş, oyun, davet ve rol işlemleri için SQLite kayıtları eklendi.
- Yeni mesajların XP değeri önceki puanları değiştirmeden ayarlanabiliyor.
- [Kurulum, yetkiler ve saklama süreleri](docs/topluluk.md) belgelendi.

## v0.5.1 – 18 Aralık 2026

- macOS için baslat.command eklendi. İlk çalıştırmada eksik ayar dosyası oluşturulur. Mevcut ayarlar korunur.
- Windows’tan Mac’e geçiş ve SQLite verilerinin taşınması belgelendi.

## v0.5.0 – 18 Aralık 2026

Bu sürüm, v0.2.0 sonrasında geliştirilen özellikleri Hasan Basri Bot adıyla bir araya getiriyor.

### Üyeler
- `/kayıt` ile başvuru yapabilir, bekleyen başvurunu geri çekebilir ve sonucunu görebilirsin.
- `/seviye` ve `/sıralama` ile mesaj ve ses etkinliğinden kazandığın XP'yi takip edebilirsin. Yıllık özet kartı da eklendi.
- `/yardım` menüsü rolüne uygun komutları kategorilere ayırıyor.

### Sunucu yönetimi
- `/kayıtpaneli` ile kalıcı başvuru paneli yayımlanabiliyor. Yetkililer `/kayıtlar` üzerinden talepleri inceleyebiliyor.
- `/ayarlar` ile yedi olay türü için ayrı kayıt kanalları seçilebiliyor.
- Aynı veri klasöründe ikinci bot örneğinin açılması engellendi. Windows'ta botu kapatmak için `durdur.bat` eklendi.

### Güncelleme
- Python paketi ve Docker Compose projesi `hasan-basri-bot` adını kullanıyor. Önceki Compose projesinin veri birimi yeni adla otomatik bağlanmayabilir. Başlatmadan önce mevcut SQLite verisini yedekle ve birim eşlemesini kontrol et.

## v0.2.0

- Moderasyon, koruma ve topluluk komutları ayrı modüllere taşındı. Türkçe komutlar eklendi.
