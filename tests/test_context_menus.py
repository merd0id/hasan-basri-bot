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


# Rolleri ayarlı bellek veritabanıyla test botu kurar, diğer test dosyaları da kullanır.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, core.bot.create_bot.
@pytest.fixture
def bot():
    store = Store(":memory:")
    store.setup(1, 5, 2)
    result = create_bot(store, {1})
    with patch.object(type(result), "user", Obj(id=99)):
        yield result
    store.db.close()


# Verilen kimlik ve rollerle sahte üye üretir.
# Çağıran: tests.test_command_ease.test_time_suggestions.run,
# tests.test_command_ease.test_reminder_flow.run,
# tests.test_command_ease.test_private_lists_follow_access.run,
# tests.test_command_ease.test_topic_and_title_suggestions.run ve 12 yer daha.
def member(uid, *roles):
    m = MagicMock(spec=discord.Member)
    m.id, m.bot, m.display_name, m.mention = uid, False, f"Üye {uid}", f"<@{uid}>"
    m.top_role = 1
    m.guild_permissions = discord.Permissions.none()
    m.get_role = lambda rid: rid if rid in roles else None
    m.send = AsyncMock()
    return m


# Verilen üyenin komut etkileşimini kurar.
# Çağıran: tests.test_command_ease.asking, tests.test_command_ease.test_star_menu_toggles.run,
# tests.test_command_ease.test_answers_menu.run, tests.test_command_ease.confirming ve 9 yer daha.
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


# Yazarı ve içeriği belirli sahte mesaj üretir.
# Çağıran: tests.test_command_ease.test_star_menu_toggles.run,
# tests.test_command_ease.test_answers_menu.run, test_report_sent_once.run, test_report_limits.run
# ve 2 yer daha.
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


# Formun gerekçe alanını doldurup gönderir.
# Çağıran: test_warn_form_rechecks_and_records.run, test_report_sent_once.run,
# test_report_card_reaches_log.run.
def submit(form, i, reason):
    form.reason._value = reason
    return form.on_submit(i)


# Beklenen sağ tık menülerinin Discord'a kaydedildiğini denetler.
# Kullandığı: core.bot.Bot.load_modules.
def test_registered(bot):
    asyncio.run(bot.load_modules())
    names = {c.name for t in (USER, MESSAGE) for c in bot.tree.get_commands(type=t)}
    assert names == set(MENUS)
    assert [c.name for c in bot.tree.get_commands(type=MESSAGE)] == [
        "Yetkiliye bildir",
        "Yıldız ver / geri al",
        "Etkinlik yanıtları",
        "Buradan sonrasını temizle",
    ]
    for name in (n for group in MENUS.values() for n in group):
        assert bot.tree.get_command(name)


# Komut yasağının sağ tık menüsünden aşılamadığını sınar.
def test_menu_follows_command_policy(bot):
    """Slash komutuna konan sınır sağ tık menüsüyle aşılamaz."""
    bot.store.put(1, "policy:sicil", json.dumps([77, 0]))

    # Üyenin adı verilen menüyü kullanabildiğini gerçek erişim denetimine sorar.
    # Çağıran: test_menu_follows_command_policy.run.
    # Kullandığı: interaction, core.permissions.PolicyTree.interaction_check,
    # core.permissions.PolicyTree.
    async def allowed(name, user):
        i = interaction(bot, user)
        i.type = discord.InteractionType.application_command
        i.data = {"name": name}
        with patch("core.permissions.personal", AsyncMock()):
            return await PolicyTree.interaction_check(bot.tree, i)

    # Aynı menüyü farklı rollerle ve kapalı sunucuda dener.
    # Çağıran: test_menu_follows_command_policy.
    # Kullandığı: test_menu_follows_command_policy.allowed, member.
    async def run():
        assert not await allowed("Sicili aç", member(11, 5))
        assert await allowed("Sicili aç", member(11, 5, 77))
        assert await allowed("Uyar", member(11, 5))
        assert await allowed("Yetkiliye bildir", member(12))
        bot.allowed = set()
        assert not await allowed("Yetkiliye bildir", member(12))

    asyncio.run(run())


# Uyarı formunun yetkisiz kişiye veya korunan hedefe açılmadığını sınar.
def test_warn_requires_moderator_and_target(bot):
    # Geçersiz üç eşleşmeyi ve geçerli uyarıyı dener.
    # Çağıran: test_warn_requires_moderator_and_target.
    # Kullandığı: member, interaction, database.store.Denied, cogs.context_menus.warn.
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


# Form açıkken alınan yetkinin gönderimde fark edildiğini sınar.
def test_warn_form_rechecks_and_records(bot):
    # Uyarıyı izin kapalıyken ve açıldıktan sonra gönderir.
    # Çağıran: test_warn_form_rechecks_and_records.
    # Kullandığı: member, interaction, cogs.mod_forms.WarnForm, database.store.Denied, submit.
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


# Sicile yalnızca yetkilinin baktığını ve ayrılan üyenin görülebildiğini sınar.
def test_record_requires_moderator_and_accepts_departed(bot):
    # Üye ve moderatör olarak aynı sicili ister.
    # Çağıran: test_record_requires_moderator_and_accepts_departed.
    # Kullandığı: core.bot.Bot.load_modules, database.store.Denied, cogs.context_menus.show_record,
    # interaction, member ve 1 yer daha.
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


# Profil menüsünün slash komutuyla aynı işlevi kullandığını doğrular.
def test_profile_uses_command(bot):
    # Ayrılan ve sunucuda bulunan üyeyi menüden açar.
    # Çağıran: test_profile_uses_command.
    # Kullandığı: core.bot.Bot.load_modules, database.store.Denied,
    # cogs.context_menus.show_profile, interaction, member.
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


# Veritabanındaki kullanıcı bildirimi sayısını verir.
# Çağıran: test_report_sent_once.run.
def reports(bot):
    return bot.store.db.execute("SELECT count(*) FROM votes WHERE kind='report'").fetchone()[0]


# Başarısız bildirimin tekrar denenebildiğini, başarılı olanın ikinci kez gitmediğini sınar.
def test_report_sent_once(bot):
    # Aynı bildirimi önce log kapalı, sonra açık gönderir.
    # Çağıran: test_report_sent_once.
    # Kullandığı: interaction, member, message, database.store.Denied, submit ve 3 yer daha.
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


# Log kanalı, hedef ve saatlik bildirim sınırlarını sınar.
def test_report_limits(bot):
    # Her sınırı aşan bildirimi sırayla dener.
    # Çağıran: test_report_limits.
    # Kullandığı: interaction, member, database.store.Denied, cogs.context_menus.report, message.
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


# Yetişkin kanalındaki metnin izin verilmedikçe bildirimde gizlendiğini doğrular.
# Kullandığı: interaction, member, message, cogs.context_menus.excerpt.
def test_report_hides_nsfw_text(bot):
    i, m = interaction(bot, member(12)), message(member(13), nsfw=True)
    assert "kötü söz" not in menus.excerpt(i, m)
    bot.store.put(1, "log_preview_nsfw", "1")
    assert menus.excerpt(i, m) == "kötü söz"


# Bildirim kartının içerik ve işlem düğmeleriyle log kanalına ulaştığını sınar.
def test_report_card_reaches_log(bot):
    """Gerçek kart: konum ve sicil düğmeleri log kanalına ulaşmalı."""

    # Formu gönderip kanala giden gerçek kartı inceler.
    # Çağıran: test_report_card_reaches_log.
    # Kullandığı: interaction, member, message, submit, cogs.context_menus.ReportForm.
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
