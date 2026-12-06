# Third-party licences

This tool is MIT licensed ([`LICENSE`](LICENSE)). What it uses or runs, and
under which licence; each package's own source is what counts, not this file.

| Software | Licence | How it is used |
|---|---|---|
| numpy | BSD-3-Clause | a dependency, installed by pip |
| fast-simplification | MIT | a dependency, installed by pip (simplifies the model pack) |
| gem-dota | MIT | a dependency, installed by pip: the Source 2 demo parser the replays are read through (github.com/whanyu1212/gem-dota); used as a library, none of its code is copied here |
| pandas, protobuf, protoc-wheel-0, python-snappy, zstandard | BSD-3-Clause | what gem-dota brings, installed by pip |
| cramjam, rich | MIT | what gem-dota brings, installed by pip |
| Pillow | MIT-CMU (HPND) | a dependency, installed by pip: shrinking and encoding the base-colour textures |
| scipy | BSD-3-Clause | a dependency, installed by pip: nearest-triangle lookups when the textures are put on the models |
| pyarrow | Apache-2.0 | a dependency, installed by pip: writing Parquet (the replay tables) |
| pytest | MIT | development only: the tests |
| Source2Viewer CLI (ValveResourceFormat) | MIT | **not bundled**: the user downloads it from github.com/ValveResourceFormat/ValveResourceFormat and this tool runs it as a separate program to read the user's own installed Dota 2; none of its code is in this repository |

## The game's files and the replays

3DHeat Dota is not affiliated with or endorsed by Valve. Dota 2 and related
names and trademarks belong to their owners. This repository holds no file of
the game, no level made from one, no replay and no table made from one; the tool
reads the copy the user installed and the replays on the user's own machine -
ones the Dota 2 client saved, or public ones the user downloaded - and the
levels and tables it writes stay there. See [Terms and
licence](https://holdi601.github.io/3DHeat-Ext-Dota/terms.html). Rights holders:
open an issue at
[3DHeat-Ext-Dota/issues](https://github.com/Holdi601/3DHeat-Ext-Dota/issues) -
we respond quickly and remove anything on request.

The replay reader was 3DHeat Dota Replay
([3DHeat-Ext-DotaReplay](https://github.com/Holdi601/3DHeat-Ext-DotaReplay), MIT) up to its 0.3.0;
since 0.5.0 it is part of this tool, under the same MIT licence.
