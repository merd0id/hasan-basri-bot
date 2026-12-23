"""Tanıtım sitesindeki oyunların ve paketlerin botla aynı kaldığını doğrula."""

import json
import random
import re
import shutil
import subprocess
from pathlib import Path
from zipfile import ZipFile

import pytest

from core.config import VERSION
from services import games
from services.member_colors import PALETTE

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "services/site"
RUN = """
const r = require(process.argv[1]);
const q = JSON.parse(require("fs").readFileSync(0, "utf8"));
console.log(JSON.stringify({
  corners: r.CORNERS, wheel: r.WHEEL, prizes: r.PRIZES,
  roulette: q.picks.map(p => r.WHEEL.map(n => r.roulette(p, n))),
  colors: r.WHEEL.map(r.color), poker: q.poker.map(r.poker), slot: ["AAA", "ABA", "ABC"].map(s => r.slot(s)),
  hands: q.hands.map(([state, action]) => [r.hand(state, action), state.player, state.dealer]),
}));
"""


# Sitedeki oyun kurallarının botla aynı sonucu verdiğini binlerce elde sınar.
# Kullandığı: services.games.deal, services.games.hand, services.games.color,
# services.games.roulette, services.games.poker.
@pytest.mark.skipif(not shutil.which("node"), reason="Node.js kurulu değil")
def test_rules_match_bot():
    rng = random.Random(5)
    picks = [*games.COLORS, *games.OUTSIDE, *games.RANGES, *map(str, range(37))]
    deck = [r + s for r in "23456789TJQKA" for s in "♠♥♣♦"]
    poker = [rng.sample(deck, 5) for _ in range(3000)]
    # Rastgele örneklemde nadir çıkan eller.
    poker += [
        text.split()
        for text in (
            "A♠ K♠ Q♠ J♠ T♠",
            "A♥ 2♥ 3♥ 4♥ 5♥",
            "A♥ 2♠ 3♥ 4♥ 5♥",
            "9♠ 9♥ 9♣ 9♦ 2♠",
            "9♠ 9♥ 9♣ 2♦ 2♠",
            "2♠ 9♠ 4♠ J♠ K♠",
            "Q♠ K♥ A♥ 2♥ 3♥",
        )
    ]
    hands, expected = [], []
    for n in range(1500):
        state = games.deal(20)
        action = ("başla", "kart", "dur")[n % 3]
        hands.append([json.loads(json.dumps(state)), action])
        state["token"] = ""
        turn = games.hand(state, action)
        expected.append([turn.payout, state["player"], state["dealer"]])
    result = json.loads(
        subprocess.run(
            ["node", "-e", RUN, str(SITE / "gallery/games.js")],
            input=json.dumps({"picks": picks, "poker": poker, "hands": hands}),
            capture_output=True,
            text=True,
            encoding="utf8",
            check=True,
        ).stdout
    )
    assert result["corners"] == [list(c) for c in games.CORNERS]
    assert result["wheel"] == list(games.WHEEL) and result["prizes"] == list(games.PRIZES)
    assert result["colors"] == [games.color(n) for n in games.WHEEL]
    assert result["roulette"] == [[games.roulette(p, n) for n in games.WHEEL] for p in picks]
    assert result["poker"] == [list(games.poker(cards)) for cards in poker]
    assert result["slot"] == [10, 1, 0]
    assert result["hands"] == expected


MOVE = """
const source = require("fs").readFileSync(process.argv[1], "utf8");
const body = source.match(/async function move\\([\\s\\S]*?\\n  }/)[0];
const move = new Function("still", body + "; return move;")({matches: false});
const node = {style: {transform: ""}, animate: () => ({
  finished: Promise.resolve(), finish() {}, cancel() {}, commitStyles() {},
})};
move(node, [{transform: "rotateX(0deg)"}, {transform: "rotateX(1980deg)"}], {duration: 1})
  .then(() => console.log(node.style.transform));
"""


# Safari'de zar animasyonunun son karede kaldığını doğrular.
@pytest.mark.skipif(not shutil.which("node"), reason="Node.js kurulu değil")
def test_animation_keeps_last_frame_without_commit_styles():
    """Safari commitStyles sonucunu uygulamaz. Son kare yine de kalmalı."""
    result = subprocess.run(
        ["node", "-e", MOVE, str(SITE / "gallery/games.js")],
        capture_output=True,
        text=True,
        encoding="utf8",
        check=True,
    )
    assert result.stdout.strip() == "rotateX(1980deg)"


# Site sürümünün, dosyalarının ve renklerinin botla uyuştuğunu, satır içi kod olmadığını sınar.
def test_page_files_and_version():
    html = (SITE / "index.html").read_text(encoding="utf8")
    script = (SITE / "site.js").read_text(encoding="utf8")
    css = (SITE / "site.css").read_text(encoding="utf8")
    assert set(re.findall(r"\?v=([\d.]+)", html)) == {VERSION} and f"v{VERSION}<" in html
    # İçerik güvenliği ilkesi satır içi kod ve stile izin vermez.
    assert not re.search(r"<script(?! src)|<style|\sstyle=|\son\w+=", html)
    used = set(re.findall(r"gallery/([\w.-]+\.\w+)", html + css))
    used |= {f"panel-{name}.webp" for name in re.findall(r'data-shot="([\w-]+)"', html)}
    used |= {f"{name}.webp" for name in re.findall(r'\["(kart-\w+)"', script)}
    assert used <= {path.name for path in (SITE / "gallery").iterdir()}
    colors = json.loads(re.search(r"const palette = (\{.*?\});", script)[1])
    assert colors == {name: f"#{code:06x}" for name, code in PALETTE.items()}


# İndirilen WordPress paketinin sitenin son dosyalarını içerdiğini doğrular.
def test_packages_are_current():
    with ZipFile(ROOT / "docs/downloads/hasan-basri-wordpress.zip") as package:
        names = set(package.namelist())
        assert {"hasan-basri/hasan-basri.php", "hasan-basri/frame.js"} <= names
        for path in (SITE / "gallery").iterdir():
            assert package.read(f"hasan-basri/site/gallery/{path.name}") == path.read_bytes()
        assert package.read("hasan-basri/site/site.css") == (SITE / "site.css").read_bytes()
        page = package.read("hasan-basri/site/index.html").decode()
        # Eklenti alt klasörde çalışır. Kökten başlayan yol kalmamalı.
        assert not re.search(r'(?:src|href)="/', page)
        plugin = package.read("hasan-basri/hasan-basri.php")
        assert plugin == (ROOT / "deploy/wordpress/hasan-basri.php").read_bytes()
