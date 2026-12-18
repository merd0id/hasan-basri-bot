# Hasan Basri Bot 0.6.0 • Topluluk rehberi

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
| Seviye | `/xpayar` ile yeni mesajların puanını (1–100), muaf rolü ve seviye duyurusunu birlikte ayarla. Şablonda {üye} ve {seviye} kullanılabilir. `/seviyeödül` ile seviye, mesaj sayısı, ses dakikası veya boost (eşik 1) için ayrı kozmetik roller seç. `/kart` dört tema sunar. |
| Çekiliş | Panelden form aç veya `/çekiliş` ile ödül, dakika, kazanan sayısı, limit, rol ve XP gir. `/çekilişyönet` ile listele, mesaj kimliğinden katılımcıları incele, düzenle, bitir veya iptal et. Yeni şartlar sonraki katılımlara uygulanır. Katılımcı listesi sonuç mesajı güncellenince temizlenir. |
| Kayıt | `/kayıtpaneli` ve `/kayıtlar` mevcut akışı yönetir. `/kayıtraporu` onay sayısına göre yetkilileri sıralar. Üye seçildiğinde son 15 başvuruyu gösterir. |
| Özel oda | Panelden giriş kanalını belirle. Onaylı üye giriş kanalına bağlanınca özel oda açılır. `/oda` ile isim, limit ve sahiplik, `/odadavet` ile erişim yönetilir. |
| Davet | `/davetayar` ile takibi, hedefi ve seçili üyenin bonusunu ayarla. Sunucuyu Yönet izni gerektirir. `/davetler` özet verir. Sayfa seçilince kendi davetlerini, yetkililer diğer üyelerin davetlerini görebilir. Eşzamanlı katılım, silinen veya tek kullanımlık bağlantılar nedeniyle sonuçlar tahminidir. |
| Log | Panelde Log ayarları üzerinden özel kanalı seç ve test et. Destek ve sunucu dahil dokuz hedef vardır. Discord denetim olayları için Denetim Kaydını Görüntüle izni gerekir. |
| Destek | `/destekkur` için mesaj, virgülle ayrılmış kategoriler ve 1–720 saat süre belirle. `/destekrol` ile kategoriye ek yetkili ata. `/destek` veya menüden başvuru al. `/talep` ile üstlen, kilitle, aç, 24 saat uzat, önceliği değiştir, sesli destek aç veya kapat. Moderatörler ayrıca üye ekleyebilir, çıkarabilir ve kategori değiştirebilir. |
| Canlı sayaç | `/sayaç` seçili ses kanalının adını değiştirir. Üye, ses, bot, rol, tag ve boost ölçümleri yaklaşık 10 dakikada bir yenilenir. Her ölçüm için ayrı kanal kullan. Kaldır işlemi adı geri almaz. |
| Rol | `/roltanımla` ile onayla, `/rolpaneli` ile menüyü yayınla. `/rolbilgi` yetkileri gösterir. `/rolyönet` süreli, rastgele veya toplu rol verir. Toplu işlemler onay ister ve en fazla 50 üyeye uygulanır. |
| Doğum günü | `/doğumgünü` ile gün ve ay kaydet. `/kutlama` ile kanal, {üye} içeren metin ve geçici rol ayarla. `/takvim` sıradaki 15 kutlamayı gösterir. |
| Koruma | Önce `/ayarlar koruma:True`, ardından `/filtre` ile emoji, büyük harf, bağlantı ve ek filtre muafiyetini ayarla. `/güvenlik` kanal, rol, emoji, webhook, yasaklama, atma ve bot ekleme hareketlerinde 60 saniyelik yetkili limitini izler. Aşımda uyarı gönderir. Otomatik yetki kaldırma veya Discord işlemini geri alma uygulanmaz. |
| Tag | `/tag` kullanıcı adında büyük/küçük harfe bakmadan metin arar. `/taglılar` eşleşmeleri listeler. Discord sunucu rozeti bu kurala dahil değildir. |
| Ekonomi | `/günlük` 24 saatte 50 sanal Basri Coin verir. `/bakiye`, `/transfer`, `/zenginler` sunucuya özeldir. `/oyun` ile mayın, asmaca, kelime, taş-kağıt-makas veya para (yazı/tura) seç. Giriş 5, kazanma ödülü 10. `/hamle` ile oyna, boş bırakarak durumu gör, bırak yazarak çık. 15 dakika hareketsizlikte oyun sona erer. Gerçek paraya dönüşüm yoktur. |

## Veri ve izinler

- Destek için Kanalları Yönet ve Rolleri Yönet gerekir. Yeni talep, kullanıcıya ve yetkililere açık özel kanal oluşturur. Discord yöneticileri de erişebilir. Tek kullanıcıya bir açık talep, sunucuya en fazla 50 talep tanımlıdır. **Varsayılan 48 saat sonunda veya kapatma onayında kanal ve içindeki mesajlar silinir.** Konuşma arşivi tutulmaz. Yetkili değişiminden önce ilgili talepleri kapat veya aktar.
- Rol otomasyonu için yalnızca üye rolünden aşağıda ve ek izni olmayan kozmetik roller kullan. Her otomasyona farklı rol ata. Süreli roller yaklaşık dakikada bir, tag, seviye ve doğum günü yaklaşık beş dakikada bir kontrol edilir. Ödül kuralını kaldırmak daha önce verilmiş kalıcı ödülleri geri almaz.
- Destek ve çekilişler yaklaşık 20 saniyede bir kontrol edilir. Discord erişim hatalarında günlükleri incele. Kayıtları yedeklemeden veritabanını değiştirme. Güncelleme yeni tablolar ve rank_daily.adjustment sütununu ekler. Mevcut XP geçmişi korunur.
- Çekiliş, destek ve rol paneli bileşenleri yeniden başlatmada kaydedilir. Yönetim ekranını tekrar açmak için /panel kullan. Yönetim ayarları, kural eşikleri ve bakiyeler sunucuya özeldir.
