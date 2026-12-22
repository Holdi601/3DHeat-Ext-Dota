---
title: "Building a level: level"
nav_order: 3
---

# Building a level: `level`

```bash
heat3d-dota-maps level [<map>] -o <file.glb> [--game FOLDER] [--source2viewer EXE] [--detail UNITS] [--tree-outlines]
```

writes the Dota 2 map as level geometry for the 3DHeat viewer: the ground, the
cliffs, the water, every tree and the buildings, in the frame and units the
[Dota 2 replay tables](https://holdi601.github.io/3DHeat-Watcher/game-dota-replays.html)
of the 3DHeat Watcher are drawn in. Code:
[`heat3d_ext_dota/dota_map.py`](https://github.com/Holdi601/3DHeat-Ext-Dota/blob/main/heat3d_ext_dota/dota_map.py).

| Option | Does |
|---|---|
| `<map>` | the map's name as [`list`](list.md) prints it (default `dota`, the normal map), or the path to a map's `.vpk` |
| `-o`, `--out FILE` | the `.glb` to write (required); its folder is made when missing |
| `--game FOLDER` | the `dota 2 beta` folder or its `game\dota` folder, when Dota 2 is in no Steam library |
| `--source2viewer EXE` | Source2Viewer's CLI, when it is not found on its own ([list](list.md) says where it looks) |
| `--detail UNITS` | the buildings' vertex clustering cell in game units (default 0: every triangle; 8 thins them as before 0.14.0) |
| `--tree-outlines` | trees as their turned outlines melted into one part `structure:tree`, as before 0.14.0 |
| `--collision-only` | the level as before 0.8.0: the collision mesh, trees and buildings, untextured |

## In the game's textures (since 0.8.0)

The level's first glTF scene - what the viewer draws - is the map as the game
draws it. Source2Viewer exports `maps/<map>/world.vwrld_c` with
`--gltf_export_materials` and `--game <dota>\gameinfo.gi`: the render meshes,
every texture as a PNG, and each material's own parameters in the glTF
material's `extras.vmat`. From those
([`heat3d_ext_dota/s2tex.py`](https://github.com/Holdi601/3DHeat-Ext-Dota/blob/main/heat3d_ext_dota/s2tex.py)):

- **Base colour**: the material's colour texture (`g_tColor`) times its tint
  (`g_vColorTint`, through `g_tTintMask` where it has `F_TINT_MASK`), at most
  512 px, JPEG quality 85 (PNG where alpha is cut out), stored once.
  Foliage the map tints per prop, white in its texture, is drawn leaf green.
- **The terrain** (`multiblend`, four layers painted per vertex: `TEXCOORD1`
  holds the amounts of layers 1-3 over layer 0): every corner keeps the
  share of each layer (`_LAYER_WEIGHTS`, four bytes that add up to 255, one
  per layer), and the material lists its layers (`extras.layers`: slot,
  texture, colour and the map from the piece's `TEXCOORD_0` to the layer's
  own scale and turn, `g_flTexCoordScale<n>`, `g_flTexCoordRotate<n>`), so
  the viewer blends them per pixel as the game does. Each triangle's own
  texture is still the layer that wins at its corners, for viewers that do
  not blend; the true blend of the four, times the painted tint
  (`TEXCOORD3`), is in the vertex colour. A layer's texture the export
  leaves out (`g_tColor2`, `g_tColor3`, ...) is read from the game's own
  files.
- **Alpha**: `F_ALPHA_TEST` with alpha in the texture is glTF `MASK` at
  `g_flAlphaTestReference`; decals `MASK` lifted 1/2 unit off their surface.
  Additive effects, decals tinted per placement and the black void are left
  out. Water is `water:<material>`, in its colour.
- **Buildings**: their models' materials, put onto the thinned building by
  the nearest triangle of the full model. **Trees**: each tree model once,
  instanced (glTF `EXT_mesh_gpu_instancing`, node `plants:<model>`): the
  model's own mesh, every corner in the colour of its face's material, with
  its turned solid as the coarser level (`extras.lods`); every tree standing
  that model is one instance. The game gives no switching distance, so there
  is no `extras.lodDistances` and the viewer picks the shape by the pixels a
  tree covers; **Level detail: Full** draws every tree in its model's shape.
  A mirrored tree (a negative scale) goes to a kind of its own,
  `plants:<model> mirrored`. With `--tree-outlines`, the turned solids melted
  into `structure:tree` as before 0.14.0.
- Every primitive carries `COLOR_0` (sRGB, unsigned bytes): the material's
  colour, which a far or untextured draw shows.
- Over 5 million triangles, the biggest props (more than 20,000 triangles,
  not terrain) lose the same share: foliage whole cards at a time, solid
  props by quadric simplification with their texture positions taken from the
  nearest original triangle.
- **Surface maps** (since 0.9.0): the normal map (`g_tNormal`, the terrain
  layers' `g_tNormal<n>`) as glTF `normalTexture` (tangent space; Source2Viewer
  decodes it with green pointing to the image's top, glTF's convention, so it
  is kept as it is; `g_flBumpStrength` is its `scale`), and a
  `metallicRoughnessTexture` whose green is a roughness approximated from the
  game's specular: the world's mask `g_tSpecular` (red) times
  `g_flSpecularIntensity` (roughness = 1 - 0.9 x mask x intensity, at least
  0.45), the heroes' and buildings' `g_tMasks2` (red the mask, alpha the
  exponent times `g_flSpecularExponent`, turned into its GGX roughness), with
  the metal in blue (the blue of `g_tMasks1`). At most 256 px, JPEG quality 90
  without chroma subsampling. Flat normal maps are left out; what does not
  vary is written as `roughnessFactor` / `metallicFactor`. The masks and
  specular maps, which the glTF export leaves out, are read straight from the
  game's packages.
- The collision mesh, split as below, is the second scene, named
  `collision`; the asset's `extras.heat3dLevelFormat` is 3 (2 in 0.8.0,
  without surface maps).

## Loading it in the viewer

Load the `.glb` in the viewer's **Background / level** panel (**3D model…**)
under a Dota table and the heroes' heat lies on the lanes, the towers on their
towers. The viewer knows the file by its parts and keeps it in its
[level library](https://holdi601.github.io/3DHeat/level-library.html); from then
on its **Dota 2 map** button loads this 3D map instead of OpenDota's drawing.

Nothing of the game is in this tool or downloaded by it: the map comes out of
your own install, and the file it writes stays on your machine
([Terms](terms.md)).

## Towers, bases and spawns (layouts)

`heat3d-dota-maps layouts -o <folder>` writes `dota.layouts.json` beside the
level from the same entities: towers, barracks and the ancients by side, the
fountains as each side's base, outposts, shrines, lotus pools, twin gates,
Roshan's and the runes' spots, and where heroes, couriers, lane creeps and
neutral camps spawn. The viewer draws them on the map (Objectives panel,
Tactics board); Radiant is team 1, Dire team 2.

## How it is made

1. **The collision mesh.** Source2Viewer exports the map's
   `maps/<map>/world_physics.vmdl_c` from `maps/<map>.vpk` as glTF. Its groups
   are named by surface. Groups named `clip` (the invisible walls) or `sky` are
   dropped. Groups named `water`, `slime` or `window` are **water**: the river
   and the ponds are `water_slime`, the narrow streams through the jungle are
   `window`; on a replay, heroes stand 10 to 16 units under the first and a few
   units under the second. Only their upward faces are kept. Everything else is the
   terrain, split face by face: a face whose normal points up by at least 0.7
   (slopes up to about 45 degrees) is **ground**, the rest - cliff faces, the
   map's walls - is **structure**.
2. **The entities.** Source2Viewer decompiles the map's entity lumps
   (`maps/<map>/entities/*.vents_c`) to text: blocks headed `====<n>====`, one
   `key value` per line. The lumps used are `default_ents` and each world layer
   an `info_world_layer` entity there shows at the start (spawn flag 1) - the
   two bases' layers. The layers that start hidden hold what appears when a
   base falls and are left out.
3. **What is drawn.** Trees (`ent_dota_tree`) and the buildings: towers,
   barracks, the ancients (`npc_dota_fort`), the fillers (`npc_dota_building`),
   outposts, fountains, the wisdom shrines, lotus pools, twin gates, watchers
   (`npc_dota_lantern`) and neutral item stashes. Shops (a shopkeeper is a
   character), the hall of fame, banners, lights and particles are not.
4. **The models.** Every model these entities name is exported from
   `game\dota\pak01_dir.vpk` in one Source2Viewer run. A model's meshes that are
   another state of the same thing - a cut tree's stump, the close-up shown in
   the inspector, rubble - are left out by name (`stump`, `inspector`,
   `destruction`).
5. **Buildings** are their model's own mesh, thinned by **vertex clustering**:
   every point moves to the mean of the points in its `--detail`-sized cube
   (`--detail 8`: about a third of a hero's width), and triangles that
   collapse or repeat go. The default, 0, keeps every triangle.
6. **Trees** are each model's outline as a low turned solid: its height in five
   bands, each a six-sided ring as wide as most of the model's points at that
   height (the 90th percentile of their distance from the trunk's axis), closed
   at the bottom and pointed at the top - 60 triangles, the model's true height
   and width. A pine comes out a cone, an oak a ball on a stem. In the
   textured level it is the far level of the tree's own mesh, which is drawn
   close up (instanced, so 2,000-odd trees cost one model each).
7. **Placed** as the game places them: scaled by `scales`, turned by `angles`
   (Source's pitch, yaw, roll in degrees), moved to `origin`.
8. **Into the viewer's frame.** Source2Viewer writes glTF in metres, Y up: the
   game's (Y, Z, X) times 0.0254. That is undone, and every point written as
   (X, Z, -Y) of the game: Y up, the game's Y negated - the frame the Dota tables
   are drawn in through their `heat3d` hints (`up: z`, `flipY: true`, scale 1).
   A rotation, not a mirror.

## The file

A glTF 2.0 binary like the 3DHeat CS2 tool's (see its map export page): one
node and one mesh per part at the root, no transforms, flat-shaded (a vertex
per triangle corner carrying its triangle's normal), `uint32` indices, no
materials, textures or UVs, `asset.generator` `heat3d_ext_dota`, units the game's.

| Part | What |
|---|---|
| `ground:terrain` | the walkable ground |
| `structure:terrain` | cliff faces and the map's walls |
| `water:water_slime`, `water:window` | the river and ponds; the jungle streams |
| `structure:tree` | every tree standing at the start |
| `structure:tower`, `structure:barracks`, `structure:ancient`, `structure:filler`, `structure:outpost`, `structure:fountain`, `structure:shrine`, `structure:lotus_pool`, `structure:twin_gate`, `structure:watcher`, `structure:neutral_stash` | the buildings, by kind |

The `ground:` / `structure:` / `water:` prefix is how all 3DHeat level
exporters tell the viewer what a part is; it takes them at their word. Because
the units are the game's (about an inch each), another glTF viewer shows the map
about 39 times too large; in 3DHeat it lies exactly under the table.

What it prints, on an example run (the numbers depend on the map's version):

```text
reading dota.vpk: collision mesh and entities
reading 30 models from pak01_dir.vpk
dota.glb: dota, 700,000 triangles (230,000 ground) in 16 parts; 2,400 trees, 70 buildings
```

The first two lines go to the error stream, the last to the output. A model
Source2Viewer could not find is left out and named at the end of the last line
(`; 1 model(s) not found, left out: ...`). Errors print `heat3d-dota-maps: <why>`: Dota 2, the map or Source2Viewer not
found exit with code 2, Source2Viewer failing with code 1.

## How it was checked

On a public match's replay converted by the 3DHeat Watcher (patch 7.40) and the map of
the installed game:

- every hero position sample looked straight down for the highest ground face
  at most 64 units above its feet finds ground, the median height above it is
  0 units, and 99.5 % are within 16 units; with the map mirrored (Y not
  negated) only about half find ground and the rest float or sink by a cliff's
  height;
- the 22 towers, 12 barracks, 2 ancients, 14 fillers, 2 outposts, 2 fountains
  and 10 watchers the replay's unit table places stand on the map's entities of
  the same kind to within 0.02 units, horizontally and in height;
- every tree's foot is on the ground.

The tests ([`tests/test_dota_map.py`](https://github.com/Holdi601/3DHeat-Ext-Dota/blob/main/tests/test_dota_map.py)) check the lump reader, the frames, the
terrain split, the tree outlines and clustering, the placement, and the whole
export with Source2Viewer played by a stand-in - on made-up data only.

## What it does not do

- No textures or colours: the viewer shades the level its own way.
- No trees cut or buildings destroyed during a match: the map as it starts.
- Event and custom maps are untested; their entity classes may differ.
- The props that only decorate (rocks, fences, banners) are in it only as far
  as they are part of the collision mesh.
