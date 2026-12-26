"""Story time is independent of playback order. Keep claims scoped to their owner."""
import hashlib
import json

from . import formats

KINDS = ("memory", "belief", "suspicion", "secret", "lie", "fear", "motive", "personality", "relationship", "appearance")
CHANGES = ("left eye patch", "right eye patch", "both eyes visible")


def time_of(project, shot):
    return shot.get("story_time", project.get("episode", 1) * 100 + next(
        (n for n, s in enumerate(project["shots"]) if s["id"] == shot["id"]), 0))


def basis(project):
    script = [{k: v for k, v in line.items() if k not in ("takes", "take", "previous_takes")} for line in project["lines"]]
    data = [project.get("revision", 0), project.get("episode", 1), project.get("history", []), project["idea"], project["shots"], script,
            sorted(c["id"] for c in project["characters"])]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def valid(event):
    return (isinstance(event, dict) and formats.is_id(event.get("actor")) and formats.is_number(event.get("time"))
            and event.get("kind") in KINDS and all(isinstance(event.get(k), str) and 0 < len(event[k].strip()) <= 400
                                                   for k in ("topic", "value"))
            and (event["kind"] != "appearance" or event["value"] in CHANGES))


def propose(project, events):
    actors = {c["id"] for c in project["characters"]}
    proposals = list(project.get("proposals", []))
    for event in events:
        if not valid(event) or event["actor"] not in actors:
            raise ValueError("Check the event, actor and story time.")
        if event not in project.get("history", []) and not any(p["event"] == event for p in proposals):
            proposals.append(dict(event=event, basis=basis(project), accepted=False))
    return dict(project, proposals=proposals)


def review(project, proposal, accept):
    if proposal not in project.get("proposals", []) or proposal["basis"] != basis(project):
        raise ValueError("This suggestion is stale. Review the current scene again.")
    pending = [p for p in project["proposals"] if p != proposal]
    if accept:
        pending.append(dict(proposal, accepted=True))
    return dict(project, proposals=pending)


def approved(project):
    history = list(project.get("history", []))
    for proposal in project.get("proposals", []):
        if proposal["accepted"]:
            if (proposal["basis"] != basis(project) or not valid(proposal["event"])
                    or proposal["event"]["actor"] not in {actor["id"] for actor in project["characters"]}):
                raise ValueError("An event needs a fresh review.")
            if proposal["event"] not in history:
                history.append(proposal["event"])
    return history


def knowledge(project, actor, when, *, draft=False):
    events = approved(project) if draft else project.get("history", [])
    state = {}
    for event in sorted(events, key=lambda e: e["time"]):
        if event["actor"] == actor and event["time"] <= when:
            key = (event["kind"], event["topic"].casefold())
            state[key] = event
    return list(state.values())


def actor_for_shot(project, shot, actor):
    events = knowledge(project, actor["id"], time_of(project, shot), draft=True)
    changes = [e for e in events if e["kind"] == "appearance"]
    if not changes or changes[-1]["value"] == "both eyes visible":
        return actor
    return dict(actor, eye_patch=changes[-1]["value"].split()[0])


def conflicts(project, event):
    prior = knowledge(project, event["actor"], event["time"])
    return [e for e in prior if e["topic"].casefold() == event["topic"].casefold() and e["value"] != event["value"]]
