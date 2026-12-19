import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

from cogs.rooms import RoomControls, owned, reconcile, transfer_room
from database.store import Denied, Store


def test_room_lifecycle():
    async def run():
        s = Store(":memory:")
        s.setup(1, 9, 4)
        user = Obj(id=7, get_role=lambda role: role == 4, bot=False)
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
