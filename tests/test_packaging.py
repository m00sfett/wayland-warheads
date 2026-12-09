import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PackagingTest(unittest.TestCase):
    def test_pkgbuild_version_matches_version_file(self):
        pkgbuild = (ROOT / "packaging" / "arch" / "PKGBUILD").read_text()
        pkgver = re.search(r"^pkgver=(\S+)$", pkgbuild, re.M).group(1)
        self.assertEqual(pkgver, (ROOT / "VERSION").read_text().strip())

    def test_source_holds_only_file_kinds_the_makefile_installs(self):
        # The game loads its own .py and .qml files and the assets; anything else would be missing.
        kinds = {p.suffix for p in (ROOT / "src" / "warheads").iterdir() if p.is_file()}
        self.assertLessEqual(kinds, {".py", ".qml"})
