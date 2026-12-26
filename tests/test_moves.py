"""The moves are plain Python, so most of what they promise can be checked without Blender."""

import sys
from pathlib import Path

import pytest

from aniforge.shared.formats import CATALOGUE

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aniforge" / "blender"))
from moves import ATTACKS, BODIES, MANNERS, MOVES, REST, Part, freeze, sample, speak, speed  # noqa: E402


def test_every_move_and_direction_of_the_catalogue_exists():
    assert set(MOVES) == set(CATALOGUE["moves"])
    assert set(ATTACKS) == {name for name, move in CATALOGUE["moves"].items() if move["kind"] == "attack"}
    assert {direction["body"] for direction in CATALOGUE["directions"].values()} <= set(BODIES)


@pytest.mark.parametrize("name", MOVES)
def test_a_move_always_gives_a_whole_pose(name):
    for step in range(60):
        assert set(sample(name, step / 20)) == set(REST)
    assert set(speak(sample(name, .3), "lean_in", 1.0, 1.0)) == set(REST)


@pytest.mark.parametrize("manner", MANNERS)
@pytest.mark.parametrize("name", ["walk", "run"])
def test_feet_do_not_slide(name, manner):
    leg, step, seen = .9, 1 / 240, 0
    for n in range(int(MOVES[name]["seconds"] / 2 / step) - 1):
        a, b = sample(name, n * step, manner), sample(name, (n + 1) * step, manner)
        if a["lf"][2] == b["lf"][2] == 0:  # the left foot is on the ground
            seen += 1
            assert (b["lf"][1] - a["lf"][1]) * leg / step == pytest.approx(-speed(name, leg, manner), rel=1e-6)
    assert seen > 30


def test_every_temperament_stands_differently_but_strikes_the_same():
    looks = [tuple(sample("idle", t, manner)["lh"] for t in (0, 1)) for manner in MANNERS]
    assert len(set(looks)) == len(MANNERS)
    for manner in MANNERS:
        for name in MOVES:
            for step in range(40):
                assert set(sample(name, step / 16, manner)) == set(REST)
        for name in ATTACKS:
            contact = MOVES[name]["contact"]
            assert sample(name, contact, manner) == sample(name, contact)
        rounds = MANNERS[manner].get("idle", MOVES["idle"])["seconds"]
        assert sample("idle", 0, manner)["lh"] == pytest.approx(sample("idle", rounds - 1e-9, manner)["lh"], abs=1e-6)


def test_a_blow_starts_in_the_hips_and_lands_at_full_speed():
    for name in ATTACKS:
        move, step = MOVES[name], .01
        limb, contact = move["limb"], move["contact"]
        way = [sum((x - y) ** 2 for x, y in zip(sample(name, contact - n * step)[limb], sample(name, contact - (n + 1) * step)[limb])) ** .5 for n in range(12)]
        assert way[0] > .5 * max(way), name  # not braking before it lands
        assert sample(name, contact)[limb] == pytest.approx(dict(move["keys"])[contact][limb])
        assert sample(name, contact - .02)["hip_yaw"] == pytest.approx(dict(move["keys"])[contact]["hip_yaw"], abs=12), name  # the hips are there first


def test_a_hit_stops_time_and_then_time_goes_on():
    stops = [(1.0, .1), (2.0, .2)]
    assert [round(freeze(t, stops), 6) for t in (.5, 1.0, 1.05, 1.1, 1.5, 2.1, 2.2, 2.3, 3.0)] == [.5, 1.0, 1.0, 1.0, 1.4, 2.0, 2.0, 2.0, 2.7]


def test_walking_in_ends_at_the_place_and_nothing_jumps():
    part = Part("guard", .9, 4.0)
    part.add("run", 0)
    part.add("punch_jab", 1.2)
    part.add("hit_heavy", 2.4)
    part.settle()
    assert part.at(0)["fwd"] < -2 and part.at(1.2)["fwd"] == pytest.approx(0, abs=1e-6)
    places = [part.at(n / 24)["fwd"] for n in range(96)]
    assert max(abs(a - b) for a, b in zip(places, places[1:])) < .2


def test_hits_freeze_for_two_to_four_frames():
    assert all(MOVES[name]["stop"] in (2, 4) and MOVES[name]["contact"] < MOVES[name]["seconds"] for name in ATTACKS)


def test_gestures_have_distinct_poses_and_return_to_rest():
    poses = []
    for name, move in MOVES.items():
        if not move.get("gesture"):
            continue
        assert move["seconds"] == CATALOGUE["moves"][name]["seconds"]
        assert sample(name, 0) == REST
        for key, value in sample(name, move["seconds"]).items():
            assert value == pytest.approx(REST[key])
        pose = sample(name, .8)
        assert pose != REST and pose not in poses
        poses.append(pose)
    assert len(poses) == 8
