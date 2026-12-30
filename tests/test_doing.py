"""What a hero does (`doing`): made-up heroes, abilities and effects."""

from __future__ import annotations

from collections import namedtuple
from types import SimpleNamespace as NS

from heat3d_ext_dota import areas, doing

Row = namedtuple("Row", "tick event slot x y z other value text aim")
Used = namedtuple("Used", "tick slot text")
LANTERN, HERON = 7, 9


def made(tick, event, slot, x=None, y=None, z=None, other="", value=None, text="", aim=None):
    return Row(tick, event, slot, x, y, z, other, value, text, aim or {})


class Entity:
    def __init__(self, index, name, **fields):
        self.index, self.name, self.fields = index, name, fields

    def get(self, k):
        return self.fields.get(k)

    def get_index(self):
        return self.index

    def get_class_name(self):
        return "CDOTA_Unit_Hero_Lantern"


class Parser:
    tick = 0

    def __init__(self):
        self.entities = {LANTERN: Entity(LANTERN, "hero_lantern", **{"m_vecAbilities.0000": (3 << 14) | 40, "m_hItems.0000": 41})}
        self.entity_manager = NS(find=self.entities.get)


def watch():
    p = Parser()
    w = doing.Watch(p, lambda: {LANTERN: 0, HERON: 5}, lambda e: e.name, lambda e: (0.0, 0.0, 0.0), NS(names={}, by_id={}))
    return p, w


def rows(w, used=(), names=None):
    out, count = w.rows(made, used, names or {}, {LANTERN: 0, HERON: 5}, lambda v: f"model{v}", lambda s, t: (0.0, 0.0, 8.0), 30)
    return sorted(out, key=lambda r: r.tick), count


def test_states_begin_and_end_with_the_games_own_flags():
    p, w = watch()
    e = p.entities[LANTERN]
    for tick, bits in ((10, 0), (20, 1 << 5), (30, 1 << 5 | 1 << 3), (40, 1 << 3), (50, 0)):
        p.tick, e.fields[doing.STATE_FIELD] = tick, bits
        w._hero(e, 0)
    got, _ = rows(w)
    assert [(r.tick, r.event, r.text) for r in got] == [
        (20, "status", "stunned"), (30, "status", "silenced"), (40, "status_end", "stunned"), (50, "status_end", "silenced")]


def test_a_cast_belongs_to_the_hero_who_has_the_ability():
    p, w = watch()
    a = Entity(40, "ember_ring")
    for tick, on in ((100, True), (109, False), (200, True), (204, False)):
        p.tick, a.fields[doing.PHASE_FIELD] = tick, on
        w._ability(a, 0)
    w.anims.append((100, LANTERN, 1, 0.3))
    got, _ = rows(w, [Used(109, 0, "ember_ring")])
    assert [(r.tick, r.event, r.slot, r.value) for r in got] == [(100, "cast_start", 0, 0.3), (200, "cast_start", 0, None), (204, "cast_stop", 0, None)]


def test_heroes_are_known_after_they_are_gone():
    p, w = watch()
    assert w.heroes() and w.seen == {LANTERN: 0, HERON: 5} and w.names == {LANTERN: "hero_lantern"}


def test_a_channel_says_how_long_it_was_held():
    p, w = watch()
    a = Entity(41, "item_wick")
    for tick, since in ((30, 1.0), (120, 0.0)):
        p.tick, a.fields[doing.CHANNEL_FIELD] = tick, since
        w._ability(a, 0)
    got, _ = rows(w)
    assert [(r.tick, r.event, r.text, r.value) for r in got] == [(120, "channel_end", "item_wick", 3.0)]


def test_a_swing_and_one_broken_off():
    _, w = watch()
    w.anims += [(10, LANTERN, 0, 0.4), (60, LANTERN, 0, 0.4)]
    w.anim_ends[LANTERN] += [25, 64]
    got, _ = rows(w)
    assert [(r.tick, r.event) for r in got] == [(10, "attack"), (60, "attack"), (64, "attack_stop")]


def test_a_straight_projectile_flies_to_its_recorded_end():
    _, w = watch()
    w.linear[3] = {"tick": 30, "slot": 0, "at": (0, 0, 0), "v": (300, 0), "distance": 600, "resource": 1, "number": 3}
    got, _ = rows(w, [Used(29, 0, "lantern_gust")], {1: "particles/lantern_gust_projectile.vpcf"})
    assert [(r.tick, r.event, r.x, r.text) for r in got] == [(30, "ability_object", 0, "lantern_gust"), (90, "ability_object_end", 600, "lantern_gust")]
    assert got[0].aim["toFrom"] == "recorded"


def test_an_effect_that_fits_no_ability_used_then_is_left_out():
    _, w = watch()
    w.kept = [{"tick": 100, "resource": 1, "of": LANTERN, "number": 5, "at": (1, 2, 3), "end": 130},
              {"tick": 900, "resource": 1, "of": LANTERN, "number": 6, "at": (1, 2, 3)},
              {"tick": 100, "resource": 2, "of": LANTERN, "number": 7, "at": (1, 2, 3)}]
    got, count = rows(w, [Used(98, 0, "lantern_ember_ring")], {1: "particles/ember_ring_ground.vpcf", 2: "particles/dust.vpcf"})
    assert [(r.tick, r.event, r.other) for r in got] == [(100, "ability_object", "effect"), (130, "ability_object_end", "effect")]
    assert count["unnamed"] == 2


def test_another_model_is_another_form():
    p, w = watch()
    e = p.entities[LANTERN]
    for tick, model in ((1, 5), (50, 6), (90, 5)):
        p.tick, e.fields[doing.STATE_FIELD], e.fields[doing.MODEL_FIELD] = tick, 0, model
        w._hero(e, 0)
    got, _ = rows(w)
    assert [(r.tick, r.event, r.text) for r in got] == [(50, "transform", "model6"), (90, "transform_end", "model6")]


def test_a_name_two_abilities_share_is_no_name():
    assert doing.fits("particles/lantern_gust_cast.vpcf", ["lantern_gust", "heron_dive"]) == "lantern_gust"
    assert doing.fits("particles/shared_gust.vpcf", ["lantern_gust", "heron_gust"]) == ""


def one(v):
    v = v.get("value") if isinstance(v, dict) else v
    n = [float(x) for x in str(v).split()] if v not in (None, "") else []
    return None if not n else n[0] if len(set(n)) == 1 else n


def test_areas_come_only_from_values_that_say_what_they_are():
    aoe = {"value": "250", "affected_by_aoe_increase": "1"}
    circle, more = areas.area({"radius": aoe, "vision_radius": "900", "projectile_speed": "1200"}, ["point"], one)
    assert circle["shape"] == "circle" and circle["at"] == "point" and circle["radius"] == 250 and more == {"speed": 1200}
    assert areas.area({"radius": aoe}, ["no_target"], one)[0]["at"] == "self"
    assert areas.area({"spread_radius": "100", "blast_radius": "300"}, ["point"], one)[0] is None
    line, _ = areas.area({"start_radius": "100", "end_radius": "200", "range": "800 900"}, ["point"], one)
    assert (line["shape"], line["width"], line["widthEnd"], line["length"]) == ("line", 200, 400, [800, 900])
    assert line["keys"] == {"width": "start_radius", "length": "range", "widthEnd": "end_radius"}
    assert areas.area({"width": "100", "length": "900"}, ["point", "vector_targeting"], one)[0] is None
