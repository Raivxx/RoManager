"""Release-Beschreibung: das Skript, das Changelog und das Update-Fenster des Programms passen zusammen."""
import hashlib
import importlib.util
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from ram import __version__, updater

_spec = importlib.util.spec_from_file_location("release_notes", os.path.join(ROOT, "tools", "release_notes.py"))
rn = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rn)

CHANGELOG = """# Changelog

## 2.15.0 (29.11.2026)

### Neu
- Update-Fenster mit Änderungen

## 2.14.8 (29.11.2026)

### Behoben
- Registrierung bleibt offen
"""
NEW = "### Neu\n- Update-Fenster mit Änderungen"
OLD = "### Behoben\n- Registrierung bleibt offen"


class Section(unittest.TestCase):
    def test_takes_only_the_wanted_version(self):
        self.assertEqual(rn.section(CHANGELOG, "2.15.0"), NEW)
        self.assertEqual(rn.section(CHANGELOG, "2.14.8"), OLD)

    def test_missing_version_is_none(self):
        self.assertIsNone(rn.section(CHANGELOG, "9.9.9"))

    def test_windows_line_endings(self):
        self.assertEqual(rn.section(CHANGELOG.replace("\n", "\r\n"), "2.14.8"), OLD)


class Notes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.exe = os.path.join(self.tmp, "RobloxAccountManager.exe")
        self.data = b"MZ" + os.urandom(64 * 1024)
        with open(self.exe, "wb") as f:
            f.write(self.data)
        self.digest = hashlib.sha256(self.data).hexdigest()

    def test_the_updater_reads_hash_and_changes(self):
        notes = rn.build_notes("2.15.0", CHANGELOG, self.exe)
        self.assertEqual(updater.parse_setup_hash(notes), self.digest)
        self.assertEqual(updater.display_notes(notes), NEW)
        self.assertNotIn("Installation", updater.display_notes(notes))

    def test_version_without_entry_keeps_the_hash_and_warns(self):
        with mock.patch.object(rn, "warn") as warn:
            notes = rn.build_notes("9.9.9", CHANGELOG, self.exe)
        warn.assert_called_once()
        self.assertEqual(updater.parse_setup_hash(notes), self.digest)
        self.assertEqual(updater.display_notes(notes), "")

    def test_command_line_writes_utf8_without_carriage_returns(self):
        cl, out = os.path.join(self.tmp, "CHANGELOG.md"), os.path.join(self.tmp, "notes.md")
        with open(cl, "w", encoding="utf-8") as f:
            f.write(CHANGELOG)
        self.assertEqual(rn.main(["--version", "v2.15.0", "--exe", self.exe, "--out", out, "--changelog", cl]), 0)
        with open(out, "rb") as f:
            raw = f.read()
        self.assertNotIn(b"\r", raw)
        self.assertIn("Update-Fenster mit Änderungen".encode(), raw)
        self.assertIn(f"SHA256: {self.digest}".encode("ascii"), raw)


class Repo(unittest.TestCase):
    def test_changelog_has_the_current_version(self):
        with open(rn.CHANGELOG, encoding="utf-8") as f:
            self.assertIsNotNone(rn.section(f.read(), __version__),
                                 "CHANGELOG.md braucht einen Abschnitt für die aktuelle Version")


if __name__ == "__main__":
    unittest.main()
