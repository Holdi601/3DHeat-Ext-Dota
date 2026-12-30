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
    slots = {v: int(k[7:]) for k, v in entry.items() if re.match(r"^Ability[1-6]$", k) and isinstance(v, str)}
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
                    "icon": str(d.get("AbilityTextureName") or aid), "slot": slots.get(aid),
                    "passive": "BEHAVIOR_PASSIVE" in str(d.get("AbilityBehavior", ""))}
    return out


#: Casts neither the scripts nor the model's names give, as matches play them (every cast of 15 matches of 2026).
SEEN = {
    "gyrocopter_call_down": "ACT_DOTA_OVERRIDE_ABILITY_4", "monkey_king_primal_spring": "ACT_DOTA_MK_SPRING_CAST",
    "monkey_king_wukongs_command": "ACT_DOTA_MK_FUR_ARMY", "tiny_toss_tree": "ACT_DOTA_CAST_ABILITY_4_END",
}


def by_the_models_names(info: vmdl.ModelInfo, doing: dict[str, dict]) -> dict[str, str]:
    """
    The cast activity of the abilities whose script names none, or one the model does not have (the game's code starts
    those), by the names the model itself gives its activities: after the ability (`ACT_DOTA_CAST_TORNADO` for
    `invoker_tornado`, `.._START` where it has several parts), else the script's own number as an override
    (`ACT_DOTA_OVERRIDE_ABILITY_1` for `ACT_DOTA_CAST_ABILITY_1`), else after its place on the hero's bar, where no
    script gives that activity to another, else as matches show it (`SEEN`). Nothing for one the model has no such
    name for.
    """
    has = {a.activity for a in info.anims}
    plain = {x.replace("_", ""): x for x in sorted(has, reverse=True)}
    given = {x for a in doing.values() for x in (a["cast"], a["channel"])}
    out: dict[str, str] = {}
    for aid, a in doing.items():
        silent = NO_ACTIVITY.match(a["cast"])
        if a.get("passive") or a["cast"] in has or silent and not NO_ACTIVITY.match(a["channel"]):
            continue
        words = aid.upper().split("_")
        names = [f"ACT_DOTA_{p}{'_'.join(words[k:])}" for k in range(len(words)) for p in ("CAST_", "CAST_ABILITY_", "")]
        names = [plain.get((n + e).replace("_", ""), n) for n in names for e in ("", "_START")]
        names = [n for n in names if n not in STATES.values() and n != TELEPORT[1] and len(n) > 13]
        if not silent:
            names.append(a["cast"].replace("_CAST_ABILITY_", "_OVERRIDE_ABILITY_"))
        elif a.get("slot"):
            names += [f"ACT_DOTA_CAST_ABILITY_{a['slot']}", f"ACT_DOTA_OVERRIDE_ABILITY_{a['slot']}"]
        names.append(SEEN.get(aid, ""))
        hit = next((n for n in names if n in has and n not in given), None)
        if hit:
            out[aid] = hit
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
    unnamed = by_the_models_names(info, doing)
    for aid, a in doing.items():
        put(f"cast:{aid}", unnamed.get(aid, a["cast"]), a["point"])
        put(f"channel:{aid}", a["channel"])
    put(*TELEPORT)
    return out


#: Heroes whose default weapon the game draws only while an ability gives it to them: Tiny's tree.
BARE_HANDED = {"npc_dota_hero_tiny"}
#: Where the game keeps the abilities' icons.
ICONS = "panorama/images/spellicons/"
#: ... and the items' (an icon name `items/<name>` is looked for here).
ITEM_ICONS = "panorama/images/"
ICON_SIDE = 96
#: What an ability or item without a picture in the game is shown with: a plain sign made here.
SIGN = "icons/_sign.webp"


def every_ability(files: dict[str, str]) -> dict[str, dict]:
    """Every ability and item the scripts define (the heroes' own, the shared ones, the items), by id: its icon's
    texture name and its kind - `item`, `toggle` (the game switches it on and off), else `ability`."""
    from . import kv

    out: dict[str, dict] = {}

    def take(entries: dict, item: bool) -> None:
        for aid, d in entries.items():
            if not isinstance(d, dict) or aid in out or aid.startswith(HIDDEN):
                continue
            texture = str(d.get("AbilityTextureName") or aid).lower()
            if item:
                texture = "items/" + texture.removeprefix("item_").removeprefix("recipe_")
            behaviour = str(d.get("AbilityBehavior", ""))
            out[aid] = {"icon": texture,
                        "kind": "item" if item else "toggle" if "DOTA_ABILITY_BEHAVIOR_TOGGLE" in behaviour else "ability"}

    for path, text in sorted(files.items()):
        if path.startswith("scripts/npc/heroes/"):
            for entry in (kv.parse(text).get("DOTAHeroes") or {}).values():
                if isinstance(entry, dict) and isinstance(entry.get("AbilityDefinitions"), dict):
                    take(entry["AbilityDefinitions"], False)
    take(kv.parse(files.get("scripts/npc/npc_abilities.txt", "")).get("DOTAAbilities") or {}, False)
    take(kv.parse(files.get("scripts/npc/items.txt", "")).get("DOTAAbilities") or {}, True)
    return out


def icon_kinds(wanted: list[dict], every: dict[str, dict]) -> dict[str, str]:
    """Ability id -> `item`, `toggle` or `map` (no hero's or unit's own: a lamp, a portal, a shrine), for the
    abilities that are not plain hero abilities."""
    owned = {aid for w in wanted for aid in w.get("abilities", {})}
    out = {}
    for aid, a in every.items():
        kind = a["kind"] if a["kind"] != "ability" else ("ability" if aid in owned else "map")
        if kind != "ability":
            out[aid] = kind
    return out


def write_sign(folder) -> str:
    """The plain sign: a grey disc with a light ring, drawn here."""
    from PIL import Image, ImageDraw

    n = ICON_SIDE * 2
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((6, 6, n - 6, n - 6), fill=(70, 74, 80, 255), outline=(205, 210, 215, 255), width=10)
    d.ellipse((n * 0.42, n * 0.42, n * 0.58, n * 0.58), fill=(205, 210, 215, 255))
    (folder / "icons").mkdir(parents=True, exist_ok=True)
    im.resize((ICON_SIDE, ICON_SIDE), Image.LANCZOS).save(folder / SIGN, quality=90, method=4)
    return SIGN


def write_icons(folder, wanted: list[dict], fetch, every: dict[str, dict] | None = None) -> dict[str, str]:
    """Every ability's and item's icon as `icons/<name>.webp` beside the pack; ability id -> file. `fetch(names)` gives
    the decoded pictures (texture name -> path) of those the game has. `every` (every_ability): the abilities and items
    besides the units' own; an id without a picture in the game gets the plain sign (SIGN)."""
    from PIL import Image

    want = {aid: a["icon"].lower() for w in wanted for aid, a in w.get("abilities", {}).items()}
    for aid, a in (every or {}).items():
        want.setdefault(aid, a["icon"])
    have = fetch(sorted(set(want.values())))
    out: dict[str, str] = {}
    done: dict[str, str] = {}
    for aid, icon in sorted(want.items()):
        src = have.get(icon)
        if src is None:
            if every is not None:
                out[aid] = done.get("") or done.setdefault("", write_sign(folder))
            continue
        if icon not in done:
            name = f"icons/{re.sub(r'[^a-z0-9_-]', '_', icon)}.webp"
            (folder / "icons").mkdir(parents=True, exist_ok=True)
            with Image.open(src) as im:
                im.convert("RGB").resize((ICON_SIDE, ICON_SIDE), Image.LANCZOS).save(folder / name, quality=85, method=4)
            done[icon] = name
        out[aid] = done[icon]
    if every is not None:  # what a cast with no icon of its own shows (an ability the scripts do not list)
        out["_sign"] = done.get("") or write_sign(folder)
    return out
