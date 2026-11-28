import hashlib, io, os, sys, tempfile, unittest, zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ram import updater  # noqa: E402


def make_zip(members):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


GOOD = {
    "RobloxAccountManager/RobloxAccountManager.exe": b"MZ" + b"\0" * 1000,
    "RobloxAccountManager/_internal/python312.dll": b"dll",
}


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


class Hosts(unittest.TestCase):
    def test_allowlist(self):
        self.assertTrue(updater.host_ok("https://api.github.com/repos/a/b/releases/latest"))
        self.assertTrue(updater.host_ok("https://objects.githubusercontent.com/x"))
        for bad in ("http://github.com/x", "https://evil.com/github.com", "https://github.com.evil.com/x", "https://127.0.0.1/x", ""):
            self.assertFalse(updater.host_ok(bad), bad)


class Script(unittest.TestCase):
    def test_batch_contents(self):
        s = updater.batch_script(r"C:\Apps\RobloxAccountManager", r"C:\u\new\RobloxAccountManager", r"C:\u")
        self.assertIn('move "%APP%" "%APP%.bak"', s)
        self.assertIn('move "%NEW%" "%APP%"', s)
        self.assertIn('start "" "%APP%\\RobloxAccountManager.exe"', s)
        self.assertIn("restore", s)
        self.assertIn("GEQ 90", s)

    def test_batch_has_no_pipes_or_extra_windows(self):
        s = updater.batch_script(r"C:\a\RobloxAccountManager", r"C:\a\new", r"C:\a").lower()
        self.assertNotIn("tasklist", s)
        self.assertNotIn("find", s)
        self.assertNotIn("|", s)

    def test_no_console_flag(self):
        self.assertEqual(updater.CREATE_NO_WINDOW, 0x08000000)


class Paths(unittest.TestCase):
    def test_app_dir_requires_folder_name(self):
        with mock.patch.object(sys, "executable", "/tmp/Downloads/RobloxAccountManager.exe"):
            with self.assertRaises(updater.UpdateError):
                updater.app_dir()
        with mock.patch.object(sys, "executable", "/tmp/RobloxAccountManager/RobloxAccountManager.exe"):
            self.assertEqual(updater.app_dir(), "/tmp/RobloxAccountManager")


class ZipCheck(unittest.TestCase):
    def test_good_names(self):
        updater.check_zip_members(list(GOOD))
        updater.check_zip_members(["RobloxAccountManager/"])

    def test_unsafe_names_rejected(self):
        for bad in (["../evil.txt"], ["/abs/x"], ["C:/x"], ["RobloxAccountManager/../../x"], ["Other/x.exe"], []):
            with self.assertRaises(updater.UpdateError, msg=str(bad)):
                updater.check_zip_members(bad)


class Extract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old = updater.UPDATE_DIR
        updater.UPDATE_DIR = os.path.join(self.tmp, "update")
        os.makedirs(updater.UPDATE_DIR)

    def tearDown(self):
        updater.UPDATE_DIR = self._old

    def _zip(self, members):
        path = os.path.join(self.tmp, "p.zip")
        with open(path, "wb") as f:
            f.write(make_zip(members))
        return path

    def test_ok(self):
        folder = updater.extract(self._zip(GOOD))
        self.assertTrue(os.path.isfile(os.path.join(folder, "RobloxAccountManager.exe")))

    def test_zip_slip_rejected_and_nothing_written_outside(self):
        with self.assertRaises(updater.UpdateError):
            updater.extract(self._zip({"RobloxAccountManager/../../evil.txt": b"x"}))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "evil.txt")))

    def test_missing_exe_rejected(self):
        with self.assertRaises(updater.UpdateError):
            updater.extract(self._zip({"RobloxAccountManager/readme.txt": b"x"}))

    def test_broken_zip_rejected(self):
        p = os.path.join(self.tmp, "kaputt.zip")
        with open(p, "wb") as f:
            f.write(b"PK-kaputt")
        with self.assertRaises(updater.UpdateError):
            updater.extract(p)


class Download(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._old = updater.UPDATE_DIR
        updater.UPDATE_DIR = os.path.join(self.tmp, "update")

    def tearDown(self):
        updater.UPDATE_DIR = self._old

    def _rel(self):
        return {"tag": "v99.0.0", "version": "99.0.0", "zip": "https://github.com/a/zip", "hash": "https://github.com/a/sha"}

    def _serve(self, body, sha_text):
        def fake_open(url, timeout=15):
            return Fake(sha_text.encode() if url.endswith("sha") else body)
        return mock.patch.object(updater, "_open", side_effect=fake_open)

    def _big_good_zip(self):
        # Mindestgroesse 5 MB: nicht komprimierbare Daten
        return make_zip({"RobloxAccountManager/RobloxAccountManager.exe": b"MZ" + os.urandom(6 * 1024 * 1024)})

    def test_ok(self):
        body = self._big_good_zip()
        with self._serve(body, hashlib.sha256(body).hexdigest() + "  x\n"):
            folder = updater.download(self._rel())
        self.assertTrue(os.path.isfile(os.path.join(folder, "RobloxAccountManager.exe")))

    def test_wrong_hash_rejected_and_cleaned(self):
        body = self._big_good_zip()
        with self._serve(body, "0" * 64 + "  x\n"):
            with self.assertRaises(updater.UpdateError):
                updater.download(self._rel())
        self.assertEqual([f for f in os.listdir(updater.UPDATE_DIR) if f.endswith(".part")], [])

    def test_bad_hash_file_rejected(self):
        with self._serve(b"x", "kein hash"):
            with self.assertRaises(updater.UpdateError):
                updater.download(self._rel())

    def test_not_a_zip_rejected(self):
        body = b"<html>" + os.urandom(6 * 1024 * 1024)
        with self._serve(body, hashlib.sha256(body).hexdigest() + "  x\n"):
            with self.assertRaises(updater.UpdateError):
                updater.download(self._rel())

    def test_install_refused_outside_frozen(self):
        with self.assertRaises(updater.UpdateError):
            updater.install(os.path.join(self.tmp, "x"))


class Check(unittest.TestCase):
    def test_newer_release(self):
        rel = {"tag": "v99.0.0", "version": "99.0.0", "zip": "https://github.com/a", "hash": "https://github.com/b", "notes": ""}
        with mock.patch.object(updater, "latest_release", return_value=rel):
            self.assertEqual(updater.check()["version"], "99.0.0")

    def test_current_release(self):
        with mock.patch.object(updater, "latest_release", return_value={"tag": "v0.0.1", "version": "0.0.1", "zip": "x", "hash": "y"}):
            self.assertIsNone(updater.check())

    def test_newer_without_assets_refused(self):
        with mock.patch.object(updater, "latest_release", return_value={"tag": "v99.0.0", "version": "99.0.0", "zip": None, "hash": None}):
            with self.assertRaises(updater.UpdateError):
                updater.check()


if __name__ == "__main__":
    unittest.main()
