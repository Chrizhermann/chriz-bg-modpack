"""Offline tests for Component 706 (cbm_default_ui_search): BAM, .menu, Lua 5.1/5.2/LuaJIT, and WeiDU."""
from __future__ import annotations

import re
import struct
import subprocess
import sys
import zlib
from pathlib import Path

from lupa import lua51, lua52, luajit21
import pytest

from tests.test_store_vigilance import _make_iwdee_game
from tests.test_utility_xp_installer import (
    ROOT,
    SETUP_NAME,
    WEIDU,
    SyntheticGame,
    _file_tree,
    _is_weidu_artifact,
)

COMPONENT = 706
UI_DIR = ROOT / "chriz-bg-modpack/ui-search"
RUNTIMES = ("lua51", "lua52", "luajit21")


def _override_tree(root: Path) -> dict[str, bytes]:
    return {
        k: v
        for k, v in _file_tree(root / "override").items()
        if not _is_weidu_artifact(k)
    }


def _run_component(game_root: Path, *, uninstall: bool = False) -> str:
    assert WEIDU is not None
    result = subprocess.run(
        [
            str(WEIDU),
            SETUP_NAME,
            "--game", str(game_root),
            "--force-uninstall-list" if uninstall else "--force-install-list",
            str(COMPONENT),
            "--language", "0",
            "--use-lang", "en_us",
            "--no-exit-pause",
            "--noautoupdate",
            "--no-auto-tp2",
            "--quick-log",
        ],
        cwd=game_root,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=90,
        check=False,
    )
    assert result.returncode in (0, 3), result.stdout + "\n" + result.stderr
    return result.stdout + "\n" + result.stderr


HARNESS_LUA = r"""
EEex_Active = true
engine_mode = 1
id = 1

local TestHarness = {
	afterMainFileLoadedListeners = {},
	translationLoadedListeners = {},
	keyPressedListeners = {},
	menusOnStack = {},
	areas = {},
	focusedEdit = nil,
	textEditFocused = 0,
	openedContainers = {},
	portraitClicks = {},
	descriptions = {},
	keysDown = {},
	ini = {
		Language = { Text = "en_US" },
	},
	strrefs = {
		[100] = "Potion",
		[101] = "Potion of Extra Healing",
		[102] = "Heals 27 HP.",
		[110] = "Long Sword",
		[111] = "Long Sword +2",
		[112] = "Enchanted blade.",
		[120] = "Bag of Holding",
		[121] = "Bag of Holding",
		[130] = "Potion Case",
		[131] = "Tränketasche",
		[140] = "Arrow",
		[141] = "Arrow +2",
	},
	itmHeaders = {},
	stoHeaders = {},
	party = {},
	lastSelectStore = nil,
	lastSetStoreCount = nil,
	lastSelectGroup = nil,
	lastSetGroupCount = nil,
	rawStoreOnCall = nil,
	closeBagClickable = false,
	isContainer = false,
	invItems = {},
	storeMenuItems = {},
}
_G.TestHarness = TestHarness

uiItemType = {
	ITEM_NONE   = 0,
	ITEM_BUTTON = 2,
	ITEM_LIST   = 5,
	ITEM_SLOT   = 7,
}

local function makeStr(val)
	return { get = function() return val end }
end

local function makeMenu(name, items, width, height)
	local m = {
		name = makeStr(name),
		width = width or 864,
		height = height or 710,
		modal = nil,
		reference_onOpen = { value = 0 },
		reference_onClose = { value = 0 },
	}
	for i = 1, #items do
		if i < #items then items[i].next = items[i + 1] end
	end
	m.items = items[1]
	return m
end

-- Build synthetic INVENTORY and STORE_BUYSELL menus matching BG2 (or IWD when engine_mode == 2)
function TestHarness.BuildMenus(isIwd)
	engine_mode = isIwd and 2 or 1
	local invItems = {
		{ type = uiItemType.ITEM_SLOT, name = makeStr("slot_inv_5"),  area = { x = 26, y = 347, w = 52, h = 52 } },
		{ type = uiItemType.ITEM_SLOT, name = makeStr("slot_inv_30"), area = { x = 87, y = 571, w = 52, h = 52 } },
		{ type = uiItemType.ITEM_SLOT, name = makeStr("slot_inv_32"), area = { x = 140, y = 571, w = 52, h = 52 } },
		{ type = uiItemType.ITEM_SLOT, name = makeStr("slot_inv_68"), area = { x = 710, y = isIwd and 571 or 478, w = 52, h = 52 } },
		{ type = uiItemType.ITEM_BUTTON, bam = { resref = { value = "INVBUT", type = 3 } }, area = { x = isIwd and 464 or 458, y = 98, w = 50, h = 52 } },
	}
	if isIwd then
		invItems[#invItems + 1] = { type = uiItemType.ITEM_BUTTON, bam = { resref = { value = "INVBUT", type = 3 } }, area = { x = 464, y = 154, w = 50, h = 52 } }
	end
	TestHarness.invMenu = makeMenu("INVENTORY", invItems, 864, 710)

	local stoItems = {
		{ type = uiItemType.ITEM_LIST, area = { x = 26, y = 146, w = 406, h = 344 } },
		{ type = uiItemType.ITEM_LIST, area = { x = 462, y = 146, w = 368, h = 344 } },
		{ type = uiItemType.ITEM_LIST, area = { x = 462, y = 146, w = 372, h = 344 } },
		{ type = uiItemType.ITEM_NONE, area = { x = 26, y = 146, w = 406, h = 344 } },
		{ type = uiItemType.ITEM_NONE, area = { x = 462, y = 146, w = 372, h = 344 } },
	}
	TestHarness.stoMenu = makeMenu("STORE_BUYSELL", stoItems, 864, 710)
	TestHarness.menus = {
		INVENTORY = TestHarness.invMenu,
		STORE_BUYSELL = TestHarness.stoMenu,
	}
end

TestHarness.BuildMenus(false)

EngineGlobals = {
	numMenus = 1,
	menus = {
		getReference = function(_, idx)
			if idx == 0 then
				return { name = makeStr("POPUP_INFO"), modal = {} }
			end
			return nil
		end
	},
	g_pBaldurChitin = { m_pEngineStore = nil },
}

function Infinity_GetINIString(sec, key, def)
	return (TestHarness.ini[sec] and TestHarness.ini[sec][key]) or def
end

function Infinity_GetINIValue(sec, key, def)
	local v = TestHarness.ini[sec] and TestHarness.ini[sec][key]
	if v == nil then return def end
	return v
end

function Infinity_FetchString(ref)
	return TestHarness.strrefs[ref] or ""
end

function Infinity_PushMenu(name)
	if name == "STORE_BUYSELL" then
		EngineGlobals.g_pBaldurChitin.m_pEngineStore = {}
	end
	TestHarness.menusOnStack[name] = true
	local m = TestHarness.menus[name]
	if m and m.reference_onOpen and m.reference_onOpen.value ~= 0 then
		TestHarness.funcReg[m.reference_onOpen.value]()
	end
end

function Infinity_PopMenu(name)
	if name == "STORE_BUYSELL" then
		EngineGlobals.g_pBaldurChitin.m_pEngineStore = nil
	end
	local m = TestHarness.menus[name]
	if m and m.reference_onClose and m.reference_onClose.value ~= 0 then
		TestHarness.funcReg[m.reference_onClose.value]()
	end
	TestHarness.menusOnStack[name] = nil
end

function Infinity_IsMenuOnStack(name)
	return TestHarness.menusOnStack[name] == true
end

function Infinity_SetArea(name, x, y, w, h)
	TestHarness.areas[name] = { x = x, y = y, w = w, h = h }
end

function Infinity_FocusTextEdit(name)
	TestHarness.focusedEdit = name
	TestHarness.textEditFocused = 1
end

function Infinity_TextEditHasFocus()
	return TestHarness.textEditFocused
end

function Infinity_OpenInventoryContainer(resref)
	TestHarness.openedContainers[#TestHarness.openedContainers + 1] = resref
end

function Infinity_OnPortraitLClick(pIdx)
	TestHarness.portraitClicks[#TestHarness.portraitClicks + 1] = pIdx
	id = pIdx + 1
end

function showItemDescription(item, mode)
	TestHarness.descriptions[#TestHarness.descriptions + 1] = { item = item, mode = mode }
end

TestHarness.funcReg = {}
local nextFuncId = 1

function EEex_Menu_LoadFile(resref)
	TestHarness.loadedMenuFile = resref
end

function EEex_Menu_Find(name)
	return TestHarness.menus[name]
end

function EEex_Menu_GetItemFunction(ref)
	if not ref or ref.value == 0 then return nil end
	return TestHarness.funcReg[ref.value]
end

function EEex_Menu_SetItemFunction(ref, fn)
	if ref.value == 0 then
		ref.value = nextFuncId
		nextFuncId = nextFuncId + 1
	end
	TestHarness.funcReg[ref.value] = fn
end

function EEex_Menu_GetItemVariant(v)
	return v and v.value or nil
end

function EEex_Menu_AddAfterMainFileLoadedListener(fn)
	table.insert(TestHarness.afterMainFileLoadedListeners, fn)
end

function EEex_Menu_AddTranslationLoadedListener(fn)
	table.insert(TestHarness.translationLoadedListeners, fn)
end

function EEex_Key_AddPressedListener(fn)
	table.insert(TestHarness.keyPressedListeners, fn)
end

local KEY_CODES = {
	["F"] = 102,
	["Escape"] = 27,
	["Left Ctrl"] = 224,
	["Right Ctrl"] = 228,
}

function EEex_Key_GetFromName(name)
	return KEY_CODES[name]
end

function EEex_Key_IsDown(code)
	return TestHarness.keysDown[code] == true
end

function EEex_UDToPtr(obj)
	return obj._ptr or 0
end

function EEex_ReadLString(ptr, len)
	local node = TestHarness.memPtrs[ptr]
	if type(node) == "string" then return node:sub(1, len) end
	return ""
end

function EEex_ReadU32(ptr)
	return TestHarness.memU32[ptr] or 0
end

function EEex_ReadU16(ptr)
	return TestHarness.memU16[ptr] or 0
end

TestHarness.memPtrs = {}
TestHarness.memU32 = {}
TestHarness.memU16 = {}

function EEex_Resource_Demand(resref, ext)
	if ext == "ITM" then
		return TestHarness.itmHeaders[resref]
	elseif ext == "STO" then
		return TestHarness.stoHeaders[resref]
	end
	return nil
end

function EEex_Sprite_GetInPortrait(idx)
	return TestHarness.party[idx + 1]
end

function EEex_Sprite_GetName(sp)
	return sp._name
end

local StoreMT = {}
StoreMT.__index = StoreMT
function StoreMT:SelectStoreItem(idx0, sel)
	TestHarness.rawStoreOnCall = store and store.storeItems
	TestHarness.lastSelectStore = { idx0 = idx0, sel = sel }
end
function StoreMT:SetStoreItemCount(idx0, cnt)
	TestHarness.lastSetStoreCount = { idx0 = idx0, cnt = cnt }
end
function StoreMT:SelectGroupItem(idx0, sel)
	TestHarness.lastSelectGroup = { idx0 = idx0, sel = sel }
end
function StoreMT:SetGroupItemCount(idx0, cnt)
	TestHarness.lastSetGroupCount = { idx0 = idx0, cnt = cnt }
end
function StoreMT:UpdateBuySellPanel()
	if TestHarness.nextStoreItems then
		store.storeItems = TestHarness.nextStoreItems
	end
	if TestHarness.nextGroupItems then
		store.groupItems = TestHarness.nextGroupItems
	end
end
function StoreMT:OpenBag(resref)
	TestHarness.lastOpenedBagMethod = resref
end
function StoreMT:IsCloseBagButtonClickable()
	return TestHarness.closeBagClickable
end
function StoreMT:IsContainer()
	return TestHarness.isContainer
end
function StoreMT:OnBuyItemButtonClick()
	if TestHarness.onBuyInPlace then TestHarness.onBuyInPlace() end
end
function StoreMT:OnSellItemButtonClick()
	if TestHarness.onSellInPlace then TestHarness.onSellInPlace() end
end

storeScreen = setmetatable({}, StoreMT)
store = { storeItems = {}, groupItems = {} }
characters = {}
tempStats = {}

function Infinity_DoFile(res)
	if res == "CZSRC" then
		return CZSRC_FACTORY()
	end
end
"""


def _make_lua_runtime(kind: str):
    if kind == "lua51":
        rt = lua51.LuaRuntime(unpack_returned_tuples=True)
    elif kind == "lua52":
        rt = lua52.LuaRuntime(unpack_returned_tuples=True)
    else:
        rt = luajit21.LuaRuntime(unpack_returned_tuples=True)
    rt.execute(HARNESS_LUA)
    czsrc_src = (UI_DIR / "czsrc.lua").read_text(encoding="utf-8")
    rt.execute(f"CZSRC_FACTORY = function()\n{czsrc_src}\nend")
    m_src = (UI_DIR / "m_czsrc.lua").read_text(encoding="utf-8")
    rt.execute(m_src)
    return rt


def test_bam_generator_check_and_structure():
    res = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "build_ui_search_bam.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stdout + "\n" + res.stderr

    raw = (UI_DIR / "czsrcsb.bam").read_bytes()
    assert raw[:8] == b"BAMCV1  "
    uncompressed_len = struct.unpack_from("<I", raw, 8)[0]
    bam = zlib.decompress(raw[12:])
    assert len(bam) == uncompressed_len
    assert bam[:8] == b"BAM V1  "
    nfr, ncy, rle_idx, off_fr, off_pal, off_flt = struct.unpack_from("<HBBIII", bam, 8)
    assert nfr == 4
    assert ncy == 1
    assert rle_idx == 0
    for i in range(4):
        w, h, _, _, _ = struct.unpack_from("<HHhhI", bam, off_fr + i * 12)
        assert (w, h) == (50, 52)


def test_czsrc_menu_syntax_and_lua_bindings():
    menu_txt = (UI_DIR / "czsrc.menu").read_text(encoding="utf-8")
    lua_txt = (UI_DIR / "czsrc.lua").read_text(encoding="utf-8")

    # Balanced braces
    assert menu_txt.count("{") == menu_txt.count("}")

    # Critical .menu list rule: column {} must precede area/enabled/table/var/rowheight/scrollbar;
    # zero buttons or portraits inside list columns.
    for list_match in re.finditer(r"\blist\s*\{", menu_txt):
        brace = menu_txt.find("{", list_match.start())
        depth = 0
        block = ""
        for pos in range(brace, len(menu_txt)):
            if menu_txt[pos] == "{":
                depth += 1
            elif menu_txt[pos] == "}":
                depth -= 1
                if depth == 0:
                    block = menu_txt[brace:pos + 1]
                    break
        col_pos = block.find("column")
        area_pos = block.find("\n\t\tarea ")
        assert col_pos != -1 and area_pos != -1 and col_pos < area_pos
        col_brace = block.find("{", col_pos)
        d = 0
        col_blk = ""
        for pos in range(col_brace, len(block)):
            if block[pos] == "{":
                d += 1
            elif block[pos] == "}":
                d -= 1
                if d == 0:
                    col_blk = block[col_brace:pos + 1]
                    break
        assert "button" not in col_blk
        assert "portrait" not in col_blk

    # Every CZSRC.<Method>( call in czsrc.menu must exist in czsrc.lua
    for fn_name in set(re.findall(r"CZSRC\.([A-Za-z0-9_]+)\(", menu_txt)):
        assert f"function M.{fn_name}(" in lua_txt, f"Missing CZSRC.{fn_name} in czsrc.lua"


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_inventory_party_closed_bag_and_jump_flow(runtime: str):
    rt = _make_lua_runtime(runtime)
    rt.execute(
        r"""
        -- Register synthetic ITM headers (basePtr = 10000, 11000, 12000, 13000)
        local function addItm(ptr, res, genRef, idRef, itemType, maxStack, icon, descId)
            TestHarness.itmHeaders[res] = {
                _ptr = ptr,
                genericName = genRef,
                identifiedName = idRef,
                itemType = itemType,
                maxUsageCount = maxStack,
            }
            TestHarness.memPtrs[ptr + 0x3A] = icon
            TestHarness.memPtrs[ptr + 0x58] = ""
            TestHarness.memU32[ptr + 0x54] = descId
            TestHarness.memU32[ptr + 0x50] = descId
        end

        addItm(10000, "POTN52", 100, 101, 9,  20, "IPOTN52", 102)
        addItm(11000, "SW1H51", 110, 111, 20, 1,  "ISW1H51", 112)
        addItm(12000, "BAG04",  120, 121, 36, 1,  "IBAG04",  120)
        addItm(13000, "BAG06",  130, 131, 36, 1,  "IBAG06",  130)
        addItm(14000, "AROW11", 140, 141, 5,  40, "IAROW11", 140)

        -- Synthetic closed STO V1.0 for BAG04 (holding POTN52 x6 identified, SW1H51 x1 UNIDENTIFIED)
        local stoPtr = 50000
        TestHarness.stoHeaders["BAG04"] = { _ptr = stoPtr }
        TestHarness.memPtrs[stoPtr] = "STORV1.0"
        TestHarness.memU32[stoPtr + 0x34] = 0x9C
        TestHarness.memU32[stoPtr + 0x38] = 2
        TestHarness.memPtrs[stoPtr + 0x9C] = "POTN52"
        TestHarness.memU32[stoPtr + 0x9C + 0x10] = 1   -- identified
        TestHarness.memU32[stoPtr + 0x9C + 0x14] = 6
        TestHarness.memPtrs[stoPtr + 0x9C + 0x1C] = "SW1H51"
        TestHarness.memU32[stoPtr + 0x9C + 0x1C + 0x10] = 0  -- UNIDENTIFIED! Must NOT match '+2'
        TestHarness.memU32[stoPtr + 0x9C + 0x1C + 0x14] = 1

        -- BAG06 (Potion Case) on companion 2 (Jaheira with cdtweaks #2900 color escapes!)
        local bag6Ptr = 60000
        TestHarness.stoHeaders["BAG06"] = { _ptr = bag6Ptr }
        TestHarness.memPtrs[bag6Ptr] = "STORV1.0"
        TestHarness.memU32[bag6Ptr + 0x34] = 0x9C
        TestHarness.memU32[bag6Ptr + 0x38] = 1
        TestHarness.memPtrs[bag6Ptr + 0x9C] = "POTN52"
        TestHarness.memU32[bag6Ptr + 0x9C + 0x10] = 1
        TestHarness.memU32[bag6Ptr + 0x9C + 0x14] = 12

        local function makeCItem(res, flags, cnt)
            return {
                pRes = { resref = { get = function() return res end } },
                m_flags = flags,
                m_useCount1 = cnt,
            }
        end

        local function makeSprite(name, slotItems)
            return {
                _name = name,
                m_equipment = {
                    m_items = { get = function(_, i) return slotItems[i] end }
                }
            }
        end

        TestHarness.party[1] = makeSprite("Abdel", {
            [15] = makeCItem("POTN52", 1, 5),  -- personal0
            [19] = makeCItem("BAG04",  1, 1),  -- group0 (Bag of Holding)
            [35] = makeCItem("SW1H51", 1, 1),  -- weapon0
        })
        TestHarness.party[2] = makeSprite("^0xFF8E23FFJaheira^-", {
            [21] = makeCItem("BAG06", 1, 1),   -- group2 (Tränketasche)
        })

        characters = {
            [1] = {
                name = "Abdel",
                equipment = {
                    personal0 = { empty = 0, item = { res = "POTN52", name = "Potion of Extra Healing" } },
                    group0    = { empty = 0, item = { res = "BAG04",  name = "Bag of Holding", isBag = 1 } },
                    group2    = { empty = 1 },
                    weapon0   = { empty = 0, item = { res = "SW1H51", name = "Long Sword +2" } },
                    ground0   = { empty = 0, item = { res = "POTN52", name = "Potion of Extra Healing", icon = "IPOTN52", count = 2 } },
                },
            },
            [2] = {
                name = "^0xFF8E23FFJaheira^-",
                equipment = {
                    group2 = { empty = 0, item = { res = "BAG06", name = "Tränketasche", isBag = 1 } },
                },
            },
        }

        for _, fn in ipairs(TestHarness.afterMainFileLoadedListeners) do fn() end
        Infinity_PushMenu("INVENTORY")
        """
    )

    assert rt.eval("Infinity_IsMenuOnStack('CZSRC_INV')") is True
    assert rt.eval("TestHarness.areas.czInvSearchBtn.x") == 458
    assert rt.eval("TestHarness.areas.czInvSearchBtn.y") == 154

    # Open search, search for "Extra Healing" -> matches personal0, BAG04 closed bag, Jaheira's BAG06, and ground0
    rt.execute('CZSRC.OpenInvSearch(); czInvSearchText = "Extra Healing"; CZSRC.OnInvFrame()')
    assert rt.eval("#czInvResults") == 4
    # Color escapes stripped on Jaheira
    assert rt.eval("czInvResults[3].where") == "Jaheira — Tränketasche"
    assert rt.eval("czInvResults[3].count") == 12
    assert rt.eval("czInvResults[4].where") == "Ground"

    # Active character highlights: slot 1 (personal0), slot 2 (group0 BAG04), slot 4 (ground0); weapon0 untouched/dimmed
    assert rt.eval("CZSRC.IsSlotHi(1)") is True
    assert rt.eval("CZSRC.IsSlotHi(2)") is True
    assert rt.eval("CZSRC.IsSlotHi(4)") is True
    assert rt.eval("CZSRC.IsSlotDimmed(1)") is False
    # Packed BGR color ints for Baldur.exe text color lua
    assert rt.eval("CZSRC.GetInvRowNameColor(1)") == 0x98E2FC
    assert rt.eval("CZSRC.GetInvRowSubColor(2)") == 0x8096A4

    # Right-click inspect row 3
    rt.execute("CZSRC.OnInvRowInspect(3)")
    assert rt.eval("TestHarness.descriptions[1].item.res") == "POTN52"

    # Open Jaheira's closed BAG06 (cross-companion jump + 1-frame deferred open)
    rt.execute("czInvSelectedRow = 3; CZSRC.OpenSelectedRowBag()")
    assert rt.eval("TestHarness.portraitClicks[#TestHarness.portraitClicks]") == 1
    assert rt.eval("#TestHarness.openedContainers") == 0
    rt.execute("CZSRC.OnInvFrame(); CZSRC.OnInvFrame()")
    assert rt.eval("TestHarness.openedContainers[1]") == "BAG06"

    # Fair-play unidentified masking: SW1H51 inside BAG04 has flags=0 -> "+2" must NOT match it, only Abdel's equipped identified SW1H51
    rt.execute('czInvSearchText = "+2"; CZSRC.OnInvFrame()')
    assert rt.eval("#czInvResults") == 1
    assert rt.eval("czInvResults[1].where") == "Abdel — Quick Weapon"

    # German umlaut case-folding: "tränke" matches "Tränketasche"
    rt.execute('czInvSearchText = "tränke"; CZSRC.OnInvFrame()')
    assert rt.eval("#czInvResults") == 1
    assert rt.eval("czInvResults[1].name") == "Tränketasche"

    # tempStats drag comparison hides the search panel cleanly
    rt.execute("tempStats[id] = { AC = 1 }")
    assert rt.eval("CZSRC.IsInvPanelVisible()") is False
    rt.execute("tempStats[id] = nil")
    assert rt.eval("CZSRC.IsInvPanelVisible()") is True

    # Esc closes search cleanly
    rt.execute("CZSRC.OnKeyPressed(27)")
    assert rt.eval("CZSRC.IsInvPanelVisible()") is False
    assert rt.eval("czInvSearchText") == ""


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_store_and_bag_filtering_remaps_indices_and_idle_fastpath(runtime: str):
    rt = _make_lua_runtime(runtime)
    rt.execute(
        r"""
        for _, fn in ipairs(TestHarness.afterMainFileLoadedListeners) do fn() end
        store.storeItems = {
            { label = "Leather Armor", value = 50, highlight = 0, item = { res = "LEAT01", icon = "ILEAT01", stackSize = 0 } },
            { label = "Long Sword +2", value = 3200, highlight = 0, item = { res = "SW1H51", icon = "ISW1H51", stackSize = 0 } },
            { label = "Arrow +2", value = 240, highlight = 0, item = { res = "AROW11", icon = "IAROW11", stackSize = 20 } },
        }
        store.groupItems = {
            { label = "Potion of Healing", value = 50, highlight = 0, count = 3, item = { res = "POTN08", icon = "IPOTN08" } },
            { label = "Bag of Holding", value = 0, highlight = 0, count = 1, item = { res = "BAG04", icon = "IBAG04", isBag = 1 } },
        }
        Infinity_PushMenu("STORE_BUYSELL")
        """
    )

    assert rt.eval("Infinity_IsMenuOnStack('CZSRC_STO')") is True
    # Lists shifted down by 28 px cleanly (only once)
    assert rt.eval("TestHarness.stoMenu.items.area.y") == 174
    assert rt.eval("TestHarness.stoMenu.items.area.h") == 316

    # Re-opening STORE_BUYSELL must NOT subtract 28 a second time
    rt.execute("Infinity_PopMenu('STORE_BUYSELL'); Infinity_PushMenu('STORE_BUYSELL')")
    assert rt.eval("TestHarness.stoMenu.items.area.y") == 174
    assert rt.eval("TestHarness.stoMenu.items.area.h") == 316

    # Filter store for '+2' (literal '+' must work!) and select filtered row 2 ('Arrow +2', orig index 2)
    rt.execute('czStoreSearchText = "+2"; CZSRC.OnStoreFrame()')
    assert rt.eval("#store.storeItems") == 2
    assert rt.eval("store.storeItems[1].label") == "Long Sword +2"
    assert rt.eval("store.storeItems[2].label") == "Arrow +2"

    rt.execute("storeScreen:SelectStoreItem(1, true)")
    assert rt.eval("TestHarness.lastSelectStore.idx0") == 2
    assert rt.eval("TestHarness.lastSelectStore.sel") is True
    # Raw store table was restored during C++ call so downstream hooks see full indices
    assert rt.eval("#TestHarness.rawStoreOnCall") == 3
    # And filtered table re-applied immediately after
    assert rt.eval("#store.storeItems") == 2

    rt.execute("storeScreen:SetStoreItemCount(0, 5)")
    assert rt.eval("TestHarness.lastSetStoreCount.idx0") == 1
    assert rt.eval("TestHarness.lastSetStoreCount.cnt") == 5

    # Filter groupItems for 'bag' and select row 1 (orig index 1)
    rt.execute('czGroupSearchText = "bag"; CZSRC.OnStoreFrame()')
    assert rt.eval("#store.groupItems") == 1
    rt.execute("storeScreen:SelectGroupItem(0, true)")
    assert rt.eval("TestHarness.lastSelectGroup.idx0") == 1

    # Idle OnStoreFrame returns same table identity (0 reallocations)
    rt.execute("_G._prevTbl = store.storeItems; CZSRC.OnStoreFrame()")
    assert rt.eval("rawequal(store.storeItems, _G._prevTbl)") is True

    # Switching into a nested bag clears czStoreSearchText automatically
    rt.execute("TestHarness.closeBagClickable = true; CZSRC.OnStoreFrame()")
    assert rt.eval("czStoreSearchText") == ""

    # Snapshot live container items into liveBagCache
    rt.execute(
        r"""
        TestHarness.isContainer = true
        storeScreen:OpenBag("BAG04")
        store.storeItems = {
            { label = "Ring of Protection +2", item = { res = "RING07", icon = "IRING07", stackSize = 0, identified = 1 } },
        }
        CZSRC.OnStoreFrame()
        """
    )
    assert rt.eval("CZSRC._state.liveBagCache.BAG04[1].name") == "Ring of Protection +2"


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_inplace_store_mutation_updates_live_bag_cache_for_inv_search(runtime: str):
    rt = _make_lua_runtime(runtime)
    rt.execute(
        r"""
        local bagItmPtr = 12000
        TestHarness.itmHeaders.BAG04 = {
            _ptr = bagItmPtr,
            genericName = 120,
            identifiedName = 121,
            itemType = 36,
            maxUsageCount = 1,
        }
        TestHarness.memPtrs[bagItmPtr + 0x3A] = "IBAG04"
        TestHarness.memPtrs[bagItmPtr + 0x58] = ""
        TestHarness.memU32[bagItmPtr + 0x54] = 120
        TestHarness.memU32[bagItmPtr + 0x50] = 120
        TestHarness.stoHeaders.BAG04 = { _ptr = 50000 }
        TestHarness.memPtrs[50000] = "STORV1.0"
        TestHarness.memU32[50000 + 0x34] = 0x9C
        TestHarness.memU32[50000 + 0x38] = 0

        local function makeCItem(res, flags, cnt)
            return {
                pRes = { resref = { get = function() return res end } },
                m_flags = flags,
                m_useCount1 = cnt,
            }
        end

        TestHarness.party[1] = {
            _name = "Abdel",
            m_equipment = {
                m_items = { get = function(_, i)
                    if i == 19 then return makeCItem("BAG04", 1, 1) end
                    return nil
                end },
            },
        }
        characters = {
            [1] = {
                name = "Abdel",
                equipment = {
                    group0 = { empty = 0, item = { res = "BAG04", name = "Bag of Holding", isBag = 1 } },
                },
            },
        }
        for _, fn in ipairs(TestHarness.afterMainFileLoadedListeners) do fn() end
        TestHarness.isContainer = true
        store.storeItems = {}
        store.groupItems = {
            { label = "Potion of Extra Healing", item = { res = "POTN52", name = "Potion of Extra Healing", icon = "IPOTN52", stackSize = 1, identified = 1 } },
        }
        Infinity_OpenInventoryContainer("BAG04")
        Infinity_PushMenu("STORE_BUYSELL")
        assert(CZSRC._state.liveBagCache.BAG04 ~= nil and #CZSRC._state.liveBagCache.BAG04 == 0)

        -- Simulate C++ mutating store.storeItems in-place during OnSellItemButtonClick while filter is empty
        TestHarness.onSellInPlace = function()
            table.insert(store.storeItems, {
                label = "Potion of Extra Healing (1)",
                item = { res = "POTN52", name = "Potion of Extra Healing", icon = "IPOTN52", stackSize = 0, identified = 1 },
            })
        end
        storeScreen:OnSellItemButtonClick()
        """
    )
    assert rt.eval("#CZSRC._state.liveBagCache.BAG04") == 1
    assert rt.eval("CZSRC._state.liveBagCache.BAG04[1].name") == "Potion of Extra Healing"

    # Close bag, guard against calling storeScreen:IsContainer() when STORE_BUYSELL is off stack,
    # and verify closed-container Inventory search immediately finds POTN52 inside BAG04
    rt.execute(
        r"""
        Infinity_PopMenu("STORE_BUYSELL")
        local origIsCont = storeScreen.IsContainer
        local calledWhileClosed = false
        getmetatable(storeScreen).__index.IsContainer = function(self)
            calledWhileClosed = true
            return origIsCont(self)
        end
        CZSRC.ApplyStoreFilter()
        assert(not calledWhileClosed, "ApplyStoreFilter must not call storeScreen:IsContainer when STORE_BUYSELL is closed")
        Infinity_PushMenu("INVENTORY")
        CZSRC.OpenInvSearch()
        czInvSearchText = "Extra Healing"
        CZSRC.OnInvFrame()
        """
    )
    assert rt.eval("#czInvResults") == 1
    assert rt.eval("czInvResults[1].bagResref") == "BAG04"
    assert rt.eval("czInvResults[1].where") == "Abdel — Bag of Holding"


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_late_storescreen_with_fn_index_and_onopen_wrapping(runtime: str):
    # Ensure a table storeScreen created AFTER Init()/afterMainFileLoaded with a function __index
    # is still wrapped in STORE_BUYSELL onOpen and remaps SelectStoreItem indices accurately.
    rt = _make_lua_runtime(runtime)
    rt.execute(
        r"""
        storeScreen = nil
        CZSRC.Init()
        for _, fn in ipairs(TestHarness.afterMainFileLoadedListeners) do fn() end

        local selectedIdx0 = nil
        local methodTable = {
            SelectStoreItem = function(self, idx0, sel)
                selectedIdx0 = idx0
            end,
            IsContainer = function() return false end,
            IsCloseBagButtonClickable = function() return false end,
            UpdateBuySellPanel = function() end,
        }
        storeScreen = setmetatable({}, {
            __index = function(_, k)
                return methodTable[k]
            end,
        })
        store.storeItems = {
            { label = "Battle Axe", value = 8, item = { res = "AX1H01", stackSize = 0 } },
            { label = "Flail +2",   value = 4950, item = { res = "BLUN13", stackSize = 0 } },
        }
        Infinity_PushMenu("STORE_BUYSELL")
        czStoreSearchText = "+2"
        CZSRC.ApplyStoreFilter()
        storeScreen:SelectStoreItem(0, true)
        _G._lateSelectedIdx0 = selectedIdx0
        """
    )
    assert rt.eval("_G._lateSelectedIdx0") == 1
    assert rt.eval("#store.storeItems") == 1
    assert rt.eval("store.storeItems[1].label") == "Flail +2"


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_iwdee_layout_and_overhaul_skin_skip(runtime: str):
    rt = _make_lua_runtime(runtime)
    # IWD:EE puts 2nd INVBUT at (464, 154), so search button relocates to (462, 361)
    rt.execute("TestHarness.BuildMenus(true); for _, fn in ipairs(TestHarness.afterMainFileLoadedListeners) do fn() end; Infinity_PushMenu('INVENTORY')")
    assert rt.eval("TestHarness.areas.czInvSearchBtn.x") == 462
    assert rt.eval("TestHarness.areas.czInvSearchBtn.y") == 361
    assert rt.eval("TestHarness.areas.czInvPanelBg.h") == 452
    assert rt.eval("CZSRC.SmallButtonBam()") == "GUIBUTMT"

    # Infinity UI++ / Dragonspear UI++ skip cleanly
    rt.execute("Infinity_PopMenu('INVENTORY'); RgIsModernHud = 1; Infinity_PushMenu('INVENTORY')")
    assert rt.eval("Infinity_IsMenuOnStack('CZSRC_INV')") is False
    assert rt.eval("CZSRC.IsInvButtonVisible()") is False


@pytest.mark.skipif(WEIDU is None, reason="WeiDU executable not found")
def test_weidu_install_reinstall_and_clean_uninstall(tmp_path: Path):
    # 1. BG2:EE with EEex
    bg2 = SyntheticGame(tmp_path / "bg2ee", eeex=True)
    before_bg2 = _override_tree(bg2.root)
    log_bg2 = _run_component(bg2.root)
    assert "Installed Default UI Search" in log_bg2
    installed_bg2 = {k.lower(): v for k, v in _override_tree(bg2.root).items()}
    for rel in ("czsrcsb.bam", "czsrc.menu", "czsrc.lua", "m_czsrc.lua"):
        assert rel in installed_bg2
    assert installed_bg2["czsrcsb.bam"] == (UI_DIR / "czsrcsb.bam").read_bytes()

    # Reinstall / second run idempotent
    _run_component(bg2.root)
    assert {k.lower(): v for k, v in _override_tree(bg2.root).items()} == installed_bg2

    # Clean uninstall restores exact baseline
    _run_component(bg2.root, uninstall=True)
    assert _override_tree(bg2.root) == before_bg2

    # 2. IWD:EE with EEex
    iwd = _make_iwdee_game(tmp_path / "iwdee", eeex=True)
    before_iwd = _override_tree(iwd)
    log_iwd = _run_component(iwd)
    assert "Installed Default UI Search" in log_iwd
    _run_component(iwd, uninstall=True)
    assert _override_tree(iwd) == before_iwd

    # 3. Without EEex -> graceful message, no files installed
    no_eeex = SyntheticGame(tmp_path / "no_eeex", eeex=False)
    before_no = _override_tree(no_eeex.root)
    log_no = _run_component(no_eeex.root)
    assert "EEex (M___EEex.lua) not detected" in log_no
    assert _override_tree(no_eeex.root) == before_no
