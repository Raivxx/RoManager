"""Import per Benutzer:Passwort und mehrere Cookies auf einmal - ohne Netzwerk und ohne Browser."""
import os, tempfile, unittest
from unittest import mock

from ram import browser, roblox
from ram.bridge import Bridge
from tests.test_bridge import FakeJob, make_store

COOKIE = "_|WARNING:-DO-NOT-SHARE-THIS.--Sharing-this-will-allow-someone-to-log-in-as-you-and-to-steal-your-ROBUX-and-items.|_ABC123"


class UserPassTest(unittest.TestCase):
    def setUp(self):
        self.b = Bridge(make_store([]))
        self.started = []
        self.b.jobs.start = lambda kind, fn: (self.started.append(fn), 1)[1]

    def test_empty_or_garbage_is_rejected(self):
        self.assertFalse(self.b.add_via_userpass("").get("ok"))
        self.assertFalse(self.b.add_via_userpass("nur-ein-name\n\n").get("ok"))
        self.assertEqual(self.started, [])

    def test_each_login_opens_the_browser_with_filled_form(self):
        res = self.b.add_via_userpass("alpha:geheim1\nbeta:pass:mit:doppelpunkt\n")
        self.assertTrue(res["ok"])
        calls = []

        def fake_login(**kw):
            calls.append(kw["fill"])
            return f"cookie-{len(calls)}"

        users = {"cookie-1": {"user_id": 1, "username": "alpha"}, "cookie-2": {"user_id": 2, "username": "beta"}}
        with mock.patch.object(browser, "login_via_browser", side_effect=fake_login), \
                mock.patch.object(roblox, "get_user", side_effect=lambda c: dict(users[c])), \
                mock.patch("ram.bridge.api.refresh_account"), mock.patch.object(self.b.store, "save"):
            out = self.started[0](FakeJob())
        self.assertEqual(calls, [("alpha", "geheim1"), ("beta", "pass:mit:doppelpunkt")])
        self.assertEqual(out["added"], ["alpha", "beta"])
        self.assertNotIn("password", self.b.store.find(1))  # Passwörter werden nie gespeichert
        self.assertNotIn("geheim1", repr(self.b.store.accounts))

    def test_lines_with_cookie_skip_the_browser(self):
        self.b.add_via_userpass(f"alpha:geheim:{COOKIE}")
        with mock.patch.object(browser, "login_via_browser") as login, \
                mock.patch.object(self.b, "add_cookie", return_value={"ok": True, "username": "alpha"}) as add:
            out = self.started[0](FakeJob())
        login.assert_not_called()
        add.assert_called_once()
        self.assertEqual(out["added"], ["alpha"])

    def test_one_failed_login_does_not_stop_the_rest(self):
        self.b.add_via_userpass("a:1\nb:2")
        with mock.patch.object(browser, "login_via_browser", side_effect=[browser.BrowserError("Zeitüberschreitung"), "c2"]), \
                mock.patch.object(roblox, "get_user", return_value={"user_id": 5, "username": "b"}), \
                mock.patch("ram.bridge.api.refresh_account"), mock.patch.object(self.b.store, "save"):
            out = self.started[0](FakeJob())
        self.assertEqual(out["added"], ["b"])
        self.assertEqual(len(out["failed"]), 1)

    def test_many_cookies_at_once(self):
        res = self.b.add_cookies(f"{COOKIE}\nmüll\n{COOKIE}2")
        self.assertTrue(res["ok"])
        with mock.patch.object(self.b, "add_cookie", side_effect=[{"ok": True, "username": "x"},
                                                                  {"ok": False, "error": "abgelaufen"}]):
            out = self.started[0](FakeJob())
        self.assertEqual(out["added"], ["x"])
        self.assertEqual(len(out["failed"]), 1)

    def test_fill_script_never_reaches_the_log(self):
        logged = []
        with mock.patch.object(browser, "log", side_effect=logged.append), \
                mock.patch.object(browser, "_cdp_tabs", return_value=[{"type": "page", "url": "https://www.roblox.com/login",
                                                                     "webSocketDebuggerUrl": "ws://x"}]), \
                mock.patch("websocket.create_connection", side_effect=OSError("geheim-passwort")):
            self.assertFalse(browser._fill_login(1, "alpha", "geheim-passwort"))
        self.assertFalse(any("geheim" in m for m in logged))



class SignupTest(unittest.TestCase):
    def setUp(self):
        self.b = Bridge(make_store([]))
        self.started = []
        self.b.jobs.start = lambda kind, fn: (self.started.append(fn), 1)[1]

    def test_invalid_names_and_passwords_never_open_the_browser(self):
        for user, pw in (("ab", "langesPasswort1"), ("_neu", "langesPasswort1"), ("a_b_c", "langesPasswort1"),
                         ("name mit leer", "langesPasswort1"), ("gutername", "kurz"), ("gutername", "xxGuterNamexx")):
            res = self.b.create_via_browser(f"{user}:{pw}")
            self.assertFalse(res.get("ok"), (user, pw))
            self.assertTrue(res.get("error"))
        self.assertEqual(self.started, [])

    def test_each_line_opens_registration_with_filled_form(self):
        res = self.b.create_via_browser("  Neues_Konto7:SicheresPw123\n\nZweites:pw:mit:doppel\n")
        self.assertTrue(res["ok"])
        calls = []

        def fake_login(**kw):
            calls.append((kw["fill"], kw["signup"]))
            return f"c{len(calls)}"

        users = {"c1": {"user_id": 9, "username": "Neues_Konto7"}, "c2": {"user_id": 10, "username": "Zweites"}}
        with mock.patch.object(browser, "login_via_browser", side_effect=fake_login), \
                mock.patch.object(roblox, "get_user", side_effect=lambda c: dict(users[c])), \
                mock.patch("ram.bridge.api.refresh_account"), mock.patch.object(self.b.store, "save"):
            out = self.started[0](FakeJob())
        self.assertEqual(calls, [(("Neues_Konto7", "SicheresPw123"), True), (("Zweites", "pw:mit:doppel"), True)])
        self.assertEqual(out["added"], ["Neues_Konto7", "Zweites"])
        self.assertNotIn("SicheresPw123", repr(self.b.store.accounts))

    def test_list_limits(self):
        many = "\n".join(f"konto{i}:langesPasswort" for i in range(Bridge.SIGNUP_MAX + 1))
        self.assertFalse(self.b.create_via_browser(many).get("ok"))
        self.assertFalse(self.b.create_via_browser("doppelt:langesPw1\nDOPPELT:langesPw2").get("ok"))
        self.assertIn("Zeile 2", self.b.create_via_browser("gut:langesPasswort\nkaputt").get("error", ""))
        self.assertEqual(self.started, [])

    def test_signup_script_fills_but_never_submits(self):
        self.assertIn("#signup-username", browser._SIGNUP_JS)
        self.assertNotIn("click", browser._SIGNUP_JS)


if __name__ == "__main__":
    unittest.main()
