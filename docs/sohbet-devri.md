# Hasan Basri Bot • Sohbet devir notu

Bu özet geçmiş kararları aktarır. Yeni görev listesi değildir. Kullanıcı önceki işleri yeni sohbette tamamladığını bildirdi. Yalnızca güncel isteği ele al. Değişiklik yapmadan önce mevcut kodu ve son commitleri kontrol et.

## Doğrulanmış yerel durum

- 56c00cc (v5.4.0) ile /ismim ve /ismimkur eklendi. cogs/nickname.py içinde hedef doğrudan i.user. Başka üye seçilemez. /ismim kendi sunucu takma adını değiştirme veya sıfırlama için 24 saatte bir kullanılır. /ismimkur izinleri boş İsim Değiştirme rolünü oluşturur. Seçilen üyelere rol elle verilir. İsim ön ekini koru. Üyelere başkalarının adlarını yönetme yetkisi verme.
- fa66a20 kişisel Discord ekranlarının otomatik temizliğini ekledi.
- Bu not canlı sürüm veya başarılı test teyidi değildir. Önceki unittest denemesi sıfır test buldu. Testleri çalıştırırken proje yönergelerini ve gerçekten çalıştırılan test sayısını kontrol et.

## Kullanıcının kararları ve tasarım tercihleri

- Türkçe, kısa ve anlaşılır yanıtlar. Gereksiz tekrarları ve uzun çıktıları azalt. Kullanıcı kredi tüketimine dikkat ediyor.
- Discord kartlarında Marpel örneklerindeki gibi avatar, belirgin başlık, ikonlar, gruplu bilgiler, zaman ve ilgili bağlantılar kullan. Mobilde uzun kimlikler dar sütunlara sıkışmasın. Yardım ve ayarlarda komut ve seçenek açıklamaları, arama, ileri, geri ve başlangıç bağlantıları önemli.
- /kayıtkur için rol adı Kayıtsız. Diğer roller Üye, Kayıt Yetkilisi ve Moderatör. Eski ekran görüntüsünde izin uyarısı vardı. Güncel durumu kontrol etmeden izinleri değiştirme.
- Mesaj logunda silinen metni ve düzenlemede eski/yeni metni öne çıkar. Yetkili log kanalında NSFW dışındaki kilitli kanalların metni de görünsün. NSFW metni için göster/gizle ayarı isteniyor. Bilinmeyen silen kişiyi tahmin etme. Karttan kanal bazlı filtre eklenebilsin, filtreler sonradan görülebilsin ve kaldırılabilsin.
- Renkler tek palette toplansın. Yeni renkler de aynı listede olsun. Renk seçici veya doğrudan HEX girişi, doğru renk simgeleri ve renk-log istendi.
- /casino için varsayılan bahis 5 Basri Coin. Güncel bakiye, tekrar oyna, bahis değiştir ve masa seçimi kolay erişilsin. Zarın görünen üç yüzünün toplamı tek/çift. Yazı turada yalnızca iki para yüzü var. 1 TL animasyonu yavaşlayıp sonuçta bir kez dursun, sonuç mesajı GIF’i yeniden başlatmasın. Blackjack elleri otomatik hesaplansın. Rulette renk, sayı ve aralık seçimleri olsun. Eski bulmaca ve arena oyunları ile /kur, /qr, /hesap, /hamle kaldırılmak istendi.
- Kişisel ekranlar için hedef süreler yardım ve casino sonuçlarında 5 dk, kullanıcı bilgisi, bakiye ve seviyede 2 dk, ayarlarda 10 dk, başarıda 30 sn, hatada 1 dk. Etkileşim süreyi yenilesin. Kapat düğmesi ve aynı komutun önceki kişisel ekranını kaldırma istendi. Devam eden oyunlar ve işlemler, loglar, kayıt ve destek panelleri korunsun.
- Tanıtım sitesi https://hasanbasribot.merd0id.com/ için detaylı komutlar, belgeler, taşmadan görünen ekran görüntüleri ve indirilebilir site ZIP'i önemli. README güncel tutulsun. Yayın için docs/yayin.md dosyasına bak.

Eski görseller bu özete gömülü değil. Görsel ayrıntısı gereken işte yalnızca ilgili örneği yeniden iste. Gizli anahtarları ve .env içeriğini paylaşma.
