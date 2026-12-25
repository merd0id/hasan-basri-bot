import asyncio
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from cogs.admin import Admin
from cogs.cleanup import Cleanup
from database.store import Denied
from services.message_match import MessageMatch, excerpt
from tests.test_cleanup import context, history  # noqa: F401


# Eşleştirmenin okuduğu alanlarla bir mesaj üretir, varsa verilen mesajı günceller.
# Çağıran: test_kinds, test_text, test_forwarded, chat.
def fill(content="", *, uid=5, message=None, **extra):
    message = message or Obj()
    data = {
        "content": content,
        "author": Obj(id=uid, bot=False),
        "webhook_id": None,
        "attachments": [],
        "raw_mentions": [],
        "raw_role_mentions": [],
        "mention_everyone": False,
        "message_snapshots": [],
    }
    vars(message).update(data | extra)
    return message


# Kanal geçmişini (yazar, metin) satırlarından kurar.
# Kullandığı: tests.test_cleanup.history, fill.
def chat(i, rows, age=1):
    messages = history(i, [age] * len(rows))
    for message, (uid, content) in zip(messages, rows, strict=True):
        fill(content, uid=uid, message=message)
    return messages


# Her türün yalnızca kendi mesajlarını seçtiğini, bağlantıya benzeyen metni almadığını sınar.
@pytest.mark.parametrize(
    "kind,message,expected",
    [
        ("link", fill("bak https://a.test/x"), True),
        ("link", fill("www.a.test"), True),
        ("link", fill("discord.gg/abc"), True),
        ("link", fill("tamam.olur"), False),
        ("invite", fill("https://discord.com/invite/abc"), True),
        ("invite", fill("https://a.test"), False),
        ("file", fill(attachments=[Obj(filename="a.png")]), True),
        ("file", fill("a.png"), False),
        ("bot", fill(author=Obj(id=8, bot=True)), True),
        ("bot", fill(webhook_id=4), True),
        ("bot", fill("bot"), False),
        ("mention", fill("<@7>", raw_mentions=[7]), True),
        ("mention", fill("@everyone", mention_everyone=True), True),
        ("mention", fill("yanıt", mentions=[Obj(id=7)]), False),
    ],
)
def test_kinds(kind, message, expected):
    assert MessageMatch(kind=kind).matches(message) is expected


# Büyük harfin eşleştiğini, "ı" ile "i" farkının ise korunduğunu sınar.
@pytest.mark.parametrize(
    "text,content,expected",
    [
        ("ışık", "IŞIK açık", True),
        ("istanbul", "İSTANBUL", True),
        ("link", "LINK burada", True),
        ("iyi   günler", "iyi günler", True),
        ("sık", "sik", False),
        ("sinir", "sınır", False),
        ("merhaba", "selam", False),
    ],
)
def test_text(text, content, expected):
    assert MessageMatch(text=text).matches(fill(content)) is expected


# İletilen mesajın bağlantısının ve metninin de bulunduğunu doğrular.
def test_forwarded():
    message = fill(message_snapshots=[Obj(content="https://a.test", attachments=[])])
    assert MessageMatch(kind="link", text="a.test").matches(message)
    assert "a.test" in excerpt(message)


# Mesaj içeriği okunamıyorsa sonuç vermeyecek filtrelerin reddedildiğini sınar.
def test_invalid_filters():
    for options in ({"kind": "link"}, {"text": "deneme"}):
        with pytest.raises(Denied, match="mesaj içeriği"):
            MessageMatch(**options, content=False)
    assert MessageMatch(Obj(id=5), "bot", content=False)
    for options in ({"kind": "yok"}, {"text": "  a "}):
        with pytest.raises(Denied):
            MessageMatch(**options)
    assert not MessageMatch()


# Adedin eşleşen mesajları saydığını ve başkasının mesajına dokunulmadığını sınar.
def test_count_uses_matches(context):  # noqa: F811
    _, i = context
    messages = chat(i, [(5 + n % 2, f"mesaj {n}") for n in range(12)])
    messages[0].pinned = True
    job = Cleanup(i, "3", MessageMatch(Obj(id=5)))
    cards = []

    # Onay ekranını saklayıp silmeyi onaylar.
    async def ask(phase, title):
        job.phase = phase
        cards.append(job.card(title))
        return True

    job.ask = ask
    asyncio.run(job.run())
    deleted = [m.id for m in i.channel.delete_messages.await_args.args[0]]
    assert deleted == [messages[n].id for n in (2, 4, 6)]
    assert (job.scanned, job.count, job.skipped, job.deleted) == (7, 3, 1, 3)
    fields = {f.name: f.value for f in cards[0].fields}
    assert fields["Filtre"] == "<@5>" and fields["Eşleşen"] == "**3**"
    assert "mesaj 2" in fields["Örnek mesajlar"] and "mesaj 1" not in fields["Örnek mesajlar"]
    assert "%100" in str(job.card("Bitti").to_dict()) and not job.samples


# Eski mesajlarda da yalnızca bütün koşullara uyanların silindiğini sınar.
def test_filters_combine_on_old_messages(context):  # noqa: F811
    _, i = context
    messages = chat(i, [(5, "https://a.test"), (5, "selam"), (6, "https://a.test")], age=20)
    job = Cleanup(i, "all", MessageMatch(Obj(id=5), "link"))
    job.ask = AsyncMock(return_value=True)
    asyncio.run(job.run())
    assert [m.delete.await_count for m in messages] == [1, 0, 0]


# Eşleşme yoksa onay istenmeden bittiğini doğrular.
def test_no_match(context):  # noqa: F811
    _, i = context
    chat(i, [(6, "selam")])
    job = Cleanup(i, "all", MessageMatch(Obj(id=5)))
    job.ask = AsyncMock()
    asyncio.run(job.run())
    job.ask.assert_not_called()
    assert job.title == "Eşleşen mesaj yok"
    i.channel.delete_messages.assert_not_called()


# Kapsamsız filtrenin menü açtığını, menünün filtreyi temizliğe taşıdığını ve ortak seçenek
# yazılarını değiştirmediğini sınar.
def test_menu_keeps_filter(context, monkeypatch):  # noqa: F811
    admin, i = context
    i.client.intents = discord.Intents.all()
    i.delete_original_response = AsyncMock()

    # Filtreli menüyü açıp tüm geçmişi seçer, sonra filtresiz menüyü açar.
    async def check():
        await Admin.purge.callback(admin, i, member=Obj(id=5), kind="link")
        sent = i.response.send_message.await_args.kwargs
        assert "<@5>  ·  Bağlantı" in str(sent["embed"].to_dict())
        view = sent["view"]
        assert view.pick.options[-1].label == "Eşleşenlerin tümü"
        i.channel.delete_messages.assert_not_called()
        start = AsyncMock()
        monkeypatch.setattr(admin, "start_cleanup", start)
        view.pick._values = ["all"]
        await view.pick.callback(i)
        assert start.await_args.args[1] == "all"
        assert str(start.await_args.kwargs["match"]) == "<@5>  ·  Bağlantı"
        await Admin.purge.callback(admin, i)
        plain = i.response.send_message.await_args.kwargs["view"]
        assert plain.pick.options[-1].label == "Tümünü temizle"

    asyncio.run(check())
