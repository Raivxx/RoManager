"""Tests der Wiederherstellung der Roblox-Werte (ram/gfxjournal.py) - ohne Roblox, mit temporären Ordnern."""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ram import flags, gfxjournal, rbxsettings

XML = ('<roblox>\n<token name="SavedQualityLevel">3</token>\n<int name="GraphicsQualityLevel">3</int>\n'
       '<bool name="Fullscreen">false</bool>\n<float name="MasterVolume">0.5</float>\n</roblox>\n')


def alone():
    return 0  # kein Roblox läuft


def running():
    return 1  # ein Roblox-Client läuft


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.roblox = os.path.join(tmp.name, "Roblox")
        self.journal = os.path.join(tmp.name, "journal", "gfx_journal.json")
        self.client = self._version("version-a")
        self.xml = os.path.join(self.roblox, "GlobalBasicSettings_13.xml")
        for patch in (mock.patch.object(gfxjournal, "JOURNAL", self.journal),
                      mock.patch.object(gfxjournal, "start_watch"),  # kein Hintergrund-Thread in den Tests
                      mock.patch.object(gfxjournal.browser, "log"),
                      mock.patch.object(rbxsettings, "roblox_dir", return_value=self.roblox)):
            patch.start()
            self.addCleanup(patch.stop)

    def _version(self, name):
        exe_dir = os.path.join(self.roblox, "Versions", name)
        os.makedirs(exe_dir, exist_ok=True)
        open(os.path.join(exe_dir, "RobloxPlayerBeta.exe"), "w").close()
        return os.path.join(exe_dir, "ClientSettings", "ClientAppSettings.json")

    def _write_json(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def _read_json(self, path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def _write_xml(self):
        with open(self.xml, "w", encoding="utf-8") as f:
            f.write(XML)

    def _text(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()


class FlagsAndFps(Base):
    def test_user_values_come_back_after_the_start(self):
        self._write_json(self.client, {"Fremd": 1, "A": 1})
        flags.apply({"A": 5, "B": 2}, [], self.roblox)
        self.assertEqual(self._read_json(self.client), {"Fremd": 1, "A": 5, "B": 2})
        self.assertTrue(gfxjournal.settle(running=alone))
        self.assertEqual(self._read_json(self.client), {"Fremd": 1, "A": 1})

    def test_file_made_by_the_manager_is_removed_again(self):
        flags.apply({"B": 2}, [], self.roblox)
        self.assertTrue(os.path.exists(self.client))
        self.assertTrue(gfxjournal.settle(running=alone))
        self.assertFalse(os.path.exists(self.client))

    def test_first_original_is_kept_when_written_twice(self):
        self._write_json(self.client, {"A": 1})
        flags.apply({"A": 5}, [], self.roblox)
        flags.apply({"A": 7}, ["A"], self.roblox)
        self.assertTrue(gfxjournal.settle(running=alone))
        self.assertEqual(self._read_json(self.client), {"A": 1})

    def test_value_the_manager_no_longer_wants_is_restored_too(self):
        self._write_json(self.client, {"A": 1})
        flags.apply({"A": 5}, [], self.roblox)
        flags.apply({}, ["A"], self.roblox)
        self.assertTrue(gfxjournal.settle(running=alone))
        self.assertEqual(self._read_json(self.client), {"A": 1})

    def test_fps_limit_is_restored(self):
        self._write_json(self.client, {"Fremd": 1})
        rbxsettings.apply_fps(60)
        self.assertEqual(self._read_json(self.client)["DFIntTaskSchedulerTargetFps"], 60)
        self.assertTrue(gfxjournal.settle(running=alone))
        self.assertEqual(self._read_json(self.client), {"Fremd": 1})


class Xml(Base):
    def test_roblox_options_wait_until_no_client_runs(self):
        self._write_xml()
        rbxsettings.apply_graphics(7, True, 20, 0)
        self.assertIn('<int name="GraphicsQualityLevel">7</int>', self._text(self.xml))
        self.assertFalse(gfxjournal.settle(running=running))
        self.assertIn('<int name="GraphicsQualityLevel">7</int>', self._text(self.xml))  # Roblox speichert beim Beenden
        self.assertFalse(gfxjournal.settle(running=alone))  # zurückgesetzt, danach wird noch nachgeprüft
        self.assertEqual(self._text(self.xml), XML)
        self.assertTrue(gfxjournal.settle(running=alone, now=time.time() + gfxjournal.VERIFY + 5))

    def test_fields_the_file_does_not_have_are_left_alone(self):
        self._write_xml()
        rbxsettings.apply_graphics(2, False, 50, 1.5)  # MouseSensitivity steht nicht in der Datei
        self.assertNotIn("MouseSensitivity", self._text(self.xml))
        self.assertFalse(gfxjournal.settle(running=alone))
        self.assertEqual(self._text(self.xml), XML)
        self.assertTrue(gfxjournal.settle(running=alone, now=time.time() + gfxjournal.VERIFY + 5))

    def test_a_late_write_by_roblox_is_undone(self):
        self._write_xml()
        rbxsettings.apply_graphics(7, True, 20, 0)
        now = time.time()
        self.assertFalse(gfxjournal.settle(running=alone, now=now))
        with open(self.xml, encoding="utf-8") as f:
            text = f.read()
        with open(self.xml, "w", encoding="utf-8") as f:  # Roblox schreibt seine Werte erst nach dem Beenden
            f.write(text.replace('GraphicsQualityLevel">3<', 'GraphicsQualityLevel">7<'))
        self.assertFalse(gfxjournal.settle(running=alone, now=now + 30))
        self.assertEqual(self._text(self.xml), XML)
        self.assertTrue(gfxjournal.settle(running=alone, now=now + gfxjournal.VERIFY + 1))

    def test_a_new_roblox_start_ends_the_check(self):
        self._write_xml()
        rbxsettings.apply_graphics(7, True, 20, 0)
        now = time.time()
        self.assertFalse(gfxjournal.settle(running=alone, now=now))
        self.assertTrue(gfxjournal.settle(running=running, now=now + 30))  # ein neuer Start: die Prüfung endet
        with open(self.xml, encoding="utf-8") as f:
            text = f.read()
        with open(self.xml, "w", encoding="utf-8") as f:
            f.write(text.replace('GraphicsQualityLevel">3<', 'GraphicsQualityLevel">7<'))
        self.assertTrue(gfxjournal.settle(running=alone, now=now + gfxjournal.VERIFY + 60))
        self.assertIn('<int name="GraphicsQualityLevel">7</int>', self._text(self.xml))  # Roblox lädt die Werte selbst

    def test_a_new_manager_start_keeps_the_original_values(self):
        self._write_xml()
        rbxsettings.apply_graphics(7, True, 20, 0)
        now = time.time()
        self.assertFalse(gfxjournal.settle(running=alone, now=now))  # zurückgesetzt, die Nachprüfung läuft
        gfxjournal.launch_started()
        rbxsettings.apply_graphics(5, True, 20, 0)  # der Manager startet erneut und schreibt seine Werte
        gfxjournal.launch_finished()
        self.assertFalse(gfxjournal.settle(running=running, now=now + 300))
        self.assertFalse(gfxjournal.settle(running=alone, now=now + 400))
        self.assertEqual(self._text(self.xml), XML)  # die echten Ausgangswerte, nicht die der ersten Sitzung

    def test_a_failing_process_check_does_not_block_the_restore(self):
        self._write_xml()
        rbxsettings.apply_graphics(7, True, 20, 0)

        def broken():
            raise UnicodeDecodeError("charmap", b"\x81", 0, 1, "zeichen nicht lesbar")

        now = time.time()
        with mock.patch.object(gfxjournal, "_count_errors", 0):
            for i in range(gfxjournal.COUNT_RETRIES - 1):
                self.assertFalse(gfxjournal.settle(running=broken, now=now + i))  # wird wiederholt, ohne zu werfen
            self.assertIn('<int name="GraphicsQualityLevel">7</int>', self._text(self.xml))
            self.assertFalse(gfxjournal.settle(running=broken, now=now + gfxjournal.COUNT_RETRIES))  # gilt als beendet
        self.assertEqual(self._text(self.xml), XML)


class Timing(Base):
    def test_values_stay_while_the_manager_starts_roblox(self):
        gfxjournal.launch_started()
        flags.apply({"A": 5}, [], self.roblox)
        self.assertFalse(gfxjournal.settle(running=alone))
        self.assertTrue(os.path.exists(self.client))
        gfxjournal.launch_finished()
        self.assertFalse(gfxjournal.settle(running=alone, now=time.time() + 1))
        self.assertTrue(gfxjournal.settle(running=alone, now=time.time() + gfxjournal.GRACE + 5))
        self.assertFalse(os.path.exists(self.client))

    def test_armed_values_wait_for_the_next_roblox_start(self):
        gfxjournal.arm()
        flags.apply({"A": 5}, [], self.roblox)
        t0 = time.time()
        self.assertFalse(gfxjournal.settle(running=alone, now=t0))  # noch kein Roblox gestartet
        self.assertTrue(os.path.exists(self.client))
        self.assertFalse(gfxjournal.settle(running=running, now=t0 + 5))  # Roblox läuft: die Werte gelten für diesen Start
        self.assertFalse(gfxjournal.settle(running=alone, now=t0 + 5 + gfxjournal.GRACE - 1))
        self.assertTrue(gfxjournal.settle(running=alone, now=t0 + 5 + gfxjournal.GRACE + 1))
        self.assertFalse(os.path.exists(self.client))

    def test_armed_values_expire_without_a_start(self):
        gfxjournal.arm()
        flags.apply({"A": 5}, [], self.roblox)
        self.assertTrue(gfxjournal.settle(running=alone, now=time.time() + gfxjournal.ARM_LIMIT + 1))
        self.assertFalse(os.path.exists(self.client))

    def test_a_manager_launch_ends_an_armed_preview(self):
        gfxjournal.arm()
        gfxjournal.launch_started()
        flags.apply({"A": 5}, [], self.roblox)
        gfxjournal.launch_finished()
        now = time.time()
        self.assertFalse(gfxjournal.settle(running=alone, now=now))  # der Start ist vorbei, GRACE läuft noch
        self.assertTrue(gfxjournal.settle(running=alone, now=now + gfxjournal.GRACE + 5))  # ohne auf einen Roblox-Start zu warten
        self.assertFalse(os.path.exists(self.client))

    def test_reset_restores_at_once(self):
        gfxjournal.arm()
        flags.apply({"A": 5}, [], self.roblox)
        gfxjournal.disarm()
        self.assertTrue(gfxjournal.settle(running=alone))
        self.assertFalse(os.path.exists(self.client))

    def test_apply_now_applies_for_the_next_start_only(self):
        from ram.bridge import Bridge
        from ram.storage import Store
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = Store(data_file=os.path.join(tmp.name, "a.dat"), settings_file=os.path.join(tmp.name, "s.json"),
                      library_file=os.path.join(tmp.name, "l.json"))
        bridge = Bridge(store, updates=False)
        self._write_json(self.client, {"A": 1})
        res = bridge.gfx_apply({"enabled": True, "active": {"fps": 200}, "custom": "", "options": {}})
        self.assertTrue(res["ok"])
        self.assertEqual(self._read_json(self.client)["DFIntTaskSchedulerTargetFps"], 200)
        self.assertFalse(gfxjournal.settle(running=alone))  # noch kein Roblox gestartet: die Werte bleiben
        self.assertFalse(gfxjournal.settle(running=running))  # Roblox startet: die Werte gelten für diesen Start
        self.assertTrue(gfxjournal.settle(running=alone, now=time.time() + gfxjournal.GRACE + 5))
        self.assertEqual(self._read_json(self.client), {"A": 1})


class Migration(Base):
    def test_old_manager_values_are_removed_without_a_journal(self):
        self._write_json(self.client, {"Fremd": 1, "DFIntTaskSchedulerTargetFps": 60, "FFlagX": True})
        self.assertEqual(rbxsettings.migrate_legacy(["FFlagX"]), 1)
        self.assertEqual(self._read_json(self.client), {"Fremd": 1})
        self.assertFalse(os.path.exists(self.journal))

    def test_migration_is_marked_once(self):
        self.assertFalse(gfxjournal.migrated())
        gfxjournal.mark_migrated()
        self.assertTrue(gfxjournal.migrated())

    def test_fps_key_listed_twice_is_removed_once(self):
        # gfx["managed"] enthält den FPS-Schlüssel, migrate_legacy hängt ihn noch einmal an
        self._write_json(self.client, {"Fremd": 1, "DFIntTaskSchedulerTargetFps": 240})
        self.assertEqual(rbxsettings.migrate_legacy(["DFIntTaskSchedulerTargetFps"]), 1)
        self.assertEqual(self._read_json(self.client), {"Fremd": 1})

    def test_failing_migration_does_not_block_the_start(self):
        from ram.bridge import Bridge
        from ram.storage import Store
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = Store(data_file=os.path.join(tmp.name, "a.dat"), settings_file=os.path.join(tmp.name, "s.json"),
                      library_file=os.path.join(tmp.name, "l.json"))
        bridge = Bridge(store, updates=False)
        with mock.patch.object(rbxsettings, "migrate_legacy", side_effect=KeyError("DFIntTaskSchedulerTargetFps")):
            bridge.migrate_gfx()  # darf den Start nicht abbrechen
        self.assertFalse(gfxjournal.migrated())  # beim nächsten Start wird es noch einmal versucht

    def test_broken_journal_is_set_aside(self):
        os.makedirs(os.path.dirname(self.journal), exist_ok=True)
        with open(self.journal, "w", encoding="utf-8") as f:
            f.write("{kaputt")
        self.assertTrue(gfxjournal.settle(running=alone))
        self.assertTrue(os.path.exists(self.journal + ".kaputt"))

    def test_nothing_to_restore_writes_no_journal(self):
        self.assertTrue(gfxjournal.settle(running=alone))
        self.assertFalse(os.path.exists(self.journal))


class Exit(Base):
    def test_closing_while_values_are_held_starts_the_helper(self):
        gfxjournal.launch_started()
        flags.apply({"A": 5}, [], self.roblox)
        with mock.patch.object(gfxjournal, "spawn_helper", return_value=True) as spawn:
            gfxjournal.on_exit()
        spawn.assert_called_once()

    def test_closing_with_nothing_open_starts_no_helper(self):
        with mock.patch.object(gfxjournal, "spawn_helper") as spawn:
            gfxjournal.on_exit()
        spawn.assert_not_called()

    def test_helper_is_started_when_the_journal_cannot_be_read_on_exit(self):
        with mock.patch.object(gfxjournal, "settle", side_effect=OSError("gesperrt")), \
                mock.patch.object(gfxjournal, "spawn_helper", return_value=True) as spawn:
            gfxjournal.on_exit()
        spawn.assert_called_once()

    def test_helper_keeps_trying_when_the_journal_is_locked(self):
        with mock.patch.object(gfxjournal, "settle", side_effect=[OSError("gesperrt"), True]) as settle, \
                mock.patch.object(gfxjournal.time, "sleep"):
            self.assertTrue(gfxjournal.wait_and_restore(limit=60))
        self.assertEqual(settle.call_count, 2)

    def test_helper_is_started_with_the_restore_argument(self):
        with mock.patch.object(gfxjournal.subprocess, "Popen") as popen, mock.patch.object(sys, "frozen", True, create=True):
            self.assertTrue(gfxjournal.spawn_helper())
        self.assertEqual(popen.call_args[0][0][-1], "--gfx-restore")

    def test_helper_restores_and_finishes(self):
        self._write_json(self.client, {"A": 1})
        flags.apply({"A": 5}, [], self.roblox)
        self.assertTrue(gfxjournal.wait_and_restore(limit=1))
        self.assertEqual(self._read_json(self.client), {"A": 1})


if __name__ == "__main__":
    unittest.main()
