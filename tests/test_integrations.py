import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

from cogs.integrations import Controls, allowed
from deploy.notify import notification
from deploy.provision_logs import plan, provision


def test_repeat_setup(tmp_path):
    channels = [{"id": "10", "type": 4, "name": "Loglar"}]
    hooks = []

    async def create(gid, kind, **kwargs):
        ch = {"id": str(len(channels) + 100), "type": kind, **kwargs}
        channels.append(ch)
        return ch

    async def hook(cid, name):
        item = {
            "id": str(100000000000000000 + len(hooks)),
            "name": name,
            "channel_id": str(cid),
            "user": {"id": "8"},
            "type": 1,
            "token": "x" * 64,
        }
        hooks.append(item)
        return item

    http = Obj(
        get_all_guild_channels=AsyncMock(return_value=channels),
        guild_webhooks=AsyncMock(return_value=hooks),
        create_channel=create,
        create_webhook=hook,
    )
    client = Obj(user=Obj(id=8), http=http)
    asyncio.run(provision(client, 1, 10, tmp_path, False))
    assert not hooks and len(channels) == 1
    for _ in range(2):
        asyncio.run(provision(client, 1, 10, tmp_path, True))
        assert len(hooks) == 4 and len(channels) == 5
    assert "x" * 64 not in (tmp_path / "routes.json").read_text()
    hooks[0]["user"]["id"] = "wrong"
    with pytest.raises(ValueError):
        plan(channels, hooks, 1, 10, 8, {})


def test_management(monkeypatch):
    monkeypatch.delenv("HOST_ADMIN_ID", raising=False)
    monkeypatch.setenv("HB_GITHUB_REPOSITORY", "example/repo")
    i = Obj(guild_id=1, guild=Obj(owner_id=5), client=Obj(allowed={1}), user=Obj(id=6))
    assert not allowed(i)
    i.user.id = 5
    assert allowed(i)
    i.client.allowed.add(2)
    assert not allowed(i)

    async def run():
        view = Controls(
            {
                "limits": {"cpu": [80, 95], "disk": [80, 90], "ram": [80, 95]},
                "targets": {"system": "on", "backup": "off", "security": "blocked"},
            }
        )
        assert len(view.to_components()) == 5

    asyncio.run(run())


def test_push_metadata():
    data = {
        "repository": {"full_name": "a/b"},
        "commits": [{"id": "123456789", "message": "a\nprivate", "author": {"name": "dev"}}],
    }
    event = notification("push", data, "a/b", "123", "main")
    assert "private" not in event.body and "dev" in event.body
    with pytest.raises(ValueError):
        notification("push", data, "other", "123", "main")
