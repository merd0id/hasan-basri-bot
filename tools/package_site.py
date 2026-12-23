"""WordPress ve cPanel için aynı tanıtım sayfasından taşınabilir paketler üret."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "services/site"
WP = ROOT / "deploy/wordpress"
OUT = ROOT / "docs/downloads"


# Verilen dosyaları sabit izinlerle zip paketine yazar.
# Çağıran: main.
def archive(name, files):
    with ZipFile(OUT / name, "w") as package:
        for path, data in files.items():
            item = ZipInfo(path)
            item.external_attr = 0o100644 << 16
            package.writestr(item, data, compress_type=ZIP_DEFLATED)


# Tanıtım sitesini cPanel ve WordPress paketlerine çevirir. Panel bağlantılarını dış adrese
# yöneltir, giriş kodunu pakete koymaz.
# Çağıran: modül düzeyi.
# Kullandığı: archive.
def main():
    OUT.mkdir(exist_ok=True)
    html = (SITE / "index.html").read_text(encoding="utf8")
    html = html.replace('href="/"', 'href="#top"').replace("<body>", '<body id="top">')
    html = html.replace(
        'href="/panel"', 'target="_top" href="https://hasanbasribot.merd0id.com/panel"'
    )
    html = html.replace('href="https://github.com', 'target="_top" href="https://github.com')
    html = html.replace('"/site.', '"site.')
    # WordPress çerezleri ve oturumları bu sayfanın kapsamı dışında.
    html = html.replace(
        "Giriş için gerekli çerezler dışında takip çerezi kullanılmaz.",
        "Bot paneli yalnızca giriş için gerekli çerezleri kullanır.",
    )
    files = {
        "index.html": html,
        "site.css": (SITE / "site.css").read_bytes(),
        "site.js": (SITE / "site.js").read_text(encoding="utf8").split("const login=")[0],
    }
    for asset in sorted((SITE / "gallery").iterdir()):
        files["gallery/" + asset.name] = asset.read_bytes()
    archive("hasan-basri-cpanel.zip", files)
    plugin = {"hasan-basri/site/" + k: v for k, v in files.items()}
    for file in ("hasan-basri.php", "frame.js"):
        plugin["hasan-basri/" + file] = (WP / file).read_bytes()
    archive("hasan-basri-wordpress.zip", plugin)


if __name__ == "__main__":
    main()
