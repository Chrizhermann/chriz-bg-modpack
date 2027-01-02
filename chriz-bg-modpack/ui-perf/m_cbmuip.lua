-- Infinity UI++ EEex HUD & NPC-bar frame throttle and IDS cache (component 705).
-- Compatible with BG:EE, SoD, BG2:EE, EET, IWD:EE (Infinity UI++ v1.17-v1.31+)
-- on EEex v1.2.0 and v1.3.1 (Lua 5.1, Lua 5.2, LuaJIT 2.1).
-- Safe zero-cost no-op when Infinity UI++ is not installed.

local G = _G
if not G.EEex_Active then
	return
end

local existing = rawget(G, "CBMUIP")
if type(existing) == "table" and existing._registered then
	return
end

local CBMUIP = existing or {}
G.CBMUIP = CBMUIP

CBMUIP.INTERVAL_MS = 250
CBMUIP.tlkCache = CBMUIP.tlkCache or {}
CBMUIP.tlkCacheCount = CBMUIP.tlkCacheCount or 0
CBMUIP.idsCache = CBMUIP.idsCache or {}
CBMUIP._wrappedFns = CBMUIP._wrappedFns or setmetatable({}, { __mode = "k" })

local TLK_CACHE_LIMIT = 4096
local TLK_MAX_LEN = 65536

local function initState()
	return {
		lastSearchMs = nil,
		lastMode = nil,
		lastPartySig = nil,
		forceRefresh = false,
		gen = 0,
		lastInspectGen = -1,
		lastInspectId = nil,
		lastInspectRow = nil,
		lastOrderGen = -1,
		lastOrderPartySig = nil,
		lastHotkeyGen = -1,
		lastHotkeyKey = nil,
		lastAreaGen = -1,
		lastAreaKey = nil,
	}
end

CBMUIP.state = CBMUIP.state or initState()

local function nowMs()
	local fn = G.Infinity_GetClockTicks
	if type(fn) == "function" then
		local ok, ms = pcall(fn)
		if ok and type(ms) == "number" then
			return ms
		end
	end
	if type(os) == "table" and type(os.clock) == "function" then
		return math.floor(os.clock() * 1000)
	end
	return nil
end

local function safeNum(val, fallback)
	local n = tonumber(val)
	if n == nil then
		return fallback or 0
	end
	return n
end

local function isMenuOnStack(name)
	local fn = G.Infinity_IsMenuOnStack
	if type(fn) ~= "function" then
		return false
	end
	local ok, onStack = pcall(fn, name)
	return ok and onStack == true
end

local function isFullRadarActive()
	if safeNum(G.rgRadarActive, 0) ~= 0 then
		return true
	end
	return isMenuOnStack("RADAR")
end

local function getNumPartyCharacters()
	if type(G.EEex_Sprite_GetNumCharacters) == "function" then
		local ok, n = pcall(G.EEex_Sprite_GetNumCharacters)
		if ok and type(n) == "number" then
			return n
		end
	end
	if type(G.Infinity_GetNumCharacters) == "function" then
		local ok, n = pcall(G.Infinity_GetNumCharacters)
		if ok and type(n) == "number" then
			return n
		end
	end
	return 0
end

local function partySignature(mode)
	local num = getNumPartyCharacters()
	local parts = { tostring(num) }
	local getID = type(G.EEex_Sprite_GetInPortraitID) == "function" and G.EEex_Sprite_GetInPortraitID or nil
	local getSprite = type(G.EEex_Sprite_GetInPortrait) == "function" and G.EEex_Sprite_GetInPortrait or nil
	for slot = 0, num - 1 do
		local idVal = nil
		if getID then
			local ok, pid = pcall(getID, slot)
			if ok and pid ~= nil then
				idVal = pid
			end
		elseif getSprite then
			local ok, sp = pcall(getSprite, slot)
			if ok and sp ~= nil then
				local okId, sid = pcall(function()
					return sp.m_id
				end)
				if okId and sid ~= nil then
					idVal = sid
				end
			end
		end
		parts[#parts + 1] = tostring(idVal or "")
	end
	if mode == "full" then
		parts[#parts + 1] = tostring(safeNum(G.rgRadarShowCreaturesR, 0))
		parts[#parts + 1] = tostring(safeNum(G.rgRadarShowCreaturesG, 0))
		parts[#parts + 1] = tostring(safeNum(G.rgRadarShowCreaturesB, 0))
		parts[#parts + 1] = tostring(safeNum(G.rgRadarShowExtendRadius, 0))
	end
	return table.concat(parts, ":")
end

local function getScreenDims()
	local fn = G.Infinity_GetScreenSize
	if type(fn) ~= "function" then
		return "0:0"
	end
	local ok, w, h = pcall(fn)
	if ok and w ~= nil and h ~= nil then
		return tostring(w) .. ":" .. tostring(h)
	end
	return "0:0"
end

local function getIDSProxy(origLoadIDS, name)
	local up = type(name) == "string" and string.upper(name) or ""
	if up ~= "RACE" and up ~= "CLASS" then
		return origLoadIDS(name)
	end
	local cached = CBMUIP.idsCache[up]
	if cached then
		return cached
	end
	local real = origLoadIDS(name)
	if not real then
		return nil
	end
	CBMUIP._realIDS = CBMUIP._realIDS or {}
	local record = { obj = real, has = {}, line = {} }
	CBMUIP._realIDS[up] = record
	local proxy = {
		hasID = function(_, id)
			local v = record.has[id]
			if v ~= nil then
				return v
			end
			if record.obj then
				local ok, hv = pcall(function()
					return record.obj:hasID(id)
				end)
				if ok then
					v = hv and true or false
					record.has[id] = v
					return v
				end
			end
			return false
		end,
		getLine = function(_, id)
			local v = record.line[id]
			if v ~= nil then
				return v == false and nil or v
			end
			if record.obj then
				local ok, lv = pcall(function()
					return record.obj:getLine(id)
				end)
				if ok then
					record.line[id] = lv == nil and false or lv
					return lv
				end
			end
			return nil
		end,
		free = function() end,
	}
	CBMUIP.idsCache[up] = proxy
	return proxy
end

local function freeCachedIDS()
	if type(CBMUIP._realIDS) == "table" then
		for _, rec in pairs(CBMUIP._realIDS) do
			if rec and rec.obj and type(rec.obj.free) == "function" then
				pcall(function()
					rec.obj:free()
				end)
			end
		end
	end
	CBMUIP._realIDS = {}
	CBMUIP.idsCache = {}
end

local function withCachedResources(fn, pcOnly)
	local origFetch = G.Infinity_FetchString
	local origLoadIDS = G.EEex_Resource_LoadIDS
	local origInRange = G.EEex_Sprite_GetAllOfTypeStringInRange
	local origSpriteItems = G.Sprite_Items

	if type(origFetch) == "function" then
		G.Infinity_FetchString = function(strref, ...)
			if type(strref) == "number" and strref >= 0 and strref < 2147483647 and select("#", ...) == 0 then
				local cached = CBMUIP.tlkCache[strref]
				if cached ~= nil then
					return cached
				end
				local val = origFetch(strref)
				if type(val) == "string" and #val <= TLK_MAX_LEN and CBMUIP.tlkCacheCount < TLK_CACHE_LIMIT then
					CBMUIP.tlkCache[strref] = val
					CBMUIP.tlkCacheCount = CBMUIP.tlkCacheCount + 1
				end
				return val
			end
			return origFetch(strref, ...)
		end
	end

	if type(origLoadIDS) == "function" then
		G.EEex_Resource_LoadIDS = function(name, ...)
			if select("#", ...) == 0 and type(name) == "string" then
				return getIDSProxy(origLoadIDS, name)
			end
			return origLoadIDS(name, ...)
		end
	end

	if pcOnly then
		if type(origInRange) == "function" then
			G.EEex_Sprite_GetAllOfTypeStringInRange = function(toon)
				if toon ~= nil then
					return { toon }
				end
				return {}
			end
		end
		if type(origSpriteItems) == "function" then
			G.Sprite_Items = function()
				return {}
			end
		end
	end

	local ok, r1, r2, r3 = pcall(fn)

	G.Infinity_FetchString = origFetch
	G.EEex_Resource_LoadIDS = origLoadIDS
	if pcOnly then
		G.EEex_Sprite_GetAllOfTypeStringInRange = origInRange
		G.Sprite_Items = origSpriteItems
	end

	if not ok then
		error(r1, 0)
	end
	return r1, r2, r3
end

function CBMUIP.Invalidate()
	local st = CBMUIP.state
	st.forceRefresh = true
	st.lastSearchMs = nil
	st.lastOrderGen = -1
	st.lastInspectGen = -1
	st.lastHotkeyGen = -1
	st.lastAreaGen = -1
end

function CBMUIP.ResetCaches()
	CBMUIP.state = initState()
	CBMUIP.tlkCache = {}
	CBMUIP.tlkCacheCount = 0
	freeCachedIDS()
end

local function isWithinInterval(now, lastMs, interval)
	if now == nil or lastMs == nil then
		return false
	end
	local delta = now - lastMs
	return delta >= 0 and delta < interval
end

local function installSearchSpritesWrapper()
	local orig = G.my_screen_radar_Search_sprites
	if type(orig) ~= "function" or CBMUIP._wrappedFns[orig] then
		return false
	end
	local function wrapped(...)
		local st = CBMUIP.state
		local mode = isFullRadarActive() and "full" or "pc"
		local sig = partySignature(mode)
		local now = nowMs()
		if not st.forceRefresh
			and st.lastMode == mode
			and st.lastPartySig == sig
			and isWithinInterval(now, st.lastSearchMs, CBMUIP.INTERVAL_MS) then
			return
		end
		local args = { ... }
		local unpackFn = unpack or table.unpack
		local pcOnly = (mode == "pc")
		local function run()
			return orig(unpackFn(args))
		end
		local ok, res = pcall(withCachedResources, run, pcOnly)
		st.forceRefresh = false
		st.lastMode = mode
		st.lastPartySig = sig
		st.lastSearchMs = now or nowMs()
		st.gen = (st.gen or 0) + 1
		if not ok then
			error(res, 0)
		end
		return res
	end
	CBMUIP._wrappedFns[wrapped] = true
	G.my_screen_radar_Search_sprites = wrapped
	return true
end

local function installSearchSpritesPcWrapper()
	local orig = G.rgRadarSearchSpritesPc
	if type(orig) ~= "function" or CBMUIP._wrappedFns[orig] then
		return false
	end
	local function wrapped(...)
		if safeNum(G.rgRadarActive, 0) == 0 then
			if not isFullRadarActive() and type(G.my_screen_radar_Search_sprites) == "function" then
				return G.my_screen_radar_Search_sprites()
			end
			return orig(...)
		end
	end
	CBMUIP._wrappedFns[wrapped] = true
	G.rgRadarSearchSpritesPc = wrapped
	return true
end

local function installInspectWrappers()
	local changed = false
	local origRaw = G.my_screen_radar_Inspect_sprite
	if type(origRaw) == "function" and not CBMUIP._wrappedFns[origRaw] then
		local function wrappedRaw(spriteRow, ...)
			local args = { ... }
			local unpackFn = unpack or table.unpack
			local r1, r2, r3 = withCachedResources(function()
				return origRaw(spriteRow, unpackFn(args))
			end, false)
			local st = CBMUIP.state
			st.lastInspectGen = st.gen
			st.lastInspectId = G.rgRadarSelectedCreId
			st.lastInspectRow = spriteRow
			return r1, r2, r3
		end
		CBMUIP._wrappedFns[wrappedRaw] = true
		G.my_screen_radar_Inspect_sprite = wrappedRaw
		changed = true
	end

	local origTick = G.rgRadarInspectSprite
	if type(origTick) == "function" and not CBMUIP._wrappedFns[origTick] then
		local function wrappedTick(...)
			local row = G.SPRITE_ROW
			if row == nil then
				return
			end
			local st = CBMUIP.state
			if st.lastInspectGen == st.gen
				and st.lastInspectId == G.rgRadarSelectedCreId
				and st.lastInspectRow == row then
				return
			end
			local res = origTick(...)
			st.lastInspectGen = st.gen
			st.lastInspectId = G.rgRadarSelectedCreId
			st.lastInspectRow = G.SPRITE_ROW
			return res
		end
		CBMUIP._wrappedFns[wrappedTick] = true
		G.rgRadarInspectSprite = wrappedTick
		changed = true
	end
	return changed
end

local function installPcOrderWrapper()
	local orig = G.rgGetRadarPcOrder
	if type(orig) ~= "function" or CBMUIP._wrappedFns[orig] then
		return false
	end
	local function wrapped(...)
		local st = CBMUIP.state
		local sig = partySignature("pc")
		if st.lastOrderGen == st.gen and st.lastOrderPartySig == sig then
			return
		end
		local res = orig(...)
		st.lastOrderGen = st.gen
		st.lastOrderPartySig = sig
		return res
	end
	CBMUIP._wrappedFns[wrapped] = true
	G.rgGetRadarPcOrder = wrapped
	return true
end

local function installHotkeySlotWrapper()
	local orig = G.rgRadarUpdateHotkeySlotPosition
	if type(orig) ~= "function" or CBMUIP._wrappedFns[orig] then
		return false
	end
	local function wrapped(close, ...)
		local st = CBMUIP.state
		if safeNum(close, 0) ~= 0 then
			st.lastHotkeyGen = -1
			st.lastHotkeyKey = nil
			return orig(close, ...)
		end
		local layoutKey = table.concat({
			getScreenDims(),
			tostring(safeNum(G.RgIsModernHud, 0)),
			tostring(safeNum(G.RgLargePortraits, 0)),
			tostring(safeNum(G.RgRadarShowPcEffects, 0)),
			tostring(safeNum(G.rgpCoef, 0)),
		}, ":")
		if st.lastHotkeyGen == st.gen and st.lastHotkeyKey == layoutKey then
			return
		end
		local res = orig(close, ...)
		st.lastHotkeyGen = st.gen
		st.lastHotkeyKey = layoutKey
		return res
	end
	CBMUIP._wrappedFns[wrapped] = true
	G.rgRadarUpdateHotkeySlotPosition = wrapped
	return true
end

local function installEffectsAreaWrapper()
	local orig = G.rgGetRadarEfectsArea
	if type(orig) ~= "function" or CBMUIP._wrappedFns[orig] then
		return false
	end
	local function wrapped(...)
		local st = CBMUIP.state
		local areaKey = table.concat({
			getScreenDims(),
			tostring(safeNum(G.rgRadarShowNames, 0)),
			tostring(safeNum(G.groundItemsButtonToggle, 0)),
			tostring(safeNum(G.RgQuicklootRows, 0)),
			tostring(G.SPRITE_ROW or ""),
			tostring(safeNum(G.rgSingleCreInfo, 0)),
			tostring(safeNum(G.rgRadarPcNumber, 0)),
		}, ":")
		if st.lastAreaGen == st.gen and st.lastAreaKey == areaKey then
			return
		end
		local res = orig(...)
		st.lastAreaGen = st.gen
		st.lastAreaKey = areaKey
		return res
	end
	CBMUIP._wrappedFns[wrapped] = true
	G.rgGetRadarEfectsArea = wrapped
	return true
end

local function installInvalidationWrappers()
	local origSwap = G.swapPortraits
	if type(origSwap) == "function" and not CBMUIP._wrappedFns[origSwap] then
		local function wrappedSwap(...)
			local r1, r2, r3 = origSwap(...)
			CBMUIP.Invalidate()
			return r1, r2, r3
		end
		CBMUIP._wrappedFns[wrappedSwap] = true
		G.swapPortraits = wrappedSwap
	end

	local origRClick = G.rgGetRadarPcRightClick
	if type(origRClick) == "function" and not CBMUIP._wrappedFns[origRClick] then
		local function wrappedRClick(pc, ...)
			if type(G.my_screen_radar_Search_sprites) == "function" and CBMUIP.state.gen == 0 then
				CBMUIP.Invalidate()
				G.my_screen_radar_Search_sprites()
			end
			local args = { ... }
			local unpackFn = unpack or table.unpack
			return withCachedResources(function()
				return origRClick(pc, unpackFn(args))
			end, false)
		end
		CBMUIP._wrappedFns[wrappedRClick] = true
		G.rgGetRadarPcRightClick = wrappedRClick
	end
end

-- Infinity UI++ enters the portrait screen synchronously inside the Gender
-- open handler to enumerate portraits. The outer handler reads the list and
-- cancels this temporary step. Running the normal portrait handler here would
-- accept a portrait before selection and use an unset or stale currentPortrait.
local function installChargenWrappers()
	if type(G.rgGetPortraitList) ~= "function"
		or type(G.EEex_Menu_Find) ~= "function"
		or type(G.EEex_Menu_GetItemFunction) ~= "function"
		or type(G.EEex_Menu_SetItemFunction) ~= "function" then
		return
	end
	local gender = G.EEex_Menu_Find("CHARGEN_GENDER")
	local portrait = G.EEex_Menu_Find("CHARGEN_PORTRAIT")
	if not gender or not portrait then return end
	local openGender = G.EEex_Menu_GetItemFunction(gender.reference_onOpen)
	local openPortrait = G.EEex_Menu_GetItemFunction(portrait.reference_onOpen)
	if type(openGender) ~= "function" or type(openPortrait) ~= "function"
		or CBMUIP._wrappedFns[openGender] or CBMUIP._wrappedFns[openPortrait] then
		return
	end
	local openingGender = false
	local function onGender(...)
		if G.rgGameEngine == 3 then return openGender(...) end -- IWD has a separate flow.
		local previous = openingGender
		openingGender = true
		local ok, result = pcall(openGender, ...)
		openingGender = previous
		if not ok then error(result, 0) end
		return result
	end
	local function onPortrait(...)
		if openingGender then
			-- The hidden menu still renders its custom portrait widgets.
			G.rgCustomizedPortraitList = {}
			return
		end
		return openPortrait(...)
	end
	G.EEex_Menu_SetItemFunction(gender.reference_onOpen, onGender)
	G.EEex_Menu_SetItemFunction(portrait.reference_onOpen, onPortrait)
	CBMUIP._wrappedFns[onGender] = true
	CBMUIP._wrappedFns[onPortrait] = true
end

function CBMUIP.InstallWrappers()
	installChargenWrappers()
	if type(G.my_screen_radar_Search_sprites) ~= "function" then
		return false
	end
	installSearchSpritesWrapper()
	installSearchSpritesPcWrapper()
	installInspectWrappers()
	installPcOrderWrapper()
	installHotkeySlotWrapper()
	installEffectsAreaWrapper()
	installInvalidationWrappers()
	return true
end

local function onKeyPressed(key)
	local radarKeyName = G.RgRadarKey
	if type(radarKeyName) ~= "string" or radarKeyName == "" then
		return
	end
	if type(G.EEex_Key_GetFromName) ~= "function" then
		return
	end
	local ok, targetKey = pcall(G.EEex_Key_GetFromName, radarKeyName)
	if ok and targetKey ~= nil and key == targetKey then
		CBMUIP.Invalidate()
	end
end

local function register()
	if CBMUIP._registered then
		return
	end
	if type(G.EEex_Menu_AddAfterMainFileLoadedListener) == "function" then
		G.EEex_Menu_AddAfterMainFileLoadedListener(function()
			CBMUIP.InstallWrappers()
		end)
	end
	if type(G.EEex_Menu_AddAfterMainFileReloadedListener) == "function" then
		G.EEex_Menu_AddAfterMainFileReloadedListener(function()
			CBMUIP.ResetCaches()
			CBMUIP.InstallWrappers()
		end)
	end
	if type(G.EEex_GameState_AddDestroyedListener) == "function" then
		G.EEex_GameState_AddDestroyedListener(function()
			CBMUIP.ResetCaches()
		end)
	end
	if type(G.EEex_Key_AddPressedListener) == "function" then
		G.EEex_Key_AddPressedListener(onKeyPressed)
	end
	CBMUIP.InstallWrappers()
	CBMUIP._registered = true
end

register()
