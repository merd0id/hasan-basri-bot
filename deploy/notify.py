"""Actions olaylarından yalnızca izin verilen alanları Discord'a taşı."""

import asyncio
import json
import os
from pathlib import Path

import aiohttp

from services.webhooks import Event, Target, WebhookManager


# GitHub olayından yalnızca gösterilecek alanları seçip Discord kartına çevirir. Olayın beklenen
# depodan geldiğini doğrular.
# Çağıran: main.
# Kullandığı: services.webhooks.Event.
def notification(kind: str, data: dict, repo: str, sha: str, branch: str) -> Event:
    if data["repository"]["full_name"] != repo:
        raise ValueError("Depo uyuşmuyor.")
    actor = data.get("sender", {}).get("login", "—")
    url = f"https://github.com/{repo}"
    result = data.get("action", "test")
    lines = [repo]
    if kind == "push":
        commit = data.get("head_commit") or {}
        result = "silindi" if data.get("deleted") else "gönderildi"
        lines.append(f"{len(data.get('commits', []))} commit · {sha[:10]}")
        for c in data.get("commits", [])[-5:]:
            author = c.get("author", {})
            lines.append(
                f"{c['id'][:7]} · {author.get('username') or author.get('name', '—')} · {c['message'].split(chr(10))[0][:140]}"
            )
        if commit:
            url += "/commit/" + sha
    elif kind in ("pull_request_target", "issues", "release"):
        field = {"pull_request_target": "pull_request", "issues": "issue", "release": "release"}[
            kind
        ]
        obj = data[field]
        kind = field
        url = obj["html_url"]
        if obj.get("merged"):
            result = "merged"
        branch = obj.get("head", {}).get("ref", obj.get("tag_name", branch))
        lines.append(str(obj.get("title") or obj.get("tag_name") or "")[:160])
    elif kind == "workflow_run":
        run = data["workflow_run"]
        result = run["conclusion"]
        branch = run["head_branch"]
        url = run["html_url"]
        lines.append(run["name"] + " · " + run["head_sha"][:10])
    elif kind == "deployment_status":
        status = data["deployment_status"]
        deployment = data["deployment"]
        result = status["state"]
        branch = deployment["ref"]
        url = status.get("log_url") or url + "/deployments"
        lines.append(deployment["environment"] + " · " + deployment["sha"][:10])
    elif kind != "workflow_dispatch":
        raise ValueError
    lines.append(f"{branch} · {actor}")
    return Event(
        f"GitHub · {kind} · {result}",
        "\n".join(lines),
        0xDF5757 if result in ("failure", "error") else 0x26BD96,
        url,
    )


# Actions çalıştırmasındaki olayı okuyup geliştirme kanalına yollar. Gönderim doğrulanmazsa adımı
# başarısız bitirir.
# Çağıran: modül düzeyi.
# Kullandığı: notification, services.webhooks.Target, services.webhooks.WebhookManager.
async def main() -> None:
    env = os.environ
    event = notification(
        env["GITHUB_EVENT_NAME"],
        json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text()),
        env["GITHUB_REPOSITORY"],
        env["GITHUB_SHA"],
        env["GITHUB_REF_NAME"],
    )
    target = Target(env["HB_DEVELOPMENT_WEBHOOK"], "Hasan Basri • Geliştirme", enabled=True)
    async with aiohttp.ClientSession() as session:
        if (
            await WebhookManager(session, {"development": target}).send("development", event)
            != "sent"
        ):
            raise SystemExit("Bildirim doğrulanamadı.")


if __name__ == "__main__":
    asyncio.run(main())
