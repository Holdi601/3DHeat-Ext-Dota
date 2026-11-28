---
title: Terms and licence
nav_order: 8
---

# Terms and licence

## Valve's map and replays

3DHeat Dota is not affiliated with or endorsed by Valve. Dota 2 and related
names and trademarks belong to their owners. This tool ships nothing of the game
and downloads nothing: it reads the files of the copy **you** installed, on your
machine, through Source2Viewer, outside the game. It changes nothing in the game
and talks to no server. The level it writes stays on your machine, for you to
view in the 3DHeat viewer. The same holds for the catalogue and the model
pack (`catalog`, `models`): written for your machine, not to be passed on.
The replays it reads are files on your machine - ones the Dota 2 client saved
for you, or public ones you downloaded - read outside the game; Dota 2 replays
are not encrypted. The tables it writes stay on your machine.

## Its own project

Each game reader is its own small project with its own licence file, releases
and issue tracker, so it can be installed, updated, maintained - or withdrawn on
a rights holder's request - on its own, without affecting the viewer or the
other tools.

Rights holders: open an issue at
[3DHeat-Ext-Dota/issues](https://github.com/Holdi601/3DHeat-Ext-Dota/issues) -
we respond quickly and remove anything on request.

## Source2Viewer

Reading Source 2's compiled files is done by Source2Viewer's command line
(ValveResourceFormat, MIT licence,
[github.com/ValveResourceFormat/ValveResourceFormat](https://github.com/ValveResourceFormat/ValveResourceFormat)).
It is not part of this tool and not bundled with it: you download it
yourself, and this tool only runs it. See
[`LICENSES.md`](https://github.com/Holdi601/3DHeat-Ext-Dota/blob/main/LICENSES.md).

## gem-dota

The replay format (Source 2 demos: compressed protobuf packets and entity
deltas) is decoded by gem-dota (MIT licence,
[github.com/whanyu1212/gem-dota](https://github.com/whanyu1212/gem-dota)),
which pip installs as a dependency. It reads the replays only (the maps go through Source2Viewer). It is used as a library; none of its code
is copied into this tool. This tool's own part asks it for facts, samples the
heroes on the same pass, places the events and writes the tables. See
[`LICENSES.md`](https://github.com/Holdi601/3DHeat-Ext-Dota/blob/main/LICENSES.md).

## Licence and sources

MIT ([`LICENSE`](https://github.com/Holdi601/3DHeat-Ext-Dota/blob/main/LICENSE)). Needs numpy
(BSD-3-Clause), fast-simplification (MIT), gem-dota (MIT) and what it brings, and
pyarrow (Apache-2.0); the tests need pytest (MIT). Written for this project (the
replay reader first as part of the 3DHeat Watcher, then as 3DHeat-Ext-DotaReplay);
no code was taken from any other project.
