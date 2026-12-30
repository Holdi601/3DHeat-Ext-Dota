"""
Where an ability was aimed: its order's point and target, put into the `ability` row.

The combat log says that an ability went off, whose, at what level and often the unit it hit. The point on the ground
is only in the player's order, which names the ability by a number of its own: the ability's object in that match.
Which ability a number is, the replay's own object says (`orderAbility`); where it was not found, it is learned from
the casts that follow the orders at once. The order is recorded; that it
belongs to this very cast is worked out here, so what comes from it is marked "paired", and what the combat log says
itself "recorded". A cast without a fitting order gets nothing.
"""

from __future__ import annotations

import bisect
from collections import Counter, defaultdict
from typing import Any

#: An order this long before a cast can still be its own (the hero walks into range first), seconds.
ORDER_S = 3.0
#: Orders this close before a cast teach which ability a number is, seconds.
LEARN_S = 0.5
#: Entries of one server step may be a little out of order, seconds.
SLACK_S = 0.05
#: A number is taken for an ability from so many votes, and this share of them, on.
VOTES, SHARE = 2, 0.8

RECORDED, PAIRED = "recorded", "paired"


def pair(events: list[Any]) -> dict[str, int]:
    """
    Fills `aim` of every `ability` event (`toX`, `toY`, `toFrom`, `target`, `targetFrom`, `orderTime`); returns how
    many casts there are, how many found their order, and how many of those a point. Before the events without a
    position are placed (`dota_replay.place`): an order without a point must not look as if it had one.
    """
    orders: dict[int, list[Any]] = defaultdict(list)
    casts: dict[int, list[Any]] = defaultdict(list)
    for e in events:
        if e.event == "order" and e.other.startswith("cast_") and e.value is not None:
            orders[e.slot].append(e)
        elif e.event == "ability":
            casts[e.slot].append(e)
    count = {"casts": 0, "paired": 0, "points": 0}
    for slot, mine in casts.items():
        own = sorted(orders[slot], key=lambda e: e.time)
        times = [o.time for o in own]
        votes: dict[float, Counter] = defaultdict(Counter)
        for c in mine:
            i = bisect.bisect_right(times, c.time + SLACK_S) - 1
            if i >= 0 and c.time - times[i] <= LEARN_S:
                votes[own[i].value][c.text] += 1
        named = {}
        for number, v in votes.items():
            ability, most = v.most_common(1)[0]
            if most >= VOTES and most / sum(v.values()) >= SHARE:
                named[number] = ability
        for c in mine:
            count["casts"] += 1
            c.aim = {"target": c.other, "targetFrom": RECORDED} if c.other else {}
            i = bisect.bisect_right(times, c.time + SLACK_S) - 1
            while i >= 0 and c.time - times[i] <= ORDER_S and (own[i].aim.get("orderAbility") or named.get(own[i].value)) != c.text:
                i -= 1
            if i < 0 or c.time - times[i] > ORDER_S:
                continue
            o = own[i]
            count["paired"] += 1
            c.aim["orderTime"] = min(o.time, c.time)
            if o.other == "cast_position" and o.x is not None and o.y is not None:
                c.aim.update(toX=o.x, toY=o.y, toFrom=PAIRED)
                count["points"] += 1
            if not c.other and o.other == "cast_target" and o.text:
                c.aim.update(target=o.text, targetFrom=PAIRED)
    return count
