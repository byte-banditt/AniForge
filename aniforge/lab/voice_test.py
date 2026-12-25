"""The voice test: can listeners hear the direction when the words give little help?

    python -m aniforge.lab.voice_test make --pilot      16 clips: 8 directions x 2 languages
    python -m aniforge.lab.voice_test make              the rest of the 64
    python -m aniforge.lab.voice_test check             Saaras writes down what each clip says
    python -m aniforge.lab.voice_test page hi-IN        one HTML file to give to a listener
    python -m aniforge.lab.voice_test report FILES...   counts from the listeners' answer files

Add --model preview for the private model. Everything is stored in local/voice_test/, which is never committed.
"""

import argparse
import base64
import json
import random
import statistics
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .. import config
from ..sarvam.budget import Ledger
from ..sarvam.client import Sarvam
from ..sarvam.voices import load_voice_model
from ..shared.formats import CATALOGUE, LANGUAGES
from ..voice.words import compare

DIRECTIONS = list(CATALOGUE["directions"])
# Drafts. A fluent speaker of each language must approve them before listeners hear the clips.
SENTENCES = {"hi-IN": "तुम यहाँ कैसे आए?", "mr-IN": "तू इथे कसा आलास?"}
# One female and one male voice for each language.
FLASH_VOICES = {"hi-IN": ["ishita_hi_social", "shubh_hi_stories_dramatic"], "mr-IN": ["ishita_mr_conversational", "mukul_mr_stories"]}
TAKES = 2


def folder(model):
    return config.LOCAL / "voice_test" / model


def load_manifest(model, voices=None):
    """The list of 64 clips. IDs are random, so they give nothing away to a listener."""
    path = folder(model) / "manifest.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    voices = voices or (FLASH_VOICES if model == "flash" else load_voice_model(model).voices)
    clips = [{"id": uuid.uuid4().hex[:12], "language": language, "speaker": voices[language][v], "direction": direction, "take": take + 1,
              "pilot": v == 0 and take == 0, "made": None}
             for language in SENTENCES for v in range(2) for direction in DIRECTIONS for take in range(TAKES)]
    manifest = {"test": uuid.uuid4().hex[:12], "model": model, "sentences": SENTENCES, "clips": clips}
    config.write_json(path, manifest)
    return manifest


def make(model, pilot, sarvam):
    """Makes the clips that do not exist yet. Safe to stop and start again."""
    manifest = load_manifest(model)
    for clip in manifest["clips"]:
        if clip["made"] or (pilot and not clip["pilot"]):
            continue
        clip["made"] = sarvam.speak(manifest["sentences"][clip["language"]], clip["language"], clip["speaker"], clip["direction"],
                                    strength=1.0, path=folder(model) / "clips" / f"{clip['id']}.wav", purpose="voice test")
        config.write_json(folder(model) / "manifest.json", manifest)
        print(f"{clip['language']} {clip['direction']:9} {clip['made']['seconds']:.2f} s", flush=True)
    return manifest


def check(model, sarvam):
    """Stores what Saaras hears in each clip. A clip with wrong words must be made again before listeners hear it."""
    manifest = load_manifest(model)
    clips = [c for c in manifest["clips"] if c["made"] and "words" not in c]

    def listen(clip):
        return sarvam.listen(folder(model) / "clips" / f"{clip['id']}.wav", clip["language"], purpose="voice test")[0]

    with ThreadPoolExecutor(4) as pool:
        for clip, heard in zip(clips, pool.map(listen, clips)):
            clip["words"] = heard
            config.write_json(folder(model) / "manifest.json", manifest)
    return manifest


def wrong_words(manifest, language):
    """Returns the number of clips that Saaras checked, and those with other words than the sentence."""
    checked = [c for c in manifest["clips"] if c["language"] == language and "words" in c]
    return len(checked), [c for c in checked if not compare(manifest["sentences"][language], c["words"])["ok"]]


def make_page(model, language):
    manifest = load_manifest(model)
    clips = [c for c in manifest["clips"] if c["language"] == language and c["made"]]
    if not clips:
        raise SystemExit("No clips yet. Run make first.")
    random.SystemRandom().shuffle(clips)  # the order in the file gives nothing away either
    data = {"test": manifest["test"], "language": language, "sentence": manifest["sentences"][language],
            "directions": [[d, CATALOGUE["directions"][d]["label"]] for d in DIRECTIONS],
            "clips": [{"id": c["id"], "audio": base64.b64encode((folder(model) / "clips" / f"{c['id']}.wav").read_bytes()).decode()} for c in clips]}
    template = Path(__file__).with_name("listen.html").read_text(encoding="utf-8")
    page = folder(model) / f"listen_{language}.html"
    # "<" is escaped so that no data can close the script element.
    page.write_text(template.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")).replace("LANGUAGE", LANGUAGES[language]), encoding="utf-8")
    return page, len(clips)


def count(manifest, files):
    """Only counts what listeners answered. Returns the results and the reasons for every answer left out."""
    clips = {c["id"]: c for c in manifest["clips"]}
    results = {language: {"listeners": set(), "heard": {d: Counter() for d in DIRECTIONS}} for language in manifest["sentences"]}
    left_out, seen = [], set()
    for path in files:
        answers = json.loads(Path(path).read_text(encoding="utf-8"))
        if answers.get("test") != manifest["test"]:
            left_out.append(f"{Path(path).name}: from a different test")
            continue
        for answer in answers["answers"]:
            clip, key = clips.get(answer.get("clip")), (answers["listener"], answer.get("clip"))
            if not clip or answer.get("heard") not in DIRECTIONS:
                left_out.append(f"{Path(path).name}: an answer that does not belong to this test")
            elif key in seen:
                left_out.append(f"{Path(path).name}: the same listener answered the same clip twice")
            else:
                seen.add(key)
                results[clip["language"]]["listeners"].add(answers["listener"])
                results[clip["language"]]["heard"][clip["direction"]][answer["heard"]] += 1
    return results, left_out


def report(manifest, files):
    results, left_out = count(manifest, files)
    text = ["# Voice test: direction recognition", "",
            "Question: can listeners hear the direction when the words give little help? Guessing would score about 12.5%.",
            "Rows are what was intended. Columns are what listeners heard. The voices are AI-generated.", ""]
    for language, result in results.items():
        made = sum(c["language"] == language and bool(c["made"]) for c in manifest["clips"])
        total = sum(sum(heard.values()) for heard in result["heard"].values())
        text += [f"## {LANGUAGES[language]}", "", f"Sentence: {manifest['sentences'][language]}",
                 f"Clips made: {made}. Listeners: {len(result['listeners'])}. Answers: {total}."]
        checked, wrong = wrong_words(manifest, language)
        text += [f"Words: Saaras heard the right sentence in {checked - len(wrong)} of {checked} checked clips.",
                 *[f"- {c['direction']}, clip {c['id']}: {c['words'] or 'nothing'}" for c in wrong], ""]
        if not total:
            text += ["No answers yet, so there is no score.", ""]
            continue
        right = sum(heard[d] for d, heard in result["heard"].items())
        text += [f"**Recognised: {right} of {total} ({100 * right / total:.0f}%)**", "",
                 "| Intended | " + " | ".join(DIRECTIONS) + " | Right |", "|---" * (len(DIRECTIONS) + 2) + "|"]
        for d, heard in result["heard"].items():
            n = sum(heard.values())
            text.append(f"| {d} | " + " | ".join(str(heard[h]) for h in DIRECTIONS) + f" | {f'{heard[d]} of {n}' if n else 'no answers'} |")
        text.append("")
    if left_out:
        text += ["## Answers left out", "", *[f"- {reason}: {n}" for reason, n in Counter(left_out).items()], ""]
    return "\n".join(text)


def main():
    parser = argparse.ArgumentParser(description="The voice test.")
    parser.add_argument("--model", choices=("flash", "preview"), default="flash")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("make").add_argument("--pilot", action="store_true")
    commands.add_parser("check")
    commands.add_parser("page").add_argument("language", choices=SENTENCES)
    commands.add_parser("report").add_argument("files", nargs="*")
    options = parser.parse_args()
    if options.command == "make":
        before = Ledger().summary()["spent"]
        manifest = make(options.model, options.pilot, Sarvam(voice_model=load_voice_model(options.model)))
        made = [c["made"]["seconds"] for c in manifest["clips"] if c["made"]]
        print(f"{len(made)} of {len(manifest['clips'])} clips exist. Average {statistics.mean(made):.2f} s. "
              f"Cost now, by the price list: {Ledger().summary()['spent'] - before:.3f} credits.")
    elif options.command == "check":
        before = Ledger().summary()["spent"]
        manifest = check(options.model, Sarvam(voice_model=load_voice_model(options.model)))
        for language in manifest["sentences"]:
            checked, wrong = wrong_words(manifest, language)
            print(f"{language}: right words in {checked - len(wrong)} of {checked}", *[f"{c['direction']} {c['id']}: {c['words']}" for c in wrong], sep="\n  ")
        print(f"Cost now, by the price list: {Ledger().summary()['spent'] - before:.3f} credits.")
    elif options.command == "page":
        print("%s (%d clips)" % make_page(options.model, options.language))
    else:
        path = folder(options.model) / "report.md"
        path.write_text(report(load_manifest(options.model), options.files), encoding="utf-8")
        print(path)


if __name__ == "__main__":
    main()
