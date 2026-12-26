"""Rain, hits and the mix. Plain numpy, so no Blender is needed."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "aniforge/blender"))
import sounds  # noqa: E402
from moves import fight  # noqa: E402

RATE = sounds.RATE
REACTIONS = {name: move.get("reaction") for name, move in json.loads((ROOT / "aniforge/shared/catalogue.json").read_text(encoding="utf-8"))["moves"].items()}


def shot(*actions, first=0, frames=72, effects=()):
    return {"id": f"shot_{first}", "first_frame": first, "frames": frames, "seed": 7 + first, "effects": list(effects),
            "actions": [dict(zip(("who", "move", "start", "target"), action)) for action in actions]}


def film(*shots):
    return {"shots": list(shots), "frames": sum(one["frames"] for one in shots)}


def silence(job):
    return np.zeros(job["frames"] * RATE // 24)


def loud(sound, start, end):
    return np.sqrt((sound[round(start * RATE):round(end * RATE)] ** 2).mean())


def test_mix_windows_cover_a_long_film_with_context_at_each_join():
    job = film(*(shot(first=n * 72) for n in range(1200)))
    cursor = 0
    for start, stop, block in sounds.mix_windows(job):
        assert start == cursor < stop
        assert block["frames"] <= 32 * 24
        assert block["shots"][0]["first_frame"] == 0
        assert block["preroll"] >= min(start, 48)
        assert block["preroll"] + stop - start + min(job["frames"] - stop, 24) <= block["frames"]
        cursor = stop
    assert cursor == 3600 * 24


def test_a_hit_is_heard_on_its_frame_and_a_dodge_only_swings():
    hit, missed = shot(("a", "kick_high", .4, "b")), shot(("a", "kick_high", .4, "b"), ("b", "dodge", .6, None))
    (blow,), _ = fight(hit, REACTIONS)
    assert blow["hit"] and blow["reaction"] == "hit_heavy" and round(blow["time"] * 24) % 2 == 0
    track, air = (sounds.fight_track(film(one), REACTIONS, 3 * RATE) for one in (hit, missed))
    at = blow["time"]
    assert np.abs(track[:round((at - .2) * RATE)]).max() < 1e-9
    assert loud(track, at, at + .05) > 4 * loud(track, at - .03, at) and loud(track, at, at + .05) > 4 * loud(air, at, at + .05) and air.any()


def test_harder_blows_are_louder_and_a_block_is_softer():
    def top(move, *more):
        return np.abs(sounds.fight_track(film(shot(("a", move, .4, "b"), *more)), REACTIONS, 3 * RATE)).max()

    assert top("punch_jab", ("b", "block", .4, None)) < top("punch_jab") < top("kick_high") < top("final_blow") < 1


def test_two_hits_and_a_fall_follow_the_stops_of_the_picture():
    blows, falls = fight(shot(("a", "punch_heavy", 0, "b"), ("a", "final_blow", 1, "b")), REACTIONS)
    assert [round(blow["time"] * 24) for blow in blows] == [12, 44]  # the second one waits for the 4 still frames of the first
    assert falls == [pytest.approx(1.62 + 1.05 + 8 / 24)]
    assert fight(shot(("a", "punch_jab", 2.9, "b")), REACTIONS) == ([], [])  # it would land after the cut


def test_rain_only_where_it_rains_and_softer_under_speech():
    job = film(shot(frames=48), shot(first=48, frames=96, effects=["rain"]), shot(first=144, frames=72, effects=["rain_slow"]))
    voice = silence(job)
    spoken = [(3 * RATE, 4 * RATE)]
    rain = sounds.mix_down(job, voice, spoken, REACTIONS)
    assert rain.shape == (9 * RATE, 2) and not rain[:round(1.8 * RATE)].any() and np.array_equal(rain, sounds.mix_down(job, voice, spoken, REACTIONS))
    full, under, slow = loud(rain, 4.6, 5.6), loud(rain, 3.1, 3.9), loud(rain, 8, 8.2)
    assert .4 < under / full < .6 and slow < .75 * full and abs(rain[-1]).max() < 1e-4
    assert abs(np.corrcoef(rain[3 * RATE:5 * RATE].T)[0, 1]) < .1  # it comes from both sides


def test_the_mix_never_clips_and_leaves_a_quiet_voice_alone():
    job = film(shot(("a", "final_blow", .4, "b"), effects=["rain"]))
    tone = np.sin(np.arange(3 * RATE) * .05)
    assert np.abs(sounds.mix_down(job, tone, [], REACTIONS)).max() <= sounds.CEILING + 1e-9
    dry = film(shot())
    assert np.allclose(sounds.mix_down(dry, tone * .5, [], REACTIONS), tone[:, None] * .5 * sounds.VOICE)


def test_a_voice_may_be_one_frame_too_long_but_no_more():
    voice, frame = np.ones(RATE), RATE / 24
    assert sounds.trimmed(voice, RATE, frame) is voice
    cut = sounds.trimmed(voice, RATE - 1000, frame)
    assert len(cut) == RATE - 1000 and cut[-1] == 0 and cut[-1000] == 1 and voice.min() == 1
    assert sounds.trimmed(voice, RATE - 3000, frame) is None
