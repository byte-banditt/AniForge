"""Rain, swings, hits and falls, and the final mix with the voices. Everything is calculated here, so no sound file needs a licence.

Plain Python and numpy, no Blender in here. The times come from `fight` in moves.py, which also moves the bodies.
"""

import numpy as np

from moves import FPS, fight

RATE = 48000
CEILING = .89  # -1 dB, because AAC can overshoot a little
VOICE = .85
RAIN, UNDER_SPEECH = .035, .5  # loudness of the rain, and how much of it stays while somebody speaks
POWER = {"punch_jab": .45, "punch_cross": .55, "kick_low": .5, "punch_heavy": .75, "kick_high": .75, "kick_spin": .85, "final_blow": 1.0}


def _band(random, count, low, high, tilt=0.0):
    """Noise between two frequencies, with soft edges and a loudness of 1. A negative tilt makes it darker."""
    f = np.fft.rfftfreq(count, 1 / RATE)
    shape = 1 / np.sqrt((1 + (low / np.maximum(f, 1e-3)) ** 6) * (1 + (f / high) ** 6)) * np.maximum(f / 1000, .02) ** tilt
    sound = np.fft.irfft(np.fft.rfft(random.standard_normal(count)) * shape, count)
    return sound / np.sqrt((sound ** 2).mean())


def _clock(seconds):
    return np.arange(round(seconds * RATE)) / RATE


def _thump(t, high, low, decay):
    """A drum: the pitch drops quickly while the sound fades."""
    pitch = low + (high - low) * np.exp(-t / .03)
    return np.sin(2 * np.pi * np.cumsum(pitch) / RATE) * np.exp(-t / decay)


def _peak(sound, top):
    fade = min(len(sound), round(.02 * RATE))
    sound[-fade:] *= np.linspace(1, 0, fade)
    return sound * top / np.abs(sound).max()


def swing(random, power):
    """Air, for .22 seconds. Loudest just before the blow lands, and higher at the end."""
    t, sound = _clock(.22), 0
    for low, high, when in ((300, 800, .10), (800, 1800, .14), (1800, 3800, .17)):
        sound = sound + _band(random, len(t), low, high) * np.exp(-((t - when) / .035) ** 2)
    return _peak(sound, .10 + .12 * power)


def strike(random, power, blocked):
    t = _clock(.25 + .45 * power)
    body = _thump(t, 230, 110, .05) * .5 if blocked else _thump(t, 190, 80 - 38 * power, .06 + .12 * power)
    slap = _band(random, len(t), *((500, 2600) if blocked else (250, 1800))) * np.exp(-t / (.025 + .035 * power))
    crack = _band(random, len(t), 1500, 8000) * np.exp(-t / (.006 + .012 * power))
    return _peak(np.tanh(1.8 * (body + .35 * slap + .30 * crack)), (.18 if blocked else .26) + .52 * power)


def fall(random, wet):
    t = _clock(.6)
    sound = _thump(t, 120, 46, .12) + .30 * _band(random, len(t), 120, 900) * np.exp(-t / .07)
    if wet:  # a splash
        sound = sound + .16 * _band(random, len(t), 1800, 9000) * np.minimum(1, t / .012) * np.exp(-t / .11)
    return _peak(np.tanh(1.4 * sound), .55)


def _put(track, sound, second):
    """Adds a sound that starts at this second. What lies outside the film is cut."""
    start = round(second * RATE)
    first, last = max(0, start), min(len(track), start + len(sound))
    if first < last:
        track[first:last] += sound[first - start:last - start]


def fight_track(job, reactions, count):
    """All swings, hits and falls, with a short echo from the walls of the courtyard."""
    track = np.zeros(count)
    for shot in job["shots"]:
        random, begin, length = np.random.default_rng(shot["seed"]), shot["first_frame"] / FPS, shot["frames"] / FPS
        blows, falls = fight(shot, reactions)
        for blow in blows:
            power = POWER[blow["action"]["move"]]
            if blow["time"] < length:
                _put(track, swing(random, power), begin + blow["time"] - .19)
                if blow["hit"]:
                    _put(track, strike(random, power, blow["answer"] == "block"), begin + blow["time"])
        for time in falls:
            if time < length:
                _put(track, fall(random, bool({"rain", "rain_slow"} & set(shot["effects"]))), begin + time)
    if track.any():
        t = _clock(.8)
        echo = _band(np.random.default_rng(1), len(t), 200, 3500) * np.exp(-t / .13) * (t > .012)
        size = count + len(echo)
        track += np.fft.irfft(np.fft.rfft(track, size) * np.fft.rfft(echo / np.sqrt((echo ** 2).sum()) * .09, size), size)[:count]
    return track


def rain_track(job, spoken, count):
    """Rain from two sides. It is heard only in shots with rain, sinks under speech, and in `rain_slow` it sinks away with the drops."""
    level, slow = np.zeros(count), np.zeros(count)
    for shot in job["shots"]:
        part = slice(round(shot["first_frame"] / FPS * RATE), round((shot["first_frame"] + shot["frames"]) / FPS * RATE))
        if {"rain", "rain_slow"} & set(shot["effects"]):
            level[part] = 1
        if "rain_slow" in shot["effects"]:
            slow[part] = np.linspace(0, 1, len(slow[part]))
    if not level.any():
        return np.zeros((count, 2))
    for start, end in spoken:
        level[max(0, start - round(.12 * RATE)):end + round(.12 * RATE)] *= UNDER_SPEECH
    wide = round(.2 * RATE)  # nothing jumps, not even at a cut or at the ends of the film
    total = np.cumsum(np.concatenate([np.zeros(wide), level, np.zeros(wide)]))
    level = (total[wide:] - total[:-wide])[wide // 2:wide // 2 + count] / wide
    last = min(count, round(.8 * RATE))
    level[-last:] *= np.linspace(1, 0, last)
    sides = []
    for side in range(2):
        random = np.random.default_rng([job["shots"][0]["seed"], side])
        bright, dark = _band(random, count, 350, 9000, -.5), _band(random, count, 120, 700, -.5)
        for start, pitch, loud in zip(random.integers(0, count, count * 40 // RATE), random.uniform(1800, 6500, count), random.lognormal(0, .5, count)):
            t = _clock(.012)  # single drops close by
            _put(bright, 1.6 * loud * np.sin(2 * np.pi * pitch * t) * np.exp(-t / .0025), start / RATE)
        sides.append(RAIN * level * (bright * (1 - slow) + .6 * dark * slow))
    return np.stack(sides, 1)


def _limit(sound):
    """Turns down only the moments that are too loud, 10 thousandths of a second at a time."""
    size = RATE // 100
    blocks = -(-len(sound) // size)
    top = np.pad(np.abs(sound).max(1), (0, blocks * size - len(sound))).reshape(blocks, size).max(1)
    gain = np.pad(np.minimum(1, CEILING / np.maximum(top, 1e-9)), 1, mode="edge")
    gain = np.minimum(np.minimum(gain[:-2], gain[1:-1]), gain[2:])
    return sound * np.interp(np.arange(len(sound)), (np.arange(blocks) + .5) * size, gain)[:, None]


def trimmed(voice, room, spare):
    """The voice if it fits into the room, cut with a short fade if it is at most `spare` too long, else None."""
    over = len(voice) - room
    if over <= 0:
        return voice
    if over > spare:
        return None
    voice = voice[:room].copy()
    fade = min(len(voice), round(.012 * RATE))
    voice[len(voice) - fade:] *= np.linspace(1, 0, fade)
    return voice


def mix_windows(job):
    """Mix whole shots in batches. Keep two seconds of decay and one shot of lookahead."""
    shots = job["shots"]
    begin = 0
    while begin < len(shots):
        start = shots[begin]["first_frame"]
        end = begin + 1
        while end < len(shots) and shots[end]["first_frame"] - start < 16 * FPS:
            end += 1
        stop = shots[end]["first_frame"] if end < len(shots) else job["frames"]
        left = begin
        while left and start - shots[left]["first_frame"] < 2 * FPS:
            left -= 1
        origin = shots[left]["first_frame"]
        window = [dict(s, first_frame=s["first_frame"] - origin) for s in shots[left:end + 1]]
        yield start, stop, dict(job, shots=window, frames=window[-1]["first_frame"] + window[-1]["frames"],
                                preroll=start - origin)
        begin = end


def mix_down(job, voices, spoken, reactions):
    """voices: one track as long as the film. spoken: (first, last) sample of each line. Returns left and right, from -1 to 1."""
    middle = voices * VOICE + fight_track(job, reactions, len(voices))
    return _limit(middle[:, None] + rain_track(job, spoken, len(voices)))
