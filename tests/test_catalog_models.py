import json

import numpy as np

from heat3d_ext_dota import catalog, kv, modelpack, models

HERO = '''"DOTAHeroes"
{
	"npc_dota_hero_base" { "ModelScale" "1" "StatusHealth" "120" }
	"npc_dota_hero_axe"
	{
		"Model"		"models/heroes/axe/axe.vmdl"
		"HeroID"	"2"
		"workshop_guide_name"	"Axe"
		"AttributePrimary"	"DOTA_ATTRIBUTE_STRENGTH"
		"AttackCapabilities"	"DOTA_UNIT_CAP_MELEE_ATTACK"
		"Role"	"Initiator,Durable"
		"Ability1"	"axe_berserkers_call"
		"Ability10"	"special_bonus_unique_axe"
		"MovementSpeed"	"310"	// comment
		[$WIN32]
		"AbilityDefinitions"
		{
			"axe_berserkers_call"
			{
				"AbilityBehavior"	"DOTA_ABILITY_BEHAVIOR_NO_TARGET | DOTA_ABILITY_BEHAVIOR_IMMEDIATE"
				"AbilityCooldown"	"17 15 13 11"
				"AbilityValues" { "AbilityManaCost" { "value" "80" } }
			}
			"axe_unnamed_helper" { "AbilityBehavior" "DOTA_ABILITY_BEHAVIOR_HIDDEN" }
			"special_bonus_unique_axe" { }
		}
	}
}'''
LOC = '\ufeff"lang" { "Language" "English" "Tokens" { "DOTA_Tooltip_Ability_item_blink" "Blink Dagger" '\
      '"DOTA_Tooltip_ability_axe_berserkers_call" "Berserker Call" "DOTA_Tooltip_ability_creep_slam" "Slam" '\
      '"npc_dota_creep_badguys_melee" "Melee Creep" } }'
UNITS = '"DOTAUnits" { "Version" "1" "npc_dota_creep_badguys_melee" { "Model" "models/creeps/x.vmdl" '\
        '"BaseClass" "npc_dota_creep_lane" "Ability1" "creep_slam" } }'
ITEMS = '"DOTAAbilities" { "Version" "1" "item_blink" { "ItemCost" "2250" "ID" "1" } "item_recipe_x" { } }'
ABILITIES = '"DOTAAbilities" { "Version" "1" "ability_base" { } "creep_slam" { "AbilityType" "ABILITY_TYPE_ULTIMATE" '\
            '"AbilityCastRange" "300" "AbilityUnitDamageType" "DAMAGE_TYPE_PHYSICAL" } "unused_thing" { } }'
IDS = '"DOTAAbilityIDs" { "Version" "1" "UnitAbilities" { "Locked" { "axe_berserkers_call" "5007" "creep_slam" "9" } } }'


def files():
    return {"scripts/npc/heroes/npc_dota_hero_axe.txt": HERO, "scripts/npc/npc_units.txt": UNITS,
            "scripts/npc/items.txt": ITEMS, "resource/localization/abilities_english.txt": LOC,
            "scripts/npc/npc_abilities.txt": ABILITIES, "scripts/npc/npc_ability_ids.txt": IDS}


def test_kv_and_tokens():
    tree = kv.parse(HERO)
    assert tree["DOTAHeroes"]["npc_dota_hero_axe"]["MovementSpeed"] == "310"
    assert kv.tokens(LOC)["npc_dota_creep_badguys_melee"] == "Melee Creep"


def test_catalog_heroes_units_items():
    c = catalog.build_catalog(files())
    by = {i["id"]: i for i in c["items"]}
    axe = by["npc_dota_hero_axe"]
    assert (axe["name"], axe["class"], axe["group"]) == ("Axe", "strength", "melee")
    assert axe["abilities"] == ["axe_berserkers_call"] and axe["numbers"]["moveSpeed"] == 310
    assert axe["numbers"]["health"] == 120  # from the base hero
    assert by["npc_dota_creep_badguys_melee"]["name"] == "Melee Creep"
    assert by["npc_dota_creep_badguys_melee"]["class"] == "creep"
    assert by["item_blink"]["name"] == "Blink Dagger" and by["item_blink"]["numbers"]["cost"] == 2250
    assert "item_recipe_x" not in by


def test_catalog_abilities():
    """Each hero's abilities (its slots, from its AbilityDefinitions) and the units' ones, with their numbers."""
    by = {i["id"]: i for i in catalog.build_catalog(files())["items"] if i["kind"] == "ability"}
    assert set(by) == {"axe_berserkers_call", "creep_slam"}  # no talent, no unnamed helper, no unused one
    call = by["axe_berserkers_call"]
    assert (call["name"], call["class"], call["group"], call["owner"]) == ("Berserker Call", "basic", "hero",
                                                                          "npc_dota_hero_axe")
    assert call["numbers"] == {"cooldown": [17, 15, 13, 11], "manaCost": 80, "id": 5007}
    assert call["behaviour"] == ["no_target", "immediate"]
    slam = by["creep_slam"]
    assert (slam["class"], slam["group"], slam["owner"], slam["damageType"]) == (
        "ultimate", "unit", "npc_dota_creep_badguys_melee", "physical")
    assert slam["numbers"] == {"castRange": 300, "id": 9}


def test_ability_radii():
    """A radius is said only where the values leave no doubt which one it is."""
    r = catalog.ability_radii
    assert r({"radius": {"value": "200 250 300"}, "damage": "50"}) == {"radius": [200, 250, 300]}
    assert r({"pulse_radius": "400"}) == {"radius": 400}
    assert r({"radius": "300", "vision_radius": "800"}) == {"radii": {"radius": 300, "vision_radius": 800}, "radius": 300}
    assert r({"inner_radius": "100", "outer_radius": "500"}) == {"radii": {"inner_radius": 100, "outer_radius": 500}}
    assert r({"damage": "50", "radius": "0"}) == {}


def test_some_models_keep_the_pack(tmp_path):
    """`models --only` adds to a pack's index; the models already in it stay listed."""
    modelpack.write_index(tmp_path, "dota", "1", "t", {"axe": {"file": "axe.glb"}})
    assert modelpack.read_units(tmp_path) == {"axe": {"file": "axe.glb", "gameBuild": "1", "source": "t"}}
    assert modelpack.read_units(tmp_path / "none") == {}
    # A pack-wide scale put in the index by hand survives the next build.
    doc = json.loads((tmp_path / "model-pack.json").read_text())
    (tmp_path / "model-pack.json").write_text(json.dumps({**doc, "scale": 0.65}))
    modelpack.write_index(tmp_path, "dota", "2", "t", {})
    assert json.loads((tmp_path / "model-pack.json").read_text())["scale"] == 0.65


def test_collect():
    wanted = models.collect(files(), "")
    assert [w["id"] for w in wanted] == ["axe", "creep_badguys_melee"]


def test_figure_frame_and_pack(tmp_path):
    # glTF +Z (the model's front) is the figure's +x; glTF +X (its left) is the figure's -z.
    assert np.allclose(models.to_figure(np.array([[1.0, 2.0, 3.0]]), 2.0), [[6.0, 4.0, -2.0]])
    v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 0, 0]], float)
    f = np.array([[0, 1, 2], [0, 2, 3], [4, 2, 3]])
    built = modelpack.build_lods([[(v, f)]])
    assert len(built.lods[0].parts["hull"][0]) == 4  # the seam vertex welded
    modelpack.write_unit_glb(tmp_path / "u.glb", built, {"unit": "u"}, {"source": "t"})
    entry = modelpack.unit_entry("u", built, kind="hero", domain="person", name="U", source_key="k")
    modelpack.write_index(tmp_path, "dota", "1", "t", {"u": entry})
    pack = json.loads((tmp_path / "model-pack.json").read_text())
    assert pack["format"] == "3dheat-model-pack" and pack["units"]["u"]["file"] == "u.glb"
    assert (tmp_path / "u.glb").read_bytes()[:4] == b"glTF"
