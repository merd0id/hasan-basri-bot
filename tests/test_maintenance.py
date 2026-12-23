import os
import shutil
import time

import pytest

from deploy.maintenance import MODULES, ROOT_FILES, execute
from services.system_health import sample


# Temizliğin güncel ve şüpheli paketleri koruduğunu, plan değişince durduğunu sınar.
# Kullandığı: deploy.maintenance.execute.
@pytest.mark.skipif(not shutil.rmtree.avoids_symlink_attacks, reason="Linux yardımcısı")
def test_packages(tmp_path, monkeypatch):
    folders = []
    for i in range(9):
        p = tmp_path / f"{i:040x}"
        p.mkdir()
        for name in MODULES:
            (p / name).mkdir()
        for name in ROOT_FILES:
            (p / name).write_text(p.name)
        folders.append(p)
        os.utime(p / "revision", (time.time() + i, time.time() + i))
    current = folders[0].name
    (folders[1] / ".env").touch()
    (folders[2] / "core" / "x.py").symlink_to(folders[1])
    (folders[3] / "tests" / "data.sqlite3").touch()
    assert execute(tmp_path, current)["count"] == 0
    now = time.time_ns()
    monkeypatch.setattr(time, "time_ns", lambda: now + 7200 * 10**9)
    plan = execute(tmp_path, current)
    assert plan["count"] == 2
    (folders[4] / "core" / "changed.py").touch()
    with pytest.raises(ValueError):
        execute(tmp_path, current, plan["digest"])
    execute(tmp_path, current, execute(tmp_path, current)["digest"])
    assert [i for i, p in enumerate(folders) if not p.exists()] == [4, 5]


# Yanıt sürelerinin ortanca ve üst sınır değerlerini, veri yokluğunu doğrular.
# Kullandığı: services.system_health.sample.
def test_metrics(tmp_path):
    report = sample(tmp_path, 0.054, [1, 3, 2, 9, 5])
    assert report["median"] == 3 and report["p95"] == 9 and report["ping"] == 54
    assert sample(tmp_path, float("nan"), [])["median"] is None


# Haftalık profil verisinin yalnızca istenen üyeye ait olduğunu sınar.
# Kullandığı: services.ranking.Ranking, database.store.Store, services.ranking.today,
# services.ranking.Ranking.scores.
def test_profile_week_is_scoped():
    from database.store import Store
    from services.ranking import Ranking, today

    ranking = Ranking(Store(":memory:"))
    for user in (1, 2):
        ranking.db.execute(
            "INSERT INTO rank_daily(guild,user,day,messages) VALUES(7,?,?,3)",
            (user, today().isoformat()),
        )
    assert ranking.scores(7, "week", user=1) == ranking.scores(7, "week")[:1]
    assert ranking.scores(7, "week", user=3) == []


# Aynı profil fotoğrafının bir kez, değişenin yeniden indirildiğini sınar.
def test_profile_photo_cache(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock, Mock

    from services import avatars

    # Aynı ve yeni adresli profil fotoğrafını sırayla ister.
    # Çağıran: test_profile_photo_cache.
    # Kullandığı: services.avatars.profile_photo.
    async def run():
        monkeypatch.setattr(avatars, "_photos", {})
        avatar = Mock()
        asset = avatar.with_size.return_value.with_format.return_value
        asset.url = "image1"
        asset.read = AsyncMock(return_value=b"one")
        for _ in range(2):
            assert await avatars.profile_photo(avatar) == b"one"
        asset.read.assert_awaited_once()
        asset.url = "image2"
        asset.read.return_value = b"two"
        assert await avatars.profile_photo(avatar) == b"two"

    asyncio.run(run())
