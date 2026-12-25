"""Makes the sample project, the sample job and the draft of the demo film.

The sample voice is a buzzing tone made here. It is not a Sarvam voice, needs no API key
and carries no rights questions. Run again after changing the formats.
"""

import array
import math
import shutil
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aniforge.config import write_json  # noqa: E402
from aniforge.shared import formats  # noqa: E402
from aniforge.shared.job import build_job, wav_seconds  # noqa: E402
from aniforge.voice.mouth import mouth_track  # noqa: E402

SHARED = ROOT / "aniforge" / "shared"
RATE = 24000


def buzz(path, seconds, pitch, syllables):
    """A tone that swells once for each syllable, like speech seen from far away."""
    samples = array.array("h")
    for n in range(int(seconds * RATE)):
        t = n / RATE
        swell = math.sin(math.pi * ((t / seconds * syllables) % 1)) ** 0.7
        tone = sum(math.sin(2 * math.pi * pitch * k * t) / k for k in range(1, 6))
        samples.append(int(9000 * swell * tone / 2))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(RATE)
        audio.writeframes(samples.tobytes())


def person(name, body, language, **parts):
    menu = formats.CATALOGUE["parts"]
    base = {"body": body, "hair": f"hair_{body}", "outfit": "outfit_1", "pieces": []}
    base |= {n: s["default"] for n, s in menu["sliders"].items()} | {n: c["default"] for n, c in menu["colours"].items()}
    return {"id": name.lower(), "name": name, "language": language, "description": "",
            "source": {"type": "maker", "parts": base | parts}}


TARA = person("Tara", "female", "hi-IN", hair_colour="#c9ced6", eye_colour="#8a2f2f", outfit_colour="#2d3a55",
              pieces=["scarf", "gloves"], piece_colour="#b3202c")
RUDRA = person("Rudra", "male", "mr-IN", outfit="outfit_2", hair_colour="#4a4a4f", eye_colour="#3b2a1c", height=1.08,
               build=1.08, outfit_colour="#4b3a2a", pieces=["cape", "shoulder_armour"], piece_colour="#3a3a40")
# Both owners chose grey hair for the film. The sample keeps the dark hair, because its films from Mac and Windows were compared.
FILM_RUDRA = {**RUDRA, "source": {**RUDRA["source"], "parts": RUDRA["source"]["parts"] | {"hair_colour": "#a3a3a6"}}}
LINES = [
    ("rudra", "neutral", None, "बाजूला हो, तारा.", "Step aside, Tara."),
    ("tara", "whisper", None, "नहीं, गुरुजी। आज नहीं।", "No, teacher. Not today."),
    ("rudra", "angry", None, "मी तुला लढायला शिकवलंय!", "I taught you to fight!"),
    ("tara", "shout", None, "तो देखिए, मैंने क्या सीखा!", "Then see what I learned!"),
    ("rudra", "happy", "laugh", "बस, एवढंच?", "Is that all?"),
    ("tara", "sad", "cough", "मैं... हार नहीं मानूँगी।", "I won't give up."),
    ("tara", "shout", None, "ये आख़िरी वार है!", "This is the final blow!"),
    ("rudra", "happy", None, "शाब्बास. आता तूच गुरू.", "Well done. Now you are the teacher."),
]


def line(number):
    who, direction, sound, text, meaning = LINES[number - 1]
    return {"id": f"line_{number:02}", "who": who, "direction": direction, "sound": sound, "text": text, "meaning": meaning}


def act(who, move, start, target=None):
    return {"who": who, "move": move, "start": start, "target": target}


def shot(number, seconds, camera, line_number=None, actions=(), effects=(), strength=0.6):
    return {"id": f"shot_{number:02}", "seconds": seconds, "camera": camera,
            "line": f"line_{line_number:02}" if line_number else None, "line_start": 0.25, "strength": strength,
            "actions": list(actions), "effects": ["rain", *effects]}


R, T = "rudra", "tara"
FILM = [
    # 0-8 s: rain, the two face each other
    shot(1, 2.5, "wide_two", None, [act(T, "guard", 0), act(R, "walk", 0)]),
    shot(2, 2.5, "fixed", 1, [act(R, "idle", 0)]),
    shot(3, 3.0, "push_in_slow", 2, [act(T, "guard", 0)]),
    # 8-14 s: close-ups
    shot(4, 3.0, "low_angle", 3, [act(R, "guard", 0)], strength=0.8),
    shot(5, 3.0, "snap_zoom", 4, [act(T, "power_up", 0)], ["shake_strong", "energy_glow"], strength=0.8),
    # 14-24 s: first exchange
    shot(6, 2.5, "low_side_track", None, [act(T, "run", 0), act(T, "punch_jab", 1.2, R)], ["speed_lines"]),
    shot(7, 2.5, "over_shoulder", None, [act(T, "punch_cross", 0.3, R), act(R, "block", 0.3)], ["dust", "shake_light"]),
    shot(8, 2.5, "low_side_track", None, [act(T, "kick_high", 0.4, R)], ["speed_lines", "impact_frame", "shake_strong"]),
    shot(9, 2.5, "wide_two", None, [act(R, "kick_spin", 0.4, T)], ["shock_ring", "dust", "shake_strong"]),
    # 24-31 s
    shot(10, 3.0, "push_in_gentle", 5, [act(R, "idle", 0)]),
    shot(11, 4.0, "pull_back_slow", 6, [act(T, "get_up", 0)]),
    # 31-38 s: the final blow, then silence
    shot(12, 2.5, "snap_zoom", 7, [act(T, "power_up", 0)], ["energy_glow", "shake_strong"], strength=1.0),
    shot(13, 2.0, "low_side_track", None, [act(T, "final_blow", 0.5, R)], ["speed_lines", "impact_frame", "shock_ring", "shake_strong"], strength=1.0),
    shot(14, 2.5, "wide_two", None, [act(R, "idle", 0), act(T, "guard", 0)], ["dust"]),
    # 38-45 s: the rain slows, title
    {**shot(15, 7.0, "push_in_gentle", 8, [act(R, "idle", 0), act(T, "idle", 0)]), "effects": ["rain_slow", "title_card"]},
]


def save(folder, project):
    problems = formats.check_project(project)
    if problems:
        raise SystemExit("\n".join(problems))
    write_json(folder / "project.json", project)


def main():
    film = formats.new_project("The Last Gate", seed=20261225)
    film.update(max_seconds=45.0, main_film=True, characters=[TARA, FILM_RUDRA], lines=[line(n) for n in range(1, 9)], shots=FILM,
                idea="A stone courtyard in heavy rain. Tara guards a gate. Rudra, her old teacher, has come to break it. He was testing her all along.")
    save(SHARED / "last_gate", film)

    folder = SHARED / "sample_project"
    shutil.rmtree(folder, ignore_errors=True)
    sample = formats.new_project("Sample: one shout, one kick", seed=7)
    spoken = []
    for number, seconds, pitch, syllables in ((2, 1.8, 210, 8), (4, 1.9, 260, 9)):
        entry = line(number)
        name = f"audio/{entry['id']}_test_tone.wav"
        buzz(folder / name, seconds, pitch, syllables)
        mouth = f"mouth/{entry['id']}_test_tone.json"
        write_json(folder / mouth, mouth_track(folder / name, entry["text"]))
        take = {"id": "test_tone", "file": name, "mouth": mouth, "seconds": round(wav_seconds(folder / name), 4),
                "model": "test tone, not a Sarvam voice", "speaker": ""}
        spoken.append({**entry, "takes": [take], "take": "test_tone"})
    sample.update(characters=[TARA, RUDRA], lines=spoken, shots=[FILM[2], FILM[4], FILM[7]],
                  idea="Tara whispers, then shouts, then kicks.")
    save(folder, sample)
    shutil.rmtree(SHARED / "sample_job", ignore_errors=True)
    build_job(folder, SHARED / "sample_job", "preview")


if __name__ == "__main__":
    main()
    print("Samples written.")
