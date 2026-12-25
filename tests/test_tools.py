import json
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


def test_the_package_for_windows(tmp_path, monkeypatch):
    import shutil
    import zipfile

    import pack_windows
    from aniforge.shared.job import build_job
    project, word = tmp_path / "project", "-".join(["secret", "of", "this", "test"])  # the package holds this file too
    shutil.copytree(ROOT / "aniforge/shared/sample_project", project)
    with pytest.raises(SystemExit, match="Render the preview first"):
        pack_windows.pack(project, tmp_path / "a.zip")
    job = build_job(project, project / "render", "preview")
    for shot in job["shots"]:
        place = project / "render/out/preview" / f"{shot['id']}-{shot['key'][:10]}"
        place.mkdir(parents=True)
        for number in range(1, shot["frames"] + 1):
            (place / f"{number:04d}.png").write_bytes(b"picture")
        (place / "done.json").write_text("{}")
    (project / "render/out/preview/film.mp4").write_bytes(b"a film with " + word.encode())
    monkeypatch.setattr(secret_scan, "private_strings", lambda: {"preview model name": word})
    with pytest.raises(SystemExit, match="mac/film.mp4: preview model name"):
        pack_windows.pack(project, tmp_path / "a.zip")
    assert not (tmp_path / "a.zip").exists()
    (project / "render/out/preview/film.mp4").write_bytes(b"film")
    pack_windows.pack(project, tmp_path / "a.zip")
    with zipfile.ZipFile(tmp_path / "a.zip") as archive:
        names = {name.removeprefix("AniForge_Windows/") for name in archive.namelist()}
        start = archive.read("AniForge_Windows/START.bat")
    assert {"START.bat", "job/job.json", "job/captions/index.json", "mac/film.mp4", "code/aniforge/blender/render_job.py", "code/tools/same_job.py"} <= names
    assert not [name for name in names if name.startswith("job/out") or ".env" in name or "Spec" in name or "local/" in name]
    assert not [name for name in names if name.endswith(".vrm") or "windows-handoff" in name]
    assert start.count(b"\n") == start.count(b"\r\n")  # cmd.exe loses its place in files with Mac line ends

    pack_windows.pack(project, tmp_path / "final.zip", "final")
    with zipfile.ZipFile(tmp_path / "final.zip") as archive:
        final = {name.removeprefix("AniForge_Final/") for name in archive.namelist()}
        job = json.loads(archive.read("AniForge_Final/job/job.json"))
        assert b"1920x1080" in archive.read("AniForge_Final/READ ME.txt")
    assert job["mode"] == "final" and job["resolution"] == [1920, 1080]
    assert {name.split("/")[1] for name in final if name.startswith("mac/shot_")} == {f"{shot['id']}-{shot['key'][:10]}" for shot in job["shots"]}
    assert {name for name in final if name.startswith("code/")} == {name for name in names if name.startswith("code/")}
