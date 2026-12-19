"""Local-only verification of Component 710 against installed 2.7.3.0 and 2.6.6.0 executables."""
from __future__ import annotations

import os
from pathlib import Path

import pefile
import pytest

from tests.scroll_learn_runtime import SOURCE as CZSL_SOURCE
from tests.spell_learn_xp_runtime import BUILDS, SOURCE, Runtime


RUNTIMES = ("lua52", "luajit21")


def _real_pe_image(exe_path: Path) -> tuple[int, bytearray]:
    pe = pefile.PE(str(exe_path), fast_load=True)
    ib = pe.OPTIONAL_HEADER.ImageBase
    header_size = pe.OPTIONAL_HEADER.SizeOfHeaders
    max_end = header_size
    exec_secs = []
    for sec in pe.sections:
        if sec.Characteristics & 0x20000000:
            end = sec.VirtualAddress + sec.Misc_VirtualSize
            max_end = max(max_end, end)
            exec_secs.append(sec)
    raw_file = exe_path.read_bytes()
    buf = bytearray(max_end)
    buf[:header_size] = raw_file[:header_size]
    for sec in exec_secs:
        data = sec.get_data()
        n = min(len(data), sec.Misc_VirtualSize)
        buf[sec.VirtualAddress:sec.VirtualAddress + n] = data[:n]
    return ib, buf


def _local_real_exes() -> list[tuple[str, Path]]:
    pf86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    candidates = [
        ("bgee", pf86 / "Steam/steamapps/common/Baldur's Gate Enhanced Edition/Baldur.exe"),
        ("bg2ee", pf86 / "Steam/steamapps/common/Baldur's Gate II Enhanced Edition/Baldur.exe"),
        ("iwdee", pf86 / "Steam/steamapps/common/Icewind Dale Enhanced Edition/icewind.exe"),
        ("bg2ee_266", Path(r"C:\Games\Baldur's Gate II Enhanced Edition modded\Baldur.exe")),
    ]
    return [(g, p) for g, p in candidates if p.is_file()]


@pytest.mark.parametrize("runtime", RUNTIMES)
@pytest.mark.parametrize("game,exe_path", _local_real_exes() or [("none", Path())])
def test_real_executables_match_and_hook(game, exe_path, runtime):
    if game == "none":
        pytest.skip("local executables not present")
    base, buf = _real_pe_image(exe_path)
    _, _, learn_rva, rem_rva = BUILDS[game]
    Runtime(buf, runtime=runtime, base=base, learn=learn_rva, rem=rem_rva).run().assert_active()


@pytest.mark.parametrize("order", (("470", "710"), ("710", "470")))
@pytest.mark.parametrize(
    "game,exe_path",
    [(g, p) for g, p in _local_real_exes() if g != "bg2ee_266"] or [("none", Path())],
)
def test_real_2730_coexistence_with_470(game, exe_path, order):
    if game == "none":
        pytest.skip("local Steam 2.7.3.0 executables not present")
    base, buf = _real_pe_image(exe_path)
    _, _, learn_rva, rem_rva = BUILDS[game]
    r = Runtime(buf, runtime="luajit21", base=base, learn=learn_rva, rem=rem_rva)
    for mod in order:
        r.lua.execute(b"Meter.jit = 0; Meter.disable = 0; Meter.enable = 0; Meter.near = 0")
        if mod == "470":
            r.lua.execute(CZSL_SOURCE.read_bytes(), name=b"@M_CZSL.lua")
        else:
            r.lua.execute(SOURCE.read_bytes(), name=b"@M_CZSXP.lua")
        r.lua.execute(b"Meter.listener()")
    assert r.lua.globals()[b"CZScrollLearnFix"][b"installed"] is True
    assert r.lua.globals()[b"CZSpellLearnXP"][b"installed"] is True
