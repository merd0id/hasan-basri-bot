from types import SimpleNamespace as Obj

import discord

from cogs.registration import ColorPicker, welcome
from core.audit_details import details
from services.member_colors import options


def test_channel_edit():
    entry = Obj(
        target=Obj(id=7),
        before=Obj(name="önce", topic="özel metin", slowmode_delay=0),
        after=Obj(name="sonra", topic="yeni içerik", slowmode_delay=5),
        reason="bakım",
        id=123,
    )
    data = dict(details(entry, "channel_update"))
    assert "önce → sonra" in data["Değişiklikler"] and "5 sn" in data["Değişiklikler"]
    assert "özel metin" not in str(data)
    assert "<#7>" in data["Hedef"] and "123" in data["Denetim kaydı"]
    assert "<#7>" not in dict(details(entry, "channel_delete"))["Hedef"]


def test_overwrite():
    entry = Obj(
        target=Obj(id=14),
        extra=Obj(id=8, type=0),
        before=Obj(allow=discord.Permissions.none()),
        after=Obj(allow=discord.Permissions(manage_messages=True)),
    )
    data = dict(details(entry, "overwrite_update"))
    assert data["İzin hedefi"] == "<@&8>"
    assert "manage_messages" in data["Değişiklikler"]


def test_choices_and_registration():
    assert len(options()) == 24
    assert len(ColorPicker().children[0].options) == 25
    data = str(welcome(Obj(icon=None, name="Test"), Obj(rules=1)).to_dict())
    assert "Gerçek ad" not in data and "Opsiyonel" in data and "Zorunlu" in data
