# The renderer

Turns a job folder into pictures and a film. The app starts it, and [CONTRACT.md](../shared/CONTRACT.md) says what goes in and what comes out.

| File | Content |
|---|---|
| `render_job.py` | Start, progress, errors, reuse of finished frames |
| `shoot.py` | One shot: who stands where, when a hit lands, every frame |
| `moves.py` | The 28 moves for people, ten temperaments, and the body of each voice direction. Plain Python |
| `beasts.py` | The same 28 moves for bodies on four legs, birds and bodies without legs. Plain Python |
| `people.py` | Skeleton solver, and the characters of the character maker: body, face, hair, cloth |
| `detailed.py` | Designed people: 57 bones, drawn face, 8 hairstyles, 6 outfits, swinging hair and cloth |
| `creature.py` | Every other designed body: skin or shell, head, eyes, jaw, tail, and how it stands and strikes |
| `anatomy.py` | Joints and proportions for each kind of body and head. Plain Python |
| `features.py` | What people and creatures share: ears, horns, wings, tufts, strands |
| `machine.py` | Plates, joints and lights for robots and golems |
| `paint.py` | Two clean tones, crisp zones, coat patterns, coloured outlines |
| `sculpt.py` | The shape tools and the swinging strands. Plain numpy, no Blender |
| `imported.py` | Characters from `.vrm` files, versions 0 and 1 |
| `stage.py` | Procedural sets, courtyard, 12 cameras, effects |
| `look.py` | Cel shading, outlines, impact frames, compositing and ten anime styles |
| `sounds.py` | Rain, swings, hits and falls, calculated without sound files, and the mix with the voices. Plain Python |
| `film.py` | Frames, sound and captions to `film.mp4` |
| `probe_windows.py` | Regression checks for two real VRMs, voice length and literal output paths |

## How it works

- **The camera moves every frame.** Bodies hold a pose for one to three frames as directed, with a two-frame hold for combat and legacy scenes.
- **A pose says where hands and feet are**, not how joints bend. So one move fits every size, and also an imported character.
- **Every blow touches.** The attacker steps forward by the measured gap. A small fighter who cannot reach leaps. A block stops the blow at the hands, and a dodge makes it miss.
- **Both bodies stand still for 2 or 4 frames at a hit.** Then the other one reacts with the `reaction` from the catalogue.
- **Picture and sound share one rule for hits**, `fight` in `moves.py`. A hit sounds on the frame on which it lands, a block sounds softer, and a dodge leaves only the swing.
- **Rain is heard only in shots with a rain effect.** It gets half as loud while somebody speaks.
- **A shot look overrides the project style.** The `STYLES` entries in `look.py` control outlines, shadows and compositing. The four entries with bounce light also change maker geometry and atmospheric detail. The renderer rebuilds the scene when the look changes. `cel` changes nothing, so it stays the look of the main film.
- **Randomness comes only from the seed of the shot.** The same job gives the same picture files on the same computer.
- **A stopped render goes on** at the first missing frame.

## The characters are stand-ins

The maker builds stand-ins from simple shapes. Its parts, sliders and colours still use those shapes. Two approved [pixiv CC0 samples](../assets/pixiv/README.md) are available as complete imported characters for testing.

Imported `.vrm` files are read with Blender's own glTF importer, so the VRM add-on is not needed. Hair and skirts with their own bones follow stiffly, without swinging.

## Designed characters

The source type `design` is a list of choices in [design.py](../shared/design.py): kind of body, nearest animal, covering, markings, horns, wings, outfit, sizes, colours and temperament. A Sarvam model fills it in from the user's words or a picture. **The model writes no geometry and no code.** This folder sculpts, paints and rigs the body from the choices, in 1 to 3 seconds.

| `stance` | Examples | Skeleton |
|---|---|---|
| `person` | Humans, elves, demons, cat girls | Two legs, hands with 15 finger joints each |
| `upright` | Robots, golems, goblins, a panda who fights like a person | Two legs, simpler hands |
| `four_legs` | Wolf, lion, horse, elephant, dragon, robot dog | Four legs, spine, neck, tail |
| `bird` | Eagle, owl, crane, phoenix | Two legs, wings that fold |
| `serpent` | Snake, naga, eastern dragon | A curve of coils |
| `swimmer` | Fish, shark, whale | No legs, swims through the air |
| `floating` | Ghosts, spirits | No legs, two arms |

- **One solid.** Body and head are one shape, described by distances, and get one closed skin. Weights spread over that skin, so joints bend without gaps.
- **Every body knows every move.** The director's list stays the same. For a wolf a punch is a paw or a bite, for a snake a spinning kick is the tail.
- **Blows are aimed.** A long neck bends until the teeth are at the right height, a tail rises, a small fighter leaps. After the blow the smaller one steps out from under the larger one.
- **Temperament** (`manner`) changes stance, tempo, walk and idle gestures, never the moment of a hit.
- **A kick** loads, lifts the knee, snaps, stops at the hit, pulls back and sets the foot down. The hips turn first, the standing foot turns with them.
- **Known limits:** nothing is held in a hand, so no swords or staffs. Robots and floating bodies have simple hands. In the fastest blows up to 5 % of a leg may come through a coat for a few frames. The style `vivid` makes strong colours very strong.

`tests/test_design.py` builds twelve different creatures and measures soles, cloth and finger joints of a person in every move. `tests/test_renderer.py` lets designed people, walkers, birds, a robot, a snake and a ghost fight, and measures every blow.

## Windows checks

From the repository root with Blender 5.3.1 installed, run

```powershell
& 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe' --background --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 --python aniforge/blender/probe_windows.py
```

Use native Windows Qt when drawing the caption pictures. On the test laptop,
Qt's offscreen platform listed no fonts and rendered Hindi as boxes. The
Windows platform found Nirmala UI. Switching the Qt platform and regenerating
the caption images allowed Blender to reuse all three shots.

See [Windows results and contract review](STATUS.md).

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

3. **Names of the outfits** in `catalogue.json`. "Outfit 1" to "Outfit 4" tell neither the user nor Sarvam 105B what they look like. Asked for a long brown coat, 105B chose the short one 3 of 3 times. With these names it chose the long one 2 of 2 times, and the sleeveless top when asked for it.

| ID | `label` |
|---|---|
| `outfit_1` | Short coat, high boots |
| `outfit_2` | Long wide coat |
| `outfit_3` | Sleeveless top, trousers |
| `outfit_4` | Loose jacket, low boots |

## The same job on the other laptop

```bash
.venv/bin/python tools/pack_windows.py local/first_cut/last-gate local/AniForge_Windows.zip
```

This packs the committed code, the job and some of the Mac's pictures. On Windows, `START.bat` renders the job and `tools/same_job.py` compares the result: number of pictures, length and size of the film, sound, and the look of 67 pictures. A picture passes when at most 0.1 % of it looks different. That limit was measured on the Mac only, so look at `result/difference_1.png` before you trust a PROBLEM that is just above it.

The final film goes the same way:

```bash
.venv/bin/python tools/pack_windows.py local/first_cut/last-gate local/AniForge_Final.zip final
```

Its job is 1920×1080. Windows makes each picture as small as the Mac's preview before it compares them, so the Mac never draws the final film. Here at most 5 % of a picture may look different, because a shrunk picture has other edges. `result/film.mp4` is the final film.
