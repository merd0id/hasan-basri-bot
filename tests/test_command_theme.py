from types import SimpleNamespace as Obj

import discord
import pytest

from core.presentation import (
    ACTIONS,
    CATEGORY,
    GROUPS,
    action_card,
    command_card,
    themed_card,
    warning_card,
)


# Komut kartlarının kendi kategori rengini aldığını ve asıl kartın değişmediğini sınar.
# Kullandığı: core.presentation.themed_card.
def test_theme_categories():
    card = discord.Embed(title="Özet")
    for command, group in CATEGORY.items():
        result = themed_card(card, command)
        assert result.color.value == GROUPS[group][2]
        assert not result.author.name
    assert card.color is None and not card.author.name


# Özel tasarlanan kartın rengini, görselini ve metnini koruduğunu doğrular.
# Kullandığı: core.presentation.themed_card.
def test_theme_preserves_custom_cards():
    card = discord.Embed(title="Özel", color=0xF17652)
    card.set_author(name="Oyuncu").set_image(url="attachment://kart.png")
    assert themed_card(card, "profil").to_dict() == card.to_dict()
    full = discord.Embed(description="a" * 4000)
    for _ in range(2):
        full.add_field(name="A", value="b" * 999)
    assert themed_card(full, "ping").color.value == GROUPS["info"][2]


# İlerleme çubuğunun boş ve taşan değerlerde bozulmadığını sınar.
# Kullandığı: core.presentation.progress.
def test_progress_bounds():
    from core.presentation import progress

    assert progress(0, 0) == "▱" * 10
    assert progress(3, 6).count("▰") == 5
    assert progress(9, 8) == "▰" * 10


# Bütün ceza kartlarında üye, neden, yetkili ve süre bilgisinin bulunduğunu doğrular.
# Kullandığı: core.presentation.action_card.
@pytest.mark.parametrize("action", ACTIONS)
def test_action_card(action):
    target = Obj(id=12, display_name="Deniz", display_avatar=Obj(url="https://example.org/a.png"))
    card = action_card(target, 10, action, 7, "*reklam*", ends=discord.utils.utcnow(), notes=["Ek"])
    fields = {f.name: f.value for f in card.fields}
    assert "Deniz" in card.author.name and card.author.icon_url == "https://example.org/a.png"
    assert fields["Not" if action == "note" else "Sebep"] == r"\*reklam\*"
    assert fields["Yetkili"] == "<@10>" and fields["Dosya"] == "#7" and fields["Bilgi"] == "Ek"
    assert "Bitiş" in fields


# Yeni ceza türü eklenince kart tasarımının unutulmasını yakalar.
def test_every_moderation_action_has_card():
    from services.moderation import ACTION_LABELS

    # Bu işlemler perform dışında yürür ve kendi yanıtlarını kullanır.
    assert set(ACTION_LABELS) - {"content", "decline", "unban", "revoke"} == set(ACTIONS)


# Sunucu simgesi olmasa da uyarı kartının üretilebildiğini sınar.
# Kullandığı: core.presentation.warning_card.
def test_warning_card_without_icon():
    card = warning_card(Obj(name="Sunucu", icon=None), 7, "reklam")
    assert card.author.name == "Sunucu"
    assert [f.value for f in card.fields] == ["reklam", "#7"]


# Komut kartının alt yazısının seçilen üsluba uyduğunu doğrular.
# Kullandığı: core.presentation.command_card.
def test_command_card_footer_follows_tone():
    store = Obj(get=lambda guild, key: tone)
    interaction = Obj(command=Obj(name="ping"), guild=Obj(id=1), client=Obj(store=store))
    tone = None
    assert not command_card(interaction, "Gecikme", "20 ms").footer.text
    tone = "Samimi"
    assert "/yardım" in command_card(interaction, "Gecikme", "20 ms").footer.text


# Kart renklerinin ortak paletten geldiğini kaynak kodda denetler.
def test_card_colors_come_from_the_shared_palette():
    """Yeni kartlar kendi rengini yazmasın. Yayın platformlarının marka renkleri ayrıdır."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    skip = {"core/theme.py", "services/member_colors.py", "cogs/streams.py"}
    found = [
        f"{path.relative_to(root)}: {match}"
        for folder in ("cogs", "core", "services")
        for path in (root / folder).rglob("*.py")
        if path.relative_to(root).as_posix() not in skip
        for match in re.findall(r"colou?r\w*\s*=\s*\(?0x[0-9A-Fa-f]{6}\b", path.read_text("utf8"))
    ]
    assert not found
