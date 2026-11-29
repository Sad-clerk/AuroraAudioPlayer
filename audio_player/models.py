"""Модели предметной области аудиоплеера."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Track:
    """Описывает один аудиотрек и его основные метаданные.

    Атрибуты:
        path: абсолютный путь к аудиофайлу.
        title: название композиции.
        artist: исполнитель (может быть неизвестен).
        duration: длительность в секундах (может быть неизвестна).
    """

    path: Path
    title: str
    artist: str
    duration: float | None

    @property
    def file_name(self) -> str:
        """Возвращает имя файла вместе с расширением."""
        return self.path.name

    @property
    def extension(self) -> str:
        """Возвращает расширение файла в нижнем регистре."""
        return self.path.suffix.lower()
