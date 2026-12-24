# The renderer

Turns a job folder into pictures and a film. The app starts it, and [CONTRACT.md](../shared/CONTRACT.md) says what goes in and what comes out.

| File | Content |
|---|---|
| `render_job.py` | Start, progress, errors, reuse of finished frames |
| `shoot.py` | One shot: who stands where, when a hit lands, every frame |
| `moves.py` | The 20 moves and the body of each voice direction. Plain Python |
| `people.py` | Skeleton solver, and the characters of the character maker: body, face, hair, cloth |
| `imported.py` | Characters from `.vrm` files, versions 0 and 1 |
| `stage.py` | Courtyard, 12 cameras, effects |
| `look.py` | Two flat tones, outlines, impact frames |
| `film.py` | Frames, voices and captions to `film.mp4` |

## How it works

- **Bodies move on every second frame, the camera on every frame.**
- **A pose says where hands and feet are**, not how joints bend. So one move fits every size, and also an imported character.
- **Every blow touches.** The attacker steps forward by the measured gap. A small fighter who cannot reach leaps. A block stops the blow at the hands, and a dodge makes it miss.
- **Both bodies stand still for 2 or 4 frames at a hit.** Then the other one reacts with the `reaction` from the catalogue.
- **Randomness comes only from the seed of the shot.** The same job gives the same picture files on the same computer.
- **A stopped render goes on** at the first missing frame.

## The characters are stand-ins

The CC0 models of the plan are not downloaded, because nobody has approved that yet. The bodies here are built from simple shapes by our own code. All parts, sliders and colours of the character maker work with them.

Imported `.vrm` files are read with Blender's own glTF importer, so the VRM add-on is not needed. Hair and skirts with their own bones follow stiffly, without swinging.

## For both people to agree

These need a change in `shared/`, so they are only proposals:

1. **Caption pictures.** Blender tears Hindi and Marathi letters apart, so the app draws the captions, and the renderer lays them over the film. The job folder gets `captions/index.json` and one picture for each line. Without them, a preview or final render stops at once and says why. Stills do not need them.
2. **Lengths of the moves** for `catalogue.json`. With `contact` filled in, the app can warn when a blow would land after the end of its shot. `reach` is not needed, because the renderer measures it.

| Move | `seconds` | `contact` |
|---|---|---|
| `idle` | 2.6 | |
| `guard` | 1.2 | |
| `walk` | 1.1 | |
| `run` | 0.56 | |
| `jump` | 1.1 | |
| `dodge` | 0.8 | |
| `block` | 1 | |
| `punch_jab` | 0.75 | 0.24 |
| `punch_cross` | 0.85 | 0.3 |
| `punch_heavy` | 1.2 | 0.46 |
| `kick_low` | 0.9 | 0.32 |
| `kick_high` | 1.1 | 0.42 |
| `kick_spin` | 1.3 | 0.56 |
| `final_blow` | 1.7 | 0.62 |
| `hit_light` | 0.7 | |
| `hit_heavy` | 1.1 | |
| `thrown_back` | 1 | |
| `knockdown` | 1.3 | |
| `get_up` | 3.2 | |
| `power_up` | 1.1 | |

## The same job on the other laptop

```bash
.venv/bin/python tools/pack_windows.py local/first_cut/last-gate local/AniForge_Windows.zip
```

This packs the committed code, the job and some of the Mac's pictures. On Windows, `START.bat` renders the job and `tools/same_job.py` compares the result: number of pictures, length and size of the film, sound, and the look of 67 pictures. A picture passes when at most 0.1 % of it looks different. That limit was measured on the Mac only, so look at `result/difference_1.png` before you trust a PROBLEM that is just above it.
