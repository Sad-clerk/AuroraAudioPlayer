"""Проверки модели плейлиста."""

import tempfile
import unittest
from pathlib import Path

from audio_player.models import Track
from audio_player.playlist import Playlist
from audio_player.exceptions import PlaylistError


class PlaylistTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        base_path = Path(self.temp_dir.name)
        self.tracks = [
            Track(
                base_path / f"track_{index}.mp3",
                f"Трек {index}",
                "Исполнитель",
                120.0,
            )
            for index in range(3)
        ]
        self.playlist = Playlist()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_add_and_get_track(self) -> None:
        self.assertTrue(self.playlist.add(self.tracks[0]))
        self.assertEqual(len(self.playlist), 1)
        self.assertEqual(self.playlist.get(0).title, "Трек 0")

    def test_duplicate_path_is_not_added(self) -> None:
        self.assertTrue(self.playlist.add(self.tracks[0]))
        duplicate = Track(
            self.tracks[0].path, "Другое название", "Другой исполнитель", 90.0
        )
        self.assertFalse(self.playlist.add(duplicate))
        self.assertEqual(len(self.playlist), 1)

    def test_removing_item_before_current_shifts_index(self) -> None:
        for track in self.tracks:
            self.playlist.add(track)
        self.playlist.set_current(2)

        self.playlist.remove(0)

        self.assertEqual(self.playlist.current_index, 1)
        self.assertEqual(self.playlist.get(1).title, "Трек 2")

    def test_removing_current_track_clears_current_index(self) -> None:
        for track in self.tracks:
            self.playlist.add(track)
        self.playlist.set_current(1)

        self.playlist.remove(1)

        self.assertIsNone(self.playlist.current_index)

    def test_invalid_index_raises_domain_error(self) -> None:
        with self.assertRaises(PlaylistError):
            self.playlist.get(0)

    def test_clear_resets_tracks_and_current_index(self) -> None:
        self.playlist.add(self.tracks[0])
        self.playlist.set_current(0)

        self.playlist.clear()

        self.assertEqual(len(self.playlist), 0)
        self.assertIsNone(self.playlist.current_index)


if __name__ == "__main__":
    unittest.main()
