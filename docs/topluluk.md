# Hasan Basri Bot 2.0.0 • Topluluk rehberi

[Web paneli, yeni komutlar ve kullanım örnekleri](v2.md)

Kurucu önce `/kurulum` ile moderatör ve üye rollerini seçer. `/panel` yalnızca
kurucuya görünür. Kategori seçimi komutları, hızlı işlemleri ve ek özellik
anahtarını gösterir. Mevcut temel komutlar kendi ayarlarını korur.
`/yardım` kullanıcının yetkisine göre komutları listeler.

## İlk deneme

Ayrı Discord uygulaması ve test sunucusu kullan. Başlangıçta yeni paneli özel
bir kanalda dene. Üye takibi için ENABLE_EVENTS=1 ve Discord'da Server Members
Intent, mesaj filtreleri için Message Content Intent gerekir. Uygulama için
Administrator verme. Kullanılacak özelliklerin izinlerini ayrı tanımla.

| Sistem | Kurulum ve kullanım |
|---|---|
| Seviye | `/xpayar` ile yeni mesajların puanını (1–100), muaf rolü ve seviye duyurusunu ayarla. `puan_kanalı` ve `puan_açık` bir kanalda puan kazanımını açıp kapatır. Yazmadığın ayar değişmez, `kaldır` muaf rolü veya duyuru kanalını siler. Şablonda {üye} ve {seviye} kullanılabilir. `/seviyeödül` ile seviye, mesaj sayısı, ses dakikası veya boost (eşik 1) için ayrı kozmetik roller seç. `/kart` yedi tema ve üç özel renk alanı sunar. |
| Çekiliş | Panelden form aç veya `/çekiliş` ile ödül, dakika, kazanan sayısı, limit, rol ve XP gir. `/çekilişyönet` ile listele, mesaj kimliğinden katılımcıları incele, düzenle, bitir veya iptal et. Yeni şartlar sonraki katılımlara uygulanır. Kazananlı çekilişlerde yeniden çekim için aday kimlikleri yedi gün saklanır. |
| Kayıt | `/kayıtpaneli` ve `/kayıtlar` mevcut akışı yönetir. `/kayıtraporu` onay sayısına göre yetkilileri sıralar. Üye seçildiğinde son 15 başvuruyu gösterir. |
| Özel oda | Panelden giriş kanalını belirle. Onaylı üye giriş kanalına bağlanınca özel oda açılır. `/odapaneli` ile isim, limit, sahiplik ve erişim yönetilir. İsim ve limit sonraki odada da kullanılır. |
| Davet | `/davetayar` ile takibi, hedefi ve seçili üyenin bonusunu ayarla. Sunucuyu Yönet izni gerektirir. `/davetler` özet verir. Sayfa seçilince kendi davetlerini, yetkililer diğer üyelerin davetlerini görebilir. Eşzamanlı katılım, silinen veya tek kullanımlık bağlantılar nedeniyle sonuçlar tahminidir. |
| Log | Panelde Log ayarları üzerinden özel kanalı seç ve test et. Destek ve sunucu dahil dokuz hedef vardır. Discord denetim olayları için Denetim Kaydını Görüntüle izni gerekir. |
| Destek | `/destekkur` için mesaj, virgülle ayrılmış kategoriler ve 1–720 saat süre belirle. `/destekayar kategori: rol:` ile kategoriye ek yetkili ata. `/destek` veya menüden başvuru al. `/talep` ile üstlen, kilitle, aç, 24 saat uzat, önceliği değiştir, sesli destek aç veya kapat. Moderatörler ayrıca üye ekleyebilir, çıkarabilir ve kategori değiştirebilir. |
| Canlı sayaç | `/sayaç` seçili ses kanalının adını değiştirir. Üye, ses, bot, rol, tag ve boost ölçümleri yaklaşık 10 dakikada bir yenilenir. Her ölçüm için ayrı kanal kullan. Kaldır işlemi adı geri almaz. |
| Rol | `/roltanımla` ile onayla, `/roltanımla panel:True` ile menüyü yayınla. `/rolbilgi` yetkileri gösterir. `/rolyönet` süreli, rastgele veya toplu rol verir. Toplu işlemler onay ister ve en fazla 50 üyeye uygulanır. |
| Doğum günü | `/doğumgünü` ile gün ve ay kaydet. `/kutlama` ile kanal, {üye} içeren metin ve geçici rol ayarla. `/takvim` sıradaki 15 kutlamayı gösterir. |
| Koruma | Önce `/ayarlar koruma:True`, ardından `/filtre` ile emoji, büyük harf, bağlantı ve ek filtre muafiyetini ayarla. `/güvenlik` kanal, rol, emoji, webhook, yasaklama, atma ve bot ekleme hareketlerinde 60 saniyelik yetkili limitini izler. Aşımda uyarı gönderir. Otomatik yetki kaldırma veya Discord işlemini geri alma uygulanmaz. |
| Tag | `/tag` kullanıcı adında büyük/küçük harfe bakmadan metin arar. `/taglılar` eşleşmeleri listeler. Discord sunucu rozeti bu kurala dahil değildir. |
| Ekonomi | `/günlük` 24 saatte 50 sanal Basri Coin verir. `/bakiye`, `/transfer`, `/zenginler` sunucuya özeldir. `/casino` ile zar, yazı tura, blackjack veya rulet oyna. |

## Veri ve izinler

- Destek için Kanalları Yönet ve Rolleri Yönet gerekir. Yeni talep, kullanıcıya ve yetkililere açık özel kanal oluşturur. Discord yöneticileri de erişebilir. Tek kullanıcıya bir açık talep, sunucuya en fazla 50 talep tanımlıdır. **Varsayılan 48 saat sonunda veya kapatma onayında kanal ve içindeki mesajlar silinir.** Konuşma arşivi tutulmaz. Yetkili değişiminden önce ilgili talepleri kapat veya aktar.
- Rol otomasyonu için yalnızca üye rolünden aşağıda ve ek izni olmayan kozmetik roller kullan. Her otomasyona farklı rol ata. Süreli roller yaklaşık dakikada bir, tag, seviye ve doğum günü yaklaşık beş dakikada bir kontrol edilir. Ödül kuralını kaldırmak daha önce verilmiş kalıcı ödülleri geri almaz.
- Destek ve çekilişler yaklaşık 20 saniyede bir kontrol edilir. Discord erişim hatalarında günlükleri incele. Kayıtları yedeklemeden veritabanını değiştirme. Güncelleme yeni tablolar ve rank_daily.adjustment sütununu ekler. Mevcut XP geçmişi korunur.
- Çekiliş, destek ve rol paneli bileşenleri yeniden başlatmada kaydedilir. Yönetim ekranını tekrar açmak için /panel kullan. Yönetim ayarları, kural eşikleri ve bakiyeler sunucuya özeldir.

## Aktif ve toplam üye sayacı

`/sayaç` komutunda ses kanalını ve `aktif-toplam` türünü seç. Tüm botlar üyelerle aynı kurallara göre sayılır.
Çevrimiçi, meşgul ve boşta üyeler aktif kabul edilir. Çevrimdışı veya görünmez
üyeler sayılmaz. Ad örneği `🟢 Aktif Üye: 12`.
Tam üye listesi hazır olduğunda kontrol başlar ve beş dakikada bir yinelenir.
Ad değişmemişse Discord'a yazılmaz. Botun Kanalları Yönet izni olmalı.
Presence Intent ile üye olaylarını etkinleştir. İlk kurulumda
`sudo bash deploy/install.sh --active-channel KANAL_KİMLİĞİ` kullanılabilir.
Bu seçenek sunucuda ayrı bir counter.env dosyası oluşturur.
`/sayaç` ile kaldırılan sayaç yeniden başlatmada açılmaz.

## 1.0.0 kullanım örnekleri

- **Yönetim** — `/panel` komut önizlemesi, özel log kanalına test kaydı, anahtar sıfırlama ve yenileme sunar. Sıfırlama modülü yeniden açar. Eski ayarlar ve üye verileri korunur.
- **Koruma** — `/korumaayar` ile etiket, sekiz saniyelik mesaj ve tekrar sınırlarını seç. Yazmadığın ayar değişmez, `muaf_kaldır:True` muaf rolü siler. İsteğe bağlı acil durum, `/güvenlik` limitinde botun moderatör işlemlerini ve oda açılmasını durdurur. Sunucu sahibi ve bot muaftır. Kurucu `/acildurum` ile kapatır. `yetki_al:True`, Discord üzerinde doğrudan yapılan toplu işlemlerde kişinin yetkili rollerini alır.
- **Destek** — `/destekayar` ile üstlenme süresini ve yetkili işlemlerini açıp kapat. `/talep devret` moderatör değiştirir. Kanal silinmeden önce `/talep dışa-aktar` yetkiliye son 500 mesajı özel dosya olarak verir. Her ileti en fazla 2500 karakter içerir, medya dosyaları dahil edilmez. Destek logu ve mesaj içeriği erişimi ayarlıysa kapanan talebin dökümü özel destek loguna kendiliğinden eklenir. Kapatma onayında bu bilgi gösterilir. Web panelindeki **Sunucu sistemleri** sayfasından kapatılabilir. Üye, özel mesajdaki yıldızlar veya `/destek puan:5` ile talebi puanlar. `/destekraporu` 30 günlük sonuçları ve ilk yanıt süresini listeler. Veritabanında mesaj içeriği tutulmaz, Discord’daki dökümü yetkililer siler.
- **Çekiliş** — `/çekilişyönet işlem:düzenle` ile üyelik günü, tag, puanlı mesaj ve ses dakikası ekleyebilirsin. Yazmadığın şart korunur. Sayıyı 0, tagı - ile kaldır. `/çekilişyönet yeniden` aynı kanalda daha önce kazanmış kişileri hariç tutar. Katılımcı listesi ile sonuçlar yedi gün sonra saatlik temizlikte kaldırılır.
- **Oda** — `/odakur` giriş kanalı oluşturur. `/odapaneli` davetleri kilitler, açar, üye ekler ve davetli erişimini kaldırır. Kilitlemek mevcut erişimleri değiştirmez.
- **Davet** — `/davetayar` içindeki ödül alanıyla hedefin karşılığı olarak kozmetik rol seç. Kaldırmak için ödül_kaldır:True gönder. İki günden yeni hesaplar sayılmaz. Davet eşleşmesi kesin olmadığı için yetki içeren roller kullanma.
- **Kayıt** — `/kayıtkur` kanal ve rol seçimlerini doğrular. Rol sırası bot, moderatör, kayıt yetkilisi, üye, kayıtsız olmalı. Başvuru formu oyun platformlarını da içerir. `/kayıtpaneli` ile önizle ve yayımla.
- **Sayaçlar** — Çevrimiçi, boşta, meşgul ve aktif sayaçları için önce Discord uygulamasında Presence Intent açılmalı. Ardından sunucu ortamına ENABLE_PRESENCES=1 ekleyip botu yeniden başlat. Varsayılan olarak kapalıdır.
- **Ekonomi** — `/çalış` saatte ortalama 15 Basri Coin kazandırır. Bugünkü her 50 XP için en fazla 50 coin/gün olmak üzere beş dakikalık kontrolde ödül verilir. `/market`, `/satınal`, `/envanter` ve `/kart` ile kozmetik tema alıp etkinleştir. İşlem geçmişi 30 gün saklanır.
- **Sistem** — Bot, disk kullanımında %70, %80 ve %90 eşiklerini on dakikada bir kontrol eder. Bildirim için `/ayarlar` içinde özel Bot log kanalını etkinleştir. Üretim kurulumu öncesinde yedek ve geçici kopya üzerinde bütünlük kontrolü yapılır. Başarılı yayının commit ve servis kimliği /run/hasan-basri-release dosyasına yazılır.
