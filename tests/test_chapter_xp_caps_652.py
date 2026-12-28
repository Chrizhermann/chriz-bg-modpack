"""Component 652: real WeiDU install (with 650), idempotent reinstall, and byte-exact uninstall for BAINVI.BCS."""

from __future__ import annotations

import pytest

from tests.test_campaign_xp_package import (
    WEIDU,
    chapter_game,
    game_files,
    run_component,
)
from tests.test_recruitment_xp import decompile_script


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU or WEIDU_BIN")
def test_gates_existing_bainvi_reinstalls_idempotently_and_uninstalls_exact(tmp_path):
    existing_bainvi = (
        'IF\n'
        '  GlobalGT("Chapter","GLOBAL",4)\n'
        '  XPGT(Player1,10000)\n'
        '  Global("BA_START_SCENE","MYAREA",0)\n'
        'THEN\n'
        '  RESPONSE #100\n'
        '    SetGlobal("BA_START_SCENE","MYAREA",1)\n'
        '    ClearAllActions()\n'
        '    StartCutSceneMode()\n'
        '    StartCutScene("CUTBA01")\n'
        'END\n'
    )
    game = chapter_game(tmp_path, existing_bainvi)
    before = game_files(game)

    for comp in (650, 652):
        res, out = run_component(game, comp)
        assert res.returncode == 0 and "SUCCESSFULLY INSTALLED" in out, out

    after_first = game_files(game)
    bainvi = decompile_script(game, "BAINVI")
    assert "OR(2)" in bainvi
    assert 'Global("CBR_CHM_CAPS_PAUSED","GLOBAL",1)' in bainvi
    assert 'GlobalGT("Chapter","GLOBAL",4)' in bainvi
    assert bainvi.count('GlobalGT("Chapter","GLOBAL",4)') == 1
    assert "XPGT(Player1,10000)" in bainvi

    # Reinstall 652 on already-gated BAINVI.BCS must be byte-exact idempotent.
    res2, out2 = run_component(game, 652)
    assert res2.returncode == 0 and "SUCCESSFULLY INSTALLED" in out2, out2
    assert (game.override / "bainvi.bcs").read_bytes() == after_first["OVERRIDE/BAINVI.BCS"]

    # Uninstall 652 then 650 restores original bytes cleanly.
    for comp in (652, 650):
        un, uout = run_component(game, comp, uninstall=True)
        assert un.returncode == 0 and "SUCCESSFULLY REMOVED" in uout, uout
    assert game_files(game) == before


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU or WEIDU_BIN")
def test_unrelated_cutscene_untouched_and_stale_caps_paused_stripped(tmp_path):
    existing_bainvi = (
        'IF\n'
        '  GlobalGT("Chapter","GLOBAL",9)\n'
        '  Global("OM_ONCE","GLOBAL",0)\n'
        'THEN\n'
        '  RESPONSE #100\n'
        '    SetGlobal("OM_ONCE","GLOBAL",1)\n'
        '    StartCutScene("OMQUEST")\n'
        'END\n'
        'IF\n'
        '  Global("CBR_CHM_CAPS_PAUSED","GLOBAL",0)\n'
        '  GlobalGT("Chapter","GLOBAL",6)\n'
        '  Global("BA_START_SCENE","MYAREA",0)\n'
        'THEN\n'
        '  RESPONSE #100\n'
        '    SetGlobal("BA_START_SCENE","MYAREA",1)\n'
        '    StartCutScene("CUTBA01")\n'
        'END\n'
    )
    game = chapter_game(tmp_path, existing_bainvi)
    for comp in (650, 652):
        res, out = run_component(game, comp)
        assert res.returncode == 0 and "SUCCESSFULLY INSTALLED" in out, out
    bainvi = decompile_script(game, "BAINVI")
    # Unrelated OMQUEST block keeps Chapter > 9 untouched (no CAPS_PAUSED inserted there).
    om_block, ba_block = bainvi.split('IF\n', 2)[1:]
    assert 'GlobalGT("Chapter","GLOBAL",9)' in om_block
    assert 'CBR_CHM_CAPS_PAUSED' not in om_block
    # Baeloth block strips stale CAPS_PAUSED=0 and Chapter > 6, leaving canonical OR(2).
    assert 'Global("CBR_CHM_CAPS_PAUSED","GLOBAL",0)' not in ba_block
    assert 'GlobalGT("Chapter","GLOBAL",6)' not in ba_block
    assert 'Global("CBR_CHM_CAPS_PAUSED","GLOBAL",1)' in ba_block
    assert 'GlobalGT("Chapter","GLOBAL",4)' in ba_block


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU or WEIDU_BIN")
def test_reading_ba_start_scene_ignored_and_or2_chapter_replaced_canonically(tmp_path):
    existing_bainvi = (
        'IF\n'
        '  GlobalGT("Chapter","GLOBAL",9)\n'
        '  Global("BA_START_SCENE","MYAREA",1)\n'
        'THEN\n'
        '  RESPONSE #100\n'
        '    SetGlobal("OM_ONCE","GLOBAL",1)\n'
        '    StartCutScene("OMQUEST")\n'
        'END\n'
        'IF\n'
        '  OR(2)\n'
        '    GlobalGT("Chapter","GLOBAL",9)\n'
        '    Global("BYPASS","GLOBAL",1)\n'
        '  Global("BA_START_SCENE","MYAREA",0)\n'
        'THEN\n'
        '  RESPONSE #100\n'
        '    SetGlobal("BA_START_SCENE","MYAREA",1)\n'
        '    StartCutScene("CUTBA01")\n'
        'END\n'
    )
    game = chapter_game(tmp_path, existing_bainvi)
    for comp in (650, 652):
        res, out = run_component(game, comp)
        assert res.returncode == 0 and "SUCCESSFULLY INSTALLED" in out, out
    bainvi = decompile_script(game, "BAINVI")
    om_block, ba_block = bainvi.split('IF\n', 2)[1:]
    assert 'GlobalGT("Chapter","GLOBAL",9)' in om_block
    assert 'CBR_CHM_CAPS_PAUSED' not in om_block
    assert 'OR(2)' in ba_block
    assert 'OR(3)' not in ba_block
    assert 'Global("BYPASS","GLOBAL",1)' not in ba_block
    assert 'Global("CBR_CHM_CAPS_PAUSED","GLOBAL",1)' in ba_block
    assert 'GlobalGT("Chapter","GLOBAL",4)' in ba_block
    assert 'Global("BA_START_SCENE","MYAREA",0)' in ba_block
    # Reinstall stays byte-exact idempotent on canonical OR(2).
    first = (game.override / "bainvi.bcs").read_bytes()
    res2, out2 = run_component(game, 652)
    assert res2.returncode == 0 and "SUCCESSFULLY INSTALLED" in out2, out2
    assert (game.override / "bainvi.bcs").read_bytes() == first


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU or WEIDU_BIN")
def test_omquest_only_bainvi_untouched_and_appends_chapter_gate(tmp_path):
    existing_bainvi = (
        'IF\n'
        '  GlobalGT("Chapter","GLOBAL",9)\n'
        '  Global("OM_ONCE","GLOBAL",0)\n'
        'THEN\n'
        '  RESPONSE #100\n'
        '    SetGlobal("OM_ONCE","GLOBAL",1)\n'
        '    StartCutScene("OMQUEST")\n'
        'END\n'
    )
    game = chapter_game(tmp_path, existing_bainvi)
    for comp in (650, 652):
        res, out = run_component(game, comp)
        assert res.returncode == 0 and "SUCCESSFULLY INSTALLED" in out, out
    bainvi = decompile_script(game, "BAINVI")
    blocks = bainvi.split('IF\n')[1:]
    assert len(blocks) == 2
    assert any('StartCutScene("OMQUEST")' in b and 'GlobalGT("Chapter","GLOBAL",9)' in b and 'CBR_CHM_CAPS_PAUSED' not in b for b in blocks)
    assert any('StartCutScene("CUTBA01")' in b and 'Global("CBR_CHM_CAPS_PAUSED","GLOBAL",1)' in b and 'GlobalGT("Chapter","GLOBAL",4)' in b for b in blocks)


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU or WEIDU_BIN")
def test_standalone_chapter_eq_replaced_canonically(tmp_path):
    existing_bainvi = (
        'IF\n'
        '  Global("Chapter","GLOBAL",3)\n'
        '  Global("BA_START_SCENE","MYAREA",0)\n'
        'THEN\n'
        '  RESPONSE #100\n'
        '    SetGlobal("BA_START_SCENE","MYAREA",1)\n'
        '    StartCutScene("CUTBA01")\n'
        'END\n'
    )
    game = chapter_game(tmp_path, existing_bainvi)
    for comp in (650, 652):
        res, out = run_component(game, comp)
        assert res.returncode == 0 and "SUCCESSFULLY INSTALLED" in out, out
    bainvi = decompile_script(game, "BAINVI")
    assert 'Global("Chapter","GLOBAL",3)' not in bainvi
    assert 'OR(2)' in bainvi
    assert 'Global("CBR_CHM_CAPS_PAUSED","GLOBAL",1)' in bainvi
    assert 'GlobalGT("Chapter","GLOBAL",4)' in bainvi
    first = (game.override / "bainvi.bcs").read_bytes()
    res2, out2 = run_component(game, 652)
    assert res2.returncode == 0 and "SUCCESSFULLY INSTALLED" in out2, out2
    assert (game.override / "bainvi.bcs").read_bytes() == first


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU or WEIDU_BIN")
def test_stale_caps_paused_value_2_stripped_canonically(tmp_path):
    existing_bainvi = (
        'IF\n'
        '  Global("CBR_CHM_CAPS_PAUSED","GLOBAL",2)\n'
        '  GlobalGT("Chapter","GLOBAL",4)\n'
        '  Global("BA_START_SCENE","MYAREA",0)\n'
        'THEN\n'
        '  RESPONSE #100\n'
        '    SetGlobal("BA_START_SCENE","MYAREA",1)\n'
        '    StartCutScene("CUTBA01")\n'
        'END\n'
    )
    game = chapter_game(tmp_path, existing_bainvi)
    for comp in (650, 652):
        res, out = run_component(game, comp)
        assert res.returncode == 0 and "SUCCESSFULLY INSTALLED" in out, out
    bainvi = decompile_script(game, "BAINVI")
    assert 'Global("CBR_CHM_CAPS_PAUSED","GLOBAL",2)' not in bainvi
    assert 'OR(2)' in bainvi
    assert 'Global("CBR_CHM_CAPS_PAUSED","GLOBAL",1)' in bainvi
    assert 'GlobalGT("Chapter","GLOBAL",4)' in bainvi
    first = (game.override / "bainvi.bcs").read_bytes()
    res2, out2 = run_component(game, 652)
    assert res2.returncode == 0 and "SUCCESSFULLY INSTALLED" in out2, out2
    assert (game.override / "bainvi.bcs").read_bytes() == first


@pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU or WEIDU_BIN")
def test_corrupt_sc_bainvi_is_isolated_without_aborting_652(tmp_path):
    # Has valid "SC" prefix and length >= 6, but body is malformed compiled BCS.
    corrupt = b"SC\nCORRUPTED_INTERNAL_BCS_BODY\n"
    game = chapter_game(tmp_path, corrupt)
    res, out = run_component(game, 650)
    assert res.returncode == 0 and "SUCCESSFULLY INSTALLED" in out, out
    res2, out2 = run_component(game, 652)
    assert res2.returncode == 0 and "SUCCESSFULLY INSTALLED" in out2, out2
    assert "too damaged to write" in out2
    assert (game.override / "bainvi.bcs").read_bytes() == corrupt


def test_standalone_bank_runtime_syncs_caps_paused_global():
    from pathlib import Path
    from lupa import LuaRuntime

    bank_path = (
        Path(__file__).resolve().parents[1]
        / "chriz-bg-modpack/campaign-xp/runtime/xp-banking-native/bank_runtime.lua"
    )
    lua = LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    globals_map = {}
    listeners = {}
    ini_map = {"ChapterXpCaps": 0}
    g["_py_setG"] = lambda k, v: globals_map.__setitem__(str(k), int(v))
    g["_py_getIni"] = lambda s, k, d: ini_map.get(str(k), d)
    g["_py_setIni"] = lambda s, k, v: ini_map.__setitem__(str(k), int(v))
    g["_py_addInit"] = lambda fn: listeners.__setitem__("init", fn)
    g["_py_addLoaded"] = lambda fn: listeners.__setitem__("loaded", fn)
    lua.execute("""
    CBRCHM = nil
    EEex_GameState_SetGlobalInt = function(k, v) _py_setG(k, v) end
    Infinity_GetINIValue = function(s, k, d) return _py_getIni(s, k, d) end
    Infinity_SetINIValue = function(s, k, v) _py_setIni(s, k, v) end
    EEex_Sprite_Private_MarshalHandlers = {}
    EEex_Sprite_AddMarshalHandlers = function() end
    EEex_Sprite_AddLoadedListener = function(fn) _py_addLoaded(fn) end
    EEex_GameState_AddInitializedListener = function(fn) _py_addInit(fn) end
    CBMBank_Identity = { installed = true }
    """)
    rt = lua.execute(bank_path.read_text(encoding="utf-8"))
    rt["account"] = lua.table()
    rt.Register()
    listeners["init"]()
    assert globals_map["CBR_CHM_CAPS_PAUSED"] == 1
    rt.OnCapToggleChanged(True)
    assert globals_map["CBR_CHM_CAPS_PAUSED"] == 0
    assert ini_map["ChapterXpCaps"] == 1
    # Sprite loaded listener must keep the explicit standalone toggle even if INI stays stale.
    ini_map["ChapterXpCaps"] = 0
    listeners["loaded"](None)
    assert globals_map["CBR_CHM_CAPS_PAUSED"] == 0
    assert g["CBMBank_ChallengeCapActive"] is True
    rt.OnCapToggleChanged(False)
    assert globals_map["CBR_CHM_CAPS_PAUSED"] == 1
    assert ini_map["ChapterXpCaps"] == 0
    ini_map["ChapterXpCaps"] = 1
    listeners["loaded"](None)
    assert globals_map["CBR_CHM_CAPS_PAUSED"] == 1
    assert g["CBMBank_ChallengeCapActive"] is False
