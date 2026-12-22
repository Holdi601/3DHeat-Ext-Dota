"""
Trees as instanced kinds: each tree model once, in its own shape and in its outline, and every tree that stands
it as one instance (glTF `EXT_mesh_gpu_instancing`), so the 3DHeat viewer draws each tree in the shape its
distance asks for - the model close up ("Level detail: Full" draws it everywhere), the outline far off.

A kind is a node `plants:<model>`: its mesh the model's shape, `extras.lods` the coarser ones (the outline). The
game gives no switching distances for its trees, so there is no `extras.lodDistances`: the viewer picks a shape by
how many pixels a tree covers.

Frames: a shape is the model's points in the viewer's frame, P v with P the game -> viewer turn ((X, Y, Z) ->
(X, Z, -Y), a rotation). A tree the game stands at R S (its turn and sizes) and origin o is the instance
A = P R S P^T, t = P o. A tree with a negative size (a mirror) cannot be an instance of that shape: it goes to a kind
of its own whose shapes are mirrored along x (G = diag(-1, 1, 1)), placed by A G. Each placement's exact rows are
written as `_ROW0`.. `_ROW2` where a rotation and a size along the model's axes do not say it exactly.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

#: The game's frame -> the viewer's: (X, Y, Z) -> (X, Z, -Y).
P = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]])
G = np.array([-1.0, 1.0, 1.0])


@dataclass
class Kind:
    """One tree model's placements of one handedness."""

    name: str
    shapes: list  # [(verts float32 (k, 3) viewer frame, faces uint32 (m, 3), colours float32 (k, 3) sRGB)], finest first
    labels: list  # what each shape is: "model", "outline"
    translation: np.ndarray  # (n, 3) float32, viewer frame
    rotation: np.ndarray  # (n, 4) float32 quaternions x y z w
    scale: np.ndarray  # (n, 3) float32
    rows: np.ndarray | None  # (n, 3, 4) float32 exact affine rows, or None when TRS says every placement exactly
    height: float  # the tallest placement's top above its foot

    @property
    def count(self) -> int:
        return len(self.translation)

    @property
    def triangles(self) -> list[int]:
        return [int(len(s[1])) for s in self.shapes]


def quaternions(r: np.ndarray) -> np.ndarray:
    """Rotation matrices (n, 3, 3), column vectors, as unit quaternions x y z w (Shepperd's method)."""
    r = np.asarray(r, np.float64)
    q = np.zeros((len(r), 4))
    tr = r[:, 0, 0] + r[:, 1, 1] + r[:, 2, 2]
    case = np.stack([tr, r[:, 0, 0], r[:, 1, 1], r[:, 2, 2]], 1).argmax(1)
    for c in range(4):
        s = case == c
        if not s.any():
            continue
        x = r[s]
        if c == 0:
            k = np.sqrt(np.maximum(tr[s] + 1.0, 1e-12)) * 2
            q[s] = np.stack([(x[:, 2, 1] - x[:, 1, 2]) / k, (x[:, 0, 2] - x[:, 2, 0]) / k,
                             (x[:, 1, 0] - x[:, 0, 1]) / k, 0.25 * k], 1)
        elif c == 1:
            k = np.sqrt(np.maximum(1.0 + x[:, 0, 0] - x[:, 1, 1] - x[:, 2, 2], 1e-12)) * 2
            q[s] = np.stack([0.25 * k, (x[:, 0, 1] + x[:, 1, 0]) / k, (x[:, 0, 2] + x[:, 2, 0]) / k,
                             (x[:, 2, 1] - x[:, 1, 2]) / k], 1)
        elif c == 2:
            k = np.sqrt(np.maximum(1.0 + x[:, 1, 1] - x[:, 0, 0] - x[:, 2, 2], 1e-12)) * 2
            q[s] = np.stack([(x[:, 0, 1] + x[:, 1, 0]) / k, 0.25 * k, (x[:, 1, 2] + x[:, 2, 1]) / k,
                             (x[:, 0, 2] - x[:, 2, 0]) / k], 1)
        else:
            k = np.sqrt(np.maximum(1.0 + x[:, 2, 2] - x[:, 0, 0] - x[:, 1, 1], 1e-12)) * 2
            q[s] = np.stack([(x[:, 0, 2] + x[:, 2, 0]) / k, (x[:, 1, 2] + x[:, 2, 1]) / k, 0.25 * k,
                             (x[:, 1, 0] - x[:, 0, 1]) / k], 1)
    return q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-12)


def nearest_trs(a: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For each A (n, 3, 3, det > 0): the nearest rotation (quaternion, its polar factor), the size along the model's
    axes, and whether rotation times size gives A exactly (to 1e-4 of its size)."""
    u, _s, vt = np.linalg.svd(a)
    r = u @ vt
    bad = np.linalg.det(r) < 0
    if bad.any():
        u[bad, :, -1] *= -1
        r = u @ vt
    s = np.einsum("nji,nji->ni", r, a)  # diag(R^T A)
    s = np.where(np.abs(s) > 1e-9, s, 1e-9)
    err = np.abs(r * s[:, None, :] - a).max((1, 2))
    exact = err <= 1e-4 * np.maximum(np.abs(a).max((1, 2)), 1e-9)
    return quaternions(r), s, exact


def make_kinds(name: str, turns: np.ndarray, origins: np.ndarray, shapes: list, labels: list) -> tuple[list[Kind], int]:
    """
    The kinds of one tree model: `turns` (n, 3, 3) the game's R S of each tree (column vectors), `origins` (n, 3)
    where it stands (game units), `shapes` [(verts, faces, sRGB colours)] in the model's frame (game units, Z up),
    finest first. Returns the kinds (one per handedness) and how many trees were left out (not finite, flat).
    """
    turns = np.asarray(turns, np.float64).reshape(-1, 3, 3)
    origins = np.asarray(origins, np.float64).reshape(-1, 3)
    a = np.einsum("ij,njk,lk->nil", P, turns, P)
    t = origins @ P.T
    with np.errstate(invalid="ignore", over="ignore"):
        det = np.linalg.det(a) if len(a) else np.zeros(0)
        ok = np.isfinite(a).all((1, 2)) & np.isfinite(t).all(1) & np.isfinite(det)
        ok &= np.abs(det) > 1e-12 * np.maximum(np.abs(a).max((1, 2)) ** 3, 1e-30) if len(a) else ok
    mirrored = det < 0
    out: list[Kind] = []
    for flip in (False, True):
        sel = ok & (mirrored == flip)
        if not sel.any():
            continue
        aa = a[sel] * G[None, None, :] if flip else a[sel]
        q, s, exact = nearest_trs(aa)
        ks = []
        for v, f, c in shapes:
            sv = np.asarray(v, np.float64) @ P.T
            sf = np.asarray(f, np.int64)
            if flip:
                sv = sv * G
                sf = sf[:, [0, 2, 1]]
            ks.append((sv.astype(np.float32), sf.astype(np.uint32), np.asarray(c, np.float32)))
        tt = t[sel]
        rows = None if exact.all() else np.concatenate([aa, tt[:, :, None]], 2).astype(np.float32)
        # The viewer's up is +Y: a placement's top is the highest its shape reaches along A's second row.
        top = float(np.max(ks[0][0].astype(np.float64) @ aa[:, 1, :].T)) if len(ks[0][0]) else 0.0
        out.append(Kind(name + (" mirrored" if flip else ""), ks, list(labels), tt.astype(np.float32),
                        q.astype(np.float32), s.astype(np.float32), rows, max(top, 0.0)))
    return out, int((~ok).sum())


def vertex_normals(v: np.ndarray, f: np.ndarray) -> np.ndarray:
    """Area-weighted vertex normals."""
    v = np.asarray(v, np.float64)
    f = np.asarray(f, np.int64)
    n = np.zeros_like(v)
    if len(f):
        fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        for k in range(3):
            np.add.at(n, f[:, k], fn)
    length = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.where(length > 1e-12, n / np.maximum(length, 1e-12), np.array([0.0, 1.0, 0.0]))
    return n.astype(np.float32)
