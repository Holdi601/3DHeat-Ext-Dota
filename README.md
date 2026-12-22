# 3DHeat Dota: the Dota 2 map as a 3D level, and its replays as tables

**What is it?** One program for Dota 2 in [3DHeat](https://github.com/Holdi601/3DHeat). It turns the
Dota 2 map, read from your own Dota 2 install, into a 3D model you can fly over in the viewer (the ground,
the cliffs, the river, every tree and the buildings), and it reads Dota 2 replays (`.dem` files) into tables
the viewer opens: every hero's path over the map, every kill, tower, ward, ping and order where it
happened, and the whole match.

**Why would I use it?** To see a Dota 2 match - yours or any public one - as a heatmap and a replay on the
game's own map in 3D: where a hero spent the game, where fights happened, where wards went.

**Example:** `heat3d-dota-maps level -o levels/dota.glb` -> `levels/dota.glb`;
`heat3d-dota-replay convert 7123456789.dem -o tables` -> `tables/Dota/Dota_All-Draft_Ranked_2026-11-20-7123456789.parquet` (the table to open in the
viewer), `tables/7123456789.match.json` (the match) and the side tables.

Since 0.5.0 the map and the replays are one program, `heat3d-dota` (before: `heat3d-dota-maps` here and
`heat3d-dota-replay` in [3DHeat-Ext-DotaReplay](https://github.com/Holdi601/3DHeat-Ext-DotaReplay)). Both
commands keep their names and work as before, and the program takes over the old programs' settings.

**Documentation:** [holdi601.github.io/3DHeat-Ext-Dota](https://holdi601.github.io/3DHeat-Ext-Dota/), a page per
command with step-by-step use and example output. Part of
[3DHeat](https://github.com/Holdi601/3DHeat) ([documentation](https://holdi601.github.io/3DHeat/)).

Each game reader is its own small project with its own licence file, releases
and issue tracker, so it can be installed, updated, maintained - or withdrawn on
a rights holder's request - on its own, without affecting the viewer or the
other tools. The levels and tables this tool writes stay on your machine.

## The standalone program

No Python needed: download the file for your system (Windows, Linux incl. Steam Deck, macOS) from the
[latest release](https://github.com/Holdi601/3DHeat-Ext-Dota/releases/latest), check it against `SHA256SUMS`,
unpack it and start `heat3d-dota`. Its window finds your Dota 2 install and its replays folder, says what is
missing (the game, Source2Viewer-CLI for the maps - unzip it next to the program - and disk space), lists the
maps that are new or changed since the last export and exports the ones you pick into the 3DHeat levels folder
(`dota/<map>.glb` with its layouts), writes the catalogue and the model pack, converts a folder of replays, and
asks before it updates itself. `heat3d-dota --help` lists its commands; every command below runs through it
too (`heat3d-dota heat3d-dota-maps level -o dota.glb`, `heat3d-dota heat3d-dota-replay convert <replays> -o
<folder>`). The 3DHeat app's Extractors panel can install and update it for you. See the
[documentation](https://holdi601.github.io/3DHeat-Ext-Dota/#the-standalone-program-no-python-needed).

The window walks through four steps (find the game, choose, work, done) in the 3DHeat look, dark or light. On Windows the program opens only its window, with no console window; in a terminal it prints as usual, and `heat3d-dota-cli.cmd` in the same folder makes the terminal wait for it and pass on its exit code.

Replays from the command line: `heat3d-dota convert <replay>... -o <folder> [--progress-json]` converts them (one JSON line per replay with `--progress-json`), and `heat3d-dota info <replay> --json` prints what a replay says about its match (map, mode, date, length, players, teams, result, game version), read from its header without converting it. The 3DHeat Library uses both.

## Quick start for new users

You need: Windows, [Python](https://www.python.org/downloads/) 3.10 or later
("Add python.exe to PATH" ticked in its installer), Dota 2 installed through
Steam, and Source2Viewer's command line (free): from its
[releases](https://github.com/ValveResourceFormat/ValveResourceFormat/releases)
download the **CLI** build for Windows and unzip `Source2Viewer-CLI.exe` into
the folder you will run the commands in. No Git is needed.

1. Install the tool (one line, in PowerShell or a command prompt; it also
   installs gem-dota, the replay parser it reads replays with):

   ```bash
   python -m pip install https://github.com/Holdi601/3DHeat-Ext-Dota/archive/refs/tags/v0.7.0.zip
   ```

2. In the folder with `Source2Viewer-CLI.exe`, check that everything is found,
   then build the map. Dota 2 is found in your Steam libraries by itself
   (else `--game "<...>\steamapps\common\dota 2 beta"`); Source2Viewer
   elsewhere is given with `--source2viewer <path to Source2Viewer-CLI.exe>`:

   ```bash
   heat3d-dota-maps list
   heat3d-dota-maps level -o levels\dota.glb
   ```

3. `list` prints `Dota 2 at ...`, a line per map and `Source2Viewer CLI at ...`.
   The output is one file, `levels\dota.glb` (the normal map: ground, cliffs,
   water, trees, buildings); `level` ends with a line like
   `dota.glb: dota, 700,000 triangles ... 2,400 trees, 70 buildings`.
4. Open it in the [3DHeat viewer](https://github.com/Holdi601/3DHeat#quick-start):
   download the viewer (**Code -> Download ZIP**, unpack) and double-click
   `start.bat`; it offers to install [Node.js](https://nodejs.org/) when it is
   missing and opens Chrome or Edge at `http://127.0.0.1:5273`. There, **Background / level ->
   3D model...** and pick the `.glb`. The viewer keeps it in its level library,
   and its **Dota 2 map** button loads it under a Dota table from then on.

### Replays

Dota 2 replays: in Dota 2, open a match's details and click **Download replay**; it lands in
`...\steamapps\common\dota 2 beta\game\dota\replays\<match id>.dem`, where the tool finds it by itself.

```bash
heat3d-dota-replay list
heat3d-dota-replay convert -o tables
heat3d-dota-replay convert 7123456789.dem -o tables
```

The output lands in the `-o` folder, per replay: `tables\Dota\<match>.parquet` (the table to
open), `tables\Dota\<match>.match.json` (the match, players, draft, chat) and side tables (`.units`, `.combatlog`,
`.packets`, `.entities`, `.strings.parquet`). A long match takes a minute or two and about a gigabyte of
memory. In the viewer, **Source -> Files...**, pick `<match>.parquet` (or drop it on the Source panel) and
click **Load file**; the **Dota 2 map** button loads the level under it.

When a new release is out, the tool says so when it starts and offers to
update itself (`python -m heat3d_ext_dota.update` does the same).

## Install from a checkout

New to the command line? Read [Before you start](https://holdi601.github.io/3DHeat-Ext-Dota/before-you-start.html) first.

1. Install Python 3.10 or later, and Dota 2 through Steam.
2. `git clone https://github.com/Holdi601/3DHeat-Ext-Dota` (or download the
   ZIP) and open a terminal in that folder.
3. Download Source2Viewer's command line (ValveResourceFormat, MIT): the **CLI**
   build for your system from its
   [releases](https://github.com/ValveResourceFormat/ValveResourceFormat/releases),
   and unzip `Source2Viewer-CLI.exe` into this folder (or put it on `PATH`, or
   set `HEAT3D_SOURCE2VIEWER` to it).
4. Install the command and check that everything is found:

```bash
python -m pip install -e .        # installs heat3d-dota, heat3d-dota-maps, heat3d-dota-replay and gem-dota
heat3d-dota-maps list             # where Dota 2 and Source2Viewer are, the maps installed
heat3d-dota-replay list           # where Dota 2 saves replays, and the ones there
```

You should see `Dota 2 at ...`, a line per map, and `Source2Viewer CLI at ...`;
then the replays folder of your Dota 2 install and a line per replay.

## Commands

### The map: `heat3d-dota-maps`

| Command | Does | Page |
|---|---|---|
| `list [--game FOLDER] [--source2viewer EXE]` | where Dota 2 and Source2Viewer's CLI are, and the maps installed | [list](https://holdi601.github.io/3DHeat-Ext-Dota/list.html) |
| `level [map] -o <file.glb>` | the map as a `.glb` level: ground, cliffs, water, trees, buildings | [level](https://holdi601.github.io/3DHeat-Ext-Dota/level.html) |

```bash
heat3d-dota-maps level -o levels/dota.glb                # the normal map
heat3d-dota-maps level dota -o levels/dota.glb --detail 8 --tree-outlines  # the lighter level of 0.11
```

| `level` option | Does |
|---|---|
| `-o`, `--out FILE` | the `.glb` to write (required) |
| `--game FOLDER` | the `dota 2 beta` folder, when Dota 2 is in no Steam library (also for `list`) |
| `--source2viewer EXE` | Source2Viewer's CLI, when it is not found on its own (also for `list`) |
| `--detail UNITS` | the buildings' vertex clustering cell in game units (default 0: every triangle; 8 thins them as before 0.14.0) |
| `--tree-outlines` | trees as their turned outlines in one part, as before 0.14.0 (default: each tree model in its own shape, instanced, the outline its far level) |
| `--collision-only` | the level as before 0.8.0: collision mesh, trees and buildings, untextured (small and quick) |

Since 0.8.0 the level is the map as the game draws it, in its textures (terrain layers, cliffs, props, foliage cut
out by its alpha, buildings in their materials), and the model pack's heroes and units are in their materials too;
since 0.9.0 both have the game's normal maps and metal/roughness maps.

Exit status: 0 done; 1 reading failed; 2 Dota 2, the map or Source2Viewer not
found (the message says which, and what to do). Every option, as the program
prints it: [Command reference](https://holdi601.github.io/3DHeat-Ext-Dota/cli-reference.html).

### Replays: `heat3d-dota-replay`

| Command | Does | Page |
|---|---|---|
| `list [--game FOLDER]` | where Dota 2 saves replays (`<Dota>/game/dota/replays`), and the replays there | [list](https://holdi601.github.io/3DHeat-Ext-Dota/replay-list.html) |
| `convert [REPLAY or FOLDER ...] -o OUT` | each replay as 3DHeat tables in `OUT`; without a replay, every one in Dota's replays folder | [convert](https://holdi601.github.io/3DHeat-Ext-Dota/convert.html) |

```bash
heat3d-dota-replay convert 7123456789.dem -o tables     # one replay
heat3d-dota-replay convert -o tables                    # every replay Dota 2 saved
```

| `convert` option | Does |
|---|---|
| `-o`, `--out FOLDER` | the folder to write to (required) |
| `--game FOLDER` | the `dota 2 beta` folder, when Dota 2 is in no Steam library (also for `list`) |
| `--hz N` | hero samples a second (default 7.5: every fourth tick) |

Exit status: 0 done; 1 a replay could not be read to the end or failed; 2
nothing to read - no replay found, a file that is not a Dota 2 replay, or
gem-dota not installed (the message says which, and what to do). Every option,
as the program prints it: [Command reference](https://holdi601.github.io/3DHeat-Ext-Dota/cli-reference.html).

## What comes out, and loading it

### The map

One glTF binary: a node per part, named `ground:terrain`, `structure:terrain`
(cliffs), `water:<surface>`, `plants:<tree model>` (instanced) and `structure:<building kind>`,
in the game's units with the Watcher's Dota tables' axes. Load it in the
viewer's **Background / level** panel with **3D model…** under a Dota table: the
viewer recognises the map by its parts, keeps it in its level library, and its
**Dota 2 map** button loads it from then on.
[The level, part by part](https://holdi601.github.io/3DHeat-Ext-Dota/level.html).

The 3DHeat Watcher's `dota-map` command runs this tool when it is installed,
so `python -m heat3d_watch dota-map -o dota.glb` does the same.

### The model pack

`heat3d-dota-maps models` writes each hero (with its default items, in its idle pose) and each unit as a `.glb`
with three levels of detail taken from the model itself: `lod0` the model's finest level whole, `lod1` its own
next level, `lod2` its next level with at least 600 triangles. Only a level the model lacks is simplified from the
one before (lane creeps, neutrals and buildings have one level). Items sit on the hero's bones as in the game; a
part over 65,000 vertices is split. Each unit also has its joints, its animations (idle, run, attack, stunned, death
and every ability's cast and channel, with the moment it goes off), its abilities' icons and a portrait, so the viewer
shows who it is and what it does. The pack stays on your machine.
[Catalogue and models](https://holdi601.github.io/3DHeat-Ext-Dota/catalog-models.html).

### Replays

Every match is named by what it is: `<Map>/<Map>_<Mode>_<Type>[_<Event>-<Year>][_<TeamA>-vs-<TeamB>]_[<date>-]<id>`, for example
`Dota/Dota_All-Draft_Ranked_2026-11-20-8447807379.parquet`. Sorted by name, the matches that belong together
stand together, so a group is picked and loaded in one go. `_` stands only between the fields; what a file does not say is
`unknown-mode` or `unknown-type`, never a guess; event and teams are there only when the file names them.

Per replay: `<match>.parquet`, every hero 7.5 times a
second (position, height, health, level, facing, mana, experience, items, the
player's cursor) and every event where it happened - kills, deaths, towers,
barracks, Roshan, Tormentors, wards, combat log entries about heroes, map
pings, map drawings and orders; `<match>.units.parquet`, every other unit once
a second; `<match>.combatlog.parquet`, the whole combat log;
`<match>.match.json`, the match, the players, the draft, the chat and the
game's own end-of-match record; and everything else the replay holds, kept
whole: `<match>.packets.parquet`, `<match>.entities.parquet`,
`<match>.strings.parquet`. Positions are Dota's world units, x east, y north, z
up. Open `<match>.parquet` in the viewer (**Files…** or drag and drop): its
footer tells the viewer the axes, units and columns, so nothing needs mapping.
The side tables open the same way when picked on their own. [The tables, column by column](https://holdi601.github.io/3DHeat-Ext-Dota/convert.html).

The 3DHeat Watcher runs this tool on each replay Dota 2 saves while it watches,
and on request (`python -m heat3d_watch replays dota-replays`); its
`dota-replay <match id> --convert` downloads a public match's replay and
converts it with this tool.

## Terms

3DHeat Dota is not affiliated with or endorsed by Valve. Dota 2 and related
names and trademarks belong to their owners. Nothing of the game is in this
repository or downloaded by it; the map comes out of your own install, the
replays are files on your machine, and the levels and tables it writes stay
there. The tool talks to no server but GitHub, to look for updates. Valve's
replays are not encrypted; the reading is done by gem-dota (MIT), a published
parser ([Terms and
licence](https://holdi601.github.io/3DHeat-Ext-Dota/terms.html)).

Rights holders: open an issue at
[3DHeat-Ext-Dota/issues](https://github.com/Holdi601/3DHeat-Ext-Dota/issues) -
we respond quickly and remove anything on request.

## Tests

```bash
python -m pip install -e .[test]
python -m pytest
```

On made-up data only, with Source2Viewer played by a stand-in; no replay is part of this repository.

## Licence

MIT ([`LICENSE`](LICENSE)). Third-party software it uses or runs: [`LICENSES.md`](LICENSES.md).
