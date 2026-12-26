"""Joins the finished frames, the sound and the caption pictures into film.mp4."""

import json
import wave
from pathlib import Path

import aud
import bpy
import numpy as np

from look import no_notes, render_path
from sounds import RATE, mix_down

CATALOGUE = Path(__file__).resolve().parent.parent / "shared" / "catalogue.json"


def pictures(job, folder):
    """The caption pictures that the app drew: {shot id: file} and the title. Refuses missing or outdated ones.

    Blender cannot place Hindi and Marathi vowel signs correctly, so it never draws the words itself.
    """
    try:
        index = json.loads((folder / "captions" / "index.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        index = {}
    wanted = {shot["id"]: shot["caption"] for shot in job["shots"] if shot["caption"]}
    if any("title_card" in shot["effects"] for shot in job["shots"]):
        wanted["title"] = job["title"]
    found = {}
    for name, text in wanted.items():
        entry = index.get(name, {})
        file = (folder / "captions" / entry.get("file", "")).resolve()
        if entry.get("text") != text or index.get("resolution") != job["resolution"] or not file.is_file() or not file.is_relative_to(folder.resolve()):
            raise ValueError("The caption pictures are missing or out of date. Open the project in AniForge and start the render again. The finished shots are kept.")
        found[name] = file
    return found


def speech(shot, fps):
    """The frame of the film, counted from 0, on which the line of a shot starts."""
    return shot["first_frame"] + round(shot["line_start"] * fps)


def mix(job, folder, target):
    """Voices, rain and hits in one sound file. With a strip for each voice Blender needs five times as long to join the film."""
    spoken, total = [], np.zeros(round(job["frames"] / job["fps"] * RATE))
    for shot in job["shots"]:
        if shot["audio"]:
            voice = aud.Sound.file(str(folder / shot["audio"]["file"])).resample(RATE, 3).data().mean(1)
            start = round(speech(shot, job["fps"]) / job["fps"] * RATE)
            end = round((shot["first_frame"] + shot["frames"]) / job["fps"] * RATE)
            if start < 0 or start + len(voice) > min(end, len(total)):
                raise ValueError(f"{shot['id']}: the recorded line does not fit. Choose a shorter take or extend the shot.")
            total[start:start + len(voice)] += voice
            spoken.append((start, start + len(voice)))
    moves = json.loads(CATALOGUE.read_text(encoding="utf-8"))["moves"]
    total = mix_down(job, total, spoken, {name: move.get("reaction") for name, move in moves.items()})
    with wave.open(str(target), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes((total * 32767).astype("<i2").tobytes())


def make_film(job, folder, frames, target):
    """frames: {shot id: folder with 0001.png and so on}."""
    drawn = pictures(job, folder)
    scene = bpy.data.scenes.new("film")
    no_notes(scene)
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x, scene.render.resolution_y = job["resolution"]
    scene.render.resolution_percentage, scene.render.fps = 100, job["fps"]
    scene.frame_start, scene.frame_end = 1, job["frames"]
    strips = scene.sequence_editor_create().strips
    for shot in job["shots"]:
        first, length = shot["first_frame"] + 1, shot["frames"]
        picture = strips.new_image(shot["id"], str(frames[shot["id"]] / "0001.png"), 1, first, fit_method="ORIGINAL")
        for number in range(2, length + 1):
            if shot.get("board"):
                number = 1 if number <= length // 3 else length // 2 + 1 if number <= 2 * length // 3 else length
            picture.elements.append(f"{number:04d}.png")
        spoken = speech(shot, job["fps"]) + 1
        end = first + length
        if "title_card" in shot["effects"]:  # the title waits until the line is spoken, and then the caption goes
            start = min(spoken + round(shot["audio"]["seconds"] * job["fps"]) + 14, first + length * 2 // 3) if shot["audio"] else first
            title = strips.new_image("title", str(drawn["title"]), 4, start, fit_method="ORIGINAL")
            title.blend_type, title.frame_final_duration = "ALPHA_OVER", end - start
            for frame, seen in ((start, 0.0), (start + 14, 1.0)):
                title.blend_alpha = seen
                title.keyframe_insert("blend_alpha", frame=frame)
            end = start
        if shot["caption"] and end > spoken:
            words = strips.new_image(f"{shot['id']} caption", str(drawn[shot["id"]]), 3, spoken, fit_method="ORIGINAL")
            words.blend_type, words.frame_final_duration = "ALPHA_OVER", end - spoken
    sound = target.with_name("part.wav")
    mix(job, folder, sound)
    strips.new_sound("sound", str(sound), 2, 1)
    video = scene.render.ffmpeg
    scene.render.image_settings.media_type, scene.render.image_settings.file_format = "VIDEO", "FFMPEG"
    video.format, video.codec, video.constant_rate_factor, video.gopsize = "MPEG4", "H264", "HIGH", 24
    video.audio_codec, video.audio_bitrate, video.audio_mixrate = "AAC", 192, RATE
    scene.render.use_sequencer, scene.render.use_file_extension = True, False
    part = target.with_name("film.part.mp4")
    scene.render.filepath = render_path(part)
    bpy.ops.render.render(animation=True, scene=scene.name)
    bpy.data.scenes.remove(scene)
    if any("direction_notes" in shot for shot in job["shots"]):
        probe = bpy.data.scenes.new("Playback check")
        try:
            movie = probe.sequence_editor_create().strips.new_movie("Check", str(part), 1, 1)
            if (movie.frame_duration != job["frames"] or abs(movie.fps - job["fps"]) > .001
                    or [movie.elements[0].orig_width,movie.elements[0].orig_height] != job["resolution"]):
                raise ValueError("Encoded film differs from the reviewed cut.")
        finally:
            bpy.data.scenes.remove(probe)
    part.replace(target)
    sound.unlink()
