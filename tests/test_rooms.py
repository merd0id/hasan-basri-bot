import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock

import pytest

from cogs.rooms import RoomControls, owned, reconcile, transfer_room
from database.store import Denied, Store


# Kişisel odanın sahibinin değiştiğini, boşalınca bir kez silindiğini sınar.
def test_room_lifecycle():
    # Odayı devreder, ses listesini boşaltır ve temizliği tekrarlar.
    # Çağıran: test_room_lifecycle.
    # Kullandığı: database.store.Store, database.store.Denied, cogs.rooms.transfer_room,
    # cogs.rooms.reconcile, cogs.rooms.owned ve 1 yer daha.
    async def run():
        s = Store(":memory:")
        s.setup(1, 9, 4)
        user = Mock(id=7, get_role=lambda role: role == 4, bot=False)
        room = Obj(
            id=11,
            guild=Obj(id=1, unavailable=False),
            members=[user],
            voice_states={7: True},
            delete=AsyncMock(),
            send=AsyncMock(),
            set_permissions=AsyncMock(),
            overwrites_for=lambda m: Obj(connect=True),
        )
        s.put(1, "room:11", 6)
        s.put(1, "locked_room:11", 1)
        s.put(1, "room:12", 7)
        with pytest.raises(Denied):
            await transfer_room(s, room, user)
        s.put(1, "room:12", None)
        await reconcile(s, room)
        assert owned(s, 1, 7) == [11]
        room.send.assert_awaited_once()
        assert RoomControls().is_persistent()
        room.members = []
        await reconcile(s, room)
        room.delete.assert_not_awaited()
        room.voice_states = {}
        await reconcile(s, room)
        await reconcile(s, room)
        room.delete.assert_awaited_once()
        assert not owned(s, 1, 7) and not s.get(1, "locked_room:11")
        s.db.close()

    asyncio.run(run())


# Oda modülü kapalıyken oda açılmadığını, açıkken üyeye tek oda verildiğini sınar.
def test_single_room_and_module_switch():
    from cogs.guard import Guard

    # Üyeyi oda oluşturma kanalına farklı ayarlarla sokar.
    # Çağıran: test_single_room_and_module_switch.
    # Kullandığı: database.store.Store, cogs.guard.Guard, cogs.guard.Guard.update_rooms.
    async def run():
        s = Store(":memory:")
        s.setup(1, 9, 4)
        s.put(1, "lobby", 22)
        lobby = Obj(id=22, category=None)
        user = Mock(
            id=6,
            bot=False,
            get_role=lambda r: r == 4,
            display_name="Deniz",
            voice=Obj(channel=lobby),
            move_to=AsyncMock(),
        )
        room = Obj(id=33, send=AsyncMock())
        user.guild = Obj(
            id=1,
            default_role=1,
            me=2,
            get_channel=lambda cid: room,
            create_voice_channel=AsyncMock(return_value=room),
        )
        guard = Guard(Obj(store=s))
        for enabled in [0, 1, 1]:
            s.put(1, "module:room", enabled)
            await guard.update_rooms(user, Obj(channel=None), user.voice)
            if not enabled:
                user.guild.create_voice_channel.assert_not_awaited()
        user.guild.create_voice_channel.assert_awaited_once()
        room.send.assert_awaited_once()
        assert user.move_to.await_count == 2
        s.db.close()

    asyncio.run(run())
