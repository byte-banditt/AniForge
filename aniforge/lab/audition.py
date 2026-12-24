"""Choosing the two film voices: three voices for each character, each saying one loud and one quiet film line.

    python -m aniforge.lab.audition                    public Flash voices
    python -m aniforge.lab.audition --model preview    the private model

Makes local/audition/<model>/index.html for the owners. Voices that exist already are not made again.
"""

import argparse
import html
import json
from pathlib import Path

from .. import config
from ..sarvam.budget import Ledger
from ..sarvam.client import Sarvam
from ..sarvam.voices import load_voice_model
from ..shared import formats
from ..voice.takes import make_take

# A shout means nothing if the voice is flat, so each character is heard at the loudest and at a quiet moment.
LINES = {"tara": ("line_04", "line_06"), "rudra": ("line_03", "line_08")}
VOICES = 3


def make(folder, sarvam):
    """Returns [{"who", "voice", "line", "take"}]. Saved after every request, so nothing is paid for twice."""
    film = json.loads((Path(formats.__file__).parent / "last_gate/project.json").read_text(encoding="utf-8"))
    film["main_film"] = False  # these are tries, so they must not use the credits kept for the film
    store = folder / "takes.json"
    takes = json.loads(store.read_text(encoding="utf-8")) if store.exists() else []
    done = {(t["voice"], t["line"]) for t in takes}
    for who, lines in LINES.items():
        character = next(c for c in film["characters"] if c["id"] == who)
        for voice in sarvam.voice.voices[character["language"]][:VOICES]:
            character["voices"] = {sarvam.voice.name: voice}
            for line in lines:
                if (voice, line) not in done:
                    takes.append({"who": who, "voice": voice, "line": line, "take": make_take(sarvam, folder, film, line)})
                    config.write_json(store, takes)
    return film, takes


def page(folder, film, takes):
    lines, names = {l["id"]: l for l in film["lines"]}, {c["id"]: c["name"] for c in film["characters"]}
    text = ["<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Choose the film voices</title>",
            "<style>:root{color-scheme:light dark}body{font:17px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem}"
            "table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.6rem;border-bottom:1px solid #8886;vertical-align:top}audio{width:15rem;max-width:100%}</style>",
            "<h1>Choose the film voices</h1><p>Pick one voice for each character, mostly by the loud line. Then set it in the app on the Characters screen. All voices are AI-generated.</p>"]
    for who, ids in LINES.items():
        heads = "".join(f"<th>{html.escape(lines[i]['text'])}<br><small>{lines[i]['direction']}: {html.escape(lines[i]['meaning'])}</small></th>" for i in ids)
        text.append(f"<h2>{html.escape(names[who])}</h2><table><tr><th>Voice</th>{heads}</tr>")
        for voice in dict.fromkeys(t["voice"] for t in takes if t["who"] == who):
            cells = ""
            for line in ids:
                take = next(t["take"] for t in takes if (t["voice"], t["line"]) == (voice, line))
                wrong = "" if take["check"]["ok"] else f"<br><small>Check the words: {html.escape(str(take['check']['heard']))}</small>"
                cells += f"<td><audio controls preload=none src='{html.escape(take['file'])}'></audio>{wrong}</td>"
            text.append(f"<tr><td>{html.escape(voice.replace('_', ' '))}</td>{cells}</tr>")
        text.append("</table>")
    path = folder / "index.html"
    path.write_text("\n".join(text), encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(description="Choosing the two film voices.")
    parser.add_argument("--model", choices=("flash", "preview"), default="flash")
    model = parser.parse_args().model
    before, folder = Ledger().summary()["spent"], config.LOCAL / "audition" / model
    film, takes = make(folder, Sarvam(voice_model=load_voice_model(model)))
    for t in takes:
        print(f"{t['who']:6} {t['voice']:28} {t['line']} {t['take']['seconds']:.2f} s  words {'ok' if t['take']['check']['ok'] else 'CHECK: ' + str(t['take']['check']['heard'])}")
    print(page(folder, film, takes))
    print(f"Cost now, by the price list: {Ledger().summary()['spent'] - before:.3f} credits.")


if __name__ == "__main__":
    main()
