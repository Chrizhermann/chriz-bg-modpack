-- =====================================================================
-- czsrc.lua — Purist Default UI Search (Inventory, Bags & Shops)
-- Component 706 (cbm_default_ui_search) for BG:EE, SoD, BG2:EE, EET, IWD:EE.
--
-- Zero idle scans: runs 0 listeners on WORLD_ACTIONBAR and 0 per-frame
-- loops while closed. Rebuilds only when the user types or the underlying
-- engine table changes.
-- =====================================================================

local M = {}

local _unpack = unpack or table.unpack

local STRINGS = {
	en = {
		inv_btn_tooltip = "Search Inventory & Containers (Ctrl+F)",
		inv_title       = "Find Item",
		search_hint     = "Search...",
		no_matches      = "No matching items",
		jump_owner      = "Select Owner",
		open_bag        = "Open Bag",
		ground          = "Ground",
		backpack        = "Backpack",
		quick_slot      = "Quick Slot",
		quick_weapon    = "Quick Weapon",
		quiver          = "Quiver",
		equipped        = "Equipped",
	},
	de = {
		inv_btn_tooltip = "Inventar & Beutel durchsuchen (Strg+F)",
		inv_title       = "Gegenstand suchen",
		search_hint     = "Suchbegriff...",
		no_matches      = "Keine Treffer",
		jump_owner      = "Zum Charakter",
		open_bag        = "Beutel öffnen",
		ground          = "Boden",
		backpack        = "Rucksack",
		quick_slot      = "Schnellslot",
		quick_weapon    = "Schnellwaffe",
		quiver          = "Köcher",
		equipped        = "Ausgerüstet",
	},
}

-- 0..38 CGameSprite m_equipment.m_items indices -> human slot category + UI slot key
local EQUIP_SLOT_META = {
	[0]  = { cat = "equipped",     key = "amulet" },
	[1]  = { cat = "equipped",     key = "armor" },
	[2]  = { cat = "equipped",     key = "belt" },
	[3]  = { cat = "equipped",     key = "boots" },
	[4]  = { cat = "equipped",     key = "cloak" },
	[5]  = { cat = "equipped",     key = "gauntlets" },
	[6]  = { cat = "equipped",     key = "helmet" },
	[7]  = { cat = "equipped",     key = "ringleft" },
	[8]  = { cat = "equipped",     key = "ringright" },
	[9]  = { cat = "equipped",     key = "shield" },
	-- 10 is internal SLOT_FIST
	[11] = { cat = "quiver",       key = "quiver0" },
	[12] = { cat = "quiver",       key = "quiver1" },
	[13] = { cat = "quiver",       key = "quiver2" },
	[14] = { cat = "quiver",       key = "quiver3" },
	[15] = { cat = "quick_slot",   key = "personal0" },
	[16] = { cat = "quick_slot",   key = "personal1" },
	[17] = { cat = "quick_slot",   key = "personal2" },
	[18] = { cat = "quick_slot",   key = "personal3" },
	[19] = { cat = "backpack",     key = "group0" },
	[20] = { cat = "backpack",     key = "group1" },
	[21] = { cat = "backpack",     key = "group2" },
	[22] = { cat = "backpack",     key = "group3" },
	[23] = { cat = "backpack",     key = "group4" },
	[24] = { cat = "backpack",     key = "group5" },
	[25] = { cat = "backpack",     key = "group6" },
	[26] = { cat = "backpack",     key = "group7" },
	[27] = { cat = "backpack",     key = "group8" },
	[28] = { cat = "backpack",     key = "group9" },
	[29] = { cat = "backpack",     key = "group10" },
	[30] = { cat = "backpack",     key = "group11" },
	[31] = { cat = "backpack",     key = "group12" },
	[32] = { cat = "backpack",     key = "group13" },
	[33] = { cat = "backpack",     key = "group14" },
	[34] = { cat = "backpack",     key = "group15" },
	[35] = { cat = "quick_weapon", key = "weapon0" },
	[36] = { cat = "quick_weapon", key = "weapon1" },
	[37] = { cat = "quick_weapon", key = "weapon2" },
	[38] = { cat = "quick_weapon", key = "weapon3" },
}

local SLOT_NAME_TO_KEY = {
	slot_inv_1  = "weapon0",   slot_inv_2  = "weapon1",   slot_inv_3  = "weapon2",   slot_inv_4  = "weapon3",
	slot_inv_5  = "personal0", slot_inv_6  = "personal1", slot_inv_7  = "personal2",
	slot_inv_11 = "armor",     slot_inv_12 = "gauntlets", slot_inv_13 = "helmet",    slot_inv_14 = "amulet",
	slot_inv_15 = "quiver0",   slot_inv_16 = "quiver1",   slot_inv_17 = "quiver2",
	slot_inv_21 = "belt",      slot_inv_22 = "ringleft",  slot_inv_23 = "ringright",
	slot_inv_24 = "cloak",     slot_inv_25 = "boots",     slot_inv_26 = "shield",
	slot_inv_30 = "group0",    slot_inv_31 = "group1",    slot_inv_32 = "group2",    slot_inv_33 = "group3",
	slot_inv_34 = "group4",    slot_inv_35 = "group5",    slot_inv_36 = "group6",    slot_inv_37 = "group7",
	slot_inv_38 = "group8",    slot_inv_39 = "group9",    slot_inv_40 = "group10",   slot_inv_41 = "group11",
	slot_inv_42 = "group12",   slot_inv_43 = "group13",   slot_inv_44 = "group14",   slot_inv_45 = "group15",
	slot_inv_68 = "ground0",   slot_inv_69 = "ground1",   slot_inv_70 = "ground2",   slot_inv_71 = "ground3",
	slot_inv_72 = "ground4",   slot_inv_73 = "ground5",   slot_inv_74 = "ground6",   slot_inv_75 = "ground7",
}

local GROUND_KEYS = {
	"ground0", "ground1", "ground2", "ground3",
	"ground4", "ground5", "ground6", "ground7",
}

local MAX_INV_SLOTS = 48

M._state = {
	initialized          = false,
	enabled              = true,
	lang                 = "en",
	invOpen              = false,
	invDirty             = false,
	invQuery             = "",
	invActiveId          = nil,
	invSlots             = {},     -- array of { key = "group0", x, y, w, h }
	invMatchKeys         = {},     -- map slotKey -> true
	invPanelRect         = { x = 516, y = 48, w = 340, h = 368 },
	pendingBagOpen       = nil,    -- { portraitIdx, bagResref, query }
	pendingContainerQuery = nil,
	pendingFocusEdit     = nil,    -- element name to focus on next frame

	-- Store / open container state
	storeHooked          = false,
	invHooked            = false,
	openBagResref        = nil,
	lastCloseBagState    = false,
	rawStoreItems        = nil,
	filteredStoreItems   = nil,
	lastShownStoreCount  = 0,
	storeIndexMap        = nil,
	appliedStoreQuery    = nil,
	rawGroupItems        = nil,
	filteredGroupItems   = nil,
	lastShownGroupCount  = 0,
	groupIndexMap        = nil,
	appliedGroupQuery    = nil,
	storeOrigAreas       = {},
	liveBagCache         = {},     -- bagResref:upper() -> array of cached entry tables

	-- Cached modal menu list (eeex-ui.md pattern)
	modalMenuCount       = -1,
	modalMenuNames       = {},
}

-- =====================================================================
-- Globals bound by CZSRC.menu
-- =====================================================================
czInvSearchText  = czInvSearchText  or ""
czInvResults     = czInvResults     or {}
czInvSelectedRow = czInvSelectedRow or 0
czStoreSearchText = czStoreSearchText or ""
czGroupSearchText = czGroupSearchText or ""

-- =====================================================================
-- Utility & String Helpers
-- =====================================================================

function M._RefreshLanguage()
	local lang = "en_US"
	if type(_G.Infinity_GetINIString) == "function" then
		local ok, val = pcall(_G.Infinity_GetINIString, "Language", "Text", "en_US")
		if ok and type(val) == "string" and val ~= "" then
			lang = val
		end
	end
	if lang:sub(1, 2):lower() == "de" then
		M._state.lang = "de"
	else
		M._state.lang = "en"
	end
end

function M.T(key)
	local tbl = STRINGS[M._state.lang] or STRINGS.en
	return tbl[key] or STRINGS.en[key] or key
end

function M.IsEnabled()
	return M._state.enabled ~= false
end

function M.RefreshEnabledFromINI()
	if type(_G.Infinity_GetINIValue) == "function" then
		local ok, val = pcall(_G.Infinity_GetINIValue, "Chriz UI Search", "Enabled", 1)
		if ok and val ~= nil then
			M._state.enabled = (tonumber(val) or 1) ~= 0
			return
		end
	end
	M._state.enabled = true
end

function M.StripColors(s)
	if type(s) ~= "string" then return "" end
	return (s:gsub("%^%-", ""):gsub("%^0x%x%x%x%x%x%x%x%x", ""))
end

function M.FoldText(s)
	if type(s) ~= "string" or s == "" then return "" end
	local clean = M.StripColors(s):lower()
	-- Fold common UTF-8 uppercase diacritics (German Ä, Ö, Ü, etc.)
	clean = clean:gsub("\195\132", "\195\164")
	             :gsub("\195\150", "\195\182")
	             :gsub("\195\156", "\195\188")
	             :gsub("\195\137", "\195\169")
	             :gsub("\195\128", "\195\160")
	return clean
end

function M.MatchesQuery(haystack, needleFolded)
	if needleFolded == nil or needleFolded == "" then return true end
	local hayFolded = M.FoldText(haystack)
	if hayFolded == "" then return false end
	-- Plain substring search: "+2", "-1", "(", "%" never fail as Lua patterns.
	return hayFolded:find(needleFolded, 1, true) ~= nil
end

local function _bitIsSet(val, mask)
	if type(val) ~= "number" then return false end
	if val < 0 then val = val + 4294967296 end
	return (math.floor(val / mask) % 2) == 1
end

local function _trimZ(s)
	if type(s) ~= "string" then return "" end
	local nul = s:find("\0", 1, true)
	if nul then s = s:sub(1, nul - 1) end
	return (s:gsub("%s+$", ""))
end

local function _safeFetchString(strref)
	if type(strref) ~= "number" or strref < 0 or strref == 0xFFFFFFFF then
		return ""
	end
	if type(_G.Infinity_FetchString) ~= "function" then return "" end
	local ok, txt = pcall(_G.Infinity_FetchString, strref)
	if ok and type(txt) == "string" then
		return M.StripColors(txt)
	end
	return ""
end

function M._IsOverhaulSkinActive()
	if _G.RgIsModernHud ~= nil or _G.rgCurrentSkin ~= nil then return true end
	if _G.duiInitSettings ~= nil or _G.duiStrings ~= nil then return true end
	if type(_G.EEex_Menu_Find) == "function" then
		local inv = _G.EEex_Menu_Find("INVENTORY")
		if inv and ((tonumber(inv.width) or 864) ~= 864 or (tonumber(inv.height) or 710) ~= 710) then
			return true
		end
	end
	return false
end

local function _eachMenuItem(menu)
	local cur = menu and menu.items
	return function()
		local it = cur
		if it then cur = it.next end
		return it
	end
end

local function _itemPtrKey(it)
	if type(_G.EEex_UDToPtr) == "function" then
		local ok, p = pcall(_G.EEex_UDToPtr, it)
		if ok and p then return tostring(p) end
	end
	return tostring(it)
end

local function _rectsOverlap(ax, ay, aw, ah, bx, by, bw, bh)
	return ax < (bx + bw) and (ax + aw) > bx and ay < (by + bh) and (ay + ah) > by
end

-- =====================================================================
-- Modal Menu Guard (eeex-ui.md pattern, avoids covering popups)
-- =====================================================================

function M._IsAnyModalOpen()
	if not _G.EngineGlobals or type(_G.Infinity_IsMenuOnStack) ~= "function" then
		return false
	end
	local eg = _G.EngineGlobals
	if type(eg.popupActive) == "function" then
		local ok, res = pcall(eg.popupActive)
		if ok and res then return true end
	end
	local count = tonumber(eg.numMenus) or 0
	if count ~= M._state.modalMenuCount and eg.menus then
		local names = {}
		for idx = 0, count - 1 do
			local ok, menu = pcall(function() return eg.menus:getReference(idx) end)
			if ok and menu and menu.modal ~= nil then
				local okN, n = pcall(function() return menu.name:get() end)
				if okN and type(n) == "string" and n ~= "" then
					names[#names + 1] = n
				end
			end
		end
		M._state.modalMenuNames = names
		M._state.modalMenuCount = count
	end
	for _, name in ipairs(M._state.modalMenuNames) do
		local ok, on = pcall(_G.Infinity_IsMenuOnStack, name)
		if ok and on then return true end
	end
	return false
end

-- =====================================================================
-- Low-level ITM / STO Readers (EEex 1.2.0 / 1.3.1 + 64-bit 2.7.3.0)
-- =====================================================================

function M._ReadITMInfo(resref, isIdentified)
	if type(resref) ~= "string" or resref == "" then return nil end
	local upper = _trimZ(resref):upper()
	if upper == "" then return nil end

	if type(_G.EEex_Resource_Demand) ~= "function" then
		return nil
	end
	local ok, header = pcall(_G.EEex_Resource_Demand, upper, "ITM")
	if not ok or not header then return nil end

	local genericRef = tonumber(header.genericName) or -1
	local identRef   = tonumber(header.identifiedName) or -1
	local itemType   = tonumber(header.itemType) or 0
	local maxStack   = tonumber(header.maxUsageCount) or 1

	local name = ""
	if isIdentified and identRef >= 0 and identRef ~= 0xFFFFFFFF then
		name = _safeFetchString(identRef)
	end
	if name == "" and genericRef >= 0 and genericRef ~= 0xFFFFFFFF then
		name = _safeFetchString(genericRef)
	end
	if name == "" then name = upper end

	local icon = ""
	local desc = ""
	local descPic = ""
	if type(_G.EEex_UDToPtr) == "function" and type(_G.EEex_ReadLString) == "function" then
		local okP, ptr = pcall(_G.EEex_UDToPtr, header)
		if okP and type(ptr) == "number" and ptr > 0 then
			local okI, ic = pcall(_G.EEex_ReadLString, ptr + 0x3A, 8)
			if okI and type(ic) == "string" then icon = _trimZ(ic):upper() end
			local okD, dp = pcall(_G.EEex_ReadLString, ptr + 0x58, 8)
			if okD and type(dp) == "string" then descPic = _trimZ(dp):upper() end
			if type(_G.EEex_ReadU32) == "function" then
				local descOff = isIdentified and 0x54 or 0x50
				local okS, dref = pcall(_G.EEex_ReadU32, ptr + descOff)
				if okS and type(dref) == "number" then
					desc = _safeFetchString(dref)
				end
				if desc == "" and isIdentified then
					local okS2, dref2 = pcall(_G.EEex_ReadU32, ptr + 0x50)
					if okS2 and type(dref2) == "number" then
						desc = _safeFetchString(dref2)
					end
				end
			end
		end
	end

	return {
		resref      = upper,
		name        = name,
		icon        = icon,
		description = desc,
		descPicture = descPic,
		itemType    = itemType,
		maxStack    = maxStack,
		isBag       = (itemType == 36),
	}
end

function M._ReadClosedBagEntries(bagResref)
	local upper = _trimZ(bagResref):upper()
	if upper == "" then return {} end

	-- Prefer live snapshot captured during this session when the bag was opened
	if M._state.liveBagCache[upper] then
		return M._state.liveBagCache[upper]
	end

	if type(_G.EEex_Resource_Demand) ~= "function"
		or type(_G.EEex_UDToPtr) ~= "function"
		or type(_G.EEex_ReadLString) ~= "function"
		or type(_G.EEex_ReadU32) ~= "function"
		or type(_G.EEex_ReadU16) ~= "function"
	then
		return {}
	end

	local okD, stoData = pcall(_G.EEex_Resource_Demand, upper, "STO")
	if not okD or not stoData then return {} end
	local okP, ptr = pcall(_G.EEex_UDToPtr, stoData)
	if not okP or type(ptr) ~= "number" or ptr <= 0 then return {} end

	local okSig, sig = pcall(_G.EEex_ReadLString, ptr, 8)
	if not okSig or sig ~= "STORV1.0" then return {} end

	local okOff, saleOff = pcall(_G.EEex_ReadU32, ptr + 0x34)
	local okCnt, saleCnt = pcall(_G.EEex_ReadU32, ptr + 0x38)
	if not okOff or not okCnt or type(saleOff) ~= "number" or type(saleCnt) ~= "number" then
		return {}
	end
	if saleOff < 0x9C or saleCnt <= 0 or saleCnt > 4096 then
		return {}
	end

	local out = {}
	for idx = 0, saleCnt - 1 do
		local entryPtr = ptr + saleOff + idx * 0x1C
		local okR, rawRes = pcall(_G.EEex_ReadLString, entryPtr, 8)
		local res = okR and _trimZ(rawRes):upper() or ""
		if res ~= "" then
			local okFl, sFlags = pcall(_G.EEex_ReadU32, entryPtr + 0x10)
			local okSt, stock  = pcall(_G.EEex_ReadU32, entryPtr + 0x14)
			local okCh, ch1    = pcall(_G.EEex_ReadU16, entryPtr + 0x0A)
			local flags = okFl and tonumber(sFlags) or 1
			local ident = _bitIsSet(flags, 1)
			local info = M._ReadITMInfo(res, ident)
			if info then
				local cnt = (okSt and tonumber(stock)) or 1
				if info.maxStack <= 1 and (okCh and tonumber(ch1) or 0) > 1 then
					cnt = tonumber(ch1)
				end
				if cnt < 1 then cnt = 1 end
				out[#out + 1] = {
					resref      = info.resref,
					name        = info.name,
					icon        = info.icon,
					description = info.description,
					descPicture = info.descPicture,
					count       = (info.maxStack > 1 or cnt > 1) and cnt or 0,
					identified  = ident,
					isBag       = info.isBag,
				}
			end
		end
	end
	return out
end

-- =====================================================================
-- Inventory Search & Layout
-- =====================================================================

function M.SmallButtonBam()
	return (_G.engine_mode == 2) and "GUIBUTMT" or "GUIOSTSM"
end

function M.IsInvButtonVisible()
	return M.IsEnabled()
		and not M._IsOverhaulSkinActive()
		and type(_G.Infinity_IsMenuOnStack) == "function"
		and _G.Infinity_IsMenuOnStack("INVENTORY")
end

function M.InvBtnFrame()
	return M._state.invOpen and 2 or 0
end

function M.IsInvPanelVisible()
	if not M.IsInvButtonVisible() or not M._state.invOpen then
		return false
	end
	-- Yield cleanly if the player starts dragging gear and tempStats comparison appears
	if type(_G.tempStats) == "table" and _G.id ~= nil and _G.tempStats[_G.id] ~= nil then
		return false
	end
	return true
end

function M.IsSlotDimmed(idx)
	if not M.IsInvPanelVisible() or _G.czInvSearchText == "" then
		return false
	end
	local slot = M._state.invSlots[idx]
	if not slot then return false end
	local ch = (_G.characters and _G.id ~= nil) and _G.characters[_G.id] or nil
	local eq = ch and ch.equipment or nil
	local sdata = eq and eq[slot.key] or nil
	if not sdata or sdata.empty ~= 0 then
		return false
	end
	return not M._state.invMatchKeys[slot.key]
end

function M.IsSlotHi(idx)
	if not M.IsInvPanelVisible() or _G.czInvSearchText == "" then
		return false
	end
	local slot = M._state.invSlots[idx]
	if not slot then return false end
	return M._state.invMatchKeys[slot.key] == true
end

function M.GetInvRowSlotFrame(rowNumber)
	return (rowNumber == _G.czInvSelectedRow) and 2 or 0
end

function M.GetInvRowNameColor(rowNumber)
	-- Packed 0x00BBGGRR colors required by Baldur.exe text color lua
	if rowNumber == _G.czInvSelectedRow then
		return 0x98E2FC
	end
	return 0xC6E0EC
end

function M.GetInvRowSubColor(rowNumber)
	if rowNumber == _G.czInvSelectedRow then
		return 0x92BACC
	end
	return 0x8096A4
end

function M.CanJumpToRow()
	local row = _G.czInvResults and _G.czInvResults[_G.czInvSelectedRow]
	return row ~= nil and row.portraitIdx ~= nil
end

function M.JumpBtnText()
	return M.T("jump_owner")
end

function M.CanOpenRowBag()
	local row = _G.czInvResults and _G.czInvResults[_G.czInvSelectedRow]
	return row ~= nil and type(row.bagResref) == "string" and row.bagResref ~= ""
end

function M.OnInvRowSelect(rowIdx)
	if not _G.czInvResults or not _G.czInvResults[rowIdx] then
		_G.czInvSelectedRow = 0
	end
end

function M.OnInvRowInspect(rowIdx)
	local row = _G.czInvResults and _G.czInvResults[rowIdx]
	if not row or type(_G.showItemDescription) ~= "function" then return end
	_G.czInvSelectedRow = rowIdx
	_G.showItemDescription({
		res         = row.resref,
		icon        = row.icon,
		name        = row.name,
		description = row.description or "",
		descPicture = row.descPicture or "",
		isBag       = row.isBag and 1 or 0,
	}, 1)
end

function M.OnInvRowActivate(rowIdx)
	local row = _G.czInvResults and _G.czInvResults[rowIdx]
	if not row then return end
	_G.czInvSelectedRow = rowIdx
	if row.bagResref then
		M.OpenSelectedRowBag()
	elseif row.portraitIdx ~= nil then
		M.JumpToSelectedRow()
	end
end

function M._GetActivePortraitIndex()
	if _G.id == nil or not _G.characters or not _G.characters[_G.id] then
		return 0
	end
	local activeName = M.StripColors(_G.characters[_G.id].name or "")
	if type(_G.EEex_Sprite_GetInPortrait) == "function" then
		for i = 0, 5 do
			local ok, sp = pcall(_G.EEex_Sprite_GetInPortrait, i)
			if ok and sp then
				local okN, nm = pcall(function()
					if type(_G.EEex_Sprite_GetName) == "function" then
						return _G.EEex_Sprite_GetName(sp)
					end
					return sp:getName()
				end)
				if okN and M.StripColors(nm or "") == activeName then
					return i
				end
			end
		end
	end
	return 0
end

function M.JumpToSelectedRow()
	local row = _G.czInvResults and _G.czInvResults[_G.czInvSelectedRow]
	if not row or row.portraitIdx == nil then return end
	if type(_G.Infinity_OnPortraitLClick) == "function" then
		pcall(_G.Infinity_OnPortraitLClick, row.portraitIdx)
	end
	M._state.invDirty = true
end

function M.OpenSelectedRowBag()
	local row = _G.czInvResults and _G.czInvResults[_G.czInvSelectedRow]
	if not row or not row.bagResref or row.bagResref == "" then return end
	local curIdx = M._GetActivePortraitIndex()
	local query = _G.czInvSearchText or ""
	M._state.pendingContainerQuery = query
	if row.portraitIdx ~= nil and row.portraitIdx ~= curIdx and type(_G.Infinity_OnPortraitLClick) == "function" then
		pcall(_G.Infinity_OnPortraitLClick, row.portraitIdx)
		M._state.pendingBagOpen = {
			bagResref = row.bagResref,
			query     = query,
			waitFrames = 1,
		}
		return
	end
	if type(_G.Infinity_OpenInventoryContainer) == "function" then
		pcall(_G.Infinity_OpenInventoryContainer, row.bagResref)
	end
end

function M._LayoutInventoryOverlay()
	if type(_G.EEex_Menu_Find) ~= "function" or type(_G.Infinity_SetArea) ~= "function" then
		return
	end
	local invMenu = _G.EEex_Menu_Find("INVENTORY")
	if not invMenu then return end

	local slots = {}
	local colorButtons = {}
	local invButX = 458
	for item in _eachMenuItem(invMenu) do
		local a = item.area
		if a then
			if _G.uiItemType and item.type == _G.uiItemType.ITEM_SLOT then
				local okN, rawName = pcall(function() return item.name and item.name:get() or "" end)
				local slotName = okN and type(rawName) == "string" and rawName or ""
				local key = SLOT_NAME_TO_KEY[slotName]
				if key and #slots < MAX_INV_SLOTS then
					slots[#slots + 1] = { key = key, x = a.x, y = a.y, w = a.w, h = a.h }
				end
			elseif _G.uiItemType and item.type == _G.uiItemType.ITEM_BUTTON then
				local bamName = ""
				pcall(function()
					if item.bam and item.bam.resref then
						bamName = _G.EEex_Menu_GetItemVariant(item.bam.resref) or ""
					elseif item.bam then
						bamName = _G.EEex_Menu_GetItemVariant(item.bam) or ""
					end
				end)
				local isColorBtn = (type(bamName) == "string" and bamName:upper() == "INVBUT")
					or (a.x >= 450 and a.x <= 475 and a.y >= 90 and a.y <= 165 and a.w >= 48 and a.w <= 54)
				if isColorBtn then
					colorButtons[#colorButtons + 1] = { x = a.x, y = a.y, w = a.w, h = a.h }
					if a.y <= 110 then invButX = a.x end
				end
			end
		end
	end

	-- Fallback via Infinity_GetArea if an engine build leaves ITEM_SLOT items unnamed in iteration
	if #slots == 0 and type(_G.Infinity_GetArea) == "function" then
		for slotName, key in pairs(SLOT_NAME_TO_KEY) do
			if #slots < MAX_INV_SLOTS then
				local okA, sx, sy, sw, sh = pcall(_G.Infinity_GetArea, slotName)
				if okA and type(sw) == "number" and sw > 0 then
					slots[#slots + 1] = { key = key, x = sx, y = sy, w = sw, h = sh }
				end
			end
		end
	end

	M._state.invSlots = slots
	for i = 1, MAX_INV_SLOTS do
		local dimName = "czInvDim_" .. i
		local hiName  = "czInvHi_" .. i
		local s = slots[i]
		if s then
			_G.Infinity_SetArea(dimName, s.x, s.y, s.w, s.h)
			_G.Infinity_SetArea(hiName,  s.x, s.y, s.w, s.h)
		else
			_G.Infinity_SetArea(dimName, 0, 0, 0, 0)
			_G.Infinity_SetArea(hiName,  0, 0, 0, 0)
		end
	end

	-- Place carved stone Search button at (invButX, 154) unless occupied (IWD:EE uses 464,154 for 2nd color slot)
	local btnX, btnY = invButX, 154
	for _, cb in ipairs(colorButtons) do
		if _rectsOverlap(btnX, btnY, 50, 52, cb.x, cb.y, cb.w, cb.h) then
			btnX, btnY = 462, 361
			break
		end
	end
	_G.Infinity_SetArea("czInvSearchBtn", btnX, btnY, 50, 52)

	-- Adapt right-hand panel height cleanly on IWD:EE (ground slots sit at y=571 vs y=478 in BG)
	local isIwdLayout = (_G.engine_mode == 2)
	local panelH = isIwdLayout and 452 or 368
	local listH  = isIwdLayout and 330 or 246
	local btnYPos = isIwdLayout and 454 or 370
	M._state.invPanelRect = { x = 516, y = 48, w = 340, h = panelH }
	_G.Infinity_SetArea("czInvPanelSolid", 516, 48, 340, panelH)
	_G.Infinity_SetArea("czInvPanelBg",    516, 48, 340, panelH)
	_G.Infinity_SetArea("czInvResultList", 526, 116, 322, listH)
	_G.Infinity_SetArea("czInvJumpBtn",    536, btnYPos, 138, 39)
	_G.Infinity_SetArea("czInvOpenBagBtn", 696, btnYPos, 138, 39)
end

function M.RebuildInvResults()
	local query = _G.czInvSearchText or ""
	local needle = M.FoldText(query)
	local results = {}
	local matchKeys = {}
	local activeIdx = M._GetActivePortraitIndex()

	if needle ~= "" then
		-- 1. Walk all 6 party members' 39 CItem slots + closed containers
		if type(_G.EEex_Sprite_GetInPortrait) == "function" then
			for pIdx = 0, 5 do
				local okS, sp = pcall(_G.EEex_Sprite_GetInPortrait, pIdx)
				if okS and sp and sp.m_equipment and sp.m_equipment.m_items then
					local charName = ""
					pcall(function()
						if type(_G.EEex_Sprite_GetName) == "function" then
							charName = _G.EEex_Sprite_GetName(sp)
						else
							charName = sp:getName()
						end
					end)
					charName = M.StripColors(charName)
					if charName == "" then charName = "Char " .. (pIdx + 1) end

					for sIdx = 0, 38 do
						local meta = EQUIP_SLOT_META[sIdx]
						if meta then
							local okI, citem = pcall(function() return sp.m_equipment.m_items:get(sIdx) end)
							if okI and citem and citem.pRes then
								local okR, resRaw = pcall(function() return citem.pRes.resref:get() end)
								local resref = okR and _trimZ(resRaw):upper() or ""
								if resref ~= "" then
									local flags = tonumber(citem.m_flags) or 0
									local ident = _bitIsSet(flags, 1)
									local info = M._ReadITMInfo(resref, ident)
									if info then
										local use1 = tonumber(citem.m_useCount1) or 0
										local cnt = (info.maxStack > 1 or use1 > 1) and math.max(1, use1) or 0

										if M.MatchesQuery(info.name, needle) then
											results[#results + 1] = {
												resref      = info.resref,
												name        = info.name,
												icon        = info.icon,
												description = info.description,
												descPicture = info.descPicture,
												count       = cnt,
												isBag       = info.isBag,
												where       = charName .. " — " .. M.T(meta.cat),
												portraitIdx = pIdx,
												slotKey     = meta.key,
												bagResref   = info.isBag and info.resref or nil,
											}
											if pIdx == activeIdx then
												matchKeys[meta.key] = true
											end
										end

										if info.isBag then
											local bagItems = M._ReadClosedBagEntries(info.resref)
											for _, bEntry in ipairs(bagItems) do
												if M.MatchesQuery(bEntry.name, needle) then
													results[#results + 1] = {
														resref      = bEntry.resref,
														name        = bEntry.name,
														icon        = bEntry.icon,
														description = bEntry.description,
														descPicture = bEntry.descPicture,
														count       = bEntry.count,
														isBag       = bEntry.isBag,
														where       = charName .. " — " .. info.name,
														portraitIdx = pIdx,
														slotKey     = meta.key,
														bagResref   = info.resref,
													}
													if pIdx == activeIdx then
														matchKeys[meta.key] = true
													end
												end
											end
										end
									end
								end
							end
						end
					end
				end
			end
		end

		-- 2. Also include active character's visible ground pile slots (ground0..7)
		local ch = (_G.characters and _G.id ~= nil) and _G.characters[_G.id] or nil
		local eq = ch and ch.equipment or nil
		if eq then
			for _, gKey in ipairs(GROUND_KEYS) do
				local slot = eq[gKey]
				if slot and slot.empty == 0 and slot.item then
					local itemName = M.StripColors(slot.item.name or "")
					if M.MatchesQuery(itemName, needle) then
						local cnt = tonumber(slot.item.count) or 0
						results[#results + 1] = {
							resref      = slot.item.res or "",
							name        = itemName,
							icon        = slot.item.icon or "",
							description = slot.item.description or "",
							descPicture = slot.item.descPicture or "",
							count       = (cnt > 1) and cnt or 0,
							isBag       = (tonumber(slot.item.isBag) or 0) == 1,
							where       = M.T("ground"),
							portraitIdx = nil,
							slotKey     = gKey,
							bagResref   = ((tonumber(slot.item.isBag) or 0) == 1) and slot.item.res or nil,
						}
						matchKeys[gKey] = true
					end
				end
			end
		end
	end

	_G.czInvResults = results
	if #results == 0 then
		_G.czInvSelectedRow = 0
	elseif (_G.czInvSelectedRow or 0) < 1 or _G.czInvSelectedRow > #results then
		_G.czInvSelectedRow = 1
	end
	M._state.invMatchKeys = matchKeys
	M._state.invQuery = query
	M._state.invActiveId = _G.id
	M._state.invDirty = false
end

function M.OpenInvSearch()
	if not M.IsInvButtonVisible() then return end
	M._state.invOpen = true
	M._state.invDirty = true
	M._state.pendingFocusEdit = "czInvSearchEdit"
	M.RebuildInvResults()
end

function M.CloseInvSearch()
	M._state.invOpen = false
	_G.czInvSearchText = ""
	_G.czInvResults = {}
	_G.czInvSelectedRow = 0
	M._state.invMatchKeys = {}
	M._state.invQuery = ""
	M._state.invDirty = false
end

function M.ToggleInvSearch()
	if M._state.invOpen then
		M.CloseInvSearch()
	else
		M.OpenInvSearch()
	end
end

function M.OnInvEditKey(keyPressed)
	if keyPressed == 27 then
		M.CloseInvSearch()
		return 0
	end
	return 1
end

function M.OnInvFrame()
	if not M.IsInvButtonVisible() then return false end

	if M._state.pendingFocusEdit == "czInvSearchEdit"
		and type(_G.Infinity_FocusTextEdit) == "function"
		and M.IsInvPanelVisible()
	then
		pcall(_G.Infinity_FocusTextEdit, "czInvSearchEdit")
		M._state.pendingFocusEdit = nil
	end

	if M._state.pendingBagOpen then
		local p = M._state.pendingBagOpen
		if p.waitFrames > 0 then
			p.waitFrames = p.waitFrames - 1
		else
			M._state.pendingBagOpen = nil
			M._state.pendingContainerQuery = p.query
			if type(_G.Infinity_OpenInventoryContainer) == "function" then
				pcall(_G.Infinity_OpenInventoryContainer, p.bagResref)
			end
			return true
		end
	end

	if M._state.invOpen then
		if M._state.invDirty or (_G.czInvSearchText or "") ~= M._state.invQuery or _G.id ~= M._state.invActiveId then
			M.RebuildInvResults()
		end
	end
	return true
end

-- =====================================================================
-- Store & Open Container Search (STORE_BUYSELL)
-- =====================================================================

function M._HasActiveStoreEngine()
	if _G.EngineGlobals and _G.EngineGlobals.g_pBaldurChitin then
		local es = _G.EngineGlobals.g_pBaldurChitin.m_pEngineStore
		if es == nil then return false end
		if type(es) == "userdata" then
			local okP, pStore = pcall(function() return es.m_pStore end)
			if okP and pStore == nil then return false end
		end
	end
	return true
end

function M.IsStoreVisible()
	return M.IsEnabled()
		and not M._IsOverhaulSkinActive()
		and M._HasActiveStoreEngine()
		and type(_G.Infinity_IsMenuOnStack) == "function"
		and _G.Infinity_IsMenuOnStack("STORE_BUYSELL")
end

function M._SnapshotOpenBagIfContainer()
	if not M.IsStoreVisible() or not _G.storeScreen or not _G.store or type(_G.store.storeItems) ~= "table" then
		return
	end
	local isCont = false
	pcall(function()
		isCont = (_G.storeScreen:IsContainer() == true)
			or (_G.storeScreen:IsCloseBagButtonClickable() == true)
	end)
	if not isCont then return end

	local bagRes = M._state.openBagResref
	if (not bagRes or bagRes == "") and _G.EngineGlobals and _G.EngineGlobals.g_pBaldurChitin then
		pcall(function()
			local es = _G.EngineGlobals.g_pBaldurChitin.m_pEngineStore
			if es then
				local csto = es.m_pBag or es.m_pStore
				if csto and csto.m_cResStore then
					bagRes = _trimZ(csto.m_cResStore:get()):upper()
				end
			end
		end)
	end
	if not bagRes or bagRes == "" then return end

	local snap = {}
	for _, entry in ipairs(M._state.rawStoreItems or _G.store.storeItems) do
		if entry and entry.item then
			local cnt = tonumber(entry.item.stackSize) or tonumber(entry.item.count) or 0
			local lbl = M.StripColors(entry.label or "")
			local lblCnt = tonumber(lbl:match("%((%d+)%)$"))
			if cnt <= 0 and lblCnt then cnt = lblCnt end
			local rawName = (entry.item.name and entry.item.name ~= "") and M.StripColors(entry.item.name) or lbl:gsub("%s*%(%d+%)$", "")
			snap[#snap + 1] = {
				resref      = (entry.item.res or ""):upper(),
				name        = rawName,
				icon        = entry.item.icon or "",
				description = entry.item.description or "",
				descPicture = entry.item.descPicture or "",
				count       = (cnt > 1) and cnt or 0,
				identified  = (tonumber(entry.item.identified) or 1) ~= 0,
				isBag       = (tonumber(entry.item.isBag) or 0) == 1,
			}
		end
	end
	M._state.liveBagCache[bagRes] = snap
end

function M.ApplyStoreFilter()
	if not M.IsStoreVisible() or not _G.store then return end

	-- Left list: store.storeItems
	if type(_G.store.storeItems) == "table" then
		if not rawequal(_G.store.storeItems, M._state.filteredStoreItems) then
			M._state.rawStoreItems = _G.store.storeItems
			M._SnapshotOpenBagIfContainer()
		end
		local raw = M._state.rawStoreItems or _G.store.storeItems
		local q = _G.czStoreSearchText or ""
		local needle = M.FoldText(q)
		if needle == "" then
			_G.store.storeItems = raw
			M._state.filteredStoreItems = raw
			M._state.storeIndexMap = nil
		else
			local filtered = {}
			local idxMap = {}
			for i, entry in ipairs(raw) do
				local label = (entry and (entry.label or (entry.item and entry.item.name))) or ""
				if M.MatchesQuery(label, needle) then
					filtered[#filtered + 1] = entry
					idxMap[#filtered] = i - 1
				end
			end
			_G.store.storeItems = filtered
			M._state.filteredStoreItems = filtered
			M._state.storeIndexMap = idxMap
		end
		M._state.appliedStoreQuery = q
		M._state.lastShownStoreCount = #_G.store.storeItems
	end

	-- Right list: store.groupItems
	if type(_G.store.groupItems) == "table" then
		if not rawequal(_G.store.groupItems, M._state.filteredGroupItems) then
			M._state.rawGroupItems = _G.store.groupItems
		end
		local rawG = M._state.rawGroupItems or _G.store.groupItems
		local qG = _G.czGroupSearchText or ""
		local needleG = M.FoldText(qG)
		if needleG == "" then
			_G.store.groupItems = rawG
			M._state.filteredGroupItems = rawG
			M._state.groupIndexMap = nil
		else
			local filteredG = {}
			local idxMapG = {}
			for i, entry in ipairs(rawG) do
				local label = (entry and (entry.label or (entry.item and entry.item.name))) or ""
				if M.MatchesQuery(label, needleG) then
					filteredG[#filteredG + 1] = entry
					idxMapG[#filteredG] = i - 1
				end
			end
			_G.store.groupItems = filteredG
			M._state.filteredGroupItems = filteredG
			M._state.groupIndexMap = idxMapG
		end
		M._state.appliedGroupQuery = qG
		M._state.lastShownGroupCount = #_G.store.groupItems
	end
end

function M.OnStoreFrame()
	if not M.IsStoreVisible() then return false end

	if M._state.pendingFocusEdit
		and (M._state.pendingFocusEdit == "czStoLeftEdit" or M._state.pendingFocusEdit == "czStoRightEdit")
		and type(_G.Infinity_FocusTextEdit) == "function"
	then
		pcall(_G.Infinity_FocusTextEdit, M._state.pendingFocusEdit)
		M._state.pendingFocusEdit = nil
	end

	-- Reset store filter automatically when opening/closing a bag inside a merchant screen
	if _G.storeScreen and type(_G.storeScreen.IsCloseBagButtonClickable) == "function" then
		local okC, bagOpen = pcall(function() return _G.storeScreen:IsCloseBagButtonClickable() == true end)
		if okC and bagOpen ~= M._state.lastCloseBagState then
			M._state.lastCloseBagState = bagOpen
			_G.czStoreSearchText = ""
			M._state.appliedStoreQuery = nil
		end
	end

	local st = _G.store
	if not st then return true end
	local storeCountChanged = (type(st.storeItems) == "table" and #st.storeItems ~= M._state.lastShownStoreCount)
	local groupCountChanged = (type(st.groupItems) == "table" and #st.groupItems ~= M._state.lastShownGroupCount)
	if storeCountChanged and rawequal(st.storeItems, M._state.rawStoreItems) then
		M._state.filteredStoreItems = nil
	end
	if groupCountChanged and rawequal(st.groupItems, M._state.rawGroupItems) then
		M._state.filteredGroupItems = nil
	end
	local storeChanged = (type(st.storeItems) == "table" and not rawequal(st.storeItems, M._state.filteredStoreItems))
		or storeCountChanged
		or (_G.czStoreSearchText or "") ~= M._state.appliedStoreQuery
	local groupChanged = (type(st.groupItems) == "table" and not rawequal(st.groupItems, M._state.filteredGroupItems))
		or groupCountChanged
		or (_G.czGroupSearchText or "") ~= M._state.appliedGroupQuery

	if storeChanged or groupChanged then
		M.ApplyStoreFilter()
	end
	return true
end

function M.OnStoreEditKey(side, keyPressed)
	if keyPressed == 27 then
		if side == "left" and (_G.czStoreSearchText or "") ~= "" then
			_G.czStoreSearchText = ""
			M.ApplyStoreFilter()
			return 0
		elseif side == "right" and (_G.czGroupSearchText or "") ~= "" then
			_G.czGroupSearchText = ""
			M.ApplyStoreFilter()
			return 0
		end
	end
	return 1
end

function M._LayoutStoreOverlay()
	if type(_G.EEex_Menu_Find) ~= "function" or type(_G.Infinity_SetArea) ~= "function" then
		return
	end
	local storeMenu = _G.EEex_Menu_Find("STORE_BUYSELL")
	if not storeMenu then return end

	local leftRect, rightRect = nil, nil
	local listType = _G.uiItemType and _G.uiItemType.ITEM_LIST or 5
	local btnType  = _G.uiItemType and _G.uiItemType.ITEM_BUTTON or 2
	for item in _eachMenuItem(storeMenu) do
		local a = item.area
		if a then
			local key = _itemPtrKey(item)
			if item.type == listType and a.y >= 130 and a.y <= 200 and a.h >= 250 then
				local orig = M._state.storeOrigAreas[key]
				if not orig then
					orig = { x = a.x, y = a.y, w = a.w, h = a.h }
					M._state.storeOrigAreas[key] = orig
				end
				-- Respect BubbStoreExtension / runtime height changes while never subtracting 28 twice
				local baseY = orig.y
				local curH = (a.y == baseY) and a.h or (orig.h > 0 and orig.h or a.h + 28)
				if a.y == baseY then
					orig.h = a.h
					curH = a.h
				end
				a.y = baseY + 28
				a.h = math.max(60, curH - 28)
				if orig.x < 250 then
					leftRect = { x = orig.x, y = baseY, w = orig.w, h = curH }
				elseif orig.x >= 350 and not rightRect then
					rightRect = { x = orig.x, y = baseY, w = orig.w, h = curH }
				end
			elseif item.type ~= listType and item.type ~= btnType and a.w >= 340 and a.h >= 300 and a.y >= 140 and a.y <= 180 then
				-- Also shift the two IsSpriteOrderable() == false cover labels cleanly (ITEM_NONE)
				local orig = M._state.storeOrigAreas[key]
				if not orig then
					orig = { x = a.x, y = a.y, w = a.w, h = a.h }
					M._state.storeOrigAreas[key] = orig
				end
				if a.y == orig.y then
					orig.h = a.h
					a.y = orig.y + 28
					a.h = math.max(60, orig.h - 28)
				end
			end
		end
	end

	if leftRect then
		local bx = leftRect.x + 2
		local by = leftRect.y + 1
		local bw = math.max(120, leftRect.w - 22)
		_G.Infinity_SetArea("czStoLeftBg",   bx, by, bw, 24)
		_G.Infinity_SetArea("czStoLeftHint", bx + 8, by, bw - 16, 24)
		_G.Infinity_SetArea("czStoLeftEdit", bx + 8, by + 2, bw - 16, 20)
	end
	if rightRect then
		local bx = rightRect.x + 2
		local by = rightRect.y + 1
		local bw = math.max(120, rightRect.w - 22)
		_G.Infinity_SetArea("czStoRightBg",   bx, by, bw, 24)
		_G.Infinity_SetArea("czStoRightHint", bx + 8, by, bw - 16, 24)
		_G.Infinity_SetArea("czStoRightEdit", bx + 8, by + 2, bw - 16, 20)
	end
end

-- =====================================================================
-- Hook Installation (Menu lifecycle, storeScreen methods, Keybinds)
-- =====================================================================

function M._MapStoreIndex(idx0)
	if type(idx0) ~= "number" or not M._state.storeIndexMap then return idx0 end
	local mapped = M._state.storeIndexMap[idx0 + 1]
	return (mapped ~= nil) and mapped or idx0
end

function M._MapGroupIndex(idx0)
	if type(idx0) ~= "number" or not M._state.groupIndexMap then return idx0 end
	local mapped = M._state.groupIndexMap[idx0 + 1]
	return (mapped ~= nil) and mapped or idx0
end

function M.InstallStoreMethodWrappers()
	local ss = _G.storeScreen
	if type(ss) ~= "table" and type(ss) ~= "userdata" then return end
	local target = ss
	if type(ss) == "userdata" then
		local mt = getmetatable(ss)
		if type(mt) ~= "table" then return end
		local idx = rawget(mt, "__index")
		target = (type(idx) == "table") and idx or mt
	end
	if type(target) ~= "table" then return end

	M._wrappedFuncs = M._wrappedFuncs or setmetatable({}, { __mode = "k" })
	local function wrap(methodName, builder)
		local cur = target[methodName] or ss[methodName]
		if type(cur) ~= "function" or M._wrappedFuncs[cur] then return end
		local wrapped = builder(cur)
		target[methodName] = wrapped
		M._wrappedFuncs[wrapped] = true
	end

	local function _prepareRawTablesForEngine()
		if _G.store then
			if M._state.rawStoreItems ~= nil then
				_G.store.storeItems = M._state.rawStoreItems
			end
			if M._state.rawGroupItems ~= nil then
				_G.store.groupItems = M._state.rawGroupItems
			end
		end
		M._state.filteredStoreItems = nil
		M._state.filteredGroupItems = nil
	end

	local function _wrapStoreIndexed(methodName, mapFn, rawField, storeField)
		wrap(methodName, function(orig)
			return function(self, idx0, a2, ...)
				local mapped = mapFn(idx0)
				if _G.store and M._state[rawField] then
					_G.store[storeField] = M._state[rawField]
				end
				local res = { orig(self, mapped, a2, ...) }
				if M.IsStoreVisible() then M.ApplyStoreFilter() end
				return _unpack(res)
			end
		end)
	end

	local function _wrapPanelRefresh(methodName)
		wrap(methodName, function(orig)
			return function(self, ...)
				_prepareRawTablesForEngine()
				local res = { orig(self, ...) }
				if M.IsStoreVisible() then M.ApplyStoreFilter() end
				return _unpack(res)
			end
		end)
	end

	_wrapStoreIndexed("SelectStoreItem",   M._MapStoreIndex, "rawStoreItems", "storeItems")
	_wrapStoreIndexed("SetStoreItemCount", M._MapStoreIndex, "rawStoreItems", "storeItems")
	_wrapStoreIndexed("SelectGroupItem",   M._MapGroupIndex, "rawGroupItems", "groupItems")
	_wrapStoreIndexed("SetGroupItemCount", M._MapGroupIndex, "rawGroupItems", "groupItems")

	_wrapPanelRefresh("UpdateBuySellPanel")
	_wrapPanelRefresh("OnBuyItemButtonClick")
	_wrapPanelRefresh("OnSellItemButtonClick")

	wrap("OpenBag", function(orig)
		return function(self, bagRes, ...)
			if type(bagRes) == "string" and bagRes ~= "" then
				M._state.openBagResref = _trimZ(bagRes):upper()
			end
			return orig(self, bagRes, ...)
		end
	end)
end

function M.InstallMenuHooks()
	if type(_G.EEex_Menu_Find) ~= "function"
		or type(_G.EEex_Menu_GetItemFunction) ~= "function"
		or type(_G.EEex_Menu_SetItemFunction) ~= "function"
	then
		return
	end
	if M._IsOverhaulSkinActive() then return end

	if type(_G.EEex_Menu_LoadFile) == "function" then
		pcall(_G.EEex_Menu_LoadFile, "CZSRC")
	end

	-- Track bag resref opened from Inventory
	if type(_G.Infinity_OpenInventoryContainer) == "function" and not M._origOpenInvCont then
		M._origOpenInvCont = _G.Infinity_OpenInventoryContainer
		_G.Infinity_OpenInventoryContainer = function(bagRes, ...)
			if type(bagRes) == "string" and bagRes ~= "" then
				M._state.openBagResref = _trimZ(bagRes):upper()
			end
			return M._origOpenInvCont(bagRes, ...)
		end
	end

	-- Hook INVENTORY onOpen / onClose
	local invMenu = _G.EEex_Menu_Find("INVENTORY")
	if invMenu then
		local oldOpen = _G.EEex_Menu_GetItemFunction(invMenu.reference_onOpen)
		_G.EEex_Menu_SetItemFunction(invMenu.reference_onOpen, function(...)
			if oldOpen then oldOpen(...) end
			if M.IsEnabled() and not M._IsOverhaulSkinActive() then
				M._LayoutInventoryOverlay()
				if type(_G.Infinity_PushMenu) == "function" and not _G.Infinity_IsMenuOnStack("CZSRC_INV") then
					_G.Infinity_PushMenu("CZSRC_INV")
				end
				if M._state.invOpen then
					M._state.invDirty = true
				end
			end
		end)

		local oldClose = _G.EEex_Menu_GetItemFunction(invMenu.reference_onClose)
		_G.EEex_Menu_SetItemFunction(invMenu.reference_onClose, function(...)
			if type(_G.Infinity_PopMenu) == "function" and _G.Infinity_IsMenuOnStack("CZSRC_INV") then
				_G.Infinity_PopMenu("CZSRC_INV")
			end
			if oldClose then oldClose(...) end
		end)
	end

	-- Hook STORE_BUYSELL onOpen / onClose
	local stoMenu = _G.EEex_Menu_Find("STORE_BUYSELL")
	if stoMenu then
		M._state.storeOrigAreas = {}
		local oldOpen = _G.EEex_Menu_GetItemFunction(stoMenu.reference_onOpen)
		_G.EEex_Menu_SetItemFunction(stoMenu.reference_onOpen, function(...)
			M.InstallStoreMethodWrappers()
			if oldOpen then oldOpen(...) end
			if M.IsEnabled() and not M._IsOverhaulSkinActive() then
				M._LayoutStoreOverlay()
				if M._state.pendingContainerQuery ~= nil then
					_G.czStoreSearchText = M._state.pendingContainerQuery
					M._state.pendingContainerQuery = nil
				else
					_G.czStoreSearchText = ""
				end
				_G.czGroupSearchText = ""
				M._state.appliedStoreQuery = nil
				M._state.appliedGroupQuery = nil
				M._state.lastCloseBagState = false
				if _G.storeScreen and type(_G.storeScreen.IsCloseBagButtonClickable) == "function" then
					pcall(function() M._state.lastCloseBagState = (_G.storeScreen:IsCloseBagButtonClickable() == true) end)
				end
				if type(_G.Infinity_PushMenu) == "function" and not _G.Infinity_IsMenuOnStack("CZSRC_STO") then
					_G.Infinity_PushMenu("CZSRC_STO")
				end
				M.ApplyStoreFilter()
			end
		end)

		local oldClose = _G.EEex_Menu_GetItemFunction(stoMenu.reference_onClose)
		_G.EEex_Menu_SetItemFunction(stoMenu.reference_onClose, function(...)
			-- Note: Baldur.exe may already clear m_pEngineStore before onClose runs;
			-- bag snapshots already happen in ApplyStoreFilter() while the store is alive.
			if type(_G.Infinity_PopMenu) == "function" and _G.Infinity_IsMenuOnStack("CZSRC_STO") then
				_G.Infinity_PopMenu("CZSRC_STO")
			end
			M._state.rawStoreItems = nil
			M._state.filteredStoreItems = nil
			M._state.lastShownStoreCount = 0
			M._state.storeIndexMap = nil
			M._state.rawGroupItems = nil
			M._state.filteredGroupItems = nil
			M._state.lastShownGroupCount = 0
			M._state.groupIndexMap = nil
			M._state.openBagResref = nil
			if oldClose then oldClose(...) end
		end)
	end
end

function M._IsCtrlDown()
	if type(_G.EEex_Key_IsDown) ~= "function" or type(_G.EEex_Key_GetFromName) ~= "function" then
		return false
	end
	local lctrl = _G.EEex_Key_GetFromName("Left Ctrl")
	local rctrl = _G.EEex_Key_GetFromName("Right Ctrl")
	return (lctrl and _G.EEex_Key_IsDown(lctrl)) or (rctrl and _G.EEex_Key_IsDown(rctrl)) or false
end

function M.OnKeyPressed(key)
	if not M.IsEnabled() or M._IsOverhaulSkinActive() then return end
	if M._IsAnyModalOpen() then return end

	local keyF = type(_G.EEex_Key_GetFromName) == "function" and _G.EEex_Key_GetFromName("F") or 102
	local keyEsc = type(_G.EEex_Key_GetFromName) == "function" and _G.EEex_Key_GetFromName("Escape") or 27

	if key == keyF and M._IsCtrlDown() then
		if M.IsInvButtonVisible() then
			M.OpenInvSearch()
			return
		elseif M.IsStoreVisible() then
			local leftFocused = (_G.Infinity_TextEditHasFocus and _G.Infinity_TextEditHasFocus() == 1)
				and M._state.lastFocusedStoreSide == "left"
			local targetEdit = leftFocused and "czStoRightEdit" or "czStoLeftEdit"
			M._state.lastFocusedStoreSide = leftFocused and "right" or "left"
			M._state.pendingFocusEdit = targetEdit
			if type(_G.Infinity_FocusTextEdit) == "function" then
				pcall(_G.Infinity_FocusTextEdit, targetEdit)
			end
			return
		end
	end

	if key == keyEsc or key == 27 then
		if M.IsInvButtonVisible() and M._state.invOpen then
			M.CloseInvSearch()
		elseif M.IsStoreVisible() then
			if (_G.czStoreSearchText or "") ~= "" or (_G.czGroupSearchText or "") ~= "" then
				_G.czStoreSearchText = ""
				_G.czGroupSearchText = ""
				M.ApplyStoreFilter()
			end
		end
	end
end

function M.Init()
	M.RefreshEnabledFromINI()
	M._RefreshLanguage()
	M.InstallStoreMethodWrappers()

	if M._state.initialized then return end
	M._state.initialized = true

	if type(_G.EEex_Menu_Find) == "function" and _G.EEex_Menu_Find("INVENTORY") then
		M.InstallMenuHooks()
	end
	if type(_G.EEex_Menu_AddAfterMainFileLoadedListener) == "function" then
		_G.EEex_Menu_AddAfterMainFileLoadedListener(function()
			M.InstallStoreMethodWrappers()
			M.InstallMenuHooks()
		end)
	end
	if type(_G.EEex_Menu_AddAfterMainFileReloadedListener) == "function" then
		_G.EEex_Menu_AddAfterMainFileReloadedListener(function()
			M.InstallStoreMethodWrappers()
			M.InstallMenuHooks()
		end)
	end
	if type(_G.EEex_GameState_AddInitializedListener) == "function" then
		_G.EEex_GameState_AddInitializedListener(function()
			M._state.liveBagCache = {}
			M.InstallStoreMethodWrappers()
		end)
	end
	if type(_G.EEex_GameState_AddDestroyedListener) == "function" then
		_G.EEex_GameState_AddDestroyedListener(function()
			M._state.liveBagCache = {}
		end)
	end
	if type(_G.EEex_Menu_AddTranslationLoadedListener) == "function" then
		_G.EEex_Menu_AddTranslationLoadedListener(function()
			M._RefreshLanguage()
		end)
	end
	if type(_G.EEex_Key_AddPressedListener) == "function" then
		_G.EEex_Key_AddPressedListener(function(key)
			M.OnKeyPressed(key)
		end)
	end
end

_G.CZSRC = M
return M
