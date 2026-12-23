import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as Obj

import pytest

from cogs.automation import Automation, tag_matches
from core.bot import create_bot
from database.community import funds
from database.release import prune
from database.rewards import award_tags, badges, tag_claims
from database.store import Store
from services.ranking import Ranking, today


# Sunucu tagini profilinde taşıyan sahte üye üretir.
# Çağıran: test_distinct_tags, test_existing_member_removal_rejoin_restart.run.
def member(gid=1):
    primary = Obj(id=gid, identity_enabled=True, tag="OTTO")
    return Obj(bot=False, id=5, name="deniz", nick=None, global_name=None, primary_guild=primary)


# Sunucu taginin ve addaki simgenin ayrı ayrı tanındığını sınar.
# Kullandığı: member, cogs.automation.tag_matches.
@pytest.mark.parametrize("key", ["name", "global_name", "nick"])
def test_distinct_tags(key):
    m = member()
    assert tag_matches(m, 1) == ["server"]
    assert not tag_matches(m, 2)
    setattr(m, key, "∮ Deniz ∮")
    assert tag_matches(m, 1) == ["server", "symbol"]
    assert tag_matches(m, 2) == ["symbol"]
    m.primary_guild.identity_enabled = False
    assert tag_matches(m, 1) == ["symbol"]
    m.bot = True
    assert not tag_matches(m, 1)


# Tag ödülünün çıkıp girme ve yeniden başlatmada ikinci kez verilmediğini sınar.
# Kullandığı: database.store.Store, services.ranking.Ranking, database.rewards.award_tags,
# database.community.funds, database.rewards.tag_claims ve 3 yer daha.
def test_existing_member_removal_rejoin_restart(tmp_path):
    path = tmp_path / "test.sqlite3"

    # Üyenin taglerini takıp çıkarır ve sunucuya yeniden sokar.
    # Çağıran: test_existing_member_removal_rejoin_restart.
    # Kullandığı: database.store.Store, core.bot.create_bot, services.ranking.Ranking,
    # cogs.automation.Automation, member ve 6 yer daha.
    async def run():
        s = Store(path)
        bot = create_bot(s, {1}, events=True)
        data = Ranking(s)
        c = Automation(bot)
        m = member()
        g = Obj(id=1, members=[m], get_role=lambda _: None, get_channel=lambda _: None)
        m.guild = g
        await c.members(g)
        assert funds(s.db, 1, 5) == (100, 0)
        assert not badges(s.db, 1, 5)
        m.nick = "∮ Deniz"
        await c.on_member_update(Obj(nick=None), m)
        m.nick = m.primary_guild = None
        await c.members(g)
        assert "∮ Herdaim" in badges(s.db, 1, 5)
        m.nick = "∮"
        m.primary_guild = member().primary_guild
        await c.on_member_join(m)
        await c.members(g)
        await c.coins(g)
        assert funds(s.db, 1, 5) == (150, 0)
        assert data.scores(1)[0].xp == 150 and data.scores(1)[0].days == 0
        assert s.db.execute("SELECT count(*) FROM ledger").fetchone() == (2,)
        with s.db:
            s.db.execute("UPDATE ledger SET created=1")
        prune(s.db)
        s.db.close()

    asyncio.run(run())
    s = Store(path)
    data = Ranking(s)
    award_tags(s.db, 1, 5, ["symbol", "server"])
    assert funds(s.db, 1, 5) == (150, 0)
    assert tag_claims(s.db, 1, 5) == {"server", "symbol"}
    assert data.scores(1)[0].xp == 150
    assert data.message(1, 5, 333)
    assert data.scores(1)[0].xp == 160
    assert data.calendar(1, 5, today().year)[today()].xp == 160
    award_tags(s.db, 2, 5, ["server"])
    assert funds(s.db, 2, 5) == (100, 0)
    s.db.close()


# Puan yazılamazsa coin ve ödül kaydının da geri alındığını sınar.
# Kullandığı: database.store.Store, services.ranking.Ranking, database.rewards.award_tags,
# database.rewards.tag_claims, database.community.funds.
def test_rollback():
    s = Store(":memory:")
    Ranking(s)
    s.db.execute(
        "CREATE TRIGGER fail BEFORE INSERT ON rank_daily BEGIN SELECT RAISE(ABORT,'test'); END"
    )
    with pytest.raises(sqlite3.IntegrityError):
        award_tags(s.db, 1, 5, ["symbol"])
    assert not tag_claims(s.db, 1, 5)
    assert funds(s.db, 1, 5) == (0, 0)
    assert not s.db.execute("SELECT 1 FROM ledger").fetchone()
    s.db.execute("DROP TRIGGER fail")
    award_tags(s.db, 1, 5, ["symbol"])
    assert funds(s.db, 1, 5) == (50, 0)
    s.db.close()


# Aynı tag ödülünün eş zamanlı isteklerde bir kez verildiğini doğrular.
# Kullandığı: database.store.Store, services.ranking.Ranking, services.ranking.Score.xp,
# services.ranking.Ranking.scores, database.community.funds.
def test_concurrent_delivery(tmp_path):
    path = tmp_path / "race.db"
    s = Store(path)
    data = Ranking(s)

    # Ayrı veritabanı bağlantısından aynı ödülü ister.
    # Çağıran: test_concurrent_delivery.
    # Kullandığı: database.rewards.award_tags.
    def claim(_):
        db = sqlite3.connect(path)
        try:
            award_tags(db, 1, 5, ["server", "symbol"])
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(claim, range(12)))
    assert data.scores(1)[0].xp == 150
    assert funds(s.db, 1, 5) == (150, 0)
    assert s.db.execute("SELECT COUNT(*) FROM ledger").fetchone() == (2,)
    s.db.close()
