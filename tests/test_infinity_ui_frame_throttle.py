"""Offline tests for component 705 (cbm_infinity_ui_frame_throttle): Lua 5.1/5.2/LuaJIT and WeiDU."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from lupa import lua51, lua52, luajit21
import pytest

from tests.test_store_vigilance import _make_iwdee_game
from tests.test_utility_xp_installer import (
    ROOT,
    SETUP_NAME,
    WEIDU,
    SyntheticGame,
    _file_tree,
    _is_weidu_artifact,
)

COMPONENT = 705
SOURCE = ROOT / "chriz-bg-modpack/ui-perf/m_cbmuip.lua"
RUNTIMES = ("lua51", "lua52", "luajit21")

HARNESS_LUA = r"""
EEex_Active = true

local TestHarness = {
	afterMainFileLoadedListeners = {},
	afterMainFileReloadedListeners = {},
	destroyedListeners = {},
	keyPressedListeners = {},
	clockMs = 1000,
	menusOnStack = {},
	party = {},
	nearby = {},
	counts = {
		inRange = 0,
		spriteItems = 0,
		timedEffects = 0,
		fetchString = 0,
		loadIDS = 0,
		freeIDS = 0,
		getPortraitTooltip = 0,
		setArea = 0,
		searchRaw = 0,
		inspectRaw = 0,
		pcOrderRaw = 0,
		hotkeyRaw = 0,
		effectsAreaRaw = 0,
	},
	keyMap = { [";"] = 59 },
	leakedIDS = {},
}
_G.TestHarness = TestHarness

function Infinity_GetClockTicks()
	return TestHarness.clockMs
end

function Infinity_IsMenuOnStack(name)
	return TestHarness.menusOnStack[name] == true
end

function Infinity_GetScreenSize()
	return 1920, 1080
end

function Infinity_GetNumCharacters()
	return #TestHarness.party
end

function EEex_Sprite_GetNumCharacters()
	return #TestHarness.party
end

function EEex_Sprite_GetInPortrait(idx)
	return TestHarness.party[idx + 1]
end

function EEex_Sprite_GetInPortraitID(idx)
	local s = TestHarness.party[idx + 1]
	return s and s.m_id or -1
end

function Infinity_GetPortraitTooltip(idx)
	TestHarness.counts.getPortraitTooltip = TestHarness.counts.getPortraitTooltip + 1
	local s = TestHarness.party[idx + 1]
	return s and (s._name .. "\n" .. s._hp .. "/" .. s._maxHp) or ""
end

function Infinity_SetArea(...)
	TestHarness.counts.setArea = TestHarness.counts.setArea + 1
end

local STRINGS = {
	[1001] = "Haste",
	[1002] = "Doubles movement rate and attacks per round.",
	[2001] = "Long Sword +1",
	[2002] = "An enchanted long sword.",
}

function Infinity_FetchString(strref)
	TestHarness.counts.fetchString = TestHarness.counts.fetchString + 1
	return STRINGS[strref] or ("STR_" .. tostring(strref))
end

function EEex_Sprite_GetAllOfTypeStringInRange(toon, typeStr, radius, includeDead)
	TestHarness.counts.inRange = TestHarness.counts.inRange + 1
	local out = {}
	for _, s in ipairs(TestHarness.party) do
		out[#out + 1] = s
	end
	for _, s in ipairs(TestHarness.nearby) do
		out[#out + 1] = s
	end
	return out
end

function EEex_Resource_LoadIDS(name)
	TestHarness.counts.loadIDS = TestHarness.counts.loadIDS + 1
	local obj = {
		name = name,
		freed = false,
		hasID = function(self, id) return true end,
		getLine = function(self, id) return name .. "_" .. tostring(id) end,
		free = function(self)
			if not self.freed then
				self.freed = true
				TestHarness.counts.freeIDS = TestHarness.counts.freeIDS + 1
			end
		end,
	}
	TestHarness.leakedIDS[#TestHarness.leakedIDS + 1] = obj
	return obj
end

function EEex_Key_GetFromName(name)
	return TestHarness.keyMap[name]
end

function EEex_Menu_AddAfterMainFileLoadedListener(fn)
	TestHarness.afterMainFileLoadedListeners[#TestHarness.afterMainFileLoadedListeners + 1] = fn
end

function EEex_Menu_AddAfterMainFileReloadedListener(fn)
	TestHarness.afterMainFileReloadedListeners[#TestHarness.afterMainFileReloadedListeners + 1] = fn
end

function EEex_GameState_AddDestroyedListener(fn)
	TestHarness.destroyedListeners[#TestHarness.destroyedListeners + 1] = fn
end

function EEex_Key_AddPressedListener(fn)
	TestHarness.keyPressedListeners[#TestHarness.keyPressedListeners + 1] = fn
end

function TestHarness.makeSprite(id, name, ea, effectSpecs)
	return {
		m_id = id,
		_name = name,
		_hp = 40,
		_maxHp = 40,
		_ea = ea or 2,
		_effectSpecs = effectSpecs or { { icon = "SPWI305C", nameRef = 1001, descRef = 1002, dur = 1200, rem = 600 } },
		m_liveTypeAI = { m_EnemyAlly = ea or 2, m_Race = 1, m_Class = 4, m_Alignment = 0x11 },
		getName = function(self) return self._name end,
	}
end

function TestHarness.installInfinityUIGlobals()
	RgRadarShowPcEffects = 1
	RgRadarKey = ";"
	rgRadarActive = 0
	rgRadarShowCreaturesR = 1
	rgRadarShowCreaturesG = 0
	rgRadarShowCreaturesB = 0
	rgRadarShowExtendRadius = 0
	RgIsModernHud = 0
	RgLargePortraits = 0
	rgpCoef = 4
	rgRadarShowNames = 1
	groundItemsButtonToggle = 0
	RgQuicklootRows = 1
	rgSingleCreInfo = 0
	rgRadarPcOrder = { 0, 0, 0, 0, 0, 0 }
	rgRadarPcNumber = 0
	rgRadarSelectedCreId = 0
	SPRITE_ROW = nil
	my_radar_sprites = {}
	my_radar_sprite = { main_text = "", items = {}, timed_effects = {}, all_info = {} }

	function Sprite_Items(sprite)
		TestHarness.counts.spriteItems = TestHarness.counts.spriteItems + 1
		local name = Infinity_FetchString(2001)
		local desc = Infinity_FetchString(2002)
		return { { is_weapon_selected = true, icon = "ISW1H04", name = name, description = desc } }
	end

	function Sprite_Timed_Effects(sprite)
		TestHarness.counts.timedEffects = TestHarness.counts.timedEffects + 1
		local out = {}
		for _, spec in ipairs(sprite._effectSpecs) do
			out[#out + 1] = {
				icon = spec.icon,
				res = "SPWI305",
				spellName = Infinity_FetchString(spec.nameRef),
				description = Infinity_FetchString(spec.descRef),
				duration = spec.dur,
				remaining = spec.rem,
				opcode = 16,
			}
		end
		return out
	end

	function my_screen_radar_Search_sprites()
		TestHarness.counts.searchRaw = TestHarness.counts.searchRaw + 1
		local result = {}
		local done = {}
		rgRadarPcNumber = 0
		for i = EEex_Sprite_GetNumCharacters(), 1, -1 do
			local toon = EEex_Sprite_GetInPortrait(i - 1)
			local sprites = EEex_Sprite_GetAllOfTypeStringInRange(toon, "[ANYONE]", 448, false)
			for _, sp in ipairs(sprites) do
				if not done[sp.m_id] then
					done[sp.m_id] = true
					local ea = sp.m_liveTypeAI.m_EnemyAlly
					sp.displayed_name = (ea == 2 and 1 or 4) .. " - " .. sp:getName()
					sp.displayed_name_short = sp:getName()
					sp.tooltip = sp:getName() .. "\n" .. sp._hp .. "/" .. sp._maxHp
					local items = Sprite_Items(sp)
					sp.selected = items[1] and items[1].icon or ""
					local timed = Sprite_Timed_Effects(sp)
					local effects = {}
					for _, t in ipairs(timed) do
						effects[#effects + 1] = {
							icon = t.icon,
							name = t.spellName,
							description = t.description,
							duration = t.duration,
							remaining = t.remaining,
						}
					end
					sp.effects = effects
					sp.pc = (ea == 2)
					if ea == 2 then
						rgRadarPcNumber = rgRadarPcNumber + 1
						result[#result + 1] = sp
					elseif rgRadarShowCreaturesR == 1 and ea == 255 then
						result[#result + 1] = sp
					end
				end
			end
		end
		table.sort(result, function(a, b) return a.displayed_name < b.displayed_name end)
		my_radar_sprites = result
	end

	function my_screen_radar_Inspect_sprite(spriteRow)
		TestHarness.counts.inspectRaw = TestHarness.counts.inspectRaw + 1
		local sp = my_radar_sprites[spriteRow]
		if not sp then return end
		rgRadarSelectedCreId = sp.m_id
		local raceIDS = EEex_Resource_LoadIDS("RACE")
		local classIDS = EEex_Resource_LoadIDS("CLASS")
		local race = raceIDS:hasID(sp.m_liveTypeAI.m_Race) and raceIDS:getLine(sp.m_liveTypeAI.m_Race) or ""
		local cls = classIDS:hasID(sp.m_liveTypeAI.m_Class) and classIDS:getLine(sp.m_liveTypeAI.m_Class) or ""
		my_radar_sprite.main_text = sp:getName() .. " " .. race .. " " .. cls
	end

	function rgRadarInspectSprite()
		if SPRITE_ROW ~= nil then
			my_screen_radar_Inspect_sprite(SPRITE_ROW)
		end
	end

	function rgGetRadarPcOrder()
		TestHarness.counts.pcOrderRaw = TestHarness.counts.pcOrderRaw + 1
		for i = 1, Infinity_GetNumCharacters() do
			local pc = Infinity_GetPortraitTooltip(i - 1)
			for j = 1, Infinity_GetNumCharacters() do
				if my_radar_sprites[j] and pc == my_radar_sprites[j].tooltip then
					rgRadarPcOrder[i] = j
					break
				end
			end
		end
	end

	function rgRadarUpdateHotkeySlotPosition(close)
		TestHarness.counts.hotkeyRaw = TestHarness.counts.hotkeyRaw + 1
		Infinity_SetArea("rgHotkeyButton1", 100, nil, nil, nil)
	end

	function rgGetRadarEfectsArea()
		TestHarness.counts.effectsAreaRaw = TestHarness.counts.effectsAreaRaw + 1
		Infinity_SetArea("ui_radar_sprites", nil, nil, 100, nil)
	end

	function rgRadarSearchSpritesPc()
		if rgRadarActive == 0 then
			my_screen_radar_Search_sprites()
			rgRadarInspectSprite()
			rgGetRadarEfectsArea()
		end
	end

	function swapPortraits(idx)
		if #TestHarness.party >= 2 then
			TestHarness.party[1], TestHarness.party[2] = TestHarness.party[2], TestHarness.party[1]
		end
	end

	function rgGetRadarPcRightClick(pc)
		SPRITE_ROW = pc + 1
		my_screen_radar_Inspect_sprite(SPRITE_ROW)
	end
end

function TestHarness.fireMainFileLoaded()
	for _, fn in ipairs(TestHarness.afterMainFileLoadedListeners) do fn() end
end

function TestHarness.fireMainFileReloaded()
	for _, fn in ipairs(TestHarness.afterMainFileReloadedListeners) do fn() end
end

function TestHarness.fireGameDestroyed()
	for _, fn in ipairs(TestHarness.destroyedListeners) do fn() end
end

function TestHarness.fireKeyPressed(k)
	for _, fn in ipairs(TestHarness.keyPressedListeners) do fn(k) end
end
"""


class Env:
    def __init__(self, runtime: str):
        runtimes = {"lua51": lua51, "lua52": lua52, "luajit21": luajit21}
        self.lua = runtimes[runtime].LuaRuntime(encoding=None)
        self.lua.execute(HARNESS_LUA.encode("utf-8"))

    def load_mod(self) -> None:
        self.lua.execute(SOURCE.read_bytes(), name=b"@M_CBMUIP.lua")

    def exec(self, code: str) -> None:
        self.lua.execute(code.encode("utf-8"))

    def eval(self, expr: str):
        return self.lua.eval(expr.encode("utf-8"))


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_noop_without_eeex_or_without_infinity_ui(runtime):
    runtimes = {"lua51": lua51, "lua52": lua52, "luajit21": luajit21}
    raw = runtimes[runtime].LuaRuntime(encoding=None)
    raw.execute(b"EEex_Active = nil")
    raw.execute(SOURCE.read_bytes(), name=b"@M_CBMUIP.lua")
    assert raw.eval(b"_G.CBMUIP == nil")

    env = Env(runtime)
    env.load_mod()
    # Re-loading is idempotent; calling AfterMainFileLoaded without Infinity UI++ globals is a safe no-op.
    env.load_mod()
    env.exec("TestHarness.fireMainFileLoaded(); TestHarness.fireMainFileReloaded()")
    assert env.eval("#TestHarness.afterMainFileLoadedListeners == 1")
    assert env.eval("CBMUIP.InstallWrappers() == false")


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_chargen_portrait_probe_is_not_a_player_selection(runtime):
    env = Env(runtime)
    env.load_mod()
    env.exec("""
        local gender, portrait = {}, {}
        function EEex_Menu_Find(name)
            return ({CHARGEN_GENDER=gender, CHARGEN_PORTRAIT=portrait})[name]
        end
        function EEex_Menu_GetItemFunction(ref) return ref.fn end
        function EEex_Menu_SetItemFunction(ref, f) ref.fn = f end
        function rgGetPortraitList() end
        local realOpens = 0
        local function buildMenus()
            portrait.reference_onOpen = {fn=function(selection)
                realOpens = realOpens + 1
                return selection
            end}
            gender.reference_onOpen = {fn=function(mode)
                if mode == "fail" then error("another handler failed") end
                if mode == "nested" then gender.reference_onOpen.fn("inner") end
                return portrait.reference_onOpen.fn(mode)
            end}
        end
        buildMenus()
        TestHarness.fireMainFileLoaded()
        local first = portrait.reference_onOpen.fn
        TestHarness.fireMainFileReloaded()
        assert(first == portrait.reference_onOpen.fn)
        for _, engine in ipairs({4, 2}) do
            rgGameEngine = engine
            for _, index in ipairs({false, 7}) do
                currentPortrait = index or nil
                rgCustomizedPortraitList = {"stale"}
                local before = realOpens
                assert(gender.reference_onOpen.fn("nested") == nil)
                assert(type(rgCustomizedPortraitList) == "table" and next(rgCustomizedPortraitList) == nil)
                assert(currentPortrait == (index or nil) and realOpens == before)
                assert(portrait.reference_onOpen.fn("chosen") == "chosen")
                assert(realOpens == before + 1)
            end
        end
        buildMenus()
        TestHarness.fireMainFileReloaded()
        assert(gender.reference_onOpen.fn("probe") == nil)
        local ok, why = pcall(gender.reference_onOpen.fn, "fail")
        assert(not ok and tostring(why):find("another handler failed", 1, true))
        assert(portrait.reference_onOpen.fn("in-game") == "in-game")
        rgGameEngine = 3
        assert(gender.reference_onOpen.fn("iwd") == "iwd")
    """)


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_pc_effects_120fps_throttle_tlk_cache_and_invalidation(runtime):
    env = Env(runtime)
    env.load_mod()
    env.exec("""
        local h = TestHarness
        h.installInfinityUIGlobals()
        h.party = {
            h.makeSprite(1, "Charname", 2),
            h.makeSprite(2, "Imoen", 2),
            h.makeSprite(3, "Xan", 2),
            h.makeSprite(4, "Montaron", 2),
        }
        for i = 1, 20 do
            h.nearby[i] = h.makeSprite(100 + i, "Goblin" .. i, 255)
        end
        h.fireMainFileLoaded()
        -- Idempotent reload must not double-wrap.
        h.fireMainFileLoaded()

        -- Simulate 120 frames over 1000 ms (8.33 ms/frame) with only RG_RADAR_PC open (rgRadarActive == 0).
        -- Real RG_RADAR_PC onOpen calls my_screen_radar_Search_sprites() upon opening.
        h.menusOnStack.RG_RADAR_PC = true
        h.clockMs = 1000
        my_screen_radar_Search_sprites()
        for frame = 0, 119 do
            h.clockMs = 1000 + math.floor(frame * 1000 / 120)
            rgRadarUpdateHotkeySlotPosition(0)
            rgGetRadarPcOrder()
            rgRadarSearchSpritesPc()
        end

        assert(h.counts.inRange == 0, "PC-only HUD must skip area range scans")
        assert(h.counts.spriteItems == 0, "PC-only HUD must skip 39-slot inventory scans")
        assert(h.counts.effectsAreaRaw == 0, "Closed RADAR bar must not recompute effects area")
        assert(h.counts.searchRaw == 4, "Expected 4 refreshes in 1000 ms at 250 ms cadence, got " .. h.counts.searchRaw)
        assert(h.counts.timedEffects == 16, "Expected 4 refreshes x 4 PCs = 16, got " .. h.counts.timedEffects)
        assert(h.counts.pcOrderRaw == 4, "Expected 4 pcOrder recomputes, got " .. h.counts.pcOrderRaw)
        assert(h.counts.hotkeyRaw == 4, "Expected 4 hotkey layout recomputes, got " .. h.counts.hotkeyRaw)
        -- TLK cache: 2 unique strrefs across 4 PCs x 4 refreshes fetched only once per strref!
        assert(h.counts.fetchString == 2, "Expected 2 total TLK reads, got " .. h.counts.fetchString)

        -- Verify RG_RADAR_EFFDESC popup data & timer fields stay intact on my_radar_sprites.
        assert(rgRadarPcNumber == 4)
        assert(rgRadarPcOrder[1] ~= nil and my_radar_sprites[rgRadarPcOrder[1]].effects[1].name == "Haste")
        assert(my_radar_sprites[rgRadarPcOrder[1]].effects[1].description == "Doubles movement rate and attacks per round.")

        -- Companion joining 10 ms later invalidates immediately on the next frame!
        h.clockMs = h.clockMs + 10
        h.party[5] = h.makeSprite(5, "Jaheira", 2)
        rgRadarSearchSpritesPc()
        rgGetRadarPcOrder()
        assert(h.counts.searchRaw == 5 and h.counts.pcOrderRaw == 5 and rgRadarPcNumber == 5)

        -- Swapping portraits 5 ms later invalidates pcOrder immediately!
        h.clockMs = h.clockMs + 5
        swapPortraits(0)
        rgRadarSearchSpritesPc()
        rgGetRadarPcOrder()
        assert(h.counts.searchRaw == 6 and h.counts.pcOrderRaw == 6)

        -- Closing RG_RADAR_PC (close = 1) is never throttled.
        rgRadarUpdateHotkeySlotPosition(1)
        assert(h.counts.hotkeyRaw == 5)
    """)


@pytest.mark.parametrize("runtime", RUNTIMES)
def test_full_radar_transition_and_ids_leak_prevention(runtime):
    env = Env(runtime)
    env.load_mod()
    env.exec("""
        local h = TestHarness
        h.installInfinityUIGlobals()
        h.party = { h.makeSprite(1, "Charname", 2), h.makeSprite(2, "Imoen", 2) }
        h.nearby = { h.makeSprite(101, "Sarevok", 255) }
        h.fireMainFileLoaded()

        -- Start in PC-only mode.
        rgRadarSearchSpritesPc()
        assert(h.counts.inRange == 0 and #my_radar_sprites == 2)

        -- Open RADAR only 10 ms later: mode pc -> full bypasses 250 ms cooldown immediately!
        h.clockMs = h.clockMs + 10
        rgRadarActive = 1
        h.menusOnStack.RADAR = true
        SPRITE_ROW = 3
        my_screen_radar_Search_sprites()
        assert(h.counts.inRange == 2, "Opening full RADAR must execute real area scan immediately")
        assert(#my_radar_sprites == 3, "Enemy sprite must appear in RADAR immediately")
        assert(h.counts.spriteItems == 3, "Full RADAR populates weapon icons via Sprite_Items")

        -- Run 60 rendered frames at 120 FPS inside RADAR (over ~500 ms -> 2 more scans: total 3 full scans).
        local inspectAtOpen = h.counts.inspectRaw
        for frame = 1, 60 do
            h.clockMs = h.clockMs + 8
            my_screen_radar_Search_sprites()
            rgRadarInspectSprite()
            rgGetRadarEfectsArea()
        end
        assert(h.counts.inspectRaw == 2, "Inspect should run once per gen change, got " .. h.counts.inspectRaw)
        assert(h.counts.effectsAreaRaw <= 3, "EffectsArea must follow search cadence, got " .. h.counts.effectsAreaRaw)
        -- Switching inspected row mid-frame runs immediately.
        SPRITE_ROW = 2
        rgRadarSelectedCreId = 2
        rgRadarInspectSprite()
        assert(h.counts.inspectRaw == 3)
        assert(my_radar_sprite.main_text:find("RACE_1") ~= nil and my_radar_sprite.main_text:find("CLASS_4") ~= nil)

        -- RACE & CLASS IDS loaded only once each (never leaked per frame!), then freed on session destroy.
        assert(h.counts.loadIDS == 2, "Expected 2 total IDS loads, got " .. h.counts.loadIDS)
        assert(h.counts.freeIDS == 0)
        h.fireGameDestroyed()
        assert(h.counts.freeIDS == 2, "Cached IDS objects must free cleanly on game destroy")
    """)


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU")
def test_weidu_parse_check():
    result = subprocess.run(
        [str(WEIDU), "--noautoupdate", "--nogame", "--parse-check", "TPA",
         "chriz-bg-modpack/lib/cbm_infinity_ui_frame_throttle.tpa"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=30,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "ERROR" not in output and "WARNING" not in output, output


def _game_files(root: Path) -> dict[str, bytes]:
    return {
        name: payload
        for name, payload in _file_tree(root).items()
        if not _is_weidu_artifact(name)
    }


def _run_component(game_root: Path, *, uninstall: bool = False) -> str:
    assert WEIDU is not None
    result = subprocess.run(
        [
            str(WEIDU),
            SETUP_NAME,
            "--game", str(game_root),
            "--force-uninstall-list" if uninstall else "--force-install-list",
            str(COMPONENT),
            "--language", "0",
            "--use-lang", "en_us",
            "--no-exit-pause",
            "--noautoupdate",
            "--no-auto-tp2",
            "--quick-log",
        ],
        cwd=game_root,
        capture_output=True,
        text=True,
        errors="replace",
        timeout=90,
        check=False,
    )
    transcript = result.stdout + result.stderr
    assert result.returncode == 0, transcript
    assert "ERROR:" not in transcript and "INSTALLED WITH WARNINGS" not in transcript, transcript
    return transcript


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU")
@pytest.mark.parametrize("game_type", ("bgee", "bg2ee", "eet", "iwdee"))
@pytest.mark.parametrize("existing", (None, b"-- prior ui throttle\n\xff"))
def test_install_reinstall_we_overwrite_and_uninstall_across_engines(tmp_path, game_type, existing):
    if game_type == "iwdee":
        game_root = _make_iwdee_game(tmp_path / "game", eeex=True)
    else:
        game_root = SyntheticGame(tmp_path / "game", game=game_type, eeex=True).root
    if existing is not None:
        (game_root / "override" / "m_cbmuip.lua").write_bytes(existing)
    before = _game_files(game_root)
    payload = SOURCE.read_bytes()

    for _ in range(2):
        transcript = _run_component(game_root)
        assert "SUCCESSFULLY INSTALLED" in transcript
        active_log = "\n".join(
            line for line in (game_root / "weidu.log").read_text(encoding="utf-8", errors="replace").splitlines()
            if not line.lstrip().startswith("//")
        )
        assert re.search(rf"(?m)#0\s+#{COMPONENT}\b", active_log)
        expected = dict(before)
        expected["OVERRIDE/M_CBMUIP.LUA"] = payload
        assert _game_files(game_root) == expected

    transcript = _run_component(game_root, uninstall=True)
    assert "SUCCESSFULLY REMOVED" in transcript
    assert _game_files(game_root) == before


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU")
def test_missing_eeex_logs_inactive(tmp_path):
    game = SyntheticGame(tmp_path / "game", game="bg2ee", eeex=False)
    before = _game_files(game.root)
    transcript = _run_component(game.root)
    assert "[CBM UI perf] EEex (M___EEex.lua) not detected; Infinity UI++ frame throttle left inactive." in transcript
    assert "SUCCESSFULLY INSTALLED" in transcript
    assert _game_files(game.root) == before
