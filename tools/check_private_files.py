"""Git indeksinde yanlışlıkla izlenen özel dosyaları içeriklerini yazmadan reddet."""

import re
import subprocess
from pathlib import PurePosixPath

PRIVATE = re.compile(
    r"(?i)(?:.*\.env(?:\..*)?|.*\.(?:sqlite\w*|db)(?:-.*)?|.*\.(?:pem|key|p12|pfx|dump|bak|log)(?:\.\d+)?|(?:secrets|credentials).*\.json)"
)


# Dosya adının gizli ayar, veritabanı, anahtar veya günlük türüne uyduğunu belirler. CI bu
# dosyaların depoya girmesini engeller.
# Çağıran: modül düzeyi.
def private(name: str) -> bool:
    path = PurePosixPath(name)
    return name != ".env.example" and (
        bool(PRIVATE.fullmatch(path.name))
        or any(part.lower() in {"secrets", "data"} for part in path.parts[:-1])
    )


if __name__ == "__main__":
    names = (
        subprocess.check_output(["git", "ls-files", "-z"])
        .decode("utf-8", "surrogateescape")
        .split("\0")
    )
    if any(private(name) for name in names if name):
        raise SystemExit("Özel dosya Git indeksinde. İzlenen dosyaları kontrol et.")
