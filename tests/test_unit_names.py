"""Creep names from the unit name index: the game's unit list (made-up script files) and the replay's indices placed
on it by model, the way a real replay of another patch needs it (regression: 0.9.1 looked for a `UnitNames` string
table real replays do not have, and every `unitName` came out empty)."""

from __future__ import annotations

import json
from collections import Counter
from types import SimpleNamespace

import pyarrow.parquet as pq

from heat3d_ext_dota import dota_replay as d
from heat3d_ext_dota import unit_names as un


def test_model_id_is_the_games_hash_of_the_resource_name():
    # The same hash CS2 sends for its agent models (3DHeat-CS2 tests): lower case, `/`, without `_c`.
    assert un.model_id("characters/models/ctm_sas/ctm_sas.vmdl") == 10254416614829638596
    assert un.model_id("Characters\\Models\\CTM_SAS\\ctm_sas.vmdl_c") == 10254416614829638596


HEROES = """// made up
#base "heroes/npc_dota_hero_base.txt"
#base "heroes/npc_dota_hero_alpha.txt"
#base "heroes/npc_dota_hero_beta.txt"
"DOTAHeroes" { "Version" "1" }
"""
UNITS = """"DOTAUnits"
{
    "Version" "1"
    "npc_dota_units_base" { "Model" "models/dev/box.vmdl" }
    "npc_dota_creep_goodguys_melee" { "Model" "models/creeps/good_melee.vmdl" }
    "npc_dota_creep_goodguys_melee_upgraded" { "Model" "models/creeps/good_melee.vmdl" }
    "npc_dota_creep_goodguys_ranged" { "Model" "models/creeps/good_ranged.vmdl" }
    "npc_dota_goodguys_tower1_top" { "Model" "models/props/tower.vmdl" }
    "npc_dota_goodguys_tower1_mid" { "Model" "models/props/tower.vmdl" }
    "npc_dota_neutral_new_in_this_patch" { "Model" "models/creeps/newcomer.vmdl" }
    "npc_dota_neutral_kobold" { "Model" "models/creeps/kobold.vmdl" }
    "npc_dota_neutral_golem" { "Model" "models/creeps/golem.vmdl" }
    "npc_dota_neutral_golem_split" { "Model" "models/creeps/golem.vmdl" }
    "npc_dota_neutral_wolf" { "Model" "models/creeps/wolf.vmdl" }
}
"""
FILES = {
    "scripts/npc/npc_heroes.txt": HEROES,
    "scripts/npc/heroes/npc_dota_hero_base.txt": '"DOTAHeroes" { "npc_dota_hero_base" { "Model" "models/dev/error.vmdl" } }',
    "scripts/npc/heroes/npc_dota_hero_alpha.txt": '"DOTAHeroes" { "npc_dota_hero_alpha" { "Model" "models/heroes/alpha.vmdl" } }',
    "scripts/npc/heroes/npc_dota_hero_beta.txt": '"DOTAHeroes" { "npc_dota_hero_beta" { "Model" "models/heroes/beta.vmdl" } }',
    "scripts/npc/npc_units.txt": UNITS,
}


def _list():
    return un.list_from_texts(FILES.__getitem__)


def test_the_list_is_the_heroes_in_base_order_then_the_units_without_version():
    names = [k for k, _ in _list()]
    assert names[:4] == ["npc_dota_hero_base", "npc_dota_hero_alpha", "npc_dota_hero_beta", "npc_dota_units_base"]
    assert names.index("npc_dota_creep_goodguys_melee") == 4 and "Version" not in names
    assert dict(_list())["npc_dota_neutral_kobold"] == "models/creeps/kobold.vmdl"


def _seen(models: dict[int, str]) -> dict[int, Counter]:
    return {i: Counter({un.model_id(m): 10}) for i, m in models.items()}


def test_indices_of_the_install_patch_land_on_their_own_place():
    names = un.place(_seen({4: "models/creeps/good_melee.vmdl", 5: "models/creeps/good_melee.vmdl",
                            6: "models/creeps/good_ranged.vmdl", 10: "models/creeps/kobold.vmdl"}), {}, _list())
    assert names == {4: "npc_dota_creep_goodguys_melee", 5: "npc_dota_creep_goodguys_melee_upgraded",
                     6: "npc_dota_creep_goodguys_ranged", 10: "npc_dota_neutral_kobold"}


def test_an_older_patch_without_a_unit_is_placed_by_model_in_order():
    # The replay's patch lacks `npc_dota_neutral_new_in_this_patch`: from the kobold on, its indices are one lower
    # than the install's places. The two golems share a model: order decides which is which.
    seen = _seen({4: "models/creeps/good_melee.vmdl", 5: "models/creeps/good_melee.vmdl",
                  9: "models/creeps/kobold.vmdl", 10: "models/creeps/golem.vmdl", 11: "models/creeps/golem.vmdl",
                  12: "models/creeps/wolf.vmdl"})
    # A tower whose model the list does not know (a cosmetic one) is placed by its entity name.
    names = un.place(seen, {7: Counter({"dota_goodguys_tower1_top": 3})}, _list())
    assert names[9] == "npc_dota_neutral_kobold"
    assert (names[10], names[11], names[12]) == ("npc_dota_neutral_golem", "npc_dota_neutral_golem_split",
                                                 "npc_dota_neutral_wolf")
    assert (names[4], names[5], names[7]) == ("npc_dota_creep_goodguys_melee", "npc_dota_creep_goodguys_melee_upgraded",
                                              "npc_dota_goodguys_tower1_top")


def test_an_index_without_model_is_placed_between_neighbours_of_one_shift_only():
    unknown = Counter({123456789: 5})  # a model no list place has
    seen = _seen({3: "models/dev/box.vmdl", 13: "models/creeps/wolf.vmdl"})
    assert un.place({**seen, 6: unknown}, {}, _list())[6] == "npc_dota_creep_goodguys_ranged"  # both at shift 0
    # Between the kobold one place off (9 -> 10) and the wolf on its own place (13): no telling where 10 goes.
    names = un.place({**seen, 9: _seen({9: "models/creeps/kobold.vmdl"})[9], 10: unknown}, {}, _list())
    assert names[9] == "npc_dota_neutral_kobold" and 10 not in names
    assert un.place({}, {}, []) == {}


def test_read_names_the_units_from_the_list(monkeypatch, tmp_path):
    listed = tmp_path / "units.json"
    listed.write_text(json.dumps({"units": _list()}), encoding="utf-8")
    sampler = SimpleNamespace(
        units=[(30, 400, "CDOTA_BaseNPC_Creep_Lane", "npc_dota_creep_lane", 2, 1.0, 2.0, 3.0, 550, 550, None, -1, 5),
               (30, 401, "CDOTA_BaseNPC_Creep_Neutral", "npc_dota_creep_neutral", 4, 1.0, 2.0, 3.0, 9, 9, None, -1, 9),
               (30, 402, "CDOTA_BaseNPC", "npc_dota_thinker", 2, 1.0, 2.0, 3.0, 1, 1, None, -1, -1)],
        unit_models=_seen({5: "models/creeps/good_melee.vmdl", 4: "models/creeps/good_melee.vmdl",
                           9: "models/creeps/kobold.vmdl"}),
        unit_entity_names={})
    monkeypatch.delenv(un.ENV, raising=False)
    un.unit_list.cache_clear()
    units, how = d._named_units(sampler, None, lambda t: t / 30, None, str(listed))
    assert [u[-1] for u in units] == ["npc_dota_creep_goodguys_melee_upgraded", "npc_dota_neutral_kobold", ""]
    assert how == {"list": "file", "listUnits": len(_list()), "rows": 3, "indexed": 2, "named": 2}
    # Written into the units table's unitName column.
    r = d.Replay(match_id=42, players=[], samples=[], events=[], units=units)
    table = d.units_table(r)
    assert table.column("unitName").to_pylist()[:2] == ["npc_dota_creep_goodguys_melee_upgraded", "npc_dota_neutral_kobold"]


def test_without_a_list_the_units_stay_unnamed_and_say_so(monkeypatch):
    monkeypatch.delenv(un.ENV, raising=False)
    monkeypatch.setattr(un, "list_from_install", lambda game=None: (_ for _ in ()).throw(FileNotFoundError("no Dota")))
    un.unit_list.cache_clear()
    sampler = SimpleNamespace(units=[(30, 400, "CDOTA_BaseNPC_Creep_Lane", "x", 2, 1.0, 2.0, 3.0, 1, 1, None, -1, 5)],
                              unit_models={}, unit_entity_names={})
    units, how = d._named_units(sampler, None, lambda t: t / 30, None, None)
    assert units[0][-1] == "" and how["list"] == "none" and how["named"] == 0
    un.unit_list.cache_clear()


def test_the_units_command_writes_the_list(monkeypatch, tmp_path):
    from heat3d_ext_dota import replay_cli

    monkeypatch.setattr(un, "list_from_install", lambda game=None: _list())
    out = tmp_path / "u.json"
    assert replay_cli.main(["units", "-o", str(out)]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["format"] == "heat3d-dota-units" and [k for k, _ in doc["units"]] == [k for k, _ in _list()]
