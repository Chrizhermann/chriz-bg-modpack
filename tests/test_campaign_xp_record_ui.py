"""Record presentation with real EEex menu helpers and synthetic UI objects.

No game/display engine is launched. These tests establish callback behavior,
not visual acceptance or support for alternative UI mods.
"""
from importlib import import_module
from pathlib import Path

import pytest

from tests.pinned_eeex import pinned_eeex_script


ROOT = Path(__file__).resolve().parents[1]


def function(source, name):
    start = source.index("function " + name + "(")
    return source[start:source.index("\nend", start) + 4]


@pytest.fixture(params=["lua51", "luajit21"])
def ui(request):
    lua = import_module("lupa." + request.param).LuaRuntime(unpack_returned_tuples=True)
    lua.execute('''
        registry={};nextRegistry=100;logs={};lookups={};reads={}
        EEex_Menu_BeforeMainFileLoadedListeners={}
        EEex_Menu_AfterMainFileLoadedListeners={}
        uiItemType={ITEM_TEXT=1,ITEM_LABEL=2}
        uiVariantType={UIVAR_INT=1,UIVAR_FUNCTION=2,UIVAR_STRING=3,UIVAR_FLOAT=4}
        function EEex_GetLuaRegistryIndex(index)return registry[index]end
        function EEex_SetLuaRegistryIndex(index,value)assert(index);registry[index]=value end
        function EEex_AddToLuaRegistry(value)
            nextRegistry=nextRegistry+1;registry[nextRegistry]=value;return nextRegistry
        end
        function EEex_Error(message)error(message)end
        function print(message)logs[#logs+1]=message end
        EngineGlobals={findMenu=function(name,panel,state)
            assert(name=='CHARACTER' and panel==0 and state==0);return menu
        end}
        function EEex_GameObject_Get(id)
            lookups[#lookups+1]=id;return actors[id]
        end
        function EEex_Sprite_GetSelected()error('World selection is not record selection')end
        actors={
            [11]={bank=439000,cap=161000,phase='BG1',policy='bg1_sod'},
            [22]={bank=17,cap=500000,phase='SOD',policy='bg1_sod'}
        }
        authored={
            [11]={classlevel={first={details='Fighter: level 7; XP: 161000'}},kitDesc='Original kit description.'},
            [22]={classlevel={first={details='Mage: level 10; XP: 500000'}},kitDesc='Second kit description.'}
        }
        R={RecordView=function(actor,cap)
            assert(actor.cap==cap);reads[#reads+1]=actor
            if actor.unresolved then return nil end
            return {bank=actor.bank,cap=cap,phase=actor.phase,policy=actor.policy}
        end}
        reset={NativeCap=function(actor)return actor.cap end}
        requestedID=11;openCalls=0;getterCalls=0;foreignCalls=0
        function getClassString()
            getterCalls=getterCalls+1
            assert(characters and currentID,'Class getter ran before onOpen')
            local char=assert(characters[currentID]);local parts={}
            for _,key in ipairs({'first','second','third'}) do
                if char.classlevel[key] then parts[#parts+1]=char.classlevel[key].details end
            end
            return (heading or '')..table.concat(parts,'\\n\\n')..'\\n\\n'..char.kitDesc
        end
        function makeText(callback,itemType)
            return {type=itemType or uiItemType.ITEM_TEXT,
                scrollbar={bam={get=function()return 'GUISCRC'end}},
                text={text={type=uiVariantType.UIVAR_FUNCTION,
                    value={luaFunc=EEex_AddToLuaRegistry(callback)}}}}
        end
        function buildMenu()
            originalOpen=function(token)
                openCalls=openCalls+1;characters=authored;currentID=requestedID
                return token
            end
            originalText=function()return getClassString()end
            target=makeText(originalText)
            target.enabled=false -- Opening a different record tab is ordinary.
            foreignText=function()foreignCalls=foreignCalls+1;return 'Foreign scroll text'end
            foreign=makeText(foreignText)
            label=makeText(function()return getClassString()end,uiItemType.ITEM_LABEL)
            label.next=foreign;foreign.next=target
            menu={items=label,reference_onOpen={value=EEex_AddToLuaRegistry(originalOpen)}}
            return menu
        end
        function fire(list)for _,callback in ipairs(list)do callback()end end
        function render()return EEex_Menu_GetItemVariant(target.text.text)()end
        function start()
            assert(N.Install{runtime=R,reset=reset})
            fire(EEex_Menu_AfterMainFileLoadedListeners)
            assert(EEex_Menu_GetItemFunction(menu.reference_onOpen)('opened')=='opened')
        end
        buildMenu()
    ''')
    source = pinned_eeex_script("EEex_Menu.lua").read_text(encoding="utf-8")
    for name in (
        "EEex_Menu_Find", "EEex_Menu_GetItemFunction", "EEex_Menu_SetItemFunction",
        "EEex_Menu_GetItemVariant", "EEex_Menu_AddBeforeMainFileLoadedListener",
        "EEex_Menu_AddAfterMainFileLoadedListener",
    ):
        lua.execute(function(source, name))
    lua.globals().N = lua.execute(
        (ROOT / "research/xp-banking-native/bank_record.lua").read_text(encoding="utf-8")
    )
    return lua


def test_loading_is_inert_and_original_open_initializes_before_discovery(ui):
    ui.execute('''
        assert(#EEex_Menu_BeforeMainFileLoadedListeners==0)
        assert(#EEex_Menu_AfterMainFileLoadedListeners==0)
        assert(EEex_Menu_GetItemFunction(menu.reference_onOpen)==originalOpen)
        assert(EEex_Menu_GetItemVariant(target.text.text)==originalText)
        assert(getterCalls==0 and openCalls==0 and #logs==0)
        assert(N.Install{runtime=R,reset=reset})
        assert(getterCalls==0 and openCalls==0)
        fire(EEex_Menu_AfterMainFileLoadedListeners)
        assert(getterCalls==0 and characters==nil)
        EEex_Menu_GetItemFunction(menu.reference_onOpen)()
        assert(openCalls==1 and characters==authored and getterCalls>0)
        assert(target.enabled==false and render():find('Banked XP: 439,000',1,true))
        assert(#logs==0)
    ''')


@pytest.mark.parametrize("kind", ["single", "multi", "dual"])
def test_all_class_details_precede_one_bank_then_unchanged_kit_text(ui, kind):
    ui.globals().kind = kind
    ui.execute('''
        local levels=authored[11].classlevel
        if kind~='single' then levels.second={details='Mage: level 5; XP: 12500'}end
        if kind=='multi' then levels.third={details='Thief: level 6; XP: 20000'}end
        start()
        local source=getClassString()
        local shown=render()
        local bank=assert(shown:find('Banked XP: 439,000',1,true))
        for _,level in pairs(levels)do
            local first,last=shown:find(level.details,1,true)
            assert(first and last<bank)
        end
        local kit=authored[11].kitDesc
        assert(shown:sub(-#kit)==kit and shown:find(kit,1,true)>bank)
        assert(select(2,shown:gsub('Banked XP:',''))==1)
        assert(getClassString()==source and originalText()==source)
        assert(authored[11].classlevel==levels and #logs==0)
    ''')


def test_zero_bank_and_record_actor_switch_ignore_world_selection_and_refresh_sprite(ui):
    ui.execute('''
        actors[11].bank=0;start()
        assert(render():find('Banked XP: 0',1,true))
        currentID=22
        assert(render():find('Banked XP: 17',1,true))
        local prior=actors[22]
        actors[22]={bank=1234567,cap=500000,phase='SOD',policy='bg1_sod'}
        local shown=render()
        assert(shown:find('Banked XP: 1,234,567',1,true))
        assert(reads[#reads]==actors[22] and reads[#reads]~=prior)
        assert(lookups[#lookups]==22 and #logs==0)
    ''')


def test_reopen_idempotence_reload_and_remove_preserve_foreign_handlers(ui):
    ui.execute('''
        local beforeCount,afterCount=0,0
        local otherBefore=function()beforeCount=beforeCount+1 end
        local otherAfter=function()afterCount=afterCount+1 end
        EEex_Menu_AddBeforeMainFileLoadedListener(otherBefore)
        EEex_Menu_AddAfterMainFileLoadedListener(otherAfter)
        start()
        local wrappedOpen=EEex_Menu_GetItemFunction(menu.reference_onOpen)
        local wrappedText=EEex_Menu_GetItemVariant(target.text.text)
        for _=1,3 do
            assert(N.Install{runtime=R,reset=reset})
            fire(EEex_Menu_AfterMainFileLoadedListeners)
            wrappedOpen()
            assert(EEex_Menu_GetItemFunction(menu.reference_onOpen)==wrappedOpen)
            assert(EEex_Menu_GetItemVariant(target.text.text)==wrappedText)
            assert(select(2,render():gsub('Banked XP:',''))==1)
        end
        assert(EEex_Menu_GetItemVariant(foreign.text.text)==foreignText)
        fire(EEex_Menu_BeforeMainFileLoadedListeners)
        registry={};characters=nil;currentID=nil
        buildMenu()
        fire(EEex_Menu_AfterMainFileLoadedListeners)
        EEex_Menu_GetItemFunction(menu.reference_onOpen)()
        assert(render():find('Banked XP: 439,000',1,true))
        assert(beforeCount==1 and afterCount==5)
        N.Remove();N.Remove()
        assert(EEex_Menu_GetItemFunction(menu.reference_onOpen)==originalOpen)
        assert(EEex_Menu_GetItemVariant(target.text.text)==originalText)
        assert(render()==getClassString())
        assert(#EEex_Menu_BeforeMainFileLoadedListeners==1)
        assert(EEex_Menu_BeforeMainFileLoadedListeners[1]==otherBefore)
        assert(#EEex_Menu_AfterMainFileLoadedListeners==1)
        assert(EEex_Menu_AfterMainFileLoadedListeners[1]==otherAfter)
        assert(EEex_Menu_GetItemVariant(foreign.text.text)==foreignText and #logs==0)
    ''')


def test_remove_does_not_overwrite_later_callback_owners(ui):
    ui.execute('''
        start()
        local nextText=function()return 'Later text owner'end
        local nextOpen=function()return 'Later open owner'end
        EEex_SetLuaRegistryIndex(target.text.text.value.luaFunc,nextText)
        EEex_Menu_SetItemFunction(menu.reference_onOpen,nextOpen)
        N.Remove()
        assert(EEex_Menu_GetItemVariant(target.text.text)==nextText)
        assert(EEex_Menu_GetItemFunction(menu.reference_onOpen)==nextOpen)
    ''')


def test_absent_original_open_callback_is_restored_as_absent(ui):
    ui.execute('''
        characters=authored;currentID=11;menu.reference_onOpen.value=0
        assert(N.Install{runtime=R,reset=reset})
        fire(EEex_Menu_AfterMainFileLoadedListeners)
        EEex_Menu_GetItemFunction(menu.reference_onOpen)()
        assert(render():find('Banked XP: 439,000',1,true))
        N.Remove()
        assert(menu.reference_onOpen.value==0)
        assert(EEex_Menu_GetItemFunction(menu.reference_onOpen)==nil)
        assert(EEex_Menu_GetItemVariant(target.text.text)==originalText)
    ''')


@pytest.mark.parametrize("problem", ["menu", "getter", "element", "ambiguous", "details", "scrollbar"])
def test_unrecognized_layout_preserves_callbacks_and_reports_only_once(ui, problem):
    ui.globals().problem = problem
    ui.execute('''
        local sourceText=originalText
        if problem=='menu' then menu=nil
        elseif problem=='getter' then getClassString=nil
        elseif problem=='element' then foreign.next=nil
        elseif problem=='ambiguous' then target.next=makeText(originalText)
        elseif problem=='scrollbar' then target.scrollbar.bam.get=function()return ''end
        elseif problem=='details' then
            originalText=function()return 'Unrecognized custom description'end
            EEex_SetLuaRegistryIndex(target.text.text.value.luaFunc,originalText)
        end
        local expectedCallback=EEex_Menu_GetItemVariant(target.text.text)
        assert(N.Install{runtime=R,reset=reset})
        for _=1,4 do
            fire(EEex_Menu_AfterMainFileLoadedListeners)
            if menu then EEex_Menu_GetItemFunction(menu.reference_onOpen)()end
        end
        assert(EEex_Menu_GetItemVariant(target.text.text)==expectedCallback)
        assert(#logs==1 and logs[1]:find('notices and CBMBank_Status()',1,true))
        assert(#reads==0 and #lookups==0)
    ''')


def test_duplicated_class_details_are_ambiguous_without_changing_source(ui):
    ui.execute('''
        local getter=getClassString
        getClassString=function()
            return getter()..'\\n\\n'..characters[currentID].classlevel.first.details
        end
        start()
        local source=getClassString()
        for _=1,3 do
            EEex_Menu_GetItemFunction(menu.reference_onOpen)()
            assert(render()==source)
        end
        assert(EEex_Menu_GetItemVariant(target.text.text)==originalText)
        assert(#logs==1 and #reads==0)
    ''')


def test_translated_details_headings_extra_items_and_order_are_preserved(ui):
    ui.execute('''
        heading='Personnage / Classe\\n\\n'
        authored[11].classlevel.first.details='Guerrier : niveau 7 ; Experience : 161000'
        authored[11].classlevel.second={details='Magier: Stufe 5; Erfahrung: 12500'}
        authored[11].kitDesc='Beschreibung: Sonderklasse.\\nTexte supplementaire.'
        local extra=makeText(function()return 'Additional statistics'end)
        target.scrollbar.bam.get=function()return 'CUSTOMSB'end
        menu.items=extra;extra.next=target;target.next=label;label.next=foreign;foreign.next=nil
        start()
        local shown=render()
        assert(shown:sub(1,#heading)==heading)
        assert(shown:find(authored[11].classlevel.first.details,1,true))
        assert(shown:find(authored[11].classlevel.second.details,1,true))
        assert(shown:sub(-#authored[11].kitDesc)==authored[11].kitDesc)
        assert(shown:find('Banked XP: 439,000',1,true))
        assert(EEex_Menu_GetItemVariant(extra.text.text)()=='Additional statistics')
        assert(EEex_Menu_GetItemVariant(foreign.text.text)==foreignText and #logs==0)
    ''')


@pytest.mark.parametrize("phase,policy,cap,expected,release", [
    ("BG1", "bg1_sod", 161000, "BG1 usable XP limit: 161,000.", "later campaigns"),
    ("SOD", "bg1_sod", 500000, "SoD usable XP limit: 500,000.", "the campaign cap ends there."),
    ("SOD", "bg1_sod_soa", 500000, "SoD usable XP limit: 500,000.", "up to its cap; the campaign cap ends in ToB."),
    ("SOA", "bg1_sod_soa", 2950000, "SoA usable XP limit: 2,950,000.", "usable in ToB"),
    ("SOA", "bg1_sod", 8000000, "No campaign cap in SoA. Installed XP limit: 8,000,000.", "subject to installed XP limits."),
    ("TOB", "bg1_sod_soa", 8000000, "No campaign cap in ToB. Installed XP limit: 8,000,000.", "subject to installed XP limits."),
    ("CH2", "chapter_caps", 16000, "Chapter 2 usable XP limit: 16,000.", "later chapters raise the cap."),
    ("CH14", "chapter_caps", 1000000, "Chapter 14 usable XP limit: 1,000,000.", "later chapters raise the cap."),
    ("CH22", "chapter_caps", 8900000, "Chapter 22 usable XP limit: 8,900,000.", "Final chapter XP limit reached."),
])
def test_campaign_explanation_matches_policy(ui, phase, policy, cap, expected, release):
    actor = ui.globals().actors[11]
    actor.phase, actor.policy, actor.cap = phase, policy, cap
    ui.globals().expectedCapText = expected
    ui.globals().expectedReleaseText = release
    ui.execute('''
        start()
        local shown=render()
        assert(shown:find(expectedCapText,1,true))
        assert(shown:find(expectedReleaseText,1,true))
        assert(#logs==0)
    ''')


def test_unresolved_or_missing_actor_keeps_normal_xp_visible_without_messages(ui):
    ui.execute('''
        start()
        local source=getClassString()
        actors[11].unresolved=true
        assert(render()==source)
        actors[11]=nil
        assert(render()==source and #logs==0)
    ''')


def test_missing_capability_does_not_register_or_change_menu(ui):
    ui.execute('''
        EEex_GameObject_Get=nil
        assert(not N.Install{runtime=R,reset=reset})
        assert(not N.Install{runtime=R,reset=reset})
        assert(#EEex_Menu_BeforeMainFileLoadedListeners==0)
        assert(#EEex_Menu_AfterMainFileLoadedListeners==0)
        assert(EEex_Menu_GetItemFunction(menu.reference_onOpen)==originalOpen)
        assert(EEex_Menu_GetItemVariant(target.text.text)==originalText and #logs==1)
    ''')


def test_install_after_ui_menu_already_loaded_hooks_character_immediately(ui):
    """Real EEex startup fires GameState_Initialized AFTER uiLoadMenu().

    Without firing AfterMainFileLoadedListeners after Install(), CHARACTER must
    still be hooked and show Banked XP on both Information and Class tabs.
    """
    ui.execute('''
        authored[11].proficiencies={
            details=authored[11].classlevel.first.details..'\\n \\nProficiencies\\nBase THAC0: 18'
        }
        helpTextString=''
        local prevOpen=originalOpen
        originalOpen=function(token)
            local res=prevOpen(token)
            helpTextString=characters[currentID].proficiencies.details
            return res
        end
        EEex_Menu_SetItemFunction(menu.reference_onOpen,originalOpen)
        summaryOriginal=function()return helpTextString end
        summaryTarget=makeText(summaryOriginal)
        target.next=summaryTarget
        -- Real startup order: UI.MENU already loaded; Install runs later with NO
        -- subsequent AfterMainFileLoaded event.
        assert(N.Install{runtime=R,reset=reset})
        assert(EEex_Menu_GetItemFunction(menu.reference_onOpen)('opened')=='opened')
        local classText=render()
        local infoText=EEex_Menu_GetItemVariant(summaryTarget.text.text)()
        assert(classText:find('Banked XP: 439,000',1,true))
        assert(infoText:find(authored[11].classlevel.first.details..'\\nBanked XP: 439,000 (BG1 Cap: 161,000)\\n \\nProficiencies',1,true))
        assert(#logs==0)
    ''')


@pytest.mark.parametrize("kind,sep", [
    ("single", ""),
    ("multi", "\n \n"),
    ("multi", "\n"),
    ("dual", "\n\n"),
    ("triple", "\n \n"),
])
def test_information_tab_compact_line_placement_switching_and_tab_isolation(ui, kind, sep):
    ui.globals().kind = kind
    ui.globals().sep = sep
    ui.execute('''
        actors[11]={bank=4200,cap=16000,phase='CH2',policy='chapter_caps'}
        actors[22]={bank=0,cap=20000,phase='CH3',policy='chapter_caps'}
        local l11=authored[11].classlevel
        l11.first={details='Avenger: Level 5\\nExperience: 16000\\nNext Level: 20000'}
        local parts={l11.first.details}
        if kind~='single' then
            l11.second={details='Mage: Level 4\\nExperience: 10000\\nNext Level: 20000'}
            parts[#parts+1]=l11.second.details
        end
        if kind=='triple' then
            l11.third={details='Thief: Level 5\\nExperience: 10000\\nNext Level: 20000'}
            parts[#parts+1]=l11.third.details
        end
        local header=kind=='single' and '' or 'Multi-Class\\n'
        authored[11].proficiencies={details=header..table.concat(parts,sep)..'\\n \\nProficiencies\\nBase THAC0: 18'}
        authored[22].proficiencies={details=authored[22].classlevel.first.details..'\\n \\nProficiencies\\nBase THAC0: 17'}
        helpTextString=''
        local prevOpen=originalOpen
        originalOpen=function(token)
            local res=prevOpen(token)
            helpTextString=characters[currentID].proficiencies.details
            return res
        end
        EEex_Menu_SetItemFunction(menu.reference_onOpen,originalOpen)
        summaryOriginal=function()return helpTextString end
        summaryTarget=makeText(summaryOriginal)
        target.next=summaryTarget

        assert(N.Install{runtime=R,reset=reset})
        EEex_Menu_GetItemFunction(menu.reference_onOpen)()
        local renderInfo=function()return EEex_Menu_GetItemVariant(summaryTarget.text.text)()end

        local shown11=renderInfo()
        assert(shown11:find(parts[#parts]..'\\nBanked XP: 4,200 (Chapter 2 Cap: 16,000)\\n \\nProficiencies',1,true))
        assert(select(2,shown11:gsub('Banked XP:',''))==1)

        -- Switching to another tab (Biography / Skills / Attribute help) must stay untouched.
        helpTextString='Biography text for protagonist.'
        assert(renderInfo()=='Biography text for protagonist.')

        -- Switching party member while on Information tab refreshes immediately, including 0 bank.
        currentID=22
        helpTextString=characters[22].proficiencies.details
        local shown22=renderInfo()
        assert(shown22:find('Banked XP: 0 (Chapter 3 Cap: 20,000)\\n \\nProficiencies',1,true))

        -- Challenge Mode cap toggle off shows paused notice on both tabs.
        CBMBank_ChallengeCapActive=false
        assert(renderInfo():find('Chapter XP Cap: Paused (Challenge Mode off)',1,true))
        currentID=11
        helpTextString=characters[11].proficiencies.details
        assert(renderInfo():find('Banked XP: 4,200 (Chapter XP Cap: Paused)',1,true))
        assert(render():find('Chapter XP Cap: Paused (Challenge Mode toggle off).',1,true))
        CBMBank_ChallengeCapActive=nil

        N.Remove()
        assert(EEex_Menu_GetItemVariant(summaryTarget.text.text)==summaryOriginal)
        assert(EEex_Menu_GetItemVariant(target.text.text)==originalText)
        assert(#logs==0)
    ''')


def test_nil_scrollbar_bam_is_not_treated_as_scrollable(ui):
    """EEex v1.3.1 returns nil (not '') from scrollbar.bam:get() when unset."""
    ui.execute('''
        local unscrollable=makeText(originalText)
        unscrollable.scrollbar.bam.get=function()return nil end
        unscrollable.next=menu.items
        menu.items=unscrollable
        assert(N.Install{runtime=R,reset=reset})
        EEex_Menu_GetItemFunction(menu.reference_onOpen)()
        assert(EEex_Menu_GetItemVariant(unscrollable.text.text)==originalText)
        assert(render():find('Banked XP: 439,000',1,true))
        assert(#logs==0)
    ''')


@pytest.mark.parametrize("phase,policy,cap,bank,expected", [
    ("CH2", "chapter_caps", 16000, 4200, "Banked XP: 4,200 (Chapter 2 Cap: 16,000)"),
    ("CH14", "chapter_caps", 1000000, 0, "Banked XP: 0 (Chapter 14 Cap: 1,000,000)"),
    ("BG1", "bg1_sod", 161000, 12500, "Banked XP: 12,500 (BG1 Cap: 161,000)"),
    ("SOD", "bg1_sod", 500000, 17, "Banked XP: 17 (SoD Cap: 500,000)"),
    ("SOA", "bg1_sod_soa", 2950000, 50000, "Banked XP: 50,000 (SoA Cap: 2,950,000)"),
    ("SOA", "bg1_sod", 8000000, 0, "Banked XP: 0 (No campaign cap)"),
    ("TOB", "bg1_sod_soa", 8000000, 0, "Banked XP: 0 (No campaign cap)"),
])
def test_compact_summary_formats_all_policies(ui, phase, policy, cap, bank, expected):
    actor = ui.globals().actors[11]
    actor.phase, actor.policy, actor.cap, actor.bank = phase, policy, cap, bank
    ui.globals().expectedSummary = expected
    ui.execute('''
        authored[11].proficiencies={details=authored[11].classlevel.first.details..'\\n \\nProficiencies'}
        helpTextString=''
        local prevOpen=originalOpen
        originalOpen=function(token)
            local res=prevOpen(token)
            helpTextString=characters[currentID].proficiencies.details
            return res
        end
        EEex_Menu_SetItemFunction(menu.reference_onOpen,originalOpen)
        summaryTarget=makeText(function()return helpTextString end)
        target.next=summaryTarget
        assert(N.Install{runtime=R,reset=reset})
        EEex_Menu_GetItemFunction(menu.reference_onOpen)()
        local shown=EEex_Menu_GetItemVariant(summaryTarget.text.text)()
        assert(shown:find(expectedSummary,1,true))
        assert(#logs==0)
    ''')


def test_leui_inserts_compact_banked_xp_into_recordInfos_without_duplicating_class_rows(ui):
    ui.execute('''
        authored[11].classlevel.second={details='Mage: level 5; XP: 12500'}
        local classCalls=0
        recordInfos={}
        getClassString=function()
            classCalls=classCalls+1
            table.insert(recordInfos,{1,characters[currentID].classlevel.first.details})
            if characters[currentID].classlevel.second then
                table.insert(recordInfos,{1,''})
                table.insert(recordInfos,{1,characters[currentID].classlevel.second.details})
            end
        end
        local origUpdate=function()
            recordInfos={}
            getClassString()
            table.insert(recordInfos,{1,''})
            table.insert(recordInfos,{1,'Proficiencies'})
        end
        updateAttrTable=origUpdate
        menu={items=nil,reference_onOpen={value=EEex_AddToLuaRegistry(function()
            characters=authored;currentID=requestedID;updateAttrTable()
        end)}}
        assert(N.Install{runtime=R,reset=reset})
        EEex_Menu_GetItemFunction(menu.reference_onOpen)()
        -- Side-effecting LeUI getClassString() must NOT be called a second time.
        assert(classCalls==1)
        assert(recordInfos[1][2]==authored[11].classlevel.first.details)
        assert(recordInfos[3][2]==authored[11].classlevel.second.details)
        assert(recordInfos[4][1]==1 and recordInfos[4][2]=='Banked XP: 439,000 (BG1 Cap: 161,000)')
        assert(recordInfos[6][2]=='Proficiencies')
        -- Switching portrait refreshes recordInfos cleanly without duplication.
        currentID=22
        updateAttrTable()
        assert(classCalls==2)
        assert(recordInfos[1][2]==authored[22].classlevel.first.details)
        assert(recordInfos[2][1]==1 and recordInfos[2][2]=='Banked XP: 17 (SoD Cap: 500,000)')
        assert(recordInfos[4][2]=='Proficiencies')
        N.Remove()
        assert(updateAttrTable==origUpdate and #logs==0)
    ''')


def test_infinity_ui_decorates_information_and_class_tabs_only(ui):
    ui.execute('''
        RgUISkin=0
        currentTab=1
        listItems={}
        local origUpdate=function()
            listItems={}
            if currentTab==1 then
                table.insert(listItems,{'rgempty','0','^DSkills:'})
                table.insert(listItems,{'rgempty','0','Lore: 15'})
            elseif currentTab==2 then
                table.insert(listItems,{'rgempty','0','^DBiography:'})
                table.insert(listItems,{'rgempty','0','Story text'})
            elseif currentTab==3 then
                table.insert(listItems,{'rgempty','0','^DClass:'})
                table.insert(listItems,{'rgempty','0',characters[currentID].classlevel.first.details..'\\n'})
                table.insert(listItems,{'rgempty','0',characters[currentID].kitDesc})
            end
        end
        updateAttrTable=origUpdate
        menu={items=nil,reference_onOpen={value=EEex_AddToLuaRegistry(function()
            characters=authored;currentID=requestedID;updateAttrTable()
        end)}}
        assert(N.Install{runtime=R,reset=reset})
        EEex_Menu_GetItemFunction(menu.reference_onOpen)()
        -- Tab 1 (Information) gets compact summary at top.
        assert(listItems[1][1]=='rgempty' and listItems[1][3]=='Banked XP: 439,000 (BG1 Cap: 161,000)')
        assert(listItems[2][3]=='')
        assert(listItems[3][3]=='^DSkills:')
        -- Tab 2 (Biography) stays untouched.
        currentTab=2;updateAttrTable()
        assert(#listItems==2 and listItems[1][3]=='^DBiography:')
        -- Tab 3 (Class) gets full Banked XP block right after class details and before kitDesc.
        currentTab=3;updateAttrTable()
        assert(listItems[2][3]:find(authored[11].classlevel.first.details,1,true))
        assert(listItems[3][3]:find('Banked XP: 439,000\\nBG1 usable XP limit: 161,000.',1,true))
        assert(listItems[4][3]==authored[11].kitDesc)
        N.Remove()
        assert(updateAttrTable==origUpdate and #logs==0)
    ''')


def test_dragonspear_ui_decorates_overview_list_and_class_tab(ui):
    ui.execute('''
        showOverview=true
        listItems={}
        local origUpdate=function()
            listItems={}
            table.insert(listItems,{nil,'^DSkills:^B'})
            table.insert(listItems,{nil,'Lore: 15'})
        end
        local origUpdateX=function()
            listItems={}
            table.insert(listItems,{nil,'^DSkills:^B'})
        end
        updateAttrTable=origUpdate
        updateAttrTablex=origUpdateX
        local prevOpen=originalOpen
        originalOpen=function(token)
            local res=prevOpen(token)
            updateAttrTable()
            return res
        end
        EEex_Menu_SetItemFunction(menu.reference_onOpen,originalOpen)
        assert(N.Install{runtime=R,reset=reset})
        EEex_Menu_GetItemFunction(menu.reference_onOpen)()
        -- Overview listItems has compact summary at top; Class tab has full block.
        assert(listItems[1][1]==nil and listItems[1][2]=='Banked XP: 439,000 (BG1 Cap: 161,000)')
        assert(listItems[2][2]=='')
        assert(listItems[3][2]=='^DSkills:^B')
        assert(render():find('Banked XP: 439,000\\nBG1 usable XP limit: 161,000.',1,true))
        -- Clicking Overview button (updateAttrTablex) keeps it decorated.
        updateAttrTablex()
        assert(listItems[1][2]=='Banked XP: 439,000 (BG1 Cap: 161,000)')
        -- Leaving Overview hides overview injection cleanly.
        showOverview=false
        updateAttrTable()
        assert(listItems[1][2]=='^DSkills:^B')
        N.Remove()
        assert(updateAttrTable==origUpdate and updateAttrTablex==origUpdateX and #logs==0)
    ''')
