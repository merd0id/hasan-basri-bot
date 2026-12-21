import discord

from core.presentation import CATEGORY, GROUPS, themed_card


def test_theme_categories():
    card = discord.Embed(title="Özet")
    for command, group in CATEGORY.items():
        result = themed_card(card, command)
        assert result.color.value == GROUPS[group][2]
        assert result.author.name.endswith("/" + command)
    assert card.color is None and not card.author.name


def test_theme_preserves_custom_cards():
    card = discord.Embed(title="Özel", color=0xF17652)
    card.set_author(name="Oyuncu").set_image(url="attachment://kart.png")
    assert themed_card(card, "profil").to_dict() == card.to_dict()
    full = discord.Embed(description="a" * 4000)
    for _ in range(2):
        full.add_field(name="A", value="b" * 999)
    assert len(themed_card(full, "ping")) == 6000


def test_progress_bounds():
    from core.presentation import progress

    assert progress(0, 0) == "▱" * 10
    assert progress(3, 6).count("▰") == 5
    assert progress(9, 8) == "▰" * 10
