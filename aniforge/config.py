"""Paths, the API key and local settings. Nothing here is ever committed."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = Path(os.environ.get("ANIFORGE_LOCAL", ROOT / "local"))
ENV_FILE = ROOT / ".env"
PREVIEW_FILE = ROOT / "preview.local.json"
SETTINGS_FILE = LOCAL / "settings.json"
LEDGER_FILE = LOCAL / "ledger.jsonl"
KEY_NAME = "SARVAM_API_KEY"

DEFAULT_BLENDER = {
    "darwin": "/Applications/Blender.app/Contents/MacOS/Blender",
    "win32": r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe",
}


def write_json(path, data):
    """Write through a temporary file, so a crash never leaves half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _env_lines():
    return ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []


def api_key():
    """The environment wins over .env. Returns "" when there is no key."""
    if os.environ.get(KEY_NAME):
        return os.environ[KEY_NAME].strip()
    for line in _env_lines():
        name, _, value = line.partition("=")
        if name.replace("export ", "").strip() == KEY_NAME:
            return value.strip().strip("\"'")
    return ""


def save_api_key(key):
    key = key.strip()
    if any(c.isspace() for c in key):
        raise ValueError("The API key must not contain spaces or line breaks.")
    kept = [l for l in _env_lines() if l.partition("=")[0].replace("export ", "").strip() != KEY_NAME]
    descriptor = os.open(ENV_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write("\n".join([*kept, f"{KEY_NAME}={key}"]) + "\n")


def settings():
    saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")) if SETTINGS_FILE.exists() else {}
    return {"blender": DEFAULT_BLENDER.get(sys.platform, "blender"), "voice_model": "flash", **saved}


def save_settings(**changes):
    write_json(SETTINGS_FILE, {**settings(), **changes})
