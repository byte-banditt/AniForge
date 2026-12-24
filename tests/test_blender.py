import json
import shutil
import threading
import time
from pathlib import Path

import pytest

from aniforge import config
from aniforge.app.blender import Blender, BlenderError, command
from aniforge.shared.job import build_job

HERE = Path(__file__).parent
SAMPLE = HERE.parent / "aniforge/shared/sample_project"
BLENDER = Path(config.settings()["blender"])
real = pytest.mark.skipif(not BLENDER.is_file(), reason="Blender is not installed")


def test_scripts_stay_disabled_and_nothing_goes_through_a_shell():
    parts = command("/b", "/s.py", "/a folder; rm -rf x")
    assert parts[-1] == "/a folder; rm -rf x" and "--disable-autoexec" in parts and parts.index("--") == len(parts) - 2


def test_missing_pieces_are_explained(tmp_path):
    with pytest.raises(BlenderError, match="Choose it in Settings"):
        Blender(tmp_path / "none").run()
    (tmp_path / "blender").write_text("")
    with pytest.raises(BlenderError, match="missing from this copy"):
        Blender(tmp_path / "blender", tmp_path / "none.py").run()


@real
@pytest.mark.blender
def test_real_blender_reads_a_job_and_renders(tmp_path):
    job = build_job(SAMPLE, tmp_path, "still", ["shot_03", "shot_08"])
    events = []
    Blender(BLENDER, HERE / "probe_render_job.py").run(tmp_path, on_event=events.append)
    assert [e["shot"] for e in events] == ["shot_03", "shot_08"]
    for shot in job["shots"]:
        picture = tmp_path / "out/still" / f"{shot['id']}-{shot['key'][:10]}.png"
        assert picture.exists() == (shot["id"] in job["render"])


@real
@pytest.mark.blender
def test_real_blender_failure_gives_the_reason(tmp_path):
    shutil.copytree(SAMPLE.parent / "sample_job", tmp_path / "job")
    data = json.loads((tmp_path / "job/job.json").read_text(encoding="utf-8")) | {"title": "break"}
    (tmp_path / "job/job.json").write_text(json.dumps(data))
    with pytest.raises(BlenderError, match="asked to fail"):
        Blender(BLENDER, HERE / "probe_render_job.py").run(tmp_path / "job")
    (tmp_path / "bad.py").write_text("raise RuntimeError('boom')")
    with pytest.raises(BlenderError, match="boom"):
        Blender(BLENDER, tmp_path / "bad.py").run(tmp_path)


@real
@pytest.mark.blender
def test_real_blender_can_be_stopped(tmp_path):
    (tmp_path / "slow.py").write_text("import time\nprint('ANIFORGE {\"event\": \"shot\"}', flush=True)\ntime.sleep(60)")
    blender = Blender(BLENDER, tmp_path / "slow.py")
    started = time.time()
    with pytest.raises(BlenderError, match="Stopped"):
        blender.run(on_event=lambda e: threading.Thread(target=blender.stop).start())
    assert time.time() - started < 30
