# İçerik denetimi

[Üyelere duyurulacak kurallar](kurallar.md) üç mesaj olarak hazırlandı. Discord’un 2000 karakter sınırı için ayırıcı çizgilerden bölerek paylaş.

## /filtre paneli

Parametre vermeden açmak ayarları korur. Üst menüden yetişkin ve yasadışı site denetimini kapatabilir, izlemeye veya kaldırmaya alabilirsin. Ek siteler düğmesiyle boşlukla ayrılmış alan adlarını düzenle. Sohbet, davet, tekrar, etiket ve hız korumasını yönetir. Eşikleri düzenle düğmesiyle sınırları ayarla. Genel link engeli normal siteleri de etkiler. Yalnızca yetişkin ve yasadışı siteleri engellemek için genel link engelini kapalı tut.

### GIF ve normal bağlantılar engelleniyorsa

Discord’un **Sunucu Ayarları → AutoMod** bölümünde `http*` gibi tüm bağlantıları yakalayan elle eklenmiş bir kural varsa kapat. Bu kural mesajı bota ulaşmadan engeller ve ayarlandıysa üyeyi susturur. Bot başka hesapların kurallarını değiştirmez. Ardından `/filtre nsfw:kaldır` kullan. Site denetimi kendiliğinden susturma uygulamaz.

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

Yeni, düzenlenen veya iletilen mesaj metnindeki alan adları ve alt alanları yetişkin siteleri, bilinen korsan siteler, kaçak bahis markaları ve sahte Discord/Steam adresleriyle karşılaştırılır. Bahis markalarının numaralı adresleri de yakalanır. `.xxx`, `.porn`, `.sex`, `.adult` ve `.onion` bağlantıları engellenir. Discord’da yaş kısıtlı kanallar ve bunların başlıkları hariçtir. Bağlantılar açılmaz. Kısaltılmış bağlantıların hedefleri ve listede bulunmayan siteler tespit edilemez. Görseller, videolar ve diğer dosyalar indirilmez veya taranmaz.

Filtre görseli veya mesaj gövdesini veritabanına yazmaz. Vaka numarası, kullanıcı, kanal, mesaj, DM ve inceleyen kimlikleri, zaman, neden ve karar kaydı saklanır. Sicilde otomatik silme süresi yoktur. Kayıt kanallarının erişimini sınırla.
