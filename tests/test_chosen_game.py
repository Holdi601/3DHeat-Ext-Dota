"""The game folder the user chose in the window reaches every program that reads the game."""

from __future__ import annotations

from heat3d_ext_dota import standalone_spec as s


def _argvs(tmp_path):
    values = {"src": str(tmp_path), "out": str(tmp_path / "out")}
    for t in s.SPEC.tasks:
        if t.id in ("catalog", "models", "replays"):
            yield t.id, t.argv(values, tmp_path)
    if s.SPEC.replays:
        yield "replays of the app", s.SPEC.replays.convert(tmp_path / "a", tmp_path / "out")


def test_the_chosen_game_folder_reaches_the_converter(tmp_path, monkeypatch):
    chosen = tmp_path / "My games" / "The game"
    monkeypatch.setattr(s, "game_folders", lambda spec: {"dota": chosen})
    seen = dict(_argvs(tmp_path))
    assert len(seen) == 4
    for what, argv in seen.items():
        assert argv[argv.index("--game") + 1] == str(chosen), what
    monkeypatch.setattr(s, "game_folders", lambda spec: {"dota": None})
    for what, argv in _argvs(tmp_path):
        assert "--game" not in argv, what
