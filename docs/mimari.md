# Kod haritası

[← Ana sayfa](../README.md) · [Katkı rehberi](../CONTRIBUTING.md)

## Başlangıçtan ilk komuta

1. [main.py](../main.py) çalıştırıldığında [core/bot.py](../core/bot.py) yapılandırmayı okur ve veri dizinini kilitler. Aynı dizinde ikinci bir süreç başlatma.
2. [Store](../database/store.py) SQLite bağlantısını ve tabloları hazırlar. Bot modülleri yükler ve komutları izin verilen sunuculara kaydeder.
3. [PolicyTree](../core/permissions.py) komutun sunucu, kanal ve rol koşullarını kontrol eder. Moderasyon gibi işlemler hedef üyenin rol sırasını ayrıca doğrular.
4. Tüm hedef sunucular hazır olduğunda bot günlükte yayın doğrulama mesajı üretir. [Kurulum betiği](../deploy/install.sh) bu mesajı bekler. Metni değiştirirken iki tarafı birlikte güncelle.

## Bir değişiklik için nereden başlamalıyım?

| Konu | İlgili dosyalar | Korunacak davranış |
| --- | --- | --- |
| Yardım | [İçerik](../core/help_content.py) · [Panel](../core/help_panel.py) | Kullanıcının erişebildiği komutları göster. |
| Oyun ve cüzdan | [Discord ekranı](../cogs/arcade.py) · [Oyun kuralları](../services/games.py) | Hamleyi ve bakiyeyi birlikte kaydet. Görseli tekrar göndermek ikinci kez ücret almamalı. |
| Destek | [Formlar](../cogs/ticket_views.py) · [Kanal işlemleri](../cogs/events.py) | Eski mesajlardaki düğmeler için kalıcı kimlikleri koru. |
| Moderasyon | [İşlem akışı](../services/moderation.py) · [Kayıtlar](../database/store.py) | Onay sonrasında yetkiyi tekrar denetle ve Discord çağrısından önce işlem kaydı aç. |
| Aktif üye | [Sayaç](../cogs/automation.py) | Eksik üye listesiyle kanalı yeniden adlandırma. Botlar da sayılır. |
| Web paneli | [Discord bağlantısı](../cogs/dashboard.py) · [Arayüz](../services/panel/index.html) | Testlerde örnek veri kullan. Erişim kodlarını kaydetme. |

## Örnek akış · Zar oyunu

`/casino oyun:zar tahmin:tek` çağrısında komut önce tahmini doğrular. `play` giriş ücretini düşer, `move` sonucu belirler. Kazanç ve oyun istatistikleri aynı SQLite işlemi içinde güncellenir. Discord katmanı dönen `Turn` nesnesinden animasyonu ve metni oluşturur.

[Testlerde](../tests/test_dice.py) zarın yüzünü sabitleyerek aynı sonucu tekrar üretebilirsin. Proje kökünde `.runtime/bin/python -m pytest -q tests/test_dice.py` çalıştır.

## Çalışma akışı

```mermaid
flowchart TD
    A[main.py] --> B[core.bot.run]
    B --> C[Store ve Bot]
    C --> D[load_modules]
    D --> E[Discord]
    E -->|Komut| F[PolicyTree]
    E -->|Olay| G[Guard ve Automation]
    F --> H[Komut ve işlem yetkisi]
    H --> I[Servisler]
    G --> I
    I --> J[(SQLite)]
    H --> K[Kart ve yanıt]
    L[Web paneli] -->|POST /api| M[Dashboard]
    M -->|Oturum ve yetki| J
```

Dönemsel görevlerde `@tasks.loop` ile fonksiyon arasına [`@resilient`](../core/loops.py) ekle. discord.py, döngüden kaçan tek bir hatada görevi bot yeniden başlayana kadar durdurur.

Komutlar, düğmeler ve olaylar farklı giriş noktalarıdır. Örneğin bir düğme, ilk komutun yetki denetiminden yeniden geçmez. Düğmeye basıldığında kullanıcıyı ve hedefi yeniden doğrula. Web panelinde düğmeyi gizlemek de tek başına yetki sağlamaz.

[İlk geliştirme](gelistirme.md) · [Tablolar ve ilişkiler](veri.md)
