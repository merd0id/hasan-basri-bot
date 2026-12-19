import subprocess
from unittest.mock import Mock

import pytest

from deploy import release


@pytest.mark.skipif(__import__("os").name == "nt", reason="systemd symlink")
@pytest.mark.parametrize("outcome", ["success", "backup", "rehearsal", "health", "rollback"])
def test_release_rollback(monkeypatch, tmp_path, outcome):
    old = tmp_path / "old"
    new = tmp_path / "new"
    link = tmp_path / "current"
    link.symlink_to(old)

    def call(action, unit=""):
        if (outcome == "backup" and "backup" in unit) or (
            outcome == "rehearsal" and "rehearse" in unit
        ):
            raise subprocess.CalledProcessError(1, "systemctl")

    monkeypatch.setattr(release, "system", call)
    monkeypatch.setattr(
        release,
        "ready",
        Mock(side_effect=[outcome not in {"health", "rollback"}, outcome != "rollback"]),
    )
    if outcome == "success":
        release.activate(link, new)
        assert link.readlink() == new
    else:
        with pytest.raises(
            RuntimeError, match="müdahalesi" if outcome == "rollback" else "tekrar hazır"
        ):
            release.activate(link, new)
        assert link.readlink() == old


def test_stale_health(monkeypatch, tmp_path):
    marker = tmp_path / "ready"
    marker.write_text("old")
    monkeypatch.setattr(release, "READY", marker)
    monkeypatch.setattr(release.time, "sleep", lambda _: None)
    monkeypatch.setattr(release, "run", lambda *_: "new")
    assert not release.ready()
