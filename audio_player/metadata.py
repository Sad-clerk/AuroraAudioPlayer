"""Проверка аудиофайлов и извлечение метаданных."""

from __future__ import annotations

import logging
import wave
from pathlib import Path

from .exceptions import TrackFileError, UnsupportedAudioFormatError
from .models import Track

LOGGER = logging.getLogger(__name__)
SUPPORTED_FORMATS = {".mp3", ".wav", ".ogg"}


def _read_wave_duration(path: Path) -> float | None:
    """Получает длительность WAV стандартными средствами Python."""
    try:
        with wave.open(str(path), "rb") as audio_file:
            frame_rate = audio_file.getframerate()
            if frame_rate <= 0:
                return None
            return audio_file.getnframes() / frame_rate
    except (wave.Error, OSError):
        return None


def _first_tag(tags: object, key: str) -> str | None:
    """Безопасно извлекает первое значение тега Mutagen Easy Tags."""
    if tags is None or not hasattr(tags, "get"):
        return None

    value = tags.get(key)  # type: ignore[union-attr]
    if isinstance(value, (list, tuple)):
        value = value[0] if value else None
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


def load_track(file_path: str | Path) -> Track:
    """Проверяет файл и формирует объект Track.

    Mutagen используется для чтения тегов и длительности MP3/OGG/WAV.
    Для WAV предусмотрен резервный способ определения длительности через
    стандартный модуль wave.
    """
    path = Path(file_path).expanduser()

    if not path.exists():
        raise TrackFileError(f"Файл не найден: {path}")
    if not path.is_file():
        raise TrackFileError(f"Указанный путь не является файлом: {path}")
    if path.suffix.lower() not in SUPPORTED_FORMATS:
        raise UnsupportedAudioFormatError(
            f"Формат {path.suffix or '(без расширения)'} не поддерживается. "
            "Добавляйте файлы MP3, WAV или OGG."
        )

    try:
        from mutagen import File as MutagenFile

        audio_file = MutagenFile(str(path), easy=True)
    except ImportError:
        audio_file = None
        LOGGER.warning("Mutagen не установлен; метаданные будут определены частично")
    except Exception as error:
        raise TrackFileError(
            f"Не удалось прочитать файл «{path.name}»: {error}"
        ) from error

    if audio_file is None and path.suffix.lower() != ".wav":
        raise TrackFileError(
            f"Файл «{path.name}» не распознан как корректный аудиофайл."
        )

    tags = getattr(audio_file, "tags", None) if audio_file is not None else None
    info = getattr(audio_file, "info", None) if audio_file is not None else None
    duration = getattr(info, "length", None) if info is not None else None

    if not duration and path.suffix.lower() == ".wav":
        duration = _read_wave_duration(path)

    title = _first_tag(tags, "title") or path.stem
    artist = _first_tag(tags, "artist") or "Неизвестный исполнитель"

    try:
        return Track(
            path=path.resolve(),
            title=title,
            artist=artist,
            duration=float(duration) if duration is not None else None,
        )
    except (OSError, ValueError, TypeError) as error:
        raise TrackFileError(
            f"Не удалось обработать файл «{path.name}»: {error}"
        ) from error


def format_time(seconds: float | None) -> str:
    """Преобразует секунды в формат ММ:СС или ЧЧ:ММ:СС."""
    if seconds is None or seconds < 0:
        return "--:--"

    total_seconds = int(seconds)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"
