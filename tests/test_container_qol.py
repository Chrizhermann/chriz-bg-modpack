from __future__ import annotations

import os
import re
import struct
import subprocess
from pathlib import Path

import lupa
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


REPO_ROOT = ROOT
CONTAINER_QOL_DIR = REPO_ROOT / MOD_NAME / "container-qol"
CZBAG_LUA = CONTAINER_QOL_DIR / "czbag.lua"
CZBAG_MENU = CONTAINER_QOL_DIR / "czbag.menu"
M_CZBAG_LUA = CONTAINER_QOL_DIR / "m_czbag.lua"
CZBAG_TPA = REPO_ROOT / MOD_NAME / "lib" / "cbm_container_qol.tpa"
CZBAG_DOC = REPO_ROOT / "docs" / "container-qol.md"
CZSRC_LUA = REPO_ROOT / MOD_NAME / "ui-search" / "czsrc.lua"
SETUP_TRA = REPO_ROOT / MOD_NAME / "languages" / "english" / "setup.tra"


def _lua_runtimes() -> list[tuple[str, object]]:
    runtimes: list[tuple[str, object]] = []
    for label, mod_name in (
        ("lua52", "lupa.lua52"),
        ("lua51", "lupa.lua51"),
        ("luajit21", "lupa.luajit21"),
    ):
        try:
            mod = __import__(mod_name, fromlist=["LuaRuntime"])
            runtimes.append((label, mod.LuaRuntime))
        except ImportError:
            pass
    if not runtimes:
        runtimes.append(("default", lupa.LuaRuntime))
    return runtimes


LUA_RUNTIMES = _lua_runtimes()


def _pack_itm_with_learn_spell(spell_res: str, *, spell_level_meta: int = 1, lore_value: int = 0, max_stack: int = 1) -> bytes:
    # Build real V1 ITM binary with ab[0] at 0x72 and ab[1] (learn effect 147) at 0xAA, ef[0] at 0xE2
    buf = bytearray(0x72 + 2 * 0x38 + 0x30)
    buf[0:8] = b"ITM V1  "
    struct.pack_into("<H", buf, 0x1C, 11)          # itemType = 11 (scroll)
    struct.pack_into("<H", buf, 0x38, max_stack)   # maxStackable
    struct.pack_into("<H", buf, 0x42, lore_value)  # loreValue
    struct.pack_into("<I", buf, 0x64, 0x72)        # abilityOffset
    struct.pack_into("<H", buf, 0x68, 2)           # abilityCount = 2
    struct.pack_into("<I", buf, 0x6A, 0x72 + 2 * 0x38)  # effectsOffset

    # ab[0]: dummy cast ability at 0x72
    ab0 = 0x72
    buf[ab0 + 0x00] = 3  # magical
    buf[ab0 + 0x0C] = 1  # target

    # ab[1]: learn spell ability at 0xAA (must use stride 0x38, NOT 0x72)
    ab1 = 0x72 + 0x38
    buf[ab1 + 0x00] = 3
    buf[ab1 + 0x0C] = 5
    struct.pack_into("<H", buf, ab1 + 0x1E, 1)  # effectCount = 1
    struct.pack_into("<H", buf, ab1 + 0x20, 0)  # startingEffect = 0
    struct.pack_into("<H", buf, ab1 + 0x22, 1)  # charges = 1
    buf[ab1 + 0x24] = 1

    # ef[0]: op147 Learn Spell
    ef0 = 0x72 + 2 * 0x38
    struct.pack_into("<H", buf, ef0 + 0x00, 147)
    buf[ef0 + 0x02] = 1
    buf[ef0 + 0x03] = spell_level_meta
    buf[ef0 + 0x0C] = 1
    raw_res = spell_res.upper().encode("ascii")[:8].ljust(8, b"\x00")
    buf[ef0 + 0x14 : ef0 + 0x1C] = raw_res
    return bytes(buf)


def _setup_lua_harness(runtime_cls, *, german: bool = False, iwd: bool = False):
    lua = runtime_cls(unpack_returned_tuples=True)
    czbag_src = CZBAG_LUA.read_text(encoding="utf-8")
    lua.execute(
        """
        uiStrings = {}
        characters = {
            [1] = {
                name = "Imoen",
                equipment = {
                    bag = { empty = 0, id = 10, item = { res = "BAG03", isBag = 1, identified = 1 } },
                    misc0 = { empty = 0, id = 11, item = { res = "MISC07", isBag = 0, identified = 1 } },
                }
            }
        }
        id = 1
        selectedSlot = "misc0"
        itemDesc = {}
        store = { storeItems = {}, groupItems = {} }
        TEXT_popup_info = nil

        TEST_SOUNDS = {}
        TEST_POPUPS = {}
        TEST_EFFECTS = {}
        TEST_BINARY_MEM = {}
        TEST_2DA = {
            ENGINEST = {},
            INTMOD = {
                ["8"]  = { LEARN_SPELL = "0",  MAX_SPELL_LEVEL = "0", MAX_SPELLS_PER_LEVEL = "0"  },
                ["9"]  = { LEARN_SPELL = "35", MAX_SPELL_LEVEL = "4", MAX_SPELLS_PER_LEVEL = "6"  },
                ["10"] = { LEARN_SPELL = "40", MAX_SPELL_LEVEL = "5", MAX_SPELLS_PER_LEVEL = "7"  },
                ["18"] = { LEARN_SPELL = "85", MAX_SPELL_LEVEL = "9", MAX_SPELLS_PER_LEVEL = "18" },
                ["19"] = { LEARN_SPELL = "95", MAX_SPELL_LEVEL = "9", MAX_SPELLS_PER_LEVEL = "99" },
            }
        }
        TEST_RESOURCES = { ITM = {}, SPL = {} }
        TEST_MENU_STACK = { STORE_BUYSELL = true }
        TEST_PORTRAITS = {}
        TEST_SELECTED_ID = 100
        TEST_ORIG_IDENTIFY_CALLS = {}
        TEST_MAX_BAG_CAPACITY = 999
        TEST_FAIL_LEARN_ROLL = false
        TEST_MP_MODE = { multi = false, host = true }
        TEST_ACTIONS = {}
        TEST_COMPRESS_CALLS = 0

        function getUiString(k) return uiStrings[k] or k end
        function Infinity_FetchString(ref) return "STR#" .. tostring(ref) end
        function Infinity_PlaySound(s) TEST_SOUNDS[#TEST_SOUNDS + 1] = s end
        function Infinity_IsMenuOnStack(name) return TEST_MENU_STACK[name] == true end
        function Infinity_PushMenu(name)
            TEST_MENU_STACK[name] = true
            if name == "POPUP_INFO" then
                TEST_POPUPS[#TEST_POPUPS + 1] = TEXT_popup_info
            end
        end
        function Infinity_PopMenu(name)
            if name then TEST_MENU_STACK[name] = false
            elseif TEST_MENU_STACK.ITEM_IDENTIFY then TEST_MENU_STACK.ITEM_IDENTIFY = false
            else TEST_MENU_STACK.ITEM_DESCRIPTION = false end
        end

        function showItemDescription(item, mode, extra)
            itemDesc.item = item
            itemDesc.mode = mode
            itemDesc.storeItem = extra
            TEST_MENU_STACK.ITEM_DESCRIPTION = true
        end
        function itemDescLeftButtonEnabled() return (itemDesc.mode == 1 and itemDesc.item and itemDesc.item.isBag) or 0 end
        function itemDescLeftButtonText() return "OPEN_CONTAINER_BUTTON" end
        function itemDescLeftButtonAction() end
        function itemDescRightButtonEnabled() return 0 end
        function itemDescRightButtonText() return "" end
        function itemDescRightButtonAction() end

        function Infinity_GetSpellIdentifyEnabled(itemId) TEST_ORIG_IDENTIFY_CALLS[#TEST_ORIG_IDENTIFY_CALLS + 1] = {"get_spell", itemId}; return 0 end
        function Infinity_OnSpellIdentify(itemId) TEST_ORIG_IDENTIFY_CALLS[#TEST_ORIG_IDENTIFY_CALLS + 1] = {"on_spell", itemId} end
        function Infinity_GetScrollIdentifyEnabled(itemId) TEST_ORIG_IDENTIFY_CALLS[#TEST_ORIG_IDENTIFY_CALLS + 1] = {"get_scroll", itemId}; return 0 end
        function Infinity_OnScrollIdentify(itemId) TEST_ORIG_IDENTIFY_CALLS[#TEST_ORIG_IDENTIFY_CALLS + 1] = {"on_scroll", itemId} end

        function EEex_ReadU8(addr) return TEST_BINARY_MEM[addr] or 0 end
        function EEex_ReadU16(addr) return (TEST_BINARY_MEM[addr] or 0) + (TEST_BINARY_MEM[addr + 1] or 0) * 256 end
        function EEex_ReadU32(addr)
            return (TEST_BINARY_MEM[addr] or 0)
                + (TEST_BINARY_MEM[addr + 1] or 0) * 256
                + (TEST_BINARY_MEM[addr + 2] or 0) * 65536
                + (TEST_BINARY_MEM[addr + 3] or 0) * 16777216
        end
        function EEex_ReadLString(addr, len)
            local t = {}
            for i = 0, len - 1 do
                local b = TEST_BINARY_MEM[addr + i] or 0
                if b == 0 then break end
                t[#t + 1] = string.char(b)
            end
            return table.concat(t)
        end
        function EEex_UDToPtr(obj)
            if type(obj) == "table" and obj._ptr then return obj._ptr end
            return 0
        end

        function EEex_Resource_Load2DA(res)
            local tbl = TEST_2DA[string.upper(res)]
            if not tbl then return nil end
            return {
                getAtLabels = function(_, col, row)
                    if type(tbl[row]) == "table" then return tbl[row][col] end
                    return tbl[row]
                end,
                findRowLabel = function(_, row)
                    return tbl[row] and 0 or -1
                end,
                getAtPoint = function(_, _c, _r) return nil end,
            }
        end
        function EEex_Resource_Demand(res, ext)
            local t = TEST_RESOURCES[string.upper(ext)]
            return t and t[string.upper(res)] or nil
        end
        function EEex_Sprite_GetInPortrait(idx) return TEST_PORTRAITS[idx] end
        function EEex_Sprite_GetSelectedID() return TEST_SELECTED_ID end
        function EEex_Sprite_GetSelected()
            for idx = 0, 5 do
                if TEST_PORTRAITS[idx] and TEST_PORTRAITS[idx].m_id == TEST_SELECTED_ID then
                    return TEST_PORTRAITS[idx]
                end
            end
            return nil
        end
        function EEex_GameObject_ApplyEffect(sprite, args)
            TEST_EFFECTS[#TEST_EFFECTS + 1] = { spriteId = sprite.m_id, args = args }
            if args.effectID == 147 and not TEST_FAIL_LEARN_ROLL then
                local spl = TEST_RESOURCES.SPL[string.upper(args.res or "")]
                local lvl = spl and spl.spellLevel or 1
                sprite._knownMage[lvl] = sprite._knownMage[lvl] or {}
                sprite._knownMage[lvl][#sprite._knownMage[lvl] + 1] = args.res
            end
        end
        function EEex_Action_ExecuteResponseStringOnAIBaseInstantly(resp, sprite)
            TEST_ACTIONS[#TEST_ACTIONS + 1] = { resp = resp, spriteId = sprite.m_id }
            local destroyRes = resp:match('DestroyItem%("([^"]+)"%)')
            if destroyRes and sprite and sprite.m_equipment and sprite.m_equipment.m_items then
                local items = sprite.m_equipment.m_items
                for slot = 15, 34 do
                    local it = items:get(slot)
                    if it and string.upper(it.pRes.resref:get()) == string.upper(destroyRes) then
                        items:set(slot, nil)
                        break
                    end
                end
            end
        end
        EEex_Options_Option = { new = function(o) return setmetatable(o, { __index = { get = function(s) return s._val ~= nil and s._val or s.default end, set = function(s, v) s._val = v; if s.onChange then s:onChange() end end } }) end }
        EEex_Options_ToggleType = { new = function() return {} end }
        EEex_Options_ClampedAccessor = { new = function(o) return o end }
        EEex_Options_NumberLuaStorage = { new = function(o) return o end }
        EEex_Options_ToggleWidget = { new = function() return {} end }
        EEex_Options_DisplayEntry = { new = function(o) return o end }
        TEST_OPTIONS = {}
        TEST_OPTION_TABS = {}
        function EEex_Options_Register(k, opt) TEST_OPTIONS[k] = opt end
        function EEex_Options_Get(k) return TEST_OPTIONS[k] end
        function EEex_Options_AddTab(lbl, fn) TEST_OPTION_TABS[lbl] = fn end

        e = {
            IsMultiplayer = function() return TEST_MP_MODE.multi end,
            IsHosting = function() return TEST_MP_MODE.host end,
        }

        function _makeRes(s) return { get = function() return s end } end
        function _makeStoreFileItem(res, stock, usage0, flags)
            return {
                m_spell = _makeRes(res),
                m_nInStock = stock,
                m_dynamicFlags = flags or 1,
                _usage0 = usage0 or 1,
                m_usageCount = {
                    get = function(self) return flags and usage0 or usage0 end, -- overwritten below
                    set = function(self, idx, v) self._parent._usage0 = v end,
                },
            }
        end
        function _mkFileItem(res, stock, usage0, flags)
            local obj = {
                m_spell = _makeRes(res),
                m_nInStock = stock,
                m_dynamicFlags = (flags ~= nil) and flags or 1,
                _u0 = usage0 or 1,
            }
            obj.m_usageCount = {
                get = function(_, _i) return obj._u0 end,
                set = function(_, _i, v) obj._u0 = v end,
            }
            return obj
        end
        function _mkSprite(id, cls, intVal, loreVal, opts)
            opts = opts or {}
            local equipMap = opts.equip or {}
            local knownMage = opts.knownMage or {}
            local memMage = opts.memMage or {}
            local sp = {
                m_id = id,
                m_pos = { x = 100, y = 200 },
                m_typeAI = { m_Class = cls },
                m_baseStats = {
                    m_flags = opts.flags or 0,
                    m_level1 = opts.level1 or 5,
                    m_level2 = opts.level2 or 0,
                    m_mageSpecialization = opts.spec or 0x4000,
                    m_mageSpecUpperWord = opts.specHi or 0,
                },
                m_derivedStats = {
                    m_nINT = intVal,
                    m_nLore = loreVal,
                },
                _knownMage = knownMage,
                _memMage = memMage,
                m_equipment = {
                    m_items = {
                        get = function(_, slot) return equipMap[slot] end,
                        set = function(_, slot, v) equipMap[slot] = v end,
                    }
                },
                GetKnownSpellMage = function(self, lvl0, idx0)
                    local arr = self._knownMage[lvl0 + 1]
                    if not arr or not arr[idx0 + 1] then return nil end
                    local s = arr[idx0 + 1]
                    return { m_knownSpellId = _makeRes(s) }
                end,
                GetMemorizedSpellMage = function(self, lvl0, idx0)
                    local arr = self._memMage[lvl0 + 1]
                    return arr and arr[idx0 + 1] or nil
                end,
                GetMemorizedSpellInnate = function() return nil end,
            }
            return sp
        end

        function TEST_REBUILD_UI_FROM_STORE()
            local es = EngineGlobals.g_pBaldurChitin.m_pEngineStore
            local nodes = {}
            local rows = {}
            local cur = 0
            for raw0 = 0, #es.m_pStore.m_lInventory._nodes - 1 do
                local fi = es.m_pStore.m_lInventory._nodes[raw0 + 1]
                if fi.m_nInStock > 0 then
                    local res = fi.m_spell:get()
                    local idFlag = ((fi.m_dynamicFlags % 2) == 1) and 1 or 0
                    local cItem = {
                        m_flags = idFlag,
                        m_useCount1 = fi._u0,
                        pRes = { resref = _makeRes(res) },
                    }
                    nodes[#nodes + 1] = { m_nSlot = cur, m_pItem = cItem }
                    local itmMeta = TEST_RESOURCES.ITM[string.upper(res)]
                    rows[#rows + 1] = {
                        label = "Item " .. res,
                        highlight = 0,
                        clickable = 1,
                        valid = (itmMeta and itmMeta._unusable) and 0 or 1,
                        amountSelected = 0,
                        maxCount = fi.m_nInStock,
                        numInStock = fi.m_nInStock,
                        item = {
                            res = res,
                            name = res,
                            description = idFlag == 1 and ("ID Desc " .. res) or ("Unid Desc " .. res),
                            identified = idFlag,
                            isBag = (itmMeta and itmMeta.isBag) or 0,
                            tint = (idFlag == 0) and "STORTIN2" or ((itmMeta and itmMeta._unusable) and "STORTINT" or ""),
                            count = math.max(fi.m_nInStock, fi._u0),
                            stackSize = fi._u0,
                        }
                    }
                end
                cur = cur + 1
            end
            es.m_lStoreItems._nodes = nodes
            store.storeItems = rows
        end

        storeScreen = {
            _isContainer = true,
            _isCloseBag = false,
            _orderable = true,
            _menuLoaded = false,
            IsContainer = function(self) return self._isContainer end,
            IsCloseBagButtonClickable = function(self) return self._isCloseBag end,
            IsSpriteOrderable = function(self) return self._orderable end,
            SelectStoreItem = function(_, idx0, sel)
                local r = store.storeItems[idx0 + 1]
                if r then r.highlight = sel and 1 or 0 end
            end,
            SetStoreItemCount = function(_, idx0, cnt)
                local r = store.storeItems[idx0 + 1]
                if r then r.amountSelected = cnt end
            end,
            SelectGroupItem = function(_, idx0, sel)
                local r = store.groupItems[idx0 + 1]
                if r then r.highlight = sel and 1 or 0 end
            end,
            SetGroupItemCount = function(_, idx0, cnt)
                local r = store.groupItems[idx0 + 1]
                if r then r.amountSelected = cnt end
            end,
            IsSellItemButtonClickable = function()
                local es = EngineGlobals.g_pBaldurChitin.m_pEngineStore
                local bagNodes = es.m_pStore.m_lInventory._nodes
                local selCount = 0
                local addedSlots = 0
                local curUsed = 0
                for _, fi in ipairs(bagNodes) do
                    if fi.m_nInStock > 0 then curUsed = curUsed + 1 end
                end
                for _, r in ipairs(store.groupItems) do
                    if (r.highlight or 0) == 1 then
                        selCount = selCount + 1
                        local hdr = TEST_RESOURCES.ITM[string.upper(r.item.res)]
                        local canMerge = false
                        if hdr and hdr.maxStackable > 1 then
                            for _, fi in ipairs(bagNodes) do
                                if fi.m_nInStock > 0 and string.upper(fi.m_spell:get()) == string.upper(r.item.res) then
                                    canMerge = true
                                    break
                                end
                            end
                        end
                        if not canMerge then
                            addedSlots = addedSlots + 1
                        end
                    end
                end
                if selCount == 0 then return false end
                return (curUsed + addedSlots) <= TEST_MAX_BAG_CAPACITY
            end,
            OnSellItemButtonClick = function()
                local es = EngineGlobals.g_pBaldurChitin.m_pEngineStore
                local remaining = {}
                for _, r in ipairs(store.groupItems) do
                    if (r.highlight or 0) == 1 then
                        local amt = (r.amountSelected and r.amountSelected > 0) and r.amountSelected or (r.count or 1)
                        table.insert(es.m_pStore.m_lInventory._nodes, _mkFileItem(r.item.res, amt, 1, r.item.identified))
                        table.insert(EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_aServerStore[0]._nodes_ref.m_lInventory._nodes, _mkFileItem(r.item.res, amt, 1, r.item.identified))
                    else
                        remaining[#remaining + 1] = r
                    end
                end
                store.groupItems = remaining
                storeScreen:UpdateBuySellPanel()
            end,
            OnBuyItemButtonClick = function()
                TEST_ON_BUY_CALLED = (TEST_ON_BUY_CALLED or 0) + 1
                local sprite = EEex_Sprite_GetSelected()
                if not sprite then return end
                for i, r in ipairs(store.storeItems) do
                    if (r.highlight or 0) == 1 then
                        for slot = 15, 34 do
                            if sprite.m_equipment.m_items:get(slot) == nil then
                                sprite.m_equipment.m_items:set(slot, {
                                    pRes = { resref = _makeRes(r.item.res) },
                                    m_flags = 1,
                                    m_useCount1 = 1,
                                })
                                break
                            end
                        end
                        local fi = EngineGlobals.g_pBaldurChitin.m_pEngineStore.m_pStore.m_lInventory._nodes[r.item._czBagRawSlot + 1]
                        if fi then fi.m_nInStock = fi.m_nInStock - 1 end
                        break
                    end
                end
                storeScreen:UpdateBuySellPanel()
            end,
            UpdateBuySellPanel = function()
                TEST_REBUILD_UI_FROM_STORE()
            end,
        }

        MAIN_BAG_NODES = { _nodes = {} }
        SRV_BAG_NODES  = { _nodes = {} }
        MAIN_BAG_STORE = {
            _ptr = 0x1000,
            m_resref = _makeRes("BAG03"),
            m_header = { m_nStoreType = 5, m_nMaxItems = 999 },
            m_lInventory = MAIN_BAG_NODES,
        }
        SRV_BAG_STORE = {
            _ptr = 0x2000,
            m_resref = _makeRes("BAG03"),
            m_header = { m_nStoreType = 5, m_nMaxItems = 999 },
            m_lInventory = SRV_BAG_NODES,
        }
        SRV_BAG_NODES._nodes_ref = SRV_BAG_STORE

        EngineGlobals = {
            g_pBaldurChitin = {
                m_pEngineStore = {
                    m_pStore = MAIN_BAG_STORE,
                    m_pBag = nil,
                    m_cResStore = _makeRes("BAG03"),
                    m_cResBag = _makeRes(""),
                    m_cAIProprietor = { m_EnemyAlly = 2 },
                    m_lStoreItems = { _nodes = {} },
                },
                m_pObjectGame = {
                    m_nCombatCounter = 0,
                    m_bInCutscene = 0,
                    m_aServerStore = {
                        [0] = {
                            _ptr = 0x2000,
                            m_resref = _makeRes("BAG03"),
                            m_header = { m_nStoreType = 5 },
                            m_lInventory = SRV_BAG_NODES,
                            _nodes_ref = SRV_BAG_STORE,
                        }
                    },
                },
            }
        }
        """
    )

    if german:
        lua.execute('uiStrings.CLOSE_CONTAINER_BUTTON = "BEHÄLTER SCHLIEßEN"; uiStrings.IDENTIFY_BUTTON = "IDENTIFIZIEREN"')
    else:
        lua.execute('uiStrings.CLOSE_CONTAINER_BUTTON = "CLOSE CONTAINER"; uiStrings.IDENTIFY_BUTTON = "IDENTIFY"')

    if iwd:
        lua.execute(
            """
            TEST_2DA.ENGINEST = {
                STRREF_GUI_LOWER_COPYSPELL = "17104",
                STRREF_GUI_LOWER_DRINKPOTION = "19392",
                STRREF_GUI_LOWER_IDENTIFY = "14133",
                STRREF_GUI_MIXED_LEARNSPELLSUCCEEDED = "10830",
                STRREF_GUI_MIXED_LEARNSPELLFAILED = "10831",
                STRREF_GUI_MIXED_LEARNSPELLFAILED_ALREADYKNOWN = "34735",
                STRREF_GUI_MIXED_LEARNSPELLFAILED_INVALIDSCHOOL = "34736",
                STRREF_GUI_MIXED_LEARNSPELLFAILED_LOWINT = "32097",
                STRREF_GUI_MAX_SPELL_LEVEL = "40926",
                STRREF_GUI_MAX_SPELLS_PER_LEVEL = "40927",
            }
            """
        )
    else:
        lua.execute(
            """
            TEST_2DA.ENGINEST = {
                STRREF_GUI_LOWER_COPYSPELL = "17104",
                STRREF_GUI_LOWER_DRINKPOTION = "19392",
                STRREF_GUI_LOWER_IDENTIFY = "14133",
                STRREF_GUI_MIXED_LEARNSPELLSUCCEEDED = "10830",
                STRREF_GUI_MIXED_LEARNSPELLFAILED = "10831",
                STRREF_GUI_MIXED_LEARNSPELLFAILED_ALREADYKNOWN = "72873",
                STRREF_GUI_MIXED_LEARNSPELLFAILED_INVALIDSCHOOL = "72874",
                STRREF_GUI_MIXED_LEARNSPELLFAILED_LOWINT = "32097",
                STRREF_GUI_MAX_SPELL_LEVEL = "103150",
                STRREF_GUI_MAX_SPELLS_PER_LEVEL = "103151",
            }
            """
        )

    lua.execute(czbag_src)
    lua.execute(
        """
        CZBAG._testCompressStore = function(cStore)
            TEST_COMPRESS_CALLS = TEST_COMPRESS_CALLS + 1
            local kept = {}
            for _, fi in ipairs(cStore.m_lInventory._nodes) do
                if fi.m_nInStock > 0 then
                    kept[#kept + 1] = fi
                end
            end
            cStore.m_lInventory._nodes = kept
        end
        """
    )
    return lua


# ---------------------------------------------------------------------------
# Static & Negative Guardrails
# ---------------------------------------------------------------------------


def test_no_batch_learn_code_or_ui_present() -> None:
    forbidden = ("learnall", "learn_all", "batchlearn", "batch_learn", "alle neuen zauber")
    for path in (CZBAG_LUA, CZBAG_MENU, M_CZBAG_LUA, CZBAG_TPA, CZBAG_DOC, SETUP_TRA):
        text = path.read_text(encoding="utf-8").lower()
        for needle in forbidden:
            assert needle not in text, f"Forbidden batch-learn token {needle!r} found in {path}"


def test_czbag_menu_structure() -> None:
    menu_text = CZBAG_MENU.read_text(encoding="utf-8")
    assert "CZBAG_PROTOTYPES" in menu_text
    assert "CZBAG_PROTO_StoreAllBtn" in menu_text
    assert "CZBAG.IsStoreAllVisible()" in menu_text
    assert "CZBAG.IsStoreAllClickable()" in menu_text
    assert "CZBAG.GetStoreAllButtonText()" in menu_text
    assert "CZBAG.OnStoreAllClick()" in menu_text
    assert menu_text.count("{") == menu_text.count("}")


# ---------------------------------------------------------------------------
# WeiDU 249 Installer & Uninstall Verification
# ---------------------------------------------------------------------------


def test_weidu_tp2_parse_check() -> None:
    if not WEIDU:
        pytest.skip("WEIDU_BIN not available")
    proc = subprocess.run(
        [str(WEIDU), "--no-exit-pause", "--parse-check", "tp2", str(REPO_ROOT / SETUP_NAME)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + "\n" + proc.stderr


@pytest.mark.parametrize("game_type", ("bgee", "bg2ee", "eet", "iwdee"))
@pytest.mark.parametrize("eeex", (True, False))
def test_weidu_parse_check_and_install_matrix(tmp_path: Path, game_type: str, eeex: bool) -> None:
    if not WEIDU:
        pytest.skip("WEIDU_BIN not available")

    game_dir = tmp_path / f"game-{game_type}-{'eeex' if eeex else 'plain'}"
    if game_type == "iwdee":
        game_root = _make_iwdee_game(game_dir, eeex=eeex)
    else:
        game_root = SyntheticGame(game_dir, game=game_type, eeex=eeex).root

    before = {k: v for k, v in _file_tree(game_root).items() if not _is_weidu_artifact(k)}

    inst = subprocess.run(
        [
            str(WEIDU), SETUP_NAME,
            "--game", str(game_root),
            "--force-install-list", "709",
            "--language", "0", "--use-lang", "en_us",
            "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
        ],
        cwd=game_root,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert inst.returncode == 0, inst.stdout + "\n" + inst.stderr
    assert "SUCCESSFULLY INSTALLED" in inst.stdout + inst.stderr

    after_map = {k: v for k, v in _file_tree(game_root).items() if not _is_weidu_artifact(k)}
    expected_files = (
        ("m_czbag.lua", "OVERRIDE/M_CZBAG.LUA"),
        ("czbag.lua", "OVERRIDE/CZBAG.LUA"),
        ("czbag.menu", "OVERRIDE/CZBAG.MENU"),
    )
    for src_name, dest_key in expected_files:
        if eeex:
            assert after_map[dest_key] == (CONTAINER_QOL_DIR / src_name).read_bytes()
        else:
            assert dest_key not in after_map

    uninst = subprocess.run(
        [
            str(WEIDU), SETUP_NAME,
            "--game", str(game_root),
            "--force-uninstall-list", "709",
            "--language", "0", "--use-lang", "en_us",
            "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
        ],
        cwd=game_root,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert uninst.returncode == 0, uninst.stdout + "\n" + uninst.stderr
    after = {k: v for k, v in _file_tree(game_root).items() if not _is_weidu_artifact(k)}
    assert after == before


# ---------------------------------------------------------------------------
# Cross-Runtime Behavioral Verification (Lua 5.1 / 5.2 / LuaJIT 2.1)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("rt_name,rt_cls", LUA_RUNTIMES, ids=[x[0] for x in LUA_RUNTIMES])
def test_strict_own_inventory_security_gates(rt_name: str, rt_cls) -> None:
    lua = _setup_lua_harness(rt_cls)
    lua.execute(
        """
        TEST_PORTRAITS[0] = _mkSprite(100, 1, 18, 10, {
            equip = { [20] = { pRes = { resref = _makeRes("BAG03") } } }
        })
        """
    )
    assert lua.eval("CZBAG.IsOwnInventoryContainer()") is True

    # 1. Merchant store (m_nStoreType == 0) -> blocked
    lua.execute("MAIN_BAG_STORE.m_header.m_nStoreType = 0")
    assert lua.eval("CZBAG.IsOwnInventoryContainer()") is False
    lua.execute("MAIN_BAG_STORE.m_header.m_nStoreType = 5")

    # 2. Bag opened inside a merchant store (IsCloseBagButtonClickable / m_pBag ~= nil / m_cResBag ~= m_cResStore) -> blocked
    lua.execute("storeScreen._isCloseBag = true")
    assert lua.eval("CZBAG.IsOwnInventoryContainer()") is False
    lua.execute("storeScreen._isCloseBag = false")
    lua.execute('EngineGlobals.g_pBaldurChitin.m_pEngineStore.m_pBag = { _ptr = 0x3000 }')
    assert lua.eval("CZBAG.IsOwnInventoryContainer()") is False
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pEngineStore.m_pBag = nil")
    lua.execute('EngineGlobals.g_pBaldurChitin.m_pEngineStore.m_cResBag = _makeRes("BAG04")')
    assert lua.eval("CZBAG.IsOwnInventoryContainer()") is False
    lua.execute('EngineGlobals.g_pBaldurChitin.m_pEngineStore.m_cResBag = _makeRes("")')

    # 3. Neutral/Merchant proprietor (EA != 2) -> blocked
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pEngineStore.m_cAIProprietor.m_EnemyAlly = 128")
    assert lua.eval("CZBAG.IsOwnInventoryContainer()") is False
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pEngineStore.m_cAIProprietor.m_EnemyAlly = 2")

    # 4. Unbought merchant bag (BAG03 not in any portrait 0..5 slots 0..38) -> blocked
    lua.execute("TEST_PORTRAITS[0].m_equipment.m_items:set(20, nil)")
    assert lua.eval("CZBAG.IsOwnInventoryContainer()") is False
    lua.execute('TEST_PORTRAITS[0].m_equipment.m_items:set(20, { pRes = { resref = _makeRes("BAG03") } })')

    # 5. World container / quickloot -> blocked
    lua.execute("TEST_MENU_STACK.WORLD_CONTAINER = true")
    assert lua.eval("CZBAG.IsOwnInventoryContainer()") is False
    lua.execute("TEST_MENU_STACK.WORLD_CONTAINER = false")

    # 6. Toggle off disables cleanly
    lua.execute("CZBAG.SetEnabled(false)")
    assert lua.eval("CZBAG.IsOwnInventoryContainer()") is False
    lua.execute("CZBAG.SetEnabled(true)")
    assert lua.eval("CZBAG.IsOwnInventoryContainer()") is True


@pytest.mark.parametrize("rt_name,rt_cls", LUA_RUNTIMES, ids=[x[0] for x in LUA_RUNTIMES])
def test_manual_itm_binary_scroll_inspection_and_write_magic_full_backpack(rt_name: str, rt_cls) -> None:
    lua = _setup_lua_harness(rt_cls, iwd=True)

    # Load real ITM binary bytes for SCRL1B (with learn ability in ab[1] at 0xAA, stride 0x38!)
    itm_bytes = _pack_itm_with_learn_spell("SPWI201", spell_level_meta=2, lore_value=0, max_stack=5)
    base_addr = 0x500000
    mem = lua.globals().TEST_BINARY_MEM
    for i, b in enumerate(itm_bytes):
        mem[base_addr + i] = b

    lua.execute(
        f"""
        TEST_RESOURCES.ITM.SCRL1B = {{
            _ptr = {base_addr},
            itemType = 11,
            loreValue = 0,
            maxStackable = 5,
            abilityCount = 2,
            abilityOffset = 0x72,
            effectsOffset = 0xE2,
        }}
        TEST_RESOURCES.SPL.SPWI201 = {{ itemType = 1, spellLevel = 2, notUsableBy = 0 }}
        TEST_RESOURCES.SPL.SPWI202 = {{ itemType = 1, spellLevel = 2, notUsableBy = 0x0040 }} -- barred for Abjurer 0x0040
        TEST_RESOURCES.SPL.SPWI501 = {{ itemType = 1, spellLevel = 5, notUsableBy = 0 }}
        TEST_RESOURCES.SPL.SPWI203 = {{ itemType = 1, spellLevel = 2, notUsableBy = 0 }}
        TEST_RESOURCES.ITM.SCRLBAR = {{ itemType = 11, loreValue = 0, maxStackable = 5, abilityCount = 2, _abilities = {{ {{}}, {{ effects = {{ {{ effectID = 147, res = "SPWI202" }} }} }} }} }}
        TEST_RESOURCES.ITM.SCRL50  = {{ itemType = 11, loreValue = 0, maxStackable = 5, abilityCount = 2, _abilities = {{ {{}}, {{ effects = {{ {{ effectID = 147, res = "SPWI501" }} }} }} }} }}
        TEST_RESOURCES.ITM.SCRLKNN = {{ itemType = 11, loreValue = 0, maxStackable = 5, abilityCount = 2, _abilities = {{ {{}}, {{ effects = {{ {{ effectID = 147, res = "SPWI203" }} }} }} }} }}

        -- 16/16 completely FULL backpack (slots 15..34 all occupied!)
        local fullEquip = {{ [20] = {{ pRes = {{ resref = _makeRes("BAG03") }} }} }}
        for s = 15, 34 do
            if not fullEquip[s] then fullEquip[s] = {{ pRes = {{ resref = _makeRes("MISC07") }} }} end
        end
        TEST_PORTRAITS[0] = _mkSprite(100, 1, 18, 10, {{
            equip = fullEquip,
            knownMage = {{ [2] = {{ "SPWI203" }} }},
        }})
        TEST_PORTRAITS[1] = _mkSprite(101, 2, 18, 0, {{ equip = {{}} }})    -- Fighter
        TEST_PORTRAITS[2] = _mkSprite(102, 19, 18, 0, {{ equip = {{}} }})   -- Sorcerer
        TEST_PORTRAITS[3] = _mkSprite(103, 7, 18, 0, {{ equip = {{}}, flags = 0x18, level1 = 3, level2 = 5 }})  -- Inactive Dual Mage->Fighter
        TEST_PORTRAITS[4] = _mkSprite(104, 7, 18, 0, {{ equip = {{}}, flags = 0x18, level1 = 6, level2 = 5 }})  -- Reactivated Dual
        TEST_PORTRAITS[5] = _mkSprite(105, 5, 18, 0, {{ equip = {{}} }})    -- Bard

        MAIN_BAG_NODES._nodes = {{
            _mkFileItem("SCRL1B", 2, 1, 1),
            _mkFileItem("SCRLBAR", 1, 1, 1),
            _mkFileItem("SCRL50", 1, 1, 1),
            _mkFileItem("SCRLKNN", 1, 1, 1),
        }}
        SRV_BAG_NODES._nodes = {{
            _mkFileItem("SCRL1B", 2, 1, 1),
            _mkFileItem("SCRLBAR", 1, 1, 1),
            _mkFileItem("SCRL50", 1, 1, 1),
            _mkFileItem("SCRLKNN", 1, 1, 1),
        }}
        storeScreen:UpdateBuySellPanel()
        """
    )

    # Confirm manual ITM binary parser decoded SCRL1B -> SPWI201 level 2
    assert lua.eval('CZBAG.InspectArcaneScroll("SCRL1B").spellResRef') == "SPWI201"
    assert lua.eval('CZBAG.InspectArcaneScroll("SCRL1B").spellLevel') == 2

    # Non-caster (Fighter), Sorcerer, and inactive Dual-Class disabled; Active Dual & Bard enabled
    for pid, expected in ((101, 0), (102, 0), (103, 0), (104, 1), (105, 1), (100, 1)):
        lua.execute(f"TEST_SELECTED_ID = {pid}; showItemDescription(store.storeItems[1].item, 1, 1)")
        assert lua.eval("itemDescRightButtonEnabled()") == expected, f"class pid={pid} failed"

    # Right-click SCRL1B as Mage (full 16/16 pack): first learn roll FAILS -> EFF_M10, 1 scroll consumed (2 -> 1)
    lua.execute("TEST_FAIL_LEARN_ROLL = true; showItemDescription(store.storeItems[1].item, 1, 1); itemDescRightButtonAction()")
    assert lua.eval("MAIN_BAG_NODES._nodes[1].m_nInStock") == 1
    assert lua.eval("SRV_BAG_NODES._nodes[1].m_nInStock") == 1
    assert lua.eval("TEST_SOUNDS[#TEST_SOUNDS]") == "EFF_M10"
    assert lua.eval("TEST_POPUPS[#TEST_POPUPS]") == 10831

    # Second attempt SUCCEEDS -> GAM_44, strref 10830, last scroll removed + compressed!
    lua.execute("TEST_FAIL_LEARN_ROLL = false; showItemDescription(store.storeItems[1].item, 1, 1); itemDescRightButtonAction()")
    assert lua.eval("#MAIN_BAG_NODES._nodes") == 3
    assert lua.eval("#SRV_BAG_NODES._nodes") == 3
    assert lua.eval("TEST_COMPRESS_CALLS") >= 2
    assert lua.eval("TEST_SOUNDS[#TEST_SOUNDS]") == "GAM_44"
    assert lua.eval("TEST_POPUPS[#TEST_POPUPS]") == 10830
    assert lua.eval('(CZBAG.HasKnownMageSpell(TEST_PORTRAITS[0], 2, "SPWI201"))') is True

    # Already known refusal (SCRLKNN = SPWI203): IWD strref 34735, ZERO scroll consumption!
    lua.execute("showItemDescription(store.storeItems[3].item, 1, 1); itemDescRightButtonAction()")
    assert lua.eval("#MAIN_BAG_NODES._nodes") == 3
    assert lua.eval("TEST_POPUPS[#TEST_POPUPS]") == 34735

    # Barred school refusal (SCRLBAR): Abjurer 0x0040, IWD strref 34736, ZERO scroll consumption!
    lua.execute("TEST_PORTRAITS[0].m_baseStats.m_mageSpecialization = 0x0040; showItemDescription(store.storeItems[1].item, 1, 1); itemDescRightButtonAction()")
    assert lua.eval("#MAIN_BAG_NODES._nodes") == 3
    assert lua.eval("TEST_POPUPS[#TEST_POPUPS]") == 34736

    # Max spell level (INT=9 -> max 4 vs SCRL50 lvl 5): IWD strref 40926, ZERO scroll consumption!
    lua.execute("TEST_PORTRAITS[0].m_baseStats.m_mageSpecialization = 0x4000; TEST_PORTRAITS[0].m_derivedStats.m_nINT = 9; showItemDescription(store.storeItems[2].item, 1, 1); itemDescRightButtonAction()")
    assert lua.eval("#MAIN_BAG_NODES._nodes") == 3
    assert lua.eval("TEST_POPUPS[#TEST_POPUPS]") == 40926

    # Max spells per level (INT=9 -> max 6 at level 2, fill 6 spells): IWD strref 40927!
    lua.execute('TEST_PORTRAITS[0]._knownMage[2] = {"A","B","C","D","E","SPWI203"}')
    lua.execute('MAIN_BAG_NODES._nodes[4] = _mkFileItem("SCRLKNN", 1, 1, 1); TEST_RESOURCES.SPL.SPWI204 = { itemType = 1, spellLevel = 2, notUsableBy = 0 }; TEST_RESOURCES.ITM.SCRL4 = { itemType = 11, loreValue = 0, maxStackable = 5, abilityCount = 2, _abilities = { {}, { effects = { { effectID = 147, res = "SPWI204" } } } } }')
    lua.execute('MAIN_BAG_NODES._nodes[4] = _mkFileItem("SCRL4", 1, 1, 1); SRV_BAG_NODES._nodes[4] = _mkFileItem("SCRL4", 1, 1, 1); storeScreen:UpdateBuySellPanel()')
    lua.execute("showItemDescription(store.storeItems[4].item, 1, 1); itemDescRightButtonAction()")
    assert lua.eval("#MAIN_BAG_NODES._nodes") == 4
    assert lua.eval("TEST_POPUPS[#TEST_POPUPS]") == 40927


@pytest.mark.parametrize("rt_name,rt_cls", LUA_RUNTIMES, ids=[x[0] for x in LUA_RUNTIMES])
def test_scroll_tints_and_live_portrait_switch(rt_name: str, rt_cls) -> None:
    lua = _setup_lua_harness(rt_cls, german=True)
    lua.execute(
        """
        TEST_RESOURCES.SPL.SPWI101 = { itemType = 1, spellLevel = 1, notUsableBy = 0 }
        TEST_RESOURCES.SPL.SPWI102 = { itemType = 1, spellLevel = 1, notUsableBy = 0 }
        TEST_RESOURCES.SPL.SPWI103 = { itemType = 1, spellLevel = 1, notUsableBy = 0x0080 }
        TEST_RESOURCES.SPL.SPWI601 = { itemType = 1, spellLevel = 6, notUsableBy = 0 }
        TEST_RESOURCES.ITM.SCR_LRN = { itemType = 11, loreValue = 0, maxStackable = 5, abilityCount = 2, _abilities = { {}, { effects = { { effectID = 147, res = "SPWI101" } } } } }
        TEST_RESOURCES.ITM.SCR_KNN = { itemType = 11, loreValue = 0, maxStackable = 5, abilityCount = 2, _abilities = { {}, { effects = { { effectID = 147, res = "SPWI102" } } } } }
        TEST_RESOURCES.ITM.SCR_BAR = { itemType = 11, loreValue = 0, maxStackable = 5, abilityCount = 2, _abilities = { {}, { effects = { { effectID = 147, res = "SPWI103" } } } } }
        TEST_RESOURCES.ITM.SCR_CAP = { itemType = 11, loreValue = 0, maxStackable = 5, abilityCount = 2, _abilities = { {}, { effects = { { effectID = 147, res = "SPWI601" } } } } }

        TEST_PORTRAITS[0] = _mkSprite(100, 1, 9, 10, {
            equip = { [20] = { pRes = { resref = _makeRes("BAG03") } } },
            spec = 0x0080,
            knownMage = { [1] = { "SPWI102" } },
        })
        TEST_PORTRAITS[1] = _mkSprite(200, 2, 18, 0, {}) -- Fighter

        MAIN_BAG_NODES._nodes = {
            _mkFileItem("SCR_LRN", 1, 1, 1),
            _mkFileItem("SCR_KNN", 1, 1, 1),
            _mkFileItem("SCR_BAR", 1, 1, 1),
            _mkFileItem("SCR_CAP", 1, 1, 1),
        }
        SRV_BAG_NODES._nodes = MAIN_BAG_NODES._nodes
        storeScreen:UpdateBuySellPanel()
        """
    )
    assert lua.eval("store.storeItems[1].item.tint") == "STORTIN3"
    assert lua.eval("store.storeItems[1].label").endswith(" • Lernbar")
    assert lua.eval("store.storeItems[2].item.tint") == ""
    assert lua.eval("store.storeItems[2].label").endswith(" • Bekannt")
    assert lua.eval("store.storeItems[3].item.tint") == "STORTINT"
    assert lua.eval("store.storeItems[3].label").endswith(" • Gesperrt")
    assert lua.eval("store.storeItems[4].item.tint") == ""
    assert lua.eval("store.storeItems[4].label").endswith(" • INT/Max")

    # Idempotency check + live portrait switch to Fighter
    lua.execute("storeScreen:UpdateBuySellPanel()")
    assert lua.eval("store.storeItems[1].label") == "Item SCR_LRN • Lernbar"

    lua.execute("TEST_SELECTED_ID = 200; CZBAG.GetStoreAllButtonText()")
    assert lua.eval("store.storeItems[1].label") == "Item SCR_LRN"


@pytest.mark.parametrize("rt_name,rt_cls", LUA_RUNTIMES, ids=[x[0] for x in LUA_RUNTIMES])
def test_direct_identify_lore_spell_and_container_scroll_shift(rt_name: str, rt_cls) -> None:
    lua = _setup_lua_harness(rt_cls)
    lua.execute(
        """
        TEST_RESOURCES.ITM.SW1H99 = { itemType = 20, loreValue = 25, maxStackable = 1, abilityCount = 0 }
        TEST_RESOURCES.ITM.SW1H98 = { itemType = 20, loreValue = 80, maxStackable = 1, abilityCount = 0 }
        TEST_RESOURCES.ITM.SCRL75 = { itemType = 11, loreValue = 0, maxStackable = 5, abilityCount = 0 }

        local sp = _mkSprite(100, 1, 18, 30, {
            equip = { [20] = { pRes = { resref = _makeRes("BAG03") } } },
            memMage = { [1] = { { m_spellId = _makeRes("SPWI110"), m_flags = 1 } } },
        })
        TEST_PORTRAITS[0] = sp

        -- Slot 0: single SCRL75 inside container (will shift slot 1/2 down when removed!)
        -- Slot 1: SW1H99 (lore 25 <= charLore 30 -> passive Lore auto-identifies!)
        -- Slot 2: SW1H98 (lore 80 > charLore 30 -> needs Spell or Scroll Identify!)
        -- Slot 3: SW1H98 copy (lore 80)
        MAIN_BAG_NODES._nodes = {
            _mkFileItem("SCRL75", 1, 1, 1),
            _mkFileItem("SW1H99", 1, 1, 0),
            _mkFileItem("SW1H98", 1, 1, 0),
            _mkFileItem("SW1H98", 1, 1, 0),
        }
        SRV_BAG_NODES._nodes = {
            _mkFileItem("SCRL75", 1, 1, 1),
            _mkFileItem("SW1H99", 1, 1, 0),
            _mkFileItem("SW1H98", 1, 1, 0),
            _mkFileItem("SW1H98", 1, 1, 0),
        }
        storeScreen:UpdateBuySellPanel()
        """
    )

    # 1. Passive Lore on right-click SW1H99
    lua.execute("showItemDescription(store.storeItems[2].item, 1)")
    assert lua.eval("itemDesc.item.identified") == 1
    assert lua.eval("MAIN_BAG_NODES._nodes[2].m_dynamicFlags") == 1
    assert lua.eval("SRV_BAG_NODES._nodes[2].m_dynamicFlags") == 1
    assert lua.eval("itemDescLeftButtonEnabled()") == 0

    # 2. SW1H98 needs Identify -> Left button "IDENTIFY", open ITEM_IDENTIFY safely
    lua.execute("showItemDescription(store.storeItems[3].item, 1)")
    assert lua.eval("itemDesc.item.identified") == 0
    assert lua.eval("itemDescLeftButtonEnabled()") == 1
    assert lua.eval("itemDescLeftButtonText()") == "IDENTIFY"
    lua.execute("itemDescLeftButtonAction()")
    assert lua.eval('characters[1].equipment["__czbag_identify"].id') == -709709
    assert lua.eval('characters[1].equipment["misc0"].item.res') == "MISC07"

    # Spell Identify consumes SPWI110, identifies SW1H98 in both stores, refreshes itemDesc
    assert lua.eval("Infinity_GetSpellIdentifyEnabled(-709709)") == 1
    lua.execute("Infinity_OnSpellIdentify(-709709); Infinity_PopMenu()")
    assert lua.eval("itemDesc.item.identified") == 1
    assert lua.eval("MAIN_BAG_NODES._nodes[3].m_dynamicFlags") == 1
    assert lua.eval("SRV_BAG_NODES._nodes[3].m_dynamicFlags") == 1
    assert lua.eval("TEST_PORTRAITS[0]._memMage[1][1].m_flags") == 0
    assert lua.eval("Infinity_GetSpellIdentifyEnabled(-709709)") == 0

    # 3. SW1H98 at slot 3 identified via SCRL75 inside container at slot 0 (which deletes & shifts!)
    lua.execute("showItemDescription(store.storeItems[4].item, 1); itemDescLeftButtonAction()")
    assert lua.eval("Infinity_GetScrollIdentifyEnabled(-709709)") == 1
    lua.execute("Infinity_OnScrollIdentify(-709709); Infinity_PopMenu()")
    assert lua.eval("#MAIN_BAG_NODES._nodes") == 3
    assert lua.eval("#SRV_BAG_NODES._nodes") == 3
    assert lua.eval("MAIN_BAG_NODES._nodes[3].m_dynamicFlags") == 1
    assert lua.eval("itemDesc.item.identified") == 1
    assert lua.eval("TEST_SOUNDS[#TEST_SOUNDS]") == "CAS_P04"

    # Stock inventory identify pass-through remains intact
    assert lua.eval("Infinity_GetSpellIdentifyEnabled(11)") == 0
    assert lua.eval("TEST_ORIG_IDENTIFY_CALLS[1][2]") == 11


@pytest.mark.parametrize("rt_name,rt_cls", LUA_RUNTIMES, ids=[x[0] for x in LUA_RUNTIMES])
def test_ooc_only_potions_and_stat_tomes_strict_classification(rt_name: str, rt_cls) -> None:
    lua = _setup_lua_harness(rt_cls)
    lua.execute(
        """
        TEST_RESOURCES.ITM.POTN08 = { itemType = 9, loreValue = 0, maxStackable = 5, abilityCount = 1,
            _abilities = { { type = 3, target = 5, chargeDepletion = 1, charges = 1, effects = { { effectID = 17, effectAmount = 9 } } } } }
        TEST_RESOURCES.ITM.BOOK06 = { itemType = 37, loreValue = 0, maxStackable = 1, abilityCount = 1,
            _abilities = { { type = 3, target = 5, chargeDepletion = 1, charges = 1, effects = { { effectID = 19, durationType = 1, effectAmount = 1 } } } } }
        -- Multi-charge / op146 / non-stat gadgets MUST NOT be classified as stat tomes
        TEST_RESOURCES.ITM.WANDXX = { itemType = 37, loreValue = 0, maxStackable = 1, abilityCount = 1,
            _abilities = { { type = 3, target = 5, chargeDepletion = 1, charges = 1, effects = { { effectID = 146, durationType = 1, res = "SPWI112" } } } } }
        TEST_RESOURCES.ITM.RINGXX = { itemType = 0, loreValue = 0, maxStackable = 1, abilityCount = 1,
            _abilities = { { type = 3, target = 5, chargeDepletion = 2, charges = 1, effects = { { effectID = 19, durationType = 1, effectAmount = 1 } } } } }

        TEST_PORTRAITS[0] = _mkSprite(100, 1, 18, 10, { equip = { [20] = { pRes = { resref = _makeRes("BAG03") } } } })
        MAIN_BAG_NODES._nodes = {
            _mkFileItem("POTN08", 2, 1, 1),
            _mkFileItem("BOOK06", 1, 1, 1),
            _mkFileItem("WANDXX", 1, 1, 1),
            _mkFileItem("RINGXX", 1, 1, 1),
        }
        SRV_BAG_NODES._nodes = {
            _mkFileItem("POTN08", 2, 1, 1),
            _mkFileItem("BOOK06", 1, 1, 1),
            _mkFileItem("WANDXX", 1, 1, 1),
            _mkFileItem("RINGXX", 1, 1, 1),
        }
        storeScreen:UpdateBuySellPanel()
        """
    )

    assert lua.eval('CZBAG.ClassifyContainerUsableItem("WANDXX", 1)') is None
    assert lua.eval('CZBAG.ClassifyContainerUsableItem("RINGXX", 1)') is None

    # Combat disables potion & tome completely
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nCombatCounter = 1")
    lua.execute("showItemDescription(store.storeItems[1].item, 1)")
    assert lua.eval("itemDescRightButtonEnabled()") == 0
    lua.execute("itemDescRightButtonAction()")  # must be no-op
    assert lua.eval("MAIN_BAG_NODES._nodes[1].m_nInStock") == 2

    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nCombatCounter = 0")
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_bInCutscene = 1")
    lua.execute("showItemDescription(store.storeItems[2].item, 1)")
    assert lua.eval("itemDescRightButtonEnabled()") == 0

    # OOC works for both Potion & Tome
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_bInCutscene = 0")
    lua.execute("showItemDescription(store.storeItems[1].item, 1)")
    assert lua.eval("itemDescRightButtonEnabled()") == 1
    lua.execute("itemDescRightButtonAction()")
    assert lua.eval("MAIN_BAG_NODES._nodes[1].m_nInStock") == 1
    assert lua.eval("TEST_SOUNDS[#TEST_SOUNDS]") == "GAM_07"
    assert lua.eval("TEST_EFFECTS[#TEST_EFFECTS].args.effectID") == 17

    lua.execute("showItemDescription(store.storeItems[2].item, 1)")
    assert lua.eval("itemDescRightButtonEnabled()") == 1
    lua.execute("itemDescRightButtonAction()")
    assert lua.eval("#MAIN_BAG_NODES._nodes") == 3  # BOOK06 removed & compressed
    assert lua.eval("TEST_SOUNDS[#TEST_SOUNDS]") == "EFF_P86"
    assert lua.eval("TEST_EFFECTS[#TEST_EFFECTS].args.effectID") == 19


@pytest.mark.parametrize("rt_name,rt_cls", LUA_RUNTIMES, ids=[x[0] for x in LUA_RUNTIMES])
def test_store_all_capacity_and_czsrc_interoperability(rt_name: str, rt_cls) -> None:
    lua = _setup_lua_harness(rt_cls)
    # Also load real Component 706 czsrc.lua to prove seamless co-existence!
    czsrc_code = CZSRC_LUA.read_text(encoding="utf-8")
    lua.execute(
        """
        uiMenu = {}
        styles = { normal = { font = "NORMAL", point = 12 } }
        Infinity_SetArea = function() end
        EEex_Menu_LoadFile = function() end
        EEex_Menu_Find = function() return nil end
        """
    )
    lua.execute(czsrc_code)
    lua.execute("CZBAG.Init()")  # ensure CZBAG sits outermost after CZSRC load too

    lua.execute(
        """
        TEST_RESOURCES.ITM.SCRL1B = { itemType = 11, loreValue = 0, maxStackable = 5, abilityCount = 2, _abilities = { {}, { effects = { { effectID = 147, res = "SPWI201" } } } } }
        TEST_RESOURCES.SPL.SPWI201 = { itemType = 1, spellLevel = 2, notUsableBy = 0 }
        TEST_RESOURCES.ITM.SW1H01 = { itemType = 20, loreValue = 0, maxStackable = 1, abilityCount = 0 }
        TEST_RESOURCES.ITM.BAG04  = { itemType = 36, loreValue = 0, maxStackable = 1, abilityCount = 0, isBag = 1 }

        TEST_PORTRAITS[0] = _mkSprite(100, 1, 18, 10, { equip = { [20] = { pRes = { resref = _makeRes("BAG03") } } } })
        TEST_MAX_BAG_CAPACITY = 2
        MAIN_BAG_NODES._nodes = { _mkFileItem("SCRL1B", 1, 1, 1) }
        SRV_BAG_NODES._nodes  = { _mkFileItem("SCRL1B", 1, 1, 1) }
        MAIN_BAG_STORE.m_header.m_nMaxItems = 2

        store.groupItems = {
            { label = "Invalid Row", valid = 0, item = { res = "MISC01", isBag = 0 } },
            { label = "Bag of Holding", valid = 1, item = { res = "BAG04", isBag = 1 } },
            { label = "Long Sword", valid = 1, count = 1, numInStock = 1, item = { res = "SW1H01", name = "Long Sword", isBag = 0, identified = 1, count = 1 } },
            { label = "Extra Sword", valid = 1, count = 1, numInStock = 1, item = { res = "SW1H01", name = "Extra Sword", isBag = 0, identified = 1, count = 1 } },
        }
        storeScreen:UpdateBuySellPanel()
        """
    )

    assert lua.eval("CZBAG.IsStoreAllClickable()") is True
    assert lua.eval("store.storeItems[1].item.tint") == "STORTIN3"

    # Clicking Store All transfers 1 Long Sword (capacity hits 2), stops cleanly, skips Invalid & Bag04
    lua.execute("CZBAG.OnStoreAllClick()")
    assert lua.eval("#MAIN_BAG_NODES._nodes") == 2
    assert lua.eval("#store.groupItems") == 3  # Invalid + Bag04 + leftover Extra Sword
    assert lua.eval("CZBAG.IsStoreAllClickable()") is False

    # MP Client pull path when backpack has free slot
    lua.execute(
        """
        TEST_MP_MODE = { multi = true, host = false }
        local ok, _ = CZBAG.ConsumeContainerItem(0, "SCRL1B", TEST_RESOURCES.ITM.SCRL1B)
        assert(ok)
        """
    )
    assert lua.eval("TEST_ON_BUY_CALLED") >= 1
