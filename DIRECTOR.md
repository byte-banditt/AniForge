# Local director on Windows

Start the existing desktop app with `.venv\Scripts\python.exe -m aniforge.app`. Set the Blender path in Settings. Use **Idea → Direct locally** for the interview. The original Sarvam script, Characters, Shots and Export tools keep their existing behavior. Direct locally has its own cut and render controls. Its shots do not replace the open screenplay.

## Try an original scene

Enter “Rin meets her brother on a rainy bridge. Rin glances away. He waves.” Pick a base look or let the director infer one. Each sentence or line suggests a beat. The local parser uses English cues and capitalized names. Check the inferred roles, set, movement and ending before accepting. Languages selected on Idea are kept per role. Quoted dialogue becomes provisional text. This path does not record or synthesize voices.

**Unlimited length** is the default for new projects. Both Direct locally and Write a new script can time a film from its story without a total duration cap. Uncheck it to set a maximum in seconds, including values above 60. Existing projects retain their saved numeric limit. In an existing local draft set `limit` to `null` in the production plan to remove a prior limit before approving. Long films use more shots. Free disk space, available memory, Blender's timeline and external services' request and budget limits still apply. Audio is mixed in windows with overlap so an entire feature-length waveform need not fit in RAM.

The interview saves completed answers. Choose an option, type an alternative, delegate one answer or delegate the rest. Close the window to pause. **Resume review** restores the last saved step. Starting again from the same Idea retains explicit answers. Use a fresh project for an unrelated film.

## Direct a cut

1. Review the plan and its assumptions. The JSON editor exposes cast designs, places and proposed shots. Edit the actual fields under `cast`, `places` and `shots` to revise the film. The story, choice summary and beat labels document intent. Changing labels alone does not rewrite the controls. Save revisions before approval.
2. **Approve plan and build boards** creates three posed drawings per shot and an H.264 animatic. Click a panel, pause, scrub or check continuity. Frame ranges in the continuity view have an exclusive end. Each shot lasts 24–192 frames. A film can contain any number of shots.
3. Adjust a shot's duration, camera or settings. **Keep total length** redistributes time to neighboring shots. Preview, compare before and after, then apply or discard. Changes to a cut require fresh approval. Use **Revise plan** for broader changes such as reordering shots or changing sets.
4. **Approve board and animatic** unlocks **Produce 1080p**. Interrupted shots retain finished PNGs. The renderer replays the simulation from the start of the shot when resuming. Movie assembly checks dimensions, frame rate and count before replacing the file.
5. Use **Open cuts and editable takes** to find the local evidence. In `.director/cuts/<key>` the approved plan, board, movie and job manifests are separate. Each final shot in `.director/job/out/final/<shot>-<key>/` has its own `take.blend` and `checks.json`. Save manual revisions as a separate file. The next automated job uses its plan and cache rather than the edited file.

## Controls and continuity

### Inspect maker actors

In **Idea → Direct locally → Production plan**, select a cast member and choose **Inspect actor and compare revisions**. Blender builds an editable `character.blend` and eight fixed views in the project's `.director/fittings` folder. Inspect the front, back, both sides and three-quarter A-pose, then the face at 0°, 45° and 80°. The fitting uses the base look and neutral lighting. A shot can change the pose, look, lighting, camera and prop state.

Edit the cast in the plan editor and inspect again. The comparison shows the earlier image, current image and absolute RGB difference for the same view. The count uses the original 600 × 600 pixels and a threshold of 8 out of 255 in any channel. Choose an earlier revision from the list. Revisions are grouped by actor ID, base look and renderer version. Even small lighting or surface changes can affect the count. Judge likeness visually. Inspection leaves the working plan and both approvals untouched.

Each maker's `fitting` object accepts these controls. Existing plans can add the object or use the defaults.

| Field | Default | Range | Effect |
|---|---:|---:|---|
| `orbit_flatness` | 0.68 | 0–0.8 | Flattens the eye sockets before eyelids and iris layers are drawn. Shot `correction` adjusts near and far eyes independently. |
| `spring` | 1 | 0–1 | Blends in damped motion of hair tips, scarf, cape and raincoat hem. Zero keeps the underlying movement. |
| `coat_ease_mm` | 22 | 10–55 | Extra room around a raincoat, in millimetres before actor scaling. Include `raincoat` in the cast description. |

The raincoat has front and back panels with matching side seam groups, separate sleeves, cuff groups and a clasp fitted to the chest. These are skinned meshes with procedural secondary motion. Check folds and clipping in extreme poses. The hand meshes have three editable shape keys per digit. In a catch the fingers close before the catcher takes the load. The pin gesture presses the brooch onto the recipient's collar and releases it. The lantern follows the lead's left hand.

Select a storyboard shot and open **Geometry checks**. Iris widths are projected spans before occlusion, in preview pixels. Contact reports count intersecting surface pairs and give the nearest sampled hand vertex to the partner hand, pin or lantern. A clear result can also mean the actors are out of reach. Check the gap and staging together. The analysis covers the participating meshes, and does not test every possible collision with clothing or scenery. Final-resolution measurements are in the corresponding take's `checks.json`.

Earlier director boards must be rebuilt and approved again for these changes. Saved films and old takes retain their own paths. Character Workshop builds and imported VRMs keep their existing workflows.

The implementation uses Blender and original geometry. Design references include [Anime Pilot](https://github.com/andrewtdiz/anime-pilot) for orbital surfaces, [Handcraft](https://github.com/kevintngo/handcraft) for phased grips, [GarmentCode](https://github.com/maria-korosteleva/GarmentCode) for fitted panels and [MintoTsukino](https://x.com/MintoTsukino/status/2136585583892082737) for matched-view review. No external add-on, model, reference artwork or motion library is required.

### Shot and world controls

- Shot IDs and cast IDs are stable. Set `visible`, `focus_on`, `marks`, `expressions`, `camera`, `look`, `actions`, `effects` and `dialogue` per shot. The existing catalogue lists camera, look, movement and expression names. New controls include `turn` in degrees, `gaze` from −1 to 1 and `correction` for the shot drawing. Performances include rest, turn, catch, pin and cross. For catch and pin, order the two visible actors with the initiator first. The lantern hand prop uses `"prop": "lantern"`.
- Keep the original set in `places`. Reference its ID in each shot. A lower `story_time` returns to an earlier state regardless of playback order. A shot's `local` overrides apply only to that shot. Weather supports rain and clear. Season supports summer, winter, spring and autumn. Damage replaces supported structural elements with rubble. Named set props use simple boxes with coordinates in metres.
- A permanent proposal looks like `{"place":"<place ID>","time":3,"change":{"damage":true,"objects":{"crate":[1,1,0.125]}}}`. It appears in the draft from time 3 onward. Remove the proposal to reject it. **Review permanent events** is a separate confirmation. **Approve assets for reuse** archives visible cast and set recipes independently. **Start next episode** creates a new draft with the same director series. Reuse is by identity, so use the same names and inspect designs. Overlapping drafts based on an older version must refresh before approval.
- The local maker searches its catalogue, sculpt controls and supported motion recipes. Six-wing designs test up to three hinge angles. Unrecognized terms need review. Optional manual lookup reads one fixed Blender documentation page with no project data. No downloaded script is run. Imported VRMs and voice work remain in the existing workflow.
- Rig, camera, face, hair, garment motion and Grease Pencil accents are editable. On the drawing mesh, muting the “Camera correction” shape keys restores the unadjusted facial drawing. Disable the shot's correction and regenerate to test a different angle. Procedural effects and material state may need additional baking for an identical standalone Blender re-render.
