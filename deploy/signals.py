"""Journal satırlarını bellekte say. Çıktı sadece son beş dakikanın sayaçlarıdır."""

import json
import subprocess
import time
from pathlib import Path


# Servisin son beş dakikalık günlük satırlarını sınırlı sayıda okur.
# Çağıran: modül düzeyi.
def recent(unit: str, *args: str) -> list[str]:
    rows = subprocess.check_output(
        [
            "journalctl",
            *args,
            "-u",
            unit,
            "--since",
            "5 minutes ago",
            "--no-pager",
            "-n",
            "1000",
            "-o",
            "cat",
        ],
        timeout=10,
        text=True,
        errors="replace",
    )
    return rows.splitlines()


# SSH, veritabanı ve uygulama hatalarını sayar. Günlük metni dışarı çıkmaz, monitor.py yalnızca
# sayıları okur.
# Çağıran: modül düzeyi.
def counts(ssh: list[str], bot: list[str]) -> dict[str, int]:
    return {
        "ssh": sum("Failed password" in s or "Failed publickey" in s for s in ssh),
        "db": sum("sqlite3." in s and "Error:" in s for s in bot),
        "error": sum(
            any(
                word in s
                for word in (
                    " CRITICAL ",
                    " ERROR ",
                    "Failed with result",
                    "Main process exited",
                    "Traceback (most recent call last)",
                )
            )
            for s in bot
        ),
    }


if __name__ == "__main__":
    output = Path("/run/hb-signals/counts.json")
    while True:
        result = counts(
            recent("ssh.service"), recent("hasan-basri-bot.service", "--namespace=hasan-basri")
        )
        temp = output.with_suffix(".tmp")
        temp.write_text(json.dumps(result))
        temp.replace(output)
        time.sleep(30)
