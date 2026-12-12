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


# --- surface maps (normal, metal/roughness) ---------------------------------------------------------------------


def dome(size=64, alpha=None):
    """A raised dome as a tangent-space normal map, green up (glTF), as Source2Viewer decodes the game's maps."""
    y, x = np.mgrid[0:size, 0:size].astype(np.float64)
    h = np.exp(-((x - size / 2) ** 2 + (y - size / 2) ** 2) / (2 * (size / 6) ** 2)) * size / 4
    n = np.stack([-np.gradient(h, axis=1), np.gradient(h, axis=0), np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    out = np.zeros((size, size, 4), np.uint8)
    out[..., :3] = np.clip((n + 1) * 127.5 + 0.5, 0, 255).astype(np.uint8)
    out[..., 3] = 255 if alpha is None else alpha
    return out


@pytest.fixture
def surfaces(tmp_path):
    png(tmp_path, "wall_color", solid((200, 100, 50)))
    png(tmp_path, "wall_normal", dome(alpha=np.tile(np.linspace(0, 255, 64, dtype=np.uint8), (64, 1))))
    PIL.fromarray(dome()[..., :3], "RGB").save(tmp_path / "gun_normal.png")  # no alpha: roughness elsewhere
    rough = np.zeros((16, 16, 4), np.uint8)
    rough[..., 0] = 64  # red: roughness 0.25 (weapons)
    rough[:8, :, 1] = 255  # green: metal on the top half
    rough[..., 3] = 255
    png(tmp_path, "gun_rough", rough)
    png(tmp_path, "flat_normal", solid((128, 128, 255), alpha=100))
    ao = solid((255, 255, 255))
    ao[:4] = 64
    png(tmp_path, "wall_ao", ao)
    spec = solid((0, 0, 0))
    spec[:, :4, 0] = 255
    png(tmp_path, "hero_masks1", np.dstack([np.zeros((8, 8, 2), np.uint8), np.full((8, 8), 255, np.uint8),
                                            np.full((8, 8), 255, np.uint8)]))
    png(tmp_path, "rock_spec", spec)
    two = dome()
    two[..., 2] = 0  # blue not stored (BC5)
    png(tmp_path, "two_normal", two)
    return s2tex.Images(tmp_path, 512, 32)


def decoded(images, index):
    return np.asarray(PIL.open(__import__("io").BytesIO(images.blobs[index][0])).convert("RGB"), np.float64)


def curl(rgb):
    """< 0: green points to the image's top (glTF's convention), > 0: down."""
    n = rgb / 127.5 - 1
    p, q = n[..., 0] / n[..., 2], n[..., 1] / n[..., 2]
    return np.corrcoef(np.diff(p, axis=0)[:, :-1].ravel(), np.diff(q, axis=1)[:-1, :].ravel())[0, 1]


def test_cs2_normal_map_keeps_green_up_and_its_alpha_is_the_roughness(surfaces):
    look = s2tex.resolve(mat("wall", texs={"g_tColor": "wall_color", "g_tNormal": "wall_normal",
                                           "g_tAmbientOcclusion": "wall_ao"}, floats={"g_flMetalness": 0.0}), surfaces)
    s = look.surface
    assert s.normal is not None and s.mr is not None and s.ao
    n = decoded(surfaces, s.normal)
    assert max(n.shape[:2]) == 32 and n[..., 2].mean() > 230
    assert curl(n) < -0.1  # a dome stays a dome: no flip, no channel mixing (JPEG without chroma subsampling)
    mr = decoded(surfaces, s.mr)
    assert mr[:, 0, 1].mean() < 30 and mr[:, -1, 1].mean() > 225  # green: roughness from the normal's alpha
    assert mr[..., 2].max() < 10  # blue: no metal
    assert mr[:2, :, 0].mean() < 90 and mr[-2:, :, 0].mean() > 240  # red: occlusion
    assert s.rough == pytest.approx(0.5, abs=0.05) and s.metal == 0.0


def test_weapon_roughness_and_metal_come_from_its_metal_map(surfaces):
    look = s2tex.resolve(mat("gun", "csgo_weapon.vfx", texs={"g_tColor": "wall_color", "g_tNormal": "gun_normal",
                                                             "g_tMetalness": "gun_rough"}), surfaces)
    mr = decoded(surfaces, look.surface.mr)
    assert mr[..., 1].mean() == pytest.approx(64, abs=4)
    assert mr[:6, :, 2].mean() > 240 and mr[-6:, :, 2].mean() < 15


def test_flat_maps_become_constants_and_two_channel_maps_get_their_blue(surfaces):
    look = s2tex.resolve(mat("plaster", "csgo_lightmappedgeneric.vfx", texs={
        "g_tColor": "wall_color", "g_tLayer1NormalRoughness": "flat_normal"}, floats={"g_flMetalness": 1.0}), surfaces)
    s = look.surface
    assert s.normal is None and s.mr is None
    assert s.rough == pytest.approx(100 / 255, abs=0.01) and s.metal == 1.0
    two = s2tex.resolve(mat("bc5", "hero.vfx", texs={"g_tColor": "wall_color", "g_tNormal": "two_normal"}), surfaces)
    assert decoded(surfaces, two.surface.normal)[..., 2].mean() > 230


def test_dota_metal_mask_bump_strength_and_specular(surfaces):
    hero = s2tex.resolve(mat("hero", "hero.vfx", ints={"F_MASKS_1": 1}, texs={
        "g_tColor": "wall_color", "g_tNormal": "gun_normal", "g_tMasks1": "hero_masks1"}), surfaces)
    assert hero.surface.metal == 1.0 and hero.surface.mr is None  # all metal: a constant
    rock = s2tex.resolve(mat("rock", "global_lit_simple.vfx", ints={"F_NORMAL_MAP": 1, "F_SPECULAR": 1},
                             floats={"g_flBumpStrength": 0.4, "g_flSpecularIntensity": 1.0},
                             texs={"g_tColor": "wall_color", "g_tNormal": "gun_normal", "g_tSpecular": "rock_spec"}),
                         surfaces)
    assert rock.surface.scale == pytest.approx(0.4)
    mr = decoded(surfaces, rock.surface.mr)
    assert mr[:, :4, 1].mean() < mr[:, -4:, 1].mean()  # rougher where there is no specular


def test_level_and_model_materials_carry_the_maps_and_coarse_levels_only_the_constants(tmp_path, surfaces):
    look = s2tex.resolve(mat("wall", texs={"g_tColor": "wall_color", "g_tNormal": "wall_normal",
                                           "g_tAmbientOcclusion": "wall_ao"}), surfaces)
    w = s2tex.Writer("test")
    tri = np.array([[0, 1, 2]], np.uint32)
    pos = np.array([[0, 0, 0], [1, 0, 0], [0, 0, 1]], np.float32)
    w.part("structure:wall", pos, tri, np.zeros((3, 2), np.float32), np.full((3, 3), 0.5, np.float32),
           w.material(look, surfaces))
    w.write(tmp_path / "l.glb")
    doc, _ = glb.read(tmp_path / "l.glb")
    m = doc["materials"][0]
    pbr = m["pbrMetallicRoughness"]
    assert m["normalTexture"]["texCoord"] == 0 and m["normalTexture"]["scale"] == 1.0
    assert pbr["metallicRoughnessTexture"]["index"] == m["occlusionTexture"]["index"]
    assert pbr["roughnessFactor"] == 1.0 and pbr["metallicFactor"] == 1.0
    assert len(doc["images"]) == 3 and all(i["mimeType"] == "image/jpeg" for i in doc["images"])
    p = s2tex.Painter(surfaces)
    li = p.look_of(mat("wall", texs={"g_tColor": "wall_color", "g_tNormal": "wall_normal"}), None)
    blobs = []
    mats = s2tex.Materials(p, lambda data, target: blobs.append(data) or len(blobs) - 1)
    fine, coarse = mats.material(li, surface=True), mats.material(li, surface=False)
    assert "normalTexture" in mats.materials[fine] and "normalTexture" not in mats.materials[coarse]
    assert mats.materials[coarse]["pbrMetallicRoughness"]["roughnessFactor"] == pytest.approx(0.5, abs=0.05)
    assert "metallicRoughnessTexture" not in mats.materials[coarse]["pbrMetallicRoughness"]


def test_without_a_surface_size_nothing_changes(images):
    look = s2tex.resolve(mat("wall", texs={"g_tColor": "wall_color", "g_tNormal": "wall_color"}), images)
    assert look.surface is None


def test_fetch_asks_the_package_only_for_what_the_export_left_out(tmp_path, monkeypatch):
    doc = {"materials": [mat("hero", "hero.vfx", texs={"g_tColor": "c.vtex", "g_tMasks1": "m1_tga_1.vtex",
                                                        "g_tMasks2": "m2_tga_2.vtex", "g_tNormal": "n.vtex"})]}
    assert s2tex.wanted_textures([doc]) == {"m1_tga_1", "m2_tga_2", "n"}
    monkeypatch.setitem(s2tex._VTEX_INDEX, str(tmp_path / "pak01_dir.vpk"),
                        {"m1_tga_1": "materials/models/m1_tga_1.vtex_c", "n": "materials/n.vtex_c"})
    (tmp_path / "pak01_dir.vpk").write_bytes(b"")
    runs = []
    monkeypatch.setattr("subprocess.run", lambda args, **kw: runs.append(args))
    asked = s2tex.fetch("s2v", [tmp_path / "pak01_dir.vpk"], {"m1_tga_1", "m2_tga_2", "n"}, {"n"}, tmp_path / "out")
    assert asked == 1 and runs[0][runs[0].index("-f") + 1] == "materials/models/m1_tga_1.vtex_c"


def test_a_noisy_surface_map_larger_than_one_byte_per_pixel_is_still_written(tmp_path):
    # Regression: quality 90 without chroma subsampling made a noisy normal map bigger than the one byte per
    # pixel Pillow gives an optimized JPEG, and the whole level failed ("Suspension not allowed here").
    import io

    from PIL import ImageFile

    noise = np.random.default_rng(7).integers(0, 256, (256, 256, 3), dtype=np.uint8)
    imgs = s2tex.Images(tmp_path)
    k = imgs.add(noise, False, quality=90, data=True)
    data, mime = imgs.blobs[k]
    assert mime == "image/jpeg" and len(data) > 256 * 256
    back = np.asarray(PIL.open(io.BytesIO(data)).convert("RGB"), np.int16)
    assert back.shape == noise.shape and np.abs(back - noise).mean() < 12
    # The encoder's buffer is back to Pillow's own size afterwards.
    assert ImageFile.MAXBLOCK == 65536
