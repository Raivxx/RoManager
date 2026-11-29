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


class BrowserLoginConfirmTest(unittest.TestCase):
    def _run(self, cookies, accept):
        proc = mock.Mock()
        proc.poll.return_value = None
        seq = iter(cookies)
        tabs = [{"type": "page", "url": "https://www.roblox.com/login", "title": "Anmelden"}]
        with mock.patch.object(browser.subprocess, "Popen", return_value=proc), \
                mock.patch.object(browser, "_free_port", return_value=9222), \
                mock.patch.object(browser, "_cdp_tabs", return_value=tabs), \
                mock.patch.object(browser, "_navigate", return_value=None), \
                mock.patch.object(browser, "_get_cookie", side_effect=lambda port: next(seq)), \
                mock.patch.object(browser, "log") as log, \
                mock.patch.object(browser.time, "sleep"):
            result = browser._try_login("chrome.exe", 300, lambda: False, lambda *a, **k: None, accept)
        return result, proc, [str(c.args[0]) for c in log.call_args_list]

    def test_cookie_counts_only_after_roblox_confirms_it(self):
        # Ein Cookie kann schon vor dem Ende des Logins auftauchen (z. B. vor dem Bestaetigungscode).
        # Dann darf der Browser nicht zugehen, sondern wartet, bis Roblox das Cookie annimmt.
        seen = []

        def accept(cookie):
            seen.append(cookie)
            if cookie != "full":
                raise RuntimeError("Cookie ungueltig oder abgelaufen (HTTP 403)")

        result, proc, logged = self._run(["partial", "partial", "full"], accept)
        self.assertEqual(result, "full")
        self.assertEqual(seen, ["partial", "partial", "full"])
        self.assertEqual(sum("noch nicht bestaetigt" in m for m in logged), 1)  # nur bei Aenderung protokollieren
        self.assertTrue(any(m.startswith("Cookie erhalten, von Roblox bestaetigt") for m in logged))
        self.assertNotIn("partial", " ".join(logged))  # Cookie-Werte stehen nie im Protokoll
        proc.terminate.assert_called_once()  # der Browser wird erst nach der Bestaetigung beendet

    def test_without_check_the_first_cookie_is_used(self):
        result, _proc, logged = self._run(["abc"], None)
        self.assertEqual(result, "abc")
        self.assertFalse(any("noch nicht" in m for m in logged))


class BrowserWorkTest(unittest.TestCase):
    def test_browser_login_asks_roblox_before_accepting_the_cookie(self):
        from ram import bridge
        info = {"user_id": 1, "username": "u", "display_name": "u"}
        fake = mock.Mock()  # _browser_work braucht nur den Speicher
        with mock.patch.object(bridge.browser, "login_via_browser", return_value="c") as login, \
                mock.patch.object(bridge.roblox, "get_user", return_value=info) as get_user, \
                mock.patch.object(bridge.api, "refresh_account"):
            bridge.Bridge._browser_work(fake, mock.Mock())
            self.assertIs(login.call_args.kwargs["accept"], get_user)


_LOGIN = "https://www.roblox.com/login"
_SIGNUP = "https://www.roblox.com/de/CreateAccount"


class _Tab:
    """Der Tab, den der Login beobachtet. bounces: so oft landet eine Anmeldung auf der Registrierung."""

    def __init__(self, bounces=0):
        self.url = "about:blank"
        self.bounces = bounces
        self.navigations = []

    def tabs(self, port):
        return [{"type": "page", "url": self.url, "title": "Roblox"}]

    def navigate(self, port, url):
        self.navigations.append(url)
        if url == _LOGIN and self.bounces > 0:
            self.bounces -= 1
            self.url = _SIGNUP
        else:
            self.url = url


class SignupPageTest(unittest.TestCase):
    def test_roblox_registration_pages_are_recognised(self):
        for url in ("https://www.roblox.com/de/CreateAccount", "https://www.roblox.com/CreateAccount?x=1",
                    "https://www.roblox.com/signup"):
            self.assertTrue(browser._is_signup_page(url), url)

    def test_login_and_other_sites_are_not_registration_pages(self):
        for url in ("https://www.roblox.com/login", "https://www.roblox.com/login?returnUrl=/CreateAccount",
                    "https://example.com/CreateAccount", "", "unbekannt"):
            self.assertFalse(browser._is_signup_page(url), url)


class SignupRedirectTest(unittest.TestCase):
    """Landet der Browser auf der Roblox-Registrierung, schickt der Login ihn zur Anmeldung zurueck."""

    def _run(self, tab, cookies, stop_at_hint=False):
        proc = mock.Mock()
        proc.poll.return_value = None
        seq = iter(cookies)
        texts, calls = [], {"n": 0}

        def progress(text, pct=None):
            texts.append(text)

        def cancel():  # Sicherheitsnetz, damit der Test nie endlos laeuft
            calls["n"] += 1
            return calls["n"] > 60 or (stop_at_hint and browser.SIGNUP_HINT in texts)

        with mock.patch.object(browser.subprocess, "Popen", return_value=proc), \
                mock.patch.object(browser, "_free_port", return_value=9222), \
                mock.patch.object(browser, "_cdp_tabs", side_effect=tab.tabs), \
                mock.patch.object(browser, "_navigate", side_effect=tab.navigate), \
                mock.patch.object(browser, "_get_cookie", side_effect=lambda port: next(seq, None)), \
                mock.patch.object(browser, "log") as log, \
                mock.patch.object(browser.time, "sleep"):
            try:
                outcome = browser._try_login("chrome.exe", 300, cancel, progress)
            except browser.BrowserError as e:
                outcome = e
        return outcome, texts, [str(c.args[0]) for c in log.call_args_list]

    def test_registration_page_is_sent_back_to_login_once_and_login_continues(self):
        tab = _Tab(bounces=1)  # Roblox landet einmal auf der Registrierung
        outcome, texts, logged = self._run(tab, [None, None, "c"])
        self.assertEqual(outcome, "c")
        self.assertEqual(tab.navigations, [browser.LOGIN_URL, browser.LOGIN_URL])
        self.assertTrue(any("Registrierungsseite erkannt, zurueck zur Anmeldung (1/3)" in m for m in logged))
        self.assertNotIn(browser.SIGNUP_HINT, texts)

    def test_registration_that_keeps_coming_back_gets_a_hint_after_three_tries(self):
        tab = _Tab(bounces=99)  # Roblox schickt die Anmeldung immer wieder zur Registrierung
        outcome, texts, logged = self._run(tab, [], stop_at_hint=True)
        self.assertIsInstance(outcome, browser.BrowserError)
        self.assertEqual(str(outcome), "Abgebrochen")
        self.assertEqual(tab.navigations, [browser.LOGIN_URL] * (1 + browser.SIGNUP_BACKS))
        self.assertIn(browser.SIGNUP_HINT, texts)
        self.assertEqual(sum("Registrierungsseite erkannt" in m for m in logged), browser.SIGNUP_BACKS)

    def test_login_page_is_left_alone(self):
        tab = _Tab(bounces=0)
        outcome, _texts, logged = self._run(tab, ["c"])
        self.assertEqual(outcome, "c")
        self.assertEqual(tab.navigations, [browser.LOGIN_URL])
        self.assertFalse(any("Registrierung" in m for m in logged))


if __name__ == "__main__":
    unittest.main()
