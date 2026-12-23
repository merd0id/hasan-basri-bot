import asyncio
import json
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, MagicMock, patch

import discord
import pytest

from cogs import context_menus as menus
from core.bot import create_bot
from core.permissions import MENUS, PolicyTree
from database.store import Denied, Store

USER, MESSAGE = discord.AppCommandType.user, discord.AppCommandType.message


@pytest.fixture
def bot():
    store = Store(":memory:")
    store.setup(1, 5, 2)
    result = create_bot(store, {1})
    with patch.object(type(result), "user", Obj(id=99)):
        yield result
    store.db.close()


def member(uid, *roles):
    m = MagicMock(spec=discord.Member)
    m.id, m.bot, m.display_name, m.mention = uid, False, f"Üye {uid}", f"<@{uid}>"
    m.top_role = 1
    m.guild_permissions = discord.Permissions.none()
    m.get_role = lambda rid: rid if rid in roles else None
    m.send = AsyncMock()
    return m


def interaction(bot, user):
    guild = Obj(id=1, owner_id=10, name="Sunucu", me=Obj(top_role=9), get_role=lambda r: r)
    guild.get_member = lambda uid: None
    response = AsyncMock()
    response.is_done = lambda: False
    return Obj(
        client=bot,
        guild=guild,
        guild_id=1,
        channel_id=12,
        user=user,
        response=response,
        followup=AsyncMock(),
        extras={},
    )


def message(author, *, nsfw=False, content="kötü söz"):
    return Obj(
        id=700,
        author=author,
        channel=Obj(id=12, is_nsfw=lambda: nsfw),
        content=content,
        attachments=[],
        webhook_id=None,
        jump_url="https://discord.com/channels/1/12/700",
    )


def submit(form, i, reason):
    form.reason._value = reason
    return form.on_submit(i)


def test_registered(bot):
    asyncio.run(bot.load_modules())
    names = {c.name for t in (USER, MESSAGE) for c in bot.tree.get_commands(type=t)}
    assert names == set(MENUS)
    assert [c.name for c in bot.tree.get_commands(type=MESSAGE)] == [
        "Yetkiliye bildir",
        "Yıldız ver / geri al",
        "Etkinlik yanıtları",
    ]
    for name in (n for group in MENUS.values() for n in group):
        assert bot.tree.get_command(name)


def test_menu_follows_command_policy(bot):
    """Slash komutuna konan sınır sağ tık menüsüyle aşılamaz."""
    bot.store.put(1, "policy:sicil", json.dumps([77, 0]))

    async def allowed(name, user):
        i = interaction(bot, user)
        i.type = discord.InteractionType.application_command
        i.data = {"name": name}
        with patch("core.permissions.personal", AsyncMock()):
            return await PolicyTree.interaction_check(bot.tree, i)

    async def run():
        assert not await allowed("Sicili aç", member(11, 5))
        assert await allowed("Sicili aç", member(11, 5, 77))
        assert await allowed("Uyar", member(11, 5))
        assert await allowed("Yetkiliye bildir", member(12))
        bot.allowed = set()
        assert not await allowed("Yetkiliye bildir", member(12))

    asyncio.run(run())


def test_warn_requires_moderator_and_target(bot):
    async def run():
        for actor, victim in (
            (member(12), member(13)),
            (member(11, 5), member(13, 5)),
            (member(11, 5), Obj(id=13)),
        ):
            i = interaction(bot, actor)
            with pytest.raises(Denied):
                await menus.warn(i, victim)
            i.response.send_modal.assert_not_awaited()
        i = interaction(bot, member(11, 5))
        await menus.warn(i, member(13))
        i.response.send_modal.assert_awaited_once()

    asyncio.run(run())


def test_warn_form_rechecks_and_records(bot):
    async def run():
        actor, victim = member(11, 5), member(13)
        i = interaction(bot, actor)
        i.guild.fetch_member = AsyncMock(side_effect=lambda uid: {11: actor, 13: victim}[uid])
        form = menus.WarnForm(victim)

        # Form açıkken sınır konursa gönderim reddedilmeli.
        bot.store.put(1, "policy:uyar", json.dumps([77, 0]))
        with pytest.raises(Denied):
            await submit(form, i, "Reklam")
        assert not bot.store.history(1)

        bot.store.put(1, "policy:uyar", None)
        i.response.defer.side_effect = lambda **_: setattr(i.response, "is_done", lambda: True)
        await submit(form, i, "Reklam")
        row = bot.store.history(1, 13)[0]
        assert row[1:5] == (11, 13, "warn", "Reklam") and row[6] == "completed"
        victim.send.assert_awaited_once()

    asyncio.run(run())


def test_record_requires_moderator_and_accepts_departed(bot):
    async def run():
        await bot.load_modules()
        with pytest.raises(Denied):
            await menus.show_record(interaction(bot, member(12)), Obj(id=13))
        case = bot.store.reserve(1, 11, 13, "warn", "Reklam")
        bot.store.finish(case, "completed")
        i = interaction(bot, member(11, 5))
        await menus.show_record(i, Obj(id=13))
        assert "Reklam" in i.response.send_message.await_args.kwargs["embed"].description

    asyncio.run(run())


def test_profile_uses_command(bot):
    async def run():
        await bot.load_modules()
        with pytest.raises(Denied):
            await menus.show_profile(interaction(bot, member(12)), Obj(id=13))
        i, victim = interaction(bot, member(12)), member(13)
        command = bot.tree.get_command("kullanıcıbilgi")
        with patch.object(command, "_callback", AsyncMock()) as callback:
            await menus.show_profile(i, victim)
        callback.assert_awaited_once_with(command.binding, i, victim)

    asyncio.run(run())


def reports(bot):
    return bot.store.db.execute("SELECT count(*) FROM votes WHERE kind='report'").fetchone()[0]


def test_report_sent_once(bot):
    async def run():
        i, m = interaction(bot, member(12)), message(member(13))
        with (
            patch.object(menus, "destination", return_value=(Obj(id=50), "")),
            patch.object(menus, "audit_event", AsyncMock(return_value=None)) as audit,
        ):
            # Gönderilemeyen bildirim tekrar denenebilmeli.
            with pytest.raises(Denied, match="iletilemedi"):
                await submit(menus.ReportForm(m), i, "Hakaret")
            assert not reports(bot)

            audit.return_value = Obj(id=1, channel=Obj(id=50))
            await submit(menus.ReportForm(m), i, "Hakaret")
            sent = audit.await_args.kwargs
            assert sent["url"] == m.jump_url and sent["subject_id"] == 13
            assert dict(sent["fields"])["İçerik"] == "kötü söz"
            with pytest.raises(Denied, match="zaten"):
                await menus.report(i, m)
            assert audit.await_count == 2 and reports(bot) == 1

    asyncio.run(run())


def test_report_limits(bot):
    async def run():
        i = interaction(bot, member(12))
        with pytest.raises(Denied, match="ayarlanmamış"):
            await menus.report(i, message(member(13)))
        with patch.object(menus, "destination", return_value=(Obj(id=50), "")):
            for author in (i.user, member(99)):
                with pytest.raises(Denied, match="bildiremezsin"):
                    await menus.report(i, message(author))
            await menus.report(i, message(member(13)))
            i.response.send_modal.assert_awaited_once()
            with bot.store.db as db:
                db.executemany(
                    "INSERT INTO votes(guild,channel,message,user,kind,value) VALUES(1,12,?,12,'report',1)",
                    [(n,) for n in range(menus.REPORTS_PER_HOUR)],
                )
            with pytest.raises(Denied, match="Bir saatte"):
                await menus.report(i, message(member(13)))

    asyncio.run(run())


def test_report_hides_nsfw_text(bot):
    i, m = interaction(bot, member(12)), message(member(13), nsfw=True)
    assert "kötü söz" not in menus.excerpt(i, m)
    bot.store.put(1, "log_preview_nsfw", "1")
    assert menus.excerpt(i, m) == "kötü söz"


def test_report_card_reaches_log(bot):
    """Gerçek kart: konum ve sicil düğmeleri log kanalına ulaşmalı."""

    async def run():
        i, m = interaction(bot, member(12)), message(member(13))
        i.guild.get_member = lambda uid: None
        channel = Obj(id=50, send=AsyncMock(return_value=Obj(id=900, channel=Obj(id=50))))
        with (
            patch.object(menus, "destination", return_value=(channel, "")),
            patch("core.audit.destination", return_value=(channel, "")),
        ):
            await submit(menus.ReportForm(m), i, "Hakaret")
        sent = channel.send.await_args.kwargs
        assert {"📝 Gerekçe", "💬 İçerik", "👤 Mesajın yazarı"} <= {
            f.name for f in sent["embed"].fields
        }
        labels = {getattr(c, "label", None) or c.item.label for c in sent["view"].children}
        assert {"Konuma git", "Sicil", "Uyar", "Sustur", "Mesajı sil", "Bildirimi kapat"} <= labels

    asyncio.run(run())
