-- Presentation only. Displays Banked XP and the active cap on the CHARACTER
-- record screen without editing UI.MENU, coordinates, translated text, actor
-- state, or polling notices.
-- Supports:
--   - Default BG1/BG2/SoD/EET & EET SoD GUI: compact line on Information tab
--     (proficiencies.details) + full explanation on Class tab (getClassString).
--   - LeUI (BG2/BG1/SoD): compact line inside recordInfos after class details.
--   - Infinity UI++: compact line on Information tab (Tab 1) + full block on
--     Class tab (Tab 3) inside listItems.
--   - Dragonspear UI++: compact line on Overview (listItems) + full block on
--     Class tab (getClassString).
local M={installed=false}
local bindings={}
local summaryBindings={}
local listHooks={}
local opener
local function report(reason)
    if M.logged then return end
    M.logged=true
    print("[CBM campaign XP] Banked XP record display unavailable: "..tostring(reason)..
        "; notices and CBMBank_Status() remain available.")
end
local function detailParts()
    local character=characters and characters[currentID]
    local levels=character and character.classlevel
    if type(levels)~="table" then return nil end
    local parts={}
    for _,key in ipairs({"first","second","third"}) do
        local level=levels[key]
        if level then
            if type(level.details)~="string" or level.details=="" then return nil end
            parts[#parts+1]=level.details
        end
    end
    if #parts==0 then return nil end
    return parts
end
local function insertionPoint(text)
    local parts=detailParts()
    if type(text)~="string" or not parts then return nil end
    local pos=1
    local lastEnd
    for i,part in ipairs(parts) do
        local first,last=text:find(part,pos,true)
        if not first then return nil end
        if i>1 then
            -- Allow only whitespace/newlines between consecutive class-detail blocks
            -- (Class tab uses \n\n; Information tab may use \n or \n \n).
            if text:sub(pos,first-1):find("%S") then return nil end
        end
        lastEnd=last
        pos=last+1
    end
    -- Duplicate class-detail blocks are ambiguous. Extra headings, descriptions,
    -- translations, and different numbers of classes otherwise remain intact.
    if text:find(parts[1],lastEnd+1,true) then return nil end
    if #parts>1 and text:find(parts[#parts],lastEnd+1,true) then return nil end
    return lastEnd
end
local function number(n)
    local s=string.format("%.0f",n)
    local grouped=s:reverse():gsub("(%d%d%d)","%1,"):reverse()
    return (grouped:gsub("^,",""))
end
local function explanation(view)
    if view.policy=="chapter_caps" then
        local ch=view.phase:match("^CH(%d+)$")
        local label=ch and ("Chapter "..ch) or view.phase
        local cap=label.." usable XP limit: "..number(view.cap).."."
        local release=view.phase=="CH22"
            and "Final chapter XP limit reached. Other installed XP limits still apply."
            or "Banked XP becomes usable as later chapters raise the cap. Other installed XP limits still apply."
        return cap.."\n"..release
    end
    local campaign=({BG1="BG1",SOD="SoD",SOA="SoA",TOB="ToB"})[view.phase]
    local capped=view.phase=="BG1" or view.phase=="SOD"
        or (view.phase=="SOA" and view.policy=="bg1_sod_soa")
    local cap=capped and (campaign.." usable XP limit: "..number(view.cap)..".")
        or ("No campaign cap in "..campaign..". Installed XP limit: "..number(view.cap)..".")
    local release
    if view.phase=="BG1" then
        release="Banked XP becomes usable as later campaigns raise or remove the cap."
    elseif view.phase=="SOD" then
        release="Banked XP becomes usable in SoA"..
            (view.policy=="bg1_sod_soa" and " up to its cap; the campaign cap ends in ToB." or "; the campaign cap ends there.")
    elseif capped then
        release="Banked XP becomes usable in ToB when the campaign cap ends."
    else
        release="Any remaining bank is subject to installed XP limits."
    end
    return cap.."\n"..release..(capped and " Other installed XP limits still apply." or "")
end
local function summaryLine(view)
    if _G.CBMBank_ChallengeCapActive==false then
        if view.bank>0 then
            return "Banked XP: "..number(view.bank).." (Chapter XP Cap: Paused)"
        end
        return "Chapter XP Cap: Paused (Challenge Mode off)"
    end
    if view.policy=="chapter_caps" then
        local ch=view.phase:match("^CH(%d+)$")
        local label=ch and ("Chapter "..ch) or view.phase
        return "Banked XP: "..number(view.bank).." ("..label.." Cap: "..number(view.cap)..")"
    end
    local campaign=({BG1="BG1",SOD="SoD",SOA="SoA",TOB="ToB"})[view.phase] or tostring(view.phase)
    local capped=view.phase=="BG1" or view.phase=="SOD"
        or (view.phase=="SOA" and view.policy=="bg1_sod_soa")
    if capped then
        return "Banked XP: "..number(view.bank).." ("..campaign.." Cap: "..number(view.cap)..")"
    end
    return "Banked XP: "..number(view.bank).." (No campaign cap)"
end
local function fullBlock(view)
    if _G.CBMBank_ChallengeCapActive==false then
        return "Chapter XP Cap: Paused (Challenge Mode toggle off)."
    end
    return "Banked XP: "..number(view.bank).."\n"..explanation(view)
end
local function currentView()
    if type(currentID)~="number" then return nil end
    -- currentID is CScreenCharacter's actor ID, not the world selection or
    -- a portrait slot. Never retain a sprite userdata between renders.
    local sprite=EEex_GameObject_Get(currentID)
    if not sprite then return nil end
    return M.runtime.RecordView(sprite,M.reset.NativeCap(sprite))
end
local function hasScrollbar(item)
    local sb=item and item.scrollbar
    if not sb or not sb.bam then return false end
    local ok,bam=pcall(function() return sb.bam:get() end)
    return ok and type(bam)=="string" and bam~=""
end
local function hasBankMarker(text)
    if type(text)~="string" then return false end
    return text:find("Banked XP:",1,true)~=nil or text:find("Chapter XP Cap: Paused",1,true)~=nil
end
function M.Decorate(text)
    if not M.installed then return text end
    local ok,result=pcall(function()
        local at=insertionPoint(text)
        if not at then report("class XP text could not be located");return text end
        local view=currentView()
        if not view then return text end
        return text:sub(1,at).."\n\n"..fullBlock(view)..text:sub(at+1)
    end)
    if not ok then report(result);return text end
    return result
end
function M.DecorateSummary(text)
    if not M.installed then return text end
    local ok,result=pcall(function()
        if type(text)~="string" then return text end
        local character=characters and characters[currentID]
        local prof=character and character.proficiencies
        if type(prof)~="table" or type(prof.details)~="string" or text~=prof.details then
            return text
        end
        local at=insertionPoint(text)
        if not at then return text end
        local view=currentView()
        if not view then return text end
        return text:sub(1,at).."\n"..summaryLine(view)..text:sub(at+1)
    end)
    if not ok then report(result);return text end
    return result
end
local function leuiClassRowIndex(rows)
    local parts=detailParts()
    if type(rows)~="table" or not parts then return nil end
    local target=parts[#parts]
    local found
    for i=1,#rows do
        local row=rows[i]
        if type(row)=="table" and row[1]==1 and row[2]==target then
            found=i
        end
    end
    return found
end
local function decorateLeUI()
    if not M.installed or type(recordInfos)~="table" then return false end
    local idx=leuiClassRowIndex(recordInfos)
    if not idx then return false end
    for i=1,#recordInfos do
        local row=recordInfos[i]
        if type(row)=="table" and row[1]==1 and hasBankMarker(row[2]) then return true end
    end
    local view=currentView()
    if not view then return true end
    table.insert(recordInfos,idx+1,{1,summaryLine(view)})
    return true
end
local function isInfinityUIList(rows)
    if type(RgUISkin)~="number" or type(rows)~="table" then return false end
    for i=1,#rows do
        local row=rows[i]
        if type(row)=="table" and type(row[3])=="string" then return true end
    end
    return false
end
local function decorateInfinityUI()
    if not M.installed or not isInfinityUIList(listItems) then return false end
    for i=1,#listItems do
        local row=listItems[i]
        if type(row)=="table" and hasBankMarker(row[3]) then return true end
    end
    local view=currentView()
    if currentTab==1 then
        if not view then return true end
        table.insert(listItems,1,{"rgempty","0",""})
        table.insert(listItems,1,{"rgempty","0",summaryLine(view)})
        return true
    elseif currentTab==3 then
        local parts=detailParts()
        if not parts then return false end
        local target=parts[#parts]
        local idx
        for i=1,#listItems do
            local row=listItems[i]
            if type(row)=="table" and type(row[3])=="string" and row[3]:find(target,1,true) then
                idx=i
            end
        end
        if not idx then return false end
        if not view then return true end
        table.insert(listItems,idx+1,{"rgempty","0",fullBlock(view).."\n"})
        return true
    end
    return true
end
local function isDragonspearOverview(rows)
    if showOverview==nil or type(rows)~="table" or type(RgUISkin)=="number" then return false end
    for i=1,#rows do
        local row=rows[i]
        if type(row)=="table" and row[3]==nil and type(row[2])=="string" then return true end
    end
    return false
end
local function decorateDragonspearOverview()
    if not M.installed or not isDragonspearOverview(listItems) then return false end
    if not showOverview then return true end
    for i=1,#listItems do
        local row=listItems[i]
        if type(row)=="table" and hasBankMarker(row[2]) then return true end
    end
    local view=currentView()
    if not view then return true end
    table.insert(listItems,1,{nil,""})
    table.insert(listItems,1,{nil,summaryLine(view)})
    return true
end
local function decorateActiveLists()
    if decorateLeUI() then return true end
    if decorateInfinityUI() then return true end
    if decorateDragonspearOverview() then return true end
    return false
end
local function ensureListHooks()
    if type(updateAttrTable)=="function" then
        local hook=listHooks.updateAttrTable
        if not hook or updateAttrTable~=hook.wrapper then
            local original=updateAttrTable
            local wrapper=function(...)
                local result=original(...)
                if M.installed then
                    local ok,why=pcall(decorateActiveLists)
                    if not ok then report(why) end
                end
                return result
            end
            listHooks.updateAttrTable={original=original,wrapper=wrapper}
            updateAttrTable=wrapper
        end
    end
    if showOverview~=nil and type(updateAttrTablex)=="function" then
        local hook=listHooks.updateAttrTablex
        if not hook or updateAttrTablex~=hook.wrapper then
            local original=updateAttrTablex
            local wrapper=function(...)
                local result=original(...)
                if M.installed then
                    local ok,why=pcall(decorateDragonspearOverview)
                    if not ok then report(why) end
                end
                return result
            end
            listHooks.updateAttrTablex={original=original,wrapper=wrapper}
            updateAttrTablex=wrapper
        end
    end
end
local function attachText(menu)
    -- LeUI defines getClassString() as a side-effecting procedure that appends
    -- into recordInfos and returns nil. Handle it before probing getClassString().
    if type(recordInfos)=="table" and leuiClassRowIndex(recordInfos) then
        ensureListHooks()
        decorateLeUI()
        return
    end
    local listMode=false
    if isInfinityUIList(listItems) or isDragonspearOverview(listItems) then
        ensureListHooks()
        decorateActiveLists()
        listMode=true
    end
    local needClass=#bindings==0
    local needSummary=#summaryBindings==0
    if not needClass and not needSummary then return end

    local expectedClass
    local classProblem
    if needClass then
        if type(getClassString)~="function" then
            classProblem="class XP getter is missing"
        else
            local okG,val=pcall(getClassString)
            if okG and type(val)=="string" and insertionPoint(val) then
                expectedClass=val
            else
                classProblem="class XP text could not be located"
            end
        end
    end

    local expectedSummary
    if needSummary then
        local character=characters and characters[currentID]
        local prof=character and character.proficiencies
        if type(prof)=="table" and type(prof.details)=="string" and insertionPoint(prof.details) then
            expectedSummary=prof.details
        end
    end

    if not expectedClass and not expectedSummary then
        if not listMode and #bindings==0 and #summaryBindings==0 and classProblem then
            report(classProblem)
        end
        return
    end

    local foundClass,ambiguousClass
    local foundSummary,ambiguousSummary
    local item=menu.items
    while item do
        -- Evaluate only scrollable text bindings, at record-open time AFTER the
        -- game's onOpen has initialized characters[currentID]. The Class tab
        -- need not be active. This is EEex_Options' FindItemByText pattern.
        if item.type==uiItemType.ITEM_TEXT and hasScrollbar(item) then
            local variant=item.text.text
            local callback=EEex_Menu_GetItemVariant(variant)
            if type(callback)=="function" then
                local ok,text=pcall(callback)
                if ok and type(text)=="string" then
                    if expectedClass and text==expectedClass then
                        if foundClass then ambiguousClass=true
                        else foundClass={index=variant.value.luaFunc,original=callback} end
                    elseif expectedSummary and text==expectedSummary then
                        if foundSummary then ambiguousSummary=true
                        else foundSummary={index=variant.value.luaFunc,original=callback} end
                    end
                end
            end
        end
        item=item.next
    end

    if expectedClass then
        if ambiguousClass then
            if not listMode then report("multiple class XP text elements") end
        elseif foundClass then
            foundClass.wrapper=function(...) return M.Decorate(foundClass.original(...)) end
            EEex_SetLuaRegistryIndex(foundClass.index,foundClass.wrapper)
            bindings[1]=foundClass
        elseif not listMode and #summaryBindings==0 and not foundSummary then
            report("CHARACTER class XP text element is missing")
        end
    end
    if expectedSummary and foundSummary and not ambiguousSummary then
        if not bindings[1] or foundSummary.index~=bindings[1].index then
            foundSummary.wrapper=function(...) return M.DecorateSummary(foundSummary.original(...)) end
            EEex_SetLuaRegistryIndex(foundSummary.index,foundSummary.wrapper)
            summaryBindings[1]=foundSummary
        end
    end
end
local function afterLoad()
    if not M.installed then return end
    local menu=EEex_Menu_Find("CHARACTER")
    if not menu then report("CHARACTER menu is missing");return end
    local original=EEex_Menu_GetItemFunction(menu.reference_onOpen)
    if opener and original==opener.wrapper then return end
    opener={reference=menu.reference_onOpen,original=original}
    local owned=opener
    owned.wrapper=function(...)
        local result
        if original then result=original(...) end
        if M.installed then
            local ok,why=pcall(attachText,menu)
            if not ok then report(why) end
        end
        return result
    end
    EEex_Menu_SetItemFunction(owned.reference,owned.wrapper)
end
local function beforeLoad()
    -- Native menu objects and Lua registry entries will be discarded/rebuilt.
    -- Do not dereference the old objects after a main-file reload.
    bindings={};summaryBindings={};listHooks={};opener=nil
end
local function onLoaded()
    local ok,why=pcall(afterLoad)
    if not ok then report(why) end
end
function M.Install(o)
    if M.installed then return true end
    for _,name in ipairs({"EEex_Menu_Find","EEex_Menu_GetItemFunction","EEex_Menu_SetItemFunction",
        "EEex_Menu_GetItemVariant","EEex_GetLuaRegistryIndex","EEex_SetLuaRegistryIndex",
        "EEex_Menu_AddBeforeMainFileLoadedListener","EEex_Menu_AddAfterMainFileLoadedListener",
        "EEex_GameObject_Get"}) do
        if type(_G[name])~="function" then report("missing "..name);return false end
    end
    if type(uiItemType)~="table" or uiItemType.ITEM_TEXT==nil then
        report("scrollable text capability is missing");return false
    end
    M.runtime,M.reset=o.runtime,o.reset
    M.installed=true
    local ok,why=pcall(function()
        EEex_Menu_AddBeforeMainFileLoadedListener(beforeLoad)
        EEex_Menu_AddAfterMainFileLoadedListener(onLoaded)
    end)
    if not ok then M.Remove();report(why);return false end
    -- M_CBMBNK starts inside EEex_GameState_AddInitializedListener, which runs
    -- AFTER dimmInit()->uiLoadMenu() has already fired AfterMainFileLoaded.
    -- Attach immediately when CHARACTER is already loaded; the reload listeners
    -- keep it attached across F5 reloads and campaign UI switches.
    if EEex_Menu_Find("CHARACTER") then onLoaded() end
    return true
end
function M.Remove()
    M.installed=false
    for _,binding in ipairs(bindings) do
        if EEex_GetLuaRegistryIndex(binding.index)==binding.wrapper then
            EEex_SetLuaRegistryIndex(binding.index,binding.original)
        end
    end
    for _,binding in ipairs(summaryBindings) do
        if EEex_GetLuaRegistryIndex(binding.index)==binding.wrapper then
            EEex_SetLuaRegistryIndex(binding.index,binding.original)
        end
    end
    if listHooks.updateAttrTable and updateAttrTable==listHooks.updateAttrTable.wrapper then
        updateAttrTable=listHooks.updateAttrTable.original
    end
    if listHooks.updateAttrTablex and updateAttrTablex==listHooks.updateAttrTablex.wrapper then
        updateAttrTablex=listHooks.updateAttrTablex.original
    end
    if opener and EEex_Menu_GetItemFunction(opener.reference)==opener.wrapper then
        if opener.original then EEex_Menu_SetItemFunction(opener.reference,opener.original)
        else opener.reference.value=0 end
    end
    for _,entry in ipairs({{"EEex_Menu_BeforeMainFileLoadedListeners",beforeLoad},
        {"EEex_Menu_AfterMainFileLoadedListeners",onLoaded}}) do
        local list=_G[entry[1]]
        if type(list)=="table" then
            for i=#list,1,-1 do if list[i]==entry[2] then table.remove(list,i) end end
        end
    end
    beforeLoad()
end
return M
