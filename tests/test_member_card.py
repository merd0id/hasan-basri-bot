"""Kurucunun panelden ve komutla doldurduğu üye kartı, komut kanalının /yardım bağlantısı."""

import asyncio
import json
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, Mock, patch

import discord
import pytest

from cogs.member_card import CardForm, CardView, MemberCard, draw
from cogs.registration import RetryForm
from core import shortcuts
from core.panel_actor import PanelInteraction
from database.store import Denied
from services import member_facts, member_panel, member_record, staff_panel
from tests.test_manage import GUEST, MEMBER, OWNER, STAFF, bot, g  # noqa: F401
from tests.test_start_panel import i  # noqa: F401
from tests.test_ui import context  # noqa: F401

FULL = {
    "alias": "Ada Su",
    "age": 24,
    "gender": "Kadın",
    "birthday": "5.12.2002",
    "games": ["Rust", "CS2"],
    "color": None,
}


# Discord'a giden üye isteklerini ve logu yakalar.
# Çağıran: pytest, adını parametre olarak alan testler.
@pytest.fixture
def audit(bot, g):  # noqa: F811
    async def fetch(uid):
        return g.get_member(uid)

    g.fetch_member = fetch
    for member in g.members:
        member.edit = AsyncMock()
    event = AsyncMock()
    with patch("services.member_record.audit_event", event):
        yield event


# Panelin kart formunu kurucu adına gönderir.
def send(bot, g, uid=MEMBER, **changes):  # noqa: F811
    data = {"op": "card", "member": str(uid), **FULL, **changes}
    return asyncio.run(member_panel.act(bot, g, OWNER, data))


# Kartın doldurulup okunduğunu, logda yanıt bulunmadığını ve boş alanın sildiğini sınar.
def test_panel_saves_card(bot, g, audit):  # noqa: F811
    note = send(bot, g)
    store, ada = bot.store, g.get_member(MEMBER)
    assert ada.edit.await_args.kwargs["nick"] == "∮ Ada Su 24"
    assert store.get(1, f"birthday:{MEMBER}") == "12-05"
    sent = str((audit.await_args.args[2:], audit.await_args.kwargs))
    for secret in ("Kadın", "24", "05.12", "Rust"):
        assert secret not in sent and secret not in note
    ada.nick = "∮ Ada Su 24"
    record = asyncio.run(member_panel.card(bot, g, MEMBER))["record"]
    json.dumps(record)
    assert record["values"] == {
        "alias": "Ada Su",
        "age": 24,
        "gender": "Kadın",
        "birthday": "05.12",
        "games": ["CS2", "Rust"],
        "color": "Varsayılan",
    }
    # Değişmeyen form hiçbir şey yazmaz.
    audit.reset_mock()
    ada.edit.reset_mock()
    assert "aynı kaldı" in send(bot, g)
    audit.assert_not_awaited()
    ada.edit.assert_not_awaited()
    send(bot, g, alias="", age=None, gender="", birthday="", games=[])
    ada.edit.assert_not_awaited()
    saved = member_facts.read(store.db, 1, MEMBER)
    assert not any(saved[key] for key in ("age", "gender", "games"))
    assert store.get(1, f"birthday:{MEMBER}") is None
    # Silinen yaş takma addan geri gelmez.
    assert member_record.values(store, g, ada)["age"] is None


# Hatalı alanların hiçbir şey yazılmadan reddedildiğini sınar.
@pytest.mark.parametrize(
    "bad",
    [
        {"age": 0},
        {"age": True},
        {"age": "24"},
        {"gender": "x"},
        {"birthday": "31.02"},
        {"birthday": "yarın"},
        {"games": ["Satranç"]},
        {"games": "Rust"},
        {"color": "Yok"},
        {"alias": None},
        {"alias": "A" * 33},
        {"age": None},
    ],
)
def test_bad_values(bot, g, audit, bad):  # noqa: F811
    with pytest.raises(Denied):
        send(bot, g, **bad)
    assert member_facts.read(bot.store.db, 1, MEMBER) is None
    audit.assert_not_awaited()


# Takma ad veya renk verilemese de bilgilerin saklandığını ve nedenin yazıldığını sınar.
def test_partial_failure(bot, g, audit):  # noqa: F811
    error = discord.Forbidden(Obj(status=403, reason=""), "")
    g.get_member(MEMBER).edit.side_effect = error
    with patch("services.member_record.apply_color", AsyncMock(side_effect=Denied("Kilitli."))):
        note = send(bot, g, color="Kırmızı" if "Kırmızı" in member_record.PALETTE else first())
    assert "Takma ad uygulanamadı" in note and "Renk uygulanamadı. Kilitli." in note
    assert "İsim" not in note.split(".")[0]
    assert member_facts.read(bot.store.db, 1, MEMBER)["age"] == 24


def first():
    return next(iter(member_record.PALETTE))


# Kayıtsız üyenin aynı formla kaydedildiğini, kayıt reddedilirse kartın yazılmadığını sınar.
def test_guest_is_enrolled(bot, g, audit):  # noqa: F811
    guest = g.get_member(GUEST)
    done = AsyncMock()
    with patch("services.moderation.perform", done):
        assert send(bot, g, GUEST).startswith("Üye kaydedildi")
    done.assert_awaited_once()
    guest.edit.assert_awaited_once()

    bot.store.db.execute("DELETE FROM member_facts")
    bot.store.put(1, "registration", "1,2,3,4,8,3")
    cog = Obj(
        resolve=AsyncMock(side_effect=Denied("başvurusu bekliyor")),
        requests=Obj(latest=Mock(), archive=Mock(return_value=Obj(nickname="∮ Ada Su 24"))),
    )
    bot.get_cog = lambda name: cog
    with pytest.raises(Denied, match="bekliyor"):
        send(bot, g, GUEST)
    assert member_facts.read(bot.store.db, 1, GUEST) is None
    cog.resolve.side_effect = None
    guest.edit.reset_mock()
    send(bot, g, GUEST)
    sent = cog.resolve.await_args.kwargs
    assert (sent["manual"], sent["alias"], sent["age"]) == (GUEST, "Ada Su", 24)
    # Takma adı kayıt işlemi verdi, ikinci kez istenmez.
    guest.edit.assert_not_awaited()


# Kartın yetkiliye gitmediğini ve yetkilinin kaydedemediğini sınar.
def test_only_owner(bot, g, audit):  # noqa: F811
    send(bot, g)
    card = asyncio.run(staff_panel.member_card(bot, g, STAFF, "admin", MEMBER))
    assert "record" not in card and "Kadın" not in json.dumps(card)
    with pytest.raises(Denied):
        asyncio.run(
            staff_panel.member_act(
                bot, g, STAFF, "admin", {"op": "card", "member": str(MEMBER), **FULL}
            )
        )
    with pytest.raises(Denied):
        asyncio.run(
            member_record.apply(PanelInteraction(bot, g, STAFF), g.get_member(MEMBER), FULL)
        )
    with pytest.raises(Denied):
        asyncio.run(staff_panel.members(bot, g, STAFF, "admin", {"filter": "nocard"}))
    found = asyncio.run(member_panel.search(bot, g, {"filter": "nocard"}))["rows"]
    assert {r["name"] for r in found} == {"Kurucu", "Deniz", "Misafir"}


# Discord etkileşimi gibi yanıt toplayan sahte nesnedir.
def interaction(bot, g, uid=OWNER):  # noqa: F811
    return Obj(
        client=bot,
        guild=g,
        guild_id=1,
        user=g.get_member(uid),
        extras={},
        command=None,
        message=None,
        type=None,
        response=AsyncMock(is_done=Mock(return_value=False)),
        followup=AsyncMock(),
        edit_original_response=AsyncMock(),
        delete_original_response=AsyncMock(),
    )


# /üyekartı akışını baştan sona, hatalı form ve yetkisiz kişiyle birlikte sınar.
def test_command(bot, g, audit):  # noqa: F811
    async def run():
        cog, ada = MemberCard(), g.get_member(MEMBER)
        with pytest.raises(Denied):
            await cog.card.callback(cog, interaction(bot, g, STAFF), ada)
        i = interaction(bot, g)  # noqa: F811
        await cog.card.callback(cog, i, ada)
        view = i.response.send_message.await_args.kwargs["view"]
        assert isinstance(view, CardView) and len(view.color.options) <= 25
        await view.edit.callback(i)
        form = i.response.send_modal.await_args.args[0]
        assert isinstance(form, CardForm) and len(form.children) == 5
        json.dumps(form.to_dict())

        form.alias._value, form.age._value, form.birthday._value = "Ada", "yirmi", "25.12"
        form.gender._values, form.games._values = ["Kadın"], ["Rust"]
        await CardForm.on_submit(form, i)
        retry = i.response.send_message.await_args.kwargs["view"]
        assert isinstance(retry, RetryForm)
        again = retry.build(i, retry)
        assert again.alias.default == "Ada" and again.gender.options[0].default
        assert member_facts.read(bot.store.db, 1, MEMBER) is None

        form.age._value = "24"
        await CardForm.on_submit(form, i)
        shown = i.edit_original_response.await_args.kwargs
        assert "Karta yazılan" in shown["content"] and "Kadın" in str(shown["embed"].to_dict())
        # Kayıtsız üyede renk menüsü çıkmaz, kart kaydın da yapılacağını söyler.
        guest = g.get_member(GUEST)
        assert len(CardView(i, guest).children) == 1
        assert "Kayıtsız" in draw(i, guest).description

    asyncio.run(run())


# Komut kanalının metin komutlarına bir kez eklendiğini ve kurucunun sonraki seçiminin
# korunduğunu sınar.
def test_command_room_is_linked_once(i):  # noqa: F811
    store = i.client.store
    fake = Obj(store=store, intents=Obj(message_content=False))
    shortcuts.link_room(fake, 1)
    store.put(1, "progress_commands", 40)
    shortcuts.link_room(fake, 1)
    assert not shortcuts.settings(store, 1)["enabled"]
    fake.intents.message_content = True
    shortcuts.link_room(fake, 1)
    cfg = shortcuts.settings(store, 1)
    assert cfg["enabled"] and cfg["channels"] == ["40"]
    assert (cfg["prefix"], cfg["alt"]) == ("!.", ".")
    assert shortcuts.parse(".seviye", cfg)[0] == shortcuts.parse("!.seviye", cfg)[0] == "seviye"
    store.put(1, shortcuts.KEY, json.dumps(cfg | {"enabled": False, "channels": []}))
    shortcuts.link_room(fake, 1)
    assert shortcuts.settings(store, 1)["channels"] == []
    # Yeni komut kanalı var olan ön ekleri ve kapalı durumu değiştirmez.
    store.put(1, shortcuts.KEY, json.dumps(cfg | {"enabled": False, "prefix": "?"}))
    store.put(1, "progress_commands", 41)
    shortcuts.link_room(fake, 1)
    cfg = shortcuts.settings(store, 1)
    assert cfg["channels"] == ["40", "41"] and cfg["prefix"] == "?" and not cfg["enabled"]


# /yardım ekranlarının komut kanalını ve ön ekleri gösterdiğini, görmeyene göstermediğini sınar.
def test_help_names_the_room(i):  # noqa: F811
    from core.help_panel import HelpView
    from core.start_panel import StartView

    perms = discord.Permissions(view_channel=True, use_application_commands=True)
    room = Obj(id=40, mention="<#40>", permissions_for=lambda _: perms)
    i.guild.get_channel = {40: room}.get
    store = i.client.store
    assert "Komut kanalı" not in StartView(i).card().description
    store.put(1, "progress_commands", 40)
    assert "<#40>" in StartView(i).card().description
    shortcuts.link_room(Obj(store=store, intents=Obj(message_content=True)), 1)
    for card in (StartView(i).card(), HelpView(i).card(i)):
        assert "<#40>" in card.description
        assert "`!.yardım` veya `.yardım`" in card.description
    perms.view_channel = False
    assert "<#40>" not in StartView(i).card().description
