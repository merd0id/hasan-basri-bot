"""Sabit depodan onaylı main commit'ini al. Yalnızca hb-release kullanıcısıyla çalışır."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BASE = Path("/var/lib/hb-delivery")
BOT = "hasan-basri-bot.service"
READY = Path("/run/hb-ready/invocation")
SHA = re.compile("[0-9a-f]{40}")


# Dış komutu süre sınırıyla çalıştırıp çıktısını verir. Hata kodu yayını durdurur.
# Çağıran: system, ready, publish.
def run(*args: str, cwd: Path = BASE, timeout: int = 180) -> str:
    return subprocess.check_output(args, cwd=cwd, timeout=timeout, text=True).strip()


# Servis işlemini parola sormadan systemctl ile yürütür.
# Çağıran: activate.
# Kullandığı: run.
def system(action: str, unit: str = BOT) -> None:
    run("systemctl", "--no-ask-password", action, unit, timeout=360)


# Yeni bot sürecinin Discord bağlantısını tamamladığını bekler. Eski süreçten kalan hazır dosyasını
# başarı saymaz.
# Çağıran: activate.
# Kullandığı: run.
def ready() -> bool:
    """Önceki süreçten kalan dosya yeni yayın için başarı sayılmasın."""
    for _ in range(45):
        invocation = run("systemctl", "show", BOT, "-p", "InvocationID", "--value")
        if invocation and READY.is_file() and READY.read_text().strip() == invocation:
            time.sleep(3)
            return run("systemctl", "is-active", BOT) == "active" and invocation == run(
                "systemctl", "show", BOT, "-p", "InvocationID", "--value"
            )
        time.sleep(2)
    return False


# Etkin sürüm bağlantısını tek adımda değiştirir, bağlantının olmadığı bir an bırakmaz.
# Çağıran: activate.
def switch(link: Path, destination: Path) -> None:
    temp = link.with_name(f".next-{os.getpid()}")
    temp.symlink_to(destination)
    temp.replace(link)


# Yedek alıp yeni sürümü dener ve başlatır. Hazır olmazsa önceki sürüme döner.
# Çağıran: publish.
# Kullandığı: system, switch, ready.
def activate(link: Path, release: Path) -> None:
    """Kopyada şema kontrolü başarısızsa da önceki servisi geri getir."""
    previous = link.readlink()
    try:
        system("stop")
        system("start", "hasan-basri-backup.service")
        switch(link, release)
        system("start", "hb-rehearse.service")
        system("start")
        if not ready():
            raise RuntimeError("Yeni sürüm hazır olmadı.")
    except (OSError, RuntimeError, subprocess.SubprocessError):
        switch(link, previous)
        system("restart")
        if not ready():
            raise RuntimeError("Önceki sürüm doğrulanamadı. Operatör müdahalesi gerekli.") from None
        raise RuntimeError("Yayın reddedildi. Önceki sürüm tekrar hazır.") from None


# Onaylı commit'i sabit depodan indirir, kurar ve denetler. main arada değiştiyse yayını durdurur
# ve eski kopyaları sınırlı tutar.
# Çağıran: modül düzeyi.
# Kullandığı: run, activate.
def publish(sha: str) -> None:
    import fcntl
    import pwd

    if not SHA.fullmatch(sha) or pwd.getpwuid(os.getuid()).pw_name != "hb-release":
        raise ValueError("Sürüm veya kullanıcı doğrulanamadı.")
    repo = Path("/etc/hb-delivery.repo").read_text().strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError
    link = BASE / "current"
    with (BASE / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if shutil.disk_usage(BASE).free < 6 * 1024**3:
            raise RuntimeError("Yetersiz disk.")
        old = link.readlink()
        if old.name.startswith(sha + "."):
            raise RuntimeError("Bu sürüm zaten seçili.")
        dest = Path(tempfile.mkdtemp(prefix=sha + ".", dir=BASE))
        dest.chmod(0o755)
        try:
            run(
                "git",
                "clone",
                "--depth=1",
                "--single-branch",
                "--branch",
                "main",
                "https://github.com/" + repo + ".git",
                str(dest),
            )
            if run("git", "rev-parse", "HEAD", cwd=dest) != sha:
                raise RuntimeError("Onaydan sonra main değişmiş.")
            run(
                "/usr/local/bin/uv",
                "sync",
                "--locked",
                "--no-dev",
                "--no-cache",
                "--python",
                "3.13",
                cwd=dest,
                timeout=600,
            )
            run(".venv/bin/python", "-B", "-m", "deploy.preflight", cwd=dest)
            if run("git", "ls-remote", "origin", "refs/heads/main", cwd=dest).split()[0] != sha:
                raise RuntimeError("Bekleyen yeni sürüm var.")
            activate(link, dest)
        finally:
            keep = {link.readlink(), old}
            # Başarısız aday önceki sağlam geri dönüş kopyasını silmemeli.
            for folder in BASE.iterdir() if dest in keep else [dest]:
                if (
                    folder not in keep
                    and not folder.is_symlink()
                    and folder.is_dir()
                    and re.fullmatch(r"[a-f0-9]{40}\.[a-z0-9_]{8}", folder.name)
                ):
                    shutil.rmtree(folder)


if __name__ == "__main__":
    publish(sys.argv[1])
