# Windows handoff for the Mac team

The integrated renderer is based on `VEDANg04/UwU-Forge` at `803659a`. See the
[contract review and checks](../aniforge/blender/STATUS.md) and the
[move timing table](../aniforge/blender/README.md).

| Windows output | Video | Frames |
| --- | --- | --- |
| Shared sample with Hindi captions | [8.5 s preview](sample/film.mp4) | [Contact sheet](sample/contact.png) |
| Same scene with both CC0 VRMs | [8.5 s preview](vrm/film.mp4) | [Contact sheet](vrm/contact.png) |
| G0 punch benchmark | [1 s at 1080p](g0/punch.mp4) | [Contact sheet](g0/contact.png) |

Both previews contain test tones and run at 640 × 360, 24 fps. The punch is
silent. Its [per-frame measurements](g0/benchmark.json) came from the second
run of the isolated `windows/g0` branch. Use the catalogue on `main` for the app.

## Replay the shared sample on macOS

From the repository root, copy the sample and the Windows-rendered caption
images into a new local job. The renderer needs those images to preserve the
joined Devanagari letters. No API key is needed.

```sh
mkdir -p local
job=$(mktemp -d "$PWD/local/windows-sample.XXXXXX")
cp -R aniforge/shared/sample_job/. "$job/"
cp -R windows-handoff/sample/captions "$job/"
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
  --disable-autoexec --offline-mode --python-exit-code 1 \
  --python aniforge/blender/render_job.py -- "$job"
open "$job/out/preview/film.mp4"
```

## First-cut comparison pending

The Mac first-cut package `AniForge_Windows.zip` is still needed to run the
comparison against the Mac film and its 67 reference frames. The files above
are Windows sample runs. No cross-machine agreement is claimed.
