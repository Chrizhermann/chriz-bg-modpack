"""Offline Lua (5.1 / 5.2 / LuaJIT) + WeiDU 249 verification for Component 701 (cbm_store_vigilance_and_fence)."""
from __future__ import annotations

import re
import shutil
import struct
import subprocess
from pathlib import Path

from lupa import lua51, lua52, luajit21
import pytest

from tests.test_utility_xp_installer import (
    MOD_NAME,
    ONE_EMPTY_STRING_TLK,
    SETUP_NAME,
    WEIDU,
    SyntheticGame,
    _file_tree,
    _is_weidu_artifact,
    _write_key_and_bif,
)

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "chriz-bg-modpack/store-vigilance"
COMPONENT = 701
RUNTIMES = ("lua51", "lua52", "luajit21")

VANILLA_ENGINEST = (
    "2DA                                                      V1.0\n"
    "0\n"
    "                                                         StrRef\n"
    "STRREF_ATTENTION_DIALOG                                  10467\n"
    "STRREF_GUI_HELP_PICK_POCKETS                             9597\n"
    "STRREF_GUI_MIXED_PICK_POCKETS                            9463\n"
)


def _read_tlk_strings(tlk_path: Path) -> list[str]:
    data = tlk_path.read_bytes()
    count, str_off = struct.unpack_from("<II", data, 10)
    out = []
    for i in range(count):
        off, ln = struct.unpack_from("<II", data, 18 + i * 26 + 18)
        out.append(data[str_off + off : str_off + off + ln].decode("utf-8", "replace"))
    return out


def _make_sto(store_type: int = 0, flags: int = 0x0207, buy_markup: int = 150, sell_markdown: int = 30, steal_diff: int = 20, buy_cats: list[int] | None = None) -> bytes:
    hdr = bytearray(0x9C)
    hdr[0:8] = b"STORV1.0"
    struct.pack_into("<IIIII", hdr, 0x08, store_type, 1, flags, buy_markup, sell_markdown)
    struct.pack_into("<HH", hdr, 0x20, steal_diff, 0)
    cats = buy_cats or []
    struct.pack_into("<IIII", hdr, 0x2C, 0x9C, len(cats), 0x9C, 0)
    struct.pack_into("<II", hdr, 0x4C, 0x9C, 0)
    struct.pack_into("<II", hdr, 0x70, 0x9C, 0)
    for c in cats:
        hdr.extend(struct.pack("<I", c))
    return bytes(hdr)


def _make_iwdee_game(root: Path, *, eeex: bool = True) -> Path:
    root.mkdir()
    override = root / "override"
    override.mkdir()
    shutil.copy2(ROOT / SETUP_NAME, root / SETUP_NAME)
    shutil.copytree(ROOT / MOD_NAME, root / MOD_NAME)
    _write_key_and_bif(root, [("HOWPARTY", "2DA", b"2DA V1.0\r\n0\r\n")])
    lang_tlk = root / "lang" / "en_us" / "dialog.tlk"
    lang_tlk.parent.mkdir(parents=True)
    lang_tlk.write_bytes(ONE_EMPTY_STRING_TLK)
    (root / "dialog.tlk").write_bytes(ONE_EMPTY_STRING_TLK)
    (root / "Baldur.lua").write_bytes(b"-- IWD:EE settings\r\n")
    if eeex:
        (override / "m___eeex.lua").write_bytes(b"-- synthetic EEex marker\r\n")
    return root


def _override_tree(root: Path) -> dict[str, bytes]:
    return {
        k: v
        for k, v in _file_tree(root / "override").items()
        if not _is_weidu_artifact(k)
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


def _make_lua(rt_name: str):
    factory = {"lua51": lua51, "lua52": lua52, "luajit21": luajit21}[rt_name]
    lua = factory.LuaRuntime(unpack_returned_tuples=True)
    globals_db: dict[str, int] = {}
    ini_db: dict[tuple[str, str], object] = {}
    messages: list[str] = []
    popups: list[str] = []
    pushed_menus: list[str] = []

    g = lua.globals()
    g._py_get_global = lambda k: globals_db.get(str(k).upper(), 0)
    g._py_set_global = lambda k, v: globals_db.__setitem__(str(k).upper(), int(v))
    g._py_get_ini = lambda sec, key, default=0: ini_db.get((str(sec), str(key)), default)
    g._py_set_ini = lambda sec, key, val: ini_db.__setitem__((str(sec), str(key)), val)
    g._py_msg = lambda msg: messages.append(str(msg))
    g._py_popup = lambda msg: popups.append(str(msg))
    g._py_push = lambda m: pushed_menus.append(str(m))
    g._py_pop = lambda m: pushed_menus.append("POP:" + str(m))

    lua.execute("""
        EEex_Active = true
        EEex_GameState_GetGlobalInt = function(k) return _py_get_global(k) end
        EEex_GameState_SetGlobalInt = function(k, v) _py_set_global(k, v) end
        Infinity_GetINIValue = function(s, k, d) return _py_get_ini(s, k, d) end
        Infinity_SetINIValue = function(s, k, v) _py_set_ini(s, k, v) end
        Infinity_DisplayString = function(m) _py_msg(m) end
        popupInfo = function(m) _py_popup(m) end
        Infinity_PushMenu = function(m) _py_push(m) end
        Infinity_PopMenu = function(m) _py_pop(m) end
    """)
    lua.execute((SRC_DIR / "czstl.lua").read_text(encoding="utf-8"))
    return lua, g.CZSTL, globals_db, ini_db, messages, popups, pushed_menus


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable")
def test_weidu_parse_check():
    result = subprocess.run(
        [str(WEIDU), "--noautoupdate", "--nogame", "--parse-check", "TPA",
         "chriz-bg-modpack/lib/cbm_store_vigilance.tpa"],
        cwd=ROOT, capture_output=True, text=True, errors="replace", timeout=30,
    )
    out = result.stdout + result.stderr
    assert result.returncode == 0, out
    assert "ERROR" not in out and "WARNING" not in out, out


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable")
@pytest.mark.parametrize("game_type", ("bgee", "bg2ee", "eet", "iwdee"))
def test_install_iwd_sto_setup_we_overwrite_and_byte_exact_uninstall(tmp_path, game_type):
    if game_type == "iwdee":
        game_root = _make_iwdee_game(tmp_path / "game", eeex=True)
        # Seed vanilla IWD:EE honest stores (CanSteal=0) and Root Cellar / Nym / Hobart (Fence=0)
        (game_root / "override" / "kusmith.sto").write_bytes(_make_sto(0, 0x0207, 150, 30, 20, [20, 25]))
        (game_root / "override" / "kuork0.sto").write_bytes(_make_sto(0, 0x0607, 160, 30, 100, [11]))
        (game_root / "override" / "kutav.sto").write_bytes(_make_sto(1, 0x0040, 120, 80, 100, []))
        (game_root / "override" / "ldd_nym.sto").write_bytes(_make_sto(0, 0x0607, 180, 40, 100, [2, 10]))
        (game_root / "override" / "hobart.sto").write_bytes(_make_sto(0, 0x0607, 120, 80, 100, [10, 20]))
    else:
        game_root = SyntheticGame(tmp_path / "game", game=game_type, eeex=True).root

    (game_root / "override" / "enginest.2da").write_text(VANILLA_ENGINEST, encoding="ascii")
    before_ovr = _override_tree(game_root)

    for _ in range(2):
        transcript = _run_component(game_root)
        assert "SUCCESSFULLY INSTALLED" in transcript

    after_ovr = _override_tree(game_root)
    assert after_ovr["CZSTL.LUA"] == (SRC_DIR / "czstl.lua").read_bytes()
    assert after_ovr["M_CZSTL.LUA"] == (SRC_DIR / "m_czstl.lua").read_bytes()
    assert after_ovr["CZSTL.MENU"] == (SRC_DIR / "czstl.menu").read_bytes()

    eng_txt = (game_root / "override" / "enginest.2da").read_text(encoding="ascii")
    m = re.search(r"STRREF_GUI_HELP_PICK_POCKETS\s+(\d+)", eng_txt)
    assert m is not None
    tlk = _read_tlk_strings(game_root / "lang" / "en_us" / "dialog.tlk")
    help_str = tlk[int(m.group(1))]
    assert "Bag of Holding" in help_str
    if game_type == "iwdee":
        assert "65% risk commission" in help_str
        # Honest IWD stores have 0x08 CanSteal ON and 0x1000 Fence OFF
        for honest in ("KUSMITH.STO", "KUORK0.STO"):
            fl = struct.unpack_from("<I", after_ovr[honest], 0x10)[0]
            assert (fl & 0x08) == 0x08
            assert (fl & 0x1000) == 0
        # KUTAV (Root Cellar) has Drinks (0x40) + Buy/Sell (0x03) + Fence (0x1000), CanSteal OFF, md=30, 32 buy categories
        kutav = after_ovr["KUTAV.STO"]
        kt_flags, _, kt_md = struct.unpack_from("<III", kutav, 0x10)
        kt_boff, kt_bcnt = struct.unpack_from("<II", kutav, 0x2C)
        assert (kt_flags & 0x1043) == 0x1043
        assert (kt_flags & 0x08) == 0
        assert kt_md == 30
        assert kt_bcnt == 32
        assert kt_boff + kt_bcnt * 4 == len(kutav)
        cats = {struct.unpack_from("<I", kutav, kt_boff + i * 4)[0] for i in range(kt_bcnt)}
        assert 0 not in cats and 8 not in cats and 37 not in cats  # Quest items, keys & Gerth's books excluded!
        # Nym & Hobart are Fences with CanSteal OFF
        for fn in ("LDD_NYM.STO", "HOBART.STO"):
            fl = struct.unpack_from("<I", after_ovr[fn], 0x10)[0]
            assert (fl & 0x1002) == 0x1002
            assert (fl & 0x08) == 0
        assert struct.unpack_from("<I", after_ovr["HOBART.STO"], 0x18)[0] == 40
    else:
        assert "20% commission" in help_str

    _run_component(game_root, uninstall=True)
    assert _override_tree(game_root) == before_ovr


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable")
def test_missing_eeex_logs_inactive_cleanly(tmp_path):
    game = SyntheticGame(tmp_path / "game", game="bg2ee", eeex=False)
    before = _override_tree(game.root)
    transcript = _run_component(game.root)
    assert "[CBM store vigilance] Inactive: EEex (override/M___EEex.lua) was not found." in transcript
    assert _override_tree(game.root) == before


@pytest.mark.parametrize("rt_name", RUNTIMES)
def test_40_playthrough_scenarios_and_boundaries(rt_name):
    lua, C, *_ = _make_lua(rt_name)

    def chance(pp, rep, shady, tier, price, weight, bag, vig):
        r = C.ComputeStealChance(
            lua.table_from({
                "pickPockets": pp,
                "reputation": rep,
                "isShady": shady,
                "tier": tier,
                "price": price,
                "weight": weight,
                "hasBag": bag,
                "vigilance": vig,
            })
        )
        return int(r.chance)

    assert chance(35, 12, False, 1, 2, 1, False, 0) == 42
    assert chance(65, 12, False, 1, 100, 10, False, 0) == 61
    assert chance(50, 13, False, 2, 2000, 1, False, 0) == 5
    assert chance(115, 14, False, 2, 2000, 1, False, 0) == 66
    assert chance(155, 14, False, 2, 2000, 1, False, 0) == 94
    assert chance(60, 18, False, 4, 1100, 0, False, 0) == 1
    assert chance(175, 18, False, 4, 1500, 0, False, 0) == 84
    assert chance(180, 4, True, 3, 7000, 6, True, 0) == 83
    assert chance(180, 18, True, 3, 7000, 6, True, 0) == 83
    assert chance(225, 18, False, 4, 19000, 4, True, 0) == 91
    assert chance(225, 18, False, 4, 19000, 4, True, 45) == 69
    assert chance(225, 18, False, 4, 19000, 4, True, 90) == 3
    assert chance(165, 15, False, 1, 75, 1, False, 0) == 99
    assert chance(225, 180, False, 4, 19000, 4, True, 0) == 91


@pytest.mark.parametrize("rt_name", RUNTIMES)
def test_bg_vs_iwd_fence_economy_stack_guard_and_caught_consequences(rt_name):
    lua, C, _, _, _, popups, pushed_menus = _make_lua(rt_name)
    C._mockPartyGold = 3000
    C._mockReputation = 14
    C._state.menuLoaded = True

    lua.execute("""
        store = {
            storeItems = {
                { item = { res = "WA2DAK", stackSize = 0 }, label = "Zerth Blade", highlight = 1, amountSelected = 1 },
            },
            groupItems = {
                { item = { res = "RING07", stolen = true }, label = "Ring +2", value = 1000, count = 1, valid = 1, highlight = 1 },
                { item = { res = "SW1H05", stolen = false }, label = "Sword +1", value = 200, count = 1, valid = 1, highlight = 1 },
            },
        }
        closedStore = 0
        storeScreen = {
            IsContainer = function() return false end,
            IsCloseBagButtonClickable = function() return false end,
            IsStealEnabled = function() return true end,
            IsStealItemButtonClickable = function() return true end,
            OnStealItemButtonClick = function() error("NATIVE STEAL MUST NOT FIRE ON FAILURE") end,
            IsBuyItemButtonClickable = function() return true end,
            OnBuyItemButtonClick = function() end,
            IsSellItemButtonClickable = function() return true end,
            GetGroupCost = function()
                local tot = 0
                for _, r in ipairs(store.groupItems) do
                    if r.highlight == 1 then tot = tot + (r._cbrstlOrigVal or r.value) * r.count end
                end
                return tot
            end,
            OnSellItemButtonClick = function()
                CZSTL._AddPartyGold(1000 + 200)
                store.groupItems = {}
            end,
            SelectStoreItem = function(self, idx, hi) store.storeItems[idx + 1].highlight = hi and 1 or 0 end,
            SelectGroupItem = function(self, idx, hi)
                if store.groupItems[idx + 1] then store.groupItems[idx + 1].highlight = hi and 1 or 0 end
            end,
            UpdateBuySellPanel = function() end,
            OnMainDoneButtonClick = function() closedStore = closedStore + 1 end,
            OnRentRoomButtonClick = function() return "rented" end,
        }
    """)
    C.WrapStoreUI()

    # 1. BG Fence (-20% commission: 1000 -> 800, clean 200 untouched)
    C._mockIsIWDEE = False
    C._mockStoreInfo = lua.eval("{ storeKey = 'JAYES', displayName = 'Jayes', storeFlags = 0x100F, isFence = true, nativeCanSteal = true }")
    C.SyncGroupItems()
    assert int(lua.globals().store.groupItems[1].value) == 800
    assert int(lua.globals().store.groupItems[2].value) == 200
    assert "-20% on Stolen" in C.GetHudStatusText()

    # 2. IWD:EE Fence at Root Cellar (-65% frontier commission: 1000 -> 350, clean 200 untouched!)
    C._mockIsIWDEE = True
    lua.globals().store.groupItems[1]._cbrstlOrigVal = None
    lua.globals().store.groupItems[1].value = 1000
    C._mockStoreInfo = lua.eval("{ storeKey = 'KUTAV', displayName = 'The Root Cellar', storeFlags = 0x1043, isFence = true, nativeCanSteal = false }")
    C.SyncGroupItems()
    assert int(lua.globals().store.groupItems[1].value) == 350
    assert int(lua.globals().store.groupItems[2].value) == 200
    assert "-65% on Stolen" in C.GetHudStatusText()
    assert int(lua.globals().storeScreen.GetGroupCost(lua.globals().storeScreen)) == 550
    lua.globals().storeScreen.OnSellItemButtonClick(lua.globals().storeScreen)
    assert C._mockPartyGold == 3000 + 350 + 200

    # 3. IWD:EE Bags of Holding vs IWD Gem/Potion/Scroll bags
    assert C.IsBagOfHoldingRes("BAGH01") is True
    assert C.IsBagOfHoldingRes("GEMBG01") is False
    assert C.IsBagOfHoldingRes("PTNBG01") is False
    assert C.IsBagOfHoldingRes("SCRCS01") is False

    # 4. Caught Major Incident at Orrick's Study (KUORK0, Tier IV) -> Refuse & Leave -> Banned (including Inn rooms!)
    C._mockStoreInfo = lua.eval("{ storeKey = 'KUORK0', displayName = 'Orrick', cStore = { m_nBuyMarkUp = 150 }, storeFlags = 8, buyMarkup = 150, isFence = false, nativeCanSteal = true }")
    C._mockItemMeta = lua.eval("{ WA2DAK = { price = 8000, weight = 4, itemType = 20, maxStack = 1 } }")
    C._mockThiefSprite = lua.eval("{ pickPockets = 80 }")
    C._rngOverride = lambda: 100
    lua.globals().storeScreen.OnStealItemButtonClick(lua.globals().storeScreen)
    assert "CZSTL_CAUGHT" in pushed_menus
    C.OnCaughtRefuseAndLeave()
    assert C._mockReputation == 12
    assert lua.globals().storeScreen.OnRentRoomButtonClick(lua.globals().storeScreen) is None
    assert len(popups) >= 1


@pytest.mark.parametrize("rt_name", RUNTIMES)
@pytest.mark.parametrize("resolved_strings", [False, True])
def test_iwdee_steal_button_overlap_repositioned_cleanly(rt_name, resolved_strings):
    lua, C, *_ = _make_lua(rt_name)
    injected = []
    lua.globals().uiItemType = lua.eval("{ ITEM_BUTTON = 2, ITEM_LABEL = 0 }")
    steal_txt = "Steal" if resolved_strings else "STEAL_BUTTON"
    close_txt = "Close Bag" if resolved_strings else "CLOSE_CONTAINER_BUTTON"
    lua.execute(f"""
        uiStrings = {{ STEAL_BUTTON = "Steal", CLOSE_CONTAINER_BUTTON = "Close Bag", BUY_BUTTON = "Buy", SELL_BUTTON = "Sell" }}
        local buyBtn   = {{ type = 2, text = "", area = {{ x = 218, y = 539, w = 201, h = 42 }} }}
        local sellBtn  = {{ type = 2, text = "", area = {{ x = 430, y = 539, w = 201, h = 43 }} }}
        local stealBtn = {{ type = 2, text = "{steal_txt}", area = {{ x = 360, y = 532, w = 201, h = 43 }}, bam = {{ resref = "GUIBUTNT", sequence = 0, scaletoclip = 1 }}, pad = {{ x = 0, y = 0, w = 0, h = 0 }} }}
        local closeBtn = {{ type = 2, text = "{close_txt}", area = {{ x = 644, y = 539, w = 200, h = 42 }} }}
        buyBtn.next = sellBtn
        sellBtn.next = stealBtn
        stealBtn.next = closeBtn
        _iwdStoreMenu = {{ width = 864, height = 710, items = buyBtn, stealRef = stealBtn }}
        EEex_Menu_LoadFile = function(f) end
        EEex_Menu_Find = function(name)
            if name == "STORE_BUYSELL" then return _iwdStoreMenu end
            return nil
        end
        EEex_Menu_GetItemVariant = function(v)
            if v == "" then return "" end
            return v
        end
        EEex_Menu_GetItem = function(name) return {{ name = name }} end
        EEex_Menu_CreateTemplateFromCopy = function(m, t, proto) end
    """)
    lua.globals()._py_inject = lambda m, t, iid, x, y, w, h: injected.append((str(t), int(x), int(y), int(w), int(h)))
    lua.execute("""
        EEex_Menu_InjectTemplateInstance = function(m, t, iid, x, y, w, h)
            _py_inject(m, t, iid, x, y, w, h)
            return { bam = {}, pad = {} }
        end
    """)
    C.InjectStoreWidgets()
    steal_area = lua.globals()._iwdStoreMenu.stealRef.area
    # Overlapping IWD Steal button moved cleanly from (360, 532) to (644, 539, 200, 42)!
    assert (int(steal_area.x), int(steal_area.y), int(steal_area.w), int(steal_area.h)) == (644, 539, 200, 42)
    assert injected == [("CZSTL_FineButton", 644, 539, 200, 42)]


@pytest.mark.parametrize("rt_name", RUNTIMES)
def test_sav_cached_iwdee_and_bg2_stores_upgrade_in_live_memory(rt_name):
    lua, C, *_ = _make_lua(rt_name)
    C._mockStoreInfo = None
    C._state.isIWDEE = True
    lua.execute("""
        storeScreen = {
            IsContainer = function() return false end,
            IsCloseBagButtonClickable = function() return false end,
            GetStoreName = function() return "Conlan's Smithy" end,
        }
        _mockHdr = { m_nStoreFlags = 3, m_nStoreType = 0, m_nStealDifficulty = 128, m_nBuyMarkUp = 150 }
        EngineGlobals = {
            g_pBaldurChitin = {
                m_pEngineStore = {
                    m_cResStore = { get = function() return "KUSMITH" end },
                    m_pStore = { m_header = _mockHdr },
                }
            }
        }
    """)
    info = C._GetLiveStoreInfo()
    assert bool(info.nativeCanSteal) is True
    assert bool(info.isFence) is False
    assert int(lua.globals()._mockHdr.m_nStoreFlags) == 11
    assert int(lua.globals()._mockHdr.m_nStealDifficulty) == 0

    lua.execute("""
        _mockHdr.m_nStoreFlags = 3
        EngineGlobals.g_pBaldurChitin.m_pEngineStore.m_cResStore.get = function() return "LDD_NYM" end
    """)
    info_nym = C._GetLiveStoreInfo()
    assert bool(info_nym.isFence) is True
    assert bool(info_nym.nativeCanSteal) is False
    assert int(lua.globals()._mockHdr.m_nStoreFlags) == 0x1003


@pytest.mark.parametrize("rt_name", RUNTIMES)
def test_eeex_options_tab_strings_and_no_active_store_crash_guard(rt_name):
    lua, C, *_ = _make_lua(rt_name)
    lua.execute("""
        _opts = {}
        _tabs = {}
        _transListeners = {}
        _iniSets = 0
        _updateCalls = 0
        _menus = {}
        function Infinity_IsMenuOnStack(name) return _menus[name] == true end
        function Infinity_SetINIValue() _iniSets = _iniSets + 1 end
        function EEex_Menu_AddTranslationLoadedListener(fn) table.insert(_transListeners, fn) end
        function EEex_Options_AddTab(id, fn) _tabs[id] = fn() end
        function EEex_Options_Register(id, o) _opts[id] = o; return o end
        function EEex_Options_Get(id) return _opts[id] end
        EEex_Options_Private_Storage = {}
        function EEex_Options_Option_new(o)
            o._set = function(s, v) s._w = v; s.storage:write(s, v) end
            return o
        end
        EEex_Options_Option = { new = EEex_Options_Option_new }
        EEex_Options_ToggleType = { new = function() return {} end }
        EEex_Options_ToggleWidget = { new = function() return {} end }
        EEex_Options_ClampedAccessor = { new = function(o) return o end }
        EEex_Options_DisplayEntry = { new = function(o) return o end }
        storeScreen = {
            UpdateBuySellPanel = function() _updateCalls = _updateCalls + 1 end,
            IsContainer = function() error("storeScreen inactive crash!") end,
        }
        e = { GetActiveEngine = function() return {} end } -- Title/Start screen active, NOT storeScreen
    """)
    C.RegisterOptions()
    assert lua.globals().uiStrings["CZSTL_Tab"] == "Store & Fence"
    assert lua.globals().uiStrings["CZSTL_ShowExactNumbers"] == "Show Exact Steal Numbers"
    assert "Transparency / testing mode" in lua.globals().uiStrings["CZSTL_ShowExactNumbers_Desc"]
    assert int(lua.globals()._opts["CZSTL_ShowExactNumbers"]["default"]) == 0
    assert lua.globals()._tabs["CZSTL_Tab"][1][1]["optionID"] == "CZSTL_Enabled"
    assert lua.globals()._tabs["CZSTL_Tab"][1][2]["optionID"] == "CZSTL_ShowExactNumbers"

    # Simulate switching away from CZSTL_Tab on title screen without store open (must not call UpdateBuySellPanel or IsContainer)
    lua.execute("""
        _iniSets = 0
        local opt = _opts["CZSTL_Enabled"]
        opt.storage:write(opt, 1) -- unchanged: 0 INI writes
        assert(_iniSets == 0)
        opt.storage:write(opt, 0) -- changed while storeScreen inactive: 0 UpdateBuySellPanel calls!
        assert(_iniSets == 1 and _updateCalls == 0)
        local exOpt = _opts["CZSTL_ShowExactNumbers"]
        exOpt.storage:write(exOpt, 0) -- unchanged: 0 INI writes
        assert(_iniSets == 1)
        exOpt.storage:write(exOpt, 1) -- changed while storeScreen inactive: 0 UpdateBuySellPanel calls!
        assert(_iniSets == 2 and _updateCalls == 0)
        assert(CZSTL._IsContainerOpen() == false)
        assert(CZSTL._GetLiveStoreInfo() == nil)
    """)

    # Simulate L_en_US.LUA wipe + getUiString self-key fallback
    lua.execute('uiStrings = { CZSTL_Tab = "CZSTL_Tab", CZSTL_Enabled = "CZSTL_Enabled", CZSTL_ShowExactNumbers = "CZSTL_ShowExactNumbers" }')
    lua.execute('for _, fn in ipairs(_transListeners) do fn() end')
    assert lua.globals().uiStrings["CZSTL_Tab"] == "Store & Fence"
    assert lua.globals().uiStrings["CZSTL_Enabled"] == "Merchant Vigilance & Fence Economy"
    assert lua.globals().uiStrings["CZSTL_ShowExactNumbers"] == "Show Exact Steal Numbers"
    assert "Transparency / testing mode" in lua.globals().uiStrings["CZSTL_ShowExactNumbers_Desc"]

    # When STORE_BUYSELL IS open, toggling either option refreshes the store panel
    lua.execute("""
        _menus.STORE_BUYSELL = true
        local opt = _opts["CZSTL_Enabled"]
        opt.storage:write(opt, 1)
        assert(_updateCalls == 1)
        local exOpt = _opts["CZSTL_ShowExactNumbers"]
        exOpt.storage:write(exOpt, 0)
        assert(_updateCalls == 2)
    """)


@pytest.mark.parametrize("rt_name", RUNTIMES)
def test_default_stone_well_hud_and_custom_ui_layout_gate(rt_name):
    # 1. Default BG2/IWD STORE_CHOOSER with all 4 tab buttons (x=110..388) + DONE at y=658 injects TierBadge + StatusWell
    lua, C, *_ = _make_lua(rt_name)
    injected = []
    lua.globals().uiItemType = lua.eval("{ ITEM_BUTTON = 2, ITEM_LABEL = 0 }")
    lua.globals()._py_inject = lambda m, t, iid, x, y, w, h: injected.append((str(m), str(t), int(x), int(y), int(w), int(h)))
    lua.execute("""
        uiStrings = { STEAL_BUTTON = "STEAL_BUTTON", DONE_BUTTON = "DONE_BUTTON" }
        local buyBtn   = { type = 2, text = "BUY_BUTTON", area = { x = 136, y = 532, w = 201, h = 43 } }
        local stealBtn = { type = 2, text = "STEAL_BUTTON", area = { x = 360, y = 532, w = 201, h = 43 }, bam = { resref = "GUIOSTUM", sequence = 0, scaletoclip = 0 }, pad = { x = 0, y = 0, w = 0, h = 0 } }
        buyBtn.next = stealBtn
        local t0 = { type = 2, text = "", area = { x = 110, y = 616, w = 62, h = 64 } }
        local t1 = { type = 2, text = "", area = { x = 182, y = 616, w = 62, h = 64 } }
        local t2 = { type = 2, text = "", area = { x = 254, y = 616, w = 62, h = 64 } }
        local t3 = { type = 2, text = "", area = { x = 326, y = 616, w = 62, h = 64 } }
        local doneBtn = { type = 2, text = "DONE_BUTTON", area = { x = 638, y = 658, w = 204, h = 44 } }
        t0.next = t1; t1.next = t2; t2.next = t3; t3.next = doneBtn
        _buyMenu = { width = 864, height = 710, items = buyBtn }
        _chooserMenu = { width = 864, height = 710, items = t0 }
        EEex_Menu_LoadFile = function() end
        EEex_Menu_Find = function(n)
            if n == "STORE_BUYSELL" then return _buyMenu end
            if n == "STORE_CHOOSER" then return _chooserMenu end
            return nil
        end
        EEex_Menu_GetItemVariant = function(v) return v end
        EEex_Menu_GetItem = function(name) return { name = name } end
        EEex_Menu_CreateTemplateFromCopy = function() end
        EEex_Menu_InjectTemplateInstance = function(m, t, iid, x, y, w, h)
            _py_inject(m, t, iid, x, y, w, h)
            return { bam = {}, pad = {} }
        end
    """)
    C.InjectStoreWidgets()
    assert ("STORE_CHOOSER", "CZSTL_TierBadge", 638, 608, 204, 42) in injected
    assert ("STORE_CHOOSER", "CZSTL_StatusWell", 396, 616, 226, 68) in injected
    assert ("STORE_BUYSELL", "CZSTL_FineButton", 360, 532, 201, 43) in injected

    # 2. Custom UIs (Lefreut doneY=38, Infinity UI++ width=1030 doneY=60) skip bottom stone wells cleanly
    for label, cw, dy in [("LeUI", 864, 38), ("InfinityUI++", 1030, 60)]:
        injected.clear()
        C._state.menuInjected = False
        lua.execute(f"""
            _buyMenu.width = {cw}
            _chooserMenu.width = {cw}
            _chooserMenu.items.next.next.next.next.area.y = {dy}
        """)
        C.InjectStoreWidgets()
        assert injected == [("STORE_BUYSELL", "CZSTL_FineButton", 360, 532, 201, 43)], label


@pytest.mark.parametrize("rt_name", RUNTIMES)
def test_wide_guierr6_caught_dialog_minor_and_major_prose_and_panel_order(rt_name):
    lua, C, _, _, _, popups, pushed_menus = _make_lua(rt_name)
    C._mockPartyGold = 1500
    C._mockReputation = 14
    C._state.menuLoaded = True
    C._mockStoreInfo = lua.eval("{ storeKey = 'SHOP01', displayName = 'Merchant', cStore = { m_nBuyMarkUp = 150 }, storeFlags = 8, buyMarkup = 150, isFence = false, nativeCanSteal = true }")
    C._mockItemMeta = lua.eval("{ AX1H01 = { price = 100, weight = 6, itemType = 25, maxStack = 1 } }")
    C._mockThiefSprite = lua.eval("{ pickPockets = 80 }")

    events = []
    lua.globals()._py_event = lambda ev: events.append(str(ev))
    lua.execute("""
        store = {
            storeItems = { { item = { res = "AX1H01", stackSize = 0 }, label = "Battle Axe (5)", highlight = 1, amountSelected = 1 } },
            groupItems = {},
        }
        storeScreen = {
            IsContainer = function() return false end,
            IsCloseBagButtonClickable = function() return false end,
            IsStealEnabled = function() return true end,
            IsStealItemButtonClickable = function() return true end,
            OnStealItemButtonClick = function() end,
            SelectStoreItem = function(self, idx, hi) store.storeItems[idx + 1].highlight = hi and 1 or 0 end,
            UpdateBuySellPanel = function() _py_event("UpdateBuySellPanel") end,
            OnMainDoneButtonClick = function() _py_event("Done") end,
        }
        Infinity_PushMenu = function(m) _py_event("Push:" .. tostring(m)) end
        Infinity_PopMenu = function(m) _py_event("Pop:" .. tostring(m)) end
    """)
    C.WrapStoreUI()
    C._rngOverride = lambda: 100

    # 1. Minor slip (vig 0 -> 35): UpdateBuySellPanel BEFORE Push:CZSTL_CAUGHT, Step Back single button
    lua.globals().storeScreen.OnStealItemButtonClick(lua.globals().storeScreen)
    assert events == ["UpdateBuySellPanel", "Push:CZSTL_CAUGHT"]
    assert C.IsCaughtTwoButton() is False
    assert C.GetCaughtSingleButtonText() == "Step Back"
    body_minor = C.GetCaughtBodyText()
    assert "Suspicious Fingers" in body_minor and "Battle Axe" in body_minor and "(5)" not in body_minor
    C.OnCaughtSingleConfirm()
    assert events[-1] == "Pop:CZSTL_CAUGHT"
    assert C._state.caughtPending is None

    # 2. Major catch (vig 70 -> 100): rich party gets 2 full-word buttons without "REP" shorthand
    events.clear()
    lua.globals().store.storeItems[1].highlight = 1
    C.SaveStoreRecord("SHOP01", lua.eval("{ vig = 70, permFloor = 0, stolenGP = 0, coolStep = 0, distrust = 1, fine = 0 }"))
    lua.globals().storeScreen.OnStealItemButtonClick(lua.globals().storeScreen)
    assert events == ["UpdateBuySellPanel", "Push:CZSTL_CAUGHT"]
    assert C.IsCaughtTwoButton() is True
    assert C.GetCaughtPayButtonText() == "Pay 100 Gold"
    refuse_btn = C.GetCaughtRefuseButtonText()
    assert refuse_btn == "Refuse (-1 Reputation)" and "REP" not in refuse_btn.upper().replace("REPUTATION", "")
    body_major = C.GetCaughtBodyText()
    assert "Caught Red-Handed!" in body_major and "Pay 100 Gold" in body_major and "Battle Axe" in body_major and "(5)" not in body_major
    assert len(popups) == 0

    # 3. Broke party falls back cleanly to 1-button "Leave (-1 Reputation)"
    C._mockPartyGold = 25
    assert C.IsCaughtTwoButton() is False
    assert C.GetCaughtSingleButtonText() == "Leave (-1 Reputation)"
    C.OnCaughtSingleConfirm()
    assert C._mockReputation == 13
    assert int(C.GetStoreRecord("SHOP01", 2).fine) == 100
    assert "Done" in events

    # 4. Deferred OnTick store close fallback clears pendingCloseStore after one retry
    events.clear()
    lua.execute('Infinity_IsMenuOnStack = function(m) return m == "STORE_BUYSELL" end; e = nil')
    C._state.pendingCloseStore = True
    C.OnTick()
    assert events == ["Done"]
    assert not C._state.pendingCloseStore
    C.OnTick()
    assert events == ["Done"]


@pytest.mark.parametrize("rt_name", RUNTIMES)
def test_immersive_word_tiers_vs_exact_numbers_mode_and_combat_log(rt_name):
    lua, C, _, ini_db, messages, _, _ = _make_lua(rt_name)
    assert C.IsShowExactNumbers() is False

    # Verify all 6 word-tier boundaries
    expected_tiers = [
        (99, 6, "Almost Certain"),
        (90, 6, "Almost Certain"),
        (89, 5, "Likely"),
        (75, 5, "Likely"),
        (74, 4, "Even Odds"),
        (64, 4, "Even Odds"),
        (55, 4, "Even Odds"),
        (54, 3, "Risky"),
        (35, 3, "Risky"),
        (34, 2, "Long Shot"),
        (15, 2, "Long Shot"),
        (14, 1, "Near Impossible"),
        (1, 1, "Near Impossible"),
    ]
    for pct, exp_num, exp_label in expected_tiers:
        tier_num, tier_label, tier_color = C.GetStealOddsTier(pct)
        assert (int(tier_num), str(tier_label)) == (exp_num, exp_label)
        assert str(tier_color).startswith("^0xFF")

    C._mockReputation = 14
    C._mockStoreInfo = lua.eval("{ storeKey = 'SHOP01', displayName = 'Merchant', cStore = { m_nBuyMarkUp = 150 }, storeFlags = 8, buyMarkup = 150, isFence = false, nativeCanSteal = true }")
    C._mockItemMeta = lua.eval("{ SW1H99 = { price = 2000, weight = 1, itemType = 20, maxStack = 1 } }")
    C._mockThiefSprite = lua.eval("{ pickPockets = 115 }")
    C._state.menuLoaded = True

    lua.execute("""
        store = {
            storeItems = {
                { item = { res = "SW1H99", stackSize = 0 }, label = "Fine Blade (1)", highlight = 0, amountSelected = 1 },
            },
            groupItems = {},
        }
        storeScreen = {
            IsContainer = function() return false end,
            IsCloseBagButtonClickable = function() return false end,
            IsStealEnabled = function() return true end,
            IsStealItemButtonClickable = function() return true end,
            OnStealItemButtonClick = function()
                store.storeItems[1].highlight = 0
            end,
            SelectStoreItem = function(self, idx, hi)
                store.storeItems[idx + 1].highlight = hi and 1 or 0
            end,
            UpdateBuySellPanel = function() end,
        }
    """)
    C.WrapStoreUI()

    # Default Immersive Mode (ShowExactNumbers = 0)
    idle_hud = C.GetHudStatusText()
    assert "Unnoticed" in idle_hud and "Select 1 Item to Steal" in idle_hud
    for forbidden in ("(0/100)", "%", "Vig", "Alert", "/100"):
        assert forbidden not in idle_hud

    lua.globals().store.storeItems[1].highlight = 1
    item_hud = C.GetHudStatusText()
    assert "Steal:" in item_hud and "Even Odds" in item_hud and "Unnoticed" in item_hud
    for forbidden in ("%", "Vig", "Alert", "/100"):
        assert forbidden not in item_hud

    # Success combat log in immersive mode
    messages.clear()
    C._rngOverride = lambda: 1
    lua.globals().storeScreen.OnStealItemButtonClick(lua.globals().storeScreen)
    assert len(messages) == 1
    assert "[Steal] Quietly lifted Fine Blade" in messages[0]
    for forbidden in ("%", "rolled", "/100", "Vig", "Alert"):
        assert forbidden not in messages[0]

    # Minor failure combat log in immersive mode (keeps "+10% prices" penalty notice, no steal roll % or /100)
    messages.clear()
    lua.globals().store.storeItems[1].highlight = 1
    C.SaveStoreRecord("SHOP01", lua.eval("{ vig = 0, permFloor = 0, stolenGP = 0, coolStep = 0, distrust = 0, fine = 0 }"))
    C._rngOverride = lambda: 100
    lua.globals().storeScreen.OnStealItemButtonClick(lua.globals().storeScreen)
    assert len(messages) == 1 and "[Steal Failed] Caught by Merchant" in messages[0]
    assert "+10% prices" in messages[0]
    stripped_minor = messages[0].replace("+10% prices", "")
    for forbidden in ("%", "rolled", "/100", "Vig"):
        assert forbidden not in stripped_minor

    # Major failure combat log & Locked Down HUD in immersive mode
    messages.clear()
    lua.globals().store.storeItems[1].highlight = 1
    C.SaveStoreRecord("SHOP01", lua.eval("{ vig = 70, permFloor = 0, stolenGP = 0, coolStep = 0, distrust = 1, fine = 0 }"))
    lua.globals().storeScreen.OnStealItemButtonClick(lua.globals().storeScreen)
    assert len(messages) == 1 and "Locked Down" in messages[0]
    for forbidden in ("%", "rolled", "/100", "Vig"):
        assert forbidden not in messages[0]
    locked_hud = C.GetHudStatusText()
    assert "Locked Down" in locked_hud and "Stealing Unavailable" in locked_hud
    assert "(100/100)" not in locked_hud

    # Switch to Exact Numbers Mode (ShowExactNumbers = 1)
    C.SetShowExactNumbers(1)
    assert C.IsShowExactNumbers() is True
    assert ini_db[("Merchant Vigilance", "ShowExactNumbers")] == 1

    assert "Locked Down (100/100)" in C.GetHudStatusText()

    C.SaveStoreRecord("SHOP01", lua.eval("{ vig = 0, permFloor = 0, stolenGP = 0, coolStep = 0, distrust = 0, fine = 0 }"))
    lua.globals().store.storeItems[1].highlight = 1
    exact_hud = C.GetHudStatusText()
    assert re.search(r"Steal: \^0x[0-9A-F]{8}66%\^- \(\+\d+ Alert\)", exact_hud)
    assert "(0/100)" in exact_hud
    assert "Vig" not in exact_hud

    # Success combat log in exact mode
    messages.clear()
    C._rngOverride = lambda: 1
    lua.globals().storeScreen.OnStealItemButtonClick(lua.globals().storeScreen)
    assert len(messages) == 1
    assert "rolled 1 <= 66%" in messages[0]
    assert "Alert" in messages[0] and "/100" in messages[0] and "Vig" not in messages[0]

    # Minor failure combat log in exact mode
    messages.clear()
    lua.globals().store.storeItems[1].highlight = 1
    C.SaveStoreRecord("SHOP01", lua.eval("{ vig = 0, permFloor = 0, stolenGP = 0, coolStep = 0, distrust = 0, fine = 0 }"))
    C._rngOverride = lambda: 100
    lua.globals().storeScreen.OnStealItemButtonClick(lua.globals().storeScreen)
    assert len(messages) == 1
    assert "rolled 100 > 66%" in messages[0]
    assert "/100" in messages[0] and "Vig" not in messages[0]

    # Major failure combat log in exact mode
    messages.clear()
    lua.globals().store.storeItems[1].highlight = 1
    C.SaveStoreRecord("SHOP01", lua.eval("{ vig = 70, permFloor = 0, stolenGP = 0, coolStep = 0, distrust = 1, fine = 0 }"))
    lua.globals().storeScreen.OnStealItemButtonClick(lua.globals().storeScreen)
    assert len(messages) == 1
    assert "rolled 100 >" in messages[0]
    assert "(100/100)" in messages[0] and "Vig" not in messages[0]


@pytest.mark.parametrize("rt_name", RUNTIMES)
def test_hide_steal_hud_when_selected_character_cannot_pick_pockets(rt_name):
    lua, C, *_ = _make_lua(rt_name)
    C._mockReputation = 14
    C._mockItemMeta = lua.eval("{ SW1H05 = { price = 500, weight = 3, itemType = 20, maxStack = 1 } }")
    C._mockStoreInfo = lua.eval("{ storeKey = 'SHOP01', displayName = 'Merchant', cStore = { m_nBuyMarkUp = 150 }, storeFlags = 8, buyMarkup = 150, isFence = false, nativeCanSteal = true }")

    lua.execute("""
        _nativeStealEnabled = false
        store = {
            storeItems = {
                { item = { res = "SW1H05", stackSize = 0 }, label = "Long Sword +1", highlight = 1, amountSelected = 1 },
            },
            groupItems = {},
        }
        storeScreen = {
            IsContainer = function() return false end,
            IsCloseBagButtonClickable = function() return false end,
            IsStealEnabled = function() return _nativeStealEnabled end,
            IsStealItemButtonClickable = function() return true end,
            OnStealItemButtonClick = function() end,
            UpdateBuySellPanel = function() end,
        }
    """)
    C.WrapStoreUI()

    # 1. Fighter/Paladin: pickPockets = 0, IsStealEnabled = false -> HUD hidden even with item highlighted
    C._mockThiefSprite = lua.eval("{ pickPockets = 0 }")
    lua.globals()._nativeStealEnabled = False
    assert C.CanSelectedCharacterSteal() is False
    assert C.IsHudVisible() is False
    assert C.GetHudTierText() == ""
    assert C.GetHudStatusText() == ""

    # 1b. pickPockets = 0 even if native IsStealEnabled returns true -> still hidden
    lua.globals()._nativeStealEnabled = True
    assert C.CanSelectedCharacterSteal() is False
    assert C.IsHudVisible() is False
    assert C.GetHudTierText() == ""
    assert C.GetHudStatusText() == ""

    # 2. Armored Thief: pickPockets = 85, but native IsStealEnabled returns false / 0 -> hidden
    C._mockThiefSprite = lua.eval("{ pickPockets = 85 }")
    lua.globals()._nativeStealEnabled = False
    assert C.CanSelectedCharacterSteal() is False
    assert C.IsHudVisible() is False
    assert C.GetHudTierText() == ""
    assert C.GetHudStatusText() == ""
    lua.globals()._nativeStealEnabled = 0
    assert C.CanSelectedCharacterSteal() is False
    assert C.IsHudVisible() is False

    # 3. Active Thief: pickPockets = 85 and native IsStealEnabled returns true -> Tier + Steal odds visible
    lua.globals()._nativeStealEnabled = True
    assert C.CanSelectedCharacterSteal() is True
    assert C.IsHudVisible() is True
    assert "Tier II (Merchant)" in C.GetHudTierText()
    assert "Steal:" in C.GetHudStatusText()

    # 4. Non-thief exceptions remain visible
    C._mockThiefSprite = lua.eval("{ pickPockets = 0 }")
    lua.globals()._nativeStealEnabled = False

    # 4a. Underworld Fence
    C._mockIsIWDEE = False
    C._mockStoreInfo = lua.eval("{ storeKey = 'JAYES', displayName = 'Jayes', storeFlags = 0x100F, isFence = true, nativeCanSteal = true }")
    assert C.IsHudVisible() is True
    assert "UNDERWORLD FENCE" in C.GetHudTierText()
    assert "-20% on Stolen Goods" in C.GetHudStatusText()

    # 4b. Banned store with unpaid fine
    C._mockStoreInfo = lua.eval("{ storeKey = 'SHOP02', displayName = 'Smith', storeFlags = 8, isFence = false, nativeCanSteal = true }")
    C.SaveStoreRecord("SHOP02", lua.eval("{ vig = 100, permFloor = 100, stolenGP = 12000, coolStep = 0, distrust = 1, fine = 250 }"))
    assert C.IsHudVisible() is True
    assert "BANNED" in C.GetHudTierText()
    assert "Pay 250 Gold Fine" in C.GetHudStatusText()
    assert C.IsFineButtonVisible() is True

    # 4c. Distrustful store (active +10% markup, no unpaid fine) -> no Tier badge, shows markup notice
    C.SaveStoreRecord("SHOP01", lua.eval("{ vig = 35, permFloor = 0, stolenGP = 0, coolStep = 0, distrust = 1, fine = 0 }"))
    C._mockStoreInfo = lua.eval("{ storeKey = 'SHOP01', displayName = 'Merchant', storeFlags = 8, isFence = false, nativeCanSteal = true }")
    assert C.IsHudVisible() is True
    assert C.GetHudTierText() == ""
    assert "Merchant Wary" in C.GetHudStatusText()
    assert "+10% Buy Prices" in C.GetHudStatusText()
    assert "/100" not in C.GetHudStatusText()

    C.SetShowExactNumbers(1)
    assert "(35/100)" in C.GetHudStatusText()
    assert "+10% Buy Prices" in C.GetHudStatusText()
    assert C.GetHudTierText() == ""


def test_store_vigilance_syncs_bidirectionally_with_cbrchm():
    lua, C, *_ = _make_lua("luajit21")
    recorded = []
    rule_state = {"StoreVigilance": 1}
    g = lua.globals()
    g["_py_rec"] = lambda k, v: (recorded.append((k, v)), rule_state.__setitem__(k, v))
    g["_py_get"] = lambda k: rule_state.get(k, 0) == 1
    lua.execute("""
        CBRCHM = {
            IsRuleActive = function(k) return _py_get(k) end,
            SetOption = function(k, v) _py_rec(k, v) end,
        }
    """)
    assert C.IsEnabled() is True
    C.SetEnabled(0, True)
    assert recorded == []
    C.SetEnabled(0)
    assert recorded == [("StoreVigilance", 0)]
    assert C.IsEnabled() is False
    rule_state["StoreVigilance"] = 1
    assert C.IsEnabled() is True


