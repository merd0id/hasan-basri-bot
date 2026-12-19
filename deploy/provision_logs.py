"""Loglar kategorisinde yalnızca yönetilen operasyon kanallarını hazırla."""

import argparse
import asyncio
import json
import os
from pathlib import Path

import discord

from core.config import settings
from services.webhooks import ROUTES, Target


def plan(channels: list, hooks: list, gid: int, category: int, bot: int, saved: dict) -> dict:
    """Ad çakışırsa mevcut kanalı sahiplenme. ID, işaret ve izinleri doğrula."""
    cats = [c for c in channels if c["type"] == 4 and c["name"].casefold() == "loglar"]
    if len(cats) != 1 or int(cats[0]["id"]) != category:
        raise ValueError("Loglar kategorisi doğrulanamadı.")
    result = {}
    for key, (name, label) in ROUTES.items():
        marker = f"hb-managed/{bot}/{key}"
        identity = "Hasan Basri • " + label
        expected = saved.get(key, {})
        matches = [
            c
            for c in channels
            if c["name"] == name
            or c.get("topic") == marker
            or str(c["id"]) == expected.get("channel")
        ]
        if len(matches) > 1 or (not matches and expected):
            raise ValueError("Kanal kimliği çakışıyor.")
        ch = matches[0] if matches else None
        if ch:
            if (
                ch.get("topic") != marker
                or ch["name"] != name
                or ch["type"] != 0
                or str(ch.get("parent_id")) != str(category)
                or expected.get("channel", str(ch["id"])) != str(ch["id"])
            ):
                raise ValueError("Yönetilmeyen kanal.")
            overwrites = ch["permission_overwrites"]
            if not any(
                str(o["id"]) == str(gid) and int(o["deny"]) & 1024 for o in overwrites
            ) or any(int(o["allow"]) & 1024 and str(o["id"]) != str(bot) for o in overwrites):
                raise ValueError("Özel kanal izinleri doğrulanamadı.")
        found = [
            h
            for h in hooks
            if h["name"] == identity
            or expected.get("hook") == str(h["id"])
            or (ch and str(h["channel_id"]) == str(ch["id"]))
        ]
        if len(found) > 1 or (not found and expected.get("hook")):
            raise ValueError("Webhook kimliği çakışıyor.")
        hook = found[0] if found else None
        if hook and (
            not ch
            or hook["name"] != identity
            or hook["type"] != 1
            or str(hook["channel_id"]) != str(ch["id"])
            or str(hook.get("user", {}).get("id")) != str(bot)
            or expected.get("hook", str(hook["id"])) != str(hook["id"])
        ):
            raise ValueError("Webhook sahibi doğrulanamadı.")
        result[key] = (ch, hook, marker, identity)
    return result


def save(path: Path, text: str) -> None:
    tmp = path.with_suffix(".new")
    with tmp.open("x") as f:
        f.write(text)
    tmp.replace(path)


async def provision(
    client: discord.Client, gid: int, category: int, folder: Path, apply: bool
) -> None:
    http = client.http
    index = folder / "routes.json"
    saved = json.loads(index.read_text()) if index.exists() else {}
    bot = client.user.id

    async def inspect():
        return plan(
            await http.get_all_guild_channels(gid),
            await http.guild_webhooks(gid),
            gid,
            category,
            bot,
            saved,
        )

    initial = await inspect()
    for key, (ch, hook, _, _) in initial.items():
        print(
            ROUTES[key][0],
            "•",
            "hazır" if hook else "webhook eksik" if ch else "kanal ve webhook eksik",
        )
    if not apply:
        return
    secrets = {}
    for key in initial:
        ch, hook, marker, identity = (await inspect())[key]
        if not ch:
            await http.create_channel(
                gid,
                0,
                name=ROUTES[key][0],
                parent_id=category,
                topic=marker,
                permission_overwrites=[
                    {"id": str(gid), "type": 0, "allow": "0", "deny": "1024"},
                    {"id": str(bot), "type": 1, "allow": "1024", "deny": "0"},
                ],
            )
            ch, hook, _, _ = (await inspect())[key]
        if not hook:
            hook = await http.create_webhook(int(ch["id"]), name=identity)
        if not hook.get("token"):
            hook = await http.get_webhook(int(hook["id"]))
        saved[key] = {"channel": str(ch["id"]), "hook": str(hook["id"])}
        save(index, json.dumps(saved))
        url = Target(
            "https://discord.com/api/webhooks/" + str(hook["id"]) + "/" + hook["token"], identity
        ).url
        secrets[key] = url
    await inspect()
    save(
        folder / "monitor.env",
        "".join(f"HB_{k.upper()}_WEBHOOK={v}\n" for k, v in secrets.items() if k != "development"),
    )
    save(folder / "github.key", secrets["development"])


async def main() -> None:
    import fcntl

    parser = argparse.ArgumentParser()
    parser.add_argument("category", type=int)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    token, ids, _ = settings()
    if len(ids) != 1 or os.getuid() == 0:
        raise ValueError
    os.umask(0o077)
    folder = Path.home() / ".hb-integrations"
    folder.mkdir(exist_ok=True, mode=0o700)
    if folder.is_symlink() or folder.stat().st_mode & 0o077 or folder.stat().st_uid != os.getuid():
        raise ValueError
    with (folder / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        async with discord.Client(intents=discord.Intents.none()) as client:
            await client.login(token)
            await provision(client, next(iter(ids)), args.category, folder, args.apply)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (
        discord.DiscordException,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
    ) as exc:
        raise SystemExit(
            f"Kurulum durdu ({type(exc).__name__}). Kategori, izin ve hedef kimliklerini kontrol et."
        ) from None
