"""Пользовательские исключения приложения."""


class AudioPlayerError(Exception):
    """Базовая ошибка, которую приложение умеет безопасно обрабатывать."""


class UnsupportedAudioFormatError(AudioPlayerError):
    """Файл имеет неподдерживаемое расширение или аудиокодек."""


class TrackFileError(AudioPlayerError):
    """Не удалось прочитать или проверить аудиофайл."""


class AudioBackendError(AudioPlayerError):
    """Ошибка аудиодвижка или его инициализации."""


class SeekNotSupportedError(AudioPlayerError):
    """Для выбранного формата аудиофайла перемотка недоступна."""


class PlaylistError(AudioPlayerError):
    """Ошибка операции с плейлистом."""


class SettingsError(AudioPlayerError):
    """Не удалось сохранить настройки приложения."""


class PlaylistStorageError(AudioPlayerError):
    """Не удалось сохранить плейлист приложения."""
