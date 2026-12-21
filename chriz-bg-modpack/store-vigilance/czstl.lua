-- Chriz BG Modpack: Merchant Vigilance, Store Stealing & Fence Economy (Component 701).
-- Pure-Lua core + live 64-bit EEex 2.7.3.0 (v1.2.0 / v1.3.1) bindings across
-- BG:EE, SoD, BG2:EE, EET, and IWD:EE.

CZSTL = CZSTL or CBRSTL or {}
CBRSTL = CZSTL
if CZSTL.core then return CZSTL end
CZSTL.core = true

local M = CZSTL

-- ============================================================================
-- Calibrated v1 Constants (40-scenario verified S-curve + IWD frontier economy)
-- ============================================================================

M.TIER_DC50 = {
    [1] = 42,  -- Country Peddler / Simple Tavern
    [2] = 76,  -- Standard Guild Merchant (also safe default)
    [3] = 104, -- Guarded Emporium / Major Temple / Underdark / Conlan & Oswald
    [4] = 124, -- High-Security Arcane Vault (Sorcerous Sundries, Orrick, Edion, ToB)
}

M.TIER_NAMES = {
    [1] = "Tier I (Peddler)",
    [2] = "Tier II (Merchant)",
    [3] = "Tier III (Emporium)",
    [4] = "Tier IV (Arcane Vault)",
}

M.TIER_MAX_LOSS_BG = {
    [1] = 4000,
    [2] = 12000,
    [3] = 30000,
    [4] = 50000,
}

M.TIER_MAX_LOSS_IWD = {
    [1] = 2500,
    [2] = 8000,
    [3] = 18000,
    [4] = 30000,
}

M.TIER_MAX_LOSS = M.TIER_MAX_LOSS_BG

M.SCURVE_K = 0.054
M.FENCE_CUT_FACTOR_BG  = 0.80 -- 20% underworld commission in BG1 / SoD / BG2 / EET
M.FENCE_CUT_FACTOR_IWD = 0.35 -- 65% frontier risk commission in IWD:EE (protects early/mid gold economy)
M.FENCE_CUT_FACTOR     = M.FENCE_CUT_FACTOR_BG
M.DISTRUST_MARKUP_PCT  = 10   -- +10% buy price markup after getting caught

-- Curated store security tiers (resref -> tier 1..4). Unlisted stores use auto-classification.
M.CURATED_TIERS = {
    -- BG1 / EET BG1
    INN2616  = 1, -- Winthrop (Candlekeep)
    FRIEN3   = 1, -- Friendly Arm / Bentley
    STO4901  = 1, STO4902 = 1, STO4905 = 1, STO4906 = 1,
    STO4907  = 1, STO4908 = 1, STO4909 = 1, -- Nashkel Carnival tents
    STOCHEAP = 1, TAV0809 = 1, INN3351 = 1,
    TAERUM   = 2, TAERU2  = 2, TAERU3  = 2, -- Thunderhammer Smithy
    STO4803  = 2, ST24803 = 2, ST34803 = 2, -- Nashkel Store
    INN0103  = 2, INN0105 = 2, STO1112 = 2, STO1115 = 2, STO1116 = 2, STO1117 = 2,
    HIGHHEDG = 3, THALAN  = 3,              -- Thalantyr (High Hedge)
    TEM3402  = 3, TEM2601 = 3, TEM4802 = 3, TEM0131 = 3, TEM0132 = 3,
    STO0703  = 4,                           -- Sorcerous Sundries (BG1 / EET)
    -- SoD
    BDHEROD  = 2, BDPOLVI = 2, BDHORST = 2, BDWAIZAH = 2,
    BDTHIRRI = 3, BDONORO = 3,
    BDNAZRAM = 4,                           -- Nazramu (Djinni merchant)
    -- BG2: SoA & ToB
    SHOP01   = 2, SHOP02  = 2, SHOP04  = 2, SHOP05  = 2, SHOP06  = 2, SHOP07 = 2,
    MURCRAG  = 2, WALLACE = 2, WALLACE2 = 2,
    TRMER01  = 2, TRMER02 = 2, TRCAR04 = 2,
    UHMER01  = 2, UHMER02 = 2, UHMER03 = 2,
    SHOP03   = 3, SCROLLS = 3,              -- Promenade higher stalls / Lady Yuth
    BERNARD  = 3, BERNARD2 = 3, BERNARD3 = 3, BERNARD4 = 3, BERNARD5 = 3, BERNARD6 = 3,
    TRMER03  = 3, PPSTOR01 = 3,
    CHGOOD   = 3, HELMTEM = 3, LATHTEM = 3, TALMISS = 3,
    UDDROW23 = 3, UDDROW24 = 3, UDDROW25 = 3, UDDUER01 = 3, UDDUER02 = 3, UDSVIR05 = 3,
    AMBAR01  = 3, SARBAR01 = 3,
    SHOP08   = 4,                           -- Sorcerous Sundries / Arcane (Athkatla)
    RIBALD   = 4, RIBALD2 = 4, RIBALD3 = 4, -- Adventurer's Mart
    WMART1   = 4, WMART2  = 4,              -- Deidre & Joluv
    ["25SPELL"] = 4, ["25SPELL2"] = 4,      -- Arcana Archives (Lazarus Librarus)
    HGKAR01  = 4,
    -- IWD:EE (Heart of Winter & Trials of the Luremaster included)
    EHINN    = 1,                           -- Grisella (Snowdrift Inn mundane supplies)
    KUINN1   = 1, KUINN2  = 1, KUINN3  = 1, -- The Evening Shade (mundane supplies)
    EHPOMAB  = 2,                           -- Pomab's Emporium (Easthaven)
    KUGERTH  = 2,                           -- Gerth's Equipment Shoppe (Kuldahar)
    SHLEHLAN = 2, DE_LIB  = 2,              -- Severed Hand / Dragon's Eye
    KUSMITH  = 3,                           -- Conlan's Smithy (high-value Kuldahar arms)
    KUOSWALD = 3,                           -- Oswald's Laboratory (airship alchemist)
    KUTEMPLE = 3, EHTEMPLE = 3, EDTEMPLE = 3, LDD_BEOR = 3,
    BANDOTH  = 3, TIERNON = 3,
    EMMERIC  = 3, KIERAN2 = 3, WAUKEEN = 3, -- Lonelywood (Heart of Winter)
    KUORK0   = 4, KUORK1  = 4, KUORK2  = 4, KUORK3 = 4, -- Orrick's Arcane Study
    EDION    = 4,                           -- Edion Caradoc (Burial Isle necromancer)
}

-- Shady / Underdark / isolated outpost stores ignore surface Reputation modifiers.
M.SHADY_STORES = {
    BDNAZRAM = true,
    UDDROW23 = true, UDDROW24 = true, UDDROW25 = true,
    UDDUER01 = true, UDDUER02 = true, UDSVIR05 = true,
    AMSMUG01 = true, AMSMUG02 = true,
    KUTAV    = true, LDD_DL1  = true, LDD_DL2  = true, LDD_DL3 = true,
    LDD_NYM  = true, HOBART   = true, SHLEHLAN = true, BANDOTH = true,
    DE_LIB   = true, EDION    = true,
}

-- IWD:EE stores whose runtime CStore header is also synced in memory when an existing
-- save already serialized the vanilla .STO into BALDUR.SAV before Component 701 was installed.
M.IWD_STEALABLE_STORES = {
    EHINN = true, EHPOMAB = true,
    KUINN1 = true, KUINN2 = true, KUINN3 = true, KUSMITH = true, KUGERTH = true, KUTEMPLE = true, KUOSWALD = true,
    KUORK0 = true, KUORK1 = true, KUORK2 = true, KUORK3 = true,
    EHTEMPLE = true, EDTEMPLE = true, LDD_BEOR = true,
    SHLEHLAN = true, BANDOTH = true, DE_LIB = true, TIERNON = true,
    EMMERIC = true, KIERAN2 = true, WAUKEEN = true, EDION = true,
}

M.IWD_FENCE_STORES = {
    KUTAV = true, LDD_DL1 = true, LDD_DL2 = true, LDD_DL3 = true, LDD_NYM = true, HOBART = true,
}

M.KNOWN_BAGS_OF_HOLDING = {
    BAG04 = true, BDBAG04 = true,
    BAG19 = true, BAG20 = true, BAG21 = true, BAG22 = true, BAG23 = true,
    BAG24 = true, BAG25 = true, BAG26 = true, BAG27 = true, BAG28 = true,
    BAG29 = true, BAG30 = true, BAG31 = true,
    BAGH01 = true, BAGH02 = true, BAGH03 = true, -- IWD:EE Bags of Holding
}

-- Explicitly exclude narrow specialty containers (Gem Bag, Scroll Case, Potion Case, Ammo Belt).
M.NON_HOLDING_CONTAINERS = {
    BAG01 = true, BAG02 = true, BAG03 = true, BAG05 = true, BAG06 = true, BAG07 = true,
    BDBAG01 = true, BDBAG02 = true, BDBAG03 = true, BDBAG05 = true, BDBAG06 = true,
    GEMBG01 = true, GEMBG02 = true, GEMBG03 = true, GEMBG04 = true,
    GEMBG05 = true, GEMBG06 = true, GEMBG07 = true, GEMBG08 = true,
    PTNBG01 = true, PTNBG02 = true, PTNBG03 = true, PTNBG04 = true, PTNBG05 = true,
    PTNBG06 = true, PTNBG07 = true, PTNBG08 = true, PTNBG09 = true, PTNBG10 = true,
    SCRCS01 = true, SCRCS02 = true, SCRCS03 = true, SCRCS04 = true, SCRCS05 = true,
    SCRCS06 = true, SCRCS07 = true, SCRCS08 = true, SCRCS09 = true, SCRCS10 = true,
}

-- Modular Phase-2 hook table: `CZSTL.CaughtHandlers[storeKey] = function(ctx) ... return true end`
M.CaughtHandlers = M.CaughtHandlers or {}

-- ============================================================================
-- Helpers & Safe Engine Bridges
-- ============================================================================

local function _norm(s)
    if type(s) ~= "string" then return "" end
    return (s:gsub("%z.*", ""):match("^%s*(.-)%s*$")):upper()
end

local function _round(x)
    return math.floor(x + 0.5)
end

local function _clamp(x, lo, hi)
    if x < lo then return lo end
    if x > hi then return hi end
    return x
end

local function _band(a, b)
    a = tonumber(a) or 0
    b = tonumber(b) or 0
    if type(_G.EEex_BAnd) == "function" then
        local ok, r = pcall(_G.EEex_BAnd, a, b)
        if ok and type(r) == "number" then return r end
    end
    local res, bitval = 0, 1
    while a > 0 and b > 0 do
        if (a % 2 == 1) and (b % 2 == 1) then res = res + bitval end
        a = math.floor(a / 2)
        b = math.floor(b / 2)
        bitval = bitval * 2
    end
    return res
end

local function _bor(a, b)
    a = tonumber(a) or 0
    b = tonumber(b) or 0
    return a + b - _band(a, b)
end

local function _bclear(a, mask)
    a = tonumber(a) or 0
    return a - _band(a, mask)
end

local function _isCallable(v)
    if type(v) == "function" then return true end
    if type(v) ~= "table" and type(v) ~= "userdata" then return false end
    local mt = (debug and debug.getmetatable or getmetatable)(v)
    return type(mt) == "table" and rawget(mt, "__call") ~= nil
end

function M.HashKey(name)
    name = _norm(name)
    local h = 2166136261
    for i = 1, #name do
        h = (h * 16777619 + name:byte(i)) % 4294967296
    end
    return string.format("%06X", h % 0x1000000)
end

local function _makeState()
    return {
        enabled = nil,
        showExactNumbers = nil,
        isIWDEE = nil,
        optionsRegistered = false,
        hooksInstalled = false,
        menuLoaded = false,
        menuInjected = false,
        stores = {},             -- storeKey -> { vig, stolenGP, fine, distrust, coolStep, buyRem }
        areaNeighbors = {},      -- areaKey -> { [storeKey] = true }
        storeTierCache = {},     -- storeKey -> tier
        itemMetaCache = {},      -- res -> { price, weight, itemType, maxStack }
        bagResCache = {},        -- res -> boolean (true if real Bag of Holding)
        origMarkupApplied = nil, -- { id, ptr, cStore, baseMarkup }
        groupFenceCutDelta = 0,  -- gold cut delta computed for highlighted stolen items at a Fence
        caughtPending = nil,     -- { storeKey, storeName, itemLabel, fine, repLoss, tier }
        invSnapshot = {},        -- res -> { total = n, stolen = n }
        lastInvTick = 0,
    }
end

M._state = M._state or _makeState()

function M.IsIWDEE()
    if type(M._mockIsIWDEE) == "boolean" then
        return M._mockIsIWDEE
    end
    if M._state.isIWDEE == nil then
        local iwd = false
        if type(_G.EEex_Resource_Demand) == "function" then
            local ok, res = pcall(_G.EEex_Resource_Demand, "HOWPARTY", "2DA")
            if ok and res ~= nil then iwd = true end
        end
        M._state.isIWDEE = iwd
    end
    return M._state.isIWDEE == true
end

function M.GetFenceCutFactor()
    return M.IsIWDEE() and M.FENCE_CUT_FACTOR_IWD or M.FENCE_CUT_FACTOR_BG
end

function M.GetFenceCommissionPct()
    return _round((1.0 - M.GetFenceCutFactor()) * 100.0)
end

function M.GetTierMaxLoss(tier)
    local tbl = M.IsIWDEE() and M.TIER_MAX_LOSS_IWD or M.TIER_MAX_LOSS_BG
    return tbl[tier] or tbl[2]
end

-- ============================================================================
-- Configuration & Live EEex Options Toggle
-- ============================================================================

function M.IsEnabled()
    local chm = _G.CBRCHM
    if type(chm) == "table" and type(chm.IsRuleActive) == "function" then
        local ok, active = pcall(chm.IsRuleActive, "StoreVigilance")
        if ok then
            local flag = (active == true) and 1 or 0
            M._state.enabled = flag
            return flag == 1
        end
    end
    if M._state.enabled == nil then
        local raw = 1
        if type(_G.Infinity_GetINIValue) == "function" then
            local ok, v = pcall(_G.Infinity_GetINIValue, "Merchant Vigilance", "Enabled", 1)
            if ok and v ~= nil and v ~= "" then raw = v end
        end
        M._state.enabled = (tonumber(raw) == 0) and 0 or 1
    end
    return M._state.enabled == 1
end

function M._IsStoreScreenActive()
    if not _G.storeScreen then return false end
    local hasMenuCheck = (type(_G.Infinity_IsMenuOnStack) == "function")
    if hasMenuCheck then
        local okM, vis = pcall(_G.Infinity_IsMenuOnStack, "STORE_BUYSELL")
        if okM and (vis == true or (type(vis) == "number" and vis ~= 0)) then
            return true
        end
    end
    if _G.e ~= nil then
        local okEng, active = pcall(function() return _G.e:GetActiveEngine() end)
        if okEng and active ~= nil then
            return rawequal(active, _G.storeScreen)
        end
    end
    if hasMenuCheck then
        return false
    end
    return type(_G.storeScreen) == "table"
end

function M.SetEnabled(val, fromChallengeSync)
    local clean = (val == true or tonumber(val) == 1) and 1 or 0
    M._state.enabled = clean
    if type(_G.Infinity_SetINIValue) == "function" then
        pcall(_G.Infinity_SetINIValue, "Merchant Vigilance", "Enabled", clean)
    end
    if clean == 0 then
        M._RestoreMarkupIfApplied()
    end
    if not fromChallengeSync then
        local chm = _G.CBRCHM
        if type(chm) == "table" and type(chm.SetOption) == "function" then
            pcall(chm.SetOption, "StoreVigilance", clean)
            if type(_G.EEex_Options_Get) == "function" then
                pcall(function()
                    local opt = _G.EEex_Options_Get("CBRCHM_StoreVigilance")
                    if opt then
                        if opt._set then opt:_set(clean, true) end
                        if opt._setWorkingValue then opt:_setWorkingValue(clean) end
                    end
                end)
            end
        end
    end
    if M._IsStoreScreenActive() and type(_G.storeScreen.UpdateBuySellPanel) == "function" then
        pcall(function() _G.storeScreen:UpdateBuySellPanel() end)
    end
end

function M.IsShowExactNumbers()
    if M._state.showExactNumbers == nil then
        local raw = 0
        if type(_G.Infinity_GetINIValue) == "function" then
            local ok, v = pcall(_G.Infinity_GetINIValue, "Merchant Vigilance", "ShowExactNumbers", 0)
            if ok and v ~= nil and v ~= "" then raw = v end
        end
        M._state.showExactNumbers = (tonumber(raw) == 1) and 1 or 0
    end
    return M._state.showExactNumbers == 1
end

function M.SetShowExactNumbers(val)
    local clean = (val == true or tonumber(val) == 1) and 1 or 0
    M._state.showExactNumbers = clean
    if type(_G.Infinity_SetINIValue) == "function" then
        pcall(_G.Infinity_SetINIValue, "Merchant Vigilance", "ShowExactNumbers", clean)
    end
    if M._IsStoreScreenActive() and type(_G.storeScreen.UpdateBuySellPanel) == "function" then
        pcall(function() _G.storeScreen:UpdateBuySellPanel() end)
    end
end

-- ============================================================================
-- Global Save Persistence & Anti-Rest XP Cooldown
-- ============================================================================

local function _getGlobalInt(name)
    name = _norm(name)
    if type(_G.EEex_GameState_GetGlobalInt) == "function" then
        local ok, v = pcall(_G.EEex_GameState_GetGlobalInt, name)
        if ok and type(v) == "number" then return v end
    end
    if type(_G.EEex_GameState_GetGlobal) == "function" then
        local ok, v = pcall(_G.EEex_GameState_GetGlobal, name)
        if ok and tonumber(v) then return tonumber(v) end
    end
    return 0
end

local function _setGlobalInt(name, val)
    name = _norm(name)
    val = math.floor(tonumber(val) or 0)
    if type(_G.EEex_GameState_SetGlobalInt) == "function" then
        pcall(_G.EEex_GameState_SetGlobalInt, name, val)
    elseif type(_G.EEex_GameState_SetGlobal) == "function" then
        pcall(_G.EEex_GameState_SetGlobal, name, val)
    end
end

function M._GetPlayer1XP()
    if type(M._xpOverride) == "number" then
        return M._xpOverride
    end
    if type(_G.EEex_Sprite_GetInPortrait) == "function" then
        for i = 0, 5 do
            local ok, sp = pcall(_G.EEex_Sprite_GetInPortrait, i)
            if ok and sp then
                local okX, xp = pcall(function() return sp.m_baseStats.m_xp end)
                if okX and type(xp) == "number" and xp >= 0 then
                    return xp
                end
            end
        end
    end
    return nil
end

function M.XpMilestoneStepSize(xp)
    xp = tonumber(xp) or 0
    if M.IsIWDEE() then
        if xp < 80000 then return 5000 end
        if xp < 300000 then return 20000 end
        return 60000
    end
    if xp < 161000 then
        return 5000   -- BG1 era: -5 vigilance per 5,000 XP earned
    elseif xp < 500000 then
        return 25000  -- SoD / early SoA era: -5 vigilance per 25,000 XP earned
    end
    return 80000      -- Mid/late BG2 & ToB era: -5 vigilance per 80,000 XP earned
end

function M.RefreshXpCooldown()
    local xp = M._GetPlayer1XP()
    if xp == nil then
        return _getGlobalInt("CBS_COOL_STEPS")
    end
    local init = _getGlobalInt("CBS_XP_INIT")
    local anchor = _getGlobalInt("CBS_XP_ANCHOR")
    local coolSteps = _getGlobalInt("CBS_COOL_STEPS")
    if init == 0 then
        _setGlobalInt("CBS_XP_INIT", 1)
        _setGlobalInt("CBS_XP_ANCHOR", xp)
        return coolSteps
    end
    if xp < anchor then
        _setGlobalInt("CBS_XP_ANCHOR", xp)
        return coolSteps
    end
    local stepSize = M.XpMilestoneStepSize(xp)
    local gained = xp - anchor
    if gained >= stepSize then
        local ticks = math.floor(gained / stepSize)
        coolSteps = coolSteps + ticks
        anchor = anchor + ticks * stepSize
        _setGlobalInt("CBS_COOL_STEPS", coolSteps)
        _setGlobalInt("CBS_XP_ANCHOR", anchor)
    end
    return coolSteps
end

function M.ComputePermanentFloor(stolenGP, tier)
    local maxLoss = M.GetTierMaxLoss(tier)
    stolenGP = math.max(0, tonumber(stolenGP) or 0)
    return _clamp(math.floor((100 * stolenGP) / maxLoss), 0, 100)
end

function M.GetStoreRecord(storeKey, tier)
    storeKey = _norm(storeKey)
    if storeKey == "" then
        return { vig = 0, stolenGP = 0, fine = 0, distrust = 0, coolStep = 0, buyRem = 0, permFloor = 0 }
    end
    tier = tier or 2
    local coolSteps = M.RefreshXpCooldown()
    local h = M.HashKey(storeKey)
    local rec = M._state.stores[storeKey]
    if not rec then
        local loadedInit = _getGlobalInt("CBS_" .. h .. "_I")
        if loadedInit ~= 0 then
            rec = {
                vig      = _getGlobalInt("CBS_" .. h .. "_V"),
                stolenGP = _getGlobalInt("CBS_" .. h .. "_G"),
                fine     = _getGlobalInt("CBS_" .. h .. "_F"),
                distrust = _getGlobalInt("CBS_" .. h .. "_D"),
                coolStep = _getGlobalInt("CBS_" .. h .. "_C"),
                buyRem   = 0,
            }
        else
            rec = {
                vig      = 0,
                stolenGP = 0,
                fine     = 0,
                distrust = 0,
                coolStep = coolSteps,
                buyRem   = 0,
            }
        end
        M._state.stores[storeKey] = rec
    end

    local permFloor = M.ComputePermanentFloor(rec.stolenGP, tier)
    if rec.fine > 0 or permFloor >= 100 then
        permFloor = math.max(permFloor, (rec.vig >= 100) and 100 or permFloor)
    end
    if coolSteps > rec.coolStep then
        local decay = (coolSteps - rec.coolStep) * 5
        if rec.vig < 100 then
            rec.vig = math.max(permFloor, rec.vig - decay)
        elseif permFloor < 100 and rec.fine == 0 then
            rec.vig = math.max(permFloor, rec.vig - decay)
        end
        rec.coolStep = coolSteps
        M.SaveStoreRecord(storeKey, rec)
    end
    if rec.vig < permFloor then
        rec.vig = permFloor
    end
    rec.permFloor = permFloor
    return rec
end

function M.SaveStoreRecord(storeKey, rec)
    storeKey = _norm(storeKey)
    if storeKey == "" or not rec then return end
    M._state.stores[storeKey] = rec
    local h = M.HashKey(storeKey)
    _setGlobalInt("CBS_" .. h .. "_I", 1)
    _setGlobalInt("CBS_" .. h .. "_V", _clamp(_round(rec.vig or 0), 0, 100))
    _setGlobalInt("CBS_" .. h .. "_G", math.max(0, _round(rec.stolenGP or 0)))
    _setGlobalInt("CBS_" .. h .. "_F", math.max(0, _round(rec.fine or 0)))
    _setGlobalInt("CBS_" .. h .. "_D", (tonumber(rec.distrust) or 0) ~= 0 and 1 or 0)
    _setGlobalInt("CBS_" .. h .. "_C", math.max(0, _round(rec.coolStep or 0)))
end

-- ============================================================================
-- Mathematical Core (S-Curve, Reputation, Value, Bulk, Vigilance & Exposure)
-- ============================================================================

function M.GetVigilanceStage(vig)
    vig = tonumber(vig) or 0
    if vig >= 100 then
        return 4, "Locked Down", "^0xFF4444FF"
    elseif vig >= 60 then
        return 3, "On Alert", "^0xFF2288FF"
    elseif vig >= 30 then
        return 2, "Watched", "^0xFF44CCFF"
    end
    return 1, "Unnoticed", "^0xFF66DD55"
end

function M.GetStealOddsTier(chance)
    local c = tonumber(chance) or 0
    if c >= 90 then
        return 6, "Almost Certain", "^0xFF55EE44"
    elseif c >= 75 then
        return 5, "Likely", "^0xFF66DD77"
    elseif c >= 55 then
        return 4, "Even Odds", "^0xFF55D8FF"
    elseif c >= 35 then
        return 3, "Risky", "^0xFF3399FF"
    elseif c >= 15 then
        return 2, "Long Shot", "^0xFF5566FF"
    end
    return 1, "Near Impossible", "^0xFF3838EE"
end

function M.GetMerchantTrustModifier(reputation, isShady)
    if isShady then return 0 end
    local rep = tonumber(reputation) or 11
    if rep > 20 then
        rep = math.floor((rep + 5) / 10)
    end
    rep = _clamp(rep, 1, 20)
    return _clamp(_round((rep - 11) * 0.65), -6, 6)
end

function M.ComputeValueMod(price)
    local p = math.max(0, tonumber(price) or 0)
    return _round(15.5 * math.log(1.0 + p / 360.0))
end

function M.ComputeBulkMod(weight, hasBag)
    local w = tonumber(weight)
    if w == nil or w < 0 then w = 3 end
    local raw = (w <= 2) and 0 or _round(5.0 * ((w - 2.0) ^ 0.43))
    if hasBag then
        if w <= 10 then return 0 end
        return _round(raw * 0.35)
    end
    return raw
end

function M.ComputeVigilanceGain(price)
    local p = math.max(0, tonumber(price) or 0)
    return math.min(50, 3 + _round(10.5 * math.log(1.0 + p / 350.0)))
end

function M.ComputeStealChance(params)
    local vig = _clamp(tonumber(params.vigilance) or 0, 0, 100)
    if vig >= 100 then
        return {
            chance = 0,
            locked = true,
            stage = 4,
            stageName = "Locked Down",
            vigGain = 0,
            oddsTier = 0,
            oddsLabel = "Unavailable",
            oddsColor = "^0xFF4444FF",
        }
    end
    local tier = M.TIER_DC50[params.tier] and params.tier or 2
    local storeBase = M.TIER_DC50[tier]
    local pp = tonumber(params.pickPockets) or 0
    local repMod = M.GetMerchantTrustModifier(params.reputation, params.isShady)
    local effSkill = pp + repMod

    local valMod = M.ComputeValueMod(params.price)
    local hasBag = params.hasBag == true
    local rawBulk = M.ComputeBulkMod(params.weight, false)
    local bulkMod = M.ComputeBulkMod(params.weight, hasBag)
    local vigDC = _round(0.011 * (vig * vig))
    local dc50 = storeBase + valMod + bulkMod + vigDC

    local rawP = 100.0 / (1.0 + math.exp(-M.SCURVE_K * (effSkill - dc50)))
    local exposure = 1.0 - 0.78 * ((math.max(0.0, vig - 20.0) / 80.0) ^ 1.75)
    local finalChance = _clamp(_round(rawP * exposure), 1, 99)
    local stage, stageName, color = M.GetVigilanceStage(vig)
    local oddsTier, oddsLabel, oddsColor = M.GetStealOddsTier(finalChance)

    return {
        chance      = finalChance,
        locked      = false,
        effSkill    = effSkill,
        repMod      = repMod,
        dc50        = dc50,
        storeBase   = storeBase,
        valMod      = valMod,
        bulkMod     = bulkMod,
        bagSaved    = rawBulk > bulkMod,
        vigDC       = vigDC,
        exposure    = exposure,
        vigGain     = M.ComputeVigilanceGain(params.price),
        stage       = stage,
        stageName   = stageName,
        stageColor  = color,
        oddsTier    = oddsTier,
        oddsLabel   = oddsLabel,
        oddsColor   = oddsColor,
    }
end

-- ============================================================================
-- Live Engine & Store Inspection
-- ============================================================================

function M._GetEngineStore()
    local ok, es = pcall(function()
        return EngineGlobals and EngineGlobals.g_pBaldurChitin and EngineGlobals.g_pBaldurChitin.m_pEngineStore
    end)
    if ok and es then return es end
    return nil
end

function M._GetObjectGame()
    local ok, g = pcall(function()
        return EngineGlobals and EngineGlobals.g_pBaldurChitin and EngineGlobals.g_pBaldurChitin.m_pObjectGame
    end)
    if ok and g then return g end
    return nil
end

function M._GetCurrentAreaKey()
    if type(M._areaOverride) == "string" then
        return _norm(M._areaOverride)
    end
    if type(_G.EEex_Sprite_GetInPortrait) == "function" then
        local ok, p0 = pcall(_G.EEex_Sprite_GetInPortrait, 0)
        if ok and p0 and p0.m_pArea then
            local okR, res = pcall(function() return p0.m_pArea.m_resref:get() end)
            if okR and type(res) == "string" and res ~= "" then
                return _norm(res)
            end
        end
    end
    return ""
end

function M._IsContainerOpen()
    if not M._IsStoreScreenActive() then return false end
    local okC, isCont = pcall(function() return _G.storeScreen:IsContainer() end)
    if okC and isCont then return true end
    local okB, closeBag = pcall(function() return _G.storeScreen:IsCloseBagButtonClickable() end)
    if okB and closeBag then return true end
    return false
end

function M._GetLiveStoreInfo()
    if not M._IsStoreScreenActive() or M._IsContainerOpen() then return nil end

    if type(M._mockStoreInfo) == "table" then
        return M._mockStoreInfo
    end

    local es = M._GetEngineStore()
    local storeKey = ""
    local cStore = nil
    local storeFlags = 0
    local storeType = 0
    local stealDiff = 30
    local buyMarkup = 150

    if es then
        pcall(function()
            if es.m_cResStore and es.m_cResStore.get then
                storeKey = _norm(es.m_cResStore:get())
            end
            cStore = es.m_pStore
        end)
    end

    if cStore then
        pcall(function()
            local hdr = cStore.m_header or cStore
            if hdr.m_nStoreFlags ~= nil then
                storeFlags = tonumber(hdr.m_nStoreFlags) or 0
                storeType  = tonumber(hdr.m_nStoreType) or 0
                stealDiff  = tonumber(hdr.m_nStealDifficulty) or 30
                buyMarkup  = tonumber(hdr.m_nBuyMarkUp) or 150
            elseif type(_G.EEex_UDToPtr) == "function" and type(_G.EEex_ReadU32) == "function" then
                local ptr = _G.EEex_UDToPtr(cStore)
                if ptr and ptr ~= 0 then
                    storeType  = _G.EEex_ReadU32(ptr + 0x08)
                    storeFlags = _G.EEex_ReadU32(ptr + 0x10)
                    buyMarkup  = _G.EEex_ReadU32(ptr + 0x14)
                    stealDiff  = _G.EEex_ReadU16(ptr + 0x20)
                end
            end
        end)
    end

    if storeType == 5 then return nil end -- Container / Bag

    local displayName = ""
    pcall(function()
        local rawName = _G.storeScreen:GetStoreName()
        if type(rawName) == "number" and type(_G.Infinity_FetchString) == "function" then
            displayName = _G.Infinity_FetchString(rawName) or ""
        elseif type(rawName) == "string" then
            displayName = rawName
        end
    end)

    if storeKey == "" then
        storeKey = _norm(displayName)
    end
    if storeKey == "" then return nil end

    -- Upgrade .SAV-cached CStore headers in live memory when a playthrough visited the store
    -- before Component 701 was installed (for example KUSMITH/KUORK0/LDD_NYM in IWD:EE or BERNARD in BG2:EE).
    if cStore and M.IsEnabled() then
        pcall(function()
            local hdr = cStore.m_header or cStore
            if M.IsIWDEE() then
                if M.IWD_STEALABLE_STORES[storeKey] and _band(storeFlags, 0x08) == 0 then
                    storeFlags = _bclear(_bor(storeFlags, 0x08), 0x1000)
                    if hdr.m_nStoreFlags ~= nil then hdr.m_nStoreFlags = storeFlags end
                elseif M.IWD_FENCE_STORES[storeKey] and storeKey ~= "KUTAV" and _band(storeFlags, 0x1000) == 0 then
                    storeFlags = _bclear(_bor(storeFlags, 0x1002), 0x08)
                    if hdr.m_nStoreFlags ~= nil then hdr.m_nStoreFlags = storeFlags end
                end
            end
            if stealDiff > 100 then
                stealDiff = 0
                if hdr.m_nStealDifficulty ~= nil then hdr.m_nStealDifficulty = 0 end
            end
        end)
    end

    local isFence = _band(storeFlags, 0x1000) ~= 0
    local nativeCanSteal = _band(storeFlags, 0x08) ~= 0

    return {
        storeKey       = storeKey,
        displayName    = (displayName ~= "") and displayName or storeKey,
        cStore         = cStore,
        storeFlags     = storeFlags,
        storeType      = storeType,
        stealDiff      = stealDiff,
        buyMarkup      = buyMarkup,
        isFence        = isFence,
        nativeCanSteal = nativeCanSteal,
    }
end

function M.GetItemMeta(res)
    res = _norm(res)
    if res == "" then
        return { price = 0, weight = 3, itemType = 0, maxStack = 1 }
    end
    if M._mockItemMeta and M._mockItemMeta[res] then
        return M._mockItemMeta[res]
    end
    local cached = M._state.itemMetaCache[res]
    if cached then return cached end

    local meta = { price = 0, weight = 3, itemType = 0, maxStack = 1 }
    if type(_G.EEex_Resource_Demand) == "function" then
        pcall(function()
            local hdr = _G.EEex_Resource_Demand(res, "ITM")
            if hdr then
                if hdr.baseValue ~= nil then
                    meta.price    = math.max(0, tonumber(hdr.baseValue) or 0)
                    meta.weight   = math.max(0, tonumber(hdr.baseWeight) or 0)
                    meta.itemType = tonumber(hdr.itemType) or 0
                    meta.maxStack = math.max(1, tonumber(hdr.maxStackable) or 1)
                elseif type(_G.EEex_UDToPtr) == "function" and type(_G.EEex_ReadU32) == "function" then
                    local p = _G.EEex_UDToPtr(hdr)
                    if p and p ~= 0 then
                        meta.itemType = _G.EEex_ReadU16(p + 0x1C)
                        meta.price    = _G.EEex_ReadU32(p + 0x34)
                        meta.maxStack = math.max(1, _G.EEex_ReadU16(p + 0x38))
                        meta.weight   = _G.EEex_ReadU32(p + 0x4C)
                    end
                end
            end
        end)
    end
    M._state.itemMetaCache[res] = meta
    return meta
end

function M.IsBagOfHoldingRes(res)
    res = _norm(res)
    if res == "" or M.NON_HOLDING_CONTAINERS[res] then return false end
    if M.KNOWN_BAGS_OF_HOLDING[res] then return true end
    local cached = M._state.bagResCache[res]
    if cached ~= nil then return cached end

    local isBag = false
    local meta = M.GetItemMeta(res)
    if meta.itemType == 36 and type(_G.EEex_Resource_Demand) == "function" then
        pcall(function()
            local stoHdr = _G.EEex_Resource_Demand(res, "STO")
            if stoHdr then
                local buyCnt = tonumber(stoHdr.m_nbuyTypesCount)
                if buyCnt == nil and type(_G.EEex_UDToPtr) == "function" and type(_G.EEex_ReadU32) == "function" then
                    local p = _G.EEex_UDToPtr(stoHdr)
                    if p and p ~= 0 then buyCnt = _G.EEex_ReadU32(p + 0x30) end
                end
                if type(buyCnt) == "number" and buyCnt >= 12 then
                    isBag = true
                end
            end
        end)
    end
    M._state.bagResCache[res] = isBag
    return isBag
end

function M._GetSelectedThiefSprite()
    if M._mockThiefSprite then return M._mockThiefSprite end
    if type(_G.EEex_Sprite_GetInPortrait) ~= "function" then return nil end

    local es = M._GetEngineStore()
    if es then
        local okIdx, idx = pcall(function()
            if es.GetSelectedCharacter then return es:GetSelectedCharacter() end
            return es.m_nSelectedCharacter
        end)
        if okIdx and type(idx) == "number" and idx >= 0 and idx <= 5 then
            local okSp, sp = pcall(_G.EEex_Sprite_GetInPortrait, idx)
            if okSp and sp then return sp end
        end
    end

    if type(_G.Infinity_GetSelectedCharacterName) == "function" then
        local okN, selName = pcall(_G.Infinity_GetSelectedCharacterName)
        if okN and type(selName) == "string" and selName ~= "" then
            local cleanSel = selName:gsub("%^%-", ""):gsub("%^0x%x%x%x%x%x%x%x%x", "")
            for i = 0, 5 do
                local okSp, sp = pcall(_G.EEex_Sprite_GetInPortrait, i)
                if okSp and sp then
                    local nm = nil
                    if type(_G.EEex_Sprite_GetName) == "function" then
                        local okEN, en = pcall(_G.EEex_Sprite_GetName, sp)
                        if okEN and type(en) == "string" and en ~= "" then nm = en end
                    end
                    if not nm and sp.getName then
                        local okSN, sn = pcall(function() return sp:getName() end)
                        if okSN and type(sn) == "string" and sn ~= "" then nm = sn end
                    end
                    if nm then
                        local cleanNm = nm:gsub("%^%-", ""):gsub("%^0x%x%x%x%x%x%x%x%x", "")
                        if cleanNm == cleanSel then return sp end
                    end
                end
            end
        end
    end

    if type(_G.EEex_Sprite_GetSelected) == "function" then
        local okS, sp = pcall(_G.EEex_Sprite_GetSelected)
        if okS and sp then return sp end
    end
    return nil
end

function M._GetSpritePickPockets(sprite)
    if not sprite then return 0 end
    if type(sprite.pickPockets) == "number" then return sprite.pickPockets end
    local ok, pp = pcall(function()
        return sprite.m_derivedStats and sprite.m_derivedStats.m_nPickPocket
    end)
    if ok and type(pp) == "number" then return pp end
    if type(_G.EEex_UDToPtr) == "function" and type(_G.EEex_ReadS16) == "function" then
        local okP, ptr = pcall(_G.EEex_UDToPtr, sprite)
        if okP and ptr and ptr ~= 0 then
            return _G.EEex_ReadS16(ptr + 0x115C)
        end
    end
    return 0
end

function M._PartyHasBagOfHolding()
    if type(M._mockHasBag) == "boolean" then return M._mockHasBag end
    if type(_G.EEex_Sprite_GetInPortrait) ~= "function" then return false end
    local es = M._GetEngineStore()
    for i = 0, 5 do
        local okSp, sp = pcall(_G.EEex_Sprite_GetInPortrait, i)
        if okSp and sp and sp.m_equipment and sp.m_equipment.m_items then
            local inRange = true
            if es and es.IsCharacterInRange then
                local okR, r = pcall(function() return es:IsCharacterInRange(i) end)
                if okR and r == 0 then inRange = false end
            end
            if inRange then
                for slot = 0, 38 do
                    local okIt, itm = pcall(function() return sp.m_equipment.m_items:get(slot) end)
                    if okIt and itm then
                        local res = ""
                        pcall(function()
                            if itm.pRes and itm.pRes.resref then
                                res = itm.pRes.resref:get()
                            elseif itm.m_resref then
                                res = itm.m_resref:get()
                            end
                        end)
                        if M.IsBagOfHoldingRes(res) then return true end
                    end
                end
            end
        end
    end
    return false
end

function M._GetPartyReputation()
    if type(M._mockReputation) == "number" then return M._mockReputation end
    local g = M._GetObjectGame()
    if g then
        local ok, rep = pcall(function() return g.m_nReputation end)
        if ok and type(rep) == "number" and rep > 0 then
            return (rep > 20) and math.floor((rep + 5) / 10) or rep
        end
    end
    return 11
end

function M._GetPartyGold()
    if type(M._mockPartyGold) == "number" then return M._mockPartyGold end
    if _G.game and type(_G.game.GetPartyGold) == "function" then
        local ok, g = pcall(function() return _G.game:GetPartyGold() end)
        if ok and type(g) == "number" then return g end
    end
    local objG = M._GetObjectGame()
    if objG then
        local ok, g = pcall(function() return objG.m_nPartyGold end)
        if ok and type(g) == "number" then return g end
    end
    return 0
end

function M._AddPartyGold(delta)
    delta = _round(tonumber(delta) or 0)
    if delta == 0 then return end
    if type(M._mockPartyGold) == "number" then
        M._mockPartyGold = math.max(0, M._mockPartyGold + delta)
        return
    end
    if _G.C and type(_G.C.AddGold) == "function" then
        local ok = pcall(function() _G.C:AddGold(delta) end)
        if ok then return end
    end
    local objG = M._GetObjectGame()
    if objG then
        pcall(function()
            objG.m_nPartyGold = math.max(0, (tonumber(objG.m_nPartyGold) or 0) + delta)
        end)
    end
end

function M._AdjustPartyReputation(delta)
    delta = _round(tonumber(delta) or 0)
    if delta == 0 then return end
    if type(M._mockReputation) == "number" then
        M._mockReputation = _clamp(M._mockReputation + delta, 1, 20)
        return
    end
    local queued = false
    if type(_G.EEex_Sprite_GetInPortrait) == "function" and type(_G.EEex_Action_QueueResponseStringOnAIBase) == "function" then
        local okP, p0 = pcall(_G.EEex_Sprite_GetInPortrait, 0)
        if okP and p0 then
            local okQ = pcall(_G.EEex_Action_QueueResponseStringOnAIBase, string.format("ReputationInc(%d)", delta), p0)
            if okQ then queued = true end
        end
    end
    if not queued then
        local objG = M._GetObjectGame()
        if objG then
            pcall(function()
                local cur = tonumber(objG.m_nReputation) or 110
                local curRep = (cur > 20) and math.floor((cur + 5) / 10) or cur
                local nextRep = _clamp(curRep + delta, 1, 20)
                objG.m_nReputation = nextRep * 10
            end)
        end
    end
end

function M.IsStoreShady(storeKey, isFence, areaKey)
    storeKey = _norm(storeKey)
    areaKey = _norm(areaKey or M._GetCurrentAreaKey())
    if isFence or M.SHADY_STORES[storeKey] then return true end
    if storeKey:match("^STO49") or storeKey:match("^UDDROW") or storeKey:match("^UDDUER") then
        return true
    end
    local areaNum = tonumber(areaKey:match("^AR(%d%d%d%d)$"))
    if areaNum and areaNum >= 2100 and areaNum <= 2402 and not M.IsIWDEE() then
        return true
    end
    return false
end

function M.ClassifyStoreTier(storeInfo)
    if not storeInfo then return 2 end
    local key = _norm(storeInfo.storeKey)
    if M.CURATED_TIERS[key] then
        return M.CURATED_TIERS[key]
    end
    if M._state.storeTierCache[key] then
        return M._state.storeTierCache[key]
    end

    local diff = tonumber(storeInfo.stealDiff) or 30
    local stype = tonumber(storeInfo.storeType) or 0
    local tier = 2
    if diff >= 85 then
        tier = 4
    elseif diff >= 60 then
        tier = 3
    elseif diff >= 30 then
        tier = 2
    else
        tier = 1
    end
    if stype == 3 and tier < 3 then
        tier = 3
    end

    local prices = {}
    local st = _G.store
    if type(st) == "table" and type(st.storeItems) == "table" then
        for _, row in pairs(st.storeItems) do
            if type(row) == "table" and type(row.item) == "table" then
                local meta = M.GetItemMeta(row.item.res)
                if meta.price > 0 then
                    prices[#prices + 1] = meta.price
                end
            end
        end
    end
    if #prices > 0 then
        table.sort(prices, function(a, b) return a > b end)
        local pMax = prices[1] or 0
        local pTop3 = prices[math.min(3, #prices)] or pMax
        local stockTier = 1
        if pMax >= 12000 or pTop3 >= 7500 then
            stockTier = 4
        elseif pMax >= 4500 or pTop3 >= 2500 then
            stockTier = 3
        elseif pMax >= 800 then
            stockTier = 2
        end
        if stockTier > tier then tier = stockTier end
        if (stype == 1 or stype == 2) and pMax < 800 and diff < 35 then
            tier = 1
        end
    end

    M._state.storeTierCache[key] = tier
    return tier
end

-- ============================================================================
-- Selected Store Item & Distrust Markup Management
-- ============================================================================

function M._GetSelectedStoreRows()
    local out = {}
    local st = _G.store
    if type(st) ~= "table" or type(st.storeItems) ~= "table" then return out end
    for idx, row in pairs(st.storeItems) do
        if type(row) == "table" and tonumber(row.highlight) == 1 and type(row.item) == "table" then
            out[#out + 1] = { index = idx, row = row }
        end
    end
    return out
end

function M._BundleCountForStoreRow(row)
    if type(row) ~= "table" or type(row.item) ~= "table" then return 1 end
    local ss = tonumber(row.item.stackSize) or 0
    if ss > 1 then return ss end
    return 1
end

function M._ApplyOrSyncDistrustMarkup(info, rec)
    if not info or not info.cStore then return end
    local cur = M._state.origMarkupApplied
    local cStore = info.cStore
    local ptr = nil
    if type(_G.EEex_UDToPtr) == "function" then
        local ok, p = pcall(_G.EEex_UDToPtr, cStore)
        if ok then ptr = p end
    end
    local id = ptr or cStore
    if cur and cur.id ~= id then
        M._RestoreMarkupIfApplied()
        cur = nil
    end
    if rec and tonumber(rec.distrust) == 1 and M.IsEnabled() then
        if not cur then
            local baseMk = info.buyMarkup
            local bumped = _round(baseMk * (100 + M.DISTRUST_MARKUP_PCT) / 100.0)
            M._state.origMarkupApplied = { id = id, ptr = ptr, cStore = cStore, baseMarkup = baseMk }
            pcall(function()
                local hdr = cStore.m_header or cStore
                if hdr.m_nBuyMarkUp ~= nil then
                    hdr.m_nBuyMarkUp = bumped
                elseif ptr and type(_G.EEex_WriteU32) == "function" then
                    _G.EEex_WriteU32(ptr + 0x14, bumped)
                end
            end)
        end
    elseif cur then
        M._RestoreMarkupIfApplied()
    end
end

function M._RestoreMarkupIfApplied()
    local cur = M._state.origMarkupApplied
    if not cur then return end
    pcall(function()
        local hdr = cur.cStore and (cur.cStore.m_header or cur.cStore)
        if hdr and hdr.m_nBuyMarkUp ~= nil then
            hdr.m_nBuyMarkUp = cur.baseMarkup
        elseif cur.ptr and type(_G.EEex_WriteU32) == "function" then
            _G.EEex_WriteU32(cur.ptr + 0x14, cur.baseMarkup)
        end
    end)
    M._state.origMarkupApplied = nil
end

function M._RegisterStoreInArea(storeKey)
    local area = M._GetCurrentAreaKey()
    if area == "" or storeKey == "" then return end
    M._state.areaNeighbors[area] = M._state.areaNeighbors[area] or {}
    M._state.areaNeighbors[area][_norm(storeKey)] = true
end

function M._BumpAreaNeighbors(caughtStoreKey, deltaVig, maxCap)
    local area = M._GetCurrentAreaKey()
    if area == "" or not M._state.areaNeighbors[area] then return end
    caughtStoreKey = _norm(caughtStoreKey)
    for neighborKey, _ in pairs(M._state.areaNeighbors[area]) do
        if neighborKey ~= caughtStoreKey then
            local nTier = M.CURATED_TIERS[neighborKey] or M._state.storeTierCache[neighborKey] or 2
            local nRec = M.GetStoreRecord(neighborKey, nTier)
            if nRec.vig < maxCap then
                nRec.vig = math.min(maxCap, nRec.vig + deltaVig)
                M.SaveStoreRecord(neighborKey, nRec)
            end
        end
    end
end

-- ============================================================================
-- Stolen Goods: Right-Panel Sync, Fence Cut & Stack-Laundering Guard
-- ============================================================================

function M._ReadGroupItemFlagsList()
    local flagsByOneIdx = {}
    if M._mockGroupStolenFlags then
        return M._mockGroupStolenFlags
    end
    local es = M._GetEngineStore()
    if not es or not es.m_lGroupItems then return flagsByOneIdx end
    pcall(function()
        local idx = 0
        if type(_G.EEex_Utility_IterateCPtrList) == "function" then
            _G.EEex_Utility_IterateCPtrList(es.m_lGroupItems, function(screenItem)
                idx = idx + 1
                if screenItem then
                    local okF, fl = pcall(function()
                        return screenItem.m_pItem and screenItem.m_pItem.m_flags
                    end)
                    if okF and type(fl) == "number" then
                        flagsByOneIdx[idx] = fl
                    end
                end
            end)
        end
    end)
    return flagsByOneIdx
end

function M.SyncGroupItems()
    M._state.groupFenceCutDelta = 0
    if not M.IsEnabled() then return end
    local info = M._GetLiveStoreInfo()
    if not info then return end
    local st = _G.store
    if type(st) ~= "table" or type(st.groupItems) ~= "table" then return end

    local flagsMap = M._ReadGroupItemFlagsList()
    local fenceFactor = M.GetFenceCutFactor()
    local totalFenceCutDelta = 0

    for idx, row in pairs(st.groupItems) do
        if type(row) == "table" and type(row.item) == "table" then
            local fl = flagsMap[idx]
            local isStolen = (row.item.stolen == true)
                or (type(fl) == "number" and _band(fl, 0x04) ~= 0)
            if isStolen then
                if type(row.label) == "string" and not row.label:find("%[Stolen%]$") then
                    row.label = row.label .. " [Stolen]"
                end
                if not info.isFence then
                    row.valid = 0
                    if tonumber(row.highlight) == 1 then
                        row.highlight = 0
                        if _G.storeScreen and _G.storeScreen.SelectGroupItem then
                            pcall(function() _G.storeScreen:SelectGroupItem(idx - 1, false) end)
                        end
                    end
                else
                    if row._cbrstlOrigVal == nil and type(row.value) == "number" and row.value > 0 then
                        row._cbrstlOrigVal = row.value
                        row.value = math.max(1, math.floor(row.value * fenceFactor))
                    end
                    if tonumber(row.highlight) == 1 and row._cbrstlOrigVal then
                        local qty = math.max(1, tonumber(row.count) or 1)
                        totalFenceCutDelta = totalFenceCutDelta + (row._cbrstlOrigVal - row.value) * qty
                    end
                end
            end
        end
    end
    M._state.groupFenceCutDelta = totalFenceCutDelta
end

function M.ScanAndProtectPartyStacks(resetBaseline)
    if not M.IsEnabled() then return end
    local portraits = M._mockPartyInventories
    local itemsByRes = {}

    if portraits then
        for _, inv in ipairs(portraits) do
            for _, it in ipairs(inv) do
                local r = _norm(it.res)
                if r ~= "" and (tonumber(it.maxStack) or 999) > 1 then
                    local cnt = math.max(1, tonumber(it.count) or 1)
                    local st = _band(it.flags or 0, 0x04) ~= 0
                    local bucket = itemsByRes[r] or { total = 0, stolen = 0, cleanSlots = {} }
                    bucket.total = bucket.total + cnt
                    if st then
                        bucket.stolen = bucket.stolen + cnt
                    else
                        bucket.cleanSlots[#bucket.cleanSlots + 1] = it
                    end
                    itemsByRes[r] = bucket
                end
            end
        end
    elseif type(_G.EEex_Sprite_GetInPortrait) == "function" then
        for i = 0, 5 do
            local okSp, sp = pcall(_G.EEex_Sprite_GetInPortrait, i)
            if okSp and sp and sp.m_equipment and sp.m_equipment.m_items then
                pcall(function()
                    local eqItems = sp.m_equipment.m_items
                    for slot = 0, 38 do
                        local itm = eqItems:get(slot)
                        if itm then
                            local rawRes = nil
                            if itm.pRes and itm.pRes.resref then
                                rawRes = itm.pRes.resref:get()
                            elseif itm.m_resref then
                                rawRes = itm.m_resref:get()
                            end
                            local res = _norm(rawRes)
                            if res ~= "" then
                                local meta = M.GetItemMeta(res)
                                if meta.maxStack > 1 then
                                    local cnt = math.max(1, tonumber(itm.m_useCount1) or 1)
                                    local fl = tonumber(itm.m_flags) or 0
                                    local st = _band(fl, 0x04) ~= 0
                                    local bucket = itemsByRes[res] or { total = 0, stolen = 0, cleanItems = {} }
                                    bucket.total = bucket.total + cnt
                                    if st then
                                        bucket.stolen = bucket.stolen + cnt
                                    else
                                        bucket.cleanItems[#bucket.cleanItems + 1] = { item = itm, flags = fl, count = cnt }
                                    end
                                    itemsByRes[res] = bucket
                                end
                            end
                        end
                    end
                end)
            end
        end
    else
        return
    end

    local prevSnap = M._state.invSnapshot
    if not resetBaseline then
        for res, cur in pairs(itemsByRes) do
            local prev = prevSnap[res]
            if prev and prev.stolen > 0 and cur.total >= prev.total and cur.stolen < prev.stolen then
                local laundered = prev.stolen - cur.stolen
                if cur.cleanSlots then
                    for _, slotTbl in ipairs(cur.cleanSlots) do
                        if laundered <= 0 then break end
                        slotTbl.flags = _bor(slotTbl.flags or 0, 0x04)
                        cur.stolen = cur.stolen + (tonumber(slotTbl.count) or 1)
                        laundered = laundered - (tonumber(slotTbl.count) or 1)
                    end
                elseif cur.cleanItems then
                    for _, entry in ipairs(cur.cleanItems) do
                        if laundered <= 0 then break end
                        pcall(function() entry.item.m_flags = _bor(entry.flags, 0x04) end)
                        cur.stolen = cur.stolen + entry.count
                        laundered = laundered - entry.count
                    end
                end
            end
        end
    end

    local nextSnap = {}
    for res, cur in pairs(itemsByRes) do
        nextSnap[res] = { total = cur.total, stolen = cur.stolen }
    end
    M._state.invSnapshot = nextSnap
end

-- ============================================================================
-- Live Store Evaluation & UI Text Providers
-- ============================================================================

function M.CanSelectedCharacterSteal(info)
    if type(M._mockCanSteal) == "boolean" then
        return M._mockCanSteal
    end
    info = info or M._GetLiveStoreInfo()
    if not info or info.isFence or not info.nativeCanSteal then
        return false
    end

    local ss = _G.storeScreen
    local origFn = nil
    if type(ss) == "table" or type(ss) == "userdata" then
        local okO, fn = pcall(function()
            if ss._czstlWrapped then
                return ss._czstlOrigIsStealEnabled
            end
            return ss.IsStealEnabled
        end)
        if okO and _isCallable(fn) then origFn = fn end
    end

    local engineChecked = false
    if _isCallable(origFn) and ss ~= nil then
        local okE, enabled = pcall(origFn, ss)
        if okE then
            engineChecked = true
            local truthy = (enabled == true) or (type(enabled) == "number" and enabled ~= 0)
            if not truthy then
                return false
            end
        end
    end

    local thief = M._GetSelectedThiefSprite()
    if thief ~= nil then
        return M._GetSpritePickPockets(thief) > 0
    end
    if engineChecked then
        return true
    end
    if type(_G.EEex_Sprite_GetInPortrait) == "function" then
        return false
    end
    return true
end

function M.EvaluateOpenStore()
    if not M.IsEnabled() then return nil end
    local info = M._GetLiveStoreInfo()
    if not info then return nil end
    M._RegisterStoreInArea(info.storeKey)
    local tier = M.ClassifyStoreTier(info)
    local rec = M.GetStoreRecord(info.storeKey, tier)
    M._ApplyOrSyncDistrustMarkup(info, rec)

    local selected = M._GetSelectedStoreRows()
    local multiSelected = (#selected > 1)
    local singleRow = (#selected == 1) and selected[1].row or nil
    if singleRow and (tonumber(singleRow.amountSelected) or 1) > 1 then
        multiSelected = true
        singleRow = nil
    end

    local canCharacterSteal = M.CanSelectedCharacterSteal(info)
    local calc = nil
    local bundlePrice = 0
    local bundleWeight = 0
    local itemLabel = ""
    if canCharacterSteal and singleRow and not info.isFence and rec.fine == 0 then
        local res = _norm(singleRow.item.res)
        local meta = M.GetItemMeta(res)
        local bundleCnt = M._BundleCountForStoreRow(singleRow)
        bundlePrice = meta.price * bundleCnt
        bundleWeight = meta.weight * bundleCnt
        itemLabel = tostring(singleRow.label or res)

        local thief = M._GetSelectedThiefSprite()
        local pp = M._GetSpritePickPockets(thief)
        local rep = M._GetPartyReputation()
        local shady = M.IsStoreShady(info.storeKey, info.isFence)
        local hasBag = M._PartyHasBagOfHolding()

        calc = M.ComputeStealChance({
            pickPockets = pp,
            reputation  = rep,
            isShady     = shady,
            tier        = tier,
            price       = bundlePrice,
            weight      = bundleWeight,
            hasBag      = hasBag,
            vigilance   = rec.vig,
        })
    end

    local stage, stageName, stageColor = M.GetVigilanceStage(rec.vig)
    return {
        info              = info,
        tier              = tier,
        tierName          = M.TIER_NAMES[tier],
        rec               = rec,
        stage             = stage,
        stageName         = stageName,
        stageColor        = stageColor,
        canCharacterSteal = canCharacterSteal,
        multiSelected     = multiSelected,
        singleRow         = singleRow,
        bundlePrice       = bundlePrice,
        itemLabel         = itemLabel,
        calc              = calc,
    }
end

function M.IsHudVisible()
    if not M.IsEnabled() or M._IsContainerOpen() then return false end
    local state = M.EvaluateOpenStore()
    if not state then return false end
    if state.info.isFence or state.rec.fine > 0 then
        return true
    end
    if state.canCharacterSteal then
        return true
    end
    return tonumber(state.rec.distrust) == 1
end

function M.GetHudTierText()
    local state = M.EvaluateOpenStore()
    if not state then return "" end
    if state.rec.fine > 0 then
        return "^0xFF4444FFBANNED^-"
    end
    if state.info.isFence then
        return "^0xFFFFCC44UNDERWORLD FENCE^-"
    end
    if not state.canCharacterSteal then
        return ""
    end
    local bag = (state.calc and state.calc.bagSaved) and " [Bag]" or ""
    return "^0xFF82BEDF" .. state.tierName .. bag .. "^-"
end

function M.GetHudStatusText()
    local state = M.EvaluateOpenStore()
    if not state then return "" end
    local rec = state.rec
    if rec.fine > 0 then
        return string.format("^0xFF4444FFPay %d Gold Fine\nto Trade Again^-", rec.fine)
    end
    if state.info.isFence then
        return string.format("^0xFF44CCFF-%d%% on Stolen Goods^-\nNo Stealing Here", M.GetFenceCommissionPct())
    end
    local exact = M.IsShowExactNumbers()
    if not state.canCharacterSteal then
        if tonumber(rec.distrust) == 1 then
            if exact then
                return string.format("%s%s (%d/100)^-\n+10%% Buy Prices", state.stageColor, state.stageName, rec.vig)
            end
            return "^0xFF55AAFFMerchant Wary^-\n+10% Buy Prices"
        end
        return ""
    end

    if rec.vig >= 100 then
        if exact then
            return string.format("%sLocked Down (100/100)^-\nStealing Unavailable", state.stageColor)
        end
        return string.format("%sLocked Down^-\nStealing Unavailable", state.stageColor)
    end
    if state.multiSelected or not state.calc then
        if exact then
            return string.format("%s%s (%d/100)^-\nSelect 1 Item to Steal", state.stageColor, state.stageName, rec.vig)
        end
        return string.format("%s%s^-\nSelect 1 Item to Steal", state.stageColor, state.stageName)
    end
    if exact then
        return string.format(
            "Steal: %s%d%%^- (+%d Alert)\n%s%s (%d/100)^-",
            state.calc.oddsColor,
            state.calc.chance,
            state.calc.vigGain,
            state.stageColor,
            state.stageName,
            rec.vig
        )
    end
    return string.format(
        "Steal: %s%s^-\n%s%s^-",
        state.calc.oddsColor,
        state.calc.oddsLabel,
        state.stageColor,
        state.stageName
    )
end

function M.IsFineButtonVisible()
    if not M.IsEnabled() or M._IsContainerOpen() then return false end
    local state = M.EvaluateOpenStore()
    return state ~= nil and state.rec.fine > 0
end

function M.IsFineButtonClickable()
    local state = M.EvaluateOpenStore()
    if not state or state.rec.fine <= 0 then return false end
    return M._GetPartyGold() >= state.rec.fine
end

function M.GetFineButtonText()
    local state = M.EvaluateOpenStore()
    if not state or state.rec.fine <= 0 then return "Pay Fine" end
    return string.format("Pay %d Gold", state.rec.fine)
end

function M.OnPayStoreBanFineClick()
    local state = M.EvaluateOpenStore()
    if not state or state.rec.fine <= 0 then return end
    local fine = state.rec.fine
    if M._GetPartyGold() < fine then return end
    M._AddPartyGold(-fine)
    state.rec.fine = 0
    M.SaveStoreRecord(state.info.storeKey, state.rec)
    if type(_G.Infinity_DisplayString) == "function" then
        pcall(_G.Infinity_DisplayString, string.format("[Merchant Vigilance] Paid %d Gold restitution to %s.", fine, state.info.displayName))
    end
    if _G.storeScreen and _G.storeScreen.UpdateBuySellPanel then
        pcall(function() _G.storeScreen:UpdateBuySellPanel() end)
    end
end

-- ============================================================================
-- Caught Consequences & Wide GUIERR6 Modal Callbacks
-- ============================================================================

local function _cleanItemLabel(lbl)
    if type(lbl) ~= "string" or lbl == "" then return "his wares" end
    return (lbl:gsub("%s*%(%d+%)%s*$", ""))
end

function M.ComputeCaughtFine(price)
    local p = math.max(0, tonumber(price) or 0)
    return _clamp(_round(p * 0.25), 100, 2500)
end

function M.GetCaughtTitle()
    return "Caught Red-Handed!"
end

function M.IsCaughtTwoButton()
    local cp = M._state.caughtPending
    if not cp then return false end
    return (not cp.minor) and M.CanAffordCaughtFine()
end

function M.GetCaughtBodyText()
    local cp = M._state.caughtPending
    if not cp then return "" end
    local itemName = _cleanItemLabel(cp.itemLabel)
    if cp.minor then
        return string.format(
            "^0xFF55AAFFSuspicious Fingers^-\n%s slams the counter lid down before you can snatch %s.\n\"Keep your hands where I can see them!\"",
            cp.storeName,
            itemName
        )
    end
    if M.CanAffordCaughtFine() then
        return string.format(
            "^0xFF4444FFCaught Red-Handed!^-\n%s catches you reaching for %s\nand locks the display cases.\n\"Pay %d Gold right now, or get out before I call the guards!\"",
            cp.storeName,
            itemName,
            cp.fine
        )
    end
    return string.format(
        "^0xFF4444FFCaught Red-Handed!^-\n%s catches you reaching for %s\nand locks the display cases.\n\"You can't cover %d Gold! Out before I call the guards!\"",
        cp.storeName,
        itemName,
        cp.fine
    )
end

function M.GetCaughtPayButtonText()
    local cp = M._state.caughtPending
    if not cp then return "Pay Gold" end
    return string.format("Pay %d Gold", cp.fine)
end

function M.CanAffordCaughtFine()
    local cp = M._state.caughtPending
    if not cp then return false end
    return M._GetPartyGold() >= cp.fine
end

function M.GetCaughtRefuseButtonText()
    local cp = M._state.caughtPending
    if not cp then return "Refuse" end
    return string.format("Refuse (-%d Reputation)", cp.repLoss)
end

function M.GetCaughtSingleButtonText()
    local cp = M._state.caughtPending
    if not cp then return "Done" end
    if cp.minor then return "Step Back" end
    return string.format("Leave (-%d Reputation)", cp.repLoss)
end

function M.OnCaughtSingleConfirm()
    local cp = M._state.caughtPending
    if not cp then
        if type(_G.Infinity_PopMenu) == "function" then
            pcall(_G.Infinity_PopMenu, "CZSTL_CAUGHT")
        end
        return
    end
    if cp.minor then
        M._state.caughtPending = nil
        if type(_G.Infinity_PopMenu) == "function" then
            pcall(_G.Infinity_PopMenu, "CZSTL_CAUGHT")
        end
    else
        M.OnCaughtRefuseAndLeave()
    end
end

function M.OnCaughtPayFine()
    local cp = M._state.caughtPending
    if not cp or M._GetPartyGold() < cp.fine then return end
    M._AddPartyGold(-cp.fine)
    local rec = M.GetStoreRecord(cp.storeKey, cp.tier)
    rec.fine = 0
    rec.vig = 100
    rec.distrust = 1
    M.SaveStoreRecord(cp.storeKey, rec)
    M._state.caughtPending = nil
    if type(_G.Infinity_PopMenu) == "function" then
        pcall(_G.Infinity_PopMenu, "CZSTL_CAUGHT")
    end
    if type(_G.Infinity_DisplayString) == "function" then
        pcall(_G.Infinity_DisplayString, string.format("[Merchant Vigilance] Paid %d Gold fine at %s. Stealing is now Locked Down.", cp.fine, cp.storeName))
    end
    if _G.storeScreen and _G.storeScreen.UpdateBuySellPanel then
        pcall(function() _G.storeScreen:UpdateBuySellPanel() end)
    end
end

function M.OnCaughtRefuseAndLeave()
    local cp = M._state.caughtPending
    if not cp then return end
    local rec = M.GetStoreRecord(cp.storeKey, cp.tier)
    rec.fine = cp.fine
    rec.vig = 100
    rec.distrust = 1
    M.SaveStoreRecord(cp.storeKey, rec)
    local repLoss = cp.repLoss
    local sName = cp.storeName
    local fine = cp.fine
    M._state.caughtPending = nil

    if type(_G.Infinity_PopMenu) == "function" then
        pcall(_G.Infinity_PopMenu, "CZSTL_CAUGHT")
    end
    local closedImmediately = false
    if _G.storeScreen and _G.storeScreen.OnMainDoneButtonClick then
        pcall(function() _G.storeScreen:OnMainDoneButtonClick() end)
        closedImmediately = not M._IsStoreScreenActive()
    end
    M._state.pendingCloseStore = not closedImmediately
    M._AdjustPartyReputation(-repLoss)
    if type(_G.Infinity_DisplayString) == "function" then
        pcall(_G.Infinity_DisplayString, string.format("[Merchant Vigilance] Refused %d Gold fine at %s (-%d Reputation, barred until paid).", fine, sName, repLoss))
    end
end

function M._HandleStealFailure(state, roll)
    local info = state.info
    local rec = state.rec
    local tier = state.tier
    local price = state.bundlePrice
    local itemLabel = (state.itemLabel ~= "") and state.itemLabel or "merchandise"

    if type(_G.Infinity_PlaySound) == "function" then
        pcall(_G.Infinity_PlaySound, "EFF_M10")
    end

    local selected = M._GetSelectedStoreRows()
    for _, sel in ipairs(selected) do
        sel.row.highlight = 0
        if _G.storeScreen and _G.storeScreen.SelectStoreItem then
            pcall(function() _G.storeScreen:SelectStoreItem(sel.index - 1, false) end)
        end
    end

    local customHandler = M.CaughtHandlers[info.storeKey]
    if _isCallable(customHandler) then
        local okH, handled = pcall(customHandler, {
            storeKey = info.storeKey,
            tier     = tier,
            price    = price,
            roll     = roll,
            chance   = state.calc and state.calc.chance or 1,
            record   = rec,
        })
        if okH and handled then return end
    end

    local wasMajor = (rec.vig >= 60) or (price >= 2500)
    rec.distrust = 1
    M._BumpAreaNeighbors(info.storeKey, 10, 45)

    if not wasMajor then
        rec.vig = _clamp(rec.vig + 35, rec.permFloor, 99)
        M.SaveStoreRecord(info.storeKey, rec)
        M._ApplyOrSyncDistrustMarkup(info, rec)
        M._state.caughtPending = {
            minor     = true,
            storeKey  = info.storeKey,
            storeName = info.displayName,
            itemLabel = itemLabel,
            fine      = 0,
            repLoss   = 0,
            tier      = tier,
        }
        if type(_G.Infinity_DisplayString) == "function" then
            local _, stName = M.GetVigilanceStage(rec.vig)
            if M.IsShowExactNumbers() then
                pcall(_G.Infinity_DisplayString, string.format(
                    "[Steal Failed] Caught by %s (rolled %d > %d%%) - %s (%d/100, +10%% prices).",
                    info.displayName, roll, state.calc and state.calc.chance or 1, stName, rec.vig
                ))
            else
                pcall(_G.Infinity_DisplayString, string.format(
                    "[Steal Failed] Caught by %s - %s (+10%% prices).",
                    info.displayName, stName
                ))
            end
        end
        -- UpdateBuySellPanel MUST run before pushing any modal menu (Baldur.exe 2.7.3.0 0xC0000005 guard).
        if _G.storeScreen and _G.storeScreen.UpdateBuySellPanel then
            pcall(function() _G.storeScreen:UpdateBuySellPanel() end)
        end
        if type(_G.Infinity_PushMenu) == "function" and M._state.menuLoaded then
            pcall(_G.Infinity_PushMenu, "CZSTL_CAUGHT")
        elseif type(_G.popupInfo) == "function" then
            pcall(_G.popupInfo, M.GetCaughtBodyText())
            M._state.caughtPending = nil
        end
    else
        rec.stolenGP = math.max(rec.stolenGP, M.GetTierMaxLoss(tier))
        rec.vig = 100
        M.SaveStoreRecord(info.storeKey, rec)
        M._ApplyOrSyncDistrustMarkup(info, rec)

        local fine = M.ComputeCaughtFine(price)
        local repLoss = (tier >= 4) and 2 or 1
        M._state.caughtPending = {
            minor     = false,
            storeKey  = info.storeKey,
            storeName = info.displayName,
            itemLabel = itemLabel,
            fine      = fine,
            repLoss   = repLoss,
            tier      = tier,
        }
        if type(_G.Infinity_DisplayString) == "function" then
            if M.IsShowExactNumbers() then
                pcall(_G.Infinity_DisplayString, string.format(
                    "[Steal Failed] Caught red-handed at %s (rolled %d > %d%%)! Shop Locked Down (100/100).",
                    info.displayName, roll, state.calc and state.calc.chance or 1
                ))
            else
                pcall(_G.Infinity_DisplayString, string.format(
                    "[Steal Failed] Caught red-handed at %s! Shop Locked Down.",
                    info.displayName
                ))
            end
        end
        -- UpdateBuySellPanel MUST run before pushing any modal menu (Baldur.exe 2.7.3.0 0xC0000005 guard).
        if _G.storeScreen and _G.storeScreen.UpdateBuySellPanel then
            pcall(function() _G.storeScreen:UpdateBuySellPanel() end)
        end
        if type(_G.Infinity_PushMenu) == "function" and M._state.menuLoaded then
            pcall(_G.Infinity_PushMenu, "CZSTL_CAUGHT")
        elseif type(_G.popup2Button) == "function" then
            _G.uiStrings = _G.uiStrings or {}
            _G.uiStrings.CZSTL_PAY_BTN = M.GetCaughtPayButtonText()
            _G.uiStrings.CZSTL_REFUSE_BTN = M.GetCaughtRefuseButtonText()
            if M.CanAffordCaughtFine() then
                pcall(_G.popup2Button, M.GetCaughtBodyText(), "CZSTL_PAY_BTN", M.OnCaughtPayFine, "CZSTL_REFUSE_BTN", M.OnCaughtRefuseAndLeave)
            else
                if type(_G.popupInfo) == "function" then
                    pcall(_G.popupInfo, M.GetCaughtBodyText())
                end
                M.OnCaughtRefuseAndLeave()
            end
        end
    end
end

-- ============================================================================
-- Native Store Transfer Execution & storeScreen Method Wrappers
-- ============================================================================

function M._ExecuteGuaranteedNativeSteal(origStealClick, selfScreen, info, thief)
    local cStore = info.cStore
    local savedDiff, savedPP
    local storePtr, spritePtr

    pcall(function()
        if cStore then
            local hdr = cStore.m_header or cStore
            if hdr.m_nStealDifficulty ~= nil then
                savedDiff = hdr.m_nStealDifficulty
                hdr.m_nStealDifficulty = 0
            elseif type(_G.EEex_UDToPtr) == "function" and type(_G.EEex_ReadU16) == "function" then
                storePtr = _G.EEex_UDToPtr(cStore)
                if storePtr and storePtr ~= 0 then
                    savedDiff = _G.EEex_ReadU16(storePtr + 0x20)
                    _G.EEex_WriteU16(storePtr + 0x20, 0)
                end
            end
        end
        if thief then
            if thief.m_derivedStats and thief.m_derivedStats.m_nPickPocket ~= nil then
                savedPP = thief.m_derivedStats.m_nPickPocket
                thief.m_derivedStats.m_nPickPocket = 250
            elseif type(_G.EEex_UDToPtr) == "function" and type(_G.EEex_ReadS16) == "function" then
                spritePtr = _G.EEex_UDToPtr(thief)
                if spritePtr and spritePtr ~= 0 then
                    savedPP = _G.EEex_ReadS16(spritePtr + 0x115C)
                    _G.EEex_WriteU16(spritePtr + 0x115C, 250)
                end
            end
        end
    end)

    local okCall, res = pcall(origStealClick, selfScreen)

    pcall(function()
        if savedDiff ~= nil then
            local hdr = cStore and (cStore.m_header or cStore)
            if hdr and hdr.m_nStealDifficulty ~= nil then
                hdr.m_nStealDifficulty = savedDiff
            elseif storePtr and type(_G.EEex_WriteU16) == "function" then
                _G.EEex_WriteU16(storePtr + 0x20, savedDiff)
            end
        end
        if savedPP ~= nil then
            if thief and thief.m_derivedStats and thief.m_derivedStats.m_nPickPocket ~= nil then
                thief.m_derivedStats.m_nPickPocket = savedPP
            elseif spritePtr and type(_G.EEex_WriteU16) == "function" then
                _G.EEex_WriteU16(spritePtr + 0x115C, savedPP % 65536)
            end
        end
    end)

    return okCall, res
end

function M.PerformStealAttempt(origStealClick, selfScreen)
    local state = M.EvaluateOpenStore()
    if not state or not state.canCharacterSteal or state.info.isFence or state.rec.fine > 0 or state.rec.vig >= 100 or not state.calc then
        return false
    end
    local chance = state.calc.chance
    local roll = _isCallable(M._rngOverride) and M._rngOverride() or math.random(1, 100)

    if roll <= chance then
        local thief = M._GetSelectedThiefSprite()
        M._ExecuteGuaranteedNativeSteal(origStealClick, selfScreen, state.info, thief)

        local stillSelected = M._GetSelectedStoreRows()
        if #stillSelected == 0 then
            local rec = state.rec
            rec.stolenGP = rec.stolenGP + state.bundlePrice
            local newFloor = M.ComputePermanentFloor(rec.stolenGP, state.tier)
            rec.vig = _clamp(math.max(newFloor, rec.vig + state.calc.vigGain), 0, 100)
            rec.coolStep = M.RefreshXpCooldown()
            M.SaveStoreRecord(state.info.storeKey, rec)
            M.ScanAndProtectPartyStacks(true)

            local _, stName = M.GetVigilanceStage(rec.vig)
            if type(_G.Infinity_DisplayString) == "function" then
                if M.IsShowExactNumbers() then
                    pcall(_G.Infinity_DisplayString, string.format(
                        "[Steal] Success (rolled %d <= %d%%, +%d Alert) - %s vigilance: %s (%d/100).",
                        roll, chance, state.calc.vigGain, state.info.displayName, stName, rec.vig
                    ))
                else
                    local stolenName = (state.itemLabel ~= "") and _cleanItemLabel(state.itemLabel) or "merchandise"
                    pcall(_G.Infinity_DisplayString, string.format(
                        "[Steal] Quietly lifted %s - %s vigilance: %s.",
                        stolenName, state.info.displayName, stName
                    ))
                end
            end
            M.SyncGroupItems()
            return true
        end
        return false
    else
        M._HandleStealFailure(state, roll)
        return false
    end
end

function M.WrapStoreUI()
    pcall(function()
        local ss = _G.storeScreen
        if type(ss) ~= "table" and type(ss) ~= "userdata" then return end
        local target = ss
        if type(ss) == "userdata" then
            local mt = getmetatable(ss)
            if type(mt) ~= "table" then return end
            local idx = rawget(mt, "__index")
            target = (type(idx) == "table") and idx or mt
        end
        if target._czstlWrapped then return end

        local origIsStealEnabled      = target.IsStealEnabled
        local origIsStealClickable    = target.IsStealItemButtonClickable
        local origOnStealClick        = target.OnStealItemButtonClick
        local origIsBuyClickable      = target.IsBuyItemButtonClickable
        local origOnBuyClick          = target.OnBuyItemButtonClick
        local origIsSellClickable     = target.IsSellItemButtonClickable
        local origOnSellClick         = target.OnSellItemButtonClick
        local origIsIdentifyClickable = target.IsIdentifyItemButtonClickable
        local origGetGroupCost        = target.GetGroupCost
        local origUpdateBuySell       = target.UpdateBuySellPanel
        local origSelectGroupItem     = target.SelectGroupItem
        local origOnMainDone          = target.OnMainDoneButtonClick

        if origIsStealEnabled then
            target._czstlOrigIsStealEnabled = origIsStealEnabled
            target.IsStealEnabled = function(self, ...)
                if not M.IsEnabled() or M._IsContainerOpen() then
                    return origIsStealEnabled(self, ...)
                end
                local info = M._GetLiveStoreInfo()
                if info and (info.isFence or M.GetStoreRecord(info.storeKey, M.ClassifyStoreTier(info)).fine > 0) then
                    return false
                end
                return origIsStealEnabled(self, ...)
            end
        end

        if origIsStealClickable then
            target.IsStealItemButtonClickable = function(self, ...)
                local base = origIsStealClickable(self, ...)
                if not M.IsEnabled() or not base or M._IsContainerOpen() then return base end
                local state = M.EvaluateOpenStore()
                if not state then return base end
                if state.info.isFence or state.rec.fine > 0 or state.rec.vig >= 100 or not state.canCharacterSteal then
                    return false
                end
                if state.multiSelected or not state.calc then
                    return false
                end
                return true
            end
        end

        if origOnStealClick then
            target.OnStealItemButtonClick = function(self, ...)
                if not M.IsEnabled() or M._IsContainerOpen() then
                    return origOnStealClick(self, ...)
                end
                M.PerformStealAttempt(origOnStealClick, self)
            end
        end

        if origIsBuyClickable then
            target.IsBuyItemButtonClickable = function(self, ...)
                if M.IsEnabled() and not M._IsContainerOpen() then
                    local state = M.EvaluateOpenStore()
                    if state and state.rec.fine > 0 then return false end
                end
                return origIsBuyClickable(self, ...)
            end
        end

        if origOnBuyClick then
            target.OnBuyItemButtonClick = function(self, ...)
                if not M.IsEnabled() or M._IsContainerOpen() then
                    return origOnBuyClick(self, ...)
                end
                local state = M.EvaluateOpenStore()
                if state and state.rec.fine > 0 then return end
                local goldBefore = M._GetPartyGold()
                local r = origOnBuyClick(self, ...)
                local spent = math.max(0, goldBefore - M._GetPartyGold())
                if state and spent > 0 and state.rec.vig > state.rec.permFloor and state.rec.vig < 100 then
                    local unit = ((M._GetPlayer1XP() or 0) < 161000) and 500 or 2000
                    local totalSpend = (state.rec.buyRem or 0) + spent
                    local drops = math.floor(totalSpend / unit)
                    state.rec.buyRem = totalSpend % unit
                    if drops > 0 then
                        state.rec.vig = math.max(state.rec.permFloor, state.rec.vig - drops * 3)
                        M.SaveStoreRecord(state.info.storeKey, state.rec)
                    end
                end
                M.SyncGroupItems()
                M.ScanAndProtectPartyStacks(true)
                return r
            end
        end

        if origIsSellClickable then
            target.IsSellItemButtonClickable = function(self, ...)
                if M.IsEnabled() and not M._IsContainerOpen() then
                    local state = M.EvaluateOpenStore()
                    if state and state.rec.fine > 0 then return false end
                end
                return origIsSellClickable(self, ...)
            end
        end

        if origGetGroupCost then
            target.GetGroupCost = function(self, ...)
                local baseCost = origGetGroupCost(self, ...)
                if not M.IsEnabled() or M._IsContainerOpen() then return baseCost end
                local cut = tonumber(M._state.groupFenceCutDelta) or 0
                if cut > 0 and type(baseCost) == "number" and baseCost > 0 then
                    return math.max(1, baseCost - cut)
                end
                return baseCost
            end
        end

        if origOnSellClick then
            target.OnSellItemButtonClick = function(self, ...)
                if not M.IsEnabled() or M._IsContainerOpen() then
                    return origOnSellClick(self, ...)
                end
                local state = M.EvaluateOpenStore()
                if state and state.rec.fine > 0 then return end
                M.SyncGroupItems()
                local cut = tonumber(M._state.groupFenceCutDelta) or 0
                local goldBefore = M._GetPartyGold()
                local r = origOnSellClick(self, ...)
                local goldAfter = M._GetPartyGold()
                if state and state.info.isFence and cut > 0 and goldAfter > goldBefore then
                    local actualCut = math.min(cut, goldAfter - goldBefore - 1)
                    if actualCut > 0 then
                        M._AddPartyGold(-actualCut)
                    end
                end
                M._state.groupFenceCutDelta = 0
                M.SyncGroupItems()
                M.ScanAndProtectPartyStacks(true)
                return r
            end
        end

        if origIsIdentifyClickable then
            target.IsIdentifyItemButtonClickable = function(self, ...)
                if M.IsEnabled() and not M._IsContainerOpen() then
                    local state = M.EvaluateOpenStore()
                    if state and state.rec.fine > 0 then return false end
                end
                return origIsIdentifyClickable(self, ...)
            end
        end

        local function _guardBannedService(origFn)
            if not origFn then return nil end
            return function(self, ...)
                if M.IsEnabled() and not M._IsContainerOpen() then
                    local state = M.EvaluateOpenStore()
                    if state and state.rec.fine > 0 then
                        if type(_G.popupInfo) == "function" then
                            pcall(_G.popupInfo, string.format(
                                "%s refuses you service until you settle your %d Gold fine at the Buy/Sell counter.",
                                state.info.displayName, state.rec.fine
                            ))
                        end
                        return
                    end
                end
                return origFn(self, ...)
            end
        end

        target.OnRentRoomButtonClick = _guardBannedService(target.OnRentRoomButtonClick) or target.OnRentRoomButtonClick
        target.OnBuyDrinkButtonClick = _guardBannedService(target.OnBuyDrinkButtonClick) or target.OnBuyDrinkButtonClick
        target.OnBuySpellButtonClick = _guardBannedService(target.OnBuySpellButtonClick) or target.OnBuySpellButtonClick

        if origSelectGroupItem then
            target.SelectGroupItem = function(self, ...)
                local r = origSelectGroupItem(self, ...)
                if M.IsEnabled() and not M._IsContainerOpen() then
                    M.SyncGroupItems()
                end
                return r
            end
        end

        if origUpdateBuySell then
            target.UpdateBuySellPanel = function(self, ...)
                if M.IsEnabled() and not M._IsContainerOpen() then
                    local info = M._GetLiveStoreInfo()
                    if info then
                        local tier = M.ClassifyStoreTier(info)
                        local rec = M.GetStoreRecord(info.storeKey, tier)
                        M._ApplyOrSyncDistrustMarkup(info, rec)
                    end
                end
                local r = origUpdateBuySell(self, ...)
                if M.IsEnabled() and not M._IsContainerOpen() then
                    M.SyncGroupItems()
                end
                return r
            end
        end

        if origOnMainDone then
            target.OnMainDoneButtonClick = function(self, ...)
                M._RestoreMarkupIfApplied()
                return origOnMainDone(self, ...)
            end
        end

        target._czstlWrapped = true
    end)
end

-- ============================================================================
-- Skin-Safe UI Injection into STORE_BUYSELL (BG:EE, SoD, BG2:EE, EET, IWD:EE)
-- ============================================================================

local function _eachMenuItem(menu)
    local item = menu and menu.items
    return function()
        local cur = item
        if cur then item = item.next end
        return cur
    end
end

local function _overlaps(ax, ay, aw, ah, bx, by, bw, bh)
    return ax < bx + bw and ax + aw > bx and ay < by + bh and ay + ah > by
end

local function _safeNumField(obj, field)
    local ok, v = pcall(function() return obj[field] end)
    if ok then return tonumber(v) end
    return nil
end

function M._IsStandardChooserLayout(buySell, chooser, doneBtn)
    if not buySell or not chooser or not doneBtn or not doneBtn.area then return false end
    local bw = _safeNumField(buySell, "width") or 0
    local cw = _safeNumField(chooser, "width") or 0
    local dy = tonumber(doneBtn.area.y) or 0
    if bw > 900 or (bw > 0 and bw < 800) or cw > 900 or dy < 620 then
        return false
    end
    return true
end

function M.InjectStoreWidgets()
    if M._state.menuInjected then return end
    pcall(function()
        if type(_G.EEex_Menu_LoadFile) ~= "function"
            or type(_G.EEex_Menu_Find) ~= "function"
            or type(_G.EEex_Menu_InjectTemplateInstance) ~= "function" then
            return
        end
        _G.EEex_Menu_LoadFile("CZSTL")
        M._state.menuLoaded = true

        local menu = _G.EEex_Menu_Find("STORE_BUYSELL")
        if not menu then return end

        local function _actionDump(it)
            if type(_G.EEex_Menu_GetItemFunction) ~= "function" or type(string.dump) ~= "function" then
                return ""
            end
            local okF, fn = pcall(_G.EEex_Menu_GetItemFunction, it.reference_action)
            if not okF or type(fn) ~= "function" then return "" end
            local okD, dmp = pcall(string.dump, fn)
            return (okD and type(dmp) == "string") and dmp or ""
        end

        local uis = type(_G.uiStrings) == "table" and _G.uiStrings or {}
        local stealBtn, buyBtn, sellBtn, closeBagBtn = nil, nil, nil, nil
        for item in _eachMenuItem(menu) do
            if _G.uiItemType and item.type == _G.uiItemType.ITEM_BUTTON then
                local matched = false
                local dmp = _actionDump(item)
                if dmp ~= "" then
                    if dmp:find("OnStealItemButtonClick", 1, true) then
                        stealBtn = item; matched = true
                    elseif dmp:find("OnCloseBagButtonClick", 1, true) then
                        closeBagBtn = item; matched = true
                    elseif dmp:find("OnBuyItemButtonClick", 1, true) then
                        buyBtn = item; matched = true
                    elseif dmp:find("OnSellItemButtonClick", 1, true) then
                        sellBtn = item; matched = true
                    end
                end
                if not matched then
                    local okTxt, txt = pcall(_G.EEex_Menu_GetItemVariant, item.text)
                    if okTxt and type(txt) == "string" and txt ~= "" then
                        if txt == "STEAL_BUTTON" or (uis.STEAL_BUTTON and txt == uis.STEAL_BUTTON) then
                            stealBtn = item; matched = true
                        elseif txt == "CLOSE_CONTAINER_BUTTON" or (uis.CLOSE_CONTAINER_BUTTON and txt == uis.CLOSE_CONTAINER_BUTTON) then
                            closeBagBtn = item; matched = true
                        elseif txt == "BUY_BUTTON" or (uis.BUY_BUTTON and txt == uis.BUY_BUTTON) then
                            buyBtn = item; matched = true
                        elseif txt == "SELL_BUTTON" or (uis.SELL_BUTTON and txt == uis.SELL_BUTTON) then
                            sellBtn = item; matched = true
                        end
                    end
                end
                local a = item.area
                if not matched and a and a.y >= 500 and a.y <= 565 and a.w >= 140 then
                    if a.x >= 40 and a.x <= 260 and not buyBtn then
                        buyBtn = item
                    elseif a.x >= 280 and a.x <= 405 and not stealBtn then
                        stealBtn = item
                    elseif a.x >= 415 and a.x <= 635 and not sellBtn then
                        sellBtn = item
                    elseif a.x >= 636 and a.x <= 680 and not closeBagBtn then
                        closeBagBtn = item
                    end
                end
            end
        end
        if not stealBtn or not stealBtn.area then return end

        -- Stock IWD:EE UI.MENU left STEAL_BUTTON at (360, 532, 201, 43) overlapping BUY (218, 539)
        -- and SELL (430, 539), while CLOSE_CONTAINER_BUTTON sits cleanly at (644, 539, 200, 42)
        -- and is only visible when a container/bag is open (mutually exclusive with STEAL_BUTTON).
        if closeBagBtn and closeBagBtn.area then
            local overlapsBuy  = buyBtn and buyBtn.area and _overlaps(stealBtn.area.x, stealBtn.area.y, stealBtn.area.w, stealBtn.area.h, buyBtn.area.x, buyBtn.area.y, buyBtn.area.w, buyBtn.area.h)
            local overlapsSell = sellBtn and sellBtn.area and _overlaps(stealBtn.area.x, stealBtn.area.y, stealBtn.area.w, stealBtn.area.h, sellBtn.area.x, sellBtn.area.y, sellBtn.area.w, sellBtn.area.h)
            if overlapsBuy or overlapsSell then
                stealBtn.area.x = closeBagBtn.area.x
                stealBtn.area.y = closeBagBtn.area.y
                stealBtn.area.w = closeBagBtn.area.w
                stealBtn.area.h = closeBagBtn.area.h
            end
        end

        local bx, by, bw, bh = stealBtn.area.x, stealBtn.area.y, stealBtn.area.w, stealBtn.area.h
        M._state.stealButtonArea = { x = bx, y = by, w = bw, h = bh }

        if type(_G.EEex_Menu_GetItem) ~= "function" or type(_G.EEex_Menu_CreateTemplateFromCopy) ~= "function" then
            return
        end

        local fineProto = _G.EEex_Menu_GetItem("CZSTL_PROTO_FineButton")
        if not fineProto then return end
        _G.EEex_Menu_CreateTemplateFromCopy("STORE_BUYSELL", "CZSTL_FineButton", fineProto)

        local fineBtn = _G.EEex_Menu_InjectTemplateInstance("STORE_BUYSELL", "CZSTL_FineButton", 1, bx, by, bw, bh)
        if fineBtn and stealBtn.bam then
            pcall(function()
                fineBtn.bam.resref = stealBtn.bam.resref
                fineBtn.bam.sequence = stealBtn.bam.sequence
                fineBtn.bam.scaletoclip = stealBtn.bam.scaletoclip
                fineBtn.pad.x, fineBtn.pad.y, fineBtn.pad.w, fineBtn.pad.h =
                    stealBtn.pad.x, stealBtn.pad.y, stealBtn.pad.w, stealBtn.pad.h
            end)
        end

        -- Engraved stone-well labels inject ONLY on standard Default/IWD STORE_CHOOSER geometry;
        -- custom skins (Lefreut, Infinity UI++, etc.) stay uncluttered while keeping FineButton & CZSTL_CAUGHT.
        local chooser = _G.EEex_Menu_Find("STORE_CHOOSER")
        if chooser then
            local doneBtn = nil
            local iconMaxX = 390
            for item in _eachMenuItem(chooser) do
                if _G.uiItemType and item.type == _G.uiItemType.ITEM_BUTTON then
                    local isDone = false
                    local dmp = _actionDump(item)
                    if dmp ~= "" and dmp:find("OnMainDoneButtonClick", 1, true) then
                        isDone = true
                    elseif type(_G.EEex_Menu_GetItemVariant) == "function" then
                        local okTxt, txt = pcall(_G.EEex_Menu_GetItemVariant, item.text)
                        if okTxt and type(txt) == "string" and (txt == "DONE_BUTTON" or (uis.DONE_BUTTON and txt == uis.DONE_BUTTON)) then
                            isDone = true
                        end
                    end
                    if isDone then
                        doneBtn = item
                    elseif item.area and item.area.x and item.area.x < 450 and item.area.w and (item.area.x + item.area.w) > iconMaxX then
                        iconMaxX = math.max(iconMaxX, item.area.x + item.area.w + 4)
                    end
                end
            end

            if M._IsStandardChooserLayout(menu, chooser, doneBtn) then
                local tierProto = _G.EEex_Menu_GetItem("CZSTL_PROTO_TierBadge")
                local wellProto = _G.EEex_Menu_GetItem("CZSTL_PROTO_StatusWell")
                if tierProto and wellProto then
                    local dx, dy, dw = doneBtn.area.x, doneBtn.area.y, doneBtn.area.w
                    _G.EEex_Menu_CreateTemplateFromCopy("STORE_CHOOSER", "CZSTL_TierBadge", tierProto)
                    _G.EEex_Menu_InjectTemplateInstance("STORE_CHOOSER", "CZSTL_TierBadge", 1, dx, dy - 50, dw, 42)

                    local wellX = math.max(396, iconMaxX)
                    local wellW = (dx - 16) - wellX
                    if wellW >= 180 then
                        _G.EEex_Menu_CreateTemplateFromCopy("STORE_CHOOSER", "CZSTL_StatusWell", wellProto)
                        _G.EEex_Menu_InjectTemplateInstance("STORE_CHOOSER", "CZSTL_StatusWell", 1, wellX, dy - 42, wellW, 68)
                    end
                end
            end
        end

        -- Adapt wide GUIERR6 CZSTL_CAUGHT buttons to custom UI skins (e.g. Infinity UI++ rgdmbut1, IWD GUIBUTNT)
        local caughtMenu = _G.EEex_Menu_Find("CZSTL_CAUGHT")
        if caughtMenu and stealBtn.bam then
            pcall(function()
                local stealRes = nil
                if type(_G.EEex_Menu_GetItemVariant) == "function" then
                    local okR, r = pcall(_G.EEex_Menu_GetItemVariant, stealBtn.bam.resref)
                    if okR and type(r) == "string" then stealRes = r end
                end
                local useCustomBam = stealRes ~= nil and stealRes ~= "" and not stealRes:find("^GUIOST")
                local srcBam = nil
                if useCustomBam then
                    for _, srcName in ipairs({"POPUP_TWOBUTTON", "QuitMenu", "WORLD_DEATH"}) do
                        local sm = _G.EEex_Menu_Find(srcName)
                        if sm then
                            for si in _eachMenuItem(sm) do
                                if _G.uiItemType and si.type == _G.uiItemType.ITEM_BUTTON and si.bam then
                                    srcBam = si.bam
                                    break
                                end
                            end
                        end
                        if srcBam then break end
                    end
                    if not srcBam then srcBam = stealBtn.bam end
                end
                for cItem in _eachMenuItem(caughtMenu) do
                    if _G.uiItemType and cItem.type == _G.uiItemType.ITEM_BUTTON and cItem.bam then
                        if srcBam then
                            cItem.bam.resref = srcBam.resref
                        end
                        cItem.bam.sequence = 0
                        cItem.bam.scaletoclip = 1
                    end
                end
            end)
        end

        M._state.menuInjected = true
    end)
end

function M._PopulateUiStrings()
    _G.uiStrings = _G.uiStrings or {}
    local strings = {
        CZSTL_Tab = "Store & Fence",
        CZSTL_Enabled = "Merchant Vigilance & Fence Economy",
        CZSTL_Enabled_Desc = "Dynamic shop stealing & fence economy: store security tiers I-IV, item value & bulk difficulty (mitigated by Bags of Holding), 4 visible vigilance stages with persistent memory, stack-laundering protection, fence commission, and no-reload-safe consequences when caught.",
        CZSTL_ShowExactNumbers = "Show Exact Steal Numbers",
        CZSTL_ShowExactNumbers_Desc = "Transparency / testing mode: display exact steal percentages, merchant alert gain (+Alert), raw 0-100 vigilance scores, and dice rolls in the combat log. Leave off for immersive word-based risk tiers.",
    }
    for k, v in pairs(strings) do
        if _G.uiStrings[k] == nil or _G.uiStrings[k] == k then
            _G.uiStrings[k] = v
        end
    end
    if type(_G.EEex_Options_Private_Tabs) == "table" and #_G.EEex_Options_Private_Tabs > 1
        and type(_G.EEex_Utility_AlphanumericSortTable) == "function"
        and type(_G.getUiString) == "function" then
        pcall(function()
            _G.EEex_Utility_AlphanumericSortTable(_G.EEex_Options_Private_Tabs, function(tab)
                return _G.getUiString(tab.label)
            end)
            if type(_G.EEex_Options_Private_SpecialSortTabs) == "function" then
                _G.EEex_Options_Private_SpecialSortTabs()
            end
        end)
    end
end

function M.RegisterOptions()
    if M._state.optionsRegistered then return end
    M.IsEnabled()
    M.IsShowExactNumbers()
    pcall(function()
        if not (_G.EEex_Options_AddTab and _G.EEex_Options_Register and _G.EEex_Options_Option
            and _G.EEex_Options_DisplayEntry and _G.EEex_Options_ToggleType
            and _G.EEex_Options_ToggleWidget and _G.EEex_Options_ClampedAccessor
            and _G.EEex_Options_Private_Storage) then
            return
        end
        M._PopulateUiStrings()

        local Storage = {}
        Storage.__index = Storage
        setmetatable(Storage, _G.EEex_Options_Private_Storage)
        function Storage:read() return M.IsEnabled() and 1 or 0 end
        function Storage:write(_, v)
            local want = (v == true or tonumber(v) == 1) and 1 or 0
            if (M.IsEnabled() and 1 or 0) == want then return end
            M.SetEnabled(want)
        end
        Storage.new = function(o) o = o or {}; setmetatable(o, Storage); return o end

        _G.EEex_Options_Register("CZSTL_Enabled", _G.EEex_Options_Option.new({
            ["default"]  = 1,
            ["type"]     = _G.EEex_Options_ToggleType.new(),
            ["accessor"] = _G.EEex_Options_ClampedAccessor.new({ ["min"] = 0, ["max"] = 1 }),
            ["storage"]  = Storage.new(),
        }))

        local ExactStorage = {}
        ExactStorage.__index = ExactStorage
        setmetatable(ExactStorage, _G.EEex_Options_Private_Storage)
        function ExactStorage:read() return M.IsShowExactNumbers() and 1 or 0 end
        function ExactStorage:write(_, v)
            local want = (v == true or tonumber(v) == 1) and 1 or 0
            if (M.IsShowExactNumbers() and 1 or 0) == want then return end
            M.SetShowExactNumbers(want)
        end
        ExactStorage.new = function(o) o = o or {}; setmetatable(o, ExactStorage); return o end

        _G.EEex_Options_Register("CZSTL_ShowExactNumbers", _G.EEex_Options_Option.new({
            ["default"]  = 0,
            ["type"]     = _G.EEex_Options_ToggleType.new(),
            ["accessor"] = _G.EEex_Options_ClampedAccessor.new({ ["min"] = 0, ["max"] = 1 }),
            ["storage"]  = ExactStorage.new(),
        }))

        local enabledWidgetOpts = nil
        if type(_G.CBRCHM) == "table" and type(_G.CBRCHM.MakePurityToggleWarning) == "function" then
            enabledWidgetOpts = {
                ["toggleWarning"] = _G.CBRCHM.MakePurityToggleWarning("StoreVigilance", function()
                    local opt = type(_G.EEex_Options_Get) == "function" and _G.EEex_Options_Get("CZSTL_Enabled") or nil
                    if opt and opt._getWorkingValue then
                        return opt:_getWorkingValue()
                    end
                    return M.IsEnabled() and 1 or 0
                end),
            }
        end
        _G.EEex_Options_AddTab("CZSTL_Tab", function()
            return {
                {
                    _G.EEex_Options_DisplayEntry.new({
                        ["optionID"]    = "CZSTL_Enabled",
                        ["label"]       = "CZSTL_Enabled",
                        ["description"] = "CZSTL_Enabled_Desc",
                        ["widget"]      = _G.EEex_Options_ToggleWidget.new(enabledWidgetOpts),
                    }),
                    _G.EEex_Options_DisplayEntry.new({
                        ["optionID"]    = "CZSTL_ShowExactNumbers",
                        ["label"]       = "CZSTL_ShowExactNumbers",
                        ["description"] = "CZSTL_ShowExactNumbers_Desc",
                        ["widget"]      = _G.EEex_Options_ToggleWidget.new(),
                    }),
                },
            }
        end)

        if type(_G.EEex_Options_Get) == "function" then
            for _, id in ipairs({ "CZSTL_Enabled", "CZSTL_ShowExactNumbers" }) do
                local opt = _G.EEex_Options_Get(id)
                if opt and opt._read and opt._set then
                    opt:_set(opt:_read(), true)
                end
            end
        end
        if not M._state.translationHooked and type(_G.EEex_Menu_AddTranslationLoadedListener) == "function" then
            M._state.translationHooked = true
            _G.EEex_Menu_AddTranslationLoadedListener(function()
                M._PopulateUiStrings()
            end)
        end
        M._state.optionsRegistered = true
    end)
end

-- ============================================================================
-- Lifecycle Hooks
-- ============================================================================

local function _isItemTransferMenuOpen()
    if type(_G.Infinity_IsMenuOnStack) ~= "function" then return true end
    for _, name in ipairs({ "STORE_BUYSELL", "CHARACTER_INVENTORY", "INVENTORY", "WORLD_CONTAINER" }) do
        local ok, vis = pcall(_G.Infinity_IsMenuOnStack, name)
        if ok and (vis == true or (type(vis) == "number" and vis ~= 0)) then
            return true
        end
    end
    return false
end

function M.OnTick()
    if not M.IsEnabled() then return end
    if M._state.pendingCloseStore then
        M._state.pendingCloseStore = false
        if M._IsStoreScreenActive() and _G.storeScreen and _G.storeScreen.OnMainDoneButtonClick then
            pcall(function() _G.storeScreen:OnMainDoneButtonClick() end)
        end
    end
    local now = 0
    if type(_G.Infinity_GetClockTicks) == "function" then
        local ok, t = pcall(_G.Infinity_GetClockTicks)
        if ok and type(t) == "number" then now = t end
    end
    local interval = _isItemTransferMenuOpen() and 400 or 2000
    if now == 0 or math.abs(now - M._state.lastInvTick) >= interval then
        M._state.lastInvTick = now
        M.ScanAndProtectPartyStacks(false)
    end
end

function M.OnGameInitialized()
    M._RestoreMarkupIfApplied()
    M._state.stores = {}
    M._state.areaNeighbors = {}
    M._state.caughtPending = nil
    M._state.pendingCloseStore = false
    M._state.invSnapshot = {}
    M.WrapStoreUI()
    M.ScanAndProtectPartyStacks(true)
end

function M.OnGameDestroyed()
    M._RestoreMarkupIfApplied()
    M._state.stores = {}
    M._state.areaNeighbors = {}
    M._state.caughtPending = nil
    M._state.pendingCloseStore = false
    M._state.invSnapshot = {}
end

function M.Start()
    M._PopulateUiStrings()
    M.WrapStoreUI()
    M.InjectStoreWidgets()
    if M._state.hooksInstalled then return end

    if type(_G.EEex_Menu_AddAfterMainFileLoadedListener) == "function" then
        _G.EEex_Menu_AddAfterMainFileLoadedListener(function()
            M._state.menuInjected = false
            M._PopulateUiStrings()
            M.WrapStoreUI()
            M.InjectStoreWidgets()
        end)
    end
    if type(_G.EEex_Menu_AddAfterMainFileReloadedListener) == "function" then
        _G.EEex_Menu_AddAfterMainFileReloadedListener(function()
            M._state.menuInjected = false
            M._PopulateUiStrings()
            M.WrapStoreUI()
            M.InjectStoreWidgets()
        end)
    end
    if not M._state.translationHooked and type(_G.EEex_Menu_AddTranslationLoadedListener) == "function" then
        M._state.translationHooked = true
        _G.EEex_Menu_AddTranslationLoadedListener(function()
            M._PopulateUiStrings()
        end)
    end
    local addTick = _G.EEex_Opcode_AddDeferredListsResolvedListener or _G.EEex_Opcode_AddListsResolvedListener
    if type(addTick) == "function" then
        addTick(function() pcall(M.OnTick) end)
    end

    M._state.hooksInstalled = true
end

return M
