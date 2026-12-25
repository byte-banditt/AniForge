# AniForge

Speak an idea in an Indian language. Sarvam writes and voices a short anime scene, and Blender draws it on your own computer.

AniForge is a desktop app for Mac and Windows. You can change every line, voice, move and camera, and only the shots you changed are rendered again.

> **State of this copy** — The Mac app goes from an idea to a film with voices and captions. The renderer draws the same film on Mac and Windows. This branch adds Windows-tested director and character tools. Use the matching renderer for new projects. See the [Windows handoff](windows-handoff/README.md) for videos and reproducible checks, and [STATUS.md](STATUS.md) for the Mac report.

## Set up

You need Python 3.11 or newer, [Blender 5.3.1](https://www.blender.org/download/) and a [Sarvam](https://www.sarvam.ai/) API key. The samples open without a key.

Mac:

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
.venv/bin/python -m aniforge.app
```

Windows:

```bash
py -3 -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\python -m aniforge.app
```

Then open **Settings** in the app, save your API key and check that Blender was found. The key is kept in a `.env` file in this folder, which Git ignores.

## Use

The bar at the bottom always says what comes next. Its burning yellow button does it, whatever screen is open. So you can press only that button from an idea to a finished preview, and use the four screens to change things.

1. **Idea.** Describe the genre, mood, clothing, location and lighting. Let the director pick a base look or click a look to keep it. For one actor, choose **No second character**. **Silent film** tells the story through action without speech requests. Use **Redesign location** to change the set while keeping the cast and script.
2. **Characters.** Make a character from its description, then change it by hand. Or import a `.vrm` file whose licence allows it. Use **Voice direction** to describe delivery. **Listen** casts the role and records its first line.
3. **Shots.** Change words, direction, camera, moves and effects. You can also ask for a change, such as "make this shot angrier". You see it before it is applied. For feedback on a current render, choose **Review still** and confirm the picture. You can copy a suggestion into the change field, then use **Propose** to see the edit.
4. **Export.** Render a fast preview, then the final 1080p video. You see the pictures while Blender draws them. Watch the film here and save it where you want.

Shots and Export show the film as a strip: pictures, voices and moves, each as long as it lasts. Click a shot to choose it, or use the arrow keys. Drag the end of a shot to change its length. The **Length** field does the same.

If your system is set to show less motion, the app does not move by itself.

**File > Open The Last Gate** opens our own film as an example. **File > Open recent** lists your films. They are saved automatically in `AniForge` in your home folder.

## Character workshop

1. In **Characters**, select **Build from text or image**. You can start from an empty project or replace one actor. Give the actor a name and write a description, choose a PNG, JPEG or WebP image, or do both.
2. Set the correction limit to zero, one or two. **Send and build** authorizes this run. GLM designs the anatomy, appearance and moving parts. DeepSeek specifies a skeleton, materials and geometry. Blender constructs and skins the model locally, then renders four views. GLM reviews each version and can request a new plan until it approves or the limit is reached.
3. Compare versions and review notes. **Use this version** saves the plan. Cancel leaves the project alone. If a later revision fails, earlier complete renders remain available. A model verdict is advisory. Check the silhouette, joints and movement yourself.
4. A new actor in an empty project gets a three-second wave shot. To write a film around it, switch to **Idea**, keep the workshop roles selected and describe the action. Only roles within the chosen cast size carry forward. **Save Blender rig** rebuilds an editable, posed .blend file locally. The file contains a rig, not a baked film. Edits in Blender do not sync back into the project.

This workshop supports nonhuman silhouettes. It uses rigid skinning, up to 24 bones and 48 geometry instructions with optional mirrored copies. The model can specify individual vertices, triangles, curved sweeps, boxes and ellipsoids. Each actor still needs a body and a head. Single-image interpretation can miss depth, occluded details, clothing, joints and topology. Motion is adapted from the existing action set. A gesture may have no matching limb and detailed finger, leg contact and facial animation are limited. The regular maker and VRM imports remain available.

## Sarvam models

| Model | Job |
|---|---|
| Saaras v4 | Writes down spoken ideas and changes, and checks the words of every made voice |
| Sarvam 105B | Writes the script, translates lines and casts voices |
| GLM-5.3 Flash | Interprets briefs and reference images, designs characters, sets and lighting, reviews character views and individual stills |
| DeepSeek V4.1 Flash | Plans mesh geometry, joints and corrections, stages actions and camera moves, proposes edits |
| Bulbul v4 Flash, or Sarvam's latest TTS model | Speaks the lines |

The Token Factory option in **Settings** is on by default. Turn it off to use 105B alone for text planning and hide image review. Each request reserves credits at that model's input and output rates. A retry makes a separate reservation.

The 700-credit local limit covers priced requests. Public installs use Flash. Preview access needs a private local configuration. Enter its credits per 1,000 characters in Settings. If the account owner explicitly enables account billing without a rate, speech is billed by Sarvam and counted separately in characters. The local limit cannot include those charges until you enter the rate. Check the Sarvam dashboard.

## Privacy and safety

- Sent to Sarvam: your recordings, ideas, scripts, character descriptions, and the made voices when their words are checked.
- Workshop runs send the confirmed brief and optional reference to GLM. Each visual review sends a sheet of views, including the reference when supplied. DeepSeek gets text and construction data. Images are reduced to at most 768 pixels per side and re-encoded without the original metadata. The project stores the chosen plan and portrait without the reference file. A stop cannot reverse requests already sent.
- Blender files, textures, videos and project files stay local. **Review still** sends the single confirmed image to GLM. The app copies the pixels into a new PNG up to 768 pixels per side and omits the project text, file path, audio and original metadata. You can cancel before upload.
- All voices are AI-generated.
- The app never runs code written by a model. The app checks model answers against catalogues and numeric bounds before rendering.
- Blender always starts with automatic scripts disabled. `.blend` imports are refused because they can contain scripts. Workshop exports are built from a fresh scene.

## Art direction

The six starting looks support per-film ink and rim colours, lighting, shadows, saturation, glow and pose timing. Manga keeps a monochrome screen. Describe landmarks and the foreground, middle distance and skyline. The director can combine scenery layers and draw new silhouettes using a sequence of widths. Generated designs and dimensions are saved in the project for later shots.

For example, try a solo harbour dance in bright colours with auburn curls, teal jacket, yellow trousers and a goodbye wave. Then try a moonlit manga mystery with a pale bob, long dark coat, faceted ice and a startled reaction. Use **Silent film** for both.

The current renderer supports one location per project and up to two characters. The regular humanoid maker builds from rigged foundations and bounded shapes. Hair, garments and gestures have a finite set of starting forms. It can miss details or produce intersecting geometry. Casting uses available speaker IDs with directed delivery.

## For developers

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
git config core.hooksPath tools/hooks
```

The tests spend no credits. Those that start the real Blender take about 90 seconds; `-m "not blender"` leaves them out. The Git hook looks for keys and private names before every push.

| Folder | Content |
|---|---|
| `aniforge/shared/` | Project format, checks, job folder. [CONTRACT.md](aniforge/shared/CONTRACT.md) describes what the renderer receives and returns |
| `aniforge/app/` | The desktop app |
| `aniforge/blender/` | The renderer. [Its README](aniforge/blender/README.md) explains how it works |
| `aniforge/sarvam/` | Sarvam requests, credit limit, script writing |
| `aniforge/voice/` | Voice versions, word check, mouth shapes |
| `aniforge/lab/` | The voice test |

## Licences

No licence has been chosen for this code yet.

| Used | Licence |
|---|---|
| Qt for Python (PySide6) | LGPL 3.0 |
| NumPy | BSD 3-Clause |
| pytest, for tests only | MIT |
| sarvamai | See its package page |
| Blender, installed separately | GPL |
