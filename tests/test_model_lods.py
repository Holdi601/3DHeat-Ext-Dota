"""The model pack's levels of detail: the model's own levels whole, read from synthetic decompiled files."""

import json
import struct

import numpy as np

from heat3d_ext_dota import dmx, glb, modelpack, models, vmdl


def grid(n: int, z: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """An n x n vertex grid (2 (n-1)^2 triangles), a wave in it so simplification has something to keep."""
    xs, ys = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, n))
    v = np.c_[xs.ravel(), ys.ravel(), z + 0.1 * np.sin(6 * xs.ravel()) * np.cos(4 * ys.ravel())]
    i = np.arange(n * n).reshape(n, n)
    a, b, c, d = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel()
    return v, np.r_[np.c_[a, b, d], np.c_[a, d, c]]


def test_lod_chain_takes_the_models_own_levels():
    assert modelpack.lod_chain([5000, 2000, 900, 300]) == [0, 1, 2]
    assert modelpack.lod_chain([5000, 2000, 500, 400]) == [0, 1, 2]  # none with 600: the next one
    assert modelpack.lod_chain([5000, 2000, 300, 900]) == [0, 1, 3]  # the first with at least 600
    assert modelpack.lod_chain([2000, 3000]) == [0]  # a "coarser" level with more triangles is not one
    assert modelpack.lod_chain([5000]) == [0]


def test_build_lods_keeps_the_finest_whole_and_simplifies_only_what_is_missing():
    fine, coarse = grid(60), grid(30)
    built = modelpack.build_lods([[fine], [coarse]])
    t0, t1, t2 = (lod.tris for lod in built.lods)
    assert t0 == len(fine[1]) and not built.lods[0].simplified  # whole
    assert t1 == len(coarse[1]) and built.lods[1].source == 1 and not built.lods[1].simplified
    assert built.lods[2].simplified and modelpack.FAR_MIN <= t2 <= len(coarse[1]) // 3 + 50
    one = modelpack.build_lods([[fine]])  # no coarser level of its own: both simplified, each to a third
    assert one.lods[0].tris == len(fine[1]) and one.lods[1].simplified and one.lods[2].simplified
    assert one.lods[1].tris <= len(fine[1]) // 3 and one.lods[2].tris < one.lods[1].tris
    assert one.lods[2].tris >= modelpack.FAR_MIN  # the far level's floor
    small = modelpack.build_lods([[grid(10)]])  # under the floor already: kept as it is
    assert [lod.tris for lod in small.lods] == [len(grid(10)[1])] * 3


def test_split_keeps_every_triangle_under_the_vertex_cap(tmp_path):
    v, f = grid(40)  # 1600 vertices
    parts = modelpack.split(v, f, cap=500)
    assert list(parts)[:3] == ["hull", "hull.2", "hull.3"]
    assert all(len(pv) <= 500 for pv, _ in parts.values())
    assert sum(len(pf) for _, pf in parts.values()) == len(f)
    got = sorted(map(tuple, np.round(np.concatenate([pv[pf].reshape(-1, 3) for pv, pf in parts.values()]).astype(float), 4)))
    assert got == sorted(map(tuple, np.round(v[f].reshape(-1, 3).astype(np.float32).astype(float), 4)))  # the same triangles, nothing moved
    assert list(modelpack.split(v, f)) == ["hull"]
    big = modelpack.Built([modelpack.Lod(parts, len(f))] * 3)
    modelpack.write_unit_glb(tmp_path / "u.glb", big, {"unit": "u"}, {"source": "t"})
    doc, _ = glb.read(tmp_path / "u.glb")
    lod0 = doc["nodes"][doc["nodes"][0]["children"][0]]
    assert [doc["nodes"][c]["name"] for c in lod0["children"]] == list(parts)
    entry = modelpack.unit_entry("u", big, kind="hero", domain="person")
    assert entry["parts"] == list(parts)


VMDL = '''<!-- kv3 encoding:text:version{e21c7f3c-8a33-41c5-9977-a76d3a32aa0d} format:modeldoc28:version{x} -->
{
	rootNode = { _class = "RootNode" children = [
		{ _class = "RenderMeshList" children = [
			{ _class = "RenderMeshFile" name = "body" filename = "models/x/x_body.dmx" },
			{ _class = "RenderMeshFile" name = "body_lod1" filename = "models/x/x_body_lod1.dmx" },
			{ _class = "RenderMeshFile" name = "cape" filename = "models/x/x_cape.dmx" },
			{ _class = "RenderMeshFile" name = "cape_b" filename = "models/x/x_cape_b.dmx" },
		] },
		{ _class = "BodyGroupList" children = [
			{ _class = "BodyGroup" name = "cape" children = [
				{ _class = "BodyGroupChoice" name = "0" meshes = [ "cape" ] },
				{ _class = "BodyGroupChoice" name = "1" meshes = [ "cape_b" ] },
			] },
		] },
		{ _class = "LODGroupList" children = [
			{ _class = "LODGroup" switch_threshold = 1.0 mesh_references = [ { mesh_name = "body_lod1" } ] },
			{ _class = "LODGroup" switch_threshold = 0.0 mesh_references = [ { mesh_name = "body" } ] },
			{ _class = "LODGroupAll" mesh_references = [ { mesh_name = "cape" }, { mesh_name = "cape_b" } ] },
		] },
		{ _class = "AttachmentList" children = [
			{ _class = "Attachment" name = "attach_hand" parent_bone = "hand" relative_origin = [ 1.0, 2.0, 3.0 ]
			  relative_angles = [ 0.0, 90.0, 0.0 ] },
		] },
		{ _class = "AnimationList" children = [
			{ _class = "AnimFile" name = "x_run" activity_name = "ACT_DOTA_RUN" },
			{ _class = "AnimFile" name = "x_idle_alt" activity_name = "ACT_DOTA_IDLE" activity_weight = 5 },
			{ _class = "AnimFile" name = "x_idle_anim" activity_name = "ACT_DOTA_IDLE" activity_weight = 1
			  children = [ { _class = "AnimEvent" event_class = "AE_CL_PLAYSOUND" } ] },
			{ _class = "AnimFile" name = "x_idle_haste" activity_name = "ACT_DOTA_IDLE"
			  activity_modifiers = [ "haste" ] },
		] },
	] }
}'''


def test_vmdl_levels_body_groups_idle_and_attachments():
    info = vmdl.model_info(VMDL)
    assert info.lods == [["body", "cape"], ["body_lod1", "cape"]]  # by distance; the second choice is not shown
    assert info.hidden == {"cape_b"}
    assert info.idle == "x_idle_anim"
    assert info.attachments["attach_hand"] == ("hand", [1.0, 2.0, 3.0], [0.0, 90.0, 0.0])
    assert vmdl.model_info('{ rootNode = { _class = "RootNode" children = [ { _class = "RenderMeshFile" '
                           'name = "a" filename = "a.dmx" } ] } }').lods == [["a"]]


def _dmx(positions, faces, joints, idx, wts) -> bytes:
    """A minimal binary-9 DMX: a model with a joint list and one mesh, as Source2Viewer writes them."""
    strings: list[str] = []

    def s(x: str) -> int:
        if x not in strings:
            strings.append(x)
        return strings.index(x)

    els = [("DmElement", "root"), ("DmeModel", "m")] + [("DmeJoint", j) for j in joints] + [
        ("DmeDag", "m"), ("DmeMesh", "m"), ("DmeVertexData", "bind"), ("DmeFaceSet", "0")]
    k = len(joints)
    dag, mesh, vd, fs = 2 + k, 3 + k, 4 + k, 5 + k
    n = len(positions)

    def arr(kind: int, a) -> bytes:
        a = np.ascontiguousarray(a)
        return bytes([kind]) + struct.pack("<i", len(a)) + a.tobytes()

    attrs = [
        [(s("skeleton"), bytes([1]) + struct.pack("<i", 1))],
        [(s("jointList"), bytes([33]) + struct.pack(f"<i{k}i", k, *range(2, 2 + k))),
         (s("children"), bytes([33]) + struct.pack("<ii", 1, dag))],
        *[[] for _ in joints],
        [(s("shape"), bytes([1]) + struct.pack("<i", mesh))],
        [(s("currentState"), bytes([1]) + struct.pack("<i", vd)), (s("faceSets"), bytes([33]) + struct.pack("<ii", 1, fs)),
         (s("visible"), bytes([4, 1]))],
        [(s("jointCount"), bytes([2]) + struct.pack("<i", 1)),
         (s("vertexFormat"), bytes([37]) + struct.pack("<i", 1) + b"position$0\0"),
         (s("position$0"), arr(42, np.asarray(positions, np.float32))),
         (s("position$0Indices"), arr(34, np.arange(n, dtype=np.int32))),
         (s("blendindices$0"), arr(34, np.asarray(idx, np.int32))),
         (s("blendweights$0"), arr(35, np.asarray(wts, np.float32)))],
        [(s("faces"), arr(34, np.asarray(faces, np.int32))), (s("material"), bytes([5]) + struct.pack("<i", s("mat.vmat")))],
    ]
    for t, nm in els:
        s(t), s(nm)
    out = b"<!-- dmx encoding binary 9 format model 22 -->\n\0" + struct.pack("<i", 0) + struct.pack("<i", len(strings))
    out += b"".join(x.encode() + b"\0" for x in strings) + struct.pack("<i", len(els))
    out += b"".join(struct.pack("<ii", s(t), s(nm)) + bytes(16) for t, nm in els)
    for a in attrs:
        out += struct.pack("<i", len(a)) + b"".join(struct.pack("<i", key) + val for key, val in a)
    return out


def test_dmx_mesh_is_read_and_posed_like_the_gltf_export(tmp_path):
    # A quad (one polygon, fanned) and a triangle; vertex 4 weighted to the second joint.
    pos = [[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0], [0, 0, 10]]
    faces = [0, 1, 2, 3, -1, 0, 1, 4, -1]
    (tmp_path / "m.dmx").write_bytes(_dmx(pos, faces, ["root", "arm"], [0, 0, 0, 0, 1], [1, 1, 1, 1, 1]))
    mesh = dmx.read_mesh(tmp_path / "m.dmx")
    assert mesh.joints == ["root", "arm"]
    assert mesh.triangles.tolist() == [[0, 1, 2], [0, 2, 3], [0, 1, 4]]
    # The arm raised 1 m from its bind pose: only its vertex follows; Source inches -> glTF metres (y, z, x).
    up = np.eye(4)
    up[1, 3] = 1.0
    rig = models.Rig({"root": np.eye(4), "arm": up}, {"root": np.eye(4), "arm": np.eye(4)})
    p = models.skinned(mesh, rig)
    assert np.allclose(p[1], [0, 0, 0.254]) and np.allclose(p[3], [0.254, 0, 0])
    assert np.allclose(p[4], [0, 0.254 + 1.0, 0])
