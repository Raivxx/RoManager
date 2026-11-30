"""Tests der Seiten-Brücke: Aufgaben, Start, Einrichtung, Spiele, Server, Grafik, Import und Export.
Netzwerk und Roblox werden durch Attrappen ersetzt - nichts wird gestartet oder geladen."""
import csv, json, os, tempfile, time, unittest, zipfile
from unittest import mock

from ram import api, bridge, bridge_tools, browser, flags, gfxjournal, rbxsettings, roblox, schema
from ram.bridge import Bridge
from ram.jobs import Jobs
from ram.storage import Store

COOKIE = "_|WARNING:-DO-NOT-SHARE-THIS|_ABCDEF0123456789ABCDEF0123456789"


def make_store(accs=None, settings=None):
    d = tempfile.mkdtemp()
    st = Store(data_file=os.path.join(d, "a.dat"), settings_file=os.path.join(d, "s.json"),
               library_file=os.path.join(d, "l.json"))
    st.accounts = accs if accs is not None else []
    st.settings.update(settings or {})
    st.settings["launch_delay"] = 0
    st.settings["launch_jitter"] = 0
    return st


def accs_sample():
    return [
        {"user_id": 1, "username": "Alpha", "cookie": "C1", "status": "ok", "robux": 10, "group": "Main"},
        {"user_id": 2, "username": "Beta", "cookie": "C2", "status": "ok", "robux": 5, "group": "Alt"},
        {"user_id": 3, "username": "Gone", "cookie": "C3", "status": "expired", "robux": 0, "group": "Alt"},
    ]


def wait(bridge, jid, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        st = bridge.jobs.status(jid)
        if st["status"] != "running" and not st.get("question"):
            return st
        if st.get("question"):
            return st
        time.sleep(0.02)
    raise AssertionError("Aufgabe läuft zu lange")


def wait_done(bridge, jid, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        st = bridge.jobs.status(jid)
        if st["status"] != "running":
            return st
        if st.get("question"):
            bridge.jobs.answer(jid, True)
        time.sleep(0.02)
    raise AssertionError("Aufgabe läuft zu lange")


class JobsTest(unittest.TestCase):
    def test_result_and_progress(self):
        jobs = Jobs()

        def work(job):
            job.progress("halb", 50)
            return {"n": 2}
        jid = jobs.start("demo", work)
        for _ in range(100):
            st = jobs.status(jid)
            if st["status"] != "running":
                break
            time.sleep(0.01)
        self.assertEqual(st["status"], "done")
        self.assertEqual(st["result"], {"n": 2})

    def test_error_becomes_message(self):
        jobs = Jobs()
        jid = jobs.start("demo", lambda job: 1 / 0)
        for _ in range(100):
            st = jobs.status(jid)
            if st["status"] != "running":
                break
            time.sleep(0.01)
        self.assertEqual(st["status"], "error")
        self.assertIn("division", st["error"])

    def test_question_and_answer(self):
        jobs = Jobs()
        answers = []
        jid = jobs.start("demo", lambda job: answers.append(job.ask("Weiter?")) or "fertig")
        for _ in range(200):
            if jobs.status(jid).get("question"):
                break
            time.sleep(0.01)
        self.assertEqual(jobs.status(jid)["question"], "Weiter?")
        jobs.answer(jid, False)
        for _ in range(200):
            if jobs.status(jid)["status"] != "running":
                break
            time.sleep(0.01)
        self.assertEqual(answers, [False])
        self.assertEqual(jobs.status(jid)["result"], "fertig")

    def test_cancel_stops_a_question(self):
        jobs = Jobs()
        jid = jobs.start("demo", lambda job: job.ask("Frage"))
        time.sleep(0.05)
        jobs.cancel(jid)
        for _ in range(200):
            if jobs.status(jid)["status"] != "running":
                break
            time.sleep(0.01)
        self.assertEqual(jobs.status(jid)["status"], "cancelled")

    def test_unknown_job(self):
        self.assertFalse(Jobs().status(999)["ok"])
        self.assertFalse(Jobs().answer("x", True)["ok"])


class SchemaTest(unittest.TestCase):
    def test_validate_keeps_only_known_keys(self):
        clean = schema.validate({"multi_roblox": 1, "evil": "x", "launch_delay": "12"})
        self.assertEqual(clean, {"multi_roblox": True, "launch_delay": 12})

    def test_int_range_and_choice(self):
        with self.assertRaises(ValueError):
            schema.validate({"launch_delay": 999})
        with self.assertRaises(ValueError):
            schema.validate({"start_page": "nirgendwo"})
        self.assertEqual(schema.validate({"start_page": "games"}), {"start_page": "games"})

    def test_afk_order(self):
        with self.assertRaises(ValueError):
            schema.validate({"afk_min": 10, "afk_max": 5})

    def test_update_switches_only_with_updates(self):
        keys_on = schema.keys(True)
        keys_off = schema.keys(False)
        self.assertIn("auto_update", keys_on)
        self.assertNotIn("auto_update", keys_off)


def isolate_journal(test):
    """Das echte Journal im AppData-Ordner nie anfassen."""
    patch = mock.patch.object(gfxjournal, "JOURNAL", os.path.join(tempfile.mkdtemp(), "gfx_journal.json"))
    patch.start()
    test.addCleanup(patch.stop)


class LaunchTest(unittest.TestCase):
    def setUp(self):
        isolate_journal(self)
        self.b = Bridge(make_store(accs_sample(), {"multi_roblox": True, "launch_delay": 0}))
        self.patch_apply = mock.patch.object(rbxsettings, "apply_for", return_value=[])
        self.patch_apply.start()
        self.patch_multi = mock.patch.object(roblox, "multi_status", return_value={"mutex": True, "cookies": True})
        self.patch_multi.start()
        # Erste Abfrage (Vorprüfung): niemand im Spiel. Danach sind alle gefragten Accounts beigetreten.
        n = {"calls": 0}

        def presence(cookie, ids):
            n["calls"] += 1
            return {} if n["calls"] == 1 else {uid: {"type": 2} for uid in ids}
        self.patch_presence = mock.patch.object(api, "presence", side_effect=presence)
        self.patch_presence.start()
        self.patch_poll = mock.patch.object(bridge, "JOIN_POLL_S", 0.01)
        self.patch_poll.start()

    def tearDown(self):
        self.patch_apply.stop()
        self.patch_multi.stop()
        self.patch_presence.stop()
        self.patch_poll.stop()

    def test_validation_messages(self):
        self.assertFalse(self.b.launch([])["ok"])
        self.assertFalse(self.b.launch([1], "")["ok"])
        self.b.store.settings["multi_roblox"] = False
        self.assertIn("Multi Roblox", self.b.launch([1, 2], "123")["error"])

    def test_expired_accounts_are_skipped(self):
        self.assertFalse(self.b.launch([3], "123")["ok"])

    def test_launch_runs_and_records_history(self):
        calls = []
        with mock.patch.object(roblox, "launch", side_effect=lambda c, p, j, ask, d, exe=None: calls.append((c, p))):
            jid = self.b.launch([1, 2], "555", name="Spiel")["job"]
            st = wait_done(self.b, jid)
        self.assertEqual(st["status"], "done")
        self.assertEqual(st["result"]["started"], ["Alpha", "Beta"])
        self.assertEqual(calls, [("C1", "555"), ("C2", "555")])
        self.assertEqual(self.b.store.lib["history"][0]["name"], "Spiel")

    def test_private_server_question_is_answered_in_job(self):
        def fake_launch(cookie, place, job, ask, data, exe=None):
            if not ask("Einladungen eingeschränkt – umstellen?"):
                raise roblox.RobloxError("abgebrochen")
        with mock.patch.object(roblox, "launch", side_effect=fake_launch):
            jid = self.b.launch([1], "555")["job"]
            st = wait(self.b, jid)
            self.assertEqual(st["question"], "Einladungen eingeschränkt – umstellen?")
            self.b.jobs.answer(jid, True)
            st = wait_done(self.b, jid)
        self.assertEqual(st["result"]["started"], ["Alpha"])

    def test_needs_kill_when_multi_blocked(self):
        self.patch_multi.stop()
        with mock.patch.object(roblox, "multi_status", return_value={"mutex": False, "cookies": False}), \
             mock.patch.object(roblox, "enable_multi_roblox", return_value={"ok": False, "mutex": False, "cookies": False,
                                                                            "message": "Roblox läuft"}), \
             mock.patch.object(roblox, "roblox_process_count", return_value=2):
            res = self.b.launch([1], "555")
        self.patch_multi.start()
        self.assertFalse(res["ok"])
        self.assertTrue(res["needs_kill"])


class SetupAndSecurityTest(unittest.TestCase):
    def test_first_run_password_rules(self):
        b = Bridge(make_store(), first_run=True)
        self.assertFalse(b.setup("password", "kurz")["ok"])
        self.assertTrue(b.first_run)
        self.assertTrue(b.setup("password", "geheim-lang")["ok"])
        self.assertFalse(b.first_run)
        self.assertEqual(b.store.password, "geheim-lang")
        self.assertTrue(b.store.settings["use_password"])

    def test_first_run_standard_protection(self):
        b = Bridge(make_store(), first_run=True)
        self.assertTrue(b.setup("dpapi")["ok"])
        self.assertFalse(b.store.settings["use_password"])

    def test_save_password_mode_needs_password(self):
        b = Bridge(make_store())
        res = b.settings_save({"use_password": True})
        self.assertFalse(res["ok"])
        self.assertTrue(res["need_password"])
        self.assertFalse(b.set_password("kurz")["ok"])
        self.assertTrue(b.set_password("lang-genug")["ok"])
        self.assertTrue(b.settings_save({"use_password": True})["ok"])

    def test_lock_needs_password_mode(self):
        b = Bridge(make_store())
        self.assertFalse(b.lock()["ok"])
        b.store.settings["use_password"] = True
        self.assertTrue(b.lock()["ok"])
        self.assertTrue(b.locked)


class GamesTest(unittest.TestCase):
    def setUp(self):
        self.b = Bridge(make_store(accs_sample()))

    def test_add_checks_input_and_duplicates(self):
        self.assertFalse(self.b.games_add("kein link")["ok"])
        info = {"place": "100", "name": "Obby", "playing": 3, "visits": 9, "max": 20, "favorites": 1}
        with mock.patch.object(api, "game_info", return_value=info):
            self.assertTrue(self.b.games_add("https://www.roblox.com/games/100/x")["ok"])
            self.assertFalse(self.b.games_add("100")["ok"])
        self.assertEqual(self.b.games_list()["games"][0]["name"], "Obby")

    def test_add_reports_network_error(self):
        with mock.patch.object(api, "game_info", side_effect=roblox.RobloxError("offline")):
            res = self.b.games_add("200")
        self.assertFalse(res["ok"])
        self.assertIn("offline", res["error"])

    def test_default_and_remove(self):
        self.b.store.lib["games"].append({"place": "100", "name": "Obby"})
        self.assertTrue(self.b.games_default("100")["ok"])
        self.assertEqual(self.b.store.settings["default_place_id"], "100")
        self.b.games_remove("100")
        self.assertEqual(self.b.store.lib["games"], [])

    def test_history_resolve_and_clear(self):
        self.b.store.lib["history"].append({"t": 1, "users": ["Alpha", "Gone-nicht-da"], "place": "9", "job": "", "name": "X"})
        res = self.b.history_resolve(0)
        self.assertTrue(res["ok"])
        self.assertEqual(res["uids"], [1])
        self.assertFalse(self.b.history_resolve(5)["ok"])
        self.b.history_clear()
        self.assertEqual(self.b.history_list()["items"], [])

    def test_profiles(self):
        self.assertFalse(self.b.profiles_save("  ", "1", "", "")["ok"])
        self.b.profiles_save("Main", "1", "", "")
        self.b.profiles_save("Main", "2", "", "")
        self.assertEqual([(p["name"], p["place"]) for p in self.b.state()["profiles"]], [("Main", "2")])
        self.b.profiles_delete("Main")
        self.assertEqual(self.b.state()["profiles"], [])


class ServersTest(unittest.TestCase):
    def test_load_more_and_smallest(self):
        b = Bridge(make_store(accs_sample()))
        pages = [([{"id": "aaaaaaaa-1", "playing": 10, "max": 10, "ping": 40, "fps": 60}], "next"),
                 ([{"id": "bbbbbbbb-2", "playing": 2, "max": 10, "ping": 30, "fps": 60}], None)]
        with mock.patch.object(api, "public_servers", side_effect=lambda *a, **k: pages.pop(0)):
            first = b.servers_load("123", "Meiste Spieler")
            self.assertTrue(first["more"])
            second = b.servers_load("123", more=True)
        self.assertFalse(second["more"])
        self.assertEqual(len(second["servers"]), 2)
        self.assertEqual(b.servers_pick_smallest()["id"], "bbbbbbbb-2")
        full = [s for s in second["servers"] if s["id"].startswith("aaaa")][0]
        self.assertTrue(full["full"])


class GraphicsTest(unittest.TestCase):
    def setUp(self):
        isolate_journal(self)
        self.b = Bridge(make_store())

    def test_state_is_json(self):
        json.dumps(self.b.gfx_state())

    def test_save_validates_catalog(self):
        ok = self.b.gfx_save({"enabled": True, "active": {"fps": 5000, "shadows": True},
                              "custom": "{}", "options": {"quality": 3, "volume": 250, "mouse": "2.5", "fps_cap": 0}})
        self.assertTrue(ok["ok"])
        self.assertEqual(self.b._gfx()["active"], {"fps": 1000, "shadows": True})
        self.assertEqual(self.b.store.settings["volume"], 100)
        bad = self.b.gfx_save({"active": {"msaa": 3}})
        self.assertFalse(bad["ok"])

    def test_custom_json_and_presets(self):
        self.assertFalse(self.b.gfx_check("{kaputt")["ok"])
        self.assertEqual(self.b.gfx_check('{"A": 1}')["count"], 1)
        self.assertTrue(self.b.gfx_preset_save("Mein", {"fps": 120})["ok"])
        self.assertEqual(self.b.gfx_preset_values("Mein")["active"], {"fps": 120})
        self.assertEqual(self.b.gfx_preset_values(list(flags.PRESETS)[0])["ok"], True)
        self.b.gfx_preset_delete("Mein")
        self.assertFalse(self.b.gfx_preset_values("Mein")["ok"])

    def test_account_preset_and_fps(self):
        self.b.store.accounts = accs_sample()
        self.assertFalse(self.b.set_gfx_preset([1], "Unbekannt")["ok"])
        self.assertTrue(self.b.set_gfx_preset([1], list(flags.PRESETS)[0])["ok"])
        self.assertIn("gfx_preset", self.b.store.find(1))
        self.assertFalse(self.b.set_account_fps([1], "abc")["ok"])
        self.b.set_account_fps([1], "120")
        self.assertEqual(self.b.store.find(1)["fps"], 120)
        self.b.set_account_fps([1], "")
        self.assertNotIn("fps", self.b.store.find(1))

    def test_afk_state_is_json(self):
        json.dumps(self.b.afk_state())
        self.assertTrue(self.b.afk_set(False)["ok"])


class ImportAndExportTest(unittest.TestCase):
    def test_import_from_text_file(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "u1.cookie")
        with open(path, "w", encoding="utf-8") as f:
            f.write(COOKIE)
        b = Bridge(make_store())
        prev = b.import_preview([path])
        self.assertTrue(prev["ok"])
        self.assertEqual(prev["count"], 1)
        self.assertNotIn(COOKIE, json.dumps(prev))
        info = {"user_id": 7, "username": "Imp", "display_name": "Imp"}
        with mock.patch.object(roblox, "get_user", return_value=info), \
             mock.patch.object(api, "refresh_account", side_effect=lambda a: a):
            jid = b.import_run(True)["job"]
            st = wait_done(b, jid)
        self.assertEqual(st["result"]["new"], 1)
        self.assertEqual(b.store.find(7)["username"], "Imp")

    def test_csv_and_settings_roundtrip(self):
        d = tempfile.mkdtemp()
        b = Bridge(make_store(accs_sample()))
        csv_path = os.path.join(d, "a.csv")
        self.assertTrue(b.csv_export(csv_path)["ok"])
        with open(csv_path, encoding="utf-8-sig") as f:
            rows = list(csv.reader(f, delimiter=";"))
        self.assertEqual(rows[0][0], "Benutzername")
        self.assertEqual(len(rows), 4)
        with open(csv_path, encoding="utf-8-sig") as f:
            self.assertNotIn("C1", f.read())
        s_path = os.path.join(d, "s.json")
        b.store.settings["launch_delay"] = 33
        self.assertTrue(b.settings_export(s_path)["ok"])
        b.store.settings["launch_delay"] = 1
        self.assertTrue(b.settings_import(s_path)["ok"])
        self.assertEqual(b.store.settings["launch_delay"], 33)

    def test_unknown_tool_target(self):
        self.assertFalse(Bridge(make_store()).tools_open("nope")["ok"])

    def test_update_is_off_in_web_build(self):
        b = Bridge(make_store(), updates=False)
        self.assertFalse(b.update_check()["ok"])
        self.assertNotIn("auto_update", [r["key"] for c in b.settings_schema()["categories"] for r in c["items"]])


class ToolsReportTest(unittest.TestCase):
    """Werkzeuge: Auswertungen, Verlauf als Tabelle, Backup-Prüfung, Diagnosepaket und Roblox-Ordner."""

    def _bridge(self):
        accs = accs_sample()
        accs[0]["cookie"] = COOKIE  # echtes Cookie-Format, damit die Schwärzung im Protokoll geprüft wird
        b = Bridge(make_store(accs))
        b.store.lib["history"] = [{"t": int(time.time()), "users": [1, 2], "place": "99", "job": "", "name": "Spiel"}]
        return b

    def test_reports_read_only(self):
        b = self._bridge()
        before = json.dumps(b.store.accounts, sort_keys=True)
        self.assertIn("Gone", b.tools_health()["text"])
        groups = b.tools_groups()["text"]
        self.assertIn("**Alt**: 2 Konten, 1 gültig, 1 abgelaufen, 5 Robux", groups)
        self.assertIn("**Main**: 1 Konto, 1 gültig, 0 abgelaufen, 10 Robux", groups)
        self.assertIn("**Alpha**: 1 in 7 Tagen, 1 in 30 Tagen", b.tools_starts()["text"])
        self.assertIn("Ctrl+F", b.tools_shortcuts()["text"])
        self.assertIn("Gesamt", b.tools_storage()["text"])
        self.assertEqual(b.tools_names(), {"ok": True, "text": "Alpha\nBeta\nGone", "count": 3})
        self.assertEqual(json.dumps(b.store.accounts, sort_keys=True), before)

    def test_history_csv_without_cookies(self):
        b = self._bridge()
        path = os.path.join(tempfile.mkdtemp(), "verlauf.csv")
        self.assertEqual(b.history_csv(path), {"ok": True, "count": 1})
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
        self.assertIn("Alpha, Beta", text)
        self.assertNotIn("ABCDEF0123", text)

    def test_backup_check_good_and_wrong_password(self):
        b = self._bridge()
        path = os.path.join(tempfile.mkdtemp(), "b.ramb")
        self.assertTrue(b.backup_export(path, "geheim123")["ok"])
        before = len(b.store.accounts)
        res = b.backup_check(path, "geheim123")
        self.assertTrue(res["ok"])
        self.assertIn("Das Backup ist in Ordnung", res["text"])
        self.assertIn("(0 neu, 3 schon vorhanden)", res["text"])
        self.assertEqual(len(b.store.accounts), before)
        self.assertEqual(b.backup_check(path, "falsch-falsch"), {"ok": False, "error": "Falsches Passwort"})

    def test_diagnostic_zip_without_secrets(self):
        b = self._bridge()
        b.store.settings["proxy"] = "http://user:GEHEIM@10.0.0.1:8080"
        d = tempfile.mkdtemp()
        log = os.path.join(d, "log.txt")
        with open(log, "w", encoding="utf-8") as f:
            f.write(f"Start {COOKIE} Alpha\nProxy http://user:GEHEIM@10.0.0.1:8080\n")
        out = os.path.join(d, "diag.zip")
        with mock.patch.object(browser, "LOG_FILE", log):
            self.assertTrue(b.tools_diagnostic(out)["ok"])
        with zipfile.ZipFile(out) as z:
            blob = "".join(z.read(n).decode("utf-8") for n in z.namelist())
        for secret in ("ABCDEF0123", "GEHEIM", "10.0.0.1", "Alpha"):
            self.assertNotIn(secret, blob)
        self.assertIn("[entfernt]", blob)

    def test_open_roblox_folder(self):
        d = tempfile.mkdtemp()
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": d}):
            missing = Bridge(make_store()).tools_open("roblox")
            self.assertFalse(missing["ok"])
            self.assertIn("Roblox-Ordner", missing["error"])
            os.makedirs(os.path.join(d, "Roblox"))
            with mock.patch.object(bridge_tools, "_open_path") as opened:
                self.assertTrue(Bridge(make_store()).tools_open("roblox")["ok"])
        opened.assert_called_once_with(os.path.join(d, "Roblox"))


if __name__ == "__main__":
    unittest.main()
