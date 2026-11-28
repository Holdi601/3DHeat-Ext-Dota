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
has a model, poses it at the first frame of its idle animation, simplifies it
to three levels of detail and writes one `.glb` per unit with a
`model-pack.json` index. The viewer then draws these models in place of its
own figures. `--only axe pudge` builds just those and keeps the others in the
index.

Both stay on your machine: the viewer reads them from there, and nothing is
uploaded or shared.
