import asyncio
import json
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from core.audit import ROUTES, SettingsView, audit_event, destination
from core.bot import create_bot
from core.help_content import GUIDE, TOPICS
from core.help_panel import HelpView, option_lines, summary, visible_topics
from core.presentation import CATEGORY, ICONS
from core.start_panel import StartView
from database.store import Store


# Kurucu kullanıcıyla Discord ekranlarını açacak test botunu ve etkileşimi hazırlar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, core.bot.create_bot.
@pytest.fixture
def context():
    store = Store(":memory:")
    store.setup(1, 5, 2)
    bot = create_bot(store, {1})
    public = Obj(id=1, tags=None)
    guild = Obj(id=1, owner_id=10, me=Obj(id=99), roles=[public], default_role=public)
    interaction = Obj(
        guild=guild,
        guild_id=1,
        channel_id=12,
        app_permissions=Obj(attach_files=True),
        client=bot,
        user=Obj(id=10, get_role=lambda role: None),
    )
    yield interaction
    store.db.close()


# Yardım rehberinin bütün komutları doğru yetki, alan ve sayfayla gösterdiğini sınar.
def test_help(context):
    # Yardım ekranında gezinir ve farklı rollerle görünen komutları karşılaştırır.
    # Çağıran: test_help.
    # Kullandığı: core.bot.Bot.load_modules, core.help_panel.HelpView, core.help_panel.summary,
    # core.help_panel.option_lines, core.audit.SettingsView.
    async def exercise():
        bot = context.client
        await bot.load_modules()
        assert (
            set(ICONS)
            == set(CATEGORY)
            == {
                command.name
                for command in bot.tree.get_commands(type=discord.AppCommandType.chat_input)
            }
        )
        for command in bot.tree.get_commands(type=discord.AppCommandType.chat_input):
            assert command.to_dict(bot.tree)["description"].startswith(ICONS[command.name] + " ")
        store = bot.store
        store.put(1, "registration", "21,22,23,24,25,26")
        store.put(1, "room:13", "10")
        context.user.voice = Obj(channel=Obj(id=13))
        context.user.get_role = lambda role: role == 2
        context.guild.get_role = lambda role: role
        context.response = AsyncMock()
        view = HelpView(context)
        assert view.topics == TOPICS
        script = Path("services/site/site.js").read_text(encoding="utf8")
        catalog = json.loads(script.split("const guide = ")[1].split(";\n// catalog:end")[0])
        assert catalog == [
            [
                n,
                topic,
                summary(bot.tree.get_command(n)),
                *GUIDE[n],
                [option_lines(opt) for opt in bot.tree.get_command(n).to_dict(bot.tree)["options"]],
            ]
            for topic, names in TOPICS.items()
            for n in names
        ], "Web rehberini python -m tools.render_guide ile güncelle."
        assert view.palette in view.children
        context.guild.name, context.guild.icon = "Deneme", None
        assert bot.tree.get_command("rol").parameters[0].required
        assert not bot.tree.get_command("renk").parameters
        assert bot.tree.get_command("roltanımla").parameters[-1].name == "panel"
        cmd = bot.tree.get_command("renk")
        await cmd.callback(cmd.binding, context)
        assert context.response.send_message.call_args.kwargs["ephemeral"]
        await view.palette.callback(context)
        picker = context.response.send_message.call_args.kwargs["view"]
        assert len(picker.choose.options) == 25
        assert picker.choose.options[-1].label == "Varsayılan"
        context.response.reset_mock()
        await view.show(context, None, query="renk al")
        assert list(view.topics.values()) == [["renk"]]
        view = HelpView(context)
        view.card(context)
        first = view.topic
        await view.forward.callback(context)
        assert view.topic != first
        await view.previous.callback(context)
        assert view.topic == first
        await view.show(context, first, TOPICS[first][0])
        await view.forward.callback(context)
        assert view.current == TOPICS[first][1]
        await view.back.callback(context)
        assert view.current is None
        context.response.reset_mock()
        names = [n for group in TOPICS.values() for n in group]
        assert sorted(names) == sorted(GUIDE) == sorted(CATEGORY)
        for topic, entries in TOPICS.items():
            view.topic = topic
            assert len(view.card(context).description) <= 4096
            for name in entries:
                card = view.card(context, name)
                assert len(card) <= 6000 and len(card.fields) <= 25
                assert all(len(f.value) <= 1024 for f in card.fields)
                assert "/" + name in card.fields[0].value
                for opt in bot.tree.get_command(name).to_dict(bot.tree)["options"]:
                    assert opt["description"].strip() not in {"", "…"}
                    assert any(opt["description"] in field.value for field in card.fields)
                    if opt.get("required"):
                        assert opt["name"] + ":" in GUIDE[name][0]
                for menu in (view.menu, view.commands):
                    assert 1 <= len(menu.options) <= 25
                    assert all(len(opt.description) <= 100 for opt in menu.options)
        context.user.id = 11
        await view.show(context, "Sunucu ayarları", "kurulum")
        context.response.send_message.assert_awaited_once()
        context.user.get_role = lambda role: role == 25

        # Kullanıcının o anda yardımda görebildiği komut adlarını verir.
        # Çağıran: test_help.exercise.
        # Kullandığı: core.help_panel.visible_topics.
        def visible():
            return {n for ns in visible_topics(context).values() for n in ns}

        assert "kayıtlar" in visible()
        assert not visible().intersection({"rol", "renk", "odapaneli", "talep", "uyar", "kurulum"})
        store.db.execute("INSERT INTO tickets(guild,channel,user) VALUES(1,12,11)")
        assert "talep" in visible()
        context.user.get_role = lambda role: role == 5
        assert "uyar" in visible() and "kurulum" not in visible()
        mod_view = HelpView(context)
        await mod_view.show(context, "Uyarı ve kısıtlama", "uyar")
        assert "/uyar" in context.response.edit_message.call_args.kwargs["embed"].title
        store.put(1, "emergency", "1")
        await mod_view.show(context, "Uyarı ve kısıtlama", "uyar")
        assert "Erişim değişti" in context.response.edit_message.call_args.kwargs["embed"].title
        assert "uyar" not in visible()
        assert (
            await SettingsView().interaction_check(
                Obj(**{**context.__dict__, "response": AsyncMock()})
            )
            is False
        )

    asyncio.run(exercise())


# Her log türünün ayar ekranının Discord satır sınırına uyduğunu sınar.
def test_settings_view(context):
    # Bütün log türlerinin ayar ekranını sırayla kurar.
    # Çağıran: test_settings_view.
    # Kullandığı: core.audit.SettingsView, core.audit.SettingsView.disable_route.
    async def exercise():
        view = SettingsView()
        assert view.disable_route.disabled
        for kind in ROUTES:
            view = SettingsView(kind)
            assert not view.disable_route.disabled
            assert len(view.to_components()) == 5
            assert await view.interaction_check(context)

    asyncio.run(exercise())


# Log türlerinin kendi gizli kanalına gittiğini, sorunlu kanalın atlandığını sınar.
# Kullandığı: core.audit.audit_event, core.audit.destination.
def test_routing(context):
    bot = context.client
    guild = context.guild
    channels = {}
    guild.get_channel = channels.get
    for index, kind in enumerate(ROUTES, 100):
        channel = Mock(spec=discord.TextChannel)
        channel.guild = guild
        channel.mention = f"<#{index}>"
        channel.overwrites = {}
        channel.permissions_for = lambda user: (
            discord.Permissions.all() if user == guild.me else discord.Permissions.none()
        )
        channel.send = AsyncMock()
        channels[index] = channel
        bot.store.put(1, "log:" + kind, index)
        asyncio.run(audit_event(bot, guild, "deneme", kind))
        channel.send.assert_awaited_once()
    assert sum(c.send.await_count for c in channels.values()) == len(ROUTES)
    bot.store.put(1, "log", 101)
    protected = channels[100 + list(ROUTES).index("member")]
    protected.permissions_for = lambda _: discord.Permissions.all()
    assert destination(bot, guild, "member")[0] is None
    bot.store.put(1, "log:member", 0)
    assert destination(bot, guild, "member") == (None, "Kapalı")
    bot.store.put(1, "log:member", None)
    assert destination(bot, guild, "member")[0] is channels[101]


# Yardım arama, geri dönme ve süre dolma davranışını sınar.
def test_help_search_and_navigation(context):
    # Yardımı açıp farklı kelimeler arar ve düğmelerle gezinir.
    # Çağıran: test_help_search_and_navigation.
    # Kullandığı: core.bot.Bot.load_modules, core.start_panel.StartView,
    # core.start_panel.StartView.everything, core.help_panel.HelpView.
    async def exercise():
        await context.client.load_modules()
        context.response = AsyncMock()
        context.delete_original_response = AsyncMock()
        command = context.client.tree.get_command("yardım")
        await command.callback(command.binding, context)
        start = context.response.send_message.call_args.kwargs["view"]
        assert isinstance(start, StartView) and start.timeout == 300
        await start.everything.callback(context)
        view = context.response.edit_message.call_args.kwargs["view"]
        assert view.timeout == 300
        assert not view.home.disabled and view.back.disabled
        await view.find.callback(context)
        modal = context.response.send_modal.call_args.args[0]
        assert modal.title == "Komut ara"
        await view.show(context, None, query="/SAYAC")
        assert "sayaç" in context.response.edit_message.call_args.kwargs["embed"].title
        assert not view.back.disabled
        await view.back.callback(context)
        assert view.back.disabled and view.query
        await view.show(context, None, query="ses")
        assert len(view.topics) > 1
        await view.home.callback(context)
        start = context.response.edit_message.call_args.kwargs["view"]
        assert isinstance(start, StartView)
        await start.on_timeout()
        context.delete_original_response.assert_awaited_once()
        context.response.reset_mock()
        context.user.id = 11
        context.guild.get_role = lambda role: role
        guest = HelpView(context)
        assert guest.palette not in guest.children
        await guest.show(context, None, query="sayac")
        context.response.send_message.assert_awaited_once()
        assert not guest.query
        await guest.show(context, None, query="DOGUM GUNU")
        assert guest.commands.options[0].value == "doğumgünü"

    asyncio.run(exercise())


# Başvuru panelinin kural bağlantısını ve hata kartının kişisel gösterildiğini doğrular.
def test_registration_link_and_error_card(context):
    from cogs.registration import Entry
    from core.errors import error
    from database.store import Denied

    # Bağlantı düğmesini ve kurulum eksikliği hatasını üretir.
    # Çağıran: test_registration_link_and_error_card.
    # Kullandığı: cogs.registration.Entry, core.errors.error, database.store.Denied.
    async def exercise():
        assert Entry().rules.custom_id == "registration:rules"
        assert Entry(1, 2).children[-1].url == "https://discord.com/channels/1/2"
        context.response = Obj(is_done=lambda: False, send_message=AsyncMock())
        await error(context, Denied("Önce /kurulum gerekli."))
        sent = context.response.send_message.call_args.kwargs
        assert sent["ephemeral"] and "/kurulum" in sent["embed"].description

    asyncio.run(exercise())


# Kullanıcı bilgisi kartının avatar düğmesini ve bot hesabındaki farklı içeriğini sınar.
def test_profile_and_avatar(context):
    from cogs.community import Community

    # Önce üye, sonra bot hesabının bilgi kartını açar.
    # Çağıran: test_profile_and_avatar.
    # Kullandığı: core.bot.Bot.load_modules, cogs.community.Community.user_info,
    # cogs.community.Community.
    async def exercise():
        await context.client.load_modules()
        avatar = Mock(url="https://example.org/avatar.png")
        avatar.with_size.return_value.url = "https://example.org/large.png"
        context.user = Obj(
            id=11,
            bot=False,
            display_name="Deniz",
            display_avatar=avatar,
            created_at=discord.utils.utcnow(),
            joined_at=None,
        )
        context.response = AsyncMock()
        context.response.is_done = Mock(return_value=False)
        context.app_permissions = Obj(attach_files=False)
        await Community.user_info.callback(None, context)
        sent = context.response.send_message.await_args.kwargs
        assert sent["ephemeral"]
        button = sent["view"].children[0]
        assert button.label == "Avatarı aç" and not button.url
        click = Obj(
            client=context.client,
            user=context.user,
            message=None,
            response=Obj(send_message=AsyncMock()),
        )
        await button.callback(click)
        shown = click.response.send_message.await_args.kwargs
        avatar.with_size.assert_called_with(4096)
        assert shown["ephemeral"]
        assert shown["embed"].image.url == avatar.with_size.return_value.url
        assert not sent["view"].is_finished()
        assert "0 XP" in sent["embed"].fields[2].value
        assert sent["embed"].fields[1].value == "Bilinmiyor"
        context.user.bot = True
        context.app_permissions = Obj(attach_files=False)
        await Community.user_info.callback(None, context, context.user)
        assert len(context.response.send_message.await_args.kwargs["embed"].fields) == 2

    asyncio.run(exercise())


# İlk on sınırını, ölçüt düğmelerini, kendi sırasını ve kişisel kullanımı sınar.
def test_leaderboard_metrics(context):
    from cogs.ranks import Leaderboard
    from services.ranking import Score, today

    # On bir üyelik sıralamada ölçüt düğmelerini dener.
    # Çağıran: test_leaderboard_metrics.
    # Kullandığı: services.ranking.Score, cogs.ranks.Leaderboard, services.ranking.today.
    async def exercise():
        context.response = AsyncMock()
        context.response.is_done = Mock(return_value=False)
        context.user.id = 11
        context.app_permissions = discord.Permissions.none()
        scores = [Score(uid, 20 - uid) for uid in range(1, 11)]
        scores += [Score(11, 1, seconds=60), Score(12, 0)]
        view = Leaderboard(context, scores, "week", "xp", today())
        text = view.card().description
        assert text.count("<@") == 10 and "<@11>" not in text
        assert "Sen  •  **#11**" in text
        assert view.buttons["xp"].disabled and not view.buttons["seconds"].disabled
        await view.buttons["seconds"].callback(context)
        text = context.response.edit_message.await_args.kwargs["embed"].description
        assert "**#1**  <@11>" in text and "Sen  •" not in text
        assert view.buttons["seconds"].disabled and not view.buttons["xp"].disabled
        context.user.id = 12
        assert not await view.interaction_check(context)
        assert "yerin yok" in Leaderboard(context, scores, "week", "xp", today()).summary
        assert "days" in view.buttons
        assert "days" not in Leaderboard(context, scores, "day", "xp", today()).buttons
        empty = Leaderboard(context, [], "week", "xp", today())
        assert "kayıt yok" in empty.card().description

    asyncio.run(exercise())


# Profil görseli üretilemez veya yüklenemezse metin kartının gösterildiğini sınar.
@pytest.mark.parametrize("failure", [None, "render", "upload"])
def test_profile_attachment(context, monkeypatch, failure):
    from cogs.community import Community

    # Profil komutunu başarılı ve hatalı görsel durumlarında çalıştırır.
    # Çağıran: test_profile_attachment.
    # Kullandığı: core.bot.Bot.load_modules, cogs.community.Community.user_info,
    # cogs.community.Community.
    async def exercise():
        await context.client.load_modules()
        avatar = Mock(url="https://example.org/avatar.png")
        avatar.with_size.return_value.url = "https://example.org/large.png"
        member = Obj(
            id=11,
            bot=False,
            display_name="Çağrı 🎮",
            display_avatar=avatar,
            created_at=discord.utils.utcnow(),
            joined_at=discord.utils.utcnow(),
        )
        context.app_permissions = discord.Permissions(attach_files=True)
        context.response = AsyncMock()
        context.response.is_done = Mock(return_value=False)
        context.client.store.db.execute("INSERT INTO wallet(guild,user,balance) VALUES(1,11,1250)")
        if failure == "render":
            monkeypatch.setattr("cogs.community.profile_card", Mock(side_effect=OSError()))

        # Discord'un kart düzenlemesini denetler, istenirse dosyayı reddeder.
        # Çağıran: test_profile_attachment.exercise.
        async def edit(*, embed, view, attachments):
            assert view.children[0].label == "Avatarı aç" and not view.children[0].url
            assert "0 XP" in embed.fields[2].value
            assert f"`{member.id}`" in embed.description
            assert "1.250" in next(f.value for f in embed.fields if f.name == "Basri Coin")
            assert "100 XP" in embed.fields[2].value
            if attachments:
                (file,) = attachments
                assert isinstance(file, discord.File)
                assert file.filename == "profil.png"
                assert embed.image.url == "attachment://profil.png"
                assert file.fp.read(8) == b"\x89PNG\r\n\x1a\n"
                if failure == "upload":
                    raise discord.Forbidden(Obj(status=403, reason="Forbidden"), "Denied")
            else:
                assert failure and not embed.image.url

        context.edit_original_response = AsyncMock(side_effect=edit)
        if failure is None:
            context.user = member
            await Community.user_info.callback(None, context)
        else:
            await Community.user_info.callback(None, context, member)
        context.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        assert context.edit_original_response.await_count == (2 if failure == "upload" else 1)
        assert bool(context.edit_original_response.await_args.kwargs["attachments"]) == (
            failure is None
        )

    asyncio.run(exercise())


# Görsel üreten komutların gerçek PNG dosyasını kişisel yanıtla verdiğini sınar.
@pytest.mark.parametrize(
    "name,args",
    [("seviye", ()), ("yılözeti", (2026,)), ("grafik", (30, "ses", True))],
)
def test_image_commands(context, name, args):
    # Seçilen görsel komutunu çalıştırıp dosyayı okur.
    # Çağıran: test_image_commands.
    # Kullandığı: core.bot.Bot.load_modules.
    async def exercise():
        await context.client.load_modules()
        context.user.display_name = "Deniz"
        context.guild.unavailable = False
        context.guild.voice_channels = []
        context.client.store.db.execute(
            "INSERT INTO rank_daily(guild,user,day,messages,seconds) VALUES (1,10,'2026-01-05',5,300)"
        )
        context.app_permissions = discord.Permissions(attach_files=True)
        context.response = AsyncMock()
        context.followup = AsyncMock()
        cmd = context.client.tree.get_command(name)
        await cmd.callback(cmd.binding, context, *args)
        sent = context.followup.send.await_args.kwargs
        assert sent["ephemeral"]
        file = sent["file"]
        assert isinstance(file, discord.File)
        assert file.fp.read(8) == b"\x89PNG\r\n\x1a\n"
        file.close()

    asyncio.run(exercise())


# Log kurulumunu ve silinen mesaj içeriğinin gizlilik ayarına uyduğunu sınar.
def test_log_setup_and_deletions(context, monkeypatch):
    from core.audit import missing_routes

    # Kanalı bağlar, sonra silme ve düzenleme olaylarını farklı izinlerle işler.
    # Çağıran: test_log_setup_and_deletions.
    # Kullandığı: core.bot.Bot.load_modules, core.audit.missing_routes, core.audit.SettingsView,
    # core.audit.SettingsView.connect_logs, cogs.guard.excerpts ve 1 yer daha.
    async def exercise():
        bot = context.client
        await bot.load_modules()
        assert bot.intents.guild_messages and not bot.intents.message_content
        guild = context.guild
        channel = Mock(spec=discord.TextChannel)
        channel.guild = guild
        channel.id = 77
        channel.name = "mesaj-log"
        channel.category = Obj(name="Loglar")
        channel.mention = "<#77>"
        channel.overwrites = {}
        channel.send = AsyncMock()
        guild.text_channels = [channel]
        guild.get_channel = lambda cid: channel if cid == 77 else None
        channel.permissions_for = lambda role: discord.Permissions.all()
        assert not missing_routes(bot, guild)
        channel.permissions_for = lambda role: (
            discord.Permissions.all() if role == guild.me else discord.Permissions.none()
        )
        bot.store.put(1, "log:message", 0)
        assert not missing_routes(bot, guild)
        bot.store.put(1, "log:message", None)
        assert missing_routes(bot, guild) == {"message": 77}
        context.followup = AsyncMock()
        view = SettingsView()
        monkeypatch.setattr("core.audit.confirm", AsyncMock(return_value=True))
        await view.connect_logs.callback(context)
        assert not missing_routes(bot, guild)
        monkeypatch.setattr(bot, "get_guild", lambda gid: guild)
        guard = bot.get_cog("Guard")
        payload = Obj(guild_id=1, channel_id=30, message_id=81, message_ids={81, 82})
        await guard.on_raw_message_delete(payload)
        await guard.on_raw_bulk_message_delete(payload)
        single, bulk = [x.kwargs["embed"] for x in channel.send.await_args_list]
        assert single.title.endswith("Mesaj silindi")
        assert all(text in str(single.to_dict()) for text in ("belirlenemedi", "<#30>", "Mesaj 81"))
        assert bulk.title.endswith("Toplu silme")
        assert bulk.fields[1].value == "2"
        payload.guild_id = 2
        await guard.on_raw_message_delete(payload)
        assert channel.send.await_count == 2
        assert "Önbellekte" in str(single.to_dict())
        source = Mock(spec=discord.TextChannel)
        source.id = 30
        source.is_nsfw.return_value = False
        source.permissions_for.return_value.view_channel = True
        guild.get_channel = lambda cid: source if cid == 30 else channel
        payload.guild_id = 1
        payload.cached_message = Obj(
            channel=source, author=Obj(id=42, bot=False), webhook_id=None, content="Merhaba"
        )
        monkeypatch.setattr(bot._connection._intents, "message_content", True)
        bot.store.put(1, "log_preview", 1)
        await guard.on_raw_message_delete(payload)
        deleted = channel.send.await_args.kwargs["embed"]
        assert deleted.fields[0].value == "```\nMerhaba\n```" and not deleted.fields[0].inline
        member = Obj(name="Üye", permissions=discord.Permissions.none())
        source.name = "💬genel-sohbet"
        source.permissions_for.side_effect = lambda role: Obj(view_channel=role is member)
        monkeypatch.setattr(bot.store, "roles", lambda gid: (10, 11))
        guild.get_role = lambda rid: member if rid == 11 else None
        from cogs.guard import excerpts

        assert excerpts(bot, guild, payload.cached_message)[0][1] == "Merhaba"
        source.name = "🔒ekip-genel-sohbet"
        assert excerpts(bot, guild, payload.cached_message)
        source.name = "💬genel-sohbet"
        source.is_nsfw.return_value = True
        assert not excerpts(bot, guild, payload.cached_message)
        source.is_nsfw.return_value = False
        guard.content_guard.check = AsyncMock()
        payload.message = payload.cached_message
        payload.data = {"content": "Selam"}
        await guard.on_raw_message_edit(payload)
        edited = channel.send.await_args.kwargs["embed"]
        assert [f.value for f in edited.fields[:2]] == ["```\nMerhaba\n```", "```\nSelam\n```"]
        payload.cached_message.content = "x" * 2000
        await guard.on_raw_message_delete(payload)
        card = channel.send.await_args.kwargs["embed"]
        assert "".join(f.value[4:-4] for f in card.fields[:2]) == "x" * 2000
        source.is_nsfw.return_value = True
        await guard.on_raw_message_delete(payload)
        assert "xxxx" not in str(channel.send.await_args.kwargs["embed"].to_dict())
        bot.store.put(1, "log_preview_nsfw", 1)
        await guard.on_raw_message_delete(payload)
        assert (
            channel.send.await_args.kwargs["embed"].fields[0].value
            == "```\n" + "x" * 1000 + "\n```"
        )
        payload.cached_message.content = "satır 1\n``` **deneme** şifre=123"
        await guard.on_raw_message_delete(payload)
        block = channel.send.await_args.kwargs["embed"].fields[0].value
        assert block.count("```") == 2 and "123" not in block and "**deneme**" in block

    asyncio.run(exercise())


# Silme logunda yetkili ile mesaj yazarının karışmadığını doğrular.
# Kullandığı: cogs.safety.Safety.on_audit_log_entry_create, cogs.safety.Safety.
@pytest.mark.parametrize("bulk", [False, True])
def test_delete_audit_separates_moderator_and_author(monkeypatch, bulk):
    from cogs.safety import Safety

    bot = Obj(store=Mock(get=Mock(return_value=None)), allowed={1})
    channel = Obj(send=AsyncMock())
    monkeypatch.setattr("core.audit.destination", lambda *_: (channel, "ok"))
    entry = Obj(
        guild=Obj(id=1),
        action=Obj(name="message_bulk_delete" if bulk else "message_delete"),
        user_id=42,
        target=Obj(id=30 if bulk else 93),
        extra=Obj(count=2, channel=Obj(id=30)),
    )
    asyncio.run(Safety.on_audit_log_entry_create(Obj(bot=bot), entry))
    sent = channel.send.await_args.kwargs
    fields = {f.name: f.value for f in sent["embed"].fields}
    assert fields["🛡️ İşlemi yapan"] == "<@42>" and "42" in sent["embed"].footer.text
    assert fields["📍 Kanal"] == "<#30>"
    assert ("Mesaj yazarı" in fields) is not bulk
    if not bulk:
        assert fields["Mesaj yazarı"].startswith("<@93>")
    assert sent["allowed_mentions"].users is False


# Düzenleme kartının doğru mesaja gittiğini ve değişmeyen metni loglamadığını sınar.
# Kullandığı: cogs.guard.Guard.on_raw_message_edit, cogs.guard.Guard.
def test_message_edit_card(monkeypatch):
    from cogs.guard import Guard

    channel = Obj(send=AsyncMock())
    monkeypatch.setattr("core.audit.destination", lambda *_: (channel, "ok"))
    bot = Obj(
        store=Mock(get=Mock(return_value=None)),
        allowed={1},
        intents=Obj(message_content=True),
        get_guild=lambda gid: Obj(id=gid),
    )
    guard = Obj(bot=bot, content_guard=AsyncMock())
    payload = Obj(
        guild_id=1,
        channel_id=2,
        message_id=3,
        message=Obj(author=Obj(id=4)),
        cached_message=Obj(content="önce"),
        data={"content": "sonra"},
    )
    asyncio.run(Guard.on_raw_message_edit(guard, payload))
    card = channel.send.await_args.kwargs["embed"]
    assert card.url == "https://discord.com/channels/1/2/3"
    assert "<#2> · Yazar <@4>" in card.description
    assert "sonra" not in str([f.value for f in card.fields])
    payload.data["content"] = "önce"
    asyncio.run(Guard.on_raw_message_edit(guard, payload))
    channel.send.assert_awaited_once()


# Bot bilgisi ile yardımın tanıtım sitesine doğru bağlantı verdiğini sınar.
def test_website_shortcuts(context):
    # Bot bilgisi komutunu açıp bağlantılarını okur.
    # Çağıran: test_website_shortcuts.
    # Kullandığı: core.bot.Bot.load_modules, core.help_panel.HelpView.
    async def exercise():
        bot = context.client
        await bot.load_modules()
        assert "/botbilgi" in bot.activity.to_dict()["state"]
        context.response = AsyncMock()
        command = bot.tree.get_command("botbilgi")
        await command.callback(command.binding, context)
        sent = context.response.send_message.call_args.kwargs
        assert sent["ephemeral"]
        site = "https://hasanbasribot.merd0id.com/"
        assert [button.url for button in sent["view"].children if button.url] == [
            site,
            site + "#kesfet",
        ]
        assert any(getattr(item, "url", None) == site for item in HelpView(context).children)

    asyncio.run(exercise())


# Renk rolünün oyun rolü gibi alınamadığını ve tanımlanamadığını sınar.
def test_color_role_separation(context):
    from database.store import Denied

    # Aynı renk rolünü iki farklı rol komutunda dener.
    # Çağıran: test_color_role_separation.
    # Kullandığı: core.bot.Bot.load_modules, database.store.Denied.
    async def exercise():
        bot = context.client
        await bot.load_modules()
        context.user.get_role = lambda rid: rid == 2
        bot.store.put(1, "palette:Mavi", 30)
        bot.store.put(1, "role:30", "1")
        cmd = bot.tree.get_command("rol")
        with pytest.raises(Denied, match="/renk"):
            await cmd.callback(cmd.binding, context, Obj(id=30))
        setup = bot.tree.get_command("roltanımla")
        with pytest.raises(Denied, match="/renk"):
            await setup.callback(setup.binding, context, Obj(id=30), True)
        automation = bot.get_cog("Automation")
        automation.panel = AsyncMock()
        await setup.callback(setup.binding, context, panel=True)
        automation.panel.assert_awaited_once_with(context)
        with pytest.raises(Denied):
            await setup.callback(setup.binding, context, Obj(id=30), True, panel=True)

    asyncio.run(exercise())


# Bot profil düzenleyicisinin durumu kalıcı kaydettiğini ve yalnızca kurucuya çalıştığını sınar.
def test_bot_profile_editor(context):
    from cogs.bot_profile import EditBio, EditScreen, open_editor
    from services.presence import load

    # Durum ve biyografiyi kurucu, ardından yetkisiz üye olarak değiştirir.
    # Çağıran: test_bot_profile_editor.
    # Kullandığı: cogs.bot_profile.open_editor, cogs.bot_profile.EditBio,
    # cogs.bot_profile.EditScreen, core.bot.create_bot, services.presence.load.
    async def exercise():
        bot = context.client
        context.response = AsyncMock()
        context.followup = AsyncMock()
        context.edit_original_response = AsyncMock()
        bot.change_presence = AsyncMock()
        updated = Obj(description="Yeni")
        app = Obj(description="Eski", edit=AsyncMock(return_value=updated))
        bot.application_info = AsyncMock(return_value=app)
        await open_editor(context)
        view = context.followup.send.call_args.kwargs["view"]
        assert EditBio(view, "Eski").field.default == "Eski"
        old = view.chosen
        new = {"kind": "custom", "text": "Yeni durum", "detail": "", "url": ""}
        assert EditScreen(view, old).text.default == old["text"]
        await view.put(context, new, old)
        await view.save(context, lambda show: {**show, "status": "idle"})
        restored = create_bot(bot.store, {1})
        assert restored.activity.to_dict()["state"] == "Yeni durum"
        assert restored.status.value == "idle"
        await view.describe(context, "Yeni")
        app.edit.assert_awaited_once_with(description="Yeni")
        assert view.preview().fields[-1].value == "Yeni"
        context.user.id = 11
        await view.put(context, {**new, "text": "İzinsiz"})
        await open_editor(context)
        bot.application_info.assert_awaited_once()
        assert load(bot.store, {1})["items"] == [new]
        context.user.id = 10
        bot.allowed = {1, 2}
        assert not await view.interaction_check(context)

    asyncio.run(exercise())


# Kayıt sistemi kurulmadan da renk menüsü ve görselinin açıldığını sınar.
def test_palette_without_registration(context):
    from io import BytesIO

    from PIL import Image

    from services.member_colors import PALETTE, palette_png

    # Renk komutunu dosya izni varken ve yokken çalıştırır.
    # Çağıran: test_palette_without_registration.
    # Kullandığı: core.bot.Bot.load_modules, services.member_colors.options,
    # services.member_colors.palette_png.
    async def exercise():
        bot = context.client
        await bot.load_modules()
        context.guild.name = "Test"
        context.guild.icon = None
        context.response = AsyncMock()
        context.app_permissions = Obj(attach_files=True)
        command = bot.tree.get_command("renk")
        await command.callback(command.binding, context)
        sent = context.response.send_message.call_args.kwargs
        assert sent["ephemeral"] and sent["file"].filename == "renkler.png"
        assert sent["embed"].image.url == "attachment://renkler.png"
        options = sent["view"].choose.options
        assert [item.value for item in options] == [*PALETTE, "Varsayılan"]
        assert options[-1].default
        with Image.open(BytesIO(palette_png())) as image:
            for index, rgb in enumerate(PALETTE.values()):
                assert image.getpixel((50 + 292 * (index % 3), 50 + 92 * (index // 3))) == tuple(
                    rgb.to_bytes(3, "big")
                )
        context.app_permissions.attach_files = False
        await command.callback(command.binding, context)
        assert "file" not in context.response.send_message.call_args.kwargs

    asyncio.run(exercise())


# Özel renk eklemenin yalnızca kurucuya açıldığını ve seçili rengin göründüğünü sınar.
def test_owner_palette_hex(context):
    from cogs.registration import ColorPicker, SaveColor, owner_check
    from database.store import Denied

    # Kurucunun renk ekleme formunu açar, sonra üye olarak dener.
    # Çağıran: test_owner_palette_hex.
    # Kullandığı: cogs.registration.ColorPicker, cogs.registration.ColorPicker.render,
    # cogs.registration.SaveColor, database.store.Denied, cogs.registration.owner_check.
    async def exercise():
        view = ColorPicker(context, {"Kobalt": 0x123456}, "Kobalt")
        assert view.create in view.children
        context.guild.icon = None
        context.guild.name = "Test"
        context.response = AsyncMock()
        await view.render(context, initial=True)
        assert [o.label for o in view.choose.options if o.default] == ["Kobalt"]
        assert len(view.choose.options) == 25
        assert any(getattr(b, "url", "") and b.url.endswith("/panel?renk=1") for b in view.children)
        await view.create.callback(context)
        modal = context.response.send_modal.await_args.args[0]
        assert isinstance(modal, SaveColor) and modal.code.placeholder == "#5588FF"
        context.edit_original_response = AsyncMock()
        await view.switch.callback(context)
        assert len(view.choose.options) == 2
        context.user.id = 11
        with pytest.raises(Denied):
            owner_check(context)
        assert all(getattr(c, "label", None) != "Renk ekle" for c in ColorPicker(context).children)

    asyncio.run(exercise())


# Kırk sekiz rengin iki menü sayfasına kayıpsız bölündüğünü doğrular.
# Kullandığı: cogs.registration.palette_page, services.member_colors.options.
def test_full_palette_pages():
    from cogs.registration import palette_page
    from services.member_colors import PALETTE, options

    extra = {f"Kobalt {n}": n + 1 for n in range(24)}
    first, total = palette_page(extra, 0)
    second, _ = palette_page(extra, 1)
    assert total == 48 and len(first) == len(second) == 24
    assert first | second == PALETTE | extra
    icons = {o.label: str(o.emoji) for o in options()}
    assert icons["Yakut"] == "❤️" and icons["Buz"] == "🧊" and icons["Altın"] == "🟡"


# Uzun Türkçe adla seviye atlama görselinin doğru boyutta üretildiğini sınar.
# Kullandığı: services.social_cards.promotion_card.
def test_level_promotion_card():
    from PIL import Image

    from services.social_cards import promotion_card

    with Image.open(promotion_card("Çağrı ∮ " * 8, 44, 45, 193600)) as card:
        assert card.size == (934, 282)
        assert card.format == "PNG"
        card.verify()


# Oyun masasından dönüşte bahsin korunduğunu ve panelin sınırlara sığdığını sınar.
def test_table_back_and_panel_rows(context):
    from cogs.casino import Table
    from cogs.hub import Panel

    # Üç oyun masasından salona geri döner.
    # Çağıran: test_table_back_and_panel_rows.
    # Kullandığı: cogs.hub.Panel, cogs.casino.Table.
    async def exercise():
        assert len(Panel().to_components()) <= 5
        for game in ("zar", "para", "rulet"):
            context.response = AsyncMock()
            table = Table(42, game)
            await table.children[-1].callback(context)
            home = context.response.edit_message.await_args.kwargs["view"]
            assert table.used and home.stake == 42 and len(home.children) == 16
            assert any(item.label == "🕘 Son 10 oyun" for item in home.children)
        assert len(Table(42, "blackjack", token="active").children) == 2

    asyncio.run(exercise())


# Oyun seçmenin coin harcamadığını ve yetersiz bakiyeyi gösterdiğini sınar.
def test_lobby_preview(context, monkeypatch):
    from cogs import casino

    # Salonda bahis ve oyun seçip başlatma düğmesini inceler.
    # Çağıran: test_lobby_preview.
    # Kullandığı: cogs.casino.menu, cogs.casino.Table.navigate.
    async def exercise():
        monkeypatch.setattr(casino, "balance", lambda *args: (42,))
        monkeypatch.setattr(
            casino, "play", lambda *args, **kwargs: pytest.fail("Masa seçimi ücretsiz")
        )
        context.response = AsyncMock()
        home = casino.menu(5, None, 42)["view"]
        context.response.edit_message.side_effect = RuntimeError()
        with pytest.raises(RuntimeError):
            await home.navigate(context, "zar", 5)
        context.response.edit_message.side_effect = None
        for kind in casino.GAMES:
            table = casino.menu(50, kind, 42)
            assert "8 BC eksik" in table["embed"].footer.text
            assert all(b.disabled == (b.row != 2) for b in table["view"].children)
        buttons = {b.label: b for b in home.children}
        assert buttons["5 BC"].disabled and buttons["50 BC"].disabled
        await buttons["10 BC"].callback(context)
        result = context.response.edit_message.await_args.kwargs
        assert result["view"].stake == 10
        assert "360 BC" in result["embed"].fields[-1].value
        assert "32" in result["embed"].fields[2].value
        await next(b for b in result["view"].children if "Blackjack" in b.label).callback(context)
        assert any(
            b.label == "El başlat"
            for b in context.response.edit_message.await_args.kwargs["view"].children
        )
        assert "eksik" in casino.menu(50, None, 42)["embed"].description

    asyncio.run(exercise())


# Yönetim ekranlarının ortak görünümü ve Discord sınırlarını koruduğunu doğrular.
def test_theme_navigation(context):
    from cogs.hub import MODULES, Panel
    from core.audit import dashboard

    # Bütün modül ve log sayfalarının kartını oluşturur.
    # Çağıran: test_theme_navigation.
    # Kullandığı: core.bot.Bot.load_modules, cogs.hub.Panel, core.audit.dashboard.
    async def exercise():
        await context.client.load_modules()
        context.guild.name = "Deneme"
        context.guild.get_channel = lambda _: None
        panel = Panel()
        for key in [None, *MODULES]:
            panel.key = key
            card = panel.card(context)
            assert "Yönetim" in card.author.name
            assert len(card) <= 6000 and len(card.description) <= 4096
        for kind in [None, *ROUTES]:
            card = dashboard(context.client, context.guild, kind)
            assert "Yönetim" in card.author.name
            assert len(card) <= 6000
            assert any(f.name == "🛡️ Denetim" for f in card.fields) == (kind is None)

    asyncio.run(exercise())


# Komut simgelerinin benzersiz ve koyu temada görünür olduğunu denetler.
def test_icons():
    """Aynı simge iki komutta kullanılmaz. Koyu temada görünmeyen simge hiç kullanılmaz."""
    from pathlib import Path

    from core.presentation import TOPIC_ICONS

    assert len(set(ICONS.values())) == len(ICONS)
    assert set(TOPIC_ICONS) <= set(TOPICS)
    assert ICONS["yardım"] == "❓"
    for folder in ("cogs", "core", "services"):
        for path in Path(folder).glob("*.py"):
            for number, line in enumerate(path.read_text(encoding="utf8").splitlines(), 1):
                if "emoji=" in line:
                    assert not set(line) & set("✖✔➕➖➗〰➰"), f"{path}:{number}"
