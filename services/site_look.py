"""Tanıtım sitesinin ve panelin renkleri, tanıtım sitesinin yazıları.

Kayıt sunucu tercihlerinde durur. Site dosyaları bu kayıttan üretilip Caddy'nin
okuduğu klasöre yazılır, böylece bot kapalıyken de site açılır.
"""

import asyncio
import hashlib
import html
import json
import logging
import os
import re
import time
from pathlib import Path

from core.config import VERSION
from database.store import Denied

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "services/site"
MASCOT = ROOT / "docs/assets/hasan-basri.png"
KEY = "site_look"
PAST = "site_look_past"
KEEP = 5
MODES = {"system": "Cihaza uy", "dark": "Hep koyu", "light": "Hep açık"}
COLORS = {
    "led": "Ana renk",
    "hot": "Karşı renk",
    "win": "Kazanç rengi",
    "dark": "Koyu zemin",
    "light": "Açık zemin",
}
# Ad, ana renk, karşı renk, kazanç, koyu zemin, açık zemin
PALETTES = {
    "neon": ("Turkuaz ve pembe", "#25e4ff", "#ff2e88", "#3dffa8", "#07090f", "#ffffff"),
    "altin": ("Mor ve altın", "#ffc93c", "#b06bff", "#4fe39a", "#150a1c", "#ffffff"),
    "zumrut": ("Zümrüt ve bakır", "#2fe38c", "#ff8a4c", "#ffe066", "#06110d", "#ffffff"),
    "gunbatimi": ("Gün batımı", "#ff8a3d", "#ff3d6e", "#ffd84d", "#140a0a", "#ffffff"),
    "okyanus": ("Okyanus", "#4d9bff", "#27e0c5", "#7dffb0", "#060c18", "#ffffff"),
    "kiraz": ("Kiraz çiçeği", "#ff7eb6", "#8f7bff", "#6ff0c0", "#150a12", "#fffafc"),
    "kahve": ("Türk kahvesi", "#e8b073", "#d8604a", "#a8d86e", "#120c08", "#fffdf9"),
    "rgb": ("RGB", "#ff4d4d", "#4df0ff", "#57ff9a", "#08080c", "#ffffff"),
    "sade": ("Siyah beyaz", "#e8ecf4", "#8d97ab", "#57d98f", "#0a0b0d", "#ffffff"),
}
# RGB açıkken ana renk bu sırayla döner, karşı renk yarım tur geriden gelir.
RAINBOW = ("#ff4d4d", "#ffd24d", "#4dff6a", "#4df0ff", "#6f8dff", "#ff5df0")
# Bölüm, yazılar: anahtar, etiket, en fazla karakter, çok satırlı
TEXTS = (
    (
        "Üst bölüm",
        (
            ("title", "Ana başlık", 90, True),
            ("lead", "Tanıtım yazısı", 400, True),
            ("goPlay", "Birinci düğme", 40, False),
            ("goCommands", "İkinci düğme", 40, False),
            ("login", "Giriş düğmesi", 30, False),
        ),
    ),
    (
        "Menü",
        (
            ("navPlay", "Oyunlar", 24, False),
            ("navTry", "Dene", 24, False),
            ("navScreens", "Ekranlar", 24, False),
            ("navCommands", "Komutlar", 24, False),
            ("navFaq", "Sorular", 24, False),
        ),
    ),
    (
        "Oyun salonu",
        (("play", "Başlık", 60, False), ("playText", "Açıklama", 250, True)),
    ),
    (
        "Deneme sohbeti ve renkler",
        (
            ("chat", "Sohbet başlığı", 60, False),
            ("chatText", "Sohbet açıklaması", 250, True),
            ("paint", "Renk başlığı", 60, False),
            ("paintText", "Renk açıklaması", 250, True),
        ),
    ),
    (
        "Panel ekranları",
        (
            ("screens", "Başlık", 60, False),
            ("screensText", "Açıklama", 250, True),
            ("phone", "Telefon başlığı", 60, False),
            ("phoneText", "Telefon açıklaması", 300, True),
            ("openPanel", "Panel düğmesi", 30, False),
        ),
    ),
    (
        "Komut rehberi",
        (("commands", "Başlık", 60, False), ("commandsText", "Açıklama", 250, True)),
    ),
    (
        "Alt bölüm",
        (
            ("faq", "Sorular başlığı", 60, False),
            ("docs", "Belgeler başlığı", 60, False),
            ("footer", "En alttaki ad", 60, False),
        ),
    ),
    (
        "Arama ve paylaşım",
        (
            ("seoTitle", "Sekme ve paylaşım başlığı", 70, False),
            ("seoText", "Arama ve paylaşım açıklaması", 200, True),
        ),
    ),
)
FIELDS = {key: (label, limit, many) for _, rows in TEXTS for key, label, limit, many in rows}
SECTIONS = {
    "oyunlar": "Oyun salonu",
    "dene": "Deneme sohbeti ve renkler",
    "ekranlar": "Panel ekranları",
    "kesfet": "Komut rehberi",
    "sss": "Sık sorulanlar ve belgeler",
}
MAX_FAQ = 15
BLOCK = re.compile(r"/\* palet \*/.*?/\* palet sonu \*/", re.DOTALL)
FAQ = re.compile(r"(<!--faq-->).*?(<!--/faq-->)", re.DOTALL)
log = logging.getLogger(__name__)


# HEX rengi kırmızı, yeşil ve mavi sayılarına ayırır. Karıştırma ve parlaklık hesapları bunun
# üzerine kurulur.
# Çağıran: mix, light.
def rgb(color):
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))


# İki renk arasındaki ara tonu verir. Beş temel renkten çizgi, yüzey ve yazı tonları böyle
# üretilir.
# Çağıran: readable, tones, panel_css.
# Kullandığı: rgb, pairs.
def mix(a, b, amount):
    """a renginden b rengine amount kadar yaklaş."""
    pairs = zip(rgb(a), rgb(b), strict=True)
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in pairs)


# Rengin insan gözüne göre parlaklığını hesaplar. contrast ve zemin denetimi bu değeri kullanır.
# Çağıran: contrast, readable, check.
# Kullandığı: rgb.
def light(color):
    """WCAG göreli parlaklığı."""
    parts = [c / 255 for c in rgb(color)]
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


# İki rengin okunabilirlik oranını hesaplar. Sonuç, erişilebilirlikte kullanılan 4,5 sınırıyla
# karşılaştırılır.
# Çağıran: readable, ink.
# Kullandığı: light.
def contrast(a, b):
    high, low = sorted((light(a), light(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


# Rengi yeterli karşıtlığa ulaşana kadar zemine göre açar veya koyultur. Kurucu açık bir renk seçse
# de yazılar okunur.
# Çağıran: tones, panel_css.
# Kullandığı: light, mix, contrast.
def readable(color, base, target=4.5):
    """Rengi zeminde okunana kadar koyult veya aç."""
    end = "#000000" if light(base) > 0.18 else "#ffffff"
    for step in range(21):
        found = mix(color, end, step / 20)
        if contrast(found, base) >= target:
            return found
    return end


# Renkli düğmenin üstüne koyu mu beyaz mı yazılacağını seçer. İki seçenekten karşıtlığı yüksek olan
# kullanılır.
# Çağıran: site_css.
# Kullandığı: contrast.
def ink(color):
    """Dolu düğmenin üstünde en iyi okunan yazı rengi."""
    return max(("#041016", "#ffffff"), key=lambda c: contrast(c, color))


# Temel renklerden koyu veya açık temanın bütün tonlarını hesaplar. Site, panel ve uyarı notları
# aynı sonucu paylaşır.
# Çağıran: site_css, panel_css, notes.
# Kullandığı: mix, readable.
def tones(colors, dark):
    """Beş temel renkten sitenin bütün yüzey ve yazı renklerini türet."""
    base, led = colors["dark" if dark else "light"], colors["led"]
    tint = mix("#96b4eb" if dark else "#3a4d78", led, 0.15)
    text = "#eef4ff" if dark else "#10182a"
    deck = mix(base, tint, 0.035)
    return {
        "bg": base,
        "band": mix(base, tint, 0.018 if dark else 0.03),
        "deck": deck,
        "well": mix(base, "#000000" if dark else "#ffffff", 0.35),
        "line": mix(base, tint, 0.17),
        "edge": mix(base, tint, 0.38),
        "text": text,
        "soft": readable(mix(text, base, 0.18), deck, 7),
        "dim": readable(mix(text, base, 0.32), deck),
        "led": led,
        "hot": colors["hot"],
        "win": colors["win"],
        "led-text": readable(led, deck),
        "hot-text": readable(colors["hot"], deck),
        "win-text": readable(colors["win"], deck),
    }


# Kayıtlı tema seçimini CSS renk düzeni değerine çevirir. Cihaza uy seçeneği iki temayı da açık
# bırakır.
# Çağıran: site_css.
def scheme(mode):
    return "light dark" if mode == "system" else mode


# Koyu ve açık tonları tek CSS değişkeninde birleştirir. Tarayıcı kullanılan temaya uygun değeri
# kendisi seçer.
# Çağıran: mix, site_css, panel_css.
def pairs(dark, bright):
    return "".join(f"--{k}:light-dark({bright[k]},{dark[k]});" for k in dark)


# Dönen ana renk için CSS animasyonunu üretir. Site ve panelin RGB seçeneği aynı animasyonu
# kullanır.
# Çağıran: site_css, panel_css.
def rgb_css(rules):
    """Ana ve karşı rengi döndür.

    Her renk geçişi 10 adımdır. Saniyede beş boyama, eski telefonları da yormaz.
    Hareketi azalt ayarı açık olan cihazda renkler sabit kalır.
    """
    count = len(RAINBOW)
    frames = "".join(
        f"{round(100 * i / count, 2)}%{{--led:{RAINBOW[i % count]};"
        f"--hot:{RAINBOW[(i + count // 2) % count]}}}"
        for i in range(count + 1)
    )
    kinds = "".join(
        f'@property --{name}{{syntax:"<color>";inherits:true;initial-value:{RAINBOW[0]}}}\n'
        for name in ("led", "hot")
    )
    return (
        f"{kinds}@keyframes rgb{{{frames}}}\n:root{{{rules}}}\n"
        "@media(prefers-reduced-motion:no-preference)"
        "{:root{animation:rgb 12s steps(10) infinite}}\n"
    )


# Dönen renge bağlı okunur yazı tonunu CSS içinde tanımlar. Sunucu her animasyon adımı için ayrı
# renk hesaplamaz.
# Çağıran: site_css, panel_css.
def follow(name):
    """Dönen rengin zeminde okunan yazı karşılığı."""
    return (
        f"light-dark(color-mix(in srgb,var(--{name}) 42%,#000),"
        f"color-mix(in srgb,var(--{name}) 55%,#fff))"
    )


# Seçilen renklerden sitenin palet bölümünü ve gizli bölüm kurallarını oluşturur. files bunu
# site.css içindeki işaretli alana koyar.
# Çağıran: files, mock.
# Kullandığı: rgb_css, follow, scheme, ink, pairs ve 1 yer daha.
def site_css(look, mode=None):
    """site.css içindeki palet bölümü."""
    colors = look["colors"]
    hidden = "".join(
        f'#{name},a[href="#{name}"]{{display:none!important}}\n' for name in look["hide"]
    )
    if look["rgb"]:
        hidden += rgb_css(f"--ink:#041016;--led-text:{follow('led')};--hot-text:{follow('hot')};")
    return (
        f"/* palet */\n:root{{color-scheme:{scheme(mode or look['mode'])};"
        f"--ink:{ink(colors['led'])};{pairs(tones(colors, True), tones(colors, False))}}}\n"
        f"{hidden}/* palet sonu */"
    )


# Kurucu paletini panelin renk değişkenlerine uyarlar. Kapalıysa panelin kendi renkleri değişmeden
# kalır.
# Çağıran: cogs.dashboard.Dashboard.colors.
# Kullandığı: tones, mix, readable, pairs, rgb_css ve 1 yer daha.
def panel_css(look):
    """Panelin CSS sonuna eklenen tercihler. Varsayılan görünümde boş döner."""
    css = ""
    if look["panelMode"] != "system":
        css += f":root{{color-scheme:{look['panelMode']}}}\n"
    if not look["panel"]:
        return css
    both = []
    for dark in (True, False):
        found = tones(look["colors"], dark)
        base, tint = found["bg"], mix("#96b4eb" if dark else "#3a4d78", look["colors"]["led"], 0.15)
        both.append(
            {
                "bg": base,
                "bar": mix(base, tint, 0.05 if dark else 0.02),
                "surface": mix(base, tint, 0.08 if dark else 0.03),
                "rise": mix(base, tint, 0.15 if dark else 0.08),
                "press": mix(base, tint, 0.18 if dark else 0.07),
                "pick": mix(base, look["colors"]["led"], 0.22 if dark else 0.16),
                "well": found["well"],
                "line": found["line"],
                "edge": mix(base, tint, 0.26 if dark else 0.28),
                "text": found["text"],
                "hint": readable(mix(found["text"], base, 0.32), mix(base, tint, 0.15), 4.5),
                "accent": readable(look["colors"]["led"], mix(base, tint, 0.15)),
                "mint": readable(look["colors"]["win"], mix(base, tint, 0.15)),
            }
        )
    # Panelin dolu düğmelerinde yazı beyazdır.
    blue = readable(look["colors"]["led"], "#ffffff")
    css += f":root{{--blue:{blue};{pairs(*both)}}}\n"
    if look["rgb"]:
        css += rgb_css(
            f"--led:{look['colors']['led']};--accent:{follow('led')};"
            "--blue:color-mix(in srgb,var(--led) 45%,#000);"
            "--pick:color-mix(in srgb,var(--led) 20%,var(--bg));"
        )
    return css


# Kurucunun yazısını önce etkisizleştirir, sonra izinli biçimleri HTML'e çevirir. Panelden siteye
# betik eklenmesini önler.
# Çağıran: faq_html, page, mock.
def markup(text):
    """Güvenli HTML üret. Yalnızca `kod`, [yazı](https://adres) ve satır sonu işlenir."""
    text = html.escape(text.strip())
    text = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", text)
    text = re.sub(
        r"\[([^\[\]\n]{1,80})\]\((https://[^\s()<>]{1,200})\)", r'<a href="\2">\1</a>', text
    )
    return text.replace("\n", "<br>")


# Şablondaki sınırlı HTML'i düzenlenebilir metne çevirir. markup işleminin tersidir.
# Çağıran: defaults.
def plain(source):
    """Sayfadaki HTML'i panelde düzenlenen yazıya çevir."""
    source = re.sub(r"<code>(.*?)</code>", r"`\1`", source)
    source = re.sub(r'<a href="([^"]+)">(.*?)</a>', r"[\2](\1)", source)
    return html.unescape(source.replace("<br>", "\n"))


# Verilen anahtara ait düzenlenebilir HTML öğesini bulan kalıbı üretir. Okuma ve yerine koyma aynı
# kalıbı kullanır.
# Çağıran: defaults, page.
def slot(key):
    return re.compile(rf'(<(\w+)[^>]*\bdata-t="{key}"[^>]*>)(.*?)(</\2>)', re.DOTALL)


# Deponun site ana sayfasını okur. Yazı düzenleme bu özgün dosya üzerinde çalışır, dosyanın kendisi
# değişmez.
# Çağıran: defaults, page.
def template():
    return (SITE / "index.html").read_text(encoding="utf8")


# Hazır site yazılarını ve sorularını HTML'den çıkarır. Aynı metinlerin Python içinde ikinci kez
# saklanması gerekmez.
# Çağıran: check, overview, mock.
# Kullandığı: template, slot, plain.
def defaults(page=None):
    """Sayfanın kendi yazıları ve soruları."""
    page = page or template()
    texts = {}
    for key in FIELDS:
        if key == "seoTitle":
            found = re.search(r"<title>(.*?)</title>", page)[1]
        elif key == "seoText":
            found = re.search(r'name="description" content="([^"]*)"', page)[1]
        else:
            found = slot(key).search(page)[3]
        texts[key] = plain(found)
    rows = re.findall(r"<summary>(.*?)</summary><p>(.*?)</p>", FAQ.search(page)[0], re.DOTALL)
    return texts, [[plain(q), plain(a)] for q, a in rows]


# Soru ve yanıtları açılır HTML bölümlerine çevirir. Gerçek site ve önizleme aynı çıktıyı alır.
# Çağıran: page, mock.
# Kullandığı: markup.
def faq_html(rows):
    return "\n".join(
        f"<details><summary>{markup(q)}</summary><p>{markup(a)}</p></details>" for q, a in rows
    )


# Hiç değişiklik yapılmamış görünüm kaydını döndürür. İlk açılış, bozuk kayıt ve sıfırlama bunu
# kullanır.
# Çağıran: load, check, act.
def fresh():
    """İlk görünüm."""
    return {
        "palette": "neon",
        "colors": dict(zip(COLORS, PALETTES["neon"][1:], strict=True)),
        "rgb": False,
        "mode": "system",
        "panel": False,
        "panelMode": "system",
        "texts": {},
        "faq": None,
        "hide": [],
    }


# Kaydı okuyup check ile yeniden doğrular. Eski veya bozuk ayar siteyi yayımlamayı engellemez.
# Çağıran: cogs.dashboard.Dashboard.colors, services.panel_history.presence_read,
# services.panel_history.site_read, publish ve 2 yer daha.
# Kullandığı: check, database.store.Denied, fresh.
def load(store, gid):
    """Kayıtlı görünümü oku. Bozuk kayıtta ilk görünüme dön."""
    try:
        return check(json.loads(store.get(gid, KEY) or "{}"))
    except (ValueError, Denied):
        log.warning("Site görünümü kaydı okunamadı. İlk görünüm kullanılıyor.")
        return fresh()


# Paletten gelen bütün renk, tema, yazı, soru ve bölüm seçimlerini sınar. Yalnızca varsayılandan
# farklı yazıları tutarak güncel metinlerin gelmesini sağlar.
# Çağıran: load, mock, act.
# Kullandığı: database.store.Denied, fresh, light, defaults, clean.
def check(data):
    """Panelden gelen görünümü doğrula. Yalnızca değişen yazılar saklanır."""
    if not isinstance(data, dict):
        raise Denied("Site görünümü okunamadı.")
    look = {**fresh(), **{k: v for k, v in data.items() if k in fresh()}}
    colors = look["colors"]
    if not isinstance(colors, dict) or set(colors) != set(COLORS):
        raise Denied("Renkleri yeniden seç.")
    for key, value in colors.items():
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise Denied(f"{COLORS[key]} geçerli değil.")
    look["colors"] = colors = {key: colors[key].lower() for key in COLORS}
    if light(colors["dark"]) > 0.06:
        raise Denied("Koyu zemin için daha koyu bir renk seç.")
    if light(colors["light"]) < 0.7:
        raise Denied("Açık zemin için daha açık bir renk seç.")
    if not isinstance(look["rgb"], bool):
        raise Denied("RGB seçimini kontrol et.")
    look["palette"] = next(
        (
            key
            for key, row in PALETTES.items()
            if list(row[1:]) == list(colors.values()) and (key == "rgb") == look["rgb"]
        ),
        "",
    )
    for key in ("mode", "panelMode"):
        if not isinstance(look[key], str) or look[key] not in MODES:
            raise Denied("Açık veya koyu tema seçimini kontrol et.")
    if not isinstance(look["panel"], bool):
        raise Denied("Panel rengi seçimini kontrol et.")
    if not isinstance(look["hide"], list) or not all(
        isinstance(name, str) and name in SECTIONS for name in look["hide"]
    ):
        raise Denied("Bölüm seçimini kontrol et.")
    look["hide"] = [name for name in SECTIONS if name in look["hide"]]
    texts, rows = defaults()
    if not isinstance(look["texts"], dict):
        raise Denied("Yazıları kontrol et.")
    kept = {}
    for key, value in look["texts"].items():
        if key not in FIELDS:
            continue
        label, limit, many = FIELDS[key]
        value = clean(value, label, limit, many)
        if value and value != texts[key]:
            kept[key] = value
    look["texts"] = kept
    if look["faq"] is not None:
        if not isinstance(look["faq"], list) or len(look["faq"]) > MAX_FAQ:
            raise Denied(f"En fazla {MAX_FAQ} soru ekleyebilirsin.")
        found = []
        for row in look["faq"]:
            if not isinstance(row, list) or len(row) != 2:
                raise Denied("Soruları kontrol et.")
            question, answer = clean(row[0], "Soru", 150, False), clean(row[1], "Yanıt", 900, True)
            if bool(question) != bool(answer):
                raise Denied("Her sorunun yanıtı olmalı.")
            if question:
                found.append([question, answer])
        look["faq"] = None if found == rows else found
    return look


# Tek yazının türünü, satırlarını ve uzunluğunu düzenler. Yazı alanları ile sorular aynı kuralı
# kullanır.
# Çağıran: check.
# Kullandığı: database.store.Denied.
def clean(value, label, limit, many):
    if not isinstance(value, str):
        raise Denied(f"{label} yazı olmalı.")
    value = value.replace("\r\n", "\n").strip()
    if not many:
        value = " ".join(value.split())
    if len(value) > limit:
        raise Denied(f"{label} en fazla {limit} karakter olabilir.")
    return value


# Seçilen yazı, soru ve renkleri ana sayfa şablonuna yerleştirir. Sayfa adresine CSS özeti
# ekleyerek tarayıcının eski rengi kullanmasını önler.
# Çağıran: files, mock.
# Kullandığı: template, markup, slot, faq_html.
def page(look, css_tag=""):
    """Yazıları ve sekme rengini yerleştirilmiş ana sayfa."""
    source = template()
    for key, value in look["texts"].items():
        if key == "seoTitle":
            text = html.escape(value)
            source = re.sub(
                r"<title>.*?</title>", lambda _, text=text: f"<title>{text}</title>", source
            )
            names = ("og:title",)
        elif key == "seoText":
            text = html.escape(" ".join(value.split()))
            names = ("description", "og:description")
        else:
            body = markup(value)
            source = slot(key).sub(lambda m, body=body: m[1] + body + m[4], source, count=1)
            continue
        for name in names:
            source = re.sub(
                rf'(="{name}" content=")[^"]*', lambda m, text=text: m[1] + text, source
            )
    if look["faq"] is not None:
        body = faq_html(look["faq"])
        source = FAQ.sub(lambda m: f"{m[1]}\n{body}\n{m[2]}", source)
    for name in ("dark", "light"):
        # Tek tema seçiliyse tarayıcı çubuğu da o temada kalır.
        color = look["colors"][name if look["mode"] == "system" else look["mode"]]
        source = re.sub(
            rf'(<meta name="theme-color" media="\(prefers-color-scheme:{name}\)" content=")[^"]*',
            lambda m, color=color: m[1] + color,
            source,
        )
    return source.replace(f"/site.css?v={VERSION}", f"/site.css?v={VERSION}{css_tag}")


# Yayına gidecek bütün dosyaları bellekte üretir. Ana sayfa sona konur ki ziyaretçi eksik dosyaya
# yönlenmesin.
# Çağıran: write.
# Kullandığı: site_css, page.
def files(look):
    """Yayınlanacak dosyalar. Ana sayfa en son yazılır, çünkü diğerlerini çağırır."""
    css = BLOCK.sub(lambda _: site_css(look), (SITE / "site.css").read_text(encoding="utf8"))
    tag = "-" + hashlib.sha256(css.encode()).hexdigest()[:8]
    result = {f"gallery/{p.name}": p.read_bytes() for p in sorted((SITE / "gallery").iterdir())}
    result["mascot.png"] = MASCOT.read_bytes()
    result["site.js"] = (SITE / "site.js").read_bytes()
    result["site.css"] = css.encode()
    result["index.html"] = page(look, tag).encode()
    return result


# Yayın klasörünü ortam ayarından bulur ve yazılabildiğini denetler. Klasör yoksa özellik ayarı
# saklar ama dosya yazmaz.
# Çağıran: write, overview.
def folder():
    """Caddy'nin okuduğu klasör. Kurulum yapılmadıysa None döner."""
    path = os.getenv("HB_SITE_DIR", "").strip()
    return Path(path) if path and Path(path).is_dir() and os.access(path, os.W_OK) else None


# Yalnızca değişen dosyaları geçici adla yazıp yerine taşır. Ziyaretçi yarım yazılmış sayfa görmez.
# Çağıran: publish.
# Kullandığı: folder, files.
def write(look):
    """Değişen dosyaları tek tek ve yarım kalmadan değiştir."""
    target = folder()
    if not target:
        return False
    for name, data in files(look).items():
        path = target / name
        if path.is_file() and path.read_bytes() == data:
            continue
        path.parent.mkdir(exist_ok=True)
        path.parent.chmod(0o755)
        draft = path.with_name(path.name + ".yeni")
        draft.write_bytes(data)
        # Bot dosyaları varsayılan olarak yalnızca kendine açar. Caddy de okuyabilmeli.
        draft.chmod(0o644)
        draft.replace(path)
    return True


# Kayıtlı görünümü okuyup dosya yazmayı ayrı iş parçacığında yapar. Bot açılışı ve panel kaydı bunu
# çağırır.
# Çağıran: cogs.dashboard.Dashboard.on_ready, act.
# Kullandığı: load, write.
async def publish(bot):
    """Kayıtlı görünümü siteye yaz. Birden çok sunuculu kurulumda siteye dokunma."""
    if len(bot.allowed) != 1:
        return False
    look = load(bot.store, next(iter(bot.allowed)))
    return await asyncio.to_thread(write, look)


# Son görünüm kayıtlarını okur. Kayıt bozuksa boş liste verir, düzenleme sayfası yine açılır.
# Çağıran: overview, act.
def past(store, gid):
    try:
        rows = json.loads(store.get(gid, PAST) or "[]")
        return [[int(at), old] for at, old in rows][:KEEP]
    except (ValueError, TypeError):
        return []


# Site düzenleyicisinin kayıtlı görünümünü, seçeneklerini, hazır yazılarını ve geçmişini toplar.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: defaults, load, folder, past.
def overview(bot, g):
    """Düzenleme sayfasının ihtiyaç duyduğu her şey."""
    texts, rows = defaults()
    return {
        "look": load(bot.store, g.id),
        "palettes": [[key, *row] for key, row in PALETTES.items()],
        "colors": list(COLORS.items()),
        "modes": list(MODES.items()),
        "fields": [[title, [list(row) for row in found]] for title, found in TEXTS],
        "sections": list(SECTIONS.items()),
        "texts": texts,
        "faq": rows,
        "maxFaq": MAX_FAQ,
        "linked": bool(folder()) and len(bot.allowed) == 1,
        "past": [
            [at, PALETTES[key][0] if (key := old.get("palette")) in PALETTES else "Özel renkler"]
            for at, old in past(bot.store, g.id)
            if isinstance(old, dict)
        ],
    }


# Okunabilirlik için otomatik değiştirilen renkleri kurucuya açıklar. Seçilen renk ile görünen
# yazının neden farklı olduğu anlaşılır.
# Çağıran: mock.
# Kullandığı: tones.
def notes(colors):
    """Yazı olarak okunmayan renklerin nasıl değiştirildiğini açıkla."""
    found = []
    for dark, name in ((True, "Koyu"), (False, "Açık")):
        made = tones(colors, dark)
        changed = [
            COLORS[key].lower() for key in ("led", "hot", "win") if made[key + "-text"] != made[key]
        ]
        if changed:
            word = "açıldı" if dark else "koyultuldu"
            found.append(f"{name} temada yazılar okunsun diye {', '.join(changed)} {word}.")
    return found


# Taslağı doğrulayıp CSS, yazı ve isteğe bağlı tam sayfa üretir. Hiçbir ayar veya site dosyası
# değiştirmez.
# Çağıran: cogs.dashboard.Dashboard.manage.
# Kullandığı: check, database.store.Denied, defaults, site_css, markup ve 3 yer daha.
def mock(data):
    """Kaydetmeden önizleme üret."""
    look = check(data.get("look"))
    mode = data.get("mode")
    if mode not in ("dark", "light"):
        raise Denied("Önizleme temasını seç.")
    texts, rows = defaults()
    shown = {**texts, **look["texts"]}
    base = (SITE / "site.css").read_text(encoding="utf8").replace("url(gallery/", "url(/gallery/")
    result = {
        "css": BLOCK.sub(lambda _: site_css(look, mode), base),
        "texts": {k: markup(v) for k, v in shown.items() if not k.startswith("seo")},
        "faq": faq_html(rows if look["faq"] is None else look["faq"]),
        "notes": [] if look["rgb"] else notes(look["colors"]),
    }
    if data.get("page") is True:
        # Stil dosyası yerine yukarıdaki CSS kullanılır.
        source = re.sub(r"<link rel=\"(?:stylesheet|preload)\"[^>]*>\n", "", page(look))
        result["page"] = source.replace('"gallery/', '"/gallery/')
    return result


# Kaydetme, geri alma ve sıfırlama isteklerini işler. Siteye yazılamasa da seçimi saklar ve
# açılışta yeniden denenmesini sağlar.
# Kullandığı: load, past, check, database.store.Denied, fresh ve 1 yer daha.
async def act(bot, g, actor, data):
    """Görünümü kaydet, geri al veya ilk haline döndür."""
    store, op = bot.store, data.get("op")
    now, history = load(store, g.id), past(store, g.id)
    if op == "save":
        look = check(data.get("look"))
        if look == now:
            return "Değişiklik yok."
        note = "Site görünümü kaydedildi"
    elif op == "undo":
        if not history:
            raise Denied("Dönülecek eski görünüm yok.")
        look, history = check(history[0][1]), history[1:]
        note = "Önceki görünüme dönüldü"
    elif op == "reset":
        look, note = fresh(), "İlk görünüme dönüldü"
        if look == now:
            return "Site zaten ilk görünümünde."
    else:
        raise Denied("Bilinmeyen işlem.")
    if op != "undo":
        history = [[int(time.time()), now], *history][:KEEP]
    store.put(g.id, PAST, json.dumps(history, ensure_ascii=False))
    store.put(g.id, KEY, json.dumps(look, ensure_ascii=False))
    try:
        live = await publish(bot)
    except OSError as exc:
        log.warning("Tanıtım sitesi yazılamadı • %s", type(exc).__name__)
        return note + ". Siteye yazılamadı, bot yeniden başlayınca tekrar denenecek."
    return note + (" ve siteye yansıdı." if live else ". Site bağlantısı kurulunca yansıyacak.")
