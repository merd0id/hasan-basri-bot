"""Yerel komut tanımlarından web rehberi ve örnek Discord kartlarını üret."""

import asyncio
import json
from pathlib import Path

from core.bot import create_bot
from core.help_content import GUIDE, TOPICS
from core.help_panel import option_lines, summary
from core.shortcuts import COMMANDS, DEFAULTS
from database.store import Store
from services.cards import profile_card, wallet_card
from services.member_colors import palette_png

ROOT = Path(__file__).resolve().parents[1]


# Komut tanımlarını okuyup sitedeki rehberi ve belge görsellerini yeniler. Komut değişince rehberin
# eski kalmaması için kullanılır.
# Çağıran: modül düzeyi.
# Kullandığı: database.store.Store, core.bot.create_bot, core.bot.Bot.load_modules,
# core.help_panel.summary, core.help_panel.option_lines ve 3 yer daha.
async def main():
    store = Store(":memory:")
    bot = create_bot(store, {1})
    await bot.load_modules()
    entries = [
        [
            name,
            topic,
            summary(bot.tree.get_command(name)),
            *GUIDE[name],
            [option_lines(opt) for opt in bot.tree.get_command(name).to_dict(bot.tree)["options"]],
        ]
        for topic, names in TOPICS.items()
        for name in names
    ]
    store.db.close()
    script = ROOT / "services/site/site.js"
    source = script.read_text(encoding="utf8")
    start, end = source.split("// catalog:start")[0], source.split("// catalog:end")[1]
    data = json.dumps(entries, ensure_ascii=False, indent=2)
    aliases = json.dumps({n: DEFAULTS.get(n, "").split() for n in COMMANDS}, ensure_ascii=False)
    start = start.split("// shortcuts:start")[0]
    start += f"// shortcuts:start\nconst aliases = {aliases};\n"
    script.write_text(
        start + "// catalog:start\nconst guide = " + data + ";\n// catalog:end" + end,
        encoding="utf8",
    )
    assets = ROOT / "docs/assets"
    with profile_card(
        "Hasan Basri",
        287,
        7,
        ["İlk adım", "Takım", "Seri"],
        "galaksi",
        "neon",
        12450,
        (assets / "hasan-basri.png").read_bytes(),
        True,
    ) as image:
        (assets / "profile-current.gif").write_bytes(image.read())
    with wallet_card(12450, 126, 79) as image:
        (assets / "basri-coin.png").write_bytes(image.read())
    (assets / "palette.png").write_bytes(palette_png())


if __name__ == "__main__":
    asyncio.run(main())
