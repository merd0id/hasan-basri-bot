# Hasan Basri Bot’a katkı

[İlk geliştirme](docs/gelistirme.md) · [Veri sözlüğü](docs/veri.md)

Bir hata için önce açık kayıtları ara. Yeni kayıt açarken komutu, beklenen sonucu ve tekrar adımlarını yaz. Güvenlik sorunları için [özel bildirim yolunu](SECURITY.md) kullan.

## Yerel geliştirme

1. Depoyu kendi hesabına çatalla, kopyanı bilgisayarına indir ve `git switch -c fix/zar-karti` gibi bir dal aç.
2. [Ortamı kur](docs/kurulum.md). Otomatik testler için Discord hesabı veya token gerekmez. Elle denemelerde ayrı bir bot ve test sunucusu kullan.
3. [Kod haritasından](docs/mimari.md) ilgili modülü bul. Python isimlerini İngilizce, kullanıcıya görünen metinleri Türkçe yaz. Yorumlarda özellikle izin, zamanlama ve veri tutarlılığı kararlarını açıkla.
4. Davranışı gösteren bir test ekle. Bir hata düzeltiyorsan testin eski kodda hatayı yakaladığını kontrol et. Yeni komutu [yardım içeriğine](core/help_content.py) ve ilgili rehbere ekle.

## Göndermeden önce

| Denetim | macOS / Linux | Windows PowerShell |
| --- | --- | --- |
| Ortam, Ruff ve pytest | `bash kontrol.sh` | `.\kontrol.bat` |
| Geçici veritabanında geçiş denemesi | `.runtime/bin/python -m deploy.preflight` | `.runtime\Scripts\python.exe -m deploy.preflight` |
| Belgelerdeki yerel bağlantılar | `.runtime/bin/python tools/check_docs.py` | `.runtime\Scripts\python.exe tools/check_docs.py` |

Bağımlılık değişikliklerinde `pyproject.toml` ile `uv.lock` dosyalarını birlikte güncelle. Yalnızca ilgili dosyaları ekle ve `git diff --cached` ile gözden geçir. Token, günlük, kullanıcı verisi ve veritabanı paylaşma.

Commit başlığında değişikliği özetle. Örneğin `fix: süresi dolmuş oyun düğmesinden ikinci hamleyi engelle`. Pull request açıklamasına gerekçeyi, test sonucunu ve varsa veri geçişi adımlarını ekle.
