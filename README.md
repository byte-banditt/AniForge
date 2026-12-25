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

1. **Idea.** Describe the genre, cast and place. The director designs the cast and stages a scene. Use **Redesign location** to change the set while keeping the cast and script.
2. **Characters.** Make a character from its description, then change it by hand. Or import a `.vrm` file whose licence allows it. Use **Voice direction** to describe delivery. **Listen** casts the role and records its first line.
3. **Shots.** Change words, direction, camera, moves and effects. You can also ask for a change, such as "make this shot angrier". You see it before it is applied.
4. **Export.** Render a fast preview, then the final 1080p video. You see the pictures while Blender draws them. Watch the film here and save it where you want.

Shots and Export show the film as a strip: pictures, voices and moves, each as long as it lasts. Click a shot to choose it, or use the arrow keys. Drag the end of a shot to change its length. The **Length** field does the same.

If your system is set to show less motion, the app does not move by itself.

**File > Open The Last Gate** opens our own film as an example. **File > Open recent** lists your films. They are saved automatically in `AniForge` in your home folder.

## Sarvam models

| Model | Job |
|---|---|
| Saaras v4 | Writes down spoken ideas and changes, and checks the words of every made voice |
| Sarvam 105B | Writes the script and shots, designs the set and cast, directs voices, proposes changes |
| Bulbul v4 Flash, or Sarvam's latest TTS model | Speaks the lines |

The 700-credit local limit covers priced requests. Public installs use Flash. Preview access needs a private local configuration. Enter its credits per 1,000 characters in Settings. If the account owner explicitly enables account billing without a rate, speech is billed by Sarvam and counted separately in characters. The local limit cannot include those charges until you enter the rate. Check the Sarvam dashboard.

## Privacy and safety

- Sent to Sarvam: your recordings, ideas, scripts, character descriptions, and the made voices when their words are checked.
- Characters, pictures and videos stay on your computer.
- All voices are AI-generated.
- The app never runs code written by a model. Answers are checked against fixed lists before they are used.
- Blender always starts with automatic scripts disabled. `.blend` files are refused, because they can contain scripts.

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
