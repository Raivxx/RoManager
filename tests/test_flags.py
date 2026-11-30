import json, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ram import flags, gfxjournal  # noqa: E402


class Flags(unittest.TestCase):
    def setUp(self):  # das echte Journal im AppData-Ordner nie anfassen, kein Hintergrund-Thread
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for patch in (mock.patch.object(gfxjournal, "JOURNAL", os.path.join(tmp.name, "gfx_journal.json")),
                      mock.patch.object(gfxjournal, "start_watch")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_compute(self):
        f = flags.compute({"fps": 300, "msaa": 4, "lighting": "f3", "grass": True, "unbekannt": 1}, {"Eigen": 5})
        self.assertEqual(f["DFIntTaskSchedulerTargetFps"], 300)
        self.assertFalse(f["FFlagTaskSchedulerLimitTargetFpsTo2402"])
        self.assertEqual(f["FIntDebugForceMSAASamples"], 4)
        self.assertTrue(f["FFlagDebugForceFutureIsBrightPhase3"])
        self.assertEqual((f["FIntFRMMinGrassDistance"], f["Eigen"]), (0, 5))
        self.assertNotIn("FFlagTaskSchedulerLimitTargetFpsTo2402", flags.compute({"fps": 144}))

    def test_presets_valid(self):
        for name, p in flags.PRESETS.items():
            for eid in p:
                self.assertIn(eid, flags.BY_ID, name)
            flags.compute(p)

    def test_choice_values_buildable(self):
        for e in flags.CATALOG:
            for _label, v in e.get("choices", []):
                self.assertTrue(e["build"](v))

    def test_parse_custom(self):
        self.assertEqual(flags.parse_custom('{"A": 1, "B": true}'), {"A": 1, "B": True})
        self.assertEqual(flags.parse_custom(""), {})
        for bad in ("[1]", "{", '{"A": [1]}'):
            with self.assertRaises(ValueError):
                flags.parse_custom(bad)

    def test_apply_and_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            v = os.path.join(d, "Versions", "version-abc")
            os.makedirs(v)
            open(os.path.join(v, "RobloxPlayerBeta.exe"), "w").close()
            path = os.path.join(v, "ClientSettings", "ClientAppSettings.json")
            os.makedirs(os.path.dirname(path))
            json.dump({"Fremd": 1}, open(path, "w"))
            n, managed = flags.apply({"A": 1, "B": 2}, [], d)
            self.assertEqual(n, 1)
            self.assertEqual(json.load(open(path)), {"Fremd": 1, "A": 1, "B": 2})
            flags.apply({"A": 5}, managed, d)
            self.assertEqual(json.load(open(path)), {"Fremd": 1, "A": 5})
            flags.apply({}, ["A"], d)
            self.assertEqual(json.load(open(path)), {"Fremd": 1})
            self.assertEqual(flags.apply({}, [], os.path.join(d, "nix"))[0], 0)



class Rbx(unittest.TestCase):
    def test_gfx_active_and_apply(self):
        from ram import rbxsettings, roblox
        st = {"gfx": {"enabled": True, "active": {"fps": 200}, "custom": {}, "managed": [], "user_presets": {"Mein": {"fps": 99}}}}
        self.assertEqual(rbxsettings.gfx_active(st, None), ({"fps": 200}, True))
        self.assertEqual(rbxsettings.gfx_active(st, {"gfx_preset": "Leistung"})[0]["fps"], 240)
        self.assertEqual(rbxsettings.gfx_active(st, {"gfx_preset": "Mein"})[0], {"fps": 99})
        st["gfx"]["enabled"] = False
        self.assertFalse(rbxsettings.gfx_active(st, None)[1])
        self.assertTrue(rbxsettings.gfx_active(st, {"gfx_preset": "Mein"})[1])

    def test_tile_grid(self):
        from ram import roblox
        g = roblox.tile_grid(4, 1920, 1080)
        self.assertEqual(len(g), 4)
        self.assertEqual(g[0], (0, 0, 960, 540))
        self.assertEqual(roblox.tile_grid(0, 100, 100), [])
        self.assertEqual(len(roblox.tile_grid(5, 1920, 1080)), 5)


if __name__ == "__main__":
    unittest.main()
