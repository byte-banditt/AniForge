# Status

Updated 25 December 2026. Words used here: **works** (run for real), **failed**, **untested**.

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
| Project format, shot plan format, checks | Works, waiting for the Windows side to review `aniforge/shared/CONTRACT.md` |
| Sample job, with a test tone instead of a voice | Works on the Mac, untested on Windows |
| Catalogue | 20 moves and 12 cameras named. Clip, length, contact and reach are empty until the Windows side measures them |
