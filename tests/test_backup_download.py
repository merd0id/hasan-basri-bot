import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import pytest
from aiohttp import ClientSession, web
from aiohttp.test_utils import TestClient, TestServer

from cogs import integrations
from cogs.dashboard import DOMAIN, Dashboard
from deploy import monitor
from services.backups import find
from services.webhooks import Event, Target, WebhookManager

STAMP = 1800000000
URL = "https://discord.com/api/webhooks/100000000000000000/" + "x" * 64


# Verilen saniyede alınmış bir yedek dosyası oluşturur.
# Çağıran: bu dosyadaki testler.
def saved(folder, stamp):
    path = folder / f"bot-{stamp}000000000.sqlite3"
    path.write_bytes(str(stamp).encode())
    return path


# Bildirimdeki yedeğin, o silindiyse sonraki yedeğin seçildiğini ve ilgisiz dosyaların atlandığını
# sınar.
# Kullandığı: services.backups.find.
def test_find(tmp_path):
    assert find(STAMP, tmp_path) is None
    (tmp_path / "bot.partial").touch()
    (tmp_path / "bot-1800000000000000000.sqlite3").symlink_to(tmp_path / "bot.partial")
    assert find(STAMP, tmp_path) is None
    old, exact, later = (saved(tmp_path, STAMP + n) for n in (-90000, -20, 7200))
    assert find(STAMP, tmp_path) == (exact, STAMP - 20, True)
    exact.unlink()
    assert find(STAMP, tmp_path) == (later, STAMP + 7200, False)
    later.unlink()
    assert find(STAMP, tmp_path) == (old, STAMP - 90000, False)


# Adresin süresini, sahibini ve indirilen içeriği gerçek HTTP isteğiyle sınar.
# Kullandığı: cogs.dashboard.Dashboard.offer_backup, cogs.dashboard.Dashboard.download_backup.
def test_download(tmp_path, monkeypatch):
    monkeypatch.delenv("HOST_ADMIN_ID", raising=False)
    guild = Obj(id=1, owner_id=5)
    panel = Dashboard(Obj(allowed={1}, get_guild=lambda gid: guild if gid == 1 else None))
    path = saved(tmp_path, STAMP)
    assert panel.offer_backup(guild, path) is None
    panel.public_runner = Mock()
    target = panel.offer_backup(guild, path).removeprefix("https://" + DOMAIN)

    async def run():
        async with TestClient(TestServer(panel.app(public=True))) as client:

            async def get(url, **headers):
                res = await client.get(url, headers={"Host": DOMAIN, **headers})
                return res, await res.read()

            res, body = await get(target)
            assert res.status == 200 and body == path.read_bytes()
            assert path.name in res.headers["Content-Disposition"]
            assert res.headers["Cache-Control"] == "no-store"
            assert (await get(target, Range="bytes=0-3"))[1] == body[:4]
            assert (await client.get(target, headers={"Host": "x.test"})).status == 403
            assert (await get("/api"))[0].status == 404
            assert (await get("/api?yedek=yanlis"))[0].status == 404
            guild.owner_id = 6
            assert (await get(target))[0].status == 404
            guild.owner_id = 5
            token, row = next(iter(panel.downloads.items()))
            panel.downloads[token] = (*row[:3], 0)
            assert (await get(target))[0].status == 404
        async with TestClient(TestServer(panel.app())) as client:
            res = await client.get(target, headers={"Host": "127.0.0.1:8765"})
            assert res.status == 405

    asyncio.run(run())


# Düğmenin yalnızca VPS yöneticisine bağlantı verdiğini ve isteği loga yazdığını sınar.
# Kullandığı: cogs.integrations.BackupDownload.
@pytest.mark.parametrize("uid", [5, 6])
def test_button(tmp_path, monkeypatch, uid):
    monkeypatch.delenv("HOST_ADMIN_ID", raising=False)
    saved(tmp_path, STAMP)
    monkeypatch.setattr("services.backups.FOLDER", tmp_path)
    personal, audit = AsyncMock(), AsyncMock()
    monkeypatch.setattr(integrations, "personal", personal)
    monkeypatch.setattr(integrations, "audit_event", audit)
    panel = Mock(offer_backup=Mock(return_value="https://example.com/x"))
    i = Obj(
        guild_id=1,
        guild=Obj(owner_id=5),
        user=Obj(id=uid),
        client=Obj(allowed={1}, get_cog=lambda _: panel),
        response=AsyncMock(),
    )

    async def run():
        await integrations.BackupDownload(STAMP).callback(i)

    asyncio.run(run())
    if uid == 5:
        view = personal.await_args.kwargs["view"]
        assert view.children[0].url == "https://example.com/x"
        audit.assert_awaited_once()
    else:
        panel.offer_backup.assert_not_called()
        audit.assert_not_awaited()


# Düğmenin yalnızca başarılı yedek bildirimine eklendiğini ve botun kimliği tanıdığını sınar.
# Kullandığı: deploy.monitor.Monitor.deliver.
def test_only_success_has_button(tmp_path, monkeypatch):
    monkeypatch.setattr(monitor, "STATE", tmp_path / "state")
    monkeypatch.setattr(monitor, "SOCKET", tmp_path / "socket")
    monkeypatch.setattr(monitor.asyncio, "sleep", AsyncMock(side_effect=asyncio.CancelledError))

    async def run():
        hooks = Mock(targets={}, send=AsyncMock(return_value="sent"))
        watch = monitor.Monitor({}, hooks)
        watch.pending[:] = [
            ["backup", monitor.BACKUP_DONE, monitor.status("success"), STAMP],
            ["backup", monitor.BACKUP_DONE, monitor.status("exit-code"), STAMP],
            ["system", "Başka", monitor.status("success"), STAMP],
        ]
        with pytest.raises(asyncio.CancelledError):
            await watch.deliver()
        return [call.args[1].button for call in hooks.send.await_args_list]

    first, *others = asyncio.run(run())
    pattern = integrations.BackupDownload.__discord_ui_compiled_template__
    assert pattern.fullmatch(first[1]) and others == [None, None]


# Discord düğmeyi reddederse bildirimin düğmesiz iletildiğini sınar.
# Kullandığı: services.webhooks.WebhookManager.send.
def test_button_rejected():
    bodies = []

    async def hook(request):
        bodies.append(await request.json())
        return web.Response(status=400 if "components" in bodies[-1] else 204)

    async def run():
        app = web.Application()
        app.router.add_post("/", hook)
        async with TestServer(app) as server, ClientSession() as session:
            target = Target(URL, "Yedek", enabled=True)
            target.url = str(server.make_url("/"))
            manager = WebhookManager(session, {"backup": target})
            return await manager.send("backup", Event("a", "b", button=("İndir", "hb:backup:1")))

    assert asyncio.run(run()) == "sent"
    assert ["components" in body for body in bodies] == [True, False]
