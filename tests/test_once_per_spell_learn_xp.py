"""Offline tests for Component 710 (cbm_once_per_spell_learn_xp): Lua, x64 emulation, coexistence & WeiDU."""
from __future__ import annotations

import re
import struct
import subprocess
from pathlib import Path

from keystone import KS_ARCH_X86, KS_MODE_64, Ks
import pytest
from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_64, Uc
import unicorn.x86_const as x86

from tests.scroll_learn_runtime import SOURCE as CZSL_SOURCE
from tests.spell_learn_xp_runtime import (
    APIS,
    BUILDS,
    LEARN,
    LEARN_CHECKS,
    PATTERNS,
    REM,
    REM_CHECKS,
    ROOT,
    SECTION,
    SOURCE,
    Runtime,
    combined_fixture,
    fixture,
)
from tests.test_utility_xp_installer import (
    SETUP_NAME,
    WEIDU,
    SyntheticGame,
    _file_tree,
    _is_weidu_artifact,
    _write_key_and_bif,
)

COMPONENT = 710
RUNTIMES = ("lua51", "lua52", "luajit21")


def _assemble(asm: str, addr: int) -> bytes:
    ks = Ks(KS_ARCH_X86, KS_MODE_64)
    normalized = asm.replace("#ENDL", "\n")
    encoding, _ = ks.asm(normalized, addr)
    assert encoding is not None, asm
    return bytes(encoding)


def _as_lua_dict(table) -> dict:
    return {k: v for k, v in table.items()} if table is not None else {}


@pytest.mark.parametrize("runtime", RUNTIMES)
@pytest.mark.parametrize("game", BUILDS)
def test_supported_build(game, runtime):
    Runtime(fixture(game), runtime=runtime).run().assert_active()


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_reloads_and_repeated_listener_are_idempotent(runtime):
    r = Runtime(runtime=runtime).run(initialize=False)
    r.lua.execute(SOURCE.read_bytes())
    r.lua.execute(b"Meter.listener(); Meter.listener()")
    r.lua.execute(SOURCE.read_bytes())
    assert r.meter[b"registrations"] == 1
    assert r.meter[b"marshal_registrations"] == 1
    r.assert_active()


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_already_initialized_listener(runtime):
    r = Runtime(runtime=runtime).run(b"EEex_GameState_AddInitializedListener=function(f) f() end")
    r.assert_active()


@pytest.mark.parametrize("runtime", RUNTIMES)
@pytest.mark.parametrize("api", APIS)
def test_missing_api_is_one_logged_noop(api, runtime):
    r = Runtime(runtime=runtime).run(f"{api}=nil".encode())
    r.assert_inactive("missing EEex API " + api)
    assert r.meter[b"near"] == r.meter[b"jit"] == 0
    assert r.meter[b"marshal_registrations"] == 0


@pytest.mark.parametrize("runtime", RUNTIMES)
@pytest.mark.parametrize("logging", (b"", b"io=nil", b"io.open=function() return nil end"))
def test_no_eeex_and_logging_fallback(runtime, logging):
    r = Runtime(runtime=runtime).run(b"EEex_Active=nil;" + logging)
    r.assert_inactive("EEex is required")
    assert r.meter[b"registrations"] == 0
    assert r.meter[b"marshal_registrations"] == 0


@pytest.mark.parametrize("runtime", RUNTIMES)
@pytest.mark.parametrize(
    "base_off,off",
    (
        *((LEARN, o) for o in LEARN_CHECKS),
        *((REM, o) for o in REM_CHECKS),
    ),
)
def test_modified_native_guard_bytes_never_write(base_off, off, runtime):
    data = fixture()
    data[base_off + off] ^= 1
    r = Runtime(data, runtime=runtime).run()
    r.assert_inactive("engine layout mismatch")
    assert r.meter[b"near"] == r.meter[b"jit"] == 0


@pytest.mark.parametrize("runtime", RUNTIMES)
@pytest.mark.parametrize(
    "pattern_name,pat_off",
    (
        ("LearnSpell_XP", LEARN + 0x1EC),
        ("RemoveKnownSpellMage", REM + 0xC0),
    ),
)
@pytest.mark.parametrize("kind", ("missing", "duplicate", "data_only"))
def test_pattern_matching_rejects_bad_images(pattern_name, pat_off, kind, runtime):
    data = fixture()
    pat = PATTERNS[pattern_name]
    if kind == "missing":
        data[pat_off] ^= 1
    elif kind == "duplicate":
        data[0x3600:0x3600 + len(pat)] = pat
    else:
        if pattern_name == "RemoveKnownSpellMage":
            # Keep LearnSpell_XP in the executable section; move RemoveKnownSpellMage to a non-exec section.
            struct.pack_into("<H", data, 0x86, 2)
            struct.pack_into("<II", data, SECTION + 8, 0x1000, 0x1000)
            struct.pack_into("<II", data, SECTION + 40 + 8, 0x1800, 0x2000)
            struct.pack_into("<I", data, SECTION + 40 + 36, 0x40000040)
        else:
            struct.pack_into("<I", data, SECTION + 36, 0x40000040)
    r = Runtime(data, runtime=runtime).run()
    r.assert_inactive("expected one " + pattern_name)
    assert r.meter[b"near"] == r.meter[b"jit"] == 0


@pytest.mark.parametrize("runtime", RUNTIMES)
@pytest.mark.parametrize("stamp,size", ((0xDEADBEEF, 0x3532000), (0x6A18D73D, 0x1234000)))
def test_unsupported_build_is_refused(stamp, size, runtime):
    data = fixture()
    struct.pack_into("<I", data, 0x88, stamp)
    struct.pack_into("<I", data, 0xD0, size)
    Runtime(data, runtime=runtime).run().assert_inactive("unsupported engine build")


@pytest.mark.parametrize("runtime", RUNTIMES)
@pytest.mark.parametrize("failure,fail_at", (
    ("near_throw", 1),
    ("near_throw", 4),
    ("jit_throw", 1),
    ("jit_throw", 3),
    ("partial", 2),
    ("silent", 4),
    ("wrong_target", 2),
))
def test_fault_injection_rolls_back_cleanly(failure, fail_at, runtime):
    r = Runtime(runtime=runtime, failure=failure, fail_at=fail_at).run()
    r.assert_inactive("inactive")
    assert r.image_after() == r.original


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_gameplay_rules_and_per_character_persistence(runtime):
    r = Runtime(runtime=runtime).run()
    r.assert_active()
    t = r.state[b"_test"]
    sprite_a = r.lua.eval(b"{ _aux = {} }")
    sprite_b = r.lua.eval(b"{ _aux = {} }")

    # First-time learn awards XP and records the spell on sprite_a only.
    assert t[b"gate"](sprite_a, 3000, 1, b"SPWI304") == 1
    assert t[b"hasCreditedSpell"](sprite_a, b"spwi304") is True
    assert t[b"hasCreditedSpell"](sprite_b, b"SPWI304") is False

    # Learn -> Erase -> Re-learn suppresses XP on sprite_a while allowing party member B.
    t[b"onRemoved"](sprite_a, b"SPWI304")
    assert t[b"gate"](sprite_a, 3000, 1, b"SPWI304") == 0
    assert len(r.meter[b"notices"]) == 1
    assert b"SPWI304" in r.meter[b"notices"][1]
    assert t[b"gate"](sprite_b, 3000, 1, b"SPWI304") == 1

    # Pre-existing / chargen / NPC-joined spell erased without prior gate blocks re-scribe XP.
    t[b"onRemoved"](sprite_a, b"SPWI112")
    assert t[b"gate"](sprite_a, 1000, 1, b"SPWI112") == 0

    # Duplicate op147 while spell is already in book (addedNew = 0) suppresses XP and records it.
    assert t[b"gate"](sprite_a, 2000, 0, b"SPWI201") == 0
    assert t[b"hasCreditedSpell"](sprite_a, b"SPWI201") is True
    t[b"onRemoved"](sprite_a, b"SPWI201")
    assert t[b"gate"](sprite_a, 2000, 1, b"SPWI201") == 0

    # Failed scroll roll never calls gate, so spell remains uncredited until success.
    assert t[b"hasCreditedSpell"](sprite_a, b"SPWI401") is False
    assert t[b"gate"](sprite_a, 4000, 1, b"SPWI401") == 1

    # 8-character resref & non-NUL-terminated scratch read.
    assert t[b"sanitizeResref"](b"SPWI915A") == b"SPWI915A"
    assert t[b"sanitizeResref"](b"SPWI915AA") is None
    assert t[b"sanitizeResref"](b"SPWI\x00XYZ") == b"SPWI"
    assert t[b"sanitizeResref"](b"BAD\x01RES") is None
    scratch = r.state[b"scratchBuf"]
    for i, ch in enumerate(b"SPWI915A"):
        r.lua.globals()[b"EEex_WriteU8"](scratch + i, ch)
    r.lua.globals()[b"EEex_WriteU8"](scratch + 8, 0)
    assert t[b"gate"](sprite_a, 9000, 1) == 1
    assert t[b"hasCreditedSpell"](sprite_a, b"SPWI915A") is True
    assert t[b"gate"](sprite_a, 9000, 1) == 0


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_marshal_roundtrip_and_copy_guard(runtime):
    r = Runtime(runtime=runtime).run()
    r.assert_active()
    handler = r.meter[b"marshal_handlers"][b"CZSXP"]
    exporter = handler[b"exporter"]
    importer = handler[b"importer"]
    t = r.state[b"_test"]

    untouched = r.lua.eval(b"{ _aux = {} }")
    assert _as_lua_dict(exporter(untouched)) == {}

    src = r.lua.eval(b"{ _aux = {} }")
    t[b"gate"](src, 1000, 1, b"spwi101")
    t[b"onRemoved"](src, b"SPWI304")

    # Temporary quicksave preview copy exports {}.
    r.lua.globals()[b"MockState"][b"marshalling_copy"] = True
    assert _as_lua_dict(exporter(src)) == {}
    r.lua.globals()[b"MockState"][b"marshalling_copy"] = False

    payload = exporter(src)
    assert payload[b"v"] == 1
    spells = _as_lua_dict(payload[b"spells"])
    assert spells == {b"SPWI101": 1, b"SPWI304": 1}
    for v in spells.values():
        assert type(v) is int and v == 1

    # Import into a fresh sprite after save/load blocks re-scribing.
    loaded = r.lua.eval(b"{ _aux = {} }")
    importer(loaded, payload)
    assert t[b"gate"](loaded, 1000, 1, b"SPWI101") == 0
    assert t[b"gate"](loaded, 3000, 1, b"SPWI304") == 0
    assert t[b"gate"](loaded, 2000, 1, b"SPWI201") == 1


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_leave_party_respawned_companion_dv_persistence_and_generic_exclusion(runtime):
    r = Runtime(runtime=runtime).run()
    r.assert_active()
    handler = r.meter[b"marshal_handlers"][b"CZSXP"]
    exporter = handler[b"exporter"]
    importer = handler[b"importer"]
    t = r.state[b"_test"]

    # Layer 1: dismissed companion keeps its own marshalled sprite ledger.
    edwin = r.lua.eval(b"{ _aux = {}, m_scriptName = 'EDWIN' }")
    player1 = r.lua.eval(b"{ _aux = {}, _isPlayer1 = true, m_scriptName = 'CHARBASE' }")
    assert t[b"gate"](edwin, 3000, 1, b"SPWI304") == 1
    t[b"onRemoved"](edwin, b"SPWI304")
    edwin_saved = exporter(edwin)
    # Fighter Player1 has 0 spells of their own, yet exports actors['EDWIN'].
    p1_saved = exporter(player1)
    assert _as_lua_dict(p1_saved[b"spells"]) == {}
    actors = _as_lua_dict(p1_saved[b"actors"])
    assert _as_lua_dict(actors[b"EDWIN"]) == {b"SPWI304": 1}

    # Same CRE returns after LeaveParty() -> JoinParty() reload.
    edwin_rejoined = r.lua.eval(b"{ _aux = {}, m_scriptName = 'EDWIN' }")
    r.lua.execute(b"Meter.destroyed_listener()")
    importer(edwin_rejoined, edwin_saved)
    assert t[b"gate"](edwin_rejoined, 3000, 1, b"SPWI304") == 0

    # Layer 2: brand-new CRE spawned with same Death Variable ('EDWIN') and empty _aux.
    r.lua.execute(b"Meter.destroyed_listener()")
    p1_reloaded = r.lua.eval(b"{ _aux = {}, _isPlayer1 = true, m_scriptName = 'CHARBASE' }")
    importer(p1_reloaded, p1_saved)
    edwin_respawned = r.lua.eval(b"{ _aux = {}, m_scriptName = 'EDWIN' }")
    assert t[b"gate"](edwin_respawned, 3000, 1, b"SPWI304") == 0
    assert t[b"gate"](edwin_respawned, 4000, 1, b"SPWI401") == 1

    # Generic script names and clones NEVER collide across custom PCs.
    for expr in (
        b"{ _aux = {}, m_scriptName = 'CHARBASE' }",
        b"{ _aux = {}, m_scriptName = 'NONE' }",
        b"{ _aux = {}, m_scriptName = '' }",
        b"{ _aux = {}, m_scriptName = 'COPY' }",
        b"{ _aux = {}, m_scriptName = 'EDWIN', m_bInCopy = 1 }",
    ):
        sp = r.lua.eval(expr)
        assert t[b"getActorKey"](sp) is None
    pc_a = r.lua.eval(b"{ _aux = {}, m_scriptName = 'CHARBASE' }")
    pc_b = r.lua.eval(b"{ _aux = {}, m_scriptName = 'CHARBASE' }")
    assert t[b"gate"](pc_a, 1000, 1, b"SPWI101") == 1
    assert t[b"gate"](pc_b, 1000, 1, b"SPWI101") == 1


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_config_and_cbrchm_toggle_prevent_laundering(runtime):
    r = Runtime(runtime=runtime).run()
    r.assert_active()
    t = r.state[b"_test"]
    sprite = r.lua.eval(b"{ _aux = {} }")

    # German notice when de_DE is configured.
    r.lua.globals()[b"MockState"][b"ini_lang"] = b"de_DE"
    assert t[b"gate"](sprite, 1000, 1, b"SPWI101") == 1
    assert t[b"gate"](sprite, 1000, 1, b"SPWI101") == 0
    assert b"Keine doppelte Erfahrung" in r.meter[b"notices"][1]

    # Disabling via INI allows XP, yet still records SPWI201 so re-enabling blocks farming.
    r.lua.globals()[b"MockState"][b"ini_enabled"] = 0
    t[b"reloadConfig"]()
    assert t[b"isEnabled"]() is False
    assert t[b"gate"](sprite, 2000, 1, b"SPWI201") == 1
    t[b"onRemoved"](sprite, b"SPWI201")
    assert t[b"gate"](sprite, 2000, 1, b"SPWI201") == 1

    r.lua.globals()[b"MockState"][b"ini_enabled"] = 1
    t[b"reloadConfig"]()
    assert t[b"isEnabled"]() is True
    assert t[b"gate"](sprite, 2000, 1, b"SPWI201") == 0

    # Respects Rebalance Component 370 CBRCHM.IsActive() when present.
    r.lua.execute(b"CBRCHM = { IsActive = function() return false end }")
    assert t[b"isEnabled"]() is False
    assert t[b"gate"](sprite, 2000, 1, b"SPWI201") == 1
    r.lua.execute(b"CBRCHM = { IsActive = function() return true end }")
    assert t[b"isEnabled"]() is True
    assert t[b"gate"](sprite, 2000, 1, b"SPWI201") == 0

    # Fault in Infinity_DisplayString never breaks XP suppression.
    r.lua.execute(b"Infinity_DisplayString = function() error('ui boom') end")
    r.lua.globals()[b"MockState"][b"tick"] = 999
    r.lua.globals()[b"EngineGlobals"][b"g_pBaldurChitin"][b"m_pObjectGame"][b"m_worldTime"][b"m_gameTime"] = 999
    assert t[b"gate"](sprite, 2000, 1, b"SPWI201") == 0

    # Destroyed listener clears scratch sprite pointer & addedNew.
    r.lua.globals()[b"EEex_WriteU8"](r.state[b"scratchBuf"] + 12, 1)
    r.lua.globals()[b"EEex_WriteU8"](r.state[b"scratchBuf"] + 16, 0x55)
    r.lua.execute(b"Meter.destroyed_listener()")
    assert r.lua.globals()[b"EEex_Read8"](r.state[b"scratchBuf"] + 12) == 0
    assert r.lua.globals()[b"EEex_Read8"](r.state[b"scratchBuf"] + 16) == 0


def test_api_audit_covers_every_eeex_symbol():
    names = set(re.findall(r"\bEEex_\w+", SOURCE.read_text(encoding="utf-8"))) - {"EEex_Active"}
    assert names == set(APIS)


def test_x64_emulation_of_all_four_trampolines():
    """Assemble and execute trampolines 1..4 in Unicorn verifying ABI, alignment, and filtering."""
    base = 0x140000000
    r = Runtime(fixture("bg2ee"), runtime="luajit21", base=base).run()
    r.assert_active()

    scratch = r.state[b"scratchBuf"]
    gate_addr = r.state[b"gateCallee"]
    erase_addr = r.state[b"eraseCallee"]
    fn_learn = base + LEARN
    fn_rem = base + REM

    emu = Uc(UC_ARCH_X86, UC_MODE_64)
    emu.mem_map(base, 0x10000)
    emu.mem_map(base + 0x4000000, 0x20000)  # trampolines + callees
    emu.mem_map(scratch & ~0xFFF, 0x2000)   # scratch buffer
    emu.mem_map(0x60000000, 0x10000)        # fake sprite / game / effect objects
    emu.mem_map(0x70000000, 0x10000)        # stack

    for idx in (3, 4, 5, 6):
        t_addr = r.meter[b"targets"][idx]
        t_asm = r.meter[b"assembly"][idx].decode("ascii")
        emu.mem_write(t_addr, _assemble(t_asm, t_addr))

    # Callee stubs: just RET (we inspect registers & stack in the code hook).
    emu.mem_write(gate_addr, b"\xC3")
    emu.mem_write(erase_addr, b"\xC3")

    # Stop sentinels at resume addresses.
    resume_addrs = {
        fn_learn + 0x1C7,
        fn_learn + 0x24F,
        fn_learn + 0x254,
        fn_rem + 0x05,
        fn_rem + 0x7D,
    }
    for a in resume_addrs:
        emu.mem_write(a, b"\x90")

    events: list[str] = []
    captured: dict = {}
    gate_return = [1]

    def hook_code(uc, address, size, user_data):
        if address == gate_addr:
            rsp = uc.reg_read(x86.UC_X86_REG_RSP)
            assert rsp % 16 == 8, f"gateCallee misaligned rsp={hex(rsp)}"
            captured["gate_rcx"] = uc.reg_read(x86.UC_X86_REG_RCX)
            captured["gate_rdx"] = uc.reg_read(x86.UC_X86_REG_RDX)
            captured["gate_r8"] = uc.reg_read(x86.UC_X86_REG_R8)
            captured["gate_resref"] = bytes(uc.mem_read(scratch, 9))
            uc.reg_write(x86.UC_X86_REG_RAX, gate_return[0])
            events.append("gate")
        elif address == erase_addr:
            rsp = uc.reg_read(x86.UC_X86_REG_RSP)
            assert rsp % 16 == 8, f"eraseCallee misaligned rsp={hex(rsp)}"
            captured["erase_rcx"] = uc.reg_read(x86.UC_X86_REG_RCX)
            captured["erase_resref"] = bytes(uc.mem_read(scratch, 9))
            events.append("erase")
        elif address in resume_addrs:
            events.append(f"resume:{address - base:X}")
            uc.emu_stop()

    emu.hook_add(UC_HOOK_CODE, hook_code)

    preserved_regs = (
        x86.UC_X86_REG_RBX, x86.UC_X86_REG_RSI, x86.UC_X86_REG_RDI, x86.UC_X86_REG_RBP,
        x86.UC_X86_REG_R12, x86.UC_X86_REG_R13, x86.UC_X86_REG_R14, x86.UC_X86_REG_R15,
    )

    sprite_ptr = 0x60001000
    effect_ptr = 0x60002000
    chitin_ptr = 0x60003000
    game_ptr = 0x60005000
    resref_holder = 0x60006000
    emu.mem_write(chitin_ptr + 0x1090, struct.pack("<Q", game_ptr))
    emu.mem_write(sprite_ptr, struct.pack("<Q", 0x60007777))
    emu.mem_write(effect_ptr + 0x30, b"SPWI915A")

    def run_tramp(tramp_addr, init_regs):
        base_regs = {
            x86.UC_X86_REG_RBX: 0x11111111,
            x86.UC_X86_REG_RSI: resref_holder,
            x86.UC_X86_REG_RDI: 0x33333333,
            x86.UC_X86_REG_RBP: 0x44444444,
            x86.UC_X86_REG_R12: effect_ptr,
            x86.UC_X86_REG_R13: 0x55555555,
            x86.UC_X86_REG_R14: sprite_ptr,
            x86.UC_X86_REG_R15: 0x66666666,
            x86.UC_X86_REG_RSP: 0x70008000,
        }
        base_regs.update(init_regs)
        for reg, val in base_regs.items():
            emu.reg_write(reg, val)
        events.clear()
        captured.clear()
        emu.emu_start(tramp_addr, 0, count=80)
        for reg in preserved_regs:
            assert emu.reg_read(reg) == base_regs[reg], f"callee-saved reg {reg} clobbered"
        assert emu.reg_read(x86.UC_X86_REG_RSP) == base_regs[x86.UC_X86_REG_RSP]

    # 1) Tramp 1 records addedNew = 0 and Tramp 2 forwards it; gate returns 0 -> skip AddPartyXP.
    run_tramp(r.meter[b"targets"][3], {x86.UC_X86_REG_RAX: 0})
    assert events == [f"resume:{LEARN + 0x1C7:X}"]
    assert emu.reg_read(x86.UC_X86_REG_RAX) == 0x60007777
    assert emu.reg_read(x86.UC_X86_REG_RCX) == sprite_ptr
    assert struct.unpack("<I", emu.mem_read(scratch + 12, 4))[0] == 0

    gate_return[0] = 0
    run_tramp(r.meter[b"targets"][4], {x86.UC_X86_REG_RCX: chitin_ptr, x86.UC_X86_REG_RDX: 9000})
    assert events == ["gate", f"resume:{LEARN + 0x254:X}"]
    assert captured["gate_rcx"] == sprite_ptr
    assert captured["gate_rdx"] == 9000
    assert captured["gate_r8"] == 0
    assert captured["gate_resref"] == b"SPWI915A\x00"

    # 2) Tramp 1 records addedNew = 1; gate returns 1 -> call AddPartyXP with restored rcx/rdx.
    run_tramp(r.meter[b"targets"][3], {x86.UC_X86_REG_RAX: 1})
    gate_return[0] = 1
    run_tramp(r.meter[b"targets"][4], {x86.UC_X86_REG_RCX: chitin_ptr, x86.UC_X86_REG_RDX: 5000})
    assert events == ["gate", f"resume:{LEARN + 0x24F:X}"]
    assert captured["gate_r8"] == 1
    assert emu.reg_read(x86.UC_X86_REG_RCX) == game_ptr
    assert emu.reg_read(x86.UC_X86_REG_RDX) == 5000

    # 3) Tramp 3 saves sprite ptr; Tramp 4 calls eraseCallee ONLY for Priest/Mage offsets [0x7C8, 0xB48).
    emu.mem_write(resref_holder, b"SPWI304A")
    run_tramp(r.meter[b"targets"][5], {x86.UC_X86_REG_RCX: sprite_ptr, x86.UC_X86_REG_RBX: 0xABCD})
    assert events == [f"resume:{REM + 0x05:X}"]
    assert struct.unpack("<Q", emu.mem_read(scratch + 16, 8))[0] == sprite_ptr
    assert struct.unpack("<Q", emu.mem_read(0x70008008, 8))[0] == 0xABCD

    for list_off, expect_call in (
        (0x7C7, False),
        (0x7C8, True),   # Priest level 1
        (0x950, True),   # Mage level 1
        (0xB47, True),   # Mage end
        (0xB48, False),  # Innate list (ignored in assembly!)
        (0xC00, False),
    ):
        run_tramp(
            r.meter[b"targets"][6],
            {x86.UC_X86_REG_RBP: sprite_ptr + list_off, x86.UC_X86_REG_RBX: 0x9999},
        )
        if expect_call:
            assert events == ["erase", f"resume:{REM + 0x7D:X}"], hex(list_off)
            assert captured["erase_rcx"] == sprite_ptr
            assert captured["erase_resref"] == b"SPWI304A\x00"
        else:
            assert events == [f"resume:{REM + 0x7D:X}"], hex(list_off)
        assert emu.reg_read(x86.UC_X86_REG_RDX) == 0x9999
        assert emu.reg_read(x86.UC_X86_REG_RCX) == sprite_ptr + list_off


@pytest.mark.parametrize("game", ("bgee", "bg2ee", "iwdee"))
@pytest.mark.parametrize("order", (("470", "710"), ("710", "470")))
def test_coexistence_with_component_470_in_both_orders(game, order):
    """Both M_CZSL.lua (470) and M_CZSXP.lua (710) activate cleanly on one shared image."""
    r = Runtime(combined_fixture(game), runtime="luajit21")
    for mod in order:
        r.lua.execute(b"Meter.jit = 0; Meter.disable = 0; Meter.enable = 0; Meter.near = 0")
        if mod == "470":
            r.lua.execute(CZSL_SOURCE.read_bytes(), name=b"@M_CZSL.lua")
        else:
            r.lua.execute(SOURCE.read_bytes(), name=b"@M_CZSXP.lua")
        r.lua.execute(b"Meter.listener()")
    assert r.lua.globals()[b"CZScrollLearnFix"][b"installed"] is True
    assert r.lua.globals()[b"CZSpellLearnXP"][b"installed"] is True


def _game_files(root: Path) -> dict[str, bytes]:
    return {
        name: payload
        for name, payload in _file_tree(root).items()
        if not _is_weidu_artifact(name)
    }


def _make_iwdee_game(root: Path, *, eeex: bool) -> SyntheticGame:
    game = SyntheticGame(root, game="bg2ee", eeex=eeex)
    data_dir = root / "data"
    for f in data_dir.iterdir():
        f.unlink()
    data_dir.rmdir()
    (root / "chitin.key").unlink()
    _write_key_and_bif(root, [("HOWPARTY", "2DA", b"2DA V1.0\r\n*\r\n")])
    return game


def _run_component(game: SyntheticGame, *, uninstall: bool = False) -> str:
    assert WEIDU is not None
    result = subprocess.run(
        [
            str(WEIDU),
            SETUP_NAME,
            "--game", str(game.root),
            "--force-uninstall-list" if uninstall else "--force-install-list",
            str(COMPONENT),
            "--language", "0",
            "--use-lang", "en_us",
            "--no-exit-pause",
            "--noautoupdate",
            "--no-auto-tp2",
            "--quick-log",
        ],
        cwd=game.root,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=90,
        check=False,
    )
    transcript = result.stdout + result.stderr
    assert result.returncode == 0, transcript
    assert "ERROR:" not in transcript and "INSTALLED WITH WARNINGS" not in transcript, transcript
    return transcript


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU")
def test_weidu_parse_check():
    result = subprocess.run(
        [str(WEIDU), "--noautoupdate", "--nogame", "--parse-check", "TPA",
         "chriz-bg-modpack/lib/cbm_once_per_spell_learn_xp.tpa"],
        cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=30,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "ERROR" not in output and "WARNING" not in output, output


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU")
@pytest.mark.parametrize("game_type", ("bgee", "bg2ee", "eet", "iwdee"))
@pytest.mark.parametrize("existing", (None, b"-- previous file\n", b"hand-edited\0\xff"))
def test_install_reinstall_uninstall_across_engines(tmp_path, game_type, existing):
    game_dir = tmp_path / "game"
    if game_type == "iwdee":
        game = _make_iwdee_game(game_dir, eeex=True)
    else:
        game = SyntheticGame(game_dir, game=game_type, eeex=True)
    if existing is not None:
        (game.override / "m_czsxp.lua").write_bytes(existing)
    before = _game_files(game.root)
    payload = SOURCE.read_bytes()

    for _ in range(2):
        transcript = _run_component(game)
        assert "SUCCESSFULLY INSTALLED" in transcript
        assert re.search(rf"(?m)#0\s+#{COMPONENT}\b", game.active_log())
        expected = dict(before)
        expected["OVERRIDE/M_CZSXP.LUA"] = payload
        assert _game_files(game.root) == expected

    transcript = _run_component(game, uninstall=True)
    assert "SUCCESSFULLY REMOVED" in transcript
    assert not re.search(rf"(?m)#0\s+#{COMPONENT}\b", game.active_log())
    assert _game_files(game.root) == before


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU")
def test_missing_eeex_logs_inactive_and_enables_on_reinstall(tmp_path):
    game = SyntheticGame(tmp_path / "game", game="bg2ee", eeex=False)
    before = _game_files(game.root)

    transcript = _run_component(game)
    assert "[CBM spell-learn XP] EEex (M___EEex.lua) not detected" in transcript
    assert "SUCCESSFULLY INSTALLED" in transcript
    assert _game_files(game.root) == before

    (game.override / "m___eeex.lua").write_bytes(b"-- EEex installed later\n")
    transcript = _run_component(game)
    assert "SUCCESSFULLY INSTALLED" in transcript
    assert _game_files(game.root)["OVERRIDE/M_CZSXP.LUA"] == SOURCE.read_bytes()

    transcript = _run_component(game, uninstall=True)
    assert "SUCCESSFULLY REMOVED" in transcript
    after_uninstall = _game_files(game.root)
    assert "OVERRIDE/M_CZSXP.LUA" not in after_uninstall
    assert after_uninstall["OVERRIDE/M___EEEX.LUA"] == b"-- EEex installed later\n"


def test_spell_learn_xp_cbrchm_toggle_preserves_ledger():
    r = Runtime(runtime="luajit21").run()
    r.assert_active()
    t = r.lua.globals().CZSpellLearnXP._test
    r.lua.execute("""
        _sxpRuleOn = true
        CBRCHM = { IsRuleActive = function(k) return k == 'OncePerSpellLearnXP' and _sxpRuleOn end }
    """)
    sprite = r.lua.eval(b"{ m_id = 10, m_scriptName = 'MAGE1' }")
    assert t.gate(sprite, 1000, 1, b"SPWI101") == 1
    r.lua.execute(b"_sxpRuleOn = false")
    assert t.isEnabled() is False
    assert t.gate(sprite, 1000, 0, b"SPWI101") == 1
    assert t.gate(sprite, 2000, 1, b"SPWI202") == 1
    r.lua.execute(b"_sxpRuleOn = true")
    assert t.isEnabled() is True
    assert t.gate(sprite, 2000, 0, b"SPWI202") == 0
