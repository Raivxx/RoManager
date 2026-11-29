"""Browser-Login: Protokoll bei Abbruch und Fensterfokus. Ohne echten Browser: Prozess, Tabs und Zeit sind ersetzt."""
import unittest
from unittest import mock

from ram import browser


class BrowserLoginLogTest(unittest.TestCase):
    def test_page_info_drops_query_and_fragment(self):
        tabs = [{"type": "page", "url": "https://www.roblox.com/login?returnUrl=/x#top", "title": "Anmelden"}]
        with mock.patch.object(browser, "_cdp_tabs", return_value=tabs):
            info = browser._page_info(1234)
        self.assertEqual(info, "https://www.roblox.com/login (Anmelden)")

    def test_page_info_without_browser_says_unknown(self):
        with mock.patch.object(browser, "_cdp_tabs", return_value=None):
            self.assertEqual(browser._page_info(1234), "unbekannt")

    def test_cancelled_login_logs_the_last_page_without_query(self):
        proc = mock.Mock()
        proc.poll.return_value = None
        tabs = [{"type": "page", "url": "https://www.roblox.com/login?code=abc", "title": "Anmelden"}]
        calls = {"n": 0}

        def cancel():  # bricht erst beim dritten Mal ab, also nach dem Laden der Seite
            calls["n"] += 1
            return calls["n"] >= 3

        with mock.patch.object(browser.subprocess, "Popen", return_value=proc), \
                mock.patch.object(browser, "_cdp_tabs", return_value=tabs), \
                mock.patch.object(browser, "_navigate", return_value=None), \
                mock.patch.object(browser, "log") as log, \
                mock.patch.object(browser.time, "sleep"):
            with self.assertRaises(browser.BrowserError) as ctx:
                browser._try_login("chrome.exe", 300, cancel, lambda *a, **k: None)
        self.assertEqual(str(ctx.exception), "Abgebrochen")
        logged = " ".join(str(c.args[0]) for c in log.call_args_list)
        self.assertIn("Abbruch durch den Nutzer. Letzte Seite: https://www.roblox.com/login (Anmelden)", logged)
        self.assertNotIn("code=abc", logged)

    def test_focus_window_does_nothing_outside_windows(self):
        self.assertFalse(browser._focus_window(1234))


if __name__ == "__main__":
    unittest.main()
