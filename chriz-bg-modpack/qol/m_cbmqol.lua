-- Chriz Quality of Life (In-Game EEex Options) 1.0.0.
-- Targets BG:EE, SoD, BG2:EE, EET, and IWD:EE (Windows x64 2.7.3.0; EEex v1.2.0 / v1.3.1; Lua 5.1/5.2/LuaJIT).
-- Pure runtime module: no save-baked effects, no TLK writes, no loader .db files required.
-- Provides an "EEex Options -> Quality of Life" tab for:
--   1. Out-of-Combat Movement Speed (Off / +50% / +100% / +150%, Free Action compatible)
--   2. Faster Casting Out of Combat (instant casting & aura cleansing outside combat)
--   3. Speed Boost for Summons & Familiars (include party allies in OOC movement speed)
--   4. Fast Traps (~1s Find Traps check interval, live-toggleable vs vanilla ~6.67s)
--   5. Unpaused Inventory (Off / In Combat Only / Always, live-toggleable)

CBMQOL = CBMQOL or {}
local M = CBMQOL
if M.queued then return end
M.queued = true

M.VERSION = "1.0.0"
M.INI_SECTION = "Quality of Life"

M.FAST_TRAPS_PERIOD = 15
M.VANILLA_TRAPS_PERIOD = 100
M.MAX_MOVEMENT_RATE = 40
M.OOC_MENTAL_SPEED = 10
M.SIGHT_RANGE = 448

M.DEAD_STATE_MASK = 0xFC0
M.STATE_DEAD_BIT = 0x800

M.MOVE_PERCENT = {
    [0] = 100,
    [1] = 150,
    [2] = 200,
    [3] = 250,
}

M.OPTION_SPECS = {
    OOCMovementSpeed  = { default = 0, min = 0, max = 3 },
    OOCCastingSpeed   = { default = 0, min = 0, max = 1 },
    OOCAffectAllies   = { default = 1, min = 0, max = 1 },
    FastTraps         = { default = 1, min = 0, max = 1 },
    UnpausedInventory = { default = 0, min = 0, max = 2 },
}

M.UI_STRINGS = {
    CBMQOL_Tab = "Quality of Life",

    CBMQOL_OOCMove = "Out-of-Combat Movement Speed",
    CBMQOL_OOCMove_Desc = "Increases party movement speed while no enemies are nearby and combat is inactive. Automatically disables the instant combat begins or an enemy is spotted, works with Free Action, and leaves no permanent effects in save files.",
    CBMQOL_OOCMove_Off = "Off (Normal Speed)",
    CBMQOL_OOCMove_50  = "+50% Movement Speed",
    CBMQOL_OOCMove_100 = "+100% Movement Speed",
    CBMQOL_OOCMove_150 = "+150% Movement Speed",

    CBMQOL_OOCCast = "Faster Casting Out of Combat",
    CBMQOL_OOCCast_Desc = "Grants instant spellcasting and removes the once-per-round casting delay while outside combat so pre-buffing and healing go faster. Automatically disables as soon as combat starts or an enemy comes into view.",

    CBMQOL_OOCAllies = "Speed Boost for Summons & Familiars",
    CBMQOL_OOCAllies_Desc = "Also applies the out-of-combat movement speed bonus to party familiars and allied summoned creatures so they keep pace with your party.",

    CBMQOL_FastTraps = "Fast Traps (~1s Find Traps)",
    CBMQOL_FastTraps_Desc = "Checks doors, containers, and trap regions roughly once per second (every 15 AI ticks) while Find Traps is active instead of once every 6.7 seconds (100 ticks). Detect Illusion and passive secret-door detection remain unchanged. Takes effect immediately.",

    CBMQOL_UnpausedInv = "Unpaused Inventory",
    CBMQOL_UnpausedInv_Desc = "Controls whether opening the inventory screen pauses the game in singleplayer. Takes effect immediately without restarting.",
    CBMQOL_UnpausedInv_Off    = "Off (Pause in Inventory)",
    CBMQOL_UnpausedInv_Combat = "Unpaused in Combat Only",
    CBMQOL_UnpausedInv_Always = "Always Unpaused",
}

local ALLY_EAS = {
    [2] = true, -- PC
    [3] = true, -- FAMILIAR
    [4] = true, -- ALLY
    [5] = true, -- CONTROLLED
}

local WORLD_OFFSET_CHITIN = 0x1110
local INVENTORY_OFFSET_CHITIN = 0x10C8
local GAME_OFFSET_CHITIN = 0x1090
local ACTIVE_ENGINE_OFFSET_CHITIN = 0x208
local MULTIPLAYER_OFFSET_CHITIN = 0x2C9
local WORLD_PAUSED_OFFSET = 0xBC
local WORLD_PICKPARTY_OFFSET = 0xBA4
local WORLD_DIALOG_A_OFFSET = 0xB9C
local WORLD_DIALOG_B_OFFSET = 0xB98
local INV_WAS_PAUSED_OFFSET = 0x76C
local GAME_WORLD_TIMER_OFFSET = 0x3FA0
local GAME_VIS_AREA_IDX_OFFSET = 0x6590
local GAME_AREAS_OFFSET = 0x6598
local AREA_BATTLESONG_OFFSET = 0xFA4
local AREA_COMBAT_OFFSET = 0xFA8

M._state = M._state or {
    status = "not initialized",
    config = nil,
    optionsRegistered = false,
    translationHooked = false,
    afterMainHooked = false,
    listsHooked = false,
    initializedHooked = false,
    destroyedHooked = false,
    sprites = {},
    cachedCombatTick = nil,
    cachedCombatResult = nil,
    parsedEnemyType = nil,
    parsedSeeTrigger = nil,
    fastTrapsInstalled = false,
    fastTrapsStatus = "not installed",
    fastTrapsPeriodAddr = nil,
    unpausedInvInstalled = false,
    unpausedInvStatus = "not installed",
    pChitin = nil,
    loggedKeys = {},
}

local state = M._state

local function logOnce(key, message)
    state.status = message
    if state.loggedKeys[key] then return end
    state.loggedKeys[key] = true
    message = tostring(message):gsub("[\r\n]+", " ")
    if io and io.open then
        local f = io.open("chriz_qol.log", "a")
        if f then
            f:write("Chriz QoL: " .. message .. "\n")
            f:close()
            return
        end
    end
    if type(print) == "function" then
        print("Chriz QoL: " .. message)
    end
end

local function isTruthy(value)
    if value == true then return true end
    if type(value) == "number" then return value ~= 0 end
    return false
end

local function clampInt(val, minVal, maxVal, defaultVal)
    local n
    if val == true then
        n = 1
    elseif val == false then
        n = 0
    else
        n = tonumber(val)
    end
    if n == nil then return defaultVal end
    n = math.floor(n + 0.5)
    if n < minVal then n = minVal end
    if n > maxVal then n = maxVal end
    return n
end

local function bytesFromHex(hex)
    return (hex:gsub("%x%x", function(pair)
        return string.char(tonumber(pair, 16))
    end))
end

local function signed32(v)
    v = v % 0x100000000
    if v >= 0x80000000 then
        return v - 0x100000000
    end
    return v
end

local function readPtr(addr)
    if type(addr) ~= "number" or addr == 0 then return 0 end
    local lo = EEex_Read32(addr) % 0x100000000
    local hi = EEex_Read32(addr + 4) % 0x100000000
    return lo + hi * 0x100000000
end

local function formatAddr(value)
    if type(value) == "number" then
        return string.format("%.0f", value)
    end
    return tostring(value)
end

-- ============================================================================
-- Configuration & INI Persistence (Baldur.lua [Quality of Life])
-- ============================================================================

local function detectLegacyUnpausedInventoryDefault()
    if type(_G.CZUnpausedInventoryConfig) ~= "table" then
        if type(_G.Infinity_DoFile) == "function" then
            pcall(_G.Infinity_DoFile, "CZINVUCF")
        end
        if type(_G.CZUnpausedInventoryConfig) ~= "table" and type(_G.EEex_DoFile) == "function" then
            pcall(_G.EEex_DoFile, "CZINVUCF")
        end
    end
    local cfg = _G.CZUnpausedInventoryConfig
    if type(cfg) == "table" then
        if cfg.mode == "always" then return 2 end
        if cfg.mode == "combat" then return 1 end
    end
    return nil
end

local function readIniRaw(key, fallback)
    if type(_G.Infinity_GetINIValue) ~= "function" then
        return fallback
    end
    local ok, raw = pcall(_G.Infinity_GetINIValue, M.INI_SECTION, key, fallback)
    if not ok or raw == nil or raw == "" then
        return fallback
    end
    return raw
end

local function writeIniValue(key, value)
    if type(_G.Infinity_SetINIValue) ~= "function" then
        return false
    end
    local ok = pcall(_G.Infinity_SetINIValue, M.INI_SECTION, key, value)
    return ok
end

function M.LoadConfig(forceReload)
    if state.config ~= nil and not forceReload then
        return state.config
    end
    local cfg = {}
    for key, spec in pairs(M.OPTION_SPECS) do
        local defaultVal = spec.default
        local sentinel = -999999
        local raw = readIniRaw(key, sentinel)
        if raw == sentinel then
            if key == "UnpausedInventory" then
                local legacy = detectLegacyUnpausedInventoryDefault()
                if legacy ~= nil then
                    defaultVal = legacy
                end
            end
            cfg[key] = defaultVal
        else
            cfg[key] = clampInt(raw, spec.min, spec.max, defaultVal)
        end
    end
    state.config = cfg
    return cfg
end

function M.GetOption(key)
    local spec = M.OPTION_SPECS[key]
    if not spec then return nil end
    local cfg = M.LoadConfig(false)
    local v = cfg[key]
    if v == nil then return spec.default end
    return v
end

function M.SetOption(key, value, skipIniWrite)
    local spec = M.OPTION_SPECS[key]
    if not spec then return nil end
    local cfg = M.LoadConfig(false)
    local clean = clampInt(value, spec.min, spec.max, spec.default)
    cfg[key] = clean
    if not skipIniWrite then
        writeIniValue(key, clean)
    end
    if key == "FastTraps" then
        M.SyncFastTrapsPeriod()
    elseif key == "OOCMovementSpeed" or key == "OOCCastingSpeed" or key == "OOCAffectAllies" then
        M.ApplyImmediatePartySync()
    end
    return clean
end

function M.GetMoveMultiplierPercent()
    local mode = M.GetOption("OOCMovementSpeed") or 0
    return M.MOVE_PERCENT[mode] or 100
end

function M.GetUnpausedInventoryMode()
    return M.GetOption("UnpausedInventory") or 0
end

-- ============================================================================
-- Combat, Cutscene & Tweaks Anthology Overlap Detection
-- ============================================================================

local function getWorldTick()
    if type(state._tickOverride) == "number" then
        return state._tickOverride
    end
    local ok, ticks = pcall(function()
        return EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_worldTime.m_gameTime
    end)
    if ok and type(ticks) == "number" then
        return ticks
    end
    return nil
end

local function isSpriteDead(sprite)
    local ok, gstate = pcall(function()
        if type(_G.EEex_Sprite_GetState) == "function" then
            return _G.EEex_Sprite_GetState(sprite)
        end
        return sprite.m_baseStats.m_generalState
    end)
    if not ok or type(gstate) ~= "number" then
        return false
    end
    if type(_G.EEex_BAnd) == "function" then
        return _G.EEex_BAnd(gstate, M.DEAD_STATE_MASK) ~= 0
    end
    return (math.floor(gstate / 64) % 64) ~= 0
end

local function getParsedEnemyType()
    if state.parsedEnemyType == nil then
        if type(_G.EEex_Object_ParseString) == "function" then
            local ok, obj = pcall(_G.EEex_Object_ParseString, "[ENEMY]")
            state.parsedEnemyType = (ok and obj ~= nil) and obj or false
        else
            state.parsedEnemyType = false
        end
    end
    return state.parsedEnemyType
end

local function getParsedSeeTrigger()
    if state.parsedSeeTrigger == nil then
        if type(_G.EEex_Trigger_ParseConditionalString) == "function" then
            local ok, parsed = pcall(_G.EEex_Trigger_ParseConditionalString, "See([EVILCUTOFF])")
            state.parsedSeeTrigger = (ok and parsed ~= nil) and parsed or false
        else
            state.parsedSeeTrigger = false
        end
    end
    return state.parsedSeeTrigger
end

local function freeCombatTriggers()
    if state.parsedSeeTrigger and state.parsedSeeTrigger ~= false then
        pcall(function() state.parsedSeeTrigger:free() end)
    end
    state.parsedSeeTrigger = nil
    if state.parsedEnemyType and state.parsedEnemyType ~= false then
        pcall(function() state.parsedEnemyType:free() end)
    end
    state.parsedEnemyType = nil
end

function M.IsInCutscene(sprite)
    if type(state._cutsceneOverride) == "boolean" then
        return state._cutsceneOverride
    end
    if sprite ~= nil then
        local okSp, csMove = pcall(function() return sprite.m_bUsingCutSceneMovement end)
        if okSp and isTruthy(csMove) then
            return true
        end
    end
    local okGame, inCut = pcall(function()
        local gameObj = EngineGlobals.g_pBaldurChitin.m_pObjectGame
        if not gameObj then return false end
        return gameObj.m_bCutsceneMode
    end)
    if okGame and isTruthy(inCut) then
        return true
    end
    return false
end

function M.IsInCombat(forceFresh)
    if type(state._inCombatOverride) == "boolean" then
        return state._inCombatOverride
    end

    local hasGameObj = false
    local okGame, gameObj = pcall(function()
        return EngineGlobals.g_pBaldurChitin.m_pObjectGame
    end)
    if okGame and gameObj ~= nil then
        hasGameObj = true
        local okFlags, loaded, inLoadGame, inLoadArea = pcall(function()
            return gameObj.m_bGameLoaded, gameObj.m_bInLoadGame, gameObj.m_bInLoadArea
        end)
        if okFlags then
            if loaded == 0
                or (type(inLoadGame) == "number" and inLoadGame ~= 0)
                or (type(inLoadArea) == "number" and inLoadArea ~= 0) then
                return false
            end
        end
        local okCtr, ctr = pcall(function()
            return gameObj.m_nCombatCounter
        end)
        if okCtr and type(ctr) == "number" and ctr > 0 then
            return true
        end
    end

    local worldTick = getWorldTick()
    if not forceFresh and worldTick ~= nil
        and state.cachedCombatTick == worldTick
        and state.cachedCombatResult ~= nil then
        return state.cachedCombatResult
    end

    local inCombat = false

    -- Direct visible-area battleSong / combatCounter check when chitin pointer is known.
    if type(state.pChitin) == "number" and state.pChitin ~= 0
        and type(_G.EEex_Read8) == "function" and type(_G.EEex_Read32) == "function" then
        local okArea, areaCombat = pcall(function()
            local chitin = readPtr(state.pChitin)
            if chitin == 0 then return false end
            local gamePtr = readPtr(chitin + GAME_OFFSET_CHITIN)
            if gamePtr == 0 then return false end
            local visIdx = EEex_Read8(gamePtr + GAME_VIS_AREA_IDX_OFFSET) % 256
            if visIdx >= 12 then return false end
            local areaPtr = readPtr(gamePtr + GAME_AREAS_OFFSET + visIdx * 8)
            if areaPtr == 0 then return false end
            local battleSong = signed32(EEex_Read32(areaPtr + AREA_BATTLESONG_OFFSET))
            local combatCount = signed32(EEex_Read32(areaPtr + AREA_COMBAT_OFFSET))
            return battleSong > 0 or combatCount > 0
        end)
        if okArea and areaCombat then
            inCombat = true
        end
    end

    if not inCombat and type(_G.EEex_Sprite_GetInPortrait) == "function" then
        local livingSprites = {}
        for slot = 0, 5 do
            local okSprite, sprite = pcall(_G.EEex_Sprite_GetInPortrait, slot)
            if okSprite and sprite ~= nil and not isSpriteDead(sprite) then
                local okAreaCtr, areaCtr = pcall(function()
                    return sprite.m_pArea and sprite.m_pArea.m_combatCounter
                end)
                if okAreaCtr and type(areaCtr) == "number" and areaCtr > 0 then
                    inCombat = true
                    break
                end
                livingSprites[#livingSprites + 1] = sprite
            end
        end

        if not inCombat and #livingSprites > 0 then
            local parsedEnemy = getParsedEnemyType()
            local forEachParsed = _G.EEex_Sprite_ForAllOfTypeInRange
            local forEachInRange = _G.EEex_Sprite_ForAllOfTypeStringInRange
            local parsedSee = getParsedSeeTrigger()
            local evalParsed = _G.EEex_Trigger_EvalScriptFileConditionalAsAIBase
            local evalTrigger = _G.EEex_Trigger_EvalConditionalStringAsAIBase
            for i = 1, #livingSprites do
                local sprite = livingSprites[i]
                if parsedEnemy and type(forEachParsed) == "function" then
                    pcall(forEachParsed, sprite, parsedEnemy, M.SIGHT_RANGE, function(enemy)
                        if enemy ~= nil and not isSpriteDead(enemy) then
                            inCombat = true
                        end
                    end)
                    if inCombat then break end
                elseif type(forEachInRange) == "function" then
                    pcall(forEachInRange, sprite, "[ENEMY]", M.SIGHT_RANGE, function(enemy)
                        if enemy ~= nil and not isSpriteDead(enemy) then
                            inCombat = true
                        end
                    end)
                    if inCombat then break end
                end
                if parsedSee and (type(evalParsed) == "function" or parsedSee.evalConditionalAsAIBase ~= nil) then
                    local okSee, seesEnemy = pcall(function()
                        if type(evalParsed) == "function" then
                            return evalParsed(parsedSee, sprite)
                        end
                        return parsedSee:evalConditionalAsAIBase(sprite)
                    end)
                    if okSee and isTruthy(seesEnemy) then
                        inCombat = true
                        break
                    end
                elseif type(evalTrigger) == "function" then
                    local okSee, seesEnemy = pcall(evalTrigger, "See([EVILCUTOFF])", sprite)
                    if okSee and isTruthy(seesEnemy) then
                        inCombat = true
                        break
                    end
                end
                if not hasGameObj and type(evalTrigger) == "function" then
                    local okCombat, combatActive = pcall(evalTrigger, "CombatCounterGT(0)", sprite)
                    if okCombat and isTruthy(combatActive) then
                        inCombat = true
                        break
                    end
                end
            end
        end
    end

    if worldTick ~= nil then
        state.cachedCombatTick = worldTick
        state.cachedCombatResult = inCombat
    end
    return inCombat
end

function M.HasTweaksOOCSpeed(sprite, rec)
    if sprite == nil then return false end
    local okList, list = pcall(function() return sprite.m_timedEffectList end)
    if not okList or list == nil then return false end
    local okCnt, count = pcall(function() return list.m_nCount end)
    if okCnt and type(count) == "number" and rec ~= nil and rec.lastEffectCount == count and rec.hasTweaksOOC ~= nil then
        return rec.hasTweaksOOC
    end
    local found = false
    if type(_G.EEex_Utility_IterateCPtrList) == "function" then
        pcall(_G.EEex_Utility_IterateCPtrList, list, function(ef)
            local okRes, res = pcall(function() return ef.m_sourceRes:get() end)
            if okRes and type(res) == "string" and res:upper() == "A7_WLK1" then
                found = true
                return true
            end
        end)
    end
    if rec ~= nil and okCnt and type(count) == "number" then
        rec.lastEffectCount = count
        rec.hasTweaksOOC = found
    end
    return found
end

-- ============================================================================
-- Out-of-Combat Movement & Casting Speed Runtime (Zero Save Pollution)
-- ============================================================================

local function getSpritePortraitIndex(sprite)
    if type(_G.EEex_Sprite_GetPortraitIndex) == "function" then
        local ok, idx = pcall(_G.EEex_Sprite_GetPortraitIndex, sprite)
        if ok and type(idx) == "number" then return idx end
    end
    return -1
end

local function getSpriteEA(sprite)
    local ok, ea = pcall(function() return sprite.m_typeAI.m_EnemyAlly end)
    if ok and type(ea) == "number" then return ea end
    return 0
end

function M.ClassifySprite(sprite)
    if sprite == nil or isSpriteDead(sprite) then
        return false, false
    end
    local portraitIdx = getSpritePortraitIndex(sprite)
    if portraitIdx >= 0 then
        return true, true
    end
    local ea = getSpriteEA(sprite)
    if ea == 2 then
        return true, true
    end
    if ALLY_EAS[ea] then
        return false, true
    end
    return false, false
end

function M.ComputeTargetMoveRate(baseRate, moveMode)
    if type(baseRate) ~= "number" or baseRate <= 0 then
        return baseRate
    end
    local pct = M.MOVE_PERCENT[moveMode or 0] or 100
    if pct <= 100 then
        return baseRate
    end
    local target = math.floor(baseRate * pct / 100 + 0.5)
    if target < baseRate then target = baseRate end
    if target > M.MAX_MOVEMENT_RATE then target = M.MAX_MOVEMENT_RATE end
    return target
end

local function restoreSprite(sprite, rec, restoreMove, restoreCast)
    local changed = false
    if restoreMove and rec.boostedMove then
        if type(rec.baseEmr) == "number" then
            pcall(function() sprite.m_effectMovementRate = rec.baseEmr end)
            pcall(function()
                local anim = sprite.m_animation and sprite.m_animation.m_animation
                if anim then anim.m_moveScaleCurrent = rec.baseEmr end
            end)
        end
        rec.boostedMove = false
        rec.writtenEmr = nil
        changed = true
    end
    if restoreCast and rec.boostedCast then
        pcall(function()
            local ds = sprite.m_derivedStats
            if ds then
                if type(rec.baseAura) == "number" then
                    ds.m_bAuraCleansing = rec.baseAura
                end
                if type(rec.baseMental) == "number" then
                    ds.m_nMentalSpeed = rec.baseMental
                end
            end
        end)
        rec.boostedCast = false
        rec.writtenAura = nil
        rec.writtenMental = nil
        changed = true
    end
    if changed then
        pcall(function() sprite.m_newEffect = 1 end)
    end
end

function M.ProcessSprite(sprite, forceFreshCombat)
    if sprite == nil then return end
    local okId, spriteId = pcall(function() return sprite.m_id end)
    if not okId or type(spriteId) ~= "number" then return end

    local rec = state.sprites[spriteId]
    local isParty, isAlly = M.ClassifySprite(sprite)
    if not isParty and not isAlly then
        if rec then
            restoreSprite(sprite, rec, true, true)
            state.sprites[spriteId] = nil
        end
        return
    end

    local moveMode = M.GetOption("OOCMovementSpeed") or 0
    local castOn = (M.GetOption("OOCCastingSpeed") or 0) == 1
    local affectAllies = (M.GetOption("OOCAffectAllies") or 1) == 1

    local wantMove = (moveMode > 0) and (isParty or affectAllies)
    local wantCast = castOn and isParty

    if not wantMove and not wantCast then
        if rec then
            restoreSprite(sprite, rec, true, true)
            state.sprites[spriteId] = nil
        end
        return
    end

    if not rec then
        rec = {
            baseEmr = nil,
            writtenEmr = nil,
            boostedMove = false,
            baseAura = nil,
            writtenAura = nil,
            baseMental = nil,
            writtenMental = nil,
            boostedCast = false,
            lastEffectCount = nil,
            hasTweaksOOC = nil,
        }
        state.sprites[spriteId] = rec
    end

    local blocked = M.IsInCombat(forceFreshCombat) or M.IsInCutscene(sprite) or M.HasTweaksOOCSpeed(sprite, rec)
    if blocked then
        restoreSprite(sprite, rec, true, true)
        return
    end

    -- Movement speed
    if wantMove then
        local okEmr, curEmr = pcall(function() return sprite.m_effectMovementRate end)
        if okEmr and type(curEmr) == "number" then
            if not rec.boostedMove or curEmr ~= rec.writtenEmr then
                rec.baseEmr = curEmr
            end
            if type(rec.baseEmr) == "number" and rec.baseEmr > 0 then
                local target = M.ComputeTargetMoveRate(rec.baseEmr, moveMode)
                pcall(function() sprite.m_effectMovementRate = target end)
                pcall(function()
                    local anim = sprite.m_animation and sprite.m_animation.m_animation
                    if anim then anim.m_moveScaleCurrent = target end
                end)
                rec.writtenEmr = target
                rec.boostedMove = true
            else
                rec.boostedMove = false
                rec.writtenEmr = nil
            end
        end
    else
        restoreSprite(sprite, rec, true, false)
    end

    -- Casting speed (party members only)
    if wantCast then
        local okDs, ds = pcall(function() return sprite.m_derivedStats end)
        if okDs and ds ~= nil then
            local okStats, curAura, curMental = pcall(function()
                return ds.m_bAuraCleansing, ds.m_nMentalSpeed
            end)
            if okStats and type(curAura) == "number" and type(curMental) == "number" then
                if not rec.boostedCast or curAura ~= rec.writtenAura then
                    rec.baseAura = curAura
                end
                if not rec.boostedCast or curMental ~= rec.writtenMental then
                    rec.baseMental = curMental
                end
                local targetAura = 1
                local targetMental = (rec.baseMental and rec.baseMental > M.OOC_MENTAL_SPEED)
                    and rec.baseMental or M.OOC_MENTAL_SPEED
                pcall(function()
                    ds.m_bAuraCleansing = targetAura
                    ds.m_nMentalSpeed = targetMental
                end)
                rec.writtenAura = targetAura
                rec.writtenMental = targetMental
                rec.boostedCast = true
            end
        end
    else
        restoreSprite(sprite, rec, false, true)
    end
end

function M.ApplyImmediatePartySync()
    state.cachedCombatTick = nil
    state.cachedCombatResult = nil
    if type(_G.EEex_Sprite_GetInPortrait) == "function" then
        for slot = 0, 5 do
            local ok, sprite = pcall(_G.EEex_Sprite_GetInPortrait, slot)
            if ok and sprite ~= nil then
                pcall(M.ProcessSprite, sprite, true)
            end
        end
    end
    if type(_G.EEex_GameObject_Get) == "function" then
        local ids = {}
        for id in pairs(state.sprites) do
            ids[#ids + 1] = id
        end
        for i = 1, #ids do
            local ok, obj = pcall(_G.EEex_GameObject_Get, ids[i])
            if ok and obj ~= nil then
                pcall(M.ProcessSprite, obj, true)
            end
        end
    end
end

function M.ResetSession()
    state.sprites = {}
    state.cachedCombatTick = nil
    state.cachedCombatResult = nil
    freeCombatTriggers()
end

-- ============================================================================
-- Shared PE Reader & Build Identification (for Fast Traps + Unpaused Inventory)
-- ============================================================================

local function readMemoryChunked(address, n)
    local parts = {}
    while n > 0 do
        local limit = math.min(n, 1024)
        local part = EEex_ReadLString(address, limit)
        parts[#parts + 1] = part
        address = address + #part
        n = n - #part
        if #part < limit then
            parts[#parts + 1] = "\0"
            address = address + 1
            n = n - 1
        end
    end
    return table.concat(parts)
end

local function inspectExecutable(allowedBuilds)
    local base = EEex_GetImageBase()
    assert(readMemoryChunked(base, 2) == "MZ", "unsupported executable header")
    local peOffset = EEex_Read32(base + 0x3C)
    assert(peOffset >= 0x40 and peOffset <= 0x800, "invalid PE header offset")
    local pe = base + peOffset
    assert(readMemoryChunked(pe, 4) == "PE\0\0" and EEex_Read16(pe + 4) % 0x10000 == 0x8664,
        "unsupported executable format")
    local count = EEex_Read16(pe + 6)
    local optsize = EEex_Read16(pe + 20)
    assert(count > 0 and count <= 96 and optsize >= 112 and peOffset + 24 + optsize + count * 40 <= 0x1000,
        "invalid executable sections")
    assert(EEex_Read16(pe + 24) == 0x20B, "unsupported optional header")
    local imageSize = EEex_Read32(pe + 24 + 56)
    local build = allowedBuilds[EEex_Read32(pe + 8)]
    assert(build and build.size == imageSize, "unsupported engine build")

    local execSections = {}
    for i = 0, count - 1 do
        local section = pe + 24 + optsize + i * 40
        local size = EEex_Read32(section + 8)
        local rva = EEex_Read32(section + 12)
        if math.floor(EEex_Read32(section + 36) / 0x20000000) % 2 == 1 then
            assert(rva > 0 and size > 0 and rva + size <= imageSize, "invalid executable section bounds")
            execSections[#execSections + 1] = {
                first = base + rva,
                last = base + rva + size,
                text = readMemoryChunked(base + rva, size),
            }
        end
    end
    return base, imageSize, build, execSections
end

local function findUniquePattern(execSections, label, hex)
    local pat = bytesFromHex(hex)
    local hits = {}
    for _, sec in ipairs(execSections) do
        local from = 1
        while true do
            local at = sec.text:find(pat, from, true)
            if not at then break end
            hits[#hits + 1] = { address = sec.first + at - 1, first = sec.first, last = sec.last }
            from = at + 1
        end
    end
    assert(#hits == 1, "unsupported or modified engine: expected one " .. label .. " pattern, found " .. #hits)
    return hits[1]
end

local function checkBytesAt(fn, label, offset, hex)
    local expected = bytesFromHex(hex)
    assert(readMemoryChunked(fn + offset, #expected) == expected,
        "engine layout mismatch in " .. label .. " at " .. string.format("%X", offset))
end

-- ============================================================================
-- Live-Toggleable Fast Traps (CGameSprite::CheckModal, 15 vs 100 AI ticks)
-- ============================================================================

function M.SyncFastTrapsPeriod()
    local period = (M.GetOption("FastTraps") == 1) and M.FAST_TRAPS_PERIOD or M.VANILLA_TRAPS_PERIOD
    state.fastTrapsPeriod = period
    if type(state.fastTrapsPeriodAddr) == "number" and state.fastTrapsPeriodAddr ~= 0
        and type(_G.EEex_Write32) == "function" then
        pcall(_G.EEex_Write32, state.fastTrapsPeriodAddr, period)
    end
    if type(_G.CZFastTraps) == "table" then
        _G.CZFastTraps.periodTicks = period
    end
    return period
end

local function installFastTrapsNative()
    if state.fastTrapsInstalled then return end
    if type(_G.CZFastTraps) == "table" and _G.CZFastTraps.installed then
        state.fastTrapsStatus = "yielded to existing CZFastTraps"
        return
    end
    for _, name in ipairs({
        "EEex_GetImageBase", "EEex_ReadLString", "EEex_Read8", "EEex_Read16", "EEex_Read32",
        "EEex_WriteU8", "EEex_Write32", "EEex_Malloc", "EEex_JITNear", "EEex_JITAt",
        "EEex_DisableCodeProtection", "EEex_EnableCodeProtection",
    }) do
        if type(_G[name]) ~= "function" then
            state.fastTrapsStatus = "missing EEex API " .. name
            return
        end
    end

    local builds = {
        [0x6A18D6DC] = { size = 0x3524000, name = "BG:EE 2.7.3.0" },
        [0x6A18D73D] = { size = 0x3532000, name = "BG2:EE / EET 2.7.3.0" },
        [0x6A18D7E9] = { size = 0x3563000, name = "IWD:EE 2.7.3.0" },
    }
    local base, imageSize, build, execSections = inspectExecutable(builds)

    local hit = findUniquePattern(execSections, "Find Traps",
        "448B81A4030000B81F85EB51448B4948488BF141F7E0418BC9C1EA056BC264442BC0B81F85EB5141F7E1C1EA056BC2642BC8443BC1")
    local fn = hit.address - 0x23
    assert(fn >= hit.first and fn + 0x1E20 <= hit.last, "invalid CheckModal function bounds")
    checkBytesAt(fn, "CheckModal", 0x00, "405556488DAC2418FFFFFF4881ECE8010000")
    checkBytesAt(fn, "CheckModal", 0x58, "0F859D1D0000FF864C4E0000")
    checkBytesAt(fn, "CheckModal", 0x64, "B8201100008B96A44E0000B9C81D000085D20F44C1F704302F0800800F85751D0000")
    checkBytesAt(fn, "CheckModal", 0x11C, "0F84E6010000")
    checkBytesAt(fn, "CheckModal", 0x308, "0FB68E293A000083E9010F842F14000083E9010F840E0A0000")
    checkBytesAt(fn, "CheckModal", 0xF2C, "3A05")
    checkBytesAt(fn, "CheckModal", 0xF32, "0F841D010000")
    checkBytesAt(fn, "CheckModal", 0x16FB, "4D85ED0F85FCF7FFFF")
    checkBytesAt(fn, "CheckModal", 0x1DFB, "488B8DC00000004833CC")

    local displacement = signed32(EEex_Read32(fn + 0xF2E))
    local doorType = fn + 0xF32 + displacement
    assert(doorType >= base and doorType < base + imageSize, "invalid door type address")
    assert(EEex_Read8(doorType) == 33, "unexpected door type")

    local periodAddr = EEex_Malloc(8)
    assert(type(periodAddr) == "number" and periodAddr ~= 0, "period cell allocation failed")
    state.fastTrapsPeriodAddr = periodAddr
    M.SyncFastTrapsPeriod()

    local function dueConst(period, yes, no)
        return string.format([[
            push rax
            push rcx
            push rdx
            push r8
            mov eax,dword ptr [rsi+0x3A4]
            xor edx,edx
            mov ecx,%d
            div ecx
            mov r8d,edx
            mov eax,dword ptr [rsi+0x48]
            xor edx,edx
            div ecx
            cmp edx,r8d
            pop r8
            pop rdx
            pop rcx
            pop rax
            je %s
            jmp %s
        ]], period, formatAddr(yes), formatAddr(no))
    end

    local function dueDynamic(yes, no)
        return string.format([[
            push rax
            push rcx
            push rdx
            push r8
            mov rax,%s
            mov ecx,dword ptr [rax]
            mov eax,dword ptr [rsi+0x3A4]
            xor edx,edx
            div ecx
            mov r8d,edx
            mov eax,dword ptr [rsi+0x48]
            xor edx,edx
            div ecx
            cmp edx,r8d
            pop r8
            pop rdx
            pop rcx
            pop rax
            je %s
            jmp %s
        ]], formatAddr(periodAddr), formatAddr(yes), formatAddr(no))
    end

    local plans = {
        {
            at = fn + 0xF2C,
            asm = string.format([[
                cmp al,0x21
                je trap
                cmp al,0x11
                je trap
                cmp al,0x41
                je trap
                %s
            trap:
                %s
            allow:
                cmp al,0x21
                jmp %s
            ]], dueConst(100, "allow", fn + 0x16FB), dueDynamic("allow", fn + 0x16FB), formatAddr(fn + 0xF32)),
        },
        {
            at = fn + 0x11C,
            asm = string.format("je %s\n%s", formatAddr(fn + 0x308), dueConst(100, fn + 0x122, fn + 0x308)),
        },
        {
            at = fn + 0x58,
            asm = string.format([[
                je %s
                cmp byte ptr [rsi+0x3A29],2
                jne %s
                %s
            ]], formatAddr(fn + 0x5E), formatAddr(fn + 0x1DFB), dueDynamic(fn + 0x64, fn + 0x1DFB)),
        },
    }

    for _, p in ipairs(plans) do
        p.original = readMemoryChunked(p.at, 6)
        p.trampoline = EEex_JITNear({ p.asm })
    end

    EEex_DisableCodeProtection()
    local ok, err = pcall(function()
        for _, p in ipairs(plans) do
            assert(readMemoryChunked(p.at, 6) == p.original, "CheckModal hook site changed")
            EEex_JITAt(p.at, { "jmp short ", p.trampoline, " #ENDL nop #ENDL" })
            local disp = signed32(EEex_Read32(p.at + 1))
            assert(EEex_Read8(p.at) % 256 == 0xE9 and EEex_Read8(p.at + 5) % 256 == 0x90
                and p.at + 5 + disp == p.trampoline, "CheckModal hook verification failed")
        end
    end)
    if not ok then
        for _, p in ipairs(plans) do
            for i = 1, #p.original do
                EEex_WriteU8(p.at + i - 1, p.original:byte(i))
            end
        end
    end
    EEex_EnableCodeProtection()
    assert(ok, err)

    state.fastTrapsInstalled = true
    state.fastTrapsStatus = "active; " .. build.name .. "; period=" .. tostring(state.fastTrapsPeriod)
    _G.CZFastTraps = _G.CZFastTraps or {}
    _G.CZFastTraps.queued = true
    _G.CZFastTraps.installed = true
    _G.CZFastTraps.periodTicks = state.fastTrapsPeriod
    _G.CZFastTraps.status = "managed by CBMQOL (" .. state.fastTrapsStatus .. ")"
end

-- ============================================================================
-- Live-Toggleable Unpaused Inventory (Off / In Combat Only / Always)
-- ============================================================================

function M.ShouldUnpauseInventory()
    local mode = M.GetUnpausedInventoryMode()
    if mode == 2 then return 1 end
    if mode == 1 then return M.IsInCombat(false) and 1 or 0 end
    return 0
end

local function installUnpausedInventoryNative()
    if state.unpausedInvInstalled then return end
    if type(_G.CZUnpausedInventory) == "table" and _G.CZUnpausedInventory.installed then
        state.unpausedInvStatus = "yielded to existing CZUnpausedInventory"
        return
    end
    for _, name in ipairs({
        "EEex_GetImageBase", "EEex_ReadLString", "EEex_Read8", "EEex_Read16", "EEex_Read32",
        "EEex_WriteU8", "EEex_JITNear", "EEex_JITAt",
        "EEex_DisableCodeProtection", "EEex_EnableCodeProtection",
        "EEex_GenLuaCall", "EEex_FlattenTable",
    }) do
        if type(_G[name]) ~= "function" then
            state.unpausedInvStatus = "missing EEex API " .. name
            return
        end
    end
    if type(_G.EEex_LuaCallReturnType) ~= "table" or type(_G.EEex_LuaCallReturnType.Number) ~= "number" then
        state.unpausedInvStatus = "missing EEex_LuaCallReturnType"
        return
    end

    local builds = {
        [0x6A18D6DC] = { size = 0x3524000, name = "BG:EE 2.7.3.0" },
        [0x6A18D73D] = { size = 0x3532000, name = "BG2:EE / EET 2.7.3.0" },
        [0x6A18D7E9] = { size = 0x3563000, name = "IWD:EE 2.7.3.0" },
        [0x609437B3] = { size = 0x3530000, name = "BG2:EE / EET 2.6.6.0" },
    }
    local _, _, build, execSections = inspectExecutable(builds)

    local hitAct = findUniquePattern(execSections, "InvAct",
        "488B90101100000FB682BC00000089836C07000085C07536")
    local fnAct = hitAct.address - 0x29
    assert(fnAct >= hitAct.first and fnAct + 0x78 <= hitAct.last, "invalid InvAct bounds")
    checkBytesAt(fnAct, "InvAct", 0x00, "48895C2408574883EC30488BD9")
    assert(EEex_Read8(fnAct + 0x0D) % 256 == 0xE8, "InvAct call mismatch")
    checkBytesAt(fnAct, "InvAct", 0x19, "80B8C9020000007555488B05")
    checkBytesAt(fnAct, "InvAct", 0x41, "488B0D")
    checkBytesAt(fnAct, "InvAct", 0x48, "4533C98844242841B00133D288442420488B8910110000E8")

    local hitTog = findUniquePattern(execSections, "TogglePause",
        "33FF39BBA40B00000F8531060000440FB683BC000000")
    local fnTog = hitTog.address - 0x47
    assert(fnTog >= hitTog.first and fnTog + 0x6A0 <= hitTog.last, "invalid TogglePause bounds")
    assert(fnAct + 0x64 + signed32(EEex_Read32(fnAct + 0x60)) == fnTog, "InvAct->TogglePause mismatch")
    checkBytesAt(hitTog.address, "TogglePause", 0x0E, "440FB683BC0000004C8B0D")
    checkBytesAt(hitTog.address, "TogglePause", 0x1D, "4180F801")
    local togEpilogue = (hitTog.address + 0x0E) + signed32(EEex_Read32(hitTog.address + 0x0A))
    assert(togEpilogue >= fnTog + 0x400 and togEpilogue + 0x20 <= hitTog.last, "invalid TogglePause epilogue")
    checkBytesAt(fnTog, "TogglePauseStartTime", 0x448, "4881C1A03F0000E8")
    local fnStartTime = (fnTog + 0x454) + signed32(EEex_Read32(fnTog + 0x450))
    checkBytesAt(fnStartTime, "StartTime", 0x00, "C6410401488B15")

    local hitAsy = findUniquePattern(execSections, "InvAsync",
        "8B83D806000085C00F88B40100000F85A6010000")
    local fnAsy = hitAsy.address - 0x2D
    assert(fnAsy >= hitAsy.first and fnAsy + 0x210 <= hitAsy.last, "invalid InvAsync bounds")
    checkBytesAt(hitAsy.address, "InvAsync", 0x14, "488B05")

    local pAct = (fnAct + 0x29) + signed32(EEex_Read32(fnAct + 0x25))
    local pCall = (fnAct + 0x48) + signed32(EEex_Read32(fnAct + 0x44))
    local pAsy = (hitAsy.address + 0x1B) + signed32(EEex_Read32(hitAsy.address + 0x17))
    assert(pAct == pCall and pAct == pAsy, "inconsistent global chitin pointer reference")
    state.pChitin = pAct

    CBMQOL_ShouldUnpauseInventory = function()
        local ok, res = pcall(M.ShouldUnpauseInventory)
        if ok and res == 1 then return 1 end
        return 0
    end

    local queryCallee = EEex_JITNear(EEex_FlattenTable({
        { "#STACK_MOD(8) #ENDL" },
        EEex_GenLuaCall("CBMQOL_ShouldUnpauseInventory", {
            returnType = EEex_LuaCallReturnType.Number,
            labelSuffix = "_cbmqolinv",
        }),
        { "jmp done_cbmqolinv #ENDL call_error_cbmqolinv: #ENDL xor eax, eax #ENDL done_cbmqolinv: #ENDL #DESTROY_SHADOW_SPACE #ENDL ret #ENDL" },
    }))
    assert(type(queryCallee) == "number" and queryCallee > 0, "UnpausedInventory callee allocation failed")

    local plans = {
        {
            at = fnAct + 0x30,
            size = 15,
            asm = string.format([[
                call %s
                mov rcx, %s
                mov rcx, qword ptr [rcx]
                xor edx, edx
                test rcx, rcx
                jz cbmqol_act_after_rdx
                mov rdx, qword ptr [rcx+0x1110]
            cbmqol_act_after_rdx:
                test eax, eax
                jz cbmqol_act_vanilla
                mov dword ptr [rbx+0x76C], 1
                test rdx, rdx
                jz cbmqol_act_done_unpaused
                cmp byte ptr [rdx+0xBC], 0
                je cbmqol_act_resume_timer
                mov rcx, rdx
                xor edx, edx
                mov r8b, 1
                xor r9d, r9d
                mov byte ptr [rsp+0x20], 0
                mov byte ptr [rsp+0x28], 0
                call %s
                jmp cbmqol_act_done_unpaused
            cbmqol_act_resume_timer:
                test rcx, rcx
                jz cbmqol_act_done_unpaused
                mov rcx, qword ptr [rcx+0x1090]
                test rcx, rcx
                jz cbmqol_act_done_unpaused
                add rcx, 0x3FA0
                call %s
            cbmqol_act_done_unpaused:
                mov eax, 1
                test eax, eax
                jmp %s
            cbmqol_act_vanilla:
                test rdx, rdx
                jz cbmqol_act_vanilla_zero
                movzx eax, byte ptr [rdx+0xBC]
                jmp cbmqol_act_store_vanilla
            cbmqol_act_vanilla_zero:
                xor eax, eax
            cbmqol_act_store_vanilla:
                mov dword ptr [rbx+0x76C], eax
                test eax, eax
                jmp %s
            ]], formatAddr(queryCallee), formatAddr(pAct), formatAddr(fnTog), formatAddr(fnStartTime),
                formatAddr(fnAct + 0x3F), formatAddr(fnAct + 0x3F)),
        },
        {
            at = fnTog + 0x55,
            size = 8,
            asm = string.format([[
                cmp byte ptr [rbx+0xBC], 0
                jne cbmqol_tog_allow
                mov rax, %s
                mov rax, qword ptr [rax]
                test rax, rax
                jz cbmqol_tog_allow
                cmp byte ptr [rax+0x2C9], 0
                jne cbmqol_tog_allow
                mov rcx, qword ptr [rax+0x208]
                test rcx, rcx
                jz cbmqol_tog_allow
                cmp rcx, qword ptr [rax+0x10C8]
                jne cbmqol_tog_allow
                sub rsp, 0x20
                call %s
                add rsp, 0x20
                test eax, eax
                jnz %s
            cbmqol_tog_allow:
                movzx r8d, byte ptr [rbx+0xBC]
                jmp %s
            ]], formatAddr(pAct), formatAddr(queryCallee), formatAddr(togEpilogue), formatAddr(fnTog + 0x5D)),
        },
        {
            at = hitAsy.address,
            size = 8,
            asm = string.format([[
                mov rax, %s
                mov rax, qword ptr [rax]
                test rax, rax
                jz cbmqol_asy_orig
                cmp byte ptr [rax+0x2C9], 0
                jne cbmqol_asy_orig
                cmp qword ptr [rax+0x208], rbx
                jne cbmqol_asy_orig
                mov rdx, qword ptr [rax+0x1110]
                test rdx, rdx
                jz cbmqol_asy_orig
                cmp byte ptr [rdx+0xBC], 0
                je cbmqol_asy_orig
                cmp dword ptr [rdx+0xBA4], 0
                jne cbmqol_asy_orig
                cmp dword ptr [rdx+0xB9C], 0
                jne cbmqol_asy_orig
                cmp dword ptr [rdx+0xB98], 0
                jne cbmqol_asy_orig
                sub rsp, 0x30
                call %s
                test eax, eax
                jz cbmqol_asy_after_frame
                mov rax, %s
                mov rax, qword ptr [rax]
                test rax, rax
                jz cbmqol_asy_after_frame
                mov rcx, qword ptr [rax+0x1110]
                test rcx, rcx
                jz cbmqol_asy_after_frame
                cmp byte ptr [rcx+0xBC], 0
                je cbmqol_asy_after_frame
                mov dword ptr [rbx+0x76C], 1
                xor edx, edx
                mov r8b, 1
                xor r9d, r9d
                mov byte ptr [rsp+0x20], 0
                mov byte ptr [rsp+0x28], 0
                call %s
            cbmqol_asy_after_frame:
                add rsp, 0x30
            cbmqol_asy_orig:
                mov eax, dword ptr [rbx+0x6D8]
                test eax, eax
                jmp %s
            ]], formatAddr(pAct), formatAddr(queryCallee), formatAddr(pAct), formatAddr(fnTog),
                formatAddr(hitAsy.address + 8)),
        },
    }

    for _, p in ipairs(plans) do
        p.original = readMemoryChunked(p.at, p.size)
        p.trampoline = EEex_JITNear({ p.asm })
    end

    EEex_DisableCodeProtection()
    local ok, err = pcall(function()
        for _, p in ipairs(plans) do
            assert(readMemoryChunked(p.at, p.size) == p.original, "UnpausedInventory hook site changed")
            EEex_JITAt(p.at, { "jmp short ", p.trampoline, " #ENDL" })
            for i = 5, p.size - 1 do
                EEex_WriteU8(p.at + i, 0x90)
            end
            local disp = signed32(EEex_Read32(p.at + 1))
            assert(EEex_Read8(p.at) % 256 == 0xE9 and p.at + 5 + disp == p.trampoline,
                "UnpausedInventory hook verification failed")
            for i = 5, p.size - 1 do
                assert(EEex_Read8(p.at + i) % 256 == 0x90, "UnpausedInventory nop verification failed")
            end
        end
    end)
    if not ok then
        for _, p in ipairs(plans) do
            for i = 1, #p.original do
                EEex_WriteU8(p.at + i - 1, p.original:byte(i))
            end
        end
    end
    EEex_EnableCodeProtection()
    assert(ok, err)

    state.unpausedInvInstalled = true
    state.unpausedInvStatus = "active; " .. build.name
    _G.CZUnpausedInventory = _G.CZUnpausedInventory or {}
    _G.CZUnpausedInventory.queued = true
    _G.CZUnpausedInventory.installed = true
    _G.CZUnpausedInventory.status = "managed by CBMQOL (" .. state.unpausedInvStatus .. ")"
end

-- ============================================================================
-- EEex Options UI Registration (v1.2.0 & v1.3.1 Compatible)
-- ============================================================================

function M.PopulateUiStrings()
    if type(_G.uiStrings) ~= "table" then
        _G.uiStrings = {}
    end
    for k, v in pairs(M.UI_STRINGS) do
        _G.uiStrings[k] = v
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

local function makeBridgeStorage(optionKey)
    if not _G.EEex_Options_Private_Storage then return nil end
    local storage = {}
    storage.__index = storage
    setmetatable(storage, _G.EEex_Options_Private_Storage)
    function storage:read(option)
        local v = M.GetOption(optionKey)
        if v ~= nil then return v end
        return option:_getDefault()
    end
    function storage:write(_, value)
        M.SetOption(optionKey, value)
    end
    storage.new = function(o)
        o = o or {}
        setmetatable(o, storage)
        return o
    end
    return storage
end

local function patchRadioGroup(optionID, entries)
    if type(_G.EEex_Options_Get) ~= "function" then return end
    local opt = _G.EEex_Options_Get(optionID)
    if not opt or not _G.EEex_Options_Option then return end
    opt._setWorkingValue = function(self, newValue, needCopy)
        newValue = _G.EEex_Options_Option._setWorkingValue(self, newValue, needCopy)
        for _, de in ipairs(entries) do
            de.widget.toggleState = (de.widget.toggleValue == newValue)
        end
        return newValue
    end
end

function M.RegisterOptions()
    if state.optionsRegistered then return true end
    M.LoadConfig(false)
    local ok, err = pcall(function()
        if not (_G.EEex_Options_AddTab
            and _G.EEex_Options_Register
            and _G.EEex_Options_Option
            and _G.EEex_Options_DisplayEntry
            and _G.EEex_Options_ToggleType
            and _G.EEex_Options_ToggleWidget
            and _G.EEex_Options_Widget
            and _G.EEex_Options_ClampedAccessor
            and _G.EEex_Options_Private_Storage) then
            return
        end

        M.PopulateUiStrings()

        local function registerOpt(id, key)
            local spec = M.OPTION_SPECS[key]
            local Storage = makeBridgeStorage(key)
            _G.EEex_Options_Register(id, _G.EEex_Options_Option.new({
                ["default"]  = spec.default,
                ["type"]     = _G.EEex_Options_ToggleType.new(),
                ["accessor"] = _G.EEex_Options_ClampedAccessor.new({ ["min"] = spec.min, ["max"] = spec.max }),
                ["storage"]  = Storage.new(),
            }))
        end

        registerOpt("CBMQOL_OOCMove", "OOCMovementSpeed")
        registerOpt("CBMQOL_OOCCast", "OOCCastingSpeed")
        registerOpt("CBMQOL_OOCAllies", "OOCAffectAllies")
        registerOpt("CBMQOL_FastTraps", "FastTraps")
        registerOpt("CBMQOL_UnpausedInv", "UnpausedInventory")

        local moveEntries = {
            _G.EEex_Options_DisplayEntry.new({
                ["optionID"]    = "CBMQOL_OOCMove",
                ["label"]       = "CBMQOL_OOCMove_Off",
                ["description"] = "CBMQOL_OOCMove_Desc",
                ["widget"]      = _G.EEex_Options_ToggleWidget.new({ ["toggleValue"] = 0, ["disallowToggleOff"] = true }),
            }),
            _G.EEex_Options_DisplayEntry.new({
                ["optionID"]    = "CBMQOL_OOCMove",
                ["label"]       = "CBMQOL_OOCMove_50",
                ["description"] = "CBMQOL_OOCMove_Desc",
                ["widget"]      = _G.EEex_Options_ToggleWidget.new({ ["toggleValue"] = 1, ["disallowToggleOff"] = true }),
            }),
            _G.EEex_Options_DisplayEntry.new({
                ["optionID"]    = "CBMQOL_OOCMove",
                ["label"]       = "CBMQOL_OOCMove_100",
                ["description"] = "CBMQOL_OOCMove_Desc",
                ["widget"]      = _G.EEex_Options_ToggleWidget.new({ ["toggleValue"] = 2, ["disallowToggleOff"] = true }),
            }),
            _G.EEex_Options_DisplayEntry.new({
                ["optionID"]    = "CBMQOL_OOCMove",
                ["label"]       = "CBMQOL_OOCMove_150",
                ["description"] = "CBMQOL_OOCMove_Desc",
                ["widget"]      = _G.EEex_Options_ToggleWidget.new({ ["toggleValue"] = 3, ["disallowToggleOff"] = true }),
            }),
        }

        local invEntries = {
            _G.EEex_Options_DisplayEntry.new({
                ["optionID"]    = "CBMQOL_UnpausedInv",
                ["label"]       = "CBMQOL_UnpausedInv_Off",
                ["description"] = "CBMQOL_UnpausedInv_Desc",
                ["widget"]      = _G.EEex_Options_ToggleWidget.new({ ["toggleValue"] = 0, ["disallowToggleOff"] = true }),
            }),
            _G.EEex_Options_DisplayEntry.new({
                ["optionID"]    = "CBMQOL_UnpausedInv",
                ["label"]       = "CBMQOL_UnpausedInv_Combat",
                ["description"] = "CBMQOL_UnpausedInv_Desc",
                ["widget"]      = _G.EEex_Options_ToggleWidget.new({ ["toggleValue"] = 1, ["disallowToggleOff"] = true }),
            }),
            _G.EEex_Options_DisplayEntry.new({
                ["optionID"]    = "CBMQOL_UnpausedInv",
                ["label"]       = "CBMQOL_UnpausedInv_Always",
                ["description"] = "CBMQOL_UnpausedInv_Desc",
                ["widget"]      = _G.EEex_Options_ToggleWidget.new({ ["toggleValue"] = 2, ["disallowToggleOff"] = true }),
            }),
        }

        _G.EEex_Options_AddTab("CBMQOL_Tab", function()
            return {
                -- Column 1: Out-of-Combat Speed
                {
                    _G.EEex_Options_DisplayEntry.new({
                        ["optionID"]    = "CBMQOL_OOCMove",
                        ["label"]       = "CBMQOL_OOCMove",
                        ["description"] = "CBMQOL_OOCMove_Desc",
                        ["widget"]      = setmetatable({}, _G.EEex_Options_Widget),
                        ["subOptions"]  = moveEntries,
                    }),
                    _G.EEex_Options_DisplayEntry.new({
                        ["optionID"]    = "CBMQOL_OOCCast",
                        ["label"]       = "CBMQOL_OOCCast",
                        ["description"] = "CBMQOL_OOCCast_Desc",
                        ["widget"]      = _G.EEex_Options_ToggleWidget.new(),
                    }),
                    _G.EEex_Options_DisplayEntry.new({
                        ["optionID"]    = "CBMQOL_OOCAllies",
                        ["label"]       = "CBMQOL_OOCAllies",
                        ["description"] = "CBMQOL_OOCAllies_Desc",
                        ["widget"]      = _G.EEex_Options_ToggleWidget.new(),
                    }),
                },
                -- Column 2: Exploration & Inventory
                {
                    _G.EEex_Options_DisplayEntry.new({
                        ["optionID"]    = "CBMQOL_FastTraps",
                        ["label"]       = "CBMQOL_FastTraps",
                        ["description"] = "CBMQOL_FastTraps_Desc",
                        ["widget"]      = _G.EEex_Options_ToggleWidget.new(),
                    }),
                    _G.EEex_Options_DisplayEntry.new({
                        ["optionID"]    = "CBMQOL_UnpausedInv",
                        ["label"]       = "CBMQOL_UnpausedInv",
                        ["description"] = "CBMQOL_UnpausedInv_Desc",
                        ["widget"]      = setmetatable({}, _G.EEex_Options_Widget),
                        ["subOptions"]  = invEntries,
                    }),
                },
            }
        end)

        local function seed(id)
            if type(_G.EEex_Options_Get) ~= "function" then return end
            local opt = _G.EEex_Options_Get(id)
            if opt and opt._read and opt._set then
                local val = opt:_read()
                if val ~= nil then
                    opt:_set(val, true)
                end
            end
        end
        seed("CBMQOL_OOCMove")
        seed("CBMQOL_OOCCast")
        seed("CBMQOL_OOCAllies")
        seed("CBMQOL_FastTraps")
        seed("CBMQOL_UnpausedInv")

        patchRadioGroup("CBMQOL_OOCMove", moveEntries)
        patchRadioGroup("CBMQOL_UnpausedInv", invEntries)

        state.optionsRegistered = true
    end)
    if not ok then
        logOnce("register_options", "EEex Options registration error: " .. tostring(err))
    end
    return state.optionsRegistered
end

-- ============================================================================
-- Startup Bootstrap
-- ============================================================================

function M.Start()
    M.LoadConfig(true)
    M.PopulateUiStrings()

    local okFt, errFt = pcall(installFastTrapsNative)
    if not okFt then
        state.fastTrapsStatus = "inactive: " .. tostring(errFt)
        logOnce("fast_traps", "Fast Traps inactive; native behavior retained: " .. tostring(errFt))
    end

    local okInv, errInv = pcall(installUnpausedInventoryNative)
    if not okInv then
        state.unpausedInvStatus = "inactive: " .. tostring(errInv)
        logOnce("unpaused_inv", "Unpaused Inventory inactive; native behavior retained: " .. tostring(errInv))
    end

    -- Re-seed EEex Options after INI is readable post-init.
    if state.optionsRegistered and type(_G.EEex_Options_Get) == "function" then
        for _, id in ipairs({ "CBMQOL_OOCMove", "CBMQOL_OOCCast", "CBMQOL_OOCAllies", "CBMQOL_FastTraps", "CBMQOL_UnpausedInv" }) do
            pcall(function()
                local opt = _G.EEex_Options_Get(id)
                if opt and opt._read and opt._set then
                    local val = opt:_read()
                    if val ~= nil then opt:_set(val, true) end
                end
            end)
        end
    end

    logOnce("started", string.format(
        "active v%s (OOCMove=%d, OOCCast=%d, Allies=%d, FastTraps=%s, UnpausedInv=%s)",
        M.VERSION,
        M.GetOption("OOCMovementSpeed"),
        M.GetOption("OOCCastingSpeed"),
        M.GetOption("OOCAffectAllies"),
        state.fastTrapsStatus,
        state.unpausedInvStatus
    ))
end

if not _G.EEex_Active then
    state.status = "inactive: EEex is required"
    return
end

-- Claim ownership ahead of legacy standalone M_CZFT / M_CZINVU (which load alphabetically later).
_G.CZFastTraps = _G.CZFastTraps or { status = "managed by CBMQOL" }
if not _G.CZFastTraps.installed then
    _G.CZFastTraps.queued = true
end
_G.CZUnpausedInventory = _G.CZUnpausedInventory or { status = "managed by CBMQOL" }
if not _G.CZUnpausedInventory.installed then
    _G.CZUnpausedInventory.queued = true
end

M.PopulateUiStrings()
M.RegisterOptions()

if not state.translationHooked and type(_G.EEex_Menu_AddTranslationLoadedListener) == "function" then
    state.translationHooked = true
    _G.EEex_Menu_AddTranslationLoadedListener(function()
        M.PopulateUiStrings()
    end)
end

if not state.afterMainHooked and type(_G.EEex_Menu_AddAfterMainFileLoadedListener) == "function" then
    state.afterMainHooked = true
    _G.EEex_Menu_AddAfterMainFileLoadedListener(function()
        M.PopulateUiStrings()
        if not state.optionsRegistered then
            M.RegisterOptions()
        end
    end)
end

if not state.listsHooked and type(_G.EEex_Opcode_AddListsResolvedListener) == "function" then
    state.listsHooked = true
    _G.EEex_Opcode_AddListsResolvedListener(function(sprite)
        pcall(M.ProcessSprite, sprite, false)
    end)
end

if not state.initializedHooked and type(_G.EEex_GameState_AddInitializedListener) == "function" then
    state.initializedHooked = true
    _G.EEex_GameState_AddInitializedListener(function()
        pcall(M.Start)
    end)
end

if not state.destroyedHooked and type(_G.EEex_GameState_AddDestroyedListener) == "function" then
    state.destroyedHooked = true
    _G.EEex_GameState_AddDestroyedListener(function()
        pcall(M.ResetSession)
    end)
end
