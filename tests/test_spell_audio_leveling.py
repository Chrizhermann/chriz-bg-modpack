"""Tests for component 703 (cbm_spell_audio_leveling): WAV/PRO, Lua coalescing, and WeiDU."""
from __future__ import annotations

import subprocess
from pathlib import Path

from lupa.lua51 import LuaRuntime
import pytest

from tests.test_store_vigilance import _make_iwdee_game
from tests.test_utility_xp_installer import (
    MOD_NAME,
    ROOT,
    SETUP_NAME,
    WEIDU,
    SyntheticGame,
    _file_tree,
    _is_weidu_artifact,
)

COMPONENT = 703
AUDIO_DIR = ROOT / MOD_NAME / "spell-audio"
WAV_DIR = AUDIO_DIR / "wav"
LUA_PATH = AUDIO_DIR / "m_cbmsnd.lua"
DB_PATH = AUDIO_DIR / "cbmsnd.db"

SILENT_WAVS = ("are_m01", "eff_m31b", "are_m03", "eff_m19", "are_p01")
DEPLOY_WAVS = ("eff_m31a", "cbmgrfir", "cbmgrhit", "cbmwebht")
LEVELED_WAVS = (
    "misc_04a", "misc_06b", "eff_e07", "eff_m03", "eff_p92", "eff_p88",
    "tra_09", "eff_m37", "eff_m07", "eff_m35", "eff_p19", "eff_m11a",
    "tra_04c", "cas_p04", "eff_m01", "eff_e06", "eff_e05", "eff_p02",
)
ALL_WAVS = SILENT_WAVS + DEPLOY_WAVS + LEVELED_WAVS


def _make_pro(fire_res: str = "OLD_FIRE", hit_res: str = "OLD_HIT") -> bytes:
    buf = bytearray(0x300)
    buf[0:8] = b"PRO V1.0"
    buf[0x10:0x18] = fire_res.encode("ascii").ljust(8, b"\x00")[:8]
    buf[0x18:0x20] = hit_res.encode("ascii").ljust(8, b"\x00")[:8]
    return bytes(buf)


def _run_lua_should_play_checks(lua_bytes: bytes) -> None:
    rt = LuaRuntime(unpack_returned_tuples=True)
    rt.execute(lua_bytes.decode("utf-8"))
    should_play = rt.eval("CBMSND.should_play")
    reset = rt.eval("CBMSND.reset")

    # Same resref within 1 tick coalesces; allowed after >= 2 ticks.
    reset()
    assert should_play("EFF_M07", 100, 1, 0) == 1
    assert should_play("eff_m07", 100, 1, 0) == 0
    assert should_play("EFF_M07", 101, 1, 0) == 0
    assert should_play("EFF_M07", 102, 1, 0) == 1

    # Different non-expiry cues in the same tick play independently.
    reset()
    assert should_play("CAS_M01", 200, 1, 0) == 1
    assert should_play("HIT_02A", 200, 1, 0) == 1

    # Rest/travel simultaneous buff-expiry burst (post-expiry dt=1, dur > 0).
    reset()
    assert should_play("EFF_E01", 103587, 1, 31676) == 1
    for res in ("EFF_E02", "EFF_E03", "EFF_E04", "EFF_M29", "EFF_M10", "EFF_P92"):
        assert should_play(res, 103587, 1, 31676) == 0
    assert should_play("EFF_E05", 103589, 1, 31676) == 0
    assert should_play("EFF_E05", 103590, 1, 31676) == 1

    # Save reload / world-time backward jump resets coalescing window cleanly.
    assert should_play("EFF_E02", 500, 1, 200) == 1


def test_shipped_wavs_and_db_format() -> None:
    assert WAV_DIR.is_dir()
    actual = sorted(p.stem.lower() for p in WAV_DIR.glob("*.wav"))
    assert actual == sorted(ALL_WAVS)
    for stem in ALL_WAVS:
        data = (WAV_DIR / f"{stem}.wav").read_bytes()
        assert data[:4] == b"OggS", f"{stem}.wav must be OggS Vorbis container"
    db_text = DB_PATH.read_text(encoding="utf-8")
    assert "[CBMSND-PlaySoundEffect-Call]" in db_text
    assert "Pattern=40534883EC204C8BC2488BD9488D5130E8" in db_text


def test_lua_coalescing_behavior() -> None:
    _run_lua_should_play_checks(LUA_PATH.read_bytes())


@pytest.mark.parametrize("game_type", ("bgee", "bg2ee", "eet", "iwdee"))
@pytest.mark.parametrize("eeex", (True, False))
def test_weidu_install_and_uninstall_across_games(tmp_path: Path, game_type: str, eeex: bool) -> None:
    if not WEIDU:
        pytest.skip("weidu.exe not found")
    game_dir = tmp_path / f"game-{game_type}-{'eeex' if eeex else 'plain'}"
    if game_type == "iwdee":
        game_root = _make_iwdee_game(game_dir, eeex=eeex)
    else:
        game_root = SyntheticGame(game_dir, game=game_type, eeex=eeex).root

    override = game_root / "override"
    (override / "grease.pro").write_bytes(_make_pro("EFF_M31A", "EFF_M31B"))
    (override / "web.pro").write_bytes(_make_pro("TRA_47", "EFF_M19"))
    if eeex:
        (game_root / "EEex_scripts" / "extra_pattern_dbs").mkdir(parents=True, exist_ok=True)

    before = {k: v for k, v in _file_tree(game_root).items() if not _is_weidu_artifact(k)}

    res = subprocess.run(
        [
            str(WEIDU), SETUP_NAME,
            "--game", str(game_root),
            "--force-install-list", str(COMPONENT),
            "--language", "0", "--use-lang", "en_us",
            "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
        ],
        cwd=game_root, capture_output=True, text=True, timeout=60, check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "SUCCESSFULLY INSTALLED" in res.stdout + res.stderr

    after_map = {k: v for k, v in _file_tree(game_root).items() if not _is_weidu_artifact(k)}

    for stem in ALL_WAVS:
        assert after_map[f"OVERRIDE/{stem.upper()}.WAV"] == (WAV_DIR / f"{stem}.wav").read_bytes()

    grease = after_map["OVERRIDE/GREASE.PRO"]
    assert grease[0x10:0x18] == b"CBMGRFIR"
    assert grease[0x18:0x20] == b"CBMGRHIT"
    web = after_map["OVERRIDE/WEB.PRO"]
    assert web[0x10:0x18].rstrip(b"\x00") == b"TRA_47"
    assert web[0x18:0x20] == b"CBMWEBHT"

    if eeex:
        assert after_map["OVERRIDE/M_CBMSND.LUA"] == LUA_PATH.read_bytes()
        assert after_map["EEEX_SCRIPTS/EXTRA_PATTERN_DBS/CBMSND.DB"] == DB_PATH.read_bytes()
    else:
        assert "OVERRIDE/M_CBMSND.LUA" not in after_map

    uninst = subprocess.run(
        [
            str(WEIDU), SETUP_NAME,
            "--game", str(game_root),
            "--force-uninstall-list", str(COMPONENT),
            "--language", "0", "--use-lang", "en_us",
            "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
        ],
        cwd=game_root, capture_output=True, text=True, timeout=60, check=False,
    )
    assert uninst.returncode == 0, uninst.stdout + uninst.stderr
    after = {k: v for k, v in _file_tree(game_root).items() if not _is_weidu_artifact(k)}
    assert after == before
