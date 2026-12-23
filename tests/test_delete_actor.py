import asyncio
from types import SimpleNamespace as Obj

import discord
import pytest

from cogs.guard import message_lead
from services import delete_actor
from services.delete_actor import baseline, identify, mark_own


# Silme testleri için kısa beklemeli sunucu ve değiştirilebilir denetim listesi kurar.
# Çağıran: pytest, adını parametre olarak alan testler.
@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr("services.delete_match.WINDOW", 0.01)
    entries = []

    # Hazır denetim kayıtlarını Discord yanıtı gibi sırayla verir.
    # Çağıran: server.
    async def audit_logs(limit, action):
        assert action is discord.AuditLogAction.message_delete
        for entry in entries:
            yield entry

    me = Obj(guild_permissions=Obj(view_audit_log=True))
    return Obj(user=Obj(id=7)), Obj(id=1, me=me, audit_logs=audit_logs), entries


# Yetkilinin mesaj silme denetim kaydını üretir.
# Çağıran: test_grown_counter_names_moderator.run, test_gateway_match_consumes_first_count.run,
# test_concurrent_deletions.run, test_unknown_baseline_and_uncached_author.run.
def record(number, count=1, moderator=93, author=42, channel=30):
    return Obj(
        id=number,
        user_id=moderator,
        target=Obj(id=author),
        extra=Obj(count=count, channel=Obj(id=channel)),
    )


# Silme sayacı artınca yetkilinin bulunduğunu, eski kaydın yeniden kullanılmadığını sınar.
def test_grown_counter_names_moderator(server):
    bot, guild, entries = server

    # Aynı denetim kaydını artmış ve değişmemiş sayıyla dener.
    # Çağıran: test_grown_counter_names_moderator.
    # Kullandığı: record, services.delete_actor.baseline, services.delete_actor.identify.
    async def run():
        entries.append(record(500, count=1))
        await baseline(bot, guild)
        entries[0].extra.count = 2
        found = await identify(bot, guild, 30, 55, 42)
        assert (found.user_id, found.label, found.note) == (93, "🗑️ Silen yetkili", None)
        # Sayaç artmadıysa eski kayıt yeni silmeye bağlanmaz.
        found = await identify(bot, guild, 30, 56, 42)
        assert found.user_id == 42 and found.note == "Büyük olasılıkla kendisi"

    asyncio.run(run())


# Canlı gelen denetim kaydının tek silmeyle eşleştiğini doğrular.
def test_gateway_match_consumes_first_count(server):
    from services.delete_match import match

    bot, guild, entries = server

    # Silme ve denetim olayını aynı anda işler.
    # Çağıran: test_gateway_match_consumes_first_count.
    # Kullandığı: services.delete_actor.baseline, record, services.delete_actor.identify,
    # services.delete_match.match.
    async def run():
        await baseline(bot, guild)
        entries.append(record(500))
        found, _ = await asyncio.gather(
            identify(bot, guild, 30, 55, 42), match(bot, 1, 30, 42, audit=entries[0])
        )
        assert found.user_id == 93
        await asyncio.sleep(0.03)
        assert (await identify(bot, guild, 30, 56, 42)).note == "Büyük olasılıkla kendisi"
        entries[0].extra.count = 2
        assert (await identify(bot, guild, 30, 57, 42)).user_id == 93

    asyncio.run(run())


# Aynı anda silinen mesajlarda kesin olmayan yetkilinin yazılmadığını sınar.
def test_concurrent_deletions(server):
    bot, guild, entries = server

    # Eşit, eksik ve iki yetkiliye ait sayaçları dener.
    # Çağıran: test_concurrent_deletions.
    # Kullandığı: services.delete_actor.baseline, record, services.delete_actor.identify,
    # services.delete_actor.state_of.
    async def run():
        await baseline(bot, guild)
        entries.append(record(500, count=2))
        both = await asyncio.gather(*(identify(bot, guild, 30, mid, 42) for mid in (55, 56)))
        assert [r.user_id for r in both] == [93, 93]
        # İki silmeden yalnızca biri yetkiliye aitse hangisi olduğu söylenemez.
        entries[0].extra.count = 3
        both = await asyncio.gather(*(identify(bot, guild, 30, mid, 42) for mid in (57, 58)))
        assert [r.user_id for r in both] == [None, None]
        # İki yetkili aynı kişiden sildiyse tahmin yapılmaz.
        entries[0].extra.count = 4
        entries.append(record(501, moderator=94))
        assert (await identify(bot, guild, 30, 59, 42)).user_id is None
        assert not delete_actor.state_of(bot, 1).pending

    asyncio.run(run())


# Başlangıç sayısı veya yazar bilinmiyorsa yanlış isim verilmediğini sınar.
def test_unknown_baseline_and_uncached_author(server):
    bot, guild, entries = server

    # Eksik bilgili silmeleri sırayla eşleştirir.
    # Çağıran: test_unknown_baseline_and_uncached_author.
    # Kullandığı: record, services.delete_actor.identify.
    async def run():
        entries.append(record(500, count=4))
        # Başlangıç okuması yoksa eski sayaç kimseyi göstermez.
        assert (await identify(bot, guild, 30, 55, 42)).user_id is None
        entries[0].extra.count = 5
        found = await identify(bot, guild, 30, 56, None)
        assert (found.user_id, found.target.id) == (93, 42)
        found = await identify(bot, guild, 30, 57, None)
        assert found.user_id is None and found.note is None
        # Webhook mesajında yazar kendi mesajını silmiş sayılmaz.
        assert (await identify(bot, guild, 30, 58, None, 600)).user_id is None

    asyncio.run(run())


# Botun silmesini tanıdığını ve eksik denetim iznini açıkladığını sınar.
def test_own_deletion_and_missing_permission(server):
    bot, guild, _entries = server

    # Aynı kanalı bot silmesi ve izinsiz okuma için dener.
    # Çağıran: test_own_deletion_and_missing_permission.
    # Kullandığı: services.delete_actor.mark_own, services.delete_actor.identify.
    async def run():
        mark_own(bot, 55)
        found = await identify(bot, guild, 30, 55, 42)
        assert (found.user_id, found.label) == (7, "🗑️ Silen bot")
        guild.me.guild_permissions.view_audit_log = False
        found = await identify(bot, guild, 30, 56, 42)
        assert found.user_id is None and "izni yok" in found.note

    asyncio.run(run())


# Silen kişi bilgisinin kesinliğine göre log cümlesinin değiştiğini doğrular.
# Kullandığı: services.delete_actor.Result.
def test_card_text():
    # Verilen eşleşme sonucunun log metnini üretir.
    # Çağıran: test_card_text.
    # Kullandığı: cogs.guard.message_lead.
    def shown(result):
        return message_lead(1584992252151861272, 30, 42, deleter=result)

    own = delete_actor.Result(42, note="Büyük olasılıkla kendisi")
    assert "<#30> · Yazar <@42> · Büyük olasılıkla kendisi sildi\n" in shown(own)
    assert "Silen belirlenemedi\n" in shown(None)
    assert "Silen belirlenemedi (neden)" in shown(delete_actor.Result(note="neden"))
    assert "Silen yetkili <@5>" in shown(delete_actor.Result(5, label="🗑️ Silen yetkili"))
