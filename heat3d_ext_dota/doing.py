"""
What each hero does, as the replay itself records it:

* the unit's state flags (`m_nUnitState64`: stunned, silenced, hexed ...): `status` / `status_end`;
* an ability in its cast (`m_bInAbilityPhase` of the hero's ability or item): `cast_start`, and `cast_stop` when it
  ended without going off; a channel (`m_flChannelStartTime`): `channel_end`, with the seconds it lasted;
* the swing or shot of an attack (`TE_UnitAnimation`, which also says how long until it lands): `attack`, and
  `attack_stop` when it ended before that;
* the hero in another model (`CBodyComponent.m_hModel`): `transform` / `transform_end`;
* projectiles (`CreateLinearProjectile`, `TE_Projectile`) and an ability's effect standing in the world
  (`UM_ParticleManager`, its first control point): `ability_object` / `ability_object_end`, `value` its number.

A particle and a straight projectile name no ability, only their resource. Which ability that is, is read from the
resource's own name (`particles/units/heroes/hero_lina/lina_spell_light_strike_array.vpcf`); one that fits no ability
the hero used about then is left out.
"""

from __future__ import annotations

import bisect
import math
import re
from collections import defaultdict
from typing import Any, Callable, Iterable

#: `MODIFIER_STATE_*` of the game's own client (its schema), by bit -> the word every 3DHeat table uses.
STATES = {0: "rooted", 1: "disarmed", 3: "silenced", 4: "muted", 5: "stunned", 6: "hexed", 7: "invisible",
          8: "invulnerable", 9: "immune", 11: "asleep", 32: "blind", 47: "feared", 48: "taunted", 56: "immune"}
STATE_FIELD, MODEL_FIELD = "m_nUnitState64", "CBodyComponent.m_hModel"
PHASE_FIELD, CHANNEL_FIELD = "m_bInAbilityPhase", "m_flChannelStartTime"
MESSAGES = ("DOTA_UM_TE_UnitAnimation", "DOTA_UM_TE_UnitAnimationEnd", "DOTA_UM_CreateLinearProjectile",
            "DOTA_UM_DestroyLinearProjectile", "DOTA_UM_TE_Projectile", "UM_ParticleManager")
#: An entity handle's low bits are its index.
INDEX = 0x3FFF
NONE = 0xFFFFFF
#: Where a hero names its abilities and items.
HELD = (*(f"m_vecAbilities.{k:04d}" for k in range(35)), *(f"m_hItems.{k:04d}" for k in range(20)))
#: Server steps (30 a second) the parts of one cast lie apart at most.
NEAR = 3
#: An effect belongs to a cast that went off at most this long before it, seconds.
EFFECT_S = 1.5
#: Effect numbers are kept apart from projectiles' handles.
EFFECT_NUMBER = 1 << 21
_WORDS = re.compile(r"[a-z0-9]+")

Place = tuple[float, float, float]


class Watch:
    """Collects while the replay is read; `rows` makes events of it."""

    def __init__(self, parser: Any, slots: Callable[[], dict[int, int]], name_of: Callable[[Any], str],
                 pos_of: Callable[[Any], Place | None], protos: Any) -> None:
        self.p, self.slots, self.name_of, self.pos_of, self.protos = parser, slots, name_of, pos_of, protos
        self.wanted = {n: name for n, name in protos.names.items() if name in MESSAGES and n in protos.by_id}
        self.state: dict[int, list[tuple[int, int]]] = defaultdict(list)
        self.model: dict[int, list[tuple[int, int]]] = defaultdict(list)
        self.phase: dict[int, list[tuple[int, bool, int, str]]] = defaultdict(list)
        self.channel: dict[int, list[tuple[int, bool, int, str]]] = defaultdict(list)
        self.anims: list[tuple[int, int, int, float]] = []
        self.anim_ends: dict[int, list[int]] = defaultdict(list)
        self.linear: dict[int, dict[str, Any]] = {}
        self.objects: list[dict[str, Any]] = []
        self.effects: dict[int, dict[str, Any]] = {}
        self.kept: list[dict[str, Any]] = []
        self.errors = 0
        self._heroes: dict[int, int] = {}
        self._heroes_at = -(10**9)
        #: Every hero seen, for `rows`: at the replay's end its entities are gone. Entity index -> player, name.
        self.seen: dict[int, int] = {}
        self.names: dict[int, str] = {}
        #: An ability or item names no owner: the hero names what it has. Its entity index -> the hero's.
        self._of: dict[int, int] = {}
        hook = getattr(parser, "_on_entity_fields", None)
        if callable(hook):
            hook(self._hero, required_fields=(STATE_FIELD,), changed_fields=(STATE_FIELD, MODEL_FIELD))
            hook(self._ability, required_fields=(PHASE_FIELD,), changed_fields=(PHASE_FIELD, CHANNEL_FIELD))

    def heroes(self) -> dict[int, int]:
        """The players' own heroes (no illusion): entity index -> player slot."""
        if self.p.tick - self._heroes_at >= 30 or not self._heroes:
            self._heroes_at = self.p.tick
            self._heroes = self.slots()
            self.seen.update(self._heroes)
            manager = getattr(self.p, "entity_manager", None)
            for i in self._heroes if manager is not None else ():
                e = manager.find(i)
                if e is None:
                    continue
                if i not in self.names and (n := self.name_of(e)):
                    self.names[i] = n
                for f in HELD:
                    if isinstance(h := e.get(f), int) and h != NONE:
                        self._of[h & INDEX] = i
        return self._heroes

    def _hero(self, e: Any, op: Any) -> None:
        if int(op) & 0x04 or not e.get_class_name().startswith("CDOTA_Unit_Hero_"):
            return
        i = e.get_index()
        for field, into in ((STATE_FIELD, self.state), (MODEL_FIELD, self.model)):
            v = e.get(field)
            if isinstance(v, int) and (not into[i] or into[i][-1][1] != v):
                into[i].append((self.p.tick, v))

    def _ability(self, e: Any, op: Any) -> None:
        if int(op) & 0x04:
            return
        i = e.get_index()
        for on, into in ((bool(e.get(PHASE_FIELD)), self.phase), (bool(e.get(CHANNEL_FIELD)), self.channel)):
            if on != (bool(into[i]) and into[i][-1][1]):
                self.heroes()
                if i not in self._of and on and self._heroes_at < self.p.tick:  # new since the last look
                    self._heroes_at = -(10**9)
                    self.heroes()
                into[i].append((self.p.tick, on, self._of.get(i, -1), self.name_of(e)))

    def message(self, number: int, payload: bytes) -> None:
        name = self.wanted.get(number)
        if name is None:
            return
        try:
            m = self.protos.by_id[number]()
            m.ParseFromString(payload)
        except Exception:  # noqa: BLE001 - kept whole beside the table; nothing to take from it here
            self.errors += 1
            return
        tick = int(self.p.tick)
        if name == "DOTA_UM_TE_UnitAnimation":
            i = int(m.entity) & INDEX
            if i in self.heroes():
                self.anims.append((tick, i, int(m.type), float(m.castpoint)))
        elif name == "DOTA_UM_TE_UnitAnimationEnd":
            i = int(m.entity) & INDEX
            if i in self.heroes():
                self.anim_ends[i].append(tick)
        elif name == "DOTA_UM_CreateLinearProjectile":
            slot = self.heroes().get(int(m.entindex) & INDEX)
            if slot is not None:
                self.linear[int(m.handle)] = {
                    "tick": tick, "slot": slot, "at": (m.origin.x, m.origin.y, m.origin.z), "v": (m.velocity.x, m.velocity.y),
                    "distance": float(m.distance), "resource": int(m.particle_index), "number": int(m.handle)}
        elif name == "DOTA_UM_DestroyLinearProjectile":
            o = self.linear.pop(int(m.handle), None)
            if o:
                self.objects.append({**o, "end": tick})
        elif name == "DOTA_UM_TE_Projectile":
            self._tracking(tick, m)
        else:
            self._particle(tick, m)

    def _tracking(self, tick: int, m: Any) -> None:
        slot = self.heroes().get(int(m.source) & INDEX)
        manager = getattr(self.p, "entity_manager", None)
        if slot is None or manager is None or m.move_speed <= 0:
            return
        source, target = manager.find(int(m.source) & INDEX), manager.find(int(m.target) & INDEX)
        a, b = source and self.pos_of(source), target and self.pos_of(target)
        if not a or not b:
            return
        ability = manager.find(int(m.ability) & INDEX) if m.ability not in (0, 0xFFFFFF) else None
        name = "attack" if m.is_attack else self.name_of(ability) if ability is not None else ""
        if name:
            self.objects.append({"tick": tick, "slot": slot, "at": a, "ability": name, "speed": float(m.move_speed), "to": b,
                                 "target": self.name_of(target), "targetIndex": int(m.target) & INDEX,
                                 "number": int(m.handle) & (EFFECT_NUMBER - 1)})

    def _particle(self, tick: int, m: Any) -> None:
        i = int(m.index)
        if m.HasField("create_particle"):
            c = m.create_particle
            self.effects[i] = {"tick": tick, "resource": int(c.particle_name_index), "of": int(c.entity_handle) & INDEX, "number": i}
            return
        e = self.effects.get(i)
        if e is None:
            return
        for field, place in (("update_particle_transform", "position"), ("update_particle", "position"),
                             ("update_particle_ent", "fallback_position")):
            if "at" not in e and m.HasField(field):
                u = getattr(m, field)
                at = getattr(u, place)
                if u.control_point == 0 and (at.x or at.y):
                    e["at"] = (at.x, at.y, at.z)
                    self.kept.append(e)
        if m.HasField("destroy_particle") or m.HasField("destroy_particle_involving"):
            e["end"] = tick
            del self.effects[i]

    # ------------------------------------------------------------------ made into rows

    def rows(self, made: Callable[..., Any], used: Iterable[Any], names: dict[int, str], slots: dict[int, int],
             model_name: Callable[[int], str], track: Callable[[int, int], Place | None],
             tick_rate: float) -> tuple[list[Any], dict[str, int]]:
        """
        The events (`made(tick, event, slot, x, y, z, other, value, text, aim)`) and how many of each there are.
        `used`: the `ability` and `item` events; `names`: resource number -> name; `slots`: hero entity -> player;
        `track(slot, tick)`: where that player's hero stood.
        """
        out: list[Any] = []
        went: dict[tuple[int, str], list[int]] = defaultdict(list)
        by_slot: dict[int, set[str]] = defaultdict(set)
        for e in used:
            went[e.slot, e.text].append(e.tick)
            by_slot[e.slot].add(e.text)
        for v in went.values():
            v.sort()

        def off(slot: int, ability: str, a: int, b: int) -> bool:
            """Whether it went off between two steps."""
            v = went.get((slot, ability), [])
            k = bisect.bisect_left(v, a)
            return k < len(v) and v[k] <= b

        for i, flags in self.state.items():
            on: set[str] = set()
            for tick, bits in flags if i in slots else ():
                now = {w for b, w in STATES.items() if bits >> b & 1}
                out += [made(tick, "status", slots[i], text=w) for w in sorted(now - on)]
                out += [made(tick, "status_end", slots[i], text=w) for w in sorted(on - now)]
                on = now
        for i, models in self.model.items():
            if i not in slots or not models:
                continue
            own = was = models[0][1]
            for tick, v in models[1:]:
                if was != own:
                    out.append(made(tick, "transform_end", slots[i], text=model_name(was)))
                if v != own:
                    out.append(made(tick, "transform", slots[i], text=model_name(v)))
                was = v
        casting: dict[int, list[tuple[int, float]]] = defaultdict(list)
        for tick, i, kind, point in self.anims:
            if i not in slots:
                continue
            if kind == 1:
                casting[i].append((tick, point))
                continue
            out.append(made(tick, "attack", slots[i], value=round(point, 3) if point > 0 else None))
            ends = self.anim_ends[i]
            k = bisect.bisect_right(ends, tick)
            if k < len(ends) and ends[k] - tick < point * tick_rate - 1:
                out.append(made(ends[k], "attack_stop", slots[i]))
        for seen in self.phase.values():
            for a, b, slot, name, owner in spans(seen, slots):
                near = [c for c in casting[owner] if abs(c[0] - a) <= NEAR]
                point = min(near, key=lambda c: abs(c[0] - a))[1] if near else None
                out.append(made(a, "cast_start", slot, value=round(point, 3) if point else None, text=name))
                if not off(slot, name, a, b + NEAR):
                    out.append(made(b, "cast_stop", slot, text=name))
        for seen in self.channel.values():
            for a, b, slot, name, _ in spans(seen, slots):
                out.append(made(b, "channel_end", slot, value=round((b - a) / tick_rate, 3), text=name))
        left = 0
        for o in [*self.objects, *self.linear.values()]:
            ability = o.get("ability") or fits(names.get(o["resource"], ""), by_slot[o["slot"]])
            speed = math.hypot(*o["v"]) if "v" in o else o["speed"]
            if not ability or speed <= 0:
                left += 1
                continue
            x, y, z = o["at"]
            if "v" in o:
                whole = o["distance"] / speed if o["distance"] > 0 else math.inf
                s = min((o["end"] - o["tick"]) / tick_rate, whole) if "end" in o else whole
                if not math.isfinite(s):
                    left += 1
                    continue
                end = o["tick"] + round(s * tick_rate)
                # A straight projectile says no height: its hero's.
                here = track(o["slot"], o["tick"])
                z = here[2] if here else z
                to = (x + o["v"][0] * s, y + o["v"][1] * s, z)
                aim: dict[str, Any] = {"toFrom": "recorded"}
            else:
                end, to = hit(o, slots, track, tick_rate)
                aim = {"toFrom": "paired", "target": o["target"], "targetFrom": "recorded"}
            aim.update(toX=to[0], toY=to[1], toZ=to[2])
            number = float(o["number"])
            out.append(made(o["tick"], "ability_object", o["slot"], x, y, z, "projectile", number, ability, aim))
            out.append(made(max(end, o["tick"] + 1), "ability_object_end", o["slot"], *to, "projectile", number, ability))
        for e in self.kept:
            path = names.get(e["resource"], "")
            slot = slots.get(e["of"])
            since, until = e["tick"] - round(EFFECT_S * tick_rate), e["tick"] + NEAR
            fit = [(s, a) for s in ([slot] if slot is not None else list(by_slot))
                   if (a := fits(path, by_slot[s])) and off(s, a, since, until)]
            if len(fit) != 1:
                left += 1
                continue
            s, a = fit[0]
            number = float(EFFECT_NUMBER + e["number"])
            out.append(made(e["tick"], "ability_object", s, *e["at"], "effect", number, a))
            if "end" in e:
                out.append(made(e["end"], "ability_object_end", s, *e["at"], "effect", number, a))
        count: dict[str, int] = defaultdict(int)
        for r in out:
            count[r.event] += 1
        count["unnamed"] = left
        return out, dict(count)


def spans(seen: list[tuple[int, bool, int, str]], slots: dict[int, int]) -> Iterable[tuple[int, int, int, str, int]]:
    """From on to off, of the players' own heroes: (from, to, player, ability, hero entity)."""
    for (a, on, owner, name), (b, *_) in zip(seen, seen[1:]):
        if on and name and owner in slots:
            yield a, b, slots[owner], name, owner


def hit(o: dict[str, Any], slots: dict[int, int], track: Callable[[int, int], Place | None],
        tick_rate: float) -> tuple[int, Place]:
    """When and where a projectile that follows its target meets it: its recorded speed along the target's own path
    (a hero's), else to where the target stood."""
    x, y, _ = o["at"]
    slot = slots.get(o["targetIndex"])
    to = o["to"]
    step = o["speed"] / tick_rate
    longest = int(20 * tick_rate)
    for k in range(1, longest):
        if slot is not None:
            to = track(slot, o["tick"] + k) or to
        d = math.hypot(to[0] - x, to[1] - y)
        if d <= step:
            return o["tick"] + k, to
        x, y = x + (to[0] - x) / d * step, y + (to[1] - y) / d * step
    return o["tick"] + longest, to


def fits(path: str, abilities: Iterable[str]) -> str:
    """The one of `abilities` a resource's file name says: the longest run of its last words found there (at least five
    letters), its whole id before all; "" for none or a draw."""
    m = re.search(r"([^/]+)\.vpcf$", path)
    if not m:
        return ""
    stem = f"_{m.group(1)}_"
    best, most, draw = "", 0, False
    for a in abilities:
        words = _WORDS.findall(a)
        n = 0
        for k in range(len(words)):
            tail = "_".join(words[k:])
            if len(tail) >= 5 and f"_{tail}_" in stem:
                n = len(tail)
                break
        if n > most:
            best, most, draw = a, n, False
        elif n and n == most:
            draw = True
    return "" if draw else best


def resource_names(names: Iterable[str], wanted: set[int], heroes: Iterable[str]) -> dict[int, str]:
    """Resource number -> particle name, for the `wanted` numbers, out of the game's file names (`..._c`)."""
    from .unit_names import murmur64b

    short = [h.removeprefix("npc_dota_").removeprefix("hero_") for h in heroes]
    out: dict[int, str] = {}
    for n in names:
        if not n.endswith(".vpcf_c") or not any(h in n for h in short if h):
            continue
        path = n[:-2]
        number = murmur64b(path.encode("utf-8"))
        for v in (number, number - (1 << 64)):
            if v in wanted:
                out[v] = path
    return out
