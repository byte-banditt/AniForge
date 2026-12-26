# Status

Updated 26 December 2026. Words used here: **works** (run for real), **failed**, **untested**.

## Designed characters and new fight movement, Mac side, 26 December

| Item | Result |
|---|---|
| Characters from words: people, animals, dragons, robots, spirits | Works through the app window. A Sarvam model picks the design, our own code sculpts, paints and rigs it. No character is made by hand. Both owners agreed to the new source type `design` in `shared/` |
| Eight plain requests to the real model | Works, 8 of 8 gave a usable design in 1.5 to 3 seconds. **A baby triceratops became a small dinosaur with a sail:** there is no neck frill and no nose horn in the list. A sword is reported as not available |
| Idea to preview film with such characters | Works, 4 ideas: leopard against robot, girl and dragon twice, a fight with kicks. Script, designs and voices took about 25 seconds, the pictures 2 to 5 minutes. The first run stopped at the last step, see below |
| Kicks and punches | Rebuilt: weight shift, raised knee, snap, stop, recoil, turning hips and standing foot. Lengths and moments of contact are unchanged, so script and sound still fit |
| Every blow touches | Works for people, four legs, birds, a snake, a ghost and a robot, against nothing, a block and a dodge. People: largest gap 0.6 cm. Creatures: under 5 cm in depth and 30 cm in height, because a head or a paw is large |
| Temperament | Ten kinds. They change stance, walk and idle gestures |
| Change by hand | Works. Every choice is a field on the Characters screen, with undo |
| Older drafts | A preview drawn with the old moves is drawn again. A final film keeps its pictures |
| Windows | **Untested** |
| Look | Judged only by the agent that made it. Neither owner has approved it |

**The Last Gate is unchanged as a file.** Rendering it again would show the new movement.

**Problems found and fixed:** a voice up to one frame longer than its shot passed the check in the app, but stopped the film at the end. A red dragon vanished in front of a red valley, so the set now turns to ash where it has the colour of a creature. The camera filmed whoever stood still while the other one roared. In the style `vivid` skin became orange.

**Still weak:** nothing can be held in a hand. City towers and power lines appear in places that should have none, because the model picks them for the set. Robots and spirits have simple hands. The free shapes of the workshop remain for things without a body plan.

## Windows character workshop

- Windows tests passed in groups with 208 non-renderer checks and 14 Blender checks, including the new workshop rig export. One Unix shell stand-in was skipped. The earlier 214-test run below predates the workshop.
- Tested GLM and DeepSeek with an original clockwork owl brief, then used its Blender render as the reference for a jade variant. The ledger estimated 2.12061 credits in total for these workshop runs. No speech requests were made.
- The first owl lacked a second eye. The builder now mirrors a lone eye when the design specifies a pair. Blender adds bridges at joint gaps. GLM flagged other differences, and revisions still missed some details. For the local Jade Clockwork example we manually removed a dark panel that covered the cream breast.
- Reopened the edited example in Blender 5.3.1 and verified 7 bones, 60 bound meshes and wing movement. The Windows app opened the saved project and offered playback of the 72-frame preview. The workshop exports a posed rig and uses rigid skinning. Accurate reconstruction from one image and general motion retargeting remain unverified.
- The optional `build` source requires the matching Windows branch renderer. Cross-platform review is pending.

## Windows director branch

- Windows regression run with Blender 5.3.1 passed 214 tests. One test using a Unix shell stand-in was skipped. Reopened both generated projects in the app and verified that each offers playback and an optional still review. A separate three-frame hold and custom profile rendered successfully.

- Token Factory is enabled by default on this branch. Two original silent prompts ran twice on Windows using Sarvam 105B, GLM-5.3 Flash and DeepSeek V4.1 Flash. The first renders exposed unwanted fiery auras, clenched waving hands, lost ice detail and missing harbour landmarks. The revised renderer adds articulated hands, separate trouser colours, profile meshes, faceted ice, sailboats and lighthouses.
- Blender 5.3.1 exported both revised scenes as 640×360 H.264 previews at 24 fps. The harbour comedy has 360 frames and the ice mystery has 357. Verified the frame counts, container durations, motion and absence of dialogue tracks in the render jobs. Both use a single actor and one location. These checks do not establish visual quality for arbitrary prompts.
- GLM reviewed one confirmed test still. DeepSeek proposed `drift_slight` to follow the wave. The test left the original shot intact. The local token ledger estimated 0.87385 credits for the new model tests, including the two design passes and the review and edit. No paid speech request was made in those tests.
- The new project fields and gestures require this branch's renderer. The shared format changes are local to this branch pending cross-platform review.

- Verified two original ideas with Sarvam 105B and rendered four Blender 5.3.1 stills on Windows. The two characters received the same name, but their dimensions, hair, wardrobe and environments differ. Revised the framing and removed unwanted rain, then rendered again. The two Flash lines passed the transcription check. Estimated total including retries was 0.6414 credits rounded up.
- A generated detail could collapse to a point. The director now omits invalid details and reports the omission. The maker still uses humanoid rigs, garment and hair foundations. It can miss visual details and produce intersecting accessories.
- Verified preview selection, account billing, tags, length bounds and price reconciliation offline. The preview speech model has not been tested live. Without a preview price, account-billed speech is tracked as characters outside the local credit total.
- Existing jobs without a setting use the courtyard. The new location and sculpt fields need matching app and renderer copies. Cross-platform comparison of these new designs is untested.

## G0 Checks, Mac side

| Check | Result |
|---|---|
| API key | Works, with Saaras v4, Sarvam 105B and Bulbul v4 Flash |
| 16 pilot clips | Works, made with public Flash. Not made with the preview model: its ID and tags are not on this Mac yet |
| Words in the pilot clips | Saaras heard the right words in 16 of 16 |
| Cost of a voice line | 0.03 credits for a 16-character line, by the price list. Not yet compared with the dashboard |
| Blender 5.3.1 from Python, hidden, with EEVEE | Works on the Mac |

**Problem found: Flash does not whisper.** Its "whisper" is quiet normal speech: 9 dB softer than neutral, but the voice still sounds in it as strongly as in neutral (periodicity 0.84 to 0.89 against 0.86 to 0.87). Nobody has listened to the clips yet.

## G1 Agreement

| Item | Result |
|---|---|
| Project format, shot plan format, checks | Works. The Windows side reviewed the contract and kept all IDs, see [its report](aniforge/blender/STATUS.md) |
| Sample job, with a test tone instead of a voice | Works on both. See G2 for the comparison |
| Catalogue | 20 moves and 12 cameras named. Clip, length, contact and reach are still empty. The renderer's README proposes lengths and contacts, and both sides must agree before they go in |

## GL One spoken line, Mac side

| Item | Result |
|---|---|
| Shouted Hindi line with mouth shapes, made from the app window | Works. 1.9 seconds, Saaras heard every word |
| All 8 film lines with Flash, as a job folder | Works. Every word check passed and every line fits its shot. The folder is `local/first_cut/last-gate/render`, which Git ignores, so copy it to the Windows laptop by hand. It is set to the final 1080p render and holds the captions. The preview is in `out/preview/film.mp4` |
| Mouth shapes on a face | Works. In the film file all 8 voices start exactly where their mouth movement starts. Nobody has judged how well lips and voice fit |

These are first takes with the default voices. Nobody has listened to them, and no Hindi or Marathi speaker has checked the lines.

## G2 Joining

| Item | Result |
|---|---|
| The app starts Blender, shows progress, reports the reason of a failure, stops it | Works on the Mac |
| First renderer, `aniforge/blender/` | Works on the Mac. On Windows it made the sample job, the same scene with two real characters, and The Last Gate. **G2 is done: the same job gives the same film on both computers** |
| The Last Gate on Windows 11, compared with the Mac | Works. 1080 pictures in 252 seconds, same film length and size, sound 0.9999 alike. 61 of 67 compared pictures have no visible difference, and the three worst differ in 1 pixel of 230,400. This is the 640×360 preview. The result is on the branch `windows-test-package` |
| Sample job, Windows film against Mac film | Same length, size and sound. In 51 compared pictures, one of every four, at most 0.19% of the pixels look different, half of the pictures stay under 0.02%. Pictures four frames apart differ by 5% or more. Measured on the compressed films, and the Mac used the caption pictures from Windows |
| Windows changes of 25 December, checked on the Mac | All 147 tests and the 3 checks in `aniforge/blender/probe_windows.py` pass. The 8 voices of the first cut pass the new check that a line fits its shot |
| Package for Windows, `local/AniForge_Windows.zip` | Works on the Mac from a freshly unpacked folder: 1080 pictures, 67 of 67 compared without a visible difference, 175 seconds. It notices missing shadows and a pose that is two frames late. It ran on the Windows laptop on 25 December. It is on the branch `windows-test-package` |
| The Last Gate as a preview, started by the app's own code | Works. 15 shots, 45 seconds, 640×360, H.264 and AAC, captions in Hindi and Marathi. 3 minutes 20 seconds on the M4. After a change to one shot of 3 seconds: 23 seconds |
| Every blow touches | Works. 126 fights: 7 attacks, both sides, 3 pairs of sizes, against nothing, a block and a dodge. The largest gap is 0.5 cm. The same with the pixiv characters: 84 fights, against each other and against one of ours, largest gap 0.2 cm |
| Every move, direction, camera and effect | Works. The camera stays in the courtyard and never jumps |
| Only changed shots are made again | Works. A stopped render goes on where it was, and gives the same files again |
| Final 1080p | Rendered on Windows, see G5 |

**The characters are stand-ins**, built from simple shapes by our own code. Two complete CC0 characters from pixiv are in `aniforge/assets/pixiv/`, added by the Windows side, and can be imported. The pictures were judged only by the agent that made them.

**Problems found and fixed**

- Blender tears Hindi and Marathi letters apart. The app draws the captions now, and the renderer lays them over the film.
- Small fighters missed the head of tall ones by up to 24 cm. They leap now.
- Blender hides the date and render time in every picture. This is switched off, also in the film.

**Not done:** swinging hair on imported characters. The hands of the maker's characters are always fists.

## G3 Characters, G4 Story and retake

| Item | Result |
|---|---|
| Window with Idea, Characters, Shots, Export and Settings | Works on the Mac. Tested without a screen, and opened once as a real window. The Mac side's owner used it by hand on 25 December, see the next row |
| First use by hand | **Got stuck.** An English character had no voice: the app offered 11 languages, but had voices for Hindi and Marathi only. Fixed: English, Bengali, Gujarati, Kannada, Punjabi, Tamil and Telugu have voices now. Each of the 22 new voices made a real clip, and Saaras heard the right words in all 21 that it checked. Malayalam and Odia are not offered, because Sarvam names no Flash voice for them. Punjabi and Tamil have men's voices only. The note about missing parts looked like an error and now says that you can go on. A copy of the owner's own story then became a preview film in 105 seconds |
| Spoken idea to finished preview video | Works, 3 of 3 times, in 104 to 115 seconds and for about 0.5 credits: 9 shots, 24 to 25 seconds, with voices, captions, rain and fights. A script pressed the app's own buttons, from "Record" to "Render a fast preview", and no code or file was edited. **The recording was a machine voice** given to the app in place of the microphone. Saaras heard the right words in all 15 lines. Nobody has judged the stories or listened to the voices |
| Anime style from the description | Works on the Mac. Six styles: cel-shaded, soft pastel, dark 90s, black-and-white manga, bold and vivid, neon night. Sarvam 105B picks the closest one from the idea: right for 8 of 8 ideas in English, Hindi and Marathi, two of them without any wish for a style. The user can change it on the Idea screen. **Only these six:** any other wish becomes the closest of them, and the app says which. Cel-shaded is the look of the approved film: all 15 stills of The Last Gate are the same files as before. Nobody has judged the five new looks yet, and they were not drawn on Windows |
| One wrong move corrected by hand | Works. The move was given to the other character on the Shots screen, and the new preview took 19 seconds instead of 98, because only that shot was rendered |
| Sarvam 105B writes a valid script | 10 of 10 ideas, 2.6 to 5.1 seconds each. Nobody has judged the stories |
| "Make this shot angrier" | Works. The line becomes angry, but the camera and strength stayed the same |
| Undo, versions of a line, a longer shot for longer speech | Works |
| Character parts from a description | Works. Wishes that are not in the list, such as a spear, are reported |
| Import of `.vrm`, versions 0 and 1 | Works, also with real characters from outside. Both pixiv characters were imported in the app window with its own buttons and licence question, drawn, and rendered as a preview of the sample: once both, once one of them with one of ours. They move, speak and fight. A script pressed the buttons and gave the file path, so the Mac's file dialog itself was not used |
| Look of Tara, Rudra, the first shot and the film's style | Approved on 25 December by the Mac side's owner, who reports that the Windows side approved too. Rudra has grey hair now, because he is the older teacher. His face still looks young. The sample scene keeps his dark hair |
| Tara and Rudra made in the app | Works, so G3 is done. A script typed both descriptions on the Characters screen. Sarvam 105B chose body, hair, extra pieces and Tara's sizes and outfit as approved. The rest was set with the app's own menu, sliders and colour dialog: 5 changes for Tara, 10 for Rudra. The parts, the pictures and all 15 shots are exactly the approved ones |
| 105B and the outfits | **Weak:** the list calls them only "Outfit 1" to "Outfit 4", so 105B gave Rudra the short coat instead of the long one, 3 of 3 times. With plain names it was right 2 of 2 times. See the proposal in `aniforge/blender/README.md` |
| Look of an imported face | **Not good yet:** in close-ups the shadow on the face has ragged edges around nose and mouth |
| Recording with the microphone | Untested |
| Character pictures, stills, preview | Work from the app window. Final video: see G2 |
| Install from the README | Works on this Mac in a fresh copy, all tests passed. Untested on another Mac |
| The app on Windows | Untested |

**Problem found and fixed: an imported character next to one of ours stopped the renderer.** Blender remade the bones of the imported one while ours was built. The fight test covers this pair now, and fails without the fix.

**Problems found in the first spoken film, and fixed.** The film was complete without an error, but these things in it were wrong:
- One of the three fights had a camera so close that the kick was not in the picture. The app now uses only cameras that show both fighters, and changes the camera between two fights.
- The script spoke of swords and a halberd, which the film cannot show. 105B is now told that they fight with bare hands: no weapon in 11 of 11 later scripts.
- 105B gave a character nearly white skin that nobody asked for. Without a wish, the skin keeps the normal colour now.
- While this was being fixed, one description no longer said man or woman, and a brother became a woman. Every description starts with that now: right for 14 of 14 characters since then.
- The first voice was chosen by language only, so a woman who speaks Marathi got a man's voice. It fits the body now. Measured pitch: 186 to 320 Hz for the women's voices, 100 to 152 Hz for the men's. One voice with a man's name, `advait_hi_character`, sounds high (241 Hz), but it is never the first choice.
- Once, one character attacked and blocked at the same time, and once two characters had the same name. The app now prevents both.
- Small ones: the project folder stayed "untitled", and "Rendering shot 9 of 9" stayed on the screen after the end. A story that failed its check twice would have shown a raw program error.

**Still weak:** the ending does not always follow the idea. In the last film the brother remembers, but nobody sees him give up. A second try or the Shots screen helps. Very dark eyes are drawn grey.

**Problem found and mostly fixed: 105B answers were cut off.** The JSON schema only limited what it could write, and the model was never shown it. With the schema in the text, 84 of 85 answers were complete. The app asks again when one is cut off, and that worked for the other one.

## G6 Voice test

| Item | Result |
|---|---|
| 64 clips with public Flash | Works. All 64 are different. Checked again on 25 December with the stricter word check: Saaras heard the right words in 64 of 64, and what it heard is now stored with the clips. 0.033 credits each |
| Listening pages, Hindi and Marathi, 32 clips each | Work in the built-in browser. All 32 Hindi clips were played (muted) and answered, the Marathi page was stopped early after 3. Both answer files were counted correctly, then thrown away |
| Report | **Not finished.** No listener has answered yet: 0 listeners, 0 answers, so there is no score. `local/voice_test/flash/report.md` holds the word check and waits for the answer files |
| Clips with the preview model | Not made. Its ID and tags are not on this Mac |

Average loudness of the 8 clips of each direction: whisper -22.0 dB, sad -15.9, fear -15.6, neutral -13.9, confused -13.7, happy -12.8, angry -10.3, shout -8.4.

The pages are `local/voice_test/flash/listen_hi-IN.html` and `listen_mr-IN.html`, about 5 MB each. A fluent speaker must approve the two test sentences before listeners hear them.

## G5 Film, prepared on the Mac side

| Item | Result |
|---|---|
| Voice auditions with Flash: 3 voices each for Tara and Rudra, one loud and one quiet line | Works, 12 of 12 had the right words. The Mac side's owner chose `ishita_hi_social` for Tara and `mukul_mr_stories` for Rudra on 25 December |
| Words of the 8 film lines | Approved by a fluent Hindi and a fluent Marathi speaker, as the Mac side's owner reports |
| Film voices with Flash | Works. Both voices were set on the Characters screen and the versions made on the Shots screen by a script that pressed the buttons. Three versions of each line, and Saaras heard the right words in all 24. The versions in use were chosen by measured loudness, pitch and length. The approved film holds one version of each line. `local/film_voices/listen.html` has all 24 |
| Preview of the film with these voices | Works. All 8 lines start within a millisecond of their place, none is cut off, and the lips follow the voice |
| Laugh in line 5, cough in line 6, whisper in line 2 | **Not in the voices.** Flash has no documented way to ask for a laugh or a cough, and its whisper is quiet normal speech |
| Captions in the first cut | The same words as the lines, 8 of 8 |
| Speech in the first cut | Ends inside its shot, 8 of 8 |
| Loudness of the whisper in the first cut | -16.9 dB, about as loud as the sad line (-15.7). At full strength the test clips are near -22 dB, so raise the strength of shot 3 and listen |
| Rain, hits and the sound mix | Works on the Mac, in every film the app makes. The plan gives sound to the Mac side, so nothing was left to agree. The sounds are calculated by our own code: no sound file, no download, no licence. In the 45-second film each of the 5 hits sounds on its own frame, and a harder blow is louder. The rain is 18 to 28 dB softer than each spoken line, and Saaras still heard the right words in 8 of 8 lines of the finished film. Nothing clips. The approved film holds this mix |
| Pictures after the change | The timing of hits moved into one rule for picture and sound. All 288 pictures of the 5 fight shots stayed exactly the same |
| Package for the final 1080p film, `AniForge_Final.zip` | Ready, on the branch `windows-test-package`. It holds the same job as the app's button "Save the job folder". Tested on the Mac from a freshly unpacked folder with 2 of the 15 shots: right size, sound and look. Two pictures of every shot were drawn in 1080p and looked at. On the Mac a picture takes about 1 second and 1.8 MB, so the film needs about 2 GB while it is made |
| The final 1080p film from Windows | Technically right. Windows made 1080 pictures in 604 seconds, and its own four checks passed. Checked again on the Mac: 1080 frames, 1920×1080, 24 per second, 45 seconds. Every frame, made as small as the preview, matches the Mac's preview: 1.6 % of a typical frame differs, 4.4 % at worst. No frame is missing, late or black. The sound has no shift and no clipping, and no line is cut off by the next shot. The film is `local/final_result/result/film.mp4` and is not in Git |
| Look of the final film | **Approved by both owners on 25 December**, as the Mac side's owner reports. The film stays as it is, with three weak spots that were shown before the approval: the title covers Rudra's mouth in shot 15, Rudra's own arm hides the punch in shot 7, and in shot 6 his guard hand goes into Tara's neck and later comes up to her mouth |
| Sounds that are not there | Steps, clothes, the glow of Tara's power, music. Nobody asked for them yet |

**Problem found and fixed: the word check missed a wrong word.** It only counted how many letters differ. So "ये आख़िरी बार है" (this is the last time) passed for "ये आख़िरी वार है" (this is the final blow), and करू passed for गुरू. Another consonant now counts as another word, while spellings such as गयी and गई still match. Of all 30 film clips made so far, 6 had a wrong word and were replaced, 5 of them in line 7. That may be the voice, or Saaras may write the more common phrase, so a person should listen to line 7 first. The 12 auditions pass the new check too. What Saaras heard in the 64 clips of the voice test was not kept, so those must be checked again before the report.

## Screens of the app

Walked through as a new user on 25 December, with pictures of every screen. No screen said what to do next, and several blocked the user without a reason.

| Part | Result |
|---|---|
| One next step | A bar at the bottom of every screen names the next step, and its button does it. Tested by pressing only this button: with the real Sarvam from a new idea to all 5 voices (16 seconds of waiting), and with the real Blender from a copy of a real project to a finished 23-second preview (95 seconds) |
| Reasons | A blocked video names every reason in words: "Shot 4 is too short for the line of Aarav", not `shot_04`. The button makes the shot longer |
| Characters | One button makes all characters and draws them. Voices have readable names and can be heard before they are used |
| Finished film | Still there after a restart. It can be moved through, saved elsewhere, and says when it is older than the last change |
| Smallest window, 1090 × 640 | Nothing is cut off at the side. A test measures every screen and every shot |
| **Fixed: the idea of one film replaced the idea of another** | Open film A, look at the Idea screen, go to another screen, open film B, close the app: film B then had the idea text of film A. Only this text was affected, not the script. The bug was in the pushed version before this one |
| **Fixed: two people in one description** | In that run 105B wrote the second man into the description of the first, and the note about missing parts then listed things that were there. Only the first person is kept now. Four of four answers after that named just the age as missing, which is right |
| **Fixed: tests saved into the user's film folder** | "New project" always used `~/AniForge`, also when the app was started with another folder. So test runs on this Mac left 7 films there. They were moved out, and a test now fails if it saves there |
| New look, 25 December | Dark, in the colours of our film. Our own film runs on the first screen, looks are chosen by picture, characters are shown as posters, and Shots and Export share a film strip. The design rules come from the skill `ui-ux-pro-max`, which is not part of this repository. No fonts or pictures from others were added: the trailer and pictures in `aniforge/app/art/` (3.6 MB) are our own renders of The Last Gate |
| Live pictures while Blender draws | Works with the real Blender: a 23-second preview in 95 seconds, and 29 seconds after one shot was made longer on the strip. The finished film then starts by itself |
| Speed | The window opens in 0.5 seconds. A redraw of a whole screen takes under 11 ms, a frame 3 ms. The trailer uses about a quarter of one processor core and stops when another screen or app is in front. Measured without a screen on the Mac |
| Less motion | The system setting is respected on the Mac and on Windows. The Mac part was tried with a test, not by changing the setting |
| Not tested | On Windows, and by a person who has not seen the app |

## Trying to break the app

| Try | Result |
|---|---|
| 4,750 random clicks and edits in 4 runs | No error. Saved file and window always agreed |
| Damaged project files | **Failed at first**: screens stopped working, and an ID such as `../x` was accepted, which could write outside the project folder. Fixed: a damaged project is refused and the damaged place is named. 6,095 damaged files after the fix, no error |
| 251,129 damaged `.vrm` files | Each was read or refused with a reason, no error |
| No internet, wrong API key | One clear sentence, nothing lost |
| Project folder deleted while open | The next change saves the project again. The voice files in it are gone |
| Unexpected error inside the app | Shows a message now. Before, a click seemed to do nothing |

This was done by the same agent that wrote the app. G7 still needs a fresh reviewer.

## Credits

23.7 of 700 used, counted by the app from the price list. Not yet compared with the Sarvam dashboard.

## Waiting for people

- Both sides: agree to the new proposal for outfit names in `aniforge/blender/README.md`.
- Both sides: write the first two proposals of `aniforge/blender/README.md` into `aniforge/shared/`. The Windows review supports both (caption pictures, lengths of the moves).
- Owner: preview model ID, tags, voices and price in `preview.local.json`, and approval of further downloads (VRM add-on, moves).
- Fluent speakers: approve the two test sentences of the voice test.
- Listeners: three per language for the voice test.
- Owner: a licence for this code, and approval before the repository becomes public. Blender's makers ask that published scripts which use its Python functions have a GPL-compatible licence, and `aniforge/blender/` does.
