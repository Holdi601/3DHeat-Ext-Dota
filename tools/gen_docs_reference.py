"""Write docs/cli-reference.md from the code itself, so the reference cannot drift.

The options come from the programs' own `--help`; the level's parts from the
part names the code gives them, the tables' columns from the column names the
code writes.

    python tools/gen_docs_reference.py          # rewrite the page
    python tools/gen_docs_reference.py --check  # exit 1 when the page is stale
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "cli-reference.md"
#: Each command-line tool: its name, the module that runs it, its verbs.
COMMANDS = [
    ("heat3d-dota-maps", "heat3d_ext_dota", ["list", "level", "layouts", "catalog", "models"]),
    ("heat3d-dota-replay", "heat3d_ext_dota.replay_cli", ["list", "convert", "units"]),
]


def run(module, args):
    env = dict(os.environ, HEAT3D_NO_UPDATE="1", COLUMNS="88", PYTHONIOENCODING="utf-8",
               PYTHONPATH=str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    r = subprocess.run([sys.executable, "-m", module] + args, capture_output=True, text=True,
                       env=env, encoding="utf-8", cwd=ROOT)
    return (r.stdout or r.stderr).rstrip()


def outputs():
    sys.path.insert(0, str(ROOT))
    from heat3d_ext_dota import dota_keep, dota_map, dota_replay as d
    buildings = ", ".join(f"`structure:{p}` ({c})" for c, p in dota_map.BUILDINGS.items())
    cols = lambda names: ", ".join(f"`{c}`" for c in names)
    return ["### `.glb` parts", "",
            "`ground:terrain`, `structure:terrain`, `water:<surface>` (one per water surface of the collision mesh), "
            f"`structure:tree` ({dota_map.TREE}), and per building class: {buildings}.", "",
            f"`asset.generator`: `{dota_map.GENERATOR}`.", "",
            "### `<match>.parquet`", "", cols((*d.COLUMNS, *d.MAP_SIDE_COLUMNS)) + ".", "",
            f"Footer `heat3d` hints: kind `{d.HINTS['kind']}`, axes {d.HINTS['axes']}.", "",
            "### `<match>.units.parquet`", "", f"Footer kind `{d.UNIT_HINTS['kind']}`; extra columns "
            + cols(d.UNIT_HINTS["columns"]["extra"]) + ".", "",
            "`unitName` says what the unit is (`npc_dota_creep_goodguys_ranged`, `npc_dota_neutral_kobold`; the entity "
            "name says only `npc_dota_creep_lane`): the unit's `m_iUnitNameIndex`, its place on the game's unit list "
            "(the heroes in `npc_heroes.txt` order, then `npc_units.txt`), read from the Dota 2 install or a list "
            "written by `units` (`--units`, HEAT3D_DOTA_UNITS). A replay of another patch is placed on the list by "
            "each unit's model (`m_hModel`), in order; a unit it cannot place stays empty. The match document's "
            "`unitNames` says which list was used and how many unit rows were named.", "",
            "### Who won", "", "Every row of the heroes' table: `won` and `matchWon` (1 or 0), `round` (1) and `roundEndReason` "
            "(`objective`).", "",
            "### Map side", "", "In both tables, every row says which side of the map its team plays: `mapSide` (int8) "
            "1 for Radiant (the south-west base), 2 for Dire (the north-east base), 0 for a row of no team (neutral "
            "creeps, spectators); `mapSideFrom` says how: `declared` (the replay states the row's team, Radiant or "
            "Dire) or `unknown` (`mapSide` 0). The team column stays as the replay has it. The rule is the same in "
            "every 3DHeat replay reader: [map sides](https://github.com/Holdi601/3DHeat/blob/main/docs/map-side.md).",
            "",
            "### `<match>.combatlog.parquet`", "", cols(("time", *d.COMBAT_FIELDS)) + ".", "",
            "### Kept whole", "", ", ".join(f"`<match>.{n}.parquet`" for n in dota_keep.SIDECARS) + ".", "",
            "### `<match>.match.json`", "", "`format` `heat3d-dota-match`; `selfCheck.completeness` counts what was "
            "read and kept, `selfCheck.crossCheck` the scoreboard against the game's own record, `selfCheck.mapSide` "
            "the rows per side (0 = no team) and the teams on each side, per table.", ""]


def build():
    out = ["---", "title: Command reference", "nav_order: 90", "---", "", "# Command reference", "",
           "Generated from the code by `tools/gen_docs_reference.py`: do not edit by hand.",
           "The other pages explain each command step by step. The standalone program `heat3d-dota` runs both "
           "tools: `heat3d-dota heat3d-dota-maps <verb> ...`, `heat3d-dota heat3d-dota-replay <verb> ...`.", ""]
    for command, module, verbs in COMMANDS:
        out += [f"## `{command}`", "", "```text", run(module, ["--help"]), "```", ""]
        for v in verbs:
            out += [f"### `{command} {v}`", "", "```text", run(module, [v, "--help"]), "```", ""]
    out += ["## Output", ""]
    return "\n".join(out + outputs())


if __name__ == "__main__":
    text = build()
    if "--check" in sys.argv:
        sys.exit(0 if OUT.exists() and OUT.read_text(encoding="utf-8") == text else 1)
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", OUT.relative_to(ROOT))
