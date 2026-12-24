"""Search everything that could be published for private strings.

Looks at: files Git would publish, every object in Git history, commit messages,
and any extra paths given (project folders, videos, reports). Media metadata is
covered because files are searched as raw bytes.
Prints where a secret is, never the secret itself. Exit code 1 means "do not push".
"""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aniforge import config  # noqa: E402

KEY_SHAPE = re.compile(rb"\bsk_[A-Za-z0-9]{8}_[A-Za-z0-9]{16,}\b")
PUBLIC_MODELS = {"bulbul:v3", "bulbul:v4-flash"}


def private_strings():
    found = {}
    if config.api_key():
        found["API key"] = config.api_key()
    if config.PREVIEW_FILE.exists():
        preview = json.loads(config.PREVIEW_FILE.read_text(encoding="utf-8"))
        if preview.get("model") and preview["model"] not in PUBLIC_MODELS:
            found["preview model name"] = preview["model"]
        for number, text in enumerate(preview.get("secret_strings", []), 1):
            if text:
                found[f"secret_strings #{number}"] = text
    return found


def search(name, data, private):
    hits = [f"{name}: {label}" for label, text in private.items() if text.encode() in data]
    if KEY_SHAPE.search(data):
        hits.append(f"{name}: something shaped like an API key")
    return hits


def git(*arguments, root=ROOT, stdin=None):
    return subprocess.run(["git", *arguments], cwd=root, input=stdin, capture_output=True, check=True).stdout


def scan(private, extra=(), root=ROOT):
    hits = []
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard", root=root).split(b"\0")
    for name in filter(None, names):
        path = root / name.decode()
        if path.is_file():
            hits += search(name.decode(), path.read_bytes(), private)

    objects = git("cat-file", "--batch-all-objects", "--batch-check=%(objectname) %(objecttype)", root=root)
    for line in objects.decode().splitlines():
        object_id, kind = line.split()
        if kind != "tree":
            hits += search(f"history {kind} {object_id[:10]}", git("cat-file", kind, object_id, root=root), private)

    for given in map(Path, extra):
        for path in [given] if given.is_file() else sorted(p for p in given.rglob("*") if p.is_file()):
            hits += search(str(path), path.read_bytes(), private)
    return hits


if __name__ == "__main__":
    private = private_strings()
    hits = scan(private, sys.argv[1:])
    for hit in hits:
        print("FOUND", hit)
    print(f"Searched for: {', '.join(private) or 'key-shaped text only'}. {len(hits)} problem(s).")
    sys.exit(1 if hits else 0)
