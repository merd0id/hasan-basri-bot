import asyncio
from datetime import timedelta
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

import discord
import pytest

from cogs.safety import Safety, attribution
from core.audit import audit_event
from core.theme import RED
from database.store import Store
from services.member_log import exit_reason, member_report, nick_report


# Birden çok davet sayısı değişince davet edenin tahmin edilmediğini doğrular.
# Kullandığı: cogs.safety.attribution.
def test_ambiguous_invites():
    old = {"a": (0, 42), "b": (0, 43)}
    assert attribution(old, {"a": (1, 42), "b": (1, 43)}) is None
    assert attribution(old, {"a": (2, 42), "b": (0, 43)}) is None
    assert attribution(old, {"a": (1, 42)}) is None


# Üyenin giriş ve çıkış kartında davet, kayıt ve süre bilgisinin korunduğunu sınar.
# Kullandığı: database.store.Store, cogs.safety.Safety.
def test_membership_cycle(monkeypatch):
    store = Store(":memory:")
    store.setup(1, 2, 3)
    store.put(1, "track", 1)
    code = "privatecode"
    g = Obj(
        id=1,
        owner_id=99,
        member_count=25,
        get_role=lambda _: 3,
        invites=AsyncMock(return_value=[Obj(code=code, uses=2, inviter=Obj(id=42))]),
    )
    now = discord.utils.utcnow()
    user = Obj(
        name="tester",
        display_name="Tester",
        id=7,
        bot=False,
        created_at=now - timedelta(days=9),
        display_avatar=Obj(url="https://example.org/test"),
    )
    member = Obj(**vars(user), guild=g, roles=[], joined_at=now - timedelta(hours=1))
    cog = Safety(Obj(store=store, allowed={1}, get_guild=lambda _: g))
    cog.cache[1] = {code: (1, 42)}
    send = AsyncMock()
    monkeypatch.setattr("cogs.safety.audit_event", send)

    # Aynı üyeyi sunucuya sokar, çıkarır ve takip kapalıyken yeniden sokar.
    # Çağıran: test_membership_cycle.
    async def run():
        await cog.on_member_join(member)
        first = send.await_args_list[0].kwargs
        assert "Kayıtsız" in dict(first["fields"])["🏷️ Kayıt durumu"]
        assert code not in str(send.await_args_list)
        store.db.execute(
            "INSERT INTO cases VALUES(NULL,1,888,7,'approve','',unixepoch(),'completed')"
        )
        await cog.on_raw_member_remove(Obj(guild_id=1, user=user))
        last = dict(send.await_args.kwargs["fields"])
        assert "<@42>" in last["🤝 Olası davet eden"]
        assert "<@888>" in last["🛡️ Kaydeden"]
        assert "1 sa" in last["⏳ Üyelik süresi"]
        assert not store.db.execute("SELECT * FROM member_origins").fetchall()
        store.put(1, "track", 0)
        member.roles = [Obj(id=3, mention="<@&3>")]
        await cog.on_member_join(member)
        fields = dict(send.await_args.kwargs["fields"])
        assert "Üye" in fields["🏷️ Kayıt durumu"]
        assert "kapalı" in fields["🔗 Katılım kaynağı"]
        g.invites.assert_awaited_once()

    asyncio.run(run())
    store.db.close()


# Hazır denetim kaydı veya hata döndüren sahte sunucu kurar.
# Çağıran: test_exit_reason_from_audit_log,
# test_exit_reason_prefers_bot_case_and_reports_missing_access.
def guild_with_audit(entries, allowed=True, error=None):
    # İstenen işlem türünün kayıtlarını verir ya da ayarlanan hatayı üretir.
    # Çağıran: guild_with_audit.
    # Kullandığı: entry.
    async def audit_logs(limit, action):
        if error:
            raise error
        for entry in entries.get(action.name, []):
            yield entry

    return Obj(
        id=1,
        me=Obj(guild_permissions=Obj(view_audit_log=allowed)),
        audit_logs=audit_logs,
    )


# Üye, yetkili, neden ve yaş bilgisiyle denetim kaydı üretir.
# Çağıran: guild_with_audit.audit_logs, modül düzeyi.
def entry(target, actor, reason, age=5):
    return Obj(
        target=Obj(id=target),
        user_id=actor,
        reason=reason,
        created_at=discord.utils.utcnow() - timedelta(seconds=age),
    )


# Çıkış nedeninin yalnızca aynı üyeye ait yeni denetim kaydından alındığını sınar.
# Kullandığı: database.store.Store, services.member_log.exit_reason, guild_with_audit.
@pytest.mark.parametrize(
    "entries,expected",
    [
        ({"ban": [entry(7, 50, "Hile")]}, ["Yasaklandı", "<@50>", "Sebep: Hile"]),
        ({"kick": [entry(7, 51, None)]}, ["Atıldı", "<@51>", "Sebep belirtilmedi"]),
        # Başka üyenin kaydı ve süresi geçmiş kayıt bu ayrılmaya bağlanmaz.
        ({"kick": [entry(8, 51, "x"), entry(7, 51, "eski", age=600)]}, ["Kendi ayrıldı"]),
        ({}, ["Kendi ayrıldı"]),
    ],
)
def test_exit_reason_from_audit_log(entries, expected):
    store = Store(":memory:")
    bot = Obj(store=store)
    text = asyncio.run(exit_reason(bot, guild_with_audit(entries), 7, attempts=2, delay=0))
    assert all(part in text for part in expected), text
    store.db.close()


# Botun ceza kaydının öncelikli olduğunu ve okuma hatalarının açıklandığını doğrular.
# Kullandığı: database.store.Store, guild_with_audit, services.member_log.exit_reason,
# database.store.Store.reserve.
def test_exit_reason_prefers_bot_case_and_reports_missing_access():
    store = Store(":memory:")
    bot = Obj(store=store)
    guild = guild_with_audit({}, allowed=False)
    assert "izni yok" in asyncio.run(exit_reason(bot, guild, 7))
    failure = discord.Forbidden(Obj(status=403, reason="Forbidden"), "")
    assert "okunamadı" in asyncio.run(
        exit_reason(bot, guild_with_audit({}, error=failure), 7, attempts=1)
    )
    store.reserve(1, 60, 7, "ban", "Reklam")
    text = asyncio.run(exit_reason(bot, guild, 7))
    assert "Yasaklandı" in text and "<@60>" in text and "Reklam" in text
    store.db.close()


# Üye raporunu gerçek log kartına çevirip aramaya yazılan başlığı da döndürür.
# Çağıran: test_member_card_layout, test_nick_card.
# Kullandığı: database.store.Store, core.audit.audit_event.
def render(monkeypatch, report):
    """Raporu gerçek kart üreticisinden geçir."""
    store = Store(":memory:")
    send = AsyncMock(return_value=Obj(id=500))
    channel = Obj(id=70, send=send, permissions_for=lambda _: discord.Permissions.all())
    monkeypatch.setattr("core.audit.destination", lambda *_: (channel, "ok"))
    guild = Obj(id=1, name="Ottoman", icon=None, me=Obj(), get_member=lambda _: None)
    bot = Obj(store=store, allowed={1})
    asyncio.run(audit_event(bot, guild, kind="member", **report))
    row = store.db.execute("SELECT title,subject FROM log_detail").fetchone()
    store.db.close()
    return send.await_args.kwargs["embed"], row


# Giriş ve çıkış kartlarının alanlarını, rengini ve arama kaydını sınar.
# Kullandığı: database.store.Store, services.member_log.member_report, render.
@pytest.mark.parametrize("leaving", [False, True])
def test_member_card_layout(monkeypatch, leaving):
    store = Store(":memory:")
    now = discord.utils.utcnow()
    stamp = int(now.timestamp())
    user = Obj(
        id=123456789012345678,
        name="tester",
        display_name="Tester",
        bot=False,
        roles=[],
        created_at=now - timedelta(days=1 if not leaving else 900),
        display_avatar=Obj(url="https://example.org/a.png"),
    )
    guild = Obj(id=1, owner_id=99, member_count=25, get_role=lambda _: None)
    why = "Yasaklandı · Yetkili <@5>\nSebep: Hile"
    report = member_report(
        store, guild, user, stamp - 7200, stamp, "Davet", 42, leaving, why if leaving else None
    )
    card, row = render(monkeypatch, report)
    title = "Sunucudan ayrıldı" if leaving else "Sunucuya katıldı"
    assert card.author.name == f"Tester · {title}" and card.author.icon_url
    assert card.title is None and not card.thumbnail.url
    # Kimlik alanda tekrarlanmaz, kopyalanmak üzere alt satırda durur.
    assert card.footer.text == f"Üye {user.id}" and card.fields[0].value == f"<@{user.id}>"
    # Günlük özet bu başlıkları sayar.
    assert row == (title, user.id)
    fields = {f.name: f for f in card.fields}
    assert ("Yeni hesap" in card.description) is (not leaving)
    assert not fields["🔗 Katılım kaynağı"].inline and "🎭 Roller" not in fields
    if leaving:
        assert [f.inline for f in card.fields[:6]] == [True] * 6
        assert not fields["🚪 Çıkış nedeni"].inline and card.color.value == RED
    else:
        assert [f.inline for f in card.fields[:3]] == [True] * 3
        assert "🛡️ Kaydeden" not in fields
    store.db.close()


# Takma ad kartının eski ad, yeni ad ve değiştiren kişiyi gösterdiğini doğrular.
# Kullandığı: render, services.member_log.nick_report.
def test_nick_card(monkeypatch):
    user = Obj(id=7, name="tester", display_name="Yeni", display_avatar=Obj(url="https://e.org/a"))
    card, _ = render(monkeypatch, nick_report(user, None, "Yeni", 7))
    assert [f.value for f in card.fields[1:]] == ["tester", "Yeni", "Kendisi"]
    assert "adını değiştirdi" in card.description
    card, _ = render(monkeypatch, nick_report(user, "Eski", None, 9, "Uygunsuz ad"))
    assert "<@9>" in card.fields[3].value and "Uygunsuz ad" in card.fields[4].value
    assert "kaldırıldı" in card.description
