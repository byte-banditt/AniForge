import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import secret_scan  # noqa: E402

from aniforge import config  # noqa: E402


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    for command in (["init", "-q"], ["config", "user.email", "test@example.com"], ["config", "user.name", "Test"]):
        subprocess.run(["git", *command], cwd=root, check=True)
    return root


def commit(root, message):
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-qm", message, "--allow-empty"], cwd=root, check=True)


def test_scan_finds_secrets_everywhere(repo, tmp_path):
    private = {"preview model name": "hidden-model-x"}
    (repo / "ok.txt").write_text("fine")
    commit(repo, "first")
    assert secret_scan.scan(private, root=repo) == []
    (repo / "leak.txt").write_text("hidden-model-x")
    assert len(secret_scan.scan(private, root=repo)) == 1  # not committed yet
    commit(repo, "second")
    (repo / "leak.txt").unlink()
    commit(repo, "removed, but still in history")
    assert "history blob" in secret_scan.scan(private, root=repo)[0]
    commit(repo, "mentions hidden-model-x")
    assert any("history commit" in hit for hit in secret_scan.scan(private, root=repo))
    video = tmp_path / "film.mp4"
    video.write_bytes(b"\0\1meta hidden-model-x\0")
    assert any("film.mp4" in hit for hit in secret_scan.scan(private, [video], root=repo))


def test_scan_never_prints_the_secret(repo):
    key = "sk_" + "abcd1234" + "_" + "Z" * 24
    (repo / "a.py").write_text(key)
    hits = secret_scan.scan({}, root=repo)
    assert hits and key not in str(hits)


def test_key_file(tmp_path, monkeypatch):
    monkeypatch.delenv(config.KEY_NAME, raising=False)
    monkeypatch.setattr(config, "ENV_FILE", tmp_path / ".env")
    assert config.api_key() == ""
    (tmp_path / ".env").write_text("OTHER=1\nexport SARVAM_API_KEY='old'\n")
    assert config.api_key() == "old"
    config.save_api_key(" new ")
    assert config.api_key() == "new" and "OTHER=1" in (tmp_path / ".env").read_text()
    with pytest.raises(ValueError):
        config.save_api_key("two\nlines")
