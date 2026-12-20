"""The `rig` block (rig.py): joints from a synthetic skeleton, never from game files."""

import struct

import numpy as np

from heat3d_ext_dota import models, rig

#: A standing person in Source2Viewer's glTF frame (metres, Y up, facing +Z; the person's left is +X).
BONES = {
    "pelvis": (0, 1.0, 0), "spine1": (0, 1.1, 0), "neck1": (0, 1.5, 0), "head": (0, 1.6, 0),
    "thigh_L": (0.1, 0.95, 0), "knee_L": (0.1, 0.5, 0.02), "ankle_L": (0.1, 0.08, 0),
    "thigh_R": (-0.1, 0.95, 0), "knee_R": (-0.1, 0.5, 0.02), "ankle_R": (-0.1, 0.08, 0),
    "clavicle_L": (0.05, 1.45, 0), "bicep_L": (0.2, 1.45, 0), "elbow_L": (0.45, 1.45, 0), "wrist_L": (0.7, 1.45, 0),
    "clavicle_R": (-0.05, 1.45, 0), "bicep_R": (-0.2, 1.45, 0), "elbow_R": (-0.45, 1.45, 0),
    "wrist_R": (-0.7, 1.45, 0), "wrist_helper_L": (0.6, 1.45, 0), "thumb_0_L": (0.75, 1.45, 0.03),
}


def _doc(bones: dict, idle_wrist: tuple | None = None) -> tuple[dict, bytes]:
    """A glTF with every bone a child of `root`; with `idle_wrist`, an `idle` animation moving wrist_L there."""
    names = list(bones)
    nodes = [{"name": "root", "children": list(range(1, len(names) + 1))}]
    nodes += [{"name": n, "translation": list(map(float, bones[n]))} for n in names]
    doc: dict = {"nodes": nodes, "scenes": [{"nodes": [0]}]}
    blob = b""
    if idle_wrist is not None:
        blob = struct.pack("<f", 0.0) + struct.pack("<3f", *idle_wrist)
        doc.update({
            "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 4}, {"buffer": 0, "byteOffset": 4, "byteLength": 12}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "count": 1, "type": "SCALAR"},
                          {"bufferView": 1, "componentType": 5126, "count": 1, "type": "VEC3"}],
            "animations": [{"name": "idle", "samplers": [{"input": 0, "output": 1}],
                            "channels": [{"sampler": 0, "target": {"node": 1 + names.index("wrist_L"),
                                                                   "path": "translation"}}]}],
        })
    return doc, blob


def test_bone_names_of_several_skeletons_start_the_right_segments():
    c = lambda n: rig.classify(n) and rig.classify(n)[:2]  # noqa: E731
    assert c("thigh_L") == ("thigh", "l") and c("hip_R") == ("thigh", "r") and c("leg_upper_L") == ("thigh", "l")
    assert c("LeftUpLeg") == ("thigh", "l") and c("LeftLeg") == ("shin", "l") and c("LeftFoot") == ("foot", "l")
    assert c("LeftArm") == ("upperarm", "l") and c("LeftForeArm") == ("forearm", "l") and c("RightHand") == ("hand", "r")
    assert c("arm_upper_R") == ("upperarm", "r") and c("bicep_R") == ("upperarm", "r") and c("Bip01 L Thigh") == ("thigh", "l")
    assert c("Spine_0") == ("spine", "") and c("neck1") == ("neck", "") and c("Head_0") == ("head", "")
    assert c("pelvis") == ("pelvis", "")
    # helpers, fingers, clavicles and unsided limbs start nothing
    assert c("leftupleg") == ("thigh", "l") and c("rightforearm") == ("forearm", "r")
    for n in ("LeftArmRoll", "wrist_helper_L", "thumb_0_L", "clavicle_L", "LeftShoulder", "toeBase_R", "knee", "root"):
        assert rig.classify(n) is None, n
    assert rig.classify("LeftArmRoll", helpers_join=True)[:2] == ("upperarm", "l")


def test_limbs_drawn_as_numbered_chains():
    names = ["Root0_JNT", "Spine0_JNT", "Neck0_JNT", "Head0_JNT"]
    names += [f"{s}Arm{k}_JNT" for s in ("Left", "Right") for k in range(4)] + ["LeftIndFng1_JNT"]
    names += [f"{s}Leg{k}_JNT" for s in ("Lf", "Rt") for k in range(4)]
    m = rig.match_bones(names)
    # an arm of four begins with its collar bone; a leg with the hip
    assert m["shoulder_l"] == "LeftArm1_JNT" and m["elbow_r"] == "RightArm2_JNT" and m["wrist_l"] == "LeftArm3_JNT"
    assert m["hip_l"] == "LfLeg0_JNT" and m["knee_r"] == "RtLeg1_JNT" and m["ankle_l"] == "LfLeg2_JNT"
    assert m["head"] == "Head0_JNT" and m["spine"] == "Spine0_JNT" and m["neck"] == "Neck0_JNT"
    # Arma 3's names are no chains: the arm is the upper arm
    assert rig.match_bones(["leftarm", "leftforearm", "lefthand"])["shoulder_l"] == "leftarm"


def test_rig_from_a_posed_skeleton_is_in_the_figure_frame_and_names_the_idle():
    doc, blob = _doc(BONES, idle_wrist=(0.3, 1.1, 0.1))
    _meshes, r = models.posed(doc, blob)
    assert r.pose == "idle"
    e = models.rig_entry(r, 2.0)
    assert e is not None and e["format"] == 1 and e["pose"] == "idle" and e["armed"] is False
    p = e["points"]
    # figure frame: x = glTF z, y = glTF y, z = -glTF x (the left on -z), times the model's scale
    assert p["hip_l"] == [0.0, 1.9, -0.2] and p["hip_r"] == [0.0, 1.9, 0.2]
    assert p["knee_l"] == [0.04, 1.0, -0.2]
    assert p["wrist_l"] == [0.2, 2.2, -0.6]  # the idle's first frame, not the bind pose
    assert p["shoulder_l"] == [0.0, 2.9, -0.4] and p["head"] == [0.0, 3.2, 0.0]
    assert e["bones"]["shoulder_l"] == "bicep_L" and e["bones"]["spine"] == "spine1"
    assert set(e["points"]) == set(rig.JOINTS)


def test_a_bind_pose_is_named_by_its_arms_and_the_pelvis_is_filled_between_the_hips():
    bones = {k: v for k, v in BONES.items() if k != "pelvis"}
    _m, r = models.posed(*_doc(bones))
    e = models.rig_entry(r, 1.0)
    assert e["pose"] == "tpose"
    assert e["points"]["pelvis"] == [0.0, 0.95, 0.0]
    low = dict(bones, elbow_L=(0.3, 1.2, 0), wrist_L=(0.4, 0.95, 0), elbow_R=(-0.3, 1.2, 0), wrist_R=(-0.4, 0.95, 0))
    assert models.rig_entry(models.posed(*_doc(low))[1], 1.0)["pose"] == "apose"


def test_no_rig_for_a_skeleton_that_is_not_a_persons():
    beast = {"pelvis": (0, 1, 0), "spine1": (0, 1, 0.5), "head": (0, 1.2, 1.2), "front_leg_L": (0.2, 0.9, 0.6),
             "back_leg_L": (0.2, 0.9, -0.5), "tail1": (0, 1, -0.8)}
    assert models.rig_entry(models.posed(*_doc(beast))[1], 1.0) is None
    # sides swapped (the left bones on the right): no rig rather than a mirrored one
    swapped = {(k[:-1] + ("R" if k.endswith("L") else "L") if k[-2:] in ("_L", "_R") else k): v for k, v in BONES.items()}
    assert models.rig_entry(models.posed(*_doc(swapped))[1], 1.0) is None
    # a crouch (knees above the hips) is still a person; feet above the hips are not
    crouch = dict(BONES, knee_L=(0.1, 1.05, 0.4), knee_R=(-0.1, 1.05, 0.4), ankle_L=(0.1, 0.08, 0.1),
                  ankle_R=(-0.1, 0.08, 0.1))
    assert models.rig_entry(models.posed(*_doc(crouch))[1], 1.0) is not None
    upside = dict(BONES, ankle_L=(0.1, 1.2, 0), ankle_R=(-0.1, 1.2, 0))
    assert models.rig_entry(models.posed(*_doc(upside))[1], 1.0) is None


def test_joints_from_skinning_where_bones_have_no_position():
    # Two stacked boxes of vertices (thigh and shin), the middle ring skinned to both: the knee is that ring.
    names = ["pelvis", "LeftUpLeg", "LeftUpLegRoll", "LeftLeg"]
    parents = [-1, 0, 1, 1]
    ring = lambda y: np.array([[0.05, y, -0.15], [-0.05, y, -0.15], [0.05, y, -0.05], [-0.05, y, -0.05]])  # noqa: E731
    pos = np.concatenate([ring(0.9), ring(0.5), ring(0.1)])
    bones = np.array([[0, 1]] * 4 + [[2, 3]] * 4 + [[3, -1]] * 4)
    weights = np.array([[0.5, 0.5]] * 4 + [[0.5, 0.5]] * 4 + [[1.0, 0.0]] * 4)
    pts, used = rig.points_from_skin(pos, bones, weights, names, parents)
    assert np.allclose(pts["knee_l"], [0, 0.5, -0.1]) and used["knee_l"] == "LeftLeg"
    assert np.allclose(pts["hip_l"], [0, 0.9, -0.1])


def test_joint_of_rigid_pieces_is_where_they_touch():
    # no vertex skinned to both: the shin's vertices within 3 cm of the thigh's
    names, parents = ["pelvis", "LeftUpLeg", "LeftLeg"], [-1, 0, 1]
    pos = np.array([[0, 0.9, -0.1], [0, 0.52, -0.1], [0, 0.5, -0.1], [0, 0.1, -0.1]], float)
    bones = np.array([[1], [1], [2], [2]])
    pts, _used = rig.points_from_skin(pos, bones, np.ones((4, 1)), names, parents)
    assert np.allclose(pts["knee_l"], [0, 0.5, -0.1])
