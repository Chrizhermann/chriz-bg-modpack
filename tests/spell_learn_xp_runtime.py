"""Execute shipping Once-Per-Spell Learning XP Lua (Component 710) against bounded byte arrays."""
from __future__ import annotations

from pathlib import Path
import struct

from lupa import lua51, lua52, luajit21

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "chriz-bg-modpack/spell-learn-xp/m_czsxp.lua"
STUBS = Path(__file__).with_name("spell_learn_xp_stubs.lua")

PATTERNS = {
    "LearnSpell_XP": bytes.fromhex(
        "0FBF8A282500003BD97D2B0FBF822A250000443BC07D1F85DB781B4585C07816488B8218250000"
    ),
    "RemoveKnownSpellMage": bytes.fromhex(
        "4963C04C6BC0384981C0500900004C03C1E92AFFFFFF"
    ),
}

LEARN_CHECKS = {
    0x000: "405356415441564883EC38",
    0x18F: "418D5DFF498BCE498D54243083ED01",
    0x1C1: "498B06498BCEFF5020",
    0x244: "8B542468488B8990100000E8",
    0x254: "48833F004C8B6C2428488B6C2478",
}

REM_CHECKS = {
    0x00: "48895C240848896C24104889742420574883EC30",
    0x77: "488BD3488BCDE8",
    0x82: "BA0C000000488BCF",
}

# (TimeDateStamp, SizeOfImage, fnLearn RVA, fnRem RVA)
BUILDS = {
    "bgee": (0x6A18D6DC, 0x3524000, 0x1B7AD0, 0x36A8B0),
    "bg2ee": (0x6A18D73D, 0x3532000, 0x1B7AD0, 0x36A8B0),
    "iwdee": (0x6A18D7E9, 0x3563000, 0x1B7B50, 0x36A8E0),
    "bg2ee_266": (0x609437B3, 0x3530000, 0x1B78C0, 0x36A270),
}

APIS = (
    "EEex_GameState_AddInitializedListener",
    "EEex_GameState_AddDestroyedListener",
    "EEex_Sprite_AddMarshalHandlers",
    "EEex_GetUDAux",
    "EEex_GetImageBase",
    "EEex_ReadLString",
    "EEex_Read8",
    "EEex_Read16",
    "EEex_Read32",
    "EEex_WriteU8",
    "EEex_Malloc",
    "EEex_JITNear",
    "EEex_JITAt",
    "EEex_DisableCodeProtection",
    "EEex_EnableCodeProtection",
    "EEex_GenLuaCall",
    "EEex_FlattenTable",
    "EEex_LuaCallReturnType",
)

SECTION = 0x188
LEARN = 0x1800
REM = 0x2400


def fixture(game: str = "bg2ee") -> bytearray:
    """Minimal synthetic PE mapping containing only bytes read by Component 710."""
    data = bytearray(0x4000)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\0\0"
    stamp, size, _, _ = BUILDS[game]
    struct.pack_into("<HHI", data, 0x84, 0x8664, 1, stamp)
    struct.pack_into("<H", data, 0x94, 0xF0)
    struct.pack_into("<H", data, 0x98, 0x20B)
    struct.pack_into("<I", data, 0xD0, size)
    struct.pack_into("<II", data, SECTION + 8, 0x2800, 0x1000)
    struct.pack_into("<I", data, SECTION + 36, 0x60000020)

    data[LEARN + 0x1EC:LEARN + 0x1EC + len(PATTERNS["LearnSpell_XP"])] = PATTERNS["LearnSpell_XP"]
    for offset, hex_bytes in LEARN_CHECKS.items():
        b = bytes.fromhex(hex_bytes)
        data[LEARN + offset:LEARN + offset + len(b)] = b

    data[REM + 0xC0:REM + 0xC0 + len(PATTERNS["RemoveKnownSpellMage"])] = PATTERNS["RemoveKnownSpellMage"]
    for offset, hex_bytes in REM_CHECKS.items():
        b = bytes.fromhex(hex_bytes)
        data[REM + offset:REM + offset + len(b)] = b

    return data


def combined_fixture(game: str = "bg2ee") -> bytearray:
    """Synthetic PE mapping supporting BOTH Component 470 (M_CZSL) and Component 710 (M_CZSXP)."""
    from tests import scroll_learn_runtime as sl

    data = bytearray(0x6000)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x80)
    data[0x80:0x84] = b"PE\0\0"
    stamp, size, _, _ = BUILDS[game]
    struct.pack_into("<HHI", data, 0x84, 0x8664, 1, stamp)
    struct.pack_into("<H", data, 0x94, 0xF0)
    struct.pack_into("<H", data, 0x98, 0x20B)
    struct.pack_into("<I", data, 0xD0, size)
    struct.pack_into("<II", data, SECTION + 8, 0x4800, 0x1000)
    struct.pack_into("<I", data, SECTION + 36, 0x60000020)

    # Component 710 regions inside fnLearn (LEARN + 0x000, +0x18F, +0x1C1, +0x1EC, +0x244, +0x254)
    data[LEARN + 0x1EC:LEARN + 0x1EC + len(PATTERNS["LearnSpell_XP"])] = PATTERNS["LearnSpell_XP"]
    for offset, hex_bytes in LEARN_CHECKS.items():
        b = bytes.fromhex(hex_bytes)
        data[LEARN + offset:LEARN + offset + len(b)] = b

    # Component 470 regions inside the SAME fnLearn (LEARN + 0x12B..0x181)
    sl_learn = LEARN + 0x12B
    data[sl_learn:sl_learn + len(sl.PATTERNS["LearnSpell"])] = sl.PATTERNS["LearnSpell"]
    for offset, hex_bytes in sl.LEARN_CHECKS.items():
        b = bytes.fromhex(hex_bytes)
        data[sl_learn + offset:sl_learn + offset + len(b)] = b
    getschool = 0x3000
    getkitmask = 0x3400
    canwrite = 0x3800
    isusable = 0x3C00
    struct.pack_into("<i", data, sl_learn + 0x32, getschool - (sl_learn + 0x36))

    for offset, hex_bytes in sl.GETSCHOOL_CHECKS.items():
        b = bytes.fromhex(hex_bytes)
        data[getschool + offset:getschool + offset + len(b)] = b
    data[getkitmask:getkitmask + len(sl.PATTERNS["GetKitMask"])] = sl.PATTERNS["GetKitMask"]
    for offset, hex_bytes in sl.GETKITMASK_CHECKS.items():
        b = bytes.fromhex(hex_bytes)
        data[getkitmask + offset:getkitmask + offset + len(b)] = b
    data[canwrite:canwrite + len(sl.PATTERNS["CanWriteSpellScroll"])] = sl.PATTERNS["CanWriteSpellScroll"]
    for offset, hex_bytes in sl.CANWRITE_CHECKS.items():
        b = bytes.fromhex(hex_bytes)
        data[canwrite + offset:canwrite + offset + len(b)] = b
    struct.pack_into("<i", data, canwrite + 0x27, isusable - (canwrite + 0x2B))
    for offset, hex_bytes in sl.ISUSABLE_CHECKS.items():
        b = bytes.fromhex(hex_bytes)
        data[isusable + offset:isusable + offset + len(b)] = b

    # Component 710 RemoveKnownSpell
    data[REM + 0xC0:REM + 0xC0 + len(PATTERNS["RemoveKnownSpellMage"])] = PATTERNS["RemoveKnownSpellMage"]
    for offset, hex_bytes in REM_CHECKS.items():
        b = bytes.fromhex(hex_bytes)
        data[REM + offset:REM + offset + len(b)] = b

    return data


class Runtime:
    def __init__(
        self,
        data=None,
        *,
        runtime: str = "lua52",
        base: int = 0x140000000,
        failure: str = "none",
        fail_at: int = 0,
        learn: int = LEARN,
        rem: int = REM,
    ):
        self.base, self.learn, self.rem = base, learn, rem
        self.original = bytes(data if data is not None else fixture())
        runtimes = {"lua51": lua51, "lua52": lua52, "luajit21": luajit21}
        self.lua = runtimes[runtime].LuaRuntime(encoding=None)
        self.lua.globals()[b"image"] = self.original
        self.lua.globals()[b"base"] = base
        self.lua.globals()[b"failure"] = failure.encode()
        self.lua.globals()[b"fail_at"] = fail_at
        self.lua.execute(STUBS.read_bytes())

    def run(self, extra: bytes = b"", initialize: bool = True) -> "Runtime":
        self.lua.execute(extra)
        self.lua.execute(SOURCE.read_bytes(), name=b"@M_CZSXP.lua")
        if initialize:
            self.lua.execute(b"if Meter.listener then Meter.listener() end")
        return self

    @property
    def state(self):
        return self.lua.globals()[b"CZSpellLearnXP"]

    @property
    def meter(self):
        return self.lua.globals()[b"Meter"]

    def image_after(self) -> bytes:
        result = bytearray(self.original)
        for address, value in self.lua.globals()[b"edits"].items():
            result[address - self.base] = value
        return bytes(result)

    def assert_active(self) -> None:
        assert self.state[b"installed"] is True, self.state[b"status"]
        assert self.meter[b"near"] == 6
        assert self.meter[b"jit"] == 4
        assert self.meter[b"disable"] == self.meter[b"enable"] == 1
        assert self.meter[b"marshal_registrations"] == 1
        assert len(self.meter[b"logs"]) == 1

        sites = [
            (self.learn + 0x1C1, 6, 3),
            (self.learn + 0x248, 7, 4),
            (self.rem + 0x00, 5, 5),
            (self.rem + 0x77, 6, 6),
        ]
        expected = bytearray(self.original)
        for idx, (rva, size, tramp_idx) in enumerate(sites, start=1):
            at = self.base + rva
            assert self.meter[b"sites"][idx] == at
            target = self.meter[b"targets"][tramp_idx]
            patch = b"\xE9" + struct.pack("<i", target - at - 5) + b"\x90" * (size - 5)
            expected[rva:rva + size] = patch
        assert self.image_after() == expected

    def assert_inactive(self, reason: str) -> None:
        assert not self.state[b"installed"]
        assert reason.encode() in self.state[b"status"], self.state[b"status"]
        assert len(self.meter[b"logs"]) == 1
        assert self.meter[b"disable"] == self.meter[b"enable"]
        assert self.image_after() == self.original
