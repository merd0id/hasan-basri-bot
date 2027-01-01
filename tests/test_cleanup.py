import asyncio
import sqlite3
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock, Mock

import discord
import pytest

from cogs.admin import Admin
from cogs.cleanup import SCOPES, Cleanup, interval
from database import systems
from database.store import Denied


# Aylık temizlik aralığının kısa aylarda ve artık yılda doğru güne düştüğünü sınar.
# Kullandığı: cogs.cleanup.interval.
@pytest.mark.parametrize("scope,days", [("1m", 29), ("3m", 31), ("6m", 30), ("12m", 31)])
def test_calendar(scope, days):
    end = datetime(2024, 3, 31, 8, tzinfo=UTC)
    count, start = interval(end, scope)
    assert count is None and start.day == days and start.hour == 11
    assert interval(datetime(2024, 2, 29, 8, tzinfo=UTC), "12m")[1].day == 28


# Dakika, saat, gün ve hafta seçeneklerinin doğru süreye çevrildiğini doğrular.
# Kullandığı: cogs.cleanup.interval.
@pytest.mark.parametrize(
    "scope,seconds", [("30min", 1800), ("1h", 3600), ("1d", 86400), ("1w", 604800)]
)
def test_windows(scope, seconds):
    now = discord.utils.utcnow()
    assert interval(now, scope) == (None, now - timedelta(seconds=seconds))


# Kurucuyu, sahte kanalı ve temizlik komutunu üç kanal türü için hazırlar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: cogs.admin.Admin.
@pytest.fixture(params=[discord.TextChannel, discord.VoiceChannel, discord.StageChannel])
def context(monkeypatch, request):
    admin = Admin()
    ch = Mock(spec=request.param, id=12, mention="<#12>")
    ch.permissions_for.return_value = discord.Permissions.all()
    ch.delete_messages = AsyncMock()
    client = Obj(allowed={1}, store=Obj(roles=lambda gid: None), get_cog=lambda name: admin)
    i = Obj(
        client=client,
        user=Obj(id=2),
        guild=Obj(id=1, owner_id=2, me=Obj(id=8)),
        channel=ch,
        channel_id=12,
        guild_id=1,
        created_at=discord.utils.utcnow(),
        is_expired=lambda: False,
        response=AsyncMock(),
        edit_original_response=AsyncMock(),
    )
    monkeypatch.setattr("cogs.cleanup.audit_event", AsyncMock())
    return admin, i


# Verilen yaşlarda mesaj üretir ve Discord okuma işlevlerinin yerine koyar.
# Çağıran: test_snapshot, test_double_confirmation_and_single_job, test_stop_partial,
# test_cleanup_83_without_message_reads ve 3 yer daha.
def history(i, ages):
    messages = [
        Obj(
            id=discord.utils.time_snowflake(i.created_at - timedelta(days=age)) + index,
            pinned=False,
            type=discord.MessageType.default,
            delete=AsyncMock(),
        )
        for index, age in enumerate(ages)
    ]

    # Mesaj geçmişini istenen sınıra kadar sırayla verir ve okuma seçeneklerini denetler.
    # Çağıran: history.
    async def rows(**options):
        assert options["before"] == i.created_at and not options["oldest_first"]
        for m in messages[: options["limit"]]:
            yield m

    # Yalnızca sabitlenmiş sahte mesajları verir.
    # Çağıran: history.
    async def pins(limit):
        assert limit is None
        for m in messages:
            if m.pinned:
                yield m

    i.channel.get_partial_message.side_effect = {m.id: m for m in messages}.__getitem__
    i.channel.history = rows
    i.channel.pins = pins
    i.channel.fetch_message = AsyncMock(
        side_effect=lambda key: next(m for m in messages if m.id == key)
    )
    return messages


# Seçenek verilmeden çağrılan komutun menü açtığını ve hiçbir şey silmediğini sınar.
# Kullandığı: cogs.admin.Admin.purge, cogs.admin.Admin.
def test_menu(context):
    admin, i = context
    asyncio.run(Admin.purge.callback(admin, i))
    options = i.response.send_message.await_args.kwargs["view"].children[0].options
    assert [opt.value for opt in options] == list(SCOPES)
    assert len(options) == 12
    i.channel.delete_messages.assert_not_called()


# Onaydan sonra sabitlenen mesajların korunduğunu, yeni ve eski mesajların doğru yolla silindiğini
# sınar.
# Kullandığı: history.
def test_snapshot(context):
    _, i = context
    messages = history(i, [1] * 103 + [20, 21])
    messages[1].pinned = True

    # Yüzden çok mesajla temizlik işini çalıştırıp sayıları doğrular.
    # Çağıran: test_snapshot.
    # Kullandığı: cogs.cleanup.Cleanup.
    async def check():
        job = Cleanup(i, "all")

        # Onay verir ve tam o sırada iki mesajı sabitler.
        # Çağıran: test_snapshot.check.
        async def yes(*args):
            messages[2].pinned = True
            messages[-1].pinned = True
            return True

        job.ask = yes
        await job.run()
        assert job.count == 104 and job.deleted == 102 and job.skipped == 3
        assert [len(a.args[0]) for a in i.channel.delete_messages.await_args_list] == [99, 2]
        messages[-2].delete.assert_awaited_once()
        messages[-1].delete.assert_not_called()

    asyncio.run(check())


# Tüm onaylar verilmeden silme olmadığını ve kanalda ikinci işin başlamadığını sınar.
# Kullandığı: history.
def test_double_confirmation_and_single_job(context):
    admin, i = context
    messages = history(i, [1] * 12)

    # Temizliği başlatıp ilk onayı verir, son adımda iptal eder.
    # Çağıran: test_double_confirmation_and_single_job.
    # Kullandığı: cogs.admin.Admin.purge, cogs.admin.Admin.
    async def check():
        async with asyncio.timeout(3):
            task = asyncio.create_task(Admin.purge.callback(admin, i, scope="5"))
            while 12 not in admin.cleanups or admin.cleanups[12].phase != "review":
                await asyncio.sleep(0)
            job = admin.cleanups[12]
            assert job.count == 5
            await Admin.purge.callback(admin, i, scope="all")
            assert admin.cleanups[12] is job
            await job.view.accept.callback(i)
            while job.phase != "confirm":
                await asyncio.sleep(0)
            i.channel.delete_messages.assert_not_called()
            await job.view.cancel.callback(i)
            await task
            assert not admin.cleanups
            i.channel.delete_messages.assert_not_called()
            assert not any(m.delete.called for m in messages)

    asyncio.run(check())


# Kurucu olmayan kişinin temizlik başlatamadığını doğrular.
# Kullandığı: database.store.Denied, cogs.admin.Admin.purge, cogs.admin.Admin.
def test_not_owner(context):
    admin, i = context
    i.user.id = 9
    with pytest.raises(Denied):
        asyncio.run(Admin.purge.callback(admin, i, scope="all"))
    i.channel.delete_messages.assert_not_called()


# Durdurma isteğinden sonra kalan mesajların silinmediğini sınar.
# Kullandığı: history, cogs.cleanup.Cleanup.
def test_stop_partial(context):
    _, i = context
    messages = history(i, [18, 19])
    job = Cleanup(i, "all")
    job.ask = AsyncMock(return_value=True)
    messages[0].delete.side_effect = lambda: setattr(job, "cancelled", True)
    asyncio.run(job.run())
    assert job.deleted == 1
    messages[1].delete.assert_not_called()


# Temizliğin mesajları tek tek okumadan toplu veya tekli silmeyi seçtiğini doğrular.
# Kullandığı: history, cogs.cleanup.Cleanup.
@pytest.mark.parametrize("age,bulk,single", [(1, 83, 0), (21, 0, 83)])
def test_cleanup_83_without_message_reads(context, age, bulk, single):
    _, i = context
    history(i, [age] * 83)
    pins = i.channel.pins
    i.channel.pins = Mock(side_effect=pins)
    job = Cleanup(i, "all")
    job.ask = AsyncMock(return_value=True)
    asyncio.run(job.run())
    assert job.deleted == 83 and (job.bulk, job.individual) == (bulk, single)
    assert i.channel.delete_messages.await_count == int(bool(bulk))
    assert i.channel.get_partial_message.call_count == single
    assert i.channel.pins.call_count == 1
    i.channel.fetch_message.assert_not_called()
    footer = job.card("Bitti").footer.text
    assert all(name in footer for name in ("Tarama", "Onay", "Silme"))


# Silme sürerken sabitlenen eski mesajın korunduğunu sınar.
# Kullandığı: history, cogs.cleanup.Cleanup.
def test_pin_update_during_old_deletes(context):
    admin, i = context
    messages = history(i, [20, 21, 22])
    job = admin.cleanups[i.channel_id] = Cleanup(i, "all")
    job.ask = AsyncMock(return_value=True)

    # İlk silmenin ardından sıradaki mesajı sabitler ve olayı bota bildirir.
    # Çağıran: test_pin_update_during_old_deletes.
    # Kullandığı: cogs.admin.Admin.on_guild_channel_pins_update.
    async def pin_next():
        messages[1].pinned = True
        await admin.on_guild_channel_pins_update(i.channel, None)

    messages[0].delete.side_effect = pin_next
    asyncio.run(job.run())
    assert job.deleted == 2 and job.skipped == 1
    messages[1].delete.assert_not_called()


# Başkasının sildiği mesajın temizliği durdurmadığını doğrular.
# Kullandığı: history, cogs.cleanup.Cleanup.
def test_missing_old_message_does_not_abort(context):
    _, i = context
    messages = history(i, [17, 18])
    messages[0].delete.side_effect = discord.NotFound(
        Obj(status=404, reason="Not Found"), {"code": 10008, "message": "Unknown Message"}
    )
    job = Cleanup(i, "all")
    job.ask = AsyncMock(return_value=True)
    asyncio.run(job.run())
    assert job.missing == job.deleted == 1


# Sabitlenenler okunamazsa hiçbir mesajın silinmediğini sınar.
# Kullandığı: history, database.store.Denied, cogs.cleanup.Cleanup.
def test_pins_failure_stops_before_deletion(context):
    _, i = context
    messages = history(i, [20, 21])
    i.channel.pins = Mock(side_effect=Denied("Sabitler okunamadı"))
    job = Cleanup(i, "all")
    job.ask = AsyncMock(return_value=True)
    with pytest.raises(Denied):
        asyncio.run(job.run())
    assert job.phase == "error" and not any(m.delete.called for m in messages)


# Discord ekranının süresi dolan uzun işin sonucuna yeniden ulaşılabildiğini doğrular.
def test_long_cleanup_reopens_final_result(context):
    _, i = context

    # On üç dakikalık temizliği taklit edip sonuç düğmesini kullanır.
    # Çağıran: test_long_cleanup_reopens_final_result.
    # Kullandığı: cogs.cleanup.Cleanup.
    async def check():
        job = Cleanup(i, "all")
        job.title = "Mesajlar siliniyor"
        job.phase = "delete"
        job.count = job.scanned = 638
        job.deleted = 223
        job.last = -10
        i.created_at -= timedelta(minutes=13)
        await job.progress()
        handoff = i.edit_original_response.await_args.kwargs
        assert "%34" not in str(handoff["embed"].to_dict())
        assert job.detached is i
        job.phase = "done"
        job.deleted = 638
        await job.show("Temizlik tamamlandı", buttons=False)
        await handoff["view"].refresh.callback(i)
        result = i.response.edit_message.await_args.kwargs
        assert [item.label for item in result["view"].children] == ["Kapat"]
        assert "%100" in str(result["embed"].to_dict())

    asyncio.run(check())


# Mesajları yönetme izni yoksa komutun silmeden durduğunu sınar.
# Kullandığı: database.store.Denied, cogs.admin.Admin.purge, cogs.admin.Admin.
def test_chat_permissions(context):
    admin, i = context
    i.channel.permissions_for.return_value = discord.Permissions.all()
    i.channel.permissions_for.return_value.manage_messages = False
    with pytest.raises(Denied, match="Mesajları Yönet"):
        asyncio.run(Admin.purge.callback(admin, i))
    i.channel.delete_messages.assert_not_called()


# Kilit, kilit açma ve yavaş mod komutlarının diğer kanal izinlerini koruduğunu sınar.
def test_chat_controls(context, monkeypatch):
    admin, i = context
    monkeypatch.setattr("cogs.admin.audit_event", AsyncMock())
    monkeypatch.setattr("cogs.admin.reply", AsyncMock())
    i.guild.default_role = Obj(id=1)
    i.channel.guild = i.guild
    i.client.store.get = Mock(side_effect=[None, "inherit"])
    i.client.store.put = Mock()
    i.client.store.db = sqlite3.connect(":memory:")
    systems.install(i.client.store.db)
    i.guild_id = 1
    overwrite = discord.PermissionOverwrite(connect=True, speak=False)
    i.channel.overwrites_for.return_value = overwrite

    # Üç kanal komutunu sırayla çalıştırıp son izinleri doğrular.
    # Çağıran: test_chat_controls.
    # Kullandığı: cogs.admin.Admin.lock, cogs.admin.Admin, cogs.admin.Admin.unlock,
    # cogs.admin.Admin.slowmode.
    async def run():
        await Admin.lock.callback(admin, i)
        assert overwrite.send_messages is False
        await Admin.unlock.callback(admin, i)
        assert overwrite.send_messages is None and overwrite.connect and not overwrite.speak
        await Admin.slowmode.callback(admin, i, 8)
        i.channel.edit.assert_awaited_once_with(slowmode_delay=8)

    asyncio.run(run())


# Temizlenen mesajın metninin dosya yerine log kartında göründüğünü, sığmayan dökümün dosyaya
# geçtiğini sınar.
# Kullandığı: history, cogs.cleanup.Cleanup, core.audit.audit_event.
@pytest.mark.parametrize("size,attached", [(1, False), (2, False), (30, True)])
def test_cleanup_log_shows_text(context, monkeypatch, size, attached):
    from core.audit import audit_event

    _, i = context
    messages = history(i, [1] * size)
    text = "ahaha" if size < 30 else "x" * 400
    log = Mock(spec=discord.TextChannel, id=77)
    log.permissions_for.return_value = discord.Permissions.all()
    log.send = AsyncMock()
    i.client.intents = Obj(message_content=True)
    i.client.store = Mock()
    i.client.store.db = MagicMock()
    i.client.store.get.return_value = None
    i.guild.get_member = lambda uid: Obj(
        id=uid, display_name=f"Ad{uid}", display_avatar=Obj(url="https://cdn.test/a.png")
    )
    monkeypatch.setattr("core.audit.destination", lambda *a: (log, "Bağlı"))
    monkeypatch.setattr("core.log_filters.muted", lambda *a: False)
    monkeypatch.setattr("core.log_cache.permitted", lambda *a: True)
    monkeypatch.setattr(
        "core.log_cache.history",
        lambda bot, guild, cid, mid: [(5 + (mid == messages[-1].id), text, 0, 0)],
    )
    monkeypatch.setattr("cogs.cleanup.audit_event", audit_event)

    # Onaylanan temizliği çalıştırıp giden log kartını okur.
    # Çağıran: test_cleanup_log_shows_text.
    async def check():
        job = Cleanup(i, "all")
        job.ask = AsyncMock(return_value=True)
        await job.run()
        sent = log.send.await_args.kwargs
        card = sent["embed"]
        assert card.fields[0].name == "💬 Silinen metin"
        assert ("file" in sent) is attached
        if size == 1:
            assert card.fields[0].value == "```\nahaha\n```"
            assert "Yazar <@6>" in card.description
        elif size == 2:
            assert (
                "] Ad5: ahaha\n[" in card.fields[0].value and "Ad6: ahaha" in card.fields[0].value
            )
            assert "Yazar" not in card.description
        else:
            dump = sent["file"].fp.read().decode()
            assert all(str(m.id) in dump for m in messages)

    asyncio.run(check())
