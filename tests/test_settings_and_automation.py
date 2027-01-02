"""Ayar komutlarının yazılmayan alanları koruduğunu ve otomasyonun hatada sürdüğünü sınar."""

import asyncio
import json
from datetime import date
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock, patch

import discord
import pytest

from cogs.admin import set_lock
from cogs.automation import Automation
from core.audit_details import PERMISSIONS
from core.bot import create_bot
from database.store import Denied, Store
from services import setup_panel
from services import welcome_center as wc
from services.ranking import birthdays
from tests.test_manage import bot, g  # noqa: F401


# Her sınama için ayrı ve boş bir veri deposu açar.
@pytest.fixture
def store(tmp_path):
    data = Store(tmp_path / "bot.sqlite3")
    yield data
    data.db.close()


# Discord'un verdiği HTTP hatasını üretir.
# Çağıran: bu dosyadaki sınamalar.
def failure(kind=discord.Forbidden, status=403):
    return kind(Obj(status=status, reason="hata"), {"code": 50013, "message": "hata"})


# Komutu kurucu olarak çalıştırır ve üyeye giden metni verir.
# Çağıran: bu dosyadaki sınamalar.
def call(client, module, cog, name, *args, guild=None, **kwargs):
    guild = guild or Obj(id=1, get_channel=lambda _: None)
    i = Obj(
        client=client,
        guild=guild,
        guild_id=1,
        user=Obj(id=10),
        response=Obj(defer=AsyncMock(), send_message=AsyncMock(), is_done=lambda: False),
    )
    part = client.get_cog(cog)
    with (
        patch(f"cogs.{module}.reply", AsyncMock()) as sent,
        patch(f"cogs.{module}.access", lambda *_: (guild, None, None)),
    ):
        asyncio.run(getattr(part, name).callback(part, i, *args, **kwargs))
    return sent.await_args.args[2] if sent.await_args else ""


# Bonus vermenin davet hedefini, takibi kapatmanın ödülü silmediğini sınar.
def test_invite_settings_are_kept(bot):  # noqa: F811
    get = lambda key: bot.store.get(1, key)
    call(bot, "safety", "Safety", "configure", False, 5)
    text = call(bot, "safety", "Safety", "configure", False, üye=Obj(id=7, mention="<@7>"), bonus=3)
    assert get("goal") == "5" and get("bonus:7") == "3" and "Hedef • 5" in text
    with pytest.raises(Denied, match="birlikte"):
        call(bot, "safety", "Safety", "configure", False, üye=Obj(id=7))
    assert get("bonus:7") == "3"
    call(bot, "safety", "Safety", "configure", False, 0)
    assert get("goal") == "0"


# Karşılama kanalını değiştirmenin yazılmış metni ve özel mesaj seçimini koruduğunu sınar.
def test_welcome_text_is_kept(bot):  # noqa: F811
    room = Obj(id=12, permissions_for=lambda _: discord.Permissions.all())
    guild = Obj(id=1, me=Obj())
    with (
        patch("cogs.welcome.Welcome.owner", lambda self, i: guild),
        patch("services.welcome_center.destinations", lambda _: [room]),
        patch("cogs.welcome_editor.Center", Mock()),
    ):
        call(bot, "welcome", "Welcome", "greet", room, "Selam {üye}", True)
        call(bot, "welcome", "Welcome", "greet", room)
        assert wc.settings(bot.store, 1, "join")["body"] == "Selam {üye}"
        assert wc.settings(bot.store, 1, "dm")["enabled"]
        call(bot, "welcome", "Welcome", "greet", room, dm=False)
        assert not wc.settings(bot.store, 1, "dm")["enabled"]


# Kayıt kurulumunda metnin tek başına değiştiğini ve yazılmayınca korunduğunu sınar.
def test_registration_text_is_kept(bot):  # noqa: F811
    rooms = [Obj(id=n) for n in range(20, 26)]
    with (
        patch("cogs.controls.registration_roles"),
        patch("cogs.controls.private_channel"),
        patch("cogs.controls.audit_event", AsyncMock()),
    ):
        run = lambda *a, **k: call(bot, "controls", "Controls", "setup_registration", *a, **k)
        run(*rooms, "Hoş geldin")
        run(*rooms)
        assert bot.store.get(1, "welcome_text") == "Hoş geldin"
        run(karşılama="Yeni metin")
        assert bot.store.get(1, "welcome_text") == "Yeni metin"
        run(*rooms, "")
        assert bot.store.get(1, "welcome_text") is None


# Kutlama kanalı değişince rol ve metnin kaldığını, eksik seçimin özelliği kapatmadığını sınar.
def test_birthday_settings_are_kept(bot):  # noqa: F811
    saved = lambda: json.loads(bot.store.get(1, "celebrate", "null"))
    run = lambda *a, **k: call(bot, "automation", "Automation", "birthday", *a, **k)
    with patch("cogs.automation.validate"):
        run(Obj(id=12, mention="<#12>"), Obj(id=5), "Nice yıllara {üye}")
        run(Obj(id=13, mention="<#13>"))
        assert saved() == [13, 5, "Nice yıllara {üye}"]
        with pytest.raises(Denied, match="kanal"):
            run(None, Obj(id=5))
        assert saved()[0] == 13
        run()
        assert saved() is None


# Panel formunda boş bırakılan kutlama rolünün gerçekten kaldırıldığını sınar.
def test_panel_clears_birthday_role(store):
    store.put(1, "celebrate", '[12,5,"Selam"]')
    c = Obj(
        run=AsyncMock(),
        get=lambda key: store.get(1, key),
        put=lambda **kw: [store.put(1, k, v) for k, v in kw.items()],
    )
    asyncio.run(
        setup_panel.birthday_save(c, {"channel": Obj(id=12), "role": None, "text": "Selam"})
    )
    assert json.loads(store.get(1, "celebrate")) == [12, 0, "Selam"]
    # Rol seçili kalsa da kanalı boşaltmak kutlamayı kapatır.
    asyncio.run(setup_panel.birthday_save(c, {"channel": None, "role": Obj(id=5), "text": "Selam"}))
    assert c.run.await_args.args == ("Automation", "birthday", None, None, "Selam")


# Yalnızca rol seçmenin tag ayarını sessizce kapatmadığını sınar.
def test_tag_needs_both_fields(bot):  # noqa: F811
    bot.store.put(1, "tag", "HB")
    with pytest.raises(Denied, match="birlikte"):
        call(bot, "automation", "Automation", "tag", None, Obj(id=5))
    assert bot.store.get(1, "tag") == "HB"
    call(bot, "automation", "Automation", "tag")
    assert bot.store.get(1, "tag") is None


# 29 Şubat'ın artık yılda kendi gününde, diğer yıllarda 28 Şubat'ta kutlandığını sınar.
def test_leap_birthday():
    assert birthdays(date(2027, 2, 28)) == {"02-28", "02-29"}
    assert birthdays(date(2028, 2, 28)) == {"02-28"}
    assert birthdays(date(2028, 2, 29)) == {"02-29"}
    assert birthdays(date(2027, 3, 1)) == {"03-01"}


# Takvimin 29 Şubat doğumluyu da gösterdiğini sınar.
def test_calendar_lists_leap_birthday(bot):  # noqa: F811
    bot.store.put(1, "birthday:7", "02-29")
    with patch("cogs.automation.module", lambda *_: bot.store):
        assert "<@7>" in call(bot, "automation", "Automation", "calendar")


# Tag rolü hata verse de doğum günü kutlamasının ve sonraki üyelerin sürdüğünü sınar.
@pytest.mark.parametrize(
    "error,tries", [(failure(), 1), (failure(discord.NotFound, 404), 2), (Denied("rol"), 1)]
)
def test_member_errors_do_not_stop_others(store, error, tries):
    from datetime import datetime

    from services.ranking import LOCAL

    async def run():
        c = Automation(create_bot(store, {1}, events=True))
        channel = Obj(send=AsyncMock())
        role = Obj(id=9)
        members = [
            Obj(
                bot=False,
                id=n,
                name="hb",
                mention=f"<@{n}>",
                get_role=lambda _: None,
                add_roles=AsyncMock(side_effect=error),
            )
            for n in (5, 6)
        ]
        guild = Obj(
            id=1,
            members=members,
            get_channel=lambda n: channel if n == 2 else None,
            get_role=lambda n: role if n == 9 else None,
        )
        store.put(1, "tag", "hb")
        store.put(1, "tag_role", 9)
        store.put(1, "celebrate", '[2,0,"Selam {üye}"]')
        for m in members:
            store.put(1, f"birthday:{m.id}", datetime.now(LOCAL).strftime("%m-%d"))
        with (
            patch("cogs.automation.validate"),
            patch.object(c, "bonuses_enabled", lambda _: False),
        ):
            await c.members(guild)
        assert channel.send.await_count == 2
        assert sum(m.add_roles.await_count for m in members) == tries

    asyncio.run(run())


# Üyenin yalnızca ulaştığı en yüksek kademeyi taşıdığını, özellik kapanınca rolün kalktığını sınar.
def test_level_color_moves_up_and_switches_off(store):
    import json

    from services.ranking import Score

    async def run():
        c = Automation(create_bot(store, {1}, events=True))
        held, score = {}, Score(5, adjustment=1600)
        roles = {n: Obj(id=n) for n in (21, 22, 23, 24)}

        async def give(role):
            held[role.id] = role

        async def take(role):
            del held[role.id]

        m = Obj(bot=False, id=5, name="a", get_role=held.get, add_roles=give, remove_roles=take)
        m.premium_since = None
        guild = Obj(id=1, members=[m], get_channel=lambda n: None, get_role=roles.get)
        for key, rid in zip(("bronz", "gumus", "altin", "elmas"), roles, strict=True):
            store.put(1, "level_role:" + key, rid)

        def switch(active):
            store.put(1, "level_colors", json.dumps({"active": active, "levels": [5, 10, 20, 35]}))

        ranks = Obj(data=Obj(scores=lambda gid: [score]))
        with (
            patch("cogs.automation.validate"),
            patch("cogs.automation.audit_event", new_callable=AsyncMock) as audit,
            patch.object(c, "bonuses_enabled", lambda _: False),
            patch.object(c.bot, "get_cog", lambda name: ranks),
        ):
            await c.members(guild)
            assert not held
            switch(True)
            await c.members(guild)
            assert list(held) == [21]
            score.adjustment = 200_000
            await c.members(guild)
            assert list(held) == [24]
            store.put(1, "module:rank", "0")
            await c.members(guild)
            assert list(held) == [24]
            switch(False)
            await c.members(guild)
            assert not held
            audit.assert_not_awaited()

    asyncio.run(run())


# Bir sayaç kanalı reddedilince diğerinin güncellendiğini sınar.
def test_counter_error_does_not_stop_others(store):
    async def run():
        c = Automation(create_bot(store, {1}, events=True))
        rooms = {n: Mock(spec=discord.VoiceChannel, id=n) for n in (2, 3)}
        for room in rooms.values():
            room.name = "eski"
        rooms[2].edit = AsyncMock(side_effect=failure())
        rooms[3].edit = AsyncMock()
        for n in rooms:
            store.put(1, f"counter:{n}", "üye:0")
        guild = Obj(id=1, get_channel=rooms.get, get_role=lambda _: None)
        with patch("cogs.automation.count_titles", lambda *_: {"üye": 4}):
            await c.counters(guild)
        rooms[2].edit.assert_awaited_once()
        rooms[3].edit.assert_awaited_once_with(name="Üye • 4")

    asyncio.run(run())


# Toplu rol dağıtımının tek üyedeki hatada sürdüğünü ve sonucu yazdığını sınar.
def test_bulk_role_reports_failures(bot):  # noqa: F811
    people = [
        Obj(id=n, bot=False, get_role=lambda r: r == 2, add_roles=AsyncMock()) for n in (5, 6, 7)
    ]
    people[1].add_roles.side_effect = failure(discord.NotFound, 404)
    guild = Obj(id=1, members=people)
    with (
        patch("cogs.automation.validate"),
        patch("cogs.automation.module"),
        patch("cogs.automation.confirm", AsyncMock(return_value=True)),
        patch("cogs.automation.audit_event", AsyncMock()),
        patch("cogs.automation.access", lambda *_: (guild, None, (1, 2))),
        patch("cogs.automation.reply", AsyncMock()) as sent,
    ):
        i = Obj(user=Obj(id=10), response=Obj(is_done=lambda: True))
        part = bot.get_cog("Automation")
        role = Obj(id=9, name="Mavi", mention="<@&9>")
        asyncio.run(part.manage.callback(part, i, role, "toplu"))
    text = sent.await_args.args[2]
    assert "2 üyeye verildi" in text and "1 üyeye verilemedi" in text


# Karşılama hata verse de baskın korumasının çalıştığını sınar.
def test_raid_protection_survives_welcome_error(bot):  # noqa: F811
    guard = bot.get_cog("Guard")
    member = Obj(guild=Obj(id=1), id=5, bot=False)
    with (
        patch("services.containment.arrived"),
        patch("services.containment.restrict", AsyncMock()) as restrict,
        patch("cogs.welcome.Welcome.welcome_member", AsyncMock(side_effect=RuntimeError)),
        pytest.raises(RuntimeError),
    ):
        asyncio.run(guard.on_member_join(member))
    restrict.assert_awaited_once()


# Kilidi Discord'dan elle açılan kanalın yeniden kilitlenebildiğini sınar.
def test_manual_unlock_allows_new_lock(store):
    overwrite = discord.PermissionOverwrite()
    channel = Obj(
        id=3,
        guild=Obj(id=1, default_role=Obj()),
        overwrites_for=lambda _: overwrite,
        set_permissions=AsyncMock(),
    )
    store.put(1, "lock:3", "inherit")
    asyncio.run(set_lock(channel, store, True))
    assert overwrite.send_messages is False
    with pytest.raises(Denied, match="zaten"):
        asyncio.run(set_lock(channel, store, True))


# Bilinen bütün Discord izinlerinin Türkçe adı olduğunu sınar.
def test_permission_names_are_complete():
    assert not {name for name, _ in discord.Permissions.all()} - PERMISSIONS.keys()
