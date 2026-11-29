"""Загрузка и сохранение пользовательских настроек."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from .exceptions import SettingsError

LOGGER = logging.getLogger(__name__)
DEFAULT_SETTINGS: dict[str, Any] = {
    "geometry": "980x660",
    "volume": 0.72,
}


class SettingsStore:
    """Хранит настройки в JSON в домашней папке пользователя."""

    def __init__(self) -> None:
        self.directory = Path.home() / ".aurora_audio_player"
        self.file_path = self.directory / "settings.json"

    def load(self) -> dict[str, Any]:
        """Читает настройки; при повреждении файла возвращает значения по умолчанию."""
        settings = DEFAULT_SETTINGS.copy()
        try:
            if not self.file_path.exists():
                return settings
            with self.file_path.open("r", encoding="utf-8") as settings_file:
                loaded = json.load(settings_file)
            if isinstance(loaded, dict):
                geometry = loaded.get("geometry")
                volume = loaded.get("volume")
                if isinstance(geometry, str) and re.fullmatch(
                    r"\d{3,4}x\d{3,4}", geometry
                ):
                    settings["geometry"] = geometry
                if isinstance(volume, (int, float)):
                    settings["volume"] = min(1.0, max(0.0, float(volume)))
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as error:
            LOGGER.warning("Не удалось прочитать настройки: %s", error)
        return settings

    def save(self, settings: dict[str, Any]) -> None:
        """Безопасно сохраняет текущие настройки в JSON."""
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            temporary_path = self.file_path.with_suffix(".tmp")
            with temporary_path.open("w", encoding="utf-8") as settings_file:
                json.dump(settings, settings_file, ensure_ascii=False, indent=4)
            temporary_path.replace(self.file_path)
        except (OSError, TypeError, ValueError) as error:
            raise SettingsError(f"Не удалось сохранить настройки: {error}") from error
