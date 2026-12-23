"""Depodaki Markdown belgelerinin yerel dosya ve görsel bağlantılarını denetle."""

import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r'\]\(([^)]+)\)|(?:href|src)="([^"]+)"')


# Belgelerdeki yerel dosya ve görsel bağlantılarını denetler. Taşınan dosyanın kırık bağlantı
# bırakması CI içinde yakalanır.
# Çağıran: modül düzeyi.
def main():
    """Markdown dosyalarında bulunamayan yerel hedefleri raporla."""
    errors = []
    for pattern in ("*.md", "docs/**/*.md", ".github/**/*.md"):
        for source in ROOT.glob(pattern):
            for number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), 1):
                for markdown, html in LINK.findall(line):
                    url = urlsplit(markdown or html)
                    if url.scheme or url.netloc or not url.path:
                        continue
                    target = (source.parent / unquote(url.path)).resolve()
                    if not target.is_relative_to(ROOT) or not target.exists():
                        errors.append(f"{source.relative_to(ROOT)}:{number} → {url.path}")
    if errors:
        raise SystemExit("\n".join(errors))
    print("Yerel belge bağlantıları doğrulandı.")


if __name__ == "__main__":
    main()
