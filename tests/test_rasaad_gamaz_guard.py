"""Component 136: confine Gamaz's forced Rasaad interactions to his quest.

Actual WeiDU compiles authored fixtures and installs the public component in
disposable synthetic games. These checks establish installation, preservation,
and the added condition's meaning, not live-engine acceptance. Optional copied
resources can be supplied through CBM_GAMAZ_SCRIPTS; the originals stay read-only.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import tempfile
import unittest

from tests.test_dorn_ambush_camera_fix import (
    DornGame, biff_resource, weidu, write_key_and_bif,
)
from tests.test_utility_xp_installer import SETUP_NAME, WEIDU


COMPONENT = 136
GAMAZ_KEY = "OVERRIDE/RSGAMAZ.BCS"
SIBLING_KEY = "OVERRIDE/RSDMNK05.BCS"
QUEST_AREAS = ("OH3000", "OH3010", "OH3100")
GUARD = 'OR(3) AreaCheck("OH3000") AreaCheck("OH3010") AreaCheck("OH3100")'
BLOCK = re.compile(rb"(?m)^CR\r?\nCO\r?\n.*?^RS\r?\nCR\r?\n", re.DOTALL)
CONDITIONS_END = re.compile(rb"(?m)^CO\r?\nRS\r?\n")
EXTRA_IDS = {
    "action": """138 SetDialog(S:DialogFile*)
138 SetDialogue(S:DialogFile*)
198 StartDialogNoSet(O:Object*)
234 MoveGlobalObjectOffScreen(O:Object*,O:Target*)
""",
    "trigger": """0x4011 HPGT(O:Object*,I:HitPoints*)
0x4012 HPLT(O:Object*,I:HitPoints*)
0x4035 GlobalLT(S:Name*,S:Area*,I:Value*)
0x4043 InParty(O:Object*)
0x40CB InMyArea(O:Object*)
0x40DC AreaCheckAllegiance(I:Allegiance*EA)
""",
}


def block(conditions: str, actions: str, *, weight: int = 100) -> str:
    return f"IF\n{conditions}\nTHEN\n RESPONSE #{weight}\n{actions}\nEND\n"


def baseline(dialog: str = "RASAADJ", party_check: str = "InParty") -> str:
    """Three interaction blocks and one independent quest-state block.

These are authored minimal fixtures, not extracted game scripts. Their order,
state values and weights are intentionally not a captured-install fingerprint.
"""
    return (
        block('See([PC]) !Dead("Rasaad") !InMyArea("RASAAD") '
              f'!{party_check}("RASAAD") Global("GAMAZ_DEFEATED","GLOBAL",0)',
              'MoveGlobalObjectOffScreen("RASAAD",Player1) '
              f'ActionOverride("RASAAD",SetDialogue("{dialog}")) Continue()')
        + block('See([PC]) InMyArea("Rasaad") '
                f'{party_check}("Rasaad") Global("CLOUD_PEAK","LOCALS",2)',
                'ActionOverride("Rasaad",StartDialogNoSet(Player1))')
        + block('Global("GAMAZ_DEFEATED","GLOBAL",1) HPGT("Rasaad",0)',
                f'ActionOverride("rasaad",SetDialogue("{dialog}")) '
                'ActionOverride("rasaad",StartDialogNoSet(Player1))')
        + block('AreaCheck("OH3000") Global("CLOUD_PEAK","LOCALS",0)',
                'SetGlobal("CLOUD_PEAK","LOCALS",1) StartDialogNoSet(Player1)')
    )


class GamazGame(DornGame):
    def __init__(self, root: Path, *, game: str = "eet", location: str = "override",
                 script: str | bytes | None = None, absent: bool = False,
                 aliases: bool = False, sr: bool = False,
                 sibling: str | bytes | None = None) -> None:
        # Dorn's scripts provide unrelated resources that must not be changed.
        super().__init__(root, game=game)
        for name, extra in EXTRA_IDS.items():
            path = self.override / f"{name}.ids"
            path.write_text(path.read_text() + extra)
        if aliases:
            with (self.override / "action.ids").open("a") as target:
                target.write("138 AnotherDialogAlias(S:DialogFile*)\n"
                             "234 AnotherMoveAlias(O:Object*,O:Target*)\n"
                             "198 AnotherStartAlias(O:Object*)\n")
            with (self.override / "trigger.ids").open("a") as target:
                target.write("0x4043 IsValidForPartyDialogue(O:Object*)\n")
        if sr:
            (self.override / "dvsrv4.hid").write_bytes(b"synthetic SR marker\n")
            (self.override / "spwi101.spl").write_bytes(b"unrelated synthetic spell\0\xff")
        if not absent:
            if script is None:
                script = baseline()
            data = script if isinstance(script, bytes) else self.compile("RSGAMAZ", script)
            if location == "bif":
                marker = "OH1000" if game == "bgee" else "OH6000"
                write_key_and_bif(root, [(marker, "ARE", b"synthetic engine marker"),
                                         ("RSGAMAZ", "BCS", data)])
            else:
                (self.override / "rsgamaz.bcs").write_bytes(data)
        if sibling is not None:
            data = sibling if isinstance(sibling, bytes) else self.compile("RSDMNK05", sibling)
            (self.override / "rsdmnk05.bcs").write_bytes(data)
        self.before = self.files()

    def run(self, *, uninstall: bool = False):
        return weidu(self.root, SETUP_NAME, "--language", "0", "--quick-log",
                     "--force-uninstall-list" if uninstall else "--force-install-list",
                     str(COMPONENT))


def guard_bytes(game: GamazGame, newline: bytes = b"\n", *, spec: str = GUARD) -> bytes:
    """Compile an independent specification of the four added conditions."""
    compiled = game.compile("guard", block(spec, "NoAction()"))
    prefix = compiled.index(b"CO\n") + len(b"CO\n")
    end = CONDITIONS_END.search(compiled, prefix).start()
    return compiled[prefix:end].replace(b"\n", newline)


def area_guard_accepts(guard: bytes, area: str) -> bool:
    """Evaluate only this restricted OR/AreaCheck group from compiled records.

    Checking raw engine IDs avoids depending on the installer's source matcher
    or decompiler aliases. This is a condition check, not an engine simulator.
    """
    records = re.findall(rb'(?m)^TR\r?\n([^\r\n]*)\r?\n[^\r\n]*\r?\nTR\r?\n', guard)
    assert len(records) == 4, records
    head = records[0].split()
    assert tuple(map(int, head[:3])) == (0x4089, 3, 0), records[0]
    areas = []
    for record in records[1:]:
        values = record.split()
        assert tuple(map(int, values[:3])) == (0x407E, 0, 0), record
        areas.append(re.findall(rb'"([^"]*)"', record)[0].decode("ascii").upper())
    assert tuple(areas) == QUEST_AREAS, areas
    return area.upper() in areas


@unittest.skipUnless(WEIDU, "Set WEIDU to a WeiDU 249+ executable")
class RasaadGamazGuardTests(unittest.TestCase):
    def make_game(self, **kwargs) -> GamazGame:
        temporary = tempfile.TemporaryDirectory(prefix="cbm-gamaz-guard-")
        self.addCleanup(temporary.cleanup)
        return GamazGame(Path(temporary.name) / "game", **kwargs)

    def install(self, game: GamazGame) -> str:
        result, transcript = game.run()
        self.assertEqual(0, result.returncode, transcript)
        self.assertIn("SUCCESSFULLY INSTALLED", transcript)
        self.assertNotIn("ERROR", transcript)
        self.assertRegex(game.active_log(), rf"(?m)#0\s+#{COMPONENT}\b")
        return transcript

    def uninstall(self, game: GamazGame) -> None:
        result, transcript = game.run(uninstall=True)
        self.assertEqual(0, result.returncode, transcript)
        self.assertIn("SUCCESSFULLY REMOVED", transcript)
        self.assertNotRegex(game.active_log(), rf"(?m)#0\s+#{COMPONENT}\b")
        after = game.files()
        self.assertEqual([], [key for key in sorted(set(game.before) | set(after))
                              if game.before.get(key) != after.get(key)],
                         "uninstall must restore every original file byte")

    def assert_patch(self, game: GamazGame, original: bytes, patched: bytes,
                     targets: set[int], *, guard_spec: str = GUARD) -> None:
        before, after = list(BLOCK.finditer(original)), list(BLOCK.finditer(patched))
        self.assertEqual(len(before), len(after))
        self.assertGreater(len(before), 0)
        self.assertTrue(targets.issubset(range(len(before))))
        newline = b"\r\n" if original.startswith(b"SC\r\n") else b"\n"
        prefix = b"CR" + newline + b"CO" + newline
        guard = guard_bytes(game, newline, spec=guard_spec)
        restored = bytearray()
        cursor = 0
        for index, (old, new) in enumerate(zip(before, after)):
            restored.extend(patched[cursor:new.start()])
            old_block, new_block = old.group(), new.group()
            if index in targets:
                self.assertEqual(prefix + guard + old_block[len(prefix):], new_block,
                                 f"only four guard conditions may be added to block {index}")
                restored.extend(new_block[:len(prefix)] + new_block[len(prefix) + len(guard):])
            else:
                self.assertEqual(old_block, new_block, f"unrelated block {index} changed")
                restored.extend(new_block)
            cursor = new.end()
        restored.extend(patched[cursor:])
        self.assertEqual(original, bytes(restored), "script bytes outside the guards changed")
        # The exact added predicates contain no chapter cutoff, quest writes,
        # or dependent resource lookups; backtracking is still possible.
        if guard_spec == GUARD:
            for area in QUEST_AREAS:
                self.assertTrue(area_guard_accepts(guard, area))
            for area in ("AR0202", "AR2000", "BD6100", "BG2304", "OH3200"):
                self.assertFalse(area_guard_accepts(guard, area))

    def assert_only_gamaz_changed(self, game: GamazGame) -> bytes:
        files = game.files()
        self.assertEqual({GAMAZ_KEY},
                         {key for key in set(files) | set(game.before)
                          if files.get(key) != game.before.get(key)})
        return files[GAMAZ_KEY]

    def test_eet_install_reinstall_and_exact_uninstall(self) -> None:
        game = self.make_game()
        original = game.before[GAMAZ_KEY]
        self.install(game)
        patched = self.assert_only_gamaz_changed(game)
        self.assert_patch(game, original, patched, {0, 1, 2})
        installed = game.files()
        result, transcript = weidu(game.root, SETUP_NAME, "--language", "0", "--quick-log",
                                   "--force-uninstall-list", str(COMPONENT),
                                   "--force-install-list", str(COMPONENT))
        self.assertEqual(0, result.returncode, transcript)
        self.assertEqual(installed, game.files())
        self.uninstall(game)

    def test_bgee_biff_resources_without_optional_mods(self) -> None:
        game = self.make_game(game="bgee", location="bif")
        original = biff_resource(game.root, "RSGAMAZ")
        self.install(game)
        self.assert_patch(game, original, self.assert_only_gamaz_changed(game), {0, 1, 2})
        self.uninstall(game)

    def test_eet_before_and_after_dialogue_merge_with_ids_aliases_and_sr(self) -> None:
        for dialog in ("RASAADJ_", "RASAADJ"):
            for sr in (False, True):
                with self.subTest(dialog=dialog, spell_revisions=sr):
                    game = self.make_game(script=baseline(dialog, "IsValidForPartyDialogue"),
                                          aliases=True, sr=sr)
                    self.install(game)
                    self.assert_patch(game, game.before[GAMAZ_KEY],
                                      self.assert_only_gamaz_changed(game), {0, 1, 2})
                    self.uninstall(game)

    def test_reordered_or_conditions_actions_and_multiple_responses(self) -> None:
        conditions = ('OR(2) Global("OtherMod","GLOBAL",17) '
                      'Global("OtherMod","GLOBAL",19) '
                      'Global("CHAPTER","GLOBAL",18) !Dead("Rasaad")')
        weighted = (f'IF\n{conditions}\nTHEN\n'
                    ' RESPONSE #37\n Shout(111) '
                    'ActionOverride("RASAAD",SetDialogue("CUSTOM")) Wait(2)\n'
                    ' RESPONSE #63\n MoveGlobalObjectOffScreen("rasaad",Player1)\nEND\n')
        script = block('True()', 'Shout(222)') + weighted + baseline()
        game = self.make_game(script=script)
        self.install(game)
        self.assert_patch(game, game.before[GAMAZ_KEY],
                          self.assert_only_gamaz_changed(game), {1, 2, 3, 4})
        self.uninstall(game)

    def test_every_owned_action_independently_and_non_rasaad_actions_preserved(self) -> None:
        owned = [
            'MoveGlobalObjectOffScreen("RASAAD",Player1)',
            'ActionOverride("RaSaAd",SetDialog("CUSTOM"))',
            'ActionOverride("rasaad",StartDialogNoSet(Player1))',
        ]
        unrelated = [
            'MoveGlobalObjectOffScreen("OTHER",Player1)',
            'ActionOverride("OTHER",SetDialog("RASAADJ"))',
            'ActionOverride("OTHER",StartDialogNoSet("RASAAD"))',
            'StartDialogNoSet("RASAAD")',
            'SetDialog("RASAADJ")',
            'ActionOverride("RASAAD",Shout(123))',
            'SetGlobal("RASAAD","GLOBAL",1)',
        ]
        script = ''.join(block('True()', action) for action in unrelated + owned)
        game = self.make_game(script=script)
        self.install(game)
        self.assert_patch(game, game.before[GAMAZ_KEY], self.assert_only_gamaz_changed(game),
                          set(range(len(unrelated), len(unrelated) + len(owned))))
        self.uninstall(game)

    def test_new_guard_is_added_before_existing_area_and_or_groups(self) -> None:
        script = block('OR(2) AreaCheck("OH3100") AreaCheck("OH3010") '
                       'Global("CLOUD_PEAK","LOCALS",93)',
                       'ActionOverride("RASAAD",StartDialogNoSet(Player1))')
        game = self.make_game(script=script)
        self.install(game)
        self.assert_patch(game, game.before[GAMAZ_KEY], self.assert_only_gamaz_changed(game), {0})
        self.uninstall(game)

    def test_second_application_and_already_guarded_input_are_no_ops(self) -> None:
        game = self.make_game()
        self.install(game)
        again = self.make_game(script=game.files()[GAMAZ_KEY])
        self.install(again)
        self.assertEqual(again.before, again.files())
        self.uninstall(again)
        ready = self.make_game(script=block(GUARD + ' True()',
                                           'MoveGlobalObjectOffScreen("RASAAD",Player1)'))
        self.install(ready)
        self.assertEqual(ready.before, ready.files())
        self.uninstall(ready)

    def test_script_without_owned_interactions_is_reported_as_no_op(self) -> None:
        game = self.make_game(script=block('True()', 'Shout(13)'))
        transcript = self.install(game)
        self.assertRegex(transcript.lower(), r"no .*(interaction|matching|target)|0 .*block")
        self.assertEqual(game.before, game.files())
        self.uninstall(game)

    def test_crlf_keeps_existing_bytes_and_does_not_duplicate_guard(self) -> None:
        game = self.make_game()
        original = game.before[GAMAZ_KEY].replace(b"\n", b"\r\n")
        (game.override / "rsgamaz.bcs").write_bytes(original)
        game.before = game.files()
        self.install(game)
        patched = self.assert_only_gamaz_changed(game)
        self.assert_patch(game, original, patched, {0, 1, 2})
        self.assertNotIn(b"\n", patched.replace(b"\r\n", b""))
        again = self.make_game(script=patched)
        self.install(again)
        self.assertEqual(again.before, again.files())
        self.uninstall(game)

    def test_missing_scripts_install_independently_without_abort(self) -> None:
        game = self.make_game(game="bg2ee", absent=True)
        transcript = self.install(game)
        self.assertIn("RSGAMAZ.BCS is absent", transcript)
        self.assertEqual(game.before, game.files())
        self.uninstall(game)

        sibling = block('Global("MONK_SCENE","LOCALS",0)',
                        'MoveGlobalObjectOffScreen("RASAAD",Player1) '
                        'ActionOverride("RASAAD",SetDialogue("RASAADJ_")) Continue()')
        monk_only = self.make_game(game="eet", absent=True, sibling=sibling)
        transcript = self.install(monk_only)
        self.assertIn("RSGAMAZ.BCS is absent", transcript)
        installed = monk_only.files()
        self.assertEqual({SIBLING_KEY},
                         {k for k in installed if installed[k] != monk_only.before.get(k)})
        self.assert_patch(monk_only, monk_only.before[SIBLING_KEY], installed[SIBLING_KEY], {0},
                          guard_spec='AreaCheck("OH3000")')
        self.uninstall(monk_only)

    def test_damaged_scripts_are_isolated_without_aborting_sibling(self) -> None:
        source = self.make_game().before[GAMAZ_KEY]
        sibling = block('Global("MONK_SCENE","LOCALS",0)',
                        'MoveGlobalObjectOffScreen("RASAAD",Player1)')
        cases = {
            "not BCS": b"not a compiled script\n",
            "truncated": source[:len(source) // 2],
            "unclosed block": b"SC\nCR\nCO\n",
            "missing block terminator": source.replace(b"RS\nCR\n", b"RS\n", 1),
        }
        for name, payload in cases.items():
            with self.subTest(name=name):
                game = self.make_game(script=payload, sibling=sibling)
                transcript = self.install(game)
                self.assertIn("too damaged to write", transcript)
                self.assertNotIn("INSTALLED WITH WARNINGS", transcript)
                installed = game.files()
                self.assertEqual(game.before[GAMAZ_KEY], installed[GAMAZ_KEY])
                self.assert_patch(game, game.before[SIBLING_KEY], installed[SIBLING_KEY], {0},
                                  guard_spec='AreaCheck("OH3000")')
                self.uninstall(game)

    def test_sibling_monk_is_confined_to_oh3000_and_restored_on_uninstall(self) -> None:
        sibling = (block('Global("MONK_SCENE","LOCALS",0)',
                         'MoveGlobalObjectOffScreen("RASAAD",Player1) '
                         'ActionOverride("RASAAD",SetDialogue("RASAADJ_")) Continue()')
                   + block('True()', 'Shout(321)'))
        game = self.make_game(sibling=sibling)
        self.install(game)
        installed = game.files()
        self.assertEqual({GAMAZ_KEY, SIBLING_KEY},
                         {key for key in installed if installed[key] != game.before.get(key)})
        self.assert_patch(game, game.before[GAMAZ_KEY], installed[GAMAZ_KEY], {0, 1, 2})
        self.assert_patch(game, game.before[SIBLING_KEY], installed[SIBLING_KEY], {0},
                          guard_spec='AreaCheck("OH3000")')
        again = self.make_game(script=installed[GAMAZ_KEY], sibling=installed[SIBLING_KEY])
        self.install(again)
        self.assertEqual(again.before, again.files())
        self.uninstall(again)
        self.uninstall(game)

    def test_damaged_sibling_leaves_gamaz_patched_and_restores(self) -> None:
        game = self.make_game(sibling=b"SC\nCR\nCO\n")
        transcript = self.install(game)
        self.assertIn("too damaged to write", transcript)
        installed = game.files()
        self.assertEqual(game.before[SIBLING_KEY], installed[SIBLING_KEY])
        self.assert_patch(game, game.before[GAMAZ_KEY], installed[GAMAZ_KEY], {0, 1, 2})
        self.uninstall(game)

    @unittest.skipUnless(os.environ.get("CBM_GAMAZ_SCRIPTS"), "Optional copied installed script")
    def test_read_only_copy_of_real_script(self) -> None:
        source = Path(os.environ["CBM_GAMAZ_SCRIPTS"])
        originals = {path.name.upper(): path.read_bytes()
                     for path in source.iterdir() if path.is_file()}
        sibling = originals.get("RSDMNK05.BCS")
        game = self.make_game(script=originals["RSGAMAZ.BCS"], sibling=sibling)
        for name, data in originals.items():
            # ADD_SPELL.IDS is WeiDU allocation bookkeeping tied to the source
            # game's installation history, not an engine IDS table. Importing
            # it without that history makes WeiDU clear it on uninstall.
            if name.endswith(".IDS") and name != "ADD_SPELL.IDS":
                (game.override / name.lower()).write_bytes(data)
        game.before = game.files()
        self.install(game)
        installed = game.files()
        expected = {GAMAZ_KEY, SIBLING_KEY} if sibling is not None else {GAMAZ_KEY}
        self.assertEqual(expected,
                         {key for key in installed if installed[key] != game.before.get(key)})
        # The captured native script's interaction blocks are 2, 3, 4 and 8.
        # This fixture assertion is not an installation prerequisite.
        self.assert_patch(game, originals["RSGAMAZ.BCS"], installed[GAMAZ_KEY],
                          {2, 3, 4, 8})
        if sibling is not None:
            self.assert_patch(game, sibling, installed[SIBLING_KEY], {0},
                              guard_spec='AreaCheck("OH3000")')
        self.uninstall(game)
        self.assertEqual(originals, {path.name.upper(): path.read_bytes()
                                     for path in source.iterdir() if path.is_file()})


if __name__ == "__main__":
    unittest.main()
