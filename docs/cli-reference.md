---
title: Command reference
nav_order: 90
---

# Command reference

Generated from the code by `tools/gen_docs_reference.py`: do not edit by hand.
The other pages explain each command step by step. The standalone program `heat3d-dota` runs both tools: `heat3d-dota heat3d-dota-maps <verb> ...`, `heat3d-dota heat3d-dota-replay <verb> ...`.

## `heat3d-dota-maps`

```text
usage: heat3d-dota-maps [-h] [--version] {list,level,layouts,catalog,models} ...

Dota 2's map from your own install into a 3DHeat level

positional arguments:
  {list,level,layouts,catalog,models}
    list                where Dota 2 and Source2Viewer's CLI are, and the maps
                        installed
    level               the map as a level (.glb) under the Dota replay tables
    layouts             towers, barracks, ancients, fountains and spawns as
                        <map>.layouts.json
    catalog             heroes, units and items with names, roles and numbers
                        (catalog.json)
    models              hero and unit models as a local model pack for the viewer

options:
  -h, --help            show this help message and exit
  --version             show program's version number and exit
```

### `heat3d-dota-maps list`

```text
usage: heat3d-dota-maps list [-h] [--game GAME] [--source2viewer SOURCE2VIEWER]

options:
  -h, --help            show this help message and exit
  --game GAME           the Dota 2 folder, `dota 2 beta` or its game/dota (default:
                        found in your Steam libraries)
  --source2viewer SOURCE2VIEWER
                        Source2Viewer-CLI's path (default: HEAT3D_SOURCE2VIEWER, PATH,
                        then the current folder and this tool's)
```

### `heat3d-dota-maps level`

```text
usage: heat3d-dota-maps level [-h] -o OUT [--game GAME]
                              [--source2viewer SOURCE2VIEWER] [--no-lod-steps]
                              [--collision-only] [--detail DETAIL] [--tree-outlines]
                              [map]

positional arguments:
  map                   the map's name as list prints it (default: dota) or the path
                        to its .vpk

options:
  -h, --help            show this help message and exit
  -o, --out OUT         the .glb to write
  --game GAME           the Dota 2 folder, `dota 2 beta` or its game/dota (default:
                        found in your Steam libraries)
  --source2viewer SOURCE2VIEWER
                        Source2Viewer-CLI's path (default: HEAT3D_SOURCE2VIEWER, PATH,
                        then the current folder and this tool's)
  --no-lod-steps        keep the drawn map as one mesh (default: its structures in
                        cells with simplified shapes for the distance, so 3DHeat's
                        Level detail has steps; Full stays the map as written)
  --collision-only      the collision mesh, trees and buildings untextured (as before
                        0.8.0; small and quick)
  --detail DETAIL       buildings' vertex clustering cell in game units (default 0:
                        every triangle the game has; 8 thins them as before 0.14.0)
  --tree-outlines       trees as their turned outlines melted into one part, as before
                        0.14.0 (default: each tree model in its own shape, instanced,
                        its outline as the far level)
```

### `heat3d-dota-maps layouts`

```text
usage: heat3d-dota-maps layouts [-h] -o OUT [--game GAME]
                                [--source2viewer SOURCE2VIEWER]
                                [map]

positional arguments:
  map                   the map's name as list prints it (default: dota)

options:
  -h, --help            show this help message and exit
  -o, --out OUT         the .layouts.json to write, or the folder of the map's level
  --game GAME           the Dota 2 folder, `dota 2 beta` or its game/dota (default:
                        found in your Steam libraries)
  --source2viewer SOURCE2VIEWER
                        Source2Viewer-CLI's path (default: HEAT3D_SOURCE2VIEWER, PATH,
                        then the current folder and this tool's)
```

### `heat3d-dota-maps catalog`

```text
usage: heat3d-dota-maps catalog [-h] [-o OUT] [--game GAME]
                                [--source2viewer SOURCE2VIEWER]

options:
  -h, --help            show this help message and exit
  -o, --out OUT         the file to write (default $HEAT3D_LEVELS/dota/catalog.json,
                        else ./catalog.json)
  --game GAME           the Dota 2 folder, `dota 2 beta` or its game/dota (default:
                        found in your Steam libraries)
  --source2viewer SOURCE2VIEWER
                        Source2Viewer-CLI's path (default: HEAT3D_SOURCE2VIEWER, PATH,
                        then the current folder and this tool's)
```

### `heat3d-dota-maps models`

```text
usage: heat3d-dota-maps models [-h] [-o OUT] [--only ONLY [ONLY ...]] [--fps FPS]
                               [--game GAME] [--source2viewer SOURCE2VIEWER]

options:
  -h, --help            show this help message and exit
  -o, --out OUT         the folder to write (default $HEAT3D_LEVELS/model-packs/dota,
                        else ./dota)
  --only ONLY [ONLY ...]
                        just the heroes or units whose id contains these
  --fps FPS             keys per second of the animation clips (default 15)
  --game GAME           the Dota 2 folder, `dota 2 beta` or its game/dota (default:
                        found in your Steam libraries)
  --source2viewer SOURCE2VIEWER
                        Source2Viewer-CLI's path (default: HEAT3D_SOURCE2VIEWER, PATH,
                        then the current folder and this tool's)
```

## `heat3d-dota-replay`

```text
usage: heat3d-dota-replay [-h] [--version] {list,convert,units} ...

Dota 2 replays (.dem) into 3DHeat tables

positional arguments:
  {list,convert,units}
    list                where Dota 2 saves replays, and the replays there
    convert             each replay as 3DHeat tables: <match>.parquet, .match.json and
                        sidecars
    units               the game's unit list (names and models) as a file, for
                        `convert --units` on a machine without the game

options:
  -h, --help            show this help message and exit
  --version             show program's version number and exit
```

### `heat3d-dota-replay list`

```text
usage: heat3d-dota-replay list [-h] [--game GAME]

options:
  -h, --help   show this help message and exit
  --game GAME  the Dota 2 folder, `dota 2 beta` or its game/dota (default: found in
               your Steam libraries)
```

### `heat3d-dota-replay convert`

```text
usage: heat3d-dota-replay convert [-h] -o OUT [--game GAME] [--units UNITS] [--hz HZ]
                                  [replay ...]

positional arguments:
  replay         a .dem replay or a folder of them (default: Dota 2's replays folder)

options:
  -h, --help     show this help message and exit
  -o, --out OUT  the folder to write to
  --game GAME    the Dota 2 folder, `dota 2 beta` or its game/dota (default: found in
                 your Steam libraries); its replays folder when no replay is given,
                 and its unit list, which names the creeps (read only)
  --units UNITS  a unit list written by `units` (for a machine without the game;
                 default: the HEAT3D_DOTA_UNITS file, else the install's)
  --hz HZ        hero samples a second (default 7.5, every fourth tick)
```

### `heat3d-dota-replay units`

```text
usage: heat3d-dota-replay units [-h] -o OUT [--game GAME]

options:
  -h, --help     show this help message and exit
  -o, --out OUT  the .json to write
  --game GAME    the Dota 2 folder, `dota 2 beta` or its game/dota (default: found in
                 your Steam libraries)
```

## Output

### `.glb` parts

`ground:terrain`, `structure:terrain`, `water:<surface>` (one per water surface of the collision mesh), `structure:tree` (ent_dota_tree), and per building class: `structure:tower` (npc_dota_tower), `structure:barracks` (npc_dota_barracks), `structure:ancient` (npc_dota_fort), `structure:filler` (npc_dota_building), `structure:outpost` (npc_dota_watch_tower), `structure:fountain` (ent_dota_fountain), `structure:shrine` (npc_dota_xp_fountain), `structure:lotus_pool` (npc_dota_lotus_pool), `structure:twin_gate` (npc_dota_unit_twin_gate), `structure:watcher` (npc_dota_lantern), `structure:neutral_stash` (ent_dota_neutral_item_stash).

`asset.generator`: `heat3d_ext_dota`.

### `<match>.parquet`

`time`, `tick`, `event`, `slot`, `player`, `hero`, `team`, `life`, `x`, `y`, `z`, `health`, `maxHealth`, `level`, `other`, `value`, `text`, `dirX`, `dirY`, `dirZ`, `mana`, `maxMana`, `xp`, `strength`, `agility`, `intellect`, `armor`, `magicResist`, `moveSpeed`, `damageMin`, `damageMax`, `attackRange`, `healthRegen`, `manaRegen`, `moving`, `abilityPoints`, `recentDamage`, `items`, `cursorX`, `cursorY`, `toX`, `toY`, `toZ`, `orderTime`, `target`, `toFrom`, `targetFrom`, `mapSide`, `mapSideFrom`.

Footer `heat3d` hints: kind `dota2-replay`, axes {'up': 'z', 'flipX': False, 'flipY': True, 'flipZ': False, 'scale': 1}.

What the heroes do, as the replay records it (`event`; `text` the ability):

| `event` | `value` | `other`, `text` |
|---|---|---|
| `cast_start` / `cast_stop` | seconds until it goes off / - | |
| `channel_end` | seconds it was held | |
| `attack` / `attack_stop` | seconds until it lands / - | |
| `status` / `status_end` | | `text`: `stunned`, `silenced`, `rooted`, `disarmed`, `hexed`, `muted`, `invisible`, `invulnerable`, `immune`, `asleep`, `blind`, `feared`, `taunted` |
| `transform` / `transform_end` | | `text`: the other model's name |
| `ability_object` / `ability_object_end` | the thing's number, the same in both | `other`: `projectile` (its way: `x`, `y`, `z` to `toX`, `toY`, `toZ`) or `effect` (its place) |

### `<match>.units.parquet`

Footer kind `dota2-replay-units`; extra columns `name`, `unitName`, `class`, `team`, `health`, `owner`, `match`, `mapSide`, `mapSideFrom`.

`unitName` says what the unit is (`npc_dota_creep_goodguys_ranged`, `npc_dota_neutral_kobold`; the entity name says only `npc_dota_creep_lane`): the unit's `m_iUnitNameIndex`, its place on the game's unit list (the heroes in `npc_heroes.txt` order, then `npc_units.txt`), read from the Dota 2 install or a list written by `units` (`--units`, HEAT3D_DOTA_UNITS). A replay of another patch is placed on the list by each unit's model (`m_hModel`), in order; a unit it cannot place stays empty. The match document's `unitNames` says which list was used and how many unit rows were named.

### Who won

Every row of the heroes' table: `won` and `matchWon` (1 or 0), `round` (1) and `roundEndReason` (`objective`).

### Map side

In both tables, every row says which side of the map its team plays: `mapSide` (int8) 1 for Radiant (the south-west base), 2 for Dire (the north-east base), 0 for a row of no team (neutral creeps, spectators); `mapSideFrom` says how: `declared` (the replay states the row's team, Radiant or Dire) or `unknown` (`mapSide` 0). The team column stays as the replay has it. The rule is the same in every 3DHeat replay reader: [map sides](https://github.com/Holdi601/3DHeat/blob/main/docs/map-side.md).

### `<match>.combatlog.parquet`

`time`, `tick`, `log_type`, `attacker_name`, `damage_source_name`, `target_name`, `inflictor_name`, `value`, `attacker_is_hero`, `target_is_hero`, `attacker_is_illusion`, `target_is_illusion`, `ability_level`, `gold_reason`, `xp_reason`, `value_name`, `damage_type`, `stun_duration`, `neutral_camp_type`, `neutral_camp_team`, `location_x`, `location_y`, `timestamp_s`, `game_time_s`, `will_reincarnate`, `visible_radiant`, `visible_dire`, `modifier_duration_s`, `modifier_elapsed_duration_s`, `attacker_team`, `target_team`, `source`, `aura_modifier`, `modifier_purged`, `modifier_purged_duration_s`, `rune_type`.

### Kept whole

`<match>.packets.parquet`, `<match>.entities.parquet`, `<match>.strings.parquet`.

### `<match>.match.json`

`format` `heat3d-dota-match`; `selfCheck.completeness` counts what was read and kept, `selfCheck.crossCheck` the scoreboard against the game's own record, `selfCheck.mapSide` the rows per side (0 = no team) and the teams on each side, per table.
