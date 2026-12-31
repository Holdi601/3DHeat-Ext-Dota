# Changelog

## 0.16.0

- **See what every hero does.** When a cast starts and whether it is broken off, how long a channel is held, every
  attack, and stuns, silences and other states. Convert older matches again to get it.
- **Rocks, cliffs and props have their real colours.** Many were white or grey. Extract the map again to get this.
- **The map stays smooth from far away and exact close up.** You see the same map, only drawn faster.
- **Every conversion tells you whether it is complete.** It looks for missing players, impossible positions, missing
  kills and a missing end, and says what is not right.
- **Converted matches show up in the Library by themselves.** A folder you chose yourself stays as it is, and
  matches converted before stay where they are.
- **Coming from 0.14.0 or older:** updating inside the old program does not work on Windows. Close it, click the
  file that ends in `windows-x64.zip` under **Assets** on this page, unpack it into a new folder and start it from
  there. Your settings stay. You do this only once: after that, updates install themselves. If you use the 3DHeat
  app, it updates its tools for you.

### Details

- Replays: what each hero does, as the replay itself records it, as rows of the match table: when a cast begins and
  whether it is broken off (`cast_start`, `cast_stop`), how long a channel is held (`channel_end`), every swing and shot
  (`attack`, `attack_stop`), the hero's states from the game's own flags (`status`, `status_end`: stunned, silenced,
  rooted, hexed, disarmed, invisible, immune ...), another form (`transform`), and what abilities put into the world
  (`ability_object`, `ability_object_end`: projectiles with their way, the places of effects). What names no ability is
  counted in the match document (`doing.unnamed`) and left out. Files converted before have none of it: convert again.
- Replays: which cast an order belongs to is read from the order's own ability; matching by time is the fallback.
- `catalog`: each ability's area (`area`: a circle, a line or a cone, with `keys` naming the game's values it is from)
  and its projectile speed. An ability whose values leave open which length is meant has none.
- `models`: casts whose animation the scripts do not name, or name one the model does not have (Pudge's hook, ten of
  Invoker's spells, Io, Slark, Gyrocopter ...: 49 casts of 26 heroes), by the model's own names for them.

- Every conversion checks itself: are all people of the replay there, inside the map, moving at a plausible speed,
  for the whole length, with their kills and the winner? The answer, `good` or `incomplete` with the reason, is in the
  table's footer (`heat3d_check`), in the match document (`selfCheck.check`) and on one `HEAT3D_CHECK` line per file
  (https://github.com/Holdi601/3DHeat/blob/main/docs/converters.md#the-verdict).
- Who won is on every row: `won`, `matchWon`, `round`, `roundEndReason`.
- Detail steps for maps: after the textured map is written its structures are cut into cells, each a placed kind
  whose finest shape is the map exactly as before and whose coarser shapes (about 1/4, 1/16, 1/64 of the triangles)
  are drawn with distance (3DHeat-GameFiles 1.7.0 `lod-steps`, now a dependency). 3DHeat's Level detail has real
  steps: Full is the map as before, triangle for triangle. `level --no-lod-steps` keeps one mesh. The collision scene
  is unchanged; maps written before keep working (not outdated), `python -m heat3d_gamefiles lod-steps <map.glb>`
  gives them steps.
- A check for new maps reads a game's item lists and hashes its big archives again only when the game or the tool changed,
  and no longer holds the PC up while it runs.
- Converted matches go to the 3DHeat library's own folder for the game by default, so they show up in the Library by
  themselves. Matches converted before stay where they are.
- Everything since 0.14.0 is in this version too; the changes of 0.15.0 are listed in `CHANGELOG.md`.

## 0.15.0

- `level`: rocks, bones, cliffs and other props in the colour the map gives each placement. The world nodes'
  tints (`m_vTintColor`: one per draw call of a merged mesh, one per placed copy of a model, matched by its
  origin), which the glTF export leaves out, are read from the map's world nodes and written as the parts' vertex
  colour, which the material says multiplies its image (`extras.tintByVertexColor`): one image per material however
  many tints. Before, materials the map tints were drawn in their white or grey base. Levels made before 0.15.0
  count as outdated.
- A tint mask resized to its colour image keeps its weight where its alpha is 0 or low: each channel is
  resized on its own (Pillow weights an RGBA picture's colour by its alpha, which dropped the tint there).
- An extract that writes an empty or broken .glb (or any other empty file) is no longer recorded as
  installed: the map fails with "<file>: empty or broken glTF, not installed", and the status shows such a
  file already in the levels folder as `changed`, so the program offers to extract it again.

## 0.14.0

- `level` writes each tree model once, instanced (glTF `EXT_mesh_gpu_instancing`, node `plants:<model>`): the
  model's own mesh in its materials' colours, its turned outline as the far level, every tree standing it one
  instance. The viewer draws trees in the plants pass and picks the shape by distance; **Level detail: Full** shows
  every tree in its model's shape. `--tree-outlines` keeps the outlines in one part (`structure:tree`) as before.
- `level --detail` defaults to 0: buildings keep every triangle of their models. `--detail 8` thins them as before.
- `level`: the terrain blends its painted layers per pixel, as the game does, instead of drawing each triangle in the
  layer that wins at its corners (hard steps along the triangles). Every corner keeps each layer's share
  (`_LAYER_WEIGHTS`, four bytes adding up to 255) and the material lists its layers (`extras.layers`: slot, texture,
  colour, and the map from the piece's UV to the layer's own scale and turn). The triangle's own texture stays the
  winning layer, for viewers that do not blend.
- `level`: the terrain's layers 2 and 3 are drawn in their own textures. Source2Viewer's export leaves their colour
  textures out; they are now read from the game's own files, as the normal maps already were.

## 0.13.0

Who is it, and what is it doing: the model pack holds what 3DHeat needs to move a hero as the game does.

- `models`: every hero and unit has its skeleton in its `.glb` (joints with the game's bone names, up to four joints a
  vertex, on every level of detail) and its animations in `<unit>.clips.glb`: `idle`, `run`, `attack`, `stun`, `death`,
  `cast:<ability>` and `channel:<ability>`, as the hero's scripts name them (`AbilityCastAnimation`,
  `AbilityChannelAnimation`). The index says how long each lasts, whether it loops, when the blow or the spell goes off
  (`eventAt`, the game's attack and cast point), how fast a run travels (`speed`) and which move only part of the body
  (`layer`). An ability without an animation in the game has no clip. `--fps` sets the keys per second (15).
- `replay`: the table's hints name the map (`map: "dota"`), so 3DHeat puts the match on its level by itself.
- `models`: each ability's icon (`icons` in the index) and a portrait of each unit, drawn here from its own model.
- `models`: a hero's weapon is a part of its own (the last `hull.<n>`, `piece: weapon`). Tiny stands without the tree
  he only gets from an ability.
- `models`: an item's own bones (a cape's, a quiver's) hang on the hero in his idle pose; they stayed where they are in
  the bind pose. The idle is never one that needs an injury or an item.
- `models`: the index says how a unit's death ends (`end`: `lies`, `stands`, `sinks` or `falls`, with `endAway`, how far
  the body then is from the unit), so a viewer can lay the body down where the game breaks it up or lets it vanish.
- `models`: glowing marks a hero's material adds over its colour (`F_DETAIL`) are in the colour texture.
- `models`: a skeleton without a neck bone gets a `neck` in its `rig`, between the shoulders.
- `models`: a part the game hides by scaling its joint to nothing stays tiny instead, so its joints can be moved; a unit
  that fails is named and no longer ends the run.
- `models`: icons for every ability and item the game has a picture for, a plain sign for the rest (also as `icons._sign`, for a cast no list names), and `iconKinds`
  (`item`, `toggle`, `map`); a unit's `look.rim`, the light its material adds along its outline.
- `models`: units with a material that found no texture, and units in nearly one colour, are named at the end.

## 0.12.0

- Each `ability` row says where the ability was aimed and at whom: `toX`, `toY`, `toZ`, `target`, and `orderTime`, when the player
  ordered it. `toFrom` and `targetFrom` say how that is known: `recorded` (the combat log says it) or `paired` (it stands in the
  player's order, and which order belongs to the cast is worked out). A cast without a fitting order leaves them empty.
- The summary counts them: `casts` with `casts`, `paired` and `points`.
- The catalogue lists an ability's `radius` per level where its values leave no doubt which one it is; with several radii all are in `radii`.

## 0.11.0

- Every match is named by what it is: `<Map>/<Map>_<Mode>_<Type>[_<Event>-<Year>][_<TeamA>-vs-<TeamB>]_[<date>-]<id>`, for example
  `Dota/Dota_All-Draft_Ranked_2026-11-20-8447807379.parquet`. Sorted by name, the matches that belong together
  stand together, so a group is picked and loaded in one go. `_` stands only between the fields; what a file does not say is
  `unknown-mode` or `unknown-type`, never a guess; event and teams are there only when the file names them.
- Matches converted by 0.10.0 stay up to date in the 3DHeat Library: they hold the same, only their names are older.

## 0.10.0

- `models`: each hero and unit with a person's skeleton gets a `rig` in `model-pack.json`: the joint centres (pelvis,
  spine, neck, head, hips, knees, ankles, shoulders, elbows, wrists) of the pose its `.glb` is written in, in the
  pack's figure frame, with the pose's name (the idle animation, or `tpose`/`apose` for a model without one) and the
  game's bone each joint comes from. The viewer bends people at their own joints with it. A skeleton that is not a
  person's (beasts, buildings, wards) or whose sides come out mirrored gets none (`rig.py`).

## 0.9.2

- Replays: `unitName` is filled on real replays. 0.9.1 looked it up in a `UnitNames` string table that real replays
  do not have, so the column came out empty on every match. The units send `m_iUnitNameIndex`, their place on the
  game's unit list (the heroes in `npc_heroes.txt` order, then `npc_units.txt`); that list is now read from the Dota 2
  install (read only), or from a file written with the new `heat3d-dota-replay units` (`convert --units`, or
  `HEAT3D_DOTA_UNITS`) on a machine without the game. A replay of an older patch, whose list differs by units added
  or removed since, is placed on the list by each unit's model (`CBodyComponent.m_hModel`, the game's MurmurHash64B
  of the model's name), keeping the list's order. Measured on three league replays (2025, 2026): every lane, neutral
  and siege creep row named. The match document's `unitNames` says which list was used and how many rows were named.

## 0.9.1

- Replays: the units table has a `unitName` column, what each unit is (`npc_dota_creep_goodguys_ranged`,
  `npc_dota_neutral_kobold`), from the replay's `UnitNames` string table. The entity's own name (`name`) says only
  `npc_dota_creep_lane` or `npc_dota_creep_neutral` for every creep, so 3DHeat could not tell a ranged creep from a
  melee one or one neutral camp from another.
- `level` and `models`: a noisy surface map no longer fails the whole map or model pack ("Suspension not allowed
  here"). An optimized JPEG had to fit Pillow's buffer of about one byte per pixel, and a noisy normal or
  metal/roughness map at quality 90 without chroma subsampling can be bigger; it is now saved again with room for the
  raw pixels.

## 0.9.0

Surface maps: the map and the heroes catch the light as in the game.

- `level` and `models`: where a material has them, its normal map as glTF `normalTexture` (tangent space, green up -
  Source2Viewer's decoding, checked on the game's maps, needs no flip; `g_flBumpStrength` is its `scale`; the
  terrain's layers each with their own `g_tNormal<n>`) and a metal/roughness map (`metallicRoughnessTexture`: blue
  the metal from the blue of a hero's `g_tMasks1`, green a roughness approximated from the game's Blinn-Phong
  specular - a hero's specular mask and exponent in `g_tMasks2`, the world's specular mask `g_tSpecular` times
  `g_flSpecularIntensity`). What is the same over the whole surface is written as `roughnessFactor` /
  `metallicFactor` instead of an image; flat normal maps are left out. JPEG quality 90 without chroma subsampling
  (which would mix the channels and bend the slopes).
- The level: up to 256 px per map image (about +5 MB, 2 %). Models: up to 512 px on the finest level only; the
  coarser levels carry the constants. The masks and specular maps, which Source2Viewer's glTF export leaves out,
  are read straight from the game's packages.
- Level format (`extras.heat3dLevelFormat`) 3, model pack format 4: levels and packs written by an older version
  are re-made (`output_version` 0.9.0).

## 0.8.0

The map and the model pack in the game's materials.

- `level`: the map as the game draws it - the world's render meshes (terrain, cliffs, props, foliage, water) in
  their base colour textures, read from each material's own parameters (`g_tColor` times `g_vColorTint`, through
  its tint mask), shrunk to 512 px, JPEG (PNG where alpha is cut out), stored once. The terrain's four painted
  layers (`multiblend`) put each triangle in the layer that wins it, each in its own texture, the true blend in
  the vertex colour. Foliage is alpha-tested (glTF `MASK`), the buildings are in their materials, the trees' turned
  solids in their crown and trunk colours. Every primitive carries the material's colour as `COLOR_0` (sRGB).
  Additive effects, decals tinted per placement and the black void are left out. Over 5 million triangles the
  biggest props are thinned (foliage by whole cards). The collision mesh is kept as before in a second glTF scene
  named `collision`; `--collision-only` writes the level as before.
- The level is bigger: about 270 MB (before 59 MB). A level written by an older version shows as outdated in the
  app (`output_version` 0.8.0).
- `models`: every hero, unit and building in its materials (default items as before): one primitive per material
  with its base colour texture (up to 1024 px, the same image on all three levels of detail) and the material's
  colour as `COLOR_0`. Materials flagged alpha-tested whose texture cuts nothing out are opaque (JPEG). The pack's
  format (3) is part of every unit's key, so `models` rewrites an older pack by itself.
- Source2Viewer is run with `--gltf_export_materials` (and `--game`, for the shared materials); Pillow and scipy are
  new dependencies.

## 0.7.0

The model pack as the game shows it: each model's own levels of detail, nothing cut down.

- `lod0` is the model's finest level whole, with all its default items (was simplified to 6,000 triangles);
  `lod1` the model's own next level, read from the decompiled model's mesh files and posed by the same skeleton;
  `lod2` its next level with at least 600 triangles. Only a level the model lacks is simplified from the one
  before, to about a third (no fewer than 600 triangles). A part over 65,000 vertices is split (`hull`, `hull.2`).
- The idle pose is the model's own idle (its `ACT_DOTA_IDLE` animation, e.g. `pudge_idle_anim`): many heroes stood
  in their bind pose before.
- No default item is left out any more: items sit on the hero's bones as in the game (Pudge's hook was dropped as
  "lying on the ground" in the bind pose). A body group shows its first choice only, as the game does.
- A pack-wide `scale` in `model-pack.json` (set by hand) is kept when the pack is written again.
- Source2Viewer runs hidden and at below-normal priority.

## 0.6.0

- Every replay row says which side of the map its team plays (`mapSide` 1 for Radiant, 2 for Dire,
  `mapSideFrom` `declared`): the same team assignment in Excel, Python or 3DHeat.
- Both replay tables, the heroes' and the units', carry the two columns; rows of no team (neutral creeps)
  get `mapSide` 0 and `unknown`. The team column stays as it was. The rule is the one every 3DHeat replay
  reader uses ([map sides](https://github.com/Holdi601/3DHeat/blob/main/docs/map-side.md)).
- The match document's `selfCheck.mapSide`: rows per side and the teams on each side, per table.

## 0.5.0

Map and replays in one program, heat3d-dota (was heat3d-dota-maps and 3DHeat-Ext-DotaReplay).

- One standalone program, `heat3d-dota` (release files `heat3d-dota-<version>-<platform>.zip|tar.gz`, with
  `heat3d-dota/heat3d-dota[.exe]` inside): the map, its layouts, the catalogue and the model pack as before,
  and the replays of 3DHeat-Ext-DotaReplay 0.3.0 - `heat3d-dota convert <replay>... -o <folder>`,
  `heat3d-dota info <replay> --json`, and a "Convert replays" job in the window.
- The commands keep their names: `heat3d-dota-maps` and `heat3d-dota-replay` (pip installs both, and
  `heat3d-dota`; the standalone program runs them as `heat3d-dota heat3d-dota-maps ...`,
  `heat3d-dota heat3d-dota-replay ...`). Their options and outputs are unchanged: maps exported by an
  earlier version stay up to date, converted matches stay valid.
- The settings of the two old programs (the Dota 2 folder chosen, the jobs' folders, automatic updates, the
  look) are taken over once, when `heat3d-dota` has none of its own yet; the old files stay.
- `plugin.json` at the top of the repository and in each release file, with the program's icon
  (`icon-64.png`): what 3DHeat's manager reads to know what the program does and how to call it.
- Docs: one site for both - the replays' pages (Finding replays, Converting) beside the map's, the home,
  terms and first-run pages for both, the command reference for both commands.
- New content is noticed, not only new maps: the catalogue and the model pack are content entries of the
  install (`status --json` lists them with their state), and the catalogue's items the install holds are
  compared with the ones already written, so a game update that brings a hero, item or ability says so.
- `check-new [--json] [--auto-extract]`: the unattended check (skipped while the game runs or updates, at low
  priority, no window) writes `<levels>/.heat3d-status/<tool>.json`; `--auto-extract` takes only what is new
  and replaces nothing. `extract --content` and `extract content:<id>` extract the catalogue or the model pack.
- Abilities in the catalogue: every hero's abilities (from its own script) and the units' and shared ones
  (`npc_abilities.txt`), each with its English name, who has it, whether it is an ultimate, its behaviour,
  damage type and its cooldown, mana cost, cast range, cast point and charges per level.
- The catalogue reads the game's package itself (no Source2Viewer needed for it; Source2Viewer stays the
  fallback), so it and the new-item check are fast.
- Only maps to play are listed: `dota` (its seasonal terrains named in its note) and any map a game update
  adds under a new name. The old map versions kept for replays (`dota_683` ...), the terrains, tutorials,
  tests, the hero loadout, film and VR sets and the asset libraries are no longer reported as new maps.
- `models --only <ids>` keeps the pack's other models in its index (it wrote an index of just those).
- Maps extracted before the extract record (`.heat3d-extract.json`) existed are no longer all called
  outdated: when every output is newer than the game files it was made from it counts as current
  (`"untracked": true` in `status --json`, not recorded), otherwise outdated. A game file rewritten
  within the same second as its record is compared by its content.

## 0.4.0

- Its own icon: the 3DHeat cube with a text badge for its game (letters in 3DHeat's colours), as the
  program, window, taskbar and docs icon.
- A new window: the 3DHeat look in dark and light (follows the system, switchable), the logo and
  icon, sharp at any display scaling. Four steps: find the game (each requirement with its fix),
  choose (maps ticked when there is something to do, filters, search; jobs with their fields
  inline), work (progress, time left, cancel), done (open in 3DHeat, open the output folder, and
  for a failure what went wrong and what to do, copy details, report a problem).
- No console window on Windows: the program is a window program. From a terminal it still prints
  as before; `heat3d-dota-maps-cli.cmd` beside it waits for it in a terminal and passes its exit code.
- The update offer in the same look: Update now / Later / Skip this version, and "Update
  automatically" from the dialog.
- CI draws every page and dialog of the window (on Linux under a virtual display) and checks the
  Windows build is a window program.

## 0.3.0

- A standalone program for Windows, Linux and macOS (no Python needed), built by CI with a `SHA256SUMS` file.
  Without arguments it opens a window: what is found and what is missing (install, Source2Viewer-CLI, disk space),
  the levels folder, the install's maps as new / changed by a game update / exported by an older version / up to
  date, export of the picked ones one at a time (`dota/<map>.glb` and its layouts), the catalogue, the model pack,
  and updates.
- Each exported map is recorded in `<levels>/dota/.heat3d-extract.json` (extractor version, game build, size and
  SHA-256 of its `.vpk`), so maps a game update adds are found and only those exported: `status --json`,
  `extract --new` / `--changed` / `--outdated` / `<map>...`, `--progress-json`.
- Updates ask first (update now / later / skip this version) unless automatic updates were chosen
  (`--auto-update`, the window's checkbox, or `HEAT3D_AUTO_UPDATE=1`).
- The install is also found in Steam libraries on Linux (native, flatpak, Steam Deck) and macOS; Source2Viewer-CLI
  also next to the standalone program.

## 0.2.0

- `layouts`: towers, barracks, ancients, fountains, outposts, shrines and the heroes', couriers', creeps' and
  neutrals' spawns as `<map>.layouts.json` beside the level. Docs: [Level](docs/level.md#towers-bases-and-spawns-layouts).
- `catalog`: heroes, units and items with names, roles, abilities and numbers
  (`catalog.json`, format `3dheat-catalog`).
- `models`: hero and unit models as a local model pack for the viewer, posed
  at their idle, three levels of detail (`model-pack.json` + one `.glb` each).

## 0.1.0

- First version, moved out of the 3DHeat Watcher (its `dota-map` command now
  runs this tool): the Dota 2 map from your own install as a 3DHeat level -
  ground, cliffs, water, trees and buildings in the Watcher's Dota tables'
  frame, read through Source2Viewer's CLI. `list` says where Dota 2 and
  Source2Viewer are and which maps are installed; Source2Viewer is also found
  unzipped in the current folder or this tool's folder.
- Installs with one pip line from the release zip, no Git needed; a pip install knows its version and updates itself with pip when a newer release is out.
- README: a quick start for new users.

## Docs

Where each feature is documented
([holdi601.github.io/3DHeat-Ext-Dota](https://holdi601.github.io/3DHeat-Ext-Dota/)):

| Feature | Page |
|---|---|
| Installing, Source2Viewer, a first run | [Before you start](docs/before-you-start.md) |
| Finding the install and the CLI (`list`, `--game`, `--source2viewer`, `HEAT3D_SOURCE2VIEWER`) | [Finding things: list](docs/list.md) |
| Building a level (`level` and its options), its parts, how it was checked, loading it in the viewer | [Building a level: level](docs/level.md) |
| Valve's map, Source2Viewer's licence | [Terms and licence](docs/terms.md) |
| Every option and part name, generated | [Command reference](docs/cli-reference.md) |
| Release checklist for the docs | [Maintaining these docs](docs/maintaining.md) |
