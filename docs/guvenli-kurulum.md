# Özel sunucu kurulumu ve yedek provası

## Discord uygulaması

1. [Developer Portal](https://discord.com/developers/applications) içinde kurulu botun uygulama kimliğini doğrula. Mevcut botu sunucudan çıkarma.
2. Installation → Installation Contexts bölümünde Guild Install açık, User Install kapalı olsun. Install Link için None seçip kaydet.
3. Bot → Authorization Flow bölümünde Public Bot seçeneğini kapat. Özel bir yetkilendirme akışın yoksa Requires OAuth2 Code Grant kapalı kalsın. Web panelinin OAuth yönlendirmelerini koru.
4. Üye ve mesaj olayları için Server Members Intent ve Message Content Intent ile ENABLE_EVENTS=1 kullan. Sayaç için Presence Intent ve ENABLE_PRESENCES=1 gerekir.
5. Mevcut kurulumu koru. Yeniden kurulum gerekirse OAuth2 → URL Generator içinde bot ve applications.commands kapsamlarını seç.
6. GUILD_IDS tek sunucu kimliği içermeli. Birden fazla sunucu kullanan kurulumlarda güncellemeden önce ALLOW_MULTIPLE_GUILDS=1 tanımla. Uygulama kurulum ayarları ile botun izin listesi ayrı denetimlerdir.

## İzin denetimi

Kurucu olarak `/ayarlar → Yetki denetimi` ekranını aç. Uygulama bilgileri son oturum açılışından gelir. Portalda yapılan değişikliklerin görünmesi için yeniden bağlantı gerekebilir. İşaretler izin durumunu gösterir. Tüm izinleri açmak gerekmez.

| Özellik | Gerektikçe tanımlanacak izinler |
|---|---|
| Yanıt ve kartlar | Kanalları Görüntüle, Mesaj Gönder, Bağlantı Yerleştir, Dosya Ekle |
| Denetim ve temizlik | Denetim Kaydını Görüntüle, Mesaj Geçmişini Oku, Mesajları Yönet |
| Kayıt, özel oda ve destek | Rolleri Yönet, Kanalları Yönet, Üyeleri Taşı |
| Moderasyon | Etkin işlemlere göre zaman aşımı, atma ve yasaklama |

Yönetici izni kanal kısıtlamalarını aşabilir. İzinleri daraltmadan önce rol sırasını ve özel kanal erişimlerini test et. Webhook yönetimi normal bot loglarında gerekli değildir. [Discord izinleri](https://docs.discord.com/developers/topics/permissions)

## Geri yükleme provası

Yayın sırasında mevcut veritabanından alınan kapalı yedek, sürüm değiştirilmeden önce geçici dizinde açılır. Bütünlük, yabancı anahtarlar, temel tablolar ve negatif bakiye kontrol edilir. İkinci kopyada şema geçişi ve komut kayıtları sınanır. İlk kurulumda boş veritabanı provası yapılır. Geçici alanda iki kopya ve en az 512 MiB ek boşluk gerekir.

VPS’te son tamamlanmış yedeği bağımsız olarak denemek için kurulu sürümde şu komutu kullan.

```bash
cd /opt/hasan-basri-bot/current
sudo -u discordbot -- .venv/bin/python -B -m deploy.restore_check
```

Bu işlem verileri geri yüklemez. Yedek başarısızsa önceki sürümü ve sağlam kopyaları koru. Gerçek kurtarma için yazıcıları durdur, mevcut DB ve WAL dosyalarını ayrı tut, seçilen yedeğin tarihini ve olası veri kaybını doğrula. Operatör onayı olmadan canlı DB’yi değiştirme. Yerel prova, makine dışı yedeğin yerini tutmaz.
