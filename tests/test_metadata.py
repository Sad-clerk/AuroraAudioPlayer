"""Проверки чтения метаданных и форматирования времени."""

import tempfile
import unittest
import wave
from pathlib import Path

from audio_player.exceptions import UnsupportedAudioFormatError
from audio_player.metadata import format_time, load_track


class MetadataTests(unittest.TestCase):
    def test_format_time(self) -> None:
        self.assertEqual(format_time(0), "00:00")
        self.assertEqual(format_time(65), "01:05")
        self.assertEqual(format_time(3661), "01:01:01")
        self.assertEqual(format_time(None), "--:--")

    def test_load_wave_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "short.wav"
            with wave.open(str(path), "wb") as audio_file:
                audio_file.setnchannels(1)
                audio_file.setsampwidth(2)
                audio_file.setframerate(8000)
                audio_file.writeframes(b"\x00\x00" * 8000)

            track = load_track(path)

            self.assertEqual(track.title, "short")
            self.assertAlmostEqual(track.duration or 0, 1.0, places=2)
            self.assertEqual(track.extension, ".wav")

    def test_unsupported_extension_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "document.txt"
            path.write_text("not audio", encoding="utf-8")
            with self.assertRaises(UnsupportedAudioFormatError):
                load_track(path)


if __name__ == "__main__":
    unittest.main()
