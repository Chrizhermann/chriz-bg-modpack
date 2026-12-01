-- Simultaneous opcode 174 (Play Sound) and rest/travel buff-expiry chime deduplication
-- (Baldur.exe 2.7.3.0). Coalesces identical op174 sounds fired in the same tick/adjacent tick
-- and collapses simultaneous delayed buff-expiry chimes (e.g. rest, travel, shared timers)
-- into a single chime without clipping or stacking. LuaJIT 2.1 and Lua 5.3 compatible.

CBMSND = CBMSND or {}
local S = CBMSND

local EXPIRY_SOUNDS = {
    EFF_E01 = true,
    EFF_E02 = true,
    EFF_E03 = true,
    EFF_E04 = true,
    EFF_E05 = true,
    EFF_E06 = true,
    EFF_E07 = true,
    EFF_E08 = true,
    EFF_M10 = true,
    EFF_M11A = true,
    EFF_M11B = true,
    EFF_M12B = true,
    EFF_M22A = true,
    EFF_M28 = true,
    EFF_M29 = true,
    EFF_P05 = true,
    EFF_P92 = true,
}

local function bit_and(a, b)
    if EEex_BAnd then
        return EEex_BAnd(a, b)
    end
    a = a % 4294967296
    b = b % 4294967296
    local r, p = 0, 1
    while a > 0 and b > 0 do
        if (a % 2 == 1) and (b % 2 == 1) then
            r = r + p
        end
        a = math.floor(a / 2)
        b = math.floor(b / 2)
        p = p * 2
    end
    return r
end

local function resrefUpper(val)
    if val == nil then return "" end
    if type(val) == "string" then return val:upper() end
    return (val:get() or ""):upper()
end

function S.reset()
    S.lastNow = nil
    S.lastExpiryTick = nil
    S.lastResTick = {}
end

S.reset()

-- Pure decision API (returns 1 to play, 0 to suppress).
function S.should_play(res, now, durationType, duration)
    res = resrefUpper(res)
    if res == "" or now == nil then
        return 1
    end

    -- Handle save reload / new game where m_gameTime moves backward.
    if S.lastNow ~= nil and now < S.lastNow then
        S.reset()
    end
    S.lastNow = now

    -- Same-sound anti-stacking across all opcode 174 sounds.
    local prevRes = S.lastResTick[res]
    if prevRes ~= nil and (now - prevRes) <= 1 then
        return 0
    end

    -- Buff-expiry burst coalescing (rest, travel, or simultaneous multi-buff expiry).
    local dtype = durationType or 0
    local dur = duration or 0
    local delayed = (bit_and(dtype, 0x1000) ~= 0) or (bit_and(dtype, 0xFF) == 4) or (dur > 0)
    local isExpiry = (delayed and EXPIRY_SOUNDS[res] == true)
        or (delayed and dur > 0 and (now - dur) >= 30)

    if isExpiry and S.lastExpiryTick ~= nil and (now - S.lastExpiryTick) <= 2 then
        return 0
    end

    S.lastResTick[res] = now
    if isExpiry then
        S.lastExpiryTick = now
    end
    return 1
end

if not (EEex_LabelDefault and EEex_HookBeforeCallWithLabels and EEex_GenLuaCall
        and EEex_DisableCodeProtection and EEex_EnableCodeProtection and EEex_ReadU8) then
    return
end

S.hook = S.hook or { status = "not installed" }

function CBMSND_ShouldPlay(effect)
    local ok, res = pcall(function()
        local worldTime = EngineGlobals and EngineGlobals.g_pBaldurChitin
            and EngineGlobals.g_pBaldurChitin.m_pObjectGame
            and EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_worldTime
        local now = worldTime and worldTime.m_gameTime or nil
        if now == nil then
            return 1
        end
        return S.should_play(
            resrefUpper(effect.m_res),
            now,
            effect.m_durationType,
            effect.m_duration
        )
    end)
    if ok then
        return res
    end
    return 1
end

(function()
    if S.hook.done then return end
    S.hook.done = true

    local callAddr = EEex_LabelDefault("CBMSND-PlaySoundEffect-Call", nil)
    if not callAddr then
        S.hook.status = "off: pattern not found"
        print("[CBMSND] spell sound deduplication: " .. S.hook.status)
        return
    end
    if EEex_ReadU8(callAddr) ~= 0xE8 then
        S.hook.status = "off: unexpected engine bytes"
        print("[CBMSND] spell sound deduplication: " .. S.hook.status)
        return
    end

    EEex_DisableCodeProtection()
    local ok, err = pcall(function()
        EEex_HookBeforeCallWithLabels(callAddr, {},
            EEex_FlattenTable({
                {[[
                    #MAKE_SHADOW_SPACE(80)
                    mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rcx
                    mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)], rdx
                    mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)], r8
                ]]},
                EEex_GenLuaCall("CBMSND_ShouldPlay", {
                    ["args"] = {
                        function(rspOffset) return {[[
                            mov rax, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                            mov qword ptr ss:[rsp+#$(1)], rax ]], {rspOffset}, [[ #ENDL
                        ]]}, "CGameEffect" end,
                    },
                    ["returnType"] = EEex_LuaCallReturnType.Number,
                }),
                {[[
                    jmp cbmsnd_after_call

                    call_error:
                    mov rax, 1

                    cbmsnd_after_call:
                    mov r8, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)]
                    mov rdx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)]
                    mov rcx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                    #DESTROY_SHADOW_SPACE

                    test rax, rax
                    jz #L(return_skip)
                ]]},
            })
        )
        if EEex_HookIntegrityWatchdog_IgnoreRegisters then
            EEex_HookIntegrityWatchdog_IgnoreRegisters(callAddr, {
                EEex_HookIntegrityWatchdogRegister.RAX,
                EEex_HookIntegrityWatchdogRegister.RCX,
                EEex_HookIntegrityWatchdogRegister.RDX,
                EEex_HookIntegrityWatchdogRegister.R8,
                EEex_HookIntegrityWatchdogRegister.R9,
                EEex_HookIntegrityWatchdogRegister.R10,
                EEex_HookIntegrityWatchdogRegister.R11,
            })
        end
        if EEex_HookIntegrityWatchdog_IgnoreRegistersForInstance then
            EEex_HookIntegrityWatchdog_IgnoreRegistersForInstance(callAddr, 0, {
                EEex_HookIntegrityWatchdogRegister.RAX,
                EEex_HookIntegrityWatchdogRegister.RCX,
                EEex_HookIntegrityWatchdogRegister.RDX,
                EEex_HookIntegrityWatchdogRegister.R8,
                EEex_HookIntegrityWatchdogRegister.R9,
                EEex_HookIntegrityWatchdogRegister.R10,
                EEex_HookIntegrityWatchdogRegister.R11,
            })
        end
    end)
    EEex_EnableCodeProtection()

    S.hook.status = ok and "active" or ("off: " .. tostring(err))
    if not ok then
        print("[CBMSND] spell sound deduplication: " .. S.hook.status)
    end
end)()
