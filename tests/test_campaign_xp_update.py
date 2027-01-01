"""The small runtime update must match the full package and leave setup choices alone."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from tools.build_xp_update import MANIFEST, ROOT, build_update


class CampaignUpdateTests(unittest.TestCase):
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
