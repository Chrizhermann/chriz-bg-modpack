-- Interrupted item windup personal-round (m_castCounter) refund (Baldur.exe / Icewind.exe 2.7.3.0).
-- CGameSprite::UseItem and CGameSprite::UseItemPoint start the 6-second personal round cooldown
-- (m_castCounter = 0) at tick 0 of windup, even though scrolls, wands, rods, usable items, and
-- ground-targeted thrown items take 20 ticks before firing or consuming a charge.
-- If that windup is cancelled or interrupted (movement, new order, target death/vanish) before
-- reaching projectile/effect delivery, this hook refunds m_castCounter = -1 without touching
-- pre-existing cooldowns.
-- CBMUSE.onStarted / onDelivered / evaluateCancel are pure Lua (Lua 5.3 and LuaJIT 2.1 testable).

CBMUSE = CBMUSE or {}
local U = CBMUSE

U.pending = U.pending or {}

function U.onStarted(pending, spriteId)
    if not spriteId then return end
    pending[spriteId] = true
end

function U.onDelivered(pending, spriteId)
    if not spriteId then return end
    pending[spriteId] = nil
end

-- Pure decision check on SetCurrAction / action cancellation:
-- Refunds (-1) strictly if THIS sprite started m_castCounter from -1 in UseItem/UseItemPoint
-- and has not yet reached delivery. Pre-existing cooldowns (pending[spriteId] == nil) keep
-- their timer untouched. Returns shouldRefund (bool).
function U.evaluateCancel(pending, spriteId, castCounter)
    if not spriteId or not pending[spriteId] then
        return false
    end
    pending[spriteId] = nil
    return (castCounter or -1) >= 0
end

if not (EEex_LabelDefault and EEex_HookBeforeCallWithLabels and EEex_HookAfterCallWithLabels
        and EEex_GenLuaCall and EEex_DisableCodeProtection and EEex_EnableCodeProtection
        and EEex_ReadU8 and EEex_PtrToUD) then
    return
end

U.hook = U.hook or { status = "not installed" }

function CBMUSE_OnAuraStarted(spritePtr)
    pcall(function()
        local sprite = EEex_PtrToUD(spritePtr, "CGameSprite")
        if sprite and sprite.m_id then
            U.onStarted(U.pending, sprite.m_id)
        end
    end)
    return 0
end

function CBMUSE_OnItemDelivered(spritePtr)
    pcall(function()
        local sprite = EEex_PtrToUD(spritePtr, "CGameSprite")
        if sprite and sprite.m_id then
            U.onDelivered(U.pending, sprite.m_id)
        end
    end)
    return 0
end

function U.onActionChanging(sprite)
    if not sprite or not sprite.m_id then return end
    if U.evaluateCancel(U.pending, sprite.m_id, sprite.m_castCounter) then
        sprite.m_castCounter = -1
    end
end

-- Wrap EEex's SetCurrAction listener so even NoAction() resets (e.g. target dies/vanishes
-- mid-windup) refund the pending item windup round cleanly.
if not U.actionHookWrapped then
    U.actionHookWrapped = true
    local prevOnSetCurrAction = EEex_Sprite_Hook_OnSetCurrAction
    EEex_Sprite_Hook_OnSetCurrAction = function(sprite)
        pcall(U.onActionChanging, sprite)
        if prevOnSetCurrAction then
            return prevOnSetCurrAction(sprite)
        end
    end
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

(function()
    if U.hook.done then return end
    U.hook.done = true

    local uiGetType = EEex_LabelDefault("CBMUSE-UseItem-GetTypeCall", nil)
    local uiDeliver = EEex_LabelDefault("CBMUSE-UseItem-DeliverCall", nil)
    local uipOrient = EEex_LabelDefault("CBMUSE-UseItemPoint-OrientCall", nil)
    local uipDeliver = EEex_LabelDefault("CBMUSE-UseItemPoint-DeliverCall", nil)

    if not uiGetType or not uiDeliver or not uipOrient or not uipDeliver then
        U.hook.status = "off: pattern not found"
        print("[CBMUSE] item round refund: " .. U.hook.status)
        return
    end
    for _, addr in ipairs({uiGetType, uiDeliver, uipOrient, uipDeliver}) do
        if EEex_ReadU8(addr) ~= 0xE8 then
            U.hook.status = "off: unexpected engine bytes"
            print("[CBMUSE] item round refund: " .. U.hook.status)
            return
        end
    end

    EEex_DisableCodeProtection()
    local ok, err = pcall(function()
        -- 1. UseItem: fired strictly on the tick where m_castCounter transitions -1 -> 0 (m_bStartedCasting == 1).
        with_jit_headroom(2400, function()
            EEex_HookBeforeCallWithLabels(uiGetType, {},
                EEex_FlattenTable({
                    {[[
                        cmp word ptr ds:[rbx+0x4990], 0
                        jne cbmuse_ui_start_skip
                        cmp dword ptr ds:[rbx+0x4994], 1
                        jne cbmuse_ui_start_skip

                        #MAKE_SHADOW_SPACE(96)
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rcx
                    ]]},
                    EEex_GenLuaCall("CBMUSE_OnAuraStarted", {
                        ["args"] = {
                            function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rbx #ENDL", {rspOffset}} end,
                        },
                        ["returnType"] = EEex_LuaCallReturnType.Number,
                    }),
                    {[[
                        call_error:
                        mov rcx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                        #DESTROY_SHADOW_SPACE

                        cbmuse_ui_start_skip:
                    ]]},
                })
            )
            if EEex_HookIntegrityWatchdog_IgnoreRegisters then
                EEex_HookIntegrityWatchdog_IgnoreRegisters(uiGetType, {
                    EEex_HookIntegrityWatchdogRegister.RAX,
                    EEex_HookIntegrityWatchdogRegister.RDX,
                    EEex_HookIntegrityWatchdogRegister.R8,
                    EEex_HookIntegrityWatchdogRegister.R9,
                    EEex_HookIntegrityWatchdogRegister.R10,
                    EEex_HookIntegrityWatchdogRegister.R11,
                })
            end
        end)

        -- 2. UseItemPoint: after OrientToPoint, if aligned (di == ax) and m_castCounter == -1,
        --    UseItemPoint will transition -1 -> 0 immediately afterwards on this tick.
        with_jit_headroom(2400, function()
            EEex_HookAfterCallWithLabels(uipOrient, {},
                EEex_FlattenTable({
                    {[[
                        cmp di, ax
                        jne cbmuse_uip_start_skip
                        cmp word ptr ds:[rbx+0x4990], -1
                        jne cbmuse_uip_start_skip

                        #MAKE_SHADOW_SPACE(96)
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rax
                    ]]},
                    EEex_GenLuaCall("CBMUSE_OnAuraStarted", {
                        ["args"] = {
                            function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rbx #ENDL", {rspOffset}} end,
                        },
                        ["returnType"] = EEex_LuaCallReturnType.Number,
                    }),
                    {[[
                        call_error:
                        mov rax, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                        #DESTROY_SHADOW_SPACE

                        cbmuse_uip_start_skip:
                    ]]},
                })
            )
            if EEex_HookIntegrityWatchdog_IgnoreRegisters then
                EEex_HookIntegrityWatchdog_IgnoreRegisters(uipOrient, {
                    EEex_HookIntegrityWatchdogRegister.RCX,
                    EEex_HookIntegrityWatchdogRegister.RDX,
                    EEex_HookIntegrityWatchdogRegister.R8,
                    EEex_HookIntegrityWatchdogRegister.R9,
                    EEex_HookIntegrityWatchdogRegister.R10,
                    EEex_HookIntegrityWatchdogRegister.R11,
                })
            end
        end)

        -- 3 & 4. Clear pending flag as soon as item delivery begins (DecodeProjectile).
        for _, deliverAddr in ipairs({uiDeliver, uipDeliver}) do
            with_jit_headroom(2400, function()
                EEex_HookBeforeCallWithLabels(deliverAddr, {},
                    EEex_FlattenTable({
                        {[[
                            #MAKE_SHADOW_SPACE(96)
                            mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rcx
                            mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)], rdx
                        ]]},
                        EEex_GenLuaCall("CBMUSE_OnItemDelivered", {
                            ["args"] = {
                                function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rbx #ENDL", {rspOffset}} end,
                            },
                            ["returnType"] = EEex_LuaCallReturnType.Number,
                        }),
                        {[[
                            call_error:
                            mov rdx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)]
                            mov rcx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                            #DESTROY_SHADOW_SPACE
                        ]]},
                    })
                )
                if EEex_HookIntegrityWatchdog_IgnoreRegisters then
                    EEex_HookIntegrityWatchdog_IgnoreRegisters(deliverAddr, {
                        EEex_HookIntegrityWatchdogRegister.RAX,
                        EEex_HookIntegrityWatchdogRegister.R8,
                        EEex_HookIntegrityWatchdogRegister.R9,
                        EEex_HookIntegrityWatchdogRegister.R10,
                        EEex_HookIntegrityWatchdogRegister.R11,
                    })
                end
            end)
        end
    end)
    EEex_EnableCodeProtection()

    U.hook.status = ok and "active" or ("off: " .. tostring(err))
    if not ok then print("[CBMUSE] item round refund: " .. U.hook.status) end
end)()
