"""s2tex: Source 2 materials as base-colour textures, on synthetic exports (no game files)."""

import json
import struct

import numpy as np
import pytest

from heat3d_ext_dota import glb, s2tex

PIL = pytest.importorskip("PIL.Image")


def png(folder, stem, rgba):
    PIL.fromarray(np.asarray(rgba, np.uint8), "RGBA").save(folder / f"{stem}.png")


def solid(colour, alpha=255, size=8):
    a = np.zeros((size, size, 4), np.uint8)
    a[..., :3] = colour
    a[..., 3] = alpha
    return a


def mat(name, shader="csgo_complex.vfx", ints=None, floats=None, vecs=None, texs=None):
    return {"name": name.rsplit("/", 1)[-1], "extras": {"vmat": {
        "Name": f"materials/{name}.vmat", "ShaderName": shader, "IntParams": ints or {}, "FloatParams": floats or {},
        "VectorParams": vecs or {}, "TextureParams": texs or {}}}}


@pytest.fixture
def images(tmp_path):
    png(tmp_path, "wall_color", solid((200, 100, 50)))
    leaf = solid((40, 160, 40))
    leaf[:4, :, 3] = 0  # half the card cut out
    png(tmp_path, "leaf_color", leaf)
    png(tmp_path, "opaque_flagged", solid((90, 90, 90)))
    png(tmp_path, "mask", solid((255, 255, 255)))
    big = np.zeros((2048, 1024, 4), np.uint8)
    big[..., 0] = 255
    big[..., 3] = 0  # colour under no alpha must survive the shrinking
    png(tmp_path, "big_color", big)
    return s2tex.Images(tmp_path, 512)


def test_base_colour_is_the_texture_times_its_tint(images):
    look = s2tex.resolve(mat("wall", texs={"g_tColor": "wall_color.vtex"}, vecs={"g_vColorTint": [0.5, 1, 1, 0]}),
                         images)
    assert look.image is not None and look.alpha == "OPAQUE"
    assert look.color == pytest.approx((100 / 255, 100 / 255, 50 / 255), abs=0.01)
    assert images.blobs[look.image][1] == "image/jpeg"


def test_alpha_test_is_a_mask_only_where_the_texture_cuts_out(images):
    leaf = s2tex.resolve(mat("leaf", "csgo_foliage.vfx", ints={"F_ALPHA_TEST": 1},
                             floats={"g_flAlphaTestReference": 0.3}, texs={"g_tColor": "leaf_color.vtex"}), images)
    assert leaf.alpha == "MASK" and leaf.cutoff == pytest.approx(0.3) and leaf.double
    assert images.blobs[leaf.image][1] == "image/png"
    flagged = s2tex.resolve(mat("hero", "hero.vfx", ints={"F_ALPHA_TEST": 1}, texs={"g_tColor": "opaque_flagged"}),
                            images)
    assert flagged.alpha == "OPAQUE"


def test_tools_sky_and_effects_are_not_drawn(images):
    assert s2tex.resolve(mat("tools/toolsclip"), images) is None
    assert s2tex.resolve(mat("x", "csgo_sky.vfx"), images) is None
    assert s2tex.resolve(mat("x", "csgo_effects.vfx", texs={"g_tColor": "wall_color"}), images) is None
    assert s2tex.resolve(mat("decals/path_tintable", ints={"F_OVERLAY": 1}, texs={"g_tColor": "leaf_color"}), images) is None


def test_water_glass_and_missing_textures_keep_a_colour(images):
    water = s2tex.resolve(mat("river", "water_dota.vfx"), images)
    assert water.water and water.image is None and water.color == s2tex.WATER
    glass = s2tex.resolve(mat("window", "csgo_glass.vfx"), images)
    assert glass.alpha == "BLEND" and glass.kind == "glass"
    gone = s2tex.resolve(mat("lost", texs={"g_tColor": "not_exported.vtex"}, vecs={"g_vColorTint": [0.2, 0.4, 0.6, 0]}),
                         images)
    assert gone.image is None and gone.color == pytest.approx((0.2, 0.4, 0.6))


def test_shrinking_keeps_the_colour_under_a_clear_alpha(images):
    t = images.texture("big_color.vtex")
    assert max(t.shape[:2]) == 512 and t[..., 0].mean() > 250


def test_painted_layers_split_triangles_by_the_layer_that_wins(images):
    terrain = mat("blends/mod", "multiblend.vfx", texs={"g_tColor0": "wall_color", "g_tColor1": "leaf_color"},
                  floats={"g_flTexCoordScale0": 2.0, "g_flTexCoordScale1": 1.0})
    look = s2tex.resolve(terrain, images)
    assert [ly.name for ly in look.layers] == ["mod_0", "mod_1"] and look.blend == "dota"
    w = s2tex.blend_weights({"_TEXCOORD_1": np.array([[0, 0, 0, 0], [1, 0, 0, 0]], np.float32)}, 2)
    assert w[0].tolist() == [1, 0, 0, 0] and w[1].tolist() == [0, 1, 0, 0]


def test_painter_gives_welded_and_simplified_meshes_their_materials(images):
    p = s2tex.Painter(images)
    a = p.look_of(mat("wall", texs={"g_tColor": "wall_color"}), None)
    b = p.look_of(mat("leaf", texs={"g_tColor": "opaque_flagged"}), None)
    quad = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], float)
    uv_a = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32)
    p.add(quad, np.array([[0, 1, 2], [0, 2, 3]]), uv_a, a)
    p.add(quad + [2, 0, 0], np.array([[0, 1, 2], [0, 2, 3]]), uv_a * 0.5, b)
    v = np.vstack([quad, quad + [2, 0, 0]])
    f = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]])
    out = {li: (pos, tri, uv) for li, pos, tri, uv in p.paint(v, f)}
    assert set(out) == {a, b}
    pos, tri, uv = out[b]
    corner = np.argmin(np.linalg.norm(pos - [3, 1, 0], axis=1))
    assert uv[corner] == pytest.approx([0.5, 0.5])


def test_level_writer_keeps_the_collision_mesh_in_its_own_scene(tmp_path, images):
    look = s2tex.resolve(mat("wall", texs={"g_tColor": "wall_color"}), images)
    w = s2tex.Writer("test")
    tri = np.array([[0, 1, 2]], np.uint32)
    pos = np.array([[0, 0, 0], [1, 0, 0], [0, 0, 1]], np.float32)
    w.part("ground:wall", pos, tri, np.zeros((3, 2), np.float32), np.full((3, 3), 0.5, np.float32),
           w.material(look, images))
    w.flat_part("ground:concrete", pos, tri, scene=1)
    w.scenes[1]["name"] = "collision"
    w.write(tmp_path / "l.glb")
    doc, blob = glb.read(tmp_path / "l.glb")
    assert [n for n, _, _ in glb.meshes(doc, blob)] == ["ground:wall"]
    assert [n for n, _, _ in glb.meshes(doc, blob, scene=glb.scene_named(doc, "collision"))] == ["ground:concrete"]
    assert doc["images"][0]["mimeType"] == "image/jpeg" and doc["samplers"][0]["wrapS"] == 10497
    prim = doc["meshes"][0]["primitives"][0]
    assert {"POSITION", "TEXCOORD_0", "COLOR_0"} <= set(prim["attributes"])


def test_thinning_keeps_small_pieces_and_cuts_big_foliage_by_whole_cards(images):
    leaf = s2tex.resolve(mat("leaf", "csgo_foliage.vfx", ints={"F_ALPHA_TEST": 1}, texs={"g_tColor": "leaf_color"}),
                         images)
    small = s2tex.Piece()
    small.add(np.zeros((3, 3)), np.array([[0, 1, 2]]), np.zeros((3, 2)), np.ones((3, 3)))
    cards = s2tex.Piece()
    n = 30_000
    base = np.repeat(np.arange(n)[:, None] * 10.0, 3, axis=0).reshape(-1, 1) + np.tile([[0, 0, 0], [1, 0, 0], [0, 1, 0]], (n, 1))
    cards.add(base, np.arange(3 * n).reshape(-1, 3), np.zeros((3 * n, 2)), np.ones((3 * n, 3)))
    pieces = {("structure", "small"): small, ("structure", "leaf"): cards}
    looks = {"small": s2tex.Look(name="small"), "leaf": leaf}
    out = s2tex.thin(pieces, looks, budget=15_000)
    assert out[("structure", "small")] is small
    kept = out[("structure", "leaf")].arrays()[1]
    assert 10_000 <= len(kept) <= 16_000
