import asyncio
from datetime import timedelta
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock, patch

import discord
import pytest

from cogs import context_menus
from cogs.admin import Admin
from cogs.cleanup import Cleanup, ScopeMenu, StatusView, targets
from database.store import Denied
from services import live_panel
from services.message_match import MessageMatch
from services.moderation import perform
from tests.test_manage import MEMBER, OWNER, bot, g  # noqa: F401
from tests.test_message_match import fill

ALI = Obj(id=5)


# Discord'un 403 veya 404 yanıtını üretir.
def refused(kind=discord.Forbidden, code=50013):
    return kind(Obj(status=403, reason="x"), {"code": code, "message": "x"})


# Verilen (yazar, yaş) satırlarıyla geçmişi okunabilen sahte bir kanal kurar.
# Kullandığı: tests.test_message_match.fill.
def room(now, cid, rows, spec=discord.TextChannel, **perms):
    channel = Mock(spec=spec, id=cid, mention=f"<#{cid}>")
    allowed = discord.Permissions.all()
    allowed.update(**perms)
    channel.permissions_for.return_value = allowed
    channel.last_message_id = None
    channel.delete_messages = AsyncMock()
    channel.rows = [
        fill(
            f"mesaj {cid}-{n}",
            uid=uid,
            message=Obj(
                id=discord.utils.time_snowflake(now - timedelta(days=age)) + cid * 100 - n,
                created_at=now - timedelta(days=age),
                pinned=False,
                type=discord.MessageType.default,
                delete=AsyncMock(),
            ),
        )
        for n, (uid, age) in enumerate(rows)
    ]

    # Geçmişi Discord gibi başlangıç sınırına göre süzer.
    async def history(*, limit, after, oldest_first, before=None):
        floor = getattr(after, "id", 0) or (discord.utils.time_snowflake(after) if after else 0)
        for message in [m for m in channel.rows if m.id > floor][:limit]:
            yield message

    # Sabitlenen mesajları verir.
    async def pins(limit):
        for message in channel.rows:
            if message.pinned:
                yield message

    channel.history, channel.pins = Mock(side_effect=history), pins
    channel.get_partial_message.side_effect = lambda key: next(
        m for m in channel.rows if m.id == key
    )
    return channel


# Üç açık, bir kapalı kanalı ve bir konusu olan sunucuda kurucu etkileşimi hazırlar.
# Kullandığı: room, cogs.admin.Admin.
@pytest.fixture
def world(monkeypatch):
    admin, now = Admin(), discord.utils.utcnow()
    text = [
        room(now, 12, [(5, 1), (6, 1), (5, 2)]),
        room(now, 13, [(5, 20), (5, 21)]),
        room(now, 14, [(5, 1)], manage_messages=False),
        room(now, 15, [(5, 1)]),
    ]
    voice = room(now, 16, [(5, 3), (5, 3), (5, 3)], discord.VoiceChannel)
    thread = room(now, 17, [(5, 1)], discord.Thread)
    thread.parent, thread.archived = text[0], False
    old = room(now, 18, [(5, 1)], discord.Thread)
    old.parent, old.archived = text[0], True
    log = AsyncMock()
    monkeypatch.setattr("cogs.cleanup.audit_event", log)
    guild = Obj(
        id=1,
        owner_id=2,
        me=Obj(id=8),
        text_channels=text,
        voice_channels=[voice],
        stage_channels=[],
        threads=[thread, old],
    )
    client = Obj(
        allowed={1},
        user=Obj(id=8),
        intents=None,
        store=Obj(roles=lambda gid: None, get=lambda gid, key: {"notes_channel": "15"}.get(key)),
        get_cog=lambda name: admin,
    )
    i = Obj(
        client=client,
        user=Obj(id=2),
        guild=guild,
        guild_id=1,
        channel=text[0],
        channel_id=12,
        created_at=now,
        extras={},
        is_expired=lambda: False,
        response=AsyncMock(),
        edit_original_response=AsyncMock(),
        delete_original_response=AsyncMock(),
    )
    rooms = {c.id: c for c in (*text, voice, thread, old)}
    return Obj(admin=admin, i=i, rooms=rooms, log=log, guild=guild)


# Onay ekranlarını saklayıp bütün adımları onaylayan bir temizlik kurar.
# Kullandığı: cogs.cleanup.Cleanup.
def approved(world, scope="all", match=None, **options):
    job = Cleanup(world.i, scope, match or MessageMatch(ALI), server=True, **options)
    job.cards = []

    # Kartı saklayıp onay verir.
    async def ask(phase, title):
        job.phase = phase
        job.cards.append({f.name: f.value for f in job.card(title).fields})
        return True

    job.ask = ask
    return job


# İzinsiz ve özel not kanallarının atlandığını, arşivlenmiş konunun alınmadığını sınar.
def test_targets(world):
    found, blocked = targets(world.guild, "15")
    assert [c.id for c in found] == [12, 13, 16, 17]
    assert [c.id for c in blocked] == [14, 15]


# Üyenin mesajlarının her kanalda kendi yöntemiyle silindiğini, başkasınınkinin kaldığını sınar.
def test_server_cleanup(world):
    world.rooms[16].rows[1].pinned = True
    job = approved(world)
    asyncio.run(job.run())
    rooms = world.rooms
    sent = {
        cid: [m.id for call in c.delete_messages.await_args_list for m in call.args[0]]
        for cid, c in rooms.items()
    }
    assert sent[12] == [rooms[12].rows[0].id, rooms[12].rows[2].id]
    assert sent[16] == [rooms[16].rows[0].id, rooms[16].rows[2].id]
    assert all(m.delete.await_count == 1 for m in rooms[13].rows + rooms[17].rows)
    assert not any(sent[c] or rooms[c].rows[0].delete.await_count for c in (14, 15, 18))
    assert (job.count, job.deleted, job.skipped) == (7, 7, 1)
    assert "<#12> · **2**" in job.cards[0]["Kanallar"]
    assert job.cards[0]["Atlanan kanallar"] == "<#14> <#15>"
    assert job.title == "Temizlik tamamlandı" and "%100" in str(job.card("x").to_dict())
    summary = world.log.await_args_list[0]
    assert (
        "7 mesaj silindi" in summary.args[2] and "<#17> · **1**" in summary.kwargs["fields"][0][1]
    )
    assert world.log.await_count == 1


# Bir kanalda izin kalkınca yalnızca o kanalın atlandığını ve sonucun bunu söylediğini sınar.
def test_blocked_channel_does_not_stop(world):
    world.rooms[12].delete_messages.side_effect = refused()
    job = approved(world)

    # Onaydan sonra 13 numaralı kanalın silme iznini kaldırır.
    async def ask(phase, title):
        job.phase = phase
        world.rooms[13].permissions_for.return_value = discord.Permissions.none()
        return True

    job.ask = ask
    asyncio.run(job.run())
    assert job.deleted == 4 and job.title == "Tamamlandı · Bazı kanallar atlandı"
    assert {12, 13} <= {c.id for c in job.blocked}
    assert not any(m.delete.await_count for m in world.rooms[13].rows)


# Kurucu yetkisi biterse sunucu genelindeki işin tamamen durduğunu sınar.
def test_owner_loss_stops(world):
    job = approved(world)

    # Onay sırasında sunucu sahibini değiştirir.
    async def ask(phase, title):
        job.phase = phase
        world.guild.owner_id = 99
        return True

    job.ask = ask
    with pytest.raises(Denied):
        asyncio.run(job.run())
    assert job.deleted == 0 and job.phase == "error"


# Aralığın dışındaki mesajların kaldığını, eski kanala istek gitmediğini sınar.
def test_window(world):
    world.rooms[13].last_message_id = world.rooms[13].rows[0].id
    job = approved(world, "2w")
    asyncio.run(job.run())
    assert job.deleted == 6
    world.rooms[13].history.assert_not_called()


# Tüm kanallar seçeneğinin üyesiz, adetle ve botun kendisiyle çalışmadığını, kapsamsız
# kullanımda 14 güne baktığını sınar.
def test_command_rules(world, monkeypatch):
    start = AsyncMock()
    monkeypatch.setattr(world.admin, "start_cleanup", start)

    # Komutu verilen alanlarla çağırır.
    async def call(**options):
        await Admin.purge.callback(world.admin, world.i, place="all", **options)

    # Yanlış seçimleri reddettirir, sonra geçerli olanı dener.
    async def check():
        for options in (
            {},
            {"member": ALI, "count": 5},
            {"member": ALI, "scope": "10"},
            {"member": Obj(id=8)},
        ):
            with pytest.raises(Denied):
                await call(**options)
        start.assert_not_called()
        await call(member=ALI)
        assert start.await_args.args[1] == "2w" and start.await_args.kwargs["server"]

    asyncio.run(check())


# Üyenin sağ tık menüsünün önce yeri sorduğunu, seçilen yere göre ilerlediğini ve başkasının
# seçemediğini sınar.
def test_member_menu_asks_place(world, monkeypatch):
    start = AsyncMock()
    monkeypatch.setattr(world.admin, "start_cleanup", start)
    i = world.i

    # Menüyü verilen kişi için açar.
    async def menu(user):
        await context_menus.clean_member(i, user)
        return i.response.send_message.await_args.kwargs["view"]

    # İki düğmeyi, botun mesajlarını, yabancıyı ve süren işi dener.
    async def check():
        view = await menu(ALI)
        start.assert_not_called()
        await view.here.callback(i)
        shown = i.response.edit_message.await_args.kwargs
        assert isinstance(shown["view"], ScopeMenu)
        assert shown["view"].match.user is ALI and "<@5>" in str(shown["embed"].to_dict())
        start.assert_not_called()

        view = await menu(ALI)
        await view.everywhere.callback(i)
        assert start.await_args.args[1] == "2w" and start.await_args.kwargs["server"]
        assert start.await_args.kwargs["match"].user is ALI

        view = await menu(Obj(id=8))
        assert view.everywhere.disabled and not view.here.disabled

        stranger = Obj(**vars(i) | {"user": Obj(id=9)})
        with pytest.raises(Denied):
            await view.here.callback(stranger)
        with pytest.raises(Denied):
            await context_menus.clean_member(stranger, ALI)

        start.reset_mock()
        i.response.send_message.reset_mock()
        world.admin.cleanups[12] = Obj()
        await context_menus.clean_member(i, ALI)
        start.assert_awaited_once()
        i.response.send_message.assert_not_called()

    asyncio.run(check())


# Sunucu genelindeki iş ile kanal işinin aynı anda çalışmadığını sınar.
def test_one_job_at_a_time(world):
    other = Obj(**vars(world.i) | {"channel": world.rooms[16], "channel_id": 16})

    # İki yönde de ikinci işi başlatmayı dener.
    async def check():
        for running, server in ((True, False), (False, True)):
            job = Cleanup(world.i, "all", MessageMatch(ALI), server=running)
            world.admin.cleanups = {12: job}
            with pytest.raises(Denied, match="<#12>"):
                await world.admin.start_cleanup(other, "all", server=server)
        assert not world.admin.busy(1, 16) and world.admin.busy(1)
        assert not world.admin.busy(2)

    asyncio.run(check())


# Seçilen mesajın ve sonrasının silindiğini, öncekilerin kaldığını sınar.
def test_clean_after(world):
    rows = world.rooms[12].rows

    # Menüyü çalıştırıp iki onayı verir.
    async def check():
        async with asyncio.timeout(3):
            task = asyncio.create_task(context_menus.clean_after(world.i, rows[1]))
            for phase in ("review", "confirm"):
                while (
                    not (job := world.admin.cleanups.get(12)) or job.phase != phase or not job.view
                ):
                    await asyncio.sleep(0)
                await job.view.accept.callback(world.i)
            await task
        assert job.label == "Seçilen mesaj ve sonrası"

    asyncio.run(check())
    deleted = world.rooms[12].delete_messages.await_args.args[0]
    assert [m.id for m in deleted] == [rows[0].id, rows[1].id]


# Uzun taramada ekranın durum düğmesine geçtiğini, onayın yeniden açılınca verilebildiğini ve
# biten işin düğme göstermediğini sınar.
def test_long_scan_waits_for_reopen(world):
    # On üç dakikalık taramayı taklit eder.
    async def check():
        job = Cleanup(world.i, "all", MessageMatch(ALI), server=True)
        job.title, job.last, job.count = "Geçmiş taranıyor", -10, 3
        job.oldest = job.newest = world.rooms[12].rows[0].id
        job.samples = ["örnek"]
        job.segments = [(world.rooms[12], 3)]
        world.i.created_at -= timedelta(minutes=13)
        await job.progress()
        view = world.i.edit_original_response.await_args.kwargs["view"]
        assert isinstance(view, StatusView) and job.detached is world.i
        fresh = Obj(**vars(world.i) | {"edit_original_response": AsyncMock()})
        async with asyncio.timeout(3):
            waiting = asyncio.create_task(job.ask("review", "Kapsamı kontrol et"))
            await asyncio.sleep(0)
            await view.refresh.callback(fresh)
            shown = fresh.edit_original_response.await_args.kwargs
            assert shown["view"] is job.view and "<#12>" in str(shown["embed"].to_dict())
            await job.view.accept.callback(fresh)
            assert await waiting
        job.over, job.detached, job.ui = True, fresh, fresh
        again = StatusView(job)
        await again.refresh.callback(fresh)
        result = fresh.response.edit_message.await_args.kwargs["view"]
        assert [item.label for item in result.children] == ["Kapat"]

    asyncio.run(check())


# Yasaklarken yalnızca izin verilen sürelerin silindiğini ve onayda yazıldığını sınar.
@pytest.mark.parametrize("erase", [0, 86400])
def test_ban_erases(bot, g, erase):  # noqa: F811
    from core.panel_actor import PanelInteraction

    ada = g.get_member(MEMBER)
    g.fetch_member = AsyncMock(side_effect=g.get_member)
    ask = AsyncMock(return_value=True)

    # Geçersiz süreyi, ardından geçerli yasaklamayı dener.
    async def check():
        i = PanelInteraction(bot, g, OWNER)
        for action, wrong in (("ban", 5), ("ban", True), ("ban", "3600"), ("kick", 3600)):
            with pytest.raises(Denied):
                await perform(i, ada, action, "x", erase=wrong)
        await perform(i, ada, "ban", "x", erase=erase)

    with (
        patch("services.moderation.confirm", ask),
        patch("services.moderation.audit_event", AsyncMock()),
    ):
        asyncio.run(check())
    assert g.ban.await_args.kwargs["delete_message_seconds"] == erase
    assert ("Son 1 gün" in ask.await_args.args[1]) is bool(erase)


# Panel temizliğinin üye, tür ve kelimeye uyduğunu, hatalı alanları reddettiğini sınar.
def test_panel_filters(bot, g, monkeypatch):  # noqa: F811
    now = discord.utils.utcnow()
    channel = room(now, 12, [(5, 1), (6, 1), (5, 1), (5, 1), (5, 1)])
    channel.rows[2].pinned = True
    channel.rows[3].content = "https://a.test"
    channel.name = "genel"
    monkeypatch.setattr(g, "get_channel", lambda cid: channel if cid == 12 else None)
    monkeypatch.setattr("services.live_panel.audit_event", AsyncMock())
    monkeypatch.setattr(type(bot), "intents", discord.Intents.all())
    monkeypatch.setattr("cogs.cleanup.verify", lambda i: None)
    admin = Admin()
    monkeypatch.setattr(bot, "get_cog", lambda name: admin)

    # Panel isteğini gönderip silinen kimlikleri döndürür.
    async def purge(**data):
        channel.delete_messages.reset_mock()
        base = {"view": "channels", "op": "purge", "channel": "12", "count": 2}
        note = await live_panel.act(bot, g, OWNER, base | data)
        call = channel.delete_messages.await_args
        return note, [m.id for m in call.args[0]] if call else []

    # Filtreleri sırayla dener.
    async def check():
        ids = [m.id for m in channel.rows]
        assert (await purge())[1] == ids[:2]
        assert (await purge(member="5", kind="", text=""))[1] == [ids[0], ids[3]]
        assert (await purge(member="5", kind="link"))[1] == [ids[3]]
        assert (await purge(text="12-4"))[1] == [ids[4]]
        note, gone = await purge(member="77")
        assert not gone and note.startswith("0 mesaj")
        for wrong in ({"kind": ["link"]}, {"kind": "yok"}, {"text": "a"}, {"member": "Ada"}):
            with pytest.raises(Denied):
                await purge(**wrong)
        monkeypatch.setattr(live_panel, "PURGE_SCAN", 1)
        assert "/temizle" in (await purge(member="6"))[0]

    asyncio.run(check())
