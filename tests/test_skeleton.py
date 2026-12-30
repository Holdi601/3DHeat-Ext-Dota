"""Skin, clips, abilities and portraits of the model pack, on a small jointed figure made here."""

import json

import numpy as np

from heat3d_ext_dota import glb, heroes, modelpack, models, portrait, rig, s2tex, skeleton, vmdl

H = float(np.sqrt(0.5))
STILL, BENT = (0.0, 0.0, 0.0, 1.0), (H, 0.0, 0.0, H)  # a quarter turn about x: up (y) becomes ahead (z)


def export(bones, verts, tris, anims):
    """A glTF as Source2Viewer writes one: `bones` (name, parent, place on the parent), every vertex on one bone,
    `anims` name -> (seconds, {(bone, path): keys})."""
    blob, views, accessors = bytearray(), [], []

    def acc(a, kind, comp):
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": a.nbytes})
        blob.extend(a.tobytes())
        accessors.append({"bufferView": len(views) - 1, "componentType": comp, "count": len(a), "type": kind})
        return len(accessors) - 1

    nodes = [{"name": "model", "children": []}]
    world = {}
    for name, parent, place in bones:
        nodes.append({"name": name, "translation": list(map(float, place))})
        up = 0 if parent is None else 1 + [b[0] for b in bones].index(parent)
        nodes[up].setdefault("children", []).append(len(nodes) - 1)
        world[name] = np.array(place, float) + (world[parent] if parent else 0)
    ibm = np.tile(np.eye(4), (len(bones), 1, 1))
    for k, b in enumerate(bones):
        ibm[k, :3, 3] = -world[b[0]]
    names = [b[0] for b in bones]
    pos = np.array([v for v, _ in verts], np.float32)
    joint = np.zeros((len(verts), 4), np.uint16)
    joint[:, 0] = [names.index(b) for _, b in verts]
    prim = {"attributes": {"POSITION": acc(pos, "VEC3", 5126), "JOINTS_0": acc(joint, "VEC4", 5123),
                           "WEIGHTS_0": acc(np.tile(np.float32([1, 0, 0, 0]), (len(verts), 1)), "VEC4", 5126)},
            "indices": acc(np.array(tris, np.uint16).reshape(-1), "SCALAR", 5123)}
    nodes.append({"name": "model.body", "mesh": 0, "skin": 0})
    out = []
    for name, (seconds, tracks) in anims.items():
        a = {"name": name, "channels": [], "samplers": []}
        for (bone, path), keys in tracks.items():
            keys = np.array(keys, np.float32)
            t = acc(np.linspace(0, seconds, len(keys)).astype(np.float32), "SCALAR", 5126)
            a["samplers"].append({"input": t, "output": acc(keys, f"VEC{keys.shape[1]}", 5126)})
            a["channels"].append({"sampler": len(a["samplers"]) - 1, "target": {"node": 1 + names.index(bone), "path": path}})
        out.append(a)
    doc = {"nodes": nodes, "meshes": [{"primitives": [prim]}], "accessors": accessors, "bufferViews": views,
           "skins": [{"joints": list(range(1, 1 + len(bones))),
                      "inverseBindMatrices": acc(ibm.transpose(0, 2, 1).astype(np.float32).reshape(-1, 16), "MAT4", 5126)}],
           "scenes": [{"nodes": [0, len(nodes) - 1]}], "animations": out}
    return doc, bytes(blob)


BODY = [("root", None, (0, 1, 0)), ("arm_R", "root", (0, 1, 0)), ("weapon_attach", "arm_R", (0, 1, 0)), ("cloth_ik", "root", (0, 0, -1))]
VERTS = [((0, 0, 0), "root"), ((0.2, 0, 0), "root"), ((0, 1, 0.2), "root"), ((0, 2, 0), "arm_R"), ((0.2, 2, 0), "arm_R"), ((0, 3, 0.2), "arm_R")]
TRIS = [(0, 1, 2), (3, 4, 5)]
ANIMS = {
    "idle": (1.0, {("arm_R", "rotation"): [BENT, BENT]}),
    "run": (1.0, {("root", "translation"): [(0, 1, 0), (0, 1.2, 2), (0, 1, 4)], ("arm_R", "rotation"): [BENT, STILL, BENT]}),
}


def built(scale=2.0):
    doc, blob = export(BODY, VERTS, TRIS, ANIMS)
    e = skeleton.Export(doc, blob)
    sk, of = skeleton.skeleton(e, e.sample("idle", 15)[1], scale)
    return doc, blob, e, sk, of


def pack(tmp_path):
    doc, blob, e, sk, of = built()
    skin = skeleton.Skin(sk)
    at = sk.index()
    body, _ = models.posed(doc, blob, idle="idle", bones=lambda p, t, on, js, ws: skin.add(
        0, "", models.to_figure(p, 2.0), t, np.array([at[n] for n in on])[js], ws))
    level = [(models.to_figure(p, 2.0), t) for p, t in body]
    made = modelpack.build_lods([level])
    modelpack.write_unit_glb(tmp_path / "u.glb", made, {"unit": "u"}, {"source": "t"}, None, skin)
    clip = skeleton.clip_of(sk, [(e, of, "run", True)], 15)
    clip.loop = True
    clips = {"idle": skeleton.clip_of(sk, [(e, of, "idle", True)], 15), "run": skeleton.in_place(sk, clip)}
    skeleton.write_clips(tmp_path / "u.clips.glb", sk, skin.kept, clips)
    return sk, skin, clips


def test_the_file_goes_from_its_idle_back_to_the_bind_pose_and_on_to_any_other(tmp_path):
    """What the viewer does with the file: idle position -> bind pose (`bindToIdle` undone) -> the joints' matrices."""
    sk, skin, _ = pack(tmp_path)
    doc, blob = glb.read(tmp_path / "u.glb")
    s = doc["skins"][0]
    names = [doc["nodes"][j]["name"] for j in s["joints"]]
    assert names == ["figure", "model", "root", "arm_R", "weapon_attach"]  # parents first; an unused helper left out
    mats = {k: glb._accessor(doc, blob, i).reshape(-1, 4, 4).transpose(0, 2, 1)
            for k, i in (("ibm", s["inverseBindMatrices"]), ("idle", s["extras"]["bindToIdle"]))}
    mesh = next(n for n in doc["nodes"] if n["name"] == "hull")
    assert mesh["skin"] == 0
    at = doc["meshes"][mesh["mesh"]]["primitives"][0]["attributes"]
    pos, j, w = (glb._accessor(doc, blob, at[k]) for k in ("POSITION", "JOINTS_0", "WEIGHTS_0"))
    assert (w.astype(int).sum(1) == 255).all() and w.dtype == np.uint8 and j.dtype == np.uint16
    m = np.einsum("nk,nkij->nij", w / 255, mats["idle"][j])
    bind = np.linalg.solve(m, np.c_[pos, np.ones(len(pos))][..., None])[:, :3, 0]
    want = models.to_figure(np.array([v for v, _ in VERTS], float), 2.0)
    assert np.allclose(sorted(bind.round(4).tolist()), sorted(want.round(4).tolist()), atol=2e-4)
    # The nodes' own transforms are the idle: world x inverse bind = bindToIdle.
    world = [np.eye(4)] * len(names)
    parent = {c: k for k, n in enumerate(doc["nodes"]) for c in n.get("children", [])}
    for k, node in enumerate(s["joints"]):
        n = doc["nodes"][node]
        local = skeleton.compose(n["translation"], n["rotation"], n.get("scale", [1, 1, 1]))
        world[k] = world[s["joints"].index(parent[node])] @ local if parent[node] in s["joints"] else local
    assert np.allclose(np.stack(world) @ mats["ibm"], mats["idle"], atol=1e-4)
    # The arm hangs forward in the idle: x ahead, at the figure's size.
    assert np.isclose(pos[:, 0].max(), 2.0, atol=1e-4)


def test_a_run_is_played_on_the_spot_and_keeps_its_speed(tmp_path):
    sk, _, clips = pack(tmp_path)
    assert np.isclose(clips["run"].speed, 8.0)  # 4 m in a second, at twice the size
    entry = skeleton.clips_entry("u.clips.glb", clips)
    assert entry["fps"] == 15 and entry["names"]["run"] == {"seconds": 1.0, "loop": True, "speed": 8.0}
    doc, blob = glb.read(tmp_path / "u.clips.glb")
    run = next(a for a in doc["animations"] if a["name"] == "run")
    keys = {(doc["nodes"][c["target"]["node"]]["name"], c["target"]["path"]): glb._accessor(
        doc, blob, run["samplers"][c["sampler"]]["output"]) for c in run["channels"]}
    t = keys["root", "translation"]
    assert len(t) == 16 and np.abs(t[:, 2]).max() < 1e-5 and np.isclose(t[:, 1].max(), 2.4, atol=0.03)  # it still bobs
    q = keys["arm_R", "rotation"] / 32767
    assert q.shape == (16, 4) and np.allclose(np.linalg.norm(q, axis=1), 1, atol=1e-3)
    idle = next((a for a in doc["animations"] if a["name"] == "idle"), None)
    assert idle is None  # nothing in it moves or stands otherwise than the nodes


def test_a_clip_for_part_of_the_body_names_only_its_joints(tmp_path):
    _, _, e, sk, of = built()
    clip = skeleton.clip_of(sk, [(e, of, "run", True)], 15)
    clip.only = skeleton.weighted(sk, {"root": 0.25, "arm_R": 1.0})
    assert {sk.names[i] for i in clip.only} == {"arm_R", "weapon_attach"}
    skeleton.write_clips(tmp_path / "c.glb", sk, list(range(len(sk.names))), {"cast:x": clip, "cast:y": clip})
    doc, _ = glb.read(tmp_path / "c.glb")
    assert [a["name"] for a in doc["animations"]] == ["cast:x", "cast:y"]  # two abilities, one movement
    assert {doc["nodes"][c["target"]["node"]]["name"] for c in doc["animations"][0]["channels"]} == {"arm_R", "weapon_attach"}
    assert skeleton.clips_entry("c.glb", {"cast:x": clip})["names"]["cast:x"]["layer"] is True


def test_an_items_own_joints_hang_on_the_heros():
    """A cape's bones follow the hero's spine, in the idle as in every clip, and never stay behind at the bind pose."""
    _, _, _, sk, _ = built()
    cape = [("root", None, (0, 1, 0)), ("arm_R", "root", (0, 1, 0)), ("cape_0", "arm_R", (0, 0.5, 0))]
    doc, blob = export(cape, [((0, 2.5, 0), "cape_0"), ((0.1, 2.5, 0), "cape_0"), ((0, 2.6, 0), "cape_0")], [(0, 1, 2)], {})
    item = skeleton.Export(doc, blob)
    of = skeleton.add_item(sk, item, None)
    k = sk.index()["cape_0"]
    assert sk.parents[k] == sk.index()["arm_R"] and k in of.values()
    hero = models.posed(*export(BODY, VERTS, TRIS, ANIMS), idle="idle")[1]
    seen = []
    (p, _t), = models.posed(doc, blob, pose=hero.world, bones=lambda p, t, on, js, ws: seen.append((on, js)))[0]
    pos = models.to_figure(p, 2.0)
    w = np.zeros((3, 4))
    w[:, 0] = 1
    joints = np.full((3, 4), k)
    bind = models.to_figure(np.array([(0, 2.5, 0), (0.1, 2.5, 0), (0, 2.6, 0)], float), 2.0)
    assert np.allclose(skeleton.skinned(sk, bind, joints, w), pos, atol=1e-5)  # the figure and the skeleton agree
    assert np.isclose(pos[0, 0], 1.0, atol=1e-5)  # ahead on the bent arm, not above it


def test_simplified_meshes_do_not_take_the_joint_of_a_surface_that_looks_the_other_way():
    _, _, _, sk, _ = built()
    skin = skeleton.Skin(sk)
    quad = np.array([(0, 0, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1)], float)
    tri = np.array([(0, 1, 2), (0, 2, 3)])
    one = np.array([[1.0]] * 4)
    skin.add(0, "", quad, tri, np.full((4, 1), 2), one)  # one side of a gap
    skin.add(0, "", quad + [0.02, 0, 0], tri[:, ::-1], np.full((4, 1), 3), one)  # the other, facing it
    j, _ = skin.of(0, "", quad + [0.015, 0, 0], tri, False)
    assert (j[:, 0] == 2).all()
    j, _ = skin.of(0, "", quad + [0.02, 0, 0], tri, True)
    assert (j[:, 0] == 3).all()  # a level kept as it is takes its own vertices'


def test_weights_add_up_and_the_weapon_is_a_part_of_its_own():
    w = skeleton.bytes_of_weights(np.array([[1 / 3, 1 / 3, 1 / 3, 0], [0.999, 0.001, 0, 0], [1, 0, 0, 0]]))
    assert (w.astype(int).sum(1) == 255).all() and w[2, 0] == 255
    xs, ys = np.meshgrid(np.linspace(0, 1, 60), np.linspace(0, 1, 60))
    v = np.c_[xs.ravel(), ys.ravel(), 0.1 * np.sin(6 * xs.ravel())]
    i = np.arange(3600).reshape(60, 60)
    f = np.r_[np.c_[i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel()], np.c_[i[:-1, :-1].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()]]
    made = modelpack.add_weapon(modelpack.build_lods([[(v, f)]]), [[(v[:1200] + 5, f[(f < 1200).all(1)])]])
    assert [list(lod.parts) for lod in made.lods] == [["hull", "hull.2"]] * 3
    assert all(lod.pieces == {"hull.2": "weapon"} for lod in made.lods)
    sizes = [len(lod.parts["hull.2"][1]) for lod in made.lods]
    assert sizes[0] > sizes[1] > sizes[2] >= modelpack.WEAPON_MIN * 0.8


KV3 = '''{ rootNode = { _class = "RootNode" children = [
 { _class = "WeightList" name = "upper" weights = [ { bone = "root" weight = 0.25 }, { bone = "arm_R" weight = 1.0 } ] },
 { _class = "AnimFile" name = "stand_hurt" activity_name = "ACT_DOTA_IDLE" activity_weight = 9 looping = true hidden = false
   children = [ { _class = "ActivityModifier" activity_name = "injured" } ] },
 { _class = "AnimFile" name = "stand" activity_name = "ACT_DOTA_IDLE" activity_weight = 1 looping = true hidden = false },
 { _class = "AnimFile" name = "hit_b" activity_name = "ACT_DOTA_ATTACK" activity_weight = 1 looping = false hidden = false },
 { _class = "AnimFile" name = "hit_a" activity_name = "ACT_DOTA_ATTACK" activity_weight = 5 looping = false hidden = false },
 { _class = "AnimFile" name = "roar" activity_name = "ACT_DOTA_OVERRIDE_ABILITY_1" hidden = true looping = false weight_list_name = "upper" },
 { _class = "AnimFile" name = "hole" activity_name = "ACT_DOTA_CHANNEL_ABILITY_4" hidden = false looping = true } ] } }'''


def test_clips_are_what_the_scripts_and_the_model_say():
    info = vmdl.model_info(KV3)
    assert info.idle == "stand" and info.play("ACT_DOTA_ATTACK").name == "hit_a" and info.parts["upper"]["root"] == 0.25
    entry = {"Ability1": "x_roar", "Ability2": "special_bonus_x", "Ability3": "x_passive", "Ability6": "x_hole",
             "AbilityDefinitions": {
                 "x_roar": {"AbilityCastAnimation": "ACT_DOTA_OVERRIDE_ABILITY_1", "AbilityCastPoint": "0.3 0.2"},
                 "x_passive": {"AbilityCastAnimation": "ACT_INVALID"},
                 "x_hole": {"AbilityCastAnimation": "ACT_DOTA_CAST_ABILITY_4", "AbilityTextureName": "x_dark",
                            "AbilityChannelAnimation": "ACT_DOTA_CHANNEL_ABILITY_4"}}}
    doing = heroes.abilities(entry, {})
    assert set(doing) == {"x_roar", "x_passive", "x_hole"} and doing["x_hole"]["icon"] == "x_dark"
    plan = {k: (a.name, at) for k, (a, at) in heroes.clip_plan(info, doing, 0.4).items()}
    # No run, no stun, no cast of the hole in this model: left out, nothing stands in for them.
    assert plan == {"idle": ("stand", None), "attack": ("hit_a", 0.4), "cast:x_roar": ("roar", 0.3), "channel:x_hole": ("hole", None)}


def test_icons_and_portrait(tmp_path):
    from PIL import Image

    Image.new("RGBA", (128, 128), (200, 30, 30, 255)).save(tmp_path / "src.png")
    wanted = [{"abilities": {"x_a": {"icon": "X_A"}, "x_b": {"icon": "x_a"}, "x_c": {"icon": "none"}}}]
    icons = heroes.write_icons(tmp_path / "pack", wanted, lambda names: {n: tmp_path / "src.png" for n in names if n == "x_a"})
    assert icons == {"x_a": "icons/x_a.webp", "x_b": "icons/x_a.webp"}  # one without a picture is left out
    assert Image.open(tmp_path / "pack" / icons["x_a"]).size == (heroes.ICON_SIDE, heroes.ICON_SIDE)
    modelpack.write_index(tmp_path / "pack", "g", "1", "t", {}, icons)
    modelpack.write_index(tmp_path / "pack", "g", "1", "t", {}, {"y": "icons/y.webp"})
    assert set(json.loads((tmp_path / "pack" / "model-pack.json").read_text("utf-8"))["icons"]) == {"x_a", "x_b", "y"}
    pack(tmp_path)
    portrait.draw(tmp_path / "u.glb", tmp_path / "p" / "u.webp", side=32)
    a = np.asarray(Image.open(tmp_path / "p" / "u.webp").convert("RGBA"))[..., 3]
    assert a.shape == (32, 32) and (a > 200).any() and (a < 50).any()  # a figure on a clear ground


def dying(low, turn, up=0.0):
    """How a two-metre post ends whose death lowers its root by `low` and turns it by `turn`, standing `up` above ground."""
    sk = skeleton.Skeleton()
    sk.add("root", -1, (np.array([0.0, up, 0]), np.array(STILL), np.ones(3)), np.eye(4))
    y = np.linspace(0, 2, 20)
    pos = np.c_[np.zeros(20), y + up, np.tile([0.0, 0.1], 10)]
    skin = skeleton.Skin(sk)
    skin.add(0, "", pos, np.array([[0, 1, 2]]), np.zeros((20, 1), int), np.ones((20, 1)))
    end = skeleton.Clip(1.0, {0: [np.array([[0, up, 0], [0, up - low, 0]]), np.array([STILL, turn]), None]})
    return skeleton.ending(sk, skin, end)


def test_how_a_death_ends():
    how, away = dying(0, BENT)
    assert how == "lies" and np.isclose(away, 1.0, atol=0.1)  # its middle a metre from the unit
    assert dying(0, STILL)[0] == "stands"
    assert dying(5, STILL)[0] == "sinks"
    assert dying(6, BENT, up=3)[0] == "falls"  # under the ground, for it flew three metres up
    assert dying(1, BENT, up=3)[0] == "falls"  # still in the air
    assert dying(3, BENT, up=3)[0] == "lies"


def test_a_rig_without_a_neck_bone_gets_one_between_the_shoulders():
    pts = {"shoulder_l": [0, 1.5, -0.2], "shoulder_r": [0.2, 1.5, 0.2]}
    rig._fill(pts)
    assert np.allclose(pts["neck"], [0.1, 1.5, 0])


def test_marks_a_material_adds_are_in_the_colour(tmp_path):
    from PIL import Image

    for name, colour in (("c", (10, 10, 60)), ("d", (0, 100, 0))):
        Image.new("RGB", (8, 8), colour).save(tmp_path / f"{name}.png")
    mask = np.zeros((8, 8, 3), np.uint8)
    mask[:, 4:] = 255
    Image.fromarray(mask).save(tmp_path / "m.png")
    texs = {"g_tColor": "c.vtex", "g_tDetail": "d.vtex", "g_tMasks1": "m.vtex"}
    flags = {"F_DETAIL": 2, "F_MASKS_1": 1}
    glow = s2tex.detail_glow("hero.vfx", texs, {"g_flDetailBlendFactor": 1}, {}, flags)
    images = s2tex.Images(tmp_path, 64)
    marked, plain = images.make("c.vtex", glow=glow)[1], images.make("c.vtex")[1]
    assert np.allclose(np.subtract(marked, plain) * 255, [0, 50, 0], atol=4)
    assert s2tex.detail_glow("hero.vfx", texs, {}, {}, {**flags, "F_DETAIL": 1}) is None


def test_the_colours_of_a_picture():
    flat = np.full((4, 4, 4), 255, np.uint8)
    flat[:2, :, :3] = 90
    assert portrait.spread(flat) == 0
    flat[:2, :, :3] = (200, 20, 20)
    assert portrait.spread(flat) > portrait.ONE_COLOUR


def test_a_flagged_object_is_read_whole():
    got = vmdl.parse_kv3('{ a = subclass: { b = 1 c = resource:"x" } d = [ subclass:{ e = 2 } ] f = "end" }')
    assert got == {"a": {"b": 1, "c": "x"}, "d": [{"e": 2}], "f": "end"}


def test_a_part_hidden_by_a_scale_of_nothing_can_still_be_undone():
    """The game hides a spare weapon by scaling its joint to nothing: tiny in the idle, and never a matrix without a way back."""
    anims = {"idle": (1.0, {("arm_R", "scale"): [(0, 0, 0), (0, 0, 0)]})}
    doc, blob = export(BODY, VERTS, TRIS, anims)
    e = skeleton.Export(doc, blob)
    sk, _ = skeleton.skeleton(e, e.sample("idle", 15)[1], 1.0)
    assert np.isfinite(np.linalg.inv(sk.world())).all()
    (p, _t), = models.posed(doc, blob, idle="idle")[0]
    arm = p[[k for k, (_, b) in enumerate(VERTS) if b == "arm_R"]]
    assert 0 < np.ptp(arm, axis=0).max() < 0.02


def test_how_far_a_body_has_tipped_over():
    box = np.array([(x, y, z) for x in (0, 1) for y in (0, 1.5) for z in (0, 2)], float)
    assert np.isclose(skeleton.tipped(box, box + [3, 0, 1]), 0, atol=1e-3)
    assert np.isclose(skeleton.tipped(box, box * [1, -1, -1]), 180, atol=1e-3)  # on its back, as tall as before
    round_up = box[:, [2, 1, 0]] * [1, 1, -1]
    assert np.isclose(skeleton.tipped(box, round_up), 0, atol=1e-3)  # only turned on the spot


SCRIPTS = {
    "scripts/npc/heroes/npc_dota_hero_x.txt": '"DOTAHeroes" { "npc_dota_hero_x" { "AbilityDefinitions" {'
    ' "x_a" { "AbilityBehavior" "DOTA_ABILITY_BEHAVIOR_NO_TARGET" }'
    ' "x_on" { "AbilityBehavior" "DOTA_ABILITY_BEHAVIOR_NO_TARGET | DOTA_ABILITY_BEHAVIOR_TOGGLE" } } } }',
    "scripts/npc/npc_abilities.txt": '"DOTAAbilities" { "ability_lamp_use" { } "special_bonus_x" { } }',
    "scripts/npc/items.txt": '"DOTAAbilities" { "item_blink" { "AbilityTextureName" "item_blink" } }',
}


def test_every_cast_has_a_sign(tmp_path):
    from PIL import Image

    Image.new("RGB", (8, 8), (200, 0, 0)).save(tmp_path / "src.png")
    every = heroes.every_ability(SCRIPTS)
    assert set(every) == {"x_a", "x_on", "ability_lamp_use", "item_blink"}  # hidden talents left out
    assert every["item_blink"]["icon"] == "items/blink"
    wanted = [{"abilities": {"x_a": {"icon": "x_a"}, "x_on": {"icon": "x_on"}}}]
    assert heroes.icon_kinds(wanted, every) == {"x_on": "toggle", "ability_lamp_use": "map", "item_blink": "item"}
    have = {"x_a", "items/blink"}
    icons = heroes.write_icons(tmp_path / "pack", wanted, lambda names: {n: tmp_path / "src.png" for n in names if n in have}, every)
    assert icons["ability_lamp_use"] == icons["x_on"] == heroes.SIGN  # no picture in the game: the plain sign
    assert icons["item_blink"] != heroes.SIGN and (tmp_path / "pack" / heroes.SIGN).is_file()
    assert icons["_sign"] == heroes.SIGN


def test_the_outline_light_a_hero_material_adds(tmp_path):
    from PIL import Image

    m = np.zeros((4, 4, 3), np.uint8)
    m[:2, :, 1] = 255  # half the surface lets the rim through
    Image.fromarray(m).save(tmp_path / "m2.png")
    images = s2tex.Images(tmp_path, 64)
    strength, colour = s2tex.rim_light("hero.vfx", {"g_tMasks2": "m2.vtex"}, {"g_flRimLightScale": 8},
                                       {"g_vRimLightColor": [0.7, 0.4, 1, 0]}, images)
    assert np.isclose(strength, 0.5) and colour == (0.7, 0.4, 1.0)
    assert s2tex.rim_light("hero.vfx", {}, {"g_flRimLightScale": 80}, {}, images)[0] == 1.0  # never above full
    assert s2tex.rim_light("hero.vfx", {}, {}, {}, images) is None
    assert s2tex.rim_light("csgo_complex.vfx", {}, {"g_flRimLightScale": 8}, {}, images) is None

def test_casts_the_scripts_name_no_animation_of_the_model_for():
    def a(cast="", channel="", slot=None, passive=False):
        return {"cast": cast, "channel": channel, "point": 0.0, "icon": "", "slot": slot, "passive": passive}
    has = ("ACT_DOTA_CAST_TORNADO", "ACT_DOTA_CAST_ABILITY_2", "ACT_DOTA_CAST_ABILITY_3", "ACT_DOTA_OVERRIDE_ABILITY_1",
           "ACT_DOTA_HERO_POWERCOGS_START", "ACT_DOTA_CAST_ABILITY_ROT")
    info = vmdl.ModelInfo(anims=[vmdl.Anim(x.lower(), x) for x in has])
    doing = {
        "hero_tornado": a("ACT_INVALID", slot=1),  # by its own name
        "hero_hook": a("ACT_DOTA_CAST_ABILITY_1"),  # the model has the number as an override only
        "hero_spray": a("ACT_INVALID", slot=2),  # by its place
        "hero_power_cogs": a("ACT_DOTA_CAST_ABILITY_7"),  # written together, in parts
        "hero_rot": a("ACT_DOTA_CAST_ABILITY_8"),
        "hero_third": a("ACT_INVALID", slot=3),  # its place is another's
        "hero_ult": a("ACT_DOTA_CAST_ABILITY_3", slot=4),  # as the script says
        "hero_aura": a("ACT_DOTA_CAST_ABILITY_1", passive=True),  # never cast
    }
    assert heroes.by_the_models_names(info, doing) == {
        "hero_tornado": "ACT_DOTA_CAST_TORNADO", "hero_hook": "ACT_DOTA_OVERRIDE_ABILITY_1",
        "hero_spray": "ACT_DOTA_CAST_ABILITY_2", "hero_power_cogs": "ACT_DOTA_HERO_POWERCOGS_START",
        "hero_rot": "ACT_DOTA_CAST_ABILITY_ROT"}
    plan = heroes.clip_plan(info, doing, None)
    assert plan["cast:hero_hook"][0].activity == "ACT_DOTA_OVERRIDE_ABILITY_1"
    assert "cast:hero_third" not in plan and "cast:hero_aura" not in plan
