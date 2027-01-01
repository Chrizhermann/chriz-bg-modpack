"""Accept current components using only runtime files from a release ZIP."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch
import zipfile

from lupa.lua51 import LuaRuntime

from tests import test_evandra_sorcerer as evandra
from tests import test_baeloth_spellbook as baeloth
from tests import test_campaign_xp_package as campaign
from tests import test_companion_stats as stats
from tests import test_defensive_stance_ai as stance
from tests import test_degrodel_fight as degrodel
from tests import test_dorn_ambush_camera_fix as dorn
from tests import test_rasaad_gamaz_guard as rasaad
from tests import test_edwin_redwizard as edwin
from tests import test_eet_join_xp as join_xp
from tests import test_eet_world_progression as world_prog
from tests import test_area_effects_clear_on_leave as area_effects
from tests import test_bg1_early_party_xp as early_xp
from tests import test_combat_quickloot as combat_quickloot
from tests import test_combat_targeting_qol as combat_qol
from tests import test_fast_traps as fast_traps
from tests import test_grouped_proficiencies as grouped_prof
from tests import test_spell_audio_leveling as spell_audio
from tests import test_marek_boomerang_dagger as marek
from tests import test_recruitment_xp as recruitment
from tests import test_release_archive as release_archive
from tests import test_safana_abettor as safana_abettor
from tests import test_scroll_learn_fix as scroll_learn_fix
from tests import test_unidentified_items_installer as unidentified
from tests import test_utility_xp_installer as utility
from tests import test_watchers_keep_teleporters as wk_teleports
from tests.test_evandra_portrait import ARTWORK_SHA256
from tests.test_story_utility_xp_installer import STORY_PUBLICATIONS


class NewComponentReleaseAcceptanceTests(unittest.TestCase):
    def setUp(self) -> None:
        configured = os.environ.get("CBM_RELEASE_ARCHIVE")
        if not configured:
            self.skipTest("set CBM_RELEASE_ARCHIVE to exercise a built release ZIP")
        self.archive = Path(configured).resolve()
        self.assertTrue(self.archive.is_file(), self.archive)

    @staticmethod
    def game_files(root: Path) -> dict[str, bytes]:
        return {
            name: payload for name, payload in utility._file_tree(root).items()
            if not utility._is_weidu_artifact(name)
        }

    def extract_release(self, game) -> dict[str, bytes]:
        # The shared extractor removes development TP2/runtime files first.
        # Fixtures retain only authored game data alongside the extracted ZIP.
        runtime = (game.root / utility.MOD_NAME).resolve()
        self.assertEqual(game.root.resolve(), runtime.parent)
        release_archive.ReleaseArchiveAcceptanceTests.extract_release(self, game.root)
        return self.game_files(game.root)

    def run_installer(self, game, component: int, *, uninstall: bool = False) -> tuple[int, str]:
        executable = release_archive.ReleaseArchiveAcceptanceTests.installer(self, game.root)
        result = subprocess.run(
            [
                executable, utility.SETUP_NAME,
                "--game", str(game.root),
                "--force-uninstall-list" if uninstall else "--force-install-list",
                str(component), "--language", "0", "--use-lang", "en_us",
                "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
            ],
            cwd=game.root, capture_output=True, text=True, timeout=90, check=False,
        )
        return result.returncode, result.stdout + result.stderr

    def run_component(self, game, component: int, *, uninstall: bool = False) -> None:
        returncode, transcript = self.run_installer(game, component, uninstall=uninstall)
        self.assertEqual(0, returncode, transcript)
        self.assertIn(
            "SUCCESSFULLY REMOVED" if uninstall else "SUCCESSFULLY INSTALLED",
            transcript,
        )
        pattern = rf"(?m)#0\s+#{component}\b"
        if uninstall:
            self.assertNotRegex(game.active_log(), pattern)
        else:
            self.assertRegex(game.active_log(), pattern)

    def assert_restored(self, game, component: int, before: dict[str, bytes]) -> None:
        self.run_component(game, component, uninstall=True)
        self.assertEqual(before, self.game_files(game.root))

    def test_224_extracted_conversion_with_sr_and_without_sr(self) -> None:
        for sr in (False, True):
            with self.subTest(spell_revisions=sr), tempfile.TemporaryDirectory(
                prefix="cbm-release-evandra-build-"
            ) as raw:
                game, resolved = evandra.make_game(Path(raw), sr=sr, game_type="eet")
                before = self.extract_release(game)
                self.run_component(game, 224)
                after = self.game_files(game.root)
                expected = dict(before)
                for name in ("OVERRIDE/RH#EVA.CRE", "OVERRIDE/RH#EV25.CRE"):
                    evandra.assert_conversion(before[name], after[name], resolved)
                    expected[name] = after[name]
                self.assertEqual(expected, after)
                self.assert_restored(game, 224, before)

    def test_230_234_extracted_companion_stats_install_alone_and_together(self) -> None:
        for selection in (*((component,) for component in stats.STAT_COMPONENTS),
                          tuple(stats.STAT_COMPONENTS)):
            with self.subTest(components=selection), tempfile.TemporaryDirectory(
                prefix="cbm-release-stats-"
            ) as raw:
                game = stats.stage_game(Path(raw))
                before = self.extract_release(game)
                installer = release_archive.ReleaseArchiveAcceptanceTests.installer(self, game.root)
                result = stats.run_component(installer, game, selection)
                transcript = result.stdout + result.stderr
                self.assertEqual(0, result.returncode, transcript)
                self.assertEqual(len(selection), transcript.count("SUCCESSFULLY INSTALLED"))
                # The stat fixture has no log helper; utility's reads only game.root.
                log = utility.SyntheticGame.active_log(game)
                for component in selection:
                    self.assertRegex(log, rf"(?m)#0\s+#{component}\b")
                # Every game file outside the selected families keeps its bytes.
                self.assertEqual(
                    stats.expected_tree(before, selection, prefix="OVERRIDE/"),
                    self.game_files(game.root),
                )
                uninstall = stats.run_component(installer, game, selection, uninstall=True)
                transcript = uninstall.stdout + uninstall.stderr
                self.assertEqual(0, uninstall.returncode, transcript)
                self.assertIn("SUCCESSFULLY REMOVED", transcript)
                self.assertNotRegex(
                    utility.SyntheticGame.active_log(game), r"(?m)#0\s+#23[0-4]\b"
                )
                self.assertEqual(before, self.game_files(game.root))

    def test_235_extracted_baeloth_with_sr_and_without_sr(self) -> None:
        for sr in (False, True):
            with self.subTest(spell_revisions=sr), tempfile.TemporaryDirectory(
                prefix="cbm-release-baeloth-"
            ) as raw:
                game, spells = baeloth.make_game(Path(raw), sr=sr)
                game.before = self.extract_release(game)
                bundled = release_archive.ReleaseArchiveAcceptanceTests.installer(self, game.root)
                with patch.object(baeloth, "WEIDU", bundled):
                    baeloth.assert_success(game, spells, sr=sr)

    def test_236_extracted_edwin_slots_and_amulet(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-edwin-") as raw:
            game = edwin.make_game(Path(raw), shuffled=True)
            game.before = self.extract_release(game)
            bundled = release_archive.ReleaseArchiveAcceptanceTests.installer(self, game.root)
            # Edwin shares the same invocation helper but reads all runtime
            # source from the extracted archive, never the development checkout.
            with patch.object(baeloth, "WEIDU", bundled):
                edwin.assert_success(game)

    def test_237_238_extracted_recruitment_xp_reads_the_shared_block_library(self) -> None:
        # 237/238 include the join-XP block reader they share with 239.
        for component in recruitment.COMPONENTS:
            with self.subTest(component=component), tempfile.TemporaryDirectory(
                prefix="cbm-release-recruitment-"
            ) as raw:
                game = recruitment.make_game(Path(raw), game_type="eet", sr=True, party_aliases=True)
                game.before = self.extract_release(game)
                bundled = release_archive.ReleaseArchiveAcceptanceTests.installer(self, game.root)
                with patch.object(recruitment, "WEIDU", bundled):
                    recruitment.assert_installed(game, component)
                    recruitment.assert_uninstalled(game, component)

    def test_239_extracted_eet_join_xp_with_sr_and_without_sr(self) -> None:
        for sr in (False, True):
            with self.subTest(spell_revisions=sr), tempfile.TemporaryDirectory(
                prefix="cbm-release-join-xp-"
            ) as raw:
                game = join_xp.make_game(Path(raw), sr=sr)
                game.before = self.extract_release(game)
                bundled = release_archive.ReleaseArchiveAcceptanceTests.installer(self, game.root)
                with patch.object(join_xp, "WEIDU", bundled):
                    join_xp.assert_installed(game)
                    join_xp.assert_uninstalled(game)

    def test_225_extracted_portrait_has_approved_hash_and_changes_only_portraits(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-evandra-portrait-") as raw:
            game = utility.SyntheticGame(Path(raw) / "game", game="eet", eeex=False)
            for index, name in enumerate(("rh#eva", "rh#ev25", "rh#evamp", "rh#evmes")):
                (game.override / f"{name}.cre").write_bytes(evandra.make_cre(variant=index))
            (game.override / "rh#eval.bmp").write_bytes(b"previous portrait\r\n\x00\xff")
            before = self.extract_release(game)
            artwork = (game.root / utility.MOD_NAME / "portraits/evandra/rh#eval.bmp").read_bytes()
            self.assertEqual(ARTWORK_SHA256, hashlib.sha256(artwork).hexdigest())
            self.run_component(game, 225)
            expected = dict(before)
            expected["OVERRIDE/RH#EVAL.BMP"] = artwork
            for name in ("RH#EVA", "RH#EV25", "RH#EVAMP"):
                key = f"OVERRIDE/{name}.CRE"
                creature = bytearray(before[key])
                creature[0x34:0x44] = b"rh#evaL\0" * 2
                expected[key] = bytes(creature)
            self.assertEqual(expected, self.game_files(game.root))
            self.assert_restored(game, 225, before)

    def test_611_extracted_runtime_preserves_xp_tables_and_previous_resources(self) -> None:
        for location in ("bif", "override"):
            with self.subTest(table_location=location), tempfile.TemporaryDirectory(
                prefix="cbm-release-story-xp-"
            ) as raw:
                game = utility.SyntheticGame(
                    Path(raw) / "game", game="eet", table_location=location,
                    missing_tables=("XPLEVEL.2DA",),
                )
                for name in STORY_PUBLICATIONS:
                    (game.override / name.lower()).write_bytes(
                        f"-- previous {name}\r\n".encode("ascii") + b"\x00\xff"
                    )
                before = self.extract_release(game)
                self.run_component(game, 611)
                expected = dict(before)
                for name in STORY_PUBLICATIONS:
                    expected[f"OVERRIDE/{name.upper()}"] = (
                        game.root / utility.MOD_NAME / "story-utility-xp" / name.lower()
                    ).read_bytes()
                table = (game.override / "cbmxpb.2da").read_bytes()  # Linux WeiDU writes lowercase
                self.assertTrue(table.startswith(b"2DA V1.0"))
                self.assertTrue(all(row in table for row in (b"PICK_LOCK", b"DISARM_TRAP", b"LEARN_SPELL")))
                expected["OVERRIDE/CBMXPB.2DA"] = table
                # Full-tree equality protects the BIFF/KEY, an override XPBONUS,
                # every unrelated resource, and absence of an XPLEVEL dependency.
                self.assertEqual(expected, self.game_files(game.root))
                self.assert_restored(game, 611, before)

    def test_630_extracted_installer_updates_only_toy_loader_and_owned_resources(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-unidentified-") as raw:
            temporary = Path(raw)
            # The fixture copies an installer but does not execute it while
            # constructing its toy game. Bootstrap from the ZIP if needed.
            fixture_weidu = unidentified.WEIDU_SOURCE
            if fixture_weidu is None:
                fixture_weidu = temporary / "fixture-weidu.exe"
                with zipfile.ZipFile(self.archive) as archive:
                    fixture_weidu.write_bytes(archive.read("setup-chriz-bg-modpack.exe"))
            with patch.object(unidentified, "WEIDU_SOURCE", fixture_weidu):
                game = unidentified.SyntheticGame(
                    temporary / "game", game="eet", preexisting_publications=True
                )
            before = self.extract_release(game)
            self.assertTrue(before["BALDUR.EXE"].startswith(b"synthetic Baldur.exe"))
            self.run_component(game, 630)
            after = self.game_files(game.root)
            source = game.root / utility.MOD_NAME / "unidentified-items"
            allowed = {f"OVERRIDE/{name.upper()}" for name in unidentified.PUBLICATIONS}
            allowed.add("INFINITYLOADER.DB")
            for name in ("CBMNTRLI", "CBMNTRLG", "CBMNTRLP"):
                key = f"OVERRIDE/{name}.BAM"
                self.assertNotIn(key, after)
            self.assertEqual(set(before) | allowed, set(after))
            for name, payload in before.items():
                if name not in allowed:
                    self.assertEqual(payload, after[name], name)
            self.assertIn(unidentified.LOADER_DB, after["INFINITYLOADER.DB"])
            loader = after["INFINITYLOADER.DB"].decode("ascii")
            self.assertEqual(1, loader.count("[Foreign::Hook]"))
            for row in unidentified._catalog_rows(source / "hooks.2da"):
                label = f"[CBMID::{row['ROW']}]"
                self.assertEqual(1, loader.count(label))
                section = loader.split(label, 1)[1].split("[", 1)[0]
                self.assertIn(f"Pattern={row['PATTERN']}", section)
                self.assertIn(f"Operations=ADD {row['CALL_OFFSET']}", section)
            for name in ("M_CBMID.lua", "CBMID.lua"):
                self.assertEqual(
                    (source / name.lower()).read_bytes(), after[f"OVERRIDE/{name.upper()}"]
                )
            self.assertNotEqual(before["OVERRIDE/CBMID.MRK"], after["OVERRIDE/CBMID.MRK"])
            lua = LuaRuntime()
            lua.execute(after["OVERRIDE/CBMIDCFG.LUA"].decode("ascii"))
            lua.execute(after["OVERRIDE/CBMID.LUA"].decode("utf-8"))
            self.assertGreater(lua.globals().CBMID.validate(lua.globals().CBMID_Config), 0)
            self.assert_restored(game, 630, before)

    def test_640_extracted_adapter_updates_util_before_legacy_ui_captures_t(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-legacy-ui-") as raw:
            game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=False)
            original_util = (
                b"-- synthetic current UI text provider\r\n"
                b"function getUiString(key) return 'translated:' .. key end\r\n"
            )
            legacy_loader = (
                b"local translate = t\r\n"
                b"legacy_ui_message = translate('UI_LABEL')\r\n"
            )
            (game.override / "util.lua").write_bytes(original_util)
            (game.override / "m_duiload.lua").write_bytes(legacy_loader)
            before = self.extract_release(game)
            self.run_component(game, 640)
            after = self.game_files(game.root)
            self.assertTrue(after["OVERRIDE/UTIL.LUA"].startswith(original_util))
            expected = dict(before)
            expected["OVERRIDE/UTIL.LUA"] = after["OVERRIDE/UTIL.LUA"]
            self.assertEqual(expected, after)
            lua = LuaRuntime()
            lua.execute(after["OVERRIDE/UTIL.LUA"].decode("utf-8"))
            lua.execute("assert(type(t) == 'function'); assert(t == getUiString)")
            lua.execute(after["OVERRIDE/M_DUILOAD.LUA"].decode("utf-8"))
            self.assertEqual("translated:UI_LABEL", lua.globals().legacy_ui_message)
            self.assert_restored(game, 640, before)


    def test_135_extracted_dorn_fix_unlocks_camera_and_restores_scripts(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-dorn-") as raw:
            game = dorn.DornGame(Path(raw) / "game")
            before = self.extract_release(game)
            cut, senjack = before[dorn.CUT_KEY], before[dorn.SENJACK_KEY]
            self.run_component(game, 135)
            after = self.game_files(game.root)
            self.assertEqual({dorn.CUT_KEY, dorn.SENJACK_KEY},
                             {name for name in after if after[name] != before.get(name)})
            self.assertIsNone(dorn.LOCK_HEAD.search(after[dorn.CUT_KEY]))
            self.assertEqual(dorn.without_locks(cut), after[dorn.CUT_KEY])
            self.assertTrue(after[dorn.SENJACK_KEY].endswith(senjack.split(b"\n", 1)[1]))
            self.assertIn(b"CBM_DornAmbushUnlock", after[dorn.SENJACK_KEY])
            self.assert_restored(game, 135, before)

    def test_136_extracted_rasaad_guard_confines_scripts_and_restores(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-rasaad-") as raw:
            game = rasaad.GamazGame(Path(raw) / "game", sibling=rasaad.block(
                'Global("MONK_SCENE","LOCALS",0)',
                'MoveGlobalObjectOffScreen("RASAAD",Player1)',
            ))
            before = self.extract_release(game)
            self.run_component(game, 136)
            after = self.game_files(game.root)
            self.assertEqual({rasaad.GAMAZ_KEY, rasaad.SIBLING_KEY},
                             {name for name in after if after[name] != before.get(name)})
            rasaad.RasaadGamazGuardTests.assert_patch(
                self, game, before[rasaad.GAMAZ_KEY], after[rasaad.GAMAZ_KEY], {0, 1, 2}
            )
            rasaad.RasaadGamazGuardTests.assert_patch(
                self, game, before[rasaad.SIBLING_KEY], after[rasaad.SIBLING_KEY], {0},
                guard_spec='AreaCheck("OH3000")',
            )
            self.assert_restored(game, 136, before)

    def test_670_extracted_marek_dagger_installs_with_or_without_bg1npc_and_restores(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-marek-") as raw:
            game = marek.MarekGame(Path(raw) / "game")
            before = self.extract_release(game)
            self.run_component(game, 670)
            after = self.game_files(game.root)
            self.assertEqual(set(marek.MAREK_KEYS), marek.changed(before, after))
            for key in marek.MAREK_KEYS:
                self.assertEqual(marek.with_dagger(before[key]), marek.items_and_slots(after[key]))
            self.assert_restored(game, 670, before)
        with tempfile.TemporaryDirectory(prefix="cbm-release-marek-bg1npc-") as raw:
            game = marek.MarekGame(Path(raw) / "game",
                                   resources=marek.default_resources("eet", quest=True))
            before = self.extract_release(game)
            self.run_component(game, 670)
            after = self.game_files(game.root)
            for key in marek.MAREK_KEYS:
                self.assertEqual(marek.with_dagger(before[key]), marek.items_and_slots(after[key]))
            self.assert_restored(game, 670, before)

    def test_660_extracted_degrodel_choice_installs_and_restores_dialog(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-degrodel-") as raw:
            game = degrodel.make_game(
                Path(raw), degrodel.make_dialog(stalker="STALKE_", interjections=True))
            game.before = self.extract_release(game)
            bundled = release_archive.ReleaseArchiveAcceptanceTests.installer(self, game.root)
            with patch.object(degrodel, "WEIDU", bundled):
                degrodel.install(game)
                degrodel.assert_choice(game, handin_state=4)
                result, transcript = degrodel.run(game, uninstall=True)
            self.assertEqual(0, result.returncode, transcript)
            restored = self.game_files(game.root)
            # WeiDU keeps appended dialog.tlk strings; everything else is restored.
            restored.pop(degrodel.TLK_KEY)
            expected = dict(game.before)
            expected.pop(degrodel.TLK_KEY)
            self.assertEqual(expected, restored)

    def test_460_extracted_party_ai_gate_installs_and_restores(self) -> None:
        weidu = stance.find_weidu()
        if weidu is None:
            self.skipTest("set WEIDU_BIN to compile authored script fixtures")
        with tempfile.TemporaryDirectory(prefix="cbm-release-stance-") as raw:
            game = stance.stage_game(Path(raw), weidu)
            before = self.extract_release(game)
            self.run_component(game, 460)
            after = self.game_files(game.root)
            self.assertEqual(stance.expected_tree(game, before, prefix="OVERRIDE/"), after)
            self.assert_restored(game, 460, before)

    # 650/651/652: campaign XP banking and its two mutually exclusive cap modes.
    # Expected bytes come from the extracted ZIP, never the development checkout.
    def shipped_campaign_file(self, game, name: str) -> bytes:
        return (game.root / campaign.package.PACKAGE / name).read_bytes()

    def expected_bank(self, game, before: dict[str, bytes], config: str) -> dict[str, bytes]:
        expected = dict(before)
        for name in campaign.PUBLICATIONS:
            expected["OVERRIDE/" + name.upper()] = self.shipped_campaign_file(game, name)
        expected["OVERRIDE/CBMBKCFG.LUA"] = self.shipped_campaign_file(game, config)
        expected["OVERRIDE/CBMBXPL.2DA"] = (
            game.root / utility.MOD_NAME / "data/progression/xplevel.2da").read_bytes()
        return expected

    def assert_campaign_runtime_shipped(self, game) -> None:
        # The bank loads these modules and DLLs from the mod folder at game start,
        # so every packaged file must be in the ZIP with its reviewed bytes.
        package_root = game.root / campaign.package.PACKAGE
        manifest = json.loads((package_root / "package-manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(manifest["files"])
        for name, entry in manifest["files"].items():
            path = package_root / name
            self.assertTrue(path.is_file(), f"release ZIP lacks {path}")
            self.assertEqual(entry["sha256"], hashlib.sha256(path.read_bytes()).hexdigest(), name)
        for name in campaign.PUBLICATIONS | {"cbmbksoa.lua", "cbmbkchp.lua"}:
            self.assertTrue((package_root / name).is_file(), f"release ZIP lacks {name}")

    def assert_skipped(self, game, component: int) -> None:
        files = self.game_files(game.root)
        returncode, transcript = self.run_installer(game, component)
        self.assertEqual(0, returncode, transcript)
        self.assertIn("SKIPPING:", transcript)
        self.assertNotIn("SUCCESSFULLY INSTALLED", transcript)
        self.assertNotRegex(game.active_log(), rf"(?m)#0\s+#{component}\b")
        self.assertEqual(files, self.game_files(game.root))

    def test_650_extracted_bank_publishes_its_runtime_and_restores_the_fixture(self) -> None:
        for prior in (False, True):
            with self.subTest(prior_publications=prior), tempfile.TemporaryDirectory(
                prefix="cbm-release-bank-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="eet")
                campaign.native_headers(game)
                if prior:
                    for name in campaign.PUBLICATIONS:
                        (game.override / name).write_bytes(b"foreign prior bytes\x00\xff\r\n")
                before = self.extract_release(game)
                self.assert_campaign_runtime_shipped(game)
                self.run_component(game, 650)
                self.assertEqual(
                    self.expected_bank(game, before, "cbmbkcfg.lua"), self.game_files(game.root)
                )
                self.assert_restored(game, 650, before)

    def test_651_extracted_soa_cap_installs_on_650_and_excludes_652(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-bank-soa-") as raw:
            game = utility.SyntheticGame(Path(raw) / "game", game="eet")
            campaign.native_headers(game)
            before = self.extract_release(game)
            self.assert_skipped(game, 651)  # requires 650
            self.run_component(game, 650)
            base = self.game_files(game.root)
            self.run_component(game, 651)
            soa = self.expected_bank(game, before, "cbmbksoa.lua")
            self.assertEqual(soa, self.game_files(game.root))
            self.assert_skipped(game, 652)  # mutually exclusive with 651
            self.assert_restored(game, 651, base)
            self.assert_restored(game, 650, before)

    def test_652_extracted_chapter_caps_gate_vanilla_bainvi_once_and_restore(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-chapter-caps-") as raw:
            game = campaign.chapter_game(Path(raw), campaign.BAINVI_VANILLA)
            before = self.extract_release(game)
            self.assert_skipped(game, 652)  # requires 650
            self.run_component(game, 650)
            base = self.game_files(game.root)
            self.run_component(game, 652)
            after = self.game_files(game.root)
            self.assertEqual(
                self.shipped_campaign_file(game, "cbmbkchp.lua"), after["OVERRIDE/CBMBKCFG.LUA"]
            )
            self.assertEqual({"OVERRIDE/BAINVI.BCS", "OVERRIDE/CBMBKCFG.LUA"},
                             {name for name in after if after[name] != base.get(name)})
            self.assertEqual(set(base), set(after))
            bundled = release_archive.ReleaseArchiveAcceptanceTests.installer(self, game.root)
            with patch.object(recruitment, "WEIDU", bundled):
                patched = recruitment.decompile_script(game, "BAINVI")
            self.assertEqual(1, patched.count(campaign.CHAPTER_GATE))
            self.assertIn('StartCutScene("CUTBA01")', patched)
            self.assertIn('Global("BA_START_SCENE","MYAREA",0)', patched)
            self.assert_skipped(game, 651)  # mutually exclusive with 652
            self.assert_restored(game, 652, base)
            self.assert_restored(game, 650, before)

    def test_652_extracted_other_entrance_is_gated_and_unreadable_file_is_isolated(self) -> None:
        for layout, bainvi in sorted(campaign.UNRECOGNISED_BAINVI.items()):
            with self.subTest(layout=layout), tempfile.TemporaryDirectory(
                prefix="cbm-release-chapter-overwrite-"
            ) as raw:
                game = campaign.chapter_game(Path(raw), bainvi)
                before = self.extract_release(game)
                self.run_component(game, 650)
                base = self.game_files(game.root)
                returncode, transcript = self.run_installer(game, 652)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertNotIn("INSTALLED WITH WARNINGS", transcript)
                if layout == "not_compiled":
                    self.assertIn("too damaged to write", transcript)
                    self.assertEqual(before["OVERRIDE/BAINVI.BCS"],
                                     (game.override / "bainvi.bcs").read_bytes())
                else:
                    bundled = release_archive.ReleaseArchiveAcceptanceTests.installer(self, game.root)
                    with patch.object(recruitment, "WEIDU", bundled):
                        patched = recruitment.decompile_script(game, "BAINVI")
                    self.assertEqual(1, patched.count(campaign.CHAPTER_GATE))
                    self.assertIn('StartCutScene("OMBA01")', patched)
                self.assert_restored(game, 652, base)
                self.assert_restored(game, 650, before)

    def test_680_extracted_eet_world_progression_installs_and_restores(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-world-prog-") as raw:
            weidu = world_prog.WEIDU
            if weidu is None:
                with zipfile.ZipFile(self.archive) as archive:
                    tmp_exe = Path(raw) / "_tmp_weidu.exe"
                    tmp_exe.write_bytes(archive.read("setup-chriz-bg-modpack.exe"))
                    weidu = tmp_exe
            game_dir = world_prog.stage_eet_game(Path(raw), Path(weidu), game="eet")
            game = types.SimpleNamespace(root=game_dir)
            game.active_log = lambda: utility.SyntheticGame.active_log(game)
            before = self.extract_release(game)
            self.run_component(game, 680)
            after = self.game_files(game.root)
            self.assertNotIn("CHITIN.KEY", {k for k in after if after[k] != before.get(k)})
            bundled = Path(release_archive.ReleaseArchiveAcceptanceTests.installer(self, game.root))
            areas, edges = world_prog.parse_wmp((game.root / "override" / "worldmap.wmp").read_bytes())
            by_name = {name: flags for name, flags, _, _ in areas}
            self.assertEqual(0, by_name["BD7000"])
            self.assertNotIn("BG4800", {dst for dst, _, _, _ in edges[("AR0020", 0)]})
            self.assertIn(("BD3000", "ExitN", 5, 1), edges[("BD7400", 2)])
            self.assertIn('RemoveWorldmapAreaFlag("BG4800",15)', world_prog.decompile_bcs(bundled, game.root, "AR0602"))
            self.assertIn("RemoveAreaFlag(NOTRAVEL)", world_prog.decompile_bcs(bundled, game.root, "BD3000"))
            self.assertIn('ActionOverride("BDJEGG",DestroySelf())', world_prog.decompile_bcs(bundled, game.root, "BD2100"))
            self.assert_restored(game, 680, before)

    def test_690_extracted_fast_traps_installs_with_and_without_eeex_and_restores(self) -> None:
        shipped = (
            Path(__file__).resolve().parents[1] / "chriz-bg-modpack/fast-traps/m_czft.lua"
        ).read_bytes()
        for eeex, prior in ((True, None), (True, b"-- standalone quick mod\r\n\xff"), (False, None)):
            with self.subTest(eeex=eeex, prior=prior is not None), tempfile.TemporaryDirectory(
                prefix="cbm-release-fast-traps-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                if prior is not None:
                    (game.override / "m_czft.lua").write_bytes(prior)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 690)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#690\b")
                after = self.game_files(game.root)
                expected = dict(before)
                if eeex:
                    expected["OVERRIDE/M_CZFT.LUA"] = shipped
                else:
                    self.assertIn(
                        "[CBM fast traps] Inactive: EEex (override/M___EEex.lua) was not found.",
                        transcript,
                    )
                self.assertEqual(expected, after)
                self.assertEqual(shipped, fast_traps.SOURCE.read_bytes())
                self.assert_restored(game, 690, before)

    def test_470_extracted_scroll_learn_fix_installs_with_and_without_eeex_and_restores(self) -> None:
        shipped = (
            Path(__file__).resolve().parents[1] / "chriz-bg-modpack/scroll-learn/m_czsl.lua"
        ).read_bytes()
        for eeex, prior in ((True, None), (True, b"-- prior scroll fix\r\n\xff"), (False, None)):
            with self.subTest(eeex=eeex, prior=prior is not None), tempfile.TemporaryDirectory(
                prefix="cbm-release-scroll-learn-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                if prior is not None:
                    (game.override / "m_czsl.lua").write_bytes(prior)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 470)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#470\b")
                after = self.game_files(game.root)
                expected = dict(before)
                if eeex:
                    expected["OVERRIDE/M_CZSL.LUA"] = shipped
                else:
                    self.assertIn(
                        "[CBM scroll learn fix] Inactive: EEex (override/M___EEex.lua) was not found.",
                        transcript,
                    )
                self.assertEqual(expected, after)
                self.assertEqual(shipped, scroll_learn_fix.SOURCE.read_bytes())
                self.assert_restored(game, 470, before)

    def test_695_extracted_bg1_early_party_xp_installs_with_and_without_eeex_and_restores(self) -> None:
        shipped = (
            Path(__file__).resolve().parents[1] / "chriz-bg-modpack/bg1-early-party-xp/m_czxpbg.lua"
        ).read_bytes()
        for mode, eeex, prior in (("eet", True, None), ("eet", True, b"-- prior early xp\r\n\xff"),
                                  ("eet", False, None), ("bg2ee", True, None), ("bgee", True, None)):
            with self.subTest(mode=mode, eeex=eeex, prior=prior is not None), tempfile.TemporaryDirectory(
                prefix="cbm-release-early-xp-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game=mode, eeex=eeex)
                if prior is not None:
                    (game.override / "m_czxpbg.lua").write_bytes(prior)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 695)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#695\b")
                after = self.game_files(game.root)
                expected = dict(before)
                if eeex:
                    expected["OVERRIDE/M_CZXPBG.LUA"] = shipped
                else:
                    self.assertIn(
                        "[CBM early-party XP] EEex (override/M___EEex.lua) was not found.",
                        transcript,
                    )
                self.assertEqual(expected, after)
                self.assertEqual(shipped, early_xp.SOURCE.read_bytes())
                self.assert_restored(game, 695, before)

    def test_697_extracted_watchers_keep_teleporters_installs_and_restores(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-wk-teleports-") as raw:
            game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=False)
            wk_teleports._stage_ids(game)
            (game.override / "cut202a.bcs").write_bytes(b"SC\r\nCR\r\n")
            before = self.extract_release(game)
            returncode, transcript = self.run_installer(game, 697)
            self.assertEqual(0, returncode, transcript)
            self.assertIn("SUCCESSFULLY INSTALLED", transcript)
            self.assertRegex(game.active_log(), r"(?m)#0\s+#697\b")
            after = self.game_files(game.root)
            for name in wk_teleports.EXPECTED_SCRIPTS:
                self.assertIn(f"OVERRIDE/{name}.BCS", after)
            self.assert_restored(game, 697, before)

    def test_698_extracted_area_effects_clear_installs_with_and_without_eeex_and_restores(self) -> None:
        shipped = (
            Path(__file__).resolve().parents[1] / "chriz-bg-modpack/area-effects-clear/m_czrmfx.lua"
        ).read_bytes()
        for eeex, prior in ((True, None), (True, b"-- prior room fix\r\n\xff"), (False, None)):
            with self.subTest(eeex=eeex, prior=prior is not None), tempfile.TemporaryDirectory(
                prefix="cbm-release-area-effects-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="eet", eeex=eeex)
                if prior is not None:
                    (game.override / "m_czrmfx.lua").write_bytes(prior)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 698)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#698\b")
                after = self.game_files(game.root)
                expected = dict(before)
                if eeex:
                    expected["OVERRIDE/M_CZRMFX.LUA"] = shipped
                else:
                    self.assertIn(
                        "[CBM room effects] Inactive: EEex (override/M___EEex.lua) was not found.",
                        transcript,
                    )
                self.assertEqual(expected, after)
                self.assertEqual(shipped, area_effects.SOURCE.read_bytes())
                self.assert_restored(game, 698, before)

    def test_696_extracted_combat_quickloot_installs_with_and_without_eeex_and_restores(self) -> None:
        shipped = (
            Path(__file__).resolve().parents[1] / "chriz-bg-modpack/combat-quickloot/m_czql.lua"
        ).read_bytes()
        for eeex, prior in ((True, None), (True, b"-- prior combat quickloot\r\n\xff"), (False, None)):
            with self.subTest(eeex=eeex, prior=prior is not None), tempfile.TemporaryDirectory(
                prefix="cbm-release-combat-quickloot-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                if prior is not None:
                    (game.override / "m_czql.lua").write_bytes(prior)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 696)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#696\b")
                after = self.game_files(game.root)
                expected = dict(before)
                if eeex:
                    expected["OVERRIDE/M_CZQL.LUA"] = shipped
                else:
                    self.assertIn(
                        "[CBM combat quick loot] Inactive: EEex (override/M___EEex.lua) was not found.",
                        transcript,
                    )
                self.assertEqual(expected, after)
                self.assertEqual(shipped, combat_quickloot.SOURCE.read_bytes())
                self.assert_restored(game, 696, before)

    def test_699_700_extracted_unpaused_inventory_installs_with_and_without_eeex_and_restores(self) -> None:
        shipped_runtime = (
            Path(__file__).resolve().parents[1] / "chriz-bg-modpack/unpaused-inventory/m_czinvu.lua"
        ).read_bytes()
        variants = (
            (699, "czinvu_always.lua"),
            (700, "czinvu_combat.lua"),
        )
        for component, cfg_name in variants:
            shipped_cfg = (
                Path(__file__).resolve().parents[1] / "chriz-bg-modpack/unpaused-inventory" / cfg_name
            ).read_bytes()
            for eeex, prior in ((True, None), (True, b"-- prior unpaused inv\r\n\xff"), (False, None)):
                with self.subTest(component=component, eeex=eeex, prior=prior is not None), tempfile.TemporaryDirectory(
                    prefix=f"cbm-release-unpaused-inv-{component}-"
                ) as raw:
                    game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                    if prior is not None:
                        (game.override / "m_czinvu.lua").write_bytes(prior)
                        (game.override / "czinvucf.lua").write_bytes(prior)
                    before = self.extract_release(game)
                    returncode, transcript = self.run_installer(game, component)
                    self.assertEqual(0, returncode, transcript)
                    self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                    self.assertRegex(game.active_log(), rf"(?m)#0\s+#{component}\b")
                    after = self.game_files(game.root)
                    expected = dict(before)
                    if eeex:
                        expected["OVERRIDE/CZINVUCF.LUA"] = shipped_cfg
                        expected["OVERRIDE/M_CZINVU.LUA"] = shipped_runtime
                    else:
                        self.assertIn(
                            "[CBM unpaused inventory] Inactive: EEex (override/M___EEex.lua) was not found.",
                            transcript,
                        )
                    self.assertEqual(expected, after)
                    self.assert_restored(game, component, before)

    def test_701_extracted_store_vigilance_installs_with_and_without_eeex_and_restores(self) -> None:
        src_dir = Path(__file__).resolve().parents[1] / "chriz-bg-modpack/store-vigilance"
        shipped_czstl = (src_dir / "czstl.lua").read_bytes()
        shipped_m = (src_dir / "m_czstl.lua").read_bytes()
        shipped_menu = (src_dir / "czstl.menu").read_bytes()
        for eeex in (True, False):
            with self.subTest(eeex=eeex), tempfile.TemporaryDirectory(
                prefix="cbm-release-store-vig-701-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 701)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#701\b")
                after = self.game_files(game.root)
                expected = dict(before)
                if eeex:
                    expected["OVERRIDE/CZSTL.LUA"] = shipped_czstl
                    expected["OVERRIDE/M_CZSTL.LUA"] = shipped_m
                    expected["OVERRIDE/CZSTL.MENU"] = shipped_menu
                else:
                    self.assertIn(
                        "[CBM store vigilance] Inactive: EEex (override/M___EEex.lua) was not found.",
                        transcript,
                    )
                self.assertEqual(expected, after)
                self.assert_restored(game, 701, before)

    def test_702_extracted_grouped_proficiencies_installs_and_restores(self) -> None:
        for mode in ("bg2ee", "iwdee"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory(
                prefix=f"cbm-release-gp702-{mode}-"
            ) as raw:
                game = grouped_prof.SyntheticGroupedProfGame(Path(raw) / "game", mode=mode)
                before = {k: v for k, v in utility._file_tree(game.root).items() if not utility._is_weidu_artifact(k)}
                # Replace development TP2/runtime with release-archive contents.
                release_archive.ReleaseArchiveAcceptanceTests.extract_release(self, game.root)
                before_release = self.game_files(game.root)
                executable = release_archive.ReleaseArchiveAcceptanceTests.installer(self, game.root)
                res = subprocess.run(
                    [
                        executable, utility.SETUP_NAME,
                        "--game", str(game.root),
                        "--force-install-list", "702", "--language", "0", "--use-lang", "en_us",
                        "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
                    ],
                    cwd=game.root, capture_output=True, text=True, timeout=60, check=False,
                )
                self.assertEqual(0, res.returncode, res.stdout + res.stderr)
                self.assertIn("SUCCESSFULLY INSTALLED", res.stdout + res.stderr)
                self.assertEqual(90, game.override_file("WP89.ITM").read_bytes()[0x31])
                self.assertEqual(95, game.override_file("WP94.ITM").read_bytes()[0x31])
                uninst = subprocess.run(
                    [
                        executable, utility.SETUP_NAME,
                        "--game", str(game.root),
                        "--force-uninstall-list", "702", "--language", "0", "--use-lang", "en_us",
                        "--no-exit-pause", "--noautoupdate", "--no-auto-tp2", "--quick-log",
                    ],
                    cwd=game.root, capture_output=True, text=True, timeout=60, check=False,
                )
                self.assertEqual(0, uninst.returncode, uninst.stdout + uninst.stderr)
                after_release = {k: v for k, v in self.game_files(game.root).items() if not k.endswith("DIALOG.TLK")}
                expected_release = {k: v for k, v in before_release.items() if not k.endswith("DIALOG.TLK")}
                self.assertEqual(expected_release, after_release)

    def test_703_extracted_spell_audio_installs_with_and_without_eeex_and_restores(self) -> None:
        src_dir = Path(__file__).resolve().parents[1] / "chriz-bg-modpack/spell-audio"
        shipped_lua = (src_dir / "m_cbmsnd.lua").read_bytes()
        shipped_db = (src_dir / "cbmsnd.db").read_bytes()
        for eeex in (True, False):
            with self.subTest(eeex=eeex), tempfile.TemporaryDirectory(
                prefix="cbm-release-audio703-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                (game.override / "grease.pro").write_bytes(spell_audio._make_pro("EFF_M31A", "EFF_M31B"))
                (game.override / "web.pro").write_bytes(spell_audio._make_pro("TRA_47", "EFF_M19"))
                if eeex:
                    (game.root / "EEex_scripts" / "extra_pattern_dbs").mkdir(parents=True, exist_ok=True)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 703)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#703\b")
                after = self.game_files(game.root)
                self.assertEqual(b"CBMGRFIR", after["OVERRIDE/GREASE.PRO"][0x10:0x18])
                self.assertEqual(b"CBMWEBHT", after["OVERRIDE/WEB.PRO"][0x18:0x20])
                for stem in spell_audio.ALL_WAVS:
                    self.assertEqual(
                        (src_dir / "wav" / f"{stem}.wav").read_bytes(),
                        after[f"OVERRIDE/{stem.upper()}.WAV"],
                    )
                if eeex:
                    self.assertEqual(shipped_lua, after["OVERRIDE/M_CBMSND.LUA"])
                    self.assertEqual(shipped_db, after["EEEX_SCRIPTS/EXTRA_PATTERN_DBS/CBMSND.DB"])
                self.assert_restored(game, 703, before)

    def test_704_extracted_combat_qol_installs_with_and_without_eeex_and_restores(self) -> None:
        src_dir = Path(__file__).resolve().parents[1] / "chriz-bg-modpack/combat-qol"
        for eeex in (True, False):
            with self.subTest(eeex=eeex), tempfile.TemporaryDirectory(
                prefix="cbm-release-qol704-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                if eeex:
                    (game.root / "EEex_scripts" / "extra_pattern_dbs").mkdir(parents=True, exist_ok=True)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 704)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#704\b")
                after = self.game_files(game.root)
                for src_name, dest_key in combat_qol.EXPECTED_FILES:
                    if eeex:
                        self.assertEqual((src_dir / src_name).read_bytes(), after[dest_key])
                    else:
                        self.assertNotIn(dest_key, after)
                self.assert_restored(game, 704, before)

    def test_705_extracted_infinity_ui_frame_throttle_installs_with_and_without_eeex_and_restores(self) -> None:
        shipped_lua = (
            Path(__file__).resolve().parents[1] / "chriz-bg-modpack/ui-perf/m_cbmuip.lua"
        ).read_bytes()
        for eeex in (True, False):
            with self.subTest(eeex=eeex), tempfile.TemporaryDirectory(
                prefix="cbm-release-uip705-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 705)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#705\b")
                after = self.game_files(game.root)
                if eeex:
                    self.assertEqual(shipped_lua, after["OVERRIDE/M_CBMUIP.LUA"])
                else:
                    self.assertNotIn("OVERRIDE/M_CBMUIP.LUA", after)
                self.assert_restored(game, 705, before)

    def test_706_extracted_default_ui_search_installs_with_and_without_eeex_and_restores(self) -> None:
        ui_dir = Path(__file__).resolve().parents[1] / "chriz-bg-modpack/ui-search"
        expected_files = {
            "OVERRIDE/CZSRCSB.BAM": (ui_dir / "czsrcsb.bam").read_bytes(),
            "OVERRIDE/CZSRC.MENU": (ui_dir / "czsrc.menu").read_bytes(),
            "OVERRIDE/CZSRC.LUA": (ui_dir / "czsrc.lua").read_bytes(),
            "OVERRIDE/M_CZSRC.LUA": (ui_dir / "m_czsrc.lua").read_bytes(),
        }
        for eeex in (True, False):
            with self.subTest(eeex=eeex), tempfile.TemporaryDirectory(
                prefix="cbm-release-uisearch706-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 706)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#706\b")
                after = self.game_files(game.root)
                for dest_key, payload in expected_files.items():
                    if eeex:
                        self.assertEqual(payload, after[dest_key])
                    else:
                        self.assertNotIn(dest_key, after)
                self.assert_restored(game, 706, before)

    def test_708_extracted_quality_of_life_options_installs_with_and_without_eeex_and_restores(self) -> None:
        payload = (
            Path(__file__).resolve().parents[1] / "chriz-bg-modpack/qol/m_cbmqol.lua"
        ).read_bytes()
        for eeex in (True, False):
            with self.subTest(eeex=eeex), tempfile.TemporaryDirectory(
                prefix="cbm-release-qol708-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 708)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#708\b")
                after = self.game_files(game.root)
                if eeex:
                    self.assertEqual(payload, after["OVERRIDE/M_CBMQOL.LUA"])
                else:
                    self.assertNotIn("OVERRIDE/M_CBMQOL.LUA", after)
                self.assert_restored(game, 708, before)

    def test_709_extracted_container_qol_installs_with_and_without_eeex_and_restores(self) -> None:
        ui_dir = Path(__file__).resolve().parents[1] / "chriz-bg-modpack/container-qol"
        expected_files = {
            "OVERRIDE/M_CZBAG.LUA": (ui_dir / "m_czbag.lua").read_bytes(),
            "OVERRIDE/CZBAG.LUA": (ui_dir / "czbag.lua").read_bytes(),
            "OVERRIDE/CZBAG.MENU": (ui_dir / "czbag.menu").read_bytes(),
        }
        for eeex in (True, False):
            with self.subTest(eeex=eeex), tempfile.TemporaryDirectory(
                prefix="cbm-release-container709-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 709)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#709\b")
                after = self.game_files(game.root)
                for dest_key, payload in expected_files.items():
                    if eeex:
                        self.assertEqual(payload, after[dest_key])
                    else:
                        self.assertNotIn(dest_key, after)
                self.assert_restored(game, 709, before)

    def test_226_extracted_safana_abettor_converts_and_restores(self) -> None:
        with tempfile.TemporaryDirectory(prefix="cbm-release-safana226-") as raw:
            game = safana_abettor.make_game(Path(raw), include_cbriwd7=True)
            before = self.extract_release(game)
            self.run_component(game, 226)
            after = self.game_files(game.root)
            parsed = safana_abettor.parse_cre(after["OVERRIDE/SAFANA.CRE"])
            self.assertEqual(safana_abettor.BARD_CLASS_ID, parsed["class"])
            self.assertEqual(safana_abettor.C0ABETT_CRE_DWORD, parsed["kit"])
            self.assertEqual(before["OVERRIDE/C6SAFA.CRE"], after["OVERRIDE/C6SAFA.CRE"])
            self.assert_restored(game, 226, before)

    def test_710_extracted_once_per_spell_learn_xp_installs_with_and_without_eeex_and_restores(self) -> None:
        payload = (
            Path(__file__).resolve().parents[1] / "chriz-bg-modpack/spell-learn-xp/m_czsxp.lua"
        ).read_bytes()
        for eeex in (True, False):
            with self.subTest(eeex=eeex), tempfile.TemporaryDirectory(
                prefix="cbm-release-spelllearnxp710-"
            ) as raw:
                game = utility.SyntheticGame(Path(raw) / "game", game="bg2ee", eeex=eeex)
                before = self.extract_release(game)
                returncode, transcript = self.run_installer(game, 710)
                self.assertEqual(0, returncode, transcript)
                self.assertIn("SUCCESSFULLY INSTALLED", transcript)
                self.assertRegex(game.active_log(), r"(?m)#0\s+#710\b")
                after = self.game_files(game.root)
                if eeex:
                    self.assertEqual(payload, after["OVERRIDE/M_CZSXP.LUA"])
                else:
                    self.assertNotIn("OVERRIDE/M_CZSXP.LUA", after)
                self.assert_restored(game, 710, before)

if __name__ == "__main__":
    unittest.main()
