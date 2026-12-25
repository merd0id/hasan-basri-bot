import asyncio
from io import BytesIO
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord
import pytest
from PIL import Image, ImageColor

from cogs.ranks import Leaderboard, Ranks
from database.store import Store
from services.canvas import (
    ACCENT,
    OUTER,
    THEMES,
    TRACK,
    WHITE,
    Canvas,
    font,
    has_glyph,
    number,
    runs,
)
from services.ranking import Score, today
from services.social_cards import leaderboard_card, leaders_card, rank_card


# Üretilen kartın istenen noktasındaki rengi okur.
# Çağıran: test_rank_bar_follows_progress, test_photo_and_broken_photo,
# test_cards_share_the_same_frame.
def pixel(card, point):
    with Image.open(card) as image:
        return image.convert("RGB").getpixel(point)


# Dosya gönderme izni değiştirilebilen sahte üye etkileşimi üretir.
# Çağıran: test_level_reply.exercise, test_leaderboard_picture.exercise,
# test_leaderboard_command.exercise.
def interaction(store, attach=True):
    member = Obj(id=1, display_name="Gökçe 🎮", mention="<@1>")
    guild = Obj(id=1, get_member={1: member}.get)
    return Obj(
        user=member,
        guild=guild,
        guild_id=1,
        client=Obj(store=store, allowed={1}),
        command=Obj(name="seviye", qualified_name="seviye"),
        extras={},
        app_permissions=discord.Permissions(attach_files=attach),
        response=AsyncMock(),
        followup=AsyncMock(),
        edit_original_response=AsyncMock(),
        delete_original_response=AsyncMock(),
    )


# Boş bellek veritabanı verir ve test sonunda kapatır.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store.
@pytest.fixture
def store():
    value = Store(":memory:")
    yield value
    value.db.close()


# Seviye çubuğunun puan oranı kadar dolduğunu ve özel rengi kullandığını sınar.
# Kullandığı: pixel, services.social_cards.rank_card.
def test_rank_bar_follows_progress():
    # İkinci seviye 100 ile 400 XP arasındadır. 250 XP çubuğu yarıya kadar doldurur.
    assert pixel(rank_card("Ada", 250, "#1"), (400, 214)) == ImageColor.getrgb(ACCENT)
    assert pixel(rank_card("Ada", 250, "#1"), (700, 214)) == ImageColor.getrgb(TRACK)
    assert pixel(rank_card("Ada", 100, "#1"), (275, 214)) == ImageColor.getrgb(TRACK)
    rim = rank_card("Ada", 250, "#1", colors={"bar": "#FF00FF"})
    assert pixel(rim, (560, 194)) == (255, 0, 255)


# Profil fotoğrafının çizildiğini, bozuk dosyada kartın yine üretildiğini sınar.
# Kullandığı: pixel, services.social_cards.rank_card.
def test_photo_and_broken_photo():
    source = BytesIO()
    Image.new("RGB", (128, 128), "#FF0000").save(source, "PNG")
    assert pixel(rank_card("Ada", 5, "#1", source.getvalue()), (130, 141)) == (255, 0, 0)
    assert pixel(rank_card("🎮", 5, "—", b"bozuk"), (60, 141)) == ImageColor.getrgb(TRACK)


# Uzun ad ve büyük sayılarda kartların boyutunu koruduğunu doğrular.
# Kullandığı: services.social_cards.rank_card, services.social_cards.leaderboard_card.
@pytest.mark.parametrize("theme", [None, "lav", "yok"])
def test_extreme_values(theme):
    with Image.open(rank_card("W" * 32, 10**12, "#123456", theme=theme)) as image:
        assert image.size == (934, 282)
    rows = [("#1234567", "W" * 32, "123456789 puanlı mesaj", None, True)] * 10
    with Image.open(leaderboard_card("Başlık", "Tarih", rows)) as image:
        assert image.size == (934, 880)


# Kısaltılan sayının gerçek değerden büyük gösterilmediğini sınar.
# Kullandığı: services.canvas.number.
def test_number_never_rounds_up():
    assert [number(v) for v in (0, 9999, 10000, 12399, 999999, 1500000)] == [
        "0",
        "9.999",
        "10B",
        "12,3B",
        "999,9B",
        "1,5M",
    ]


# Görsel izni yoksa seviye komutunun metin kartı gönderdiğini sınar.
@pytest.mark.parametrize("attach", [True, False])
def test_level_reply(store, attach):
    # Seviye komutunu çalıştırıp dosya veya metin yanıtını inceler.
    # Çağıran: test_level_reply.
    # Kullandığı: interaction, cogs.ranks.Ranks, cogs.ranks.Ranks.profile.
    async def exercise():
        i = interaction(store, attach)
        ranks = Ranks(Obj(store=store, allowed={1}))
        ranks.refresh = Mock()
        await Ranks.profile.callback(ranks, i)
        sent = i.followup.send.await_args.kwargs
        assert ("file" in sent, "embed" in sent) == (attach, not attach)
        if attach:
            assert "Seviye 1" in sent["file"].description

    asyncio.run(exercise())


# Sıralama görseli üretilemezse listenin metinle gösterildiğini sınar.
@pytest.mark.parametrize("failure", [False, True])
def test_leaderboard_picture(store, monkeypatch, failure):
    # Başka ölçüte geçişi görsel başarılı veya hatalıyken açar.
    # Çağıran: test_leaderboard_picture.
    # Kullandığı: interaction, cogs.ranks.Leaderboard, services.ranking.Score,
    # services.ranking.today.
    async def exercise():
        i = interaction(store)
        if failure:
            monkeypatch.setattr("cogs.ranks.leaderboard_card", Mock(side_effect=OSError()))
        scores = [Score(n, 10, seconds=60) for n in range(2, 14)] + [Score(1, 1, seconds=30)]
        view = Leaderboard(i, scores, "week", "xp", today())
        await view.buttons["seconds"].callback(i)
        i.response.defer.assert_awaited_once()
        sent = i.edit_original_response.await_args.kwargs
        if failure:
            assert sent["attachments"] == [] and "<@2>" in sent["embed"].description
        else:
            (file,) = sent["attachments"]
            assert sent["embed"].image.url == f"attachment://{file.filename}"
            assert not sent["embed"].description
            with Image.open(file.fp) as image:
                assert image.size == (934, 972)

    asyncio.run(exercise())


# Görsel hazırlanırken başka ölçüt seçilirse eski görselin mesaja yazılmadığını sınar.
def test_late_picture_is_dropped(store):
    # İlk görsel sürerken ikinci ölçütü seçer.
    # Çağıran: test_late_picture_is_dropped.
    # Kullandığı: interaction, cogs.ranks.Leaderboard, services.ranking.Score,
    # services.ranking.today.
    async def exercise():
        i = interaction(store)
        view = Leaderboard(i, [Score(1, 10, seconds=60, days=1)], "week", "xp", today())

        # Çizim sırasında gelen ikinci tıklamayı canlandırır.
        # Çağıran: Leaderboard.change.
        async def slow(_):
            view.select("days")

        view.picture = slow
        await view.buttons["seconds"].callback(i)
        i.edit_original_response.assert_not_awaited()

    asyncio.run(exercise())


# Sıralama komutunun görsel iznine göre dosya veya metin seçtiğini doğrular.
@pytest.mark.parametrize("attach", [True, False])
def test_leaderboard_command(store, attach):
    # Sıralama komutunu tek üyeyle çalıştırır.
    # Çağıran: test_leaderboard_command.
    # Kullandığı: interaction, cogs.ranks.Ranks, services.ranking.Score,
    # cogs.ranks.Ranks.leaderboard.
    async def exercise():
        i = interaction(store, attach)
        ranks = Ranks(Obj(store=store, allowed={1}))
        ranks.refresh = Mock()
        ranks.data.scores = Mock(return_value=[Score(1, 10)])
        await Ranks.leaderboard.callback(ranks, i)
        if attach:
            assert i.followup.send.await_args.kwargs["file"].filename == "siralama.png"
        else:
            assert "<@1>" in i.response.send_message.await_args.kwargs["embed"].description

    asyncio.run(exercise())


# Enler kartının görselini, eşitlik metnini ve metne dönüşünü sınar.
@pytest.mark.parametrize("mode", ["image", "failure", "denied", "empty"])
def test_leaders_command(store, monkeypatch, mode):
    # Hepsinin liderleri seçeneğini dört durumda çalıştırır.
    # Çağıran: test_leaders_command.
    # Kullandığı: interaction, cogs.ranks.Ranks, services.ranking.Score,
    # cogs.ranks.Ranks.leaderboard.
    async def exercise():
        i = interaction(store, mode != "denied")
        if mode == "failure":
            monkeypatch.setattr("cogs.ranks.leaders_card", Mock(side_effect=OSError()))
        ranks = Ranks(Obj(store=store, allowed={1}))
        ranks.refresh = Mock()
        scores = [Score(1, 10, seconds=60, days=2), Score(2, 5, days=2)]
        ranks.data.scores = Mock(return_value=[] if mode == "empty" else scores)
        await Ranks.leaderboard.callback(ranks, i, metric="all")
        deferred = mode in ("image", "failure")
        sent = (i.followup.send if deferred else i.response.send_message).await_args.kwargs
        text = sent["embed"].description
        assert ("file" in sent) == (mode == "image")
        if mode == "image":
            assert sent["embed"].image.url == f"attachment://{sent['file'].filename}"
            # Yalnızca eşitlik olan ölçüt metinde yazar.
            assert "Aktif gün" in text and "<@2>" in text and "Ses süresi" not in text
        elif mode == "empty":
            assert "kayıt yok" in text
        else:
            assert "Ses süresi" in text and "<@1>" in text

    asyncio.run(exercise())


# Enler kartının kutu sayısına göre yüksekliğini ve uzun değerlerde sığdığını sınar.
# Kullandığı: services.social_cards.leaders_card.
@pytest.mark.parametrize(("count", "height"), [(1, 298), (3, 472), (4, 472)])
def test_leaders_card_size(count, height):
    rows = [("Puanlı mesaj", "W" * 32, "123456789 puanlı mesaj", None, 12)] * count
    with Image.open(leaders_card("Enler", "Tarih", rows)) as image:
        assert image.size == (934, height)


# Botun bütün görsellerinin aynı dış zemini kullandığını, temanın yalnızca rengi değiştirdiğini
# sınar.
# Kullandığı: services.ranking.Score, services.social_cards.rank_card,
# services.social_cards.leaderboard_card, services.social_cards.promotion_card,
# services.social_cards.arrival_png ve 9 yer daha.
def test_cards_share_the_same_frame():
    """Her görsel aynı dış zemini kullanmalı. Üyenin seçtiği tema yalnızca rengi değiştirir."""
    from datetime import date

    from services.bracket_card import bracket_card
    from services.cards import activity_chart, birthday_card, profile_card, render, wallet_card
    from services.member_colors import name_preview, palette_png
    from services.social_cards import arrival_png, promotion_card

    days = {date(2026, 12, 18): Score(1, 10, 90, 1)}
    cards = [
        rank_card("Ada", 5, "#1"),
        leaderboard_card("Hafta", "Tarih", [("#1", "Ada", "5 XP", None, True)]),
        leaders_card("Enler", "Tarih", [("XP", "Ada", "5 XP", None, 0)]),
        promotion_card("Ada", 1, 2, 150),
        arrival_png("Ada", "Sunucu", 5, None, False),
        bracket_card("Kupa", [[(1, 2, None)]], {1: "Ada", 2: "Ece"}),
        profile_card("Ada", 5, 1, [], None, None),
        wallet_card(5, 1, 1),
        birthday_card("Ada", b"bozuk"),
        activity_chart(list(days), [5], "XP"),
        render("Ada", days[date(2026, 12, 18)], "#1", 2026, days),
        BytesIO(palette_png()),
        BytesIO(name_preview("Ada", 0xFF0000)),
    ]
    assert {pixel(card, (3, 3)) for card in cards} == {ImageColor.getrgb(OUTER)}
    for theme, (outer, _) in THEMES.items():
        for card in (
            rank_card("Ada", 5, "#1", theme=theme),
            profile_card("A", 5, 1, [], theme, None),
        ):
            assert pixel(card, (3, 3)) == ImageColor.getrgb(outer)


# Yazı tipinin Türkçe harfleri çizdiğini ve eksik simgede metni kaybetmediğini doğrular.
# Kullandığı: services.canvas.font, services.canvas.has_glyph, services.canvas.runs,
# services.canvas.Canvas.
def test_bundled_font_draws_turkish_and_falls_back():
    assert font(20).getname()[0] == "Inter"
    assert all(has_glyph(c) for c in "ığüşöçİĞÜŞÖÇ→·…")
    # Yedek yazı tipi olsa da olmasa da metin eksilmemeli.
    assert "".join(part for _, part in runs("Çağrı ∮ ♠")) == "Çağrı ∮ ♠"
    card = Canvas(300, 60)
    assert card.text(0, 40, "Uzun bir üye adı", 30, WHITE, limit=120) <= 120


# Ses grafiğinde saniye yerine okunur süre yazıldığını sınar.
# Kullandığı: services.canvas.Canvas, services.cards.activity_chart, services.ranking.duration.
def test_voice_chart_uses_readable_durations(monkeypatch):
    from datetime import date

    from services.cards import activity_chart
    from services.ranking import duration

    drawn = []
    monkeypatch.setattr(Canvas, "text", lambda self, x, y, text, *a, **k: drawn.append(text) or 0)
    activity_chart([date(2026, 12, 18)], [15300], "Ses", duration)
    assert "4 sa 15 dk" in drawn and "15300" not in drawn
