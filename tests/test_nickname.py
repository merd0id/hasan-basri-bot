import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from cogs.nickname import NameForm, Nicknames, check, nickname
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
            id=2,
            nick="Eski",
            global_name="Ada",
            roles=[],
            get_role=Mock(return_value=True),
            edit=AsyncMock(),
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
        # Bekleme süresi yok. Eski sürümden kalan kayıt da engellememeli.
        store.put(1, "nickname_until:2", 99999999999)
        await NameForm(i, set()).on_submit(i)
        assert user.edit.await_count == 3

    asyncio.run(run())


@pytest.mark.parametrize("stored", [None, 7])
def test_existing_role(stored):
    store = Store(":memory:")
    store.put(1, "nickname_role", stored)
    role = SimpleNamespace(id=9, name="isim değiştirme")
    user = SimpleNamespace(id=2, roles=[role], get_role=Mock(return_value=None))
    i = SimpleNamespace(
        guild_id=1,
        guild=SimpleNamespace(owner_id=5),
        client=SimpleNamespace(store=store, allowed={1}),
        user=user,
    )
    check(i)
    role.name = "Üye"
    with pytest.raises(Denied, match="rolü gerekiyor"):
        check(i)


def test_setup_adopts_role(monkeypatch):
    async def run():
        store = Store(":memory:")
        role = SimpleNamespace(id=9, name="İsim Değiştirme", mention="<@&9>")
        guild = SimpleNamespace(
            id=1, roles=[role], get_role=Mock(return_value=None), create_role=AsyncMock()
        )
        monkeypatch.setattr("cogs.nickname.access", lambda *_: (guild, True, None))
        monkeypatch.setattr("cogs.nickname.reply", AsyncMock())
        i = SimpleNamespace(client=SimpleNamespace(store=store))
        await Nicknames.setup_role.callback(Nicknames(), i)
        assert store.get(1, "nickname_role") == "9"
        guild.create_role.assert_not_awaited()

    asyncio.run(run())
