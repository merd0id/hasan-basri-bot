from types import SimpleNamespace as Obj

import discord

from cogs.registration import ColorPicker, welcome
from core.audit_details import details
from services.member_colors import options


# Kanal logunda değişikliklerin göründüğünü, özel konu metninin sızmadığını sınar.
# Kullandığı: core.audit_details.details.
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


# İzin değişikliğinde hedef rolün ve izin adının yazıldığını doğrular.
# Kullandığı: core.audit_details.details.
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


# Renk seçeneklerinin Discord sınırına uyduğunu ve kayıt kartının doğru bilgileri istediğini sınar.
# Kullandığı: services.member_colors.options, cogs.registration.ColorPicker,
# cogs.registration.welcome.
def test_choices_and_registration():
    assert len(options()) == 24
    assert len(ColorPicker().children[0].options) == 25
    data = str(welcome(Obj(icon=None, name="Test"), Obj(rules=1)).to_dict())
    assert "Gerçek ad" not in data and "Opsiyonel" in data and "Zorunlu" in data


# Üye işlemlerinin doğru log türüne ve gerçek yetkiliyle gittiğini sınar.
# Kullandığı: cogs.safety.Safety.
def test_member_audit_cards():
    import asyncio
    from unittest.mock import AsyncMock, patch

    from cogs.safety import Safety

    guild = Obj(
        id=1,
        me=Obj(guild_permissions=Obj(view_audit_log=True)),
        owner_id=2,
        get_member=lambda uid: None,
    )
    bot = Obj(allowed={1}, user=Obj(id=9), store=Obj(get=lambda *args: 0, db=None))
    listener = Safety(bot)
    member = Obj(id=12, guild=guild)
    entry = Obj(guild=guild, user_id=2, target=member, reason="test", before=Obj(), after=Obj())

    # Farklı denetim kayıtlarını sırayla gönderip kartları ve tekrar engelini doğrular.
    # Çağıran: test_member_audit_cards.
    # Kullandığı: cogs.safety.Safety.on_audit_log_entry_create, cogs.safety.Safety.audit_received.
    async def run():
        with (
            patch("cogs.safety.audit_event", new_callable=AsyncMock) as send,
            patch("cogs.safety.log_cards.active", return_value=None),
            patch("cogs.safety.asyncio.sleep", new_callable=AsyncMock),
        ):
            for action, after, route in [
                ("unban", Obj(), "moderation"),
                ("member_update", Obj(timed_out_until=discord.utils.utcnow()), "moderation"),
                ("member_update", Obj(nick="Yeni"), "member"),
                ("member_role_update", Obj(roles=[Obj(id=42)]), "role"),
            ]:
                entry.action, entry.after = Obj(name=action), after
                await listener.on_audit_log_entry_create(entry)
                call = send.await_args
                assert (call.kwargs.get("kind") or call.args[3]) == route
                assert send.await_args.kwargs["actor_id"] == 2
                fields = dict(call.kwargs["fields"])
                assert "<@12>" in fields["👤 Üye" if route == "member" else "Hedef"]
            assert await listener.audit_received(member, "nick", (None, "Yeni"))
            assert not await listener.audit_received(member, "nick", (None, "Yeni"))
            assert await listener.audit_received(member, "roles", (frozenset(), frozenset({42})))

    asyncio.run(run())


# Discord gönderimi yavaşlatınca logun beklenip yeniden denendiğini sınar.
def test_rate_limit_retry():
    import asyncio
    from unittest.mock import AsyncMock, patch

    from core.audit import audit_event

    error = discord.HTTPException(
        Obj(status=429, headers={"Retry-After": "2"}, reason="limited"), ""
    )
    channel = Obj(id=2, send=AsyncMock(side_effect=[error, Obj(id=None)]))

    # İlk gönderimi sınıra takılan sahte kanalla iki denemeyi doğrular.
    # Çağıran: test_rate_limit_retry.
    # Kullandığı: core.audit.audit_event.
    async def run():
        with (
            patch("core.audit.destination", return_value=(channel, "")),
            patch("core.audit.asyncio.sleep", new_callable=AsyncMock) as sleep,
        ):
            await audit_event(Obj(allowed={1}), Obj(id=1), "Test")
            sleep.assert_awaited_once_with(2)
            assert channel.send.await_count == 2

    asyncio.run(run())
