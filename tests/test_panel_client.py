"""Panel betiğinin istek akışı ve uzun formların sunucu sınırı."""

import asyncio
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from aiohttp.test_utils import TestClient, TestServer

from cogs.dashboard import ORIGIN, Dashboard
from services import banter
from tests.test_manage import OWNER, bot, g  # noqa: F401

PANEL = Path("services/panel")

# Gerçek request ve ask işlevlerini küçük bir sahte sayfada çalıştırır.
RUN = """
const fs = require("fs"), read = name => fs.readFileSync("services/panel/" + name, "utf8");
const app = read("app.js"), manage = read("manage.js");
const cut = (text, from, to) => text.slice(text.indexOf(from), text.indexOf(to, text.indexOf(from)));
const nodes = {}, said = [], sent = [], drawn = [];
const el = id => nodes[id] ??= {id, hidden: false, open: false, textContent: "", value: "",
  replaceChildren() {}, close() { this.open = false; }, showModal() { this.open = true; }};
const wait = ms => new Promise(done => setTimeout(done, ms));
const send = async (action, more) => {
  sent.push(action);
  await wait(10);
  if (action === "ops") return {status: 500, ok: false, json: async () => ({})};
  return {status: 200, ok: true, json: async () => ({[action]: true})};
};
const code = `
  let session = "a", busy = false, saved = null, successTimer, folder = null;
  const remote = false, reset = () => {}, failed = err => said.push(err.message);
  const say = text => said.push(text), controls = () => ({nodes: [], read: () => ({})});
  const askPreview = () => {}, drawFlows = () => drawn.push("flows"), drawSystems = () => drawn.push("systems");
  ${cut(app, "const READS=", "// Discord'dan alınan tek kullanımlık kodla")}
  ${cut(manage, "let askRun=0;", "// Kapatma düğmesini ilgili pencereye")}
  return {request, ask};`;
const {request, ask} = new Function("el", "send", "said", "drawn", code)(el, send, said, drawn);
(async () => {
  // Hızlı gezinmede iki sayfa da yüklenir.
  await Promise.all([request("flows"), request("systems")]);
  // Aynı anda ikinci değişiklik gönderilmez ve kullanıcı bunu görür.
  await Promise.all([request("set"), request("set")]);
  const writes = sent.filter(x => x === "set").length;
  await request("ops");
  const failure = !el("loadError").hidden && typeof el("loadRetry").onclick === "function";
  // Vazgeçilen işlem bitince sonradan açılan pencere kapanmaz.
  let finish;
  ask({title: "A"}, () => new Promise(done => { finish = done; }));
  el("askForm").onsubmit({preventDefault() {}});
  el("ask").close();
  ask({title: "B"}, async () => {});
  finish("bitti");
  await wait(5);
  console.log(JSON.stringify({drawn, writes, said, failure, open: el("ask").open}));
})();
"""


# Sayfa geçişinin, çift kaydın, yükleme hatasının ve vazgeçilen pencerenin davranışını sınar.
@pytest.mark.skipif(not shutil.which("node"), reason="Node.js kurulu değil")
def test_requests_and_dialogs():
    result = subprocess.run(
        ["node", "-e", RUN], capture_output=True, text=True, encoding="utf8", check=True
    )
    seen = json.loads(result.stdout)
    assert seen["drawn"] == ["flows", "systems"]
    assert seen["writes"] == 1 and any("Önceki işlem" in text for text in seen["said"])
    assert seen["failure"] and seen["open"]


# map ikinci parametre olarak sıra numarası verir. Satırın tıklama işlevi bununla ezilmemeli.
def test_member_rows_keep_their_click():
    for path in PANEL.glob("*.js"):
        assert not re.search(r"\.map\(memberRow\)", path.read_text(encoding="utf8")), path.name


# Hazır cevapların tamamının kaydedildiğini, sınırı aşan isteğin nedenini söylediğini sınar.
# Kullandığı: cogs.dashboard.Dashboard, cogs.dashboard.Dashboard.open_session.
def test_long_forms_are_saved(bot, g, monkeypatch):  # noqa: F811
    bot.get_guild = lambda _: g
    bot.is_ready = lambda: True

    # Denetim kaydı Discord'a gitmeden biter.
    # Çağıran: test_long_forms_are_saved.
    async def quiet(*args, **kwargs):
        return None

    monkeypatch.setattr("cogs.dashboard.audit_event", quiet)

    # Paneli açıp iki isteği sırayla gönderir.
    # Çağıran: test_long_forms_are_saved.
    async def run():
        panel = Dashboard(bot)
        panel.open_session("owner", g, OWNER)
        async with TestClient(TestServer(panel.app())) as client:
            # Kurucu oturumuyla istek gönderir.
            # Çağıran: test_long_forms_are_saved.run.
            async def call(**data):
                response = await client.post(
                    "/api",
                    data=json.dumps(data, ensure_ascii=False).encode(),
                    headers={
                        "Host": "127.0.0.1:8765",
                        "Origin": ORIGIN,
                        "Authorization": "Bearer owner",
                        "Content-Type": "application/json",
                    },
                )
                return response.status, await response.json()

            replies = {kind: list(lines) for kind, lines in banter.REPLIES.items()}
            form = {"op": "banter", "active": False, "level": "normal", "channels": []}
            status, body = await call(action="systemsSave", replies=replies, **form)
            assert status == 200, body
            status, body = await call(action="noteSave", body="x" * 9000)
            assert status == 400 and "çok uzun" in body["problem"]

    asyncio.run(run())


# Gerçek çıkış düğmesini sahte sayfada çalıştırır.
EXIT = """
const app = require("fs").readFileSync("services/panel/app.js", "utf8");
const start = app.indexOf('el("exit").onclick=');
const code = app.slice(start, app.indexOf("\\n};", start) + 3);
const run = async (reply, broken) => {
  const button = {}, seen = {said: 0, reset: 0, gone: ""};
  const location = {replace: to => { seen.gone = to; }};
  const reset = () => { seen.reset++; if (broken) throw Error("temizlik"); };
  new Function("el", "send", "say", "reset", "location", `let session = "a", busy = true; const remote = true; ${code}`)(
    () => button, reply, () => { seen.said++; }, reset, location);
  await button.onclick().catch(() => {});
  return {...seen, locked: button.disabled};
};
(async () => console.log(JSON.stringify([
  await run(async () => ({ok: true, status: 200})),
  await run(async () => ({ok: true, status: 200}), true),
  await run(async () => ({ok: false, status: 401})),
  await run(async () => { throw TypeError("ağ"); }),
])))();
"""


# Çıkışın süren işlemi beklemediğini, temizlik hatasında bile sayfadan ayrıldığını ve bağlantı
# yokken oturumu kapanmış göstermediğini sınar.
@pytest.mark.skipif(not shutil.which("node"), reason="Node.js kurulu değil")
def test_exit_always_leaves():
    result = subprocess.run(
        ["node", "-e", EXIT], capture_output=True, text=True, encoding="utf8", check=True
    )
    done, broken, expired, offline = json.loads(result.stdout)
    for seen in (done, broken, expired):
        assert seen["gone"] == "/" and seen["reset"] == 1 and not seen["said"]
    assert offline == {"said": 1, "reset": 0, "gone": "", "locked": False}


# Panel dosyaları tek betikte birleşir. Aynı adlı iki işlevden yalnızca sonuncusu çalışır.
def test_panel_function_names_are_unique():
    import re
    from collections import Counter
    from pathlib import Path

    names = Counter(
        name
        for path in Path("services/panel").glob("*.js")
        for name in re.findall(
            r"^(?:async )?(?:function|const|let) (\w+)", path.read_text("utf-8"), re.MULTILINE
        )
    )
    assert [name for name, count in names.items() if count > 1] == []
