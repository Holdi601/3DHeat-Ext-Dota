"""
The two programs this one was before 0.5.0: `heat3d-dota-maps` (this repository) and `heat3d-dota-replay`
(3DHeat-Ext-DotaReplay). Their settings files (`<data>/extractors/settings/<id>.json`, see app/paths.py)
are read once into this program's own when it has none yet, so an install keeps the Dota 2 folder its user
chose, the tasks' folders, automatic updates and the look. The old files are left as they are (an older
copy still installed keeps working).

Everything else they kept is shared already: the levels folder's `dota` folder and its extraction
manifest, the `matches/dota` folder, and the update check (one per repository).
"""

from __future__ import annotations

import json

from .app import paths

#: This program's id, and the ids of the programs it was before (the first one wins where both have a value).
TOOL_ID = "heat3d-dota"
OLD_IDS = ("heat3d-dota-maps", "heat3d-dota-replay")
#: From the first old id only: its updates came from this repository, the replay reader's from another one.
SAME_REPO_ONLY = ("skip_version",)


def _read(tool_id: str) -> dict:
    try:
        data = json.loads(paths.settings_file(tool_id).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def merged_old_settings() -> dict:
    """The old programs' settings as one: per game and per task the first old program's choice, else the other's."""
    out: dict = {}
    for i, old in enumerate(OLD_IDS):
        for key, value in _read(old).items():
            if i and key in SAME_REPO_ONLY:
                continue
            if isinstance(value, dict) and isinstance(out.get(key), dict):
                out[key] = {**value, **out[key]}
            elif key == "auto_update":
                out[key] = bool(out.get(key)) or bool(value)
            elif key not in out:
                out[key] = value
    return out


def adopt_old_settings() -> bool:
    """Write this program's settings from the old ones when it has none yet; True when it did."""
    try:
        new = paths.settings_file(TOOL_ID)
        if new.exists():
            return False
        data = merged_old_settings()
        if not data:
            return False
        new.parent.mkdir(parents=True, exist_ok=True)
        tmp = new.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
        tmp.replace(new)
        return True
    except OSError:  # settings are a convenience; without them the program finds the game itself
        return False
