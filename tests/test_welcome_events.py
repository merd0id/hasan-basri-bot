from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import pytest

from cogs.welcome import Welcome


@pytest.mark.asyncio
async def test_member_join_dispatches_to_welcome_flow():
    dispatch = AsyncMock()
    cog = Obj(bot=Obj(allowed={1}), welcome_member=dispatch)
    member = Obj(guild=Obj(id=1))

    await Welcome.on_member_join(cog, member)

    dispatch.assert_awaited_once_with(member)


@pytest.mark.asyncio
async def test_member_join_ignores_unmanaged_guild():
    dispatch = AsyncMock()
    cog = Obj(bot=Obj(allowed={1}), welcome_member=dispatch)
    member = Obj(guild=Obj(id=2))

    await Welcome.on_member_join(cog, member)

    dispatch.assert_not_awaited()
