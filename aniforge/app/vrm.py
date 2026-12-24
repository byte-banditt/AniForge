"""First look at an imported character: type, size, bones, faces and licence.

Only the JSON part of the file is read. Nothing in the file is ever run.
"""

import json
import struct
from pathlib import Path

MAX_BYTES = 200 * 1024 * 1024
MAX_JSON = 50 * 1024 * 1024

BONES = {"hips", "spine", "head", "leftUpperArm", "leftLowerArm", "leftHand", "rightUpperArm", "rightLowerArm", "rightHand",
         "leftUpperLeg", "leftLowerLeg", "leftFoot", "rightUpperLeg", "rightLowerLeg", "rightFoot"}
# VRM 1.0 name: names used in older files
FACES = {"aa": {"a"}, "ih": {"i"}, "ou": {"u"}, "ee": {"e"}, "oh": {"o"}, "blink": {"blink"},
         "angry": {"angry"}, "sad": {"sorrow"}, "happy": {"joy"}}


class VrmError(ValueError):
    pass


def _read_json(path):
    path = Path(path)
    if path.suffix.lower() == ".blend":
        raise VrmError("Blender files are not accepted, because they can contain scripts. Export the character as .vrm instead.")
    if path.suffix.lower() != ".vrm":
        raise VrmError("Choose a .vrm file.")
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise VrmError(f"The file is larger than {MAX_BYTES // 1024 // 1024} MB.")
    with open(path, "rb") as file:
        header = file.read(20)
        if len(header) < 20 or header[:4] != b"glTF":
            raise VrmError("This is not a real .vrm file.")
        version, total, length, kind = struct.unpack("<IIII", header[4:])
        if version != 2 or total > size or kind != 0x4E4F534A or length > min(MAX_JSON, size - 20):
            raise VrmError("The .vrm file is damaged.")
        raw = file.read(length)
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        raise VrmError("The .vrm file is damaged.") from None
    if not isinstance(data, dict):
        raise VrmError("The .vrm file is damaged.")
    return data


def inspect(path):
    """{"version", "name", "missing_bones", "missing_faces", "licence": [(label, value)]}"""
    data = _read_json(path)
    extensions = data.get("extensions") or {}
    try:
        if "VRMC_vrm" in extensions:
            vrm, version = extensions["VRMC_vrm"], "1.0"
            meta, bones = vrm["meta"], set(vrm["humanoid"]["humanBones"])
            faces = {name.lower() for name in (vrm.get("expressions") or {}).get("preset") or {}}
            name = meta.get("name")
            wanted = {"Authors": "authors", "Licence": "licenseUrl", "More conditions": "otherLicenseUrl", "Who may use it": "avatarPermission", "Commercial use": "commercialUsage",
                      "Violent scenes": "allowExcessivelyViolentUsage", "Credit": "creditNotation", "Sharing": "allowRedistribution", "Changes": "modification"}
        elif "VRM" in extensions:
            vrm, version = extensions["VRM"], "0.x"
            meta, bones = vrm["meta"], {bone["bone"] for bone in vrm["humanoid"]["humanBones"]}
            faces = {(group.get("presetName") or "").lower() for group in (vrm.get("blendShapeMaster") or {}).get("blendShapeGroups") or []}
            name = meta.get("title")
            wanted = {"Author": "author", "Licence": "licenseName", "More conditions": "otherLicenseUrl", "Other permissions": "otherPermissionUrl", "Who may use it": "allowedUserName",
                      "Commercial use": "commercialUssageName", "Violent scenes": "violentUssageName"}
        else:
            raise VrmError("The file has no VRM character in it.")
        licence = [(label, _plain(meta[key])) for label, key in wanted.items() if meta.get(key) not in (None, "", [])]
    except (KeyError, TypeError, AttributeError):
        raise VrmError("The character data in this file is incomplete.") from None
    return {"version": version, "name": _plain(name or "")[:60], "missing_bones": sorted(BONES - bones),
            "missing_faces": [face for face, old in FACES.items() if not ({face} | old) & faces], "licence": licence}


def _plain(value):
    text = "yes" if value is True else "no" if value is False else ", ".join(map(str, value)) if isinstance(value, list) else str(value)
    return "".join(c for c in text if c.isprintable())[:300]
