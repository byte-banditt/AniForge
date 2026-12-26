"""What is done, and the one thing to do next. The bar at the bottom of the window shows it. No window code in here."""

import math
import re
from typing import NamedTuple


class Step(NamedTuple):
    name: str
    page: str
    text: str
    button: str = ""


def without_look(project):
    from ..shared.formats import visible_ids
    needed = {name for shot in project["shots"] for name in visible_ids(shot, project["characters"])}
    return [c for c in project["characters"] if not c.get("source") and (not project["shots"] or c["id"] in needed)]


def done(store):
    """Which screens have nothing left to do."""
    project = store.project
    written = bool(project["shots"])
    return {"Idea": written, "Characters": written and not without_look(project),
            "Shots": written and not store.problems() and not store.lines_without_voice(), "Export": store.film_is_current()}


def next_step(store, has_key, has_blender):
    project = store.project
    key = Step("settings", "Settings", "Add your Sarvam API key. Sarvam writes the script and speaks the lines.", "Open Settings")
    if not project["shots"]:
        return Step("script", "Idea", "Describe a scene. Sarvam turns it into a script with characters and shots.", "Write the script") if has_key else key
    faceless = without_look(project)
    if faceless:
        names = " and ".join(c["name"] for c in faceless)
        return Step("characters", "Characters", f"{names} {'have' if len(faceless) > 1 else 'has'} no look yet.",
                    "Make missing characters" if len(faceless) > 1 else "Make this character") if has_key else key
    problems = store.problems()
    if problems:
        more = f" And {len(problems) - 1} more." if len(problems) > 1 else ""
        short = " is too short for " in problems[0]
        return Step("lengthen" if short else "problem", "Shots", in_words(project, problems[0]) + more, "Make the shot longer" if short else "Show me")
    silent, lines = store.lines_without_voice(), project["lines"]
    if silent:
        return Step("voices", "Export", f"{len(silent)} of {len(lines)} lines {'have' if len(silent) > 1 else 'has'} no voice yet.", "Make the voices") if has_key else key
    if store.film_is_current():
        return Step("watch", "Export", "Your film is up to date.", "Watch it")
    if not has_blender:
        return Step("settings", "Settings", "Blender draws the film, but it was not found on this computer.", "Open Settings")
    return Step("preview", "Export", "Everything is ready for a preview." if not store.film() else "The film is older than your last change.", "Render a preview")


def problem_shot(project, problem):
    """The shot that a problem is about, or None."""
    names = re.findall(r"[a-z][a-z0-9_]*", problem)
    for shot in project["shots"]:
        if shot["id"] in names:
            return shot["id"]
    return next((shot["id"] for shot in project["shots"] if shot.get("line") in names), None)


def in_words(project, problem):
    """The checks speak of shot_03 and line_02. The screens show numbers and names."""
    words = {shot["id"]: f"shot {number}" for number, shot in enumerate(project["shots"], 1)}
    names = {c["id"]: c["name"] for c in project["characters"]}
    words |= {line["id"]: f"the line of {names.get(line['who'], line['who'])}" for line in project["lines"]} | names
    text = re.sub(r"[a-z][a-z0-9_]*", lambda found: words.get(found[0], found[0]), problem)
    text = re.sub(r"\d+\.\d{2,}", lambda number: f"{math.ceil(float(number[0]) * 10) / 10:g}", text)
    return text[:1].upper() + text[1:]
