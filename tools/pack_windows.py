"""Packs a project so that the Windows laptop can render the same job and compare it with this computer's film.

    python tools/pack_windows.py PROJECT_DIR AniForge_Windows.zip          the preview, to test the other laptop
    python tools/pack_windows.py PROJECT_DIR AniForge_Final.zip final      the final 1080p film

Render the preview of the project here first, also for the final film: this computer draws no final pictures. The ZIP
file holds the committed code without its large samples, the job, one picture in 18 of the preview, its film, and a file
to double-click. Nothing that Git ignores goes in, except the job,
the pictures and the film.
"""

import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication  # noqa: E402

import secret_scan  # noqa: E402
from aniforge.app.captions import draw_captions  # noqa: E402
from aniforge.shared.job import build_job  # noqa: E402

EVERY = 18
FOLDERS = {"preview": "AniForge_Windows", "final": "AniForge_Final"}  # two names, so nobody unpacks one over the other
UNUSED = ("aniforge/assets/", "windows-handoff/")  # 37 MB of characters and videos. The job brings its own characters

START = r"""@echo off
cd /d "%~dp0"
if not exist "job\job.json" goto unpack
set "BLENDER=%ProgramFiles%\Blender Foundation\Blender 5.3\blender.exe"
if not "%~1"=="" set "BLENDER=%~1"
if not exist "%BLENDER%" goto missing
echo AniForge renders the film now. You can stop it and start it again: finished pictures are kept.
echo.
"%BLENDER%" --background --factory-startup --disable-autoexec --python-exit-code 1 --python "code\tools\same_job.py" -- job mac result
echo.
echo Please send the folder "result" back, also when it says PROBLEM.
pause
exit /b
:unpack
echo Unpack the whole ZIP file first: right-click it, then "Extract All". Then start this file in the unpacked folder.
pause
exit /b 1
:missing
echo Blender 5.3 was not found. Install Blender 5.3.1 from blender.org, or drag blender.exe onto this file.
pause
exit /b 1
"""

READ_ME = """AniForge: does Windows draw the same film as the Mac?

1. Unpack the whole ZIP file.
2. Install Blender 5.3.1 from https://www.blender.org/download/ if it is not there yet.
3. Double-click START.bat. Windows may ask first, because the file comes from another computer.
4. Send the folder "result" back, also when it says PROBLEM.

The new film is job\\out\\preview\\film.mp4. The film from the Mac is mac\\film.mp4.
In result\\difference_1.png the Mac is on the left and Windows on the right.

No Sarvam key is needed. Nothing is sent to the internet. Please keep this folder private.
"""

READ_ME_FINAL = """AniForge: the final film in 1920x1080

1. Unpack the whole ZIP file on a drive with 4 GB of free space.
2. Install Blender 5.3.1 from https://www.blender.org/download/ if it is not there yet.
3. Plug in the charger, close the browser and other programs, and stop Windows from going to sleep.
4. Double-click START.bat. Windows may ask first, because the file comes from another computer.
5. You can stop and start again at any time: finished pictures are kept.
6. Watch result\\film.mp4 from start to end, with sound.
7. Send the folder "result" back, also when it says PROBLEM. It holds the film.

The film in the folder mac is only a small preview, to compare with. In result\\difference_1.png the Mac is on the left and
Windows on the right. Keep the folder job until the film is approved: if one shot changes, only that shot is made again.

No Sarvam key is needed. Nothing is sent to the internet. Please keep this folder private.
"""


def git(*arguments):
    return subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, check=True).stdout


def pack(project, target, mode="preview"):
    finished = project / "render" / "out" / "preview"
    QGuiApplication.instance() or QGuiApplication([])
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        seen = build_job(project, folder / "seen", "preview")
        job = build_job(project, folder / "job", mode)
        draw_captions(job, folder / "job")
        files = {f"job/{file.relative_to(folder / 'job').as_posix()}": file.read_bytes() for file in (folder / "job").rglob("*") if file.is_file()}
    for shot, old in zip(job["shots"], seen["shots"]):
        name, drawn = f"{shot['id']}-{shot['key'][:10]}", finished / f"{old['id']}-{old['key'][:10]}"
        if not (drawn / "done.json").exists():
            sys.exit(f"The preview of {shot['id']} is missing or old. Render the preview first.")
        files |= {f"mac/{name}/{n:04d}.png": (drawn / f"{n:04d}.png").read_bytes() for n in range(1, shot["frames"] + 1, EVERY)}
    files["mac/film.mp4"] = (finished / "film.mp4").read_bytes()
    for name in git("ls-tree", "-r", "-z", "--name-only", "HEAD").decode().split("\0"):
        if name and not name.startswith(UNUSED):
            files[f"code/{name}"] = git("show", f"HEAD:{name}")
    files["START.bat"] = START.replace("\n", "\r\n").encode("ascii")
    files["READ ME.txt"] = (READ_ME_FINAL if mode == "final" else READ_ME).replace("\n", "\r\n").encode("ascii")

    private = secret_scan.private_strings()
    if hits := [hit for name, data in files.items() for hit in secret_scan.search(name, data, private)]:
        sys.exit("Not packed, because it holds something private:\n" + "\n".join(hits))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(f"{FOLDERS[mode]}/{name}", data)
    return files


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or sys.argv[3:] not in ([], ["preview"], ["final"]):
        sys.exit(__doc__)
    packed = pack(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:])
    print(f"{len(packed)} files, {Path(sys.argv[2]).stat().st_size / 1e6:.0f} MB, code of commit {git('rev-parse', '--short', 'HEAD').decode().strip()}")
