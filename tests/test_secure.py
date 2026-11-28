import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ram import browser, storage  # noqa: E402


class PasswordRules(unittest.TestCase):
    def test_length(self):
        self.assertIsNotNone(storage.password_problem("kurz"))
        self.assertIsNone(storage.password_problem("lang genug 1"))

    def test_spaces(self):
        self.assertIsNotNone(storage.password_problem(" abcdefgh"))


class SecureJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "Settings.json")

    def test_plain_roundtrip_when_encryption_off(self):
        storage.write_secure_json(self.path, {"a": 1}, encrypt=False)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"a": 1})
        self.assertEqual(storage.read_secure_json(self.path), {"a": 1})

    def test_old_plain_file_still_readable(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"theme": "Dunkel"}, f)
        self.assertEqual(storage.read_secure_json(self.path), {"theme": "Dunkel"})

    def test_missing_or_broken_file(self):
        self.assertIsNone(storage.read_secure_json(os.path.join(self.dir, "fehlt.json")))
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{kaputt")
        self.assertIsNone(storage.read_secure_json(self.path))

    def test_dpapi_envelope_not_readable_off_windows(self):
        if sys.platform == "win32":
            self.skipTest("nur ausserhalb von Windows")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({storage.SECURE_MARK: "dpapi", "data": "AAAA"}, f)
        self.assertIsNone(storage.read_secure_json(self.path))


class LogRedaction(unittest.TestCase):
    def test_cookie_removed(self):
        msg = "Fehler bei _|WARNING:-DO-NOT-SHARE-THIS.--abc123|_DEADBEEF"
        out = browser.redact(msg)
        self.assertNotIn("DO-NOT-SHARE", out)
        self.assertIn("[Cookie entfernt]", out)

    def test_normal_text_kept(self):
        self.assertEqual(browser.redact("Chromium nicht verfuegbar"), "Chromium nicht verfuegbar")


if __name__ == "__main__":
    unittest.main()
