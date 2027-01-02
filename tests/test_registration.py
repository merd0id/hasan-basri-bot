import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import discord
import pytest

from cogs.registration import ApplicationForm, Entry, Queue, ReasonForm, Registration, Review
from core.permissions import access
from database.registration import Applications
from database.store import Denied, Store
from services.registration import Registry, staff_access


# Kayıt rolleri ve kanalları ayarlı geçici veritabanı verir.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store.
@pytest.fixture
def store():
    db = Store(":memory:")
    db.setup(1, 8, 5)
    db.put(1, "registration", "100,101,102,103,7,2")
    yield db
    db.db.close()


# Başvurunun yeniden başlatmada kaldığını, kişisel bilgilerin karardan sonra silindiğini ve bekleme
# süresini sınar.
# Kullandığı: database.registration.Applications, database.store.Denied,
# database.registration.Applications.latest.
def test_persistent_and_private(store):
    data = Applications(store)
    row = data.submit(1, 12, "Oyuncu", "Oyun")
    data.link(row, 42)
    assert Applications(store).from_message(1, 42).id == row.id
    with pytest.raises(Denied):
        data.submit(1, 12, "Oyuncu", "Oyun")
    with pytest.raises(Denied):
        data.from_message(2, 42)
    data.finish(row, "rejected", 11, "Tekrar dene")
    last = data.latest(1, 12)
    assert last.alias == last.games == "" and last.reason == "Tekrar dene"
    with pytest.raises(Denied):
        data.finish(row, "approved", 10)
    with pytest.raises(Denied):
        data.submit(1, 12, "Oyuncu", "")
    with patch("database.registration.time.time", return_value=last.resolved + 301):
        assert data.submit(1, 12, "Yeni", "").id != row.id


# Başvuru formu ile yetkili kuyruğunun Discord sınırlarına uyduğunu doğrular.
def test_widgets(store):
    # On üç başvuru açıp form ve iki kuyruk sayfasını oluşturur.
    # Çağıran: test_widgets.
    # Kullandığı: database.registration.Applications, cogs.registration.Entry,
    # cogs.registration.Review, cogs.registration.ApplicationForm, cogs.registration.ReasonForm ve
    # 1 yer daha.
    async def exercise():
        data = Applications(store)
        for i in range(13):
            data.submit(1, 100 + i, "Oyuncu", "Oyun")
        guild = Obj(id=1, icon=None, name="Test", get_member=lambda _: None)
        assert Entry().is_persistent() and Review().is_persistent()
        assert len(ApplicationForm().to_components()) == 5
        assert len(ReasonForm(1).to_components()) == 1
        first = Queue(Obj(requests=data), guild, 0)
        assert first.previous.disabled and not first.next_page.disabled
        assert len(first.to_components()[0]["components"][0]["options"]) == 10
        second = Queue(Obj(requests=data), guild, 1)
        assert second.next_page.disabled

    asyncio.run(exercise())


# Sayı gibi sıralanabilen, izinsiz sahte rol sağlar.
# Kullanan: make_context.
# Temel sınıf: int.
class Role(int):
    # Rolün sayı değerini kimlik olarak verir.
    @property
    def id(self):
        return int(self)

    managed = False
    permissions = discord.Permissions.none()

    # Rolün herkes rolü olmadığını bildirir.
    def is_default(self):
        return False


# Kayıt yetkilisi, başvuran ve sunucuyla sahte işlem ortamı kurar.
# Çağıran: test_staff_cannot_moderate, test_double_approval, test_decline, test_approved_name ve 3
# yer daha.
# Kullandığı: Role.
def make_context(store):
    bot = Obj(allowed={1}, store=store)
    actor = Obj(id=11, get_role=lambda key: key == 7, mention="staff")
    target = Obj(
        id=12,
        top_role=Role(2),
        guild_permissions=discord.Permissions.none(),
        bot=False,
        mention="applicant",
        get_role=lambda key: key == 2,
        joined_at=None,
        add_roles=AsyncMock(),
        remove_roles=AsyncMock(),
    )
    guild = Obj(
        id=1,
        owner_id=10,
        get_role=Role,
        me=Obj(top_role=9, guild_permissions=discord.Permissions(manage_roles=True)),
        channels=[],
        get_channel=lambda key: None,
        fetch_member=AsyncMock(side_effect=lambda key: actor if key == 11 else target),
    )
    return Obj(client=bot, guild=guild, user=actor), target


# Kayıt yetkilisinin moderasyon yapamadığını ve acil durumda onay veremediğini sınar.
# Kullandığı: make_context, services.registration.staff_access, database.store.Denied,
# core.permissions.access.
def test_staff_cannot_moderate(store):
    ctx, _ = make_context(store)
    staff_access(ctx.client, ctx.guild, ctx.user)
    with pytest.raises(Denied):
        access(ctx)
    ctx.user.get_role = lambda key: False
    with pytest.raises(Denied):
        staff_access(ctx.client, ctx.guild, ctx.user)
    ctx.user.get_role = lambda key: key == 7
    store.put(1, "emergency", "1")
    with pytest.raises(Denied):
        staff_access(ctx.client, ctx.guild, ctx.user)


# Aynı başvuruyu iki yetkili onaylasa da rollerin bir kez verildiğini doğrular.
# Kullandığı: make_context, services.registration.Registry, database.store.Denied,
# database.registration.Applications.latest.
def test_double_approval(store):
    ctx, target = make_context(store)
    registry = Registry(ctx.client)
    row = registry.requests.submit(1, 12, "Tester", "")

    # Aynı başvuru için iki onayı aynı anda başlatır.
    # Çağıran: test_double_approval.
    async def exercise():
        return await asyncio.gather(
            *(registry.decide(ctx, row.id, True) for _ in range(2)), return_exceptions=True
        )

    results = asyncio.run(exercise())
    assert sum(isinstance(result, Denied) for result in results) == 1
    target.add_roles.assert_awaited_once()
    target.remove_roles.assert_awaited_once()
    assert target.add_roles.await_args.args == (5,)
    assert target.remove_roles.await_args.args == (2,)
    assert registry.requests.latest(1, 12).state == "approved"
    # Roller uygulandıktan sonra elle kayıt ikinci bir işlem açmaz.
    target.get_role = lambda key: key == 5
    with pytest.raises(Denied, match="zaten kayıtlı"):
        asyncio.run(registry.decide(ctx, None, True, manual=12))


# Reddedilen başvurunun kaydedildiğini ve rol değiştirmediğini sınar.
# Kullandığı: make_context, services.registration.Registry,
# database.registration.Applications.latest.
def test_decline(store):
    ctx, target = make_context(store)
    registry = Registry(ctx.client)
    row = registry.requests.submit(1, 12, "Tester", "")
    asyncio.run(registry.decide(ctx, row.id, False, "Tekrar dene"))
    assert registry.requests.latest(1, 12).state == "rejected"
    target.add_roles.assert_not_awaited()
    target.remove_roles.assert_not_awaited()


# Aynı anda iki hazır olayı gelse de başvuru panelinin bir kez yayınlandığını doğrular.
def test_publish_once(store):
    # Kayıt modülünün hazır olayını iki kez birlikte çağırır.
    # Çağıran: test_publish_once.
    # Kullandığı: cogs.registration.Registration.
    async def exercise():
        bot = Obj(
            store=store,
            allowed={1},
            guilds=[Obj(id=1, unavailable=False)],
            add_view=lambda view: None,
        )
        cog = Registration(bot)
        store.put(1, "publish_registration", 1)
        with patch("cogs.registration.publish_panel", new_callable=AsyncMock) as send:
            await asyncio.gather(cog.on_ready(), cog.on_ready())
            send.assert_awaited_once()

    asyncio.run(exercise())


# Renk seçince eski renk rolünün kalktığını ve izinli rolün reddedildiğini sınar.
# Kullandığı: services.member_colors.apply_color, database.store.Denied.
def test_color_switch_and_reset(store, monkeypatch):
    from collections import defaultdict
    from unittest.mock import Mock

    from services.member_colors import apply_color

    # İzinleri testte değiştirilebilen sahte renk rolüdür.
    # Kullanan: test_color_switch_and_reset.
    # Temel sınıf: int.
    class Color(int):
        managed = False
        permissions = Obj(value=0)

        # Renk rolünün herkes rolü olmadığını bildirir.
        def is_default(self):
            return False

        # Rolün sayı değerini kimlik olarak verir.
        @property
        def id(self):
            return int(self)

    roles = {k: Color(k) for k in (3, 4, 5, 7)}
    cog = Obj(bot=Obj(store=store), registry=Obj(locks=defaultdict(asyncio.Lock)))
    user = Obj(
        bot=False,
        roles=[],
        get_role=Mock(side_effect=roles.get),
        add_roles=AsyncMock(),
        remove_roles=AsyncMock(),
    )
    g = Obj(
        id=1, channels=[], roles=[], get_role=roles.get, fetch_member=AsyncMock(return_value=user)
    )
    monkeypatch.setattr(
        "services.member_colors.registration_roles", lambda *args: (roles[5], Color(2), roles[7])
    )
    store.put(1, "palette:Mavi", 3)
    store.put(1, "palette:Mor", 4)
    asyncio.run(apply_color(cog, g, 12, "Mavi"))
    assert user.remove_roles.await_args.args == (4,)
    asyncio.run(apply_color(cog, g, 12, "Varsayılan"))
    assert set(user.remove_roles.await_args.args) == {3, 4}
    roles[4].permissions = Obj(value=8)
    with pytest.raises(Denied):
        asyncio.run(apply_color(cog, g, 12, "Mor"))


# Renk seçiminin kayıt sistemi kapalıyken de yalnızca onaylı üyede çalıştığını ve rengin görünür
# sıraya taşındığını sınar.
# Kullandığı: services.member_colors.apply_color, database.store.Denied.
def test_palette_standalone_roles(store):
    from collections import defaultdict

    from services.member_colors import apply_color

    # Kayıt sisteminden bağımsız test için sıralanabilen sahte roldür.
    # Kullanan: test_palette_standalone_roles.
    # Temel sınıf: int.
    class Role(int):
        managed = False
        permissions = Obj(value=0)
        id = property(int)

        # Rolün herkes rolü olmadığını bildirir.
        def is_default(self):
            return False

    store.put(1, "registration", None)
    store.put(1, "palette:Mavi", 6)
    roles = {n: Role(n) for n in (5, 6, 8)}
    user = Obj(bot=False, roles=[], get_role=lambda rid: rid == 5, add_roles=AsyncMock())
    guild = Obj(
        id=1,
        owner_id=10,
        channels=[],
        roles=[],
        me=Obj(top_role=Role(9), guild_permissions=Obj(manage_roles=True)),
        get_role=roles.get,
        fetch_member=AsyncMock(return_value=user),
    )
    cog = Obj(bot=Obj(store=store), registry=Obj(locks=defaultdict(asyncio.Lock)))
    asyncio.run(apply_color(cog, guild, 11, "Mavi"))
    user.add_roles.assert_awaited_once_with(roles[6], reason="Üye renk tercihi")
    user.get_role = lambda rid: False
    with pytest.raises(Denied):
        asyncio.run(apply_color(cog, guild, 11, "Mavi"))
    asyncio.run(apply_color(cog, guild, 10, "Mavi"))
    assert user.add_roles.await_count == 2
    roles[6].edit = AsyncMock()
    lower = Role(7)
    lower.position = 7
    higher = Role(10)
    lower.colour = higher.colour = Obj(value=123)
    user.roles = [lower, higher]
    assert asyncio.run(apply_color(cog, guild, 10, "Mavi")) == higher
    roles[6].edit.assert_awaited_once_with(position=7, reason="İsim rengini görünür yap")
    user.roles = [higher]
    asyncio.run(apply_color(cog, guild, 10, "Mavi"))
    assert roles[6].edit.await_count == 1


# Özel renklerin sunucuya özgü kaldığını ve hatalı ad veya kodun reddedildiğini sınar.
# Kullandığı: services.member_colors.add_color, services.member_colors.custom_colors,
# database.store.Denied.
def test_custom_palette(store):
    from services.member_colors import add_color, custom_colors

    add_color(store, 1, "Kobalt", "#123456")
    assert custom_colors(store, 1) == {"Kobalt": 0x123456}
    assert not custom_colors(store, 2)
    for name, code in [
        ("kobalt", "EEEEEE"),
        ("123", "123456"),
        ("Mavi", "123654"),
        ("Koyu", "000000"),
        ("Test", "#xxxyyy"),
    ]:
        with pytest.raises(Denied):
            add_color(store, 1, name, code)


# Başvuru yaşının, doğum tarihinin, özel onay mesajının ve bilgi temizliğinin doğru çalıştığını
# sınar.
# Kullandığı: cogs.registration.validate_profile, database.store.Denied,
# database.registration.Applications, database.registration.Applications.latest,
# cogs.registration.ColorPicker.favorite ve 1 yer daha.
def test_application_profile(store):
    from cogs.registration import approval_message, validate_profile

    assert validate_profile(" Basri ", "24", "") == ("Basri", 24)
    for age, birth in [("x", ""), ("0", ""), ("24", "31.02.2000"), ("24", "01.01.1900")]:
        with pytest.raises(Denied):
            validate_profile("Basri", age, birth)
    db = Applications(store)
    row = db.submit(
        1, 12, "Basri", "Rust", age=24, gender="Erkek", birthday="01.01.2002", favorite="Mavi"
    )
    assert Applications(store).open(1, row.id) == row
    db.finish(row, "approved", 11)
    last = db.latest(1, 12)
    assert last.age is None and not any((last.gender, last.birthday, last.favorite))
    store.put(1, "approval_dm", "Selam {üye}, burası {sunucu}.")
    dm = approval_message(store, Obj(id=1, name="Ottoman"), Obj(mention="<@12>"))
    assert "Selam <@12>, burası Ottoman." in dm and "/yardım" in dm


# Başvuru önizlemesini ve yalnızca kayıt yetkilisi rolünün etiketlendiğini sınar.
def test_registration_preview_and_staff_ping(store):
    from cogs.registration import ApplicationPreview, ColorForm
    from cogs.registration_setup import WelcomeDM

    # Önizlemeyi doldurup başvuruyu yetkili kanalına gönderir.
    # Çağıran: test_registration_preview_and_staff_ping.
    # Kullandığı: cogs.registration_setup.WelcomeDM, cogs.registration.ApplicationForm,
    # cogs.registration.ApplicationPreview, cogs.registration.ApplicationPreview.next_step,
    # cogs.registration.ColorForm ve 1 yer daha.
    async def exercise():
        bot = Obj(store=store, allowed={1}, add_view=lambda v: None)
        guild = Obj(id=1, icon=None, name="Test", fetch_member=AsyncMock(return_value=Obj(id=12)))
        i = Obj(
            client=bot, guild_id=1, guild=guild, user=Obj(id=12), edit_original_response=AsyncMock()
        )
        assert WelcomeDM(i).to_components()
        assert ApplicationForm().games.component.min_values == 0
        store.put(1, "custom_colors", '{"Test": 50}')
        view = ApplicationPreview(i, "Basri", 24, "Erkek", "Rust", "")
        assert view.card().fields and view.next_step in view.children
        form = ColorForm(view)
        assert len(form.picker.component.options) == 25
        assert len(form.to_components()) == 2
        cog = Registration(bot)
        channel = Obj(send=AsyncMock(return_value=Obj(id=22)))
        with patch.object(cog, "check_new", return_value=channel):
            await cog.submit(i, **view.data)
        kwargs = channel.send.await_args.kwargs
        assert "<@&7>" in kwargs["content"]
        assert kwargs["allowed_mentions"].to_dict()["roles"] == [7]
        assert cog.requests.from_message(1, 22).age == 24
        i.edit_original_response.assert_awaited_once()

    asyncio.run(exercise())


# Karşılama ve uğurlama görsellerinin beklenen boyutta üretildiğini doğrular.
# Kullandığı: services.social_cards.arrival_png.
def test_arrival_graphics():
    from PIL import Image

    from services.social_cards import arrival_png

    for leaving in (True, False):
        with Image.open(arrival_png("Şule", "İstanbul", 23, None, leaving)) as image:
            assert image.size == (934, 400)


# Üyenin özel mesajı kapalı olsa da onayın geçerli kaldığını sınar.
def test_closed_dms_keep_approval(store):
    # Özel mesajı reddeden üyenin başvurusunu onaylar.
    # Çağıran: test_closed_dms_keep_approval.
    # Kullandığı: cogs.registration.Registration, database.registration.Applications.latest.
    async def exercise():
        cog = Registration(Obj(store=store, add_view=lambda v: None))
        row = cog.requests.submit(1, 12, "Ali", "")
        cog.requests.finish(row, "approved", 11)
        target = Obj(
            id=12,
            display_name="Ali",
            mention="<@12>",
            send=AsyncMock(
                side_effect=discord.Forbidden(Obj(status=403, reason="Forbidden"), "closed")
            ),
        )
        i = Obj(guild=Obj(id=1, name="Test", icon=None), response=Obj(defer=AsyncMock()))
        with (
            patch.object(cog.registry, "decide", AsyncMock(return_value=(target, row, "Üye"))),
            patch("cogs.registration.private_channel", return_value=Obj(send=AsyncMock())),
            patch("cogs.registration.personal", new_callable=AsyncMock) as reply,
        ):
            await cog.resolve(i, row.id, True)
            assert "/yardım" in target.send.await_args.kwargs["embed"].description
            assert "Özel mesaj iletilemedi" in reply.await_args.kwargs["embed"].fields[0].value
            assert cog.requests.latest(1, 12).state == "approved"

    asyncio.run(exercise())


# Onayda takma adın seçilen kalıba göre verildiğini sınar.
# Kullandığı: make_context, services.registration.Registry.
@pytest.mark.parametrize(
    "pattern,expected", [(None, "∮ Mert 24"), ("{adı} | {yaş}", "Mert | 24"), ("{adı}", "Mert")]
)
def test_approved_name(store, pattern, expected):
    ctx, target = make_context(store)
    target.edit = AsyncMock()
    if pattern:
        store.put(1, "registration_nick", pattern)
    registry = Registry(ctx.client)
    row = registry.requests.submit(1, 12, "Mert", "", age=24)
    asyncio.run(registry.decide(ctx, row.id, True))
    target.edit.assert_awaited_once()
    assert target.edit.await_args.kwargs["nick"] == expected


# Uzun takma adın kısaltıldığını ve hatalı kalıbın reddedildiğini doğrular.
# Kullandığı: services.registration.registration_nick, database.store.Denied.
def test_nick_validation():
    from services.registration import registration_nick

    assert registration_nick("∮ {adı} {yaş}", "A" * 40, 24) == "∮ " + "A" * 27 + " 24"
    for bad in ("{üye}", "{adı} {adı}", "{adı} {yaş.x}"):
        with pytest.raises(Denied):
            registration_nick(bad, "Mert", 24)


# Takma ad verilemese de başvurunun onaylandığını ve durumun bildirildiğini sınar.
# Kullandığı: make_context, services.registration.Registry,
# database.registration.Applications.latest.
def test_nick_permission_failure(store):
    ctx, target = make_context(store)
    target.edit = AsyncMock(side_effect=discord.Forbidden(Obj(status=403, reason="Forbidden"), ""))
    registry = Registry(ctx.client)
    row = registry.requests.submit(1, 12, "Mert", "", age=24)
    _, _, text = asyncio.run(registry.decide(ctx, row.id, True))
    assert "Takma ad uygulanamadı" in text
    assert registry.requests.latest(1, 12).state == "approved"


# Yetkili düzenlemesinin eski ekranı geçersiz kıldığını ve kararın son bilgilerle uygulandığını
# sınar.
def test_staff_edit_review_and_close(store):
    from cogs.registration import EditApplication

    # Aynı başvuruyu iki ekranda açar, düzenler ve onaylar.
    # Çağıran: test_staff_edit_review_and_close.
    # Kullandığı: make_context, cogs.registration.Registration,
    # cogs.registration.Registration.show_review, cogs.registration.EditApplication,
    # database.store.Denied.
    async def run():
        ctx, target = make_context(store)
        ctx.guild.name = "Test"
        ctx.guild.icon = None
        ctx.guild.get_member = lambda _: None
        ctx.guild_id = 1
        ctx.client.add_view = lambda _: None
        ctx.response = AsyncMock()
        ctx.delete_original_response = AsyncMock()
        cog = Registration(ctx.client)
        row = cog.requests.submit(1, 12, "Mert", "Rust", age=25, gender="Erkek", favorite="Turkuaz")
        await cog.show_review(ctx, row)
        view = ctx.response.send_message.await_args.kwargs["view"]
        assert "∮ Mert 25" in str(view.card().to_dict())
        form = EditApplication(view)
        assert len(form.to_components()) == 5
        assert form.alias.component.default == "Mert"
        assert [o.value for o in form.games.component.options if o.default] == ["Rust"]
        await cog.show_review(ctx, row)
        await view.save(ctx, row, alias="Efe", age=22)
        with pytest.raises(Denied):
            await cog.registry.decide(ctx, row.id, True, expected=row)
        with pytest.raises(Denied):
            await view.save(ctx, row, alias="Stale")
        target.edit = AsyncMock()
        target.send = AsyncMock()
        ctx.response.defer = AsyncMock()
        with (
            patch("cogs.registration.personal", new_callable=AsyncMock),
            patch("cogs.registration.private_channel", return_value=Obj(send=AsyncMock())),
            patch("cogs.registration.apply_color", new_callable=AsyncMock) as color,
            patch("cogs.registration.color_log", new_callable=AsyncMock),
        ):
            await cog.resolve(ctx, row.id, True, expected=view.snapshot)
            assert color.await_args.args[-1] == "Turkuaz"
        assert target.edit.await_args.kwargs["nick"] == "∮ Efe 22"
        assert ctx.delete_original_response.await_count == 2
        assert not cog.reviews and view.is_finished()
        with pytest.raises(Denied):
            await view.save(ctx, view.snapshot, age=21)

    asyncio.run(run())
