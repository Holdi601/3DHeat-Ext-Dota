"""
heat3d-dota-maps list                  where Dota 2 and Source2Viewer's CLI are, and the maps installed
heat3d-dota-maps level [map] -o <file> the map as a 3DHeat level (.glb): ground, cliffs, water, trees, buildings
heat3d-dota-maps catalog [-o <file>]   heroes, units and items with names, roles and numbers (catalog.json)
heat3d-dota-maps models [-o <folder>]  hero and unit models as a local model pack (model-pack.json + .glb)

Exit status: 0 done, 1 failed, 2 nothing to read (no Dota 2 install, no such map,
no Source2Viewer CLI).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from . import dota_map


def cmd_list(args) -> int:
    try:
        folder = dota_map.game_folder(args.game)
    except FileNotFoundError as e:
        print(f"heat3d-dota-maps: {e}", file=sys.stderr)
        return 2
    print(f"Dota 2 at {folder}")
    for vpk in dota_map.maps(folder):
        print(f"  {vpk.stem:24s} {vpk.stat().st_size / 1e6:8.1f} MB")
    try:
        print(f"Source2Viewer CLI at {dota_map.find_source2viewer(args.source2viewer)}")
    except FileNotFoundError as e:
        print(f"heat3d-dota-maps: {e}", file=sys.stderr)
        return 2
    return 0


def cmd_layouts(args) -> int:
    from . import layouts

    try:
        line = layouts.export_layouts(args.map, args.out, game=args.game, source2viewer=args.source2viewer,
                                      tool_name=f"heat3d-dota-maps {__version__}",
                                      say=lambda text: print(text, file=sys.stderr))
    except FileNotFoundError as e:
        print(f"heat3d-dota-maps: {e}", file=sys.stderr)
        return 2
    except (OSError, RuntimeError, ValueError) as e:
        print(f"heat3d-dota-maps: {e}", file=sys.stderr)
        return 1
    print(line)
    return 0


def cmd_level(args) -> int:
    try:
        line = dota_map.export_map(args.map, args.out, game=args.game, source2viewer=args.source2viewer,
                                   detail=args.detail, say=lambda text: print(text, file=sys.stderr),
                                   textures=not args.collision_only,
                                   trees="outlines" if args.tree_outlines else "plants",
                                   lod_steps=not args.no_lod_steps)
    except FileNotFoundError as e:
        print(f"heat3d-dota-maps: {e}", file=sys.stderr)
        return 2
    except (OSError, RuntimeError, ValueError) as e:
        print(f"heat3d-dota-maps: {e}", file=sys.stderr)
        return 1
    print(line)
    return 0


def _levels(*parts: str) -> Path:
    """Under HEAT3D_LEVELS when it is set, else the current folder."""
    home = os.environ.get("HEAT3D_LEVELS")
    return Path(home, *parts) if home else Path(parts[-1])


def cmd_catalog(args) -> int:
    from . import catalog

    try:
        folder = dota_map.game_folder(args.game)
        # The package is read directly; Source2Viewer only when that fails.
        try:
            tool = dota_map.find_source2viewer(args.source2viewer)
        except FileNotFoundError:
            tool = None
        out = Path(args.out) if args.out else _levels("dota", "catalog.json")
        c = catalog.write_catalog(folder, tool, out, source=f"heat3d-dota-maps {__version__}")
    except FileNotFoundError as e:
        print(f"heat3d-dota-maps: {e}", file=sys.stderr)
        return 2
    except (OSError, RuntimeError) as e:
        print(f"heat3d-dota-maps: {e}", file=sys.stderr)
        return 1
    kinds = {k: sum(1 for i in c["items"] if i["kind"] == k) for k in ("hero", "unit", "item", "ability")}
    print(f"{out}: {kinds['hero']} heroes, {kinds['unit']} units, {kinds['item']} items, {kinds['ability']} abilities "
          f"(build {c['gameBuild'] or '?'})")
    return 0


def cmd_models(args) -> int:
    from . import models

    try:
        folder = dota_map.game_folder(args.game)
        tool = dota_map.find_source2viewer(args.source2viewer)
    except FileNotFoundError as e:
        print(f"heat3d-dota-maps: {e}", file=sys.stderr)
        return 2
    out = Path(args.out) if args.out else _levels("model-packs", "dota")
    out.mkdir(parents=True, exist_ok=True)
    r = models.write_pack(folder, tool, out, source=f"heat3d-dota-maps {__version__}", only=args.only, fps=args.fps,
                          say=lambda text: print(text, file=sys.stderr))
    size = sum(f.stat().st_size for f in out.glob("*.glb"))
    print(f"{out}: {len(r['units'])} models, {size / 1e6:.1f} MB")
    if r["failed"]:
        print(f"not made: {', '.join(r['failed'])}", file=sys.stderr)
    return 0 if r["units"] else 1


def main(argv: list[str] | None = None) -> int:
    try:
        from . import update

        update.startup("heat3d_ext_dota")
    except Exception:  # an update check never stops an export
        pass
    ap = argparse.ArgumentParser(prog="heat3d-dota-maps", description="Dota 2's map from your own install into a 3DHeat level")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command", required=True)

    def where(p):
        p.add_argument("--game", help="the Dota 2 folder, `dota 2 beta` or its game/dota (default: found in your Steam libraries)")
        p.add_argument("--source2viewer", help="Source2Viewer-CLI's path (default: HEAT3D_SOURCE2VIEWER, PATH, then the current folder and this tool's)")

    p = sub.add_parser("list", help="where Dota 2 and Source2Viewer's CLI are, and the maps installed")
    where(p)
    p.set_defaults(run=cmd_list)

    p = sub.add_parser("level", help="the map as a level (.glb) under the Dota replay tables")
    p.add_argument("map", nargs="?", default="dota", help="the map's name as list prints it (default: dota) or the path to its .vpk")
    p.add_argument("-o", "--out", required=True, help="the .glb to write")
    where(p)
    p.add_argument("--no-lod-steps", action="store_true",
                   help="keep the drawn map as one mesh (default: its structures in cells with simplified shapes for the distance, so 3DHeat's Level detail has steps; Full stays the map as written)")
    p.add_argument("--collision-only", action="store_true",
                   help="the collision mesh, trees and buildings untextured (as before 0.8.0; small and quick)")
    p.add_argument("--detail", type=float, default=0.0,
                   help="buildings' vertex clustering cell in game units (default 0: every triangle the game has; "
                        "8 thins them as before 0.14.0)")
    p.add_argument("--tree-outlines", action="store_true",
                   help="trees as their turned outlines melted into one part, as before 0.14.0 (default: each tree "
                        "model in its own shape, instanced, its outline as the far level)")
    p.set_defaults(run=cmd_level)

    p = sub.add_parser("layouts", help="towers, barracks, ancients, fountains and spawns as <map>.layouts.json")
    p.add_argument("map", nargs="?", default="dota", help="the map's name as list prints it (default: dota)")
    p.add_argument("-o", "--out", required=True, help="the .layouts.json to write, or the folder of the map's level")
    where(p)
    p.set_defaults(run=cmd_layouts)

    p = sub.add_parser("catalog", help="heroes, units and items with names, roles and numbers (catalog.json)")
    p.add_argument("-o", "--out", help="the file to write (default $HEAT3D_LEVELS/dota/catalog.json, else ./catalog.json)")
    where(p)
    p.set_defaults(run=cmd_catalog)

    p = sub.add_parser("models", help="hero and unit models as a local model pack for the viewer")
    p.add_argument("-o", "--out", help="the folder to write (default $HEAT3D_LEVELS/model-packs/dota, else ./dota)")
    p.add_argument("--only", nargs="+", help="just the heroes or units whose id contains these")
    p.add_argument("--fps", type=float, default=15, help="keys per second of the animation clips (default 15)")
    where(p)
    p.set_defaults(run=cmd_models)

    args = ap.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
