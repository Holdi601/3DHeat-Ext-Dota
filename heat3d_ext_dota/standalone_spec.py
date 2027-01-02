"""
The standalone app's description of this tool (app/spec.py): the Dota 2
install it reads, Source2Viewer-CLI as the check before a map can be exported,
the install's maps (new ones after a game update are found by app/manifest.py),
the catalogue, the model pack and the replay conversion as tasks, and the
replays (`convert`, `info`). One program, `heat3d-dota`, for all of it; its
two command-line tools keep the names they had as two programs
(`heat3d-dota-maps`, `heat3d-dota-replay`).
`python -m heat3d_ext_dota.standalone_spec` runs the app from a checkout; the
release executables run the same.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import __version__
from .app import paths
from .app.spec import Check, GameSpec, Input, MapSource, Replays, Spec, Task, game_folders
from .legacy import adopt_old_settings

#: The install's folder name in a Steam library.
STEAM_FOLDER = "dota 2 beta"


def _as_root(p: Path) -> Path | None:
    """The install's top folder from it, its `game` or its `game/dota` folder."""
    for r in (p, p.parent, p.parent.parent):
        if (r / "game" / "dota" / "gameinfo.gi").is_file():
            return r
    return None


def _find(given: str | None) -> Path | None:
    if given:
        return _as_root(Path(given).expanduser())
    from .steam import steam_libraries

    for c in [*paths.steam_game_dirs(STEAM_FOLDER), *(common / STEAM_FOLDER for common in steam_libraries())]:
        root = _as_root(c)
        if root is not None:
            return root
    return None


#: In the maps folder but no map to play: the empty and menu levels, the tests and tutorials, the asset
#: libraries, the hero loadout's, film and VR sets.
NOT_MAPS = re.compile(r"blackmap|start|creeptests|test_.*|tutorial_.*|modular_library_.*|dotaalt\d*|dota_alt\d*"
                      r"|dota_(loadout|sfm|vr)")
#: The old versions of the map, kept for old replays (`dota_683`, `dota_737`).
OLD_VERSION = re.compile(r"dota_\d+")
#: The same map in another look: the terrains (`dota_winter`, `dota_reef`, `dota_ti10`, ...).
TERRAIN = re.compile(r"dota_[a-z][a-z0-9_]*")


def _maps(game: Path) -> list[MapSource]:
    """
    The maps to play: `dota` and any other map Valve adds (a new mode's map shows as new); the old
    versions, terrains and the rest of the maps folder do not. The terrains are named in `dota`'s note;
    `heat3d-dota-maps level dota_winter` exports one.
    """
    from .dota_map import maps

    out, terrains = [], []
    for p in maps(game / "game" / "dota"):
        stem = p.stem.lower()
        if NOT_MAPS.fullmatch(stem) or OLD_VERSION.fullmatch(stem):
            continue
        if TERRAIN.fullmatch(stem):
            terrains.append(stem.removeprefix("dota_"))
            continue
        out.append(MapSource(p.stem, p.stem, [p]))
    for m in out:
        if m.id.lower() == "dota" and terrains:
            m.note = "terrains: " + ", ".join(terrains)
    return out


def _extract(game: Path, m: MapSource, out: Path, log) -> list[Path]:
    from . import dota_map, layouts

    out.mkdir(parents=True, exist_ok=True)
    level = out / f"{m.id}.glb"
    log(dota_map.export_map(m.id, level, game=str(game), say=log))
    # Towers, barracks, fountains and spawns beside it; a map without them is not an error.
    try:
        log(layouts.export_layouts(m.id, out, game=str(game), tool_name=f"heat3d-dota-maps {__version__}", say=log))
    except (OSError, RuntimeError, ValueError) as e:
        log(f"{m.id}: no layouts ({e})")
    return [p for p in (level, out / f"{m.id}.layouts.json") if p.is_file()]


#: The other content an install gives: (id, title, kind). Both are made from the game's package.
CONTENT = (("catalog", "Heroes, units, items and abilities catalogue", "catalog"),
           ("models", "Hero and unit models (local model pack)", "models"))


def _contents(game: Path) -> list[MapSource]:
    pak = game / "game" / "dota" / "pak01_dir.vpk"
    return [MapSource(cid, title, [pak], kind=kind) for cid, title, kind in CONTENT]


def _pack_folder(out: Path) -> Path:
    """The model pack's folder beside the catalogue's (`<levels>/model-packs/dota` for `<levels>/dota`)."""
    return out.parent / "model-packs" / "dota"


def _existing(out: Path, m: MapSource) -> list[Path]:
    """What a map or content entry extracted before there were manifests left behind."""
    kind = m.kind
    if kind == "catalog":
        return [out / "catalog.json"]
    if kind == "models":
        return [_pack_folder(out) / "model-pack.json"]
    return [out / f"{m.id}.glb"]


def _extract_content(game: Path, m: MapSource, out: Path, log) -> list[Path]:
    from . import catalog, dota_map, models

    folder = game / "game" / "dota"
    source = f"heat3d-dota-maps {__version__}"
    if m.id == "catalog":
        try:
            tool = dota_map.find_source2viewer()
        except FileNotFoundError:
            tool = None  # the package is read directly; Source2Viewer is only the fallback
        catalog.write_catalog(folder, tool, out / "catalog.json", source=source)
        return [out / "catalog.json"]
    if m.id == "models":
        pack = _pack_folder(out)
        pack.mkdir(parents=True, exist_ok=True)
        r = models.write_pack(folder, dota_map.find_source2viewer(), pack, source=source, say=log)
        if not r["units"]:
            raise RuntimeError("no model exported")
        if r["failed"]:
            log(f"not exported by Source2Viewer: {', '.join(r['failed'])}")
        return [pack / "model-pack.json", *(pack / f"{uid}.glb" for uid in r["units"]),
                *(pack / e["clips"]["file"] for e in r["units"].values() if e.get("clips"))]
    raise ValueError(f"no such content: {m.id}")


def _catalog_items(game: Path) -> dict[str, list[str]]:
    """The heroes, units, items and abilities the install holds, by the catalogue's kinds."""
    from .catalog import install_items

    return install_items(game / "game" / "dota")


def _build(game: Path) -> str | None:
    from .catalog import game_build

    return game_build(game / "game" / "dota") or None


def _checks(found: dict, levels: Path) -> list[Check]:
    from .dota_map import SOURCE2VIEWER_URL, find_source2viewer

    try:
        detail, ok = str(find_source2viewer()), True
    except FileNotFoundError:
        detail, ok = (f"not found; every export needs it. Download its command-line build for this system from "
                      f"{SOURCE2VIEWER_URL} and unzip it next to this program, put it on PATH, or set "
                      "HEAT3D_SOURCE2VIEWER to it."), False
    return [Check("source2viewer", "Source2Viewer-CLI (reads the maps of your own Dota 2 install)", ok, detail)]


def _replays(levels: Path) -> str:
    """Where the game saves the replays a player downloads: `game/dota/replays` in the install."""
    game = game_folders(SPEC).get("dota")
    folder = game / "game" / "dota" / "replays" if game else None
    return str(folder) if folder and folder.is_dir() else ""


def _replay_info(path: Path) -> dict:
    """`info <replay> --json`: the header only (replay_info.py)."""
    from .replay_info import info

    return info(path)


def _game_args() -> list[str]:
    game = game_folders(SPEC).get("dota")
    return ["--game", str(game)] if game else []


SPEC = Spec(
    id="heat3d-dota",
    name="3DHeat Dota",
    repo="Holdi601/3DHeat-Ext-Dota",
    version=__version__,
    tools={"heat3d-dota-maps": "heat3d_ext_dota.cli:main", "heat3d-dota-replay": "heat3d_ext_dota.replay_cli:main"},
    default_tool="heat3d-dota-maps",
    description="Dota 2's map from your own install as a 3DHeat level, and its replays (.dem) as 3DHeat tables",
    module="heat3d_ext_dota.standalone_spec",
    games=[GameSpec(
        key="dota", label="Dota 2", find=_find, subdir="dota", build=_build,
        maps=_maps, extract=_extract,
        existing_outputs=_existing,
        # 0.8.0: the map as the game draws it, in its textures; the collision mesh in its own scene.
        # 0.9.0: normal and metal/roughness maps on the map and the models.
        # 0.13.0: the models' joints, clips, icons and portraits (one version for all: the level is made again too).
        output_version="0.15.0",
        platforms=("windows-x64", "linux-x64", "macos-arm64"),
        # The catalogue and the model pack as content: a game update that brings a hero, item or ability shows.
        contents=_contents, extract_content=_extract_content, catalog_items=_catalog_items,
    )],
    checks=_checks,
    tasks=[
        Task(
            "catalog", "Heroes, units, items and abilities catalogue", [],
            lambda v, levels: ["heat3d-dota-maps", "catalog", *_game_args()],
            help="catalog.json in the levels folder's dota folder, from your install",
        ),
        Task(
            "models", "Hero and unit models (local model pack)", [],
            lambda v, levels: ["heat3d-dota-maps", "models", *_game_args()],
            help="a model pack in the levels folder, from your install; it stays on this machine",
        ),
        Task(
            "replays", "Convert replays",
            [Input("src", "Folder with .dem replays", "folder", default=_replays),
             Input("out", "Where the matches go", "folder", default=lambda levels: str(paths.converted_dir("dota2")))],
            lambda v, levels: ["heat3d-dota-replay", "convert", v["src"], "-o", v["out"], *_game_args()],
            help="each replay becomes the tables of one match the viewer opens",
        ),
    ],
    min_free_gb=2.0,
    replays=Replays("dota2", (".dem",), lambda r, out: ["heat3d-dota-replay", "convert", str(r), "-o", str(out),
                                                            *_game_args()],
                    info=_replay_info),
    notice="Not affiliated with or endorsed by Valve Corporation.",
)

# Settings of the two programs this one was before (the install folder chosen, automatic updates, the look).
adopt_old_settings()


def main(argv: list[str] | None = None) -> int:
    """`heat3d-dota` (pip's entry point): the window without arguments, else the command line (app/entry.py)."""
    from . import update
    from .app.entry import main as app_main

    return app_main(SPEC, argv, apply_source=update.apply)


if __name__ == "__main__":
    raise SystemExit(main())
