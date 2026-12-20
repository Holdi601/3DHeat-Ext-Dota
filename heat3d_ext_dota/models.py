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

from . import dmx, glb, kv, modelpack, rig as rigs, vmdl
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
          skip: set[str] | frozenset = frozenset(), paint=None) -> tuple[list[tuple[np.ndarray, np.ndarray]], Rig]:
    """
    Every mesh of a glTF export in its idle pose (the first frame of the animation `idle`, else of one named like an
    idle, else the bind pose), in glTF metres. `pose` gives joints' world matrices by name (a hero's, for its items,
    which share the hero's bones): a joint the hero has follows the hero, the item's own others keep its pose.
    `skip`: render meshes left out (the export names a mesh node `<model>.<mesh>`). `paint(positions, triangles,
    primitive)` is called for every mesh kept, posed (the materials, s2tex.Painter).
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
    own = {names[i]: chain(local, world, i) for i in range(len(nodes))}
    rig = Rig({k: (pose[k] if pose is not None and k in pose else v) for k, v in own.items()},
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
            else:
                m = chain(local, world, i)
                p = p @ m[:3, :3].T + m[:3, 3]
            meshes.append((p, t))
            if paint is not None:
                paint(p, t, prim)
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


def default_items(items_game: str) -> dict[str, list[str]]:
    """Each hero's default item models (`prefab default_item`), by hero id."""
    out: dict[str, list[str]] = {}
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
            out.setdefault(hero, []).append(model)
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


def export(tool: Path, pak: Path, models: list[str], out: Path, idles: dict[str, str] | None = None,
           materials: bool = True) -> None:
    """Source2Viewer exporting `models` (their finest level, with their idle animations) to `out` as .glb, in batches;
    with `materials`, their textures as PNGs beside them (s2tex reads them)."""
    for k in range(0, len(models), 40):
        batch = models[k:k + 40]
        names = sorted({(idles or {}).get(m) for m in batch} - {None, ""} | {"idle", "idle_anim", "idle1", "idle_loop"})
        _run([str(tool), "-i", str(pak), "-d", "-f", ",".join(_vmdl_c(m) for m in batch), "-o", str(out),
              "--gltf_export_format", "glb", "--gltf_export_animations", "--gltf_animation_list", ",".join(names),
              *(["--gltf_export_materials"] if materials else [])])


def _glb_of(out: Path, model: str) -> Path:
    return out / Path(model).with_suffix(".glb")


def model_lods(gl: Path, dec: Path, model: str, info: vmdl.ModelInfo | None, pose: dict | None = None,
               painter=None, scale: float = 1.0) -> tuple[list[list[tuple[np.ndarray, np.ndarray]]], Rig]:
    """
    A model's own levels of detail, finest first, each as its meshes posed (glTF metres): the finest from the glTF
    export, whole; the coarser ones from the decompiled render meshes, posed by the same skeleton. A level whose mesh
    files are missing ends the list. `pose`: the hero's joints, for an item.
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
                      paint=paint)
    lods = [[(p, t) for p, t in fine if len(t)]]
    for names in (info.lods[1:] if info else []):
        level = []
        for name in names:
            f = dec / info.files[name]
            if not f.is_file():
                return lods, rig
            mesh = dmx.read_mesh(f)
            if len(mesh.triangles):
                level.append((skinned(mesh, rig), mesh.triangles))
        if not level:
            break
        lods.append(level)
    return lods, rig


def unit_lods(gl: Path, dec: Path, w: dict, infos: dict[str, vmdl.ModelInfo], painter=None
              ) -> tuple[list[list[tuple[np.ndarray, np.ndarray]]], Rig]:
    """
    A hero's or unit's own levels of detail, each its model's level with its default items' (an item with fewer
    levels keeps its coarsest), in glTF metres. Items share the hero's bones (the game merges them onto the hero's
    skeleton), so they are posed by the hero's idle. Also returns the body's rig (its joints in that pose).
    """
    sc = w.get("scale", 1.0)
    body, rig = model_lods(gl, dec, w["model"], infos.get(w["model"]), painter=painter, scale=sc)
    parts = [body]
    for item in w["items"]:
        if _glb_of(gl, item).exists():
            parts.append(model_lods(gl, dec, item, infos.get(item), pose=rig.world, painter=painter, scale=sc)[0])
    count = max(len(p) for p in parts)
    return [[m for p in parts for m in p[min(k, len(p) - 1)]] for k in range(count)], rig


def rig_entry(rig: Rig, scale: float) -> dict | None:
    """The unit's `rig` (rig.py) from its body's joints in the pose its file is written in; None where the skeleton
    is not a person's. The pose is the idle's name, or the bind pose's shape where the model has no idle."""
    pts, bones = rigs.points_from_bones(rig.world, lambda p: to_figure(p, scale))
    return rigs.rig_block(pts, bones, pose=rig.pose or rigs.bind_pose_name(pts), armed=False)


def collect(files: dict[str, str], items_game: str) -> list[dict]:
    """What to build: each hero and model-bearing unit, with its model, items, scale and names."""
    wanted: list[dict] = []
    defaults = default_items(items_game) if items_game else {}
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
        name = entry.get("workshop_guide_name") or short.replace("_", " ").title()
        wanted.append({"id": short, "model": model, "items": defaults.get(hid, []), "kind": "hero",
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
                       "aliases": [uid], "type": unit_class(uid, entry)})
    return wanted


def write_pack(folder: Path, tool: Path, out_dir: Path, *, source: str, only: list[str] | None = None,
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
        export(tool, pak, models, tmp / "m", {m: i.idle for m, i in infos.items()})
        from . import s2tex

        # Masks the glTF export leaves out (metal, specular), straight from the package.
        docs = [glb.read(f)[0] for f in (tmp / "m").rglob("*.glb")]
        have = {p.stem.lower() for p in (tmp / "m").rglob("*.png")}
        s2tex.fetch(tool, [pak], s2tex.wanted_textures(docs), have, tmp / "m" / "more")
        del docs
        images = s2tex.Images(tmp / "m", s2tex.MODEL_SIDE, s2tex.MODEL_SURFACE_SIDE)
        units: dict[str, dict] = {}
        failed = []
        for w in wanted:
            if not _glb_of(tmp / "m", w["model"]).exists():
                failed.append(w["id"])
                continue
            painter = s2tex.Painter(images)
            try:
                lods, body = unit_lods(tmp / "m", tmp / "d", w, infos, painter)
            except Exception as ex:  # noqa: BLE001 - materials that do not read: the model in one colour
                say(f"  {w['id']}: materials not read ({ex})")
                painter = None
                lods, body = unit_lods(tmp / "m", tmp / "d", w, infos)
            game = [[(to_figure(p, w["scale"]), t) for p, t in level] for level in lods]
            if not game[0]:
                failed.append(w["id"])
                continue
            built = modelpack.build_lods(game)
            key = f"{w['model']}|{','.join(w['items'])}|{w['scale']}|{build}|lods{modelpack.FORMAT}"
            asset = {"source": source, "version": 1, "game": GAME, "gameBuild": build, "unit": w["id"], "scale": 1}
            meta = {"unit": w["id"], "kind": w["kind"], "domain": "person",
                    "anchor": "ground", "pivots": {}}
            modelpack.write_unit_glb(out_dir / f"{w['id']}.glb", built, meta, asset,
                                     None if painter is None or painter.empty else painter)
            units[w["id"]] = modelpack.unit_entry(
                w["id"], built, kind=w["kind"], domain=meta["domain"], name=w["name"], aliases=w["aliases"],
                type_word=w["type"], source_key=key, model=w["model"], items=w["items"], modelScale=w["scale"])
            r = rig_entry(body, w["scale"])
            if r is not None:
                units[w["id"]]["rig"] = r
    if units:
        # Some models asked for (`--only`): the pack's other models stay in its index.
        if only:
            units = {**modelpack.read_units(out_dir), **units}
        modelpack.write_index(out_dir, GAME, build, source, units)
    return {"units": units, "failed": failed}
