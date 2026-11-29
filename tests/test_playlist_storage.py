"""Проверки сохранения и восстановления плейлиста."""

import json
import tempfile
import unittest
import wave
from pathlib import Path

from audio_player.models import Track
from audio_player.playlist_storage import PlaylistStore


class PlaylistStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp_dir.name)
        self.store = PlaylistStore()
        self.store.directory = self.directory / "profile"
        self.store.file_path = self.store.directory / "playlist.json"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _create_wave(self, name: str) -> Path:
        path = self.directory / name
        with wave.open(str(path), "wb") as audio_file:
            audio_file.setnchannels(1)
            audio_file.setsampwidth(2)
            audio_file.setframerate(8000)
            audio_file.writeframes(b"\x00\x00" * 8000)
        return path

    def test_save_and_load_preserves_track_order_and_metadata(self) -> None:
        first_path = self._create_wave("first.wav")
        second_path = self._create_wave("second.wav")
        tracks = [
            Track(first_path, "Первая композиция", "Первый исполнитель", 12.5),
            Track(second_path, "Вторая композиция", "Второй исполнитель", 24.0),
        ]

        self.store.save(tracks)
        restored, warnings = self.store.load()

        self.assertEqual(warnings, [])
        self.assertEqual(
            [track.path.name for track in restored],
            ["first.wav", "second.wav"],
        )
        self.assertEqual(restored[0].title, "Первая композиция")
        self.assertEqual(restored[0].artist, "Первый исполнитель")
        self.assertAlmostEqual(restored[0].duration or 0, 12.5)

    def test_missing_files_are_skipped_with_warning(self) -> None:
        missing_path = self.directory / "missing.wav"
        self.store.save([
            Track(missing_path, "Удалённая песня", "Исполнитель", 10.0)
        ])

        restored, warnings = self.store.load()

        self.assertEqual(restored, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("missing.wav", warnings[0])

    def test_duplicate_paths_are_loaded_only_once(self) -> None:
        track_path = self._create_wave("duplicate.wav")
        self.store.save([
            Track(track_path, "Композиция", "Исполнитель", 1.0)
        ])
        data = json.loads(self.store.file_path.read_text(encoding="utf-8"))
        data["tracks"].append(data["tracks"][0])
        self.store.file_path.write_text(
            json.dumps(data, ensure_ascii=False),
            encoding="utf-8",
        )

        restored, warnings = self.store.load()

        self.assertEqual(len(restored), 1)
        self.assertTrue(any("Повторная запись" in item for item in warnings))

    def test_corrupted_json_returns_empty_list_and_warning(self) -> None:
        self.store.directory.mkdir(parents=True)
        self.store.file_path.write_text("{not valid json", encoding="utf-8")

        restored, warnings = self.store.load()

        self.assertEqual(restored, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("Не удалось прочитать", warnings[0])

    def test_empty_playlist_is_saved_and_restored(self) -> None:
        self.store.save([])

        restored, warnings = self.store.load()

        self.assertEqual(restored, [])
        self.assertEqual(warnings, [])
        data = json.loads(self.store.file_path.read_text(encoding="utf-8"))
        self.assertEqual(data["tracks"], [])


if __name__ == "__main__":
    unittest.main()
