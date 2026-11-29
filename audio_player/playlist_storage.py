"""Сохранение и восстановление плейлиста в формате JSON."""

from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any, Iterable

from .exceptions import AudioPlayerError, PlaylistStorageError
from .metadata import load_track
from .models import Track

LOGGER = logging.getLogger(__name__)
PLAYLIST_VERSION = 1


class PlaylistStore:
    """Хранит список аудиотреков в JSON-файле пользователя."""

    def __init__(self) -> None:
        self.directory = Path.home() / ".aurora_audio_player"
        self.file_path = self.directory / "playlist.json"

    def save(self, tracks: Iterable[Track]) -> None:
        """Сохраняет пути и метаданные треков, сохраняя их порядок."""
        try:
            payload = {
                "version": PLAYLIST_VERSION,
                "tracks": [
                    {
                        "path": str(track.path.resolve()),
                        "title": track.title,
                        "artist": track.artist,
                        "duration": track.duration,
                    }
                    for track in tracks
                ],
            }
            self.directory.mkdir(parents=True, exist_ok=True)
            temporary_path = self.file_path.with_suffix(".tmp")
            with temporary_path.open("w", encoding="utf-8") as playlist_file:
                json.dump(
                    payload,
                    playlist_file,
                    ensure_ascii=False,
                    indent=4,
                )
            temporary_path.replace(self.file_path)
        except (OSError, TypeError, ValueError) as error:
            raise PlaylistStorageError(
                f"Не удалось сохранить плейлист: {error}"
            ) from error

    def load(self) -> tuple[list[Track], list[str]]:
        """Восстанавливает доступные треки и возвращает список предупреждений.

        Отсутствующие, повреждённые и повторяющиеся файлы пропускаются.
        Метаданные сохранённого трека используются для восстановления списка.
        """
        if not self.file_path.exists():
            return [], []

        try:
            with self.file_path.open("r", encoding="utf-8") as playlist_file:
                data: Any = json.load(playlist_file)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as error:
            LOGGER.warning("Не удалось прочитать сохранённый плейлист: %s", error)
            return [], [f"Не удалось прочитать сохранённый плейлист: {error}"]

        if not isinstance(data, dict) or data.get("version") != PLAYLIST_VERSION:
            return [], ["Формат сохранённого плейлиста неизвестен или повреждён."]

        records = data.get("tracks")
        if not isinstance(records, list):
            return [], ["В сохранённом плейлисте отсутствует корректный список треков."]

        restored: list[Track] = []
        warnings: list[str] = []
        known_paths: set[Path] = set()

        for index, record in enumerate(records, start=1):
            if not isinstance(record, dict):
                warnings.append(
                    f"Запись №{index} имеет неправильный формат и пропущена."
                )
                continue

            raw_path = record.get("path")
            if not isinstance(raw_path, str) or not raw_path.strip():
                warnings.append(f"У записи №{index} отсутствует путь к файлу.")
                continue

            path = Path(raw_path).expanduser()
            if not path.is_file():
                warnings.append(f"Файл не найден: {path.name}")
                continue

            normalized_path = path.resolve()
            if normalized_path in known_paths:
                warnings.append(f"Повторная запись пропущена: {path.name}")
                continue

            try:
                actual_track = load_track(normalized_path)
            except (AudioPlayerError, OSError, ValueError, TypeError) as error:
                LOGGER.warning(
                    "Не удалось восстановить трек %s: %s",
                    normalized_path,
                    error,
                )
                warnings.append(f"Не удалось открыть файл {path.name}: {error}")
                continue

            title = record.get("title")
            artist = record.get("artist")
            duration = record.get("duration")

            if not isinstance(title, str) or not title.strip():
                title = actual_track.title
            if not isinstance(artist, str) or not artist.strip():
                artist = actual_track.artist
            if (
                isinstance(duration, bool)
                or not isinstance(duration, (int, float))
                or not math.isfinite(float(duration))
                or duration < 0
            ):
                duration = actual_track.duration

            restored.append(
                Track(
                    path=normalized_path,
                    title=title,
                    artist=artist,
                    duration=float(duration) if duration is not None else None,
                )
            )
            known_paths.add(normalized_path)

        return restored, warnings
