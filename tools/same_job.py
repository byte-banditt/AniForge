"""Does this computer draw the same film as the other one? Runs inside Blender, so nothing else has to be installed.

    blender --background --factory-startup --disable-autoexec --python-exit-code 1 --python tools/same_job.py -- JOB_DIR OTHER_DIR RESULT_DIR

Renders JOB_DIR the way the app does, then compares it with OTHER_DIR, which holds some pictures and the film from the
other computer. Those may be a small preview while the job is the final film. Writes RESULT_DIR/result.txt, pictures of
the largest differences, and the film if it is the final one. tools/pack_windows.py makes all of this ready to copy.
"""

import json
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

import aud
import bpy
import numpy as np

RENDERER = Path(__file__).resolve().parents[1] / "aniforge" / "blender" / "render_job.py"
VISIBLE = .1  # a colour that is off by a tenth of the full range can be seen
# Share of such pixels in one picture. Measured on the Mac: other smoothing of edges .0004, no shadows .001 to .003, a pose
# two frames later .08 to .37.
ALLOWED = .001
# A final picture, made as small as the preview, against the preview. On the Mac the same moment differs by .004 to .043,
# a pose two frames later mostly by .05 to .3.
ALLOWED_SMALLER = .05


def pixels(path):
    image = bpy.data.images.load(str(path))
    values = np.empty(len(image.pixels), np.float32)
    image.pixels.foreach_get(values)
    values = values.reshape(image.size[1], image.size[0], image.channels)[:, :, :3]
    bpy.data.images.remove(image)
    return values


def difference(one, two):
    """The share of the pixels that look different. 1 if the sizes do not match."""
    return float((np.abs(one - two).max(2) > VISIBLE).mean()) if one.shape == two.shape else 1.0


def shrink(picture, size):
    """The picture at this (height, width), when it is 2, 3 or more times as large. Otherwise it stays as it is."""
    times = picture.shape[0] // size[0]
    if times < 2 or picture.shape[:2] != (size[0] * times, size[1] * times):
        return picture
    return picture.reshape(size[0], times, size[1], times, 3).mean((1, 3))


def side_by_side(one, two, path):
    both = np.ones((one.shape[0], one.shape[1] * 2, 4), np.float32)
    both[:, :, :3] = np.concatenate([one, two], 1)
    image = bpy.data.images.new("both", both.shape[1], both.shape[0])
    image.pixels.foreach_set(both.ravel())
    image.filepath_raw, image.file_format = str(path), "PNG"
    image.save()
    bpy.data.images.remove(image)


def render(job_dir):
    """The command that CONTRACT.md gives. Returns the error, or "" when all went well."""
    command = [bpy.app.binary_path, "--background", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
               "--python", str(RENDERER), "--", str(job_dir)]
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace")
    error, last = "", []
    for line in process.stdout:
        last = [*last, line.rstrip()][-15:]
        if line.startswith("ANIFORGE "):
            event = json.loads(line[9:])
            error = event.get("message", error)
            if event["event"] in ("shot_done", "film_done"):
                print(event.get("shot", "film"), "ready", flush=True)
    code = process.wait()
    return "" if code == 0 else error or f"Blender stopped with code {code}:\n" + "\n".join(last)


def film_facts(path):
    clip = bpy.data.movieclips.load(str(path))
    facts = {"frames": clip.frame_duration, "size": list(clip.size), "fps": round(clip.fps, 3)}
    bpy.data.movieclips.remove(clip)
    return facts


def sound(path):
    return aud.Sound.file(str(path)).resample(8000, 0).data().mean(1)


def compare(job, made, other, result):
    """Yields (passed, sentence) for each check."""
    folders = {shot["id"]: f"{shot['id']}-{shot['key'][:10]}" for shot in job["shots"]}
    short = [shot["id"] for shot in job["shots"] if len(list((made / folders[shot["id"]]).glob("[0-9]*.png"))) != shot["frames"]]
    yield not short, f"Pictures: {job['frames']} expected" + (f", incomplete shots: {', '.join(short)}" if short else ", all there")

    facts, wanted = film_facts(made / "film.mp4"), {"frames": job["frames"], "size": job["resolution"], "fps": job["fps"]}
    yield facts == wanted, f"Film: {facts['frames']} frames, {facts['size'][0]}x{facts['size'][1]}, {facts['fps']} per second"

    one, two = sound(other / "film.mp4"), sound(made / "film.mp4")
    length = min(len(one), len(two))
    alike = float(np.corrcoef(one[:length], two[:length])[0, 1]) if abs(len(one) - len(two)) < 800 else 0.0
    yield alike > .99, f"Sound: {alike:.4f} alike (1 is the same)"

    files = sorted(file.relative_to(other) for file in other.glob("shot_*/*.png"))
    if not files or {file.parts[0] for file in files} != set(folders.values()):
        yield False, "The pictures from the other computer belong to another job. Pack again."
        return

    def pair(file):
        theirs, ours = pixels(other / file), pixels(made / file)
        return theirs, shrink(ours, theirs.shape[:2])

    found = sorted(((difference(*pair(file)), file) for file in files if (made / file).exists()), reverse=True)
    for number, (_, file) in enumerate(found[:3], 1):
        side_by_side(*pair(file), result / f"difference_{number}.png")
    worst, where = found[0]
    allowed = ALLOWED if pixels(made / where).shape == pixels(other / where).shape else ALLOWED_SMALLER
    yield worst <= allowed and len(found) == len(files), (
        f"Look: {len(found)} of {len(files)} pictures compared, {sum(share == 0 for share, _ in found)} without a visible difference. "
        f"Largest difference: {worst:.2%} of {where.as_posix()} (allowed: {allowed:.1%})")


def main(job_dir, other, result):
    result.mkdir(parents=True, exist_ok=True)
    job = json.loads((job_dir / "job.json").read_text(encoding="utf-8"))
    start = time.time()
    error = render(job_dir)
    lines = [f"{platform.system()} {platform.release()}, {platform.machine()}, Blender {bpy.app.version_string}",
             f"Render: {time.time() - start:.0f} seconds (less if finished pictures were reused)"]
    checks = [(False, error)] if error else list(compare(job, job_dir / "out" / job["mode"], other, result))
    lines += [("OK      " if passed else "PROBLEM ") + sentence for passed, sentence in checks]
    if not error and job["mode"] == "final":
        shutil.copy(job_dir / "out" / "final" / "film.mp4", result)
    passed = all(passed for passed, _ in checks)
    lines.append("SAME JOB, SAME FILM" if passed else "NOT THE SAME YET")
    (result / "result.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines), flush=True)
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main(*(Path(folder).resolve() for folder in sys.argv[sys.argv.index("--") + 1:]))
