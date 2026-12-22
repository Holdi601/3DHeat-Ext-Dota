"""Trees as instanced kinds: every instance puts the model's shape exactly where the game stands the tree."""

from __future__ import annotations

import numpy as np

from heat3d_ext_dota import dota_map as m
from heat3d_ext_dota.levelkinds import make_kinds


def quat_matrix(q):
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def drawn(kind, i, shape=0):
    """Where the viewer draws placement `i`'s shape: the exact rows when given, else T R S."""
    v = kind.shapes[shape][0].astype(np.float64)
    if kind.rows is not None:
        r = kind.rows[i].astype(np.float64)
        return v @ r[:, :3].T + r[:, 3]
    return (v * kind.scale[i]) @ quat_matrix(kind.rotation[i]).T + kind.translation[i]


SHAPE = np.array([[0.0, 0.0, 0.0], [30.0, 0.0, 0.0], [0.0, 10.0, 0.0], [0.0, 0.0, 200.0]])
FACES = np.array([[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]])
COLS = np.full((4, 3), 0.5, np.float32)


def entities():
    return [
        m.Entity(m.TREE, "models/t.vmdl", origin=(100.0, 200.0, 10.0), angles=(0.0, 90.0, 0.0), scales=(2.0, 2.0, 2.0)),
        m.Entity(m.TREE, "models/t.vmdl", origin=(-50.0, 0.0, 0.0), angles=(5.0, 30.0, -3.0), scales=(1.0, 1.5, 0.8)),
        m.Entity(m.TREE, "models/t.vmdl", origin=(0.0, 7.0, 1.0), angles=(0.0, 0.0, 0.0), scales=(-1.0, 1.0, 1.0)),
    ]


def test_every_tree_lands_where_the_game_stands_it():
    ents = entities()
    turns = np.array([m.rotation(*e.angles) * np.array(e.scales)[None, :] for e in ents])
    kinds, left_out = make_kinds("t", turns, [e.origin for e in ents], [(SHAPE, FACES, COLS)], ["model"])
    assert left_out == 0
    plain, mirrored = kinds
    assert (plain.count, mirrored.count) == (2, 1) and mirrored.name == "t mirrored"
    for i, e in enumerate(ents[:2]):
        assert np.allclose(drawn(plain, i), m.to_viewer(e.place(SHAPE)), atol=1e-3)
    assert np.allclose(drawn(mirrored, 0), m.to_viewer(ents[2].place(SHAPE)), atol=1e-3)
    # A turn times sizes along the model's axes is always a rotation and a scale: no rows needed.
    assert plain.rows is None and mirrored.rows is None
    assert plain.height > 300  # the scaled-up tree's top, in the viewer's +Y


def test_faces_keep_facing_out_in_a_mirrored_kind():
    ents = entities()[2:]
    turns = np.array([m.rotation(*e.angles) * np.array(e.scales)[None, :] for e in ents])
    (kind,), _ = make_kinds("t", turns, [e.origin for e in ents], [(SHAPE, FACES, COLS)], ["model"])
    world = m.to_viewer(ents[0].place(SHAPE))
    v = drawn(kind, 0)
    for f_game, f_kind in zip(FACES, kind.shapes[0][1]):
        n_game = np.cross(world[f_game[1]] - world[f_game[0]], world[f_game[2]] - world[f_game[0]])
        n_kind = np.cross(v[f_kind[1]] - v[f_kind[0]], v[f_kind[2]] - v[f_kind[0]])
        # The game's mirror turns its faces inside out; the kind's are turned back once, so they face the other way.
        assert np.dot(n_game, n_kind) < 0


def test_a_sheared_placement_carries_exact_rows():
    shear = np.array([[[1.0, 0.5, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]])
    (kind,), _ = make_kinds("t", shear, [(1.0, 2.0, 3.0)], [(SHAPE, FACES, COLS)], ["model"])
    assert kind.rows is not None
    want = m.to_viewer(SHAPE @ shear[0].T + np.array([1.0, 2.0, 3.0]))
    assert np.allclose(drawn(kind, 0), want, atol=1e-4)


def test_flat_or_broken_placements_are_left_out():
    turns = np.array([np.eye(3), np.zeros((3, 3)), np.full((3, 3), np.nan)])
    kinds, left_out = make_kinds("t", turns, np.zeros((3, 3)), [(SHAPE, FACES, COLS)], ["model"])
    assert left_out == 2 and sum(k.count for k in kinds) == 1
