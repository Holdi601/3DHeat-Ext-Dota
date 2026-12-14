"""
What each unit in a replay is (`npc_dota_creep_goodguys_ranged`, `npc_dota_neutral_kobold`).

A unit entity's own name says only `npc_dota_creep_lane` or `npc_dota_creep_neutral` for every creep. What it is,
the game sends as `m_iUnitNameIndex`: the unit's place in the game's unit list, which the game builds from its
scripts - every hero file in the order `scripts/npc/npc_heroes.txt` lists them (`#base`, "append only"), then every
unit of `scripts/npc/npc_units.txt`, each in file order without `Version`. The replay carries no copy of that list,
so it is read from the Dota 2 install (read-only), or from a list written before with `heat3d-dota-replay units`
(for machines without the game).

The list of the replay's own patch can differ from the install's: units are added and removed between patches, so
an index can point a few places off. Each unit also sends its model (`CBodyComponent.m_hModel`, the game's 64-bit
id of the model's resource name: MurmurHash64B with the seed 0xEDABCDEF, as in CS2), and the list says each unit's
model. The index is placed on the list where a unit with that model sits, keeping the replay's order (indices and
list places rise together: the lists differ only by units added or removed, never by order) - the longest such
chain over all the replay's indices, preferring the fewest jumps. An index whose model is on no list place nearby
is placed by its neighbours when both sit at the same distance (the same shift); otherwise it stays unnamed.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Iterable

#: The seed the game hashes resource names with.
SEED = 0xEDABCDEF
#: How far (list places) an index may land from its own number: the lists of patches years apart differ by a few
#: dozen units.
WINDOW = 96
#: Places kept per index, the nearest to its own number.
NEAREST = 4
#: A list written by `units` for machines without the game: this variable names the file.
ENV = "HEAT3D_DOTA_UNITS"

_M = 0x5BD1E995
_U32 = 0xFFFFFFFF


def murmur64b(data: bytes, seed: int = SEED) -> int:
    """MurmurHash64B (the 32-bit variant of MurmurHash2's 64-bit hash), as the game hashes resource names."""

    def mix(h: int, k: int) -> int:
        k = (k * _M) & _U32
        k ^= k >> 24
        k = (k * _M) & _U32
        return ((h * _M) & _U32) ^ k

    h1 = (seed ^ len(data)) & _U32
    h2 = (seed >> 32) & _U32
    i, n = 0, len(data)
    while n >= 8:
        h1 = mix(h1, int.from_bytes(data[i:i + 4], "little"))
        h2 = mix(h2, int.from_bytes(data[i + 4:i + 8], "little"))
        i += 8
        n -= 8
    if n >= 4:
        h1 = mix(h1, int.from_bytes(data[i:i + 4], "little"))
        i += 4
        n -= 4
    if n == 3:
        h2 ^= data[i + 2] << 16
    if n >= 2:
        h2 ^= data[i + 1] << 8
    if n >= 1:
        h2 ^= data[i]
        h2 = (h2 * _M) & _U32
    h1 ^= h2 >> 18
    h1 = (h1 * _M) & _U32
    h2 ^= h1 >> 22
    h2 = (h2 * _M) & _U32
    h1 ^= h2 >> 17
    h1 = (h1 * _M) & _U32
    h2 ^= h1 >> 19
    h2 = (h2 * _M) & _U32
    return (h1 << 32) | h2


def model_id(name: str) -> int:
    """The game's id of a resource name (`models/creeps/neutral_creeps/n_creep_kobold/kobold_c.vmdl`)."""
    name = name.lower().replace("\\", "/")
    if name.endswith("_c"):
        name = name[:-2]
    return murmur64b(name.encode("utf-8"))


# ------------------------------------------------------------------ the game's unit list


def list_from_texts(read) -> list[tuple[str, str | None]]:
    """
    The unit list from the game's script files: `read(path)` gives a file's text (`scripts/npc/...`). Each entry is
    (unit name, model resource name or None).
    """
    from . import kv

    def entries(text: str) -> list[tuple[str, str | None]]:
        root = kv.parse(text)
        top = next(iter(root.values()), {}) if len(root) == 1 else root
        return [(k, v.get("Model") if isinstance(v, dict) else None) for k, v in top.items()
                if k != "Version" and isinstance(v, dict)]

    heroes = read("scripts/npc/npc_heroes.txt")
    out: list[tuple[str, str | None]] = []
    for base in kv.bases(heroes):
        out += entries(read("scripts/npc/" + base))
    out += entries(heroes)  # heroes written in the file itself (older patches kept them all there)
    out += entries(read("scripts/npc/npc_units.txt"))
    return out


def list_from_install(game: str | None = None) -> list[tuple[str, str | None]]:
    """The unit list from the Dota 2 install's main package (read only)."""
    from .dota_map import game_folder
    from .vpk import Vpk

    vpk = Vpk(game_folder(game) / "pak01_dir.vpk")
    return list_from_texts(lambda name: vpk.read(name).decode("utf-8-sig", "replace"))


@lru_cache(maxsize=4)
def unit_list(game: str | None = None, path: str | None = None) -> tuple[tuple[str, str | None], ...]:
    """
    The unit list to name a replay's units by: the file `path` (or the one HEAT3D_DOTA_UNITS names) when given,
    else the install's. Empty when neither is there: the units then stay unnamed.
    """
    path = path or os.environ.get(ENV)
    if path:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        return tuple((str(k), m) for k, m in doc["units"])
    try:
        return tuple(list_from_install(game))
    except (FileNotFoundError, OSError, KeyError):
        return ()


def write_list(out: str | Path, game: str | None = None) -> int:
    """The install's unit list as a file for `--units` / HEAT3D_DOTA_UNITS on machines without the game."""
    units = list_from_install(game)
    Path(out).write_text(json.dumps({"format": "heat3d-dota-units", "version": 1, "units": units}, indent=0),
                         encoding="utf-8")
    return len(units)


# ------------------------------------------------------------------ placing the replay's indices on the list


def place(seen: dict[int, Counter], names: dict[int, Counter], units: Iterable[tuple[str, str | None]],
          window: int = WINDOW) -> dict[int, str]:
    """
    Each of the replay's unit name indices -> its unit name. `seen`: index -> the model ids its units sent (with how
    often), `names`: index -> the entity names its units had (`dota_goodguys_tower1_top`; a list place whose name is
    the entity's, or `npc_` and the entity's, counts as a model match). See the module text for the rule.
    """
    units = list(units)
    if not units:
        return {}
    by_model: dict[int, list[int]] = {}
    for j, (_, model) in enumerate(units):
        if model:
            by_model.setdefault(model_id(model), []).append(j)
    by_name = {k: j for j, (k, _) in enumerate(units)}
    idx = sorted(i for i in set(seen) | set(names) if i is not None and i >= 0)
    cands: list[list[int]] = []
    for i in idx:
        c = {j for m in seen.get(i, ()) for j in by_model.get(m, ()) if abs(j - i) <= window}
        for n in names.get(i, ()):
            for k in (n, "npc_" + n):
                if k in by_name and abs(by_name[k] - i) <= window:
                    c.add(by_name[k])
        # the nearest few only: a shared stand-in model (an invisible box) would otherwise offer dozens
        cands.append(sorted(sorted(c, key=lambda j: (abs(j - i), j))[:NEAREST]))
    # Longest chain of (index, place) with both rising; ties: the fewest changes of shift (index - place).
    best: list[list[tuple[int, int, tuple[int, int] | None]]] = []
    for a, (i, cs) in enumerate(zip(idx, cands)):
        row = []
        for j in cs:
            top: tuple[int, int, tuple[int, int] | None] = (1, 0, None)
            for b in range(a):
                for q, jj in enumerate(cands[b]):
                    if jj >= j:
                        continue
                    n, jumps, _ = best[b][q]
                    score = (n + 1, jumps - ((idx[b] - jj) != (i - j)))
                    if score > top[:2]:
                        top = (*score, (b, q))
            row.append(top)
        best.append(row)
    end = max(((best[a][q][:2], (a, q)) for a in range(len(idx)) for q in range(len(cands[a]))), default=None)
    placed: dict[int, int] = {}
    at = end[1] if end else None
    while at is not None:
        a, q = at
        placed[idx[a]] = cands[a][q]
        at = best[a][q][2]
    # The rest by their neighbours: both at the same shift, and the place between theirs.
    chain = sorted(placed.items())
    for i in idx:
        if i in placed:
            continue
        lo = max((p for p in chain if p[0] < i), default=None)
        hi = min((p for p in chain if p[0] > i), default=None)
        if lo and hi and lo[0] - lo[1] == hi[0] - hi[1]:
            j = i - (lo[0] - lo[1])
            if lo[1] < j < hi[1] and 0 <= j < len(units):
                placed[i] = j
    return {i: units[j][0] for i, j in placed.items()}

