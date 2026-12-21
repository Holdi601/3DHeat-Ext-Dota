"""
What a hero does, as the game's scripts name it: which animation belongs to standing, running, attacking, being
stunned, dying and to each ability's cast and channel, when the blow or the spell comes off, and each ability's icon.
"""

from __future__ import annotations

import re

from . import vmdl

#: Clip name -> the activity the game plays.
STATES = {"idle": "ACT_DOTA_IDLE", "run": "ACT_DOTA_RUN", "attack": "ACT_DOTA_ATTACK", "stun": "ACT_DOTA_DISABLED",
          "death": "ACT_DOTA_DIE"}
#: Everybody's own: the town portal scroll's channel.
TELEPORT = ("channel:item_tpscroll", "ACT_DOTA_TELEPORT")
NO_ACTIVITY = re.compile(r"^(|ACT_INVALID|ACT_DOTA_NONE|NONE|0)$", re.I)
#: Abilities no player sees.
HIDDEN = ("special_bonus", "generic_hidden", "ability_base", "dota_base_ability", "dota_empty_ability")


def number(text) -> float | None:
    """The first number of a script value (its first level's)."""
    if isinstance(text, dict):
        text = text.get("value")
    try:
        return float(str(text).split()[0])
    except (ValueError, IndexError):
        return None


def abilities(entry: dict, shared: dict) -> dict[str, dict]:
    """A hero's or unit's abilities by id: the activities of cast and channel, the cast point (s), the icon."""
    own = entry.get("AbilityDefinitions") if isinstance(entry.get("AbilityDefinitions"), dict) else {}
    ids = [v for k, v in entry.items() if re.match(r"^Ability\d+$", k) and isinstance(v, str)] + list(own)
    out: dict[str, dict] = {}
    for aid in ids:
        if not aid or aid in out or aid.startswith(HIDDEN):
            continue
        d = own.get(aid) if isinstance(own.get(aid), dict) else shared.get(aid)
        if not isinstance(d, dict):
            continue
        values = d.get("AbilityValues") if isinstance(d.get("AbilityValues"), dict) else {}
        out[aid] = {"cast": str(d.get("AbilityCastAnimation", "")), "channel": str(d.get("AbilityChannelAnimation", "")),
                    "point": number(d.get("AbilityCastPoint", values.get("AbilityCastPoint"))),
                    "icon": str(d.get("AbilityTextureName") or aid)}
    return out


def clip_plan(info: vmdl.ModelInfo, doing: dict[str, dict], attack_point: float | None) -> dict[str, tuple[vmdl.Anim, float | None]]:
    """Clip name -> (the model's animation, seconds from its start to the hit or the spell going off, None where the
    scripts do not say). Only what the model has: nothing stands in for a missing one."""
    out: dict[str, tuple[vmdl.Anim, float | None]] = {}

    def put(name: str, activity: str, at: float | None = None) -> None:
        a = None if NO_ACTIVITY.match(activity) else info.play(activity)
        if a is not None:
            out[name] = (a, at)

    for name, activity in STATES.items():
        put(name, activity, attack_point if name == "attack" else None)
    if info.idle:
        out["idle"] = (next((a for a in info.anims if a.name == info.idle), vmdl.Anim(info.idle, loop=True)), None)
    for aid, a in doing.items():
        put(f"cast:{aid}", a["cast"], a["point"])
        put(f"channel:{aid}", a["channel"])
    put(*TELEPORT)
    return out


#: Heroes whose default weapon the game draws only while an ability gives it to them: Tiny's tree.
BARE_HANDED = {"npc_dota_hero_tiny"}
#: Where the game keeps the abilities' icons.
ICONS = "panorama/images/spellicons/"
ICON_SIDE = 96


def write_icons(folder, wanted: list[dict], fetch) -> dict[str, str]:
    """Every ability's icon as `icons/<name>.webp` beside the pack; ability id -> file. `fetch(names)` gives the
    decoded pictures (texture name -> path) of those the game has; an ability without one is left out."""
    from PIL import Image

    want = {aid: a["icon"].lower() for w in wanted for aid, a in w.get("abilities", {}).items()}
    have = fetch(sorted(set(want.values())))
    out: dict[str, str] = {}
    done: dict[str, str] = {}
    for aid, icon in sorted(want.items()):
        src = have.get(icon)
        if src is None:
            continue
        if icon not in done:
            name = f"icons/{re.sub(r'[^a-z0-9_-]', '_', icon)}.webp"
            (folder / "icons").mkdir(parents=True, exist_ok=True)
            with Image.open(src) as im:
                im.convert("RGB").resize((ICON_SIDE, ICON_SIDE), Image.LANCZOS).save(folder / name, quality=85, method=4)
            done[icon] = name
        out[aid] = done[icon]
    return out
