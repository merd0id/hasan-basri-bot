import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from cogs.nickname import NameForm, nickname
from database.store import Denied, Store


@pytest.mark.parametrize(
    "name", ["a.m.k", "OÇ", "discord . gg/test", "www.example.org", "a\u200bb", "x" * 32]
)
def test_filter(name):
    with pytest.raises(Denied):
        nickname(SimpleNamespace(nick="★ Eski"), name, None)


def test_prefix():
    user = SimpleNamespace(nick="★ Eski", global_name="Ada")
    assert nickname(user, "★ Ece", None) == "★ Ece"
    assert nickname(user, "", "★") == "★ Ada"
    user.nick = None
    assert nickname(user, "", None) is None


def test_form():
    async def run():
        store = Store(":memory:")
        store.put(1, "nickname_role", 7)
        user = SimpleNamespace(
            id=2, nick="Eski", global_name="Ada", get_role=Mock(return_value=True), edit=AsyncMock()
        )
        i = SimpleNamespace(
            guild_id=1,
            guild=SimpleNamespace(owner_id=5),
            client=SimpleNamespace(store=store, allowed={1}),
            user=user,
            response=AsyncMock(),
            followup=AsyncMock(),
        )
        busy = set()
        form = NameForm(i, busy)
        user.get_role.return_value = None
        with pytest.raises(Denied):
            await form.on_submit(i)
        user.get_role.return_value = True
        busy.add((1, 2))
        with pytest.raises(Denied):
            await form.on_submit(i)
        busy.clear()
        user.edit.assert_not_awaited()
        user.edit.side_effect = RuntimeError
        with pytest.raises(RuntimeError):
            await form.on_submit(i)
        user.edit.side_effect = None
        await form.on_submit(i)
        assert user.edit.await_args.kwargs["nick"] is None
        with pytest.raises(Denied, match="Tekrar"):
            await NameForm(i, set()).on_submit(i)

    asyncio.run(run())
