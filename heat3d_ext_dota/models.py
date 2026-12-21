"""
Dota 2's hero and unit models from your own install, as a local model pack for the 3DHeat viewer.

Each hero (its `Model` in `scripts/npc/heroes/*.txt`, with the default items `items_game.txt` gives it) and each
unit of `npc_units.txt` with a model is exported by Source2Viewer's CLI to glTF with its idle animation, posed at
the idle's first frame (the skin applied here), scaled by its `ModelScale` and written as one `.glb` per unit plus
`model-pack.json` (layout in `modelpack.py`). The glTF export holds a model's finest level of detail, taken whole; its
coarser levels come from the decompiled model's mesh files (`vmdl.py`, `dmx.py`), posed by the same skeleton, and
only a level the model lacks is simplified (`modelpack.build_lods`). The pack is for this machine only.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

import numpy as np

from . import dmx, glb, heroes as scripts, kv, modelpack, portrait, rig as rigs, skeleton, vmdl
from .catalog import GAME, game_build, read_scripts, unit_class

IDLE = re.compile(r"^(idle|idle_anim|idle1|idle_loop|ACT_DOTA_IDLE)$", re.I)
#: Models that are nothing to draw.
SKIP_MODEL = re.compile(r"development/|invisiblebox|dummy|/empty", re.I)


def _trs(node: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return (np.array(node.get("translation", [0, 0, 0]), float), np.array(node.get("rotation", [0, 0, 0, 1]), float),
            np.array(node.get("scale", [1, 1, 1]), float))


def _matrix(t: np.ndarray, r: np.ndarray, s: np.ndarray) -> np.ndarray:
    x, y, z, w = r / (np.linalg.norm(r) or 1)
    m = np.eye(4)
    m[:3, :3] = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]) * s
    m[:3, 3] = t
    return m


class Rig:
    """A model's joints by name: posed (the idle's first frame) and bind-pose world matrices, glTF metres; `pose`
    the animation posed by ("" = the bind pose)."""

    def __init__(self, world: dict[str, np.ndarray], bind: dict[str, np.ndarray], pose: str = ""):
        self.world = world
        self.bind = bind
        self.pose = pose


def posed(doc: dict, blob: bytes, *, pose: dict[str, np.ndarray] | None = None, idle: str = "",
          skip: set[str] | frozenset = frozenset(), paint=None, bones=None) -> tuple[list[tuple[np.ndarray, np.ndarray]], Rig]:
    """
    Every mesh of a glTF export in its idle pose (the first frame of the animation `idle`, else of one named like an
    idle, else the bind pose), in glTF metres. `pose` gives joints' world matrices by name (a hero's, for its items,
    which share the hero's bones): a joint the hero has follows the hero, the item's own others hang on them.
    `skip`: render meshes left out (the export names a mesh node `<model>.<mesh>`). `paint(positions, triangles,
    primitive)` is called for every mesh kept, posed (the materials, s2tex.Painter), and
    `bones(positions, triangles, joint names, joint numbers, weights)` (the skin, skeleton.Skin).
    """
    nodes = doc.get("nodes", [])
    local = [list(_trs(n)) for n in nodes]
    for n_i, n in enumerate(nodes):
        if "matrix" in n:
            m = np.array(n["matrix"], float).reshape(4, 4).T
            local[n_i] = [m[:3, 3], None, m]
    rest = [list(x) for x in local]
    anims = doc.get("animations", [])
    anim = (next((a for a in anims if idle and a.get("name", "").lower() == idle.lower()), None)
            or next((a for a in anims if IDLE.match(a.get("name", ""))), None)
            or next((a for a in anims if "idle" in a.get("name", "").lower()), None))
    if anim:
        for ch in anim.get("channels", []):
            target = ch.get("target", {})
            node, path = target.get("node"), target.get("path")
            if node is None or path not in ("translation", "rotation", "scale"):
                continue
            out = glb._accessor(doc, blob, anim["samplers"][ch["sampler"]]["output"])
            if len(out) and local[node][1] is not None:
                local[node][{"translation": 0, "rotation": 1, "scale": 2}[path]] = np.asarray(out[0], float)
    for trs in local:
        if trs[1] is not None:
            trs[2] = skeleton.seen(trs[2])
    parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}

    def chain(trs: list, cache: dict, i: int) -> np.ndarray:
        if i not in cache:
            t, r, s = trs[i]
            m = s if r is None else _matrix(t, r, s)
            cache[i] = chain(trs, cache, parent[i]) @ m if i in parent else m
        return cache[i]

    world: dict[int, np.ndarray] = {}
    bind: dict[int, np.ndarray] = {}
    names = [n.get("name", "") for n in nodes]
    if pose is not None:  # the hero's joints first, the item's own chains end at them
        world.update({i: pose[n] for i, n in enumerate(names) if n in pose})
    own = {names[i]: chain(local, world, i) for i in range(len(nodes))}
    rig = Rig(own,
              {names[i]: chain(rest, bind, i) for i in range(len(nodes))}, anim.get("name", "") if anim else "")
    for skin in doc.get("skins", []):
        if "inverseBindMatrices" in skin:
            ibm = glb._accessor(doc, blob, skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
            for j, ji in enumerate(skin["joints"]):
                rig.bind[names[ji]] = np.linalg.inv(ibm[j])
    meshes = []
    for i, n in enumerate(nodes):
        if "mesh" not in n or n.get("name", "").partition(".")[2] in skip:
            continue
        skin = doc["skins"][n["skin"]] if "skin" in n and doc.get("skins") else None
        if skin is not None:
            ibm = glb._accessor(doc, blob, skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
            mats = np.stack([rig.world[names[ji]] @ ibm[j] for j, ji in enumerate(skin["joints"])])
        for prim in doc["meshes"][n["mesh"]]["primitives"]:
            if prim.get("mode", 4) != 4 or "indices" not in prim:
                continue
            p = glb._accessor(doc, blob, prim["attributes"]["POSITION"]).astype(float)
            t = glb._accessor(doc, blob, prim["indices"]).reshape(-1, 3).astype(np.int64)
            if skin is not None and "JOINTS_0" in prim["attributes"]:
                js = glb._accessor(doc, blob, prim["attributes"]["JOINTS_0"]).astype(np.int64)
                raw = glb._accessor(doc, blob, prim["attributes"]["WEIGHTS_0"])
                ws = raw.astype(float)
                if raw.dtype.kind in "iu":
                    ws = ws / np.iinfo(raw.dtype).max
                p = _blend(p, mats, js, ws)
                on = [names[ji] for ji in skin["joints"]]
            else:
                m = chain(local, world, i)
                p = p @ m[:3, :3].T + m[:3, 3]
                on, js, ws = [names[parent[i]] if i in parent else names[i]], np.zeros((len(p), 1), np.int64), np.ones((len(p), 1))
            meshes.append((p, t))
            if paint is not None:
                paint(p, t, prim)
            if bones is not None:
                bones(p, t, on, js, ws)
    return meshes, rig


def _blend(p: np.ndarray, mats: np.ndarray, js: np.ndarray, ws: np.ndarray) -> np.ndarray:
    """Linear blend skinning; a vertex with no weight stays where it is."""
    total = ws.sum(1, keepdims=True)
    ws = ws / np.maximum(total, 1e-9)
    h = np.c_[p, np.ones(len(p))]
    out = np.zeros((len(p), 4))
    for k in range(js.shape[1]):
        out += ws[:, k:k + 1] * np.einsum("nij,nj->ni", mats[js[:, k]], h)
    return np.where(total > 1e-9, out[:, :3], p)


#: Source units (inches, Z up, X forward) -> Source2Viewer's glTF (metres, Y up): (y, z, x) * 0.0254.
SOURCE_TO_GLTF = np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]], float) * 0.0254


def skinned(mesh: dmx.Mesh, rig: Rig) -> np.ndarray:
    """A decompiled mesh (bind pose, Source units) posed by a rig as the glTF export poses the model's finest level."""
    p = mesh.positions @ SOURCE_TO_GLTF.T
    if mesh.joint_index is None or not mesh.joints:
        return p
    eye = np.eye(4)
    mats = np.stack([rig.world[j] @ np.linalg.inv(rig.bind[j]) if j in rig.world and j in rig.bind else eye
                     for j in mesh.joints])
    return _blend(p, mats, np.clip(mesh.joint_index, 0, len(mats) - 1), mesh.joint_weight)


def to_figure(gl: np.ndarray, scale: float) -> np.ndarray:
    """glTF metres (Y up, the model facing +Z) -> the figure frame (x forward, y up, z right)."""
    return np.stack([gl[:, 2], gl[:, 1], -gl[:, 0]], axis=1) * scale


#: Item slots that hold what a hero fights with.
WEAPON_SLOTS = ("weapon", "offhand_weapon")


def default_items(items_game: str) -> dict[str, list[str]]:
    """Each hero's default item models (`prefab default_item`), by hero id."""
    return {hero: [m for m, _slot in got] for hero, got in default_slots(items_game).items()}


def default_slots(items_game: str) -> dict[str, list[tuple[str, str]]]:
    """Each hero's default item models with their slots (`weapon` where the item names none), by hero id."""
    out: dict[str, list[tuple[str, str]]] = {}
    slots: set[tuple[str, str]] = set()
    items = (kv.parse(items_game).get("items_game") or {}).get("items") or {}
    for entry in items.values():
        if not isinstance(entry, dict) or entry.get("prefab") != "default_item":
            continue
        model = entry.get("model_player")
        heroes = entry.get("used_by_heroes")
        if not model or not isinstance(heroes, dict):
            continue
        for hero in heroes:
            # The first default of each slot, the hero's own look (not a persona's).
            slot = (hero, entry.get("item_slot", "weapon"))
            if slot in slots or "persona" in slot[1]:
                continue
            slots.add(slot)
            out.setdefault(hero, []).append((model, slot[1]))
    return out


def _vmdl_c(model: str) -> str:
    return model[:-5] + ".vmdl_c" if model.endswith(".vmdl") else model + "_c"


def _run(args: list[str]) -> None:
    subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                   creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0))


def decompile(tool: Path, pak: Path, models: list[str], out: Path) -> dict[str, vmdl.ModelInfo]:
    """
    Each model's levels of detail, idle animation and attachments, from Source2Viewer's decompiled `.vmdl`; its
    render meshes stay in `out` as `.dmx` (the animations decompiled with them are deleted right away).
    """
    infos: dict[str, vmdl.ModelInfo] = {}
    keep: set[Path] = set()
    for k in range(0, len(models), 40):
        batch = models[k:k + 40]
        _run([str(tool), "-i", str(pak), "-d", "-f", ",".join(_vmdl_c(m) for m in batch), "-o", str(out)])
        for m in batch:
            path = out / m
            if path.is_file():
                infos[m] = vmdl.model_info(path.read_text("utf-8", "replace"))
                keep |= {(out / f).resolve() for f in infos[m].files.values()}
        for f in out.rglob("*.dmx"):
            if f.resolve() not in keep:
                f.unlink()
    return infos


def export(tool: Path, pak: Path, models: list[str], out: Path, clips: dict[str, set[str]] | None = None,
           materials: bool = True) -> None:
    """Source2Viewer exporting `models` (their finest level, with the animations `clips` names for each and those
    named like an idle) to `out` as .glb, in batches;
    with `materials`, their textures as PNGs beside them (s2tex reads them)."""
    for k in range(0, len(models), 12):  # few at once: every animation name goes on the command line
        batch = models[k:k + 12]
        names = sorted(set().union(*((clips or {}).get(m, set()) for m in batch)) - {""} | {"idle", "idle_anim", "idle1", "idle_loop"})
        _run([str(tool), "-i", str(pak), "-d", "-f", ",".join(_vmdl_c(m) for m in batch), "-o", str(out),
              "--gltf_export_format", "glb", "--gltf_export_animations", "--gltf_animation_list", ",".join(names),
              *(["--gltf_export_materials"] if materials else [])])


def _glb_of(out: Path, model: str) -> Path:
    return out / Path(model).with_suffix(".glb")


def model_lods(gl: Path, dec: Path, model: str, info: vmdl.ModelInfo | None, pose: dict | None = None,
               painter=None, scale: float = 1.0, take=None) -> tuple[list[list[tuple[np.ndarray, np.ndarray]]], Rig]:
    """
    A model's own levels of detail, finest first, each as its meshes posed (glTF metres): the finest from the glTF
    export, whole; the coarser ones from the decompiled render meshes, posed by the same skeleton. A level whose mesh
    files are missing ends the list. `pose`: the hero's joints, for an item. `take(level, positions, triangles, joint
    names, joint numbers, weights)` gets every mesh, positions in glTF metres (the skin).
    """
    doc, blob = glb.read(_glb_of(gl, model))
    paint = None
    if painter is not None and doc.get("materials"):
        from . import s2tex

        stems = s2tex.uri_stems(doc)

        def paint(p, t, prim):
            mi = prim.get("material")
            li = painter.look_of(doc["materials"][mi] if mi is not None else None, stems[mi] if mi is not None else None)
            at = prim["attributes"]
            uv = (glb._accessor(doc, blob, at["TEXCOORD_0"])[:, :2].astype(np.float32) if "TEXCOORD_0" in at
                  else np.zeros((len(p), 2), np.float32))
            painter.add(to_figure(p, scale), t, s2tex._uv(uv, painter.looks[li]), li)
    fine, rig = posed(doc, blob, pose=pose, idle=info.idle if info else "", skip=info.hidden if info else frozenset(),
                      paint=paint, bones=None if take is None else lambda *a: take(0, *a))
    lods = [[(p, t) for p, t in fine if len(t)]]
    for n, names in enumerate(info.lods[1:] if info else [], 1):
        level = []
        for name in names:
            f = dec / info.files[name]
            if not f.is_file():
                return lods, rig
            mesh = dmx.read_mesh(f)
            if len(mesh.triangles):
                p = skinned(mesh, rig)
                level.append((p, mesh.triangles))
                if take is not None:
                    if mesh.joint_index is None or not mesh.joints:
                        take(n, p, mesh.triangles, [""], np.zeros((len(p), 1), np.int64), np.ones((len(p), 1)))
                    else:
                        take(n, p, mesh.triangles, mesh.joints, np.clip(mesh.joint_index, 0, len(mesh.joints) - 1),
                             mesh.joint_weight)
        if not level:
            break
        lods.append(level)
    return lods, rig


def unit_parts(gl: Path, dec: Path, w: dict, infos: dict[str, vmdl.ModelInfo], painter=None, skin=None
               ) -> tuple[list, list, Rig]:
    """
    A hero's or unit's own levels of detail in glTF metres: its body with its default items, its weapon apart (each
    model's level, an item with fewer levels keeps its coarsest), and the body's rig (its joints in the idle). Items
    share the hero's bones (the game merges them onto the hero's skeleton), so they are posed by the hero's idle.
    `skin` (skeleton.Skin, its skeleton with every model's joints) gets every vertex's joints.
    """
    sc = w.get("scale", 1.0)
    joints = skin.sk.index() if skin is not None else {}
    weapons = set(w.get("weapons", []))
    got: dict[str, list] = {"": [], "weapon": []}

    def taker(piece: str, held: list):
        def take(level, p, t, names, js, ws):
            held.append((level, piece, to_figure(p, sc), t, np.array([joints.get(n, 0) for n in names])[js], ws))
        return take if skin is not None else None

    held: list = []
    body, rig = model_lods(gl, dec, w["model"], infos.get(w["model"]), painter=painter, scale=sc, take=taker("", held))
    got[""].append((body, held))
    for item in w["items"]:
        if _glb_of(gl, item).exists():
            piece, held = "weapon" if item in weapons else "", []
            lods = model_lods(gl, dec, item, infos.get(item), pose=rig.world, painter=painter, scale=sc,
                              take=taker(piece, held))[0]
            got[piece].append((lods, held))
    count = max(len(lods) for parts in got.values() for lods, _ in parts)
    out = {}
    for piece, parts in got.items():
        parts = [(lods, held) for lods, held in parts if lods and lods[0]]
        out[piece] = [[m for lods, _ in parts for m in lods[min(k, len(lods) - 1)]] for k in range(count)] if parts else []
        for k in range(count if skin is not None else 0):
            for lods, held in parts:
                for h in held:
                    if h[0] == min(k, len(lods) - 1):
                        skin.add(k, *h[1:])
    return out[""], out["weapon"], rig


def unit_lods(gl: Path, dec: Path, w: dict, infos: dict[str, vmdl.ModelInfo], painter=None
              ) -> tuple[list[list[tuple[np.ndarray, np.ndarray]]], Rig]:
    """`unit_parts` with the weapon among the body's meshes."""
    body, weapon, rig = unit_parts(gl, dec, w, infos, painter)
    return [m + (weapon[k] if weapon else []) for k, m in enumerate(body)], rig


def unit_skeleton(gl: Path, w: dict, infos: dict[str, vmdl.ModelInfo]) -> tuple[skeleton.Skeleton, list]:
    """The unit's skeleton in its idle, its items' own joints hung on it, and what its clips are read from:
    (export, node -> joint, model) of the body and of each item."""
    def first(e: skeleton.Export, model: str):
        """The idle's first frame, the animation `posed` stands the model in."""
        info = infos.get(model)
        names = [a.get("name", "") for a in e.doc.get("animations", [])]
        name = (next((n for n in names if info and info.idle and n.lower() == info.idle.lower()), None)
                or next((n for n in names if IDLE.match(n)), None) or next((n for n in names if "idle" in n.lower()), None))
        got = e.sample(name, skeleton.FPS) if name else None
        return got[1] if got else None

    body = skeleton.Export(*glb.read(_glb_of(gl, w["model"])))
    sk, of = skeleton.skeleton(body, first(body, w["model"]), w.get("scale", 1.0))
    sources = [(body, of, w["model"])]
    for item in w["items"]:
        if _glb_of(gl, item).exists():
            e = skeleton.Export(*glb.read(_glb_of(gl, item)))
            sources.append((e, skeleton.add_item(sk, e, first(e, item)), item))
    return sk, sources


def unit_clips(sk: skeleton.Skeleton, sources: list, w: dict, infos: dict[str, vmdl.ModelInfo],
               fps: float = skeleton.FPS) -> dict[str, skeleton.Clip]:
    """The unit's clips by name (heroes.clip_plan), its items' own joints moving with them where the item has an
    animation for the same activity."""
    info = infos.get(w["model"])
    if info is None:
        return {}
    out: dict[str, skeleton.Clip] = {}
    made: dict[str, skeleton.Clip | None] = {}
    for name, (anim, at) in scripts.clip_plan(info, w.get("abilities", {}), w.get("attackPoint")).items():
        key = f"{anim.name}|{at}"
        if key not in made:
            use = []
            for k, (e, of, model) in enumerate(sources):
                same = infos[model].play(anim.activity) if k and model in infos and anim.activity else None
                use.append((e, of, anim.name if not k else same.name if same else "", not k))
            clip = skeleton.clip_of(sk, use, fps)
            if clip is not None:
                clip.loop, clip.event_at = anim.loop, at
                clip = skeleton.in_place(sk, clip)
                if anim.part and info.parts.get(anim.part):
                    clip.only = skeleton.weighted(sk, info.parts[anim.part])
            made[key] = clip
        if made[key] is not None:
            out[name] = made[key]
    return out


def clip_names(wanted: list[dict], infos: dict[str, vmdl.ModelInfo]) -> dict[str, set[str]]:
    """Each model's animations the pack needs: its idle and, for a unit's body, its clips; for an item, its
    animations of the same activities."""
    out = {m: {i.idle} for m, i in infos.items()}
    for w in wanted:
        if w["model"] not in infos:
            continue
        plan = [a for a, _ in scripts.clip_plan(infos[w["model"]], w.get("abilities", {}), None).values()]
        out[w["model"]] |= {a.name for a in plan}
        for item in w["items"]:
            for a in plan:
                same = infos[item].play(a.activity) if item in infos and a.activity else None
                if same:
                    out[item].add(same.name)
    return out


def head_of(sk: skeleton.Skeleton | None, r: dict | None) -> list[float] | None:
    """Where the unit's head is: its rig's, else the joint called head (a rider's before his mount's: the highest)."""
    if r is not None:
        return r["points"]["head"]
    if sk is None:
        return None
    world = sk.world()
    heads = [i for i, n in enumerate(sk.names) if "head" in rigs.words(n)]
    return [float(x) for x in world[max(heads, key=lambda i: world[i][1, 3])][:3, 3]] if heads else None


def rig_entry(rig: Rig, scale: float) -> dict | None:
    """The unit's `rig` (rig.py) from its body's joints in the pose its file is written in; None where the skeleton
    is not a person's. The pose is the idle's name, or the bind pose's shape where the model has no idle."""
    pts, bones = rigs.points_from_bones(rig.world, lambda p: to_figure(p, scale))
    return rigs.rig_block(pts, bones, pose=rig.pose or rigs.bind_pose_name(pts), armed=False)


def collect(files: dict[str, str], items_game: str) -> list[dict]:
    """What to build: each hero and model-bearing unit, with its model, items, scale and names."""
    wanted: list[dict] = []
    defaults = default_slots(items_game) if items_game else {}
    shared = kv.parse(files.get("scripts/npc/npc_abilities.txt", "")).get("DOTAAbilities") or {}
    base: dict = {}
    heroes: dict[str, dict] = {}
    for path, text in sorted(files.items()):
        if path.startswith("scripts/npc/heroes/"):
            for hid, entry in (kv.parse(text).get("DOTAHeroes") or {}).items():
                if isinstance(entry, dict):
                    (heroes.__setitem__(hid, entry) if hid != "npc_dota_hero_base" else base.update(entry))
    names = kv.tokens(files.get("resource/localization/abilities_english.txt", ""))
    for hid, entry in heroes.items():
        model = entry.get("Model")
        if not model or "HeroID" not in entry:
            continue
        short = hid.removeprefix("npc_dota_hero_")
        worn = [(m, slot) for m, slot in defaults.get(hid, []) if hid not in scripts.BARE_HANDED or slot not in WEAPON_SLOTS]
        name = entry.get("workshop_guide_name") or short.replace("_", " ").title()
        wanted.append({"id": short, "model": model, "items": [m for m, _ in worn], "kind": "hero",
                       "weapons": [m for m, slot in worn if slot in WEAPON_SLOTS],
                       "abilities": scripts.abilities(entry, shared),
                       "attackPoint": scripts.number(entry.get("AttackAnimationPoint", base.get("AttackAnimationPoint"))),
                       "scale": float(entry.get("ModelScale", base.get("ModelScale", 1)) or 1),
                       "name": name, "aliases": [hid, name], "type": "hero"})
    units = kv.parse(files.get("scripts/npc/npc_units.txt", "")).get("DOTAUnits") or {}
    seen = set()
    for uid, entry in units.items():
        if not isinstance(entry, dict) or uid == "npc_dota_units_base":
            continue
        model = entry.get("Model")
        if not model or SKIP_MODEL.search(model):
            continue
        short = uid.removeprefix("npc_dota_")
        if short in seen:
            continue
        seen.add(short)
        name = names.get(uid.lower(), "") or short.replace("_", " ").title()
        wanted.append({"id": short, "model": model, "items": [], "kind": unit_class(uid, entry),
                       "scale": float(entry.get("ModelScale", 1) or 1), "name": name,
                       "abilities": scripts.abilities(entry, shared),
                       "attackPoint": scripts.number(entry.get("AttackAnimationPoint")),
                       "aliases": [uid], "type": unit_class(uid, entry)})
    return wanted


def write_pack(folder: Path, tool: Path, out_dir: Path, *, source: str, only: list[str] | None = None, fps: float = skeleton.FPS,
               say: Callable[[str], None] = print, work: Path | None = None) -> dict:
    pak = folder / "pak01_dir.vpk"
    build = game_build(folder)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        tmp = Path(tmp)
        files = read_scripts(tool, pak, tmp / "scripts")
        _run([str(tool), "-i", str(pak), "-f", "scripts/items/items_game.txt", "-o", str(tmp / "ig")])
        # One file asked for: Source2Viewer writes it at the output path itself.
        ig = tmp / "ig" if (tmp / "ig").is_file() else tmp / "ig" / "scripts" / "items" / "items_game.txt"
        wanted = collect(files, ig.read_text("utf-8", "replace") if ig.exists() else "")
        if only:
            wanted = [w for w in wanted if any(o.lower() in w["id"] or o.lower() == w["name"].lower() for o in only)]
        models = sorted({m for w in wanted for m in [w["model"], *w["items"]]})
        say(f"reading the levels of detail of {len(models)} models for {len(wanted)} heroes and units")
        infos = decompile(tool, pak, models, tmp / "d")
        say(f"exporting {len(models)} models")
        export(tool, pak, models, tmp / "m", clip_names(wanted, infos))
        from . import s2tex

        # Masks the glTF export leaves out (metal, specular), straight from the package.
        docs = [glb.read(f)[0] for f in (tmp / "m").rglob("*.glb")]
        have = {p.stem.lower() for p in (tmp / "m").rglob("*.png")}
        s2tex.fetch(tool, [pak], s2tex.wanted_textures(docs), have, tmp / "m" / "more")
        del docs
        images = s2tex.Images(tmp / "m", s2tex.MODEL_SIDE, s2tex.MODEL_SURFACE_SIDE)
        units: dict[str, dict] = {}
        failed = []
        plain: list[str] = []
        flat: list[str] = []
        def one(w: dict) -> None:
            if not _glb_of(tmp / "m", w["model"]).exists():
                failed.append(w["id"])
                return
            try:
                sk, sources = unit_skeleton(tmp / "m", w, infos)
                clips = unit_clips(sk, sources, w, infos, fps)
            except Exception as ex:  # noqa: BLE001 - a skeleton that does not read: the figure still stands
                say(f"  {w['id']}: no skeleton ({ex})")
                sk, clips = None, {}

            def parts(painter):
                skin = skeleton.Skin(sk) if sk is not None else None
                return (*unit_parts(tmp / "m", tmp / "d", w, infos, painter, skin), skin)

            painter = s2tex.Painter(images)
            try:
                body, weapon, rig, skin = parts(painter)
            except Exception as ex:  # noqa: BLE001 - materials that do not read: the model in one colour
                say(f"  {w['id']}: materials not read ({ex})")
                painter = None
                body, weapon, rig, skin = parts(None)

            def figure(levels):
                return [[(to_figure(p, w["scale"]), t) for p, t in level] for level in levels]

            if not any(body):
                body, weapon = weapon, []
                if skin is not None:  # nothing but a weapon: it is the body
                    skin.levels = {(k, ""): v for (k, _), v in skin.levels.items()}
            if not body or not body[0]:
                failed.append(w["id"])
                return
            built = modelpack.add_weapon(modelpack.build_lods(figure(body)), figure(weapon))
            key = f"{w['model']}|{','.join(w['items'])}|{w['scale']}|{build}|lods{modelpack.FORMAT}"
            asset = {"source": source, "version": 1, "game": GAME, "gameBuild": build, "unit": w["id"], "scale": 1}
            meta = {"unit": w["id"], "kind": w["kind"], "domain": "person",
                    "anchor": "ground", "pivots": {}}
            modelpack.write_unit_glb(out_dir / f"{w['id']}.glb", built, meta, asset,
                                     None if painter is None or painter.empty else painter, skin)
            units[w["id"]] = modelpack.unit_entry(
                w["id"], built, kind=w["kind"], domain=meta["domain"], name=w["name"], aliases=w["aliases"],
                type_word=w["type"], source_key=key, model=w["model"], items=w["items"], modelScale=w["scale"])
            if skin is not None:
                units[w["id"]]["joints"] = len(skin.kept)
                if "death" in clips:
                    dead = clips["death"]
                    dead.end, dead.away = skeleton.ending(sk, skin, dead)
                if clips:
                    file = f"{w['id']}.clips.glb"
                    skeleton.write_clips(out_dir / file, sk, skin.kept, clips, source)
                    units[w["id"]]["clips"] = skeleton.clips_entry(file, clips, fps)
            bare = [] if painter is None else sorted({k.name for k in painter.looks if k.image is None and k.kind != "glass"})
            if bare or painter is None:
                flat.append(f"{w['id']} ({', '.join(bare) or 'all'})")
            rim = max((k.rim for k in (painter.looks if painter is not None else []) if k.rim), default=None)
            if rim is not None and rim[0] >= 0.01:
                units[w["id"]]["look"] = {"rim": {"strength": round(rim[0], 3), "colour": list(rim[1])}}
            r = rig_entry(rig, w["scale"])
            if r is not None:
                units[w["id"]]["rig"] = r
            try:
                differ = portrait.draw(out_dir / f"{w['id']}.glb", out_dir / "portraits" / f"{w['id']}.webp", head_of(sk, r))
                if differ < portrait.ONE_COLOUR:
                    plain.append(f"{w['id']} ({differ:.0f})")
                units[w["id"]]["portrait"] = f"portraits/{w['id']}.webp"
            except (ValueError, OSError, KeyError) as ex:
                say(f"  {w['id']}: no portrait ({ex})")

        for w in wanted:
            try:
                one(w)
            except Exception as ex:  # noqa: BLE001 - one unit that fails never costs the others
                say(f"  {w['id']}: not made ({type(ex).__name__}: {ex})")
                units.pop(w["id"], None)
                failed.append(w["id"])

        def pictures(names: list[str]) -> dict[str, Path]:
            def where(n: str) -> str:
                return f"{scripts.ITEM_ICONS if n.startswith('items/') else scripts.ICONS}{n}_png"

            for k in range(0, len(names), 100):
                _run([str(tool), "-i", str(pak), "-d", "-f",
                      ",".join(f"{where(n)}.vtex_c" for n in names[k:k + 100]), "-o", str(tmp / "i")])
            return {n: p for n in names if (p := tmp / "i" / f"{where(n)}.png").is_file()}

        if flat:
            say(f"materials without a texture (drawn in one colour): {'; '.join(flat)}")
        if plain:
            say(f"nearly one colour, worth a look: {', '.join(plain)}")
        every = scripts.every_ability(files)
        icons = scripts.write_icons(out_dir, wanted, pictures, every)
        kinds = scripts.icon_kinds(wanted, every)
    if units:
        # Some models asked for (`--only`): the pack's other models stay in its index.
        if only:
            units = {**modelpack.read_units(out_dir), **units}
        modelpack.write_index(out_dir, GAME, build, source, units, icons, kinds)
    return {"units": units, "failed": failed}
