# The contract between the two laptops

Status: **draft, waiting for the Windows side to review.** After that, both people agree before anything in `shared/` changes.

## What the Mac side delivers

A job folder, built by `python -m aniforge.shared.job PROJECT_DIR JOB_DIR --mode still|preview|final`.

```text
job/
  job.json
  characters/   imported .vrm files
  audio/        one WAV for each spoken line
  mouth/        one JSON for each spoken line
  out/          made by the renderer, kept between runs
```

`job.json` has already passed every check in `formats.py`. The important fields:

| Field | Meaning |
|---|---|
| `mode`, `resolution`, `fps` | `still` is one picture per shot, `preview` is small, `final` is 1920×1080 |
| `style` | One name from `styles` in `catalogue.json`: how the whole film is drawn. Without it: `cel` |
| `setting` | Optional location plan with `layers` and optional `art`. Validate with `check_setting` |
| `render` | The shot IDs to render in this run. Other shots are only listed for timing |
| `characters[].source` | `{"type": "maker", "parts": {...}}`, `{"type": "design", "design": {...}}`, `{"type": "build", "plan": {...}}` or `{"type": "vrm", "file": "characters/..."}` |
| `shots[].frames`, `first_frame` | Shot length, and its place in the film |
| `shots[].visible` | Optional ordered actor IDs for this shot. Omission preserves the original cast and order |
| `shots[].marks` | Position per actor with x, y, yaw and optional look target |
| `shots[].focus`, `focus_on`, `speaker` | Camera subject IDs, optional override including `@letter`, and the speaker when focus is independent |
| `shots[].exchange`, `expressions` | Optional giver and receiver IDs and direction per actor |
| `shots[].look`, `cinematic` | Optional style override and boolean lens override. An omitted lens setting follows the effective style. Impact, Nocturne, Waterlight and Jewel enable it by default. |
| `shots[].detail` | Optional light or storyboard setting for previews and stills. Finals use full detail |
| `shots[].eye_patches` | Visible changes resolved at story time. The job excludes the separate history and voice library |
| `shots[].direction`, `strength` | Acting for the speaker. Look up face and body in `catalogue.json` |
| `shots[].actions` | `who`, `move`, `start` in seconds from the start of the shot, `target` |
| `shots[].audio` | `file` and `seconds`. It starts `line_start` seconds into the shot |
| `shots[].mouth` | Starts at the same moment as the audio |
| `shots[].seed` | The only source of randomness allowed in this shot |
| `shots[].key` | Changes when anything that affects the pictures changes |

A mouth file is `{"fps": 24, "shapes": {"aa": [...], "ih": [...], "ou": [...], "ee": [...], "oh": [...]}}`.
Each list has one value from 0 to 1 per frame. All zero means closed.

Projects without a setting retain the original courtyard. With a setting, the renderer builds the location from validated layers, lighting, ground and sky. Each shot key includes the complete setting. A solo actor faces toward the camera on a directed set.

A `platform` landmark builds a train, platform edge and overhead lines. A location can have 1 to 12 layers. A `profile` landmark stores 2 to 12 width fractions from 0.01 to 1, sampled from its base to its top. Peaks and crystals may also use these widths. Optional `art` specifies outline and rim colours, saturation, shadow threshold, bloom and an integer pose hold of 1 to 3 frames. Combat retains its two-frame hold. The camera updates at 24 fps.

Silent films have an empty `lines` list. Their shots have null line, audio, mouth and caption fields. Gesture stills sample the action so shorter movements remain visible. No audio take is required for these shots.

A maker can carry a local `portrait` fit with bounded facial proportions, a shirt swatch and feature flags. Maker designs store the final slider values and optional sculpted details in the project. An optional `trouser_colour` separates trousers from the upper garment. Each detail has three control points in centimetres relative to its bone, a width, tip radius, thickness ratio, colour and mirror flag. The renderer never executes code from a design. Use the same renderer revision on both computers for these jobs.

### Constructed actors

A `design` source contains every field of `design.py`: choices from fixed lists, numbers with limits, `wear`, `whiskers` and eight colours. `check_design` refuses anything missing, unknown or out of range. `like` must go with `stance`. `design_schema` is the same list as the answer format for a Sarvam model, and `settle` corrects small slips before the check. The file uses the standard library only, so the app and Blender share it. Both owners agreed to this type on 26 December 2026.

A `build` source contains a `plan` with `bones` and `forms`, validated by `check_build`. Bone names are unique local IDs. The root has body motion, an empty parent, and exactly one descendant has head motion. Each later parent precedes its children. Pivots and geometry share centimetre rest coordinates with +Z up, -Y forward and +X toward the actor's left. The renderer fits this volume to the stage.

Each form attaches to one bone. A second bone name in `mirror` reflects the geometry across X=0 with reversed winding. Box and ellipsoid points are centre and half-extents. Sweep points add two radii to each XYZ centre. A mesh carries XYZ vertices and zero-based triangles. Motion channels drive the joints. No executable text or file references belong in a plan. The source contributes to the normal shot cache key.

The standalone `--build ORDER.json OUTPUT_FOLDER` command takes a character with a design, build or maker source and writes `front.png`, `side.png`, `back.png`, `angle.png` and `character.blend`. The app uses a fresh temporary directory and saves only the approved character and locally requested exports.

## What the Windows side delivers

`aniforge/blender/render_job.py`. The app starts it like this, on both systems:

```text
blender --background --factory-startup --disable-autoexec --python-exit-code 1 \
        --python aniforge/blender/render_job.py -- JOB_DIR
```

`--factory-startup` ignores personal settings, so the script must enable the VRM add-on itself.

**Files it writes**

| Mode | Files |
|---|---|
| `still` | `out/still/SHOT-KEY10.png`, the middle frame of the shot |
| `preview`, `final` | `out/MODE/SHOT-KEY10/0001.png` and so on, then `done.json` when the shot is complete |
| `preview`, `final` | `out/MODE/film.mp4`: H.264, AAC, captions. Only when every shot in the film is complete |

`KEY10` is the first 10 characters of the shot key. If `done.json` is there, skip the shot. This is what keeps the other shots identical after a change.
A shot with its own `look` ignores changes to the project style. Keep prior renders when changing shader code. Use a fresh job folder to compare a new renderer with a previous build.

**Progress.** Print one line for each event, starting with `ANIFORGE ` and followed by JSON. The app ignores every other line.

```text
ANIFORGE {"event": "shot", "shot": "shot_01", "frame": 12, "frames": 60}
ANIFORGE {"event": "shot_done", "shot": "shot_01", "reused": false}
ANIFORGE {"event": "film_done", "file": "out/preview/film.mp4"}
ANIFORGE {"event": "error", "message": "One clear sentence for the user."}
```

Exit code 0 means everything asked for is on disk.

**One character on its own.** The character screen needs a picture of one character:

```text
... --python aniforge/blender/render_job.py -- --character CHARACTER.json PICTURE.png
```

`CHARACTER.json` is one entry of `characters`, and may have a `style`. For an imported file, `source.file` is relative to the folder of `CHARACTER.json`.

## Values the Windows side fills in

`catalogue.json` has `null` where something must be measured: `clip` and `seconds` for the original 20 moves, and `contact` and `reach` for the 7 attacks. Eight additional procedural gestures have durations in the catalogue and need no external clip. In `parts`, set `verified` to `true` once an item has been loaded and its licence page is saved.
