# Hasan Basri Bot geliştirici rehberi

[Kaynak haritası](mimari.md) · [Veri sözlüğü](veri.md) · [Yayın](yayin.md)

## 1. İlk değişikliğini çevrimdışı dene

Proje kökünde `bash kontrol.sh` çalıştır. Python 3.13 ve uv ile bağımlılıklar kilit dosyasından kurulur. Testler için Discord anahtarı gerekmez. VS Code’da yorumlayıcı olarak `.runtime/bin/python` seç. Bir fonksiyona gidip imleci üzerine getirerek açıklamasını oku. Tanıma gitmek için F12, çağrıları görmek için Shift+F12 kullan.

İlk denemede `services/ranking.py` içindeki `level_progress` işlevini incele. Aşağıdaki komut dosyaya yazmaz.

```bash
.runtime/bin/python -c 'from services.ranking import level, level_progress
print(level(187), level_progress(187))'
```

Beklenen çıktı `2 (87, 300)`. İkinci seviye 100 XP’de başlar ve üçüncü seviye 400 XP’de açılır. Çubuk toplam puanın 87 puanlık kısmını gösterir. Yeni bir testte 99, 100 ve 400 sınırlarını da dene.

Canlı bağlantı testi için ayrı Discord uygulaması, test sunucusu ve ayrı veri dizini kullan. `core/config.py` içindeki `settings` işlevi DISCORD_TOKEN, GUILD_IDS ve BOT_DATA_DIR değerlerini okur. Üretim anahtarını ikinci süreçte kullanma. Test ortamını doğruladıktan sonra `.runtime/bin/python main.py` ile başlat. Ctrl+C ile kapat.

## 2. Komut oluştur ve yardım menüsüne bağla

Bu sürümde 97 üst düzey komut var. `deploy/preflight.py` 100 üzerini reddeder. Aşağıdaki alıştırmada yalnızca deneme dalında `cogs/community.py` dosyasındaki Community sınıfının ping metodunu dekoratörüyle birlikte değiştir. Yeni işlevi sınıf içinde aynı girintiyle kullan.

```python
@ac.command(name="selam", description="Sunucuda seni karşılar.")
async def greet(self, interaction):
    """Komutu çağıran üyeye kişisel selam gönder."""
    public(interaction)
    await reply(interaction, "Hoş geldin", interaction.user.mention)
```

1. `core/presentation.py` içinde GROUPS ve ICONS, `core/help_content.py` içinde TOPICS ve varsa GUIDE anahtarını güncelle. `git grep -n -w ping -- core cogs tests docs` ile kalan başvuruları bul. Ağ gecikmesi ölçümlerine ait ping alanlarını değiştirme.
2. `public` yalnızca izinli sunucuyu kontrol eder. Yetkili komutunda `core.permissions.access(interaction)`, kurucu işleminde `access(interaction, True)` kullan. Hedef rolü ve botun Discord izinlerini de denetle.
3. `tests/test_features.py` komut sayısını ve Discord’a gönderilen açıklamaları, `tests/test_ui.py` yardım görünümünü kontrol eder. Komut adını bekleyen testleri yeni davranışa göre düzenle. Gerçek sunucuda eski komut tercihleri isme bağlı olduğundan yeniden adlandırmayı ayrıca planla.

## 3. Oyun ekle ve bakiyeyi koru

Örnek oyun iki kapıdan birini seçtirir. `services/games.py` içinde GAMES sözlüğüne `"kapı": "İki kapı"` ekle. `move` içinde kind okunduktan sonra aşağıdaki dalı kullan.

```python
if kind == "kapı":
    if not text:
        return "Sol mu sağ mı?", None
    if text not in ("sol", "sağ"):
        raise Denied("Sol veya sağ seç.")
    correct = secrets.choice(("sol", "sağ"))
    return f"Doğru kapı {correct}", text == correct
```

`cogs/arcade.py` içinde tür seçeneklerinin Literal listesine kapı ekle. GameControls içinde son else öncesinde `elif kind == "kapı":` dalı açıp `options = ["sol", "sağ"]` tanımla. Yardım örneğini ve oyun listesini güncelle.

`play` başlangıçta 5 Coin alır, kazanıldığında 10 Coin yazar. `None` devam, `False` yenilgi, `True` galibiyettir. Kart çiziminde tekrar ödeme yapma. Testte `secrets.choice` sonucunu sabitle. 20 Coin ile başlayınca ilk soru sonrası 15, doğru cevap sonrası 25, ayrı bir denemede yanlış cevap sonrası 15 bekle. Geçersiz hamlede ve eski düğmeye ikinci basışta bakiyenin değişmediğini doğrula.

## 4. Rozet ve tek seferlik ödeme

`database/rewards.py` içinde `badges` listesindeki koşul çiftlerine `(wins >= 10, "On galibiyet"),` satırını ekleyerek bir rozet deneyebilirsin. 9 ve 10 galibiyette listeyi karşılaştır. Kartın kaç rozet gösterdiğini `cogs/profile.py` ve `cogs/community.py` üzerinden kontrol et.

Rozet hesaplama her profil açılışında çalışabilir. Burada ödeme yapma. Para veren özellik için `award_tags` örneğini izle. Kalıcı hak kaydı önce yazılır, çakışma halinde ödeme atlanır. Hak, cüzdan, hareket ve XP aynı işlem içindedir. İki ayrı sunucudaki aynı hesap bağımsızdır.

```bash
.runtime/bin/python -m pytest -q tests/test_tag_rewards.py tests/test_rewards.py
```

## 5. Kart ve panel tasarımını değiştir

Bütün kartların renkleri `core/theme.py` içindedir. Yeni bir embed eklerken sayı yazma, anlamına uyan rengi buradan al. Komut simgeleri `core/presentation.py` dosyasındadır. Görsellerin ortak zemini, yazı tipi, bilgi kutusu, avatar ve XP çubuğu `services/canvas.py` içindeki `Canvas` ile çizilir. Şekiller iki kat büyük çizilip küçültülür. Profil, cüzdan, grafik, yıl özeti ve doğum günü `services/cards.py`, seviye, sıralama, seviye atlama ve katılım kartları `services/social_cards.py` içindedir. Yazı tipi `services/assets/fonts` altındaki Inter dosyalarından yüklenir. Inter içinde olmayan simgeler DejaVu ile çizilir. Örnek görselleri `python -m tools.render_guide`, rulet masasını `python -m tools.render_table` ile yenile.

`cogs/profile.py` sekme seçimini yönetir. Uzun Türkçe ad, sıfır XP, seviye eşiğine bir puan kalması ve yeni seviyeye geçişi dene. Kart üretimi başarısız olduğunda metin yanıtını da kontrol et.

Web panelinde `services/panel/index.html` bölüm ve düğme kimliklerini, `app.css` kök renkleri, `app.js` görünüm ve istekleri yönetir. Üye, başvuru, talep, çekiliş, kanal ve kurulum ekranları `manage.js` ile `manage.css` içindedir. İstatistikler sayfası `stats.js` ve `stats.css` dosyalarındadır. Genel bakış düzeni, geçmiş, fark özeti ve bildirimler `home.js`, mesaj tasarımcısı `design.js`, tek ikon seti `icons.js` içindedir. Açılır listeler `forms.js`, ortak form görünümü ve sayfa yerleşimi `forms.css` dosyasındadır. Yeni bir listede sıradan `select` kullan, panelin listesi kendiliğinden açılır. Yeni bir ikon gerekiyorsa `glyphs` listesine çizgi ekle, emoji yazma. Geri alınabilen yeni bir ayar için `services/panel_history.py` içindeki `AREAS` tanımına okuma ve geri alma isteğini ekle. Sunucu bu dosyaları `app.js` ve `app.css` sonuna ekler. Yeni bir ölçüt için `services/stats_report.py` içindeki `METRICS` ve `table` birlikte değişir. Yeni bir ayar eklemek için `services/setup_panel.py` içindeki `GROUPS` tanımına alan ekle, form kendiliğinden çizilir. `cogs/dashboard.py` içindeki state ve api işlevlerini birlikte incele. Salt okunur hesap için hassas alanları yanıt oluşmadan çıkar. Yazma isteğini sunucuda da reddet. Oturum kodlarını konsola yazma.

## 6. Hata ayıklama ve yayın

- **Komut görünmüyor.** `core/bot.py` içinde load_modules ve setup_hook akışını izle. İzinli sunucuyu ve yardım kategorisini doğrula.
- **İşlem reddedildi.** `core/permissions.py` içinde policy_allows ve access kontrollerini, sonra hedef rol sırasını denetle. Reddin beklenen bir Denied sonucu olup olmadığını kontrol et.
- **Kart gelmedi.** `core/errors.py` içinde cause değişkenini incele. İlk yanıt, defer ve followup sırasını kontrol et. Dosya ekleme iznini doğrula.
- **Sayaç gecikti.** `active_title` eksik önbellekte None döndürür. Üye olaylarını, Presence Intent ayarını ve kanal düzenleme iznini kontrol et.
- **Ödeme belirsiz.** Komutu tekrar çalıştırmadan önce hak kaydı ve hareketleri kontrol et. Test için `Store(":memory:")` kullan. Canlı veritabanında deneme yapma.

```bash
.runtime/bin/python -m pytest -q tests/test_features.py tests/test_ui.py
.runtime/bin/python -m pytest -q tests/test_dashboard.py
.runtime/bin/python tools/check_docs.py
bash kontrol.sh
git diff --check
git status -sb
```

Yalnızca ilgili dosyaları ekle. `git diff --cached` ile içeriği denetle. Sürüm değiştiyse yapılandırma, proje sürümü, kilit dosyası ve kılavuzları eşitle. Ana dalda yayınlanacak commit hazır olduğunda `bash yayinla.sh --stage` GitHub’a gönderir ve VPS paketini sınar. Son kurulum komutunu VPS terminalinde çalıştır.
