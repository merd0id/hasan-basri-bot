import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

from cogs.integrations import Controls, allowed
from deploy.notify import notification
from deploy.provision_logs import plan, provision


# Log kurulumunun tekrarlandığında yeni kanal açmadığını ve yabancı webhook'u reddettiğini sınar.
# Kullandığı: deploy.provision_logs.provision, deploy.provision_logs.plan.
def test_repeat_setup(tmp_path):
    channels = [{"id": "10", "type": 4, "name": "Loglar"}]
    hooks = []

    # Kanal oluşturma isteğini test listesine ekler.
    # Çağıran: test_repeat_setup.
    async def create(gid, kind, **kwargs):
        ch = {"id": str(len(channels) + 100), "type": kind, **kwargs}
        channels.append(ch)
        return ch

    # Webhook oluşturma isteğini test listesine ekler.
    # Çağıran: test_repeat_setup.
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


# Sunucu yönetim ekranının tek kurucuya açıldığını ve bölümlerinin çizildiğini sınar.
# Kullandığı: cogs.integrations.allowed.
def test_management(monkeypatch):
    monkeypatch.delenv("HOST_ADMIN_ID", raising=False)
    monkeypatch.setenv("HB_GITHUB_REPOSITORY", "example/repo")
    i = Obj(guild_id=1, guild=Obj(owner_id=5), client=Obj(allowed={1}), user=Obj(id=6))
    assert not allowed(i)
    i.user.id = 5
    assert allowed(i)
    i.client.allowed.add(2)
    assert not allowed(i)

    # Eşik ve hedef bilgileriyle yönetim ekranını oluşturur.
    # Çağıran: test_management.
    # Kullandığı: cogs.integrations.Controls.
    async def run():
        view = Controls(
            {
                "limits": {"cpu": [80, 95], "disk": [80, 90], "ram": [80, 95]},
                "targets": {"system": "on", "backup": "off", "security": "blocked"},
            }
        )
        assert len(view.to_components()) == 5

    asyncio.run(run())


# GitHub bildiriminde commit ayrıntısının sızmadığını ve yabancı deponun reddedildiğini doğrular.
# Kullandığı: deploy.notify.notification.
def test_push_metadata():
    data = {
        "repository": {"full_name": "a/b"},
        "commits": [{"id": "123456789", "message": "a\nprivate", "author": {"name": "dev"}}],
    }
    event = notification("push", data, "a/b", "123", "main")
    assert "private" not in event.body and "dev" in event.body
    with pytest.raises(ValueError):
        notification("push", data, "other", "123", "main")


# Birleştirilen PR'ın başlığı, kaynak dalı ve sonucuyla bildirildiğini doğrular.
# Kullandığı: deploy.notify.notification.
def test_pull_request_metadata():
    data = {
        "repository": {"full_name": "a/b"},
        "action": "closed",
        "pull_request": {
            "html_url": "https://github.com/a/b/pull/1",
            "title": "Başlık",
            "merged": True,
            "head": {"ref": "dal"},
        },
    }
    event = notification("pull_request", data, "a/b", "123", "1/merge")
    assert event.title == "GitHub · pull_request · merged"
    assert "Başlık" in event.body and "dal" in event.body and "1/merge" not in event.body


# Log kanallarının ortak özel izni taşımadığında kurulumun durduğunu sınar.
# Kullandığı: deploy.provision_logs.shared_permissions.
def test_shared_log_template():
    from deploy.provision_logs import shared_permissions

    rows = [
        {"id": "1", "type": 0, "allow": "0", "deny": "1024"},
        {"id": "2", "type": 0, "allow": "1024", "deny": "2048"},
    ]
    channels = [{"id": "10", "type": 4, "permission_overwrites": rows}]
    for i, name in enumerate(("üye", "moderasyon", "mesaj", "rol", "ses", "davet", "bot")):
        channels.append(
            {
                "id": str(20 + i),
                "type": 0,
                "parent_id": "10",
                "name": name + "-log",
                "permission_overwrites": rows[::-1],
            }
        )
    assert shared_permissions(channels, 1, 10) == rows
    channels[-1]["permission_overwrites"] = []
    with pytest.raises(ValueError):
        shared_permissions(channels, 1, 10)
    channels[0]["permission_overwrites"] = []
    with pytest.raises(ValueError):
        shared_permissions(channels, 1, 10)
