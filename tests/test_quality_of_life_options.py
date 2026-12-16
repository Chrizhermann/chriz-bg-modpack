"""Offline tests for component 708 (cbm_quality_of_life_options): Lua 5.2/LuaJIT, EEex Options, x64 Fast Traps emulation, and WeiDU."""
from __future__ import annotations

import struct
import subprocess
from pathlib import Path

import pytest
from keystone import KS_ARCH_X86, KS_MODE_64, Ks
from lupa.lua52 import LuaRuntime as Lua52Runtime
from lupa.luajit21 import LuaRuntime as LuaJitRuntime
from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_64, Uc
import unicorn.x86_const as x86

from tests.fast_traps_runtime import (
    BUILDS as FT_BUILDS,
    FN as FT_FN,
    SECTION as FT_SECTION,
    fixture as ft_fixture,
)
from tests.test_utility_xp_installer import (
    SETUP_NAME,
    WEIDU,
    SyntheticGame,
    _file_tree,
    _is_weidu_artifact,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "chriz-bg-modpack/qol/m_cbmqol.lua"
COMPONENT = 708
RUNTIMES = ("lua52", "luajit21")


def _make_lua(runtime: str):
    if runtime == "lua52":
        return Lua52Runtime(unpack_returned_tuples=True)
    if runtime == "luajit21":
        return LuaJitRuntime(unpack_returned_tuples=True)
    raise ValueError(runtime)


MOCK_HARNESS = r"""
_ini = {}
_options = {}
_tabs = {}
_listeners = { init = {}, destroyed = {}, lists = {}, trans = {}, afterMain = {} }

function Infinity_GetINIValue(sec, key, default)
    local t = _ini[sec]
    if t and t[key] ~= nil then return t[key] end
    return default
end

function Infinity_SetINIValue(sec, key, val)
    _ini[sec] = _ini[sec] or {}
    _ini[sec][key] = val
end

function getUiString(k)
    return (uiStrings and uiStrings[k]) or k
end

EEex_Active = true

function EEex_Menu_AddTranslationLoadedListener(fn) table.insert(_listeners.trans, fn) end
function EEex_Menu_AddAfterMainFileLoadedListener(fn) table.insert(_listeners.afterMain, fn) end
function EEex_Opcode_AddListsResolvedListener(fn) table.insert(_listeners.lists, fn) end
function EEex_GameState_AddInitializedListener(fn) table.insert(_listeners.init, fn) end
function EEex_GameState_AddDestroyedListener(fn) table.insert(_listeners.destroyed, fn) end

EEex_Options_Private_Storage = {}
EEex_Options_Private_Storage.__index = EEex_Options_Private_Storage

EEex_Options_Widget = {}
EEex_Options_Widget.__index = EEex_Options_Widget

EEex_Options_ToggleType = { new = function() return {} end }
EEex_Options_ClampedAccessor = { new = function(o) return o end }
EEex_Options_ToggleWidget = {}
EEex_Options_ToggleWidget.__index = EEex_Options_ToggleWidget
function EEex_Options_ToggleWidget.new(o)
    o = o or {}
    if o.toggleValue == nil then o.toggleValue = 1 end
    if o.disallowToggleOff == nil then o.disallowToggleOff = false end
    setmetatable(o, EEex_Options_ToggleWidget)
    return o
end

EEex_Options_DisplayEntry = {}
EEex_Options_DisplayEntry.__index = EEex_Options_DisplayEntry
function EEex_Options_DisplayEntry.new(o)
    setmetatable(o, EEex_Options_DisplayEntry)
    return o
end

EEex_Options_Option = {}
EEex_Options_Option.__index = EEex_Options_Option
function EEex_Options_Option.new(o)
    setmetatable(o, EEex_Options_Option)
    o._working = o.default
    return o
end
function EEex_Options_Option:_getDefault() return self.default end
function EEex_Options_Option:_read() return self.storage:read(self) end
function EEex_Options_Option:_set(val, fromRead)
    self._working = val
    if not fromRead then
        self.storage:write(self, val)
    end
    return val
end
function EEex_Options_Option:_setWorkingValue(newValue, needCopy)
    self._working = newValue
    self.storage:write(self, newValue)
    return newValue
end

function EEex_Options_Register(id, opt) _options[id] = opt end
function EEex_Options_Get(id) return _options[id] end
function EEex_Options_AddTab(label, provider)
    table.insert(_tabs, { label = label, provider = provider })
end

function EEex_Utility_IterateCPtrList(list, fn)
    for _, item in ipairs(list._items or {}) do
        if fn(item) then break end
    end
end

_portraits = {}
_objects = {}
function EEex_Sprite_GetInPortrait(slot) return _portraits[slot] end
function EEex_Sprite_GetPortraitIndex(sprite)
    for slot = 0, 5 do
        if _portraits[slot] == sprite then return slot end
    end
    return -1
end
function EEex_GameObject_Get(id) return _objects[id] end
function EEex_Sprite_GetState(sprite) return sprite._state or 0 end
function EEex_BAnd(a, b)
    local res, bit = 0, 1
    while a > 0 and b > 0 do
        if (a % 2 == 1) and (b % 2 == 1) then res = res + bit end
        a = math.floor(a / 2)
        b = math.floor(b / 2)
        bit = bit * 2
    end
    return res
end

function _makeSprite(id, ea, emr, portraitSlot, opts)
    opts = opts or {}
    local anim = { m_moveScale = opts.moveScale or emr, m_moveScaleCurrent = emr }
    local sp = {
        m_id = id,
        m_effectMovementRate = emr,
        m_animation = { m_animation = anim },
        m_derivedStats = {
            m_bAuraCleansing = opts.aura or 0,
            m_nMentalSpeed = opts.mental or 0,
        },
        m_typeAI = { m_EnemyAlly = ea },
        m_timedEffectList = { m_nCount = #(opts.effects or {}), _items = opts.effects or {} },
        m_bUsingCutSceneMovement = opts.cutscene and 1 or 0,
        m_newEffect = 0,
        _state = opts.state or 0,
    }
    _objects[id] = sp
    if portraitSlot ~= nil then
        _portraits[portraitSlot] = sp
    end
    return sp
end
"""


def _load_qol(runtime: str, extra_lua: str = ""):
    lua = _make_lua(runtime)
    lua.execute(MOCK_HARNESS)
    if extra_lua:
        lua.execute(extra_lua)
    lua.execute(SOURCE.read_text(encoding="utf-8"))
    return lua


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_defaults_ui_strings_and_options_registration(runtime):
    lua = _load_qol(runtime)
    assert lua.eval("CBMQOL.GetOption('OOCMovementSpeed')") == 0
    assert lua.eval("CBMQOL.GetOption('OOCCastingSpeed')") == 0
    assert lua.eval("CBMQOL.GetOption('OOCAffectAllies')") == 1
    assert lua.eval("CBMQOL.GetOption('FastTraps')") == 1
    assert lua.eval("CBMQOL.GetOption('UnpausedInventory')") == 0

    # Tab and every referenced UI string key must resolve to human-readable text (not raw keys)
    res = lua.execute("""
        assert(#_tabs == 1, "expected 1 EEex Options tab")
        local tab = _tabs[1]
        assert(getUiString(tab.label) == "Quality of Life")
        local cols = tab.provider()
        assert(#cols == 2, "expected 2 columns")
        local checked = {}
        local function visit(entry)
            local lbl = getUiString(entry.label)
            local desc = getUiString(entry.description)
            assert(type(lbl) == "string" and #lbl > 0 and lbl ~= entry.label, "missing label for " .. tostring(entry.label))
            assert(type(desc) == "string" and #desc > 10 and desc ~= entry.description, "missing desc for " .. tostring(entry.description))
            checked[entry.label] = lbl
            if entry.subOptions then
                for _, sub in ipairs(entry.subOptions) do visit(sub) end
            end
        end
        for _, col in ipairs(cols) do
            for _, entry in ipairs(col) do visit(entry) end
        end
        return checked
    """)
    assert res["CBMQOL_OOCMove"] == "Out-of-Combat Movement Speed"
    assert res["CBMQOL_OOCMove_Off"] == "Off (Normal Speed)"
    assert res["CBMQOL_OOCMove_50"] == "+50% Movement Speed"
    assert res["CBMQOL_OOCMove_100"] == "+100% Movement Speed"
    assert res["CBMQOL_OOCMove_150"] == "+150% Movement Speed"
    assert res["CBMQOL_OOCCast"] == "Faster Casting Out of Combat"
    assert res["CBMQOL_OOCAllies"] == "Speed Boost for Summons & Familiars"
    assert res["CBMQOL_FastTraps"] == "Fast Traps (~1s Find Traps)"
    assert res["CBMQOL_UnpausedInv"] == "Unpaused Inventory"
    assert res["CBMQOL_UnpausedInv_Off"] == "Off (Pause in Inventory)"
    assert res["CBMQOL_UnpausedInv_Combat"] == "Unpaused in Combat Only"
    assert res["CBMQOL_UnpausedInv_Always"] == "Always Unpaused"

    # Radio group sibling sync works on click (EEex v1.2.0 and v1.3.1)
    states = lua.execute("""
        local cols = _tabs[1].provider()
        local moveSubs = cols[1][1].subOptions
        local opt = EEex_Options_Get("CBMQOL_OOCMove")
        opt:_setWorkingValue(2, false)
        return {
            optVal = CBMQOL.GetOption("OOCMovementSpeed"),
            iniVal = _ini["Quality of Life"]["OOCMovementSpeed"],
            t0 = moveSubs[1].widget.toggleState,
            t1 = moveSubs[2].widget.toggleState,
            t2 = moveSubs[3].widget.toggleState,
            t3 = moveSubs[4].widget.toggleState,
        }
    """)
    assert states["optVal"] == 2
    assert states["iniVal"] == 2
    assert states["t0"] is False
    assert states["t1"] is False
    assert states["t2"] is True
    assert states["t3"] is False


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_ooc_movement_and_casting_speed_lifecycle(runtime):
    lua = _load_qol(runtime)
    res = lua.execute("""
        CBMQOL._state._inCombatOverride = false
        local pc = _makeSprite(101, 2, 9, 0, { aura = 0, mental = 2 })
        local ally = _makeSprite(102, 4, 9, nil)
        local enemy = _makeSprite(103, 255, 9, nil)
        local held = _makeSprite(104, 2, 0, 1)

        -- Default OFF: untouched
        CBMQOL.ProcessSprite(pc)
        CBMQOL.ProcessSprite(ally)
        CBMQOL.ProcessSprite(enemy)
        assert(pc.m_effectMovementRate == 9 and pc.m_animation.m_animation.m_moveScaleCurrent == 9)
        assert(pc.m_derivedStats.m_bAuraCleansing == 0 and pc.m_derivedStats.m_nMentalSpeed == 2)

        -- Enable +100% Movement Speed + OOC Casting Speed
        CBMQOL.SetOption("OOCMovementSpeed", 2)
        CBMQOL.SetOption("OOCCastingSpeed", 1)
        CBMQOL.ProcessSprite(pc)
        CBMQOL.ProcessSprite(ally)
        CBMQOL.ProcessSprite(enemy)
        CBMQOL.ProcessSprite(held)

        -- Repeated fast-path ticks must NOT accumulate!
        for _ = 1, 20 do
            CBMQOL.ProcessSprite(pc)
            CBMQOL.ProcessSprite(ally)
        end

        local snap_on = {
            pc_emr = pc.m_effectMovementRate,
            pc_msc = pc.m_animation.m_animation.m_moveScaleCurrent,
            pc_aura = pc.m_derivedStats.m_bAuraCleansing,
            pc_mental = pc.m_derivedStats.m_nMentalSpeed,
            ally_emr = ally.m_effectMovementRate,
            ally_aura = ally.m_derivedStats.m_bAuraCleansing,
            enemy_emr = enemy.m_effectMovementRate,
            held_emr = held.m_effectMovementRate,
        }

        -- Turn Allies OFF -> ally restores immediately, PC stays boosted
        CBMQOL.SetOption("OOCAffectAllies", 0)
        CBMQOL.ProcessSprite(ally)
        local ally_after_off = ally.m_effectMovementRate

        -- Switch to +150% -> PC updates from base 9 to 23 (round(9 * 2.5))
        CBMQOL.SetOption("OOCMovementSpeed", 3)
        CBMQOL.ProcessSprite(pc)
        local pc_150 = pc.m_effectMovementRate

        -- Combat begins -> immediate exact restoration (preserving Robe of Vecna mental=2!)
        CBMQOL._state._inCombatOverride = true
        CBMQOL.ProcessSprite(pc, true)
        local snap_combat = {
            pc_emr = pc.m_effectMovementRate,
            pc_msc = pc.m_animation.m_animation.m_moveScaleCurrent,
            pc_aura = pc.m_derivedStats.m_bAuraCleansing,
            pc_mental = pc.m_derivedStats.m_nMentalSpeed,
            new_effect = pc.m_newEffect,
        }

        -- Combat ends -> boosts again
        CBMQOL._state._inCombatOverride = false
        CBMQOL.ProcessSprite(pc, true)
        local pc_after_combat = pc.m_effectMovementRate

        -- Toggle OFF -> restores immediately
        CBMQOL.SetOption("OOCMovementSpeed", 0)
        CBMQOL.SetOption("OOCCastingSpeed", 0)
        local snap_off = {
            pc_emr = pc.m_effectMovementRate,
            pc_msc = pc.m_animation.m_animation.m_moveScaleCurrent,
            pc_aura = pc.m_derivedStats.m_bAuraCleansing,
            pc_mental = pc.m_derivedStats.m_nMentalSpeed,
        }

        return {
            snap_on = snap_on,
            ally_after_off = ally_after_off,
            pc_150 = pc_150,
            snap_combat = snap_combat,
            pc_after_combat = pc_after_combat,
            snap_off = snap_off,
        }
    """)
    assert res["snap_on"]["pc_emr"] == 18
    assert res["snap_on"]["pc_msc"] == 18
    assert res["snap_on"]["pc_aura"] == 1
    assert res["snap_on"]["pc_mental"] == 10
    assert res["snap_on"]["ally_emr"] == 18
    assert res["snap_on"]["ally_aura"] == 0  # Allies never get instant casting
    assert res["snap_on"]["enemy_emr"] == 9  # Enemies never boosted
    assert res["snap_on"]["held_emr"] == 0   # Immobilized characters never un-stuck
    assert res["ally_after_off"] == 9
    assert res["pc_150"] == 23
    assert dict(res["snap_combat"]) == {"pc_emr": 9, "pc_msc": 9, "pc_aura": 0, "pc_mental": 2, "new_effect": 1}
    assert res["pc_after_combat"] == 23
    assert dict(res["snap_off"]) == {"pc_emr": 9, "pc_msc": 9, "pc_aura": 0, "pc_mental": 2}


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_tweaks_anthology_overlap_and_cutscene_and_cap(runtime):
    lua = _load_qol(runtime)
    res = lua.execute("""
        CBMQOL._state._inCombatOverride = false
        CBMQOL.SetOption("OOCMovementSpeed", 3) -- +150%
        -- Sprite with Tweaks Anthology A7_WLK1 active: must not double-stack
        local spTweaks = _makeSprite(201, 2, 18, 0, {
            effects = { { m_sourceRes = { get = function() return "A7_WLK1" end } } }
        })
        CBMQOL.ProcessSprite(spTweaks)

        -- Sprite in cutscene: must not boost
        local spCut = _makeSprite(202, 2, 9, 1, { cutscene = true })
        CBMQOL.ProcessSprite(spCut)

        -- Hasted Monk base 20 * 2.5 = 50 -> clamped safely to 40
        local spFast = _makeSprite(203, 2, 20, 2)
        CBMQOL.ProcessSprite(spFast)

        return {
            tweaks = spTweaks.m_effectMovementRate,
            cutscene = spCut.m_effectMovementRate,
            fast = spFast.m_effectMovementRate,
        }
    """)
    assert res["tweaks"] == 18
    assert res["cutscene"] == 9
    assert res["fast"] == 40


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_unpaused_inventory_modes_and_legacy_inheritance(runtime):
    lua = _load_qol(runtime, extra_lua='CZUnpausedInventoryConfig = { mode = "combat" }')
    assert lua.eval("CBMQOL.GetOption('UnpausedInventory')") == 1
    assert lua.eval("CZUnpausedInventory.queued") is True
    assert lua.eval("CZFastTraps.queued") is True

    res = lua.execute("""
        CBMQOL._state._inCombatOverride = false
        local combat_ooc = CBMQOL.ShouldUnpauseInventory()
        CBMQOL._state._inCombatOverride = true
        local combat_ic = CBMQOL.ShouldUnpauseInventory()

        CBMQOL.SetOption("UnpausedInventory", 0)
        local off_ic = CBMQOL.ShouldUnpauseInventory()

        CBMQOL.SetOption("UnpausedInventory", 2)
        CBMQOL._state._inCombatOverride = false
        local always_ooc = CBMQOL.ShouldUnpauseInventory()
        return { combat_ooc = combat_ooc, combat_ic = combat_ic, off_ic = off_ic, always_ooc = always_ooc }
    """)
    assert dict(res) == {"combat_ooc": 0, "combat_ic": 1, "off_ic": 0, "always_ooc": 1}


@pytest.mark.parametrize("runtime", RUNTIMES)
@pytest.mark.parametrize("game", FT_BUILDS)
def test_fast_traps_dynamic_period_x64_emulation(runtime, game):
    """Emulate CheckModal trampoline under Unicorn x64 for BOTH FastTraps=1 (15 ticks) and FastTraps=0 (100 ticks)."""
    image = ft_fixture(game)
    base = 0x140000000
    tramp_base = base + 0x5000000
    malloc_base = base + 0x6000000
    ks = Ks(KS_ARCH_X86, KS_MODE_64)

    mem = bytearray(image)
    tramp_mem = bytearray(0x20000)
    tramp_cursor = [0]
    malloc_mem = bytearray(0x1000)
    malloc_cursor = [0]

    def read_bytes(addr: int, n: int) -> bytes:
        if base <= addr < base + len(mem):
            off = addr - base
            return bytes(mem[off : off + n])
        if tramp_base <= addr < tramp_base + len(tramp_mem):
            off = addr - tramp_base
            return bytes(tramp_mem[off : off + n])
        if malloc_base <= addr < malloc_base + len(malloc_mem):
            off = addr - malloc_base
            return bytes(malloc_mem[off : off + n])
        raise ValueError(f"out of range read {hex(addr)}")

    def write_bytes(addr: int, data: bytes) -> None:
        if base <= addr < base + len(mem):
            off = addr - base
            mem[off : off + len(data)] = data
        elif tramp_base <= addr < tramp_base + len(tramp_mem):
            off = addr - tramp_base
            tramp_mem[off : off + len(data)] = data
        elif malloc_base <= addr < malloc_base + len(malloc_mem):
            off = addr - malloc_base
            malloc_mem[off : off + len(data)] = data
        else:
            raise ValueError(f"out of range write {hex(addr)}")

    def assemble(parts, addr: int) -> bytes:
        text = "".join(str(p) for p in parts).replace("#ENDL", "\n")
        text = text.replace("jmp short ", "jmp ")
        enc, _ = ks.asm(text, addr)
        return bytes(enc)

    lua = _make_lua(runtime)
    lua.execute(MOCK_HARNESS)
    g = lua.globals()
    g._py_EEex_GetImageBase = lambda: base
    g._py_EEex_ReadLString = lambda a, n: read_bytes(int(a), int(n)).split(b"\0", 1)[0]
    g._py_EEex_Read8 = lambda a: read_bytes(int(a), 1)[0]
    g._py_EEex_Read16 = lambda a: struct.unpack("<H", read_bytes(int(a), 2))[0]
    g._py_EEex_Read32 = lambda a: struct.unpack("<I", read_bytes(int(a), 4))[0]
    g._py_EEex_WriteU8 = lambda a, v: write_bytes(int(a), bytes([int(v) & 0xFF]))
    g._py_EEex_Write32 = lambda a, v: write_bytes(int(a), struct.pack("<I", int(v) & 0xFFFFFFFF))
    g._py_EEex_DisableCodeProtection = lambda: None
    g._py_EEex_EnableCodeProtection = lambda: None

    def eeex_malloc(sz):
        addr = malloc_base + malloc_cursor[0]
        malloc_cursor[0] += ((int(sz) + 15) // 16) * 16
        return addr

    def eeex_jit_near(tbl):
        parts = [tbl[i] for i in range(1, len(tbl) + 1)]
        addr = tramp_base + tramp_cursor[0]
        code = assemble(parts, addr)
        write_bytes(addr, code)
        tramp_cursor[0] += ((len(code) + 15) // 16) * 16
        return addr

    def eeex_jit_at(addr, tbl):
        parts = [tbl[i] for i in range(1, len(tbl) + 1)]
        code = assemble(parts, int(addr))
        write_bytes(int(addr), code)

    g._py_EEex_Malloc = eeex_malloc
    g._py_EEex_JITNear = eeex_jit_near
    g._py_EEex_JITAt = eeex_jit_at
    lua.execute("""
        for _, name in ipairs({
            "EEex_GetImageBase", "EEex_ReadLString", "EEex_Read8", "EEex_Read16", "EEex_Read32",
            "EEex_WriteU8", "EEex_Write32", "EEex_DisableCodeProtection", "EEex_EnableCodeProtection",
            "EEex_Malloc", "EEex_JITNear", "EEex_JITAt"
        }) do
            local pyfn = _G["_py_" .. name]
            _G[name] = function(...) return pyfn(...) end
        end
    """)

    lua.execute(SOURCE.read_text(encoding="utf-8"))
    lua.execute("for _, fn in ipairs(_listeners.init) do fn() end")
    assert lua.eval("CBMQOL._state.fastTrapsInstalled") is True
    period_addr = int(lua.eval("CBMQOL._state.fastTrapsPeriodAddr"))
    assert struct.unpack("<I", read_bytes(period_addr, 4))[0] == 15

    # Emulate fn+0x58 with Unicorn: Find Traps active (modal=2), tick=15, m_id=0 (not due mod 100, due mod 15)
    def run_fn58(tick: int, sprite_id: int, modal: int) -> int:
        mu = Uc(UC_ARCH_X86, UC_MODE_64)
        mu.mem_map(base, ((len(mem) + 0xFFF) // 0x1000) * 0x1000)
        mu.mem_write(base, bytes(mem))
        mu.mem_map(tramp_base, 0x20000)
        mu.mem_write(tramp_base, bytes(tramp_mem))
        mu.mem_map(malloc_base, 0x1000)
        mu.mem_write(malloc_base, bytes(malloc_mem))
        stack = 0x70000000
        sprite = 0x71000000
        mu.mem_map(stack, 0x10000)
        mu.mem_map(sprite, 0x10000)
        mu.mem_write(sprite + 0x48, struct.pack("<I", sprite_id))
        mu.mem_write(sprite + 0x3A4, struct.pack("<I", tick))
        mu.mem_write(sprite + 0x3A29, bytes([modal]))
        mu.reg_write(x86.UC_X86_REG_RSP, stack + 0x8000)
        mu.reg_write(x86.UC_X86_REG_RSI, sprite)
        mu.reg_write(x86.UC_X86_REG_EFLAGS, 0)  # ZF=0 (not mod-100 due)
        stops = {base + FT_FN + 0x5E, base + FT_FN + 0x64, base + FT_FN + 0x1DFB}
        landed = [0]

        def hook(uc, addr, size, user_data):
            if addr in stops:
                landed[0] = addr - (base + FT_FN)
                uc.emu_stop()

        mu.hook_add(UC_HOOK_CODE, hook)
        mu.emu_start(base + FT_FN + 0x58, base + FT_FN + 0x2000, count=200)
        return landed[0]

    # FastTraps = 1 (period 15): tick 15 fires extra trap pass (0x64), tick 16 exits (0x1DFB)
    assert run_fn58(15, 0, 2) == 0x64
    assert run_fn58(16, 0, 2) == 0x1DFB

    # Live toggle FastTraps = 0 (period 100): tick 15 now exits (0x1DFB, vanilla!)
    lua.execute('CBMQOL.SetOption("FastTraps", 0)')
    assert struct.unpack("<I", read_bytes(period_addr, 4))[0] == 100
    assert run_fn58(15, 0, 2) == 0x1DFB

    # Live toggle back ON (period 15): tick 15 fires again (0x64)
    lua.execute('CBMQOL.SetOption("FastTraps", 1)')
    assert struct.unpack("<I", read_bytes(period_addr, 4))[0] == 15
    assert run_fn58(15, 0, 2) == 0x64


@pytest.mark.parametrize("game_type", ("bgee", "bg2ee", "eet"))
def test_weidu_install_and_byte_exact_uninstall(tmp_path, game_type):
    if WEIDU is None or not Path(WEIDU).is_file():
        pytest.skip("WeiDU binary not present")
    game = SyntheticGame(tmp_path / game_type, game=game_type, eeex=True)
    before = {k: v for k, v in _file_tree(game.root).items() if not _is_weidu_artifact(k)}

    res = subprocess.run(
        [
            str(WEIDU), SETUP_NAME,
            "--game", str(game.root),
            "--force-install-list", str(COMPONENT),
            "--language", "0", "--use-lang", "en_us",
            "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
        ],
        cwd=game.root, capture_output=True, text=True, timeout=60, check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "SUCCESSFULLY INSTALLED" in res.stdout + res.stderr
    override_files = {k.lower(): v for k, v in _file_tree(game.override).items() if not _is_weidu_artifact(k)}
    assert "m_cbmqol.lua" in override_files
    assert override_files["m_cbmqol.lua"] == SOURCE.read_bytes()

    un = subprocess.run(
        [
            str(WEIDU), SETUP_NAME,
            "--game", str(game.root),
            "--force-uninstall-list", str(COMPONENT),
            "--language", "0", "--use-lang", "en_us",
            "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
        ],
        cwd=game.root, capture_output=True, text=True, timeout=60, check=False,
    )
    assert un.returncode == 0, un.stdout + un.stderr
    assert "SUCCESSFULLY REMOVED" in un.stdout + un.stderr
    after = {k: v for k, v in _file_tree(game.root).items() if not _is_weidu_artifact(k)}
    assert after == before


def test_weidu_without_eeex_succeeds_cleanly(tmp_path):
    if WEIDU is None or not Path(WEIDU).is_file():
        pytest.skip("WeiDU binary not present")
    game = SyntheticGame(tmp_path / "no-eeex", game="bg2ee", eeex=False)
    before = {k: v for k, v in _file_tree(game.root).items() if not _is_weidu_artifact(k)}
    res = subprocess.run(
        [
            str(WEIDU), SETUP_NAME,
            "--game", str(game.root),
            "--force-install-list", str(COMPONENT),
            "--language", "0", "--use-lang", "en_us",
            "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
        ],
        cwd=game.root, capture_output=True, text=True, timeout=60, check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "SUCCESSFULLY INSTALLED" in res.stdout + res.stderr
    assert not (game.override / "M_CBMQOL.lua").exists()
    after = {k: v for k, v in _file_tree(game.root).items() if not _is_weidu_artifact(k)}
    assert after == before
