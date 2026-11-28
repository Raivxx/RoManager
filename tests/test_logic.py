"""Offline-Tests fuer Logik, API-Parser und Backups (kein Netzwerk, keine GUI)."""
import os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ram import api, logic  # noqa: E402
from ram.storage import Store, StorageError  # noqa: E402

ACCS = [
    {"user_id": 1, "username": "Alpha", "group": "Main", "robux": 500, "premium": True, "status": "ok", "favorite": True},
    {"user_id": 2, "username": "beta", "group": "Alts", "robux": 20, "status": "expired", "notes": "farm"},
    {"user_id": 3, "username": "Gamma", "group": "Alts"},
]


class Logic(unittest.TestCase):
    def test_extract_cookie(self):
        c = "_|WARNING:-DO-NOT-SHARE-THIS.--Sharing-this|_ABCDEF0123456789"
        self.assertEqual(logic.extract_cookie("user:pw:" + c), c)
        self.assertEqual(logic.extract_cookie(f'.ROBLOSECURITY="{c}"; path=/'), c)
        self.assertIsNone(logic.extract_cookie("nothing here"))

    def test_place_id(self):
        self.assertEqual(logic.parse_place_id("https://www.roblox.com/games/123/Foo"), "123")
        self.assertEqual(logic.parse_place_id(" 456 "), "456")
        self.assertIsNone(logic.parse_place_id("abc"))

    def test_filter(self):
        f = lambda q="", flt="Alle": [a["username"] for a in ACCS if logic.account_matches(a, q, flt)]
        self.assertEqual(f(), ["Alpha", "beta", "Gamma"])
        self.assertEqual(f(flt="★ Favoriten"), ["Alpha"])
        self.assertEqual(f(flt="⚠ Abgelaufen"), ["beta"])
        self.assertEqual(f(flt="Alts"), ["beta", "Gamma"])
        self.assertEqual(f("farm alts"), ["beta"])

    def test_sort(self):
        names = lambda col, rev=False: [a["username"] for a in logic.sort_accounts(ACCS, col, rev)]
        self.assertEqual(names("username"), ["Alpha", "beta", "Gamma"])
        self.assertEqual(names("robux", True), ["Alpha", "beta", "Gamma"])
        self.assertEqual(names("fav")[0], "Alpha")

    def test_stats_fmt(self):
        s = logic.account_stats(ACCS)
        self.assertEqual((s["total"], s["ok"], s["expired"], s["premium"], s["robux"]), (3, 1, 1, 1, 520))
        self.assertEqual(logic.fmt_num(1234567), "1.234.567")
        self.assertEqual(logic.fmt_num(None), "–")


class Api(unittest.TestCase):
    def test_parse_presence(self):
        d = {"userPresences": [{"userId": 5, "userPresenceType": 2, "lastLocation": "Game", "rootPlaceId": 9, "gameId": "j"}]}
        p = api.parse_presence(d)[5]
        self.assertEqual((p["label"], p["place"], p["job"]), ("Im Spiel", 9, "j"))

    def test_parse_servers(self):
        d = {"data": [{"id": "a", "playing": 3, "maxPlayers": 10, "ping": 80, "fps": 59.6}, {"id": "b"}]}
        s = api.parse_servers(d)
        self.assertEqual((s[0]["fps"], s[1]["max"]), (60, 0))

    def test_refresh_expired(self):
        acc = {"cookie": "x", "user_id": 1, "username": "a"}
        with mock.patch("ram.roblox.get_user", side_effect=api.RobloxError("x")):
            self.assertEqual(api.refresh_account(acc)["status"], "expired")

    def test_refresh_ok(self):
        acc = {"cookie": "x", "user_id": 1, "username": "a"}
        with mock.patch("ram.roblox.get_user", return_value={"user_id": 1, "username": "a2", "display_name": "A"}), \
             mock.patch("ram.api.fetch_stats", return_value={"robux": 7, "premium": False, "friends": None}):
            r = api.refresh_account(acc)
        self.assertEqual((r["status"], r["username"], r["robux"], "friends" in r), ("ok", "a2", 7, False))


class Backup(unittest.TestCase):
    def _store(self, d):
        return Store(os.path.join(d, "a.dat"), os.path.join(d, "s.json"), os.path.join(d, "l.json"))

    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            s = self._store(d)
            s.settings["encrypt"] = False
            s.upsert({"user_id": 1, "username": "a", "cookie": "c"})
            s.lib["games"].append({"place": "1", "name": "G"})
            s.export_backup(os.path.join(d, "b.ramb"), "pw")
            t = self._store(os.path.join(d, "other"))
            t.settings["encrypt"] = False
            self.assertEqual(t.import_backup(os.path.join(d, "b.ramb"), "pw"), 1)
            self.assertEqual(t.accounts[0]["cookie"], "c")
            self.assertEqual(t.lib["games"][0]["name"], "G")
            with self.assertRaises(StorageError):
                t.import_backup(os.path.join(d, "b.ramb"), "falsch")

    def test_history_limit(self):
        with tempfile.TemporaryDirectory() as d:
            s = self._store(d)
            for i in range(250):
                s.add_history(["a"], i)
            self.assertEqual(len(s.lib["history"]), 200)
            self.assertEqual(s.lib["history"][0]["place"], "249")


if __name__ == "__main__":
    unittest.main()
