"""Kaldırılan komutların işlevleri ve sınırları devralan komutlarda sürer."""

import asyncio
import json
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import pytest

from cogs.ranks import winners
from core import shortcuts
from core.presentation import CATEGORY
from database.store import MERGED, Denied, Store
from services.ranking import Score, today
from tests.test_manage import bot, g  # noqa: F401
from tests.test_partial_settings import call, context


# Komutun kaydedilmiş erişim kuralını okur.
# Çağıran: test_policies_move_on_upgrade.
def policy(store, name):
    return json.loads(store.get(1, "policy:" + name) or "null")


# Birleştirilen komutların erişim kurallarının yeni komuta kayıpsız geçtiğini sınar.
# Kullandığı: database.store.Store, policy.
def test_policies_move_on_upgrade(tmp_path):
    path = tmp_path / "bot.db"
    store = Store(path)
    for name, value in {
        "geçmiş": [77, 0],
        "sicil": [0, 12],
        "enler": [5, 6],
        "oda": [0, 8],
        "odadavet": [9, 10],
        "çekilişşart": [3, 0],
        "çekilişyönet": [4, 0],
    }.items():
        store.put(1, "policy:" + name, json.dumps(value))
    store.db.close()
    for _ in range(2):
        store = Store(path)
        assert policy(store, "sicil") == [77, 12]
        assert policy(store, "sıralama") == [5, 6]
        assert policy(store, "odapaneli") == [9, 8]
        assert policy(store, "çekilişyönet") == [4, 0]
        assert not any(policy(store, old) for old in MERGED)
        store.db.close()


# Eski adların kalktığını ve hepsinin var olan komuta yöneldiğini denetler.
def test_merged_names_exist():
    assert not CATEGORY.keys() & MERGED.keys()
    assert set(MERGED.values()) <= CATEGORY.keys()


# Kaldırılmış komutun eski kısayolunun ayarları bozmadığını doğrular.
# Kullandığı: core.shortcuts.settings, cogs.rooms.saved, core.shortcuts.mapping.
def test_removed_shortcut_is_ignored(bot):  # noqa: F811
    cfg = shortcuts.settings(bot.store, 1) | {
        "disabled": ["enler", "ping"],
        "aliases": {"enler": "lider", "seviye": "lvl"},
    }
    bot.store.put(1, shortcuts.KEY, json.dumps(cfg))
    saved = shortcuts.settings(bot.store, 1)
    assert saved["disabled"] == ["ping"] and saved["aliases"] == {"seviye": "lvl"}
    assert shortcuts.mapping(saved)["lvl"] == "seviye"


# Sicilin üyeyle, ayrılan hesap kimliğiyle ve seçimsiz açılabildiğini sınar.
# Kullandığı: database.store.Store.reserve, tests.test_partial_settings.context,
# database.store.Denied.
def test_record_without_member(bot, g):  # noqa: F811
    for target in (50, 99):
        bot.store.finish(bot.store.reserve(1, 10, target, "uyar", f"sebep{target}"), "tamamlandı")
    cog, i = bot.get_cog("Moderation"), context(bot, g)

    # Sicil komutunu çağırıp gösterilen metni döndürür.
    # Çağıran: test_record_without_member.
    def record(*args, **kwargs):
        with (
            patch("cogs.moderation.access", lambda i, owner=False: (i.guild, None, None)),
            patch("cogs.moderation.personal", AsyncMock()) as sent,
        ):
            asyncio.run(cog.record.callback(cog, i, *args, **kwargs))
        return sent.await_args.kwargs["embed"].description

    everyone = record()
    assert "sebep50" in everyone and "sebep99" in everyone
    left = record(member_id="99")
    assert "sebep99" in left and "sebep50" not in left
    assert "sebep50" in record(Obj(id=50, bot=True))
    for args, kwargs in (
        ((), {"member_id": "abc"}),
        ((Obj(id=50),), {"member_id": "99"}),
        ((), {"vaka": 1, "karar": "iptal"}),
    ):
        with pytest.raises(Denied):
            record(*args, **kwargs)


# Kanal puanını kapatma işinin birleşen komutta sürdüğünü sınar.
# Kullandığı: tests.test_partial_settings.context, tests.test_partial_settings.call,
# database.store.Denied.
def test_xpayar_closes_channel(bot, g):  # noqa: F811
    i, room = context(bot, g), Obj(id=12)
    with patch.object(bot.get_cog("Ranks"), "refresh") as refresh:
        text = call(bot, "Ranks", "xpconfig", i, puan_kanalı=room, puan_açık=False)
        assert bot.store.get(1, "rank_off:12") == "1" and "<#12>" in text
        call(bot, "Ranks", "xpconfig", i, puan=20)
        assert bot.store.get(1, "rank_off:12") == "1"
        call(bot, "Ranks", "xpconfig", i, puan_kanalı=room, puan_açık=True)
        assert bot.store.get(1, "rank_off:12") is None and refresh.call_count == 2
        with pytest.raises(Denied):
            call(bot, "Ranks", "xpconfig", i, puan_kanalı=room)


# Bütün lider ölçülerinin eşitlikleri ve boş veriyi doğru yazdığını doğrular.
# Kullandığı: services.ranking.Score, cogs.ranks.winners, services.ranking.today.
def test_all_leaders():
    scores = [Score(1, messages=5, days=1), Score(2, messages=5, seconds=90, days=1)]
    text = winners(scores, "day", today())
    assert "<@1> · <@2>" in text and "Ses süresi" in text and "Aktif gün" not in text
    assert "Aktif gün" in winners(scores, "week", today())
    assert "kayıt yok" in winners([], "day", today())


# Kaldırılan davet komutunun oda panelinden aynı üyelik kontrolüyle çalıştığını sınar.
# Kullandığı: tests.test_partial_settings.context, database.store.Denied, cogs.rooms.saved.
def test_room_panel_invites_member(bot, g):  # noqa: F811
    """Davet menüsü, komutu kalkan Guard.invite işlevini çalıştırır."""
    from cogs.rooms import RoomControls, saved

    i = context(bot, g)
    i.guild = Obj(id=1, get_role=lambda rid: None)
    room = Obj(
        id=33,
        mention="#oda",
        set_permissions=AsyncMock(),
        overwrites_for=lambda m: Obj(connect=None),
    )
    i.user.voice = Obj(channel=room)
    bot.store.put(1, "room:33", i.user.id)
    guest = Obj(id=50, bot=False, mention="<@50>", get_role=lambda rid: None)

    # Oda panelindeki davet menüsünden üyeyi seçer.
    # Çağıran: test_room_panel_invites_member.
    # Kullandığı: cogs.rooms.RoomControls.
    async def run():
        view = RoomControls()
        select = next(c for c in view.children if c.custom_id == "hb:room:invite")
        select._values = [guest]
        await select.callback(i)

    # Onaysız üye davet edilemez.
    with pytest.raises(Denied):
        asyncio.run(run())
    guest.get_role = lambda rid: Obj(id=rid)
    with patch("cogs.guard.reply", AsyncMock()):
        asyncio.run(run())
    room.set_permissions.assert_awaited_once()
    assert saved(bot.store, 1, i.user.id)["friends"] == [50]
