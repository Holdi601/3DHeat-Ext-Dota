"""
The made-up example the packed program runs on a clean machine (tools/check_package.py): a short replay of two
heroes who walk and fight, the catalogue of a tiny package, and a small map. Nothing in it comes from the game.

The map goes through a stand-in for Source2Viewer's command line: a script that copies what the real program
would export from the folder `exports`, by the name of the folder asked for.
"""

from __future__ import annotations

import importlib.util
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "tests"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

TICKS = 30 * 16
GAME_DIR = "/srv/dota_v6956/dota"


class Bits:
    """Bits written as Source 2 reads them: the lowest first."""

    def __init__(self) -> None:
        self.value = self.size = 0

    def put(self, value: int, size: int) -> Bits:
        self.value |= (value & ((1 << size) - 1)) << self.size
        self.size += size
        return self

    def raw(self, data: bytes) -> Bits:
        return self.put(int.from_bytes(data, "little"), 8 * len(data))

    def varint(self, v: int) -> Bits:
        while v > 0x7F:
            self.put(v & 0x7F | 0x80, 8)
            v >>= 7
        return self.put(v, 8)

    def ubit(self, v: int) -> Bits:
        """Source 2's short integer: four bits, then which of 0, 4, 8 or 28 more follow."""
        k = 0 if v < 1 << 4 else 1 if v < 1 << 8 else 2 if v < 1 << 12 else 3
        return self.put(v & 15 | k << 4, 6).put(v >> 4, (0, 4, 8, 28)[k])

    def bytes(self) -> bytes:
        return self.value.to_bytes((self.size + 7) // 8, "little")


#: A field's type in the send tables, and how its value is written.
KINDS = {
    "uint": ("uint32", lambda b, v: b.varint(v)),
    "int": ("int32", lambda b, v: b.varint(v << 1 ^ v >> 31)),
    "long": ("uint64", lambda b, v: b.varint(v)),
    "float": ("float32", lambda b, v: b.raw(struct.pack("<f", v))),
    "text": ("CUtlString", lambda b, v: b.raw(v.encode() + b"\0")),
    "angles": ("QAngle", lambda b, v: b.raw(struct.pack("<3f", *v))),
}
UNIT = {**{f"CBodyComponent.m_cell{a}": "uint" for a in "XYZ"}, **{f"CBodyComponent.m_vec{a}": "float" for a in "XYZ"},
        "CBodyComponent.m_angRotation": "angles", "m_pEntity.m_nameStringTableIndex": "int", "m_iHealth": "int",
        "m_iMaxHealth": "int", "m_iTeamNum": "uint", "m_lifeState": "uint"}
HERO = {**UNIT, "m_nPlayerID": "int", "m_iCurrentLevel": "int", "m_nCurrentLevel": "int", "m_iCurrentXP": "int", "m_flMana": "float",
        "m_flMaxMana": "float", "m_iMoveSpeed": "int"}
ROWS = {"m_vecPlayerData": {"m_iszPlayerName": "text", "m_iPlayerTeam": "int", "m_iPlayerSteamID": "long"},
        "m_vecPlayerTeamData": {"m_iTeamSlot": "int", "m_hSelectedHero": "uint", "m_iLevel": "int", "m_iKills": "int",
                                "m_iDeaths": "int", "m_iAssists": "int"}}
CLASSES = {
    "CDOTAPlayerController": {"m_nPlayerID": "int", "m_hAssignedHero": "uint"},
    "CDOTA_PlayerResource": {f"{table}.{k:04d}.{name}": kind for table, fields in ROWS.items() for k in range(2)
                             for name, kind in fields.items()},
    "CDOTAGamerulesProxy": {"m_pGameRules.m_flGameStartTime": "float", "m_pGameRules.m_fGameTime": "float",
                            "m_pGameRules.m_unMatchID64": "long", "m_pGameRules.m_nGameWinner": "int"},
    "CDOTA_Unit_Hero_Axe": HERO,
    "CDOTA_Unit_Hero_Lina": HERO,
    "CDOTA_BaseNPC_Creep_Lane": {**UNIT, "m_iUnitNameIndex": "int"},
}  # fmt: skip
NAMES = ["", "npc_dota_hero_axe", "npc_dota_hero_lina", "npc_dota_creep_lane"]


def _fields(b: Bits, cls: str, values: dict) -> Bits:
    """Every field of the class in order: one 0 bit each ("the next field"), 10 for the end, then the values."""
    fields = CLASSES[cls]
    b.put(0, len(fields)).put(1, 2)
    for name, kind in fields.items():
        KINDS[kind][1](b, values[name])
    return b


def entities(before: dict, now: dict) -> bytes:
    """A svc_PacketEntities of {entity index: (class, values)}: new ones created, the others written whole."""
    from gem.proto import netmessages_pb2

    b, last = Bits(), -1
    for index, (cls, values) in sorted(now.items()):
        b.ubit(index - last - 1)
        last = index
        if index in before:
            b.put(0, 2)
        else:
            b.put(2, 2).put(list(CLASSES).index(cls), 4).put(1, 17).varint(0)
        _fields(b, cls, values)
    return netmessages_pb2.CSVCMsg_PacketEntities(
        updated_entries=len(now), legacy_is_delta=bool(before), entity_data=b.bytes()).SerializeToString()


def _send_tables() -> bytes:
    from gem.proto import demo_pb2, netmessages_pb2

    msg = netmessages_pb2.CSVCMsg_FlattenedSerializer()

    def symbol(text: str) -> int:
        if text not in msg.symbols:
            msg.symbols.append(text)
        return list(msg.symbols).index(text)

    for cls, fields in CLASSES.items():
        s = msg.serializers.add(serializer_name_sym=symbol(cls), serializer_version=0)
        for name, kind in fields.items():
            s.fields_index.append(len(msg.fields))
            f = msg.fields.add(var_name_sym=symbol(name), var_type_sym=symbol(KINDS[kind][0]))
            if kind in ("float", "angles"):
                f.bit_count = 32
    data = msg.SerializeToString()
    return demo_pb2.CDemoSendTables(data=Bits().varint(len(data)).raw(data).bytes()).SerializeToString()


def _string_table(name: str, rows: list[tuple[str, bytes]]) -> bytes:
    from gem.proto import netmessages_pb2

    b = Bits()
    for key, value in rows:
        b.put(0b011, 3).raw(key.encode() + b"\0").put(1, 1).put(len(value), 17).raw(value)
    return netmessages_pb2.CSVCMsg_CreateStringTable(name=name, num_entries=len(rows), string_data=b.bytes()).SerializeToString()


def _frame(command: int, tick: int, payload: bytes) -> bytes:
    return Bits().varint(command).varint(tick).varint(len(payload)).raw(payload).bytes()


def _packet(messages: list[tuple[int, bytes]]) -> bytes:
    from gem.proto import demo_pb2

    b = Bits()
    for number, payload in messages:
        b.ubit(number).varint(len(payload)).raw(payload)
    return demo_pb2.CDemoPacket(data=b.bytes()).SerializeToString()


def _body(x: float, y: float, z: float, yaw: float = 0.0) -> dict:
    """A place as the game sends it: which 128-unit cell, and where in it."""
    out = {"CBodyComponent.m_angRotation": (0.0, yaw, 0.0)}
    for axis, v in zip("XYZ", (x, y, z)):
        cell = int((v + 16384) // 128)
        out[f"CBodyComponent.m_cell{axis}"], out[f"CBodyComponent.m_vec{axis}"] = cell, v + 16384 - cell * 128
    return out


def _world(tick: int) -> dict:
    """What stands where at a tick: two heroes walking towards each other (the second dies after twelve seconds)."""
    t = tick / 30
    down = t >= 12
    players: dict = {}
    out = {
        10: ("CDOTAGamerulesProxy", {"m_pGameRules.m_flGameStartTime": 1.0, "m_pGameRules.m_fGameTime": t,
                                     "m_pGameRules.m_unMatchID64": 42, "m_pGameRules.m_nGameWinner": 2 if tick >= TICKS - 4 else 0}),
        11: ("CDOTA_PlayerResource", players),
        30: ("CDOTA_BaseNPC_Creep_Lane", {**_body(40 * t, 900, 128), "m_pEntity.m_nameStringTableIndex": 3, "m_iHealth": 550,
                                          "m_iMaxHealth": 550, "m_iTeamNum": 3, "m_lifeState": 0, "m_iUnitNameIndex": 0}),
    }
    for k, (name, hero) in enumerate((("Ada", "Axe"), ("Ben", "Lina"))):
        dead = down and k == 1
        handle = 20 + k | 1 << 14
        row = {"m_iszPlayerName": name, "m_iPlayerTeam": 2 + k, "m_iPlayerSteamID": 0x0110000100000000 + 1 + k, "m_iTeamSlot": 0,
               "m_hSelectedHero": handle, "m_iLevel": 3, "m_iKills": int(down and k == 0), "m_iDeaths": int(dead), "m_iAssists": 0}
        for table, fields in ROWS.items():
            players.update({f"{table}.{k:04d}.{f}": row[f] for f in fields})
        out[1 + k] = ("CDOTAPlayerController", {"m_nPlayerID": k, "m_hAssignedHero": handle})
        out[20 + k] = (f"CDOTA_Unit_Hero_{hero}", {
            **_body((1 - 2 * k) * (100 * min(t, 12) - 1500), 50, 128, 180.0 * k), "m_pEntity.m_nameStringTableIndex": 1 + k,
            "m_iHealth": 0 if dead else 600, "m_iMaxHealth": 600, "m_iTeamNum": 2 + k, "m_lifeState": 2 if dead else 0,
            "m_nPlayerID": k, "m_iCurrentLevel": 3, "m_nCurrentLevel": 3, "m_iCurrentXP": 700, "m_flMana": 200.0, "m_flMaxMana": 300.0,
            "m_iMoveSpeed": 300})
    return out


def replay(path: Path) -> Path:
    import snappy
    from gem.proto import demo_pb2, dota_shared_enums_pb2, netmessages_pb2, networkbasetypes_pb2

    def fought(t: float, kind: int, **values) -> tuple[int, bytes]:
        """A line of the combat log (DOTA_UM_CombatLogDataHLTV); names are places in NAMES."""
        return 554, dota_shared_enums_pb2.CMsgDOTACombatLogEntry(type=kind, timestamp=t, **values).SerializeToString()

    axe_hits_lina = {"attacker_name": 1, "damage_source_name": 1, "target_name": 2, "is_attacker_hero": True, "is_target_hero": True}
    header = demo_pb2.CDemoFileHeader(demo_file_stamp="PBDEMS2\0", map_name="start", game_directory=GAME_DIR, build_num=6956,
                                      server_name="example", client_name="SourceTV Demo")
    info = demo_pb2.CDemoClassInfo()
    for k, cls in enumerate(CLASSES):
        info.classes.add(class_id=k, network_name=cls, table_name=cls)
    # Each class' defaults: no field set (the two bits that end the list of fields).
    defaults = [(str(k), b"\1") for k in range(len(CLASSES))]
    names = [(n, b"") for n in NAMES]
    server = netmessages_pb2.CSVCMsg_ServerInfo(max_classes=8, game_dir=GAME_DIR, tick_interval=1 / 30)
    out = [
        _frame(1, 0, header.SerializeToString()),
        _frame(8, 0, _packet([(40, server.SerializeToString()), (44, _string_table("instancebaseline", defaults)),
                              (44, _string_table("EntityNames", names)), (44, _string_table("CombatLogNames", names))])),
        _frame(4, 0, _send_tables()),
        _frame(5, 0, info.SerializeToString()),
    ]
    before: dict = {}
    for tick in range(1, TICKS + 1, 4):
        t, now = tick / 30, _world(tick)
        messages = [(4, networkbasetypes_pb2.CNETMsg_Tick(tick=tick).SerializeToString()), (55, entities(before, now))]
        if tick == 33:
            messages.append(fought(t, 9, value=5))  # the game is in progress
        if 300 < tick <= 360:
            messages.append(fought(t, 0, value=40, health=600, **axe_hits_lina))
        if before and before[21][1]["m_lifeState"] != now[21][1]["m_lifeState"]:
            messages.append(fought(t, 4, **axe_hits_lina))
        if tick + 4 > TICKS:
            messages.append(fought(t, 9, value=6))  # it is over
        out.append(_frame(7, tick, _packet(messages)))
        before = now
    body = b"".join(out)
    end = demo_pb2.CDemoFileInfo(playback_time=TICKS / 30, playback_ticks=TICKS)
    g = end.game_info.dota
    g.match_id, g.game_mode, g.game_winner, g.end_time = 42, 22, 2, 1_700_000_000
    for k, name in enumerate(("Ada", "Ben")):
        g.player_info.add(player_name=name, hero_name=NAMES[1 + k], game_team=2 + k, steamid=0x0110000100000000 + 1 + k)
    # The file info compressed (64), as the game writes it: the one part `info` needs snappy for.
    last = _frame(2 | 64, TICKS, snappy.compress(end.SerializeToString()))
    path.write_bytes(b"PBDEMS2\0" + struct.pack("<ii", 16 + len(body), 0) + body + last)
    return path


# ------------------------------------------------------------------ the map


#: The stand-in for Source2Viewer: finds `-o <folder>` and copies `exports/<that folder's name>` there.
CMD = """@echo off\r
:next\r
if "%~1"=="" exit /b 1\r
if "%~1"=="-o" goto found\r
shift\r
goto next\r
:found\r
set "from=exports\\%~nx2"\r
if exist "%from%\\" (xcopy /e /i /q /y "%from%" "%~2" & exit /b 0)\r
if exist "%from%" copy /y "%from%" "%~2"\r
exit /b 0\r
"""
SH = """while [ $# -gt 0 ] && [ "$1" != -o ]; do shift; done
from="exports/$(basename "$2")"
if [ -e "$from" ]; then mkdir -p "$(dirname "$2")"; cp -R "$from" "$(dirname "$2")/"; fi
exit 0
"""


def game(folder: Path) -> str:
    """A made-up install with one map, and what the stand-in exports from it; returns `--source2viewer`'s value.

    Elsewhere than on Windows the stand-in is /bin/sh, called as `sh -i <package> ...`: the made-up package is
    the script, as a file handed over by GitHub loses the right to be run itself."""
    import numpy as np
    from test_dota_map import fake_source2viewer, gl, quad
    from test_standalone_dota import install

    from heat3d_ext_dota import glb

    dota = install(folder / "map") / "game" / "dota"
    for package in (dota / "maps" / "dota.vpk", dota / "pak01_dir.vpk"):
        package.write_bytes(SH.encode())
    exports = folder / "exports"
    exports.mkdir()
    flat = quad([-2000, -2000, 0], [2000, -2000, 0], [2000, 2000, 0], [-2000, 2000, 0])
    glb.write(exports / "world_physics.glb", [("physics_group", gl(flat[0]), flat[1])])
    export = fake_source2viewer([])
    package = Path("dota.vpk")
    export(None, package, ["maps/dota/entities/"], exports / "entities", extensions="vents_c")
    export(None, package, ["maps/dota/world.vwrld_c"], exports / "world")
    export(None, package, [], exports / "models")
    tower = np.array([[0, 0, 0], [100, 0, 0], [0, 100, 300]], float)
    glb.write(exports / "models" / "models" / "test" / "tower_a.glb", [("tower_a", gl(tower), np.array([[0, 1, 2]]))])
    if sys.platform != "win32":
        return "/bin/sh"
    (folder / "tool").mkdir()
    (folder / "tool" / "source2viewer.cmd").write_text(CMD, encoding="ascii", newline="")
    return "tool/source2viewer.cmd"


def make(folder: Path) -> dict:
    from test_catalog_models import files
    from test_standalone_dota import install, vpk

    replay(folder / "42.dem")
    pak = install(folder) / "game" / "dota" / "pak01_dir.vpk"
    pak.write_bytes(vpk({k: v.encode("utf-8") for k, v in files().items()}))
    where = ["--game", "map/dota 2 beta", "--source2viewer", game(folder)]
    # The steps of detail are another package of ours (heat3d_gamefiles): only where it is installed.
    steps = [] if importlib.util.find_spec("heat3d_gamefiles") else ["--no-lod-steps"]
    return {
        "games": {"dota": "dota 2 beta"},
        "run": [
            ["info", "42.dem", "--json"],
            # Not `convert`, which looks for the installed game itself: here the made-up one is named.
            ["heat3d-dota-replay", "convert", "42.dem", "-o", "out", "--game", "dota 2 beta"],
            ["extract", "content:catalog"],
            ["heat3d-dota-maps", "level", "dota", "-o", "levels/dota/dota.glb", *steps, *where],
            ["heat3d-dota-maps", "layouts", "dota", "-o", "levels/dota", *where],
        ],
        "expect": ["out/*/*_42.parquet", "out/*/*.match.json", "levels/dota/catalog.json", "levels/dota/dota.glb",
                   "levels/dota/dota.layouts.json"],
    }
