"""Адаптер аудиодвижка Pygame."""

from __future__ import annotations

import logging
import time
from enum import Enum, auto
from pathlib import Path
from types import ModuleType

from .exceptions import AudioBackendError, SeekNotSupportedError, TrackFileError
from .models import Track

LOGGER = logging.getLogger(__name__)


class PlaybackState(Enum):
    """Состояния аудиодвижка."""

    STOPPED = auto()
    PLAYING = auto()
    PAUSED = auto()


class AudioEngine:
    """Инкапсулирует работу Pygame Mixer и не раскрывает её API интерфейсу."""

    SEEKABLE_FORMATS = {".mp3", ".ogg"}

    def __init__(self) -> None:
        try:
            import pygame
        except ImportError as error:
            raise AudioBackendError(
                "Не установлен модуль pygame. Выполните команду "
                "«python -m pip install -r requirements.txt»."
            ) from error

        self._pygame: ModuleType = pygame
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=2048)
        except pygame.error as error:
            raise AudioBackendError(
                "Не удалось инициализировать аудиоустройство. "
                "Проверьте подключение звукового устройства и настройки системы."
            ) from error

        self._state = PlaybackState.STOPPED
        self._current_path: Path | None = None
        self._started_at = 0.0
        self._position_offset = 0.0
        self._volume = 0.72
        self._play_requested_at = 0.0
        pygame.mixer.music.set_volume(self._volume)

    @property
    def state(self) -> PlaybackState:
        return self._state

    @property
    def current_path(self) -> Path | None:
        return self._current_path

    @property
    def volume(self) -> float:
        return self._volume

    @property
    def is_seek_supported(self) -> bool:
        return bool(
            self._current_path
            and self._current_path.suffix.lower() in self.SEEKABLE_FORMATS
        )

    def play(self, track: Track, start_position: float = 0.0) -> None:
        """Загружает трек и начинает его воспроизведение."""
        if not track.path.is_file():
            raise TrackFileError(f"Аудиофайл больше не существует: {track.path}")

        try:
            self._pygame.mixer.music.stop()
            self._pygame.mixer.music.load(str(track.path))
            start = max(0.0, float(start_position))
            if start > 0 and track.path.suffix.lower() not in self.SEEKABLE_FORMATS:
                start = 0.0
            self._pygame.mixer.music.play(start=start)
        except (self._pygame.error, OSError, ValueError) as error:
            self._state = PlaybackState.STOPPED
            raise AudioBackendError(
                f"Не удалось воспроизвести «{track.file_name}». "
                f"Возможно, файл повреждён или кодек не поддерживается.\n{error}"
            ) from error

        self._current_path = track.path
        self._position_offset = start
        self._started_at = time.monotonic()
        self._play_requested_at = self._started_at
        self._state = PlaybackState.PLAYING
        LOGGER.info("Начато воспроизведение: %s", track.path)

    def pause(self) -> None:
        """Приостанавливает воспроизведение."""
        if self._state is not PlaybackState.PLAYING:
            return
        self._position_offset = self.position
        self._pygame.mixer.music.pause()
        self._state = PlaybackState.PAUSED

    def resume(self) -> None:
        """Продолжает приостановленное воспроизведение."""
        if self._state is not PlaybackState.PAUSED:
            return
        self._pygame.mixer.music.unpause()
        self._started_at = time.monotonic()
        self._state = PlaybackState.PLAYING
        self._play_requested_at = self._started_at

    def stop(self) -> None:
        """Останавливает воспроизведение и сбрасывает позицию."""
        try:
            self._pygame.mixer.music.stop()
        except self._pygame.error as error:
            LOGGER.warning("Ошибка при остановке аудио: %s", error)
        self._state = PlaybackState.STOPPED
        self._position_offset = 0.0
        self._started_at = 0.0
        self._play_requested_at = 0.0

    @property
    def position(self) -> float:
        """Возвращает текущую позицию в секундах."""
        if self._state is PlaybackState.PLAYING:
            return max(0.0, self._position_offset + time.monotonic() - self._started_at)
        if self._state is PlaybackState.PAUSED:
            return max(0.0, self._position_offset)
        return 0.0

    def seek(self, position: float) -> None:
        """Перематывает MP3/OGG на указанную позицию."""
        if self._current_path is None:
            return
        if not self.is_seek_supported:
            raise SeekNotSupportedError(
                "Перемотка для WAV в используемом аудиодвижке не поддерживается. "
                "Воспроизведение файла доступно полностью."
            )

        target = max(0.0, float(position))
        was_paused = self._state is PlaybackState.PAUSED
        try:
            self._pygame.mixer.music.play(start=target)
            if was_paused:
                self._pygame.mixer.music.pause()
        except (self._pygame.error, ValueError) as error:
            raise AudioBackendError(
                f"Не удалось перемотать аудиофайл: {error}"
            ) from error

        self._position_offset = target
        self._started_at = time.monotonic()
        self._play_requested_at = self._started_at

    def set_volume(self, volume: float) -> None:
        """Устанавливает громкость в диапазоне от 0 до 1."""
        self._volume = min(1.0, max(0.0, float(volume)))
        self._pygame.mixer.music.set_volume(self._volume)

    def has_finished(self) -> bool:
        """Проверяет, завершился ли трек естественным образом."""
        if self._state is not PlaybackState.PLAYING:
            return False
        # Небольшая задержка исключает ложное срабатывание сразу после play().
        if time.monotonic() - self._play_requested_at < 0.35:
            return False
        try:
            is_busy = self._pygame.mixer.music.get_busy()
        except self._pygame.error:
            return False
        return not is_busy

    def close(self) -> None:
        """Освобождает ресурсы аудиодвижка."""
        self.stop()
        try:
            self._pygame.mixer.quit()
        except self._pygame.error as error:
            LOGGER.warning("Не удалось корректно закрыть аудиодвижок: %s", error)
