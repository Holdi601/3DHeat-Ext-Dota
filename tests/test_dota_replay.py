"""Dota 2 replays: the hero sampler, the table and summary, and what is kept beside them - on made-up data."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pyarrow.parquet as pq
import pytest

from heat3d_ext_dota import dota_replay as d

# Made-up players' Steam ids, worked out from the id space's base so no real-looking number is written down.
ANN, BOB = str(d.STEAM64 + 1), str(d.STEAM64 + 2)

DEMO = d.DEMO_MAGIC + b"\x00" * 64


# ------------------------------------------------------------------ the sampler


class _Entity:
    def __init__(self, index, cls, **fields):
        self.index, self.cls, self.fields = index, cls, fields

    def get(self, name):
        return self.fields.get(name)

    def get_class_name(self):
        return self.cls

    def get_index(self):
        return self.index


def _body(x, y, z=128.0):
    """Fields placing an entity at world (x, y, z), as cell and offset."""
    out = {}
    for axis, v in (("X", x), ("Y", y), ("Z", z)):
        cell, off = divmod(v + d.CELL_ORIGIN, d.CELL_SIZE)
        out[f"CBodyComponent.m_cell{axis}"] = int(cell)
        out[f"CBodyComponent.m_vec{axis}"] = off
    return out


class _Parser:
    def __init__(self):
        self.tick = 0
        self.entities = {}
        self.string_tables = SimpleNamespace(get_by_name=lambda name: SimpleNamespace(items={7: ("dota_goodguys_tower1_top", b"")}))
        self.entity_manager = SimpleNamespace(find_by_handle=lambda h: self.entities.get(h))
        self.entity_hooks, self.tick_hooks = [], []

    def _on_entity_filtered(self, cb, class_names=(), class_prefixes=()):
        self.entity_hooks.append((cb, set(class_names)))

    def on_tick_start(self, cb):
        self.tick_hooks.append(cb)

    def push(self, e, op=0x02):
        for cb, names in self.entity_hooks:
            if e.get_class_name() in names:
                cb(e, op)

    def run(self, ticks):
        for t in ticks:
            self.tick = t
            for cb in self.tick_hooks:
                cb(t)


def test_sampler_follows_each_players_own_hero_and_skips_the_dead():
    p = _Parser()
    s = d._Sampler(p, step=4)
    hero = _Entity(300, "CDOTA_Unit_Hero_Axe", m_lifeState=0, m_iHealth=600, m_iMaxHealth=700, m_iCurrentLevel=3,
                   **_body(-6700.5, -6650.25, 384.0))
    illusion = _Entity(301, "CDOTA_Unit_Hero_Axe", m_lifeState=0, **_body(0, 0))
    p.entities = {1001: hero, 1002: illusion}
    p.push(_Entity(2, "CDOTAPlayerController", m_nPlayerID=3, m_hAssignedHero=1001))
    p.push(_Entity(3, "CDOTAPlayerController", m_nPlayerID=13, m_hAssignedHero=0xFFFFFF))  # a spectator
    p.push(_Entity(700, "CDOTA_BaseNPC_Tower", **{"m_pEntity.m_nameStringTableIndex": 7, **_body(-6100, 1800, 256)}))
    p.run(range(0, 9))
    assert [(r[0], r[1]) for r in s.raw] == [(0, 3), (4, 3), (8, 3)]
    tick, slot, x, y, z, hp, mhp, lvl = s.raw[0]
    assert (x, y, z, hp, mhp, lvl) == pytest.approx((-6700.5, -6650.25, 384.0, 600, 700, 3))
    assert s.structures == {"goodguys_tower1_top": pytest.approx((-6100, 1800, 256))}
    # What a unit is comes as its place on the game's unit list; the model and name are kept to place it by.
    creep = _Entity(800, "CDOTA_BaseNPC_Creep_Lane", m_iUnitNameIndex=147, **{"CBodyComponent.m_hModel": 99})
    assert s._unit_index(creep, "npc_dota_creep_lane") == 147
    assert s._unit_index(_Entity(801, "CDOTA_BaseNPC_Creep_Lane"), "npc_dota_creep_lane") == -1
    assert s.unit_models == {147: {99: 1}} and s.unit_entity_names == {147: {"npc_dota_creep_lane": 1}}
    hero.fields["m_lifeState"] = 2
    p.run([12])
    assert len(s.raw) == 3


def test_tracks_drop_the_paused_clock_and_end_with_the_game():
    raw = [(t, 0, float(t), 0.0, 0.0, None, None, None) for t in range(0, 40, 4)]
    clock = {0: -1.0, 4: -0.8, 8: -0.8, 12: -0.8, 16: -0.6}  # paused from tick 4 to 12
    samples = d.tracks(raw, lambda t: clock.get(t, t / 30), end=24)
    assert [s.tick for s in samples] == [0, 4, 16, 20, 24]


# ------------------------------------------------------------------ the table and the summary


def _replay():
    players = [
        {"slot": 0, "name": "Ann", "steamid": ANN, "hero": "npc_dota_hero_axe", "heroName": "Axe",
         "team": "Radiant", "kills": 1, "deaths": 0},
        {"slot": 5, "name": "Bob", "steamid": BOB, "hero": "npc_dota_hero_lina", "heroName": "Lina",
         "team": "Dire", "kills": 0, "deaths": 1},
    ]
    samples = []
    for i in range(10):
        t = -1.0 + i * 0.5
        samples.append(d.Sample(i * 15, t, 0, 100.0 + i, 200.0, 128.0, 600, 700, 2))
        if i < 6 or i > 7:  # Bob is dead between ticks 90 and 105
            samples.append(d.Sample(i * 15, t, 5, -100.0 - i, 50.0, 256.0, 500, 520, 2))
    events = [
        d.Event(80, 1.66, "death", 5, other="hero_axe"),
        d.Event(80, 1.66, "kill", 0, other="hero_lina"),
        d.Event(50, 0.66, "observer_ward", 5, 1000.0, 1200.0, other="observer"),
        d.Event(120, 3.0, "tower_kill", 0, -6100.0, 1800.0, 256.0, other="goodguys_tower1_top"),
        d.Event(121, 3.0, "tower_kill", -1, other="badguys_tower1_mid"),  # a creep's, the tower not seen
    ]
    return d.Replay(match_id=42, players=players, samples=samples, events=events,
                    info={"winner": "Radiant", "score": {"Radiant": 1, "Dire": 0}, "duration": 5}, hz=2.0)


def test_table_places_events_and_counts_lives(tmp_path):
    data, doc = d.write(_replay(), tmp_path)
    t = pq.read_table(data)
    hints = json.loads(t.schema.metadata[b"heat3d"])
    assert hints["kind"] == "dota2-replay" and hints["axes"]["up"] == "z" and hints["axes"]["flipY"] is True
    assert hints["columns"]["personId"] == "player" and hints["columns"]["sessionId"] == "life"
    assert hints["entity"]["size"] == 48 and hints["hz"] == 2.0
    # The level's name, so the viewer puts the match on dota.glb by itself.
    assert hints["map"] == "dota"
    for c in (hints["columns"]["x"], hints["columns"]["time"], *hints["columns"]["extra"]):
        assert c in t.column_names
    rows = t.to_pylist()
    assert [r["tick"] for r in rows] == sorted(r["tick"] for r in rows)
    events = {r["event"]: r for r in rows if r["event"] != "position"}
    assert "tower_kill" in events and len([r for r in rows if r["event"] == "tower_kill"]) == 1  # the unplaced one left out
    death, kill, ward = events["death"], events["kill"], events["observer_ward"]
    # The death where Bob last stood (tick 75), the kill where Ann stood then.
    assert (death["x"], death["y"], death["player"], death["other"]) == (-105.0, 50.0, "Bob", "hero_axe")
    assert (kill["x"], kill["player"], kill["team"]) == (105.0, "Ann", "Radiant")
    # The ward where it was planted, at its planter's height.
    assert (ward["x"], ward["y"], ward["z"]) == (1000.0, 1200.0, 256.0)
    bob = [r for r in rows if r["slot"] == 5 and r["event"] == "position"]
    assert [r["life"] for r in bob] == [1] * 6 + [2] * 2
    assert death["life"] == 1 and all(r["life"] == 1 for r in rows if r["slot"] == 0)
    assert bob[0]["health"] == 500 and events["death"]["health"] is None

    summary = json.loads(doc.read_text(encoding="utf-8"))
    assert summary["format"] == "heat3d-dota-match" and summary["match"] == "42" and summary["winner"] == "Radiant"
    assert summary["deaths"] == [{"time": 1.7, "slot": 5, "x": -105.0, "y": 50.0, "by": "hero_axe"}]
    assert [o["what"] for o in summary["objectives"]] == ["goodguys_tower1_top", "badguys_tower1_mid"]
    assert summary["objectives"][1]["x"] is None
    assert summary["wards"][0]["type"] == "observer" and summary["samples"]["rows"] == 18


def test_every_row_says_its_map_side_radiant_1_dire_2(tmp_path):
    r = _replay()
    r.units = [(30, 1.0, 400, "CDOTA_BaseNPC_Creep_Lane", "npc_dota_creep_goodguys_melee", 2, 10.0, 20.0, 128.0, 550,
                550, 180.0, -1),
               (30, 1.0, 401, "CDOTA_BaseNPC_Creep_Lane", "npc_dota_creep_badguys_melee", 3, 90.0, 20.0, 128.0, 550,
                550, 0.0, -1),
               (30, 1.0, 402, "CDOTA_BaseNPC_Creep_Neutral", "npc_dota_neutral_kobold", 4, 50.0, 50.0, 128.0, 240,
                240, 0.0, -1)]
    data, doc = d.write(r, tmp_path)
    t = pq.read_table(data)
    assert t.schema.field("mapSide").type == "int8" and t.schema.field("mapSideFrom").type == "string"
    assert {"mapSide", "mapSideFrom"} <= set(json.loads(t.schema.metadata[b"heat3d"])["columns"]["extra"])
    for row in t.to_pylist():
        assert (row["mapSide"], row["mapSideFrom"]) == ({"Radiant": 1, "Dire": 2}[row["team"]], "declared")
        assert (row["won"], row["matchWon"], row["roundEndReason"]) == (*[int(row["team"] == "Radiant")] * 2, "objective")
    # Is the replay whole? The verdict is in the table's footer and in the document.
    verdict = json.loads(t.schema.metadata[b"heat3d_check"])
    assert verdict["game"] == "dota" and {c["id"]: c["ok"] for c in verdict["checks"]}["winner"] is True
    assert json.loads(doc.read_text(encoding="utf-8"))["selfCheck"]["check"] == verdict
    units = pq.read_table(tmp_path / "42.units.parquet")
    assert units.column("team").to_pylist() == ["Radiant", "Dire", "4"]
    assert units.column("mapSide").to_pylist() == [1, 2, 0]
    assert units.column("mapSideFrom").to_pylist() == ["declared", "declared", "unknown"]
    check = json.loads(doc.read_text(encoding="utf-8"))["selfCheck"]["mapSide"]
    assert check["heroes"]["teams"] == {"1": ["Radiant"], "2": ["Dire"]} and "0" not in check["heroes"]["rows"]
    assert check["units"]["rows"] == {"0": 1, "1": 1, "2": 1}


def test_events_from_the_combat_log_and_objectives():
    def death(tick, target, attacker, source=None, **kw):
        return SimpleNamespace(tick=tick, log_type=SimpleNamespace(value="DEATH"), target_name=target, attacker_name=attacker,
                               damage_source_name=source if source is not None else attacker,
                               target_is_hero=target.startswith("npc_dota_hero"), target_is_illusion=kw.get("illusion", False),
                               will_reincarnate=kw.get("reincarnate", False))

    match = SimpleNamespace(
        combat_log=[
            death(100, "npc_dota_hero_lina", "npc_dota_hero_axe"),
            death(110, "npc_dota_hero_lina", "npc_dota_hero_axe", illusion=True),  # an illusion of Lina
            death(120, "npc_dota_hero_axe", "npc_dota_hero_lina", reincarnate=True),  # the aegis brings him back
            death(130, "npc_dota_hero_axe", "npc_dota_badguys_tower1_mid"),  # a tower's kill: a death, no kill
            death(140, "npc_dota_hero_lina", "npc_dota_lina_illusion", source="npc_dota_hero_axe"),
            death(150, "npc_dota_creep_badguys_melee", "npc_dota_hero_axe"),
            SimpleNamespace(tick=1, log_type=SimpleNamespace(value="DAMAGE")),
        ],
        towers=[SimpleNamespace(tick=200, tower_name="npc_dota_goodguys_tower1_top", killer="npc_dota_creep_badguys_melee",
                                killer_source="npc_dota_creep_badguys_melee")],
        barracks=[],
        roshans=[SimpleNamespace(tick=300, killer="npc_dota_hero_axe", killer_source="npc_dota_hero_axe", kill_number=1)],
        tormentors=[SimpleNamespace(tick=310, killer="npc_dota_hero_lina", killer_player_id=5, kill_number=1)],
        wards=[SimpleNamespace(tick=50, player_id=5, placer="npc_dota_hero_lina", ward_type="sentry", x=16384.0 + 10, y=16384.0 - 20)],
    )
    sampler = SimpleNamespace(structures={"goodguys_tower1_top": (-6100.0, 1800.0, 256.0)},
                              roshan=[(290, -2800.0, 2300.0, 0.0), (305, 0.0, 0.0, 0.0)])
    events = d._events(match, {"npc_dota_hero_axe": 0, "npc_dota_hero_lina": 5}, lambda t: t / 30, sampler)
    got = [(e.tick, e.event, e.slot, e.other) for e in events]
    assert got == [
        (50, "sentry_ward", 5, "sentry"),
        (100, "death", 5, "hero_axe"), (100, "kill", 0, "hero_lina"),
        (130, "death", 0, "badguys_tower1_mid"),
        (140, "death", 5, "hero_axe"), (140, "kill", 0, "hero_lina"),
        (200, "tower_kill", -1, "goodguys_tower1_top"),
        (300, "roshan_kill", 0, "roshan 1"),
        (310, "tormentor_kill", 5, "tormentor 1"),
    ]
    by = {e.event: e for e in events}
    assert (by["sentry_ward"].x, by["sentry_ward"].y) == (10.0, -20.0)
    assert (by["tower_kill"].x, by["tower_kill"].z) == (-6100.0, 256.0)
    assert (by["roshan_kill"].x, by["roshan_kill"].y) == (-2800.0, 2300.0)


def _entry(tick, kind, attacker="", target="", value=0, **kw):
    fields = dict(tick=tick, log_type=SimpleNamespace(value=kind), attacker_name=attacker, target_name=target,
                  damage_source_name=kw.pop("source", attacker), inflictor_name=kw.pop("inflictor", ""), value=value,
                  value_name=kw.pop("value_name", ""), attacker_is_illusion=False, target_is_illusion=False,
                  target_is_hero=target.startswith("npc_dota_hero"), attacker_is_hero=attacker.startswith("npc_dota_hero"),
                  location_x=None, location_y=None, ability_level=0, gold_reason=0, xp_reason=0, rune_type=None)
    fields.update(kw)
    return SimpleNamespace(**fields)


def test_the_combat_log_about_heroes_becomes_rows():
    axe, lina = "npc_dota_hero_axe", "npc_dota_hero_lina"
    match = SimpleNamespace(
        combat_log=[
            _entry(10, "DAMAGE", axe, lina, 120, inflictor="axe_battle_hunger"),
            _entry(11, "HEAL", lina, lina, 50, inflictor="item_flask"),
            _entry(12, "PURCHASE", target=axe, value_name="item_blink"),
            _entry(13, "GOLD", target=lina, value=40, gold_reason=12, location_x=-6700.0, location_y=-6650.0),
            _entry(14, "DEATH", "npc_dota_axe_illusion", "npc_dota_creep_badguys_melee", source=axe),
            _entry(15, "DAMAGE", "npc_dota_creep_badguys_melee", "npc_dota_creep_goodguys_melee", 20),
        ],
        chat=[SimpleNamespace(tick=20, player_slot=5, channel="all", text="gg")],
    )
    events = d._more_events(match, {axe: 0, lina: 5}, lambda t: t / 30)
    got = [(e.tick, e.event, e.slot, e.other, e.value, e.text) for e in events]
    assert got == [
        (10, "hurt", 5, "hero_axe", 120, "axe_battle_hunger"),
        (10, "damage", 0, "hero_lina", 120, "axe_battle_hunger"),
        (11, "heal", 5, "hero_lina", 50, "item_flask"),
        (12, "purchase", 0, "", None, "item_blink"),
        (13, "gold", 5, "", 40, ""),
        (14, "unit_kill", 0, "creep_badguys_melee", 0, ""),
        (20, "chat", 5, "all", None, "gg"),
    ]
    gold = events[4]
    assert (gold.x, gold.y) == (-6700.0, -6650.0)
    columns = d.combat_columns(match.combat_log, lambda t: t / 30)
    assert len(columns["tick"]) == 6 and columns["log_type"][0] == "DAMAGE" and columns["value_name"][2] == "item_blink"


def test_the_heros_state_and_the_units_are_written(tmp_path):
    r = _replay()
    r.samples[0].extra = {"mana": 300.0, "yaw": 90.0, "items": "item_blink||item_tango", "moveSpeed": 300}
    r.units = [(30, 1.0, 400, "CDOTA_BaseNPC_Creep_Lane", "npc_dota_creep_goodguys_melee", 2, 10.0, 20.0, 128.0, 550,
                550, 180.0, -1, "npc_dota_creep_goodguys_melee"),
               (30, 1.0, 401, "CDOTA_BaseNPC_Creep_Neutral", "npc_dota_creep_neutral", 4, 0.0, 0.0, 128.0, 240,
                240, None, -1, "npc_dota_neutral_kobold")]
    r.combat_log = {"tick": [10], "log_type": ["DAMAGE"]}
    data, doc = d.write(r, tmp_path)
    rows = pq.read_table(data).to_pylist()
    first = [x for x in rows if x["event"] == "position" and x["slot"] == 0][0]
    assert first["mana"] == 300.0 and first["items"] == "item_blink||item_tango"
    assert first["dirY"] == pytest.approx(1.0) and first["dirX"] == pytest.approx(0.0, abs=1e-6)
    units = pq.read_table(tmp_path / "42.units.parquet")
    hints = json.loads(units.schema.metadata[b"heat3d"])
    assert hints["columns"]["personId"] == "unit"
    assert units.column("unit").to_pylist() == ["npc_dota_creep_goodguys_melee #400", "npc_dota_creep_neutral #401"]
    assert units.column("team").to_pylist() == ["Radiant", "4"] and units.column("dirX").to_pylist()[0] == pytest.approx(-1.0)
    # What each creep is, beside its entity's own name that says only "neutral".
    assert units.column("unitName").to_pylist() == ["npc_dota_creep_goodguys_melee", "npc_dota_neutral_kobold"]
    assert "unitName" in hints["columns"]["extra"]
    assert pq.read_table(tmp_path / "42.combatlog.parquet").num_rows == 1
    assert json.loads(doc.read_text(encoding="utf-8"))["combatLog"] == {"file": "42.combatlog.parquet", "rows": 1}


def test_read_refuses_other_files(tmp_path):
    f = tmp_path / "x.dem"
    f.write_bytes(b"HL2DEMO\0" + b"\0" * 32)  # a Source 1 demo
    with pytest.raises(d.FormatError):
        d.read(f)


def test_read_says_what_to_install(tmp_path, monkeypatch):
    f = tmp_path / "x.dem"
    f.write_bytes(DEMO)
    monkeypatch.setitem(sys.modules, "gem", None)
    with pytest.raises(d.Missing, match="gem-dota"):
        d.read(f)


# ------------------------------------------------------------------ keeping everything (dota_keep)


class _Bits:
    """Writes a packet's messages as the demo has them: type (ubitvar), size (varint), bytes - least significant bit first."""

    def __init__(self):
        self.value, self.n = 0, 0

    def write(self, v, bits):
        self.value |= v << self.n
        self.n += bits

    def ubitvar(self, v):
        if v < 16:
            self.write(v, 6)
        elif v < 256:
            self.write((v & 15) | 0x10, 6)
            self.write(v >> 4, 4)
        elif v < 4096:
            self.write((v & 15) | 0x20, 6)
            self.write(v >> 4, 8)
        else:
            self.write((v & 15) | 0x30, 6)
            self.write(v >> 4, 28)

    def message(self, number, payload):
        self.ubitvar(number)
        size = len(payload)
        while True:
            b = size & 0x7F
            size >>= 7
            self.write(b | (0x80 if size else 0), 8)
            if not size:
                break
        for b in payload:
            self.write(b, 8)

    def bytes(self):
        return self.value.to_bytes((self.n + 7) // 8, "little")


class _KeptEntity:
    """An entity as gem hands it to `on_entity`: class with serializer, index, serial, its field state."""

    def __init__(self, index, cls, values, updated=()):
        self.index, self.serial, self.cls = index, 3, cls
        self.values = values
        self._field_state = SimpleNamespace(_updated_paths=list(updated), _get_compact=lambda p: values[p])

    def to_map(self):
        return {".".join(str(x) for x in p): v for p, v in self.values.items()}


def _keeper_parser(entities):
    hooks = []
    schema = SimpleNamespace(name="dota_chase_hero", fields={"target1": (0, 4)})
    return SimpleNamespace(
        tick=0,
        on_entity=hooks.append,
        hooks=hooks,
        game_event_manager=SimpleNamespace(get_schema=lambda i: schema if i == 7 else None),
        entity_manager=SimpleNamespace(find=lambda i: entities.get(i)),
    )


def test_the_keeper_keeps_every_frame_message_entry_and_entity_and_counts_them(tmp_path):
    pytest.importorskip("gem")
    from gem.proto import demo_pb2 as demo
    from gem.proto import dota_shared_enums_pb2 as shared
    from gem.proto import dota_usermessages_pb2 as um
    from gem.proto import gameevents_pb2 as ge
    from gem.proto import netmessages_pb2 as net
    from gem.proto import networkbasetypes_pb2 as nb
    from gem.schema.sendtable import FIELD_MODEL_FIXED_ARRAY, FIELD_MODEL_SIMPLE

    from heat3d_ext_dota import dota_keep as k

    field = lambda name, model=FIELD_MODEL_SIMPLE: SimpleNamespace(var_name=name, model=model, serializer=None)  # noqa: E731
    hero_cls = SimpleNamespace(name="CDOTA_Unit_Hero_Axe",
                               serializer=SimpleNamespace(fields=[field("m_iHealth"), field("m_hItems", FIELD_MODEL_FIXED_ARRAY),
                                                                  field("m_angRotation"), field("m_iszName")]))
    controller = _KeptEntity(3, SimpleNamespace(name="CDOTAPlayerController", serializer=None), {})
    controller.get = lambda name: 4 if name == "m_nPlayerID" else None
    parser = _keeper_parser({3: controller})
    keeper = k.Keeper(parser, tmp_path, "42")
    assert parser.hooks == [keeper._entity]

    # The file's own frames: its header (into the document), an unknown command (whole, raw).
    keeper.outer(1, demo.CDemoFileHeader(demo_file_stamp="PBDEMS2\0", server_name="s").SerializeToString())
    keeper.outer(99, b"\x01\x02")
    # A packet with a tick, a ping, an order, a combat log entry, two entity snapshots, a game event, an unknown
    # message, and a ping that does not read.
    parser.tick = 900
    order = um.CDOTAUserMsg_SpectatorPlayerUnitOrders(entindex=3, order_type=1, units=[400], sequence_number=1)
    order.position.x, order.position.y = 1000.0, -2000.0
    ping = um.CDOTAUserMsg_LocationPing(player_id=6)
    ping.location_ping.x, ping.location_ping.y = 1434, -3421
    event = ge.CMsgSource1LegacyGameEvent(eventid=7)
    event.keys.add(type=4, val_short=5)
    messages = [
        (4, nb.CNETMsg_Tick(tick=900).SerializeToString()),
        (477, ping.SerializeToString()),
        (547, order.SerializeToString()),
        (554, shared.CMsgDOTACombatLogEntry(type=0, value=120).SerializeToString()),
        (55, net.CSVCMsg_PacketEntities(legacy_is_delta=False, updated_entries=1, entity_data=b"\x00").SerializeToString()),
        (55, net.CSVCMsg_PacketEntities(legacy_is_delta=False, updated_entries=1, entity_data=b"\x00").SerializeToString()),
        (207, event.SerializeToString()),
        (9999, b"\xde\xad"),
        (477, b"\xff\xff\xff"),
    ]
    bits = _Bits()
    for number, payload in messages:
        bits.message(number, payload)
    packet = demo.CDemoPacket(data=bits.bytes())
    keeper.outer(7, packet.SerializeToString())
    keeper.inner(packet.data)
    # A string table update as gem applies it, and a full snapshot of the tables.
    keeper.table_message()
    table = SimpleNamespace(name="userinfo", flags=0, items={2: (ANN, b"")})
    keeper.strings(table, [SimpleNamespace(index=2, key="", value=nb.CMsgPlayerInfo(name="Ann").SerializeToString())])
    snap = demo.CDemoStringTables()
    t = snap.tables.add(table_name="EntityNames", table_flags=0)
    t.items.add(str="dota_goodguys_tower1_top")
    t.items.add(str="unknown_value", data=b"\x07")
    keeper.outer(13, demo.CDemoFullPacket(string_table=snap).SerializeToString())
    # An entity created, changed twice, then gone.
    hero = _KeptEntity(300, hero_cls, {(0,): 600, (1, 2): 0xFFFFFF, (2,): (0.0, 90.0, 0.0), (3,): "axe"})
    keeper._entity(hero, 0x01 | 0x08)
    hero.values[(0,)] = 550
    hero._field_state._updated_paths = [(0,), (1, 2)]
    keeper._entity(hero, 0x02)
    keeper._entity(hero, 0x04 | 0x10)
    keeper.outer(2, demo.CDemoFileInfo(playback_ticks=900).SerializeToString())

    c = keeper.finish(lambda tick: tick / 30 - 10, "42")
    assert c["lost"] == 0 and c["rule"] == k.RULE
    assert c["sidecars"] == ["42.packets.parquet", "42.entities.parquet", "42.strings.parquet"]
    types = c["types"]
    assert all(v["lost"] == 0 and v["seen"] == v["decoded"] + v["partial"] + v["raw"] for v in types.values())
    assert types["DEM_FileHeader"]["decoded"] == 1 and types["DEM_FileInfo"]["decoded"] == 1
    assert types["frame 99"]["raw"] == 1 and types["message 9999"]["raw"] == 1
    assert types["DOTA_UM_LocationPing"] == {"seen": 2, "decoded": 0, "partial": 1, "raw": 1, "lost": 0}
    assert c["undecoded"] == {"DOTA_UM_LocationPing": 1}
    # The first full entity snapshot is read, a later one only kept.
    assert types["svc_PacketEntities"]["partial"] == 1 and types["svc_PacketEntities"]["raw"] == 1
    assert types["combatlog DAMAGE"]["partial"] == 1 and types["gameevent dota_chase_hero"]["partial"] == 1
    assert types["stringtable userinfo"]["partial"] == 1
    assert types["stringtable EntityNames"]["partial"] == 2
    assert types["entity CDOTA_Unit_Hero_Axe"] == {"seen": 3, "decoded": 0, "partial": 3, "raw": 0, "lost": 0}
    assert keeper.document["DEM_FileHeader"]["server_name"] == "s"

    # The table's rows: the ping where it was made, the order at its point, by the controller's player.
    assert keeper.events == [(900, "ping", 6, 1434.0, -3421.0, "", None, ""),
                             (900, "order", 4, 1000.0, -2000.0, "move_to_position", None, "", "")]

    packets = pq.read_table(tmp_path / "42.packets.parquet")
    assert packets.column_names[:2] == ["time", "tick"]
    rows = packets.to_pylist()
    assert [r["seq"] for r in rows] == sorted(r["seq"] for r in rows)
    # Every message whole, unchanged, in its packet's order.
    assert [(r["id"], r["payload"]) for r in rows if r["type"].startswith("message")] == messages
    by = {r["name"]: r for r in rows}
    assert json.loads(by["DOTA_UM_SpectatorPlayerUnitOrders"]["decoded"])["position"] == {"x": 1000.0, "y": -2000.0}
    assert json.loads(by["GE_Source1LegacyGameEvent"]["decoded"])["values"] == {"target1": 5}
    assert json.loads(by["svc_PacketEntities"]["decoded"])["entity_data"] == {"bytes": 1}
    assert by["net_Tick"]["time"] == pytest.approx(20.0)

    strings = pq.read_table(tmp_path / "42.strings.parquet").to_pylist()
    user = next(r for r in strings if r["type"] == "userinfo")
    assert user["name"] == ANN and json.loads(user["decoded"]) == {"name": "Ann"}
    assert [r["name"] for r in strings if r["type"] == "EntityNames"] == [None, "dota_goodguys_tower1_top", "unknown_value"]

    entities = pq.read_table(tmp_path / "42.entities.parquet").to_pylist()
    assert [r["type"] for r in entities] == ["created|entered", "0", "1.2", "2", "3", "m_iHealth", "m_hItems.0002",
                                             "deleted|left"]
    changed = entities[5]
    assert (changed["entity"], changed["name"], changed["value"]) == (300, "CDOTA_Unit_Hero_Axe", 550.0)
    assert entities[3]["vector"] == [0.0, 90.0, 0.0] and json.loads(entities[4]["decoded"]) == "axe"
    assert json.loads(entities[0]["decoded"])["handle"] == (3 << 14) | 300
    assert not list(tmp_path.glob("*.part"))


def test_the_match_document_carries_the_self_check_and_the_games_own_record(tmp_path):
    r = _replay()
    r.players[0].update(level=12, lastHits=150)
    r.combat_log = {"tick": [10], "log_type": ["DAMAGE"]}
    r.completeness = {"rule": "x", "sidecars": ["42.packets.parquet"], "lost": 0,
                      "types": {"net_Tick": {"seen": 3, "decoded": 0, "partial": 3, "raw": 0, "lost": 0}}}
    r.document = {"matchDetails": {"players": [{"account_id": int(ANN) - d.STEAM64, "kills": 1, "deaths": 0,
                                                "level": 13, "last_hits": 150}]}}
    r.cross_check = d.cross_check(r.players, r.document["matchDetails"])
    assert r.cross_check["players"] == 1 and r.cross_check["agree"] == {"kills": 1, "deaths": 1, "lastHits": 1}
    assert r.cross_check["differ"] == [{"slot": 0, "field": "level", "stream": 12, "record": 13}]
    _, doc = d.write(r, tmp_path)
    summary = json.loads(doc.read_text(encoding="utf-8"))
    c = summary["selfCheck"]["completeness"]
    assert c["lost"] == 0 and c["sidecars"] == ["42.packets.parquet", "42.combatlog.parquet"]
    assert summary["matchDetails"]["players"][0]["level"] == 13 and summary["version"] == 3
    assert summary["selfCheck"]["crossCheck"]["against"] == "DOTA_UM_MatchDetails"


def test_property_names_follow_gems_field_paths():
    pytest.importorskip("gem")
    from gem.schema.sendtable import (
        FIELD_MODEL_FIXED_ARRAY,
        FIELD_MODEL_FIXED_TABLE,
        FIELD_MODEL_SIMPLE,
        FIELD_MODEL_VARIABLE_TABLE,
    )

    from heat3d_ext_dota.dota_keep import path_name

    def f(name, model=FIELD_MODEL_SIMPLE, serializer=None):
        return SimpleNamespace(var_name=name, model=model, serializer=serializer)

    row = SimpleNamespace(fields=[f("m_iKills"), f("m_iDeaths")])
    body = SimpleNamespace(fields=[f("m_cellX"), f("m_vecX")])
    s = SimpleNamespace(fields=[f("m_iHealth"), f("m_hItems", FIELD_MODEL_FIXED_ARRAY),
                                f("CBodyComponent", FIELD_MODEL_FIXED_TABLE, body),
                                f("m_vecPlayerTeamData", FIELD_MODEL_VARIABLE_TABLE, row)])
    assert path_name(s, (0,)) == "m_iHealth"
    assert path_name(s, (1, 3)) == "m_hItems.0003"
    assert path_name(s, (2, 1)) == "CBodyComponent.m_vecX"
    assert path_name(s, (3,)) == "m_vecPlayerTeamData"
    assert path_name(s, (3, 4, 1)) == "m_vecPlayerTeamData.0004.m_iDeaths"
