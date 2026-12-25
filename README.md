# Packages for the Windows laptop

This branch only carries packages and results. Do not merge it into `main`.

## Now: the final film

`AniForge_Final.zip` renders The Last Gate in 1920×1080, with the chosen voices, captions, rain and hits. It holds the code of commit `c627767`.

1. Click `AniForge_Final.zip` above, then the download button.
2. Right-click the ZIP file and choose **Extract All**, on a drive with 4 GB of free space. It does not run from inside the ZIP file.
3. Use the same [Blender 5.3.1](https://www.blender.org/download/) as before.
4. Plug in the charger, close the browser and other programs, and stop Windows from going to sleep.
5. Open the unpacked folder `AniForge_Final` and double-click `START.bat`. If Windows shows a blue warning, choose **More info**, then **Run anyway**. If Blender is not found, drag `blender.exe` onto `START.bat`.
6. Wait for the last line: `SAME JOB, SAME FILM` or `NOT THE SAME YET`. The Mac would need about 20 minutes. The time on Windows is not known. You can stop and start again, finished pictures are kept.
7. Watch `result\film.mp4` from start to end, with sound.
8. Send the folder `result` back in both cases. The film will have about 35 MB, and GitHub's website takes only 25 MB for each file. So use Git on this branch, or a private shared drive.

```powershell
git fetch origin
git switch windows-test-package
# copy the folder "result" into this checkout and name it "final_result"
git add final_result
git commit -m "Add the final film from Windows"
git push
```

Keep the folder `AniForge_Final` until the film is approved. If one shot changes later, only that shot is made again.

## Done: the test package

`AniForge_Windows.zip` checks that Windows draws The Last Gate the same way as the Mac. It holds the code of commit `7ef7eb8`, the job, some Mac pictures and the Mac film.

1. Click `AniForge_Windows.zip` above, then the download button.
2. Right-click the ZIP file and choose **Extract All**. The test does not run from inside the ZIP file.
3. Install [Blender 5.3.1](https://www.blender.org/download/) if it is not there yet.
4. Open the unpacked folder `AniForge_Windows` and double-click `START.bat`. If Windows shows a blue warning, choose **More info**, then **Run anyway**. If Blender is not found, drag `blender.exe` onto `START.bat`.
5. Wait for the last line: `SAME JOB, SAME FILM` or `NOT THE SAME YET`. It takes about 3 minutes on the Mac, and the time on Windows is not known. You can stop and start again, finished pictures are kept.
6. Send the folder `result` back in both cases. You can upload it to this branch with **Add file > Upload files**.

The new film is `job\out\preview\film.mp4`, the Mac film is `mac\film.mp4`. No Sarvam key is needed.
