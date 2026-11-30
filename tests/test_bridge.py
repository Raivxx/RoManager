"""Tests der Brücke zur Webansicht - ohne Netzwerk und ohne Fenster."""
import os, tempfile, unittest, json
from unittest import mock

from ram import gfxjournal
from ram.bridge import Bridge
from ram.storage import Store


def make_store(accs):
    d = tempfile.mkdtemp()
    st = Store(data_file=os.path.join(d, "a.dat"), settings_file=os.path.join(d, "s.json"),
               library_file=os.path.join(d, "l.json"))
    st.accounts = accs
    return st


ACCS = [
    {"user_id": 1, "username": "Alpha", "cookie": "SECRET-1", "status": "ok", "robux": 10, "favorite": True, "group": "Main"},
    {"user_id": 2, "username": "Beta", "cookie": "SECRET-2", "status": "expired", "robux": 0, "group": "Alt"},
    {"user_id": 3, "username": "Gamma", "cookie": "SECRET-3", "status": "ok", "robux": 5, "group": "Main"},
]


class FakeJob:
    """Ersatz für einen Hintergrund-Auftrag: nie abgebrochen, Fortschritt wird verworfen."""
    ask = None

    def cancelled(self):
        return False

    def progress(self, *a, **k):
        pass


class BridgeTest(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(gfxjournal, "JOURNAL", os.path.join(tempfile.mkdtemp(), "gfx_journal.json"))  # nie das echte Journal
        patch.start()
        self.addCleanup(patch.stop)
        self.b = Bridge(make_store([dict(a) for a in ACCS]))

    def _patch(self, obj, name, value):
        orig = getattr(obj, name)
        setattr(obj, name, value)
        self.addCleanup(setattr, obj, name, orig)

    def test_busy_accounts_in_game_or_in_running_start_are_skipped(self):
        from ram import api
        self._patch(api, "presence", lambda cookie, ids: {1: {"type": 2}, 3: {"type": 1}})
        self.assertEqual(self.b._busy_accounts(self.b._find([1, 3])), {1})
        self.b._pending.add(3)                       # läuft gerade in einem Start
        self.assertEqual(self.b._busy_accounts(self.b._find([1, 3])), {1, 3})
        self.b._pending.discard(3)
        self._patch(api, "presence", lambda cookie, ids: {})
        self.assertEqual(self.b._busy_accounts(self.b._find([1, 3])), set())

    def test_skip_open_setting_off_starts_accounts_in_game(self):
        from ram import api
        self.b.store.settings["skip_open"] = False
        self._patch(api, "presence", lambda cookie, ids: {1: {"type": 2}})
        self.assertEqual(self.b._busy_accounts(self.b._find([1])), set())

    def test_failed_account_is_skipped_and_others_still_start(self):
        from ram import api, bridge, rbxsettings, roblox
        self.b.store.settings["launch_delay"] = 0
        self._patch(rbxsettings, "apply_for", lambda s, a: [])
        self._patch(bridge, "JOIN_TIMEOUT_S", 0.2)
        self._patch(bridge, "JOIN_POLL_S", 0.01)
        calls = {"n": 0}

        def fake_presence(cookie, ids):
            calls["n"] += 1
            return {} if calls["n"] == 1 else {3: {"type": 2}}   # erst Vorprüfung, dann Beitritt von Gamma

        def fake_launch(cookie, place, job, confirm, data, exe=None):
            if cookie == "SECRET-1":
                raise roblox.RobloxError("Auth-Ticket fehlgeschlagen (HTTP 503)")

        self._patch(api, "presence", fake_presence)
        self._patch(roblox, "launch", fake_launch)
        res = self.b._launch_work(self.b._find([1, 3]), "7711635737", "", "", "", FakeJob())
        self.assertEqual(res["started"], ["Gamma"])
        self.assertEqual(len(res["failed"]), 1)
        self.assertIn("Alpha", res["failed"][0])
        self.assertEqual(res["skipped"], [])

    def test_account_that_did_not_join_is_not_skipped_on_retry(self):
        from ram import api, bridge, rbxsettings, roblox
        self.b.store.settings["launch_delay"] = 0
        self._patch(rbxsettings, "apply_for", lambda s, a: [])
        self._patch(bridge, "JOIN_TIMEOUT_S", 0.05)
        self._patch(bridge, "JOIN_POLL_S", 0.01)
        launches = []
        self._patch(roblox, "launch", lambda cookie, *a, **k: launches.append(cookie))
        self._patch(api, "presence", lambda cookie, ids: {})   # niemand kommt ins Spiel
        accs = self.b._find([1])
        first = self.b._launch_work(accs, "7711635737", "", "", "", FakeJob())
        self.assertEqual(first["started"], [])
        self.assertEqual(len(first["failed"]), 1)
        second = self.b._launch_work(accs, "7711635737", "", "", "", FakeJob())
        self.assertEqual(second["skipped"], [])                 # kein falsches „schon offen“
        self.assertEqual(len(launches), 2)

    def test_unlock_rewrites_file_when_password_lock_is_off(self):
        d = tempfile.mkdtemp()
        paths = dict(data_file=os.path.join(d, "a.dat"), settings_file=os.path.join(d, "s.json"),
                     library_file=os.path.join(d, "l.json"))
        st = Store(**paths)
        st.accounts = [dict(ACCS[0])]
        st.password = "geheim123"
        st.settings["use_password"] = True
        st.save()
        st.save_settings()
        st2 = Store(**paths)
        st2.settings["use_password"] = False      # Sperre ausgeschaltet, Datei aber noch verschlüsselt
        st2.save_settings()
        self.assertTrue(st2.needs_password())
        b = Bridge(st2, locked=True)
        self.assertTrue(b.unlock("geheim123")["ok"])
        self.assertFalse(Store(**paths).needs_password())
        st3 = Store(**paths)
        st3.load()
        self.assertEqual(len(st3.accounts), 1)

    def _fake_roblox(self):
        from ram import rbxsettings
        root = tempfile.mkdtemp()
        for name in ("version-aaa", "version-bbb"):
            d = os.path.join(root, "Versions", name)
            os.makedirs(d)
            open(os.path.join(d, "RobloxPlayerBeta.exe"), "w").close()
        orig = rbxsettings.roblox_dir
        rbxsettings.roblox_dir = lambda: root
        self.addCleanup(setattr, rbxsettings, "roblox_dir", orig)
        return root

    def test_roblox_version_choice_and_exe(self):
        self._fake_roblox()
        names = [v["name"] for v in self.b.roblox_versions()]
        self.assertEqual(set(names), {"version-aaa", "version-bbb"})
        choices = [v for _l, v in self.b._version_choices()]
        self.assertEqual(choices[0], "auto")
        self.assertIn("version-aaa", choices)
        self.assertEqual(self.b._roblox_exe(), None)            # Standard: Automatisch
        self.b.store.settings["roblox_version"] = "version-aaa"
        self.assertTrue(self.b._roblox_exe().endswith("RobloxPlayerBeta.exe"))
        self.b.store.settings["roblox_version"] = "custom"
        self.b.store.settings["roblox_custom_exe"] = "/gibt/es/nicht.exe"
        self.assertIsNone(self.b._roblox_exe())                  # eigene Datei fehlt -> Automatik

    def test_settings_save_keeps_uninstalled_version_valid(self):
        self._fake_roblox()
        self.b.store.settings["roblox_version"] = "version-alt"   # nicht mehr installiert
        res = self.b.settings_save({"roblox_version": "version-alt", "multi_roblox": False})
        self.assertTrue(res["ok"], res)
        res = self.b.settings_save({"roblox_version": "version-gibtsnicht"})
        self.assertFalse(res["ok"])

    def test_account_place_saved_and_validated(self):
        self.assertEqual(self.b.set_account_place([1], " 7711635737 "), {"ok": True})
        acc = self.b.store.find(1)
        self.assertEqual(acc["place_id"], "7711635737")
        self.assertIn("place_id", self.b.state()["accounts"][0])
        res = self.b.set_account_place([1], "https://roblox.com/games/abc")
        self.assertFalse(res["ok"])
        self.assertEqual(self.b.store.find(1)["place_id"], "7711635737")

    def test_launch_without_place_needs_account_place(self):
        res = self.b.launch([1, 3], "", "", "", False, "")
        self.assertFalse(res["ok"])
        self.assertIn("Startspiel", res["error"])

    def test_state_never_contains_cookies(self):
        text = json.dumps(self.b.state())
        self.assertNotIn("SECRET", text)
        self.assertNotIn('"cookie"', text)

    def test_state_stats_and_filter(self):
        s = self.b.state()
        self.assertEqual(s["stats"]["total"], 3)
        self.assertEqual(s["stats"]["expired"], 1)
        self.assertEqual(s["stats"]["favorites"], 1)
        fav = self.b.state(flt="Favoriten")["accounts"]
        self.assertEqual([a["username"] for a in fav], ["Alpha"])
        exp = self.b.state(flt="Abgelaufen")["accounts"]
        self.assertEqual([a["live"] for a in exp], ["expired"])

    def test_search_matches_name(self):
        names = [a["username"] for a in self.b.state(query="gam")["accounts"]]
        self.assertEqual(names, ["Gamma"])

    def test_live_state_from_presence(self):
        self.b.presence = {1: {"type": 2, "label": "Im Spiel", "where": "Obby"}, 3: {"type": 1, "label": "Online", "where": ""}}
        by_name = {a["username"]: a for a in self.b.state()["accounts"]}
        self.assertEqual(by_name["Alpha"]["live"], "ingame")
        self.assertEqual(by_name["Alpha"]["activity"], "Obby")
        self.assertEqual(by_name["Gamma"]["live"], "online")
        self.assertEqual(by_name["Beta"]["live"], "expired")
        self.assertEqual(self.b.state()["stats"]["ingame"], 1)

    def test_favorite_group_and_remove(self):
        self.b.toggle_favorite([3])
        self.assertTrue(self.b.store.find(3)["favorite"])
        self.b.set_group([3], "  Trading  ")
        self.assertEqual(self.b.store.find(3)["group"], "Trading")
        self.assertEqual(self.b.remove([2])["removed"], 1)
        self.assertIsNone(self.b.store.find(2))

    def test_copy_cookie_only_on_request(self):
        self.assertEqual(self.b.copy_cookie(1), {"ok": True, "cookie": "SECRET-1"})
        self.assertFalse(self.b.copy_cookie(99)["ok"])

    def test_launch_validation(self):
        self.assertFalse(self.b.launch([2], place="1")["ok"])          # abgelaufen
        self.assertFalse(self.b.launch([1])["ok"])                    # kein Ziel
        self.assertFalse(self.b.launch([1, 3], place="1")["ok"])      # Multi Roblox aus

    def test_check_without_selection(self):
        self.assertFalse(self.b.check([])["ok"])


if __name__ == "__main__":
    unittest.main()


def read_all(root, folder, pattern):
    import glob
    text = ""
    for path in glob.glob(os.path.join(root, folder, pattern)):
        with open(path, encoding="utf-8") as f:
            text += f.read()
    return text


class WebUiContractTest(unittest.TestCase):
    """Jede Methode, die die Oberfläche aufruft, muss in der Brücke existieren."""

    def test_every_js_call_exists_in_bridge(self):
        import re
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        js = read_all(root, "webui", "*.js")
        src = read_all(root, "ram", "bridge*.py")
        calls = set(re.findall(r'call\("(\w+)"', js))
        self.assertTrue(calls)
        missing = [c for c in calls if f"def {c}(" not in src]
        self.assertEqual(missing, [])
