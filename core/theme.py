"""Botun ortak renkleri. Discord kartları ve görseller aynı paleti kullanır.

Yeni bir kart eklerken rengi anlamına göre buradan seç. ACCENT olağan bilgiyi,
diğerleri sonucu veya dikkat düzeyini gösterir.
"""

ACCENT = 0x62D3F5  # Bilgi, menü ve süren işlem
GREEN = 0x43B581  # Tamamlandı, açıldı, katıldı
ORANGE = 0xFAA61A  # Uyarı ve onay bekleyen işlem
RED = 0xF04747  # Hata, ceza, silme
GOLD = 0xFFCB2B  # Ödül, kupa ve Basri Coin
PURPLE = 0xB197FC  # Rol ve isim rengi kayıtları
BOOST = 0xF47FFF  # Nitro takviyesi
GRAY = 0x99AAB5  # Kapanmış veya etkisiz
DARK = 0x4B5058  # İptal edilmiş


# Pillow ve HTML #RRGGBB biçimini beklediği için sayıyı altı haneli onaltılık metne dönüştürür.
# Çağıran: services.canvas (modül düzeyi).
def css(color):
    """Discord renk sayısını görsellerde kullanılan yazıma çevir."""
    return f"#{color:06X}"
