---
title: Catalogue and models
nav_order: 4
---

# Catalogue and models: `catalog`, `models`

```
heat3d-dota-maps catalog      # heroes, units, items, abilities: $HEAT3D_LEVELS/dota/catalog.json
heat3d-dota-maps models       # hero and unit models: $HEAT3D_LEVELS/model-packs/dota/
```

Without `HEAT3D_LEVELS` both write into the current folder; `-o` names
another place. Both need Dota 2; `models` needs Source2Viewer's CLI too, as
`level` does (`catalog` reads the game's package itself).

**`catalog`** reads the hero scripts (`scripts/npc/heroes/`), the units
(`npc_units.txt`), the items (`items.txt`), the abilities (each hero's own, and
`npc_abilities.txt`) and the English names. It writes each hero with its
attribute, attack type, roles, abilities and base numbers, each unit with its
group (creep, neutral, building, summon, ward, courier) and numbers, each shop
item with its cost, and each ability with its name, who has it, whether it is
an ultimate, and its cooldown, mana cost and cast range per level. The viewer
uses it to name, group and filter what a match holds.

**`models`** exports each hero (with its default items) and each unit that
has a model, poses it at the first frame of its idle animation and writes one
`.glb` per unit with a `model-pack.json` index. The viewer then draws these
models in place of its own figures. `--only axe pudge` builds just those and
keeps the others in the index.

Since 0.10.0 each hero and unit whose skeleton is a person's has a `rig` in
`model-pack.json`: the joint centres (pelvis, spine, neck, head, hips, knees,
ankles, shoulders, elbows, wrists) of the pose its `.glb` is written in, in the
pack's figure frame (x forward, y up, z right), the pose's name (its idle
animation, or `tpose`/`apose` where the model has none) and the game's bone
each joint comes from. The viewer bends the figure at these joints. A
skeleton that is not a person's (beasts, riders on mounts, heroes without
legs) gets none.

Since 0.8.0 every model is in its materials: each part is one glTF primitive
per material, with the material's base colour texture (its `g_tColor` times
its tint, at most 1024 px, JPEG - PNG where alpha is cut out - the same image
on all three levels of detail) and the material's colour as `COLOR_0` (sRGB).
A coarser level takes each triangle's material and texture position from the
nearest triangle of the model. Since 0.9.0 the finest level also has the
material's normal map and metal/roughness map (at most 512 px; see
[the level's surface maps](level.md#in-the-games-textures-since-080) for how
they are read); the coarser levels carry the roughness and metal as constants
(`roughnessFactor`, `metallicFactor`). The pack format is 4.

Each `.glb` holds three levels of detail, taken from the model itself:

- **near (`lod0`)**: the model's finest level, whole, with all its default
  items - nothing simplified or left out;
- **middle (`lod1`)**: the model's own next level (most heroes and their items
  have one), posed the same way;
- **far (`lod2`)**: the model's next level with at least 600 triangles.

Only where the model has no such level is one made by simplifying the level
before to about a third (no fewer than 600 triangles, at most 12,000 for
`lod1` and 1,500 for `lod2`); lane creeps, neutrals and buildings have one
level only. Items sit on the hero's own bones, as in the game, so a weapon is
in the hand that holds it. A body group shows its first choice, as the game
does without an item that changes it. A part over 65,000 vertices is split
(`hull`, `hull.2`, ...).

Both stay on your machine: the viewer reads them from there, and nothing is
uploaded or shared.
