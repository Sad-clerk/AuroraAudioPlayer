"""Точка входа в приложение Aurora Audio Player."""

from __future__ import annotations

import logging
from pathlib import Path

from audio_player.app import AudioPlayerApp


def configure_logging() -> None:
    """Настраивает запись ошибок в пользовательскую папку приложения."""
    log_dir = Path.home() / ".aurora_audio_player"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=log_dir / "application.log",
            level=logging.INFO,
            format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            encoding="utf-8",
        )
    except OSError:
        # Невозможность создать журнал не должна мешать запуску приложения.
        logging.basicConfig(
            level=logging.WARNING,
            format="%(levelname)s | %(name)s | %(message)s",
        )


def main() -> None:
    """Создаёт главное окно и запускает цикл обработки событий Tkinter."""
    configure_logging()
    app = AudioPlayerApp()
    app.run()


if __name__ == "__main__":
    main()
