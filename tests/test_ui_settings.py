"""Einstellungen ohne Oberfläche: Schema, Standardwerte, Sortierliste und Schriftgröße. Läuft ohne PySide6."""
import unittest

from qtui import theme
from ram import schema
from ram.bridge import SORTS
from ram.storage import DEFAULT_SETTINGS


class SettingsSchemaTest(unittest.TestCase):
    def test_new_settings_are_accepted(self):
        clean = schema.validate({"ui_motion": "aus", "font_scale": 1.15, "toast_ms": 6000,
                                 "start_maximized": True, "confirm_start_all": True,
                                 "default_sort": "Status"})
        self.assertEqual(clean["ui_motion"], "aus")
        self.assertEqual(clean["font_scale"], 1.15)
        self.assertEqual(clean["toast_ms"], 6000)
        self.assertTrue(clean["start_maximized"])
        self.assertTrue(clean["confirm_start_all"])
        self.assertEqual(clean["default_sort"], "Status")

    def test_unknown_choices_are_rejected(self):
        for bad in ({"ui_motion": "wild"}, {"default_sort": "Foo"}, {"font_scale": 2.0}, {"toast_ms": 1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                schema.validate(bad)

    def test_quick_start_settings_are_gone(self):
        for key in ("quick_place", "quick_scope"):
            self.assertNotIn(key, schema.keys())
            self.assertNotIn(key, DEFAULT_SETTINGS)

    def test_every_schema_key_has_a_default(self):
        missing = [key for key in schema.keys() if key not in DEFAULT_SETTINGS]
        self.assertEqual(missing, [])

    def test_new_defaults_keep_the_old_behaviour(self):
        self.assertEqual(DEFAULT_SETTINGS["ui_motion"], "normal")
        self.assertFalse(DEFAULT_SETTINGS["start_maximized"])
        self.assertEqual(DEFAULT_SETTINGS["default_sort"], "Name")
        self.assertFalse(DEFAULT_SETTINGS["confirm_start_all"])

    def test_sort_choices_match_the_account_list(self):
        self.assertEqual(schema.SORT_NAMES, list(SORTS))


class FontScaleTest(unittest.TestCase):
    def test_font_scale_changes_pixel_sizes(self):
        self.assertIn("font-size: 12px", theme.build_style("Türkis", 1.0))
        self.assertIn("font-size: 14px", theme.build_style("Türkis", 1.15))
        self.assertIn("font-size: 11px", theme.build_style("Türkis", 0.9))

    def test_unknown_accent_falls_back_to_teal(self):
        self.assertIn(theme.TEAL, theme.build_style("Gibt es nicht"))


if __name__ == "__main__":
    unittest.main()
