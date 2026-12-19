# İçerik denetimi • v2.1.0

[Üyelere duyurulacak kurallar](kurallar.md) iki mesaj olarak hazırlandı. Ayırıcı çizgiden bölerek paylaşabilirsin.

## Kurucu için ilk kurulum

1. Discord Developer Portal’da Message Content Intent ve Server Members Intent açık olmalı. Botun ortamında `ENABLE_EVENTS=1` kullan. Bu ayar değişirse servisi yeniden başlat.
2. Botun kaynak kanalı görebildiğini, mesajları yönetebildiğini ve hedefte mesaj ile embed gönderebildiğini kontrol et. `/ayarlar` → Moderasyon → özel bir kanal seç → Test gönder. Herkese açık log kanalları reddedilir.
3. `/filtre nsfw:izle` ile başla. Bu modda üye özel bildirim alabilir ve inceleme oluşabilir. NSFW filtresi mesajı silmez. Normal sohbet filtreleri ayrıca uygulanır.
4. Test sunucusunda `/filtre nsfw:izle alanlar:deneme.invalid` kullan. Normal bir kanala `https://deneme.invalid` yaz. Özel moderasyon kaydını ve DM düğmesini kontrol et. Test vakasını iptal et. Aynı testi `/filtre nsfw:kaldır` ile tekrarla. Mesaj kaldırılmalı. Test alanını temizlemek için `/filtre alanlar:-` kullan. Bu seçenek ek listenin tamamını temizler.
5. `/filtre nsfw:kapalı` denetimi durdurur. Varsayılan kapalıdır. Sadece nsfw veya alanlar girildiğinde önceki genel sohbet ayarları korunur. `alanlar` önceki ek listenin yerine geçer. Birden çok adı aralarında boşluk bırakarak yaz. Ana liste korunur.
6. Yetişkin içerik denetimi genel sohbet anahtarından bağımsızdır. Genel muaf rol, yetkililer ve diğer botlar dahil mesajlar taranır. Bot kendi iletilerini atlar. Genel bağlantı engeli ayrı çalışır.

## Yetkili incelemesi

- `/sicil üye:@Deniz` son sekiz kaydı ve açık itiraz numaralarını gösterir. Bekleyen inceleme tek başına ihlal sayılmaz. DM kapalıysa üye `/destek` üzerinden başvurabilir. Ceza itirazı kategorisini `/destekkur` ile tanımla.
- Hatalı veya yetersiz kanıtlı tespitte `/sicil üye:@Deniz vaka:42 karar:iptal` seç. Kayıt iptal olarak korunur ve tekrar sayısından çıkar. Silinmiş mesaj geri getirilemez. Daha önce uygulanan kısıtlamayı gerekiyorsa `/susturmakaldır` ile ayrıca kaldır.
- Bir ihlali bağımsız olarak doğruladıysan `/sicil üye:@Deniz vaka:42 karar:doğrula` kullan. Üyenin itirazı incelenip doğrulanmış karar korunacaksa `karar:itirazı-reddet` seç. Kararlar üye ve moderasyon kanalına bildirilir.
- İlk doğrulanmış ihlalde önerilen süre 24 saattir. Örnek olarak `/sustur üye:@Deniz dakika:1440 sebep:İçerik ihlali vaka 42` kullan. Aynı sunucuda en az iki doğrulanmış içerik vakası varsa 7 gün için `dakika:10080` seçilebilir. Diğer süreler 1–1440 dakika aralığındadır. Bot kendiliğinden susturma veya yasak uygulamaz.
- Kasıtlı toplu dağıtım, rıza dışı mahrem içerik veya çocuk istismarı şüphesinde paylaşımı durdur, Discord’a bildir ve gerektiğinde `/yasakla` kullan. İçeriği indirme, yeniden yayımlama veya üyeden tekrar isteme. Olay bağlantısını kullan. Özel mesaj şikâyetlerini ayrıca incele. Bot üyelerin kendi aralarındaki DM’leri göremez.

## Kapsam ve sınırlar

Discord’un kanal üzerindeki yaş kısıtlaması esas alınır. Konular üst kanalın işaretini devralır. Kanalın adındaki emoji veya kategori adı yeterli değildir. Sunucuda erişilebilen 18+ kanaldan diğer kanala Discord iletmesi tespit edilirse işaretlenir. 18+ kanallardaki ağır ihlaller için insan denetimi gerekir.

Yeni ve düzenlenen mesajlarda bilinen alan adları ile alt alanları eşleştirilir. Bot bağlantıları açmaz, kısaltılmış adresleri çözmez. Görsel ekleri sunucuda yerel NSFWJS modeliyle incelenir. Görsel üçüncü taraf sınıflandırma servisine gönderilmez. GIF gibi animasyonlarda ilk dört kareye kadar bakılır. Dosya sınırı 8 MiB, çözünürlük sınırı 12 milyon piksel, eşzamanlı tarama sayısı ikidir.

İki açık içerik sınıfının toplam skoru 0,92 veya üzerindeyse kaldır modunda silme denenir. 0,65 ile 0,92 arası yalnızca yetkili incelemesine bildirilir. Bu değerler doğruluk yüzdesi değildir. Testler modelin çalışmasını ve karar akışını doğrular. Gerçek sunucudaki doğruluk oranı ölçülmedi.

Video ekleri, desteklenmeyen görseller ve tarama kapasitesi aşıldığında incelenemeyen dosyalar için manuel kontrol bildirimi gönderilir. Canlı yayın, kamera, ses, harici bağlantının içeriği, özel emoji ve serbest metnin cinsel anlamı sınıflandırılmaz. Model yaş, rıza veya hukuka uygunluk belirlemez. Yanlış negatif ve pozitif sonuçlar olabilir.

Filtre görseli veya mesaj gövdesini veritabanına yazmaz. Vaka numarası, kullanıcı, kanal, mesaj, DM ve inceleyen kimlikleri, zaman, neden ve karar kaydı saklanır. Sicilde otomatik silme süresi yoktur. Kayıt kanallarının erişimini sınırla.

[Model ve lisans bilgileri](../services/assets/moderation/NOTICE.md)
