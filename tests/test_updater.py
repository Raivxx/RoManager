import hashlib, json, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ram import updater  # noqa: E402

HASH = "ab" * 32


class Fake:
    def __init__(self, body, url="https://github.com/x"):
        self._b, self._pos, self._url = body, 0, url
        self.headers = {"Content-Length": str(len(body))}

    def read(self, n=-1):
        if n is None or n < 0:
            n = len(self._b) - self._pos
        out = self._b[self._pos:self._pos + n]
        self._pos += len(out)
        return out

    def geturl(self):
        return self._url

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class Versions(unittest.TestCase):
    def test_compare(self):
        self.assertTrue(updater.is_newer("2.10.0", "2.9.9"))
        self.assertTrue(updater.is_newer("v3.0.0", "2.3.0"))
        self.assertFalse(updater.is_newer("2.3.0", "2.3.0"))
        self.assertFalse(updater.is_newer("2.2.9", "2.3.0"))
        self.assertFalse(updater.is_newer("kaputt", "2.3.0"))


class Hashes(unittest.TestCase):
    def test_parse_from_notes(self):
        self.assertEqual(updater.parse_setup_hash("SHA256 (Setup): " + HASH.upper()), HASH)
        self.assertEqual(updater.parse_setup_hash("Hinweis\nSHA256 (RobloxAccountManager-Setup.exe): " + HASH), HASH)

    def test_missing_or_broken(self):
        self.assertEqual(updater.parse_setup_hash("keine Angabe"), "")
        self.assertEqual(updater.parse_setup_hash("SHA256: zukurz"), "")


class Hosts(unittest.TestCase):
    def test_allowlist(self):
        self.assertTrue(updater.host_ok("https://api.github.com/repos/a/b/releases/latest"))
        self.assertTrue(updater.host_ok("https://objects.githubusercontent.com/x"))
        for bad in ("http://github.com/x", "https://evil.com/github.com", "https://github.com.evil.com/x", "https://127.0.0.1/x", ""):
            self.assertFalse(updater.host_ok(bad), bad)


class Script(unittest.TestCase):
    def test_batch_contents(self):
        s = updater.batch_script(r"C:\u\RobloxAccountManager-Setup.exe", r"C:\Programs\RobloxAccountManager\RobloxAccountManager.exe")
        self.assertIn("/VERYSILENT", s)
        self.assertIn("/NORESTART", s)
        self.assertIn('start "" "%APP%"', s)

    def test_batch_has_no_pipes_or_extra_windows(self):
        s = updater.batch_script(r"C:\u\setup.exe", r"C:\p\RobloxAccountManager\RobloxAccountManager.exe").lower()
        self.assertNotIn("tasklist", s)
        self.assertNotIn("find", s)
        self.assertNotIn("|", s)

    def test_batch_stops_restore_helper_before_setup(self):
        """Der Grafik-Helfer läuft nach dem Beenden weiter und sperrt die Programmdateien. Ohne taskkill meldete
        der Installer „Das Setup konnte nicht alle Anwendungen automatisch schließen“."""
        s = updater.batch_script(r"C:\u\setup.exe", r"C:\p\RobloxAccountManager\RobloxAccountManager.exe")
        kill = s.index('taskkill /F /IM "RobloxAccountManager.exe"')
        self.assertLess(kill, s.index('"%SETUP%"'))

    def test_no_console_flag(self):
        self.assertEqual(updater.CREATE_NO_WINDOW, 0x08000000)


class Paths(unittest.TestCase):
    def test_exe_must_be_in_folder_named_program(self):
        with mock.patch.object(sys, "executable", "/tmp/Downloads/RobloxAccountManager.exe"):
            with self.assertRaises(updater.UpdateError):
                updater.app_exe()
        with mock.patch.object(sys, "executable", "/tmp/RobloxAccountManager/RobloxAccountManager.exe"):
            self.assertEqual(updater.app_exe(), "/tmp/RobloxAccountManager/RobloxAccountManager.exe")


class Download(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old = updater.UPDATE_DIR
        updater.UPDATE_DIR = os.path.join(self.tmp, "update")

    def tearDown(self):
        updater.UPDATE_DIR = self._old

    def _rel(self, h):
        return {"tag": "v99.0.0", "version": "99.0.0", "setup": "https://github.com/a/setup", "hash": h}

    def _serve(self, body):
        return mock.patch.object(updater, "_open", side_effect=lambda url, timeout=15: Fake(body))

    def test_ok(self):
        body = b"MZ" + os.urandom(3 * 1024 * 1024)
        with self._serve(body):
            path = updater.download(self._rel(hashlib.sha256(body).hexdigest()))
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(os.path.basename(path), updater.SETUP_NAME)

    def test_wrong_hash_rejected_and_cleaned(self):
        body = b"MZ" + os.urandom(3 * 1024 * 1024)
        with self._serve(body):
            with self.assertRaises(updater.UpdateError):
                updater.download(self._rel("0" * 64))
        self.assertEqual([f for f in os.listdir(updater.UPDATE_DIR) if f.endswith(".part")], [])

    def test_missing_hash_rejected(self):
        with self._serve(b"MZ" + os.urandom(3 * 1024 * 1024)):
            with self.assertRaises(updater.UpdateError):
                updater.download(self._rel(""))

    def test_not_a_program_rejected(self):
        body = b"<html>" + os.urandom(3 * 1024 * 1024)
        with self._serve(body):
            with self.assertRaises(updater.UpdateError):
                updater.download(self._rel(hashlib.sha256(body).hexdigest()))

    def test_install_refused_outside_frozen(self):
        with self.assertRaises(updater.UpdateError):
            updater.install(os.path.join(self.tmp, "x.exe"))


class Check(unittest.TestCase):
    def test_newer_release(self):
        rel = {"tag": "v99.0.0", "version": "99.0.0", "setup": "https://github.com/a", "hash": HASH, "notes": ""}
        with mock.patch.object(updater, "latest_release", return_value=rel):
            self.assertEqual(updater.check()["version"], "99.0.0")

    def test_current_release(self):
        with mock.patch.object(updater, "latest_release", return_value={"tag": "v0.0.1", "version": "0.0.1", "setup": "x", "hash": HASH}):
            self.assertIsNone(updater.check())

    def test_newer_without_installer_refused(self):
        with mock.patch.object(updater, "latest_release", return_value={"tag": "v99.0.0", "version": "99.0.0", "setup": None, "hash": HASH}):
            with self.assertRaises(updater.UpdateError):
                updater.check()


class Notes(unittest.TestCase):
    def test_only_the_changes_between_the_markers(self):
        body = ("<!-- changelog -->\r\n### Neu\r\n- Update-Fenster\r\n<!-- /changelog -->\r\n\r\n"
                "Installation: doppelklicken.\r\n\r\nSHA256: " + HASH)
        self.assertEqual(updater.display_notes(body), "### Neu\n- Update-Fenster")

    def test_old_release_without_markers_has_no_notes(self):
        self.assertEqual(updater.display_notes("Doppelklick auf RobloxAccountManager.exe.\nSHA256: " + HASH), "")
        self.assertEqual(updater.display_notes(None), "")
        self.assertEqual(updater.display_notes("<!-- changelog -->\nohne Ende"), "")

    def test_long_notes_are_cut_at_a_line(self):
        items = "".join(f"- Punkt {i} " + "x" * 80 + "\n" for i in range(100))
        notes = updater.display_notes("<!-- changelog -->\n" + items + "<!-- /changelog -->")
        self.assertLessEqual(len(notes), updater.MAX_NOTES + 4)
        self.assertTrue(notes.endswith("…"))
        self.assertTrue(notes.startswith("- Punkt 0 "))
        self.assertNotIn("Punkt 99", notes)

    def test_plain_text_for_windows_without_formatting(self):
        self.assertEqual(updater.plain_notes("### Neu\n- **Fenster** ist neu\n"), "Neu\n• Fenster ist neu")

    def test_repository_link(self):
        self.assertEqual(updater.repo_url(), "https://github.com/Raivxx/RoManager")


class Latest(unittest.TestCase):
    def test_notes_hash_and_page_come_from_the_release(self):
        data = {"tag_name": "v99.0.0", "name": "RoManager Manager v99.0.0",
                "body": "<!-- changelog -->\n### Neu\n- Ding\n<!-- /changelog -->\n\nSHA256: " + HASH,
                "assets": [{"name": updater.SETUP_NAME, "browser_download_url": "https://github.com/a/setup"}],
                "html_url": "https://github.com/Raivxx/RoManager/releases/tag/v99.0.0"}
        raw = json.dumps(data).encode("utf-8")
        with mock.patch.object(updater, "_open", return_value=Fake(raw, url="https://api.github.com/x")):
            rel = updater.latest_release()
        self.assertEqual(rel["version"], "99.0.0")
        self.assertEqual(rel["notes"], "### Neu\n- Ding")
        self.assertEqual(rel["hash"], HASH)
        self.assertEqual(rel["setup"], "https://github.com/a/setup")
        self.assertEqual(rel["page"], data["html_url"])


class Sections(unittest.TestCase):
    def test_headings_become_groups_with_their_points(self):
        md = "### Neu\n- Werkzeuge: Konten-Check.\n- Startstatistik.\n\n### Behoben\n- Backup-Fehler.\n"
        self.assertEqual(updater.sections(md), [("Neu", ["Werkzeuge: Konten-Check.", "Startstatistik."]),
                                               ("Behoben", ["Backup-Fehler."])])

    def test_markers_links_and_emphasis_are_removed(self):
        md = ("<!-- changelog -->\n### Geändert\n- **Repo**: [GitHub](https://github.com/x) mit `Code`\n"
              "<!-- /changelog -->")
        self.assertEqual(updater.sections(md), [("Geändert", ["Repo: GitHub mit Code"])])

    def test_text_without_heading_and_empty_sections(self):
        self.assertEqual(updater.sections("- eins\n- zwei"), [("Änderungen", ["eins", "zwei"])])
        self.assertEqual(updater.sections("### Leer\n### Neu\n- a"), [("Neu", ["a"])])
        self.assertEqual(updater.sections(""), [])
        self.assertEqual(updater.sections(None), [])

    def test_release_text_from_display_notes(self):
        body = "Kopf\n<!-- changelog -->\n### Neu\n- a\n<!-- /changelog -->\nSHA256: " + HASH
        self.assertEqual(updater.sections(updater.display_notes(body)), [("Neu", ["a"])])


if __name__ == "__main__":
    unittest.main()
