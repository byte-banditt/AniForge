import math
import struct
import wave

import pytest

from aniforge.voice.mouth import CLOSED, loudness, mouth_track, visemes
from aniforge.voice.words import compare


def tone(path, parts, rate=24000):
    """parts: [(seconds, volume 0 to 1)]"""
    data = [v * 20000 * math.sin(2 * math.pi * 220 * n / rate) for s, v in parts for n in range(int(s * rate))]
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1), audio.setsampwidth(2), audio.setframerate(rate)
        audio.writeframes(struct.pack(f"<{len(data)}h", *map(int, data)))
    return path


def shapes(text):
    return [shape for shape, _ in visemes(text)]


def test_shapes_from_the_spec_table():
    assert [shapes(v) for v in ("आ", "का", "इ", "ई", "कि", "की")] == [["aa"], ["aa"], ["ih"], ["ih"], ["ih"], ["ih"]]
    assert [shapes(v) for v in ("ए", "ऐ", "के", "कै")] == [["ee"]] * 4
    assert [shapes(v) for v in ("उ", "ऊ", "कु", "कू", "ओ", "औ", "को", "कौ")] == [["ou"]] * 4 + [["oh"]] * 4
    assert visemes("अ") == [("aa", 1 / 3)]
    assert all(shapes(c + "ा") == [CLOSED, "aa"] for c in "पफबभम")


def test_two_shapes_halant_and_word_end():
    assert shapes("मैं") == [CLOSED, "ee"]
    assert shapes("क्या") == ["aa"]  # the halant removes the vowel of क
    assert shapes("तारा") == ["aa", "aa"]
    assert shapes("कमल") == ["aa", CLOSED, "aa"]  # no vowel after the last letter
    assert shapes("ज़ोर") == shapes("ज\u093cोर") == ["oh"]


def test_other_indic_scripts_work_too():
    assert shapes("ಮಾ") == shapes("மா") == shapes("మా") == [CLOSED, "aa"]


def test_silence_keeps_the_mouth_shut_and_speech_opens_it(tmp_path):
    clip = tone(tmp_path / "a.wav", [(0.5, 0), (1, 1), (0.5, 0)])
    track = mouth_track(clip, "तारा")
    opening = [max(values) for values in zip(*track["shapes"].values())]
    assert len(opening) == 48 and not any(opening[:11]) and not any(opening[37:]) and all(opening[13:35])


def test_total_silence_and_empty_text(tmp_path):
    clip = tone(tmp_path / "a.wav", [(1, 0)])
    assert not loudness(clip).any()
    assert not any(any(v) for v in mouth_track(clip, "तारा")["shapes"].values())
    assert not any(any(v) for v in mouth_track(tone(tmp_path / "b.wav", [(1, 1)]), "?!")["shapes"].values())


def test_lips_close_for_two_frames(tmp_path):
    track = mouth_track(tone(tmp_path / "a.wav", [(1, 1)]), "आमा")["shapes"]
    opening = [max(values) for values in zip(*track.values())]
    shut = [i for i, v in enumerate(opening) if v == 0]
    assert len(shut) >= 2 and shut[1] == shut[0] + 1 and opening[0] and opening[-1]


def test_word_check():
    assert compare("तो देखिए, मैंने क्या सीखा!", "तो देखिए मैंने क्या सीखा।")["score"] == 1
    assert compare("ये आख़िरी वार है!", "ये आखिरी वार है")["ok"]
    assert compare("मैं हार नहीं मानूँगी", "मैं हार नहीं मानूंगी")["ok"]
    wrong = compare("मैं हार नहीं मानूँगी", "मैं हार मानूँगी")
    assert wrong["missing"] == ["नहीं"] and not wrong["ok"]
    assert compare("", "")["ok"] and not compare("तारा", "")["ok"]


@pytest.mark.parametrize("written, heard, ok", [
    ("ये आख़िरी वार है!", "ये आखरी वार है।", True), ("ये आख़िरी वार है!", "ये आखरी बार है।", False),  # the last blow, the last time
    ("शाब्बास. आता तूच गुरू.", "शाब्बास, आता तूच गुरु।", True), ("शाब्बास. आता तूच गुरू.", "शाब्बास, आता तूच करू.", False),
    ("मी तुला लढायला शिकवलंय!", "मी तुला लढायला शिकवलं आहे.", True), ("मुझे आज वही हिन्दी किताब चाहिये", "मुझे आज वही हिंदी किताब चाहिए", True),
    ("वो कल शाम अपने घर गयी थी", "वो कल शाम अपने घर गई थी", True), ("Stop right there!", "stop right there", True),
    ("ये आख़िरी वार है!", "यह आखरी वार है।", True), ("वो वार था!", "वह वार था।", True),
])
def test_another_consonant_is_another_word(written, heard, ok):
    assert compare(written, heard)["ok"] is ok
