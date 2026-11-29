"""Tests der Auswertungen (ram/reports.py) und der Backup-Prüfung (ram/storage.read_backup).
Alles mit Testdaten; nichts wird geändert. Cookies, Proxy-Adressen und Passwörter dürfen in keiner
Ausgabe vorkommen - das prüfen die Verlaufs- und Diagnosetests."""
import base64
import json
import os
import tempfile
import unittest
import zipfile
from unittest import mock

from ram import reports
from ram.storage import StorageError, Store, _kdf, read_backup

NOW = 1_800_000_000.0
DAY = 24 * 60 * 60
COOKIE = "_|WARNING:-DO-NOT-SHARE-THIS|_ABCDEF0123456789ABCDEF0123456789"


def acc(uid, name, **kw):
    base = {"user_id": uid, "username": name, "group": "Main", "status": "ok", "robux": 0,
            "last_used": NOW - DAY, "cookie": f"_|WARNING:-DO-NOT-SHARE-THIS|_{uid:032X}"}
    base.update(kw)
    return base


class HealthTest(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(reports.health_report([]), "Noch keine Konten vorhanden.")

    def test_all_fine(self):
        self.assertIn("Alles in Ordnung.", reports.health_report([acc(1, "Alpha")], now=NOW))

    def test_findings_are_listed(self):
        accs = [acc(1, "Alpha", status="expired"), acc(2, "Beta", status=None),
                acc(3, "Gamma", last_used=NOW - 40 * DAY)]
        text = reports.health_report(accs, now=NOW)
        self.assertIn("**Abgelaufen** (1): Alpha", text)
        self.assertIn("**Noch nicht geprüft** (1): Beta", text)
        self.assertIn("Gamma", text)
        self.assertIn("ändert nichts", text)

    def test_never_used_counts_as_stale(self):
        self.assertIn("Alpha", reports.health_report([acc(1, "Alpha", last_used=0)], now=NOW))

    def test_duplicate_cookie_shows_names_but_not_the_cookie(self):
        cookie = "_|WARNING:-DO-NOT-SHARE-THIS|_DEADBEEF00112233"
        accs = [acc(1, "Alpha", cookie=cookie), acc(2, "Beta", cookie=cookie), acc(3, "Gamma")]
        text = reports.health_report(accs, now=NOW)
        self.assertIn("**Gleiches Cookie** bei 2 Konten: Alpha, Beta", text)
        self.assertNotIn("DEADBEEF", text)
        self.assertNotIn("WARNING", text)

    def test_names_are_escaped_for_markdown(self):
        self.assertIn(r"some\_name", reports.health_report([acc(1, "some_name", status="expired")], now=NOW))


class GroupTest(unittest.TestCase):
    def test_sums_per_group(self):
        accs = [acc(1, "Alpha", group="Main", robux=1500), acc(2, "Beta", group="Main", status="expired", robux=20),
                acc(3, "Gamma", group="", robux=0)]
        text = reports.group_report(accs)
        self.assertIn("**Main**: 2 Konten, 1 gültig, 1 abgelaufen, 1.520 Robux", text)
        self.assertIn("**Default**: 1 Konto, 1 gültig, 0 abgelaufen, 0 Robux", text)

    def test_empty(self):
        self.assertEqual(reports.group_report([]), "Noch keine Konten vorhanden.")


class StartsTest(unittest.TestCase):
    def setUp(self):
        self.accs = [acc(1, "Alpha"), acc(2, "Beta")]

    def test_counts_per_window(self):
        history = [
            {"t": int(NOW - 1 * DAY), "users": [1, 2], "place": "1", "job": "", "name": "A"},
            {"t": int(NOW - 10 * DAY), "users": [1], "place": "1", "job": "", "name": "A"},
            {"t": int(NOW - 60 * DAY), "users": [2], "place": "1", "job": "", "name": "A"},
        ]
        text = reports.starts_report(history, self.accs, now=NOW)
        self.assertIn("**3 Einträge im Verlauf**, davon 2 in den letzten 30 Tagen.", text)
        self.assertIn("**Alpha**: 1 in 7 Tagen, 2 in 30 Tagen", text)
        self.assertIn("**Beta**: 1 in 7 Tagen, 1 in 30 Tagen", text)

    def test_unknown_account_gets_its_id(self):
        history = [{"t": int(NOW - DAY), "users": [9], "place": "1", "job": "", "name": "A"}]
        self.assertIn("**Konto 9**: 1 in 7 Tagen, 1 in 30 Tagen",
                      reports.starts_report(history, self.accs, now=NOW))

    def test_no_history_and_only_old_history(self):
        self.assertEqual(reports.starts_report([], self.accs), "Noch keine Starts im Verlauf.")
        old = [{"t": int(NOW - 90 * DAY), "users": [1], "place": "1", "job": "", "name": "A"}]
        self.assertIn("kein Konto gestartet", reports.starts_report(old, self.accs, now=NOW))


class HistoryTableTest(unittest.TestCase):
    def test_header_names_and_formula_safety(self):
        history = [{"t": int(NOW), "users": [1, 7], "place": "123", "job": "=evil", "name": "Spiel"}]
        rows = reports.history_rows(history, [acc(1, "Alpha")])
        self.assertEqual(rows[0], ["Zeit", "Konten", "Spiel-ID", "Spiel", "Server-ID"])
        self.assertEqual(rows[1][1], "Alpha, Konto 7")
        self.assertEqual(rows[1][2:], ["123", "Spiel", "'=evil"])
        self.assertNotIn("WARNING", str(rows))

    def test_names_text_lists_usernames_only(self):
        accs = [acc(1, "Alpha"), {"user_id": 2, "cookie": COOKIE}, acc(3, "Gamma")]
        self.assertEqual(reports.names_text(accs), "Alpha\nGamma")


class ShortcutTest(unittest.TestCase):
    def test_defaults(self):
        text = reports.shortcuts_text({"key_search": "Ctrl+F", "key_new": "Ctrl+N",
                                       "key_check": "F5", "key_launch": "Return"})
        self.assertIn("**Schnellsuche**: Ctrl+F", text)
        self.assertIn("**Neues Konto**: Ctrl+N", text)
        self.assertIn("**Ausgewählte prüfen**: F5", text)
        self.assertIn("**Ausgewählte starten**: Enter (in der Kontenliste)", text)
        self.assertIn("Entf", text)

    def test_own_launch_key_is_added(self):
        self.assertIn("Enter oder Ctrl+L", reports.shortcuts_text({"key_launch": "Ctrl+L"}))

    def test_empty_key_is_not_belegt(self):
        self.assertIn("**Schnellsuche**: nicht belegt", reports.shortcuts_text({"key_search": ""}))


class SizeTest(unittest.TestCase):
    def test_human_size(self):
        self.assertEqual(reports.human_size(0), "0 B")
        self.assertEqual(reports.human_size(1536), "1,5 KB")
        self.assertEqual(reports.human_size(5 * 1024 * 1024), "5,0 MB")

    def test_storage_total(self):
        text = reports.storage_report([("Konten", 1024), ("Backups", 1024 * 1024)])
        self.assertIn("- **Konten**: 1,0 KB", text)
        self.assertIn("- **Gesamt**: 1,0 MB", text)

    def test_folder_size(self):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "a.dat"), "wb") as f:
            f.write(b"x" * 100)
        os.makedirs(os.path.join(d, "sub"))
        with open(os.path.join(d, "sub", "b.dat"), "wb") as f:
            f.write(b"y" * 50)
        self.assertEqual(reports.folder_size(d), 150)
        self.assertEqual(reports.folder_size(os.path.join(d, "fehlt")), 0)
        self.assertEqual(reports.file_size(os.path.join(d, "fehlt.txt")), 0)


class DiagnosticTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.log = os.path.join(self.dir, "log.txt")
        self.settings = {"proxy": "http://user:GEHEIM@10.0.0.1:8080", "keep_history": True,
                         "gfx": {"active": {"x": 1}}, "geometry": "800x600", "roblox_version": "auto"}
        self.accs = [acc(1, "Alpha", cookie=COOKIE)]

    def _zip(self, log_text=None):
        if log_text is not None:
            with open(self.log, "w", encoding="utf-8") as f:
                f.write(log_text)
        out = os.path.join(self.dir, "diag.zip")
        reports.write_diagnostic_zip(out, reports.diagnostic_info(self.accs, self.settings, now=NOW),
                                     reports.settings_for_diagnostic(self.settings), self.log,
                                     secrets=[COOKIE, "Alpha", self.settings["proxy"]], home="/home/alpha")
        with zipfile.ZipFile(out) as z:
            return {n: z.read(n).decode("utf-8") for n in z.namelist()}

    def test_contains_no_secrets(self):
        files = self._zip(f"Start mit {COOKIE}\nProxy {self.settings['proxy']}\nAlpha meldet sich an\n/home/alpha/x\n")
        self.assertEqual(set(files), {"info.txt", "einstellungen.json", "protokoll.txt"})
        blob = "".join(files.values())
        for secret in ("ABCDEF0123", "GEHEIM", "10.0.0.1", "Alpha", "gfx", "800x600"):
            self.assertNotIn(secret, blob)
        self.assertIn("~/x", files["protokoll.txt"])
        self.assertIn("(gesetzt, nicht enthalten)", files["einstellungen.json"])
        self.assertIn("Konten: 1 (davon abgelaufen: 0)", files["info.txt"])

    def test_long_log_keeps_only_the_tail(self):
        with mock.patch.object(reports, "LOG_TAIL", 20):
            files = self._zip("a" * 100 + "ENDE")
        self.assertEqual(files["protokoll.txt"], "a" * 16 + "ENDE")

    def test_without_log_file(self):
        self.assertEqual(set(self._zip()), {"info.txt", "einstellungen.json"})

    def test_clean_log_home_guard(self):
        self.assertEqual(reports.clean_log("/x/y", home="/"), "/x/y")
        self.assertEqual(reports.clean_log("Datei C:\\Users\\Lukas\\a", home="C:\\Users\\Lukas"),
                         "Datei ~\\a")


class BackupReportTest(unittest.TestCase):
    def test_counts_new_and_known_accounts(self):
        data = {"accounts": [{"user_id": 1}, {"user_id": 2}],
                "lib": {"games": [{}], "profiles": [], "history": [{}, {}]}}
        text = reports.backup_report(data, {"1"})
        self.assertIn("**Konten**: 2 (1 neu, 1 schon vorhanden)", text)
        self.assertIn("**Spiele**: 1", text)
        self.assertIn("**Verlauf**: 2 Einträge", text)
        self.assertIn("Nichts wurde geändert.", text)

    def test_broken_parts_do_not_crash(self):
        text = reports.backup_report({"accounts": ["kaputt", {"user_id": 3}], "lib": ["x"]}, set())
        self.assertIn("**Konten**: 1 (1 neu, 0 schon vorhanden)", text)


class BackupFileTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.store = Store(os.path.join(self.dir, "a.dat"), os.path.join(self.dir, "s.json"),
                           os.path.join(self.dir, "l.json"))
        self.store.settings["encrypt"] = False
        self.store.accounts = [acc(1, "Alpha", cookie=COOKIE)]
        self.store.lib["history"] = [{"t": 1, "users": [1], "place": "1", "job": "", "name": "A"}]
        self.path = os.path.join(self.dir, "b.ramb")
        self.store.export_backup(self.path, "geheim123")

    def _target(self):
        return Store(os.path.join(self.dir, "x.dat"), os.path.join(self.dir, "xs.json"),
                     os.path.join(self.dir, "xl.json"))

    def test_reads_the_content_without_changing_the_file(self):
        with open(self.path, encoding="utf-8") as f:
            before = f.read()
        data = read_backup(self.path, "geheim123")
        self.assertEqual(data["accounts"][0]["username"], "Alpha")
        self.assertEqual(len(data["lib"]["history"]), 1)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(f.read(), before)

    def test_wrong_and_missing_password(self):
        with self.assertRaisesRegex(StorageError, "Falsches Passwort"):
            read_backup(self.path, "falsch-falsch")
        with self.assertRaisesRegex(StorageError, "Passwort erforderlich"):
            read_backup(self.path, "")

    def test_not_a_backup(self):
        bad = os.path.join(self.dir, "kaputt.ramb")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{}")
        with self.assertRaisesRegex(StorageError, "Keine gueltige Backup-Datei"):
            read_backup(bad, "geheim123")
        with self.assertRaisesRegex(StorageError, "Keine gueltige Backup-Datei"):
            read_backup(os.path.join(self.dir, "fehlt.ramb"), "geheim123")

    def test_wrong_shape_is_rejected(self):
        from cryptography.fernet import Fernet
        salt = os.urandom(16)
        token = Fernet(_kdf("geheim123", salt)).encrypt(b"[1, 2]").decode()
        bad = os.path.join(self.dir, "liste.ramb")
        with open(bad, "w", encoding="utf-8") as f:
            json.dump({"ram_backup": 1, "salt": base64.b64encode(salt).decode(), "data": token}, f)
        with self.assertRaisesRegex(StorageError, "Keine gueltige Backup-Datei"):
            read_backup(bad, "geheim123")

    def test_import_uses_the_same_checks(self):
        target = self._target()
        target.settings["encrypt"] = False
        with self.assertRaises(StorageError):
            target.import_backup(self.path, "falsch-falsch")
        self.assertEqual(target.accounts, [])
        self.assertEqual(target.import_backup(self.path, "geheim123"), 1)


if __name__ == "__main__":
    unittest.main()
