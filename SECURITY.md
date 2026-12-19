# Güvenlik bildirimi

Yetki atlama, token sızıntısı veya özel kanal verilerine izinsiz erişim gibi sorunları herkese açık issue ya da pull request içinde paylaşma.

1. GitHub’da deponun **Security → Advisories** sayfasında **Report a vulnerability** seçeneği varsa özel bildirim gönder.
2. Seçenek yoksa [bakımcının profilindeki](https://github.com/merd0id) iletişim kanallarından özel görüşme iste. Ulaşamazsan herkese açık bir kayıtta yalnızca özel iletişim kanalı talep et.
3. Özel rapora etkilenen sürümü, olası etkiyi ve test ortamında tekrarlama adımlarını ekle. Gerçek token, oturum kodu, kullanıcı verisi veya veritabanı gönderme.

## Gizli bilgi yayımlandıysa

Sızan bot token’ını Discord Developer Portal üzerinden yenile. Etkilenen ortamlardaki yerel ayarları güncelle ve botu yeniden başlat. Dosyayı silmek önceki commit’lerdeki kopyaları kaldırmaz. Bakımcıya etkilenen dosyayı ve commit kimliğini özel olarak bildir.
