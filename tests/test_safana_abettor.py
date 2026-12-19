"""Real WeiDU tests for component 226 (Safana: Bard - Abettor of Mask)."""

from __future__ import annotations

import struct
import subprocess

import pytest

from tests.test_utility_xp_installer import (
    SETUP_NAME, WEIDU, SyntheticGame, _file_tree, _is_weidu_artifact,
)


pytestmark = pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU")
COMPONENT = 226
BARD_CLASS_ID = 5
C0ABETT_KIT_ID = 0x404A
C0ABETT_CRE_DWORD = C0ABETT_KIT_ID << 16  # Little-endian word swap in CRE +0x244.

MXSPLBRD = """2DA V1.0
0
        1   2   3   4   5   6   7   8
2       1   0   0   0   0   0   0   0
3       2   0   0   0   0   0   0   0
4       2   1   0   0   0   0   0   0
5       3   1   0   0   0   0   0   0
6       3   2   0   0   0   0   0   0
7       3   2   1   0   0   0   0   0
"""

CBRIWD7 = """2DA V1.0
0
        1   2   3   4   5   6   7
2       2   0   0   0   0   0   0
4       3   1   0   0   0   0   0
6       3   2   1   0   0   0   0
7       4   2   2   0   0   0   0
"""

SPELL_DEFS = [
    # (symbol, spell_id, resref, actual_spl_level, hidden)
    ("WIZARD_FRIENDS", 2107, "SPWI107", 1, False),
    ("WIZARD_CHARM_PERSON", 2104, "SPWI104", 1, False),
    ("WIZARD_ARMOR", 2102, "SPWI102", 1, False),
    ("WIZARD_MAGIC_MISSILE", 2112, "SPWI112", 1, False),
    ("WIZARD_MIRROR_IMAGE", 2212, "SPWI212", 2, False),
    ("WIZARD_INVISIBILITY", 2206, "SPWI206", 2, False),
    ("WIZARD_MELF_ACID_ARROW", 2211, "SPWI211", 2, False),
    ("WIZARD_GLITTERDUST", 2224, "SPWI224", 2, True),  # Hidden -> skipped.
    # Shifted level (e.g. Spell Revisions moving Haste to level 4).
    ("WIZARD_HASTE", 2305, "SPWI305", 4, False),
    ("WIZARD_INVISIBILITY_10_FOOT", 2307, "SPWI307", 3, False),
    ("WIZARD_IMPROVED_INVISIBILITY", 2405, "SPWI405", 4, False),
    ("WIZARD_CONFUSION", 2401, "SPWI401", 4, False),
    ("WIZARD_BREACH", 2513, "SPWI513", 5, False),
    ("WIZARD_SPELL_SHIELD", 2519, "SPWI519", 5, False),
]


def make_spl(spell_level: int, spell_type: int = 1) -> bytes:
    buf = bytearray(0x72)
    buf[:8] = b"SPL V1  "
    struct.pack_into("<H", buf, 0x1C, spell_type)
    struct.pack_into("<I", buf, 0x34, spell_level)
    struct.pack_into("<I", buf, 0x64, 0x72)
    struct.pack_into("<I", buf, 0x6A, 0x72)
    return bytes(buf)


def make_cre(
    *,
    level: int = 2,
    class_id: int = 4,
    kit: int = 0x40000000,
    dv: str = "SAFANA",
    include_snare: bool = True,
    include_bogus_wiz: bool = False,
) -> bytes:
    hdr = bytearray(0x2D4)
    hdr[:8] = b"CRE V1.0"
    hdr[0x33] = 1  # EFF V2
    hdr[0x45] = 35  # Hide in Shadows
    hdr[0x64] = 20  # Detect Illusions
    hdr[0x65] = 25  # Set Traps
    hdr[0x66] = 3   # Lore
    hdr[0x67] = 40  # Open Locks
    hdr[0x68] = 30  # Move Silently
    hdr[0x69] = 35  # Find Traps
    hdr[0x6A] = 45  # Pick Pockets
    hdr[0x234:0x237] = bytes((level, 3, 2))
    struct.pack_into("<I", hdr, 0x244, kit)
    hdr[0x273] = class_id
    hdr[0x280:0x2A0] = dv.encode("ascii").ljust(32, b"\0")

    known_rows = [(b"SPIN119", 0, 2)]
    mem_groups = []
    mem_spells = bytearray()
    if include_snare:
        known_rows.append((b"SPCL412", 0, 2))
        innate_spells = [b"SPIN119", b"SPCL412"]
    else:
        innate_spells = [b"SPIN119"]
    mem_groups.append((0, 1, 1, 2, innate_spells))
    if include_bogus_wiz:
        known_rows.append((b"BOGUSWIZ", 0, 1))
        mem_groups.append((0, 3, 3, 1, [b"BOGUSWIZ"]))

    known = b"".join(struct.pack("<8sHH", *r) for r in known_rows)
    mem_info = bytearray()
    for lvl_idx, base, mx, kind, res_list in mem_groups:
        mem_info.extend(struct.pack("<HHHHII", lvl_idx, base, mx, kind, len(mem_spells) // 12, len(res_list)))
        for res in res_list:
            mem_spells.extend(struct.pack("<8sI", res, 1))

    # Leave known spells slots and empty items/effects valid.
    slots = struct.pack("<40H", *([0xFFFF] * 38 + [1000, 0]))
    off = 0x2D4
    struct.pack_into("<II", hdr, 0x2A0, off, len(known_rows))
    off += len(known)
    struct.pack_into("<II", hdr, 0x2A8, off, len(mem_groups))
    off += len(mem_info)
    struct.pack_into("<II", hdr, 0x2B0, off, len(mem_spells) // 12)
    off += len(mem_spells)
    struct.pack_into("<I", hdr, 0x2B8, off)
    off += len(slots)
    struct.pack_into("<II", hdr, 0x2BC, off, 0)
    struct.pack_into("<II", hdr, 0x2C4, off, 0)
    return bytes(hdr + known + mem_info + mem_spells + slots)


def parse_cre(data: bytes):
    def block(ptr: int, stride: int):
        off, cnt = struct.unpack_from("<II", data, ptr)
        return [data[off + i * stride:off + (i + 1) * stride] for i in range(cnt)]

    known = [
        (r[:8].rstrip(b"\0").decode("ascii").upper(), *struct.unpack_from("<HH", r, 8))
        for r in block(0x2A0, 12)
    ]
    mem_spells = block(0x2B0, 12)
    mem_info = []
    memorized = []
    for r in block(0x2A8, 16):
        lvl_idx, base, mx, kind, first, cnt = struct.unpack("<HHHHII", r)
        names = [
            s[:8].rstrip(b"\0").decode("ascii").upper()
            for s in mem_spells[first:first + cnt]
        ]
        mem_info.append((lvl_idx, base, mx, kind, names))
        memorized.extend((kind, lvl_idx, n) for n in names)
    return {
        "class": data[0x273],
        "kit": struct.unpack_from("<I", data, 0x244)[0],
        "levels": tuple(data[0x234:0x237]),
        "skills": {
            "hide": data[0x45],
            "detect_ill": data[0x64],
            "set_traps": data[0x65],
            "lore": data[0x66],
            "open_locks": data[0x67],
            "move_silently": data[0x68],
            "find_traps": data[0x69],
            "pick_pockets": data[0x6A],
        },
        "known": known,
        "mem_info": mem_info,
        "memorized": memorized,
    }


def make_game(tmp_path, *, include_cbriwd7=True, include_safana7=True, include_kit=True,
              mutate_safana=False, game_type="eet"):
    game = SyntheticGame(tmp_path / "game", game=game_type, eeex=False)
    kit_ids = "IDS V1.0\n0x4000 TRUECLASS\n"
    kitlist = (
        "2DA V1.0\n*\nROWNAME LOWER MIXED HELP ABILITIES PROFICIENCY UNUSABLE CLASS KITIDS\n"
        "0 TRUECLASS * * * CLABTH01 0 0x00004000 4 0x00004000\n"
    )
    if include_kit:
        kit_ids += f"0x{C0ABETT_KIT_ID:04X} C0ABETT\n"
        kitlist += f"1 C0ABETT 1 1 1 C0ABETTO 95 0x00004000 5 0x{C0ABETT_KIT_ID:08X}\n"
    (game.override / "kit.ids").write_text(kit_ids, encoding="ascii")
    (game.override / "kitlist.2da").write_text(kitlist, encoding="ascii")
    (game.override / "clabth01.2da").write_text(
        "2DA V1.0\n****\n 1\nABILITY1 GA_SPCL412\n", encoding="ascii"
    )
    (game.override / "class.ids").write_text(
        "IDS V1.0\n1 MAGE\n4 THIEF\n5 BARD\n", encoding="ascii"
    )
    (game.override / "mxsplbrd.2da").write_text(MXSPLBRD, encoding="ascii")
    if include_cbriwd7:
        (game.override / "cbriwd7.2da").write_text(CBRIWD7, encoding="ascii")
    spell_ids = ["IDS V1.0"]
    hidespl = ["2DA V1.0", "0", "IS_HIDDEN IS_FINAL IS_REMOVED"]
    for sym, sid, res, spl_lvl, hidden in SPELL_DEFS:
        spell_ids.append(f"{sid} {sym}")
        (game.override / f"{res.lower()}.spl").write_bytes(make_spl(spl_lvl))
        if hidden:
            hidespl.append(f"{res} 1 0 0")
    (game.override / "spell.ids").write_text("\n".join(spell_ids) + "\n", encoding="ascii")
    (game.override / "hidespl.2da").write_text("\n".join(hidespl) + "\n", encoding="ascii")

    (game.override / "safana.cre").write_bytes(
        make_cre(
            level=2,
            class_id=1 if mutate_safana else 4,
            kit=0x40050000 if mutate_safana else 0x40000000,
            include_snare=True,
            include_bogus_wiz=mutate_safana,
        )
    )
    (game.override / "safana4.cre").write_bytes(make_cre(level=4))
    (game.override / "safana6.cre").write_bytes(make_cre(level=6))
    if include_safana7:
        (game.override / "safana7.cre").write_bytes(make_cre(level=7))
    # Non-joinable Windspear cameo must stay untouched.
    (game.override / "c6safa.cre").write_bytes(make_cre(level=6, dv="c6safa"))
    game.before = _tree(game)
    return game


def _tree(game):
    return {
        k: v for k, v in _file_tree(game.root).items()
        if not _is_weidu_artifact(k)
    }


def _run(game, *, uninstall=False):
    res = subprocess.run(
        [
            str(WEIDU), "--no-auto-tp2", "--noautoupdate", "--no-exit-pause",
            "--game", str(game.root), "--use-lang", "en_us", SETUP_NAME,
            "--language", "0",
            "--force-uninstall-list" if uninstall else "--force-install-list",
            str(COMPONENT),
        ],
        cwd=game.root, capture_output=True, text=True, timeout=120,
    )
    return res, res.stdout + res.stderr


@pytest.mark.parametrize("use_cbriwd7", (True, False))
def test_converts_joinable_safana_variants_and_respects_spell_levels_and_slots(tmp_path, use_cbriwd7):
    game = make_game(tmp_path, include_cbriwd7=use_cbriwd7)
    res, out = _run(game)
    assert res.returncode == 0, out
    assert "SUCCESSFULLY INSTALLED" in out
    assert "INSTALLED WITH WARNINGS" not in out

    after = _tree(game)
    changed = {k for k in set(after) | set(game.before) if after.get(k) != game.before.get(k)}
    assert changed == {
        "OVERRIDE/SAFANA.CRE", "OVERRIDE/SAFANA4.CRE",
        "OVERRIDE/SAFANA6.CRE", "OVERRIDE/SAFANA7.CRE",
    }
    assert after["OVERRIDE/C6SAFA.CRE"] == game.before["OVERRIDE/C6SAFA.CRE"]

    expected_slots = {
        2: (2, 0, 0, 0) if use_cbriwd7 else (1, 0, 0, 0),
        4: (3, 1, 0, 0) if use_cbriwd7 else (2, 1, 0, 0),
        6: (3, 2, 1, 0) if use_cbriwd7 else (3, 2, 0, 0),
        7: (4, 2, 2, 0) if use_cbriwd7 else (3, 2, 1, 0),
    }
    expected_known = {
        (resref, spl_lvl - 1, 1)
        for _sym, _sid, resref, spl_lvl, hidden in SPELL_DEFS
        if not hidden
    }

    for name, lv in (("SAFANA", 2), ("SAFANA4", 4), ("SAFANA6", 6), ("SAFANA7", 7)):
        parsed = parse_cre(after[f"OVERRIDE/{name}.CRE"])
        assert parsed["class"] == BARD_CLASS_ID
        assert parsed["kit"] == C0ABETT_CRE_DWORD
        assert parsed["levels"] == (lv, 0, 0)
        assert parsed["skills"] == {
            "hide": 0, "detect_ill": 0, "set_traps": 0,
            "lore": lv * 10,
            "open_locks": 0, "move_silently": 0, "find_traps": 0,
            "pick_pockets": 25 + 5 * (lv - 1),
        }
        known_set = set(parsed["known"])
        assert ("SPIN119", 0, 2) in known_set
        assert all(r != "SPCL412" for r, _, _ in known_set)
        assert all(r != "SPWI224" for r, _, _ in known_set)  # HIDESPL.2DA filtered
        # Haste moved to level 4 -> known-spell level index 3.
        assert ("SPWI305", 3, 1) in known_set
        assert {entry for entry in known_set if entry[2] == 1} == expected_known

        wiz_info = {lvl_idx + 1: (base, mx, names) for lvl_idx, base, mx, kind, names in parsed["mem_info"] if kind == 1}
        assert sorted(wiz_info) == list(range(1, 10))
        for lvl, want in zip((1, 2, 3, 4), expected_slots[lv]):
            assert wiz_info[lvl][0] == want and wiz_info[lvl][1] == want
            assert len(wiz_info[lvl][2]) == want
        assert wiz_info[1][2] == ["SPWI112"] * expected_slots[lv][0]
        assert wiz_info[2][2] == ["SPWI212"] * expected_slots[lv][1]
        assert wiz_info[3][2] == ["SPWI307"] * expected_slots[lv][2]  # Fallback after Haste moved to L4.
        assert any(n == "SPIN119" for _, _, n in parsed["memorized"])
        assert all(n != "SPCL412" for _, _, n in parsed["memorized"])

    ures, uout = _run(game, uninstall=True)
    assert ures.returncode == 0, uout
    assert "SUCCESSFULLY REMOVED" in uout
    assert _tree(game) == game.before


def test_we_overwrite_mutated_safana_and_missing_variant(tmp_path):
    game = make_game(tmp_path, include_safana7=False, mutate_safana=True)
    res, out = _run(game)
    assert res.returncode == 0, out
    assert "SUCCESSFULLY INSTALLED" in out
    assert "SAFANA7.CRE is absent" in out
    after = _tree(game)
    parsed = parse_cre(after["OVERRIDE/SAFANA.CRE"])
    assert parsed["class"] == BARD_CLASS_ID
    assert parsed["kit"] == C0ABETT_CRE_DWORD
    assert parsed["levels"] == (2, 0, 0)
    assert all(r != "BOGUSWIZ" for r, _, _ in parsed["known"])
    assert all(r != "SPCL412" for r, _, _ in parsed["known"])
    assert ("SPIN119", 0, 2) in parsed["known"]
    ures, uout = _run(game, uninstall=True)
    assert ures.returncode == 0, uout
    assert _tree(game) == game.before


def test_skips_cleanly_without_c0abett_kit(tmp_path):
    game = make_game(tmp_path, include_kit=False)
    res, out = _run(game)
    assert "SKIPPING:" in out
    assert "C0ABETT" in out
    assert _tree(game) == game.before
