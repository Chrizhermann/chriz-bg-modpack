-- Ranged / magical weapon depletion safety & quick-weapon target preservation (Baldur.exe / Icewind.exe 2.7.3.0).
-- 1. When a party member's magical ranged weapon (Melf's Minute Meteors, Energy Blades, etc.),
--    thrown weapon stack, or quiver stack runs out of charges or expires by duration/dispel while
--    they are attacking from range:
--      - If another matching quiver or backup ranged weapon is equipped, switch to it seamlessly
--        and keep attacking.
--      - Otherwise, equip their best melee weapon (never leaving them on bare fists after summoned
--        weapons expire) and halt the active attack order in place so they do not charge into melee.
-- 2. When the player manually switches weapons via an actionbar Quick Weapon slot while attacking a
--    target, re-queue the Attack order against that same target with the new weapon.
-- CBMRNG.resolveDepletion and CBMRNG.packCommand are pure Lua (Lua 5.3 and LuaJIT 2.1 testable).

CBMRNG = CBMRNG or {}
local R = CBMRNG

R.SLOT_FIST = 10
R.SLOT_AMMO_FIRST = 11
R.SLOT_AMMO_LAST = 14
R.SLOT_MISC19 = 34
R.SLOT_WEAPON_FIRST = 35
R.SLOT_WEAPON_LAST = 38

R.CMD_NO_CHANGE = 0xFF
R.CMD_EQUIP_MELEE = 0xFE
R.CMD_FLAG_STOP = 0x10000

R.ATTACK_ACTIONS = {
    [3] = true,    -- Attack
    [94] = true,   -- GroupAttack
    [98] = true,   -- AttackNoSound
    [105] = true,  -- AttackOneRound
    [134] = true,  -- AttackReevaluate
}

-- Pure packing helper: bits 0..7 = slot (0..38, 0xFF keep, 0xFE equip melee), bits 8..15 = ability,
-- bit 16 (0x10000) = halt active Attack order. Returns 0 when nothing needs doing.
function R.packCommand(slotCmd, abilIdx, stopAttack)
    local sc = slotCmd or R.CMD_NO_CHANGE
    local ab = (abilIdx or 0) % 256
    local stopBit = stopAttack and R.CMD_FLAG_STOP or 0
    if sc == R.CMD_NO_CHANGE and not stopAttack then
        return 0
    end
    return (sc % 256) + ab * 256 + stopBit
end

-- Pure decision logic for ranged weapon/ammo depletion or expiry.
-- state = {
--   isParty = bool,
--   prevWasRanged = bool,
--   prevSlot = int,
--   curSlot = int,
--   curIsRanged = bool,
--   backupRanged = { slot = int, ability = int } or nil,
--   actionID = int,
--   fromUnequip = bool,
--   worldActive = bool,
-- }
-- Returns { slotCmd = int, ability = int, stopAttack = bool, notify = bool }.
function R.resolveDepletion(state)
    local noop = { slotCmd = R.CMD_NO_CHANGE, ability = 0, stopAttack = false, notify = false }
    if not state or not state.isParty then
        return noop
    end

    local isAttacking = R.ATTACK_ACTIONS[state.actionID or 0] == true
    local wasMagicalWeapon = (state.prevSlot == R.SLOT_MISC19)
    if not state.prevWasRanged and not wasMagicalWeapon then
        return noop
    end
    if state.fromUnequip and not isAttacking and not wasMagicalWeapon then
        return noop
    end
    if state.worldActive == false and not isAttacking and not wasMagicalWeapon then
        return noop
    end

    -- Engine fallback (e.g. EquipNextAmmo) already switched to another valid ranged slot.
    if state.curIsRanged then
        return noop
    end

    -- Prefer another equipped thrown weapon or launcher+ammo stack if available.
    if state.backupRanged and state.backupRanged.slot ~= nil then
        return {
            slotCmd = state.backupRanged.slot,
            ability = state.backupRanged.ability or 0,
            stopAttack = false,
            notify = false,
        }
    end

    -- No ranged option left: do not leave mage/archer stuck on SLOT_FIST after expiry,
    -- and halt any active Attack order so they hold position instead of charging into melee.
    local slotCmd = R.CMD_NO_CHANGE
    if (state.prevWasRanged or wasMagicalWeapon) and state.curSlot == R.SLOT_FIST then
        slotCmd = R.CMD_EQUIP_MELEE
    elseif isAttacking and state.prevWasRanged and state.curSlot == R.SLOT_FIST then
        slotCmd = R.CMD_EQUIP_MELEE
    end

    local shouldStop = isAttacking and state.prevWasRanged
    return {
        slotCmd = slotCmd,
        ability = 0,
        stopAttack = shouldStop,
        notify = shouldStop,
    }
end

if not (EEex_LabelDefault and EEex_HookBeforeCallWithLabels and EEex_HookBeforeAndAfterCallWithLabels
        and EEex_GenLuaCall and EEex_DisableCodeProtection and EEex_EnableCodeProtection
        and EEex_Malloc and EEex_WriteU32 and EEex_ReadU8 and EEex_ReadU16
        and EEex_Read32 and EEex_ReadPtr and EEex_UDToPtr and EEex_PtrToUD) then
    return
end

R.hook = R.hook or { status = "not installed" }

local cmdCell = EEex_Malloc(4)
EEex_WriteU32(cmdCell, 0)

local function to_s32(v)
    if v > 0x7FFFFFFF then return v - 0x100000000 end
    return v
end

local function decode_call_target(callAddr)
    local rel = to_s32(EEex_Read32(callAddr + 1))
    return callAddr + 5 + rel
end

local function is_party_member(sprite)
    if not sprite or not EEex_Sprite_GetPortraitIndex then return false end
    return EEex_Sprite_GetPortraitIndex(sprite) >= 0
end

local function read_item_slot_ptr(spritePtr, slot)
    if not spritePtr or slot == nil or slot < 0 or slot > 38 then return 0 end
    return EEex_ReadPtr(spritePtr + 0xFC0 + slot * 8)
end

local function item_header_ptr(itemPtr)
    if not itemPtr or itemPtr == 0 then return 0 end
    local ok, ptr = pcall(function()
        local item = EEex_PtrToUD(itemPtr, "CItem")
        local pRes = item and item.pRes
        if not pRes then return 0 end
        local hdr = pRes.pHeader
        if not hdr and pRes.Demand then
            hdr = pRes:Demand()
        end
        return hdr and EEex_UDToPtr(hdr) or 0
    end)
    if ok and ptr and ptr ~= 0 then return ptr end
    return 0
end

local function read_ability_info(itemPtr, abIdx)
    local hdr = item_header_ptr(itemPtr)
    if hdr == 0 then return nil end
    local abCnt = EEex_ReadU16(hdr + 0x68)
    if abCnt == 0 then return nil end
    local idx = abIdx or 0
    if idx < 0 or idx >= abCnt then idx = 0 end
    local abOff = EEex_Read32(hdr + 0x64)
    local ab = hdr + abOff + idx * 0x38
    local usesOff = (idx == 1 and 0x1E) or (idx == 2 and 0x20) or 0x1C
    return {
        type = EEex_ReadU8(ab + 0x00),
        range = EEex_ReadU16(ab + 0x0E),
        maxCharges = EEex_ReadU16(ab + 0x22),
        depletion = EEex_ReadU16(ab + 0x24),
        uses = EEex_ReadU16(itemPtr + usesOff),
    }
end

local function has_usable_charges(info)
    if not info then return false end
    if info.maxCharges == 0 or info.depletion == 0 then return true end
    return info.uses > 0
end

local function is_ranged_selection(spritePtr, slot, abilIdx, overrideItemPtr)
    if slot == nil then return false end
    if slot >= R.SLOT_AMMO_FIRST and slot <= R.SLOT_AMMO_LAST then
        return true
    end
    local itemPtr = read_item_slot_ptr(spritePtr, slot)
    if itemPtr == 0 and overrideItemPtr and overrideItemPtr ~= 0 then
        itemPtr = overrideItemPtr
    end
    if itemPtr == 0 then return false end
    local info = read_ability_info(itemPtr, abilIdx)
    if not info then return false end
    if info.type == 2 or info.type == 4 then
        return true
    end
    if slot == R.SLOT_MISC19 and info.range and info.range > 4 then
        return true
    end
    return false
end

local function find_backup_ranged(sprite, spritePtr, excludeSlot)
    -- First look for any usable ammo in quiver slots (11..14) that matches a currently equipped launcher.
    for q = R.SLOT_AMMO_FIRST, R.SLOT_AMMO_LAST do
        if q ~= excludeSlot then
            local ammoPtr = read_item_slot_ptr(spritePtr, q)
            if ammoPtr ~= 0 then
                local info = read_ability_info(ammoPtr, 0)
                if info and has_usable_charges(info) then
                    local ok, launcher, lSlot = pcall(function()
                        local hdr = item_header_ptr(ammoPtr)
                        if hdr ~= 0 and EEex_ReadU16(hdr + 0x68) > 0 then
                            local ab = EEex_PtrToUD(hdr + EEex_Read32(hdr + 0x64), "Item_ability_st")
                            if ab then return sprite:getLauncher(ab) end
                        end
                        return nil, -1
                    end)
                    if ok and launcher and lSlot >= R.SLOT_WEAPON_FIRST and lSlot <= R.SLOT_WEAPON_LAST then
                        return { slot = q, ability = 0 }
                    end
                end
            end
        end
    end
    -- Next look for any thrown ranged weapon ability in quick weapon slots (35..38).
    for s = R.SLOT_WEAPON_FIRST, R.SLOT_WEAPON_LAST do
        if s ~= excludeSlot then
            local wPtr = read_item_slot_ptr(spritePtr, s)
            if wPtr ~= 0 then
                local hdr = item_header_ptr(wPtr)
                if hdr ~= 0 then
                    local abCnt = EEex_ReadU16(hdr + 0x68)
                    for a = 0, abCnt - 1 do
                        local info = read_ability_info(wPtr, a)
                        if info and info.type == 2 and has_usable_charges(info) then
                            return { slot = s, ability = a }
                        end
                    end
                end
            end
        end
    end
    return nil
end

local function is_world_screen_active()
    if worldScreen and e and e.GetActiveEngine then
        local ok, same = pcall(function() return e:GetActiveEngine() == worldScreen end)
        if ok then return same end
    end
    return true
end

local function capture_pending(spritePtr, fromUnequip, excludeSlot, overrideItemPtr)
    local ok, rec = pcall(function()
        local sprite = EEex_PtrToUD(spritePtr, "CGameSprite")
        if not is_party_member(sprite) then
            return nil
        end
        local prevSlot = EEex_ReadU8(spritePtr + 0x10F8)
        if excludeSlot ~= nil and prevSlot ~= excludeSlot then
            local exPtr = overrideItemPtr or read_item_slot_ptr(spritePtr, excludeSlot)
            local exInfo = exPtr ~= 0 and read_ability_info(exPtr, 0) or nil
            -- Track launcher ammo exhaustion or matching slot removal.
            local prevIsLauncher = is_ranged_selection(spritePtr, prevSlot, EEex_ReadU16(spritePtr + 0x10FA))
            if not prevIsLauncher and not exInfo then
                return nil
            end
        end
        local prevAbil = EEex_ReadU16(spritePtr + 0x10FA)
        local prevRanged = is_ranged_selection(spritePtr, prevSlot, prevAbil, overrideItemPtr)
        return {
            prevSlot = prevSlot,
            prevAbil = prevAbil,
            prevWasRanged = prevRanged,
            excludeSlot = excludeSlot or prevSlot,
            actionID = sprite.m_curAction.m_actionID,
            fromUnequip = fromUnequip,
        }
    end)
    if ok then return rec end
    return nil
end

local function evaluate_pending(spritePtr, auxKey, keepActionID)
    EEex_WriteU32(cmdCell, 0)
    local ok, shouldRun = pcall(function()
        local sprite = EEex_PtrToUD(spritePtr, "CGameSprite")
        local aux = EEex_GetUDAux(sprite)
        local pending = aux[auxKey]
        aux[auxKey] = nil
        if not pending or not is_party_member(sprite) then
            return 0
        end

        local curSlot = EEex_ReadU8(spritePtr + 0x10F8)
        local curAbil = EEex_ReadU16(spritePtr + 0x10FA)
        local curIsRanged = is_ranged_selection(spritePtr, curSlot, curAbil)
        if pending.fromUnequip and curSlot == pending.prevSlot then
            curIsRanged = false
        end
        local backup = nil
        if not curIsRanged and (pending.prevWasRanged or pending.prevSlot == R.SLOT_MISC19) then
            backup = find_backup_ranged(sprite, spritePtr, pending.excludeSlot or pending.prevSlot)
        end

        local curAct = sprite.m_curAction.m_actionID
        local actionID = (curAct ~= 0 and curAct) or (keepActionID and pending.actionID or 0)
        local decision = R.resolveDepletion({
            isParty = true,
            prevWasRanged = pending.prevWasRanged,
            prevSlot = pending.prevSlot,
            curSlot = curSlot,
            curIsRanged = curIsRanged,
            backupRanged = backup,
            actionID = actionID,
            fromUnequip = pending.fromUnequip,
            worldActive = is_world_screen_active(),
        })

        local packed = R.packCommand(decision.slotCmd, decision.ability, decision.stopAttack)
        if decision.notify and Infinity_DisplayString and EEex_Sprite_GetName then
            local name = EEex_Sprite_GetName(sprite) or ""
            if name ~= "" then
                Infinity_DisplayString(name .. ": Ranged weapon depleted - holding position.")
            end
        end

        if packed ~= 0 then
            EEex_WriteU32(cmdCell, packed)
            return 1
        end
        return 0
    end)
    return ok and shouldRun or 0
end

function CBMRNG_BeforeDeplete(spritePtr, depletedSlot)
    pcall(function()
        local sprite = EEex_PtrToUD(spritePtr, "CGameSprite")
        EEex_GetUDAux(sprite).cbmRngDepletePending = capture_pending(spritePtr, false, depletedSlot, nil)
    end)
    return 0
end

function CBMRNG_AfterDeplete(spritePtr)
    return evaluate_pending(spritePtr, "cbmRngDepletePending", true)
end

function CBMRNG_BeforeDestroy(spritePtr, removedSlot, removedItemPtr)
    pcall(function()
        local sprite = EEex_PtrToUD(spritePtr, "CGameSprite")
        local aux = EEex_GetUDAux(sprite)
        local prevSlot = EEex_ReadU8(spritePtr + 0x10F8)
        if prevSlot ~= removedSlot then
            aux.cbmRngDestroyPending = nil
            return
        end
        aux.cbmRngDestroyPending = capture_pending(spritePtr, true, removedSlot, removedItemPtr)
    end)
    return 0
end

function CBMRNG_AfterDestroy(spritePtr)
    return evaluate_pending(spritePtr, "cbmRngDestroyPending", true)
end

function CBMRNG_BeforeUnequipFist(spritePtr)
    pcall(function()
        local sprite = EEex_PtrToUD(spritePtr, "CGameSprite")
        EEex_GetUDAux(sprite).cbmRngUnequipPending = capture_pending(spritePtr, true, nil, nil)
    end)
    return 0
end

function CBMRNG_AfterUnequipFist(spritePtr)
    local skip = false
    pcall(function()
        local sprite = EEex_PtrToUD(spritePtr, "CGameSprite")
        if EEex_GetUDAux(sprite).cbmRngDepletePending ~= nil then
            EEex_GetUDAux(sprite).cbmRngUnequipPending = nil
            skip = true
        end
    end)
    if skip then
        EEex_WriteU32(cmdCell, 0)
        return 0
    end
    return evaluate_pending(spritePtr, "cbmRngUnequipPending", true)
end

local pendingQuickTarget = nil

function CBMRNG_BeforeQuickWeapon(spritePtr)
    pendingQuickTarget = nil
    pcall(function()
        local sprite = EEex_PtrToUD(spritePtr, "CGameSprite")
        if not is_party_member(sprite) then return end
        local act = sprite.m_curAction
        if not act or not R.ATTACK_ACTIONS[act.m_actionID] then return end
        local targetId = act.m_acteeID and act.m_acteeID.m_Instance or -1
        if targetId and targetId ~= -1 and EEex_GameObject_Get then
            local target = EEex_GameObject_Get(targetId)
            if target then
                pendingQuickTarget = {
                    spriteId = sprite.m_id,
                    targetId = targetId,
                    actionID = act.m_actionID,
                    specificID = act.m_specificID or 0,
                }
            end
        end
    end)
    return 0
end

function CBMRNG_AfterQuickWeapon()
    local saved = pendingQuickTarget
    pendingQuickTarget = nil
    if not saved or not EEex_GameObject_Get or not EEex_Action_ParseResponseString then
        return 0
    end
    pcall(function()
        local sprite = EEex_GameObject_Get(saved.spriteId)
        local target = EEex_GameObject_Get(saved.targetId)
        if not sprite or not target then return end
        local curSlot = EEex_ReadU8(EEex_UDToPtr(sprite) + 0x10F8)
        if curSlot == R.SLOT_FIST then return end
        local scriptFile = EEex_Action_ParseResponseString("Attack(Myself)")
        if not scriptFile then return end
        EEex_Utility_IterateCPtrList(scriptFile.m_curResponse.m_actionList, function(pAction)
            pAction.m_actionID = saved.actionID
            pAction.m_acteeID.m_Instance = saved.targetId
            pAction.m_specificID = saved.specificID
            sprite:virtual_InsertAction(pAction)
            return true
        end)
        scriptFile:free()
    end)
    return 0
end

local function emit_command_exec(spriteReg, selectWeaponAddr, equipMeleeAddr, dropPathAddr, dropSearchAddr, noActionAddr, pfx)
    local lblDone = pfx .. "_done"
    local lblMelee = pfx .. "_melee"
    local lblStop = pfx .. "_chkstop"
    return {[[
        mov r10, #$(1) ]], {cmdCell}, [[ #ENDL
        mov eax, dword ptr ds:[r10]
        test eax, eax
        jz ]], lblDone, [[ #ENDL

        mov r11d, eax
        and eax, 0FFh
        cmp eax, 0FEh
        je ]], lblMelee, [[ #ENDL
        cmp eax, 26h
        ja ]], lblStop, [[ #ENDL

        ; Call CGameSprite::SelectWeaponAbility(sprite, slot, abil, 1, 1)
        movzx edx, al
        mov r8d, r11d
        shr r8d, 8
        and r8d, 0FFh
        mov r9b, 1
        mov rcx, ]], spriteReg, [[ #ENDL
        mov r10, #$(1) ]], {selectWeaponAddr}, [[ #ENDL
        sub rsp, 30h
        mov byte ptr ss:[rsp+0x20], 1
        call r10
        add rsp, 30h
        jmp ]], lblStop, [[ #ENDL

        ]], lblMelee, [[:
        mov rcx, ]], spriteReg, [[ #ENDL
        mov r10, #$(1) ]], {equipMeleeAddr}, [[ #ENDL
        sub rsp, 30h
        call r10
        add rsp, 30h

        ]], lblStop, [[:
        mov r10, #$(1) ]], {cmdCell}, [[ #ENDL
        mov eax, dword ptr ds:[r10]
        test eax, 10000h
        jz ]], lblDone, [[ #ENDL

        ; Mirror CMessageStopActions::Run: DropPath, DropSearchRequest, ClearActions(0), SetCurrAction(&noAction)
        sub rsp, 30h
        mov rcx, ]], spriteReg, [[ #ENDL
        mov r10, #$(1) ]], {dropPathAddr}, [[ #ENDL
        call r10
        mov rcx, ]], spriteReg, [[ #ENDL
        mov r10, #$(1) ]], {dropSearchAddr}, [[ #ENDL
        call r10
        mov rcx, ]], spriteReg, [[ #ENDL
        mov rax, qword ptr ds:[rcx]
        xor edx, edx
        call qword ptr ds:[rax+0xD0]
        mov rcx, ]], spriteReg, [[ #ENDL
        mov rax, qword ptr ds:[rcx]
        mov rdx, #$(1) ]], {noActionAddr}, [[ #ENDL
        call qword ptr ds:[rax+0x118]
        add rsp, 30h
        mov rax, -1
        mov qword ptr ds:[]], spriteReg, [[+0x4C24], rax
        mov word ptr ds:[]], spriteReg, [[+#OFFSET_OF(CGameSprite.m_curAction.m_actionID)], 0

        ]], lblDone, [[:
    ]]}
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

local function hook_post_deplete(addr, luaFn, spriteReg, resumeAsm, pfx, sw, dropPathAddr, dropSearchAddr, noActionAddr)
    with_jit_headroom(2400, function()
        local errLbl = "call_error_" .. pfx
        local afterLbl = "cbmrng_after_" .. pfx
        local resumeLbl = "cbmrng_resume_" .. pfx
        EEex_HookBeforeCallWithLabels(addr, {},
            EEex_FlattenTable({
                {[[
                    #MAKE_SHADOW_SPACE(96)
                    mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rcx
                    mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)], rdx
                ]]},
                EEex_GenLuaCall(luaFn, {
                    ["labelSuffix"] = "_" .. pfx,
                    ["args"] = {
                        function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], " .. spriteReg .. " #ENDL", {rspOffset}} end,
                    },
                    ["returnType"] = EEex_LuaCallReturnType.Number,
                }),
                {[[
                    jmp ]], afterLbl, [[ #ENDL

                    ]], errLbl, [[:
                    xor eax, eax

                    ]], afterLbl, [[:
                    mov rdx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)]
                    mov rcx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                    #DESTROY_SHADOW_SPACE

                    test eax, eax
                    jz ]], resumeLbl, [[ #ENDL
                ]]},
                emit_command_exec(spriteReg, sw.selectWeapon, sw.equipMelee, dropPathAddr, dropSearchAddr, noActionAddr, pfx),
                {[[
                    ]], resumeLbl, [[:
                    ]], resumeAsm, [[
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
    if R.hook.done then return end
    R.hook.done = true

    local depleteEnter = EEex_LabelDefault("CBMRNG-CheckIfUsedUp-Enter", nil)
    local depleteMelee = EEex_LabelDefault("CBMRNG-CheckIfUsedUp-EquipMelee", nil)
    local depletePost1 = EEex_LabelDefault("CBMRNG-CheckIfUsedUp-PostFallback", nil)
    local depletePost2 = EEex_LabelDefault("CBMRNG-CheckIfUsedUp-PostFallback2", nil)
    local destroyItemUnequip = EEex_LabelDefault("CBMRNG-DestroyItem-Unequip", nil)
    local destroyItemPost = EEex_LabelDefault("CBMRNG-DestroyItem-PostFallback", nil)
    local destroyWeaponUnequip = EEex_LabelDefault("CBMRNG-DestroyWeapon-Unequip", nil)
    local destroyWeaponPost = EEex_LabelDefault("CBMRNG-DestroyWeapon-PostFallback", nil)
    local unequipFist = EEex_LabelDefault("CBMRNG-Unequip-SelectFist", nil)
    local quickWeapon = EEex_LabelDefault("CBMRNG-PickQuickSlot-Weapon", nil)
    local stopDropPath = EEex_LabelDefault("CBMRNG-StopActions-DropPath", nil)

    local required = {
        depleteEnter, depleteMelee, depletePost1, depletePost2,
        destroyItemUnequip, destroyItemPost, destroyWeaponUnequip, destroyWeaponPost,
        unequipFist, quickWeapon, stopDropPath,
    }
    for _, addr in ipairs(required) do
        if not addr then
            R.hook.status = "off: pattern not found"
            print("[CBMRNG] ranged safety: " .. R.hook.status)
            return
        end
    end
    for _, addr in ipairs(required) do
        if EEex_ReadU8(addr) ~= 0xE8 then
            R.hook.status = "off: unexpected engine bytes"
            print("[CBMRNG] ranged safety: " .. R.hook.status)
            return
        end
    end
    if EEex_ReadU8(stopDropPath + 8) ~= 0xE8 or EEex_ReadU8(stopDropPath + 0x1E) ~= 0x48 then
        R.hook.status = "off: unexpected stop bytes"
        print("[CBMRNG] ranged safety: " .. R.hook.status)
        return
    end

    local sw = {
        selectWeapon = decode_call_target(unequipFist),
        equipMelee = decode_call_target(depleteMelee),
    }
    local dropPathAddr = decode_call_target(stopDropPath)
    local dropSearchAddr = decode_call_target(stopDropPath + 8)
    local noActionAddr = (stopDropPath + 0x1E) + 7 + to_s32(EEex_Read32(stopDropPath + 0x1E + 3))

    EEex_DisableCodeProtection()
    local ok, err = pcall(function()
        -- 1a. CheckIfUsedUp entry: snapshot currently selected slot & action before any branch
        with_jit_headroom(2400, function()
            EEex_HookBeforeCallWithLabels(depleteEnter, {},
                EEex_FlattenTable({
                    {[[
                        #MAKE_SHADOW_SPACE(96)
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rcx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)], rdx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)], r8
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-32)], r9
                    ]]},
                    EEex_GenLuaCall("CBMRNG_BeforeDeplete", {
                        ["labelSuffix"] = "_dep_enter",
                        ["args"] = {
                            function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rdi #ENDL", {rspOffset}} end,
                            function(rspOffset) return {[[
                                movsx rax, r12w
                                mov qword ptr ss:[rsp+#$(1)], rax #ENDL
                            ]], {rspOffset}} end,
                        },
                        ["returnType"] = EEex_LuaCallReturnType.Number,
                    }),
                    {[[
                        call_error_dep_enter:
                        mov r9, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-32)]
                        mov r8, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)]
                        mov rdx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)]
                        mov rcx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                        #DESTROY_SHADOW_SPACE
                    ]]},
                })
            )
            if EEex_HookIntegrityWatchdog_IgnoreRegisters then
                EEex_HookIntegrityWatchdog_IgnoreRegisters(depleteEnter, {
                    EEex_HookIntegrityWatchdogRegister.RAX,
                    EEex_HookIntegrityWatchdogRegister.R10,
                    EEex_HookIntegrityWatchdogRegister.R11,
                })
            end
        end)

        -- 1b. CheckIfUsedUp post-fallback exits (both ability paths)
        hook_post_deplete(depletePost1, "CBMRNG_AfterDeplete", "rdi", "mov dl, 65h #ENDL mov rcx, rdi #ENDL", "dep1", sw, dropPathAddr, dropSearchAddr, noActionAddr)
        hook_post_deplete(depletePost2, "CBMRNG_AfterDeplete", "rdi", "mov dl, 65h #ENDL mov rcx, rdi #ENDL", "dep2", sw, dropPathAddr, dropSearchAddr, noActionAddr)

        -- 2. Opcode 112 (DestroyItem) & Opcode 123 (DestroyWeapon): weapon duration expiry / removal
        with_jit_headroom(2400, function()
            EEex_HookBeforeCallWithLabels(destroyItemUnequip, {},
                EEex_FlattenTable({
                    {[[
                        #MAKE_SHADOW_SPACE(96)
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rcx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)], rdx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)], r8
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-32)], r9
                    ]]},
                    EEex_GenLuaCall("CBMRNG_BeforeDestroy", {
                        ["labelSuffix"] = "_di_before",
                        ["args"] = {
                            function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rsi #ENDL", {rspOffset}} end,
                            function(rspOffset) return {[[
                                mov eax, ebx
                                mov qword ptr ss:[rsp+#$(1)], rax #ENDL
                            ]], {rspOffset}} end,
                            function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rdi #ENDL", {rspOffset}} end,
                        },
                        ["returnType"] = EEex_LuaCallReturnType.Number,
                    }),
                    {[[
                        call_error_di_before:
                        mov r9, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-32)]
                        mov r8, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)]
                        mov rdx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)]
                        mov rcx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                        #DESTROY_SHADOW_SPACE
                    ]]},
                })
            )
            if EEex_HookIntegrityWatchdog_IgnoreRegisters then
                EEex_HookIntegrityWatchdog_IgnoreRegisters(destroyItemUnequip, {
                    EEex_HookIntegrityWatchdogRegister.RAX,
                    EEex_HookIntegrityWatchdogRegister.R10,
                    EEex_HookIntegrityWatchdogRegister.R11,
                })
            end
        end)
        hook_post_deplete(destroyItemPost, "CBMRNG_AfterDestroy", "rsi", "mov dl, 0FFh #ENDL mov rcx, rsi #ENDL", "di_post", sw, dropPathAddr, dropSearchAddr, noActionAddr)

        with_jit_headroom(2400, function()
            EEex_HookBeforeCallWithLabels(destroyWeaponUnequip, {},
                EEex_FlattenTable({
                    {[[
                        #MAKE_SHADOW_SPACE(96)
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rcx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)], rdx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)], r8
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-32)], r9
                    ]]},
                    EEex_GenLuaCall("CBMRNG_BeforeDestroy", {
                        ["labelSuffix"] = "_dw_before",
                        ["args"] = {
                            function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rbx #ENDL", {rspOffset}} end,
                            function(rspOffset) return {[[
                                mov eax, edi
                                mov qword ptr ss:[rsp+#$(1)], rax #ENDL
                            ]], {rspOffset}} end,
                            function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rsi #ENDL", {rspOffset}} end,
                        },
                        ["returnType"] = EEex_LuaCallReturnType.Number,
                    }),
                    {[[
                        call_error_dw_before:
                        mov r9, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-32)]
                        mov r8, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)]
                        mov rdx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)]
                        mov rcx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                        #DESTROY_SHADOW_SPACE
                    ]]},
                })
            )
            if EEex_HookIntegrityWatchdog_IgnoreRegisters then
                EEex_HookIntegrityWatchdog_IgnoreRegisters(destroyWeaponUnequip, {
                    EEex_HookIntegrityWatchdogRegister.RAX,
                    EEex_HookIntegrityWatchdogRegister.R10,
                    EEex_HookIntegrityWatchdogRegister.R11,
                })
            end
        end)
        hook_post_deplete(destroyWeaponPost, "CBMRNG_AfterDestroy", "rbx", "mov dl, 65h #ENDL mov rcx, rbx #ENDL", "dw_post", sw, dropPathAddr, dropSearchAddr, noActionAddr)

        -- 3. CGameSprite::Unequip fallback guard (standalone manual/script unequip outside CheckIfUsedUp)
        with_jit_headroom(2400, function()
            EEex_HookBeforeAndAfterCallWithLabels(unequipFist, {},
                EEex_FlattenTable({
                    {[[
                        #MAKE_SHADOW_SPACE(96)
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rcx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)], rdx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)], r8
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-32)], r9
                    ]]},
                    EEex_GenLuaCall("CBMRNG_BeforeUnequipFist", {
                        ["labelSuffix"] = "_unequip_before",
                        ["args"] = {
                            function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rbx #ENDL", {rspOffset}} end,
                        },
                        ["returnType"] = EEex_LuaCallReturnType.Number,
                    }),
                    {[[
                        call_error_unequip_before:
                        mov r9, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-32)]
                        mov r8, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)]
                        mov rdx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)]
                        mov rcx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                        #DESTROY_SHADOW_SPACE
                    ]]},
                }),
                EEex_FlattenTable({
                    {[[
                        #MAKE_SHADOW_SPACE(96)
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rax
                    ]]},
                    EEex_GenLuaCall("CBMRNG_AfterUnequipFist", {
                        ["labelSuffix"] = "_unequip_after",
                        ["args"] = {
                            function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rbx #ENDL", {rspOffset}} end,
                        },
                        ["returnType"] = EEex_LuaCallReturnType.Number,
                    }),
                    {[[
                        jmp cbmrng_unequip_after

                        call_error_unequip_after:
                        xor eax, eax

                        cbmrng_unequip_after:
                        mov rcx, rax
                        mov rax, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                        #DESTROY_SHADOW_SPACE

                        test ecx, ecx
                        jz cbmrng_ueq_done
                    ]]},
                    emit_command_exec("rbx", sw.selectWeapon, sw.equipMelee, dropPathAddr, dropSearchAddr, noActionAddr, "ueq"),
                })
            )
            if EEex_HookIntegrityWatchdog_IgnoreRegistersForInstance then
                EEex_HookIntegrityWatchdog_IgnoreRegistersForInstance(unequipFist, 0, {
                    EEex_HookIntegrityWatchdogRegister.RAX,
                    EEex_HookIntegrityWatchdogRegister.R10,
                    EEex_HookIntegrityWatchdogRegister.R11,
                })
                EEex_HookIntegrityWatchdog_IgnoreRegistersForInstance(unequipFist, 1, {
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

        -- 4. Quick Weapon button switch target preservation (CInfButtonArray::PickQuickSlot -> SetSelectedWeaponButton)
        with_jit_headroom(2400, function()
            EEex_HookBeforeAndAfterCallWithLabels(quickWeapon, {},
                EEex_FlattenTable({
                    {[[
                        #MAKE_SHADOW_SPACE(96)
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rcx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)], rdx
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)], r8
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-32)], r9
                    ]]},
                    EEex_GenLuaCall("CBMRNG_BeforeQuickWeapon", {
                        ["labelSuffix"] = "_quick_before",
                        ["args"] = {
                            function(rspOffset) return {"mov qword ptr ss:[rsp+#$(1)], rcx #ENDL", {rspOffset}} end,
                        },
                        ["returnType"] = EEex_LuaCallReturnType.Number,
                    }),
                    {[[
                        call_error_quick_before:
                        mov r9, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-32)]
                        mov r8, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-24)]
                        mov rdx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-16)]
                        mov rcx, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                        #DESTROY_SHADOW_SPACE
                    ]]},
                }),
                EEex_FlattenTable({
                    {[[
                        #MAKE_SHADOW_SPACE(96)
                        mov qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)], rax
                    ]]},
                    EEex_GenLuaCall("CBMRNG_AfterQuickWeapon", {
                        ["labelSuffix"] = "_quick_after",
                        ["returnType"] = EEex_LuaCallReturnType.Number,
                    }),
                    {[[
                        call_error_quick_after:
                        mov rax, qword ptr ss:[rsp+#SHADOW_SPACE_BOTTOM(-8)]
                        #DESTROY_SHADOW_SPACE
                    ]]},
                })
            )
            if EEex_HookIntegrityWatchdog_IgnoreRegistersForInstance then
                EEex_HookIntegrityWatchdog_IgnoreRegistersForInstance(quickWeapon, 0, {
                    EEex_HookIntegrityWatchdogRegister.RAX,
                    EEex_HookIntegrityWatchdogRegister.R10,
                    EEex_HookIntegrityWatchdogRegister.R11,
                })
                EEex_HookIntegrityWatchdog_IgnoreRegistersForInstance(quickWeapon, 1, {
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
    end)
    EEex_EnableCodeProtection()

    R.hook.status = ok and "active" or ("off: " .. tostring(err))
    if not ok then print("[CBMRNG] ranged safety: " .. R.hook.status) end
end)()
