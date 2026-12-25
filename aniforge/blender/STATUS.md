# Windows renderer · 25 December 2026

Based on `803659a` of VEDANg04/UwU-Forge. No API credentials or paid calls were needed.

## What ran

- G0 on Blender 5.3.1 with VRM Add-on 4.10.7 and the CC0 HairSample_Female. The original 24-frame punch ran twice at 1920 × 1080. The six-frame contact sheets matched byte for byte. EEVEE took 59.685 s for the first frame, median 0.654 s for the next 23 and mean 3.140 s overall on the first run. This benchmark used a separate single-character scene and eight samples.
- The repository renderer uses Blender's glTF importer and its own solver. It loaded the committed sample job after the app drew the missing caption images. All 204 frames were saved and the 640 × 360 preview reopened at 24 fps. The first two shots contained the expected test tones. The third was silent. Nine decoded frames were inspected, including the Hindi captions and the impact frame. Rebuilding the captions reused all three shots.
- A second 204-frame preview used both complete CC0 samples as imported characters. The app reported no missing required bones or faces. The first attempt reused the first character's images on the second. After the fix each model used its own images. The corrected video was decoded and inspected. Use a fresh output directory for jobs previously rendered with two imported characters.
- The sample voices are test tones. Neither film is a final voice or look approval. The Mac's private first cut, actual shouted WAV, timed mouth data for that line and reference frames were absent, so the five-second voice test and cross-machine image comparison remain open.

## Windows review of the draft contract

Keep the shared IDs for all 20 moves, 12 cameras and 10 effects. The seven attack definitions in `moves.py` supply contact times in seconds. The current solver uses the posed limb and the target's geometry to measure reach at contact. A single fixed reach for all bodies would misplace the defender. The table in the renderer README is a suitable timing proposal. No catalogue fields or asset verification flags were changed.

For a portable preview or final job with captions, include `captions/index.json` and all PNGs it references. The committed sample job alone lacks these files. Use the app's `draw_captions` before calling the renderer. Stills need no captions. Keep the same settings for the preview size and caption size.

The job writer now emits LF. Git keeps LF in the sample mouth fixtures and job manifest. Without that rule CRLF changed mouth file hashes and therefore the shot keys on Windows. The sample rebuild test now compares byte for byte.

The renderer rejects a recorded line that exceeds its shot after frame rounding. Retake or extend the shot before encoding. The earlier implementation could overlap the next shot or truncate the last line.

## Checks

Passed on Windows using Blender's Python 3.13.13, Qt 6.12.1 and pytest 9.2.0. The first group passed 64 tests. All 6 renderer tests passed in 127.78 s, including selective rerender, interrupted render recovery, hit geometry and VRM 0/1. The separate Blender probe passed 3 checks. The comparison test used Windows frames and a deliberately modified copy.

Run the Blender probe in [README.md](README.md) and the following tests from the repository root with the project dependencies installed. Use a new ordinary temporary directory for the standalone test harness. The older `tests/probe_render_job.py` passes paths directly to Blender, which treats braces in directory names as template expressions. The production renderer now escapes them.

```powershell
$env:QT_QPA_PLATFORM = 'windows'
python -m pytest -q tests/test_shared.py tests/test_moves.py tests/test_blender.py --basetemp "local/test-$([guid]::NewGuid().ToString('N'))"
python -m pytest -q tests/test_renderer.py
```
