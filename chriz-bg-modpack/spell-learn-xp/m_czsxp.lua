-- Chriz Once-Per-Spell Learning XP 0.1.0 (Component 710, Challenge Mode).
-- Windows x64, engine 2.7.3.0 (BG:EE, SoD, BG2:EE, EET, IWD:EE) and 2.6.6.0 (BG2:EE / EET),
-- EEex v1.2.0 / v1.3.1 (Lua 5.1 / 5.2 / LuaJIT).
--
-- Prevents a single character from earning spell-learning XP (opcode 147 /
-- CGameEffectLearnSpell::ApplyEffect -> CInfGame::AddPartyXP) more than once
-- for the same spell resref — including learn -> erase -> re-learn loops,
-- erasing pre-existing/starting/NPC spells to re-scribe them, or duplicate
-- op147 applications while a spell is already in the spellbook.
--
-- Re-learning into the spellbook itself stays allowed (normal roll, scroll
-- consumption, and AddKnownSpell*); only the duplicate AddPartyXP call is skipped.
-- Tracking is per character (saved via EEex sprite marshal handler "CZSXP") so
-- another mage or bard in the party still receives normal XP for their first learn.

CZSpellLearnXP = CZSpellLearnXP or { status = 'not initialized' }
local state = CZSpellLearnXP
if state.queued then return end
state.queued = true

local MARSHAL_KEY = 'CZSXP'
local SCHEMA_VERSION = 1
local SCRATCH_SIZE = 32
local SCRATCH_RESREF_OFF = 0
local SCRATCH_ADDED_OFF = 12
local SCRATCH_SPRITE_OFF = 16
local PRIEST_LIST_MIN_OFF = 0x7C8
local INNATE_LIST_OFF = 0xB48
local NOTIFY_COOLDOWN_TICKS = 15

local function log(message)
    state.status = message
    if state.logged then return end
    state.logged = true
    message = tostring(message):gsub('[\r\n]+', ' ')
    if io and io.open then
        local f = io.open('chriz_spell_learn_xp.log', 'a')
        if f then
            f:write('Chriz Spell Learn XP: ' .. message .. '\n')
            f:close()
            return
        end
    end
    print('Chriz Spell Learn XP: ' .. message) -- engine log only
end

local function bytes(hex)
    return (hex:gsub('%x%x', function(pair) return string.char(tonumber(pair, 16)) end))
end

local function signed32(v)
    v = v % 0x100000000
    return v >= 0x80000000 and v - 0x100000000 or v
end

local function writeU32(address, value)
    value = math.floor(tonumber(value) or 0) % 0x100000000
    for i = 0, 3 do
        EEex_WriteU8(address + i, math.floor(value / (256 ^ i)) % 256)
    end
end

local function isTruthy(value)
    if value == true then return true end
    if type(value) == 'number' then return value ~= 0 end
    return false
end

local function sanitizeResref(raw)
    if type(raw) ~= 'string' then return nil end
    local nul = raw:find('\0', 1, true)
    if nul then raw = raw:sub(1, nul - 1) end
    raw = raw:match('^%s*(.-)%s*$')
    if not raw or raw == '' or #raw > 8 then return nil end
    local upper = raw:upper()
    for i = 1, #upper do
        local b = upper:byte(i)
        if b < 0x21 or b > 0x7E then
            return nil
        end
    end
    return upper
end

local function getWorldTick()
    if type(state._tickOverride) == 'number' then
        return state._tickOverride
    end
    local ok, ticks = pcall(function()
        return EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_worldTime.m_gameTime
    end)
    if ok and type(ticks) == 'number' then
        return ticks
    end
    return nil
end

local function isGermanUI()
    if type(_G.Infinity_GetINIString) ~= 'function' then return false end
    local ok, lang = pcall(_G.Infinity_GetINIString, 'Language', 'Text', '')
    return ok and type(lang) == 'string' and lang:lower():find('de_de', 1, true) ~= nil
end

local function notifySkipped(resref)
    if state.notifyEnabled == false then return false end
    if type(_G.Infinity_DisplayString) ~= 'function' then return false end
    local tick = getWorldTick()
    if tick ~= nil and state.lastNotifyTick == tick and state.lastNotifyResref == resref then
        return false
    end
    if tick ~= nil and type(state.lastNotifyTick) == 'number'
        and state.lastNotifyResref == resref
        and (tick - state.lastNotifyTick) >= 0
        and (tick - state.lastNotifyTick) < NOTIFY_COOLDOWN_TICKS then
        return false
    end
    state.lastNotifyTick = tick
    state.lastNotifyResref = resref
    local msg
    if isGermanUI() then
        msg = '[Challenge Mode] Keine doppelte Erfahrung f\195\188r erneutes Lernen von ' .. resref .. '.'
    else
        msg = '[Challenge Mode] No duplicate experience for re-learning ' .. resref .. '.'
    end
    local ok = pcall(_G.Infinity_DisplayString, msg)
    return ok
end

local function loadConfig()
    if state.configEnabled ~= nil then
        return state.configEnabled
    end
    local value = 1
    if type(_G.Infinity_GetINIValue) == 'function' then
        local ok, raw = pcall(_G.Infinity_GetINIValue, 'Challenge Mode', 'OncePerSpellLearnXP', 1)
        if ok and raw ~= nil and raw ~= '' then
            local num = tonumber(raw)
            if num ~= nil then
                value = (num ~= 0) and 1 or 0
            elseif raw == false then
                value = 0
            end
        end
    end
    state.configEnabled = value
    return value
end

function CZSpellLearnXP.ReloadConfig()
    state.configEnabled = nil
    return loadConfig()
end

function CZSpellLearnXP.SetEnabled(enabled)
    local clean = (enabled == true or tonumber(enabled) == 1) and 1 or 0
    state.configEnabled = clean
    if type(_G.Infinity_SetINIValue) == 'function' then
        pcall(_G.Infinity_SetINIValue, 'Challenge Mode', 'OncePerSpellLearnXP', clean)
    end
end

function CZSpellLearnXP.IsEnabled()
    local chm = _G.CBRCHM
    if type(chm) == 'table' and type(chm.IsRuleActive) == 'function' then
        local ok, active = pcall(chm.IsRuleActive, 'OncePerSpellLearnXP')
        if ok then
            return isTruthy(active)
        end
    end
    if loadConfig() ~= 1 then
        return false
    end
    if type(chm) == 'table' and type(chm.IsActive) == 'function' then
        local ok, active = pcall(chm.IsActive)
        if ok and not isTruthy(active) then
            return false
        end
    end
    return true
end

local GENERIC_ACTOR_KEYS = {
    [''] = true, ['NONE'] = true, ['NULL'] = true, ['COPY'] = true,
    ['FAMILIAR'] = true, ['CHARBASE'] = true, ['DEFAULT'] = true,
    ['PC'] = true, ['CHARGEN'] = true,
}

state.actorLedgers = state.actorLedgers or {}

local function sanitizeActorKey(raw)
    if type(raw) ~= 'string' then return nil end
    local nul = raw:find('\0', 1, true)
    if nul then raw = raw:sub(1, nul - 1) end
    raw = raw:match('^%s*(.-)%s*$')
    if not raw or raw == '' or #raw > 32 then return nil end
    local upper = raw:upper()
    if GENERIC_ACTOR_KEYS[upper] then return nil end
    for i = 1, #upper do
        local b = upper:byte(i)
        if b < 0x21 or b > 0x7E then
            return nil
        end
    end
    return upper
end

local function getActorKey(sprite)
    if sprite == nil then return nil end
    local okCopy, inCopy = pcall(function() return sprite.m_bInCopy end)
    if okCopy and isTruthy(inCopy) then
        return nil
    end
    local raw = nil
    local okField, sn = pcall(function() return sprite.m_scriptName end)
    if okField and sn ~= nil then
        if type(sn) == 'string' then
            raw = sn
        else
            local okGet, s = pcall(function() return sn:get() end)
            if okGet and type(s) == 'string' then
                raw = s
            else
                local okPch, s2 = pcall(function() return sn.m_pchData:get() end)
                if okPch and type(s2) == 'string' then raw = s2 end
            end
        end
    end
    return sanitizeActorKey(raw)
end

local function isProtagonistSprite(sprite)
    if sprite == nil then return false end
    local okFlag, flag = pcall(function() return sprite._isPlayer1 end)
    if okFlag and flag == true then return true end
    local okMatch, matched = pcall(function()
        local game = EngineGlobals and EngineGlobals.g_pBaldurChitin and EngineGlobals.g_pBaldurChitin.m_pObjectGame
        if not game then return false end
        local n = tonumber(game.m_nCharacters) or 0
        if n < 1 then return false end
        local sid = sprite.m_id
        if type(sid) ~= 'number' or sid <= 0 then return false end
        return game.m_characters:get(0) == sid
    end)
    return okMatch and matched == true
end

local function getActorLedger(actorKey, create)
    if not actorKey then return nil end
    local ledger = state.actorLedgers[actorKey]
    if type(ledger) ~= 'table' then
        if not create then return nil end
        ledger = {}
        state.actorLedgers[actorKey] = ledger
    end
    return ledger
end

local function getSpriteLedger(sprite, create)
    if sprite == nil then return nil end
    local ok, aux = pcall(EEex_GetUDAux, sprite)
    if not ok or type(aux) ~= 'table' then return nil end
    local ledger = aux[MARSHAL_KEY]
    if type(ledger) ~= 'table' then
        if not create then return nil end
        ledger = {}
        aux[MARSHAL_KEY] = ledger
    end
    return ledger
end

local function hasCreditedSpell(sprite, resref)
    local clean = sanitizeResref(resref)
    if not clean then return false end
    local ledger = getSpriteLedger(sprite, false)
    if ledger and ledger[clean] == 1 then
        return true
    end
    local actorKey = getActorKey(sprite)
    if actorKey then
        local aLedger = getActorLedger(actorKey, false)
        if aLedger and aLedger[clean] == 1 then
            return true
        end
    end
    return false
end

local function markCreditedSpell(sprite, resref)
    local clean = sanitizeResref(resref)
    if not clean then return false end
    local ledger = getSpriteLedger(sprite, true)
    if not ledger then return false end
    ledger[clean] = 1
    local actorKey = getActorKey(sprite)
    if actorKey then
        local aLedger = getActorLedger(actorKey, true)
        if aLedger then aLedger[clean] = 1 end
    end
    return true
end

local function exportSprite(sprite)
    if _G.EEex ~= nil and type(_G.EEex.IsMarshallingCopy) == 'function' then
        local okCopy, isCopy = pcall(_G.EEex.IsMarshallingCopy)
        if okCopy and isCopy then
            return {}
        end
    end
    local copy = {}
    local count = 0
    local ledger = getSpriteLedger(sprite, false)
    local actorKey = getActorKey(sprite)
    if ledger then
        for key, val in pairs(ledger) do
            if isTruthy(val) then
                local clean = sanitizeResref(key)
                if clean and not copy[clean] then
                    copy[clean] = 1
                    count = count + 1
                end
            end
        end
        if actorKey and count > 0 then
            local aLedger = getActorLedger(actorKey, true)
            if aLedger then
                for clean, _ in pairs(copy) do
                    aLedger[clean] = 1
                end
            end
        end
    end
    local actorsCopy = nil
    local actorCount = 0
    if isProtagonistSprite(sprite) then
        actorsCopy = {}
        for rawDv, spellMap in pairs(state.actorLedgers) do
            local dv = sanitizeActorKey(rawDv)
            if dv and type(spellMap) == 'table' then
                local sub = {}
                local subCount = 0
                for rawRes, val in pairs(spellMap) do
                    if isTruthy(val) then
                        local clean = sanitizeResref(rawRes)
                        if clean and not sub[clean] then
                            sub[clean] = 1
                            subCount = subCount + 1
                        end
                    end
                end
                if subCount > 0 then
                    actorsCopy[dv] = sub
                    actorCount = actorCount + 1
                end
            end
        end
    end
    if count == 0 and actorCount == 0 then
        return {}
    end
    local result = { v = SCHEMA_VERSION, spells = copy }
    if actorCount > 0 then
        result.actors = actorsCopy
    end
    return result
end

local function importSprite(sprite, read)
    if type(read) ~= 'table' then return end
    local spells = read.spells
    if type(spells) == 'table' then
        local ledger = nil
        local actorKey = getActorKey(sprite)
        local aLedger = nil
        for key, val in pairs(spells) do
            if isTruthy(val) then
                local clean = sanitizeResref(key)
                if clean then
                    if not ledger then
                        ledger = getSpriteLedger(sprite, true)
                        if not ledger then return end
                    end
                    ledger[clean] = 1
                    if actorKey then
                        if not aLedger then aLedger = getActorLedger(actorKey, true) end
                        if aLedger then aLedger[clean] = 1 end
                    end
                end
            end
        end
    end
    local actors = read.actors
    if type(actors) == 'table' then
        for rawDv, spellMap in pairs(actors) do
            local dv = sanitizeActorKey(rawDv)
            if dv and type(spellMap) == 'table' then
                local aLedger = nil
                for rawRes, val in pairs(spellMap) do
                    if isTruthy(val) then
                        local clean = sanitizeResref(rawRes)
                        if clean then
                            if not aLedger then aLedger = getActorLedger(dv, true) end
                            if aLedger then aLedger[clean] = 1 end
                        end
                    end
                end
            end
        end
    end
end

local function readScratchResref()
    local buf = state.scratchBuf
    if not buf then return nil end
    local raw = EEex_ReadLString(buf + SCRATCH_RESREF_OFF, 8)
    return sanitizeResref(raw)
end

local function onRemoved(sprite, resrefOverride)
    if sprite == nil then return end
    local resref = resrefOverride ~= nil and sanitizeResref(resrefOverride) or readScratchResref()
    if not resref then return end
    markCreditedSpell(sprite, resref)
end

local function gateLearnXP(sprite, xpAmount, addedNew, resrefOverride)
    local resref = resrefOverride ~= nil and sanitizeResref(resrefOverride) or readScratchResref()
    if not resref then return 1 end
    local added = tonumber(addedNew)
    local alreadyCredited = (added == 0) or hasCreditedSpell(sprite, resref)
    -- Always record the spell even when Challenge Mode is toggled off so players
    -- cannot disable the rule, re-scribe for XP, and toggle it back on.
    markCreditedSpell(sprite, resref)
    local xp = tonumber(xpAmount) or 0
    if CZSpellLearnXP.IsEnabled() and alreadyCredited and xp > 0 then
        notifySkipped(resref)
        return 0
    end
    return 1
end

state._test = {
    MARSHAL_KEY = MARSHAL_KEY,
    SCHEMA_VERSION = SCHEMA_VERSION,
    sanitizeResref = sanitizeResref,
    getActorKey = getActorKey,
    hasCreditedSpell = hasCreditedSpell,
    markCreditedSpell = markCreditedSpell,
    exportSprite = exportSprite,
    importSprite = importSprite,
    onRemoved = onRemoved,
    gate = gateLearnXP,
    reloadConfig = CZSpellLearnXP.ReloadConfig,
    setEnabled = CZSpellLearnXP.SetEnabled,
    isEnabled = CZSpellLearnXP.IsEnabled,
    notifySkipped = notifySkipped,
}

local function install()
    -- ReadLString stops at NUL; bounded chunks plus explicit NULs preserve binary
    -- data without LuaJIT/ffi. Small reads also bound the binding's stack allocation.
    local function read(address, n)
        local parts = {}
        while n > 0 do
            local limit = math.min(n, 1024)
            local part = EEex_ReadLString(address, limit)
            parts[#parts + 1] = part
            address = address + #part
            n = n - #part
            if #part < limit then
                parts[#parts + 1] = '\0'
                address = address + 1
                n = n - 1
            end
        end
        return table.concat(parts)
    end

    local base = EEex_GetImageBase()
    assert(read(base, 2) == 'MZ', 'unsupported executable header')
    local peOffset = EEex_Read32(base + 0x3C)
    assert(peOffset >= 0x40 and peOffset <= 0x800, 'invalid PE header offset')
    local pe = base + peOffset
    assert(read(pe, 4) == 'PE\0\0' and EEex_Read16(pe + 4) % 0x10000 == 0x8664, 'unsupported executable format')
    local count = EEex_Read16(pe + 6)
    local optsize = EEex_Read16(pe + 20)
    assert(count > 0 and count <= 96 and optsize >= 112 and peOffset + 24 + optsize + count * 40 <= 0x1000,
        'invalid executable sections')
    assert(EEex_Read16(pe + 24) == 0x20B, 'unsupported optional header')
    local imageSize = EEex_Read32(pe + 24 + 56)

    -- Official Windows x64 builds verified byte-for-byte. Byte guards below stay mandatory.
    local builds = {
        [0x6A18D6DC] = { size = 0x3524000, name = 'BG:EE / SoD 2.7.3.0' },
        [0x6A18D73D] = { size = 0x3532000, name = 'BG2:EE / EET 2.7.3.0' },
        [0x6A18D7E9] = { size = 0x3563000, name = 'IWD:EE 2.7.3.0' },
        [0x609437B3] = { size = 0x3530000, name = 'BG2:EE / EET 2.6.6.0' },
    }
    local build = builds[EEex_Read32(pe + 8)]
    assert(build and build.size == imageSize, 'unsupported engine build')

    local execSections = {}
    for i = 0, count - 1 do
        local section = pe + 24 + optsize + i * 40
        local size = EEex_Read32(section + 8)
        local rva = EEex_Read32(section + 12)
        if math.floor(EEex_Read32(section + 36) / 0x20000000) % 2 == 1 then
            assert(rva > 0 and size > 0 and rva + size <= imageSize, 'invalid executable section bounds')
            execSections[#execSections + 1] = {
                first = base + rva,
                last = base + rva + size,
                text = read(base + rva, size),
            }
        end
    end

    local function findUnique(label, hex)
        local pat = bytes(hex)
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
        assert(#hits == 1, 'unsupported or modified engine: expected one ' .. label .. ' pattern, found ' .. #hits)
        return hits[1]
    end

    local function checkAt(fn, label, offset, hex)
        local expected = bytes(hex)
        assert(read(fn + offset, #expected) == expected,
            'engine layout mismatch in ' .. label .. ' at ' .. string.format('%X', offset))
    end

    -- Never match or guard fnLearn + 0x12B..0x181 so Component 470 (M_CZSL.lua)
    -- can coexist regardless of which module initializes first.
    local hitLearn = findUnique('LearnSpell_XP',
        '0FBF8A282500003BD97D2B0FBF822A250000443BC07D1F85DB781B4585C07816488B8218250000')
    local fnLearn = hitLearn.address - 0x1EC
    assert(fnLearn >= hitLearn.first and fnLearn + 0x262 <= hitLearn.last, 'invalid LearnSpell bounds')
    checkAt(fnLearn, 'LearnSpell', 0x000, '405356415441564883EC38')
    checkAt(fnLearn, 'LearnSpell', 0x18F, '418D5DFF498BCE498D54243083ED01')
    checkAt(fnLearn, 'LearnSpell', 0x1C1, '498B06498BCEFF5020')
    checkAt(fnLearn, 'LearnSpell', 0x244, '8B542468488B8990100000E8')
    checkAt(fnLearn, 'LearnSpell', 0x254, '48833F004C8B6C2428488B6C2478')

    local hitRem = findUnique('RemoveKnownSpellMage',
        '4963C04C6BC0384981C0500900004C03C1E92AFFFFFF')
    local fnRem = hitRem.address - 0xC0
    assert(fnRem >= hitRem.first and fnRem + 0xD6 <= hitRem.last, 'invalid RemoveKnownSpell bounds')
    checkAt(fnRem, 'RemoveKnownSpell', 0x00, '48895C240848896C24104889742420574883EC30')
    checkAt(fnRem, 'RemoveKnownSpell', 0x77, '488BD3488BCDE8')
    checkAt(fnRem, 'RemoveKnownSpell', 0x82, 'BA0C000000488BCF')

    local scratchBuf = EEex_Malloc(SCRATCH_SIZE)
    assert(type(scratchBuf) == 'number' and scratchBuf > 0, 'scratch buffer allocation failed')
    for i = 0, SCRATCH_SIZE - 1 do
        EEex_WriteU8(scratchBuf + i, 0)
    end
    state.scratchBuf = scratchBuf

    CBM_SpellLearnXP_Gate = function(sprite, xpAmount, addedNew)
        local ok, res = pcall(gateLearnXP, sprite, xpAmount, addedNew)
        if ok and type(res) == 'number' then
            return res
        end
        return 1 -- fail-soft: preserve native XP award on unexpected Lua fault
    end

    CBM_SpellLearnXP_OnRemoved = function(sprite)
        pcall(onRemoved, sprite)
    end

    -- Prepare both Lua bridge callees before touching any executable code bytes.
    local gateCallee = EEex_JITNear(EEex_FlattenTable({
        { '#STACK_MOD(8) #ENDL' },
        EEex_GenLuaCall('CBM_SpellLearnXP_Gate', {
            args = {
                function(offset) return { 'mov qword ptr ss:[rsp+#$(1)], rcx #ENDL', { offset } }, 'CGameSprite' end,
                function(offset) return { 'mov qword ptr ss:[rsp+#$(1)], rdx #ENDL', { offset } } end,
                function(offset) return { 'mov qword ptr ss:[rsp+#$(1)], r8 #ENDL', { offset } } end,
            },
            returnType = EEex_LuaCallReturnType.Number,
            labelSuffix = '_czsxp_gate',
        }),
        { 'jmp done_czsxp_gate #ENDL call_error_czsxp_gate: #ENDL mov eax, 1 #ENDL done_czsxp_gate: #ENDL #DESTROY_SHADOW_SPACE #ENDL ret #ENDL' },
    }))
    assert(type(gateCallee) == 'number' and gateCallee > 0, 'gate callee allocation failed')

    local eraseCallee = EEex_JITNear(EEex_FlattenTable({
        { '#STACK_MOD(8) #ENDL' },
        EEex_GenLuaCall('CBM_SpellLearnXP_OnRemoved', {
            args = {
                function(offset) return { 'mov qword ptr ss:[rsp+#$(1)], rcx #ENDL', { offset } }, 'CGameSprite' end,
            },
            labelSuffix = '_czsxp_erase',
        }),
        { 'call_error_czsxp_erase: #ENDL #DESTROY_SHADOW_SPACE #ENDL ret #ENDL' },
    }))
    assert(type(eraseCallee) == 'number' and eraseCallee > 0, 'erase callee allocation failed')

    -- Numeric addresses stay as separate table elements so EEex formats them
    -- with exact 64-bit decimal precision instead of Lua %.14g notation.
    local plans = {
        {
            at = fnLearn + 0x1C1,
            size = 6,
            asm = {
                'mov rcx, ', scratchBuf, ' #ENDL ',
                'mov dword ptr [rcx + 12], eax #ENDL ',
                'mov rax, qword ptr [r14] #ENDL ',
                'mov rcx, r14 #ENDL ',
                'jmp ', fnLearn + 0x1C7, ' #ENDL',
            },
        },
        {
            at = fnLearn + 0x248,
            size = 7,
            asm = {
                'mov rcx, qword ptr [rcx + 0x1090] #ENDL ',
                'push rcx #ENDL ',
                'push rdx #ENDL ',
                'sub rsp, 0x20 #ENDL ',
                'mov rax, ', scratchBuf, ' #ENDL ',
                'mov r9, qword ptr [r12 + 0x30] #ENDL ',
                'mov qword ptr [rax], r9 #ENDL ',
                'mov byte ptr [rax + 8], 0 #ENDL ',
                'mov r8d, dword ptr [rax + 12] #ENDL ',
                'movsxd rdx, edx #ENDL ',
                'mov rcx, r14 #ENDL ',
                'call ', gateCallee, ' #ENDL ',
                'add rsp, 0x20 #ENDL ',
                'pop rdx #ENDL ',
                'pop rcx #ENDL ',
                'test eax, eax #ENDL ',
                'jz czsxp_skip_xp #ENDL ',
                'jmp ', fnLearn + 0x24F, ' #ENDL ',
                'czsxp_skip_xp: #ENDL ',
                'jmp ', fnLearn + 0x254, ' #ENDL',
            },
        },
        {
            at = fnRem + 0x00,
            size = 5,
            asm = {
                'mov rax, ', scratchBuf, ' #ENDL ',
                'mov qword ptr [rax + 16], rcx #ENDL ',
                'mov qword ptr [rsp + 8], rbx #ENDL ',
                'jmp ', fnRem + 0x05, ' #ENDL',
            },
        },
        {
            at = fnRem + 0x77,
            size = 6,
            asm = {
                'mov rax, ', scratchBuf, ' #ENDL ',
                'mov rcx, qword ptr [rax + 16] #ENDL ',
                'test rcx, rcx #ENDL ',
                'jz czsxp_rem_done #ENDL ',
                'mov r9, rbp #ENDL ',
                'sub r9, rcx #ENDL ',
                'cmp r9, ', PRIEST_LIST_MIN_OFF, ' #ENDL ',
                'jb czsxp_rem_done #ENDL ',
                'cmp r9, ', INNATE_LIST_OFF, ' #ENDL ',
                'jae czsxp_rem_done #ENDL ',
                'sub rsp, 0x20 #ENDL ',
                'mov r8, qword ptr [rsi] #ENDL ',
                'mov qword ptr [rax], r8 #ENDL ',
                'mov byte ptr [rax + 8], 0 #ENDL ',
                'call ', eraseCallee, ' #ENDL ',
                'add rsp, 0x20 #ENDL ',
                'czsxp_rem_done: #ENDL ',
                'mov rdx, rbx #ENDL ',
                'mov rcx, rbp #ENDL ',
                'jmp ', fnRem + 0x7D, ' #ENDL',
            },
        },
    }

    for _, p in ipairs(plans) do
        p.original = read(p.at, p.size)
        p.trampoline = EEex_JITNear(p.asm)
        assert(type(p.trampoline) == 'number' and p.trampoline > 0, 'trampoline allocation failed')
    end

    EEex_DisableCodeProtection()
    local ok, err = pcall(function()
        for _, p in ipairs(plans) do
            assert(read(p.at, p.size) == p.original, 'hook site changed during installation')
            if p.size == 7 then
                EEex_JITAt(p.at, { 'jmp short ', p.trampoline, ' #ENDL nop #ENDL nop #ENDL' })
            elseif p.size == 6 then
                EEex_JITAt(p.at, { 'jmp short ', p.trampoline, ' #ENDL nop #ENDL' })
            else
                EEex_JITAt(p.at, { 'jmp short ', p.trampoline, ' #ENDL' })
            end
            local disp = signed32(EEex_Read32(p.at + 1))
            assert(EEex_Read8(p.at) % 256 == 0xE9 and p.at + 5 + disp == p.trampoline,
                'hook write verification failed')
            for i = 5, p.size - 1 do
                assert(EEex_Read8(p.at + i) % 256 == 0x90, 'hook nop verification failed')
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

    EEex_GameState_AddDestroyedListener(function()
        state.actorLedgers = {}
        state.lastNotifyTick = nil
        state.lastNotifyResref = nil
        if state.scratchBuf then
            writeU32(state.scratchBuf + SCRATCH_ADDED_OFF, 0)
            for i = 0, 7 do
                EEex_WriteU8(state.scratchBuf + SCRATCH_SPRITE_OFF + i, 0)
            end
        end
    end)

    state.gateCallee = gateCallee
    state.eraseCallee = eraseCallee
    state.hookSites = {
        learnResult = fnLearn + 0x1C1,
        learnXP = fnLearn + 0x248,
        removeEntry = fnRem + 0x00,
        removeFound = fnRem + 0x77,
    }
    state.installed = true
    log('active; ' .. build.name .. '; once-per-character spell-learning XP guard installed')
end

if not EEex_Active then
    log('inactive: EEex is required')
    return
end
for _, name in ipairs({
    'EEex_GameState_AddInitializedListener', 'EEex_GameState_AddDestroyedListener',
    'EEex_Sprite_AddMarshalHandlers', 'EEex_GetUDAux',
    'EEex_GetImageBase', 'EEex_ReadLString',
    'EEex_Read8', 'EEex_Read16', 'EEex_Read32', 'EEex_WriteU8',
    'EEex_Malloc', 'EEex_JITNear', 'EEex_JITAt',
    'EEex_DisableCodeProtection', 'EEex_EnableCodeProtection',
    'EEex_GenLuaCall', 'EEex_FlattenTable',
}) do
    if type(_G[name]) ~= 'function' then
        log('inactive: missing EEex API ' .. name)
        return
    end
end
if type(_G.EEex_LuaCallReturnType) ~= 'table' or type(_G.EEex_LuaCallReturnType.Number) ~= 'number' then
    log('inactive: missing EEex API EEex_LuaCallReturnType')
    return
end

if not state.marshalRegistered then
    state.marshalRegistered = true
    EEex_Sprite_AddMarshalHandlers(MARSHAL_KEY, exportSprite, importSprite)
end

EEex_GameState_AddInitializedListener(function()
    if state.attempted then return end
    state.attempted = true
    local ok, err = pcall(install)
    if not ok then log('inactive; native behavior retained: ' .. tostring(err)) end
end)
