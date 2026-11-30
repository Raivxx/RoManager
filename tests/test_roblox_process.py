"""Die Prüfung, ob Roblox läuft, darf an Windows-Meldungen mit Umlauten nicht scheitern (ram/roblox.py)."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ram import roblox

REAL_RUN_HIDDEN = roblox._run_hidden
# Windows meldet „keine Aufgaben“ mit einem „ü“. In der OEM-Codepage ist das das Byte 0x81, das UTF-8 und cp1252
# nicht lesen können.
NO_TASK = b"INFO: Es werden keine Aufgaben ausgef\x81hrt, die den angegebenen Kriterien entsprechen.\r\n"
PLAYER = b'"RobloxPlayerBeta.exe","4242","Console","1","250.000 K"\r\n'


def fake_tasklist(output):
    """Ein Befehl, der die Bytes genau so ausgibt wie tasklist."""
    return [sys.executable, "-c", f"import sys; sys.stdout.buffer.write({output!r})"]


def tasklist_says(output):
    return mock.patch.object(roblox, "_run_hidden", side_effect=lambda args: REAL_RUN_HIDDEN(fake_tasklist(output)))


class ProcessCheck(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(roblox.sys, "platform", "win32")  # die Prüfung läuft nur unter Windows
        patch.start()
        self.addCleanup(patch.stop)

    def test_message_with_umlaut_is_read_without_error(self):
        out = REAL_RUN_HIDDEN(fake_tasklist(NO_TASK)).stdout
        self.assertIn("keine Aufgaben", out)

    def test_no_matching_process_counts_as_zero(self):
        with tasklist_says(NO_TASK):
            self.assertEqual(roblox.roblox_process_count(), 0)

    def test_each_player_line_is_one_client(self):
        with tasklist_says(PLAYER + PLAYER):
            self.assertEqual(roblox.roblox_process_count(), 2)


if __name__ == "__main__":
    unittest.main()
