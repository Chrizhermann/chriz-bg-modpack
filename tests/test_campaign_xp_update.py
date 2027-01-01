"""The small runtime update must match the full package and leave setup choices alone."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from tools.build_xp_update import MANIFEST, PARTY_SOURCE, ROOT, build_update


class CampaignUpdateTests(unittest.TestCase):
    def test_party_update_contains_only_the_installed_695_runtime(self):
        repo = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as folder:
            full = Path(folder) / "full.zip"
            with ZipFile(full, "w") as archive:
                for name in ("VERSION", PARTY_SOURCE, MANIFEST):
                    archive.write(repo / name, name)
            update = build_update(full, party=True)
            version = (repo / "VERSION").read_text().strip()
            self.assertEqual(update.name, f"party-xp-update-{version}.zip")
            with ZipFile(update) as archive:
                self.assertEqual(archive.namelist(), ["override/M_CZXPBG.lua"])
                self.assertEqual(archive.read("override/M_CZXPBG.lua"), (repo / PARTY_SOURCE).read_bytes())
            self.assertEqual(update.read_bytes(), build_update(full, party=True).read_bytes())

    def test_only_packaged_runtime_and_dlls_are_installed(self):
        repo = Path(__file__).resolve().parents[1]
        files = {p.relative_to(repo).as_posix(): p.read_bytes()
                 for p in (repo / ROOT).rglob("*") if p.is_file()}
        files["VERSION"] = (repo / "VERSION").read_bytes()
        expected = {name: data for name, data in files.items()
                    if name == MANIFEST or name.startswith((ROOT + "native/", ROOT + "runtime/"))}
        with TemporaryDirectory() as folder:
            full = Path(folder) / "full.zip"

            def make_update():
                with ZipFile(full, "w") as archive:
                    for name, data in files.items():
                        archive.writestr(name, data)
                return build_update(full)

            update = make_update()
            with ZipFile(update) as archive:
                self.assertEqual(expected, {name: archive.read(name) for name in archive.namelist()})
            self.assertEqual(update.read_bytes(), make_update().read_bytes())
            files[ROOT + "native/dual_hp_observer.dll"] = b"damaged"
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                make_update()
