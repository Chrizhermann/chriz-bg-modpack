-- Isometric ground-space cone hit geometry and matching AoE template alignment (Baldur.exe / Icewind.exe 2.7.3.0).
-- CProjectileArea::AreaEffect previously passed raw screen (dx, dy) to CVidPoly::IsPtInArc instead
-- of scaling dy by 4/3 into isometric ground coordinates, narrowing North/South cones and widening
-- East/West cones, and measured angles from proj.m_pos (shifted forward to the caster's hand),
-- creating a point-blank blind spot directly in front of the caster.
-- CInfinity::RenderAOE also snapped aim to 22.5-degree steps with ry = 9/16 * rx and 12-degree arcs.
-- Both hit detection and template rendering now share true 4:3 isometric ground geometry anchored on
-- the caster with a 24 px close-range virtual apex setback (within forward hemisphere).
-- CBMCON.point_in_cone and CBMCON.compute_arc are pure Lua (LuaJIT and Lua 5.3 compatible).

CBMCON = CBMCON or {}
local C = CBMCON
local atan2 = math.atan2 or math.atan
local PI = math.pi
local RAD_TO_DEG = 180 / PI
local DEG_TO_RAD = PI / 180
local ISO_Y_SCALE = 4 / 3

C.CLOSE_RANGE_GRACE_PX = 24
C.SOURCE_ORIGIN_MAX_OFFSET = 80

-- Pack a finite number into an IEEE-754 float32 unsigned 32-bit integer (pure Lua).
function C.float32_bits(x)
    if x == 0 then return 0 end
    local sign = 0
    if x < 0 then sign = 0x80000000; x = -x end
    local exp = 0
    local m = x
    while m >= 2 do m = m * 0.5; exp = exp + 1 end
    while m < 1 and exp > -126 do m = m * 2; exp = exp - 1 end
    if exp <= -126 and m < 1 then
        local frac = math.floor(m * 8388608 + 0.5)
        return sign + frac
    end
    local frac = math.floor((m - 1) * 8388608 + 0.5)
    if frac >= 8388608 then frac = 0; exp = exp + 1 end
    local biased = exp + 127
    if biased >= 255 then return sign + 0x7F800000 end
    return sign + biased * 8388608 + frac
end

local function norm_aim_ground(origX, origY, aimX, aimY)
    local gx = (aimX or 0) - (origX or 0)
    local gy = ((aimY or 0) - (origY or 0)) * ISO_Y_SCALE
    local len = math.sqrt(gx * gx + gy * gy)
    if len < 1e-6 then
        return 0, 1
    end
    return gx / len, gy / len
end

-- Exact isometric ground-space cone check with close-range forward grace.
-- gracePx shifts the ray apex backward along -uAim so enemies standing right in front of the caster
-- are not missed by a zero-width cone tip, while targets strictly behind the caster still miss.
function C.point_in_cone(origX, origY, aimX, aimY, targetX, targetY, coneWidth, gracePx)
    local w = coneWidth or 90
    if w >= 360 then return true end
    if w <= 0 then return false end

    if w > 180 then
        local backAimX = (origX or 0) - ((aimX or 0) - (origX or 0))
        local backAimY = (origY or 0) - ((aimY or 0) - (origY or 0))
        return not C.point_in_cone(origX, origY, backAimX, backAimY, targetX, targetY, 360 - w, 0)
    end

    local tgtGX = (targetX or 0) - (origX or 0)
    local tgtGY = ((targetY or 0) - (origY or 0)) * ISO_Y_SCALE
    if tgtGX == 0 and tgtGY == 0 then
        return true
    end

    local uX, uY = norm_aim_ground(origX, origY, aimX, aimY)
    local fwd = tgtGX * uX + tgtGY * uY
    local grace = gracePx
    if grace == nil then grace = C.CLOSE_RANGE_GRACE_PX end

    if grace > 0 and fwd < -8 then
        return false
    end

    local relGX = tgtGX + grace * uX
    local relGY = tgtGY + grace * uY
    local relLenSq = relGX * relGX + relGY * relGY
    if relLenSq < 1e-6 then
        return true
    end

    local halfDeg = math.floor(w / 2)
    if halfDeg < 1 then halfDeg = 1 end
    if halfDeg > 89 then halfDeg = 89 end
    local cosHalf = math.cos(halfDeg * DEG_TO_RAD) - 1e-6
    local dot = (relGX * uX + relGY * uY) / math.sqrt(relLenSq)
    return dot >= cosHalf
end

-- Exact cone ellipse geometry matching C.point_in_cone in 4:3 isometric ground space:
-- Since ry = 0.75 * rx, ellipse point (rx * cos(theta), 0.75 * rx * sin(theta)) maps to ground
-- (rx * cos(theta), rx * sin(theta)), so DrawEllipseArc's parametric theta equals the true
-- isometric ground angle directly.
function C.compute_arc(origX, origY, aimX, aimY, baseR, pulse, coneWidth)
    local rx = baseR + (pulse or 0)
    if rx < 1 then rx = 1 end
    local ry = rx * 0.75

    local uX, uY = norm_aim_ground(origX, origY, aimX, aimY)
    local thetaAim = atan2(uY, uX) * RAD_TO_DEG

    local halfDeg = math.floor((coneWidth or 90) / 2)
    if halfDeg < 1 then halfDeg = 1 end
    if halfDeg > 179 then halfDeg = 179 end

    local step = 2
    local sweepDeg = math.floor(((2 * halfDeg) / step) + 0.5) * step
    if sweepDeg < step then sweepDeg = step end
    if sweepDeg > 358 then sweepDeg = 358 end

    local rotDeg = math.floor((thetaAim - 0.5 * sweepDeg) + 0.5) % 360
    return rx, ry, sweepDeg, rotDeg
end

if not (EEex_LabelDefault and EEex_HookBeforeCallWithLabels and EEex_GenLuaCall
        and EEex_DisableCodeProtection and EEex_EnableCodeProtection
        and EEex_Malloc and EEex_WriteU32 and EEex_WriteU8 and EEex_ReadU8
        and EEex_ReadU16 and EEex_Read32 and EEex_UDToPtr) then
    return
end

C.hook = C.hook or { status = "not installed", template = "not installed", hit = "not installed" }

local function expected_call(addr)
    return EEex_ReadU8(addr) == 0xE8
end

local function expected_step(addr)
    return EEex_ReadU8(addr) == 0xBF and EEex_ReadU8(addr + 1) == 0x0C
        and EEex_ReadU8(addr + 2) == 0x00 and EEex_ReadU8(addr + 3) == 0x00 and EEex_ReadU8(addr + 4) == 0x00
end

local rxCell = EEex_Malloc(4)
local ryCell = EEex_Malloc(4)
local rotCell = EEex_Malloc(4)

local function to_s32(v)
    if v > 0x7FFFFFFF then return v - 0x100000000 end
    return v
end

function CBMCON_Prepare(origPt, aimX, aimY, baseR, pulse, coneWidth)
    local origX = to_s32(EEex_Read32(origPt))
    local origY = to_s32(EEex_Read32(origPt + 4))
    pulse = to_s32(pulse)
    baseR = to_s32(baseR)
    aimX = to_s32(aimX)
    aimY = to_s32(aimY)
    coneWidth = to_s32(coneWidth)

    local rx, ry, sweepDeg, rotDeg = C.compute_arc(origX, origY, aimX, aimY, baseR, pulse, coneWidth)
    EEex_WriteU32(rxCell, C.float32_bits(rx))
    EEex_WriteU32(ryCell, C.float32_bits(ry))
    EEex_WriteU32(rotCell, rotDeg)
    return sweepDeg
end

function CBMCON_CheckConeHit(projPtr, targetPtr, projPosPtr, isReflex)
    local ok, res = pcall(function()
        local projX = to_s32(EEex_Read32(projPosPtr))
        local projY = to_s32(EEex_Read32(projPosPtr + 4))
        local origX, origY = projX, projY

        if EEex_GameObject_Get then
            local srcId = to_s32(EEex_Read32(projPtr + 0x68))
            if srcId and srcId ~= -1 then
                local src = EEex_GameObject_Get(srcId)
                if src and src.m_pos then
                    local sx, sy = src.m_pos.x, src.m_pos.y
                    local dx = sx - projX
                    local dy = (sy - projY) * ISO_Y_SCALE
                    if dx * dx + dy * dy <= C.SOURCE_ORIGIN_MAX_OFFSET * C.SOURCE_ORIGIN_MAX_OFFSET then
                        origX, origY = sx, sy
                    end
                end
            end
        end

        local aimX = to_s32(EEex_Read32(projPtr + 0xF8))
        local aimY = to_s32(EEex_Read32(projPtr + 0xFC))
        local coneWidth = EEex_ReadU16(projPtr + 0x428)
        local targetX = to_s32(EEex_Read32(targetPtr + 0x0C))
        local targetY = to_s32(EEex_Read32(targetPtr + 0x10))

        local hit = C.point_in_cone(origX, origY, aimX, aimY, targetX, targetY, coneWidth, C.CLOSE_RANGE_GRACE_PX)
        if isReflex ~= 0 then
            return hit and 0 or 1
        end
        return hit and 1 or 0
    end)
    if ok then return res end
    print("[CBMCON] cone hit check error: " .. tostring(res))
    return -1
end

local function with_jit_headroom(minBytes, fn)
    local skipped = {}
    if EEex_Assembly_Private_AllocNearItr then
        for _, _, entry in EEex_Assembly_Private_AllocNearItr() do
            if entry.size >= minBytes then break end
            entry.reserved = true
            skipped[#skipped + 1] = entry
        end
    end
    local ok, err = pcall(fn)
    for _, entry in ipairs(skipped) do entry.reserved = false end
    if not ok then error(err, 0) end
end

local function install_hit_hook(addr, isReflex)
    with_jit_headroom(2400, function()
        EEex_HookBeforeCallWithLabels(addr, {},
        EEex_FlattenTable({
            {[[
                #MAKE_SHADOW_SPACE(96)
                mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rcx
                mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)], rdx
                mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)], r8
            ]]},
            EEex_GenLuaCall("CBMCON_CheckConeHit", {
                ["args"] = {
                    function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rsi #ENDL", {rspOffset}} end,
                    function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rdi #ENDL", {rspOffset}} end,
                    function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], r13 #ENDL", {rspOffset}} end,
                    function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], " .. tostring(isReflex) .. " #ENDL", {rspOffset}} end,
                },
                ["returnType"] = EEex_LuaCallReturnType.Number,
            }),
            {[[
                jmp cbmcon_hit_after

                call_error:
                mov rax, -1

                cbmcon_hit_after:
                mov r8, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)]
                mov rdx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)]
                mov rcx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                #DESTROY_SHADOW_SPACE

                cmp rax, 0
                jl #L(return)
                jmp #L(return_skip)
            ]]},
        })
    )
        if EEex_HookIntegrityWatchdog_IgnoreRegisters then
            EEex_HookIntegrityWatchdog_IgnoreRegisters(addr, {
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
end

(function()
    if C.hook.done then return end
    C.hook.done = true

    local callAddr = EEex_LabelDefault("CBMCON-RenderAOE-DrawConeCall", nil)
    local stepAddr = EEex_LabelDefault("CBMCON-DrawEllipseArc-ConeStep", nil)
    local coneHitAddr = EEex_LabelDefault("CBMCON-AreaEffect-ConeArcCall", nil)
    local reflexHitAddr = EEex_LabelDefault("CBMCON-AreaEffect-ReflexArcCall", nil)

    if not callAddr or not stepAddr or not coneHitAddr or not reflexHitAddr then
        C.hook.status = "off: pattern not found"
        print("[CBMCON] cone system: " .. C.hook.status)
        return
    end
    if not expected_call(callAddr) or not expected_step(stepAddr)
            or not expected_call(coneHitAddr) or not expected_call(reflexHitAddr) then
        C.hook.status = "off: unexpected engine bytes"
        print("[CBMCON] cone system: " .. C.hook.status)
        return
    end

    EEex_DisableCodeProtection()
    local ok, err = pcall(function()
        -- Smooth 2-degree cone arc steps instead of 12-degree steps in DrawEllipseArc.
        EEex_WriteU8(stepAddr + 1, 2)

        with_jit_headroom(2400, function()
            EEex_HookBeforeCallWithLabels(callAddr, {},
                EEex_FlattenTable({
                    {[[
                        #MAKE_SHADOW_SPACE(112)
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rcx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)], rdx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)], r9
                    ]]},
                    EEex_GenLuaCall("CBMCON_Prepare", {
                        ["args"] = {
                            function(rspOffset) return {[[
                                mov rax, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)]
                                mov qword ptr ss:[rsp+#$(1)], rax ]], {rspOffset}, [[ #ENDL
                            ]]} end,
                            function(rspOffset) return {[[
                                mov eax, dword ptr ds:[rbp+0x67]
                                mov qword ptr ss:[rsp+#$(1)], rax ]], {rspOffset}, [[ #ENDL
                            ]]} end,
                            function(rspOffset) return {[[
                                mov eax, dword ptr ds:[rbp+0x6B]
                                mov qword ptr ss:[rsp+#$(1)], rax ]], {rspOffset}, [[ #ENDL
                            ]]} end,
                            function(rspOffset) return {[[
                                mov eax, r14d
                                mov qword ptr ss:[rsp+#$(1)], rax ]], {rspOffset}, [[ #ENDL
                            ]]} end,
                            function(rspOffset) return {[[
                                mov eax, esi
                                mov qword ptr ss:[rsp+#$(1)], rax ]], {rspOffset}, [[ #ENDL
                            ]]} end,
                            function(rspOffset) return {[[
                                mov eax, r15d
                                mov qword ptr ss:[rsp+#$(1)], rax ]], {rspOffset}, [[ #ENDL
                            ]]} end,
                        },
                        ["returnType"] = EEex_LuaCallReturnType.Number,
                    }),
                    {[[
                        jmp cbmcon_after_call

                        call_error:
                        mov rax, -1

                        cbmcon_after_call:
                        mov r9, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)]
                        mov rdx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)]
                        mov rcx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                        #DESTROY_SHADOW_SPACE

                        cmp rax, 0
                        jl cbmcon_done

                        mov r8d, eax
                        mov r10, #$(1) ]], {rxCell}, [[ #ENDL
                        mov eax, dword ptr ds:[r10]
                        mov dword ptr ss:[rsp+0x20], eax
                        mov r10, #$(1) ]], {ryCell}, [[ #ENDL
                        mov eax, dword ptr ds:[r10]
                        mov dword ptr ss:[rsp+0x28], eax
                        mov r10, #$(1) ]], {rotCell}, [[ #ENDL
                        mov eax, dword ptr ds:[r10]
                        mov dword ptr ss:[rsp+0x48], eax

                        cbmcon_done:
                    ]]},
                })
            )
            if EEex_HookIntegrityWatchdog_IgnoreRegisters then
                EEex_HookIntegrityWatchdog_IgnoreRegisters(callAddr, {
                    EEex_HookIntegrityWatchdogRegister.RAX,
                    EEex_HookIntegrityWatchdogRegister.R8,
                    EEex_HookIntegrityWatchdogRegister.R10,
                    EEex_HookIntegrityWatchdogRegister.R11,
                })
            end
            if EEex_HookIntegrityWatchdog_IgnoreStackSizes then
                EEex_HookIntegrityWatchdog_IgnoreStackSizes(callAddr, {{0x20, 4}, {0x28, 4}, {0x48, 4}})
            end
        end)

        install_hit_hook(coneHitAddr, 0)
        install_hit_hook(reflexHitAddr, 1)
    end)
    EEex_EnableCodeProtection()

    C.hook.template = ok and "active" or ("off: " .. tostring(err))
    C.hook.hit = ok and "active" or ("off: " .. tostring(err))
    C.hook.status = ok and "active" or ("off: " .. tostring(err))
    if not ok then print("[CBMCON] cone system: " .. C.hook.status) end
end)()
