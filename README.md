# Windows test package

`AniForge_Windows.zip` checks that Windows draws The Last Gate the same way as the Mac. It holds the code of commit `7ef7eb8`, the job, some Mac pictures and the Mac film. This branch only carries the package. Do not merge it into `main`.

1. Click `AniForge_Windows.zip` above, then the download button.
2. Right-click the ZIP file and choose **Extract All**. The test does not run from inside the ZIP file.
3. Install [Blender 5.3.1](https://www.blender.org/download/) if it is not there yet.
4. Open the unpacked folder `AniForge_Windows` and double-click `START.bat`. If Windows shows a blue warning, choose **More info**, then **Run anyway**. If Blender is not found, drag `blender.exe` onto `START.bat`.
5. Wait for the last line: `SAME JOB, SAME FILM` or `NOT THE SAME YET`. It takes about 3 minutes on the Mac, and the time on Windows is not known. You can stop and start again, finished pictures are kept.
6. Send the folder `result` back in both cases. You can upload it to this branch with **Add file > Upload files**.

The new film is `job\out\preview\film.mp4`, the Mac film is `mac\film.mp4`. No Sarvam key is needed.
