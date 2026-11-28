"""Einrichtungsdialog beim ersten Start: baut sich ohne Fehler auf (Regression fuer 'sync'-Fehler in 2.8.0/2.8.1)."""
import os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import stub_tk  # noqa: E402
stub_tk.install()

import tkinter as tk  # noqa: E402
from ram import firstrun, theme  # noqa: E402


class FirstRunDialogTest(unittest.TestCase):
    def setUp(self):
        theme.init_fonts(1.0)
        theme.set_theme("Dunkel", "Blau")

    def test_dialog_builds_and_returns_standard_protection(self):
        # Der Stub fuehrt keine Befehle aus; eine falsche Referenz (z. B. command=sync vor der
        # Definition von sync) wirft beim Aufbau trotzdem einen Fehler.
        self.assertIsNone(firstrun.ask_setup(tk.Tk()))


if __name__ == "__main__":
    unittest.main()
