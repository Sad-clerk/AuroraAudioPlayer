"""Графический интерфейс приложения Aurora Audio Player."""

from __future__ import annotations

import logging
import random
import re
from pathlib import Path
import tkinter as tk
from functools import wraps
from tkinter import filedialog, messagebox, ttk
from collections.abc import Iterable
from typing import Any, Callable

from .exceptions import AudioPlayerError, AudioBackendError, SeekNotSupportedError
from .metadata import SUPPORTED_FORMATS, format_time, load_track
from .models import Track
from .playback import AudioEngine, PlaybackState
from .playlist import Playlist
from .playlist_storage import PlaylistStore
from .settings import SettingsStore

LOGGER = logging.getLogger(__name__)



def handle_ui_errors(function: Callable[..., Any]) -> Callable[..., Any]:
    """Не позволяет исключению из обработчика события закрыть приложение."""

    @wraps(function)
    def wrapper(self: "AudioPlayerApp", *args: Any, **kwargs: Any) -> Any:
        try:
            return function(self, *args, **kwargs)
        except AudioPlayerError as error:
            LOGGER.warning(
                "Ошибка пользовательской операции %s: %s",
                function.__name__,
                error,
            )
            self._show_error(str(error))
        except (OSError, ValueError, TypeError, tk.TclError) as error:
            LOGGER.exception("Ошибка пользовательской операции %s", function.__name__)
            self._show_error(f"Не удалось выполнить операцию.\n{error}")
        except Exception as error:  # Последняя защита от ошибки интерфейса.
            LOGGER.exception("Непредвиденная ошибка в %s", function.__name__)
            self._show_error(
                "Произошла непредвиденная ошибка. Приложение продолжит работу.\n"
                f"Подробности записаны в журнал.\n{error}"
            )
        return None

    return wrapper


class AudioPlayerApp:
    """Главное окно, связывающее интерфейс, плейлист и аудиодвижок."""

    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("Аудиоплеер")
        self.root.minsize(790, 560)
        self.root.resizable(True, True)

        self.settings_store = SettingsStore()
        self.settings = self.settings_store.load()
        self.root.geometry(self.settings.get("geometry", "980x660"))

        self.playlist = Playlist()
        self.playlist_store = PlaylistStore()
        self.playlist_load_warnings: list[str] = []
        try:
            saved_tracks, self.playlist_load_warnings = self.playlist_store.load()
            for saved_track in saved_tracks:
                self.playlist.add(saved_track)
        except AudioPlayerError as error:
            self.playlist_load_warnings.append(str(error))
            LOGGER.warning("Не удалось восстановить плейлист: %s", error)

        self.engine: AudioEngine | None = None
        self.engine_error: str | None = None
        try:
            self.engine = AudioEngine()
            self.engine.set_volume(float(self.settings.get("volume", 0.72)))
        except AudioBackendError as error:
            self.engine_error = str(error)
            LOGGER.warning("Аудиодвижок недоступен: %s", error)

        self.shuffle_enabled = False
        self.repeat_mode = "off"  # off, all или one
        self._is_seeking = False
        self._seek_enabled = False
        self._closing = False

        self.seek_var = tk.DoubleVar(value=0.0)
        self.volume_var = tk.DoubleVar(value=float(self.settings.get("volume", 0.72)))

        self._configure_styles()
        self._create_menu()
        self._build_interface()
        self._refresh_playlist()
        self._bind_shortcuts()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.report_callback_exception = self._report_callback_exception

        if self.engine_error:
            self._set_status(f"Аудиодвижок недоступен: {self.engine_error}")
        elif self.playlist_load_warnings:
            self._set_status(
                f"Плейлист восстановлен частично: пропущено записей "
                f"{len(self.playlist_load_warnings)}"
            )
        elif len(self.playlist):
            self._set_status(
                f"Плейлист восстановлен · композиций: {len(self.playlist)}"
            )
        else:
            self._set_status("Готово к работе · добавьте аудиофайлы в плейлист")

        if self.playlist_load_warnings:
            warning_text = "\n".join(self.playlist_load_warnings[:8])
            if len(self.playlist_load_warnings) > 8:
                warning_text += (
                    f"\n…и ещё {len(self.playlist_load_warnings) - 8} записей."
                )
            self.root.after(
                150,
                lambda: messagebox.showwarning(
                    "Плейлист восстановлен не полностью",
                    "Некоторые записи не удалось загрузить:\n\n" + warning_text,
                    parent=self.root,
                ),
            )

        self._schedule_update()

    def run(self) -> None:
        """Запускает главный цикл обработки событий Tkinter."""
        self.root.mainloop()

    def _configure_styles(self) -> None:
        """Настраивает сдержанное оформление настольного приложения."""
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        self.root.configure(background="#f1f3f7")
        style.configure("TFrame", background="#f1f3f7")
        style.configure(
            "Panel.TFrame",
            background="#ffffff",
        )
        style.configure(
            "TLabel",
            background="#f1f3f7",
            foreground="#202938",
            font=("Segoe UI", 10),
        )
        style.configure(
            "Panel.TLabel",
            background="#ffffff",
            foreground="#202938",
            font=("Segoe UI", 10),
        )
        style.configure(
            "Title.TLabel",
            background="#f1f3f7",
            foreground="#172338",
            font=("Segoe UI", 19, "bold"),
        )
        style.configure(
            "Subtitle.TLabel",
            background="#f1f3f7",
            foreground="#687386",
            font=("Segoe UI", 9),
        )
        style.configure(
            "Section.TLabel",
            background="#ffffff",
            foreground="#26344a",
            font=("Segoe UI", 11, "bold"),
        )
        style.configure(
            "Muted.Panel.TLabel",
            background="#ffffff",
            foreground="#758196",
            font=("Segoe UI", 9),
        )
        style.configure(
            "TLabelframe",
            background="#ffffff",
            bordercolor="#dce2eb",
            relief="solid",
            borderwidth=1,
        )
        style.configure(
            "TLabelframe.Label",
            background="#ffffff",
            foreground="#26344a",
            font=("Segoe UI", 10, "bold"),
        )
        style.configure(
            "TButton",
            background="#e8edf5",
            foreground="#26344a",
            bordercolor="#d5dce7",
            padding=(12, 7),
            font=("Segoe UI", 9),
        )
        style.map(
            "TButton",
            background=[("active", "#dce5f2"), ("pressed", "#d2dced")],
            foreground=[("disabled", "#9aa4b2")],
        )
        style.configure(
            "Accent.TButton",
            background="#315fc4",
            foreground="#ffffff",
            bordercolor="#315fc4",
            padding=(17, 8),
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Accent.TButton",
            background=[("active", "#274fa8"), ("pressed", "#21458f")],
            foreground=[("disabled", "#e5eaf3")],
        )
        style.configure(
            "Treeview",
            background="#ffffff",
            fieldbackground="#ffffff",
            foreground="#293548",
            rowheight=30,
            bordercolor="#e0e5ed",
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background="#edf1f7",
            foreground="#4a586d",
            relief="flat",
            padding=(8, 8),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Treeview",
            background=[("selected", "#dce8ff")],
            foreground=[("selected", "#1e3d78")],
        )
        style.configure(
            "Horizontal.TScale",
            background="#ffffff",
            troughcolor="#dce3ef",
            sliderthickness=14,
        )

    def _create_menu(self) -> None:
        """Создаёт главное меню приложения."""
        menu_bar = tk.Menu(self.root, tearoff=False)

        file_menu = tk.Menu(menu_bar, tearoff=False)
        file_menu.add_command(
            label="Добавить аудиофайлы…",
            command=self.add_files,
            accelerator="Ctrl+O",
        )
        file_menu.add_command(
            label="Добавить папку…",
            command=self.add_folder,
            accelerator="Ctrl+Shift+O",
        )
        file_menu.add_separator()
        file_menu.add_command(
            label="Удалить выбранный трек",
            command=self.remove_selected,
            accelerator="Delete",
        )
        file_menu.add_command(label="Очистить плейлист", command=self.clear_playlist)
        file_menu.add_separator()
        file_menu.add_command(
            label="Выход", command=self._on_close, accelerator="Alt+F4"
        )
        menu_bar.add_cascade(label="Файл", menu=file_menu)

        playback_menu = tk.Menu(menu_bar, tearoff=False)
        playback_menu.add_command(
            label="Воспроизвести / пауза",
            command=self.toggle_play_pause,
            accelerator="Space",
        )
        playback_menu.add_command(label="Остановить", command=self.stop_playback)
        playback_menu.add_separator()
        playback_menu.add_command(label="Предыдущий трек", command=self.previous_track)
        playback_menu.add_command(label="Следующий трек", command=self.next_track)
        menu_bar.add_cascade(label="Воспроизведение", menu=playback_menu)

        view_menu = tk.Menu(menu_bar, tearoff=False)
        size_menu = tk.Menu(view_menu, tearoff=False)
        for label, geometry in (
            ("Компактное (820 × 580)", "820x580"),
            ("Обычное (980 × 660)", "980x660"),
            ("Большое (1180 × 780)", "1180x780"),
        ):
            size_menu.add_command(
                label=label,
                command=lambda value=geometry: self._set_window_size(value),
            )
        view_menu.add_cascade(label="Размер окна", menu=size_menu)
        view_menu.add_command(label="Развернуть окно", command=self._maximize_window)
        menu_bar.add_cascade(label="Вид", menu=view_menu)

        help_menu = tk.Menu(menu_bar, tearoff=False)
        help_menu.add_command(label="О программе", command=self.show_about)
        menu_bar.add_cascade(label="Справка", menu=help_menu)

        self.root.configure(menu=menu_bar)

    def _build_interface(self) -> None:
        """Создаёт компактный, но полноценный интерфейс настольного плеера."""
        main = ttk.Frame(self.root, padding=(18, 14, 18, 12))
        main.grid(row=0, column=0, sticky="nsew")
        self.root.rowconfigure(0, weight=1)
        self.root.columnconfigure(0, weight=1)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)

        header = ttk.Frame(main)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        header.columnconfigure(0, weight=1)
        heading = ttk.Frame(header)
        heading.grid(row=0, column=0, sticky="w")
        ttk.Label(heading, text="Aurora Player", style="Title.TLabel").pack(
            anchor="w"
        )
        ttk.Label(
            heading,
            text="Настольный аудиоплеер",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(1, 0))

        toolbar = ttk.Frame(header)
        toolbar.grid(row=0, column=1, sticky="e", padx=(12, 0), pady=(6, 0))
        ttk.Button(
            toolbar,
            text="＋  Добавить файлы",
            command=self.add_files,
        ).pack(side="left", padx=(0, 7))
        ttk.Button(
            toolbar,
            text="Добавить папку",
            command=self.add_folder,
        ).pack(side="left")

        content = ttk.Frame(main)
        content.grid(row=1, column=0, sticky="nsew")
        content.columnconfigure(0, weight=3, uniform="content")
        content.columnconfigure(1, weight=2, uniform="content")
        content.rowconfigure(0, weight=1)

        playlist_panel = ttk.Frame(content, style="Panel.TFrame", padding=12)
        playlist_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        playlist_panel.columnconfigure(0, weight=1)
        playlist_panel.rowconfigure(1, weight=1)

        playlist_header = ttk.Frame(playlist_panel, style="Panel.TFrame")
        playlist_header.grid(row=0, column=0, sticky="ew", pady=(0, 9))
        playlist_header.columnconfigure(0, weight=1)
        ttk.Label(
            playlist_header,
            text="Плейлист",
            style="Section.TLabel",
        ).grid(row=0, column=0, sticky="w")
        self.track_count_label = ttk.Label(
            playlist_header,
            text="0 треков",
            style="Muted.Panel.TLabel",
        )
        self.track_count_label.grid(row=0, column=1, sticky="e")

        table_frame = ttk.Frame(playlist_panel, style="Panel.TFrame")
        table_frame.grid(row=1, column=0, sticky="nsew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        self.track_tree = ttk.Treeview(
            table_frame,
            columns=("title", "artist", "duration"),
            show="headings",
            selectmode="browse",
        )
        self.track_tree.heading("title", text="Название", anchor="w")
        self.track_tree.heading("artist", text="Исполнитель", anchor="w")
        self.track_tree.heading("duration", text="Время", anchor="center")
        self.track_tree.column("title", width=210, minwidth=120, stretch=True)
        self.track_tree.column("artist", width=165, minwidth=100, stretch=True)
        self.track_tree.column(
            "duration", width=72, minwidth=65, stretch=False, anchor="center"
        )
        self.track_tree.tag_configure(
            "current", background="#edf3ff", foreground="#234b91"
        )
        self.track_tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(
            table_frame,
            orient="vertical",
            command=self.track_tree.yview,
        )
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.track_tree.configure(yscrollcommand=scrollbar.set)
        self.track_tree.bind("<Double-1>", self._on_track_double_click)
        self.track_tree.bind("<Delete>", self._on_delete_key)

        playlist_actions = ttk.Frame(playlist_panel, style="Panel.TFrame")
        playlist_actions.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        ttk.Button(
            playlist_actions,
            text="Удалить",
            command=self.remove_selected,
        ).pack(side="left")
        ttk.Button(
            playlist_actions,
            text="Очистить плейлист",
            command=self.clear_playlist,
        ).pack(side="right")

        details_panel = ttk.Frame(content, style="Panel.TFrame", padding=14)
        details_panel.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        details_panel.columnconfigure(0, weight=1)
        ttk.Label(
            details_panel,
            text="Сейчас играет",
            style="Section.TLabel",
        ).grid(row=0, column=0, sticky="w")

        self.cover_canvas = tk.Canvas(
            details_panel,
            width=184,
            height=184,
            background="#243b63",
            highlightthickness=0,
            borderwidth=0,
        )
        self.cover_canvas.grid(row=1, column=0, pady=(15, 13))
        self.cover_canvas.create_oval(
            18, 18, 166, 166,
            fill="#2d4b7b",
            outline="#496796",
            width=2,
        )
        self.cover_canvas.create_oval(
            51, 51, 133, 133,
            fill="#35598e",
            outline="#6f89b3",
            width=1,
        )
        self.cover_canvas.create_text(
            92, 91,
            text="♫",
            fill="#ffffff",
            font=("Segoe UI Symbol", 49),
        )

        self.current_title = ttk.Label(
            details_panel,
            text="Ничего не воспроизводится",
            style="Section.TLabel",
            wraplength=290,
            justify="center",
        )
        self.current_title.grid(row=2, column=0, sticky="ew")
        self.current_artist = ttk.Label(
            details_panel,
            text="Выберите композицию из плейлиста",
            style="Muted.Panel.TLabel",
            wraplength=290,
            justify="center",
        )
        self.current_artist.grid(row=3, column=0, sticky="ew", pady=(4, 0))
        ttk.Separator(details_panel).grid(
            row=4, column=0, sticky="ew", pady=13
        )
        self.track_format = ttk.Label(
            details_panel,
            text="Поддерживаемые форматы: MP3 · WAV · OGG",
            style="Muted.Panel.TLabel",
            justify="center",
            wraplength=290,
        )
        self.track_format.grid(row=5, column=0, sticky="ew")

        player_panel = ttk.Frame(main, style="Panel.TFrame", padding=(14, 10))
        player_panel.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        player_panel.columnconfigure(1, weight=1)

        transport = ttk.Frame(player_panel, style="Panel.TFrame")
        transport.grid(row=0, column=0, columnspan=3, pady=(0, 8))
        ttk.Button(
            transport,
            text="Предыдущий",
            command=self.previous_track,
        ).pack(side="left", padx=3)
        self.play_button = ttk.Button(
            transport,
            text="▶  Воспроизвести",
            command=self.toggle_play_pause,
            style="Accent.TButton",
        )
        self.play_button.pack(side="left", padx=4)
        ttk.Button(
            transport,
            text="Стоп",
            command=self.stop_playback,
        ).pack(side="left", padx=3)
        ttk.Button(
            transport,
            text="Следующий",
            command=self.next_track,
        ).pack(side="left", padx=3)
        self.shuffle_button = ttk.Button(
            transport,
            text="Перемешать: выкл.",
            command=self.toggle_shuffle,
        )
        self.shuffle_button.pack(side="left", padx=(12, 3))
        self.repeat_button = ttk.Button(
            transport,
            text="Повтор: выкл.",
            command=self.cycle_repeat,
        )
        self.repeat_button.pack(side="left", padx=3)

        self.elapsed_label = ttk.Label(
            player_panel, text="00:00", width=6, style="Muted.Panel.TLabel"
        )
        self.elapsed_label.grid(row=1, column=0, sticky="w")
        self.seek_scale = ttk.Scale(
            player_panel,
            from_=0,
            to=100,
            orient="horizontal",
            variable=self.seek_var,
            command=self._on_seek_change,
            state="disabled",
        )
        self.seek_scale.grid(row=1, column=1, sticky="ew", padx=9)
        self.seek_scale.bind("<ButtonPress-1>", self._start_seeking)
        self.seek_scale.bind("<ButtonRelease-1>", self._commit_seek)
        self.total_label = ttk.Label(
            player_panel,
            text="--:--",
            width=6,
            anchor="e",
            style="Muted.Panel.TLabel",
        )
        self.total_label.grid(row=1, column=2, sticky="e")

        ttk.Label(
            player_panel,
            text="Громкость",
            style="Muted.Panel.TLabel",
        ).grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.volume_scale = ttk.Scale(
            player_panel,
            from_=0,
            to=1,
            orient="horizontal",
            variable=self.volume_var,
            command=self._on_volume_change,
        )
        self.volume_scale.grid(row=2, column=1, sticky="ew", padx=9, pady=(8, 0))
        self.volume_label = ttk.Label(
            player_panel,
            text=f"{int(self.volume_var.get() * 100)}%",
            width=6,
            anchor="e",
            style="Muted.Panel.TLabel",
        )
        self.volume_label.grid(row=2, column=2, sticky="e", pady=(8, 0))

        self.status_label = ttk.Label(
            main,
            text="",
            style="Subtitle.TLabel",
            anchor="w",
        )
        self.status_label.grid(row=3, column=0, sticky="ew", pady=(8, 0))

    def _bind_shortcuts(self) -> None:
        """Назначает клавиатурные сокращения."""
        self.root.bind("<Control-o>", lambda _event: self.add_files())
        self.root.bind("<Control-Shift-O>", lambda _event: self.add_folder())
        self.root.bind("<space>", lambda _event: self.toggle_play_pause())
        self.root.bind("<Delete>", lambda _event: self.remove_selected())

    def _set_status(self, message: str) -> None:
        if hasattr(self, "status_label"):
            self.status_label.configure(text=message)

    def _show_error(self, message: str) -> None:
        """Показывает ошибку пользователю, не завершая приложение."""
        try:
            messagebox.showerror("Ошибка", message, parent=self.root)
        except tk.TclError:
            LOGGER.error("Не удалось отобразить окно ошибки: %s", message)

    def _report_callback_exception(self, exception_type: type[BaseException],
                                   exception: BaseException, traceback: Any) -> None:
        """Перехватывает исключения Tkinter, возникшие вне декорированных методов."""
        LOGGER.error(
            "Ошибка callback Tkinter",
            exc_info=(exception_type, exception, traceback),
        )
        self._show_error(
            "При обработке действия произошла ошибка. Приложение продолжит работу.\n"
            f"{exception}"
        )

    @handle_ui_errors
    def add_files(self) -> None:
        """Открывает диалог выбора одного или нескольких аудиофайлов."""
        file_paths = filedialog.askopenfilenames(
            parent=self.root,
            title="Добавить аудиофайлы",
            filetypes=(
                ("Аудиофайлы", "*.mp3 *.wav *.ogg"),
                ("MP3", "*.mp3"),
                ("WAV", "*.wav"),
                ("OGG", "*.ogg"),
                ("Все файлы", "*.*"),
            ),
        )
        if file_paths:
            self._add_paths(file_paths)

    @handle_ui_errors
    def add_folder(self) -> None:
        """Рекурсивно добавляет поддерживаемые файлы из выбранной папки."""
        folder = filedialog.askdirectory(
            parent=self.root, title="Выберите папку с музыкой"
        )
        if not folder:
            return

        supported_paths = sorted(
            path for path in Path(folder).rglob("*")
            if path.is_file() and path.suffix.lower() in SUPPORTED_FORMATS
        )
        if not supported_paths:
            self._set_status("В выбранной папке не найдено файлов MP3, WAV или OGG")
            messagebox.showinfo(
                "Папка не содержит аудио", 
                (
                    "В выбранной папке и её подпапках не найдено "
                    "поддерживаемых аудиофайлов."
                ),
                parent=self.root,
            )
            return
        self._add_paths(supported_paths)

    def _add_paths(self, paths: Iterable[str | Path]) -> None:
        """Добавляет набор файлов, пропуская дубликаты и повреждённые файлы."""
        added = 0
        duplicates = 0
        errors: list[str] = []

        for path in paths:
            try:
                track = load_track(path)
                if self.playlist.add(track):
                    added += 1
                else:
                    duplicates += 1
            except AudioPlayerError as error:
                errors.append(f"{getattr(path, 'name', path)}: {error}")
            except (OSError, ValueError, TypeError) as error:
                errors.append(f"{path}: {error}")
                LOGGER.exception("Не удалось добавить аудиофайл %s", path)

        self._refresh_playlist()
        summary = f"Добавлено: {added} · дубликатов пропущено: {duplicates}"
        if errors:
            summary += f" · ошибок: {len(errors)}"
            LOGGER.warning("Ошибки при добавлении файлов: %s", " | ".join(errors))
        self._set_status(summary)

        if errors:
            preview = "\n".join(errors[:5])
            if len(errors) > 5:
                preview += (
                    f"\n…и ещё {len(errors) - 5} файл(ов). "
                    "Подробности в журнале."
                )
            messagebox.showwarning(
                "Некоторые файлы не добавлены",
                f"Успешно добавлено файлов: {added}.\n\n{preview}",
                parent=self.root,
            )

    def _refresh_playlist(self) -> None:
        """Обновляет таблицу плейлиста и выделение текущего трека."""
        for item in self.track_tree.get_children():
            self.track_tree.delete(item)

        for index, track in enumerate(self.playlist):
            tags = ("current",) if index == self.playlist.current_index else ()
            self.track_tree.insert(
                "", "end", iid=str(index),
                values=(track.title, track.artist, format_time(track.duration)),
                tags=tags,
            )

        count = len(self.playlist)
        if 11 <= count % 100 <= 14 or count % 10 in (0, 5, 6, 7, 8, 9):
            suffix = "треков"
        elif count % 10 == 1:
            suffix = "трек"
        else:
            suffix = "трека"
        self.track_count_label.configure(text=f"{count} {suffix}")

    def _selected_index(self) -> int | None:
        selection = self.track_tree.selection()
        if not selection:
            return None
        try:
            return int(selection[0])
        except (ValueError, IndexError):
            return None

    @handle_ui_errors
    def remove_selected(self) -> None:
        """Удаляет выбранную композицию из плейлиста."""
        index = self._selected_index()
        if index is None:
            self._set_status("Сначала выберите трек, который нужно удалить")
            return

        if index == self.playlist.current_index and self.engine:
            self.engine.stop()
            self._reset_current_track()

        removed = self.playlist.remove(index)
        self._refresh_playlist()
        self._set_status(f"Удалён трек: {removed.title}")

    @handle_ui_errors
    def clear_playlist(self) -> None:
        """Очищает плейлист после подтверждения пользователя."""
        if not len(self.playlist):
            return
        confirmed = messagebox.askyesno(
            "Очистить плейлист", "Удалить все треки из плейлиста?", parent=self.root,
        )
        if not confirmed:
            return
        if self.engine:
            self.engine.stop()
        self.playlist.clear()
        self._reset_current_track()
        self._refresh_playlist()
        self._set_status("Плейлист очищен")

    def _on_track_double_click(self, _event: tk.Event) -> None:
        self.play_selected()

    def _on_delete_key(self, _event: tk.Event) -> str:
        self.remove_selected()
        return "break"

    @handle_ui_errors
    def play_selected(self) -> None:
        """Воспроизводит выделенный трек или текущую композицию."""
        index = self._selected_index()
        if index is None:
            index = self.playlist.current_index
        if index is None and len(self.playlist):
            index = 0
        if index is None:
            self._set_status("Плейлист пуст. Добавьте аудиофайлы для воспроизведения.")
            return
        self._play_index(index)

    def _play_index(self, index: int) -> None:
        track = self.playlist.set_current(index)
        if self.engine is None:
            self._refresh_playlist()
            self._update_current_track(track)
            self._show_error(self.engine_error or "Аудиодвижок недоступен.")
            return

        try:
            self.engine.play(track)
        except AudioPlayerError:
            self._refresh_playlist()
            self._update_current_track(track)
            self.play_button.configure(text="▶  Воспроизвести")
            raise
        self._refresh_playlist()
        self._update_current_track(track)
        self.play_button.configure(text="Ⅱ  Пауза")
        self._set_status(f"Сейчас играет: {track.title} — {track.artist}")
        self._sync_progress()

    def _update_current_track(self, track: Track) -> None:
        self.current_title.configure(text=track.title)
        self.current_artist.configure(text=track.artist)
        self.track_format.configure(
            text=(
                f"ФОРМАТ {track.extension[1:].upper()} · "
                f"{format_time(track.duration)}"
            )
        )
        self._seek_enabled = bool(
            self.engine and self.engine.is_seek_supported and track.duration
        )
        self.seek_scale.configure(
            to=max(float(track.duration or 1), 1.0),
            state="normal" if self._seek_enabled else "disabled",
        )
        self.total_label.configure(text=format_time(track.duration))
        self.seek_var.set(0)
        self.elapsed_label.configure(text="00:00")

    def _reset_current_track(self) -> None:
        self.current_title.configure(text="Ничего не воспроизводится")
        self.current_artist.configure(text="Выберите композицию из плейлиста")
        self.track_format.configure(text="MP3 · WAV · OGG")
        self.elapsed_label.configure(text="00:00")
        self.total_label.configure(text="--:--")
        self.seek_var.set(0)
        self._seek_enabled = False
        self.seek_scale.configure(from_=0, to=100, state="disabled")
        self.play_button.configure(text="▶  Воспроизвести")

    @handle_ui_errors
    def toggle_play_pause(self) -> None:
        """Переключает воспроизведение и паузу."""
        if self.engine is None:
            self._show_error(self.engine_error or "Аудиодвижок недоступен.")
            return
        if self.engine.state is PlaybackState.PLAYING:
            self.engine.pause()
            self.play_button.configure(text="▶  Продолжить")
            self._set_status("Воспроизведение приостановлено")
            return
        if self.engine.state is PlaybackState.PAUSED:
            self.engine.resume()
            self.play_button.configure(text="Ⅱ  Пауза")
            self._set_status("Воспроизведение продолжено")
            return
        self.play_selected()

    @handle_ui_errors
    def stop_playback(self) -> None:
        """Останавливает текущий аудиотрек."""
        if self.engine:
            self.engine.stop()
        self.play_button.configure(text="▶  Воспроизвести")
        self.seek_var.set(0)
        self.elapsed_label.configure(text="00:00")
        self._set_status("Воспроизведение остановлено")

    def _choose_next_index(self, manual: bool) -> int | None:
        count = len(self.playlist)
        current = self.playlist.current_index
        if count == 0 or current is None:
            return 0 if count else None

        if self.shuffle_enabled and count > 1:
            candidates = [index for index in range(count) if index != current]
            return random.choice(candidates)

        next_index = current + 1
        if next_index < count:
            return next_index
        if manual or self.repeat_mode == "all":
            return 0
        return None

    @handle_ui_errors
    def next_track(self) -> None:
        """Переходит к следующей композиции."""
        index = self._choose_next_index(manual=True)
        if index is not None:
            self._play_index(index)

    @handle_ui_errors
    def previous_track(self) -> None:
        """Возвращает начало текущего трека или включает предыдущий."""
        if not len(self.playlist):
            return
        if self.engine and self.engine.position > 3:
            current = self.playlist.current_index
            if current is not None:
                self._play_index(current)
            return

        current = self.playlist.current_index
        if current is None:
            self._play_index(0)
            return
        previous_index = current - 1 if current > 0 else len(self.playlist) - 1
        self._play_index(previous_index)

    def _advance_after_end(self) -> None:
        """Реализует автоматический переход после окончания композиции."""
        if self.engine is None:
            return
        current = self.playlist.current_index
        if current is None:
            return

        if self.repeat_mode == "one":
            self._play_index(current)
            return

        next_index = self._choose_next_index(manual=False)
        if next_index is None:
            self.engine.stop()
            self.play_button.configure(text="▶  Воспроизвести")
            self.seek_var.set(0)
            self.elapsed_label.configure(text="00:00")
            self._set_status("Плейлист завершён")
            return
        self._play_index(next_index)

    @handle_ui_errors
    def toggle_shuffle(self) -> None:
        """Включает или выключает случайный порядок воспроизведения."""
        self.shuffle_enabled = not self.shuffle_enabled
        state = "вкл." if self.shuffle_enabled else "выкл."
        self.shuffle_button.configure(text=f"Случайно: {state}")
        self._set_status(f"Случайный порядок {state}")

    @handle_ui_errors
    def cycle_repeat(self) -> None:
        """Переключает режим повтора: выключен, весь плейлист, один трек."""
        modes = ("off", "all", "one")
        self.repeat_mode = modes[(modes.index(self.repeat_mode) + 1) % len(modes)]
        labels = {"off": "выкл.", "all": "всё", "one": "трек"}
        self.repeat_button.configure(text=f"Повтор: {labels[self.repeat_mode]}")
        self._set_status(f"Режим повтора: {labels[self.repeat_mode]}")

    def _start_seeking(self, _event: tk.Event) -> None:
        """Отмечает начало перемещения стандартного ползунка перемотки."""
        if self._seek_enabled:
            self._is_seeking = True

    def _on_seek_change(self, value: str) -> None:
        """Показывает выбранное время во время перемещения ползунка."""
        try:
            self.seek_var.set(float(value))
            self.elapsed_label.configure(text=format_time(self.seek_var.get()))
        except (ValueError, tk.TclError):
            LOGGER.debug("Некорректное значение ползунка перемотки: %s", value)

    def _commit_seek(self, _event: tk.Event | None = None) -> None:
        """Применяет позицию воспроизведения после отпускания ползунка."""
        if not self._is_seeking:
            return
        self._is_seeking = False
        if not self.engine or self.playlist.current_index is None:
            return
        try:
            self.engine.seek(self.seek_var.get())
        except SeekNotSupportedError as error:
            self._set_status(str(error))
            self._sync_progress()
        except AudioPlayerError as error:
            self._show_error(str(error))

    def _on_volume_change(self, value: str) -> None:
        """Применяет громкость, выбранную стандартным ползунком ttk.Scale."""
        try:
            volume = min(1.0, max(0.0, float(value)))
            self.volume_var.set(volume)
            self.volume_label.configure(text=f"{int(volume * 100)}%")
            if self.engine:
                self.engine.set_volume(volume)
        except (ValueError, tk.TclError, AudioPlayerError) as error:
            LOGGER.warning("Не удалось изменить громкость: %s", error)

    def _sync_progress(self) -> None:
        """Обновляет позицию воспроизведения и подписи времени."""
        index = self.playlist.current_index
        if index is None or self.engine is None or self._is_seeking:
            return
        track = self.playlist.get(index)
        position = self.engine.position
        if track.duration is not None:
            position = min(position, track.duration)
        self.seek_var.set(position)
        self.elapsed_label.configure(text=format_time(position))
        self.total_label.configure(text=format_time(track.duration))

    def _schedule_update(self) -> None:
        """Периодически обновляет время и обнаруживает окончание трека."""
        if self._closing:
            return
        try:
            if self.engine:
                self._sync_progress()
                if self.engine.has_finished():
                    self._advance_after_end()
        except Exception:
            LOGGER.exception("Ошибка фонового обновления интерфейса")
        finally:
            if not self._closing:
                self.root.after(250, self._schedule_update)

    def _set_window_size(self, geometry: str) -> None:
        self.root.state("normal")
        self.root.geometry(geometry)

    def _maximize_window(self) -> None:
        try:
            self.root.state("zoomed")
        except tk.TclError:
            self.root.geometry("1180x780")

    @handle_ui_errors
    def show_about(self) -> None:
        """Отображает сведения о программе."""
        messagebox.showinfo(
            "О программе",
            "Аудиоплеер 1.0\n\n"
            "Настольный аудиоплеер на Python и Tkinter.\n"
            "Воспроизведение: Pygame Mixer.\n"
            "Поддерживаемые форматы: MP3, WAV, OGG.\n\n"
            "Добавляйте файлы или папки, формируйте плейлист "
            "и управляйте воспроизведением в одном окне.",
            parent=self.root,
        )

    def _on_close(self) -> None:
        """Сохраняет настройки и плейлист, затем корректно завершает работу."""
        if self._closing:
            return
        self._closing = True
        save_errors: list[str] = []

        try:
            geometry_match = re.match(r"^(\d+x\d+)", self.root.geometry())
            geometry = geometry_match.group(1) if geometry_match else "980x660"
            volume = self.engine.volume if self.engine else float(self.volume_var.get())
            self.settings_store.save({"geometry": geometry, "volume": volume})
        except AudioPlayerError as error:
            LOGGER.warning("Не удалось сохранить настройки при закрытии: %s", error)
            save_errors.append(f"Настройки: {error}")

        try:
            self.playlist_store.save(self.playlist.tracks)
        except AudioPlayerError as error:
            LOGGER.warning("Не удалось сохранить плейлист при закрытии: %s", error)
            save_errors.append(f"Плейлист: {error}")

        if save_errors:
            try:
                messagebox.showwarning(
                    "Не все данные сохранены",
                    "При завершении работы возникли ошибки:\n\n"
                    + "\n".join(save_errors),
                    parent=self.root,
                )
            except tk.TclError:
                LOGGER.warning("Не удалось показать сообщение об ошибке сохранения")

        try:
            if self.engine:
                self.engine.close()
        finally:
            self.root.destroy()

