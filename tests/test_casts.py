"""Orders and casts of a made-up hero, Bramblewick, whose abilities are ember_ring, lamp_oil and gear_gust."""

from heat3d_ext_dota import casts
from heat3d_ext_dota import dota_replay as d


def order(t, kind, number, x=None, y=None, text="", slot=0):
    return d.Event(int(t * 30), t, "order", slot, x, y, other=kind, value=number, text=text)


def cast(t, ability, hit="", slot=0):
    return d.Event(int(t * 30), t, "ability", slot, other=hit, value=2, text=ability)


def taught():
    """Two quick casts teach that number 71 is the ember ring."""
    return [order(1, "cast_position", 71, 50, 5), cast(1.1, "ember_ring"), order(5, "cast_position", 71, 60, 6), cast(5.1, "ember_ring")]


def test_point_and_time_come_from_the_order():
    c = cast(11, "ember_ring")
    n = casts.pair([*taught(), order(9, "cast_position", 71, 90, 9), order(10, "cast_no_target", 72), c])
    assert c.aim == {"toX": 90, "toY": 9, "toFrom": "paired", "orderTime": 9}
    assert n == {"casts": 3, "paired": 3, "points": 3}


def test_a_target_says_where_it_is_from():
    hit, aimed = cast(20.1, "gear_gust", "hero_oskarine"), cast(30.1, "gear_gust")
    casts.pair([order(20, "cast_target", 73, text="Heron"), hit, order(30, "cast_target", 73, text="Heron"), aimed])
    assert (hit.aim["target"], hit.aim["targetFrom"]) == ("hero_oskarine", "recorded")
    assert (aimed.aim["target"], aimed.aim["targetFrom"]) == ("Heron", "paired")
    assert "toX" not in hit.aim


def test_nothing_is_guessed():
    unknown, late, other = cast(20.1, "lamp_oil"), cast(40, "ember_ring"), cast(50.1, "ember_ring", slot=1)
    casts.pair([*taught(), order(20, "cast_position", 88, 1, 1), unknown, order(30, "cast_position", 71, 2, 2), late,
                order(50, "cast_position", 71, 3, 3), other])
    assert [unknown.aim, late.aim, other.aim] == [{}, {}, {}]


def test_an_order_without_a_point_gives_none_in_the_table():
    events = [*taught(), order(9, "cast_position", 71), cast(9.1, "ember_ring")]
    samples = [d.Sample(t * 30, float(t), 0, 700.0, 800.0, 128.0) for t in range(12)]
    r = d.Replay(1, [{"slot": 0, "name": "P", "heroName": "Bramblewick", "team": "Radiant"}], samples, events)
    rows = [x for x in d.table(r).to_pylist() if x["event"] == "ability"]
    assert [(x["toX"], x["toY"], x["toZ"], x["toFrom"]) for x in rows] == [(50, 5, 128, "paired"), (60, 6, 128, "paired"), (None, None, None, "")]
    assert [x["orderTime"] for x in rows] == [1, 5, 9]
    # Written twice (table, then summary): the same.
    d.summary(r)
    assert [e.aim.get("toX") for e in events if e.event == "ability"] == [50, 60, None]
