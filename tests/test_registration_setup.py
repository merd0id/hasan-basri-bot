"""Discord'a bağlanmadan kurucu akışını ve kanal izolasyonunu doğrula."""

import asyncio
from collections import defaultdict
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from cogs.controls import Controls
from cogs.registration_setup import (
    SetupWizard,
    assign_guest,
    check_guest,
    discover,
    find,
    permissions,
)
from database.store import Denied, Store


# Kurulumun gerçek Discord rolü saydığı, izinleri değiştirilebilen sahte roldür.
# Kullanan: interaction, interaction.create_role, test_private_and_owner,
# test_existing_registration_roles.
class Role:
    __class__ = discord.Role
    managed = False
    mentionable = False
    tags = None

    # Rolün kimliğini, adını ve boş izinlerini ayarlar.
    def __init__(self, id, name):
        self.id = id
        self.name = name
        self.permissions = discord.Permissions.none()
        self.mention = f"<@&{id}>"

    # Kimliği bir olan rolü herkes rolü sayar.
    def is_default(self):
        return self.id == 1

    # Rol sırasını kimlik sayısıyla karşılaştırır.
    def __gt__(self, other):
        return self.id > other.id


# Rol ve kanal oluşturabilen boş sunucuda kurucu etkileşimi hazırlar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store, Role.
@pytest.fixture
def interaction():
    store = Store(":memory:")
    g = Obj(id=1, owner_id=42, roles=[], channels=[], text_channels=[], categories=[])
    g.default_role = Role(1, "@everyone")
    g.roles.append(g.default_role)
    g.me = Mock(id=99, top_role=Role(100, "DEV"), guild_permissions=discord.Permissions.all())
    g.get_role = lambda rid: next((r for r in g.roles if r.id == rid), None)
    g.get_channel = lambda cid: next((ch for ch in g.channels if ch.id == cid), None)

    # Discord'da rol açmayı sunucunun bellekteki listesiyle taklit eder.
    # Çağıran: interaction.
    # Kullandığı: Role.
    async def create_role(name, **kwargs):
        role = Role(50 - len(g.roles), name)
        g.roles.append(role)
        return role

    # İzinleri okunabilen sahte kanalı sunucu listesine ekler.
    # Çağıran: interaction.
    async def create_channel(name, overwrites, **kwargs):
        ch = Mock(spec=discord.TextChannel, id=100 + len(g.channels), mention="#" + name)
        ch.name = name
        ch.overwrites = overwrites
        ch.overwrites_for = lambda r: ch.overwrites.get(r, discord.PermissionOverwrite())
        ch.permissions_for = lambda r: ch.overwrites_for(r).pair()[0]
        g.channels.append(ch)
        g.text_channels.append(ch)
        return ch

    g.create_role = AsyncMock(side_effect=create_role)
    g.create_text_channel = AsyncMock(side_effect=create_channel)
    g.create_category = AsyncMock()
    cog = Obj(registry=Obj(locks=defaultdict(asyncio.Lock)))
    bot = Obj(store=store, allowed={1}, intents=Obj(members=True), get_cog=lambda _: cog)
    yield Obj(
        guild=g,
        guild_id=1,
        client=bot,
        user=Obj(id=42),
        response=AsyncMock(),
        edit_original_response=AsyncMock(),
    )
    store.db.close()


# Kayıt kurulumunun gizli kanalları doğru açtığını ve ikinci kez çalışınca yenisini açmadığını
# sınar.
def test_wizard(interaction, monkeypatch):
    i = interaction
    g = i.guild
    monkeypatch.setattr("cogs.registration_setup.audit_event", AsyncMock())

    # Sihirbazı onaylar, yeni üyeye rol verir ve kurulumu tekrarlar.
    # Çağıran: test_wizard.
    # Kullandığı: cogs.controls.Controls.setup_registration, cogs.controls.Controls,
    # cogs.registration_setup.discover, cogs.registration_setup.assign_guest,
    # cogs.registration_setup.SetupWizard.
    async def run():
        await Controls.setup_registration.callback(Controls(), i)
        wizard = i.response.send_message.await_args.kwargs["view"]
        assert wizard.auto and not wizard.run.disabled
        g.create_role.assert_not_called()
        await wizard.run.callback(i)
        roles, channels, _ = discover(i.client, g)
        assert roles[-1].name == "Kayıtsız"
        for ch in channels[1:3]:
            assert not ch.permissions_for(g.default_role).view_channel
            assert not ch.permissions_for(roles[-1]).view_channel
            assert ch.permissions_for(roles[1]).view_channel
        assert channels[0].permissions_for(roles[-1]).view_channel
        assert not channels[0].permissions_for(roles[2]).view_channel
        user = Obj(guild=g, id=21, bot=False, get_role=lambda _: None, add_roles=AsyncMock())
        await assign_guest(i.client, user)
        assert user.add_roles.await_args.args[0] == roles[-1]
        wizard = SetupWizard(i)
        await wizard.toggle.callback(i)
        await wizard.run.callback(i)
        await assign_guest(i.client, user)
        user.add_roles.assert_awaited_once()
        assert g.create_role.await_count == g.create_text_channel.await_count == 4
        for ch in channels:
            ch.edit.assert_not_called()

    asyncio.run(run())


# Kurulumun yalnızca kurucuya açıldığını, herkese açık kanalı ve belirsiz adı reddettiğini sınar.
# Kullandığı: database.store.Denied, cogs.controls.Controls.setup_registration,
# cogs.controls.Controls, Role, cogs.registration_setup.permissions ve 1 yer daha.
def test_private_and_owner(interaction):
    i = interaction
    i.user.id = 2
    with pytest.raises(Denied):
        asyncio.run(Controls.setup_registration.callback(Controls(), i))
    i.guild.create_role.assert_not_called()
    ch = Obj(
        overwrites={Role(8, "Başka"): discord.PermissionOverwrite(view_channel=True)},
        mention="#özel",
    )
    with pytest.raises(Denied):
        permissions(i.guild, [None] * 4, 1, ch)
    with pytest.raises(Denied):
        find([Obj(name="📝kayıt-talep"), Obj(name="kayıt-talep")], "kayıt-talep")


# Zararsız izinli hazır rollerin kabul, rol yönetebilenin reddedildiğini doğrular.
# Kullandığı: Role, cogs.registration_setup.check_roles, cogs.registration_setup.permissions,
# database.store.Denied.
def test_existing_registration_roles(interaction):
    from cogs.registration_setup import check_roles

    g = interaction.guild
    roles = [Role(n, str(n)) for n in (8, 7, 6, 5)]
    for role in (roles[0], roles[2]):
        role.permissions.update(view_guild_insights=True, use_embedded_activities=True)
    check_roles(g, roles)
    admin = Role(9, "Yönetici")
    admin.permissions.view_audit_log = True
    ch = Obj(overwrites={admin: discord.PermissionOverwrite(view_channel=True)})
    assert permissions(g, roles, 1, ch)[admin].view_channel
    roles[2].permissions.manage_roles = True
    with pytest.raises(Denied):
        check_roles(g, roles)


# Kayıtsız rolünün, @everyone rolünde zaten bulunan izinlerle kabul edildiğini, fazladan izin
# açtığında ise sorunlu kanalın hata metninde yazdığını sınar.
def test_guest_check_names_channel(interaction):
    g = interaction.guild
    guest = Role(10, "Kayıtsız")
    seen = discord.PermissionOverwrite(view_channel=True, read_message_history=True)

    # Karşılama kanalını açar, sonra gizli kanalda ve rolün kendisinde izin bırakır.
    # Çağıran: test_guest_check_names_channel.
    # Kullandığı: cogs.registration_setup.check_guest.
    async def run():
        welcome = await g.create_text_channel(
            "karşılama", overwrites={g.default_role: seen, guest: seen}
        )
        check_guest(g, guest, set())
        welcome.overwrites[guest] = discord.PermissionOverwrite(
            view_channel=True, send_messages=True
        )
        with pytest.raises(Denied, match="karşılama kanalı · Mesaj gönder$"):
            check_guest(g, guest, set())
        check_guest(g, guest, {welcome.id})
        await g.create_text_channel("yönetim", overwrites={guest: seen})
        with pytest.raises(Denied, match="yönetim kanalı · Kanalları görüntüle"):
            check_guest(g, guest, {welcome.id})
        guest.permissions = discord.Permissions(connect=True)
        with pytest.raises(Denied, match="Rolün kendisi · Sese bağlan"):
            check_guest(g, guest, {ch.id for ch in g.channels})

    asyncio.run(run())
