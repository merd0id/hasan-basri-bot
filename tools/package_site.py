"""WordPress ve cPanel için aynı tanıtım sayfasından taşınabilir paketler üret."""

from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "services/site"
WP = ROOT / "deploy/wordpress"
OUT = ROOT / "docs/downloads"


def archive(name, files):
    with ZipFile(OUT / name, "w") as package:
        for path, data in files.items():
            item = ZipInfo(path)
            item.external_attr = 0o100644 << 16
            package.writestr(item, data, compress_type=ZIP_DEFLATED)


def main():
    OUT.mkdir(exist_ok=True)
    html = (SITE / "index.html").read_text(encoding="utf8")
    html = html.replace('href="/"', 'href="#top"').replace("<body>", '<body id="top">')
    html = html.replace(
        'href="/panel"', 'target="_top" href="https://hasanbasribot.merd0id.com/panel"'
    )
    html = html.replace('href="https://github.com', 'target="_top" href="https://github.com')
    for asset in ("mascot.png", "site.css", "site.js"):
        html = html.replace('"/' + asset + '"', '"' + asset + '"')
    for asset in ("site.css", "site.js"):
        html = html.replace(f'"{asset}"', f'"{asset}?v=1.3.0"')
    # WordPress çerezleri ve oturumları bu sayfanın kapsamı dışında.
    html = html.replace(
        "Giriş için gerekli çerezler dışında takip çerezi kullanılmaz.",
        "Bot paneli yalnızca giriş için gerekli çerezleri kullanır.",
    )
    image = BytesIO()
    with Image.open(ROOT / "docs/assets/hasan-basri.png") as mascot:
        mascot.thumbnail((840, 840), Image.Resampling.LANCZOS)
        mascot.save(image, format="PNG", optimize=True)
    files = {
        "index.html": html,
        "mascot.png": image.getvalue(),
        "site.css": (SITE / "site.css").read_bytes(),
        "site.js": (SITE / "site.js").read_text(encoding="utf8").split("const login=")[0],
    }
    for asset in [
        ROOT / "docs/assets" / name
        for name in (
            "dashboard-1366.png",
            "dashboard-390.png",
            "profile-current.gif",
            "basri-coin.png",
            "palette.png",
            "command-panel.png",
            "webhook-security.png",
        )
    ] + [ROOT / "services/assets" / name for name in ("coin-Y.gif", "die-1.gif")]:
        files["gallery/" + asset.name] = asset.read_bytes()
    archive("hasan-basri-cpanel.zip", files)
    plugin = {"hasan-basri/site/" + k: v for k, v in files.items()}
    for file in ("hasan-basri.php", "frame.js"):
        plugin["hasan-basri/" + file] = (WP / file).read_bytes()
    archive("hasan-basri-wordpress.zip", plugin)


if __name__ == "__main__":
    main()
