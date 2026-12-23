"""Site görünümü: palet, yazılar, yayınlama ve açık/koyu tema."""

import asyncio
import json
import re
from pathlib import Path

import pytest

from database.store import Denied
from services import site_look
from tests.test_manage import OWNER, bot, g  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]


# İlk site görünümünün yalnızca verilen alanları değişmiş kopyasını verir.
# Çağıran: test_palettes_are_readable, test_texts_are_escaped, test_bad_looks_are_refused,
# test_publish_and_undo ve 5 yer daha.
# Kullandığı: services.site_look.fresh.
def look(**changes):
    return {**site_look.fresh(), **changes}


# Görünüm işlemini kurucu adına çalıştırır.
# Çağıran: test_publish_and_undo, test_history_is_limited, test_multiple_guilds_do_not_touch_site.
# Kullandığı: services.site_look.act.
def act(bot, g, op, value=None):  # noqa: F811
    return asyncio.run(site_look.act(bot, g, OWNER, {"op": op, "look": value}))


# Hazır stil dosyasının varsayılan renklerle aynı kaldığını doğrular.
# Kullandığı: services.site_look.site_css, services.site_look.fresh.
def test_stylesheet_matches_default_palette():
    """Bağlantı kurulmamış site de ilk paleti kullanır."""
    css = (site_look.SITE / "site.css").read_text(encoding="utf8")
    assert site_look.BLOCK.search(css)[0] == site_look.site_css(site_look.fresh())
    assert "color-scheme:light dark" in css


# Her hazır palette yazıların açık ve koyu temada okunabildiğini sınar.
# Kullandığı: services.site_look.check, look, services.site_look.contrast, services.site_look.ink,
# services.site_look.tones.
@pytest.mark.parametrize("key", site_look.PALETTES)
def test_palettes_are_readable(key):
    colors = dict(zip(site_look.COLORS, site_look.PALETTES[key][1:], strict=True))
    assert site_look.check(look(colors=colors, rgb=key == "rgb"))["palette"] == key
    assert site_look.contrast(site_look.ink(colors["led"]), colors["led"]) >= 4.5
    for dark in (True, False):
        found = site_look.tones(colors, dark)
        for name in ("text", "soft", "dim", "led-text", "hot-text", "win-text"):
            assert site_look.contrast(found[name], found["deck"]) >= 4.5, (dark, name)


# Sayfadaki her yazının panelde karşılığı olduğunu ve ilk metinlerin sayfayı bozmadığını sınar.
# Kullandığı: services.site_look.defaults, services.site_look.template,
# services.site_look.faq_html, services.site_look.slot, services.site_look.markup.
def test_every_text_is_editable():
    texts, faq = site_look.defaults()
    assert set(texts) == set(site_look.FIELDS) and all(texts.values()) and len(faq) == 7
    page = site_look.template()
    marks = re.findall(r'data-t="(\w+)"', page)
    assert len(marks) == len(set(marks)) == len(texts) - 2
    # İlk yazılar yeniden yazıldığında sayfa değişmez.
    assert site_look.faq_html(faq) in page
    for key, value in texts.items():
        assert len(value) <= site_look.FIELDS[key][1], key
        if not key.startswith("seo"):
            assert site_look.slot(key).search(page)[3] == site_look.markup(value)


# Yazılara eklenen HTML ve güvensiz bağlantının sayfada çalışmadığını doğrular.
# Kullandığı: services.site_look.page, services.site_look.check, look.
def test_texts_are_escaped():
    text = '<script>x</script> `kod` [Site](https://a.b/?q=1) [x](javascript:alert) "'
    done = site_look.page(
        site_look.check(look(texts={"lead": text, "seoText": text}, faq=[["<b>", text]]))
    )
    assert "<script>x" not in done and "<b>&lt;" not in done and "javascript:alert)" in done
    assert '<a href="https://a.b/?q=1">Site</a>' in done and "<code>kod</code>" in done
    assert 'href="javascript' not in done
    assert done.count("<details>") == 1
    head = done.split("</head>")[0]
    assert "&quot;" in head and "&lt;script&gt;" in head


# Hatalı renk, tema, metin ve bölüm ayarlarının reddedildiğini sınar.
# Kullandığı: services.site_look.fresh, look, database.store.Denied, services.site_look.check.
def test_bad_looks_are_refused():
    colors = site_look.fresh()["colors"]
    for bad in (
        None,
        look(colors={**colors, "led": "red;}body{display:none"}),
        look(colors={"led": "#ffffff"}),
        look(colors={**colors, "dark": "#ffffff"}),
        look(colors={**colors, "light": "#000000"}),
        look(mode="x"),
        look(panelMode=["dark"]),
        look(panel="evet"),
        look(rgb="evet"),
        look(hide=["body"]),
        look(texts={"title": "x" * 91}),
        look(texts={"title": 5}),
        look(faq=[["Soru", ""]]),
        look(faq=[["Soru", "Yanıt"]] * 16),
    ):
        with pytest.raises(Denied):
            site_look.check(bad)


# Görünümün siteye yayımlandığını, geri alındığını ve değişmeyen dosyaya dokunulmadığını sınar.
# Kullandığı: look, act, services.site_look.overview, services.site_look.load,
# services.site_look.fresh ve 1 yer daha.
def test_publish_and_undo(bot, g, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("HB_SITE_DIR", str(tmp_path))
    colors = dict(zip(site_look.COLORS, site_look.PALETTES["altin"][1:], strict=True))
    chosen = look(colors=colors, texts={"title": "Yeni\nbaşlık"}, hide=["dene"], mode="light")
    assert "siteye yansıdı" in act(bot, g, "save", chosen)
    page = (tmp_path / "index.html").read_text(encoding="utf8")
    css = (tmp_path / "site.css").read_text(encoding="utf8")
    assert ">Yeni<br>başlık</h1>" in page and re.search(r"site\.css\?v=[\d.]+-\w{8}\"", page)
    assert "color-scheme:light;" in css and "#ffc93c" in css and '#dene,a[href="#dene"]' in css
    names = {p.name for p in (site_look.SITE / "gallery").iterdir()}
    assert {p.name for p in (tmp_path / "gallery").iterdir()} == names
    assert (tmp_path / "index.html").stat().st_mode & 0o777 == 0o644
    # Değişmeyen dosyalar yeniden yazılmaz.
    before = (tmp_path / "mascot.png").stat().st_mtime_ns
    assert act(bot, g, "save", chosen) == "Değişiklik yok."
    assert site_look.overview(bot, g)["linked"]
    act(bot, g, "undo")
    assert "Yeni<br>" not in (tmp_path / "index.html").read_text(encoding="utf8")
    assert (tmp_path / "mascot.png").stat().st_mtime_ns == before
    assert site_look.load(bot.store, 1) == site_look.fresh()
    with pytest.raises(Denied):
        act(bot, g, "undo")


# Görünüm geçmişinin sınırlı kaldığını ve bozuk kaydın varsayılana döndüğünü doğrular.
# Kullandığı: act, look, services.site_look.past, services.site_look.load,
# services.site_look.fresh.
def test_history_is_limited(bot, g, monkeypatch):  # noqa: F811
    monkeypatch.delenv("HB_SITE_DIR", raising=False)
    for n in range(8):
        note = act(bot, g, "save", look(texts={"title": f"Başlık {n}"}))
    assert "bağlantısı kurulunca" in note
    assert len(site_look.past(bot.store, 1)) == site_look.KEEP
    act(bot, g, "reset")
    assert site_look.load(bot.store, 1) == site_look.fresh()
    act(bot, g, "undo")
    assert site_look.load(bot.store, 1)["texts"] == {"title": "Başlık 7"}
    # Bozuk kayıt siteyi durdurmaz.
    bot.store.put(1, site_look.KEY, "{bozuk")
    assert site_look.load(bot.store, 1) == site_look.fresh()


# Birden çok sunucuda ortak sitenin değiştirilmediğini sınar.
# Kullandığı: act, look, services.site_look.overview.
def test_multiple_guilds_do_not_touch_site(bot, g, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("HB_SITE_DIR", str(tmp_path))
    bot.allowed = {1, 2}
    act(bot, g, "save", look(mode="dark"))
    assert not list(tmp_path.iterdir()) and not site_look.overview(bot, g)["linked"]


# Site önizlemesinin veritabanına yazmadığını ve dış dosyaya bağlanmadığını sınar.
# Kullandığı: services.site_look.mock, look, database.store.Denied.
def test_preview_does_not_save(bot, g):  # noqa: F811
    before = list(bot.store.db.iterdump())
    found = site_look.mock({"look": look(hide=["sss"]), "mode": "light", "page": True})
    json.dumps(found)
    assert "color-scheme:light;" in found["css"] and "#sss" in found["css"]
    assert 'href="/site.css' not in found["page"] and 'src="gallery/' not in found["page"]
    assert "page" not in site_look.mock({"look": look(), "mode": "dark"})
    assert list(bot.store.db.iterdump()) == before
    with pytest.raises(Denied):
        site_look.mock({"look": look(), "mode": "system"})


# Panelin site renklerini yalnızca seçilince ve okunur biçimde kullandığını doğrular.
# Kullandığı: services.site_look.panel_css, services.site_look.fresh, look,
# services.site_look.contrast.
def test_panel_colors():
    assert site_look.panel_css(site_look.fresh()) == ""
    assert "color-scheme:dark" in site_look.panel_css(look(panelMode="dark"))
    css = (ROOT / "services/panel/app.css").read_text(encoding="utf8")
    for name in re.findall(r"--([\w-]+):", site_look.panel_css(look(panel=True))):
        assert f"var(--{name})" in css
    for key in site_look.PALETTES:
        colors = dict(zip(site_look.COLORS, site_look.PALETTES[key][1:], strict=True))
        blue = re.search(r"--blue:(#\w+)", site_look.panel_css(look(panel=True, colors=colors)))[1]
        assert site_look.contrast(blue, "#ffffff") >= 4.5


# Dönen renklerin ara tonlarında da yazıların okunabildiğini sınar.
# Kullandığı: services.site_look.tones, services.site_look.mix, services.site_look.contrast.
def test_rgb_stays_readable():
    """Dönen renklerin ara tonlarında da düğme ve yazılar okunur."""
    row = site_look.RAINBOW
    colors = dict(zip(site_look.COLORS, site_look.PALETTES["rgb"][1:], strict=True))
    decks = [site_look.tones(colors, dark)["deck"] for dark in (False, True)]
    for i, start in enumerate(row):
        for step in range(10):
            led = site_look.mix(start, row[(i + 1) % len(row)], step / 10)
            assert site_look.contrast("#041016", led) >= 4.5
            assert site_look.contrast(site_look.mix("#000000", led, 0.42), decks[0]) >= 4.5
            assert site_look.contrast(site_look.mix("#ffffff", led, 0.55), decks[1]) >= 4.5
            assert site_look.contrast(site_look.mix("#000000", led, 0.45), "#ffffff") >= 4.5


# Renk geçişinin yalnızca açılınca eklendiğini ve eski kaydın çalıştığını doğrular.
# Kullandığı: services.site_look.site_css, look, services.site_look.panel_css,
# services.site_look.check.
def test_rgb_is_optional():
    assert "@keyframes" not in site_look.site_css(look())
    on = look(rgb=True)
    css = site_look.site_css(on)
    assert "@keyframes rgb" in css and "prefers-reduced-motion:no-preference" in css
    assert site_look.panel_css(on) == ""
    assert "@keyframes rgb" in site_look.panel_css({**on, "panel": True})
    # Önceki sürümün kaydında bu alan yoktur.
    old = look()
    del old["rgb"]
    assert site_look.check(old)["rgb"] is False


# Kurulum betiği ile Caddy ayarının aynı canlı site klasörünü kullandığını denetler.
def test_setup_script_links_site():
    script = (ROOT / "deploy/setup-site.sh").read_text(encoding="utf8")
    assert "HB_SITE_DIR=%s" in script and "ReadWritePaths=-%s" in script
    assert (
        "try_files /live{path}/index.html /live{path} {path}"
        in (ROOT / "deploy/HasanBasri.Caddyfile").read_text()
    )
