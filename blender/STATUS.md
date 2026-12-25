# Windows checkpoint · 25 December 2026

## G0 checks

The Windows smoke test loaded pixiv's CC0 HairSample_Female in Blender 5.3.1
with VRM Add-on 4.10.7, animated a straight punch and rendered 24 PNGs.
The licence and file checks also cover HairSample_Male. Its rig has not been rendered.
See [asset provenance](../assets/pixiv/README.md). The punch and scenery were
authored here. No Quaternius animation was used or tested.

Run from the repository root in a fresh PowerShell process with Blender 5.3.1
installed at the default Windows location.

```powershell
pwsh -NoProfile -File .\blender\run-g0.ps1
```

The first run downloads the pinned [VRM add-on](https://github.com/saturday06/VRM-Addon-for-Blender/releases/tag/v4.10.7)
into `blender/.local`, checks its release SHA-256 and installs it there.
The distribution includes its MIT or GPL-3.0-or-later licence files.
The runner uses Blender's bundled Python and runs Blender offline in the
background with factory settings and automatic script execution disabled.
It overwrites only the dedicated G0 outputs on rerun.

Inspect `output/contact.png` in reading order (1, 7, 9, 11, 15, 21) and
`output/punch.mp4` (silent H.264, 1920 × 1080, 24 fps). The guard, wind-up,
extension, held strike and return are visible. The guard overlaps the striking arm
in projection during extension. This is an isolated punch against air. The test
does not establish two-character contact, final shading, lip sync or owner approval.

### First measured run

Windows laptop with an RTX 4060 Laptop GPU, EEVEE, 8 render samples, 3 avatar
meshes, maximum texture edge 2048 px. Timings include pose, render and PNG write.
They exclude Blender startup, model import, set construction and encoding.

| Measurement | Seconds |
| --- | ---: |
| First frame | 59.685 |
| Median of frames 2–24 | 0.654 |
| Mean of all 24 frames | 3.140 |
| Sum of all 24 frames | 75.355 |

The high first-frame cost matters when starting Blender separately per shot.
These numbers apply to this one-character scene. See `output/benchmark.json`
for the most recent run.

The second run via `run-g0.ps1` passed all three checks. Its mean was
3.154 s/frame and warm median was 0.670 s/frame. Both six-frame contact sheets
had SHA-256 `da797490472406001d24b9b75f87b61de4eb76d1422ae159b77ff6355efb0c46`.
The H.264 file reopened in Blender at 1920 × 1080, 24 frames, 24 fps.

## G1 proposal awaiting shared files

[Catalogue](catalogue.json) lists 19 move IDs, 11 cameras and 7 effects.
Only `punch_straight` and `punch_three_quarter` have been exercised. Other
IDs are proposals for agreement. Empty move records have no playable clip.
Timing is 1-based at 24 fps. The contact pose is held on frames 11–14,
with recoil on 15. Reach is the forward distance from the hips to the base
of the right middle finger on this specific rig, measured along negative Y.
A second body will need its own reach measurement.

No shared schema or sample job was present for review or cross-machine loading.
G1 remains open. GL and G2 await the agreed job and Mac checks. The silent
preview has no dependency on a key, network service or Mac project.
