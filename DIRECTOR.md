# Local director on Windows

Start the existing desktop app with `.venv\Scripts\python.exe -m aniforge.app`. Set the Blender path in Settings. Use **Idea → Direct locally** for the interview. The original Sarvam script, Characters, Shots and Export tools keep their existing behavior. Direct locally has its own cut and render controls. Its shots do not replace the open screenplay.

## Try an original scene

Enter “Rin meets her brother on a rainy bridge. Rin glances away. He waves.” Pick a base look or let the director infer one. The automatic timing switch applies to the local cut. Turn it off to use the existing seconds limit. Each sentence or line suggests a beat. The local parser uses English cues and capitalized names. Check the inferred roles, set, movement and ending before accepting. Languages selected on Idea are kept per role. Quoted dialogue becomes provisional text. This path does not record or synthesize voices.

The interview saves completed answers. Choose an option, type an alternative, delegate one answer or delegate the rest. Close the window to pause. **Resume review** restores the last saved step. Starting again from the same Idea retains explicit answers. Use a fresh project for an unrelated film.

## Direct a cut

1. Review the plan and its assumptions. The JSON editor exposes cast designs, places and proposed shots. Edit the actual fields under `cast`, `places` and `shots` to revise the film. The story, choice summary and beat labels document intent. Changing labels alone does not rewrite the controls. Save revisions before approval.
2. **Approve plan and build boards** creates three posed drawings per shot and an H.264 animatic. Click a panel, pause, scrub or check continuity. Frame ranges in the continuity view have an exclusive end. Each shot lasts 24–192 frames. A cut can run up to 60 seconds.
3. Adjust a shot's duration, camera or settings. **Keep total length** redistributes time to neighboring shots. Preview, compare before and after, then apply or discard. Changes to a cut require fresh approval. Use **Revise plan** for broader changes such as reordering shots or changing sets.
4. **Approve board and animatic** unlocks **Produce 1080p**. Interrupted shots retain finished PNGs. The renderer replays the simulation from the start of the shot when resuming. Movie assembly checks dimensions, frame rate and count before replacing the file.
5. Use **Open cuts and editable takes** to find the local evidence. In `.director/cuts/<key>` the approved plan, board, movie and job manifests are separate. Each final shot in `.director/job/out/final/<shot>-<key>/` has its own `take.blend` and `checks.json`. Save manual revisions as a separate file. The next automated job uses its plan and cache rather than the edited file.

## Controls and continuity

- Shot IDs and cast IDs are stable. Set `visible`, `focus_on`, `marks`, `expressions`, `camera`, `look`, `actions`, `effects` and `dialogue` per shot. The existing catalogue lists camera, look, movement and expression names. New controls include `turn` in degrees, `gaze` from −1 to 1 and `correction` for the shot drawing. Performances include rest, turn, catch, pin and cross. For catch and pin, order the two visible actors with the initiator first. The lantern hand prop uses `"prop": "lantern"`.
- Keep the original set in `places`. Reference its ID in each shot. A lower `story_time` returns to an earlier state regardless of playback order. A shot's `local` overrides apply only to that shot. Weather supports rain and clear. Season supports summer, winter, spring and autumn. Damage replaces supported structural elements with rubble. Named set props use simple boxes with coordinates in metres.
- A permanent proposal looks like `{"place":"<place ID>","time":3,"change":{"damage":true,"objects":{"crate":[1,1,0.125]}}}`. It appears in the draft from time 3 onward. Remove the proposal to reject it. **Review permanent events** is a separate confirmation. **Approve assets for reuse** archives visible cast and set recipes independently. **Start next episode** creates a new draft with the same director series. Reuse is by identity, so use the same names and inspect designs. Overlapping drafts based on an older version must refresh before approval.
- The local maker searches its catalogue, sculpt controls and supported motion recipes. Six-wing designs test up to three hinge angles. Unrecognized terms need review. Optional manual lookup reads one fixed Blender documentation page with no project data. No downloaded script is run. Imported VRMs and voice work remain in the existing workflow.
- Rig, camera, face, hair, garment motion and Grease Pencil accents are editable. On the drawing mesh, muting the “Camera correction” shape keys restores the unadjusted facial drawing. Disable the shot's correction and regenerate to test a different angle. Procedural effects and material state may need additional baking for an identical standalone Blender re-render.
