import hashlib, os, sys, tempfile, unittest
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


if __name__ == "__main__":
    unittest.main()
