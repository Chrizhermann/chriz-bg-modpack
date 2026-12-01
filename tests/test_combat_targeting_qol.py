"""Offline tests for component 704 (cbm_combat_targeting_qol): DB patterns, Lua logic, and WeiDU."""
from __future__ import annotations

import importlib
import re
import subprocess
from pathlib import Path

import pytest

from tests.test_store_vigilance import _make_iwdee_game
from tests.test_utility_xp_installer import (
    MOD_NAME,
    ROOT,
    SETUP_NAME,
    WEIDU,
    SyntheticGame,
    _file_tree,
    _is_weidu_artifact,
)

COMPONENT = 704
QOL_DIR = ROOT / MOD_NAME / "combat-qol"

EXPECTED_DBS = {
    "cbmrng.db": (11, {
        "CBMRNG-CheckIfUsedUp-Enter",
        "CBMRNG-CheckIfUsedUp-EquipMelee",
        "CBMRNG-CheckIfUsedUp-PostFallback",
        "CBMRNG-CheckIfUsedUp-PostFallback2",
        "CBMRNG-DestroyItem-Unequip",
        "CBMRNG-DestroyItem-PostFallback",
        "CBMRNG-DestroyWeapon-Unequip",
        "CBMRNG-DestroyWeapon-PostFallback",
        "CBMRNG-Unequip-SelectFist",
        "CBMRNG-PickQuickSlot-Weapon",
        "CBMRNG-StopActions-DropPath",
    }),
    "cbmuse.db": (4, {
        "CBMUSE-UseItem-GetTypeCall",
        "CBMUSE-UseItem-DeliverCall",
        "CBMUSE-UseItemPoint-OrientCall",
        "CBMUSE-UseItemPoint-DeliverCall",
    }),
    "cbmcon.db": (4, {
        "CBMCON-RenderAOE-DrawConeCall",
        "CBMCON-DrawEllipseArc-ConeStep",
        "CBMCON-AreaEffect-ReflexArcCall",
        "CBMCON-AreaEffect-ConeArcCall",
    }),
}

EXPECTED_FILES = (
    ("m_cbmrng.lua", "OVERRIDE/M_CBMRNG.LUA"),
    ("cbmrng.db", "EEEX_SCRIPTS/EXTRA_PATTERN_DBS/CBMRNG.DB"),
    ("m_cbmuse.lua", "OVERRIDE/M_CBMUSE.LUA"),
    ("cbmuse.db", "EEEX_SCRIPTS/EXTRA_PATTERN_DBS/CBMUSE.DB"),
    ("m_cbmcon.lua", "OVERRIDE/M_CBMCON.LUA"),
    ("cbmcon.db", "EEEX_SCRIPTS/EXTRA_PATTERN_DBS/CBMCON.DB"),
)

LUA_CHECKS = r"""
return function(rng_src, use_src, con_src)
    local checks = 0
    local function check(cond, msg)
        checks = checks + 1
        if not cond then error(msg or "check failed") end
    end

    assert(loadstring or load)(rng_src, "m_cbmrng.lua")()
    assert(loadstring or load)(use_src, "m_cbmuse.lua")()
    assert(loadstring or load)(con_src, "m_cbmcon.lua")()

    -- CBMRNG: ranged depletion / expiry decisions
    local d1 = CBMRNG.resolveDepletion({
        isParty = true,
        prevWasRanged = true,
        prevSlot = CBMRNG.SLOT_AMMO_FIRST,
        curSlot = CBMRNG.SLOT_FIST,
        curIsRanged = false,
        backupRanged = { slot = 12, ability = 0 },
        actionID = 3,
        fromUnequip = false,
        worldActive = true,
    })
    check(d1.slotCmd == 12 and d1.stopAttack == false and d1.notify == false, "backup quiver")
    check(CBMRNG.packCommand(d1.slotCmd, d1.ability, d1.stopAttack) == 12, "pack backup quiver")

    local d2 = CBMRNG.resolveDepletion({
        isParty = true,
        prevWasRanged = true,
        prevSlot = CBMRNG.SLOT_MISC19,
        curSlot = CBMRNG.SLOT_FIST,
        curIsRanged = false,
        backupRanged = nil,
        actionID = 3,
        fromUnequip = true,
        worldActive = true,
    })
    check(d2.slotCmd == CBMRNG.CMD_EQUIP_MELEE and d2.stopAttack == true and d2.notify == true, "expired ranged halts")
    check(CBMRNG.packCommand(d2.slotCmd, d2.ability, d2.stopAttack) == CBMRNG.CMD_EQUIP_MELEE + CBMRNG.CMD_FLAG_STOP, "pack melee+stop")

    local d3 = CBMRNG.resolveDepletion({
        isParty = true,
        prevWasRanged = true,
        prevSlot = 11,
        curSlot = 35,
        curIsRanged = false,
        backupRanged = nil,
        actionID = 105,
        fromUnequip = false,
        worldActive = true,
    })
    check(d3.slotCmd == CBMRNG.CMD_NO_CHANGE and d3.stopAttack == true, "already melee halts attack")

    local d4 = CBMRNG.resolveDepletion({
        isParty = false,
        prevWasRanged = true,
        prevSlot = 34,
        curSlot = 10,
        curIsRanged = false,
        actionID = 3,
        fromUnequip = true,
        worldActive = true,
    })
    check(CBMRNG.packCommand(d4.slotCmd, d4.ability, d4.stopAttack) == 0, "non-party untouched")

    -- CBMUSE: item windup cancel refund vs delivery vs pre-existing cooldown
    local pending = {}
    CBMUSE.onStarted(pending, 42)
    check(CBMUSE.evaluateCancel(pending, 42, 12) == true, "cancelled windup refunds")
    check(CBMUSE.evaluateCancel(pending, 42, 12) == false, "double cancel no-op")
    CBMUSE.onStarted(pending, 42)
    CBMUSE.onDelivered(pending, 42)
    check(CBMUSE.evaluateCancel(pending, 42, 20) == false, "delivered item does not refund")
    check(CBMUSE.evaluateCancel(pending, 42, 50) == false, "pre-existing cooldown preserved")

    -- CBMCON: 4:3 isometric ground-space cone check + arc sweep
    check(CBMCON.point_in_cone(1470, 456, 1470, 580, 1556, 531, 90, 24) == true, "south 40.7 deg hits")
    check(CBMCON.point_in_cone(1470, 456, 1470, 580, 1600, 506, 90, 24) == false, "south 62.8 deg misses")
    check(CBMCON.point_in_cone(1470, 456, 1650, 456, 1492, 466, 90, 24) == true, "point-blank melee grace hits")
    check(CBMCON.point_in_cone(1470, 456, 1650, 456, 1435, 456, 90, 24) == false, "behind caster misses")
    local rx, ry, sweep, rot = CBMCON.compute_arc(0, 0, 0, 100, 192, 0, 90)
    check(rx == 192 and math.abs(ry - 144) < 1e-6 and sweep == 90, "4:3 arc dimensions")
    check(CBMCON.float32_bits(1.0) == 0x3F800000, "float32 packing")

    return checks
end
"""


def test_db_patterns_and_hook_opcodes() -> None:
    for db_name, (expected_count, expected_sections) in EXPECTED_DBS.items():
        text = (QOL_DIR / db_name).read_text(encoding="utf-8")
        blocks = [blk for blk in text.split("[") if blk.strip()]
        assert len(blocks) == expected_count, f"{db_name}: expected {expected_count} sections"
        seen = set()
        for blk in blocks:
            lines = [line.strip() for line in blk.splitlines() if line.strip()]
            name = lines[0].rstrip("]")
            seen.add(name)
            pat = next(l.split("=", 1)[1].strip() for l in lines if l.startswith("Pattern="))
            ops = next(l.split("=", 1)[1].strip() for l in lines if l.startswith("Operations="))
            nocache = next(l.split("=", 1)[1].strip() for l in lines if l.startswith("NoCache="))
            assert nocache == "1"
            assert len(pat) % 2 == 0 and re.fullmatch(r"[0-9A-Fa-f?]+", pat)
            m = re.fullmatch(r"ADD\s+(\d+)", ops)
            assert m, f"{db_name}:{name} unexpected Operations={ops}"
            add_off = int(m.group(1))
            assert 0 <= add_off < len(pat) // 2
            opcode_hex = pat[add_off * 2 : add_off * 2 + 2].upper()
            expected_op = "BF" if name == "CBMCON-DrawEllipseArc-ConeStep" else "E8"
            assert opcode_hex == expected_op, f"{db_name}:{name} opcode {opcode_hex} != {expected_op}"
        assert seen == expected_sections


@pytest.mark.parametrize("impl", ("lupa.lua52", "lupa.luajit21"))
def test_lua_qol_runtime(impl: str) -> None:
    rt = importlib.import_module(impl).LuaRuntime()
    count = rt.execute(LUA_CHECKS)(
        (QOL_DIR / "m_cbmrng.lua").read_text(encoding="utf-8"),
        (QOL_DIR / "m_cbmuse.lua").read_text(encoding="utf-8"),
        (QOL_DIR / "m_cbmcon.lua").read_text(encoding="utf-8"),
    )
    assert count >= 13


@pytest.mark.parametrize("game_type", ("bgee", "bg2ee", "eet", "iwdee"))
@pytest.mark.parametrize("eeex", (True, False))
def test_weidu_install_and_uninstall_across_games(tmp_path: Path, game_type: str, eeex: bool) -> None:
    if not WEIDU:
        pytest.skip("weidu.exe not found")
    game_dir = tmp_path / f"game-{game_type}-{'eeex' if eeex else 'plain'}"
    if game_type == "iwdee":
        game_root = _make_iwdee_game(game_dir, eeex=eeex)
    else:
        game_root = SyntheticGame(game_dir, game=game_type, eeex=eeex).root

    if eeex:
        (game_root / "EEex_scripts" / "extra_pattern_dbs").mkdir(parents=True, exist_ok=True)

    before = {k: v for k, v in _file_tree(game_root).items() if not _is_weidu_artifact(k)}

    res = subprocess.run(
        [
            str(WEIDU), SETUP_NAME,
            "--game", str(game_root),
            "--force-install-list", str(COMPONENT),
            "--language", "0", "--use-lang", "en_us",
            "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
        ],
        cwd=game_root, capture_output=True, text=True, timeout=60, check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "SUCCESSFULLY INSTALLED" in res.stdout + res.stderr

    after_map = {k: v for k, v in _file_tree(game_root).items() if not _is_weidu_artifact(k)}
    for src_name, dest_key in EXPECTED_FILES:
        if eeex:
            assert after_map[dest_key] == (QOL_DIR / src_name).read_bytes()
        else:
            assert dest_key not in after_map

    uninst = subprocess.run(
        [
            str(WEIDU), SETUP_NAME,
            "--game", str(game_root),
            "--force-uninstall-list", str(COMPONENT),
            "--language", "0", "--use-lang", "en_us",
            "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
        ],
        cwd=game_root, capture_output=True, text=True, timeout=60, check=False,
    )
    assert uninst.returncode == 0, uninst.stdout + uninst.stderr
    after = {k: v for k, v in _file_tree(game_root).items() if not _is_weidu_artifact(k)}
    assert after == before
