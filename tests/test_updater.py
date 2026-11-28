import hashlib, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ram import updater  # noqa: E402

EXE = b"MZ" + b"\x00" * (600 * 1024)


class Fake:
    def __init__(self, body, url="https://github.com/x", headers=None):
        self._b, self._pos, self._url = body, 0, url
        self.headers = headers or {"Content-Length": str(len(body))}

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
        self.assertIsNone(updater.parse_version(""))


class Hosts(unittest.TestCase):
    def test_allowlist(self):
        self.assertTrue(updater.host_ok("https://api.github.com/repos/a/b/releases/latest"))
        self.assertTrue(updater.host_ok("https://objects.githubusercontent.com/x"))
        for bad in ("http://github.com/x", "https://evil.com/github.com", "https://github.com.evil.com/x", "https://127.0.0.1/x", ""):
            self.assertFalse(updater.host_ok(bad), bad)


class Script(unittest.TestCase):
    def test_batch_contents(self):
        s = updater.batch_script(r"C:\Apps\RAM Manager\RobloxAccountManager.exe", r"C:\x\new.exe")
        self.assertIn("move /Y", s)
        self.assertIn('start "" "%TARGET%"', s)
        self.assertIn("GEQ 90", s)
        self.assertIn("RAM Manager", s)

    def test_batch_has_no_pipes_or_extra_windows(self):
        s = updater.batch_script(r"C:\a\b.exe", r"C:\a\new.exe").lower()
        self.assertNotIn("tasklist", s)
        self.assertNotIn("find", s)
        self.assertNotIn("|", s)
        self.assertNotIn("start \"\" cmd", s)

    def test_no_detached_flag(self):
        self.assertEqual(updater.CREATE_NO_WINDOW, 0x08000000)


class Check(unittest.TestCase):
    def test_newer_release(self):
        rel = {"tag": "v99.0.0", "version": "99.0.0", "exe": "https://github.com/a", "hash": "https://github.com/b", "notes": ""}
        with mock.patch.object(updater, "latest_release", return_value=rel):
            self.assertEqual(updater.check()["version"], "99.0.0")

    def test_current_release(self):
        with mock.patch.object(updater, "latest_release", return_value={"tag": "v0.0.1", "version": "0.0.1", "exe": "x", "hash": "y"}):
            self.assertIsNone(updater.check())

    def test_newer_without_assets_refused(self):
        with mock.patch.object(updater, "latest_release", return_value={"tag": "v99.0.0", "version": "99.0.0", "exe": None, "hash": None}):
            with self.assertRaises(updater.UpdateError):
                updater.check()


class Download(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old = updater.UPDATE_DIR
        updater.UPDATE_DIR = os.path.join(self.tmp, "update")

    def tearDown(self):
        updater.UPDATE_DIR = self._old

    def _rel(self):
        return {"tag": "v99.0.0", "version": "99.0.0", "exe": "https://github.com/a/exe", "hash": "https://github.com/a/sha"}

    def _serve(self, exe, sha_text):
        def fake_open(url, timeout=15):
            return Fake(sha_text.encode() if url.endswith("sha") else exe)
        return mock.patch.object(updater, "_open", side_effect=fake_open)

    def test_ok(self):
        digest = hashlib.sha256(EXE).hexdigest()
        with self._serve(EXE, f"{digest}  RobloxAccountManager.exe\n"):
            path = updater.download(self._rel())
        self.assertTrue(os.path.exists(path))
        with open(path, "rb") as f:
            self.assertEqual(f.read(), EXE)

    def test_wrong_hash_rejected_and_cleaned(self):
        with self._serve(EXE, "0" * 64 + "  x\n"):
            with self.assertRaises(updater.UpdateError):
                updater.download(self._rel())
        self.assertEqual([f for f in os.listdir(updater.UPDATE_DIR) if f.endswith(".part")], [])
        self.assertFalse(os.path.exists(os.path.join(updater.UPDATE_DIR, "RobloxAccountManager.new.exe")))

    def test_missing_or_bad_hash_file_rejected(self):
        with self._serve(EXE, "kein hash"):
            with self.assertRaises(updater.UpdateError):
                updater.download(self._rel())

    def test_not_an_exe_rejected(self):
        body = b"<html>" + b"x" * (600 * 1024)
        digest = hashlib.sha256(body).hexdigest()
        with self._serve(body, f"{digest}  x\n"):
            with self.assertRaises(updater.UpdateError):
                updater.download(self._rel())

    def test_install_refused_outside_frozen(self):
        with self.assertRaises(updater.UpdateError):
            updater.install(os.path.join(self.tmp, "x.exe"))


if __name__ == "__main__":
    unittest.main()
