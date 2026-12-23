#!/usr/bin/python3 -I
"""Yalnızca doğrulanmış eski hb-stage paketlerini temizle. Root olarak çalışmaz."""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import time
from pathlib import Path

ROOT_FILES = {"main.py", "uv.lock", "pyproject.toml", "revision"}
MODULES = {"core", "services", "database", "cogs", "deploy", "tests"}
HASH = re.compile("[a-f0-9]{40}")
EXTENSIONS = {
    ".py",
    ".md",
    ".service",
    ".timer",
    ".sh",
    ".conf",
    ".gif",
    ".png",
    ".js",
    ".css",
    ".html",
    ".onnx",
    ".in",
}


# Hazırlık paketinin beklenen dosyalardan oluştuğunu ve sahibini doğrular, özetini çıkarır. Şüpheli
# paketi silinecekler dışında bırakır.
# Çağıran: plan, execute.
def inspect_package(folder):
    """Beklenmeyen, gizli, bağlı veya farklı kullanıcıya ait dosya varsa tüm paketi koru."""
    if not HASH.fullmatch(folder.name) or folder.is_symlink() or not folder.is_dir():
        return None
    names = {p.name for p in folder.iterdir()}
    if names != ROOT_FILES | MODULES:
        return None
    digest = hashlib.sha256()
    size = 0
    stamp = 0
    device = folder.parent.stat().st_dev
    for path in sorted([folder, *folder.rglob("*")]):
        info = path.lstat()
        if info.st_uid != os.getuid() or info.st_dev != device or path.name.startswith("."):
            return None
        if stat.S_ISREG(info.st_mode):
            if info.st_nlink != 1 or (
                path.parent != folder and path.suffix not in EXTENSIONS and path.name != "LICENSE"
            ):
                return None
        elif not stat.S_ISDIR(info.st_mode):
            return None
        stamp = max(stamp, info.st_mtime_ns)
        size += info.st_blocks * 512
        digest.update(str((path.name, info.st_ino, info.st_size, info.st_mtime_ns)).encode())
    if any(not (folder / name).is_dir() for name in MODULES):
        return None
    if any(not (folder / name).is_file() for name in ROOT_FILES):
        return None
    rev = folder / "revision"
    if rev.stat().st_size > 42 or rev.read_bytes().strip() != folder.name.encode():
        return None
    return stamp, folder, size, digest.hexdigest()


# Silinebilecek eski paketleri ve boyutlarını hesaplar. En yeni üç paketi, çalışan sürümü ve son
# bir saati korur.
# Çağıran: execute.
# Kullandığı: inspect_package.
def plan(root, current):
    """En yeni üç paket, çalışan sürüm ve son bir saat kapsam dışıdır."""
    if root.is_symlink() or not HASH.fullmatch(current):
        raise ValueError("Hazırlık dizini veya sürüm doğrulanamadı.")
    packages = sorted(filter(None, (inspect_package(p) for p in root.iterdir())), reverse=True)
    cutoff = time.time_ns() - 3600 * 10**9
    selected = [r for r in packages[3:] if r[0] < cutoff and r[1].name != current]
    digest = hashlib.sha256(str(selected).encode()).hexdigest()
    return {
        "count": len(selected),
        "bytes": sum(r[2] for r in selected),
        "total": sum(r[2] for r in packages),
        "packages": len(packages),
        "digest": digest,
    }, selected


# Önce planı gösterir, onay özeti aynıysa paketleri siler. Önizlemeden sonra değişen dosya varsa
# durur.
# Çağıran: main.
# Kullandığı: plan, inspect_package.
def execute(root, current, approved=None):
    """Önizlemeden sonra bir dosya değiştiyse yeniden onay iste."""
    result, selected = plan(root, current)
    if approved is None:
        return result
    if approved != result["digest"] or not shutil.rmtree.avoids_symlink_attacks:
        raise ValueError("Plan değişti veya güvenli silme desteklenmiyor.")
    for package in selected:
        if inspect_package(package[1]) != package:
            raise ValueError("Paket değişti.")
        shutil.rmtree(package[1])
    return result


# Komut satırı veya yerel bağlantı isteğini aynı güvenli plana yönlendirir. Root ile çalışmayı ve
# eşzamanlı temizliği reddeder.
# Çağıran: modül düzeyi.
# Kullandığı: execute.
def main():
    """CLI ve yerel socket aynı planı uygular. İstemciden dosya yolu kabul edilmez."""
    import fcntl

    parser = argparse.ArgumentParser()
    parser.add_argument("--uygula", action="store_true")
    parser.add_argument("--socket", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if os.getuid() == 0:
        sys.exit("sudo kullanmadan yayın hesabıyla çalıştır.")
    root = Path.home() / "hb-stage"
    if root.is_symlink() or root.stat().st_uid != os.getuid():
        sys.exit("Hazırlık dizini doğrulanamadı.")
    current = Path("/opt/hasan-basri-bot/current").readlink().name.split(".")[0]
    lock = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.socket:
            line = sys.stdin.readline(80).strip()
            if line != "preview" and not re.fullmatch("[0-9a-f]{64}", line):
                sys.exit(1)
            print(json.dumps(execute(root, current, None if line == "preview" else line)))
            return
        result = execute(root, current)
        print(f"{result['count']} eski paket · {result['bytes'] / 2**20:.1f} MiB")
        if result["count"] and args.uygula:
            execute(root, current, result["digest"])
            print("Temizlik tamamlandı.")
        elif result["count"]:
            print("Uygulamak için hb-temizle --uygula")
    finally:
        os.close(lock)


if __name__ == "__main__":
    main()
