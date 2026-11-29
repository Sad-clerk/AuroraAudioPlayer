"""Модель плейлиста и операции над его содержимым."""

from __future__ import annotations

from .exceptions import PlaylistError
from .models import Track


class Playlist:
    """Хранит список треков и индекс текущей композиции."""

    def __init__(self) -> None:
        self._tracks: list[Track] = []
        self._current_index: int | None = None

    @property
    def tracks(self) -> tuple[Track, ...]:
        """Возвращает неизменяемое представление списка треков."""
        return tuple(self._tracks)

    @property
    def current_index(self) -> int | None:
        """Индекс текущего трека или None, если воспроизведение не выбрано."""
        return self._current_index

    def __len__(self) -> int:
        return len(self._tracks)

    def __iter__(self):
        return iter(self._tracks)

    def add(self, track: Track) -> bool:
        """Добавляет трек; возвращает False, если такой путь уже есть."""
        normalized_path = track.path.resolve()
        if any(item.path.resolve() == normalized_path for item in self._tracks):
            return False
        self._tracks.append(track)
        return True

    def get(self, index: int) -> Track:
        """Возвращает трек по индексу с проверкой границ."""
        if not 0 <= index < len(self._tracks):
            raise PlaylistError("Выбранный трек отсутствует в плейлисте.")
        return self._tracks[index]

    def set_current(self, index: int) -> Track:
        """Назначает текущий трек и возвращает его."""
        track = self.get(index)
        self._current_index = index
        return track

    def remove(self, index: int) -> Track:
        """Удаляет трек и корректирует индекс текущей композиции."""
        track = self.get(index)
        del self._tracks[index]

        if self._current_index is None:
            return track
        if index == self._current_index:
            self._current_index = None
        elif index < self._current_index:
            self._current_index -= 1

        return track

    def clear(self) -> None:
        """Полностью очищает плейлист."""
        self._tracks.clear()
        self._current_index = None
