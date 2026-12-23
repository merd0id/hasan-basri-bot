"""Canlı durum sayfası ve mesaj önizlemeleri."""

import asyncio
import json
import time
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import discord
import pytest

from database.store import Denied
from services import live_panel, live_status, member_panel, previews, setup_panel, shop
from tests.test_manage import MEMBER, OWNER, bot, g, room, seed  # noqa: F401


# Üyeleri farklı durumda olan canlı panel test sunucusunu hazırlar.
# Çağıran: pytest, adını parametre olarak alan testler.
@pytest.fixture
def awake(bot, g):  # noqa: F811
    """Durum izni açık, dört üyesi farklı durumda olan sunucu."""
    bot._connection._intents.presences = True
    states = [discord.Status.online, discord.Status.idle, discord.Status.dnd]
    for member, status in zip(g.members, states, strict=False):
        member.status = status
    for member in [*g.members, g.me]:
        member.display_avatar.replace.return_value.read = AsyncMock(return_value=b"")
    g.members[0].activities = (
        discord.CustomActivity("gizli not"),
        discord.Game("Valorant"),
    )
    return bot, g


# İstenen mesaj önizlemesini kurucu adına üretir.
# Çağıran: test_previews_never_send_or_write, test_gallery_images,
# test_preview_matches_sent_message, test_preview_reports_bad_fields ve 2 yer daha.
# Kullandığı: services.previews.show.
def show(bot, g, kind, **data):  # noqa: F811
    return asyncio.run(previews.show(bot, g, OWNER, {"kind": kind, **data}))


# Çevrimiçi durumların ve ses odasındaki kişilerin doğru gösterildiğini, özel notun gizlendiğini
# sınar.
# Kullandığı: tests.test_manage.bot, services.live_status.overview, tests.test_manage.g,
# services.live_panel.counts.
def test_status_counts(awake):
    bot, g = awake  # noqa: F811
    bot.store.db.execute(
        "INSERT INTO stat_session VALUES(1,?,?,?,60)", (MEMBER, 1000, int(time.time()))
    )
    data = live_status.overview(bot, g)
    assert data["states"] == {"online": 1, "idle": 1, "dnd": 1, "offline": 1}
    assert [p["name"] for p in data["lists"]["offline"]] == ["Misafir"]
    # Üyenin yazdığı özel durum metni panele taşınmaz.
    assert data["lists"]["online"][0]["doing"] == "🎮 Valorant"
    (person,) = data["rooms"][0]["people"]
    assert person["name"] == "Ada" and person["since"] == 1000
    assert person["mute"] and person["stream"] and not person["deaf"]
    live = live_panel.counts(bot, g)
    assert live["rooms"] == [["Sohbet", 1]] and live["states"]["offline"] == 1


# Dolu ses odasının boş odadan önce geldiğini doğrular.
# Kullandığı: tests.test_manage.g, tests.test_manage.room, services.live_status.rooms,
# tests.test_manage.bot.
def test_busy_rooms_first(awake):
    bot, g = awake  # noqa: F811
    g.voice_channels.insert(0, room(21, "Boş", discord.VoiceChannel))
    assert [r["name"] for r in live_status.rooms(bot, g, True)] == ["Sohbet", "Boş"]


# Durum izni veya üye listesi yokken yanlışlıkla çevrimdışı sayısı verilmediğini sınar.
# Kullandığı: tests.test_manage.bot, tests.test_manage.g, services.live_status.overview,
# database.store.Denied, services.member_panel.search.
@pytest.mark.parametrize("reason", ["intent", "chunk"])
def test_status_unknown(awake, reason):
    """Bilgi yokken herkesi çevrimdışı gösterme."""
    bot, g = awake  # noqa: F811
    if reason == "intent":
        bot._connection._intents.presences = False
    else:
        g.chunked = False
    data = live_status.overview(bot, g)
    assert data["states"] is None and not data["lists"]
    assert data["loading"] is (reason == "chunk")
    assert "state" not in data["rooms"][0]["people"][0]
    with pytest.raises(Denied):
        asyncio.run(member_panel.search(bot, g, {"filter": "online"}))


# Üye aramasının çevrimiçi ve çevrimdışı seçeneklerini doğrular.
def test_status_filter(awake):
    bot, g = awake  # noqa: F811

    # Seçilen filtreyle bulunan üyelerin ad ve durumlarını döndürür.
    # Çağıran: test_status_filter.
    # Kullandığı: services.member_panel.search, tests.test_manage.bot, tests.test_manage.g.
    def names(kind):
        found = asyncio.run(member_panel.search(bot, g, {"filter": kind}))
        return {(r["name"], r["state"]) for r in found["rows"]}

    assert names("online") == {("Kurucu", "online"), ("Deniz", "idle"), ("Ada", "dnd")}
    assert names("offline") == {("Misafir", "offline")}


# Bütün önizlemelerin mesaj göndermeden ve kayıt değiştirmeden çalıştığını sınar.
# Kullandığı: tests.test_manage.seed, tests.test_manage.bot, tests.test_manage.g, show.
def test_previews_never_send_or_write(awake):
    """Hiçbir önizleme Discord’a mesaj göndermez ve veritabanını değiştirmez."""
    bot, g = awake  # noqa: F811
    seed(bot)
    for member in g.members:
        member.send = AsyncMock()
    before = list(bot.store.db.iterdump())
    extra = {"drawEdit": {"id": "500"}, "drawRules": {"id": "500", "values": {"days": 3}}}
    for kind in previews.KINDS:
        for values in ({}, {"values": {}}):
            found = show(bot, g, kind, **values | extra.get(kind, {}))
            json.dumps(found)
            assert found["messages"] or found["note"], kind
    for group, name in previews.SETUP:
        assert group in setup_panel.GROUPS
        show(bot, g, "setup", group=group, name=name, values={})
    assert list(bot.store.db.iterdump()) == before
    for target in [*g.members, *g.text_channels]:
        target.send.assert_not_awaited()


# Önizleme galerisindeki kart görsellerinin üretildiğini doğrular.
# Kullandığı: show, tests.test_manage.bot, tests.test_manage.g.
def test_gallery_images(awake):
    bot, g = awake  # noqa: F811
    for kind in ("promotion", "birthday", "rank", "profile", "wallet"):
        assert show(bot, g, kind, member=str(MEMBER))["messages"][0]["image"].startswith("iVBOR")


# Paneldeki önizlemenin gerçekten gönderilen mesajla aynı olduğunu sınar.
# Kullandığı: tests.test_manage.g, show, tests.test_manage.bot.
def test_preview_matches_sent_message(awake):
    """Önizleme, aynı formun kanala gönderdiği içerikle aynıdır."""
    bot, g = awake  # noqa: F811
    channel = g.text_channels[0]
    channel.permissions_for = lambda who: discord.Permissions.all()
    form = {"title": "Duyuru", "body": "**Selam** <@50>", "card": True}
    draw = {"prize": "Nitro", "minutes": 5, "winners": 2, "capacity": 9, "role": "5", "xp": 3}

    # Duyuru ve çekilişi hem gönderip hem önizleyerek karşılaştırır.
    # Çağıran: test_preview_matches_sent_message.
    # Kullandığı: services.live_panel.act, tests.test_manage.bot, tests.test_manage.g,
    # services.previews.show.
    async def run():
        with (
            patch("cogs.events.time.time", return_value=1000),
            patch("services.previews.time.time", return_value=1000),
        ):
            for view, op, kind, values in (
                ("channels", "send", "send", form),
                ("draws", "create", "draw", draw),
            ):
                data = {"view": view, "op": op, "channel": "12", "values": values}
                await live_panel.act(bot, g, OWNER, data)
                sent = channel.send.await_args.kwargs
                found = await previews.show(
                    bot, g, OWNER, {"kind": kind, "channel": "12", "values": values}
                )
                message = found["messages"][0]
                assert message["embed"] == sent["embed"].to_dict()
                assert message["to"] == "#genel" and not found["problem"]
                if sent.get("view"):
                    assert message["rows"] == sent["view"].to_components()

    asyncio.run(run())
    assert show(bot, g, "send", values=form)["names"] == {"@50": "Ada"}


# Hatalı form alanlarının açıklamayla, boş alanların uyarısız gösterildiğini sınar.
# Kullandığı: show, tests.test_manage.bot, tests.test_manage.g, database.store.Denied,
# services.previews.show.
def test_preview_reports_bad_fields(awake):
    bot, g = awake  # noqa: F811
    found = show(bot, g, "poll", values={"question": "Ne?", "answers": "Tek"})
    assert "2–6" in found["problem"]
    assert found["messages"][0]["poll"]["question"] == "Ne?"
    found = show(bot, g, "draw", values={"prize": "x", "minutes": 0, "winners": 1})
    assert "Süre" in found["problem"]
    # Henüz doldurulmamış alan hata sayılmaz.
    assert not show(bot, g, "draw", values={"prize": "", "minutes": 5})["problem"]
    for data in ({"kind": "yok"}, {"kind": "setup", "group": "guard"}, {"kind": ["send"]}):
        with pytest.raises(Denied):
            asyncio.run(previews.show(bot, g, OWNER, data))


# Kaydedilmemiş ayarın önizlemede görünüp veritabanına yazılmadığını doğrular.
# Kullandığı: show, tests.test_manage.bot, tests.test_manage.g.
def test_setup_draft_preview(awake):
    """Kaydedilmemiş metin önizlemede görünür, kayıt değişmez."""
    bot, g = awake  # noqa: F811
    text = "Bravo {üye}: {seviye}"
    found = show(bot, g, "setup", group="xp", name="", values={"text": text, "channel": "12"})
    assert found["messages"][0]["content"] == f"Bravo <@{OWNER}>: 2"
    assert found["messages"][0]["to"] == "#genel"
    assert not bot.store.get(1, "level_text")
    found = show(
        bot, g, "setup", group="counter", name="counters", values={"kind": "aktif", "role": ""}
    )
    assert found["messages"][0]["room"] == "Aktif • 3"
    found = show(bot, g, "setup", group="selectable", name="roles", values={"role": "5"})
    assert "<@&5>" in found["messages"][0]["content"] and found["names"]["@&5"] == "Oyuncu"


# Taslak ürünün mağaza önizlemesinde göründüğünü ama satışa çıkmadığını sınar.
# Kullandığı: show, tests.test_manage.bot, tests.test_manage.g, services.shop.listing.
def test_market_draft(awake):
    bot, g = awake  # noqa: F811
    values = {"name": "Efsane", "kind": "title", "price": 90, "days": 0}
    fields = show(bot, g, "market", values=values)["messages"][0]["embed"]["fields"]
    assert fields[-1]["name"].endswith("Efsane") and "90 BC" in fields[-1]["value"]
    assert not shop.listing(bot.store.db, 1)


# Varsayılanı sıfır olan form alanının boş sanılmadığını doğrular.
def test_zero_default_reaches_form():
    fields = {f.key: f.view() for f in live_panel.DRAW}
    assert fields["capacity"]["default"] == 0 and "default" not in fields["prize"]


# Önizleme düzenleme düğmelerinin var olan panel sayfasına gittiğini denetler.
# Kullandığı: services.previews.gallery.
def test_gallery_edit_pages():
    """Ayarını düzenle düğmesi var olan sayfaya gider."""
    from pathlib import Path

    html = Path("services/panel/index.html").read_text(encoding="utf8")
    for _, rows in previews.gallery():
        for row in rows:
            page = row[-1]
            if page.startswith("setup:"):
                assert page[6:] in setup_panel.GROUPS
            elif page:
                assert f'<section id="{page}" class="page"' in html


# Özel durum notunun ve bilinmeyen etkinliğin üyenin yanında yazılmadığını sınar.
# Kullandığı: services.live_status.activity.
def test_activity_ignores_unknown():
    member = Obj(activities=(discord.CustomActivity("selam"), Obj(type=None, name="x")))
    assert live_status.activity(member) == ""
