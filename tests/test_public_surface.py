from __future__ import annotations

import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
TP2 = ROOT / "setup-chriz-bg-modpack.tp2"
TRA = ROOT / "chriz-bg-modpack/languages/english/setup.tra"
MANIFEST = ROOT / "release-manifest.json"
VERSION = ROOT / "VERSION"
README = ROOT / "README.md"
CHANGELOG = ROOT / "CHANGELOG.md"

PUBLIC_COMPONENTS = {
    110,
    130,
    135,
    136,
    140,
    160,
    170,
    188,
    189,
    190,
    192,
    193,
    194,
    195,
    196,
    197,
    198,
    199,
    220,
    221,
    222,
    223,
    224,
    225,
    226,
    230,
    231,
    232,
    233,
    234,
    235,
    236,
    237,
    238,
    239,
    400,
    410,
    430,
    440,
    450,
    460,
    470,
    610,
    611,
    620,
    630,
    640,
    650,
    651,
    652,
    660,
    670,
    680,
    690,
    695,
    696,
    697,
    698,
    699,
    700,
    701,
    702,
    703,
    704,
    705,
    706,
    708,
    709,
    710,
}


class PublicSurfaceTests(unittest.TestCase):
    def test_installer_exposes_only_implemented_alpha_components(self):
        source = TP2.read_text(encoding="utf-8")
        version = VERSION.read_text(encoding="utf-8").strip()
        declarations = [
            int(match.group(1))
            for match in re.finditer(
                r"(?m)^BEGIN\s+@(\d+)\s+DESIGNATED\s+\1\b", source
            )
        ]
        declared = set(declarations)
        self.assertEqual(len(declarations), len(declared), "Component IDs must be unique")
        self.assertEqual(PUBLIC_COMPONENTS, declared)
        self.assertNotRegex(source, r"(?im)^\s*FAIL\s+~Component\b")
        self.assertNotIn("cbm_sarah_portrait", source)
        self.assertNotIn("cbm_no_cat_and_mouse", source)
        self.assertRegex(source, rf"(?m)^VERSION\s+~{re.escape(version)}~$")

    def test_companion_ids_preserve_released_and_reserved_ownership(self):
        source = TP2.read_text(encoding="utf-8")
        labels = {
            int(component): label
            for component, label in re.findall(
                r"(?m)^BEGIN\s+@(\d+)\s+DESIGNATED\s+\1\b[^\n]*LABEL\s+~([^~]+)~", source
            )
        }
        expected = {
            135: "cbm_dorn_ambush_camera_fix",
            136: "cbm_rasaad_gamaz_guard",
            188: "cbm_yeslick_alaghor",
            189: "cbm_safana_inventory",
            190: "cbm_sarah_archer",
            192: "cbm_viconia_cleric_thief",
            193: "cbm_sharteel_wizard_slayer",
            194: "cbm_kagain_dwarven_defender",
            195: "cbm_skie_swashbuckler",
            196: "cbm_faldorn_avenger",
            197: "cbm_dynaheir_haste",
            198: "cbm_kivan_archer",
            199: "cbm_companion_continuity",
            620: "cbm_imoen_spellhold_xp",
            611: "cbm_story_utility_xp",
            224: "cbm_evandra_sorcerer",
            225: "cbm_evandra_portrait",
            226: "cbm_safana_abettor",
            230: "cbm_rasaad_stats",
            231: "cbm_dorn_stats",
            232: "cbm_eldoth_stats",
            233: "cbm_garrick_stats",
            234: "cbm_quayle_stats",
            235: "cbm_baeloth_spellbook",
            236: "cbm_edwin_redwizard",
            237: "cbm_fade_recruitment_xp",
            238: "cbm_evandra_recruitment_xp",
            239: "cbm_eet_join_xp",
            640: "cbm_legacy_ui_strings",
            650: "cbm_campaign_xp",
            651: "cbm_campaign_xp_soa",
            652: "cbm_campaign_xp_chapters",
            660: "cbm_degrodel_fight",
            670: "cbm_marek_boomerang_dagger",
            680: "cbm_eet_world_progression",
            690: "cbm_fast_traps",
            695: "cbm_bg1_early_party_xp",
            697: "cbm_watchers_keep_teleporters",
            698: "cbm_area_effects_clear_on_leave",
            701: "cbm_store_vigilance_and_fence",
            702: "cbm_grouped_proficiencies",
            703: "cbm_spell_audio_leveling",
            704: "cbm_combat_targeting_qol",
            705: "cbm_infinity_ui_frame_throttle",
            706: "cbm_default_ui_search",
            708: "cbm_quality_of_life_options",
            709: "cbm_container_qol",
            710: "cbm_once_per_spell_learn_xp",
            470: "cbm_scroll_learn_fix",
        }
        for component, label in expected.items():
            with self.subTest(component=component):
                self.assertEqual(label, labels.get(component))
        self.assertNotIn(191, labels, "191 remains reserved for the private Sarah portrait")

    def test_translation_catalog_matches_the_public_component_set(self):
        source = TRA.read_text(encoding="utf-8")
        component_strings = {
            int(match.group(1))
            for match in re.finditer(r"(?m)^@(\d+)\s*=", source)
            if int(match.group(1)) < 1000
        }
        self.assertEqual(PUBLIC_COMPONENTS, component_strings)
        self.assertNotRegex(source, r"(?im)not yet|TBD")
        portrait_strings = [line for line in source.splitlines() if "portrait" in line.lower()]
        self.assertEqual(["@225 = ~Evandra: Chriz's custom portrait~"], portrait_strings)

    def test_release_manifest_is_complete_and_excludes_private_material(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        version = VERSION.read_text(encoding="utf-8").strip()
        self.assertEqual(version, manifest["version"])
        self.assertEqual(f"chriz-bg-modpack-{version}", manifest["archive_basename"])
        self.assertIn(f"**Release:** `{version}`", README.read_text(encoding="utf-8"))
        self.assertIn(f"## {version}", CHANGELOG.read_text(encoding="utf-8"))
        files = set(manifest["files"])
        runtime = {
            path.relative_to(ROOT).as_posix()
            for path in (ROOT / "chriz-bg-modpack").rglob("*")
            if path.is_file()
        }
        self.assertEqual(runtime, {path for path in files if path.startswith("chriz-bg-modpack/")})
        for required in (
            "README.md",
            "CHANGELOG.md",
            "LICENSE",
            "THIRD_PARTY_NOTICES.md",
            "setup-chriz-bg-modpack.tp2",
            "docs/utility-xp.md",
            "docs/unidentified-items.md",
            "docs/companion-classes.md",
            "docs/companion-continuity.md",
            "docs/companion-stats.md",
            "docs/imoen-spellhold-xp.md",
            "docs/npc-builds.md",
            "docs/yeslick-alaghor.md",
            "docs/evandra.md",
            "docs/fast-traps.md",
            "docs/bg1-early-party-xp.md",
            "docs/scroll-learn-fix.md",
            "docs/eet-join-xp.md",
            "docs/watchers-keep-teleporters.md",
            "docs/area-effects-clear.md",
            "docs/unpaused-inventory.md",
            "docs/store-vigilance.md",
            "docs/grouped-proficiencies.md",
            "docs/spell-audio-leveling.md",
            "docs/combat-targeting-qol.md",
            "docs/default-ui-search.md",
            "docs/infinity-ui-frame-throttle.md",
            "docs/quality-of-life-options.md",
            "docs/container-qol.md",
            "docs/safana-abettor.md",
            "docs/spell-learn-xp.md",
        ):
            self.assertIn(required, files)
        forbidden_fragments = (
            "extras/",
            "snapshot",
            "save",
            "handover",
            "tests/",
        )
        for path in files:
            with self.subTest(path=path):
                stock_saves = {f"chriz-bg-modpack/data/progression/save{kind}.2da"
                               for kind in ("prs", "rog", "war")}
                for fragment in forbidden_fragments:
                    if fragment == "save" and path in stock_saves:
                        continue  # Stock saving-throw tables, not saved games.
                    self.assertNotIn(fragment, path.lower())
                if "portraits/" in path.lower():
                    self.assertEqual("chriz-bg-modpack/portraits/evandra/rh#eval.bmp", path)
        self.assertEqual(
            {
                "docs/utility-xp.md",
                "docs/story-utility-xp.md",
                "docs/unidentified-items.md",
                "docs/companion-classes.md",
                "docs/companion-continuity.md",
                "docs/companion-stats.md",
                "docs/degrodel-fight.md",
                "docs/dorn-ambush-camera.md",
                "docs/marek-boomerang-dagger.md",
                "docs/imoen-spellhold-xp.md",
                "docs/recruitment-xp.md",
                "docs/campaign-xp-banking.md",
                "docs/scroll-casting.md",
                "docs/npc-builds.md",
                "docs/yeslick-alaghor.md",
                "docs/evandra.md",
                "docs/fast-traps.md",
                "docs/bg1-early-party-xp.md",
                "docs/baeloth-spellbook.md",
                "docs/edwin-redwizard.md",
                "docs/eet-join-xp.md",
                "docs/eet-world-progression.md",
                "docs/legacy-ui-strings.md",
                "docs/scroll-learn-fix.md",
                "docs/watchers-keep-teleporters.md",
                "docs/area-effects-clear.md",
                "docs/combat-quickloot.md",
                "docs/unpaused-inventory.md",
                "docs/store-vigilance.md",
                "docs/grouped-proficiencies.md",
                "docs/spell-audio-leveling.md",
                "docs/combat-targeting-qol.md",
                "docs/default-ui-search.md",
                "docs/infinity-ui-frame-throttle.md",
                "docs/quality-of-life-options.md",
                "docs/container-qol.md",
                "docs/rasaad-gamaz-guard.md",
                "docs/safana-abettor.md",
                "docs/spell-learn-xp.md",
                "docs/releases/v0.2.0-alpha.35.md",
                "docs/we-overwrite.md",
            },
            {path for path in files if path.startswith("docs/")},
            "Only public component guides and current release notes belong in release docs",
        )


if __name__ == "__main__":
    unittest.main()
