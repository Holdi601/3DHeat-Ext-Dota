"""
The ground an ability covers, from its own values in the game's scripts: a circle, a line (a wave, a hook, a shot), a
cone. A number is only taken from a value whose name says what it is, and `keys` says which value that was; an ability
whose values leave open which one is meant gets no area - the viewer then shows its place, not a guessed shape.

The scripts mark the lengths that "area of effect" bonuses change (`affected_by_aoe_increase`): those are areas the
ability acts on. A radius without the mark, beside one with it, is something else (a sight, a search).
"""

from __future__ import annotations

import re
from typing import Any, Callable

#: What a radius is not: sight, hulls, looks, what another state adds.
_OTHER = re.compile(r"vision|sight|_fx|visual|preview|reticle|tree|knockback|search|bounce|collision|movement|roam|scepter|shard|bonus|"
                    r"placement|leash|break|latch|buffer|tooltip|solar|min_|_min|increment|grow|hull|render|_per_|watch|body", re.I)
_RADIUS = re.compile(r"(^|_)(radius|aoe|area_of_effect)(_|$)|damage_range$", re.I)
_WIDTH = re.compile(r"(^|_)(width|starting_aoe|start_radius|radius_start|width_initial|start_width)$", re.I)
_WIDTH_END = re.compile(r"(^|_)(end_radius|radius_end|final_aoe|width_end|end_width|ending_width)$", re.I)
_LENGTH = re.compile(r"(^|_)(length|distance|range)$", re.I)
_NOT_LENGTH = re.compile(r"vision|attack|knockback|pull|break|min_|bonus|leash|jump|push|smash|recoil|cast_range|hawk|step|interval|reticle|point_blank|watch", re.I)
_SPEED = re.compile(r"(^|_)(speed|projectile_speed|travel_speed|move_speed|bolt_speed|arrow_speed|wave_speed)$", re.I)
_NOT_SPEED = re.compile(r"bonus|slow|attack|movespeed|movement|turn|hero|unit|creep|illusion|bonus|pct|max_|min_", re.I)


def _flagged(raw: Any) -> bool:
    return isinstance(raw, dict) and str(raw.get("affected_by_aoe_increase", "")) == "1"


def _above(v: Any) -> bool:
    return v is not None and all(x > 0 for x in (v if isinstance(v, list) else [v]))


def _one(found: dict[str, Any], flagged: set[str], plain: tuple[str, ...]) -> str | None:
    """The one value meant: called just that, the only one, or the only one the game marks as an area."""
    for p in plain:
        if p in found:
            return p
    if len(found) == 1:
        return next(iter(found))
    marked = [k for k in found if k in flagged]
    return marked[0] if len(marked) == 1 else None


def area(values: dict[str, Any], behaviour: list[str], levels: Callable[[Any], Any]) -> tuple[dict | None, dict[str, Any]]:
    """An ability's `area` (None: not said) and further numbers (`speed`), from its `AbilityValues`."""
    nums = {k.lower(): v for k, raw in values.items() if _above(v := levels(raw))}
    flagged = {k.lower() for k, raw in values.items() if _flagged(raw)}
    more: dict[str, Any] = {}
    speeds = {k: v for k, v in nums.items() if _SPEED.search(k) and not _NOT_SPEED.search(k)}
    speed = _one(speeds, set(), ("projectile_speed", "speed"))
    if speed:
        more["speed"] = nums[speed]
    aimed = bool({"point", "directional", "vector_targeting"} & set(behaviour))
    unit = "unit_target" in behaviour
    where = "point" if "point" in behaviour else "target" if unit else "self"

    if "vector_targeting" in behaviour:
        return None, more  # its direction is a second point no table holds

    start = {k: v for k, v in nums.items() if _WIDTH.search(k) and not _WIDTH_END.search(k) and not _OTHER.search(k)}
    end = {k: v for k, v in nums.items() if _WIDTH_END.search(k) and not _OTHER.search(k)}
    long = {k: v for k, v in nums.items() if _LENGTH.search(k) and not _NOT_LENGTH.search(k)}
    w, e, d = _one(start, flagged, ("width",)), _one(end, flagged, ()), _one(long, set(), ("range", "length", "distance"))
    if w and "passive" not in behaviour and (d or "abilitycastrange" in nums) and (aimed or unit or e):
        length = d or "abilitycastrange"
        # The scripts give a wave's radius (half its width), but a line's `width` whole.
        half = bool(re.search(r"radius|aoe", w, re.I))
        out = {"shape": "line", "at": "self", "width": _times(nums[w], 2 if half else 1), "length": nums[length],
               "keys": {"width": w, "length": length}}
        if e:
            out["widthEnd"] = _times(nums[e], 2 if re.search(r"radius|aoe", e, re.I) else 1)
            out["keys"]["widthEnd"] = e
        return out, more
    round_ = {k: v for k, v in nums.items() if _RADIUS.search(k) and not _OTHER.search(k)}
    r = _one(round_, flagged, ("radius", "aoe", "area_of_effect"))
    if r:
        return {"shape": "circle", "at": where, "radius": nums[r], "keys": {"radius": r}}, more
    return None, more


def _times(v: Any, k: int) -> Any:
    return [x * k for x in v] if isinstance(v, list) else v * k
