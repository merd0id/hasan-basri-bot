import asyncio
from datetime import datetime, timedelta
from types import SimpleNamespace as Obj
from unittest.mock import Mock

import discord
import pytest

from cogs.guard import Guard
from core import log_cards, log_center
from core.audit import audit_event
from core.theme import GRAY, GREEN, ORANGE, RED
from database import logbook
from database.store import Store
from services.moderation import LOG_CARDS, log_action

BASE = discord.utils.time_snowflake(discord.utils.utcnow() - timedelta(minutes=5))


# Kanala giden ve sonradan düzenlenebilen log mesajını taklit eder.
# Kullanan: world.send.
class Card:
    """Kanala gönderilen ve sonradan düzenlenen sahte mesaj."""

    # Mesajın kanalını, kimliğini ve ilk içeriğini saklar.
    def __init__(self, room, mid, **sent):
        self.channel, self.id, self.gone = room, mid, False
        self.sent, self.edits = sent, 0

    # Kartın güncel embed içeriğini verir.
    # Çağıran: Card.embeds.
    @property
    def embed(self):
        return self.sent["embed"]

    # Discord mesajındaki gibi embed listesini verir.
    # Kullandığı: Card.embed.
    @property
    def embeds(self):
        return [self.embed]

    # Kart içeriğini değiştirir ve düzenleme sayısını artırır. Silinmiş kartta Discord hatası
    # verir.
    async def edit(self, **changes):
        if self.gone:
            raise discord.NotFound(Obj(status=404, reason="Not Found"), "")
        await asyncio.sleep(0)
        self.sent |= changes
        self.edits += 1
        return self


# Log kartı testleri için sunucu, özel kanal ve gönderilen kart listesini kurar.
# Çağıran: pytest, adını parametre olarak alan testler.
# Kullandığı: database.store.Store.
@pytest.fixture
def world(monkeypatch):
    store = Store(":memory:")
    cards = []
    room = Obj(id=99, permissions_for=lambda _: discord.Permissions.all())

    # Gönderilen kartı listeye ekler.
    # Çağıran: world.
    # Kullandığı: Card.
    async def send(**kwargs):
        await asyncio.sleep(0)
        cards.append(Card(room, 500 + len(cards), **kwargs))
        return cards[-1]

    # Kimliği verilen eski kartı bulur.
    # Çağıran: world.
    async def fetch(mid):
        return next(c for c in cards if c.id == mid)

    room.send, room.fetch_message = send, fetch
    source = Mock(spec=discord.TextChannel)
    source.id = 30
    source.is_nsfw.return_value = False
    guild = Obj(
        id=1,
        me=Obj(),
        owner_id=42,
        icon=None,
        get_member=lambda _: None,
        get_channel=lambda cid: {30: source, 99: room}.get(cid),
    )
    for mod in ("core.audit", "core.log_cache", "core.log_center"):
        monkeypatch.setattr(mod + ".destination", lambda *_: (room, "ok"))
    monkeypatch.setattr("services.delete_match.WINDOW", 0)
    bot = Obj(
        store=store,
        allowed={1},
        intents=Obj(message_content=True),
        get_guild=lambda _: guild,
        get_cog=lambda _: None,
    )
    for key in ("log_preview", "log_cache"):
        store.put(1, key, 1)
    yield Obj(bot=bot, guild=guild, cards=cards, db=store.db, store=store, source=source)
    store.db.close()


# Kaydı tutulmuş bir mesajın silinme olayını üretir.
# Çağıran: test_consecutive_deletions_share_one_card.run, test_deletion_group_limits.run,
# test_long_group_moves_to_file.run.
# Kullandığı: database.logbook.save.
def removal(world, n, text, author=7, **extra):
    avatar = Obj(url="https://example.org/a.png")
    message = Obj(
        channel=world.source,
        author=Obj(id=author, bot=False, display_name="Üye", display_avatar=avatar),
        webhook_id=None,
        content=text,
        **extra,
    )
    mid = BASE + n
    logbook.save(world.db, 1, 30, mid, author, text, False)
    return Obj(guild_id=1, channel_id=30, message_id=mid, cached_message=message)


# Aynı yazarın yakın silmelerinin tek kartta toplandığını ve aramada kaybolmadığını sınar.
def test_consecutive_deletions_share_one_card(world):
    # Aynı ve farklı yazarların mesajlarını kısa arayla siler.
    # Çağıran: test_consecutive_deletions_share_one_card.
    # Kullandığı: cogs.guard.Guard, removal, cogs.registration_setup.SetupWizard.cards,
    # database.logbook.search, database.logbook.day_start ve 1 yer daha.
    async def run():
        guard = Guard(world.bot)
        await guard.on_raw_message_delete(removal(world, 1, "birinci"))
        first = world.cards[0]
        assert first.embed.author.name == "Üye · Mesaj silindi" and first.embed.color.value == GRAY
        await asyncio.gather(
            *(
                guard.on_raw_message_delete(removal(world, n, text))
                for n, text in ((2, "ikinci"), (3, "üçüncü"))
            )
        )
        assert len(world.cards) == 1 and first.embed.author.name == "Üye · 3 mesaj silindi"
        body = first.embed.fields[0].value
        assert all(text in body for text in ("birinci", "ikinci", "üçüncü"))
        # Başka yazarın mesajı karışmaz.
        await guard.on_raw_message_delete(removal(world, 4, "başkası", author=8))
        assert len(world.cards) == 2
        # Birleşen mesajlar aramada bulunur ve özette tek tek sayılır.
        found = logbook.search(world.db, 1, {"message": 99}, query="üçüncü", source=30)
        assert [row[3] for row in found] == [first.id]
        start = int(logbook.day_start().timestamp())
        counts, titles = log_center.tally(world.db, 1, start, start + 86400)
        assert counts["message"] == titles["Mesaj silindi"] == 4

    asyncio.run(run())


# Kart başına on mesaj sınırını ve silinen kartın yeniden kurulduğunu doğrular.
def test_deletion_group_limits(world):
    # Sınırı aşan, kartı silinen ve sürümü bulunan mesajları dener.
    # Çağıran: test_deletion_group_limits.
    # Kullandığı: cogs.guard.Guard, removal, cogs.registration_setup.SetupWizard.cards,
    # database.logbook.save, labels.
    async def run():
        guard = Guard(world.bot)
        for n in range(11):
            await guard.on_raw_message_delete(removal(world, n, f"metin {n}"))
        assert len(world.cards) == 2 and "10 mesaj" in world.cards[0].embed.author.name
        # Kart elle silindiyse kayıtlar yeni kartta tamamlanır.
        world.cards[1].gone = True
        await guard.on_raw_message_delete(removal(world, 20, "sonraki"))
        assert len(world.cards) == 3
        assert "metin 10" in str(world.cards[2].embed.to_dict())
        # Eski sürümü olan mesaj kendi kartını ve Sürümler düğmesini korur.
        payload = removal(world, 30, "ilk hali")
        logbook.save(world.db, 1, 30, payload.message_id, 7, "son hali", False)
        await guard.on_raw_message_delete(payload)
        assert len(world.cards) == 4
        assert "Sürümler" in labels(world.cards[3])

    asyncio.run(run())


# Karta sığmayan silinmiş metinlerin dosyada eksiksiz kaldığını sınar.
def test_long_group_moves_to_file(world):
    # Dört uzun mesajı art arda silip eklenen dosyayı okur.
    # Çağıran: test_long_group_moves_to_file.
    # Kullandığı: cogs.guard.Guard, removal, cogs.registration_setup.SetupWizard.cards.
    async def run():
        guard = Guard(world.bot)
        for n in range(4):
            await guard.on_raw_message_delete(removal(world, n, f"{n}" * 1900))
        card = world.cards[0]
        assert len(world.cards) == 1 and len(card.embed) <= 6000
        raw = card.sent["attachments"][0].fp.read().decode()
        assert all(str(n) * 1900 in raw for n in range(4))

    asyncio.run(run())


# Kartın düğme adlarını sırayla verir.
# Çağıran: test_deletion_group_limits.run, test_penalty_card_closes_when_lifted.run.
def labels(card):
    return [getattr(c, "label", None) or c.item.label for c in card.sent["view"].children]


# Tamamlanmış ve isteğe bağlı süreli ceza kaydı oluşturur.
# Çağıran: test_penalty_card_closes_when_lifted.run, test_expired_timeout_is_not_active.
# Kullandığı: database.store.Store.reserve.
def penalty(world, action, minutes=None, target=7):
    case = world.store.reserve(1, 42, target, action, "Reklam", True)
    world.store.finish(case, "completed")
    if minutes:
        world.store.expire(case, minutes)
    return case


# Ceza kaldırılınca log kartının kapandığını ve düğmesinin gittiğini sınar.
def test_penalty_card_closes_when_lifted(world):
    # Susturma kartı gönderir ve cezayı iki kez sonuçlandırır.
    # Çağıran: test_penalty_card_closes_when_lifted.
    # Kullandığı: penalty, services.moderation.log_action,
    # cogs.registration_setup.SetupWizard.cards, labels, core.log_cards.active ve 1 yer daha.
    async def run():
        target = Obj(id=7, display_name="Üye", display_avatar=None)
        case = penalty(world, "timeout", 90)
        await log_action(world.bot, world.guild, 42, target, "timeout", case, "Reklam", minutes=90)
        card = world.cards[0]
        assert card.embed.author.name == "Üye · Susturuldu" and card.embed.color.value == ORANGE
        assert "<@42>, <@7> üyesini **1 saat 30 dakika** susturdu.\n> Reklam" in (
            card.embed.description
        )
        assert card.embed.footer.text == f"Dosya #{case} · Üye 7 · İşlemi yapan 42"
        assert labels(card) == ["Cezayı kaldır", "Sicil", "Not ekle", "Profil"]
        assert log_cards.active(world.db, 1, 7, "timeout") == case
        await log_cards.settle(world.bot, world.guild, case, 43)
        assert card.embed.color.value == GRAY
        assert card.embed.description.startswith("🔓 **Kaldırıldı** · <@43>")
        assert labels(card) == ["Sicil", "Not ekle", "Profil"]
        # İkinci bildirim aynı kartı yeniden yazmaz.
        await log_cards.settle(world.bot, world.guild, case, 43)
        assert card.edits == 1

    asyncio.run(run())


# Süresi biten susturmanın hâlâ etkin görünmediğini doğrular.
# Kullandığı: penalty, core.log_cards.active.
def test_expired_timeout_is_not_active(world):
    case = penalty(world, "timeout", 10)
    world.db.execute("UPDATE expiry SET until=1 WHERE id=?", (case,))
    assert log_cards.active(world.db, 1, 7, "timeout") is None
    assert log_cards.active(world.db, 1, 7, "ban") is None


# Kart renklerinin cezanın ağırlığıyla uyumlu kaldığını sınar.
def test_card_colors_follow_severity():
    colors = {action: row[2] for action, row in LOG_CARDS.items()}
    assert colors["ban"] == colors["kick"] == RED
    assert colors["warn"] == colors["timeout"] == ORANGE
    assert colors["unban"] == colors["untimeout"] == colors["approve"] == GREEN


# Eski düz log metninin başlık ve açıklamaya ayrıldığını doğrular.
def test_plain_text_becomes_title(world):
    # Başlıklı ve kanal etiketiyle başlayan iki metni gönderir.
    # Çağıran: test_plain_text_becomes_title.
    # Kullandığı: core.audit.audit_event, cogs.registration_setup.SetupWizard.cards.
    async def run():
        await audit_event(world.bot, world.guild, "Yayın takibi • twitch • ad", "server")
        await audit_event(world.bot, world.guild, "<#30> • Kapalı", "server")
        first, second = (c.embed for c in world.cards)
        assert first.title.endswith("Yayın takibi") and first.description == "twitch • ad"
        assert second.title.endswith("Sunucu") and second.description == "<#30> • Kapalı"

    asyncio.run(run())


# Günlük log özetinin saatleri, önceki günü ve grafiği doğru kullandığını sınar.
# Kullandığı: database.logbook.day_start, core.log_center.hourly.
def test_digest_compares_and_draws(world):
    start = logbook.day_start(datetime(2026, 12, 20, 12, tzinfo=logbook.TR))
    stamp = int(start.timestamp())
    for n, offset in enumerate((-80000, 3600, 3700, 82800)):
        world.db.execute(
            "INSERT INTO audit_index(guild,kind,channel,message,created) VALUES(1,'voice',99,?,?)",
            (n, stamp + offset),
        )
    values = log_center.hourly(world.db, 1, start)
    assert values[1] == 2 and values[23] == 1 and sum(values) == 3

    # Kaydı bulunan ve boş iki gün için özet üretir.
    # Çağıran: test_digest_compares_and_draws.
    # Kullandığı: core.log_center.digest.
    async def run():
        sent = await log_center.digest(world.bot, world.guild, start)
        assert "**3** ▲2" in sent["embed"].description
        assert sent["file"].fp.read(8) == b"\x89PNG\r\n\x1a\n"
        empty = await log_center.digest(world.bot, world.guild, start + timedelta(days=3))
        assert "file" not in empty and "▲" not in str(empty["embed"].to_dict())

    asyncio.run(run())
