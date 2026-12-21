---
title: Home
nav_order: 1
---

# 3DHeat Dota

**What is it?** One program for Dota 2 in the [3DHeat](https://github.com/Holdi601/3DHeat) viewer
([documentation](https://holdi601.github.io/3DHeat/)). It turns the Dota 2 map, read from **your own
install**, into a 3D level - a model of the map you can fly over: the ground, the cliffs, the river,
every tree and the buildings. And it reads Dota 2 replays (`.dem` files) into tables: every hero's
path over the map, every kill, tower, ward, ping and order where it happened, and the whole match.

**Why would I use it?** To see a Dota 2 match - yours or any public one - as a
heatmap and a replay on the game's own map in 3D, instead of a flat drawing:
where a hero spent the game, where the fights were, where the wards went.

**Example:** `heat3d-dota-maps level -o levels/dota.glb` -> `levels/dota.glb`,
in the units and axes of the Dota tables: no placing or scaling in the viewer.
`heat3d-dota-replay convert 7123456789.dem -o tables` -> `tables/Dota/Dota_All-Draft_Ranked_2026-11-20-7123456789.parquet`,
the table to open in the viewer, with the match and the side tables beside it.

**One program since 0.5.0:** the map and the replays are one program, `heat3d-dota`. Before, they
were two: `heat3d-dota-maps` here and `heat3d-dota-replay` in
[3DHeat-Ext-DotaReplay](https://github.com/Holdi601/3DHeat-Ext-DotaReplay). Both commands keep their
names and work as before, and the program takes over the settings of the two.

**Its own project:** Each game reader is its own small project with its own
licence file, releases and issue tracker, so it can be installed, updated,
maintained - or withdrawn on a rights holder's request - on its own, without
affecting the viewer or the other tools.

## The standalone program (no Python needed)

Each [release](https://github.com/Holdi601/3DHeat-Ext-Dota/releases/latest)
has a ready-to-run program for Windows (`heat3d-dota-<version>-windows-x64.zip`),
Linux (`...-linux-x64.tar.gz`, also for Steam Deck) and macOS (`...-macos-arm64.tar.gz`),
with a `SHA256SUMS` file to check the download. Unpack it anywhere and start
`heat3d-dota` (on macOS the first start may need *Open* from the
right-click menu, as the program is not notarised). Unzip Source2Viewer's CLI
build for your system next to it (the maps need it; the replays do not).

Started without arguments it opens a window that:

- finds your Dota 2 install (Steam on any system, also flatpak and Steam
  Deck), or lets you choose its folder;
- says what is missing: the game, Source2Viewer-CLI, free disk space;
- lists the install's maps as new, changed by a game update, exported by an
  older version, or up to date, and exports the ones you pick, one at a time,
  into the 3DHeat levels folder (`HEAT3D_LEVELS`, by default
  `%LOCALAPPDATA%\3DHeat\levels` on Windows and `~/.local/share/3dheat/levels`
  elsewhere), as `dota/<map>.glb` with `dota/<map>.layouts.json` beside it;
- writes the catalogue and the model pack;
- converts a folder of replays - by default the game's own replays folder
  (`game/dota/replays` in the install) - into a folder of matches (by default
  `%LOCALAPPDATA%\3DHeat\matches\dota` on Windows and
  `~/.local/share/3dheat/matches/dota` elsewhere);
- checks for updates and asks before installing one, unless you tick
  *Update automatically*.

The same program runs every command below: `heat3d-dota heat3d-dota-maps list`
(or shorter `heat3d-dota list`), `heat3d-dota heat3d-dota-replay convert <replays> -o <folder>`.
For scripts: `heat3d-dota status --json` reports the maps' state, `heat3d-dota extract --new`
exports only the new and `heat3d-dota --check --json` what is found and missing.
The 3DHeat app's Extractors panel installs, updates and starts it for you.

The window walks through four steps (find the game, choose, work, done) in the 3DHeat look, dark or light. On Windows the program opens only its window, with no console window; in a terminal it prints as usual, and `heat3d-dota-cli.cmd` in the same folder makes the terminal wait for it and pass on its exit code.

Replays from the command line: `heat3d-dota convert <replay>... -o <folder> [--progress-json]` converts them (one JSON line per replay with `--progress-json`), and `heat3d-dota info <replay> --json` prints what a replay says about its match (map, mode, date, length, players, teams, result, game version), read from its header without converting it. The 3DHeat Library uses both.

## Quick start

You need Windows, Python 3.10 or later ("Add python.exe to PATH" ticked in its
installer), Dota 2 installed through Steam, and Source2Viewer's command line
(free): download the **CLI** build for Windows from its
[releases](https://github.com/ValveResourceFormat/ValveResourceFormat/releases)
and unzip `Source2Viewer-CLI.exe` into the folder you run the commands in. No
Git is needed. New to the command line? Read [Before you start](before-you-start.md) first.

```bash
python -m pip install https://github.com/Holdi601/3DHeat-Ext-Dota/archive/refs/tags/v0.5.0.zip
heat3d-dota-maps list                       # where Dota 2 and Source2Viewer are, the maps installed
heat3d-dota-maps level -o levels\dota.glb   # the normal map as a level
heat3d-dota-maps catalog                    # heroes, units, items (see Catalogue and models)
heat3d-dota-maps models                     # hero and unit models for the viewer
heat3d-dota-replay list                     # where Dota 2 saves replays, the ones there
heat3d-dota-replay convert -o tables        # every replay there, as tables
```

Dota 2 is found in your Steam libraries by itself (else
`--game "<...>\steamapps\common\dota 2 beta"`); Source2Viewer elsewhere is
given with `--source2viewer <path to Source2Viewer-CLI.exe>`
([Finding things: list](list.md)). You should see `Dota 2 at ...`, a line per
map and `Source2Viewer CLI at ...` from `list`; `level` writes one file,
`levels\dota.glb`, and ends with a line like
`dota.glb: dota, 700,000 triangles ... 2,400 trees, 70 buildings`.

Then open the `.glb` in the [3DHeat viewer](https://github.com/Holdi601/3DHeat#quick-start):
download it (**Code -> Download ZIP**, unpack), double-click `start.bat` (it
offers to install Node.js when it is missing and opens `http://127.0.0.1:5273`),
then **Background / level -> 3D model...** and pick the file. The viewer keeps
it in its level library, and its **Dota 2 map** button loads it under a Dota
table from then on ([Building a level](level.md#loading-it-in-the-viewer)). The
level stays on your machine.

### Replays

pip also installs gem-dota, the replay parser the tool reads replays with. To get a replay: in Dota 2,
open a match's details and click **Download replay**; it lands in Dota's replays folder
(`...\dota 2 beta\game\dota\replays`), where the tool finds it by itself. `heat3d-dota-replay list` prints
that folder and a line per replay; `convert` writes, per replay,
`tables\Dota\<match>.parquet` (the table to open), `tables\Dota\<match>.match.json` and the side tables
([Converting](convert.md)). A long match takes a minute or two and about a gigabyte of memory.
In the viewer: **Source -> Files...**, pick the file (or drop it on the Source panel) and click
**Load file** ([Converting](convert.md#loading-it-in-the-viewer)); the **Dota 2 map** button puts the
level under it.

When a new release is out, the tool says so when it starts and offers to
update itself (`python -m heat3d_ext_dota.update` does the same).

## Pages

| Page | What it covers |
|---|---|
| [Before you start](before-you-start.md) | Python, Source2Viewer, a terminal, a first run |
| [Finding things: list](list.md) | where Dota 2 and Source2Viewer's CLI are found, what `list` prints |
| [Building a level: level](level.md) | every option, how the level is made, its parts, how it was checked |
| [Catalogue and models](catalog-models.md) | heroes, units and items; the local model pack |
| [Finding replays: list](replay-list.md) | where Dota 2 saves replays, getting one, what `heat3d-dota-replay list` prints |
| [Converting: convert](convert.md) | every option, the tables column by column, loading them, how it was checked |
| [Terms and licence](terms.md) | Valve's map and replays, Source2Viewer's and gem-dota's licences, this tool as its own project |
| [Command reference](cli-reference.md) | every option, generated from the code |
| [Maintaining these docs](maintaining.md) | the release checklist |

## Related

- The 3DHeat viewer: [github.com/Holdi601/3DHeat](https://github.com/Holdi601/3DHeat),
  documentation at [holdi601.github.io/3DHeat](https://holdi601.github.io/3DHeat/).
- The 3DHeat Watcher runs this tool on every replay Dota 2 saves, and downloads
  public matches' replays by id: [Dota 2 replays in the Watcher](https://holdi601.github.io/3DHeat-Watcher/game-dota-replays.html).
- Counter-Strike 2 maps through the same Source2Viewer CLI:
  [3DHeat CS2](https://holdi601.github.io/3DHeat-CS2/).

## The 3DHeat tools

| Tool | What it does | Code | Docs |
|---|---|---|---|
| 3DHeat viewer | shows the data: heatmaps, race analysis, match review | [3DHeat](https://github.com/Holdi601/3DHeat) | [docs](https://holdi601.github.io/3DHeat/) |
| GameFiles | levels and courses from a game's own files | [3DHeat-GameFiles](https://github.com/Holdi601/3DHeat-GameFiles) | [docs](https://holdi601.github.io/3DHeat-GameFiles/) |
| GameCapture | lap telemetry, and levels rebuilt from gameplay video | [3DHeat-GameCapture](https://github.com/Holdi601/3DHeat-GameCapture) | [docs](https://holdi601.github.io/3DHeat-GameCapture/) |
| Unreal Exporter | an Unreal Editor plugin: a level as one `.glb` | [3DHeat-UnrealExporter](https://github.com/Holdi601/3DHeat-UnrealExporter) | [docs](https://holdi601.github.io/3DHeat-UnrealExporter/) |
| CS2 | Counter-Strike 2 demos and maps | [3DHeat-CS2](https://github.com/Holdi601/3DHeat-CS2) | [docs](https://holdi601.github.io/3DHeat-CS2/) |
| Watcher | records what games publish while you play | [3DHeat-Watcher](https://github.com/Holdi601/3DHeat-Watcher) | [docs](https://holdi601.github.io/3DHeat-Watcher/) |
| Ext-WarThunder | War Thunder replays | [3DHeat-Ext-WarThunder](https://github.com/Holdi601/3DHeat-Ext-WarThunder) | [docs](https://holdi601.github.io/3DHeat-Ext-WarThunder/) |
| Ext-WoT | World of Tanks replays | [3DHeat-Ext-WoT](https://github.com/Holdi601/3DHeat-Ext-WoT) | [docs](https://holdi601.github.io/3DHeat-Ext-WoT/) |
| Ext-WoWs | World of Warships replays | [3DHeat-Ext-WoWs](https://github.com/Holdi601/3DHeat-Ext-WoWs) | [docs](https://holdi601.github.io/3DHeat-Ext-WoWs/) |
| Ext-Squad | Squad server demos | [3DHeat-Ext-Squad](https://github.com/Holdi601/3DHeat-Ext-Squad) | [docs](https://holdi601.github.io/3DHeat-Ext-Squad/) |
| Ext-DCS | DCS World maps as 3D levels | [3DHeat-Ext-DCS](https://github.com/Holdi601/3DHeat-Ext-DCS) | [docs](https://holdi601.github.io/3DHeat-Ext-DCS/) |
| Ext-IL2 | IL-2 Sturmovik maps as 3D levels | [3DHeat-Ext-IL2](https://github.com/Holdi601/3DHeat-Ext-IL2) | [docs](https://holdi601.github.io/3DHeat-Ext-IL2/) |
| Ext-Dota | the Dota 2 map as a 3D level, and Dota 2 replays | [3DHeat-Ext-Dota](https://github.com/Holdi601/3DHeat-Ext-Dota) | [docs](https://holdi601.github.io/3DHeat-Ext-Dota/) |
| Ext-Riot | League of Legends and VALORANT replays (what they carry unencrypted) | [3DHeat-Ext-Riot](https://github.com/Holdi601/3DHeat-Ext-Riot) | [docs](https://holdi601.github.io/3DHeat-Ext-Riot/) |
| Ext-Forza | Forza courses, races and cars from your own install | [3DHeat-Ext-Forza](https://github.com/Holdi601/3DHeat-Ext-Forza) | [docs](https://holdi601.github.io/3DHeat-Ext-Forza/) |
| Ext-Battlefield | Battlefield levels (Frostbite) as 3D levels | [3DHeat-Ext-Battlefield](https://github.com/Holdi601/3DHeat-Ext-Battlefield) | [docs](https://holdi601.github.io/3DHeat-Ext-Battlefield/) |
| Ext-BeamNG | BeamNG.drive courses | [3DHeat-Ext-BeamNG](https://github.com/Holdi601/3DHeat-Ext-BeamNG) | [docs](https://holdi601.github.io/3DHeat-Ext-BeamNG/) |
| Ext-ACRally | Assetto Corsa Rally stages as courses | [3DHeat-Ext-ACRally](https://github.com/Holdi601/3DHeat-Ext-ACRally) | [docs](https://holdi601.github.io/3DHeat-Ext-ACRally/) |
| Ext-Reforger | Arma Reforger worlds (Enfusion) as 3D levels | [3DHeat-Ext-Reforger](https://github.com/Holdi601/3DHeat-Ext-Reforger) | [docs](https://holdi601.github.io/3DHeat-Ext-Reforger/) |
| Ext-R6 | Rainbow Six Siege match replays | [3DHeat-Ext-R6](https://github.com/Holdi601/3DHeat-Ext-R6) | [docs](https://holdi601.github.io/3DHeat-Ext-R6/) |
