-- Chriz BG Modpack Component 709: Container Quality of Life (EEex Runtime)
-- Pure runtime hooks & template injection (BG:EE, SoD, BG2:EE, EET, IWD:EE 2.7.3.0; EEex v1.2.0 & v1.3.1)

local M = _G.CZBAG or {}
_G.CZBAG = M

local SYNTHETIC_IDENTIFY_ID = -709709
local SYNTHETIC_IDENTIFY_SLOT = "__czbag_identify"

local MAGE_LEARN_CLASSES = {
	[1]  = true, -- MAGE
	[5]  = true, -- BARD
	[7]  = true, -- FIGHTER_MAGE
	[10] = true, -- FIGHTER_MAGE_THIEF
	[13] = true, -- MAGE_THIEF
	[14] = true, -- CLERIC_MAGE
	[17] = true, -- FIGHTER_MAGE_CLERIC
}

local STAT_TOME_EFFECTS = {
	[6]   = true, -- Charisma
	[10]  = true, -- Constitution
	[15]  = true, -- Dexterity
	[19]  = true, -- Intelligence
	[44]  = true, -- Strength
	[49]  = true, -- Wisdom
	[104] = true, -- XP Bonus
}

M._state = M._state or {
	enabled               = true,
	initialized           = false,
	hooksInstalled        = false,
	optionsRegistered     = false,
	menuInjected          = false,
	trampolineReady       = false,
	trampolineAttempted   = false,
	fnCompressItems       = nil,
	pStoreCell            = nil,
	activeCtx             = nil,
	identifyCtx           = nil,
	lastSelectedSpriteId  = nil,
	engStrrefCache        = {},
	scrollInfoCache       = {},
	itemUsableCache       = {},
	orig                  = {},
	wrappedUpdatePanel    = nil,
}

--------------------------------------------------------------------------------
-- Bit & Numeric Helpers (Lua 5.1 / 5.2 / LuaJIT 2.1 portable)
--------------------------------------------------------------------------------

local function band(a, b)
	a = tonumber(a) or 0
	b = tonumber(b) or 0
	if type(_G.EEex_BAnd) == "function" then
		return _G.EEex_BAnd(a, b)
	end
	if _G.bit and _G.bit.band then
		return _G.bit.band(a, b)
	end
	if _G.bit32 and _G.bit32.band then
		return _G.bit32.band(a, b)
	end
	local res, bitval = 0, 1
	while a > 0 and b > 0 do
		if (a % 2) == 1 and (b % 2) == 1 then
			res = res + bitval
		end
		a = math.floor(a / 2)
		b = math.floor(b / 2)
		bitval = bitval * 2
	end
	return res
end

local function bor(a, b)
	a = tonumber(a) or 0
	b = tonumber(b) or 0
	if type(_G.EEex_BOr) == "function" then
		return _G.EEex_BOr(a, b)
	end
	if _G.bit and _G.bit.bor then
		return _G.bit.bor(a, b)
	end
	if _G.bit32 and _G.bit32.bor then
		return _G.bit32.bor(a, b)
	end
	local res, bitval = 0, 1
	while a > 0 or b > 0 do
		if (a % 2) == 1 or (b % 2) == 1 then
			res = res + bitval
		end
		a = math.floor(a / 2)
		b = math.floor(b / 2)
		bitval = bitval * 2
	end
	return res
end

local function bclear(a, mask)
	a = tonumber(a) or 0
	mask = tonumber(mask) or 0
	if band(a, mask) ~= 0 then
		return a - band(a, mask)
	end
	return a
end

local function safePtr(ud)
	if ud == nil then return 0 end
	if type(ud) == "number" then return ud end
	if type(_G.EEex_UDToPtr) == "function" then
		local ok, ptr = pcall(_G.EEex_UDToPtr, ud)
		if ok and type(ptr) == "number" then return ptr end
	end
	return 0
end

local function upperRes(s)
	if type(s) ~= "string" then return "" end
	local clean = s:match("^([^%z]+)") or ""
	return string.upper((clean:gsub("%s+$", "")))
end

local function safeCall(fn, ...)
	if type(fn) ~= "function" then return nil end
	local ok, r1, r2, r3, r4 = pcall(fn, ...)
	if ok then return r1, r2, r3, r4 end
	return nil
end

local function safeMethod(obj, name, ...)
	if obj == nil then return nil end
	local okFn, fn = pcall(function() return obj[name] end)
	if not okFn or fn == nil then return nil end
	local ok, r1, r2, r3 = pcall(fn, obj, ...)
	if ok then return r1, r2, r3 end
	return nil
end

local function safeField(obj, field)
	if obj == nil then return nil end
	local ok, val = pcall(function() return obj[field] end)
	if ok then return val end
	return nil
end

local function readLString(ptr, maxLen)
	if not ptr or ptr == 0 then return "" end
	if _G.EEex_ReadLString ~= nil then
		local ok, s = pcall(_G.EEex_ReadLString, ptr, maxLen)
		if ok and type(s) == "string" then
			return s:match("^([^%z]+)") or ""
		end
	end
	if _G.EEex_ReadU8 ~= nil then
		local chars = {}
		for i = 0, maxLen - 1 do
			local b = _G.EEex_ReadU8(ptr + i)
			if not b or b == 0 then break end
			chars[#chars + 1] = string.char(b)
		end
		return table.concat(chars)
	end
	return ""
end

local function readU8(ptr)
	return _G.EEex_ReadU8 and _G.EEex_ReadU8(ptr) or 0
end

local function readU16(ptr)
	if _G.EEex_ReadU16 then return _G.EEex_ReadU16(ptr) or 0 end
	return readU8(ptr) + readU8(ptr + 1) * 256
end

local function readU32(ptr)
	if _G.EEex_ReadU32 then return _G.EEex_ReadU32(ptr) or 0 end
	return readU16(ptr) + readU16(ptr + 2) * 65536
end

local function readS32(ptr)
	if _G.EEex_Read32 then return _G.EEex_Read32(ptr) or 0 end
	local u = readU32(ptr)
	if u >= 2147483648 then return u - 4294967296 end
	return u
end

--------------------------------------------------------------------------------
-- Localization & ENGINEST.2DA Strings
--------------------------------------------------------------------------------

function M.IsGermanUI()
	local uiStrings = _G.uiStrings
	if type(uiStrings) == "table" then
		local s = uiStrings["CLOSE_CONTAINER_BUTTON"] or uiStrings["TO_CONTAINER_BUTTON"] or ""
		if type(s) == "string" and (s:find("BEH", 1, true) or s:find("Beh", 1, true) or s:find("SCHLIE", 1, true)) then
			return true
		end
	end
	return false
end

local function L(deText, enText)
	if M.IsGermanUI() then return deText end
	return enText
end

function M.GetEngineStrref(rowLabel, fallbackStrref)
	local cache = M._state.engStrrefCache
	if cache[rowLabel] ~= nil then
		return cache[rowLabel]
	end
	local val = nil
	if type(_G.EEex_Resource_Load2DA) == "function" then
		local ok, arr = pcall(_G.EEex_Resource_Load2DA, "ENGINEST")
		if ok and arr then
			local okCol, s = pcall(function() return arr:getAtLabels("StrRef", rowLabel) end)
			if okCol and tonumber(s) then
				val = tonumber(s)
			else
				local okRow, rowIdx = pcall(function() return arr:findRowLabel(rowLabel) end)
				if okRow and type(rowIdx) == "number" and rowIdx >= 0 then
					local okPt, s2 = pcall(function() return arr:getAtPoint(0, rowIdx) end)
					if okPt and tonumber(s2) then
						val = tonumber(s2)
					end
				end
			end
		end
	end
	local resolved = val or fallbackStrref
	cache[rowLabel] = resolved
	return resolved
end

local function fetchString(strrefOrFallback, fallbackText)
	if type(_G.Infinity_FetchString) == "function" and type(strrefOrFallback) == "number" and strrefOrFallback > 0 then
		local ok, s = pcall(_G.Infinity_FetchString, strrefOrFallback)
		if ok and type(s) == "string" and s ~= "" then
			return s
		end
	end
	return fallbackText or ""
end

local function showInfoPopup(strrefOrText)
	_G.TEXT_popup_info = strrefOrText
	if type(_G.Infinity_PushMenu) == "function" then
		_G.Infinity_PushMenu("POPUP_INFO")
	end
end

local function playSound(resref)
	if type(_G.Infinity_PlaySound) == "function" and type(resref) == "string" and resref ~= "" then
		pcall(_G.Infinity_PlaySound, resref)
	end
end

--------------------------------------------------------------------------------
-- Configuration / EEex Options Integration
--------------------------------------------------------------------------------

function M.IsEnabled()
	return M._state.enabled ~= false
end

function M.SetEnabled(flag)
	M._state.enabled = (flag ~= false and flag ~= 0)
	if type(_G.EEex_Options_Get) == "function" then
		local opt = safeCall(_G.EEex_Options_Get, "CZBAG_Enable")
		if opt and type(opt.set) == "function" then
			local target = M._state.enabled and 1 or 0
			if safeMethod(opt, "get") ~= target then
				pcall(function() opt:set(target) end)
			end
		end
	end
	if _G.storeScreen and type(_G.storeScreen.UpdateBuySellPanel) == "function" and safeMethod(_G.storeScreen, "IsContainer") then
		pcall(function() _G.storeScreen:UpdateBuySellPanel() end)
	end
end

local function ensureOptionTranslations()
	local uiStrings = _G.uiStrings
	if type(uiStrings) == "table" then
		uiStrings["CZBAG_Tab"] = L("Behälter-Komfort", "Container QoL")
		uiStrings["CZBAG_Enable_Label"] = L("Behälter-Komfort aktivieren", "Enable Container QoL")
		uiStrings["CZBAG_Enable_Desc"] = L(
			"Ermöglicht direktes Zauber-Lernen, Identifizieren, Trank-/Leitfaden-Nutzung außerhalb des Kampfes sowie „Alle einlagern“ in eigenen Inventarbehältern.",
			"Allows direct Write Magic, Identify, out-of-combat potion/tome usage, and Store All directly inside party-owned containers."
		)
	end
end

local function registerEEexOption()
	if M._state.optionsRegistered then return end
	if type(_G.EEex_Options_Register) ~= "function"
		or type(_G.EEex_Options_Option) ~= "table"
		or type(_G.EEex_Options_ToggleType) ~= "table"
		or type(_G.EEex_Options_ClampedAccessor) ~= "table"
		or type(_G.EEex_Options_NumberLuaStorage) ~= "table" then
		return
	end
	ensureOptionTranslations()

	local okOpt = pcall(function()
		local opt = _G.EEex_Options_Option.new({
			["default"]  = 1,
			["type"]     = _G.EEex_Options_ToggleType.new(),
			["accessor"] = _G.EEex_Options_ClampedAccessor.new({ ["min"] = 0, ["max"] = 1 }),
			["storage"]  = _G.EEex_Options_NumberLuaStorage.new({ ["section"] = "CBM Container QoL", ["key"] = "Enable" }),
			["onChange"] = function(self)
				M._state.enabled = (self:get() ~= 0)
			end,
		})
		_G.EEex_Options_Register("CZBAG_Enable", opt)
		local regOpt = _G.EEex_Options_Get and _G.EEex_Options_Get("CZBAG_Enable")
		if regOpt and type(regOpt.get) == "function" then
			M._state.enabled = (regOpt:get() ~= 0)
		end

		if type(_G.EEex_Options_AddTab) == "function" and type(_G.EEex_Options_DisplayEntry) == "table"
			and type(_G.EEex_Options_ToggleWidget) == "table" then
			_G.EEex_Options_AddTab("CZBAG_Tab", function()
				ensureOptionTranslations()
				return {
					{
						_G.EEex_Options_DisplayEntry.new({
							["optionID"]    = "CZBAG_Enable",
							["label"]       = "CZBAG_Enable_Label",
							["description"] = "CZBAG_Enable_Desc",
							["widget"]      = _G.EEex_Options_ToggleWidget.new(),
						}),
					},
				}
			end)
		end
	end)
	if okOpt then
		M._state.optionsRegistered = true
	end
end

--------------------------------------------------------------------------------
-- Game / Engine / Sprite State Inspection
--------------------------------------------------------------------------------

local function getBaldurChitin()
	local eg = _G.EngineGlobals
	if eg == nil then return nil end
	return safeField(eg, "g_pBaldurChitin")
end

local function getEngineStore()
	local chitin = getBaldurChitin()
	if not chitin then return nil end
	return safeField(chitin, "m_pEngineStore")
end

local function getObjectGame()
	local chitin = getBaldurChitin()
	if not chitin then return nil end
	return safeField(chitin, "m_pObjectGame")
end

local function getSelectedSprite()
	if type(_G.EEex_Sprite_GetSelected) == "function" then
		local ok, sp = pcall(_G.EEex_Sprite_GetSelected)
		if ok and sp ~= nil then return sp end
	end
	if type(_G.EEex_Sprite_GetSelectedID) == "function" and type(_G.EEex_GameObject_Get) == "function" then
		local id = safeCall(_G.EEex_Sprite_GetSelectedID)
		if id and id ~= -1 then
			local sp = safeCall(_G.EEex_GameObject_Get, id)
			if sp ~= nil then return sp end
		end
	end
	return nil
end

local function getStoreResRef(cStore)
	if not cStore then return "" end
	local ptr = safePtr(cStore)
	if ptr ~= 0 then
		local s = upperRes(readLString(ptr, 8))
		if s ~= "" then return s end
	end
	local mRes = safeField(cStore, "m_resref") or safeField(cStore, "m_cRes")
	if mRes then
		local s = safeMethod(mRes, "get")
		if type(s) == "string" then return upperRes(s) end
	end
	return ""
end

local function partyOwnsContainerItem(bagRes)
	if bagRes == "" then return false end
	if type(_G.EEex_Sprite_GetInPortrait) ~= "function" then
		return false
	end
	for portraitIdx = 0, 5 do
		local sprite = safeCall(_G.EEex_Sprite_GetInPortrait, portraitIdx)
		if sprite ~= nil then
			local equip = safeField(sprite, "m_equipment")
			local items = equip and safeField(equip, "m_items")
			if items and type(items.get) == "function" then
				for slot = 0, 38 do
					local cItem = safeMethod(items, "get", slot)
					if cItem ~= nil then
						local pRes = safeField(cItem, "pRes")
						local rr = pRes and safeField(pRes, "resref")
						local itemRes = rr and safeMethod(rr, "get")
						if upperRes(itemRes) == bagRes then
							return true
						end
					end
				end
			end
		end
	end
	return false
end

function M.IsOwnInventoryContainer()
	if not M.IsEnabled() then return false end

	local ss = _G.storeScreen
	if not ss then return false end
	if not safeMethod(ss, "IsContainer") then return false end
	-- Close-Bag button is only clickable when returning from a nested bag back into a shop;
	-- standalone inventory containers report IsCloseBagButtonClickable() == false.
	if safeMethod(ss, "IsCloseBagButtonClickable") then return false end
	if safeMethod(ss, "IsSpriteOrderable") == false then return false end

	if type(_G.Infinity_IsMenuOnStack) == "function" then
		if not safeCall(_G.Infinity_IsMenuOnStack, "STORE_BUYSELL") then
			return false
		end
		if safeCall(_G.Infinity_IsMenuOnStack, "WORLD_CONTAINER") then
			return false
		end
	end

	local es = getEngineStore()
	if not es then return false end

	local pStore = safeField(es, "m_pStore")
	if not pStore then return false end

	local pBag = safeField(es, "m_pBag")
	if pBag ~= nil and safePtr(pBag) ~= 0 then
		return false
	end
	if pBag ~= nil and type(_G.EEex_UDToPtr) ~= "function" then
		-- Mocked test table where pBag is a truthy Lua table rather than nil
		return false
	end

	local storeRes = upperRes(safeMethod(safeField(es, "m_cResStore"), "get"))
	if storeRes == "" then
		storeRes = getStoreResRef(pStore)
	end
	local bagResField = safeField(es, "m_cResBag")
	local bagRes = upperRes(bagResField and safeMethod(bagResField, "get"))
	if bagRes ~= "" and storeRes ~= "" and bagRes ~= storeRes then
		return false
	end

	local header = safeField(pStore, "m_header")
	local storeType = header and safeField(header, "m_nStoreType")
	if storeType ~= 5 then
		return false
	end

	local prop = safeField(es, "m_cAIProprietor")
	if prop ~= nil then
		local ea = safeField(prop, "m_EnemyAlly")
		if ea ~= nil and ea ~= 2 then
			return false
		end
	end

	if storeRes == "" then return false end
	return partyOwnsContainerItem(storeRes)
end

function M.IsOutOfCombatAndCutscene()
	local game = getObjectGame()
	if game then
		local combatCounter = safeField(game, "m_nCombatCounter")
		if type(combatCounter) == "number" and combatCounter > 0 then
			return false
		end
		local inCutscene = safeField(game, "m_bInCutscene")
		if type(inCutscene) == "number" and inCutscene ~= 0 then
			return false
		elseif inCutscene == true then
			return false
		end
		local cutStatus = safeField(game, "m_nCutSceneStatus")
		if type(cutStatus) == "number" and cutStatus ~= 0 then
			return false
		end
	end
	if type(_G.EEex_Sprite_GetInPortrait) == "function" then
		for portraitIdx = 0, 5 do
			local sprite = safeCall(_G.EEex_Sprite_GetInPortrait, portraitIdx)
			if sprite ~= nil then
				local baseStats = safeField(sprite, "m_baseStats")
				local genState = baseStats and safeField(baseStats, "m_generalState") or 0
				if band(genState, 0xFC0) == 0 then
					local area = safeField(sprite, "m_pArea")
					if area ~= nil then
						local song = tonumber(safeField(area, "m_nBattleSongCounter")) or 0
						local dmg = tonumber(safeField(area, "m_nDamageCounter")) or 0
						local areaCombat = tonumber(safeField(area, "m_combatCounter")) or 0
						if song > 0 or dmg > 0 or areaCombat > 0 then
							return false
						end
					end
					if type(_G.EEex_Trigger_EvalConditionalStringAsAIBase) == "function" then
						local okC, inCombat = pcall(_G.EEex_Trigger_EvalConditionalStringAsAIBase, "CombatCounterGT(0)", sprite)
						if okC and (inCombat == true or (type(inCombat) == "number" and inCombat ~= 0)) then
							return false
						end
						local okS, seesEnemy = pcall(_G.EEex_Trigger_EvalConditionalStringAsAIBase, "See([EVILCUTOFF])", sprite)
						if okS and (seesEnemy == true or (type(seesEnemy) == "number" and seesEnemy ~= 0)) then
							return false
						end
					end
				end
			end
		end
	end
	return true
end

--------------------------------------------------------------------------------
-- Native CStore::CompressItems Resolution & Safe Execution
--------------------------------------------------------------------------------

local function findImageBase()
	if type(_G.EEex_GetImageBase) == "function" then
		local ok, b = pcall(_G.EEex_GetImageBase)
		if ok and type(b) == "number" and b > 0 then return b end
	end
	if type(_G.EEex_TryLabel) == "function" then
		local b = safeCall(_G.EEex_TryLabel, "ExeBase") or safeCall(_G.EEex_TryLabel, "ImageBase")
		if type(b) == "number" and b > 0 then return b end
	end
	return nil
end

local COMPRESS_INNER_PATTERN = {
	0x83, 0x7F, 0x14, 0x00, 0x77, 0x27, 0xF6, 0x47, 0x18, 0x01, 0x75,
	0x21, 0x48, 0x8B, 0xD3, 0x48, 0x8D, 0x8E, 0xA0, 0x00, 0x00, 0x00,
}

local COMPRESS_PROLOGUE = {
	0x48, 0x89, 0x5C, 0x24, 0x10, 0x56, 0x48, 0x83, 0xEC, 0x20, 0x48, 0x8B, 0x99, 0xA8, 0x00, 0x00, 0x00,
}

local function matchBytes(addr, bytes)
	for i = 1, #bytes do
		if readU8(addr + (i - 1)) ~= bytes[i] then
			return false
		end
	end
	return true
end

function M.FindCompressItemsAddress(exeBase)
	local base = exeBase or findImageBase()
	if not base or not _G.EEex_ReadU8 then
		return nil, "no_image_base"
	end
	if readU16(base) ~= 0x5A4D then
		return nil, "bad_mz"
	end
	local peOff = readU32(base + 0x3C)
	if peOff == 0 or readU32(base + peOff) ~= 0x4550 then
		return nil, "bad_pe"
	end
	local numSec = readU16(base + peOff + 6)
	local optSize = readU16(base + peOff + 20)
	local secStart = base + peOff + 24 + optSize

	local textAddr, textSize = nil, 0
	for s = 0, numSec - 1 do
		local sh = secStart + s * 40
		local secName = readLString(sh, 8)
		if secName == ".text" then
			local vSize = readU32(sh + 8)
			local rSize = readU32(sh + 16)
			textAddr = base + readU32(sh + 12)
			textSize = (rSize > 0 and vSize > 0) and math.min(vSize, rSize) or math.max(vSize, rSize)
			break
		end
	end
	if not textAddr or textSize < 64 then
		return nil, "no_text_section"
	end

	local hits = {}
	local limit = textAddr + textSize - #COMPRESS_INNER_PATTERN - 4
	local addr = textAddr + 0x24
	while addr <= limit do
		local w = readU32(addr)
		local has83 = (band(w, 0xFF) == 0x83)
			or (band(w, 0xFF00) == 0x8300)
			or (band(w, 0xFF0000) == 0x830000)
			or (band(w, 0xFF000000) == 0x83000000)
		if has83 then
			for off = 0, 3 do
				local cand = addr + off
				if cand <= limit and readU8(cand) == 0x83 and readU8(cand + 1) == 0x7F and readU8(cand + 2) == 0x14 then
					if matchBytes(cand, COMPRESS_INNER_PATTERN) then
						hits[#hits + 1] = cand
					end
				end
			end
		end
		addr = addr + 4
	end

	if #hits ~= 1 then
		return nil, "pattern_count_" .. tostring(#hits)
	end

	local fnAddr = hits[1] - 0x24
	if not matchBytes(fnAddr, COMPRESS_PROLOGUE) then
		return nil, "prologue_mismatch"
	end
	return fnAddr, nil
end

function M.BuildCompressTrampoline(pStoreCell, fnCompress)
	return {
		"sub rsp, 40 #ENDL",
		"mov rax, ", pStoreCell, " #ENDL",
		"mov rcx, qword ptr ds:[rax] #ENDL",
		"test rcx, rcx #ENDL",
		"jz czbag_skip_compress #ENDL",
		"mov rax, ", fnCompress, " #ENDL",
		"call rax #ENDL",
		"czbag_skip_compress: #ENDL",
		"xor eax, eax #ENDL",
		"add rsp, 40 #ENDL",
		"ret #ENDL",
	}
end

local function ensureCompressTrampoline()
	local st = M._state
	if st.trampolineReady then return true end
	if st.trampolineAttempted then return false end
	st.trampolineAttempted = true

	if type(_G.EEex_Malloc) ~= "function"
		or type(_G.EEex_Write64) ~= "function"
		or type(_G.EEex_JITNearAsLuaFunction) ~= "function" then
		return false
	end

	local fnCompress = M.FindCompressItemsAddress()
	if not fnCompress then
		return false
	end

	local pCell = _G.EEex_Malloc(8)
	if not pCell or pCell == 0 then
		return false
	end
	_G.EEex_Write64(pCell, 0)

	local asm = M.BuildCompressTrampoline(pCell, fnCompress)
	local ok = pcall(_G.EEex_JITNearAsLuaFunction, "CZBAG_NativeCompressStore", asm)
	if ok and type(_G.CZBAG_NativeCompressStore) == "function" then
		st.fnCompressItems = fnCompress
		st.pStoreCell = pCell
		st.trampolineReady = true
		return true
	end
	return false
end

local function compressStore(cStore)
	if not cStore then return false end
	if type(M._testCompressStore) == "function" then
		return M._testCompressStore(cStore)
	end
	if ensureCompressTrampoline() and M._state.pStoreCell then
		_G.EEex_Write64(M._state.pStoreCell, safePtr(cStore))
		pcall(_G.CZBAG_NativeCompressStore)
		_G.EEex_Write64(M._state.pStoreCell, 0)
		return true
	end
	return false
end

--------------------------------------------------------------------------------
-- Manual ITM / SPL Binary Inspection (avoids EEex_Resource_GetItemAbility bug)
--------------------------------------------------------------------------------

local function resolveResourcePtr(resUD)
	if not resUD then return 0 end
	local p = safePtr(resUD)
	if p ~= 0 then return p end
	return 0
end

local function readEffectAt(basePtr, efOff, absEfIdx)
	local p = basePtr + efOff + absEfIdx * 0x30
	return {
		effectID         = readU16(p + 0x00),
		targetType       = readU8(p + 0x02),
		spellLevel       = readU8(p + 0x03),
		effectAmount     = readS32(p + 0x04),
		dwFlags          = readU32(p + 0x08),
		durationType     = readU8(p + 0x0C),
		duration         = readU32(p + 0x0E),
		probabilityUpper = readU8(p + 0x12),
		probabilityLower = readU8(p + 0x13),
		res              = upperRes(readLString(p + 0x14, 8)),
		numDice          = readU32(p + 0x1C),
		diceSize         = readU32(p + 0x20),
		savingThrow      = readU32(p + 0x24),
		saveMod          = readS32(p + 0x28),
		special          = readU32(p + 0x2C),
	}
end

local function readAbilityAt(basePtr, abOff, abIdx)
	local p = basePtr + abOff + abIdx * 0x38
	return {
		type            = readU8(p + 0x00),
		idReq           = readU8(p + 0x01),
		loc             = readU8(p + 0x02),
		target          = readU8(p + 0x0C),
		effectCount     = readU16(p + 0x1E),
		startingEffect  = readU16(p + 0x20),
		charges         = readU16(p + 0x22),
		chargeDepletion = readU8(p + 0x24),
	}
end

local function getItemData(itemResRef)
	itemResRef = upperRes(itemResRef)
	if itemResRef == "" or type(_G.EEex_Resource_Demand) ~= "function" then
		return nil
	end
	local hdr = safeCall(_G.EEex_Resource_Demand, itemResRef, "ITM")
	if not hdr then return nil end

	-- Support both real userdata (byte offsets) and mock tables cleanly
	local basePtr = resolveResourcePtr(hdr)
	local itemType = safeField(hdr, "itemType") or 0
	local loreValue = safeField(hdr, "loreValue") or 0
	local maxStackable = safeField(hdr, "maxStackable") or 1
	local abilityCount = safeField(hdr, "abilityCount") or 0
	local abilityOffset = safeField(hdr, "abilityOffset") or 0x72
	local effectsOffset = safeField(hdr, "effectsOffset") or 0x72
	local usability = safeField(hdr, "notUsableBy")

	local abilities = {}
	if basePtr ~= 0 and _G.EEex_ReadU8 ~= nil then
		for i = 0, abilityCount - 1 do
			local ab = readAbilityAt(basePtr, abilityOffset, i)
			ab.effects = {}
			for j = 0, ab.effectCount - 1 do
				ab.effects[#ab.effects + 1] = readEffectAt(basePtr, effectsOffset, ab.startingEffect + j)
			end
			abilities[i + 1] = ab
		end
	elseif type(hdr._abilities) == "table" then
		abilities = hdr._abilities
	end

	return {
		resRef       = itemResRef,
		itemType     = itemType,
		loreValue    = loreValue,
		maxStackable = maxStackable,
		abilityCount = abilityCount,
		notUsableBy  = usability,
		abilities    = abilities,
	}
end

local function getSpellData(spellResRef)
	spellResRef = upperRes(spellResRef)
	if spellResRef == "" or type(_G.EEex_Resource_Demand) ~= "function" then
		return nil
	end
	local hdr = safeCall(_G.EEex_Resource_Demand, spellResRef, "SPL")
	if not hdr then return nil end
	return {
		resRef      = spellResRef,
		itemType    = safeField(hdr, "itemType") or 0,
		notUsableBy = safeField(hdr, "notUsableBy") or 0,
		spellLevel  = safeField(hdr, "spellLevel") or 0,
	}
end

function M.InspectArcaneScroll(itemResRef)
	local cache = M._state.scrollInfoCache
	local key = upperRes(itemResRef)
	if cache[key] ~= nil then
		return cache[key] or nil
	end

	local item = getItemData(key)
	if not item or item.itemType ~= 11 or #item.abilities == 0 then
		cache[key] = false
		return nil
	end

	local learnAbIdx, learnAb, spellRes = nil, nil, nil
	-- Check standard ab[1] (second ability, index 2 in 1-based list) first, then any ability
	local scanOrder = {}
	if #item.abilities >= 2 then scanOrder[#scanOrder + 1] = 2 end
	for idx = 1, #item.abilities do
		if idx ~= 2 then scanOrder[#scanOrder + 1] = idx end
	end

	for _, abOne in ipairs(scanOrder) do
		local ab = item.abilities[abOne]
		if ab and type(ab.effects) == "table" then
			for _, ef in ipairs(ab.effects) do
				if ef.effectID == 147 and ef.res ~= "" then
					learnAbIdx = abOne
					learnAb = ab
					spellRes = ef.res
					break
				end
			end
		end
		if learnAb then break end
	end

	if not learnAb or not spellRes then
		cache[key] = false
		return nil
	end

	local spl = getSpellData(spellRes)
	if not spl or spl.itemType ~= 1 or spl.spellLevel < 1 or spl.spellLevel > 9 then
		cache[key] = false
		return nil
	end

	local info = {
		itemResRef       = key,
		spellResRef      = spl.resRef,
		spellLevel       = spl.spellLevel,
		spellNotUsableBy = spl.notUsableBy,
		learnEffects     = learnAb.effects,
		item             = item,
	}
	cache[key] = info
	return info
end

function M.ClassifyContainerUsableItem(itemResRef, identified)
	if (identified or 0) == 0 then return nil end
	local key = upperRes(itemResRef)
	if key == "" then return nil end

	local scrollInfo = M.InspectArcaneScroll(key)
	if scrollInfo then
		return {
			kind       = "scroll",
			scrollInfo = scrollInfo,
			item       = scrollInfo.item,
		}
	end

	local item = getItemData(key)
	if not item then return nil end

	if item.itemType == 9 and #item.abilities >= 1 then
		return {
			kind    = "potion",
			item    = item,
			effects = item.abilities[1].effects or {},
			sound   = "GAM_07",
		}
	end

	-- Single-use self stat Tome (BOOK*, Books/Notes itemType 37, or generic misc 0 strictly verified)
	if item.abilityCount == 1 and #item.abilities == 1
		and (item.itemType == 37 or item.itemType == 0 or key:sub(1, 4) == "BOOK") then
		local ab = item.abilities[1]
		local isSelf = (ab.target == 5 or ab.target == 7)
		if ab.type == 3 and isSelf and ab.chargeDepletion == 1 and ab.charges <= 1 and #(ab.effects or {}) >= 1 then
			local hasCastOpcode = false
			local hasStatGain = false
			for _, ef in ipairs(ab.effects) do
				if ef.effectID == 146 or ef.effectID == 147 or ef.effectID == 148 then
					hasCastOpcode = true
					break
				end
				if STAT_TOME_EFFECTS[ef.effectID] and (ef.durationType == 1 or ef.durationType == 9) then
					hasStatGain = true
				end
			end
			if (not hasCastOpcode) and hasStatGain then
				return {
					kind    = "tome",
					item    = item,
					effects = ab.effects,
					sound   = "EFF_P86",
				}
			end
		end
	end

	return nil
end

--------------------------------------------------------------------------------
-- Character Spellbook & INTMOD.2DA Validation
--------------------------------------------------------------------------------

local function isDualClassMageInactive(sprite)
	local base = safeField(sprite, "m_baseStats")
	if not base then return false end
	local flags = safeField(base, "m_flags") or 0
	if band(flags, 0x08) ~= 0 then
		local level1 = safeField(base, "m_level1") or 0
		local level2 = safeField(base, "m_level2") or 0
		if level1 <= level2 then
			return true
		end
	end
	return false
end

function M.CanSpriteLearnArcaneScrolls(sprite)
	if not sprite then return false end
	local typeAI = safeField(sprite, "m_typeAI")
	local classId = typeAI and safeField(typeAI, "m_Class")
	if not MAGE_LEARN_CLASSES[classId] then
		return false
	end
	if isDualClassMageInactive(sprite) then
		return false
	end
	return true
end

function M.HasKnownMageSpell(sprite, spellLevel1Based, spellResRef)
	if not sprite or type(sprite.GetKnownSpellMage) ~= "function" then
		return false, 0
	end
	local lvl0 = spellLevel1Based - 1
	local idx = 0
	local count = 0
	local target = upperRes(spellResRef)
	while true do
		local entry = safeMethod(sprite, "GetKnownSpellMage", lvl0, idx)
		if entry == nil then break end
		count = count + 1
		local knownIdField = safeField(entry, "m_knownSpellId")
		local idStr = knownIdField and safeMethod(knownIdField, "get")
		if upperRes(idStr) == target then
			return true, count
		end
		idx = idx + 1
	end
	return false, count
end

local function readIntMod(intVal)
	local clamped = math.max(0, math.min(25, math.floor(tonumber(intVal) or 0)))
	local row = tostring(clamped)
	local maxSpellLevel, maxSpellsPerLevel, learnPct = nil, nil, nil
	if type(_G.EEex_Resource_Load2DA) == "function" then
		local ok, arr = pcall(_G.EEex_Resource_Load2DA, "INTMOD")
		if ok and arr then
			local ok1, v1 = pcall(function() return arr:getAtLabels("MAX_SPELL_LEVEL", row) end)
			local ok2, v2 = pcall(function() return arr:getAtLabels("MAX_SPELLS_PER_LEVEL", row) end)
			local ok3, v3 = pcall(function() return arr:getAtLabels("LEARN_SPELL", row) end)
			if ok1 then maxSpellLevel = tonumber(v1) end
			if ok2 then maxSpellsPerLevel = tonumber(v2) end
			if ok3 then learnPct = tonumber(v3) end
		end
	end
	-- Vanilla fallback INTMOD values if 2DA lookup unavailable
	if not maxSpellLevel then
		if clamped < 9 then maxSpellLevel = 0
		elseif clamped == 9 then maxSpellLevel = 4
		elseif clamped <= 11 then maxSpellLevel = 5
		elseif clamped <= 13 then maxSpellLevel = 6
		elseif clamped <= 15 then maxSpellLevel = 7
		elseif clamped <= 17 then maxSpellLevel = 8
		else maxSpellLevel = 9 end
	end
	if not maxSpellsPerLevel then
		if clamped < 9 then maxSpellsPerLevel = 0
		elseif clamped == 9 then maxSpellsPerLevel = 6
		elseif clamped <= 12 then maxSpellsPerLevel = 7
		elseif clamped <= 14 then maxSpellsPerLevel = 9
		elseif clamped <= 16 then maxSpellsPerLevel = 11
		elseif clamped == 17 then maxSpellsPerLevel = 14
		elseif clamped == 18 then maxSpellsPerLevel = 18
		else maxSpellsPerLevel = 99 end
	end
	if not learnPct then
		learnPct = (clamped < 9) and 0 or 50
	end
	return learnPct, maxSpellLevel, maxSpellsPerLevel
end

local function getSpriteSpecialistMask(sprite)
	local base = safeField(sprite, "m_baseStats")
	if not base then return 0 end
	local lo = safeField(base, "m_mageSpecialization") or 0
	local hi = safeField(base, "m_mageSpecUpperWord") or 0
	local mask = bor(lo, hi * 65536)
	-- Specialist school bits live in 0x0040..0x2000 (generalist = 0x4000, wild = 0x8000)
	return band(mask, 0x3FC0)
end

function M.EvaluateScrollForSprite(sprite, scrollInfo)
	if not sprite or not scrollInfo then
		return { canCaster = false, status = "not_mage" }
	end
	if not M.CanSpriteLearnArcaneScrolls(sprite) then
		return { canCaster = false, status = "not_mage" }
	end

	-- 1. Specialist opposed school check (also compatible if Component 470 allows/doesn't override barred schools)
	local specMask = getSpriteSpecialistMask(sprite)
	if specMask ~= 0 and band(scrollInfo.spellNotUsableBy or 0, specMask) ~= 0 then
		return {
			canCaster     = true,
			status        = "barred",
			refusalStrref = M.GetEngineStrref("STRREF_GUI_MIXED_LEARNSPELLFAILED_INVALIDSCHOOL", 72874),
		}
	end

	-- 2. Already known check (counts known spells at this level too)
	local known, countAtLevel = M.HasKnownMageSpell(sprite, scrollInfo.spellLevel, scrollInfo.spellResRef)
	if known then
		return {
			canCaster     = true,
			status        = "known",
			refusalStrref = M.GetEngineStrref("STRREF_GUI_MIXED_LEARNSPELLFAILED_ALREADYKNOWN", 72873),
		}
	end

	-- 3. INTMOD limits
	local derived = safeField(sprite, "m_derivedStats")
	local intVal = derived and safeField(derived, "m_nINT") or 0
	local learnPct, maxSpellLevel, maxSpellsPerLevel = readIntMod(intVal)

	if maxSpellLevel <= 0 or learnPct <= 0 then
		return {
			canCaster     = true,
			status        = "low_int",
			refusalStrref = M.GetEngineStrref("STRREF_GUI_MIXED_LEARNSPELLFAILED_LOWINT", 32097),
		}
	end
	if scrollInfo.spellLevel > maxSpellLevel then
		return {
			canCaster     = true,
			status        = "max_level",
			refusalStrref = M.GetEngineStrref("STRREF_GUI_MAX_SPELL_LEVEL", 103150),
		}
	end
	if maxSpellsPerLevel < 99 and countAtLevel >= maxSpellsPerLevel then
		return {
			canCaster     = true,
			status        = "max_spells",
			refusalStrref = M.GetEngineStrref("STRREF_GUI_MAX_SPELLS_PER_LEVEL", 103151),
		}
	end

	return {
		canCaster = true,
		status    = "learnable",
		learnPct  = learnPct,
	}
end

--------------------------------------------------------------------------------
-- CStore Traversal & Authoritative Item Identification / Consumption
--------------------------------------------------------------------------------

local function getServerStoreMatch(es, pStore)
	local game = getObjectGame()
	if not game then return nil end
	local serverArr = safeField(game, "m_aServerStore")
	if not serverArr then return nil end

	local targetRes = upperRes(safeMethod(safeField(es, "m_cResStore"), "get"))
	if targetRes == "" then targetRes = getStoreResRef(pStore) end
	if targetRes == "" then return nil end

	local pStorePtr = safePtr(pStore)
	for i = 0, 11 do
		local srv = nil
		if type(serverArr.get) == "function" then
			srv = safeMethod(serverArr, "get", i)
		elseif type(serverArr.getReference) == "function" then
			srv = safeMethod(serverArr, "getReference", i)
		elseif type(serverArr) == "table" then
			srv = serverArr[i] or serverArr[i + 1]
		end
		if srv ~= nil then
			local srvPtr = safePtr(srv)
			if (pStorePtr == 0 or srvPtr == 0 or srvPtr ~= pStorePtr) and srv ~= pStore then
				if getStoreResRef(srv) == targetRes then
					return srv
				end
			end
		end
	end
	return nil
end

local function iterateStoreFileItems(cStore, fn)
	local inv = cStore and safeField(cStore, "m_lInventory")
	if not inv then return end
	if type(_G.EEex_Utility_IterateCPtrList) == "function" then
		local idx0 = 0
		_G.EEex_Utility_IterateCPtrList(inv, function(fileItem)
			local stop = fn(idx0, fileItem)
			idx0 = idx0 + 1
			if stop then return true end
		end)
		return
	end
	-- Fallback node walk for mock tests without EEex_Utility_IterateCPtrList
	if type(inv) == "table" and inv._nodes then
		for i, fileItem in ipairs(inv._nodes) do
			if fn(i - 1, fileItem) then break end
		end
	else
		local node = safeField(inv, "m_pNodeHead")
		local idx0 = 0
		while node ~= nil do
			local fileItem = safeField(node, "data")
			if fileItem and fn(idx0, fileItem) then break end
			idx0 = idx0 + 1
			node = safeField(node, "pNext")
		end
	end
end

local function buildScreenSlotMap(es)
	local map = {}
	local lStoreItems = es and safeField(es, "m_lStoreItems")
	if not lStoreItems then return map end
	local collect = function(si)
		local rawSlot = safeField(si, "m_nSlot")
		local cItem = safeField(si, "m_pItem")
		if rawSlot ~= nil and cItem ~= nil then
			local pRes = safeField(cItem, "pRes")
			local rr = pRes and safeField(pRes, "resref")
			local res = upperRes(rr and safeMethod(rr, "get"))
			local flags = safeField(cItem, "m_flags") or 0
			if res ~= "" then
				map[rawSlot] = { resRef = res, identified = (band(flags, 1) ~= 0) }
			end
		end
	end
	if type(_G.EEex_Utility_IterateCPtrList) == "function" then
		_G.EEex_Utility_IterateCPtrList(lStoreItems, collect)
	elseif type(lStoreItems) == "table" and lStoreItems._nodes then
		for _, si in ipairs(lStoreItems._nodes) do collect(si) end
	end
	return map
end

local function getFileItemResRef(fileItem, idx0, slotMap)
	local spellField = safeField(fileItem, "m_spell")
	local res = spellField and upperRes(safeMethod(spellField, "get")) or ""
	if res ~= "" then return res end
	local ptr = safePtr(fileItem)
	if ptr ~= 0 then
		local raw = upperRes(readLString(ptr, 8))
		if raw:match("^[A-Z0-9_#%$%-]+$") then
			return raw
		end
	end
	if slotMap and idx0 ~= nil and slotMap[idx0] then
		return slotMap[idx0].resRef or ""
	end
	return ""
end

local function getFileItemAtSlot(cStore, rawSlot)
	local found = nil
	iterateStoreFileItems(cStore, function(idx0, fileItem)
		if idx0 == rawSlot then
			found = fileItem
			return true
		end
	end)
	return found
end

local function identifyInSingleStore(cStore, rawSlot, expectedResRef)
	local fileItem = getFileItemAtSlot(cStore, rawSlot)
	if not fileItem then return false end
	local spellField = safeField(fileItem, "m_spell")
	local res = spellField and upperRes(safeMethod(spellField, "get")) or ""
	if expectedResRef ~= "" and res ~= "" and res ~= expectedResRef then
		return false
	end
	local flags = safeField(fileItem, "m_dynamicFlags") or 0
	fileItem.m_dynamicFlags = bor(flags, 1)
	return true
end

function M.IdentifyContainerItem(rawSlot, expectedResRef)
	if type(rawSlot) ~= "number" or rawSlot < 0 then return false end
	local es = getEngineStore()
	local pStore = es and safeField(es, "m_pStore")
	if not pStore then return false end

	expectedResRef = upperRes(expectedResRef)
	local okMain = identifyInSingleStore(pStore, rawSlot, expectedResRef)
	if not okMain then return false end

	-- Sync matching CScreenStoreItem wrapper flag too
	local lStoreItems = safeField(es, "m_lStoreItems")
	if lStoreItems then
		local syncFn = function(screenItem)
			if safeField(screenItem, "m_nSlot") == rawSlot then
				local cItem = safeField(screenItem, "m_pItem")
				if cItem then
					cItem.m_flags = bor(safeField(cItem, "m_flags") or 0, 1)
				end
			end
		end
		if type(_G.EEex_Utility_IterateCPtrList) == "function" then
			_G.EEex_Utility_IterateCPtrList(lStoreItems, syncFn)
		elseif type(lStoreItems) == "table" and lStoreItems._nodes then
			for _, si in ipairs(lStoreItems._nodes) do syncFn(si) end
		end
	end

	local srv = getServerStoreMatch(es, pStore)
	if srv then
		identifyInSingleStore(srv, rawSlot, expectedResRef)
	end
	return true
end

local function consumeOneFromSingleStore(cStore, rawSlot, expectedResRef, itemHdr)
	local fileItem = getFileItemAtSlot(cStore, rawSlot)
	if not fileItem then return false, false end
	local spellField = safeField(fileItem, "m_spell")
	local res = spellField and upperRes(safeMethod(spellField, "get")) or ""
	if expectedResRef ~= "" and res ~= "" and res ~= expectedResRef then
		return false, false
	end

	local inStock = safeField(fileItem, "m_nInStock") or 0
	if inStock <= 0 then return false, false end

	local usageField = safeField(fileItem, "m_usageCount")
	local usage0 = (usageField ~= nil) and (safeMethod(usageField, "get", 0) or 0) or 0
	local maxStack = (itemHdr and itemHdr.maxStackable) or 1

	local needCompress = false
	if maxStack > 1 then
		if inStock == 1 and usage0 > 1 then
			fileItem.m_usageCount:set(0, usage0 - 1)
		elseif inStock > 1 then
			fileItem.m_nInStock = inStock - 1
		else
			fileItem.m_nInStock = 0
			needCompress = true
		end
	else
		if usage0 > 1 then
			fileItem.m_usageCount:set(0, usage0 - 1)
		elseif inStock > 1 then
			fileItem.m_nInStock = inStock - 1
		else
			fileItem.m_nInStock = 0
			needCompress = true
		end
	end

	if needCompress then
		compressStore(cStore)
	end
	return true, needCompress
end

local function tryDestroyOneFromSpriteInventory(sprite, resRef)
	if not sprite or resRef == "" then return false end
	local equip = safeField(sprite, "m_equipment")
	local items = equip and safeField(equip, "m_items")
	if not items or type(items.get) ~= "function" then return false end

	local target = upperRes(resRef)
	for slot = 15, 34 do
		local cItem = safeMethod(items, "get", slot)
		if cItem ~= nil then
			local pRes = safeField(cItem, "pRes")
			local rr = pRes and safeField(pRes, "resref")
			local itemRes = upperRes(rr and safeMethod(rr, "get"))
			if itemRes == target then
				local cnt = safeField(cItem, "m_useCount1") or 1
				if cnt > 1 then
					cItem.m_useCount1 = cnt - 1
					return true
				end
				if type(_G.EEex_Action_ExecuteResponseStringOnAIBaseInstantly) == "function" then
					pcall(_G.EEex_Action_ExecuteResponseStringOnAIBaseInstantly, 'DestroyItem("' .. target .. '")', sprite)
					return true
				end
				if type(items.set) == "function" then
					safeMethod(items, "set", slot, nil)
					return true
				end
			end
		end
	end
	return false
end

local function isMpClient()
	local e = _G.e
	if not e then return false end
	return (safeMethod(e, "IsMultiplayer") == true) and (safeMethod(e, "IsHosting") ~= true)
end

local function findVisibleStoreRowIndex0ByRawSlot(rawSlot)
	local store = _G.store
	local rows = store and store.storeItems
	if type(rows) ~= "table" then return nil end
	for i, row in ipairs(rows) do
		if row.item and row.item._czBagRawSlot == rawSlot then
			return i - 1
		end
	end
	return nil
end

function M.ConsumeContainerItem(rawSlot, expectedResRef, itemHdr)
	if type(rawSlot) ~= "number" or rawSlot < 0 then return false, false end
	local es = getEngineStore()
	local pStore = es and safeField(es, "m_pStore")
	if not pStore then return false, false end
	expectedResRef = upperRes(expectedResRef)

	-- Multiplayer Client path: if a free backpack slot exists, pull 1 unit via store UI packet then destroy
	if isMpClient() then
		local sprite = getSelectedSprite()
		local ss = _G.storeScreen
		local uiIdx0 = findVisibleStoreRowIndex0ByRawSlot(rawSlot)
		if sprite and ss and uiIdx0 ~= nil then
			local equip = safeField(sprite, "m_equipment")
			local items = equip and safeField(equip, "m_items")
			local hasFreeSlot = false
			if items and type(items.get) == "function" then
				for slot = 15, 34 do
					if safeMethod(items, "get", slot) == nil then
						hasFreeSlot = true
						break
					end
				end
			end
			if hasFreeSlot then
				local store = _G.store
				local savedHi = {}
				if store and type(store.storeItems) == "table" then
					for i, row in ipairs(store.storeItems) do
						savedHi[i] = row.highlight or 0
						if savedHi[i] ~= 0 then
							safeMethod(ss, "SelectStoreItem", i - 1, false)
						end
					end
				end
				safeMethod(ss, "SelectStoreItem", uiIdx0, true)
				safeMethod(ss, "SetStoreItemCount", uiIdx0, 1)
				safeMethod(ss, "OnBuyItemButtonClick")
				tryDestroyOneFromSpriteInventory(sprite, expectedResRef)
				return true, false
			end
		end
	end

	-- Authoritative SP / MP Host mutation (and MP client full-pack fallback)
	local okMain, removed = consumeOneFromSingleStore(pStore, rawSlot, expectedResRef, itemHdr)
	if not okMain then return false, false end

	local srv = getServerStoreMatch(es, pStore)
	if srv then
		consumeOneFromSingleStore(srv, rawSlot, expectedResRef, itemHdr)
	end
	return true, removed
end

--------------------------------------------------------------------------------
-- Effect Application (SP / MP Host + MP Client CMessageAddEffect)
--------------------------------------------------------------------------------

local function applySingleEffectToSprite(sprite, ef, sourceRes)
	if not sprite or not ef then return false end
	local spriteId = safeField(sprite, "m_id") or -1
	local pos = safeField(sprite, "m_pos")
	local sx = pos and safeField(pos, "x") or -1
	local sy = pos and safeField(pos, "y") or -1

	if isMpClient() and _G.CGameEffect and type(_G.CGameEffect.DecodeEffect) == "function"
		and _G.CMessageAddEffect and type(_G.EEex_RunWithStackManager) == "function" then
		local effect = nil
		_G.EEex_RunWithStackManager({
			{ ["name"] = "itemEffect", ["struct"] = "Item_effect_st" },
			{ ["name"] = "source",     ["struct"] = "CPoint" },
			{ ["name"] = "target",     ["struct"] = "CPoint" },
		}, function(manager)
			local ie = manager:getUD("itemEffect")
			ie.effectID = ef.effectID or 0
			ie.targetType = ef.targetType or 1
			ie.spellLevel = ef.spellLevel or 0
			ie.effectAmount = ef.effectAmount or 0
			ie.dwFlags = ef.dwFlags or 0
			ie.durationType = ef.durationType or 0
			ie.duration = ef.duration or 0
			ie.probabilityUpper = ef.probabilityUpper or 100
			ie.probabilityLower = ef.probabilityLower or 0
			if ie.res and type(ie.res.set) == "function" then
				ie.res:set(ef.res or "")
			end
			ie.numDice = ef.numDice or 0
			ie.diceSize = ef.diceSize or 0
			ie.savingThrow = ef.savingThrow or 0
			ie.saveMod = ef.saveMod or 0
			ie.special = ef.special or 0
			local sp = manager:getUD("source"); sp.x = sx; sp.y = sy
			local tp = manager:getUD("target"); tp.x = sx; tp.y = sy
			effect = _G.CGameEffect.DecodeEffect(ie, sp, spriteId, tp, spriteId)
		end)
		if effect then
			local chitin = getBaldurChitin()
			local mh = chitin and safeField(chitin, "m_cMessageHandler")
			if mh and type(mh.AddMessage) == "function" then
				local msg = _G.EEex_NewUD("CMessageAddEffect")
				msg:Construct(effect, true, 1, spriteId, spriteId)
				mh:AddMessage(msg, false)
				return true
			end
		end
	end

	if type(_G.EEex_GameObject_ApplyEffect) == "function" then
		local args = {
			effectID         = ef.effectID or 0,
			targetType       = 1,
			spellLevel       = ef.spellLevel or 0,
			effectAmount     = ef.effectAmount or 0,
			dwFlags          = ef.dwFlags or 0,
			durationType     = ef.durationType or 0,
			duration         = ef.duration or 0,
			probabilityUpper = ef.probabilityUpper ~= nil and ef.probabilityUpper or 100,
			probabilityLower = ef.probabilityLower or 0,
			res              = ef.res or "",
			numDice          = ef.numDice or 0,
			diceSize         = ef.diceSize or 0,
			savingThrow      = ef.savingThrow or 0,
			saveMod          = ef.saveMod or 0,
			special          = ef.special or 0,
			m_sourceType     = 2,
			m_sourceRes      = sourceRes or "",
			sourceID         = spriteId,
			sourceTarget     = spriteId,
			sourceX          = sx,
			sourceY          = sy,
			targetX          = sx,
			targetY          = sy,
			noSave           = 1,
			immediateResolve = 1,
		}
		_G.EEex_GameObject_ApplyEffect(sprite, args)
		return true
	end
	return false
end

--------------------------------------------------------------------------------
-- Feature 3: Live Scroll Status Tagging & Tint Updates in STORE_BUYSELL
--------------------------------------------------------------------------------

local KNOWN_SCROLL_SUFFIXES = {
	" • Lernbar",
	" • Learnable",
	" • Bekannt",
	" • Known",
	" • Gesperrt",
	" • Barred",
	" • INT/Max",
}

local function stripScrollSuffix(label)
	if type(label) ~= "string" then return "" end
	for _, suf in ipairs(KNOWN_SCROLL_SUFFIXES) do
		local n = #suf
		if #label >= n and label:sub(-n) == suf then
			return label:sub(1, #label - n)
		end
	end
	return label
end

local function applyRowDecoration(row, rawSlot, resRef, identified, sprite, canCastArcane)
	local item = row.item
	if not item then return end

	item._czBagRawSlot = rawSlot
	item._czBagResRef = resRef

	if item._czBagOrigUnusable == nil then
		item._czBagOrigUnusable = (item.tint == "STORTINT")
	end
	if item._czBagBaseTint == nil then
		item._czBagBaseTint = item.tint or ""
	end
	if row._czBagBaseLabel == nil then
		row._czBagBaseLabel = stripScrollSuffix(row.label or "")
	else
		row.label = row._czBagBaseLabel
	end

	local scrollInfo = (identified ~= 0) and M.InspectArcaneScroll(resRef) or nil
	if scrollInfo and canCastArcane then
		local eval = M.EvaluateScrollForSprite(sprite, scrollInfo)
		if eval.status == "learnable" then
			item.tint = "STORTIN3"
			row.label = row._czBagBaseLabel .. L(" • Lernbar", " • Learnable")
		elseif eval.status == "known" then
			item.tint = ""
			row.label = row._czBagBaseLabel .. L(" • Bekannt", " • Known")
		elseif eval.status == "barred" then
			item.tint = "STORTINT"
			row.label = row._czBagBaseLabel .. L(" • Gesperrt", " • Barred")
		else
			item.tint = ""
			row.label = row._czBagBaseLabel .. " • INT/Max"
		end
	else
		-- Restore baseline tint & strip suffix if user switched to a Fighter or non-arcane character
		item.tint = item._czBagBaseTint
		row.label = row._czBagBaseLabel
	end
end

function M.ProcessContainerPanel()
	local store = _G.store
	local rows = store and store.storeItems
	if type(rows) ~= "table" then return end

	local czRaw = (_G.CZSRC and _G.CZSRC._state and type(_G.CZSRC._state.rawStoreItems) == "table")
		and _G.CZSRC._state.rawStoreItems or nil

	-- Clear stale decorations first so switching away to a merchant never leaves tags behind
	for _, r in ipairs(rows) do
		if r.label then
			r._czBagBaseLabel = stripScrollSuffix(r.label)
			r.label = r._czBagBaseLabel
		end
		if r.item then
			r.item._czBagRawSlot = nil
			r.item._czBagResRef = nil
		end
	end
	if czRaw and czRaw ~= rows then
		for _, r in ipairs(czRaw) do
			if r.label then
				r._czBagBaseLabel = stripScrollSuffix(r.label)
				r.label = r._czBagBaseLabel
			end
			if r.item then
				r.item._czBagRawSlot = nil
				r.item._czBagResRef = nil
			end
		end
	end

	if not M.IsOwnInventoryContainer() then
		return
	end

	local es = getEngineStore()
	local lStoreItems = es and safeField(es, "m_lStoreItems")
	if not lStoreItems then return end

	local entries = {}
	local collectEntry = function(si)
		local cItem = safeField(si, "m_pItem")
		local pRes = cItem and safeField(cItem, "pRes")
		local rr = pRes and safeField(pRes, "resref")
		local resRef = upperRes(rr and safeMethod(rr, "get"))
		local flags = cItem and safeField(cItem, "m_flags") or 0
		entries[#entries + 1] = {
			rawSlot    = safeField(si, "m_nSlot"),
			resRef     = resRef,
			identified = band(flags, 1) ~= 0 and 1 or 0,
		}
	end
	if type(_G.EEex_Utility_IterateCPtrList) == "function" then
		_G.EEex_Utility_IterateCPtrList(lStoreItems, collectEntry)
	elseif type(lStoreItems) == "table" and lStoreItems._nodes then
		for _, si in ipairs(lStoreItems._nodes) do collectEntry(si) end
	end

	local sprite = getSelectedSprite()
	M._state.lastSelectedSpriteId = sprite and safeField(sprite, "m_id") or nil
	local canCastArcane = M.CanSpriteLearnArcaneScrolls(sprite)

	-- Tag rawStoreItems (1:1 with es.m_lStoreItems) when CZSRC is active
	if czRaw and #czRaw == #entries then
		for i, r in ipairs(czRaw) do
			local ent = entries[i]
			local idFlag = ((r.item and r.item.identified) or ent.identified or 0)
			applyRowDecoration(r, ent.rawSlot, ent.resRef, idFlag, sprite, canCastArcane)
		end
	end

	-- Tag visible store.storeItems
	if #rows == #entries then
		for i, r in ipairs(rows) do
			local ent = entries[i]
			local idFlag = ((r.item and r.item.identified) or ent.identified or 0)
			applyRowDecoration(r, ent.rawSlot, ent.resRef, idFlag, sprite, canCastArcane)
		end
	else
		-- Filtered view (e.g. CZSRC active copying rows from rawStoreItems): match cleanly
		local used = {}
		for _, r in ipairs(rows) do
			local rRes = upperRes((r.item and r.item.res) or "")
			if r.item and r.item._czBagRawSlot ~= nil then
				-- Shared table reference from czRaw already decorated
				local ent = nil
				for _, e in ipairs(entries) do
					if e.rawSlot == r.item._czBagRawSlot then ent = e; break end
				end
				if ent then
					used[ent.rawSlot] = true
				end
			else
				for i, ent in ipairs(entries) do
					if not used[i] and (rRes == "" or ent.resRef == rRes) then
						used[i] = true
						local idFlag = ((r.item and r.item.identified) or ent.identified or 0)
						applyRowDecoration(r, ent.rawSlot, ent.resRef, idFlag, sprite, canCastArcane)
						break
					end
				end
			end
		end
	end
end

function M.RefreshContainerItems()
	local ss = _G.storeScreen
	if ss and type(ss.UpdateBuySellPanel) == "function" then
		pcall(function() ss:UpdateBuySellPanel() end)
	end
end

local function checkLivePortraitSwitch()
	if not M.IsOwnInventoryContainer() then return end
	local curId = (type(_G.EEex_Sprite_GetSelectedID) == "function") and safeCall(_G.EEex_Sprite_GetSelectedID) or nil
	if curId == nil then
		local sp = getSelectedSprite()
		curId = sp and safeField(sp, "m_id") or nil
	end
	if curId ~= nil and curId ~= M._state.lastSelectedSpriteId then
		M._state.lastSelectedSpriteId = curId
		M.RefreshContainerItems()
	end
end

local function findVisibleItemByRawSlot(rawSlot)
	local store = _G.store
	local rows = store and store.storeItems
	if type(rows) ~= "table" then return nil end
	for _, row in ipairs(rows) do
		if row.item and row.item._czBagRawSlot == rawSlot then
			return row.item
		end
	end
	return nil
end

--------------------------------------------------------------------------------
-- Feature 4: Direct Identify (Passive Lore + ITEM_IDENTIFY)
--------------------------------------------------------------------------------

local function isBackpackSlot(slot)
	return slot >= 15 and slot <= 34
end

local function findSpriteIdentifySpell(sprite)
	if not sprite or type(sprite.GetMemorizedSpellMage) ~= "function" then
		return nil
	end
	for lvl0 = 0, 8 do
		local idx = 0
		while true do
			local mem = safeMethod(sprite, "GetMemorizedSpellMage", lvl0, idx)
			if mem == nil then break end
			local sidField = safeField(mem, "m_spellId")
			local sid = upperRes(sidField and safeMethod(sidField, "get"))
			local flags = safeField(mem, "m_flags") or 0
			if sid == "SPWI110" and band(flags, 1) ~= 0 then
				return mem
			end
			idx = idx + 1
		end
	end
	if type(sprite.GetMemorizedSpellInnate) == "function" then
		local idx = 0
		while true do
			local mem = safeMethod(sprite, "GetMemorizedSpellInnate", 0, idx)
			if mem == nil then break end
			local sidField = safeField(mem, "m_spellId")
			local sid = upperRes(sidField and safeMethod(sidField, "get"))
			local flags = safeField(mem, "m_flags") or 0
			if sid == "SPWI110" and band(flags, 1) ~= 0 then
				return mem
			end
			idx = idx + 1
		end
	end
	return nil
end

local function findIdentifyScrollSource(excludeRawSlot)
	-- 1. Selected character backpack (15..34)
	local sprite = getSelectedSprite()
	if sprite then
		local equip = safeField(sprite, "m_equipment")
		local items = equip and safeField(equip, "m_items")
		if items ~= nil then
			local scrlInfo = getItemData("SCRL75")
			local loreReq = scrlInfo and scrlInfo.loreValue or 0
			for slot = 15, 34 do
				local cItem = safeMethod(items, "get", slot)
				if cItem ~= nil then
					local pRes = safeField(cItem, "pRes")
					local rr = pRes and safeField(pRes, "resref")
					if upperRes(rr and safeMethod(rr, "get")) == "SCRL75" then
						local flags = safeField(cItem, "m_flags") or 0
						if band(flags, 1) ~= 0 or loreReq == 0 then
							return { kind = "inventory", sprite = sprite, slot = slot, cItem = cItem }
						end
					end
				end
			end
		end
	end

	-- 2. Open container inventory itself
	local es = getEngineStore()
	local pStore = es and safeField(es, "m_pStore")
	if pStore then
		local scrlInfo = getItemData("SCRL75")
		local loreReq = scrlInfo and scrlInfo.loreValue or 0
		local slotMap = buildScreenSlotMap(es)
		local foundSlot = nil
		iterateStoreFileItems(pStore, function(idx0, fileItem)
			if idx0 ~= excludeRawSlot then
				local inStock = safeField(fileItem, "m_nInStock") or 0
				if inStock > 0 then
					local rr = getFileItemResRef(fileItem, idx0, slotMap)
					if rr == "SCRL75" then
						local flags = safeField(fileItem, "m_dynamicFlags") or 0
						local slotInfo = slotMap[idx0]
						if band(flags, 1) ~= 0 or (slotInfo and slotInfo.identified) or loreReq == 0 then
							foundSlot = idx0
							return true
						end
					end
				end
			end
		end)
		if foundSlot ~= nil then
			return { kind = "container", rawSlot = foundSlot, hdr = scrlInfo }
		end
	end
	return nil
end

local function isActiveContainerDescContext()
	local ctx = M._state.activeCtx
	if not ctx then return false end
	if not _G.itemDesc or _G.itemDesc.mode ~= 1 then return false end
	if not M.IsOwnInventoryContainer() then return false end
	return true
end

local function syncIdentifiedItemDescription(rawSlot)
	M.RefreshContainerItems()
	local refreshed = findVisibleItemByRawSlot(rawSlot)
	if refreshed then
		if M._state.activeCtx then M._state.activeCtx.item = refreshed end
		if _G.itemDesc then _G.itemDesc.item = refreshed end
		local cid = _G.id
		local chars = _G.characters
		if cid and chars and chars[cid] and chars[cid].equipment and chars[cid].equipment[SYNTHETIC_IDENTIFY_SLOT] then
			chars[cid].equipment[SYNTHETIC_IDENTIFY_SLOT].item = refreshed
		end
	end
end

function M.CleanupSyntheticIdentifySlot()
	local ictx = M._state.identifyCtx
	if not ictx then return end
	if _G.selectedSlot == SYNTHETIC_IDENTIFY_SLOT then
		_G.selectedSlot = ictx.prevSelectedSlot
	end
	local chars = _G.characters
	local cid = ictx.charId or _G.id
	if cid and chars and chars[cid] and chars[cid].equipment then
		chars[cid].equipment[SYNTHETIC_IDENTIFY_SLOT] = nil
	end
	M._state.identifyCtx = nil
end

--------------------------------------------------------------------------------
-- Feature 2 & 5: Item Description Buttons (Write Magic, Identify, Potions, Tomes)
--------------------------------------------------------------------------------

local function executeWriteMagic(ctx, item)
	local scrollInfo = M.InspectArcaneScroll(ctx.resRef)
	if not scrollInfo then return end

	local sprite = getSelectedSprite()
	if not sprite or not M.CanSpriteLearnArcaneScrolls(sprite) then
		return
	end

	local eval = M.EvaluateScrollForSprite(sprite, scrollInfo)
	if eval.status ~= "learnable" then
		-- Vanilla rule: already-known, barred, low INT, max spells/level NEVER consume scroll
		showInfoPopup(eval.refusalStrref)
		return
	end

	local okConsume, removed = M.ConsumeContainerItem(ctx.rawSlot, ctx.resRef, scrollInfo.item)
	if not okConsume then return end

	if removed then
		M._state.activeCtx = nil
	end

	for _, ef in ipairs(scrollInfo.learnEffects) do
		applySingleEffectToSprite(sprite, ef, ctx.resRef)
	end

	if type(_G.Infinity_PopMenu) == "function" and type(_G.Infinity_IsMenuOnStack) == "function"
		and _G.Infinity_IsMenuOnStack("ITEM_DESCRIPTION") then
		_G.Infinity_PopMenu("ITEM_DESCRIPTION")
	elseif type(_G.Infinity_PopMenu) == "function" then
		_G.Infinity_PopMenu()
	end

	M.RefreshContainerItems()

	local learned = M.HasKnownMageSpell(sprite, scrollInfo.spellLevel, scrollInfo.spellResRef)
	if learned then
		playSound("GAM_44")
		showInfoPopup(M.GetEngineStrref("STRREF_GUI_MIXED_LEARNSPELLSUCCEEDED", 10830))
	else
		playSound("EFF_M10")
		showInfoPopup(M.GetEngineStrref("STRREF_GUI_MIXED_LEARNSPELLFAILED", 10831))
	end
end

local function executeConsumeUsable(ctx, cls)
	if not M.IsOwnInventoryContainer() or not M.IsOutOfCombatAndCutscene() then
		return
	end
	local sprite = getSelectedSprite()
	if not sprite then return end
	if ctx.item and ctx.item._czBagOrigUnusable == true then
		return
	end

	if type(_G.Infinity_PopMenu) == "function" then
		_G.Infinity_PopMenu()
	end

	local okConsume = M.ConsumeContainerItem(ctx.rawSlot, ctx.resRef, cls.item)
	if not okConsume then return end

	M._state.activeCtx = nil
	for _, ef in ipairs(cls.effects or {}) do
		applySingleEffectToSprite(sprite, ef, ctx.resRef)
	end

	playSound(cls.sound)
	M.RefreshContainerItems()
end

--------------------------------------------------------------------------------
-- Feature 6: "Alle einlagern" / "Store All" (with Capacity & CZSRC Compatibility)
--------------------------------------------------------------------------------

function M.GetStoreAllButtonText()
	checkLivePortraitSwitch()
	return L("ALLE EINLAGERN", "STORE ALL")
end

function M.IsStoreAllVisible()
	return M.IsOwnInventoryContainer()
end

local function canContainerAcceptAnyMore()
	local es = getEngineStore()
	local pStore = es and safeField(es, "m_pStore")
	if not pStore then return true end
	local header = safeField(pStore, "m_header")
	local maxItems = header and safeField(header, "m_nMaxItems") or 0
	if maxItems <= 0 or maxItems >= 0xFFFF then return true end

	local usedSlots = 0
	iterateStoreFileItems(pStore, function(_, fileItem)
		if (safeField(fileItem, "m_nInStock") or 0) > 0 then
			usedSlots = usedSlots + 1
		end
	end)
	if usedSlots < maxItems then return true end

	-- Container at slot limit might still merge stackables; check groupItems match
	local slotMap = buildScreenSlotMap(es)
	local stackLookup = {}
	iterateStoreFileItems(pStore, function(idx0, fileItem)
		if (safeField(fileItem, "m_nInStock") or 0) > 0 then
			local res = getFileItemResRef(fileItem, idx0, slotMap)
			if res ~= "" then stackLookup[res] = true end
		end
	end)
	local groupItems = _G.store and _G.store.groupItems or {}
	for _, row in ipairs(groupItems) do
		if (row.valid or 0) ~= 0 and not (row.item and (row.item.isBag or 0) ~= 0) then
			local rRes = upperRes(row.item and row.item.res or "")
			if rRes ~= "" and stackLookup[rRes] then
				local hdr = getItemData(rRes)
				if hdr and hdr.maxStackable > 1 then
					return true
				end
			end
		end
	end
	return false
end

function M.IsStoreAllClickable()
	if not M.IsOwnInventoryContainer() then return false end
	local store = _G.store
	local groupItems = store and store.groupItems
	if type(groupItems) ~= "table" or #groupItems == 0 then return false end
	local hasValid = false
	for _, row in ipairs(groupItems) do
		if (row.valid or 0) ~= 0 and not (row.item and (row.item.isBag or 0) ~= 0) then
			hasValid = true
			break
		end
	end
	if not hasValid then return false end
	return canContainerAcceptAnyMore()
end

function M.OnStoreAllClick(depth)
	depth = depth or 0
	if depth >= 64 then return end
	if not M.IsOwnInventoryContainer() then return end
	local ss = _G.storeScreen
	local store = _G.store
	if not ss or not store or type(store.groupItems) ~= "table" then return end

	local groupItems = store.groupItems
	-- Deselect any prior group highlights cleanly
	for i, row in ipairs(groupItems) do
		if (row.highlight or 0) ~= 0 then
			safeMethod(ss, "SelectGroupItem", i - 1, false)
		end
	end

	local selectedCount = 0
	for i = 1, #groupItems do
		local row = groupItems[i]
		if row and (row.valid or 0) ~= 0 and not (row.item and (row.item.isBag or 0) ~= 0) then
			local cnt = tonumber(row.numInStock) or tonumber(row.count) or tonumber(row.item and row.item.count) or 1
			if cnt < 1 then cnt = 1 end

			safeMethod(ss, "SelectGroupItem", i - 1, true)
			if cnt > 1 then
				safeMethod(ss, "SetGroupItemCount", i - 1, cnt)
			end

			if safeMethod(ss, "IsSellItemButtonClickable") then
				selectedCount = selectedCount + 1
			else
				-- Adding row i exceeded capacity: unselect row i, flush current valid batch, then recurse cleanly once Indices refresh
				safeMethod(ss, "SelectGroupItem", i - 1, false)
				if selectedCount > 0 and safeMethod(ss, "IsSellItemButtonClickable") then
					local beforeCount = #groupItems
					safeMethod(ss, "OnSellItemButtonClick")
					selectedCount = 0
					if #store.groupItems < beforeCount and M.IsStoreAllClickable() then
						return M.OnStoreAllClick(depth + 1)
					end
					return
				end
			end
		end
	end

	if selectedCount > 0 and safeMethod(ss, "IsSellItemButtonClickable") then
		safeMethod(ss, "OnSellItemButtonClick")
	end
end

--------------------------------------------------------------------------------
-- UI Template Injection (STORE_BUYSELL "Store All" Button)
--------------------------------------------------------------------------------

local function findMenuButtonByCloseBag(storeMenu)
	if not storeMenu then return nil end
	local closeLoc = (type(_G.getUiString) == "function") and safeCall(_G.getUiString, "CLOSE_CONTAINER_BUTTON") or nil
	local item = safeField(storeMenu, "items")
	while item ~= nil do
		if safeField(item, "type") == 2 then
			-- Primary check on real 2.7.3.0 UI: bytecode of action calls storeScreen:OnCloseBagButtonClick()
			if type(_G.EEex_Menu_GetItemFunction) == "function" then
				local refAct = safeField(item, "reference_action")
				if refAct ~= nil then
					local okFn, fn = pcall(_G.EEex_Menu_GetItemFunction, refAct)
					if okFn and type(fn) == "function" then
						local okDump, dump = pcall(string.dump, fn)
						if okDump and type(dump) == "string" and dump:find("OnCloseBagButtonClick", 1, true) then
							return item
						end
					end
				end
			end
			-- Variant / localized text fallback + synthetic mock fallback
			local textField = safeField(item, "text")
			if textField ~= nil then
				if type(_G.EEex_Menu_GetItemVariant) == "function" then
					local okV, vStr = pcall(_G.EEex_Menu_GetItemVariant, textField)
					if okV and type(vStr) == "string" and vStr ~= "" then
						if vStr:find("CLOSE_CONTAINER_BUTTON", 1, true) or (closeLoc and closeLoc ~= "" and vStr == closeLoc) then
							return item
						end
					end
				end
				local textStr = safeMethod(textField, "get")
				if type(textStr) == "string" and textStr:find("CLOSE_CONTAINER_BUTTON", 1, true) then
					return item
				end
			end
		end
		item = safeField(item, "next")
	end
	return nil
end

function M.InjectStoreAllButton()
	if M._state.menuInjected then
		M._state.injectStep = "cached_true"
		return
	end
	M._state.injectStep = "enter"
	if type(_G.EEex_Menu_LoadFile) ~= "function"
		or type(_G.EEex_Menu_Find) ~= "function"
		or type(_G.EEex_Menu_CreateTemplateFromCopy) ~= "function"
		or type(_G.EEex_Menu_InjectTemplateInstance) ~= "function" then
		M._state.injectStep = "missing_api"
		return
	end

	pcall(_G.EEex_Menu_LoadFile, "CZBAG")

	local storeMenu = _G.EEex_Menu_Find("STORE_BUYSELL")
	local protoMenu = _G.EEex_Menu_Find("CZBAG_PROTOTYPES")
	if not storeMenu then
		M._state.injectStep = "no_store_menu"
		return
	end

	-- If already injected into STORE_BUYSELL (e.g. reload/init callback after first injection), preserve status
	do
		local existing = safeField(storeMenu, "items")
		while existing ~= nil do
			local tplName = safeMethod(safeField(existing, "templateName"), "get")
			if tplName == "CZBAG_TPL_StoreAllBtn" then
				M._state.menuInjected = true
				M._state.injectStep = "already_present"
				return
			end
			existing = safeField(existing, "next")
		end
	end

	local closeBtn = findMenuButtonByCloseBag(storeMenu)
	if not closeBtn then
		-- Custom UI overhaul without stock CLOSE_CONTAINER_BUTTON -> skip safely
		M._state.injectStep = "no_close_btn"
		return
	end

	local btnProto = (type(_G.EEex_Menu_GetItem) == "function") and safeCall(_G.EEex_Menu_GetItem, "CZBAG_PROTO_StoreAllBtn") or nil
	if not btnProto and protoMenu then
		local protoItem = safeField(protoMenu, "items")
		while protoItem ~= nil do
			local n = safeField(protoItem, "name")
			local nameStr = n and (type(n) == "string" and n or safeMethod(n, "get"))
			if nameStr == "CZBAG_PROTO_StoreAllBtn" then
				btnProto = protoItem
				break
			end
			protoItem = safeField(protoItem, "next")
		end
	end
	if not btnProto then
		M._state.injectStep = "no_proto"
		return
	end

	-- CreateTemplateFromCopy returns nil/void on real EEex and may error if template already exists from an earlier pass
	local okT, errT = pcall(_G.EEex_Menu_CreateTemplateFromCopy, "STORE_BUYSELL", "CZBAG_TPL_StoreAllBtn", btnProto)
	M._state.injectCopyOk = okT
	if not okT then M._state.injectErr = "copy:" .. tostring(errT) end

	-- Determine non-overlapping placement:
	-- Both BG/EET and IWD:EE STORE_BUYSELL span 864x710 with empty space at (408, 658, 200, 42) next to DONE_BUTTON.
	local ma1, _, _, maH = safeCall(_G.EEex_Menu_GetArea, "STORE_BUYSELL")
	local menuH = (type(ma1) == "table" and ma1.h) or (type(maH) == "number" and maH) or 710
	local x, y, w, h = 408, 658, 200, 42
	if menuH < 700 then
		local ca = safeField(closeBtn, "area")
		if ca then
			x, y, w, h = 86, ca.y, 126, ca.h
		end
	end

	local okI, injectedBtn = pcall(_G.EEex_Menu_InjectTemplateInstance, "STORE_BUYSELL", "CZBAG_TPL_StoreAllBtn", 1, x, y, w, h)
	if okI then
		-- Match game BAM/padding (GUIOSTUM on BG/EET vs GUIBUTNT on IWD:EE)
		if injectedBtn then
			pcall(function()
				local cBam = safeField(closeBtn, "bam")
				local iBam = safeField(injectedBtn, "bam")
				if cBam and iBam and safeField(cBam, "resref") ~= nil then
					iBam.resref = cBam.resref
					if safeField(cBam, "sequence") ~= nil then iBam.sequence = cBam.sequence end
					if safeField(cBam, "scaletoclip") ~= nil then iBam.scaletoclip = cBam.scaletoclip end
				end
				local cPad = safeField(closeBtn, "pad")
				local iPad = safeField(injectedBtn, "pad")
				if cPad and iPad and cPad.x and iPad.x then
					iPad.x, iPad.y, iPad.w, iPad.h = cPad.x, cPad.y, cPad.w, cPad.h
				end
			end)
		end
		M._state.menuInjected = true
		M._state.injectStep = "injected_ok"
	else
		M._state.injectStep = "inject_err"
		M._state.injectErr = tostring(injectedBtn)
	end
end

--------------------------------------------------------------------------------
-- Hook Installation (Idempotent + Interoperates with CZSRC 706)
--------------------------------------------------------------------------------

local function installMenuAndGlobalHooks()
	local st = M._state
	local orig = st.orig

	-- 1. storeScreen:UpdateBuySellPanel (ensure we sit outermost over CZSRC too)
	local ss = _G.storeScreen
	if ss and type(ss.UpdateBuySellPanel) == "function" and ss.UpdateBuySellPanel ~= st.wrappedUpdatePanel then
		local prevUpdate = ss.UpdateBuySellPanel
		st.wrappedUpdatePanel = function(self, ...)
			local r1, r2 = prevUpdate(self, ...)
			M.ProcessContainerPanel()
			return r1, r2
		end
		ss.UpdateBuySellPanel = st.wrappedUpdatePanel
	end

	if st.hooksInstalled then return end
	st.hooksInstalled = true

	-- 2. showItemDescription(item, mode, ...) -> passive Lore & context capture
	if type(_G.showItemDescription) == "function" and not orig.showItemDescription then
		orig.showItemDescription = _G.showItemDescription
		_G.showItemDescription = function(item, mode, ...)
			if mode == 1 and M.IsOwnInventoryContainer() and type(item) == "table" and item._czBagRawSlot ~= nil then
				local rawSlot = item._czBagRawSlot
				local resRef = item._czBagResRef or upperRes(item.res or "")
				M._state.activeCtx = { rawSlot = rawSlot, resRef = resRef, item = item }

				if (item.identified or 0) == 0 and resRef ~= "" then
					local hdr = getItemData(resRef)
					local sprite = getSelectedSprite()
					local derived = sprite and safeField(sprite, "m_derivedStats")
					local charLore = derived and safeField(derived, "m_nLore") or 0
					if hdr and charLore >= (hdr.loreValue or 0) then
						if M.IdentifyContainerItem(rawSlot, resRef) then
							M.RefreshContainerItems()
							local refreshed = findVisibleItemByRawSlot(rawSlot)
							if refreshed then
								item = refreshed
								M._state.activeCtx.item = refreshed
							end
						end
					end
				end
			else
				M._state.activeCtx = nil
			end
			return orig.showItemDescription(item, mode, ...)
		end
	end

	-- 3. itemDescLeftButton* (Identify inside own container)
	if type(_G.itemDescLeftButtonEnabled) == "function" and not orig.itemDescLeftButtonEnabled then
		orig.itemDescLeftButtonEnabled = _G.itemDescLeftButtonEnabled
		_G.itemDescLeftButtonEnabled = function()
			if isActiveContainerDescContext() and _G.itemDesc.item
				and (_G.itemDesc.item.identified or 0) == 0
				and (_G.itemDesc.item.isBag or 0) == 0 then
				return 1
			end
			return orig.itemDescLeftButtonEnabled()
		end
	end

	if type(_G.itemDescLeftButtonText) == "function" and not orig.itemDescLeftButtonText then
		orig.itemDescLeftButtonText = _G.itemDescLeftButtonText
		_G.itemDescLeftButtonText = function()
			if isActiveContainerDescContext() and _G.itemDesc.item
				and (_G.itemDesc.item.identified or 0) == 0
				and (_G.itemDesc.item.isBag or 0) == 0 then
				if type(_G.getUiString) == "function" then
					local s = safeCall(_G.getUiString, "IDENTIFY_BUTTON")
					if type(s) == "string" and s ~= "" then return s end
				end
				return fetchString(M.GetEngineStrref("STRREF_GUI_LOWER_IDENTIFY", 14133), L("IDENTIFIZIEREN", "IDENTIFY"))
			end
			return orig.itemDescLeftButtonText()
		end
	end

	if type(_G.itemDescLeftButtonAction) == "function" and not orig.itemDescLeftButtonAction then
		orig.itemDescLeftButtonAction = _G.itemDescLeftButtonAction
		_G.itemDescLeftButtonAction = function()
			if isActiveContainerDescContext() and _G.itemDesc.item
				and (_G.itemDesc.item.identified or 0) == 0
				and (_G.itemDesc.item.isBag or 0) == 0 then
				local cid = _G.id
				local chars = _G.characters
				if cid and chars and chars[cid] then
					chars[cid].equipment = chars[cid].equipment or {}
					M._state.identifyCtx = {
						charId           = cid,
						prevSelectedSlot = _G.selectedSlot,
					}
					chars[cid].equipment[SYNTHETIC_IDENTIFY_SLOT] = {
						id    = SYNTHETIC_IDENTIFY_ID,
						empty = 0,
						item  = _G.itemDesc.item,
					}
					_G.selectedSlot = SYNTHETIC_IDENTIFY_SLOT
					if type(_G.Infinity_PushMenu) == "function" then
						_G.Infinity_PushMenu("ITEM_IDENTIFY", 0, 0)
					end
					return
				end
			end
			return orig.itemDescLeftButtonAction()
		end
	end

	-- 4. Infinity_*Identify* for synthetic container item ID
	if type(_G.Infinity_GetSpellIdentifyEnabled) == "function" and not orig.Infinity_GetSpellIdentifyEnabled then
		orig.Infinity_GetSpellIdentifyEnabled = _G.Infinity_GetSpellIdentifyEnabled
		_G.Infinity_GetSpellIdentifyEnabled = function(itemId)
			if itemId == SYNTHETIC_IDENTIFY_ID and isActiveContainerDescContext() then
				local sp = getSelectedSprite()
				return findSpriteIdentifySpell(sp) and 1 or 0
			end
			return orig.Infinity_GetSpellIdentifyEnabled(itemId)
		end
	end

	if type(_G.Infinity_OnSpellIdentify) == "function" and not orig.Infinity_OnSpellIdentify then
		orig.Infinity_OnSpellIdentify = _G.Infinity_OnSpellIdentify
		_G.Infinity_OnSpellIdentify = function(itemId)
			if itemId == SYNTHETIC_IDENTIFY_ID and isActiveContainerDescContext() then
				local ctx = M._state.activeCtx
				local sp = getSelectedSprite()
				local mem = findSpriteIdentifySpell(sp)
				if mem and M.IdentifyContainerItem(ctx.rawSlot, ctx.resRef) then
					mem.m_flags = bclear(safeField(mem, "m_flags") or 0, 1)
					playSound("CAS_P04")
					syncIdentifiedItemDescription(ctx.rawSlot)
				end
				return
			end
			return orig.Infinity_OnSpellIdentify(itemId)
		end
	end

	if type(_G.Infinity_GetScrollIdentifyEnabled) == "function" and not orig.Infinity_GetScrollIdentifyEnabled then
		orig.Infinity_GetScrollIdentifyEnabled = _G.Infinity_GetScrollIdentifyEnabled
		_G.Infinity_GetScrollIdentifyEnabled = function(itemId)
			if itemId == SYNTHETIC_IDENTIFY_ID and isActiveContainerDescContext() then
				local ctx = M._state.activeCtx
				return findIdentifyScrollSource(ctx.rawSlot) and 1 or 0
			end
			return orig.Infinity_GetScrollIdentifyEnabled(itemId)
		end
	end

	if type(_G.Infinity_OnScrollIdentify) == "function" and not orig.Infinity_OnScrollIdentify then
		orig.Infinity_OnScrollIdentify = _G.Infinity_OnScrollIdentify
		_G.Infinity_OnScrollIdentify = function(itemId)
			if itemId == SYNTHETIC_IDENTIFY_ID and isActiveContainerDescContext() then
				local ctx = M._state.activeCtx
				local src = findIdentifyScrollSource(ctx.rawSlot)
				if src and M.IdentifyContainerItem(ctx.rawSlot, ctx.resRef) then
					if src.kind == "inventory" then
						tryDestroyOneFromSpriteInventory(src.sprite, "SCRL75")
					elseif src.kind == "container" then
						local _, removed = M.ConsumeContainerItem(src.rawSlot, "SCRL75", src.hdr)
						if removed and src.rawSlot < ctx.rawSlot then
							ctx.rawSlot = ctx.rawSlot - 1
						end
					end
					playSound("CAS_P04")
					syncIdentifiedItemDescription(ctx.rawSlot)
				end
				return
			end
			return orig.Infinity_OnScrollIdentify(itemId)
		end
	end

	-- 5. itemDescRightButton* (Write Magic, Potions, Single-Use Self Stat Tomes)
	if type(_G.itemDescRightButtonEnabled) == "function" and not orig.itemDescRightButtonEnabled then
		orig.itemDescRightButtonEnabled = _G.itemDescRightButtonEnabled
		_G.itemDescRightButtonEnabled = function()
			if isActiveContainerDescContext() then
				local ctx = M._state.activeCtx
				local item = _G.itemDesc.item
				local cls = M.ClassifyContainerUsableItem(ctx.resRef, item and item.identified or 0)
				if not cls then return 0 end
				local sprite = getSelectedSprite()
				if not sprite then return 0 end
				if cls.kind == "scroll" then
					return M.CanSpriteLearnArcaneScrolls(sprite) and 1 or 0
				end
				if item and item._czBagOrigUnusable == true then
					return 0
				end
				if not M.IsOutOfCombatAndCutscene() then
					return 0
				end
				return 1
			end
			return orig.itemDescRightButtonEnabled()
		end
	end

	if type(_G.itemDescRightButtonText) == "function" and not orig.itemDescRightButtonText then
		orig.itemDescRightButtonText = _G.itemDescRightButtonText
		_G.itemDescRightButtonText = function()
			if isActiveContainerDescContext() then
				local ctx = M._state.activeCtx
				local item = _G.itemDesc.item
				local cls = M.ClassifyContainerUsableItem(ctx.resRef, item and item.identified or 0)
				if cls then
					if cls.kind == "scroll" then
						return fetchString(M.GetEngineStrref("STRREF_GUI_LOWER_COPYSPELL", 17104), L("Zauber schreiben", "Write Magic"))
					elseif cls.kind == "potion" then
						return fetchString(M.GetEngineStrref("STRREF_GUI_LOWER_DRINKPOTION", 19392), L("Trank trinken", "Drink Potion"))
					elseif cls.kind == "tome" then
						return L("Benutzen", "Use")
					end
				end
				return ""
			end
			return orig.itemDescRightButtonText()
		end
	end

	if type(_G.itemDescRightButtonAction) == "function" and not orig.itemDescRightButtonAction then
		orig.itemDescRightButtonAction = _G.itemDescRightButtonAction
		_G.itemDescRightButtonAction = function()
			if isActiveContainerDescContext() then
				local ctx = M._state.activeCtx
				local item = _G.itemDesc.item
				local cls = M.ClassifyContainerUsableItem(ctx.resRef, item and item.identified or 0)
				if not cls then return end
				if cls.kind == "scroll" then
					return executeWriteMagic(ctx, item)
				elseif cls.kind == "potion" or cls.kind == "tome" then
					return executeConsumeUsable(ctx, cls)
				end
				return
			end
			return orig.itemDescRightButtonAction()
		end
	end

	-- 6. Wrap reference_onClose on ITEM_DESCRIPTION & ITEM_IDENTIFY
	if type(_G.EEex_Menu_Find) == "function" then
		local descMenu = _G.EEex_Menu_Find("ITEM_DESCRIPTION")
		if descMenu then
			pcall(function()
				local refClose = safeField(descMenu, "reference_onClose")
				if refClose ~= nil and refClose ~= 0 and type(_G.EEex_Menu_SetItemFunction) == "function" then
					local origDescClose = type(_G.EEex_Menu_GetItemFunction) == "function" and safeCall(_G.EEex_Menu_GetItemFunction, refClose) or nil
					_G.EEex_Menu_SetItemFunction(refClose, function(...)
						M._state.activeCtx = nil
						M.CleanupSyntheticIdentifySlot()
						if type(origDescClose) == "function" then
							return origDescClose(...)
						end
					end)
				elseif type(refClose) == "function" then
					descMenu.reference_onClose = function(...)
						M._state.activeCtx = nil
						M.CleanupSyntheticIdentifySlot()
						return refClose(...)
					end
				end
			end)
		end
		local idMenu = _G.EEex_Menu_Find("ITEM_IDENTIFY")
		if idMenu then
			pcall(function()
				local refClose = safeField(idMenu, "reference_onClose")
				if refClose ~= nil and refClose ~= 0 and type(_G.EEex_Menu_SetItemFunction) == "function" then
					local origIdClose = type(_G.EEex_Menu_GetItemFunction) == "function" and safeCall(_G.EEex_Menu_GetItemFunction, refClose) or nil
					_G.EEex_Menu_SetItemFunction(refClose, function(...)
						local res = nil
						if type(origIdClose) == "function" then
							res = origIdClose(...)
						end
						M.CleanupSyntheticIdentifySlot()
						return res
					end)
				elseif type(refClose) == "function" then
					idMenu.reference_onClose = function(...)
						local res = refClose(...)
						M.CleanupSyntheticIdentifySlot()
						return res
					end
				end
			end)
		end
	end
end

function M.Init()
	M._state.initialized = true
	registerEEexOption()

	if type(_G.EEex_Menu_AddAfterMainFileLoadedListener) == "function" then
		_G.EEex_Menu_AddAfterMainFileLoadedListener(function()
			registerEEexOption()
			M._state.menuInjected = false
			M.InjectStoreAllButton()
			installMenuAndGlobalHooks()
		end)
	end

	if type(_G.EEex_Menu_AddAfterMainFileReloadedListener) == "function" then
		_G.EEex_Menu_AddAfterMainFileReloadedListener(function()
			M._state.menuInjected = false
			M.InjectStoreAllButton()
			installMenuAndGlobalHooks()
		end)
	end

	if type(_G.EEex_GameState_AddInitializedListener) == "function" then
		_G.EEex_GameState_AddInitializedListener(function()
			registerEEexOption()
			ensureOptionTranslations()
			installMenuAndGlobalHooks()
			M.InjectStoreAllButton()
		end)
	end

	-- Also attach immediately when UI globals already exist (e.g. direct/late load or headless test)
	if _G.storeScreen or _G.showItemDescription then
		installMenuAndGlobalHooks()
		M.InjectStoreAllButton()
	end
end

M.Init()
return M
