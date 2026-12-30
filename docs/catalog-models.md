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
an ultimate, its cooldown, mana cost, cast range and projectile speed per level,
and the ground it covers (`area`: a circle, line or cone; `keys` names the
game's values the lengths are from). The viewer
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

Since 0.13.0 a figure can move as in the game:

- **Joints.** The `.glb`'s `skin` lists the unit's joints with the game's own
  bone names, parents first. The positions are the idle pose's; the skin's
  extra `bindToIdle` (one matrix per joint, column by column, in the figure
  frame) says how it came from the bind pose its `inverseBindMatrices` belong
  to. All three levels and the weapon (the last `hull.<n>` part, `piece:
  weapon`) share the joints.
- **Clips.** `<unit>.clips.glb` holds one animation per name: `idle`, `run`,
  `attack`, `stun`, `death`, `cast:<ability>`, `channel:<ability>` - only those
  the game has. Its joints are matched by name. `clips` in the unit's entry
  gives each one's `seconds`, `loop`, `eventAt` (seconds until the blow lands
  or the spell goes off, from the hero's scripts), `speed` (m/s the run was made
  for; it is played on the spot) and `layer` (it moves only the joints it has
  keys for, the others go on with what they do). `death` also says how the body
  ends: `end` is `lies`, `stands` (upright: the game breaks the model up there),
  `sinks` (into the ground) or `falls` (a flying unit, which the game drops from
  its own height), and `endAway` how far from the unit (m). `--fps` sets how many keys a
  second are kept (15).
- **Icons and portraits.** `icons` in the index leads from an ability's or
  item's name, as the replay's `ability` and `item` rows have it, to its
  picture; one the game has no picture for leads to a plain sign
  (`icons/_sign.webp`, also the entry `icons._sign`). `iconKinds` says which are `item`, `toggle` (switched on
  and off) or `map` (no hero's own: a lamp, a portal); `portrait` in a
  unit's entry is its head and shoulders, drawn from the model itself.
- **Look.** `look.rim` in a unit's entry: the light its material adds along
  the outline, `strength` 0..1 and `colour` (sRGB), from the hero material's
  rim scale and rim mask. Enigma's is 1; most heroes have little or none.

Since 0.8.0 every model is in its materials: each part is one glTF primitive
per material, with the material's base colour texture (its `g_tColor` times
its tint, at most 1024 px, JPEG - PNG where alpha is cut out - the same image
on all three levels of detail) and the material's colour as `COLOR_0` (sRGB).
A coarser level takes each triangle's material and texture position from the
nearest triangle of the model. Since 0.9.0 the finest level also has the
material's normal map and metal/roughness map (at most 512 px; see
[the level's surface maps](level.md#in-the-games-textures-since-080) for how
they are read); the coarser levels carry the roughness and metal as constants
(`roughnessFactor`, `metallicFactor`). The pack format is 5.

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
