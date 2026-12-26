"""Ağ yoklamaları, arıza bildirimi ve izleyici entegrasyonu."""

import asyncio
import json
import shutil
import ssl
import subprocess
from unittest.mock import AsyncMock, Mock

import pytest

from cogs.integrations import network_lines
from deploy import monitor as module
from deploy.monitor import Monitor, host
from deploy.uptime import message
from services import network_health as nh
from services import system_health
from services.webhooks import Target, WebhookManager

ENDPOINT = "https://discord.com/api/webhooks/" + "1" * 18 + "/" + "x" * 64
UP = {"ok": True, "ms": 40}
DOWN = {"ok": False, "ms": None, "why": "Zaman aşımı"}


# İzlenecek site adreslerinin güvenli biçimde doğrulandığını sınar.
# Kullandığı: services.network_health.targets.
def test_probe_urls():
    found = nh.targets("https://example.com/ https://example.com/panel")
    assert list(found) == ["example.com", "example.com/panel"]
    assert nh.targets("") == {}
    for bad in (
        "http://example.com/",
        "https://user:pw@example.com/",
        "https://example.com/?token=x",
        "https://example.com:22/",
        "https://localhost/",
        " ".join(f"https://a{i}.example.com/" for i in range(6)),
    ):
        with pytest.raises(ValueError):
            nh.targets(bad)


# Kesintinin üç hatadan sonra bir kez ve dönüşte doğru süreyle bildirildiğini sınar.
# Kullandığı: services.network_health.judge.
def test_outage_is_reported_once_with_duration():
    net, names = {}, [nh.DNS, "example.com"]

    # Aynı siteye verilen sonucu istenen saatte değerlendirir.
    # Çağıran: test_outage_is_reported_once_with_duration.
    # Kullandığı: services.network_health.judge.
    def run(result, now):
        return nh.judge(net, {nh.DNS: UP, "example.com": result}, names, now)

    assert not run(UP, 0)
    assert not run(DOWN, 60) and not run(DOWN, 120)
    ((title, body),) = run(DOWN, 180)
    assert title == "🔴 example.com yanıt vermiyor" and "Zaman aşımı" in body
    assert not run(DOWN, 240)
    # Tek başarılı yanıt kesintiyi bitirmez. Süre ilk hatadan ilk kalıcı başarıya kadardır.
    assert not run(UP, 300) and not run(DOWN, 360) and not run(DOWN, 420)
    assert not run(DOWN, 480) and not run(UP, 660)
    ((title, body),) = run(UP, 720)
    assert title == "🟢 example.com geri geldi" and body == "Kesinti · 10 dk"
    assert not run(UP, 780)
    nh.judge(net, {nh.DNS: UP}, [nh.DNS], 800)
    assert list(net["targets"]) == [nh.DNS]


# DNS arızasında her site için ayrı yanlış alarm üretilmediğini sınar.
# Kullandığı: services.network_health.probe, services.network_health.judge,
# cogs.integrations.network_lines, services.network_health.summary.
def test_dns_failure_hides_other_targets(monkeypatch):
    monkeypatch.setattr(nh, "resolve", AsyncMock(return_value=DOWN))
    monkeypatch.setattr(nh, "fetch", AsyncMock(side_effect=AssertionError))
    result = asyncio.run(nh.probe({"example.com": "https://example.com/"}))
    net, names = {}, [nh.DNS, nh.API]
    nh.judge(net, {nh.DNS: UP, nh.API: UP}, names, 0)
    events = [e for i in range(1, 5) for e in nh.judge(net, result, names, i * 60)]
    assert [e[0] for e in events] == ["🔴 DNS yanıt vermiyor"]
    text = network_lines(nh.summary(net))
    assert "🔴 DNS" in text and "⚪ Discord API · DNS bekleniyor" in text


# Sertifika uyarılarının yalnızca önem düzeyi artınca gönderildiğini doğrular.
# Kullandığı: services.network_health.judge.
def test_certificate_warnings():
    net = {}
    titles = []
    for day, left in enumerate((30, 9, 8, 2, 1, 89, 9)):
        rows = nh.judge(net, {"a.com": UP | {"cert": left}}, ["a.com"], day * 86400)
        titles.append(rows[0][0][0] if rows else "")
    assert titles == ["", "🟠", "", "🔴", "", "", "🟠"]


# Ağ hızının ve veri kaybının sayaç farklarından doğru hesaplandığını sınar.
# Kullandığı: services.network_health.flow.
def test_flow():
    old = {"rx": 1000, "tx": 500, "faults": 2, "sent": 100, "again": 1, "syn": 0}
    new = {"rx": 7000, "tx": 3500, "faults": 5, "sent": 1100, "again": 51, "syn": 0}
    assert nh.flow(old, new, 60) == {"rx": 100, "tx": 50, "faults": 3, "loss": 5.0}
    assert nh.flow(old, new | {"sent": 200}, 60)["loss"] is None
    # Port taramasının SYN tekrarları kayıp sayılmaz, kurulmuş bağlantıdaki kayıp sayılır.
    assert nh.flow(old, new | {"again": 609, "syn": 604}, 60)["loss"] == 0.4
    assert nh.flow(old, new | {"syn": 60}, 60)["loss"] == 0
    assert nh.flow(new, old, 60) == {} and nh.flow(None, new, 60) == {}


# Sanal ağ kartlarının trafik toplamına karışmadığını doğrular.
# Kullandığı: services.network_health.counters.
def test_counters_skip_virtual_links(monkeypatch):
    row = " ".join(str(n) for n in range(1, 17))
    files = {
        "/proc/net/dev": ["Inter-| x", " face |y"]
        + [f"{name}: {row}" for name in ("lo", "eth0", "docker0", "veth1a", "br-9")],
        "/proc/net/snmp": ["Tcp: InSegs OutSegs RetransSegs", "Tcp: 9 80 3"],
        "/proc/net/netstat": [
            "TcpExt: SyncookiesSent TCPSynRetrans",
            "TcpExt: 0 2",
            "IpExt: InOctets",
            "IpExt: 5",
        ],
    }
    for target in (nh, system_health):
        monkeypatch.setattr(target, "lines", lambda path: files.get(path, []))
    expected = {"rx": 1, "tx": 9, "faults": 3 + 4 + 11 + 12, "sent": 80, "again": 3, "syn": 2}
    assert nh.counters() == expected
    # Eski çekirdekte SYN sayacı yoksa ölçüm sürer.
    del files["/proc/net/netstat"]
    assert nh.counters() == expected | {"syn": 0}
    files["/proc/net/dev"] = []
    assert nh.counters() is None


# Ağ geçmişinin sınırlı kaldığını ve erişilebilirlik oranını doğru hesapladığını sınar.
# Kullandığı: services.network_health.record, services.network_health.summary,
# services.network_health.brief.
def test_history_is_bounded():
    net = {}
    for i in range(300 * 5):
        result = {nh.DNS: UP, nh.API: DOWN if i % 10 == 0 else UP}
        nh.record(net, i * 60, result, {"rx": 100, "tx": 50})
    data = nh.summary(net)
    assert len(data["history"]) == 288 and data["history"][-1][1:] == [40, 100, 50]
    assert data["uptime"] == 90.0 and "%90.00" in nh.brief(net)
    # Kontrol soketinin istemcisi tek satırda en fazla 64 KiB okur.
    assert len(json.dumps(data)) < 32000
    assert nh.brief({}) == "" and nh.summary({})["targets"] == []


# Yeni servis ve bellek hatalarının eskiler tekrarlanmadan bildirildiğini doğrular.
# Kullandığı: deploy.monitor.host.
def test_host_events():
    s = {}
    assert not host(s, ["hasan-basri-bot.service"], 4, "a", 10)
    events = host(s, ["caddy.service"], 6, "a", 20)
    assert [e[1] for e in events] == ["🔴 Servis başarısız", "🔴 Bellek yetersiz"]
    assert "2 süreci" in events[1][2]
    assert not host(s, ["caddy.service"], 6, "a", 30)
    assert not host(s, [], 9, "b", 40)
    assert len(host(s, ["caddy.service"], None, "b", 50)) == 1


# Ağ hatalarının izleme durumuna ve bildirim kuyruğuna ulaştığını sınar.
def test_monitor_queues_network_events(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "STATE", tmp_path / "state")
    monkeypatch.setattr(module, "probe", AsyncMock(return_value={nh.DNS: UP, nh.API: DOWN}))
    samples = iter(
        {"rx": 0, "tx": 0, "faults": 0, "sent": n * 1000, "again": n * 300, "syn": 0}
        for n in range(9)
    )
    monkeypatch.setattr(module, "counters", lambda: next(samples))

    # Dört ağ ölçümü yapıp yönetim durumunu okur.
    # Çağıran: test_monitor_queues_network_events.
    # Kullandığı: deploy.monitor.Monitor, services.webhooks.WebhookManager,
    # services.webhooks.Target, deploy.monitor.Monitor.network.
    async def run():
        watch = Monitor({}, WebhookManager(Mock(), {"system": Target(ENDPOINT, "t", enabled=True)}))
        for _ in range(4):
            await watch.network()
        return watch, await watch.command({"action": "status"})

    watch, status = asyncio.run(run())
    titles = [row[1] for row in watch.pending]
    assert titles == ["🔴 Discord API yanıt vermiyor", "🔴 Kritik · TCP yeniden gönderim"]
    assert status["timeline"][-1][1] == titles[0]
    assert status["network"]["flow"]["loss"] == 30
    assert json.loads((tmp_path / "state").read_text())["net"]["targets"]


# Site ve VPS hatalarının farklı başlıklarla anlatıldığını sınar.
# Kullandığı: deploy.uptime.message.
def test_external_messages():
    assert "Site" in message("failure", "site").title
    assert "VPS" in message("failure", "ssh").title
    assert "yeniden" in message("success", "").title


# Site yoklamasının geçerli sertifika, hata ve kapalı bağlantıyı ayırdığını gerçek TLS ile sınar.
@pytest.mark.skipif(not shutil.which("openssl"), reason="openssl yok")
def test_fetch_over_tls(tmp_path):
    key, crt = tmp_path / "k", tmp_path / "c"
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "20"]
        + ["-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"]
        + ["-keyout", key, "-out", crt],
        check=True,
        capture_output=True,
    )
    server_side = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_side.load_cert_chain(crt, key)
    trusted = ssl.create_default_context(cafile=crt)
    replies = [b"HTTP/1.1 302 Found\r\n", b"HTTP/1.1 502 Bad Gateway\r\n", b"SSH-2.0\r\n", b""]

    # Yerel TLS sunucusuna farklı yanıtlar verdirip hepsini yoklar.
    # Çağıran: test_fetch_over_tls.
    # Kullandığı: services.network_health.fetch.
    async def run():
        # Bağlanan istemciye sıradaki hazır yanıtı gönderir.
        # Çağıran: test_fetch_over_tls.run.
        async def serve(reader, writer):
            await reader.readline()
            writer.write(replies.pop(0))
            writer.close()

        async with await asyncio.start_server(serve, "localhost", 0, ssl=server_side) as server:
            url = f"https://localhost:{server.sockets[0].getsockname()[1]}/"
            rows = [await nh.fetch(url, context=trusted) for _ in range(4)]
            rows.append(await nh.fetch(url))
        rows.append(await nh.fetch(url, context=trusted))
        return rows

    good, gateway, invalid, empty, untrusted, refused = asyncio.run(run())
    assert good["ok"] and good["cert"] == 19 and good["ms"] >= 0
    assert gateway["why"] == "HTTP 502" and not gateway["ok"]
    assert invalid["why"] == empty["why"] == "Geçersiz yanıt"
    assert untrusted["why"] == "Sertifika geçersiz"
    assert refused["why"] == "Bağlantı kurulamadı"
