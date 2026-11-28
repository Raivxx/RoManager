"""Offline-Tests fuer den Private-Server-Beitritt (Netzwerk wird gemockt)."""
import io, json, os, sys, unittest, urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ram import roblox  # noqa: E402

GUID = "11111111-2222-3333-4444-555555555555"
LINK = "41234567890123456789012345678901"
SHARE = "0a1b2c3d4e5f60718293a4b5c6d7e8f9"


class Resp:
    def __init__(self, status=200, body="", headers=None, url=""):
        self.status, self._body, self.headers, self._url = status, body, headers or {}, url

    def read(self):
        return self._body.encode() if isinstance(self._body, str) else self._body

    def geturl(self):
        return self._url


class Classify(unittest.TestCase):
    def test_inputs(self):
        for t in (f"https://www.roblox.com/games/123/Foo?privateServerLinkCode={LINK}",
                  f"https://www.roblox.com/share?code={SHARE}&type=Server", LINK, SHARE):
            self.assertTrue(roblox._is_private_input(t), t)
        for t in ("ww4hz4pp", "ServerCode=ww4hz4pp", "123456789", "", "https://www.roblox.com/games/123"):
            self.assertFalse(roblox._is_private_input(t), t)

    def test_vip_prefix(self):
        self.assertTrue(roblox._is_private_input(f"vip:{LINK}"))
        self.assertEqual(roblox.resolve_private_input("c", "999", f"vip:{LINK}"), ("999", LINK))
        self.assertEqual(roblox.resolve_private_input("c", "999", f"VIP: {LINK}"), ("999", LINK))

    def test_normalize_launch_data(self):
        self.assertEqual(roblox.normalize_launch_data("nn1huu3u"), "joinCode=nn1huu3u")
        self.assertEqual(roblox.normalize_launch_data(" joinCode=nn1huu3u "), "joinCode=nn1huu3u")
        self.assertEqual(roblox.normalize_launch_data("ServerCode=ww4hz4pp"), "ServerCode=ww4hz4pp")
        self.assertEqual(roblox.normalize_launch_data(""), "")


class Resolve(unittest.TestCase):
    def test_bare_link_code_needs_place(self):
        self.assertEqual(roblox.resolve_private_input("c", "999", LINK), ("999", LINK))
        with self.assertRaises(roblox.RobloxError):
            roblox.resolve_private_input("c", "", LINK)

    def test_old_link(self):
        u = f"https://www.roblox.com/games/555/Name?privateServerLinkCode={LINK}"
        self.assertEqual(roblox.resolve_private_input("c", "", u), ("555", LINK))

    def test_share_link_via_api(self):
        body = json.dumps({"privateServerInviteData": {"status": "Valid", "placeId": 777, "linkCode": LINK}})
        with mock.patch.object(roblox, "_post_json", return_value=(200, body)):
            self.assertEqual(roblox.resolve_private_input("c", "", f"https://www.roblox.com/share?code={SHARE}&type=Server"),
                             ("777", LINK))
            self.assertEqual(roblox.resolve_private_input("c", "", SHARE), ("777", LINK))

    def test_share_link_invalid_status(self):
        body = json.dumps({"privateServerInviteData": {"status": "Expired", "placeId": 1, "linkCode": LINK}})
        with mock.patch.object(roblox, "_post_json", return_value=(200, body)):
            with self.assertRaises(roblox.RobloxError):
                roblox.resolve_private_input("c", "", SHARE)

    def test_share_link_universe_fallback(self):
        body = json.dumps({"privateServerInviteData": {"status": "Valid", "universeId": 42, "linkCode": LINK}})
        with mock.patch.object(roblox, "_post_json", return_value=(200, body)), \
                mock.patch.object(roblox, "_request", return_value=Resp(200, json.dumps({"data": [{"rootPlaceId": 888}]}))):
            self.assertEqual(roblox.resolve_private_input("c", "", SHARE), ("888", LINK))

    def test_share_redirect_fallback(self):
        final = f"https://www.roblox.com/games/321/X?privateServerLinkCode={LINK}"
        with mock.patch.object(roblox, "_post_json", return_value=(400, "{}")), \
                mock.patch.object(roblox, "_request", return_value=Resp(200, "", url=final)):
            self.assertEqual(roblox.resolve_private_input("c", "", SHARE), ("321", LINK))


class AccessCode(unittest.TestCase):
    def test_patterns(self):
        for page in (f"x Roblox.GameLauncher.joinPrivateGame(123, '{GUID}', '{LINK}') y",
                     f'{{"accessCode":"{GUID}"}}', f"foo?accessCode={GUID}&x", f"accessCode = '{GUID}'",
                     f"&quot;accessCode&quot;:&quot;{GUID}&quot;"):
            self.assertEqual(roblox.parse_access_code(page), GUID, page)
        self.assertIsNone(roblox.parse_access_code("nichts"))

    def test_host_fallback(self):
        seq = [Resp(200, "leer"), Resp(200, f"Roblox.GameLauncher.joinPrivateGame(1, '{GUID}', 'x')")]
        with mock.patch.object(roblox, "get_csrf", return_value="t"), mock.patch.object(roblox, "_request", side_effect=seq):
            self.assertEqual(roblox.get_access_code("c", "1", LINK), GUID)

    def test_no_access(self):
        with mock.patch.object(roblox, "get_csrf", return_value="t"), \
                mock.patch.object(roblox, "_request", return_value=Resp(200, "leer")):
            with self.assertRaises(roblox.RobloxError):
                roblox.get_access_code("c", "1", LINK)


class Ticket(unittest.TestCase):
    def test_retry_on_429(self):
        seq = [Resp(429), Resp(200, headers={"rbx-authentication-ticket": "TICKET"})]
        with mock.patch.object(roblox, "get_csrf", return_value="t"), mock.patch.object(roblox, "_request", side_effect=seq), \
                mock.patch.object(roblox.time, "sleep"):
            self.assertEqual(roblox.get_auth_ticket("c"), "TICKET")


def _launch_capture(place, job="", data=""):
    started = []
    with mock.patch.object(roblox, "get_auth_ticket", return_value="T"), mock.patch.object(sys, "platform", "win32"), \
            mock.patch.object(os, "startfile", started.append, create=True):
        roblox.launch("c", place, job, None, data)
    uri = started[0]
    return urllib.parse.unquote(uri.split("placelauncherurl:")[1].split("+browsertrackerid")[0])


class DataJoin(unittest.TestCase):
    """Wie im Original-Manager: Feld 'Data' = launchData (z.B. joinCode=nn1huu3u), kein F8/Klicken."""

    def test_data_field_full(self):
        inner = _launch_capture("7711635737", data="joinCode=nn1huu3u")
        self.assertIn("request=RequestGame&", inner)
        self.assertIn("placeId=7711635737", inner)
        self.assertTrue(inner.endswith("&launchData=joinCode=nn1huu3u") or "launchData=joinCode%3Dnn1huu3u" in inner
                        or "launchData=joinCode=nn1huu3u" in inner)

    def test_data_field_bare_code(self):
        self.assertIn("joinCode", _launch_capture("7711635737", data="nn1huu3u"))
        self.assertIn("nn1huu3u", _launch_capture("7711635737", data="nn1huu3u"))

    def test_bare_code_in_job_field(self):
        inner = _launch_capture("7711635737", job="nn1huu3u")
        self.assertIn("RequestGame&", inner)
        self.assertIn("nn1huu3u", inner)

    def test_real_job_id_untouched(self):
        jid = "12345678-1234-1234-1234-123456789012"
        inner = _launch_capture("1", job=jid)
        self.assertIn("RequestGameJob", inner)
        self.assertIn(f"gameId={jid}", inner)
        self.assertNotIn("launchData", inner)

    def test_data_with_private_server(self):
        with mock.patch.object(roblox, "resolve_private_input", return_value=("5", LINK)), \
                mock.patch.object(roblox, "invite_privacy_ok", return_value=True), \
                mock.patch.object(roblox, "get_access_code", return_value=GUID):
            inner = _launch_capture("5", job=f"vip:{LINK}", data="nn1huu3u")
        self.assertIn("RequestPrivateGame", inner)
        self.assertIn("nn1huu3u", inner)


class FullLaunch(unittest.TestCase):
    def test_launch_private_uri(self):
        started = []
        with mock.patch.object(roblox, "resolve_private_input", return_value=("555", LINK)), \
                mock.patch.object(roblox, "invite_privacy_ok", return_value=True), \
                mock.patch.object(roblox, "get_access_code", return_value=GUID), \
                mock.patch.object(roblox, "get_auth_ticket", return_value="TICKET"), \
                mock.patch.object(sys, "platform", "win32"), \
                mock.patch.object(os, "startfile", started.append, create=True):
            roblox.launch("c", "", LINK)
        self.assertEqual(len(started), 1)
        uri = started[0]
        self.assertTrue(uri.startswith("roblox-player:1+launchmode:play+gameinfo:TICKET"))
        inner = urllib.parse.unquote(uri.split("placelauncherurl:")[1].split("+browsertrackerid")[0])
        self.assertIn("request=RequestPrivateGame&placeId=555", inner)
        self.assertIn(f"accessCode={GUID}", inner)
        self.assertIn(f"linkCode={LINK}", inner)

    def test_privacy_prompt(self):
        asked = []
        with mock.patch.object(roblox, "resolve_private_input", return_value=("5", LINK)), \
                mock.patch.object(roblox, "invite_privacy_ok", return_value=False), \
                mock.patch.object(roblox, "set_invite_privacy_all") as setp, \
                mock.patch.object(roblox, "get_access_code", return_value=GUID), \
                mock.patch.object(roblox, "get_auth_ticket", return_value="T"), \
                mock.patch.object(sys, "platform", "win32"), mock.patch.object(os, "startfile", lambda u: None, create=True):
            roblox.launch("c", "", LINK, confirm=lambda m: asked.append(m) or True)
        self.assertTrue(asked)
        setp.assert_called_once()


class FakeK32:
    """Simuliert kernel32 fuer den Mutex-Test (Roblox 'besitzt' den Mutex, wenn roblox_owns=True)."""
    def __init__(self, roblox_owns):
        self.roblox_owns, self.created, self.closed = roblox_owns, 0, []
        self.last_err = 0

    def CreateMutexW(self, a, owner, name):
        self.created += 1
        self.last_err = roblox.ERROR_ALREADY_EXISTS if self.roblox_owns else 0
        return 1234

    def CreateFileW(self, *a):
        return 77

    def CloseHandle(self, h):
        self.closed.append(h)

    def ReleaseMutex(self, h):
        pass


class MultiRoblox(unittest.TestCase):
    def setUp(self):
        roblox._mutex = roblox._cookie_lock = None
        self.p = mock.patch.object(sys, "platform", "win32")
        self.p.start()

    def tearDown(self):
        self.p.stop()
        roblox._mutex = roblox._cookie_lock = None

    def _enable(self, k, **kw):
        with mock.patch.object(roblox, "_k32", return_value=k), \
                mock.patch.object(roblox, "_last_error", side_effect=lambda: k.last_err), \
                mock.patch.object(roblox.os.path, "exists", return_value=True):
            return roblox.enable_multi_roblox(**kw)

    def test_free_mutex_is_owned(self):
        r = self._enable(FakeK32(False))
        self.assertTrue(r["ok"] and r["mutex"] and r["cookies"])
        self.assertTrue(roblox.multi_status()["mutex"])

    def test_roblox_already_running_is_reported(self):
        k = FakeK32(True)
        with mock.patch.object(roblox, "roblox_process_count", return_value=1):
            r = self._enable(k)
        self.assertFalse(r["ok"])                      # frueher: faelschlich 'Erfolg'
        self.assertFalse(roblox.multi_status()["mutex"])
        self.assertIn(1234, k.closed)                  # fremdes Handle wird wieder freigegeben

    def test_kill_existing_then_own(self):
        k = FakeK32(True)

        def kill():
            k.roblox_owns = False
        with mock.patch.object(roblox, "roblox_process_count", return_value=1), \
                mock.patch.object(roblox, "kill_roblox", side_effect=kill) as kr, mock.patch.object(roblox.time, "sleep"):
            r = self._enable(k, kill_existing=True)
        kr.assert_called_once()
        self.assertTrue(r["ok"])
        self.assertEqual(k.created, 2)


if __name__ == "__main__":
    unittest.main()
