"""
Dota 2's catalogue from your own install: heroes, units, items and abilities
with their names, roles, attributes and key numbers, in the viewer's catalogue
format (`3dheat-catalog`, version 1).

Read straight from `pak01_dir.vpk` (vpk.py; Source2Viewer's CLI when the package
cannot be read): `scripts/npc/heroes/*.txt` (one file per hero, its abilities in
its `AbilityDefinitions`), `scripts/npc/npc_units.txt`, `scripts/npc/items.txt`,
`scripts/npc/npc_abilities.txt` (the units' and shared abilities),
`scripts/npc/npc_ability_ids.txt` and the English names in
`resource/localization/abilities_english.txt`. Nothing is written but the
catalogue.
"""

from __future__ import annotations

import re
import struct
import subprocess
import tempfile
from pathlib import Path

from . import areas, kv

FORMAT = "3dheat-catalog"
GAME = "dota"

HERO_NUMBERS = {
    "StatusHealth": "health", "StatusMana": "mana", "ArmorPhysical": "armor", "MagicalResistance": "magicResist",
    "MovementSpeed": "moveSpeed", "MovementTurnRate": "turnRate", "AttackRange": "attackRange",
    "AttackDamageMin": "damageMin", "AttackDamageMax": "damageMax", "AttackRate": "attackRate",
    "AttributeBaseStrength": "strength", "AttributeBaseAgility": "agility", "AttributeBaseIntelligence": "intellect",
    "AttributeStrengthGain": "strengthGain", "AttributeAgilityGain": "agilityGain",
    "AttributeIntelligenceGain": "intellectGain", "VisionDaytimeRange": "visionDay", "VisionNighttimeRange": "visionNight",
    "ModelScale": "modelScale", "Complexity": "complexity",
}
UNIT_NUMBERS = {
    "StatusHealth": "health", "ArmorPhysical": "armor", "MovementSpeed": "moveSpeed", "AttackRange": "attackRange",
    "AttackDamageMin": "damageMin", "AttackDamageMax": "damageMax", "BountyGoldMin": "goldMin",
    "BountyGoldMax": "goldMax", "BountyXP": "xp", "Level": "level", "ModelScale": "modelScale",
}
ABILITY_NUMBERS = {
    "AbilityCooldown": "cooldown", "AbilityManaCost": "manaCost", "AbilityCastRange": "castRange",
    "AbilityCastPoint": "castPoint", "AbilityChannelTime": "channelTime", "AbilityDuration": "duration",
    "AbilityCharges": "charges", "AbilityChargeRestoreTime": "chargeRestore",
}
#: Words of an ability value's name that say it is a distance the effect reaches around a point.
RADIUS_WORDS = ("radius", "aoe")
#: Abilities no player sees: the talents, the empty slots and the base templates.
HIDDEN_ABILITY = ("special_bonus", "generic_hidden", "ability_base", "dota_base_ability", "dota_empty_ability")
#: The files the catalogue reads, by archive path (`scripts/npc/heroes/` is a folder of them).
WANTED = ["scripts/npc/heroes/", "scripts/npc/npc_units.txt", "scripts/npc/items.txt",
          "scripts/npc/npc_abilities.txt", "scripts/npc/npc_ability_ids.txt",
          "resource/localization/abilities_english.txt"]
ATTRIBUTE = {"DOTA_ATTRIBUTE_STRENGTH": "strength", "DOTA_ATTRIBUTE_AGILITY": "agility",
             "DOTA_ATTRIBUTE_INTELLECT": "intellect", "DOTA_ATTRIBUTE_ALL": "universal"}


def _number(text: str | None) -> float | int | None:
    if text is None:
        return None
    try:
        v = float(str(text).split()[0])
    except (ValueError, IndexError):
        return None
    return int(v) if v.is_integer() else round(v, 4)


def _numbers(entry: dict, base: dict, table: dict[str, str]) -> dict:
    out = {}
    for key, name in table.items():
        v = _number(entry.get(key, base.get(key)))
        if v is not None:
            out[name] = v
    return out


def _levels(text) -> float | int | list | None:
    """A value per level ("8 7 6 5") as a list, a single one (or the same at every level) as a number."""
    if isinstance(text, dict):
        text = text.get("value")
    if not isinstance(text, str):
        return None
    vals = [_number(w) for w in text.split()]
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    return vals[0] if len(set(vals)) == 1 else vals


def ability_radii(values: dict) -> dict:
    """The radii an ability's own values name, by the game's name for them, per level.

    `radius` is only said where it is plain which one is meant: the value is called just that, or it is the only
    one. With several (an inner and an outer one, a vision radius ...) they are all listed in `radii`, and no
    `radius` is given: a reader shows the place then, not a guessed circle.
    """
    found = {}
    for key, raw in values.items():
        if not any(w in key.lower().split("_") for w in RADIUS_WORDS):
            continue
        v = _levels(raw)
        if v is not None and all(x > 0 for x in (v if isinstance(v, list) else [v])):
            found[key] = v
    if not found:
        return {}
    plain = next((k for k in found if k.lower() in RADIUS_WORDS), None)
    if plain is None and len(found) == 1:
        plain = next(iter(found))
    out: dict = {"radii": found} if len(found) > 1 else {}
    if plain is not None:
        out["radius"] = found[plain]
    return out


def ability_ids(text: str) -> dict[str, int]:
    """`npc_ability_ids.txt`: every ability's number, by name."""
    out: dict[str, int] = {}

    def walk(d: dict) -> None:
        for k, v in d.items():
            if isinstance(v, dict):
                walk(v)
            elif k != "Version":
                n = _number(v)
                if isinstance(n, int):
                    out.setdefault(k, n)

    walk(kv.parse(text))
    return out


def _ability(aid: str, entry: dict, names: dict[str, str], ids: dict[str, int], owner: str, of: str) -> dict:
    """One ability's entry: its name, ultimate or not, who has it, its numbers per level."""
    values = entry.get("AbilityValues") if isinstance(entry.get("AbilityValues"), dict) else {}
    numbers: dict = {}
    for key, name in ABILITY_NUMBERS.items():
        v = _levels(entry.get(key, values.get(key)))
        if v is not None:
            numbers[name] = v
    radii = ability_radii(values)
    if "radius" in radii:
        numbers["radius"] = radii["radius"]
    behaviour = [b.strip().removeprefix("DOTA_ABILITY_BEHAVIOR_").lower()
                 for b in str(entry.get("AbilityBehavior", "")).split("|") if b.strip()]
    area, more = areas.area(values, behaviour, _levels)
    numbers.update(more)
    if area and area["shape"] == "circle":
        numbers["radius"] = area["radius"]
    elif area:
        numbers.pop("radius", None)
    if aid in ids:
        numbers["id"] = ids[aid]
    name = names.get(f"dota_tooltip_ability_{aid}".lower(), "") or aid.replace("_", " ").title()
    e = {"id": aid, "key": name, "kind": "ability", "name": name,
         "class": "ultimate" if entry.get("AbilityType") == "ABILITY_TYPE_ULTIMATE" else "basic",
         "group": of, "nation": "", "aliases": [aid], "owner": owner, "model": "", "numbers": numbers}
    if "radii" in radii:
        e["radii"] = radii["radii"]
    if area:
        e["area"] = area
    if behaviour:
        e["behaviour"] = behaviour
    damage = str(entry.get("AbilityUnitDamageType", "")).strip().removeprefix("DAMAGE_TYPE_").lower()
    if damage:
        e["damageType"] = damage
    return e


def unit_class(uid: str, entry: dict) -> str:
    """A unit's group, from its id and its base class."""
    base = (entry.get("BaseClass") or "").lower()
    for word, group in (("courier", "courier"), ("ward", "ward"), ("tower", "building"), ("barracks", "building"),
                        ("fort", "building"), ("_rax", "building"), ("filler", "building"), ("roshan", "roshan"), ("neutral", "neutral"), ("creep", "creep")):
        if word in uid or word in base:
            return group
    if entry.get("IsSummoned") == "1" or "summon" in uid:
        return "summon"
    return "unit"


def read_package(pak: Path) -> dict[str, str]:
    """The script and localisation files the catalogue needs, as text, by archive path, read from the package."""
    from .vpk import Vpk

    vpk = Vpk(pak)
    out = {}
    for name in vpk.names(suffix=".txt"):
        if any(name.startswith(w) if w.endswith("/") else name == w for w in WANTED):
            out[name] = vpk.read(name).decode("utf-8-sig", "replace")
    return out


def read_scripts(tool: Path, pak: Path, work: Path) -> dict[str, str]:
    """The script and localisation files the catalogue needs, as text, by archive path (with Source2Viewer)."""
    subprocess.run([str(tool), "-i", str(pak), "-f", ",".join(WANTED), "-o", str(work)],
                   capture_output=True, text=True, encoding="utf-8", errors="replace")
    return {f.relative_to(work).as_posix(): f.read_text("utf-8", "replace") for f in work.rglob("*.txt")}


def build_catalog(files: dict[str, str], *, game_build: str = "", source: str = "") -> dict:
    names = kv.tokens(files.get("resource/localization/abilities_english.txt", ""))
    items: list[dict] = []
    heroes: dict[str, dict] = {}
    base: dict = {}
    for path, text in sorted(files.items()):
        if not path.startswith("scripts/npc/heroes/"):
            continue
        for hid, entry in (kv.parse(text).get("DOTAHeroes") or {}).items():
            if not isinstance(entry, dict):
                continue
            if hid == "npc_dota_hero_base":
                base = entry
            else:
                heroes[hid] = entry
    ids = ability_ids(files.get("scripts/npc/npc_ability_ids.txt", ""))
    found: dict[str, dict] = {}
    for hid, entry in heroes.items():
        if entry.get("Enabled", base.get("Enabled")) == "0" and "HeroID" not in entry:
            continue
        # The hero's abilities: those in its slots, and the others it defines that the game gives a name.
        defined = entry.get("AbilityDefinitions") if isinstance(entry.get("AbilityDefinitions"), dict) else {}
        slots = [v for k, v in entry.items() if re.fullmatch(r"Ability\d+", k) and isinstance(v, str)]
        for aid in [*slots, *defined]:
            if aid and not aid.startswith(HIDDEN_ABILITY) and aid not in found and (
                    aid in slots or f"dota_tooltip_ability_{aid}".lower() in names):
                a = defined.get(aid)
                found[aid] = _ability(aid, a if isinstance(a, dict) else {}, names, ids, hid, "hero")
        short = hid.removeprefix("npc_dota_hero_")
        name = entry.get("workshop_guide_name") or names.get(hid, "") or short.replace("_", " ").title()
        abilities = [entry[k] for k in sorted((k for k in entry if re.fullmatch(r"Ability\d+", k)), key=lambda k: int(k[7:]))
                     if isinstance(entry[k], str) and entry[k] and not entry[k].startswith(("special_bonus", "generic_hidden"))]
        items.append({
            "id": hid, "key": name, "kind": "hero", "name": name,
            "class": ATTRIBUTE.get(entry.get("AttributePrimary", ""), ""),
            "group": entry.get("AttackCapabilities", "").replace("DOTA_UNIT_CAP_", "").replace("_ATTACK", "").lower(),
            "nation": "", "aliases": [short, name], "roles": [r for r in entry.get("Role", "").split(",") if r],
            "heroId": _number(entry.get("HeroID")), "abilities": abilities,
            "model": f"model-packs/{GAME}/{short}.glb",
            "numbers": _numbers(entry, base, HERO_NUMBERS),
        })
    units = kv.parse(files.get("scripts/npc/npc_units.txt", "")).get("DOTAUnits") or {}
    unit_base = units.get("npc_dota_units_base") or {}
    for uid, entry in units.items():
        if not isinstance(entry, dict) or uid == "npc_dota_units_base":
            continue
        name = names.get(uid.lower(), "") or uid.removeprefix("npc_dota_").replace("_", " ").title()
        items.append({
            "id": uid, "key": name, "kind": "unit", "name": name, "class": unit_class(uid, entry),
            "group": entry.get("BaseClass", ""), "nation": "", "aliases": [uid.removeprefix("npc_dota_")],
            "model": f"model-packs/{GAME}/{uid.removeprefix('npc_dota_')}.glb" if entry.get("Model") else "",
            "numbers": _numbers(entry, unit_base, UNIT_NUMBERS),
        })
    # The units' and shared abilities: those a unit has, and the others the game gives a name.
    shared = {k: v for k, v in (kv.parse(files.get("scripts/npc/npc_abilities.txt", "")).get("DOTAAbilities") or {}).items()
              if isinstance(v, dict)}
    used_by: dict[str, str] = {}
    for uid, entry in units.items():
        if isinstance(entry, dict):
            for k, v in entry.items():
                if re.fullmatch(r"Ability\d+", k) and isinstance(v, str) and v:
                    used_by.setdefault(v, uid)
    for aid, entry in shared.items():
        if aid in found or aid.startswith(HIDDEN_ABILITY) or aid.startswith("item_"):
            continue
        if aid in used_by or f"dota_tooltip_ability_{aid}".lower() in names:
            found[aid] = _ability(aid, entry, names, ids, used_by.get(aid, ""), "unit" if aid in used_by else "shared")
    items.extend(found.values())
    for iid, entry in (kv.parse(files.get("scripts/npc/items.txt", "")).get("DOTAAbilities") or {}).items():
        if not isinstance(entry, dict) or not iid.startswith("item_") or iid.startswith("item_recipe"):
            continue
        name = names.get(f"dota_tooltip_ability_{iid}".lower(), "")
        if not name:
            continue  # unnamed: internal and event items
        numbers = {k: v for k, v in (("cost", _number(entry.get("ItemCost"))), ("id", _number(entry.get("ID")))) if v is not None}
        items.append({
            "id": iid, "key": name, "kind": "item", "name": name,
            "class": "neutral" if entry.get("ItemIsNeutralDrop") == "1" or "ItemIsNeutralActiveDrop" in entry else "shop",
            "group": entry.get("ItemQuality", ""), "nation": "", "aliases": [iid.removeprefix("item_")],
            "model": "", "numbers": numbers,
        })
    return {"format": FORMAT, "version": 1, "game": GAME, "gameBuild": game_build, "source": source, "items": items}


def game_build(folder: Path) -> str:
    """The installed build, from `steam.inf`."""
    inf = folder / "steam.inf"
    if inf.is_file():
        m = re.search(r"ClientVersion=(\d+)", inf.read_text("utf-8", "replace"))
        if m:
            return m.group(1)
    return ""


def install_items(folder: Path) -> dict[str, list[str]]:
    """The ids the install's catalogue would list, by kind ("hero", "unit", "item", "ability"), from the package."""
    out: dict[str, list[str]] = {}
    for it in build_catalog(read_package(folder / "pak01_dir.vpk"))["items"]:
        out.setdefault(it["kind"], []).append(it["id"])
    return {k: sorted(v) for k, v in out.items()}


def write_catalog(folder: Path, tool: Path | None, out: Path, *, source: str) -> dict:
    """The catalogue from the package itself; Source2Viewer (`tool`) reads it when this cannot."""
    try:
        files = read_package(folder / "pak01_dir.vpk")
    except (OSError, ValueError, KeyError, struct.error):
        files = {}
    if not any(p.startswith("scripts/npc/heroes/") for p in files) and tool is not None:
        with tempfile.TemporaryDirectory() as tmp:
            files = read_scripts(tool, folder / "pak01_dir.vpk", Path(tmp))
    if not any(p.startswith("scripts/npc/heroes/") for p in files):
        raise RuntimeError("Source2Viewer read no hero scripts from pak01_dir.vpk")
    catalog = build_catalog(files, game_build=game_build(folder), source=source)
    import json

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(catalog, indent=1, ensure_ascii=False), encoding="utf-8")
    return catalog
