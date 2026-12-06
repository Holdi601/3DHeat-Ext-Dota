"""
What a model's decompiled `.vmdl` (Source2Viewer's ModelDoc text, KeyValues3) says about its meshes: which
render mesh files make each level of detail, which animation is the idle one, and the attachment points.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_TOKEN = re.compile(
    r'\s+|//[^\n]*|<!--.*?-->|"""(?P<ml>.*?)"""|"(?P<s>(?:[^"\\]|\\.)*)"|(?P<p>[{}\[\]=,])|(?P<w>[^\s{}\[\]=,"]+)', re.S)


def _tokens(text: str):
    for m in _TOKEN.finditer(text):
        if m.group("ml") is not None:
            yield "s", m.group("ml")
        elif m.group("s") is not None:
            yield "s", m.group("s")
        elif m.group("p"):
            yield "p", m.group("p")
        elif m.group("w"):
            yield "w", m.group("w")


def parse_kv3(text: str):
    """A KeyValues3 text document as dicts, lists, strings, numbers and booleans (flags such as `resource:` dropped)."""
    toks = list(_tokens(text))
    at = 0

    def value():
        nonlocal at
        kind, tok = toks[at]
        at += 1
        if kind == "p" and tok == "{":
            out = {}
            while toks[at] != ("p", "}"):
                k = toks[at][1]
                at += 1
                if toks[at] == ("p", "="):
                    at += 1
                out[k] = value()
            at += 1
            return out
        if kind == "p" and tok == "[":
            out = []
            while toks[at] != ("p", "]"):
                if toks[at] == ("p", ","):
                    at += 1
                    continue
                out.append(value())
            at += 1
            return out
        if kind == "s":
            return tok
        if tok.endswith(":") and at < len(toks) and toks[at][0] == "s":  # resource:"..." and other flagged values
            at += 1
            return toks[at - 1][1]
        if tok in ("true", "false"):
            return tok == "true"
        if tok == "null":
            return None
        try:
            return int(tok)
        except ValueError:
            try:
                return float(tok)
            except ValueError:
                return tok

    return value() if toks else {}


@dataclass
class ModelInfo:
    #: Render mesh name -> its decompiled mesh file (`.dmx`, path inside the game).
    files: dict[str, str] = field(default_factory=dict)
    #: The model's own levels of detail, finest first: the render meshes of each.
    lods: list[list[str]] = field(default_factory=list)
    #: The idle animation's name (the one the game plays standing: `ACT_DOTA_IDLE`), if any.
    idle: str = ""
    #: Attachment name -> (parent bone, origin, angles) in the model's own units (inches, degrees).
    attachments: dict[str, tuple[str, list[float], list[float]]] = field(default_factory=dict)
    #: Render meshes only another choice of a body group shows (the game shows each group's first choice).
    hidden: set[str] = field(default_factory=set)


def _walk(node, out: list):
    if isinstance(node, dict):
        if "_class" in node:
            out.append(node)
        for v in node.values():
            _walk(v, out)
    elif isinstance(node, list):
        for v in node:
            _walk(v, out)


def model_info(text: str) -> ModelInfo:
    """The meshes, levels of detail, idle animation and attachments of a decompiled `.vmdl`."""
    nodes: list[dict] = []
    _walk(parse_kv3(text), nodes)
    info = ModelInfo()
    for n in nodes:
        if n["_class"] == "RenderMeshFile" and n.get("filename"):
            name = n.get("name") or re.sub(r"\.\w+$", "", n["filename"].rsplit("/", 1)[-1])
            info.files.setdefault(name, n["filename"])
    groups = [n for n in nodes if n["_class"] == "LODGroup"]
    every = [r.get("mesh_name") for n in nodes if n["_class"] == "LODGroupAll" for r in n.get("mesh_references", [])]
    groups.sort(key=lambda g: float(g.get("switch_threshold", 0) or 0))
    for g in groups:
        names = [r.get("mesh_name") for r in g.get("mesh_references", []) if r.get("mesh_name")]
        info.lods.append([m for m in names + every if m in info.files])
    shown: set[str] = set()
    other: set[str] = set()
    for n in nodes:
        if n["_class"] == "BodyGroup":
            choices = [c for c in n.get("children", []) if isinstance(c, dict)]
            for k, c in enumerate(choices):
                (shown if k == 0 else other).update(m for m in c.get("meshes", []) if isinstance(m, str))
    info.hidden = other - shown
    info.lods = [[m for m in lod if m not in info.hidden] for lod in info.lods]
    if not info.lods:
        info.lods = [[m for m in info.files if m not in info.hidden]]
    idles = [n for n in nodes if n["_class"] == "AnimFile" and n.get("activity_name") == "ACT_DOTA_IDLE"
             and not n.get("hidden") and n.get("name")]
    # The plain idle: no activity modifier (those are idles with an item or a buff), the heaviest of those.
    plain = [n for n in idles if not n.get("activity_modifiers") and "_alt" not in n["name"]] or idles
    if plain:
        info.idle = max(plain, key=lambda n: float(n.get("activity_weight", 1) or 1))["name"]
    for n in nodes:
        if n["_class"] == "Attachment" and n.get("name"):
            info.attachments[n["name"]] = (n.get("parent_bone", ""), list(n.get("relative_origin", [0, 0, 0])),
                                           list(n.get("relative_angles", [0, 0, 0])))
    return info
