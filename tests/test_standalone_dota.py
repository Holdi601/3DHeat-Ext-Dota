"""The standalone spec on a synthetic Dota 2 install (tiny fake files, no game data)."""

from __future__ import annotations

import dataclasses
import json
import os
import struct
from pathlib import Path

import pytest

from heat3d_ext_dota import dota_map, layouts, standalone_spec as S
from heat3d_ext_dota.app import entry


def glb(payload: bytes = b"") -> bytes:
    """A whole glTF 2.0 binary carrying `payload` (the app refuses an empty or broken .glb)."""
    js = b'{"asset":{"version":"2.0"}}' + b" " * 1
    b = payload + b"\0" * (-len(payload) % 4)
    body = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(b), 0x004E4942) + b
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "appdata"))
    monkeypatch.setenv("HEAT3D_LEVELS", str(tmp_path / "levels"))
    monkeypatch.setenv("HEAT3D_NO_UPDATE", "1")


def install(tmp_path: Path) -> Path:
    root = tmp_path / "dota 2 beta"
    dota = root / "game" / "dota"
    (dota / "maps").mkdir(parents=True)
    (dota / "gameinfo.gi").write_text("x")
    (dota / "steam.inf").write_text("ClientVersion=6123\n")
    for name in ("dota", "hero_demo_main"):
        (dota / "maps" / f"{name}.vpk").write_bytes(name.encode())
    return root


@pytest.fixture
def no_source2viewer(monkeypatch):
    """The exports without Source2Viewer: each writes a placeholder."""

    def level(name, out, game=None, say=print, **kw):
        assert dota_map.game_folder(game).name == "dota"
        Path(out).write_bytes(glb(name.encode()))
        return f"{out}: {name}"

    def lay(name, out, game=None, **kw):
        (Path(out) / f"{name}.layouts.json").write_text("{}")
        return name

    monkeypatch.setattr(dota_map, "export_map", level)
    monkeypatch.setattr(layouts, "export_layouts", lay)


def test_find_maps_build(tmp_path):
    root = install(tmp_path)
    assert S._find(str(root)) == root
    assert S._find(str(root / "game" / "dota")) == root
    assert S._find(str(tmp_path / "nowhere")) is None
    assert [m.id for m in S._maps(root)] == ["dota", "hero_demo_main"]
    assert S._build(root) == "6123"


def test_install_that_gains_a_map(tmp_path, no_source2viewer, capsys):
    root = install(tmp_path)
    g = dataclasses.replace(S.SPEC.games[0], find=lambda given: root)
    spec = dataclasses.replace(S.SPEC, games=[g])

    def status():
        entry.main(spec, ["status", "--json"])
        game = json.loads(capsys.readouterr().out)["games"][0]
        return game, {m["id"]: m["state"] for m in game["maps"]}

    game, states = status()
    assert game["found"] and game["build"] == "6123" and set(states.values()) == {"new"}
    assert entry.main(spec, ["extract", "--new", "--progress-json"]) == 0
    capsys.readouterr()
    man = json.loads((tmp_path / "levels" / "dota" / ".heat3d-extract.json").read_text())
    assert man["entries"]["dota"]["outputs"] == ["dota/dota.glb", "dota/dota.layouts.json"]
    assert "game/dota/maps/dota.vpk" in man["entries"]["dota"]["sources"]

    # A game update brings a map: it is the only new one; a new terrain is no new map.
    (root / "game" / "dota" / "maps" / "overthrow.vpk").write_bytes(b"n")
    (root / "game" / "dota" / "maps" / "dota_snow.vpk").write_bytes(b"n")
    _, states = status()
    assert states == {"dota": "current", "hero_demo_main": "current", "overthrow": "new"}


def test_only_the_maps_to_play(tmp_path):
    """The old versions, terrains, tests, tutorials, sets and asset libraries are not listed; terrains are dota's note."""
    root = install(tmp_path)
    for name in ("blackmap", "start", "creeptests", "test_basic", "tutorial_m1", "modular_library_radiant_00_prefab",
                 "dota_683", "dota_737", "dotaalt", "dota_alt2", "dota_loadout", "dota_sfm", "dota_vr",
                 "dota_winter", "dota_reef", "dota_ti10"):
        (root / "game" / "dota" / "maps" / f"{name}.vpk").write_bytes(b"x")
    maps = {m.id: m.note for m in S._maps(root)}
    assert maps == {"dota": "terrains: reef, ti10, winter", "hero_demo_main": ""}


def vpk(files: dict[str, bytes]) -> bytes:
    """A version 1 Valve package holding `files` in its directory tree (each file's bytes as its preload)."""
    import struct

    tree: dict = {}
    for path, data in files.items():
        folder, _, name = path.rpartition("/")
        stem, _, ext = name.rpartition(".")
        tree.setdefault(ext, {}).setdefault(folder or " ", []).append((stem, data))
    out = b""
    for ext, folders in tree.items():
        out += ext.encode() + b"\0"
        for folder, names in folders.items():
            out += folder.encode() + b"\0"
            for stem, data in names:
                out += stem.encode() + b"\0" + struct.pack("<IHHIIH", 0, len(data), 0x7FFF, 0, 0, 0xFFFF) + data
            out += b"\0"
        out += b"\0"
    out += b"\0"
    return struct.pack("<III", 0x55AA1234, 1, len(out)) + out


def test_catalogue_items_from_the_package(tmp_path):
    from test_catalog_models import files

    root = install(tmp_path)
    pak = root / "game" / "dota" / "pak01_dir.vpk"
    pak.write_bytes(vpk({k: v.encode("utf-8") for k, v in files().items()}))
    assert S._catalog_items(root) == {"ability": ["axe_berserkers_call", "creep_slam"], "hero": ["npc_dota_hero_axe"],
                                      "item": ["item_blink"], "unit": ["npc_dota_creep_badguys_melee"]}
    contents = S._contents(root)
    assert [(c.id, c.kind, c.sources) for c in contents] == [("catalog", "catalog", [pak]), ("models", "models", [pak])]
    out = tmp_path / "levels" / "dota"
    assert S._existing(out, contents[1]) == [tmp_path / "levels" / "model-packs" / "dota" / "model-pack.json"]
    # The catalogue without Source2Viewer: read straight from the package.
    S._extract_content(root, contents[0], out, print)
    got = json.loads((out / "catalog.json").read_text(encoding="utf-8"))
    assert {i["id"] for i in got["items"]} == {"npc_dota_hero_axe", "axe_berserkers_call", "creep_slam", "item_blink",
                                               "npc_dota_creep_badguys_melee"}


def test_tasks_and_tools(tmp_path):
    from heat3d_ext_dota.app import paths

    assert S.SPEC.id == "heat3d-dota" and S.SPEC.repo == "Holdi601/3DHeat-Ext-Dota"
    assert S.SPEC.version == (Path(__file__).resolve().parents[1] / "VERSION").read_text().strip()
    assert [t.id for t in S.SPEC.tasks] == ["catalog", "models", "replays"]
    # The two programs' command-line tools keep their names.
    assert set(S.SPEC.tools) == {"heat3d-dota-maps", "heat3d-dota-replay"}
    assert entry.run_tool(S.SPEC, "heat3d-dota-maps", ["--help"]) == 0
    assert entry.run_tool(S.SPEC, "heat3d-dota-replay", ["--help"]) == 0
    t = S.SPEC.tasks[2]
    assert t.argv({"src": "in", "out": "o"}, tmp_path) == ["heat3d-dota-replay", "convert", "in", "-o", "o"]
    assert t.inputs[1].default(tmp_path) == str(paths.converted_dir("dota2"))  # the library's own folder and name
    assert S.SPEC.replays.convert(Path("1.dem"), Path("o")) == ["heat3d-dota-replay", "convert", "1.dem", "-o", "o"]



def test_status_lists_the_new_items(tmp_path, capsys):
    """A catalogue written before abilities were catalogued: they show as new items, the catalogue as outdated."""
    from test_catalog_models import files

    root = install(tmp_path)
    (root / "game" / "dota" / "pak01_dir.vpk").write_bytes(vpk({k: v.encode("utf-8") for k, v in files().items()}))
    out = tmp_path / "levels" / "dota"
    out.mkdir(parents=True)
    (out / "catalog.json").write_text(json.dumps({"format": "3dheat-catalog", "items": [
        {"id": "npc_dota_hero_axe", "kind": "hero"}, {"id": "item_blink", "kind": "item"},
        {"id": "npc_dota_creep_badguys_melee", "kind": "unit"}]}))
    os.utime(out / "catalog.json", (1, 1))  # older than the game files: outdated
    g = dataclasses.replace(S.SPEC.games[0], find=lambda given: root)
    entry.main(dataclasses.replace(S.SPEC, games=[g]), ["status", "--json"])
    game = json.loads(capsys.readouterr().out)["games"][0]
    assert {c["id"]: c["state"] for c in game["content"]} == {"catalog": "outdated", "models": "new"}
    assert game["items"]["new"] == {"ability": ["axe_berserkers_call", "creep_slam"]}

def test_maps_output_unchanged():
    """Same folder and outputs; what was written before 0.13.0 (models without joints, clips and icons) is outdated, so the
    app offers it again."""
    g = S.SPEC.games[0]
    assert (g.key, g.subdir, g.output_version) == ("dota", "dota", "0.15.0")
    assert S.SPEC.has_maps() and S.SPEC.replays.extensions == (".dem",)


def test_replays_folder(tmp_path, monkeypatch):
    root = install(tmp_path)
    (root / "game" / "dota" / "replays").mkdir()
    monkeypatch.setattr(S, "game_folders", lambda spec: {"dota": root})
    assert S._replays(tmp_path / "levels") == str(root / "game" / "dota" / "replays")


def test_old_settings_carry_over(tmp_path):
    """The window's choices in heat3d-dota-maps and heat3d-dota-replay become heat3d-dota's, once."""
    from heat3d_ext_dota import legacy
    from heat3d_ext_dota.app import paths, spec as app_spec

    app_spec.save_settings("heat3d-dota-maps", {"games": {"dota": "D:/maps-choice"}, "skip_version": "0.5.0",
                                                "tasks": {"models": {}}, "theme": "dark"})
    app_spec.save_settings("heat3d-dota-replay", {"games": {"dota": "D:/replay-choice"}, "auto_update": True,
                                                  "skip_version": "0.9.0", "tasks": {"replays": {"src": "R", "out": "O"}}})
    assert legacy.adopt_old_settings()
    got = app_spec.load_settings("heat3d-dota")
    assert got == {"games": {"dota": "D:/maps-choice"}, "skip_version": "0.5.0", "theme": "dark", "auto_update": True,
                   "tasks": {"models": {}, "replays": {"src": "R", "out": "O"}}}
    # Once only: the new program's own settings are never overwritten, and the old files stay.
    app_spec.save_settings("heat3d-dota", {"theme": "light"})
    assert not legacy.adopt_old_settings()
    assert app_spec.load_settings("heat3d-dota") == {"theme": "light"}
    assert paths.settings_file("heat3d-dota-maps").is_file() and paths.settings_file("heat3d-dota-replay").is_file()


def test_no_old_settings_writes_nothing(tmp_path):
    from heat3d_ext_dota import legacy
    from heat3d_ext_dota.app import paths

    assert not legacy.adopt_old_settings()
    assert not paths.settings_file("heat3d-dota").exists()
