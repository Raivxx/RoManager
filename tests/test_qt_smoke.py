"""Gerüst-Test der Qt-Oberfläche ohne echtes Qt: Ein Ersatzmodul für PySide6 lässt alle Seiten bauen und
die Brücke aufrufen. So fallen Tippfehler, falsche Brückenaufrufe und fehlende Attribute auf.
Das Aussehen und das Verhalten der echten Fenster prüft der Test NICHT - dafür braucht es Windows und PySide6.
Läuft nur, wenn PySide6 nicht installiert ist (sonst übernimmt das die echte Oberfläche)."""
import importlib.util, os, sys, tempfile, types, unittest
from unittest import mock


def _real_pyside_installed():
    return importlib.util.find_spec("PySide6") is not None


class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Any()


class _Any(metaclass=_Meta):
    """Beliebiges Qt-Objekt: nimmt alle Aufrufe und Attribute entgegen und liefert wieder ein Objekt."""

    def __init__(self, *args, **kwargs):
        pass

    def __call__(self, *args, **kwargs):
        return _Any()

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Any()

    def __iter__(self):
        return iter(())

    def __or__(self, other):
        return _Any()

    __ror__ = __and__ = __rand__ = __or__

    def __add__(self, other):
        return _Any()

    __radd__ = __sub__ = __rsub__ = __mul__ = __rmul__ = __truediv__ = __floordiv__ = __add__

    def __gt__(self, other):
        return False

    __lt__ = __ge__ = __le__ = __gt__

    def __int__(self):
        return 0

    __index__ = __int__

    def __float__(self):
        return 0.0

    def __len__(self):
        return 0

    def __bool__(self):
        return False


def _install_stub():
    names = ["PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "PySide6.QtSvg"]
    for name in names:
        mod = types.ModuleType(name)
        mod.__getattr__ = lambda attr: _Any
        sys.modules[name] = mod
    sys.modules["PySide6"].QtCore = sys.modules["PySide6.QtCore"]


@unittest.skipIf(_real_pyside_installed(), "echtes PySide6 vorhanden - Gerüst-Test nicht nötig")
class QtShellTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for name in list(sys.modules):
            if name == "qtui" or name.startswith("qtui.") or name.startswith("PySide6"):
                del sys.modules[name]
        _install_stub()
        global qtui_window, qtui_accounts, qtui_pages, qtui_common, qtui_dialogs, qtui_tutorial, qtui_motion, Bridge, Store, StorageError
        from qtui import common as qtui_common, dialogs as qtui_dialogs, tutorial as qtui_tutorial
        from qtui import motion as qtui_motion
        from qtui import accounts as qtui_accounts, pages as qtui_pages, window as qtui_window
        from ram.bridge import Bridge
        from ram.storage import Store, StorageError

    def setUp(self):
        from ram import gfxjournal  # das echte Journal im AppData-Ordner nie anfassen
        patch = mock.patch.object(gfxjournal, "JOURNAL", os.path.join(tempfile.mkdtemp(), "gfx_journal.json"))
        patch.start()
        self.addCleanup(patch.stop)

    def _bridge(self, accounts=None):
        d = tempfile.mkdtemp()
        st = Store(data_file=os.path.join(d, "a.dat"), settings_file=os.path.join(d, "s.json"),
                   library_file=os.path.join(d, "l.json"))
        st.accounts = accounts or [
            {"user_id": 1, "username": "Alpha", "cookie": "C1", "status": "ok", "robux": 10, "group": "Main",
             "favorite": True, "notes": "Haupt", "fps": 144},
            {"user_id": 2, "username": "Beta", "cookie": "C2", "status": "expired", "robux": 0, "group": "Alt"},
        ]
        return Bridge(st, updates=False)

    def _window(self, bridge):
        return qtui_window.MainWindow(bridge)

    def test_every_page_builds_and_shows(self):
        win = self._window(self._bridge())
        for name in win.pages:
            win.goto(name)  # darf nicht abstürzen; die Anzeige selbst prüft der Stub nicht

    def test_accounts_detail_single_and_multi(self):
        bridge = self._bridge()
        win = self._window(bridge)
        page = win.accounts
        page.refresh()
        page.selected_accounts = lambda: [page.rows[0]]
        page.selected_uids = lambda: [1]
        page.update_detail()
        page.selected_accounts = lambda: list(page.rows)
        page.selected_uids = lambda: [1, 2]
        page.update_detail()

    def test_launch_uses_bridge_and_waits_for_job(self):
        bridge = self._bridge()
        win = self._window(bridge)
        with mock.patch.object(bridge, "launch", return_value={"error": "kein Roblox"}) as launch, \
                mock.patch.object(win, "toast") as toast:
            win.start_accounts([1], "123", "", "", "")
        launch.assert_called_once()
        toast.assert_called()

    def test_settings_save_roundtrip(self):
        bridge = self._bridge()
        win = self._window(bridge)
        page = win.pages["settings"]
        page.show_page()
        page.draft["auto_check"] = False
        with mock.patch.object(bridge, "settings_save", return_value={"ok": True}) as save, \
                mock.patch.object(win, "toast"):
            page.save(False)
        save.assert_called_once()
        self.assertFalse(save.call_args[0][0]["auto_check"])

    def test_graphics_collect_returns_payload(self):
        win = self._window(self._bridge())
        page = win.pages["graphics"]
        page.show_page()
        payload = page.collect()
        self.assertEqual(set(payload), {"enabled", "active", "custom", "options"})
        self.assertIsInstance(payload["active"], dict)

    def test_switch_knob_matches_state_when_set_without_signals(self):
        """Die Grafikseite setzt Flags mit blockSignals. Dann gibt es kein „toggled“ und keine Animation.
        Der Regler muss trotzdem sofort in der neuen Stellung stehen, sonst wirkt der Schalter tot."""
        sw = qtui_common.Switch("Test")
        sw.signalsBlocked = lambda: True
        sw.setChecked(True)
        self.assertEqual(sw._pos, 1.0)
        sw.setChecked(False)
        self.assertEqual(sw._pos, 0.0)

    def test_wait_job_for_browser_login_keeps_cancel_button_away_from_keys(self):
        """Beim Browser-Login tippt der Nutzer im Browser. Enter, Leertaste und Esc dürfen den Abbrechen-Knopf
        dann nicht auslösen, sonst bricht der Login ab, wenn das Fortschrittsfenster den Fokus hat."""
        dlg = mock.MagicMock()
        dlg.wasCanceled.return_value = False
        btn = mock.MagicMock()
        dlg.findChild.return_value = btn
        bridge = mock.MagicMock()
        bridge.job_status.return_value = {"ok": True, "status": "done", "text": "", "question": None}
        with mock.patch.object(qtui_common, "_WaitDialog", return_value=dlg):
            qtui_common.wait_job(None, bridge, 7, "Browser-Login", external_input=True)
        btn.setAutoDefault.assert_called_once_with(False)
        btn.setDefault.assert_called_once_with(False)
        btn.setFocusPolicy.assert_called_once()
        self.assertTrue(dlg.ignore_escape)

    def test_wait_job_for_other_jobs_keeps_default_behaviour(self):
        dlg = mock.MagicMock()
        dlg.wasCanceled.return_value = False
        bridge = mock.MagicMock()
        bridge.job_status.return_value = {"ok": True, "status": "done", "text": "", "question": None}
        with mock.patch.object(qtui_common, "_WaitDialog", return_value=dlg):
            qtui_common.wait_job(None, bridge, 8, "Prüfen")
        dlg.findChild.assert_not_called()
        self.assertFalse(dlg.ignore_escape)

    def test_import_dialog_and_cookie_dialog_construct(self):
        win = self._window(self._bridge())
        qtui_dialogs.ImportDialog(win)
        qtui_dialogs.CookieDialog(win)
        qtui_dialogs.AddChooser(win)

    def test_lock_page_unlock_wrong_password(self):
        bridge = self._bridge()
        bridge.locked = True
        win = qtui_window.MainWindow(bridge, locked=True, load_error="Falsches Passwort")
        self.assertTrue(hasattr(win, "lock_page"))
        with mock.patch.object(bridge, "unlock", return_value={"ok": False, "error": "nein"}) as unlock:
            win.lock_page.unlock()
        unlock.assert_called_once()

    def test_bridge_window_adapter_forwards_dialog_kind(self):
        bridge = self._bridge()
        win = self._window(bridge)
        with mock.patch.object(win, "dialog", return_value=["C:/x.ramb"]) as dlg:
            res = bridge.window.create_file_dialog("save", allow_multiple=False, save_filename="a.ramb", file_types=("RAM (*.ramb)",))
        dlg.assert_called_once()
        self.assertEqual(tuple(res), ("C:/x.ramb",))

    def test_update_check_reports_current_and_newer(self):
        bridge = self._bridge()
        win = self._window(bridge)
        with mock.patch.object(bridge, "update_check_start", return_value={"job": 7}), \
                mock.patch.object(bridge, "job_status",
                                  return_value={"status": "done", "result": {"ok": True, "current": True, "version": "2.12.2"}}), \
                mock.patch.object(qtui_window, "UpdateDialog") as dlg, mock.patch.object(win, "toast") as toast:
            win.check_updates(manual=True)
            win._poll_update()
        dlg.assert_not_called()
        self.assertIsNone(win.pending_update)
        self.assertIn("aktuelle Version", toast.call_args[0][0])
        newer = {"ok": True, "current": False, "version": "2.13.0", "notes": "", "page": "", "repo": ""}
        with mock.patch.object(bridge, "update_check_start", return_value={"job": 8}), \
                mock.patch.object(bridge, "job_status", return_value={"status": "done", "result": newer}), \
                mock.patch.object(qtui_window, "UpdateDialog") as dlg, \
                mock.patch.object(win, "show_update_banner") as banner:
            win.check_updates(manual=False)
            win._poll_update()
        dlg.assert_not_called()  # beim Start kein Fenster, nur die Leiste oben
        self.assertEqual(win.pending_update["version"], "2.13.0")
        banner.assert_called_once_with(newer)

    def test_failed_check_never_opens_the_update_window(self):
        bridge = self._bridge()
        win = self._window(bridge)
        for status in ({"status": "done", "result": {"ok": False, "error": "GitHub bremst gerade"}},
                       {"status": "error", "error": "Keine Verbindung"}):
            with mock.patch.object(bridge, "update_check_start", return_value={"job": 9}), \
                    mock.patch.object(bridge, "job_status", return_value=status), \
                    mock.patch.object(qtui_window, "UpdateDialog") as dlg, mock.patch.object(win, "found_update") as found:
                win.check_updates(manual=False)
                win._poll_update()
            dlg.assert_not_called()
            found.assert_not_called()
        self.assertIsNone(win.pending_update)

    def test_auto_update_setting_installs_without_a_window(self):
        bridge = self._bridge()
        win = self._window(bridge)
        bridge.store.settings["auto_update"] = True
        with mock.patch.object(win, "install_update") as install, mock.patch.object(qtui_window, "UpdateDialog") as dlg:
            win.found_update({"version": "2.13.0"})
        install.assert_called_once()
        dlg.assert_not_called()

    def test_install_button_opens_the_window_only_when_clicked(self):
        bridge = self._bridge()
        win = self._window(bridge)
        with mock.patch.object(qtui_window, "UpdateDialog") as dlg, mock.patch.object(win, "install_update") as install, \
                mock.patch.object(win, "toast") as toast:
            win.install_pending_update()  # ohne gefundene Version
            self.assertEqual(toast.call_args[0][1], "warn")
            dlg.assert_not_called()
            win.pending_update = {"version": "2.13.0"}
            dlg.return_value.exec.return_value = 0  # „Später“
            win.install_pending_update()
            install.assert_not_called()
            dlg.return_value.exec.return_value = 1  # „Jetzt installieren“
            win.install_pending_update()
        install.assert_called_once()

    def test_motion_levels_scale_durations(self):
        try:
            qtui_motion.set_level("aus")
            self.assertFalse(qtui_motion.enabled())
            self.assertEqual(qtui_motion.ms(200), 0)
            self.assertEqual(qtui_motion.shift(), 0)
            qtui_motion.set_level("dezent")
            self.assertTrue(qtui_motion.enabled())
            self.assertEqual(qtui_motion.ms(200), 100)
            self.assertEqual(qtui_motion.shift(), 6)
            qtui_motion.set_level("normal")
            self.assertEqual(qtui_motion.ms(200), 200)
            qtui_motion.set_level("wild")
            self.assertEqual(qtui_motion.level(), "normal")
        finally:
            qtui_motion.set_level("normal")

    def test_motion_fade_without_duration_finishes_at_once(self):
        widget = mock.Mock()
        done = []
        qtui_motion.fade(widget, 0.0, 1.0, 0, on_done=lambda: done.append(True))
        self.assertEqual(done, [True])
        widget.setGraphicsEffect.assert_called_once_with(None)

    def test_apply_settings_sets_motion_and_font_size(self):
        app = mock.Mock()
        try:
            qtui_window.apply_settings(app, {"ui_motion": "aus", "font_scale": 1.15, "accent": "Blau"})
            self.assertEqual(qtui_motion.level(), "aus")
            self.assertIn("font-size: 14px", app.setStyleSheet.call_args[0][0])
            qtui_window.apply_settings(app, {"ui_motion": "wild", "font_scale": "kaputt"})
            self.assertEqual(qtui_motion.level(), "normal")
            self.assertIn("font-size: 12px", app.setStyleSheet.call_args[0][0])
        finally:
            qtui_motion.set_level("normal")

    def test_start_all_asks_only_when_setting_is_on(self):
        bridge = self._bridge()
        win = self._window(bridge)
        page = win.accounts
        page.refresh()
        bridge.store.settings["confirm_start_all"] = True
        with mock.patch.object(qtui_accounts, "confirm", return_value=False) as ask, \
                mock.patch.object(win, "start_accounts") as start:
            page.start_all()
        ask.assert_called_once()
        start.assert_not_called()
        bridge.store.settings["confirm_start_all"] = False
        with mock.patch.object(qtui_accounts, "confirm", return_value=False) as ask, \
                mock.patch.object(win, "start_accounts") as start:
            page.start_all()
        ask.assert_not_called()
        start.assert_called_once()

    def test_settings_keep_unsaved_changes_when_switching_pages(self):
        win = self._window(self._bridge())
        page = win.pages["settings"]
        win.goto("settings")
        page._set("font_scale", 1.15)
        win.goto("accounts")
        win.goto("settings")
        self.assertEqual(page._dirty(), ["font_scale"])
        page.discard()
        self.assertEqual(page._dirty(), [])

    def test_settings_search_finds_settings_across_categories(self):
        win = self._window(self._bridge())
        page = win.pages["settings"]
        page.show_page()
        page.search.text = lambda: "schrift"
        page.render_category()
        self.assertIn("font_scale", page.controls)
        page.search.text = lambda: "gibtesnicht"
        page.render_category()
        self.assertEqual(page.controls, {})

    def test_setup_dialog_builds_with_real_radio_buttons(self):
        """Die Ersteinrichtung nutzt QRadioButton. Die Klasse kennt setWordWrap nicht (nur QLabel hat das).
        Dieser Aufruf hat den Start mit „Startfehler“ abgebrochen. Der Stub merkt das sonst nicht."""

        class _RadioButton(_Any):
            def __getattr__(self, name):
                if name == "setWordWrap":
                    raise AttributeError(f"'PySide6.QtWidgets.QRadioButton' object has no attribute '{name}'")
                return super().__getattr__(name)

        with mock.patch.object(qtui_dialogs, "QRadioButton", _RadioButton):
            qtui_dialogs.SetupDialog(self._bridge())

    def test_tour_stops_when_the_window_locks(self):
        win = self._window(self._bridge())
        win.start_tour()
        self.assertIsNotNone(win.tour)
        win.show_lock()
        self.assertIsNone(win.tour)

    def test_tour_does_not_start_while_locked(self):
        bridge = self._bridge()
        bridge.store.settings["tutorial_seen"] = False
        win = qtui_window.MainWindow(bridge, locked=True)
        qtui_tutorial.maybe_show(win)
        self.assertIsNone(win.tour)
        self.assertFalse(bridge.store.settings.get("tutorial_seen"))

    def test_tour_starts_once_after_unlocking(self):
        bridge = self._bridge()
        bridge.store.settings["tutorial_seen"] = False
        win = qtui_window.MainWindow(bridge, locked=True)
        win.unlocked()
        self.assertIsNotNone(win.tour)
        self.assertTrue(bridge.store.settings.get("tutorial_seen"))

    def test_tour_walks_all_steps_and_finishes(self):
        win = self._window(self._bridge())
        win.start_tour()
        tour = win.tour
        for _ in range(len(qtui_tutorial.STEPS) - 1):
            tour.nxt()
        self.assertEqual(tour.i, len(qtui_tutorial.STEPS) - 1)
        tour.nxt()
        self.assertIsNone(win.tour)

    def test_tour_wait_step_advances_when_user_opens_page(self):
        win = self._window(self._bridge())
        win.start_tour()
        tour = win.tour
        idx = next(i for i, s in enumerate(qtui_tutorial.STEPS) if s.get("wait") == "games")
        tour.i = idx
        tour.show_step()
        self.assertFalse(tour.next.isEnabled())
        tour.on_nav("games")
        tour._advance_from(idx)
        self.assertEqual(tour.i, idx + 1)
        tour.finish()

    def test_tour_prev_and_action_do_not_crash(self):
        win = self._window(self._bridge())
        win.start_tour()
        tour = win.tour
        tour.nxt()
        tour.prev()
        self.assertEqual(tour.i, 0)
        tour._do_action()
        tour.finish()

    def test_settings_accept_accent_names_and_shortcuts(self):
        from ram import schema
        self.assertEqual(schema.validate({"accent": "Blau"}, True), {"accent": "Blau"})
        with self.assertRaises(ValueError):
            schema.validate({"accent": "Unbekannt"}, True)
        self.assertEqual(schema.validate({"key_check": "  F6 "}, True), {"key_check": "F6"})

    def test_tools_page_has_report_cards_with_buttons(self):
        win = self._window(self._bridge())
        page = win.pages["tools"]
        page.show_page()
        titles = [spec[0] for spec in page.specs]
        for title in ("Konten-Check", "Gruppen-Übersicht", "Startstatistik", "Verlauf als CSV",
                      "Benutzernamen kopieren", "Diagnosepaket", "Backup prüfen", "Speicher",
                      "Roblox-Ordner öffnen", "Tastenkürzel"):
            self.assertIn(title, titles)
        self.assertEqual(len(page.buttons), len(page.specs))

    def test_update_dialog_has_one_card_per_section(self):
        win = self._window(self._bridge())
        rel = {"version": "2.16.1", "notes": "### Neu\n- Eins\n- Zwei\n### Behoben\n- Drei", "page": "https://x"}
        qtui_dialogs.UpdateDialog(win, rel)  # baut das ganze Fenster einmal durch
        with mock.patch.object(qtui_dialogs.UpdateDialog, "_section", return_value=mock.MagicMock()) as section:
            qtui_dialogs.UpdateDialog(win, rel)
        self.assertEqual([c.args for c in section.call_args_list], [("Neu", ["Eins", "Zwei"]), ("Behoben", ["Drei"])])
        with mock.patch.object(qtui_dialogs.UpdateDialog, "_section") as section:
            qtui_dialogs.UpdateDialog(win, {"version": "2.16.1", "notes": ""})
        section.assert_not_called()

    def test_report_dialog_gets_text_or_toast_on_error(self):
        win = self._window(self._bridge())
        page = win.pages["tools"]
        with mock.patch.object(qtui_pages, "ReportDialog") as dlg:
            page.show_report("Test", win.bridge.tools_shortcuts())
        dlg.assert_called_once()
        self.assertIn("Ctrl+F", dlg.call_args[0][2])
        with mock.patch.object(win, "toast") as toast:
            page.show_report("Test", {"ok": False, "error": "Nein"})
        toast.assert_called_once_with("Nein", "error")

    def test_tools_callbacks_write_files_and_copy_names(self):
        win = self._window(self._bridge())
        page = win.pages["tools"]
        d = tempfile.mkdtemp()
        with mock.patch.object(win, "pick_path", return_value=os.path.join(d, "v.csv")), \
                mock.patch.object(win, "toast"):
            page.history_csv()
        self.assertTrue(os.path.exists(os.path.join(d, "v.csv")))
        with mock.patch.object(win, "pick_path", return_value=os.path.join(d, "d.zip")), \
                mock.patch.object(win, "toast"):
            page.diagnostic()
        self.assertTrue(os.path.exists(os.path.join(d, "d.zip")))
        with mock.patch.object(qtui_common, "copy_text", return_value=True) as copy, \
                mock.patch.object(win, "toast") as toast:
            page.copy_names()
        copy.assert_called_once_with("Alpha\nBeta")
        toast.assert_called_once_with("2 Benutzernamen kopiert")

    def test_backup_check_shows_report_without_importing(self):
        bridge = self._bridge()
        win = self._window(bridge)
        page = win.pages["tools"]
        path = os.path.join(tempfile.mkdtemp(), "b.ramb")
        self.assertTrue(bridge.backup_export(path, "geheim123")["ok"])
        before = len(bridge.store.accounts)
        with mock.patch.object(win, "pick_path", return_value=path), \
                mock.patch.object(page, "ask_password", return_value="geheim123"), \
                mock.patch.object(qtui_pages, "ReportDialog") as dlg:
            page.backup_check()
        self.assertIn("Das Backup ist in Ordnung", dlg.call_args[0][2])
        self.assertEqual(len(bridge.store.accounts), before)


if __name__ == "__main__":
    unittest.main()
