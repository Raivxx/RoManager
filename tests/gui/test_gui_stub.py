"""Baut die gesamte Oberflaeche gegen den Tk-Stub und fuehrt die wichtigsten Pfade aus."""
import json, os, sys, tempfile, types, unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import stub_tk  # noqa: E402
stub_tk.install()

from ram import afk, gui, roblox, theme  # noqa: E402
from ram.storage import Store  # noqa: E402


def sync_bg(fn, done=None):
    try:
        res, err = fn(), None
    except Exception as ex:  # noqa
        res, err = None, ex
    if done:
        done(res, err)


class GuiStub(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.st = Store(os.path.join(cls.d, "a.dat"), os.path.join(cls.d, "s.json"), os.path.join(cls.d, "l.json"))
        cls.st.upsert({"user_id": 1, "username": "Alpha", "cookie": "c", "status": "ok", "robux": 5, "favorite": True, "group": "Main", "premium": True})
        cls.st.upsert({"user_id": 2, "username": "beta", "cookie": "c2", "status": "expired"})
        cls.st.lib["games"].append({"place": "1", "name": "G", "playing": 3, "visits": 9})
        cls.st.lib["history"].append({"t": 1, "users": ["Alpha"], "place": "1", "job": "", "name": "G"})
        cls.app = gui.App(cls.st)
        cls.app.bg = sync_bg

    def test_all_pages_build(self):
        for key, *_ in gui.NAV:
            self.app.show_page(key)
        self.assertIn("afk", self.app.pages)

    def test_card_selection(self):
        cg = self.app.accounts.cardgrid
        cg.set_items([{"key": "1", "title": "A"}, {"key": "2", "title": "B"}, {"key": "3", "title": "C"}])
        cg._click("1", types.SimpleNamespace(state=0))
        cg._click("3", types.SimpleNamespace(state=0x4))
        self.assertEqual(cg.selected_keys(), ["1", "3"])
        cg._click("2", types.SimpleNamespace(state=0x1))
        self.assertEqual(cg.selected_keys(), ["2", "3"])
        cg.select_all()
        self.assertEqual(len(cg.selected_keys()), 3)

    def test_settings_save_and_validate(self):
        sp = self.app._page("settings")
        for cat, _i, _items in __import__("ram.settingspage", fromlist=["SCHEMA"]).SCHEMA:
            sp.show_cat(cat)
        sp.vars["theme"].set("Hell")
        sp.vars["accent"].set("Pink")
        sp.vars["font_scale"].set("Groß")
        sp.vars["afk_min"].set("4")
        sp.vars["afk_max"].set("9")
        sp.save()
        self.assertEqual(self.st.settings["theme"], "Hell")
        self.assertEqual(self.st.settings["afk_min"], 4)
        sp.vars["afk_max"].set("2")          # max < min -> darf nicht gespeichert werden
        sp.vars["afk_min"].set("4")
        sp.save()
        self.assertEqual(self.st.settings["afk_max"], 9)
        sp.vars["theme"].set("Dunkel"); sp.vars["accent"].set("Blau"); sp.vars["font_scale"].set("Normal")
        sp.vars["afk_max"].set("10"); sp.vars["afk_min"].set("5")
        sp.save()

    def test_afk_toggle_and_status(self):
        with mock.patch("sys.platform", "win32"), mock.patch.object(afk, "roblox_windows", return_value=[]), \
             mock.patch("random.uniform", return_value=60):
            self.app.toggle_afk(True)
            self.assertTrue(self.app.afk.running)
            self.app._afk_refresh()
            self.app.toggle_afk(False)
        self.assertFalse(self.app.afk.running)
        self.app.show_page("afk")
        self.app._status_tick()

    def test_afk_press_now_page(self):
        page = self.app._page("afk")
        with mock.patch.object(self.app.afk, "press_now", return_value=2):
            page.press_now()
        page.refresh()

    def test_start_all_refuses_without_place(self):
        pg = self.app.accounts
        pg.place.set("")
        pg.job.set("")
        with mock.patch.object(self.app, "launch_accounts") as L:
            self.app.start_all()
        L.assert_not_called()

    def test_start_all_launches_valid_accounts_only(self):
        pg = self.app.accounts
        pg.place.set("123")
        pg.job.set("")
        pg.data.set("")
        self.st.settings["multi_roblox"] = True
        with mock.patch("tkinter.messagebox.askyesno", return_value=True), \
             mock.patch.object(self.app, "launch_accounts") as L, \
             mock.patch.object(self.app, "toggle_afk") as T:
            self.app.start_all(afk=True)
        accs = L.call_args[0][0]
        self.assertTrue(all(a.get("status") != "expired" for a in accs))
        self.assertEqual(L.call_args[0][1], "123")
        T.assert_called_once_with(True)

    def test_launch_path(self):
        self.st.settings["multi_roblox"] = False
        with mock.patch("ram.roblox.launch") as L, mock.patch("ram.rbxsettings.apply_for", return_value=[]), mock.patch("time.sleep"):
            self.app.launch_accounts([self.st.accounts[0]], "123", "", "", "Test")
        self.assertEqual(L.call_count, 1)
        self.assertEqual(self.st.lib["history"][0]["name"], "Test")

    def test_close_is_safe(self):
        with mock.patch.object(self.app, "destroy"):
            self.app._close()
        self.assertFalse(self.app.afk.running)


if __name__ == "__main__":
    unittest.main()
