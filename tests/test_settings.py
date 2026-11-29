"""Проверки хранилища настроек."""

import json
import tempfile
import unittest
from pathlib import Path

from audio_player.settings import SettingsStore


class SettingsStoreTests(unittest.TestCase):
    def test_save_and_load_settings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore()
            store.directory = Path(directory)
            store.file_path = store.directory / "settings.json"

            store.save({"geometry": "1280x800", "volume": 0.35})
            settings = store.load()

            self.assertEqual(settings["geometry"], "1280x800")
            self.assertAlmostEqual(settings["volume"], 0.35)

    def test_invalid_settings_fall_back_to_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore()
            store.directory = Path(directory)
            store.file_path = store.directory / "settings.json"
            store.file_path.write_text(
                json.dumps({"geometry": "invalid", "volume": 9}),
                encoding="utf-8",
            )

            settings = store.load()

            self.assertEqual(settings["geometry"], "980x660")
            self.assertEqual(settings["volume"], 1.0)


if __name__ == "__main__":
    unittest.main()
