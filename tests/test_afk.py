import os, sys, time, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ram import afk  # noqa: E402


class Afk(unittest.TestCase):
    def test_keys_and_modes(self):
        self.assertIn(afk.DEFAULT_KEY, afk.KEYS)
        for name, vk in afk.KEYS.items():
            self.assertTrue(0 < vk < 256, name)
        self.assertTrue(afk.MODES[0].startswith("Hintergrund"))

    def test_no_windows_is_safe(self):
        with mock.patch("sys.platform", "linux"):
            self.assertEqual(afk.roblox_windows(), [])
            c = afk.AfkController()
            self.assertEqual(c.press_now({"key": afk.DEFAULT_KEY, "mode": afk.MODES[0]}), 0)
            self.assertIn("Windows", c.last_error)

    def test_press_counts_and_targets_windows(self):
        c = afk.AfkController()
        calls = []
        with mock.patch("sys.platform", "win32"), \
             mock.patch.object(afk, "roblox_windows", return_value=[11, 22]), \
             mock.patch.object(afk, "_press_window", side_effect=lambda h, vk, m: calls.append((h, vk, m))):
            n = c.press_now({"key": "Shift", "mode": afk.MODES[0]})
        self.assertEqual(n, 2)
        self.assertEqual(calls, [(11, 0x10, afk.MODES[0]), (22, 0x10, afk.MODES[0])])
        self.assertEqual(c.count, 1)
        self.assertEqual(c.windows, 2)

    def test_no_roblox_window_reports(self):
        c = afk.AfkController()
        with mock.patch("sys.platform", "win32"), mock.patch.object(afk, "roblox_windows", return_value=[]):
            self.assertEqual(c.press_now({"key": afk.DEFAULT_KEY, "mode": afk.MODES[0]}), 0)
        self.assertEqual(c.last_error, "Kein Roblox-Fenster gefunden")
        self.assertEqual(c.count, 0)

    def test_loop_starts_and_stops(self):
        c = afk.AfkController()
        with mock.patch("sys.platform", "win32"), mock.patch.object(afk, "roblox_windows", return_value=[]), \
             mock.patch("random.uniform", return_value=0.01):
            c.start({"key": afk.DEFAULT_KEY, "mode": afk.MODES[0], "min": 1, "max": 1})
            self.assertTrue(c.running)
            time.sleep(0.15)
            c.stop()
        self.assertFalse(c.running)

    def test_interval_bounds_used(self):
        c = afk.AfkController()
        seen = []

        def fake_uniform(lo, hi):
            seen.append((lo, hi))
            return lo
        with mock.patch("sys.platform", "win32"), mock.patch.object(afk, "roblox_windows", return_value=[]), \
             mock.patch("random.uniform", side_effect=fake_uniform):
            c.start({"key": afk.DEFAULT_KEY, "mode": afk.MODES[0], "min": 3, "max": 7})
            time.sleep(0.05)
            c.stop()
        self.assertTrue(seen)
        self.assertEqual(seen[0], (3, 7))


if __name__ == "__main__":
    unittest.main()
