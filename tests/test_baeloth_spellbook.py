"""Baeloth known-spell normalization with real WeiDU and authored game fixtures.

These tests do not load the engine or touch a real game or save. Recruitment and
level-up assertions below are a spellbook/allowance model, not live acceptance.
"""

from __future__ import annotations

from collections import Counter
import struct
import subprocess

import pytest

from tests.test_utility_xp_installer import (
    SETUP_NAME, WEIDU, SyntheticGame, _file_tree, _is_weidu_artifact,
)


pytestmark = pytest.mark.skipif(WEIDU is None, reason="WeiDU unavailable; set WEIDU")
COMPONENT = 235
SORCERER = 29  # Deliberately relocated CLASS.IDS symbol.
TARGETS = ("BAELOTH", "BAELOT7")
CURRENT = (
    ("SPOOK", "SHIELD", "MAGIC_MISSILE", "LARLOCH_MINOR_DRAIN",
     "CHROMATIC_ORB", "IDENTIFY", "BURNING_HANDS"),
    ("WEB", "RAY_OF_ENFEEBLEMENT", "MIRROR_IMAGE", "MELF_ACID_ARROW",
     "DETECT_INVISIBILITY"),
    ("HASTE", "FIREBALL", "DISPEL_MAGIC", "DIRE_CHARM"),
)
TIER7_EXTRA = ("BLINDNESS", "HORROR", "SLOW")
ALLOWANCES = {
    6: (4, 2, 1, 0, 0, 0, 0, 0, 0),
    7: (5, 3, 2, 0, 0, 0, 0, 0, 0),
    10: (5, 4, 3, 2, 1, 0, 0, 0, 0),
}


def known(resref: str, level: int, kind: int = 1) -> bytes:
    return struct.pack("<8sHH", resref.encode("ascii"), level, kind)


def memo(resref: str, ready: int) -> bytes:
    return struct.pack("<8sI", resref.encode("ascii"), ready)


def resref(row: bytes) -> str:
    return row[:8].rstrip(b"\0").decode("ascii").upper()


def u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def records(data: bytes, pointer: int, stride: int) -> list[bytes]:
    start, count = struct.unpack_from("<II", data, pointer)
    return [data[start + i * stride:start + (i + 1) * stride] for i in range(count)]


def groups(data: bytes) -> list[tuple[bytes, list[bytes]]]:
    entries = records(data, 0x2B0, 12)
    result = []
    for info in records(data, 0x2A8, 16):
        start, count = struct.unpack_from("<II", info, 8)
        result.append((info[:8], entries[start:start + count]))
    return result


def wizard_known(data: bytes) -> Counter[tuple[str, int]]:
    return Counter((resref(row), struct.unpack_from("<H", row, 8)[0])
                   for row in records(data, 0x2A0, 12) if row[10:12] == b"\1\0")


def picks(spells: dict[str, str], sr: bool, allowance: tuple[int, ...]) -> list[tuple[str, ...]]:
    priorities = (
        ("MAGIC_MISSILE", "SHIELD", "SPOOK", "CHROMATIC_ORB",
         "IDENTIFY" if sr else "BLINDNESS"),
        ("MIRROR_IMAGE", "WEB", "MELF_ACID_ARROW"),
        ("FIREBALL", "HASTE"),
    )
    return [tuple(spells[name] for name in pool[:allowance[level]])
            for level, pool in enumerate(priorities)] + [()] * 6


def make_cre(
    spells: dict[str, str], *, recruitment_tier=6, level=None, hp=1,
    shuffled=False, reordered=False, v1_effects=False, known_state="current",
    missing_vector=None, empty_group=None, missing_group=None,
) -> bytes:
    header = bytearray((index * 13 + 7) % 256 for index in range(0x2D4))
    header[:8] = b"CRE V1.0"
    header[0x33] = 0 if v1_effects else 1
    struct.pack_into("<I", header, 0x18, 50_001 if recruitment_tier == 6 else 99_999)
    struct.pack_into("<HH", header, 0x24, hp, 63)
    header[0x234:0x237] = bytes((level or recruitment_tier, 0, 0))
    struct.pack_into("<I", header, 0x244, 0x57310000)
    header[0x273] = SORCERER
    header[0x280:0x2A0] = b"BAELOTH".ljust(32, b"\0")
    for offset, script in ((0x248, b"BAELOTH"), (0x250, b"BAELREJ"),
                           (0x258, b"BAELLEV"), (0x260, b"CUSTOM"), (0x268, b"OTHER")):
        header[offset:offset + 8] = script.ljust(8, b"\0")

    original = [list(row) for row in CURRENT]
    if recruitment_tier == 7:
        for names, extra in zip(original, TIER7_EXTRA):
            names.append(extra)
    wizard_rows = [known(spells[name], level)
                   for level, names in enumerate(original) for name in names]
    if known_state == "duplicates":
        wizard_rows += [known(spells["MAGIC_MISSILE"], 0)] * 2
    elif known_state == "missing":
        wizard_rows = [row for row in wizard_rows if resref(row) != spells["MAGIC_MISSILE"]]
    elif known_state == "none":
        wizard_rows = []
    personal_rows = [known("PERSONAL", 0, 2), known("PRIEST", 2, 0),
                     known(spells["MAGIC_MISSILE"], 0, 2)]
    known_rows = [personal_rows[0], *wizard_rows[:3], personal_rows[1],
                  *wizard_rows[3:], personal_rows[2]]

    daily_slots = (6, 5, 3) if recruitment_tier == 6 else (6, 6, 4)
    wizard_groups = []
    for spell_level, names in enumerate(original):
        if missing_group == spell_level:
            continue
        maximum = daily_slots[spell_level]
        entries = []
        for index, name in enumerate(names):
            if missing_vector == name:
                continue
            # Existing selections have different spent states. The final spell
            # has one fewer copy, exercising conservative missing-vector repair.
            total = maximum - (1 if index == len(names) - 1 else 0)
            ready = max(0, total - index % 3)
            entries += [memo(spells[name], int(copy < ready)) for copy in range(total)]
        if empty_group == spell_level:
            entries = []
        wizard_groups.append((spell_level, maximum, maximum, 1, entries))
    spell_groups = [
        (0, 2, 3, 2, [memo("PERSONAL", 0), memo("PERSONAL", 1)]),
        *wizard_groups[:1],
        (2, 4, 5, 0, [memo("PRIEST", 0), memo("PRIEST", 1)]),
        *wizard_groups[1:],
        (3, 0, 3, 1, []),  # Baeloth's existing unused fourth-level 0/3 group.
        (0, 1, 2, 2, [memo(spells["MAGIC_MISSILE"], 1)]),
    ]
    if reordered:
        known_rows.reverse()
        spell_groups.reverse()
        spell_groups = [(*group[:4], list(reversed(group[4]))) for group in spell_groups]
    memorization = bytearray()
    memorized = bytearray()
    for spell_level, base, maximum, kind, entries in spell_groups:
        memorization.extend(struct.pack("<HHHHII", spell_level, base, maximum, kind,
                                        len(memorized) // 12, len(entries)))
        memorized.extend(b"".join(entries))

    effects = []
    for index, opcode in enumerate((142, 233, 42, 171)):
        effect = bytearray(0x30 if v1_effects else 0x108)
        if v1_effects:
            struct.pack_into("<HBBII", effect, 0, opcode, 1, 0, index + 2, 105)
            effect[0x14:0x1C] = b"RACIAL".ljust(8, b"\0")
        else:
            struct.pack_into("<IIIIII", effect, 8, opcode, 1, 0, index + 2, 105, 9)
            effect[0x8C:0x94] = b"RACIAL".ljust(8, b"\0")
        effects.append(bytes(effect))
    slots = struct.pack("<40H", *([0xFFFF] * 21 + [0] + [0xFFFF] * 16 + [1000, 3]))
    blocks = {
        0x2A0: (b"".join(known_rows), len(known_rows)),
        0x2A8: (bytes(memorization), len(spell_groups)),
        0x2B0: (bytes(memorized), len(memorized) // 12),
        0x2B8: (slots, None),
        0x2BC: (struct.pack("<8sHHHHI", b"BAELITEM", 1, 2, 3, 4, 9), 1),
        0x2C4: (b"".join(effects), len(effects)),
    }
    order = (0x2B0, 0x2C4, 0x2B8, 0x2A0, 0x2BC, 0x2A8) if shuffled else tuple(blocks)
    body = bytearray()
    for pointer in order:
        payload, count = blocks[pointer]
        struct.pack_into("<I", header, pointer, len(header) + len(body))
        if count is not None:
            struct.pack_into("<I", header, pointer + 4, count)
        body.extend(payload)
    return bytes(header + body)


def write_allowances(path, budgets, *, columns=9):
    text = "2DA V1.0\n0\n " + " ".join(map(str, reversed(range(1, columns + 1)))) + "\n"
    for level, values in reversed(tuple(budgets.items())):
        text += f"{level} " + " ".join(map(str, reversed(values[:columns]))) + "\n"
    path.write_text(text, encoding="ascii")


def make_game(tmp_path, *, sr=False, sr_marker="marker", budgets=None, levels=(6, 7), **cre_options):
    game = SyntheticGame(tmp_path / "game", game="eet", eeex=False)
    ov = game.override
    (ov / "class.ids").write_text(f"IDS V1.0\n{SORCERER} SORCERER\n1 MAGE\n")
    (ov / "hidespl.2da").write_text("2DA V1.0\n0\n IS_REMOVED IS_FINAL IS_HIDDEN\n")
    write_allowances(ov / "splsrckn.2da", budgets or ALLOWANCES)
    spells = {}
    symbols = "IDS V1.0\n"
    for spell_level, names in enumerate(CURRENT, 1):
        for index, name in enumerate((*names, TIER7_EXTRA[spell_level - 1]), 1):
            slot = 100 * spell_level + 60 + index
            if sr and name == "BLINDNESS":
                slot = 106  # SR keeps the old alias while this spell is Obscuring Mist.
            spells[name] = f"SPWI{slot}"
            symbols += f"{2000 + slot} WIZARD_{name}\n"
            spell = bytearray(0x72)
            spell[:8] = b"SPL V1  "
            struct.pack_into("<H", spell, 0x1C, 1)
            struct.pack_into("<I", spell, 0x34, spell_level)
            (ov / f"spwi{slot}.spl").write_bytes(spell)
    (ov / "spell.ids").write_text(symbols)
    if sr:
        if sr_marker == "marker":
            (ov / "dvimhere.mrk").write_bytes(b"synthetic Spell Revisions marker")
        else:
            (game.root / "weidu.log").write_text("~SPELL_REV/SPELL_REV.TP2~ #0 #0 // SR fixture\n")
    for index, name in enumerate(TARGETS):
        (ov / f"{name.lower()}.cre").write_bytes(make_cre(
            spells, recruitment_tier=6 + index, level=levels[index], hp=index,
            **cre_options,
        ))
    for name in ("BAELOTX", "OTHER"):
        (ov / f"{name.lower()}.cre").write_bytes(make_cre(spells))
    for name in ("baeloth", "baelrej", "baellev"):
        (ov / f"{name}.bcs").write_bytes(b"authored recruitment/rejoin script sentinel\0\xff")
    game.before = game_files(game)
    return game, spells


def game_files(game):
    return {name: data for name, data in _file_tree(game.root).items()
            if not _is_weidu_artifact(name)}


def run(game, *, uninstall=False, setup=SETUP_NAME, component=COMPONENT):
    result = subprocess.run(
        [str(WEIDU), setup, "--noautoupdate", "--no-auto-tp2", "--no-exit-pause",
         "--game", str(game.root), "--use-lang", "en_us", "--language", "0",
         "--force-uninstall-list" if uninstall else "--force-install-list", str(component)],
        cwd=game.root, capture_output=True, text=True, timeout=60,
    )
    return result, result.stdout + result.stderr


def assert_preserved(before, after, selected):
    allowed = {byte for field in (0x2A0, 0x2A4, 0x2A8, 0x2AC, 0x2B0, 0x2B4,
                                  0x2B8, 0x2BC, 0x2C4) for byte in range(field, field + 4)}
    assert bytes(value for index, value in enumerate(before[:0x2D4]) if index not in allowed) == bytes(
        value for index, value in enumerate(after[:0x2D4]) if index not in allowed
    )
    assert wizard_known(after) == Counter((name, level) for level, names in enumerate(selected) for name in names)
    assert [row for row in records(before, 0x2A0, 12) if row[10:12] != b"\1\0"] == [
        row for row in records(after, 0x2A0, 12) if row[10:12] != b"\1\0"
    ]
    for pointer, stride in ((0x2BC, 20), (0x2C4, 0x108 if before[0x33] else 0x30)):
        assert records(before, pointer, stride) == records(after, pointer, stride)
    old_slots, new_slots = u32(before, 0x2B8), u32(after, 0x2B8)
    assert before[old_slots:old_slots + 80] == after[new_slots:new_slots + 80]
    old_groups, new_groups = groups(before), groups(after)
    assert [info for info, _ in old_groups] == [info for info, _ in new_groups]
    for (info, original), (_, updated) in zip(old_groups, new_groups):
        level, _, maximum, kind = struct.unpack("<HHHH", info)
        if kind != 1:
            assert original == updated
            continue
        assert all(resref(row) in selected[level] for row in updated)
        existing = {resref(row) for row in original}
        for name in selected[level]:
            expected = [row for row in original if resref(row) == name]
            if name not in existing and original:
                totals = Counter(resref(row) for row in original)
                ready = {key: sum(bool(u32(row, 8) & 1) for row in original if resref(row) == key)
                         for key in existing}
                total = min(min(totals.values()), maximum)
                available = min(min(ready.values()), total)
                expected = [memo(name, int(index < available)) for index in range(total)]
            assert expected == [row for row in updated if resref(row) == name]


def assert_success(game, spells, *, sr=False, budgets=None, uninstall=True):
    budgets = budgets or ALLOWANCES
    result, transcript = run(game)
    assert result.returncode == 0, transcript
    assert "SUCCESSFULLY INSTALLED" in transcript
    after = game_files(game)
    expected = dict(game.before)
    for name in TARGETS:
        key = f"OVERRIDE/{name}.CRE"
        if key not in game.before:
            continue
        original = game.before[key]
        assert_preserved(original, after[key], picks(spells, sr, budgets[original[0x234]]))
        expected[key] = after[key]
    assert expected == after
    if uninstall:
        result, transcript = run(game, uninstall=True)
        assert result.returncode == 0, transcript
        assert "SUCCESSFULLY REMOVED" in transcript
        assert game.before == game_files(game)
    return after


@pytest.mark.parametrize("sr,sr_marker", ((False, "marker"), (True, "marker"), (True, "log")))
def test_current_books_become_authored_choices_with_exact_scope_and_uninstall(tmp_path, sr, sr_marker):
    game, spells = make_game(tmp_path, sr=sr, sr_marker=sr_marker)
    for name, counts in zip(TARGETS, ((7, 5, 4), (8, 6, 5))):
        current = wizard_known(game.before[f"OVERRIDE/{name}.CRE"])
        assert tuple(sum(count for (_, level), count in current.items() if level == tier)
                     for tier in range(3)) == counts
    after = assert_success(game, spells, sr=sr)
    tier7 = wizard_known(after["OVERRIDE/BAELOT7.CRE"])
    assert (spells["IDENTIFY" if sr else "BLINDNESS"], 0) in tier7
    assert (spells["BLINDNESS" if sr else "IDENTIFY"], 0) not in tier7


@pytest.mark.parametrize("shuffled,reordered,v1_effects,known_state", (
    (True, False, False, "current"), (True, True, False, "current"),
    (True, True, True, "duplicates"), (False, True, False, "missing"),
    (False, False, False, "none"),
))
def test_layout_order_duplicates_and_missing_known_records_are_supported(
    tmp_path, shuffled, reordered, v1_effects, known_state,
):
    game, spells = make_game(tmp_path, sr=True, shuffled=shuffled, reordered=reordered,
                             v1_effects=v1_effects, known_state=known_state)
    normalized = assert_success(game, spells, sr=True)
    # A second public install starts from already-normalized CREs, not a WeiDU
    # no-op for an already-installed component or a restore of original bytes.
    for name in TARGETS:
        (game.override / f"{name.lower()}.cre").write_bytes(normalized[f"OVERRIDE/{name}.CRE"])
    game.before = game_files(game)
    assert assert_success(game, spells, sr=True) == normalized


@pytest.mark.parametrize("options", (
    {"missing_vector": "FIREBALL"}, {"empty_group": 2}, {"missing_group": 2},
))
def test_missing_spell_vectors_do_not_create_free_casts_or_new_slot_groups(tmp_path, options):
    game, spells = make_game(tmp_path, **options)
    assert_success(game, spells)


@pytest.mark.parametrize("budgets,levels", (
    ({**ALLOWANCES, 6: (2, 1, 0, 0, 0, 0, 0, 0, 0)}, (6, 7)),
    ({**ALLOWANCES, 6: (7, 6, 5, 2, 0, 0, 0, 0, 0)}, (6, 7)),
    (ALLOWANCES, (10, 10)),
))
def test_installed_allowance_and_custom_levels_cap_the_authored_pool(tmp_path, budgets, levels):
    game, spells = make_game(tmp_path, budgets=budgets, levels=levels)
    assert_success(game, spells, budgets=budgets)


@pytest.mark.parametrize("columns,large_budget", ((3, False), (9, True)))
def test_only_authored_columns_are_required_and_large_allowances_still_cap_picks(
    tmp_path, columns, large_budget,
):
    budgets = {
        level: (1_000_000, 1_000_000, 1_000_000, *values[3:]) if large_budget else values
        for level, values in ALLOWANCES.items()
    }
    game, spells = make_game(tmp_path, budgets=budgets)
    write_allowances(game.override / "splsrckn.2da", budgets, columns=columns)
    game.before = game_files(game)
    assert_success(game, spells, budgets=budgets)


@pytest.mark.parametrize("empty_all_spell_blocks", (False, True))
@pytest.mark.parametrize("stale_pointer", ("inside-effects", "beyond-eof"))
def test_empty_spell_blocks_ignore_unused_stale_offsets_and_remain_stable(
    tmp_path, empty_all_spell_blocks, stale_pointer,
):
    game, spells = make_game(tmp_path, shuffled=True)
    for name in TARGETS:
        path = game.override / f"{name.lower()}.cre"
        creature = bytearray(path.read_bytes())
        unused = u32(creature, 0x2C4) + 24 if stale_pointer == "inside-effects" else len(creature) + 4096
        # A zero count makes its offset unused, even when it is stale. Keep the
        # now-unreferenced old payload in place; other indexed blocks stay valid.
        pointers = (0x2A0, 0x2A8, 0x2B0) if empty_all_spell_blocks else (0x2A0,)
        for pointer in pointers:
            struct.pack_into("<II", creature, pointer, unused, 0)
        path.write_bytes(creature)
    game.before = game_files(game)
    normalized = assert_success(game, spells)
    for name in TARGETS:
        (game.override / f"{name.lower()}.cre").write_bytes(normalized[f"OVERRIDE/{name}.CRE"])
    game.before = game_files(game)
    assert assert_success(game, spells) == normalized


@pytest.mark.parametrize("survivor", TARGETS)
def test_a_single_present_recruitment_variant_is_patched(tmp_path, survivor):
    game, spells = make_game(tmp_path)
    missing = next(name for name in TARGETS if name != survivor)
    (game.override / f"{missing.lower()}.cre").unlink()
    game.before = game_files(game)
    result, transcript = run(game)
    assert result.returncode in (0, 3), transcript
    assert "SUCCESSFULLY INSTALLED" in transcript or "INSTALLED WITH WARNINGS" in transcript
    assert "NOT INSTALLED DUE TO ERRORS" not in transcript
    assert "#235 " in game.active_log()
    assert f"{missing}.CRE" in transcript.upper()
    assert "warning" in transcript.lower()
    after = game_files(game)
    key = f"OVERRIDE/{survivor}.CRE"
    assert_preserved(game.before[key], after[key], picks(spells, False, ALLOWANCES[game.before[key][0x234]]))
    expected = dict(game.before)
    expected[key] = after[key]
    assert expected == after
    result, transcript = run(game, uninstall=True)
    assert result.returncode == 0, transcript
    assert game.before == game_files(game)


def test_absent_targets_are_reported_without_loading_spell_dependencies(tmp_path):
    game, _ = make_game(tmp_path)
    for name in ("baeloth.cre", "baelot7.cre", "class.ids", "spell.ids", "splsrckn.2da", "hidespl.2da"):
        (game.override / name).unlink()
    for path in game.override.glob("*.spl"):
        path.unlink()
    game.before = game_files(game)
    result, transcript = run(game)
    assert result.returncode in (0, 3), transcript
    assert "SUCCESSFULLY INSTALLED" in transcript or "INSTALLED WITH WARNINGS" in transcript
    assert "NOT INSTALLED DUE TO ERRORS" not in transcript
    assert "#235 " in game.active_log()
    assert "no resources changed" in transcript.lower()
    assert "ERROR locating resource" not in transcript
    assert game.before == game_files(game)


@pytest.mark.parametrize("defect", (
    "missing-spell", "spell-type", "spell-level", "hidden", "duplicate-resolution",
    "missing-allowance", "bad-signature", "short-header", "bad-block", "wrong-class",
))
def test_changed_spell_rules_write_the_book_and_damage_costs_one_target(tmp_path, defect):
    game, spells = make_game(tmp_path)
    spell_path = game.override / f"{spells['FIREBALL'].lower()}.spl"
    if defect == "missing-spell":
        spell_path.unlink()
    elif defect in ("spell-type", "spell-level"):
        data = bytearray(spell_path.read_bytes())
        struct.pack_into("<H" if defect == "spell-type" else "<I", data,
                         0x1C if defect == "spell-type" else 0x34, 2)
        spell_path.write_bytes(data)
    elif defect == "hidden":
        (game.override / "hidespl.2da").write_text(
            f"2DA V1.0\n0\n IS_REMOVED IS_FINAL IS_HIDDEN\n{spells['FIREBALL']} 0 0 1\n"
        )
    elif defect == "duplicate-resolution":
        path = game.override / "spell.ids"
        path.write_text(path.read_text().replace("2162 WIZARD_SHIELD", "2163 WIZARD_SHIELD"))
    elif defect == "missing-allowance":
        write_allowances(game.override / "splsrckn.2da", {6: ALLOWANCES[6]})
    else:
        path = game.override / "baelot7.cre"
        data = bytearray(path.read_bytes())
        if defect == "bad-signature":
            data[:8] = b"BAD V1.0"
        elif defect == "short-header":
            data = data[:0x2D3]
        elif defect == "bad-block":
            struct.pack_into("<I", data, 0x2B0, len(data) + 8)
        else:
            data[0x273] = 1
        path.write_bytes(data)
    game.before = game_files(game)
    result, transcript = run(game)
    assert result.returncode == 0 and "SUCCESSFULLY INSTALLED" in transcript, transcript
    assert "INSTALLED WITH WARNINGS" not in transcript
    after = game_files(game)
    assert wizard_known(after["OVERRIDE/BAELOTH.CRE"])
    if defect in ("bad-signature", "short-header", "bad-block"):
        assert after["OVERRIDE/BAELOT7.CRE"] == game.before["OVERRIDE/BAELOT7.CRE"]
    else:
        assert wizard_known(after["OVERRIDE/BAELOT7.CRE"])
    result, transcript = run(game, uninstall=True)
    assert result.returncode == 0, transcript
    assert game.before == game_files(game)


def test_an_earlier_npc_spellbook_writer_is_normalized_afterward(tmp_path):
    game, spells = make_game(tmp_path, sr=True)
    writer = game.root / "earlier-npc-spellbook-writer.tp2"
    writer.write_text(
        "BACKUP ~weidu_external/backup/earlier-npc-spellbook-writer~\nAUTHOR ~fixture~\n"
        "BEGIN ~Earlier NPC spellbook writer~ DESIGNATED 0\n"
        "COPY_EXISTING ~BAELOTH.CRE~ ~override~ ~BAELOT7.CRE~ ~override~\n"
        "  ADD_KNOWN_SPELL ~EXTRAWIZ~ #0 ~wizard~\n"
        "  ADD_KNOWN_SPELL ~MOREWIZ~ #1 ~wizard~\nBUT_ONLY\n"
    )
    result, transcript = run(game, setup=writer.name, component=0)
    assert result.returncode == 0, transcript
    assert "SUCCESSFULLY INSTALLED" in transcript
    for name in TARGETS:
        current = wizard_known((game.override / f"{name.lower()}.cre").read_bytes())
        assert ("EXTRAWIZ", 0) in current and ("MOREWIZ", 1) in current
    # The writer's debug log is fixture evidence, not a component235 publication.
    game.before = game_files(game)
    assert_success(game, spells, sr=True)


def test_recruitment_level7_choice_budget_remains_open_without_script_writers(tmp_path):
    game, spells = make_game(tmp_path)
    after = assert_success(game, spells)
    recruited = wizard_known(after["OVERRIDE/BAELOTH.CRE"])
    counts = tuple(sum(count for (_, level), count in recruited.items() if level == tier)
                   for tier in range(3))
    assert tuple(allowed - current for allowed, current in zip(ALLOWANCES[7], counts)) == (1, 1, 1)
    # Model legal player choices independently of the authored fresh-SoD preset.
    for level, choice in enumerate(("IDENTIFY", "DETECT_INVISIBILITY", "SLOW")):
        recruited[(spells[choice], level)] += 1
    assert tuple(sum(count for (_, level), count in recruited.items() if level == tier)
                 for tier in range(3)) == ALLOWANCES[7][:3]
    assert (spells["DETECT_INVISIBILITY"], 1) in recruited
    for name in ("BAELOTH", "BAELREJ", "BAELLEV"):
        assert game.before[f"OVERRIDE/{name}.BCS"] == after[f"OVERRIDE/{name}.BCS"]


def test_eeex_keeps_cre_vanilla_and_emits_live_runtime(tmp_path):
    lupa = pytest.importorskip("lupa")
    game, spells = make_game(tmp_path)
    (game.override / "M___EEex.lua").write_text("-- eeex marker\n", encoding="ascii")
    game.before = game_files(game)
    result, transcript = run(game)
    assert result.returncode == 0, transcript
    assert "SUCCESSFULLY INSTALLED" in transcript
    after = game_files(game)
    assert after["OVERRIDE/BAELOTH.CRE"] == game.before["OVERRIDE/BAELOTH.CRE"]
    assert after["OVERRIDE/BAELOT7.CRE"] == game.before["OVERRIDE/BAELOT7.CRE"]
    assert "OVERRIDE/M_CBMBAE.LUA" in after

    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    applied = []
    local_ints = {}
    rule_on = [False]
    g["EEex_Active"] = True
    g["_py_rule"] = lambda key: rule_on[0] and key == "BaelothSpellbook"
    g["_py_apply"] = lambda sp, args: applied.append((int(args["effectID"]), args["res"]))
    g["_py_getLocal"] = lambda sp, k: local_ints.get(k, 0)
    g["_py_setLocal"] = lambda sp, k, v: local_ints.__setitem__(k, int(v))
    lua.execute("""
    CBRCHM = { IsRuleActive = function(key) return _py_rule(key) end }
    function EEex_GameObject_ApplyEffect(sp, args) return _py_apply(sp, args) end
    function EEex_Sprite_GetLocalInt(sp, k) return _py_getLocal(sp, k) end
    function EEex_Sprite_SetLocalInt(sp, k, v) return _py_setLocal(sp, k, v) end
    """)

    # Real EEex bindings: m_scriptName:get() (NO getScriptName) and 0-based spell levels (0, 1, 2).
    # Stateful spellbook matching real Baldur.exe so post-op172/op171 iterator checks observe changes.
    lvl_infos = {
        0: lua.table_from({"m_count": 2}),
        1: lua.table_from({"m_count": 1}),
        2: lua.table_from({"m_count": 0}),
    }
    sp_rows = [
        (0, spells["MAGIC_MISSILE"]),
        (0, spells["BURNING_HANDS"]),
        (1, spells["WEB"]),
        (2, spells["FIREBALL"]),
    ]
    g["_py_sp_rows"] = lambda: lua.table_from([lua.table_from([l, r]) for l, r in sp_rows])
    empty_mem_init = lua.table()
    lua.execute("function EEex_Utility_IterateCPtrList(lst, fn) end")
    sp = lua.table_from({
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_scriptName": lua.table_from({"get": lambda self: "Baeloth"}),
        "m_memorizedSpellsLevelMage": lua.table_from({"get": lambda self, i: lvl_infos.get(int(i))}),
        "m_memorizedSpellsMage": lua.table_from({"getReference": lambda self, i: empty_mem_init}),
        "getKnownMageSpellsIterator": lua.eval("""
            function(self, lo, hi)
                local rows = _py_sp_rows()
                local i = 0
                return function()
                    i = i + 1
                    local r = rows[i]
                    if not r then return nil end
                    return r[1], 0, r[2]
                end
            end
        """),
    })

    lua.execute(after["OVERRIDE/M_CBMBAE.LUA"].decode("utf-8"))
    bae = g["CBMBAE"]
    # Rule OFF: vanilla Baeloth untouched.
    assert not bae.NormalizeSprite(sp)
    assert applied == []
    assert local_ints.get("CBM_BAE_NORM", 0) == 0

    # Rule ON: removes ONLY BURNING_HANDS (not valid 0-based spells!), preserves spent casts.
    rule_on[0] = True
    spell_level_of = {}
    for _lvl_idx, _names in enumerate(CURRENT):
        for _nm in _names:
            spell_level_of[spells[_nm]] = _lvl_idx
        spell_level_of[spells[TIER7_EXTRA[_lvl_idx]]] = _lvl_idx

    # Simulate op171 refilling slot count -> CBMBAE must clamp back down to spent count.
    def _apply_refill(sp_, args):
        op, res = int(args["effectID"]), args["res"]
        applied.append((op, res))
        if op == 172:
            sp_rows[:] = [(l, r) for l, r in sp_rows if r != res]
        elif op == 171:
            sp_rows.append((spell_level_of.get(res, 0), res))
            lvl_infos[0]["m_count"] = 6
        return True
    g["_py_apply"] = _apply_refill
    assert bae.NormalizeSprite(sp)
    assert (172, spells["BURNING_HANDS"]) in applied
    assert (172, spells["MAGIC_MISSILE"]) not in applied
    assert (172, spells["WEB"]) not in applied
    assert (172, spells["FIREBALL"]) not in applied
    assert any(op == 171 and res == spells["SHIELD"] for op, res in applied)
    assert any(op == 171 and res == spells["HASTE"] for op, res in applied)
    assert lvl_infos[0]["m_count"] == 2
    assert local_ints["CBM_BAE_NORM"] == 1
    before_second = len(applied)
    assert not bae.NormalizeSprite(sp)
    assert len(applied) == before_second

    # Already-levelled Baeloth (level > 7) is never overwritten when rule turns ON mid-run.
    applied.clear()
    local_ints.clear()
    sp_high = lua.table_from({
        "m_baseStats": lua.table_from({"m_level1": 10}),
        "m_resref": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "getKnownMageSpellsIterator": sp["getKnownMageSpellsIterator"],
    })
    assert not bae.NormalizeSprite(sp_high)
    assert applied == []
    assert local_ints["CBM_BAE_JOINED"] == 1

    # Duplicate wanted spells are deduplicated (172 removes all copies, 171 re-adds 1),
    # and spent memorized-slot m_flags remain clamped after op171 refill.
    applied.clear()
    local_ints.clear()
    lvl_infos[0]["m_count"] = 2
    mem_entries = [
        lua.table_from({"m_flags": 1}),
        lua.table_from({"m_flags": 1}),
        lua.table_from({"m_flags": 0}),
    ]
    g["_py_iterList"] = lambda lst, fn: [fn(e) for e in lst] if isinstance(lst, list) else None
    lua.execute("function EEex_Utility_IterateCPtrList(lst, fn) _py_iterList(lst, fn) end")
    empty_mem = lua.table()
    mem_lists = lua.table_from({"getReference": lambda self, i: mem_entries if int(i) == 0 else empty_mem})
    dup_rows = [
        (0, spells["MAGIC_MISSILE"]),
        (0, spells["MAGIC_MISSILE"]),
        (1, spells["WEB"]),
        (2, spells["FIREBALL"]),
    ]
    g["_py_dup_rows"] = lambda: lua.table_from([lua.table_from([l, r]) for l, r in dup_rows])
    sp_dup = lua.table_from({
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_memorizedSpellsLevelMage": lua.table_from({"get": lambda self, i: lvl_infos.get(int(i))}),
        "m_memorizedSpellsMage": mem_lists,
        "getKnownMageSpellsIterator": lua.eval("""
            function(self, lo, hi)
                local rows = _py_dup_rows()
                local i = 0
                return function()
                    i = i + 1
                    local r = rows[i]
                    if not r then return nil end
                    return r[1], 0, r[2]
                end
            end
        """),
    })
    def _apply_refill_flags(sp_, args):
        op, res = int(args["effectID"]), args["res"]
        applied.append((op, res))
        if op == 172:
            dup_rows[:] = [(l, r) for l, r in dup_rows if r != res]
        elif op == 171:
            dup_rows.append((spell_level_of.get(res, 0), res))
            lvl_infos[0]["m_count"] = 6
            for e in mem_entries:
                e["m_flags"] = 1
        return True
    g["_py_apply"] = _apply_refill_flags
    assert bae.NormalizeSprite(sp_dup)
    assert applied.count((172, spells["MAGIC_MISSILE"])) == 1
    assert applied.count((171, spells["MAGIC_MISSILE"])) == 1
    assert lvl_infos[0]["m_count"] == 2
    assert sum(1 for e in mem_entries if (int(e["m_flags"]) & 1) == 1) == 2

    # Failed apply op returns false and ScanParty must NOT permanently mark CBM_BAE_JOINED.
    applied.clear()
    local_ints.clear()
    dup_rows[:] = [
        (0, spells["MAGIC_MISSILE"]),
        (0, spells["MAGIC_MISSILE"]),
        (1, spells["WEB"]),
        (2, spells["FIREBALL"]),
    ]
    g["_py_apply"] = lambda sp_, args: False
    bae["_initialPartyCheckDone"] = True
    g["_py_getPortrait"] = lambda idx: sp_dup if int(idx) == 0 else None
    lua.execute("function EEex_Sprite_GetInPortrait(i) return _py_getPortrait(i) end")
    bae.ScanParty()
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    assert local_ints.get("CBM_BAE_JOINED", 0) == 0

    # Unmarked carried level-7 Baeloth on initial ScanParty is protected without overwriting.
    applied.clear()
    local_ints.clear()
    bae["_lockedTargetLvl"] = lua.table()
    bae["_initialPartyCheckDone"] = False
    sp_dup["m_dialog"] = lua.table_from({"get": lambda self: "BAELOTHP"})
    g["_py_apply"] = _apply_refill_flags
    bae.ScanParty()
    sp_dup["m_dialog"] = lua.table_from({"get": lambda self: "BAELOTH"})
    assert applied == []
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1

    # #23: Partial op172 failure must abort BEFORE any op171 add so duplicates cannot grow,
    # and backoff blocks spam retries within 450 ticks. Also verify real EEex ApplyEffect returning nil!
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = True
    bae["_retryAfterTick"] = lua.table()
    game_time = [1000]
    g["_py_gt"] = lambda: game_time[0]
    lua.execute("EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_worldTime = setmetatable({}, { __index = function() return _py_gt() end }) } } }")
    g["_py_apply"] = lambda sp_, args: (applied.append((int(args["effectID"]), args["res"])), int(args["effectID"]) != 172)[-1]
    sp_dup["m_id"] = 99
    for _ in range(5):
        assert not bae.NormalizeSprite(sp_dup)
    assert sum(1 for op, _ in applied if op == 171) == 0
    assert sum(1 for op, _ in applied if op == 172) == 1
    # After 450 ticks, retry is allowed once.
    game_time[0] = 1500
    assert not bae.NormalizeSprite(sp_dup)
    assert sum(1 for op, _ in applied if op == 172) == 2

    # Ineffective op172 returning nil (real EEex behavior) must be caught by post-op iterator check!
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    game_time[0] = 2000
    live_rows = [(0, spells["MAGIC_MISSILE"]), (0, spells["MAGIC_MISSILE"]), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    g["_py_rows"] = lambda: lua.table_from([lua.table_from([lvl, res]) for lvl, res in live_rows])
    g["_py_apply"] = lambda sp_, args: (applied.append((int(args["effectID"]), args["res"])), None)[-1]
    sp_live = lua.table_from({
        "m_id": 101,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_memorizedSpellsLevelMage": lua.table_from({"get": lambda self, i: lvl_infos.get(int(i))}),
        "m_memorizedSpellsMage": lua.table_from({"getReference": lambda self, i: empty_mem}),
        "getKnownMageSpellsIterator": lua.eval("""
            function(self, lo, hi)
                local rows = _py_rows()
                local i = 0
                return function()
                    i = i + 1
                    local r = rows[i]
                    if not r then return nil end
                    return r[1], 0, r[2]
                end
            end
        """),
    })
    assert not bae.NormalizeSprite(sp_live)
    assert sum(1 for op, _ in applied if op == 171) == 0
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    assert local_ints.get("CBM_BAE_INPROG", 0) == 1

    # Partial removal + portrait-0 swap must NOT reset retry or mark CBM_BAE_JOINED!
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    p1_obj = lua.table_from({"m_id": 1, "m_scriptName": lua.table_from({"get": lambda self: "CHARNAME"}), "getName": lambda self: "Hero"})
    p2_obj = lua.table_from({"m_id": 2, "m_scriptName": lua.table_from({"get": lambda self: "IMOEN2"}), "getName": lambda self: "Imoen"})
    chars = {0: 1}
    objs = {1: p1_obj, 2: p2_obj}
    g["_py_char"] = lambda i: chars.get(int(i), -1)
    g["_py_obj"] = lambda oid: objs.get(int(oid))
    lua.execute("""
    EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = {
        m_worldTime = setmetatable({}, { __index = function() return _py_gt() end }),
        m_characters = { get = function(self, i) return _py_char(i) end },
    } } }
    function EEex_GameObject_Get(id) return _py_obj(id) end
    """)
    def _partial_apply(sp_, args):
        op, res = int(args["effectID"]), args["res"]
        applied.append((op, res))
        if op == 172 and res == spells["MAGIC_MISSILE"]:
            live_rows[:] = [(l, r) for l, r in live_rows if r != res]
        elif op == 171:
            live_rows.append((spell_level_of.get(res, 0), res))
        return None
    g["_py_apply"] = _partial_apply
    assert not bae.NormalizeSprite(sp_live)
    assert any(op == 171 and res == spells["MAGIC_MISSILE"] for op, res in applied)  # restored!
    # Swap portrait slot 0 to p2_obj while real Player1 (m_characters:get(0)) remains 1.
    g["_py_getPortrait"] = lambda idx: p2_obj if int(idx) == 0 else (sp_live if int(idx) == 1 else None)
    game_time[0] = 2050
    bae.ScanParty()
    assert local_ints.get("CBM_BAE_JOINED", 0) == 0
    assert local_ints.get("CBM_BAE_NORM", 0) == 0

    # #24: Switching saves (gameTime regression) resets _initialPartyCheckDone
    # and protects carried unmarked level-7 Baeloth before normalization runs.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = True
    bae["_lastGameTime"] = 5000
    game_time[0] = 1200  # loaded an earlier save
    g["_py_apply"] = _apply_refill_flags
    g["_py_getPortrait"] = lambda idx: sp_dup if int(idx) == 0 else None
    bae.ScanParty()
    assert applied == []
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1

    # QuickListsChecked firing after GameState_Destroyed before portraits populate must NOT normalize.
    applied.clear()
    local_ints.clear()
    destroyed_cbs = []
    quick_cbs = []
    g["_py_regD"] = lambda fn: destroyed_cbs.append(fn)
    g["_py_regQ"] = lambda fn: quick_cbs.append(fn)
    lua.execute("""
    function EEex_GameState_AddDestroyedListener(fn) _py_regD(fn) end
    function EEex_Sprite_AddQuickListsCheckedListener(fn) _py_regQ(fn) end
    """)
    bae["_installed"] = False
    lua.execute(after["OVERRIDE/M_CBMBAE.LUA"].decode("utf-8"))
    bae = g["CBMBAE"]
    chars.clear()
    g["_py_getPortrait"] = lambda idx: None
    destroyed_cbs[0]()
    quick_cbs[0](sp_live)
    assert applied == []
    assert local_ints.get("CBM_BAE_NORM", 0) == 0

    # #24: Even when Hero is already in portrait 0, QuickListsChecked(baeloth) before ScanParty
    # completes must NOT normalize carried level-7 Baeloth.
    applied.clear()
    local_ints.clear()
    chars[0] = 1
    chars[1] = 101  # unresolved in objs!
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else None
    destroyed_cbs[0]()
    quick_cbs[0](sp_live)
    assert applied == []
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    # ScanParty waits while m_characters:get(1) is still unresolved.
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    # Once Baeloth resolves, ScanParty protects him before QuickListsChecked can run.
    objs[101] = sp_live
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1

    # Interrupted repair (CBM_BAE_INPROG=1, JOINED=1, NORM=0) resumes after rule disable + re-enable.
    applied.clear()
    local_ints.clear()
    local_ints["CBM_BAE_JOINED"] = 1
    local_ints["CBM_BAE_INPROG"] = 1
    local_ints["CBM_BAE_NORM"] = 0
    local_ints["CBM_BAE_SNAP"] = 1
    for _idx in range(3):
        local_ints[f"CBM_BAE_SC{_idx}"] = 2
        local_ints[f"CBM_BAE_SR{_idx}"] = 1
        local_ints[f"CBM_BAE_HR{_idx}"] = 1
        local_ints[f"CBM_BAE_MN{_idx}"] = 2
    bae["_retryAfterTick"] = lua.table()
    live_rows[:] = [(0, spells["MAGIC_MISSILE"]), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_live if int(idx) == 1 else None)
    def _repair_apply(sp_, args):
        op, res = int(args["effectID"]), args["res"]
        applied.append((op, res))
        if op == 172:
            live_rows[:] = [(l, r) for l, r in live_rows if r != res]
        elif op == 171:
            live_rows.append((spell_level_of.get(res, 0), res))
        return None
    g["_py_apply"] = _repair_apply
    rule_on[0] = False
    bae.ScanParty()
    assert local_ints["CBM_BAE_INPROG"] == 1
    rule_on[0] = True
    bae.ScanParty()
    assert local_ints["CBM_BAE_NORM"] == 1
    assert local_ints["CBM_BAE_INPROG"] == 0

    # P3: Duplicate resrefs across CHOICES emit only one op171 addition.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    live_rows[:] = [(0, "OTHER")]
    orig_choices = bae["CHOICES"]
    dup_res = spells["MAGIC_MISSILE"]
    bae["CHOICES"] = lua.table_from({
        1: lua.table_from([dup_res]),
        2: lua.table_from([dup_res]),
        3: lua.table_from([spells["FIREBALL"]]),
    })
    assert bae.NormalizeSprite(sp_live)
    assert sum(1 for op, res in applied if op == 171 and res == dup_res) == 1
    bae["CHOICES"] = orig_choices

    # Re-Review #5 P2 #1a: Throwing m_characters:get lookup keeps _initialPartyCheckDone false.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    g["_py_throw_char"] = True
    lua.execute("""
    EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = {
        get = function(self, i)
            if _py_throw_char then error("transient lookup fault") end
            return _py_char(i)
        end
    }
    """)
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else None
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    g["_py_throw_char"] = False
    chars.clear()
    chars[0] = 1
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]

    # Re-Review #5 P2 #1b: After initial scan completes with Hero alone, rejoining an unmarked
    # previously recruited level-7 Baeloth (Identify, Detect Invisibility, Slow) preserves his book!
    rejoined_rows = [
        (0, spells["MAGIC_MISSILE"]),
        (0, spells["SHIELD"]),
        (0, spells["SPOOK"]),
        (0, spells["CHROMATIC_ORB"]),
        (0, spells["IDENTIFY"]),
        (1, spells["MIRROR_IMAGE"]),
        (1, spells["WEB"]),
        (1, spells["DETECT_INVISIBILITY"]),
        (2, spells["FIREBALL"]),
        (2, spells["SLOW"]),
    ]
    g["_py_rejoined_rows"] = lambda: lua.table_from([lua.table_from([l, r]) for l, r in rejoined_rows])
    sp_rejoined = lua.table_from({
        "m_id": 202,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: "BAELOTHP"}),
        "getKnownMageSpellsIterator": lua.eval("""
            function(self, lo, hi)
                local rows = _py_rejoined_rows()
                local i = 0
                return function()
                    i = i + 1
                    local r = rows[i]
                    if not r then return nil end
                    return r[1], 0, r[2]
                end
            end
        """),
    })
    applied.clear()
    local_ints.clear()
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_rejoined if int(idx) == 1 else None)
    g["_py_apply"] = _apply_refill_flags
    bae.ScanParty()
    assert applied == []
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert local_ints.get("CBM_BAE_NORM", 0) == 0

    # Re-Review #5 P2 #2: Per-spell spent casts stay on their own spell (never redistributed!).
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    mm_res, sh_res = spells["MAGIC_MISSILE"], spells["SHIELD"]
    per_spell_entries = [
        lua.table_from({"m_flags": 1, "m_spellId": lua.table_from({"get": lambda self, r=mm_res: r})}),
        lua.table_from({"m_flags": 0, "m_spellId": lua.table_from({"get": lambda self, r=mm_res: r})}),
        lua.table_from({"m_flags": 1, "m_spellId": lua.table_from({"get": lambda self, r=sh_res: r})}),
        lua.table_from({"m_flags": 0, "m_spellId": lua.table_from({"get": lambda self, r=sh_res: r})}),
    ]
    g["_py_iterList"] = lambda lst, fn: [fn(e) for e in lst] if isinstance(lst, list) else None
    per_lists = lua.table_from({"getReference": lambda self, i: per_spell_entries if int(i) == 0 else empty_mem})
    per_rows = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    g["_py_per_rows"] = lambda: lua.table_from([lua.table_from([l, r]) for l, r in per_rows])
    sp_per = lua.table_from({
        "m_id": 303,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_memorizedSpellsLevelMage": lua.table_from({"get": lambda self, i: lvl_infos.get(int(i))}),
        "m_memorizedSpellsMage": per_lists,
        "getKnownMageSpellsIterator": lua.eval("""
            function(self, lo, hi)
                local rows = _py_per_rows()
                local i = 0
                return function()
                    i = i + 1
                    local r = rows[i]
                    if not r then return nil end
                    return r[1], 0, r[2]
                end
            end
        """),
    })
    def _apply_refill_per_spell(sp_, args):
        op, res = int(args["effectID"]), args["res"]
        applied.append((op, res))
        if op == 172:
            per_rows[:] = [(l, r) for l, r in per_rows if r != res]
        elif op == 171:
            per_rows.append((spell_level_of.get(res, 0), res))
            for e in per_spell_entries:
                e["m_flags"] = 1
        return None
    g["_py_apply"] = _apply_refill_per_spell
    assert bae.NormalizeSprite(sp_per)
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 0, 1, 0]

    # Re-Review #6 P2 #1: m_nonPartyCharacters ID failing lookup keeps _initialPartyCheckDone false
    # so a rejoined unmarked level-7 Baeloth (19 spells) keeps all 19 spells.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    nonparty_ids = [505]
    objs_np = {1: p1_obj}
    throw_np = [True]
    g["_py_np_iter"] = lambda lst, fn: [fn(x) for x in nonparty_ids]
    g["_py_obj_np"] = lambda oid: (_ for _ in ()).throw(RuntimeError("boom")) if (throw_np[0] and int(oid) == 505) else objs_np.get(int(oid))
    lua.execute("""
    function EEex_Utility_IterateCPtrList(lst, fn) _py_np_iter(lst, fn) end
    function EEex_GameObject_Get(id) return _py_obj_np(id) end
    EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nonPartyCharacters = { _tag = "np" }
    """)
    np_19_rows = [(0, f"SP1_{i}") for i in range(7)] + [(1, f"SP2_{i}") for i in range(6)] + [(2, f"SP3_{i}") for i in range(6)]
    g["_py_np_rows"] = lambda: lua.table_from([lua.table_from([l, r]) for l, r in np_19_rows])
    sp_np_bae = lua.table_from({
        "m_id": 505,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: "BAELOTHP"}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "getKnownMageSpellsIterator": lua.eval("""
            function(self, lo, hi)
                local rows = _py_np_rows()
                local i = 0
                return function()
                    i = i + 1
                    local r = rows[i]
                    if not r then return nil end
                    return r[1], 0, r[2]
                end
            end
        """),
    })
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else None
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    # Also test returning nil.
    throw_np[0] = False
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    # Now resolve Baeloth and rejoin -> all 19 spells survive untouched.
    objs_np[505] = sp_np_bae
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_np_bae if int(idx) == 1 else None)
    bae.ScanParty()
    assert applied == []
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nonPartyCharacters = nil")
    lua.execute("function EEex_Utility_IterateCPtrList(lst, fn) _py_iterList(lst, fn) end")

    # Re-Review #6 P2 #2: Transient iterator failure during snapshot or clamp preserves [1,0]/[1,0]
    # and never marks CBM_BAE_NORM=1 prematurely.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    iter_calls = [0]
    g["_py_should_fail"] = lambda mode: (iter_calls.__setitem__(0, iter_calls[0] + 1), (mode == 1 and iter_calls[0] == 10) or (mode == 2 and iter_calls[0] == 22))[-1]
    lua.execute("""
    _py_iter_mode = 1
    function EEex_Utility_IterateCPtrList(lst, fn)
        if _py_should_fail(_py_iter_mode) then error("transient lua fault") end
        _py_iterList(lst, fn)
    end
    """)
    g["_py_apply"] = _apply_refill_per_spell
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0
    # Retry past backoff with clamp throwing once -> still unfinalized, keeps pending snapshot!
    game_time[0] += 500
    iter_calls[0] = 0
    g["_py_iter_mode"] = 2
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 1, 1, 1]
    # Final retry past backoff succeeds using preserved [1,0]/[1,0] snapshot!
    game_time[0] += 500
    g["_py_iter_mode"] = 0
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 0, 1, 0]

    # Re-Review #7 P2 #1: nil or throwing m_scriptName on carried sprite fails closed so all 19 spells survive.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    sn_state = ["nil"]
    g["_py_sn_bae"] = lambda: None if sn_state[0] == "nil" else "BAELOTH"
    lua.execute("function _make_sn_obj() return { get = function(self) if _py_sn_throw then error('sn boom') end return _py_sn_bae() end } end")
    sp_np_nil_sn = lua.table_from({
        "m_id": 506,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: "BAELOTHP"}),
        "m_scriptName": lua.eval("_make_sn_obj()"),
        "getKnownMageSpellsIterator": lua.eval("""
            function(self, lo, hi)
                local rows = _py_np_rows()
                local i = 0
                return function()
                    i = i + 1
                    local r = rows[i]
                    if not r then return nil end
                    return r[1], 0, r[2]
                end
            end
        """),
    })
    objs_np[505] = sp_np_nil_sn
    g["_py_sn_throw"] = False
    sn_state[0] = "nil"
    g["_py_np_iter"] = lambda lst, fn: [fn(x) for x in [505]]
    g["_py_obj_np"] = lambda oid: objs_np.get(int(oid))
    lua.execute("""
    function EEex_Utility_IterateCPtrList(lst, fn) _py_np_iter(lst, fn) end
    function EEex_GameObject_Get(id) return _py_obj_np(id) end
    EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nonPartyCharacters = { _tag = "np" }
    """)
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else None
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    # Also throwing m_scriptName on a portrait sprite keeps initial scan open.
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nonPartyCharacters = nil")
    g["_py_sn_throw"] = True
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_np_nil_sn if int(idx) == 1 else None)
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    g["_py_sn_throw"] = False
    sn_state[0] = "ok"
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert applied == []

    # Re-Review #7 P2 #2: Transient Player1 failure and late runId resolution keep _pendingSlotSnap!
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_lastP1Id"] = "1"
    bae["_lastP1Name"] = "Hero"
    bae["_lastRunId"] = None
    bae["_lastGameTime"] = game_time[0]
    g["_py_iterList"] = lambda lst, fn: [fn(e) for e in lst] if isinstance(lst, list) else None
    lua.execute("function EEex_Utility_IterateCPtrList(lst, fn) if _py_should_fail(_py_iter_mode) then error('transient lua fault') end _py_iterList(lst, fn) end")
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    iter_calls[0] = 0
    g["_py_iter_mode"] = 2  # throw on clamp pass
    g["_py_apply"] = _apply_refill_per_spell
    assert not bae.NormalizeSprite(sp_per)
    assert bae["_pendingSlotSnap"]["303"] is not None
    # Simulate transient Player1 m_characters:get(0) throw + late runId resolution.
    g["_py_throw_char"] = True
    lua.execute("""
    EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = {
        get = function(self, i)
            if _py_throw_char then error("p1 lookup fault") end
            return _py_char(i)
        end
    }
    """)
    g["CBRCHM"] = lua.table_from({"_state": lua.table_from({"profile": lua.table_from({"runId": "run-late-1"})}), "IsRuleActive": lambda k: rule_on[0]})
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_per if int(idx) == 1 else None)
    game_time[0] += 50
    bae.ScanParty()
    assert bae["_pendingSlotSnap"]["303"] is not None
    g["_py_throw_char"] = False
    g["_py_iter_mode"] = 0
    game_time[0] += 500
    bae.ScanParty()
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 0, 1, 0]

    # Re-Review #7 P2 #3: getReference(0) returning nil during snapshot or clamp fails closed.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    ref_calls = [0]
    def _nil_ref_snap(self, i):
        if int(i) == 0:
            ref_calls[0] += 1
            if ref_calls[0] == 2:
                return None
            return per_spell_entries
        return empty_mem
    sp_per["m_memorizedSpellsMage"] = lua.table_from({"getReference": _nil_ref_snap})
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0
    # Now nil on clamp (4th call to getReference(0) in this attempt, inside okC2).
    game_time[0] += 500
    ref_calls[0] = 0
    def _nil_ref_clamp(self, i):
        if int(i) == 0:
            ref_calls[0] += 1
            if ref_calls[0] == 4:
                return None
            return per_spell_entries
        return empty_mem
    sp_per["m_memorizedSpellsMage"] = lua.table_from({"getReference": _nil_ref_clamp})
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 1, 1, 1]
    # Final retry succeeds and restores [1,0]/[1,0].
    game_time[0] += 500
    sp_per["m_memorizedSpellsMage"] = per_lists
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 0, 1, 0]

    # Re-Review #8 P2 #1: m_characters:get(1) sprite with nil/throwing m_scriptName keeps scan open.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    chars.clear()
    chars[0] = 1
    chars[1] = 505
    sn_state[0] = "nil"
    g["_py_sn_throw"] = False
    objs_np[505] = sp_np_nil_sn
    lua.execute("function EEex_GameObject_Get(id) return _py_obj_np(id) end")
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else None
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    g["_py_sn_throw"] = True
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    g["_py_sn_throw"] = False
    sn_state[0] = "ok"
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert applied == []

    # Re-Review #8 P2 #2: m_characters=nil with Baeloth in portrait 0 AND nil gameTime keep _pendingSlotSnap!
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_lastP1Id"] = "1"
    bae["_lastP1Name"] = "Hero"
    bae["_lastRunId"] = "run-late-1"
    bae["_lastGameTime"] = game_time[0]
    g["_py_iterList"] = lambda lst, fn: [fn(e) for e in lst] if isinstance(lst, list) else None
    lua.execute("function EEex_Utility_IterateCPtrList(lst, fn) if _py_should_fail(_py_iter_mode) then error('transient lua fault') end _py_iterList(lst, fn) end")
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    iter_calls[0] = 0
    g["_py_iter_mode"] = 2
    assert not bae.NormalizeSprite(sp_per)
    assert bae["_pendingSlotSnap"]["303"] is not None
    # Baeloth in portrait 0 + m_characters = nil (after _sawCharactersApi already true) + nil gameTime.
    g["_py_gt"] = lambda: None
    g["_py_getPortrait"] = lambda idx: sp_per if int(idx) == 0 else None
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = nil")
    bae.ScanParty()
    assert bae["_pendingSlotSnap"]["303"] is not None
    g["_py_gt"] = lambda: game_time[0]
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = { get = function(self, i) return _py_char(i) end }")
    g["_py_iter_mode"] = 0
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 0, 1, 0]

    # Re-Review #8 P2 #3: Missing outer m_memorizedSpellsMage or m_memorizedSpellsLevelMage fails snapshot!
    for missing_field in ("m_memorizedSpellsMage", "m_memorizedSpellsLevelMage"):
        applied.clear()
        local_ints.clear()
        bae["_retryAfterTick"] = lua.table()
        bae["_pendingSlotSnap"] = lua.table()
        for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
            e["m_flags"] = fl
        per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
        saved_tbl = sp_per[missing_field]
        sp_per[missing_field] = None
        assert not bae.NormalizeSprite(sp_per)
        assert local_ints.get("CBM_BAE_NORM", 0) == 0
        assert local_ints.get("CBM_BAE_INPROG", 0) == 0
        sp_per[missing_field] = saved_tbl
        game_time[0] += 500
        assert bae.NormalizeSprite(sp_per)
        assert local_ints.get("CBM_BAE_NORM", 0) == 1
        assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 0, 1, 0]

    # Re-Review #9 P2 #1: Removing m_characters mid-scan while Hero remains visible keeps initial check open
    # so unresolved carried Baeloth keeps all 19 spells.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_sawCharactersApi"] = False
    chars.clear()
    chars[0] = 1
    chars[1] = 505
    objs_np.clear()
    objs_np[1] = p1_obj
    lua.execute("function EEex_GameObject_Get(id) return _py_obj_np(id) end")
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = { get = function(self, i) return _py_char(i) end }")
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else None
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    assert bae["_sawCharactersApi"]
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = nil")
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    objs_np[505] = sp_np_bae
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = { get = function(self, i) return _py_char(i) end }")
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_np_bae if int(idx) == 1 else None)
    bae.ScanParty()
    assert applied == []
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert local_ints.get("CBM_BAE_NORM", 0) == 0

    # Re-Review #9 P2 #2: Before m_characters has ever resolved, Baeloth in portrait 0 does not poison P1 identity,
    # and when m_characters later resolves to Hero, _pendingSlotSnap survives intact.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = True
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_sawCharactersApi"] = False
    bae["_p1Authoritative"] = False
    bae["_lastP1Id"] = None
    bae["_lastP1Name"] = None
    bae["_lastRunId"] = None
    bae["_lastGameTime"] = game_time[0]
    lua.execute("CBRCHM = { IsRuleActive = function(key) return _py_rule(key) end }")
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = nil")
    g["_py_iterList"] = lambda lst, fn: [fn(e) for e in lst] if isinstance(lst, list) else None
    lua.execute("function EEex_Utility_IterateCPtrList(lst, fn) if _py_should_fail(_py_iter_mode) then error('transient lua fault') end _py_iterList(lst, fn) end")
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    iter_calls[0] = 0
    g["_py_iter_mode"] = 2
    g["_py_apply"] = _apply_refill_per_spell
    assert not bae.NormalizeSprite(sp_per)
    assert bae["_pendingSlotSnap"]["303"] is not None
    # Move Baeloth to portrait 0 before m_characters ever resolves.
    g["_py_getPortrait"] = lambda idx: sp_per if int(idx) == 0 else None
    game_time[0] += 20
    bae.ScanParty()
    assert bae["_pendingSlotSnap"]["303"] is not None
    # Swapping two non-Baeloth companions in portrait 0 while m_characters is still nil must not wipe _pendingSlotSnap.
    p3_obj = lua.table_from({"m_id": 3, "m_scriptName": lua.table_from({"get": lambda self: "MINSC"}), "getName": lambda self: "Minsc"})
    g["_py_getPortrait"] = lambda idx: p2_obj if int(idx) == 0 else None
    game_time[0] += 15
    bae.ScanParty()
    g["_py_getPortrait"] = lambda idx: p3_obj if int(idx) == 0 else None
    game_time[0] += 15
    bae.ScanParty()
    assert bae["_pendingSlotSnap"]["303"] is not None
    # Now m_characters appears with Hero -> adopts authoritative Hero without resetting _pendingSlotSnap!
    chars.clear()
    chars[0] = 1
    objs_np[1] = p1_obj
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = { get = function(self, i) return _py_char(i) end }")
    game_time[0] += 20
    bae.ScanParty()
    assert bae["_p1Authoritative"]
    assert bae["_pendingSlotSnap"]["303"] is not None
    g["_py_iter_mode"] = 0
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 0, 1, 0]

    # Re-Review #9 P2 #3: Save+reload after failed post-op171 clamp recovers [1,0]/[1,0] from sprite locals.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    iter_calls[0] = 0
    g["_py_iter_mode"] = 2
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_INPROG", 0) == 1
    assert local_ints.get("CBM_BAE_SNAP", 0) == 1
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 1, 1, 1]
    # Simulate save & reload by clearing all in-memory snapshot/retry tables while keeping sprite locals.
    bae["_pendingSlotSnap"] = lua.table()
    bae["_retryAfterTick"] = lua.table()
    g["_py_iter_mode"] = 0
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0
    assert local_ints.get("CBM_BAE_SNAP", 0) == 0
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 0, 1, 0]

    # Re-Review #10 P1-01: m_characters present before EEex_GameObject_Get exists latches _sawCharactersApi
    # so disappearing m_characters keeps initial scan open and preserves all 19 carried Baeloth spells.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    bae["_sawCharactersApi"] = False
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    chars.clear()
    chars[0] = 1
    chars[1] = 505
    objs_np.clear()
    objs_np[1] = p1_obj
    lua.execute("EEex_GameObject_Get = nil")
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = { get = function(self, i) return _py_char(i) end }")
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else None
    bae.ScanParty()
    assert bae["_sawCharactersApi"]
    assert not bae["_initialPartyCheckDone"]
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = nil")
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    objs_np[505] = sp_np_bae
    lua.execute("function EEex_GameObject_Get(id) return _py_obj_np(id) end")
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_characters = { get = function(self, i) return _py_char(i) end }")
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_np_bae if int(idx) == 1 else None)
    bae.ScanParty()
    assert applied == []
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert local_ints.get("CBM_BAE_NORM", 0) == 0

    # Re-Review #10 P2-01: Single failed CBM_BAE_SNAP read while INPROG=1 aborts without re-snapshotting [1,1,1,1].
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    iter_calls[0] = 0
    g["_py_iter_mode"] = 2
    g["_py_apply"] = _apply_refill_per_spell
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_INPROG", 0) == 1
    assert local_ints.get("CBM_BAE_SNAP", 0) == 1
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 1, 1, 1]
    bae["_pendingSlotSnap"] = lua.table()
    bae["_retryAfterTick"] = lua.table()
    orig_get_local = g["_py_getLocal"]
    fail_snap_once = [True]
    def _fail_snap_get(sp_, k):
        if str(k) == "CBM_BAE_SNAP" and fail_snap_once[0]:
            fail_snap_once[0] = False
            raise RuntimeError("transient snap read error")
        return orig_get_local(sp_, k)
    g["_py_getLocal"] = _fail_snap_get
    g["_py_iter_mode"] = 0
    assert not bae.NormalizeSprite(sp_per)
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 1, 1, 1]
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0
    assert local_ints.get("CBM_BAE_SNAP", 0) == 0
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [1, 0, 1, 0]
    g["_py_getLocal"] = orig_get_local

    # Re-Review #10 P2-02: Setter returning false without persisting SC2 or INPROG runs 0 spell ops.
    for blocked_key in ("CBM_BAE_SC2", "CBM_BAE_INPROG"):
        applied.clear()
        local_ints.clear()
        bae["_retryAfterTick"] = lua.table()
        bae["_pendingSlotSnap"] = lua.table()
        for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
            e["m_flags"] = fl
        per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
        orig_set_local = g["_py_setLocal"]
        def _deny_key_set(sp_, k, v, bk=blocked_key):
            if str(k) == bk:
                return False
            local_ints[k] = int(v)
            return True
        g["_py_setLocal"] = _deny_key_set
        assert not bae.NormalizeSprite(sp_per)
        assert applied == []
        g["_py_setLocal"] = orig_set_local

    # Re-Review #10 P2-03: Thrown CBM_BAE_JOINED write after CBM_BAE_NORM=1 resumes and completes cleanly.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    local_ints["CBM_BAE_NORM"] = 1
    local_ints["CBM_BAE_JOINED"] = 0
    local_ints["CBM_BAE_INPROG"] = 1
    local_ints["CBM_BAE_SNAP"] = 1
    orig_set_local = g["_py_setLocal"]
    fail_joined_once = [True]
    def _throw_joined(sp_, k, v):
        if str(k) == "CBM_BAE_JOINED" and fail_joined_once[0]:
            fail_joined_once[0] = False
            raise RuntimeError("transient joined write error")
        local_ints[k] = int(v)
        return True
    g["_py_setLocal"] = _throw_joined
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_INPROG", 0) == 1
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0
    assert local_ints.get("CBM_BAE_SNAP", 0) == 0
    g["_py_setLocal"] = orig_set_local

    # Re-Review #11 P2-1: Denied CBM_BAE_INPROG=1 after SNAP=1 must NOT cache _pendingSlotSnap;
    # spending casts during retry delay must be preserved instead of restoring old [1,0,1,0].
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    saved_lvl_counts = [int(lvl_infos[i]["m_count"]) for i in (0, 1, 2)]
    lvl_infos[0]["m_count"] = 1
    lvl_infos[1]["m_count"] = 1
    lvl_infos[2]["m_count"] = 0
    per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    orig_set_local = g["_py_setLocal"]
    deny_inprog_once = [True]
    def _deny_inprog_once(sp_, k, v):
        if str(k) == "CBM_BAE_INPROG" and deny_inprog_once[0]:
            deny_inprog_once[0] = False
            return False
        local_ints[k] = int(v)
        return True
    g["_py_setLocal"] = _deny_inprog_once
    g["_py_iter_mode"] = 0
    g["_py_apply"] = _apply_refill_per_spell
    assert not bae.NormalizeSprite(sp_per)
    assert applied == []
    assert bae["_pendingSlotSnap"]["303"] is None
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0
    assert local_ints.get("CBM_BAE_SNAP", 0) == 0
    assert local_ints.get("CBM_BAE_TLVL", 0) == 0
    # Player spends all remaining casts during the 450-tick retry delay.
    for e in per_spell_entries:
        e["m_flags"] = 0
    lvl_infos[0]["m_count"] = 0
    lvl_infos[1]["m_count"] = 0
    lvl_infos[2]["m_count"] = 0
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0
    assert local_ints.get("CBM_BAE_SNAP", 0) == 0
    assert local_ints.get("CBM_BAE_TLVL", 0) == 0
    assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [0, 0, 0, 0]
    g["_py_setLocal"] = orig_set_local

    # Re-Review #11 P2-2: Interrupted duplicate Magic Missile removal at level 7 (INPROG=1, SNAP=1, TLVL=7)
    # must complete recovery even after Baeloth levels up to 8 (preserving a newly learned level-4 spell).
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    lvl_infos[0]["m_count"] = 1
    lvl_infos[1]["m_count"] = 1
    lvl_infos[2]["m_count"] = 0
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows[:] = [(0, mm_res), (0, mm_res), (0, sh_res), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    fail_mm_readd = [True]
    def _apply_dup_fail_readd(sp_, args):
        op_i, res_s = int(args["effectID"]), str(args["res"])
        applied.append((op_i, res_s))
        if op_i == 172:
            per_rows[:] = [(lv, r) for (lv, r) in per_rows if r != res_s]
            return True
        if op_i == 171:
            if res_s == mm_res and fail_mm_readd[0]:
                fail_mm_readd[0] = False
                return False
            lv = 0 if res_s in (mm_res, sh_res, spells["SPOOK"], spells["CHROMATIC_ORB"], spells["BLINDNESS"], spells["IDENTIFY"]) else (
                1 if res_s in (spells["MIRROR_IMAGE"], spells["WEB"], spells["MELF_ACID_ARROW"]) else 2
            )
            per_rows.append((lv, res_s))
            return True
        return True
    g["_py_apply"] = _apply_dup_fail_readd
    g["_py_iter_mode"] = 0
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_INPROG", 0) == 1
    assert local_ints.get("CBM_BAE_SNAP", 0) == 1
    assert local_ints.get("CBM_BAE_TLVL", 0) == 7
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    assert not any(r == mm_res for _, r in per_rows)
    # Baeloth levels up to 8 and picks a level-4 spell before retry timer expires.
    sp_per["m_baseStats"]["m_level1"] = 8
    per_rows.append((3, "SPWI401"))
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0
    assert local_ints.get("CBM_BAE_SNAP", 0) == 0
    assert local_ints.get("CBM_BAE_TLVL", 0) == 0
    assert sum(1 for lv, r in per_rows if lv == 0 and r == mm_res) == 1
    assert any(lv == 3 and r == "SPWI401" for lv, r in per_rows)
    # Re-Review #12 P2-4: CBM_BAE_INPROG=1 persists into local_ints, then its immediate readback throws once.
    # Next retry after +450 ticks recovers cleanly instead of stranding INPROG=1 / SNAP=0 / TLVL=0.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    lvl_infos[0]["m_count"] = 1
    lvl_infos[1]["m_count"] = 1
    lvl_infos[2]["m_count"] = 0
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    orig_get_local = g["_py_getLocal"]
    orig_set_local = g["_py_setLocal"]
    fail_inprog_rb_once = [True]
    inprog_written = [False]
    def _set_persist_then_fail_rb(sp_, k, v):
        local_ints[k] = int(v)
        if str(k) == "CBM_BAE_INPROG" and int(v) == 1 and fail_inprog_rb_once[0]:
            inprog_written[0] = True
        return True
    def _get_fail_inprog_rb(sp_, k):
        if str(k) == "CBM_BAE_INPROG" and inprog_written[0] and fail_inprog_rb_once[0]:
            raise RuntimeError("transient readback error")
        return orig_get_local(sp_, k)
    g["_py_setLocal"] = _set_persist_then_fail_rb
    g["_py_getLocal"] = _get_fail_inprog_rb
    g["_py_iter_mode"] = 0
    g["_py_apply"] = _apply_refill_per_spell
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0 or local_ints.get("CBM_BAE_SNAP", 0) == 1
    assert applied == []
    fail_inprog_rb_once[0] = False
    game_time[0] += 500
    g["_py_setLocal"] = orig_set_local
    g["_py_getLocal"] = orig_get_local
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0
    assert local_ints.get("CBM_BAE_SNAP", 0) == 0
    assert local_ints.get("CBM_BAE_TLVL", 0) == 0
    assert local_ints.get("CBM_BAE_OPS", 0) == 0
    assert local_ints.get("CBM_BAE_REMDONE", 0) == 0

    # Re-Review #12 P2-5: Interrupted Magic Missile normalization at level 6, level up to 7 with 2 non-template
    # spells, fail CBM_BAE_TLVL read once -> 0 spell ops; next retry reads TLVL=6, keeps both new spells, finishes.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    lvl_infos[0]["m_count"] = 1
    lvl_infos[1]["m_count"] = 1
    lvl_infos[2]["m_count"] = 0
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = [(0, mm_res), (0, mm_res), (0, sh_res), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    fail_mm_readd[0] = True
    g["_py_apply"] = _apply_dup_fail_readd
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_INPROG", 0) == 1
    assert local_ints.get("CBM_BAE_TLVL", 0) == 6
    assert local_ints.get("CBM_BAE_OPS", 0) == 1
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows.append((0, "NEWL1SPL"))
    per_rows.append((1, "NEWL2SPL"))
    fail_tlvl_once = [True]
    def _get_fail_tlvl_once(sp_, k):
        if str(k) == "CBM_BAE_TLVL" and fail_tlvl_once[0]:
            fail_tlvl_once[0] = False
            raise RuntimeError("transient tlvl read error")
        return orig_get_local(sp_, k)
    g["_py_getLocal"] = _get_fail_tlvl_once
    applied.clear()
    game_time[0] += 500
    assert not bae.NormalizeSprite(sp_per)
    assert applied == []
    assert any(r == "NEWL1SPL" for _, r in per_rows)
    assert any(r == "NEWL2SPL" for _, r in per_rows)
    g["_py_getLocal"] = orig_get_local
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0
    assert local_ints.get("CBM_BAE_OPS", 0) == 0
    assert local_ints.get("CBM_BAE_REMDONE", 0) == 0
    assert any(r == "NEWL1SPL" for _, r in per_rows)
    assert any(r == "NEWL2SPL" for _, r in per_rows)
    assert sum(1 for lv, r in per_rows if lv == 0 and r == mm_res) == 1

    # Re-Review #12 P2-6: Empty recruitment templates (CBMBAE.TEMPLATES={}) still preserve newly learned
    # level-2 and level-4 player picks during recovery after levelling from 7 to 8.
    lua_empty = lupa.LuaRuntime(unpack_returned_tuples=True)
    ge = lua_empty.globals()
    ge["EEex_Active"] = True
    ge["_py_rule"] = lambda key: key == "BaelothSpellbook"
    e_applied = []
    e_locals = {}
    e_rows = [(0, mm_res), (0, mm_res), (0, sh_res), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    e_fail_mm = [True]
    def _e_apply(sp_, args):
        op_i, res_s = int(args["effectID"]), str(args["res"])
        e_applied.append((op_i, res_s))
        if op_i == 172:
            e_rows[:] = [(lv, r) for (lv, r) in e_rows if r != res_s]
            return True
        if op_i == 171:
            if res_s == mm_res and e_fail_mm[0]:
                e_fail_mm[0] = False
                return False
            lv = 0 if res_s in (mm_res, sh_res, spells["SPOOK"], spells["CHROMATIC_ORB"], spells["BLINDNESS"], spells["IDENTIFY"]) else (
                1 if res_s in (spells["MIRROR_IMAGE"], spells["WEB"], spells["MELF_ACID_ARROW"]) else 2
            )
            e_rows.append((lv, res_s))
            return True
        return True
    e_gt = [1000]
    e_lvls = {0: lua_empty.table_from({"m_count": 1}), 1: lua_empty.table_from({"m_count": 1}), 2: lua_empty.table_from({"m_count": 0})}
    ge["_py_apply"] = _e_apply
    ge["_py_getLocal"] = lambda sp_, k: e_locals.get(k, 0)
    ge["_py_setLocal"] = lambda sp_, k, v: e_locals.__setitem__(k, int(v)) or True
    ge["_py_gt"] = lambda: e_gt[0]
    ge["_py_erows"] = lambda: lua_empty.table_from([lua_empty.table_from([l, r]) for l, r in e_rows])
    lua_empty.execute("""
    EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = { m_worldTime = { m_gameTime = 1000 } } } }
    CBRCHM = { IsRuleActive = function(k) return _py_rule(k) end }
    function EEex_GameObject_ApplyEffect(sp, args) return _py_apply(sp, args) end
    function EEex_Sprite_GetLocalInt(sp, k) return _py_getLocal(sp, k) end
    function EEex_Sprite_SetLocalInt(sp, k, v) return _py_setLocal(sp, k, v) end
    function EEex_Utility_IterateCPtrList(lst, fn) end
    """)
    empty_src = after["OVERRIDE/M_CBMBAE.LUA"].decode("utf-8")
    import re as _re
    empty_src = _re.sub(r"CBMBAE\.TEMPLATES\s*=\s*\{.*?\n\}", "CBMBAE.TEMPLATES = {}", empty_src, flags=_re.S)
    lua_empty.execute(empty_src)
    e_empty_mem = lua_empty.table()
    e_sp = lua_empty.table_from({
        "m_id": 707,
        "m_baseStats": lua_empty.table_from({"m_level1": 7}),
        "m_resref": lua_empty.table_from({"get": lambda self: "BAELOTH"}),
        "m_dialog": lua_empty.table_from({"get": lambda self: "BAELOTH"}),
        "m_scriptName": lua_empty.table_from({"get": lambda self: "BAELOTH"}),
        "m_memorizedSpellsLevelMage": lua_empty.table_from({"get": lambda self, i: e_lvls.get(int(i))}),
        "m_memorizedSpellsMage": lua_empty.table_from({"getReference": lambda self, i: e_empty_mem}),
        "getKnownMageSpellsIterator": lua_empty.eval("""
            function(self, lo, hi)
                local rows = _py_erows()
                local i = 0
                return function()
                    i = i + 1
                    local r = rows[i]
                    if not r then return nil end
                    return r[1], 0, r[2]
                end
            end
        """),
    })
    assert not ge["CBMBAE"].NormalizeSprite(e_sp)
    assert e_locals.get("CBM_BAE_INPROG", 0) == 1
    assert e_locals.get("CBM_BAE_REMDONE", 0) == 1
    e_sp["m_baseStats"]["m_level1"] = 8
    e_rows.append((1, "PLYR2SPL"))
    e_rows.append((3, "PLYR4SPL"))
    ge["EngineGlobals"]["g_pBaldurChitin"]["m_pObjectGame"]["m_worldTime"]["m_gameTime"] = 1600
    assert ge["CBMBAE"].NormalizeSprite(e_sp)
    assert any(lv == 1 and r == "PLYR2SPL" for lv, r in e_rows)
    assert any(lv == 3 and r == "PLYR4SPL" for lv, r in e_rows)
    assert sum(1 for lv, r in e_rows if lv == 0 and r == mm_res) == 1
    assert (172, "PLYR2SPL") not in e_applied
    assert (172, "PLYR4SPL") not in e_applied

    # Re-Review #13 P2-4: Failed CBM_BAE_REMDONE=1 write after level-6 removals + levelling to 7
    # + learning Slow (present only in BAELOT7 template) must keep Slow — both in-memory and after reload.
    for clear_mem_cache in (False, True):
        applied.clear()
        local_ints.clear()
        bae["_retryAfterTick"] = lua.table()
        bae["_pendingSlotSnap"] = lua.table()
        bae["_pendingToRemove"] = lua.table()
        for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
            e["m_flags"] = fl
        lvl_infos[0]["m_count"] = 1
        lvl_infos[1]["m_count"] = 1
        lvl_infos[2]["m_count"] = 0
        sp_per["m_baseStats"]["m_level1"] = 6
        slow_res = spells["SLOW"]
        per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
        orig_set_local = g["_py_setLocal"]
        deny_remdone = [True]
        def _deny_remdone_once(sp_, k, v):
            if str(k) == "CBM_BAE_REMDONE" and int(v) == 1 and deny_remdone[0]:
                deny_remdone[0] = False
                return False
            local_ints[k] = int(v)
            return True
        g["_py_setLocal"] = _deny_remdone_once
        g["_py_iter_mode"] = 0
        g["_py_apply"] = _apply_refill_per_spell
        assert not bae.NormalizeSprite(sp_per)
        assert local_ints.get("CBM_BAE_INPROG", 0) == 1
        assert local_ints.get("CBM_BAE_TLVL", 0) == 6
        assert local_ints.get("CBM_BAE_REMDONE", 0) == 0
        assert not any(r == "EXTRASPL" for _, r in per_rows)
        # Level up to 7 and learn Slow (only in BAELOT7 recruitment template, not BAELOTH).
        sp_per["m_baseStats"]["m_level1"] = 7
        per_rows.append((2, slow_res))
        if clear_mem_cache:
            bae["_pendingToRemove"] = lua.table()
            bae["_pendingSlotSnap"] = lua.table()
        g["_py_setLocal"] = orig_set_local
        game_time[0] += 500
        assert bae.NormalizeSprite(sp_per)
        assert local_ints.get("CBM_BAE_NORM", 0) == 1
        assert any(lv == 2 and r == slow_res for lv, r in per_rows)
        assert (172, slow_res) not in applied

    # Re-Review #13 P2-5: Persisted CBM_BAE_OPS=1 with failed immediate readback + spending all casts
    # during retry delay must NOT restore [1,0,1,0] or [1,1,0] after simulated op171 refill.
    for fail_reset_ops in (False, True):
        applied.clear()
        local_ints.clear()
        bae["_retryAfterTick"] = lua.table()
        bae["_pendingSlotSnap"] = lua.table()
        bae["_pendingToRemove"] = lua.table()
        for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
            e["m_flags"] = fl
        lvl_infos[0]["m_count"] = 1
        lvl_infos[1]["m_count"] = 1
        lvl_infos[2]["m_count"] = 0
        sp_per["m_baseStats"]["m_level1"] = 6
        per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
        orig_get_local = g["_py_getLocal"]
        orig_set_local = g["_py_setLocal"]
        ops_rb_fail = [True]
        ops_written = [False]
        def _persist_ops_then_fail_rb(sp_, k, v):
            if str(k) == "CBM_BAE_OPS" and int(v) == 0 and ops_rb_fail[0] and fail_reset_ops:
                return False
            local_ints[k] = int(v)
            if str(k) == "CBM_BAE_OPS" and int(v) == 1 and ops_rb_fail[0]:
                ops_written[0] = True
            return True
        def _fail_ops_rb(sp_, k):
            if str(k) == "CBM_BAE_OPS" and ops_written[0] and ops_rb_fail[0]:
                raise RuntimeError("transient ops readback error")
            return orig_get_local(sp_, k)
        g["_py_setLocal"] = _persist_ops_then_fail_rb
        g["_py_getLocal"] = _fail_ops_rb
        g["_py_iter_mode"] = 0
        g["_py_apply"] = _apply_refill_per_spell
        assert not bae.NormalizeSprite(sp_per)
        assert applied == []
        for e in per_spell_entries:
            e["m_flags"] = 0
        lvl_infos[0]["m_count"] = 0
        lvl_infos[1]["m_count"] = 0
        lvl_infos[2]["m_count"] = 0
        ops_rb_fail[0] = False
        g["_py_setLocal"] = orig_set_local
        g["_py_getLocal"] = orig_get_local
        game_time[0] += 500
        assert bae.NormalizeSprite(sp_per)
        assert local_ints.get("CBM_BAE_NORM", 0) == 1
        assert [int(e["m_flags"]) & 1 for e in per_spell_entries] == [0, 0, 0, 0]
        assert [int(lvl_infos[i]["m_count"]) for i in (0, 1, 2)] == [0, 0, 0]

    # Re-Review #14 P2-11: Failed CBM_BAE_REMDONE=1 after level-6 removals, level 6->7,
    # learn Haste or Dire Charm (present in BAELOTH's template), then cold-reload -> preserved!
    for spell_key in ("HASTE", "DIRE_CHARM"):
        applied.clear()
        local_ints.clear()
        bae["_retryAfterTick"] = lua.table()
        bae["_pendingSlotSnap"] = lua.table()
        bae["_pendingToRemove"] = lua.table()
        for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
            e["m_flags"] = fl
        lvl_infos[0]["m_count"] = 1
        lvl_infos[1]["m_count"] = 1
        lvl_infos[2]["m_count"] = 0
        sp_per["m_baseStats"]["m_level1"] = 6
        pick_res = spells[spell_key]
        per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
        orig_set_local = g["_py_setLocal"]
        deny_remdone = [True]
        def _deny_remdone_r14(sp_, k, v):
            if str(k) == "CBM_BAE_REMDONE" and int(v) == 1 and deny_remdone[0]:
                deny_remdone[0] = False
                return False
            local_ints[k] = int(v)
            return True
        g["_py_setLocal"] = _deny_remdone_r14
        g["_py_iter_mode"] = 0
        g["_py_apply"] = _apply_refill_per_spell
        assert not bae.NormalizeSprite(sp_per)
        assert local_ints.get("CBM_BAE_INPROG", 0) == 1
        assert local_ints.get("CBM_BAE_REMDONE", 0) == 0
        assert not any(r == "EXTRASPL" for _, r in per_rows)
        # Level up 6 -> 7 and learn Haste or Dire Charm, then simulate cold-reload (clear all in-memory caches).
        sp_per["m_baseStats"]["m_level1"] = 7
        per_rows.append((2, pick_res))
        bae["_pendingToRemove"] = lua.table()
        bae["_pendingSlotSnap"] = lua.table()
        bae["_retryAfterTick"] = lua.table()
        g["_py_setLocal"] = orig_set_local
        applied.clear()
        assert bae.NormalizeSprite(sp_per)
        assert local_ints.get("CBM_BAE_NORM", 0) == 1
        assert any(lv == 2 and r == pick_res for lv, r in per_rows)
        assert (172, pick_res) not in applied

    # Re-Review #15 M01: Partial op172 removes Haste while EXTRASPL fails; Baeloth levels 6->7
    # and learns Haste; retry & cold-reload MUST preserve the newly learned Haste (never re-remove it).
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    for e, fl in zip(per_spell_entries, (1, 0, 1, 0)):
        e["m_flags"] = fl
    lvl_infos[0]["m_count"] = 1
    lvl_infos[1]["m_count"] = 1
    lvl_infos[2]["m_count"] = 0
    sp_per["m_baseStats"]["m_level1"] = 6
    haste_res = spells["HASTE"]
    per_rows[:] = [(0, mm_res), (0, sh_res), (0, "EXTRASPL"), (1, spells["WEB"]), (2, spells["FIREBALL"]), (2, haste_res)]
    block_extra = [True]
    def _apply_partial_m01(sp_, args):
        op_i, r_s = int(args["effectID"]), str(args["res"]).upper()
        applied.append((op_i, r_s))
        if op_i == 172 and r_s == "EXTRASPL" and block_extra[0]:
            return False
        if op_i == 172:
            per_rows[:] = [pair for pair in per_rows if pair[1] != r_s]
        elif op_i == 171:
            per_rows.append((spell_level_of.get(r_s, 0), r_s))
        return None
    g["_py_apply"] = _apply_partial_m01
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_INPROG", 0) == 1
    assert local_ints.get("CBM_BAE_REMDONE", 0) == 0
    assert local_ints.get("CBM_BAE_RSET", 0) == 1
    assert local_ints.get("CBM_BAE_RN", 0) == 1
    assert not any(r == haste_res for _, r in per_rows)
    assert any(r == "EXTRASPL" for _, r in per_rows)
    # Level up 6 -> 7, learn Haste again, cold-reload all in-memory caches, retry.
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows.append((2, haste_res))
    bae["_pendingToRemove"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_retryAfterTick"] = lua.table()
    block_extra[0] = False
    applied.clear()
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_RSET", 0) == 0
    assert local_ints.get("CBM_BAE_RN", 0) == 0
    assert any(lv == 2 and r == haste_res for lv, r in per_rows)
    assert (172, haste_res) not in applied
    assert not any(r == "EXTRASPL" for _, r in per_rows)

    # Re-Review #15 M05: Fresh level-10 template matching BAELOTH's disk spells normalizes cleanly.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    orig_templates = bae["TEMPLATES"]
    orig_tpl_lvls = bae["TEMPLATE_LEVELS"]
    bae["TEMPLATE_LEVELS"] = lua.table_from({"BAELOTH": 10, "BAELOT7": 7})
    bae["TEMPLATES"] = lua.table_from({
        "BAELOTH": lua.table_from([
            lua.table_from([1, mm_res]),
            lua.table_from([1, "EXTRAL10"]),
            lua.table_from([2, spells["WEB"]]),
            lua.table_from([3, spells["FIREBALL"]]),
        ]),
    })
    sp_per["m_baseStats"]["m_level1"] = 10
    per_rows[:] = [(0, mm_res), (0, "EXTRAL10"), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    g["_py_apply"] = _apply_refill_per_spell
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert (172, "EXTRAL10") in applied
    assert not any(r == "EXTRAL10" for _, r in per_rows)
    bae["TEMPLATES"] = orig_templates
    bae["TEMPLATE_LEVELS"] = orig_tpl_lvls

    # Step 1B regressions: P1-07, P1-08, P2-19, P2-20, P2-21
    # P1-07a: Empty remList still writes CBM_BAE_RN=0, CBM_BAE_RSET=1 BEFORE CBM_BAE_INPROG=1.
    applied.clear()
    local_ints.clear()
    write_order = []
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    lvl6_want = [
        (0, spells["MAGIC_MISSILE"]),
        (0, spells["SHIELD"]),
        (0, spells["SPOOK"]),
        (0, spells["CHROMATIC_ORB"]),
        (1, spells["MIRROR_IMAGE"]),
        (1, spells["WEB"]),
        (2, spells["FIREBALL"]),
    ]
    per_rows[:] = list(lvl6_want)
    orig_set_local = g["_py_setLocal"]
    def _record_empty_plan(sp_, k, v):
        key_s = str(k)
        write_order.append((key_s, int(v)))
        if key_s == "CBM_BAE_INPROG" and int(v) == 1:
            assert local_ints.get("CBM_BAE_RSET") == 1
            assert local_ints.get("CBM_BAE_RN") == 0
        local_ints[k] = int(v)
        return True
    g["_py_setLocal"] = _record_empty_plan
    assert bae.NormalizeSprite(sp_per)
    assert ("CBM_BAE_RN", 0) in write_order
    assert ("CBM_BAE_RSET", 1) in write_order
    assert write_order.index(("CBM_BAE_RSET", 1)) < write_order.index(("CBM_BAE_INPROG", 1))
    assert local_ints.get("CBM_BAE_RSET", 0) == 0
    assert local_ints.get("CBM_BAE_RN", 0) == 0
    g["_py_setLocal"] = orig_set_local

    # P1-07b: op172 succeeds for Haste at level 6 (R<i>S=1 persisted), post-removal iterator fails,
    # Baeloth levels 6->7 and learns Haste, cold reload -> retry MUST retire Haste without op172!
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    haste_res = spells["HASTE"]
    per_rows[:] = list(lvl6_want) + [(2, haste_res)]
    iter_hit = [0]
    def _fail_post_rem_iter(mode):
        iter_hit[0] += 1
        return mode == 99 and iter_hit[0] == 2
    g["_py_iter_override"] = _fail_post_rem_iter
    orig_get_rows = g["_py_per_rows"]
    def _rows_with_postrem_fail():
        if iter_hit[0] == 0:
            iter_hit[0] = 1
            return orig_get_rows()
        if iter_hit[0] == 1:
            iter_hit[0] = 2
            raise RuntimeError("post-rem iterator fault")
        return orig_get_rows()
    sp_per["getKnownMageSpellsIterator"] = lua.eval("""
        function(self, lo, hi)
            local rows = _py_per_rows_p107()
            local i = 0
            return function()
                i = i + 1
                local r = rows[i]
                if not r then return nil end
                return r[1], 0, r[2]
            end
        end
    """)
    g["_py_per_rows_p107"] = _rows_with_postrem_fail
    g["_py_apply"] = _apply_refill_per_spell
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_INPROG", 0) == 1
    assert local_ints.get("CBM_BAE_RSET", 0) == 1
    assert local_ints.get("CBM_BAE_R1P", 0) == 1
    assert local_ints.get("CBM_BAE_R1S", 0) == 0
    assert not any(r == haste_res for _, r in per_rows)
    # Level up 6 -> 7, learn Haste, cold reload all in-memory caches.
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows.append((2, haste_res))
    bae["_pendingToRemove"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_retryAfterTick"] = lua.table()
    g["_py_per_rows_p107"] = orig_get_rows
    applied.clear()
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_R1P", 0) == 0
    assert local_ints.get("CBM_BAE_R1S", 0) == 0
    assert local_ints.get("CBM_BAE_RN", 0) == 0
    assert local_ints.get("CBM_BAE_RSET", 0) == 0
    assert any(lv == 2 and r == haste_res for lv, r in per_rows)
    assert (172, haste_res) not in applied

    # P1-07c: Compaction write failure causes removeOk=false and refuses to mark REMDONE=1.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want) + [(2, haste_res)]
    block_compact_rn = [True]
    def _deny_compact_rn(sp_, k, v):
        if str(k) == "CBM_BAE_RN" and int(v) == 0 and local_ints.get("CBM_BAE_INPROG", 0) == 1 and block_compact_rn[0]:
            block_compact_rn[0] = False
            return False
        local_ints[k] = int(v)
        return True
    g["_py_setLocal"] = _deny_compact_rn
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_REMDONE", 0) == 0
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    g["_py_setLocal"] = orig_set_local
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_R1S", 0) == 0

    # P1-07d & P3-1: normVal ~= 0 resume path also clears lingering CBM_BAE_R1S even when RN=0.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    local_ints["CBM_BAE_NORM"] = 1
    local_ints["CBM_BAE_JOINED"] = 1
    local_ints["CBM_BAE_INPROG"] = 0
    local_ints["CBM_BAE_SNAP"] = 0
    local_ints["CBM_BAE_RN"] = 0
    local_ints["CBM_BAE_REND"] = 1
    local_ints["CBM_BAE_RCLEAN"] = 1
    local_ints["CBM_BAE_RSET"] = 0
    local_ints["CBM_BAE_R1S"] = 1
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_R1S", 0) == 0
    assert local_ints.get("CBM_BAE_RN", 0) == 0
    assert local_ints.get("CBM_BAE_REND", 0) == 0
    assert local_ints.get("CBM_BAE_RCLEAN", 0) == 0
    assert local_ints.get("CBM_BAE_RSET", 0) == 0

    # Astra #17 P1-5a: Deny initial INPROG=1 after RSET=1 persisted, level 6->7 and learn Slow -> Slow survives!
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    slow_res = spells["SLOW"]
    per_rows[:] = list(lvl6_want) + [(2, haste_res)]
    deny_inprog_p15 = [True]
    def _deny_inprog_p15(sp_, k, v):
        if str(k) == "CBM_BAE_INPROG" and int(v) == 1 and deny_inprog_p15[0]:
            deny_inprog_p15[0] = False
            return False
        local_ints[k] = int(v)
        return True
    g["_py_setLocal"] = _deny_inprog_p15
    assert not bae.NormalizeSprite(sp_per)
    assert applied == []
    assert local_ints.get("CBM_BAE_RSET", 0) == 1
    assert local_ints.get("CBM_BAE_RTLVL", 0) == 6
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0
    assert local_ints.get("CBM_BAE_SNAP", 0) == 0
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows.append((2, slow_res))
    g["_py_setLocal"] = orig_set_local
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert any(lv == 2 and r == slow_res for lv, r in per_rows)
    assert (172, slow_res) not in applied

    # Astra #17 P1-5b: Failed CBM_BAE_RSET read on retry after Haste removed & relearned fails soft (0 spell ops).
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want) + [(2, haste_res)]
    iter_hit[0] = 0
    g["_py_per_rows_p107"] = _rows_with_postrem_fail
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_INPROG", 0) == 1
    assert local_ints.get("CBM_BAE_R1P", 0) == 1
    assert local_ints.get("CBM_BAE_R1S", 0) == 0
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows.append((2, haste_res))
    bae["_pendingToRemove"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_retryAfterTick"] = lua.table()
    g["_py_per_rows_p107"] = orig_get_rows
    orig_get_local = g["_py_getLocal"]
    fail_rset_once = [True]
    def _fail_rset_get(sp_, k):
        if str(k) == "CBM_BAE_RSET" and fail_rset_once[0]:
            fail_rset_once[0] = False
            raise RuntimeError("transient rset read fault")
        return orig_get_local(sp_, k)
    g["_py_getLocal"] = _fail_rset_get
    applied.clear()
    assert not bae.NormalizeSprite(sp_per)
    assert applied == []
    assert any(lv == 2 and r == haste_res for lv, r in per_rows)
    g["_py_getLocal"] = orig_get_local
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert any(lv == 2 and r == haste_res for lv, r in per_rows)
    assert (172, haste_res) not in applied

    # Astra #17 P1-6: Throwing m_dialog:get() fails soft instead of wiping returning companion's Slow.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows[:] = list(rejoined_rows)
    throw_dlg = [True]
    g["_py_dlg_p16"] = lambda: (_ for _ in ()).throw(RuntimeError("dialog boom")) if throw_dlg[0] else "BAELOTHP"
    sp_per["m_dialog"] = lua.table_from({"get": lambda self: g["_py_dlg_p16"]()})
    assert not bae.NormalizeSprite(sp_per)
    assert applied == []
    assert any(lv == 2 and r == slow_res for lv, r in per_rows)
    throw_dlg[0] = False
    game_time[0] += 500
    assert not bae.NormalizeSprite(sp_per)
    assert applied == []
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    sp_per["m_dialog"] = lua.table_from({"get": lambda self: "BAELOTH"})

    # Astra #17 P2-13: Slot 1 (HASTE="SPWI362") issued, slot 2 ("ZZZEXTRA") failed, deny R1S=0 after RSET=1,
    # level 6->7 and relearn Haste -> Haste survives and ZZZEXTRA is still removed!
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want) + [(0, "ZZZEXTRA"), (2, haste_res)]
    block_extra_p213 = [True]
    def _apply_p213(sp_, args):
        op_i, r_s = int(args["effectID"]), str(args["res"]).upper()
        applied.append((op_i, r_s))
        if op_i == 172 and r_s == "ZZZEXTRA" and block_extra_p213[0]:
            return False
        if op_i == 172:
            per_rows[:] = [pair for pair in per_rows if pair[1] != r_s]
        elif op_i == 171:
            per_rows.append((spell_level_of.get(r_s, 0), r_s))
        return None
    def _deny_r1s_zero(sp_, k, v):
        if str(k) == "CBM_BAE_R1S" and int(v) == 0 and local_ints.get("CBM_BAE_RSET", 0) == 1:
            return False
        local_ints[k] = int(v)
        return True
    g["_py_apply"] = _apply_p213
    g["_py_setLocal"] = _deny_r1s_zero
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_R1S", 0) == 1
    assert local_ints.get("CBM_BAE_R1X", 0) == 1
    assert local_ints.get("CBM_BAE_R2S", 0) == 0
    assert local_ints.get("CBM_BAE_R2X", 0) == 0
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows.append((2, haste_res))
    block_extra_p213[0] = False
    g["_py_setLocal"] = orig_set_local
    bae["_pendingToRemove"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_retryAfterTick"] = lua.table()
    applied.clear()
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert any(lv == 2 and r == haste_res for lv, r in per_rows)
    assert (172, haste_res) not in applied
    assert (172, "ZZZEXTRA") in applied
    assert not any(r == "ZZZEXTRA" for _, r in per_rows)
    g["_py_apply"] = _apply_refill_per_spell

    # Astra #17 P2-14: Throwing m_resref:get() is NOT admitted as owned Baeloth.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    bae["_retryAfterTick"] = lua.table()
    sp_throw_rr = lua.table_from({
        "m_id": 889,
        "m_resref": lua.table_from({"get": lambda self: (_ for _ in ()).throw(RuntimeError("resref boom"))}),
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "getKnownMageSpellsIterator": sp_per["getKnownMageSpellsIterator"],
    })
    chars.clear()
    chars[0] = 1
    chars[1] = 889
    objs_np[1] = p1_obj
    objs_np[889] = sp_throw_rr
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_throw_rr if int(idx) == 1 else None)
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    assert not bae.NormalizeSprite(sp_throw_rr)
    assert applied == []
    assert local_ints == {}

    # Astra #17 P2-15: Fresh non-party BAELOTH at game_time=0 with 1 extra spell is NOT marked JOINED.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    saved_gt_p215 = game_time[0]
    game_time[0] = 0
    bae["_lastGameTime"] = 0
    chars.clear()
    chars[0] = 1
    objs_np[1] = p1_obj
    objs_np[303] = sp_per
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want) + [(0, "EXTRASPL")]
    g["_py_np_iter"] = lambda lst, fn: [fn(x) for x in [303]]
    g["_py_obj_np"] = lambda oid: objs_np.get(int(oid))
    lua.execute("function EEex_Utility_IterateCPtrList(lst, fn) _py_np_iter(lst, fn) end")
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nonPartyCharacters = { _tag = 'np' }")
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else None
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    assert local_ints.get("CBM_BAE_JOINED", 0) == 0
    lua.execute("function EEex_Utility_IterateCPtrList(lst, fn) _py_iterList(lst, fn) end")
    assert bae.NormalizeSprite(sp_per)
    assert (172, "EXTRASPL") in applied
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nonPartyCharacters = nil")
    game_time[0] = saved_gt_p215
    bae["_lastGameTime"] = saved_gt_p215

    # P1-08: _checkOneSpriteCarried returns false when _readKnownSpells fails on carried Baeloth.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    bae["_retryAfterTick"] = lua.table()
    chars.clear()
    chars[0] = 1
    chars[1] = 303
    objs_np[1] = p1_obj
    objs_np[303] = sp_per
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows[:] = list(lvl6_want) + [(3, "SPWI401")]
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_per if int(idx) == 1 else None)
    def _throw_rows():
        raise RuntimeError("known-spells iterator fault")
    g["_py_per_rows_p107"] = _throw_rows
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    g["_py_per_rows_p107"] = orig_get_rows
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert applied == []

    # P2-19: Wizard spell at level 4 (0-based 3) is removed via op172 on fresh level-6/7 Baeloth,
    # and post-add verification fails if a spell lands at the wrong spell level.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows[:] = list(lvl6_want) + [(3, "SPWI401")]
    assert bae.NormalizeSprite(sp_per)
    assert (172, "SPWI401") in applied
    assert not any(r == "SPWI401" for _, r in per_rows)
    # Wrong-level post-add check: Haste added at level 0 instead of 2 fails normalization,
    # and retry re-issues op171 when the spell is missing at the expected level (P2-16).
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    per_rows[:] = list(lvl6_want)
    def _apply_wrong_level(sp_, args):
        op_i, r_s = int(args["effectID"]), str(args["res"])
        applied.append((op_i, r_s))
        if op_i == 172:
            per_rows[:] = [(lv, r) for lv, r in per_rows if r != r_s]
        elif op_i == 171:
            per_rows.append((0, r_s))  # wrong level for level-2/3 spells!
        return True
    g["_py_apply"] = _apply_wrong_level
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    assert local_ints.get("CBM_BAE_INPROG", 0) == 1
    applied.clear()
    g["_py_apply"] = _apply_refill_per_spell
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert (171, spells["HASTE"]) in applied
    assert any(lv == 2 and r == spells["HASTE"] for lv, r in per_rows)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_INPROG", 0) == 0

    # P2-20: Unrelated BAELOTX sharing script name "BAELOTH" is ignored completely.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    bae["_retryAfterTick"] = lua.table()
    sp_other = lua.table_from({
        "m_id": 888,
        "m_resref": lua.table_from({"get": lambda self: "BAELOTX"}),
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "getKnownMageSpellsIterator": sp_per["getKnownMageSpellsIterator"],
    })
    chars.clear()
    chars[0] = 1
    chars[1] = 888
    objs_np[1] = p1_obj
    objs_np[888] = sp_other
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_other if int(idx) == 1 else None)
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    assert not bae.NormalizeSprite(sp_other)
    assert applied == []
    assert local_ints == {}

    # P2-21a: Unmarked level-7 Baeloth with NO recruitment state & non-preset spells joining
    # after _initialPartyCheckDone == true IS normalized (We Overwrite, no shape guess).
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = True
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows[:] = list(rejoined_rows)
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert (172, spells["SLOW"]) in applied
    assert (171, spells["HASTE"]) in applied

    # P2-21b & P1-08: Live EEex_Resource_Demand CRE V1.0 at level 10 with a level-4 spell
    # sets maxTplLvl=10 (normalizes non-matching level-10 Baeloth) and supports level 1..9 matching.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    live_cre_10 = bytearray(0x2D4)
    live_cre_10[:8] = b"CRE V1.0"
    live_cre_10[0x234] = 10
    ks_blob = known(mm_res, 0) + known("SPWI401", 3)
    struct.pack_into("<II", live_cre_10, 0x2A0, 0x2D4, 2)
    live_cre_10.extend(ks_blob)
    g["_py_demand_cre"] = lambda res, ext: bytes(live_cre_10) if str(ext).upper() == "CRE" and str(res).upper() == "BAELOTH" else None
    lua.execute("function EEex_Resource_Demand(res, ext) return _py_demand_cre(res, ext) end")
    sp_per["m_baseStats"]["m_level1"] = 10
    per_rows[:] = [(0, mm_res), (0, "EXTRAL10"), (3, "SPWI401")]
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert (172, "SPWI401") in applied
    assert (172, "EXTRAL10") in applied
    lua.execute("EEex_Resource_Demand = nil")

    # Astra #18 P1-4: Cold reload with save-baked *AELOTH resref and new m_id recovers INPROG=1;
    # unrelated *AELOTH with no persisted state and non-Baeloth dialog is ignored.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows[:] = [(0, mm_res), (0, mm_res), (0, sh_res), (1, spells["WEB"]), (2, spells["FIREBALL"])]
    fail_mm_readd[0] = True
    g["_py_apply"] = _apply_dup_fail_readd
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_INPROG", 0) == 1
    assert not any(r == mm_res for _, r in per_rows)
    sp_baked = lua.table_from({
        "m_id": 9991,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "*AELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_memorizedSpellsLevelMage": sp_per["m_memorizedSpellsLevelMage"],
        "m_memorizedSpellsMage": sp_per["m_memorizedSpellsMage"],
        "getKnownMageSpellsIterator": sp_per["getKnownMageSpellsIterator"],
    })
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    applied.clear()
    assert bae.NormalizeSprite(sp_baked)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert any(lv == 0 and r == mm_res for lv, r in per_rows)
    # Negative control: *AELOTH without persisted state and with unrelated dialog is ignored.
    applied.clear()
    local_ints.clear()
    sp_baked_unowned = lua.table_from({
        "m_id": 9992,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "*AELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: "OTHERDLG"}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "getKnownMageSpellsIterator": sp_per["getKnownMageSpellsIterator"],
    })
    assert not bae.NormalizeSprite(sp_baked_unowned)
    assert applied == []
    assert local_ints == {}

    # Astra #18 P2-identity: (a) actor missing both m_resref and resref is rejected;
    # (b) returning actor whose m_dialog:get() returns nil defers without wiping Slow.
    applied.clear()
    local_ints.clear()
    sp_no_rr = lua.table_from({
        "m_id": 9993,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_dialog": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "getKnownMageSpellsIterator": sp_per["getKnownMageSpellsIterator"],
    })
    assert not bae.NormalizeSprite(sp_no_rr)
    assert applied == []
    assert local_ints == {}
    per_rows[:] = list(rejoined_rows)
    sp_nil_dlg = lua.table_from({
        "m_id": 9994,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: None}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_memorizedSpellsLevelMage": sp_per["m_memorizedSpellsLevelMage"],
        "m_memorizedSpellsMage": sp_per["m_memorizedSpellsMage"],
        "getKnownMageSpellsIterator": sp_per["getKnownMageSpellsIterator"],
    })
    assert not bae.NormalizeSprite(sp_nil_dlg)
    assert applied == []
    assert any(lv == 2 and r == slow_res for lv, r in per_rows)

    # Astra #18 P1-5 & Astra #19 P2-9: Deny final CBM_BAE_RSET=1 write after RTLVL=6, R1..REND, RCLEAN persist
    # with an unwanted ready EXTRA spell; level 6->7 and learn Slow -> retry reconciles EXTRA (removed AND
    # ready bit cleared), keeps Slow, and completes with NORM=1.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    extra_mem_entry = lua.table_from({"m_flags": 3, "m_spellId": lua.table_from({"get": lambda self: "EXTRASPL"})})
    extra_mem_list = list(per_spell_entries) + [extra_mem_entry]
    sp_per["m_memorizedSpellsMage"] = lua.table_from({
        "getReference": lambda self, i: extra_mem_list if int(i) == 0 else empty_mem
    })
    per_rows[:] = list(lvl6_want) + [(0, "EXTRASPL"), (2, haste_res)]
    deny_rset_p18 = [True]
    def _deny_rset_p18(sp_, k, v):
        if str(k) == "CBM_BAE_RSET" and int(v) == 1 and deny_rset_p18[0]:
            deny_rset_p18[0] = False
            return False
        local_ints[k] = int(v)
        return True
    g["_py_setLocal"] = _deny_rset_p18
    g["_py_apply"] = _apply_refill_per_spell
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_RSET", 0) == 0
    assert local_ints.get("CBM_BAE_RTLVL", 0) == 6
    assert local_ints.get("CBM_BAE_RCLEAN", 0) == 1
    assert local_ints.get("CBM_BAE_REND", 0) == 2
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows.append((2, slow_res))
    g["_py_setLocal"] = orig_set_local
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_RTLVL", 0) == 0
    assert local_ints.get("CBM_BAE_RCLEAN", 0) == 0
    assert any(lv == 2 and r == slow_res for lv, r in per_rows)
    assert (172, slow_res) not in applied
    assert not any(r == "EXTRASPL" for _, r in per_rows)
    assert (172, "EXTRASPL") in applied
    assert (int(extra_mem_entry["m_flags"]) & 1) == 0
    sp_per["m_memorizedSpellsMage"] = per_lists

    # Astra #18 P1-6a: op172 removes Haste, deny R1S=1 AND fail immediate verification iterator (R1P=1 persists);
    # level 6->7 and relearn Haste -> retry retires Haste without re-issuing op172!
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want) + [(2, haste_res)]
    iter_hit[0] = 0
    g["_py_per_rows_p107"] = _rows_with_postrem_fail
    def _deny_r1s_one(sp_, k, v):
        if str(k) == "CBM_BAE_R1S" and int(v) == 1:
            return False
        local_ints[k] = int(v)
        return True
    g["_py_setLocal"] = _deny_r1s_one
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_R1P", 0) == 1
    assert local_ints.get("CBM_BAE_R1S", 0) == 0
    assert not any(r == haste_res for _, r in per_rows)
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows.append((2, haste_res))
    g["_py_setLocal"] = orig_set_local
    g["_py_per_rows_p107"] = orig_get_rows
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    applied.clear()
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_R1P", 0) == 0
    assert any(lv == 2 and r == haste_res for lv, r in per_rows)
    assert (172, haste_res) not in applied

    # Astra #18 P1-6b: No-op op172 returning nil (spell count unchanged) clears R1P=0, leaves R1S=0, retries op172.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want) + [(2, haste_res)]
    noop_172 = [True]
    def _apply_noop_haste(sp_, args):
        op_i, r_s = int(args["effectID"]), str(args["res"]).upper()
        applied.append((op_i, r_s))
        if op_i == 172 and r_s == haste_res and noop_172[0]:
            noop_172[0] = False
            return None
        if op_i == 172:
            per_rows[:] = [pair for pair in per_rows if pair[1] != r_s]
        elif op_i == 171:
            per_rows.append((spell_level_of.get(r_s, 0), r_s))
        return None
    g["_py_apply"] = _apply_noop_haste
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_R1P", 0) == 0
    assert local_ints.get("CBM_BAE_R1S", 0) == 0
    assert any(r == haste_res for _, r in per_rows)
    sp_per["m_baseStats"]["m_level1"] = 7
    applied.clear()
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert (172, haste_res) in applied
    assert not any(r == haste_res for _, r in per_rows)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1

    # Astra #18 P2-removal-verification: Ready orphan memorized spell missing from known spells is cleared.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want)
    orphan_entry = lua.table_from({"m_flags": 1, "m_spellId": lua.table_from({"get": lambda self: "SPWI199"})})
    orphan_list = [orphan_entry]
    sp_per["m_memorizedSpellsMage"] = lua.table_from({
        "getReference": lambda self, i: per_spell_entries if int(i) == 0 else (orphan_list if int(i) == 1 else empty_mem)
    })
    g["_py_iterList"] = lambda lst, fn: [fn(e) for e in lst] if isinstance(lst, list) else None
    g["_py_apply"] = _apply_refill_per_spell
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert (int(orphan_entry["m_flags"]) & 1) == 0
    sp_per["m_memorizedSpellsMage"] = per_lists
    g["_py_iterList"] = lambda lst, fn: [fn(e) for e in lst] if isinstance(lst, list) else None

    # Astra #18 P2-nonparty-time: Fresh unmarked non-party Baeloth at game_time=31 is NOT marked JOINED.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    saved_gt_p18 = game_time[0]
    game_time[0] = 31
    bae["_lastGameTime"] = 31
    chars.clear()
    chars[0] = 1
    objs_np[1] = p1_obj
    objs_np[303] = sp_per
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want) + [(0, "EXTRASPL")]
    g["_py_np_iter"] = lambda lst, fn: [fn(x) for x in [303]]
    g["_py_obj_np"] = lambda oid: objs_np.get(int(oid))
    lua.execute("function EEex_Utility_IterateCPtrList(lst, fn) _py_np_iter(lst, fn) end")
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nonPartyCharacters = { _tag = 'np' }")
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else None
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    assert local_ints.get("CBM_BAE_JOINED", 0) == 0
    lua.execute("function EEex_Utility_IterateCPtrList(lst, fn) _py_iterList(lst, fn) end")
    assert bae.NormalizeSprite(sp_per)
    assert (172, "EXTRASPL") in applied
    lua.execute("EngineGlobals.g_pBaldurChitin.m_pObjectGame.m_nonPartyCharacters = nil")
    game_time[0] = saved_gt_p18
    bae["_lastGameTime"] = saved_gt_p18

    # Astra #18 P2-wrong-level-op171-duplicates: Haste lands at level 0 three times, then level 2 on attempt 4;
    # final book has EXACTLY 1 Haste at level 2 and 0 at wrong levels. Also verify nil-returning no-op cleanup op172!
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows[:] = list(lvl6_want)
    wrong_haste_left = [3]
    noop_clean_once = [True]
    def _apply_wrong_three_times(sp_, args):
        op_i, r_s = int(args["effectID"]), str(args["res"]).upper()
        applied.append((op_i, r_s))
        if op_i == 172:
            if r_s == haste_res and noop_clean_once[0] and wrong_haste_left[0] == 1:
                noop_clean_once[0] = False
                return None  # no-op cleanup must NOT re-add a duplicate!
            per_rows[:] = [(lv, r) for lv, r in per_rows if r != r_s]
        elif op_i == 171:
            if r_s == haste_res and wrong_haste_left[0] > 0:
                wrong_haste_left[0] -= 1
                per_rows.append((0, r_s))
            else:
                per_rows.append((spell_level_of.get(r_s, 0), r_s))
        return None
    g["_py_apply"] = _apply_wrong_three_times
    assert not bae.NormalizeSprite(sp_per)
    for _ in range(3):
        game_time[0] += 500
        assert not bae.NormalizeSprite(sp_per)
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert [(lv, r) for lv, r in per_rows if r == haste_res] == [(2, haste_res)]

    # Astra #18 P2-slot-clamp-on-levelup: Capture slot count 2, interrupt, level up 6->8 (slots become 4),
    # retry -> final clamp preserves 4 (does NOT strip back to 2).
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    lvl_infos[0]["m_count"] = 2
    lvl_infos[1]["m_count"] = 2
    lvl_infos[2]["m_count"] = 2
    per_rows[:] = list(lvl6_want) + [(0, "EXTRASPL")]
    block_extra_slvl = [True]
    def _apply_block_slvl(sp_, args):
        op_i, r_s = int(args["effectID"]), str(args["res"]).upper()
        applied.append((op_i, r_s))
        if op_i == 172 and r_s == "EXTRASPL" and block_extra_slvl[0]:
            block_extra_slvl[0] = False
            return False
        if op_i == 172:
            per_rows[:] = [(lv, r) for lv, r in per_rows if r != r_s]
        elif op_i == 171:
            per_rows.append((spell_level_of.get(r_s, 0), r_s))
        return None
    g["_py_apply"] = _apply_block_slvl
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_SLVL", 0) == 6
    sp_per["m_baseStats"]["m_level1"] = 8
    lvl_infos[0]["m_count"] = 4
    lvl_infos[1]["m_count"] = 4
    lvl_infos[2]["m_count"] = 4
    game_time[0] += 500
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert local_ints.get("CBM_BAE_SLVL", 0) == 0
    assert [int(lvl_infos[i]["m_count"]) for i in (0, 1, 2)] == [4, 4, 4]

    sp_per["m_baseStats"]["m_level1"] = 6
    for i, c in enumerate(saved_lvl_counts):
        lvl_infos[i]["m_count"] = c
    g["_py_apply"] = _apply_refill_per_spell

    # Astra #19 P1-3: Delayed m_dialog availability on carried *AELOTH defers initial protection scan
    # at tick 100 and marks JOINED=1 once dialogue resolves at tick 600, preserving Haste and Slow.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    saved_gt_p19 = game_time[0]
    dlg_p19 = [None]
    g["_py_dlg_p19"] = lambda: dlg_p19[0]
    per_rows[:] = list(lvl6_want) + [(2, haste_res), (2, slow_res)]
    sp_baked_p19 = lua.table_from({
        "m_id": 9903,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "*AELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: g["_py_dlg_p19"]()}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_memorizedSpellsLevelMage": sp_per["m_memorizedSpellsLevelMage"],
        "m_memorizedSpellsMage": sp_per["m_memorizedSpellsMage"],
        "getKnownMageSpellsIterator": sp_per["getKnownMageSpellsIterator"],
    })
    chars.clear()
    chars[0] = 1
    chars[1] = 9903
    objs_np[1] = p1_obj
    objs_np[9903] = sp_baked_p19
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_baked_p19 if int(idx) == 1 else None)
    game_time[0] = 100
    bae["_lastGameTime"] = 100
    bae.ScanParty()
    assert not bae["_initialPartyCheckDone"]
    assert local_ints.get("CBM_BAE_JOINED", 0) == 0
    assert applied == []
    dlg_p19[0] = "BAELOTH"
    game_time[0] = 600
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    assert local_ints.get("CBM_BAE_JOINED", 0) == 1
    assert local_ints.get("CBM_BAE_NORM", 0) == 0
    assert applied == []
    assert any(lv == 2 and r == haste_res for lv, r in per_rows)
    assert any(lv == 2 and r == slow_res for lv, r in per_rows)
    game_time[0] = saved_gt_p19
    bae["_lastGameTime"] = saved_gt_p19

    # Astra #19 P1-4a: Failing RTLVL write during _savePendingRemovalsToLocals prevents REND/RN/RCLEAN
    # from persisting; leveling 6->7 and learning Slow preserves Slow on retry.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want) + [(2, haste_res)]
    deny_rtlvl_p19 = [True]
    def _deny_rtlvl_p19(sp_, k, v):
        if str(k) == "CBM_BAE_RTLVL" and int(v) > 0 and deny_rtlvl_p19[0]:
            deny_rtlvl_p19[0] = False
            return False
        local_ints[k] = int(v)
        return True
    g["_py_setLocal"] = _deny_rtlvl_p19
    g["_py_apply"] = _apply_refill_per_spell
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_RTLVL", 0) == 0
    assert local_ints.get("CBM_BAE_REND", 0) == 0
    assert local_ints.get("CBM_BAE_RCLEAN", 0) == 0
    assert local_ints.get("CBM_BAE_RN", 0) == 0
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows.append((2, slow_res))
    g["_py_setLocal"] = orig_set_local
    sp_per_reload = lua.table_from({
        "m_id": 9904,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_dialog": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
        "m_memorizedSpellsLevelMage": sp_per["m_memorizedSpellsLevelMage"],
        "m_memorizedSpellsMage": sp_per["m_memorizedSpellsMage"],
        "getKnownMageSpellsIterator": sp_per["getKnownMageSpellsIterator"],
    })
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    applied.clear()
    assert bae.NormalizeSprite(sp_per_reload)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert any(lv == 2 and r == slow_res for lv, r in per_rows)
    assert (172, slow_res) not in applied

    # Astra #19 P1-4b: Pre-existing partial plan with REND=1, RN=1, RCLEAN=1, RSET=0, RTLVL=0:
    # (1) with TLVL=6 recovers level-6 target and keeps newly learned level-7 Slow;
    # (2) with TLVL=0 too defers cleanly with 0 spell ops and preserves Slow.
    def _pack_half(s4):
        acc, mult = 0, 1
        for i in range(4):
            b = ord(s4[i]) if i < len(s4) else 0
            acc += b * mult
            mult *= 128
        return acc
    def _seed_partial_plan(res_str, tlvl_val):
        local_ints.clear()
        rs = res_str.upper()[:8]
        local_ints["CBM_BAE_R1A"] = _pack_half(rs[:4]) + 1
        local_ints["CBM_BAE_R1B"] = _pack_half(rs[4:8]) + 1
        local_ints["CBM_BAE_RD1"] = 0
        local_ints["CBM_BAE_R1S"] = 0
        local_ints["CBM_BAE_R1P"] = 0
        local_ints["CBM_BAE_R1O"] = 0
        local_ints["CBM_BAE_R1X"] = 0
        local_ints["CBM_BAE_REND"] = 1
        local_ints["CBM_BAE_RN"] = 1
        local_ints["CBM_BAE_RCLEAN"] = 1
        local_ints["CBM_BAE_RSET"] = 0
        local_ints["CBM_BAE_RTLVL"] = 0
        if tlvl_val > 0:
            local_ints["CBM_BAE_TLVL"] = tlvl_val
    # Case (1): TLVL=6 recovers target level 6, removes Haste, keeps Slow.
    applied.clear()
    _seed_partial_plan(haste_res, 6)
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    per_rows[:] = list(lvl6_want) + [(2, haste_res), (2, slow_res)]
    sp_per_reload["m_baseStats"]["m_level1"] = 7
    assert bae.NormalizeSprite(sp_per_reload)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert any(lv == 2 and r == slow_res for lv, r in per_rows)
    assert (172, slow_res) not in applied
    assert (172, haste_res) in applied
    # Case (2): TLVL=0 defers with 0 ops and leaves plan + Slow intact.
    applied.clear()
    _seed_partial_plan(haste_res, 0)
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    per_rows[:] = list(lvl6_want) + [(2, haste_res), (2, slow_res)]
    assert not bae.NormalizeSprite(sp_per_reload)
    assert applied == []
    assert any(lv == 2 and r == slow_res for lv, r in per_rows)
    assert local_ints.get("CBM_BAE_RCLEAN", 0) == 1
    assert local_ints.get("CBM_BAE_REND", 0) == 1

    # Astra #19 P1-5: Memorized-only Slow orphan at level 6 with complete plan persisted & INPROG=1 failing;
    # player levels 6->7, legitimately learns Slow, reloads -> op172:SLOW MUST NOT run and Slow stays ready!
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want)
    slow_orphan = lua.table_from({"m_flags": 3, "m_spellId": lua.table_from({"get": lambda self: slow_res})})
    slow_mem_l3 = [slow_orphan]
    sp_per["m_memorizedSpellsMage"] = lua.table_from({
        "getReference": lambda self, i: per_spell_entries if int(i) == 0 else (slow_mem_l3 if int(i) == 2 else empty_mem)
    })
    deny_inprog_p19 = [True]
    def _deny_inprog_p19(sp_, k, v):
        if str(k) == "CBM_BAE_INPROG" and int(v) == 1 and deny_inprog_p19[0]:
            deny_inprog_p19[0] = False
            return False
        local_ints[k] = int(v)
        return True
    g["_py_setLocal"] = _deny_inprog_p19
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_RSET", 0) == 1
    assert local_ints.get("CBM_BAE_R1O", 0) == 4  # bit for spell level 3 (2^(3-1))
    assert applied == []
    sp_per_reload["m_memorizedSpellsMage"] = sp_per["m_memorizedSpellsMage"]
    sp_per_reload["m_baseStats"]["m_level1"] = 7
    per_rows.append((2, slow_res))
    g["_py_setLocal"] = orig_set_local
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    applied.clear()
    assert bae.NormalizeSprite(sp_per_reload)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert (172, slow_res) not in applied
    assert any(lv == 2 and r == slow_res for lv, r in per_rows)
    assert int(slow_orphan["m_flags"]) == 3
    sp_per["m_memorizedSpellsMage"] = per_lists
    sp_per_reload["m_memorizedSpellsMage"] = per_lists

    # Astra #19 P2-10: Haste removed with R1P=1 persisted (immediate verification failed), then player levels
    # 6->7 and relearns Haste with memorized m_flags=3 -> retry retires Haste AND preserves m_flags=3!
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want) + [(2, haste_res)]
    haste_mem = lua.table_from({"m_flags": 3, "m_spellId": lua.table_from({"get": lambda self: haste_res})})
    haste_mem_l3 = [haste_mem]
    sp_per["m_memorizedSpellsMage"] = lua.table_from({
        "getReference": lambda self, i: per_spell_entries if int(i) == 0 else (haste_mem_l3 if int(i) == 2 else empty_mem)
    })
    iter_hit[0] = 0
    g["_py_per_rows_p107"] = _rows_with_postrem_fail
    assert not bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_R1P", 0) == 1
    assert not any(r == haste_res for _, r in per_rows)
    sp_per["m_baseStats"]["m_level1"] = 7
    per_rows.append((2, haste_res))
    haste_mem["m_flags"] = 3
    g["_py_per_rows_p107"] = orig_get_rows
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    applied.clear()
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert (172, haste_res) not in applied
    assert any(lv == 2 and r == haste_res for lv, r in per_rows)
    assert int(haste_mem["m_flags"]) == 3
    sp_per["m_memorizedSpellsMage"] = per_lists

    # Astra #19 P2-11: Throwing or nil getReference(idx) at indices 3 and 8 defers NORM=1 and clears
    # the ready orphan once access recovers.
    for bad_idx in (3, 8):
        for fail_mode in ("throw", "nil"):
            applied.clear()
            local_ints.clear()
            bae["_retryAfterTick"] = lua.table()
            bae["_pendingSlotSnap"] = lua.table()
            bae["_pendingToRemove"] = lua.table()
            sp_per["m_baseStats"]["m_level1"] = 6
            per_rows[:] = list(lvl6_want)
            high_orphan = lua.table_from({"m_flags": 1, "m_spellId": lua.table_from({"get": lambda self: "SPWI999"})})
            high_list = [high_orphan]
            list_ok = [False]
            def _make_ref(bi, fm, hl, flag):
                def _ref(self, i):
                    ii = int(i)
                    if ii == bi:
                        if not flag[0]:
                            if fm == "throw":
                                raise RuntimeError(f"mem list {bi} boom")
                            return None
                        return hl
                    return per_spell_entries if ii == 0 else empty_mem
                return _ref
            sp_per["m_memorizedSpellsMage"] = lua.table_from({"getReference": _make_ref(bad_idx, fail_mode, high_list, list_ok)})
            assert not bae.NormalizeSprite(sp_per)
            assert local_ints.get("CBM_BAE_NORM", 0) == 0
            list_ok[0] = True
            game_time[0] += 500
            assert bae.NormalizeSprite(sp_per)
            assert local_ints.get("CBM_BAE_NORM", 0) == 1
            assert (int(high_orphan["m_flags"]) & 1) == 0
    sp_per["m_memorizedSpellsMage"] = per_lists

    # Astra #19 P2-12: Spent orphan Magic Missile at index 8 (sl=9) does NOT block completion when
    # the legitimate Magic Missile copy at index 0 (sl=1) is ready.
    applied.clear()
    local_ints.clear()
    bae["_retryAfterTick"] = lua.table()
    bae["_pendingSlotSnap"] = lua.table()
    bae["_pendingToRemove"] = lua.table()
    sp_per["m_baseStats"]["m_level1"] = 6
    per_rows[:] = list(lvl6_want)
    mm_spent_l9 = lua.table_from({"m_flags": 0, "m_spellId": lua.table_from({"get": lambda self: mm_res})})
    mm_ready_l1 = lua.table_from({"m_flags": 1, "m_spellId": lua.table_from({"get": lambda self: mm_res})})
    mm_l1_list = [mm_ready_l1]
    mm_l9_list = [mm_spent_l9]
    sp_per["m_memorizedSpellsMage"] = lua.table_from({
        "getReference": lambda self, i: mm_l1_list if int(i) == 0 else (mm_l9_list if int(i) == 8 else empty_mem)
    })
    assert bae.NormalizeSprite(sp_per)
    assert local_ints.get("CBM_BAE_NORM", 0) == 1
    assert (int(mm_ready_l1["m_flags"]) & 1) == 1
    assert (int(mm_spent_l9["m_flags"]) & 1) == 0
    sp_per["m_memorizedSpellsMage"] = per_lists

    # Astra #19 P3-6: When normalization is disabled and a partial plan exists (RTLVL=6, REND=1,
    # RCLEAN=1, INPROG=0), initial party scan after tick 30 does NOT write JOINED=1.
    applied.clear()
    local_ints.clear()
    local_ints["CBM_BAE_RTLVL"] = 6
    local_ints["CBM_BAE_REND"] = 1
    local_ints["CBM_BAE_RCLEAN"] = 1
    local_ints["CBM_BAE_INPROG"] = 0
    rule_on[0] = False
    bae["_initialPartyCheckDone"] = False
    bae["_retryAfterTick"] = lua.table()
    saved_gt_p36 = game_time[0]
    game_time[0] = 60
    bae["_lastGameTime"] = 60
    sp_per["m_baseStats"]["m_level1"] = 7
    chars.clear()
    chars[0] = 1
    chars[1] = 303
    objs_np[1] = p1_obj
    objs_np[303] = sp_per
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_per if int(idx) == 1 else None)
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    assert local_ints.get("CBM_BAE_JOINED", 0) == 0
    rule_on[0] = True
    game_time[0] = saved_gt_p36
    bae["_lastGameTime"] = saved_gt_p36
    sp_per["m_baseStats"]["m_level1"] = 6

    # Astra #20 P1-1 & Astra #21 P1-1: Empty/whitespace m_scriptName (with *AELOTH OR empty/whitespace m_resref)
    # on carried Baeloth at tick 100 defers initial protection scan; once identity resolves to "BAELOTH" +
    # "*AELOTH" at tick 600, JOINED=1 is written and carried learned spells (Haste, Slow) survive with zero op172.
    # A resolved non-Baeloth sprite (empty m_scriptName + non-Baeloth m_resref "IMOEN2") does not block the scan.
    for empty_sn, empty_rr in (("", "*AELOTH"), ("   ", "*AELOTH"), ("", ""), ("   ", "   ")):
        applied.clear()
        local_ints.clear()
        bae["_initialPartyCheckDone"] = False
        bae["_retryAfterTick"] = lua.table()
        bae["_pendingSlotSnap"] = lua.table()
        bae["_pendingToRemove"] = lua.table()
        saved_gt_p20_1 = game_time[0]
        sn_p20_1 = [empty_sn]
        rr_p20_1 = [empty_rr]
        g["_py_sn_p20_1"] = lambda: sn_p20_1[0]
        g["_py_rr_p20_1"] = lambda: rr_p20_1[0]
        per_rows[:] = list(lvl6_want) + [(2, haste_res), (2, slow_res)]
        sp_baked_p20_1 = lua.table_from({
            "m_id": 9921,
            "m_baseStats": lua.table_from({"m_level1": 7}),
            "m_resref": lua.table_from({"get": lambda self: g["_py_rr_p20_1"]()}),
            "m_dialog": lua.table_from({"get": lambda self: "BAELOTH"}),
            "m_scriptName": lua.table_from({"get": lambda self: g["_py_sn_p20_1"]()}),
            "m_memorizedSpellsLevelMage": sp_per["m_memorizedSpellsLevelMage"],
            "m_memorizedSpellsMage": sp_per["m_memorizedSpellsMage"],
            "getKnownMageSpellsIterator": sp_per["getKnownMageSpellsIterator"],
        })
        chars.clear()
        chars[0] = 1
        chars[1] = 9921
        objs_np[1] = p1_obj
        objs_np[9921] = sp_baked_p20_1
        g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_baked_p20_1 if int(idx) == 1 else None)
        game_time[0] = 100
        bae["_lastGameTime"] = 100
        bae.ScanParty()
        assert not bae["_initialPartyCheckDone"]
        assert local_ints.get("CBM_BAE_JOINED", 0) == 0
        assert not bae.NormalizeSprite(sp_baked_p20_1)
        assert applied == []
        sn_p20_1[0] = "BAELOTH"
        rr_p20_1[0] = "*AELOTH"
        game_time[0] = 600
        bae.ScanParty()
        assert bae["_initialPartyCheckDone"]
        assert local_ints.get("CBM_BAE_JOINED", 0) == 1
        assert local_ints.get("CBM_BAE_NORM", 0) == 0
        assert applied == []
        assert any(lv == 2 and r == haste_res for lv, r in per_rows)
        assert any(lv == 2 and r == slow_res for lv, r in per_rows)
        game_time[0] = saved_gt_p20_1
        bae["_lastGameTime"] = saved_gt_p20_1

    # Non-Baeloth sprite with empty m_scriptName and resolved non-Baeloth m_resref still completes scan.
    applied.clear()
    local_ints.clear()
    bae["_initialPartyCheckDone"] = False
    sp_non_bae_p21 = lua.table_from({
        "m_id": 9922,
        "m_baseStats": lua.table_from({"m_level1": 7}),
        "m_resref": lua.table_from({"get": lambda self: "IMOEN2"}),
        "m_scriptName": lua.table_from({"get": lambda self: ""}),
    })
    chars.clear()
    chars[0] = 1
    chars[1] = 9922
    objs_np[1] = p1_obj
    objs_np[9922] = sp_non_bae_p21
    g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_non_bae_p21 if int(idx) == 1 else None)
    bae.ScanParty()
    assert bae["_initialPartyCheckDone"]
    assert applied == []
    assert local_ints == {}

    # Astra #20 P2-3: Failing first RTLVL write after SNAP=1/TLVL=6 persists, then reloading at tick 600
    # and calling ScanParty() must NOT set JOINED=1 (enabled OR disabled), and normalization completes.
    for test_disabled_first in (False, True):
        applied.clear()
        local_ints.clear()
        bae["_retryAfterTick"] = lua.table()
        bae["_pendingSlotSnap"] = lua.table()
        bae["_pendingToRemove"] = lua.table()
        sp_per["m_baseStats"]["m_level1"] = 6
        per_rows[:] = list(lvl6_want) + [(2, haste_res)]
        deny_rtlvl_p20 = [True]
        def _deny_rtlvl_p20(sp_, k, v):
            if str(k) == "CBM_BAE_RTLVL" and int(v) > 0 and deny_rtlvl_p20[0]:
                deny_rtlvl_p20[0] = False
                return False
            local_ints[k] = int(v)
            return True
        g["_py_setLocal"] = _deny_rtlvl_p20
        g["_py_apply"] = _apply_refill_per_spell
        rule_on[0] = True
        assert not bae.NormalizeSprite(sp_per)
        assert local_ints.get("CBM_BAE_SNAP", 0) == 1
        assert local_ints.get("CBM_BAE_TLVL", 0) == 6
        assert local_ints.get("CBM_BAE_RTLVL", 0) == 0
        g["_py_setLocal"] = orig_set_local
        # Simulate reload at tick 600 with level-7 Baeloth having learned Slow.
        saved_gt_p20_3 = game_time[0]
        sp_per_p20_3 = lua.table_from({
            "m_id": 9923,
            "m_baseStats": lua.table_from({"m_level1": 7}),
            "m_resref": lua.table_from({"get": lambda self: "BAELOTH"}),
            "m_dialog": lua.table_from({"get": lambda self: "BAELOTH"}),
            "m_scriptName": lua.table_from({"get": lambda self: "BAELOTH"}),
            "m_memorizedSpellsLevelMage": sp_per["m_memorizedSpellsLevelMage"],
            "m_memorizedSpellsMage": sp_per["m_memorizedSpellsMage"],
            "getKnownMageSpellsIterator": sp_per["getKnownMageSpellsIterator"],
        })
        per_rows.append((2, slow_res))
        bae["_initialPartyCheckDone"] = False
        bae["_retryAfterTick"] = lua.table()
        bae["_pendingSlotSnap"] = lua.table()
        bae["_pendingToRemove"] = lua.table()
        chars.clear()
        chars[0] = 1
        chars[1] = 9923
        objs_np[1] = p1_obj
        objs_np[9923] = sp_per_p20_3
        g["_py_getPortrait"] = lambda idx: p1_obj if int(idx) == 0 else (sp_per_p20_3 if int(idx) == 1 else None)
        game_time[0] = 600
        bae["_lastGameTime"] = 600
        if test_disabled_first:
            rule_on[0] = False
            bae.ScanParty()
            assert bae["_initialPartyCheckDone"]
            assert local_ints.get("CBM_BAE_JOINED", 0) == 0
            assert local_ints.get("CBM_BAE_NORM", 0) == 0
            rule_on[0] = True
            bae["_initialPartyCheckDone"] = False
        bae.ScanParty()
        assert bae["_initialPartyCheckDone"]
        assert local_ints.get("CBM_BAE_NORM", 0) == 1
        assert local_ints.get("CBM_BAE_JOINED", 0) == 1
        assert local_ints.get("CBM_BAE_SNAP", 0) == 0
        assert local_ints.get("CBM_BAE_TLVL", 0) == 0
        assert any(lv == 2 and r == slow_res for lv, r in per_rows)
        assert (172, slow_res) not in applied
        game_time[0] = saved_gt_p20_3
        bae["_lastGameTime"] = saved_gt_p20_3

    # Astra #20 P2-4: Memorized-only orphan SPWI999 at index 8 (m_flags=3) with failed first RTLVL,
    # level 6->7 + learn Slow (known & ready), direct NormalizeSprite retry -> Slow survives and
    # SPWI999 ready bit is cleared (m_flags=2) with NORM=1 (or deferred if write is ignored).
    for ignore_flag_write in (False, True):
        applied.clear()
        local_ints.clear()
        bae["_retryAfterTick"] = lua.table()
        bae["_pendingSlotSnap"] = lua.table()
        bae["_pendingToRemove"] = lua.table()
        sp_per["m_baseStats"]["m_level1"] = 6
        per_rows[:] = list(lvl6_want)
        if ignore_flag_write:
            orphan_p20 = lua.eval("""
                (function()
                    local idObj = { get = function() return "SPWI999" end }
                    return setmetatable({}, {
                        __index = function(_, k)
                            if k == "m_flags" then return 3 end
                            if k == "m_spellId" then return idObj end
                            return nil
                        end,
                        __newindex = function() end,
                    })
                end)()
            """)
        else:
            orphan_p20 = lua.table_from({"m_flags": 3, "m_spellId": lua.table_from({"get": lambda self: "SPWI999"})})
        slow_mem_p20 = lua.table_from({"m_flags": 3, "m_spellId": lua.table_from({"get": lambda self: slow_res})})
        l9_list_p20 = [orphan_p20]
        l3_list_p20 = [slow_mem_p20]
        sp_per["m_memorizedSpellsMage"] = lua.table_from({
            "getReference": lambda self, i: per_spell_entries if int(i) == 0 else (
                l3_list_p20 if int(i) == 2 else (l9_list_p20 if int(i) == 8 else empty_mem)
            )
        })
        deny_rtlvl_p20_4 = [True]
        def _deny_rtlvl_p20_4(sp_, k, v):
            if str(k) == "CBM_BAE_RTLVL" and int(v) > 0 and deny_rtlvl_p20_4[0]:
                deny_rtlvl_p20_4[0] = False
                return False
            local_ints[k] = int(v)
            return True
        g["_py_setLocal"] = _deny_rtlvl_p20_4
        g["_py_apply"] = _apply_refill_per_spell
        assert not bae.NormalizeSprite(sp_per)
        assert local_ints.get("CBM_BAE_SNAP", 0) == 1
        assert local_ints.get("CBM_BAE_TLVL", 0) == 6
        assert local_ints.get("CBM_BAE_RTLVL", 0) == 0
        g["_py_setLocal"] = orig_set_local
        sp_per["m_baseStats"]["m_level1"] = 7
        per_rows.append((2, slow_res))
        bae["_retryAfterTick"] = lua.table()
        bae["_pendingSlotSnap"] = lua.table()
        bae["_pendingToRemove"] = lua.table()
        applied.clear()
        if ignore_flag_write:
            assert not bae.NormalizeSprite(sp_per)
            assert local_ints.get("CBM_BAE_NORM", 0) == 0
            assert local_ints.get("CBM_BAE_REMDONE", 0) == 1
            assert int(orphan_p20["m_flags"]) == 3
            assert int(slow_mem_p20["m_flags"]) == 3
            assert any(lv == 2 and r == slow_res for lv, r in per_rows)
            assert (172, slow_res) not in applied
            # Astra #21 P2-1: Second recovery 500 ticks later with REMDONE=1 still enforces
            # orphan readiness verification and keeps NORM=0 while SPWI999 remains read-only.
            game_time[0] += 500
            assert not bae.NormalizeSprite(sp_per)
            assert local_ints.get("CBM_BAE_NORM", 0) == 0
            assert int(orphan_p20["m_flags"]) == 3
            # Once the flag write succeeds on a subsequent retry, SPWI999 drops to 2 and Slow stays 3.
            orphan_p21_rw = lua.table_from({"m_flags": 3, "m_spellId": lua.table_from({"get": lambda self: "SPWI999"})})
            l9_list_p20[:] = [orphan_p21_rw]
            game_time[0] += 500
            assert bae.NormalizeSprite(sp_per)
            assert local_ints.get("CBM_BAE_NORM", 0) == 1
            assert int(orphan_p21_rw["m_flags"]) == 2
        else:
            assert bae.NormalizeSprite(sp_per)
            assert local_ints.get("CBM_BAE_NORM", 0) == 1
            assert int(orphan_p20["m_flags"]) == 2
        assert int(slow_mem_p20["m_flags"]) == 3
        assert any(lv == 2 and r == slow_res for lv, r in per_rows)
        assert (172, slow_res) not in applied
    sp_per["m_memorizedSpellsMage"] = per_lists
    sp_per["m_baseStats"]["m_level1"] = 6

    result_u, transcript_u = run(game, uninstall=True)
    assert result_u.returncode == 0, transcript_u
    assert game_files(game) == game.before


def test_eeex_escapes_special_template_resrefs_and_reads_levels_4_to_9(tmp_path):
    lupa = pytest.importorskip("lupa")
    game, spells = make_game(tmp_path)
    (game.override / "M___EEex.lua").write_text("-- eeex marker\n", encoding="ascii")
    cre_path = game.override / "baeloth.cre"
    cre = bytearray(cre_path.read_bytes())
    koff, kcnt = struct.unpack_from("<II", cre, 0x2A0)
    # Inject special known wizard spells: trailing backslash, quote, control bytes, control-only, level 4.
    extra_known = b"".join([
        struct.pack("<8sHH", b"SPWI1\\".ljust(8, b"\0"), 0, 1),
        struct.pack("<8sHH", b'SPWI"1'.ljust(8, b"\0"), 0, 1),
        struct.pack("<8sHH", b"SP\x01\nW1".ljust(8, b"\0"), 0, 1),
        struct.pack("<8sHH", b"\x01\x02\x03".ljust(8, b"\0"), 0, 1),
        struct.pack("<8sHH", b"SPWI401".ljust(8, b"\0"), 3, 1),
    ])
    # Append at EOF and repoint known-spells block cleanly.
    new_koff = len(cre)
    cre.extend(cre[koff:koff + kcnt * 12] + extra_known)
    struct.pack_into("<II", cre, 0x2A0, new_koff, kcnt + 5)
    cre_path.write_bytes(cre)
    game.before = game_files(game)
    result, transcript = run(game)
    assert result.returncode == 0, transcript
    lua_src = (game.override / "m_cbmbae.lua").read_text(encoding="utf-8")
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    lua.globals()["EEex_Active"] = False
    bae = lua.execute(lua_src)
    tpl_entries = [(int(row[1]), str(row[2])) for row in bae["TEMPLATES"]["BAELOTH"].values()]
    assert (1, "SPWI1\\") in tpl_entries
    assert (1, 'SPWI"1') in tpl_entries
    assert (1, "SPW1") in tpl_entries
    assert (4, "SPWI401") in tpl_entries
    assert not any(r == "" for _, r in tpl_entries)


def _install_eeex_baeloth_lua(tmp_path):
    lupa = pytest.importorskip("lupa")
    game, spells = make_game(tmp_path)
    (game.override / "M___EEex.lua").write_text("-- eeex marker\n", encoding="ascii")
    result, transcript = run(game)
    assert result.returncode == 0, transcript
    assert "SUCCESSFULLY INSTALLED" in transcript
    lua_src = (game.override / "m_cbmbae.lua").read_text(encoding="utf-8")
    return lupa, lua_src, spells


def test_eeex_review22_p1_2_partial_snapshot_recovery(tmp_path):
    lupa, lua_src, spells = _install_eeex_baeloth_lua(tmp_path)
    for deny_key in ("CBM_BAE_SLVL", "CBM_BAE_SNAP"):
        lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        g = lua.globals()
        g["EEex_Active"] = True
        g["_DK"] = deny_key
        g["_MM"] = spells["MAGIC_MISSILE"]
        g["_SH"] = spells["SHIELD"]
        g["_SPK"] = spells["SPOOK"]
        g["_CO"] = spells["CHROMATIC_ORB"]
        g["_MI"] = spells["MIRROR_IMAGE"]
        g["_WB"] = spells["WEB"]
        g["_FB"] = spells["FIREBALL"]
        g["_NEW"] = "SPWI365"
        g["_SRC"] = lua_src
        lua.execute("""
        local locals = {}
        local denyOnce = true
        local writeOrder = {}
        local applied = {}
        local now = 100
        local spellRows = {
            {0, _MM}, {0, _SH}, {0, _SPK}, {0, _CO}, {0, "EXTRASPL"},
            {1, _MI}, {1, _WB},
            {2, _FB},
        }
        local lvlInfos = {
            [0] = { m_count = 2 },
            [1] = { m_count = 1 },
            [2] = { m_count = 1 },
        }
        local emptyList = {}
        local memLists = { getReference = function(_, _) return emptyList end }
        local baeSp = {
            m_id = 303,
            m_baseStats = { m_level1 = 6 },
            m_resref = { get = function() return "BAELOTH" end },
            m_dialog = { get = function() return "BAELOTH" end },
            m_scriptName = { get = function() return "BAELOTH" end },
            m_memorizedSpellsLevelMage = { get = function(_, i) return lvlInfos[i] end },
            m_memorizedSpellsMage = memLists,
            getKnownMageSpellsIterator = function()
                local i = 0
                return function()
                    i = i + 1
                    local row = spellRows[i]
                    if not row then return nil end
                    return row[1], 0, row[2]
                end
            end,
        }
        local hero = { m_id = 1, m_scriptName = { get = function() return "CHARNAME" end }, getName = function() return "Hero" end }
        local chars = { [0] = 1, [1] = 303 }
        local objs = { [1] = hero, [303] = baeSp }
        EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = {
            m_worldTime = setmetatable({}, { __index = function() return now end }),
            m_characters = { get = function(_, i) return chars[i] or -1 end },
        } } }
        CBRCHM = { IsRuleActive = function(k) return k == "BaelothSpellbook" end }
        function EEex_GameObject_Get(id) return objs[id] end
        function EEex_Sprite_GetInPortrait(i) return objs[chars[i] or -1] end
        function EEex_Utility_IterateCPtrList(lst, fn) for _, e in ipairs(lst) do fn(e) end end
        function EEex_Sprite_GetLocalInt(_, k) return locals[k] or 0 end
        function EEex_Sprite_SetLocalInt(_, k, v)
            writeOrder[#writeOrder + 1] = k
            if denyOnce and k == _DK and v > 0 then
                denyOnce = false
                return false
            end
            locals[k] = v
            return true
        end
        function EEex_GameObject_ApplyEffect(_, args)
            local op, res = args.effectID, args.res
            applied[#applied + 1] = op .. ":" .. res
            if op == 172 then
                local nextRows = {}
                for _, row in ipairs(spellRows) do
                    if row[2] ~= res then nextRows[#nextRows + 1] = row end
                end
                spellRows = nextRows
            elseif op == 171 then
                spellRows[#spellRows + 1] = {0, res}
            end
            return true
        end
        local bae = assert((loadstring or load)(_SRC))()
        bae._initialPartyCheckDone = true
        assert(not bae.NormalizeSprite(baeSp))
        assert(writeOrder[1] == "CBM_BAE_TLVL", "TLVL must be written first")
        assert(writeOrder[2] == "CBM_BAE_SLVL", "SLVL must be written second")
        assert(locals.CBM_BAE_TLVL == 6, "TLVL=6 must survive")
        assert((locals.CBM_BAE_SNAP or 0) == 0, "SNAP must remain 0")
        -- Level up to 7, learn SPWI365, clear session caches, retry via ScanParty()
        baeSp.m_baseStats.m_level1 = 7
        spellRows[#spellRows + 1] = {2, _NEW}
        applied = {}
        bae._initialPartyCheckDone = false
        bae._retryAfterTick = {}
        bae._pendingSlotSnap = {}
        bae._pendingToRemove = {}
        now = 700
        bae.ScanParty()
        assert(bae._initialPartyCheckDone == true)
        assert(locals.CBM_BAE_NORM == 1, "expected NORM=1")
        local kept = false
        for _, row in ipairs(spellRows) do
            if row[1] == 2 and row[2] == _NEW then kept = true end
        end
        assert(kept, "SPWI365 must be preserved")
        for _, opStr in ipairs(applied) do
            assert(opStr ~= ("172:" .. _NEW), "must not emit op172:SPWI365")
        end
        """)

    # Partial snapshot locals (SC0 nonzero) with neither TLVL nor SLVL must defer safely.
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g["EEex_Active"] = True
    g["_MM"] = spells["MAGIC_MISSILE"]
    g["_SRC"] = lua_src
    lua.execute("""
    local locals = { CBM_BAE_SC0 = 3 }
    local applied = {}
    local now = 100
    local spellRows = { {0, _MM}, {2, "SPWI365"} }
    local lvlInfos = { [0] = { m_count = 2 }, [1] = { m_count = 1 }, [2] = { m_count = 1 } }
    local baeSp = {
        m_id = 404,
        m_baseStats = { m_level1 = 7 },
        m_resref = { get = function() return "BAELOTH" end },
        m_dialog = { get = function() return "BAELOTH" end },
        m_scriptName = { get = function() return "BAELOTH" end },
        m_memorizedSpellsLevelMage = { get = function(_, i) return lvlInfos[i] end },
        m_memorizedSpellsMage = { getReference = function() return {} end },
        getKnownMageSpellsIterator = function()
            local i = 0
            return function() i = i + 1; local r = spellRows[i]; if r then return r[1], 0, r[2] end end
        end,
    }
    EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = {
        m_worldTime = setmetatable({}, { __index = function() return now end }),
        m_characters = { get = function() return -1 end },
    } } }
    CBRCHM = { IsRuleActive = function(k) return k == "BaelothSpellbook" end }
    function EEex_Utility_IterateCPtrList(_, _) end
    function EEex_Sprite_GetLocalInt(_, k) return locals[k] or 0 end
    function EEex_Sprite_SetLocalInt(_, k, v) locals[k] = v; return true end
    function EEex_GameObject_ApplyEffect(_, args) applied[#applied + 1] = args.effectID .. ":" .. args.res; return true end
    local bae = assert((loadstring or load)(_SRC))()
    assert(not bae.NormalizeSprite(baeSp))
    assert(#applied == 0, "legacy partial snapshot without TLVL/SLVL must defer with 0 spell ops")
    assert((locals.CBM_BAE_NORM or 0) == 0)
    assert((locals.CBM_BAE_JOINED or 0) == 0)
    """)


def test_eeex_review22_p2_12_orphan_flags_and_remdone(tmp_path):
    lupa, lua_src, spells = _install_eeex_baeloth_lua(tmp_path)
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g["EEex_Active"] = True
    g["_MM"] = spells["MAGIC_MISSILE"]
    g["_SH"] = spells["SHIELD"]
    g["_SPK"] = spells["SPOOK"]
    g["_CO"] = spells["CHROMATIC_ORB"]
    g["_MI"] = spells["MIRROR_IMAGE"]
    g["_WB"] = spells["WEB"]
    g["_FB"] = spells["FIREBALL"]
    g["_SRC"] = lua_src
    lua.execute("""
    local function runCase(readOnly, nilFlag, remdoneRetry)
        local locals = {}
        local denyInprogOnce = not remdoneRetry
        local now = 100
        local spellRows = {
            {0, _MM}, {0, _SH}, {0, _SPK}, {0, _CO},
            {1, _MI}, {1, _WB},
            {2, _FB},
        }
        local lvlInfos = { [0] = { m_count = 2 }, [1] = { m_count = 1 }, [2] = { m_count = 1 } }
        local orphanEntry
        if readOnly then
            local idObj = { get = function() return "SPWI999" end }
            orphanEntry = setmetatable({}, {
                __index = function(_, k)
                    if k == "m_flags" then return 3 end
                    if k == "m_spellId" then return idObj end
                    return nil
                end,
                __newindex = function() end,
            })
        elseif nilFlag then
            orphanEntry = { m_spellId = { get = function() return "SPWI999" end } }
        else
            orphanEntry = { m_flags = 3, m_spellId = { get = function() return "SPWI999" end } }
        end
        local l9 = {}
        local empty = {}
        local baeSp = {
            m_id = 505,
            m_baseStats = { m_level1 = 6 },
            m_resref = { get = function() return "BAELOTH" end },
            m_dialog = { get = function() return "BAELOTH" end },
            m_scriptName = { get = function() return "BAELOTH" end },
            m_memorizedSpellsLevelMage = { get = function(_, i) return lvlInfos[i] end },
            m_memorizedSpellsMage = { getReference = function(_, i) return (i == 8) and l9 or empty end },
            getKnownMageSpellsIterator = function()
                local i = 0
                return function() i = i + 1; local r = spellRows[i]; if r then return r[1], 0, r[2] end end
            end,
        }
        EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = {
            m_worldTime = setmetatable({}, { __index = function() return now end }),
            m_characters = { get = function() return -1 end },
        } } }
        CBRCHM = { IsRuleActive = function(k) return k == "BaelothSpellbook" end }
        function EEex_Utility_IterateCPtrList(lst, fn) for _, e in ipairs(lst) do fn(e) end end
        function EEex_Sprite_GetLocalInt(_, k) return locals[k] or 0 end
        function EEex_Sprite_SetLocalInt(_, k, v)
            if denyInprogOnce and k == "CBM_BAE_INPROG" and v == 1 then
                denyInprogOnce = false
                return false
            end
            locals[k] = v
            return true
        end
        function EEex_GameObject_ApplyEffect() return true end
        CBMBAE = nil
        local bae = assert((loadstring or load)(_SRC))()
        if remdoneRetry then
            locals.CBM_BAE_INPROG = 1
            locals.CBM_BAE_OPS = 1
            locals.CBM_BAE_REMDONE = 1
            locals.CBM_BAE_SNAP = 1
            locals.CBM_BAE_TLVL = 6
            locals.CBM_BAE_SLVL = 6
            for idx = 0, 2 do
                locals["CBM_BAE_SC" .. idx] = 2
                locals["CBM_BAE_SR" .. idx] = 2
                locals["CBM_BAE_HR" .. idx] = 1
                locals["CBM_BAE_MN" .. idx] = 2
            end
            baeSp.m_baseStats.m_level1 = 7
            l9[1] = orphanEntry
        else
            -- Persist RSET=1 and deny INPROG=1 at level 6
            assert(not bae.NormalizeSprite(baeSp))
            assert(locals.CBM_BAE_RSET == 1)
            assert((locals.CBM_BAE_INPROG or 0) == 0)
            -- Level up to 7 and introduce unknown memorized orphan with m_flags=3 (or nil)
            baeSp.m_baseStats.m_level1 = 7
            l9[1] = orphanEntry
            now = 700
        end
        local ok = bae.NormalizeSprite(baeSp)
        if readOnly or nilFlag then
            assert(not ok, "must defer when orphan flags stay ready or unreadable")
            assert((locals.CBM_BAE_NORM or 0) == 0)
        else
            assert(ok, "expected normalization success once orphan ready bit clears")
            assert(locals.CBM_BAE_NORM == 1)
            assert(orphanEntry.m_flags == 2, "ready bit must be cleared (3 -> 2)")
        end
    end
    runCase(false, false, false)
    runCase(true, false, false)
    runCase(false, true, false)
    runCase(false, true, true)
    runCase(true, false, true)
    """)


def test_eeex_review22_p2_14_bounded_cre_template_reads(tmp_path):
    lupa, lua_src, _ = _install_eeex_baeloth_lua(tmp_path)
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g["EEex_Active"] = False
    g["_SRC"] = lua_src
    lua.execute("""
    local function makeCreBytes(lvl, koff, kcnt, totalLen, spellRes)
        local buf = {}
        for i = 1, totalLen do buf[i] = 0 end
        local sig = "CRE V1.0"
        for i = 1, #sig do buf[i] = string.byte(sig, i) end
        buf[0x234 + 1] = lvl
        local function putU32(off, v)
            buf[off + 1] = v % 256
            buf[off + 2] = math.floor(v / 256) % 256
            buf[off + 3] = math.floor(v / 65536) % 256
            buf[off + 4] = math.floor(v / 16777216) % 256
        end
        local function putU16(off, v)
            buf[off + 1] = v % 256
            buf[off + 2] = math.floor(v / 256) % 256
        end
        putU32(0x2a0, koff)
        putU32(0x2a4, kcnt)
        if spellRes and koff + 12 <= totalLen then
            for i = 1, math.min(8, #spellRes) do
                buf[koff + i] = string.byte(spellRes, i)
            end
            putU16(koff + 8, 3)  -- spell level 4 (0-based 3)
            putU16(koff + 10, 1) -- wizard
        end
        return buf
    end
    local function installReaders(buf, len)
        local oob = 0
        local reads = 0
        function EEex_UDToPtr(raw) return 1000 end
        function EEex_ReadU8(addr)
            reads = reads + 1
            local off = addr - 1000
            if off < 0 or off >= len then oob = oob + 1; return nil end
            return buf[off + 1]
        end
        function EEex_ReadU16(addr)
            reads = reads + 1
            local off = addr - 1000
            if off < 0 or off + 1 >= len then oob = oob + 1; return nil end
            return buf[off + 1] + buf[off + 2] * 256
        end
        function EEex_ReadU32(addr)
            reads = reads + 1
            local off = addr - 1000
            if off < 0 or off + 3 >= len then oob = oob + 1; return nil end
            return buf[off + 1] + buf[off + 2] * 256 + buf[off + 3] * 65536 + buf[off + 4] * 16777216
        end
        return function() return oob, reads end
    end
    local bae = assert((loadstring or load)(_SRC))()
    -- Build helper to trigger _readLiveDiskTemplate via ScanParty -> _getMaxDiskTemplateLevel
    local function probeMaxLevel()
        local resLvl = nil
        bae.TEMPLATE_LEVELS = { BAELOTH = 6, BAELOT7 = 7 }
        bae.TEMPLATES = { BAELOTH = {}, BAELOT7 = {} }
        local locals = { CBM_BAE_NORM = 0, CBM_BAE_JOINED = 0 }
        local sp = {
            m_id = 777,
            m_baseStats = { m_level1 = 9 },
            m_resref = { get = function() return "BAELOTH" end },
            m_dialog = { get = function() return "BAELOTH" end },
            m_scriptName = { get = function() return "BAELOTH" end },
            m_memorizedSpellsLevelMage = { get = function() return { m_count = 0 } end },
            m_memorizedSpellsMage = { getReference = function() return {} end },
            getKnownMageSpellsIterator = function() return function() return nil end end,
        }
        CBRCHM = { IsRuleActive = function() return false end }
        function EEex_Utility_IterateCPtrList() end
        function EEex_Sprite_GetLocalInt(_, k) return locals[k] or 0 end
        function EEex_Sprite_SetLocalInt(_, k, v) locals[k] = v; return true end
        function EEex_Sprite_GetInPortrait(i) return (i == 0) and sp or nil end
        bae.NormalizeSprite(sp)
        return locals.CBM_BAE_JOINED or 0
    end

    -- Case 1: Demand without size -> 0 native reads, fallback keeps maxTplLvl=7 (9 > 7 => JOINED=1)
    EEex_Resource_Fetch = nil
    local bufSmall = makeCreBytes(10, 0x2d4, 2, 0x2e0, "SPWI401")
    local stats = installReaders(bufSmall, 0x2e0)
    function EEex_Resource_Demand() return {} end
    assert(probeMaxLevel() == 1)
    local oob, reads = stats()
    assert(oob == 0 and reads == 0, "expected 0 reads when Demand lacks size")

    -- Case 2: Demand with small nSize < 0x2d4 -> 0 native reads
    stats = installReaders(bufSmall, 0x100)
    function EEex_Resource_Demand() return { nSize = 0x100 } end
    assert(probeMaxLevel() == 1)
    oob, reads = stats()
    assert(oob == 0 and reads == 0, "expected 0 reads when nSize < 0x2d4")

    -- Case 3: Fetch with res.nSize < 0x2d4 -> 0 native reads
    EEex_Resource_Demand = nil
    stats = installReaders(bufSmall, 0x100)
    function EEex_Resource_Fetch() return { nSize = 0x100, Demand = function() return {} end } end
    assert(probeMaxLevel() == 1)
    oob, reads = stats()
    assert(oob == 0 and reads == 0, "expected 0 reads when Fetch res.nSize < 0x2d4")

    -- Case 4: Fetch with res.nSize = 0x2e0 but kcnt=2 needs 0x2ec -> 0 out-of-range reads
    stats = installReaders(bufSmall, 0x2e0)
    function EEex_Resource_Fetch() return { nSize = 0x2e0, Demand = function() return {} end } end
    assert(probeMaxLevel() == 1)
    oob, reads = stats()
    assert(oob == 0 and reads > 0, "expected header reads only, 0 out-of-range reads")

    -- Case 5: Valid sized pointer-backed template via Fetch (lvl=10) -> maxTplLvl becomes 10 (9 <= 10 => JOINED=0)
    local bufValid = makeCreBytes(10, 0x2d4, 1, 0x2e0, "SPWI401")
    stats = installReaders(bufValid, 0x2e0)
    function EEex_Resource_Fetch() return { nSize = 0x2e0, Demand = function() return {} end } end
    assert(probeMaxLevel() == 0, "valid level-10 Fetch template must raise maxTplLvl to 10")
    oob, reads = stats()
    assert(oob == 0 and reads > 0)

    -- Case 6 (Round 23 P2 #4): res.nSize shrinks during Demand() (0x2ec -> 0x2e0) -> 0 OOB reads
    stats = installReaders(bufSmall, 0x2e0)
    function EEex_Resource_Fetch()
        local obj = { nSize = 0x2ec }
        obj.Demand = function(self) self.nSize = 0x2e0; return {} end
        return obj
    end
    assert(probeMaxLevel() == 1, "shrinking post-Demand nSize must reject truncated table")
    oob, reads = stats()
    assert(oob == 0 and reads > 0)

    -- Case 7 (Round 23 P2 #4): res.nSize grows during Demand() (0 -> 0x2ec) -> succeeds
    local bufValid2ec = makeCreBytes(10, 0x2d4, 1, 0x2ec, "SPWI401")
    stats = installReaders(bufValid2ec, 0x2ec)
    function EEex_Resource_Fetch()
        local obj = { nSize = 0 }
        obj.Demand = function(self) self.nSize = 0x2ec; return {} end
        return obj
    end
    assert(probeMaxLevel() == 0, "growing post-Demand nSize must succeed")
    oob, reads = stats()
    assert(oob == 0 and reads > 0)

    -- Case 8 (Round 23 P2 #4): post-Demand res.nSize == 0 falls back to raw.nSize == 0x2ec
    stats = installReaders(bufValid2ec, 0x2ec)
    function EEex_Resource_Fetch()
        return { nSize = 0, Demand = function() return { nSize = 0x2ec } end }
    end
    assert(probeMaxLevel() == 0, "raw.nSize fallback when res.nSize == 0 must succeed")
    oob, reads = stats()
    assert(oob == 0 and reads > 0)

    -- Case 9 (Round 23 P2 #4): both positive res.nSize (0x2ec) and raw.nSize (0x2e0) clamp to min (0x2e0)
    stats = installReaders(bufSmall, 0x2e0)
    function EEex_Resource_Fetch()
        return { nSize = 0x2ec, Demand = function() return { nSize = 0x2e0 } end }
    end
    assert(probeMaxLevel() == 1, "clamped min(res.nSize, raw.nSize) must prevent OOB table reads")
    oob, reads = stats()
    assert(oob == 0 and reads > 0)

    -- Case 10 (Round 24 P2 #1): res.nSize=0x2ec, raw.nSize=0, raw.m_nResSize=0x2e0 -> min(0x2ec, 0x2e0) = 0x2e0
    stats = installReaders(bufSmall, 0x2e0)
    function EEex_Resource_Fetch()
        return { nSize = 0x2ec, Demand = function() return { nSize = 0, m_nResSize = 0x2e0 } end }
    end
    assert(probeMaxLevel() == 1, "non-positive raw.nSize must not shadow positive raw.m_nResSize")
    oob, reads = stats()
    assert(oob == 0 and reads > 0)

    -- Case 11 (Round 24 P2 #1): only non-positive sizes (res.nSize=0, raw.nSize=0) -> 0 native reads
    stats = installReaders(bufSmall, 0x2e0)
    function EEex_Resource_Fetch()
        return { nSize = 0, Demand = function() return { nSize = 0 } end }
    end
    assert(probeMaxLevel() == 1)
    oob, reads = stats()
    assert(oob == 0 and reads == 0, "no positive finite size bound must perform 0 native reads")
    """)


def test_eeex_review24_p1_4_tlvl_write_failure_protection(tmp_path):
    lupa, lua_src, spells = _install_eeex_baeloth_lua(tmp_path)
    for mode in ("tlvl_only_reload", "all_lvl_keys_session"):
        lua = lupa.LuaRuntime(unpack_returned_tuples=True)
        g = lua.globals()
        g["EEex_Active"] = True
        g["_MODE"] = mode
        g["_MM"] = spells["MAGIC_MISSILE"]
        g["_SH"] = spells["SHIELD"]
        g["_SPK"] = spells["SPOOK"]
        g["_CO"] = spells["CHROMATIC_ORB"]
        g["_MI"] = spells["MIRROR_IMAGE"]
        g["_WB"] = spells["WEB"]
        g["_FB"] = spells["FIREBALL"]
        g["_NEW"] = "SPWI365"
        g["_SRC"] = lua_src
        lua.execute("""
        CBMBAE = nil
        local locals, applied = {}, {}
        local denyFirst = true
        local now = 100
        local spellRows = {
            {0, _MM}, {0, _SH}, {0, _SPK}, {0, _CO}, {0, "EXTRASPL"},
            {1, _MI}, {1, _WB}, {2, _FB},
        }
        local lvlInfos = { [0] = { m_count = 2 }, [1] = { m_count = 1 }, [2] = { m_count = 1 } }
        local baeSp = {
            m_id = 808, m_baseStats = { m_level1 = 6 },
            m_resref = { get = function() return "BAELOTH" end },
            m_dialog = { get = function() return "BAELOTH" end },
            m_scriptName = { get = function() return "BAELOTH" end },
            m_memorizedSpellsLevelMage = { get = function(_, i) return lvlInfos[i] end },
            m_memorizedSpellsMage = { getReference = function() return {} end },
            getKnownMageSpellsIterator = function()
                local i = 0
                return function() i = i + 1; local r = spellRows[i]; if r then return r[1], 0, r[2] end end
            end,
        }
        local hero = { m_id = 1, m_scriptName = { get = function() return "CHARNAME" end }, getName = function() return "Hero" end }
        local chars = { [0] = 1, [1] = 808 }
        local objs = { [1] = hero, [808] = baeSp }
        EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = {
            m_worldTime = setmetatable({}, { __index = function() return now end }),
            m_characters = { get = function(_, i) return chars[i] or -1 end },
        } } }
        CBRCHM = { IsRuleActive = function(k) return k == "BaelothSpellbook" end }
        function EEex_GameObject_Get(id) return objs[id] end
        function EEex_Sprite_GetInPortrait(i) return objs[chars[i] or -1] end
        function EEex_Utility_IterateCPtrList() end
        function EEex_Sprite_GetLocalInt(_, k) return locals[k] or 0 end
        function EEex_Sprite_SetLocalInt(_, k, v)
            if denyFirst and v > 0 then
                if k == "CBM_BAE_TLVL" then return false end
                if _MODE == "all_lvl_keys_session" and (k == "CBM_BAE_SLVL" or k == "CBM_BAE_RTLVL") then return false end
            end
            locals[k] = v
            return true
        end
        function EEex_GameObject_ApplyEffect(_, args)
            applied[#applied + 1] = args.effectID .. ":" .. args.res
            if args.effectID == 172 then
                local nr = {}
                for _, row in ipairs(spellRows) do if row[2] ~= args.res then nr[#nr + 1] = row end end
                spellRows = nr
            end
            return true
        end
        local bae = assert((loadstring or load)(_SRC))()
        bae._initialPartyCheckDone = true
        assert(not bae.NormalizeSprite(baeSp))
        if _MODE == "tlvl_only_reload" then
            assert(locals.CBM_BAE_SLVL == 6 and locals.CBM_BAE_RTLVL == 6, "durable SLVL/RTLVL fallback must persist")
            bae._lockedTargetLvl = {}
            bae._pendingSlotSnap = {}
            bae._pendingToRemove = {}
        else
            assert((locals.CBM_BAE_TLVL or 0) == 0 and (locals.CBM_BAE_SLVL or 0) == 0 and (locals.CBM_BAE_RTLVL or 0) == 0)
            assert(bae._lockedTargetLvl["808"] == 6, "in-session target level lock must persist")
        end
        denyFirst = false
        baeSp.m_baseStats.m_level1 = 7
        spellRows[#spellRows + 1] = {2, _NEW}
        applied = {}
        bae._initialPartyCheckDone = false
        bae._retryAfterTick = {}
        now = 700
        bae.ScanParty()
        assert(bae._initialPartyCheckDone == true)
        assert(locals.CBM_BAE_NORM == 1)
        local kept = false
        for _, row in ipairs(spellRows) do if row[1] == 2 and row[2] == _NEW then kept = true end end
        assert(kept, "SPWI365 must survive TLVL write failure")
        for _, opStr in ipairs(applied) do
            assert(opStr ~= ("172:" .. _NEW), "must not emit 172:SPWI365")
        end
        assert(bae._lockedTargetLvl["808"] == nil, "lock must clear after NORM=1 cleanup")
        """)


def test_eeex_review23_p1_1_add_only_retry_after_remdone_failure(tmp_path):
    lupa, lua_src, spells = _install_eeex_baeloth_lua(tmp_path)
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    g["EEex_Active"] = True
    g["_MM"] = spells["MAGIC_MISSILE"]
    g["_SH"] = spells["SHIELD"]
    g["_SPK"] = spells["SPOOK"]
    g["_CO"] = spells["CHROMATIC_ORB"]
    g["_MI"] = spells["MIRROR_IMAGE"]
    g["_WB"] = spells["WEB"]
    g["_FB"] = spells["FIREBALL"]
    g["_NEW"] = "SPWI365"
    g["_SRC"] = lua_src
    lua.execute("""
    local loader = loadstring or load
    -- Subcase A: Fail SLVL at lvl 6 -> lvl 7 + SPWI365 -> fail REMDONE=1 -> clear caches -> retry preserves EXTRASPL & SPWI365
    do
        CBMBAE = nil
        local locals, applied = {}, {}
        local denySlvl, denyRemdone = true, true
        local now = 100
        local spellRows = {
            {0, _MM}, {0, _SH}, {0, _SPK}, {0, _CO}, {0, "EXTRASPL"},
            {1, _MI}, {1, _WB}, {2, _FB},
        }
        local lvlInfos = { [0] = { m_count = 2 }, [1] = { m_count = 1 }, [2] = { m_count = 1 } }
        local sp = {
            m_id = 601, m_baseStats = { m_level1 = 6 },
            m_resref = { get = function() return "BAELOTH" end },
            m_dialog = { get = function() return "BAELOTH" end },
            m_scriptName = { get = function() return "BAELOTH" end },
            m_memorizedSpellsLevelMage = { get = function(_, i) return lvlInfos[i] end },
            m_memorizedSpellsMage = { getReference = function() return {} end },
            getKnownMageSpellsIterator = function()
                local i = 0
                return function() i = i + 1; local r = spellRows[i]; if r then return r[1], 0, r[2] end end
            end,
        }
        EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = {
            m_worldTime = setmetatable({}, { __index = function() return now end }),
            m_characters = { get = function() return -1 end },
        } } }
        CBRCHM = { IsRuleActive = function(k) return k == "BaelothSpellbook" end }
        function EEex_Utility_IterateCPtrList() end
        function EEex_Sprite_GetLocalInt(_, k) return locals[k] or 0 end
        function EEex_Sprite_SetLocalInt(_, k, v)
            if denySlvl and k == "CBM_BAE_SLVL" and v > 0 then denySlvl = false; return false end
            if denyRemdone and k == "CBM_BAE_REMDONE" and v == 1 then denyRemdone = false; return false end
            locals[k] = v; return true
        end
        function EEex_GameObject_ApplyEffect(_, args)
            applied[#applied + 1] = args.effectID .. ":" .. args.res
            return true
        end
        local bae = assert(loader(_SRC))()
        assert(not bae.NormalizeSprite(sp))
        assert(locals.CBM_BAE_TLVL == 6 and (locals.CBM_BAE_SNAP or 0) == 0)
        sp.m_baseStats.m_level1 = 7
        spellRows[#spellRows + 1] = {2, _NEW}
        now = 700
        assert(not bae.NormalizeSprite(sp))
        assert(locals.CBM_BAE_RSET == 1 and locals.CBM_BAE_INPROG == 1 and (locals.CBM_BAE_REMDONE or 0) == 0)
        -- Cold reload / clear caches and retry
        bae._retryAfterTick = {}
        bae._pendingSlotSnap = {}
        bae._pendingToRemove = {}
        applied = {}
        now = 1300
        assert(bae.NormalizeSprite(sp))
        assert(locals.CBM_BAE_NORM == 1)
        assert(#applied == 0, "expected 0 op172/op171 ops on empty add-only retry")
    end

    -- Subcase B: Pre-existing interrupted state TLVL=6, SLVL=7, SNAP=1, INPROG=1, OPS=0, RSET=0, REMDONE=0
    do
        CBMBAE = nil
        local locals = {
            CBM_BAE_TLVL = 6, CBM_BAE_SLVL = 7, CBM_BAE_SNAP = 1,
            CBM_BAE_INPROG = 1, CBM_BAE_OPS = 0, CBM_BAE_RSET = 0, CBM_BAE_REMDONE = 0,
        }
        local applied = {}
        local spellRows = {
            {0, _MM}, {0, _SH}, {0, _SPK}, {0, _CO}, {0, "EXTRASPL"},
            {1, _MI}, {1, _WB}, {2, _FB}, {2, _NEW},
        }
        local lvlInfos = { [0] = { m_count = 2 }, [1] = { m_count = 1 }, [2] = { m_count = 1 } }
        local sp = {
            m_id = 602, m_baseStats = { m_level1 = 7 },
            m_resref = { get = function() return "BAELOTH" end },
            m_dialog = { get = function() return "BAELOTH" end },
            m_scriptName = { get = function() return "BAELOTH" end },
            m_memorizedSpellsLevelMage = { get = function(_, i) return lvlInfos[i] end },
            m_memorizedSpellsMage = { getReference = function() return {} end },
            getKnownMageSpellsIterator = function()
                local i = 0
                return function() i = i + 1; local r = spellRows[i]; if r then return r[1], 0, r[2] end end
            end,
        }
        EngineGlobals = { g_pBaldurChitin = { m_pObjectGame = {
            m_worldTime = { m_gameTime = 200 },
            m_characters = { get = function() return -1 end },
        } } }
        CBRCHM = { IsRuleActive = function(k) return k == "BaelothSpellbook" end }
        function EEex_Utility_IterateCPtrList() end
        function EEex_Sprite_GetLocalInt(_, k) return locals[k] or 0 end
        function EEex_Sprite_SetLocalInt(_, k, v) locals[k] = v; return true end
        function EEex_GameObject_ApplyEffect(_, args)
            applied[#applied + 1] = args.effectID .. ":" .. args.res
            return true
        end
        local bae = assert(loader(_SRC))()
        assert(bae.NormalizeSprite(sp))
        assert(locals.CBM_BAE_NORM == 1)
        for _, op in ipairs(applied) do
            assert(op ~= "172:EXTRASPL" and op ~= ("172:" .. _NEW), "must preserve EXTRASPL and SPWI365")
        end
        assert(#applied == 0)
    end
    """)
