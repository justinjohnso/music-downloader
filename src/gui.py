from __future__ import annotations

import asyncio
import contextlib
import sys
from pathlib import Path
from typing import Any

import tomlkit
from PyQt6.QtCore import QPointF, QRectF, QThread, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QProxyStyle,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .config import (
    _secure_write,
    load_config_with_path,
    _get_mdl_config_path,
    _write_or_update_config,
    _validate_deezer_arl,
)
from .workflow import run_queue
from .search import search_track_candidates, format_track_candidate
from .soundcloud import is_soundcloud_link, get_soundcloud_tracks_Async
from .spotify import is_spotify_link, get_spotify_tracks

# Mirrored 1:1 from Figma "MDL Tokens" (file QqitVF3gDUDHr2PapvKgPT) and DESIGN.md.
TOKENS = {
    "bg_canvas": "#0F1115",
    "bg_surface": "#161920",
    "bg_surface_alt": "#1C2029",
    "bg_surface_hover": "#232834",
    "bg_input": "#12151B",
    "bg_selected": "#19323C",
    "border_subtle": "#262B36",
    "border_strong": "#5D687E",
    "border_focus": "#22D3EE",
    "text_primary": "#F3F5F8",
    "text_secondary": "#A6B0C0",
    "text_muted": "#8C96A8",
    "text_on_accent": "#081014",
    "accent_primary": "#22D3EE",
    "accent_hover": "#38BDF8",
    "accent_pressed": "#0891B2",
    "success_bg": "#132A22",
    "success_fg": "#4ADE80",
    "warning_bg": "#2D2414",
    "warning_fg": "#FBBF24",
    "danger_bg": "#2E161B",
    "danger_fg": "#F87171",
    "info_bg": "#152536",
    "info_fg": "#60A5FA",
}

CORE_CONFIG_SECTIONS = (
    "deezer",
    "soundcloud",
    "downloads",
    "spotify",
    "conversion",
    "database",
)

STATUS_COLORS = {
    "downloaded": TOKENS["success_fg"],
    "running": TOKENS["info_fg"],
    "pending": TOKENS["warning_fg"],
    "skipped": TOKENS["text_secondary"],
    "failed": TOKENS["danger_fg"],
    "cancelled": TOKENS["danger_fg"],
}

APP_STYLESHEET = f"""
QWidget {{
    background-color: {TOKENS["bg_canvas"]};
    color: {TOKENS["text_primary"]};
    font-family: "Inter", "Segoe UI", "SF Pro Text", "Noto Sans", sans-serif;
    font-size: 13px;
}}
QDialog {{
    background-color: {TOKENS["bg_canvas"]};
}}
QFrame#headerBar {{
    background-color: {TOKENS["bg_surface"]};
    border-bottom: 1px solid {TOKENS["border_subtle"]};
}}
QFrame#headerBar QLabel {{
    background: transparent;
}}
QLabel#appTitle {{
    font-size: 16px;
    font-weight: 600;
    color: {TOKENS["text_primary"]};
}}
QLabel#versionBadge {{
    background-color: {TOKENS["bg_surface_alt"]};
    color: {TOKENS["text_secondary"]};
    border: 1px solid {TOKENS["border_subtle"]};
    border-radius: 10px;
    padding: 2px 8px;
    font-family: "JetBrains Mono", "SF Mono", "DejaVu Sans Mono", monospace;
    font-size: 11px;
}}
QFrame#engineChip {{
    background-color: {TOKENS["bg_input"]};
    border: 1px solid {TOKENS["border_subtle"]};
    border-radius: 6px;
}}
QLabel#engineLabel {{
    background: transparent;
    color: {TOKENS["text_secondary"]};
    font-family: "JetBrains Mono", "SF Mono", "DejaVu Sans Mono", monospace;
    font-size: 11px;
}}
QLabel#sectionEyebrow {{
    background: transparent;
    color: {TOKENS["text_muted"]};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.5px;
}}
QLabel#mutedCaption {{
    background: transparent;
    color: {TOKENS["text_muted"]};
    font-size: 12px;
}}
QLabel#monoPath {{
    background: transparent;
    color: {TOKENS["text_secondary"]};
    font-family: "JetBrains Mono", "SF Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
}}
QLabel#configStatus {{
    background: transparent;
    color: {TOKENS["success_fg"]};
    font-size: 12px;
}}
QLabel#configStatus[error="true"] {{
    color: {TOKENS["danger_fg"]};
}}
QTabWidget::pane {{
    border: none;
    border-top: 1px solid {TOKENS["border_subtle"]};
    background-color: {TOKENS["bg_canvas"]};
}}
QTabBar {{
    background-color: {TOKENS["bg_canvas"]};
}}
QTabBar::tab {{
    background: transparent;
    color: {TOKENS["text_muted"]};
    padding: 10px 18px;
    margin-right: 4px;
    font-size: 13px;
    font-weight: 500;
    border: none;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:hover {{
    color: {TOKENS["text_primary"]};
}}
QTabBar::tab:selected {{
    color: {TOKENS["text_primary"]};
    font-weight: 600;
    border-bottom: 2px solid {TOKENS["accent_primary"]};
}}
QLineEdit, QSpinBox {{
    background-color: {TOKENS["bg_input"]};
    color: {TOKENS["text_primary"]};
    border: 1px solid {TOKENS["border_strong"]};
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: {TOKENS["bg_selected"]};
    selection-color: {TOKENS["text_primary"]};
}}
QLineEdit:focus, QSpinBox:focus {{
    border: 1px solid {TOKENS["border_focus"]};
}}
QSpinBox {{
    font-family: "JetBrains Mono", "SF Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
}}
QPushButton {{
    background-color: {TOKENS["bg_surface_hover"]};
    color: {TOKENS["text_primary"]};
    border: 1px solid {TOKENS["border_strong"]};
    border-radius: 6px;
    padding: 7px 14px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton:hover {{
    background-color: {TOKENS["bg_surface_alt"]};
    border-color: {TOKENS["text_secondary"]};
}}
QPushButton:focus {{
    border: 1px solid {TOKENS["border_focus"]};
}}
QPushButton:disabled {{
    background-color: {TOKENS["bg_surface"]};
    color: {TOKENS["text_muted"]};
    border-color: {TOKENS["border_subtle"]};
}}
QPushButton[variant="primary"] {{
    background-color: {TOKENS["accent_primary"]};
    color: {TOKENS["text_on_accent"]};
    border: 1px solid {TOKENS["accent_primary"]};
    font-weight: 600;
}}
QPushButton[variant="primary"]:hover {{
    background-color: {TOKENS["accent_hover"]};
    border-color: {TOKENS["accent_hover"]};
}}
QPushButton[variant="primary"]:pressed {{
    background-color: {TOKENS["accent_pressed"]};
    border-color: {TOKENS["accent_pressed"]};
    color: {TOKENS["text_on_accent"]};
}}
QPushButton[variant="primary"]:disabled {{
    background-color: {TOKENS["bg_surface_alt"]};
    color: {TOKENS["text_muted"]};
    border-color: {TOKENS["border_subtle"]};
}}
QPushButton[variant="destructive"] {{
    background-color: {TOKENS["danger_bg"]};
    color: {TOKENS["danger_fg"]};
    border: 1px solid {TOKENS["danger_fg"]};
}}
QPushButton[variant="destructive"]:hover {{
    background-color: #3D1C22;
}}
QPushButton[variant="ghost"] {{
    background-color: {TOKENS["bg_surface"]};
    color: {TOKENS["text_secondary"]};
    border: 1px solid {TOKENS["border_subtle"]};
    padding: 5px 10px;
}}
QPushButton[variant="ghost"]:hover {{
    background-color: {TOKENS["bg_surface_hover"]};
    color: {TOKENS["text_primary"]};
}}
QPushButton#collapseToggle {{
    background-color: {TOKENS["bg_surface"]};
    color: {TOKENS["text_secondary"]};
    border: 1px solid {TOKENS["border_subtle"]};
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
}}
QPushButton#collapseToggle:hover {{
    background-color: {TOKENS["bg_surface_hover"]};
    color: {TOKENS["text_primary"]};
}}
QCheckBox {{
    background: transparent;
    color: {TOKENS["text_secondary"]};
    spacing: 8px;
    font-size: 12px;
}}
QCheckBox:checked {{
    color: {TOKENS["text_primary"]};
}}
QTreeWidget, QTableWidget {{
    background-color: {TOKENS["bg_surface"]};
    alternate-background-color: {TOKENS["bg_surface_alt"]};
    color: {TOKENS["text_primary"]};
    border: 1px solid {TOKENS["border_subtle"]};
    border-radius: 8px;
    gridline-color: {TOKENS["border_subtle"]};
    outline: none;
}}
QTreeWidget::item, QTableWidget::item {{
    padding: 5px 8px;
}}
QTreeWidget::item:hover, QTableWidget::item:hover,
QTreeWidget::branch:hover {{
    background-color: {TOKENS["bg_surface_hover"]};
}}
QTreeWidget::item:selected, QTableWidget::item:selected,
QTreeWidget::branch:selected {{
    background-color: {TOKENS["bg_selected"]};
}}
QTreeWidget:focus, QTableWidget:focus {{
    border: 1px solid {TOKENS["border_focus"]};
}}
QHeaderView::section {{
    background-color: {TOKENS["bg_input"]};
    color: {TOKENS["text_muted"]};
    border: none;
    border-bottom: 1px solid {TOKENS["border_subtle"]};
    padding: 7px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QTableCornerButton::section {{
    background-color: {TOKENS["bg_input"]};
    border: none;
}}
QFrame#logDrawer {{
    background-color: {TOKENS["bg_input"]};
    border: 1px solid {TOKENS["border_subtle"]};
    border-radius: 8px;
}}
QTextEdit#activityLog {{
    background-color: {TOKENS["bg_input"]};
    color: {TOKENS["text_secondary"]};
    border: none;
    font-family: "JetBrains Mono", "SF Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    padding: 4px 8px;
}}
QFrame#queueSummaryBar {{
    background-color: {TOKENS["bg_surface"]};
    border: 1px solid {TOKENS["border_subtle"]};
    border-radius: 8px;
}}
QFrame#queueSummaryBar QLabel {{
    background: transparent;
    color: {TOKENS["text_secondary"]};
    font-family: "JetBrains Mono", "SF Mono", "DejaVu Sans Mono", monospace;
    font-size: 11px;
}}
QProgressBar {{
    background-color: {TOKENS["bg_input"]};
    border: 1px solid {TOKENS["border_subtle"]};
    border-radius: 4px;
    margin: 14px 12px;
    min-height: 8px;
    max-height: 8px;
}}
QProgressBar::chunk {{
    background-color: {TOKENS["accent_primary"]};
    border-radius: 4px;
}}
QGroupBox {{
    background-color: {TOKENS["bg_surface"]};
    border: 1px solid {TOKENS["border_subtle"]};
    border-radius: 8px;
    margin-top: 22px;
    padding: 14px 14px 12px 14px;
    font-weight: 600;
    font-size: 12px;
    color: {TOKENS["text_primary"]};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    color: {TOKENS["accent_primary"]};
    background-color: {TOKENS["bg_canvas"]};
}}
QGroupBox QLabel {{
    background: transparent;
    color: {TOKENS["text_secondary"]};
    font-weight: 400;
}}
QScrollArea {{
    border: none;
    background-color: {TOKENS["bg_canvas"]};
}}
QScrollBar:vertical {{
    background-color: {TOKENS["bg_canvas"]};
    width: 10px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background-color: {TOKENS["border_subtle"]};
    border-radius: 5px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background-color: {TOKENS["border_strong"]};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: none;
    height: 0;
}}
QSplitter::handle {{
    background-color: transparent;
    height: 8px;
}}
"""


class DarkCheckStyle(QProxyStyle):
    """Draw a high-contrast dark checkbox box and crisp checkmark across platforms."""

    def drawPrimitive(self, element, option, painter, widget=None) -> None:
        if element == QStyle.PrimitiveElement.PE_IndicatorCheckBox:
            rect = QRectF(option.rect).adjusted(1.5, 1.5, -1.5, -1.5)
            side = min(rect.width(), rect.height(), 15.0)
            box = QRectF(
                rect.center().x() - side / 2,
                rect.center().y() - side / 2,
                side,
                side,
            )
            checked = bool(option.state & QStyle.StateFlag.State_On)
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            if checked:
                painter.setBrush(QColor(TOKENS["accent_primary"]))
                painter.setPen(QPen(QColor(TOKENS["accent_primary"]), 1.2))
                painter.drawRoundedRect(box, 3.5, 3.5)
                pen = QPen(QColor(TOKENS["text_on_accent"]), 2.0)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                p1 = QPointF(box.left() + side * 0.24, box.top() + side * 0.52)
                p2 = QPointF(box.left() + side * 0.44, box.top() + side * 0.72)
                p3 = QPointF(box.left() + side * 0.78, box.top() + side * 0.30)
                painter.drawPolyline([p1, p2, p3])
            else:
                painter.setBrush(QColor(TOKENS["bg_input"]))
                painter.setPen(QPen(QColor(TOKENS["border_strong"]), 1.2))
                painter.drawRoundedRect(box, 3.5, 3.5)
            painter.restore()
            return
        super().drawPrimitive(element, option, painter, widget)


class AudioMark(QWidget):
    """Compact geometric audio-bar icon matching the Figma header mark."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(26, 26)

    def paintEvent(self, event: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(TOKENS["bg_selected"]))
        painter.setPen(QPen(QColor(TOKENS["accent_primary"]), 1.0))
        painter.drawRoundedRect(QRectF(0.5, 0.5, 25.0, 25.0), 6.0, 6.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(TOKENS["accent_primary"]))
        for x, h in ((6.0, 7.0), (11.5, 13.0), (17.0, 10.0)):
            painter.drawRoundedRect(QRectF(x, 20.5 - h, 3.0, h), 1.5, 1.5)


def _set_variant(button: QPushButton, variant: str) -> QPushButton:
    button.setProperty("variant", variant)
    return button


class SignalWriter:
    def __init__(self, signal: Any) -> None:
        self.signal = signal

    def write(self, text: str) -> None:
        if text.strip():
            self.signal.emit(text.rstrip())

    def flush(self) -> None:
        pass


class Worker(QThread):
    progress = pyqtSignal(str)
    candidates = pyqtSignal(list)
    completed = pyqtSignal(bool, str)
    outcome = pyqtSignal(dict)

    def __init__(
        self,
        mode: str,
        query: str,
        verbose: bool = False,
        candidate: dict | None = None,
        limit: int = 10,
        engine_config_path: str | None = None,
        retries: int = 0,
        queue_items: list[dict] | None = None,
    ) -> None:
        super().__init__()
        self.mode, self.query, self.verbose, self.candidate, self.limit = (
            mode,
            query,
            verbose,
            candidate,
            limit,
        )
        self.engine_config_path = engine_config_path
        self.retries = retries
        self.queue_items = queue_items
        self.loop = None
        self.task = None
        self.cancel_requested = False

    async def execute(self) -> bool:
        if self.cancel_requested:
            raise asyncio.CancelledError
        if self.mode == "validate":
            return await asyncio.to_thread(_validate_deezer_arl, self.query)
        if self.mode == "search":
            if is_spotify_link(self.query):
                tracks, _ = await asyncio.to_thread(get_spotify_tracks, self.query)
                matches = []
                for track in tracks:
                    found = await search_track_candidates(
                        f"{track['artist']} {track['title']}",
                        config_path=self.engine_config_path,
                        result_limit=1,
                    )
                    matches.extend(found)
                self.candidates.emit(matches)
            elif is_soundcloud_link(self.query):
                tracks, _ = await get_soundcloud_tracks_Async(
                    self.query, config_path=self.engine_config_path
                )
                self.candidates.emit(tracks)
            else:
                self.candidates.emit(
                    await search_track_candidates(
                        self.query,
                        config_path=self.engine_config_path,
                        result_limit=self.limit,
                    )
                )
        elif self.candidate is not None:
            results = await run_queue(
                [{"query": self.query, "candidate": self.candidate}],
                config_path=self.engine_config_path,
                retries=self.retries,
                verbose=self.verbose,
                outcome_callback=lambda result: self.outcome.emit(
                    {**result.to_dict(), "candidate": result.candidate}
                ),
            )
            return results[0].status in ("downloaded", "skipped")
        elif self.mode == "download":
            from .workflow import expand_input

            results = await run_queue(
                self.queue_items
                if self.queue_items is not None
                else await expand_input(
                    self.query, config_path=self.engine_config_path
                ),
                config_path=self.engine_config_path,
                retries=self.retries,
                verbose=self.verbose,
                outcome_callback=lambda result: self.outcome.emit(
                    {**result.to_dict(), "candidate": result.candidate}
                ),
            )
            return bool(results) and all(
                result.status in ("downloaded", "skipped") for result in results
            )
        else:
            raise ValueError("Unknown worker operation")
        return True

    def run(self) -> None:
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            with contextlib.redirect_stdout(SignalWriter(self.progress)):
                self.task = self.loop.create_task(self.execute())
                success = self.loop.run_until_complete(self.task)
            self.completed.emit(
                success,
                "Finished; check the download log for per-track results."
                if success
                else "Download failed",
            )
        except asyncio.CancelledError:
            self.completed.emit(False, "Cancelled")
        except Exception as error:
            self.completed.emit(False, str(error) or type(error).__name__)
        finally:
            self.loop.run_until_complete(self.loop.shutdown_asyncgens())
            self.loop.run_until_complete(self.loop.shutdown_default_executor())
            self.loop.close()

    def cancel(self) -> None:
        self.cancel_requested = True
        if (
            self.loop is not None
            and self.task is not None
            and not self.task.done()
            and not self.loop.is_closed()
        ):
            self.loop.call_soon_threadsafe(self.task.cancel)


class WorkerDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.worker = None

    def reject(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            return
        super().reject()

    def closeEvent(self, event) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            event.ignore()
        else:
            event.accept()


class MainWindow(QWidget):
    def __init__(self, config_path: Path | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Music Downloader")
        self.resize(1040, 740)
        self.setMinimumSize(860, 620)
        self._check_style = DarkCheckStyle()
        self.worker = None
        self.queue_items = []
        self.queue_running = False
        self.active_row = None
        self.config_widgets = {}
        self.original_values = {}
        _, detected = load_config_with_path()
        self.config_path = Path(config_path or detected or _get_mdl_config_path())
        self.engine_config_path = None

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        from importlib.metadata import PackageNotFoundError, version

        try:
            release_version = version("music-downloader")
        except PackageNotFoundError:
            release_version = "development"
        version_text = (
            f"v{release_version}"
            if release_version and release_version[0].isdigit()
            else release_version
        )

        # Slim top header bar (52px)
        header = QFrame()
        header.setObjectName("headerBar")
        header.setFixedHeight(52)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 0, 20, 0)
        header_layout.setSpacing(10)
        header_layout.addWidget(AudioMark(header))
        title_label = QLabel("Music Downloader")
        title_label.setObjectName("appTitle")
        header_layout.addWidget(title_label)
        version_badge = QLabel(version_text)
        version_badge.setObjectName("versionBadge")
        version_badge.setFixedHeight(22)
        header_layout.addWidget(version_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        header_layout.addStretch(1)

        engine_chip = QFrame()
        engine_chip.setObjectName("engineChip")
        engine_chip.setFixedHeight(34)
        chip_layout = QHBoxLayout(engine_chip)
        chip_layout.setContentsMargins(10, 3, 5, 3)
        chip_layout.setSpacing(8)
        self.engine_label = QLabel("Engine: Default")
        self.engine_label.setObjectName("engineLabel")
        self.engine_label.setMaximumWidth(280)
        self.engine_label.setToolTip("Using default streamrip configuration")
        chip_layout.addWidget(self.engine_label)
        engine_picker = _set_variant(QPushButton("Change…"), "ghost")
        engine_picker.setFixedHeight(26)
        engine_picker.clicked.connect(self.choose_engine_config)
        chip_layout.addWidget(engine_picker)
        header_layout.addWidget(engine_chip, 0, Qt.AlignmentFlag.AlignVCenter)
        root_layout.addWidget(header)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        root_layout.addWidget(self.tabs, 1)

        # Tab 1: Download
        download = QWidget()
        controls = QVBoxLayout(download)
        controls.setContentsMargins(20, 16, 20, 16)
        controls.setSpacing(12)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.query = QLineEdit()
        self.query.setPlaceholderText(
            "Search artist or track, or paste a Spotify / SoundCloud link…"
        )
        self.query.setFixedHeight(38)
        search_row.addWidget(self.query, 1)
        self.search_button = _set_variant(QPushButton("Search"), "primary")
        self.search_button.setFixedHeight(38)
        search_row.addWidget(self.search_button)
        self.download_button = _set_variant(QPushButton("Download"), "secondary")
        self.download_button.setFixedHeight(38)
        search_row.addWidget(self.download_button)
        controls.addLayout(search_row)

        options_row = QHBoxLayout()
        options_row.setSpacing(8)
        self.queue_button = _set_variant(QPushButton("Queue selected"), "secondary")
        self.cancel_button = _set_variant(QPushButton("Cancel"), "destructive")
        options_row.addWidget(self.queue_button)
        options_row.addWidget(self.cancel_button)
        options_row.addStretch(1)

        limit_label = QLabel("Limit")
        limit_label.setObjectName("mutedCaption")
        options_row.addWidget(limit_label)
        self.limit = QSpinBox()
        self.limit.setRange(1, 200)
        self.limit.setValue(10)
        self.limit.setFixedWidth(68)
        options_row.addWidget(self.limit)

        retries_label = QLabel("Retries")
        retries_label.setObjectName("mutedCaption")
        options_row.addWidget(retries_label)
        self.retries = QSpinBox()
        self.retries.setRange(0, 10)
        self.retries.setValue(0)
        self.retries.setFixedWidth(62)
        options_row.addWidget(self.retries)

        self.verbose = self._make_checkbox("Verbose")
        options_row.addWidget(self.verbose)
        self.show_log = self._make_checkbox("Activity log", checked=True)
        options_row.addWidget(self.show_log)
        controls.addLayout(options_row)

        self.results = QTreeWidget()
        self.results.setHeaderLabels(["ARTIST / ALBUM / TRACK", "DURATION", "EXPLICIT"])
        self.results.setAlternatingRowColors(True)
        self.results.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.results.setUniformRowHeights(True)
        tree_header = self.results.header()
        tree_header.setStretchLastSection(False)
        tree_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        tree_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        tree_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.results.setColumnWidth(1, 88)
        self.results.setColumnWidth(2, 76)

        self.log_drawer = QFrame()
        self.log_drawer.setObjectName("logDrawer")
        log_layout = QVBoxLayout(self.log_drawer)
        log_layout.setContentsMargins(10, 8, 10, 8)
        log_layout.setSpacing(4)
        log_title = QLabel("ACTIVITY LOG")
        log_title.setObjectName("sectionEyebrow")
        log_layout.addWidget(log_title)
        self.log = QTextEdit()
        self.log.setObjectName("activityLog")
        self.log.setReadOnly(True)
        log_layout.addWidget(self.log, 1)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.addWidget(self.results)
        self.splitter.addWidget(self.log_drawer)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setCollapsible(0, False)
        self.splitter.setSizes([420, 140])
        controls.addWidget(self.splitter, 1)
        self.show_log.toggled.connect(self._toggle_log_drawer)
        self.tabs.addTab(download, "Download")

        # Tab 2: Queue
        queue = QWidget()
        queue_layout = QVBoxLayout(queue)
        queue_layout.setContentsMargins(20, 16, 20, 16)
        queue_layout.setSpacing(12)

        queue_toolbar = QHBoxLayout()
        queue_toolbar.setSpacing(8)
        self.start_button = _set_variant(QPushButton("Start queue"), "primary")
        self.retry_button = _set_variant(QPushButton("Retry selected"), "secondary")
        self.retry_button.clicked.connect(self.retry_selected)
        self.rematch_button = _set_variant(QPushButton("Rematch selected"), "secondary")
        self.rematch_button.clicked.connect(self.rematch_selected)
        queue_toolbar.addWidget(self.start_button)
        queue_toolbar.addWidget(self.retry_button)
        queue_toolbar.addWidget(self.rematch_button)
        queue_toolbar.addStretch(1)
        batch = _set_variant(QPushButton("Import batch…"), "secondary")
        batch.clicked.connect(self.import_batch)
        export = _set_variant(QPushButton("Export JSON…"), "ghost")
        export.clicked.connect(self.export_results)
        queue_toolbar.addWidget(batch)
        queue_toolbar.addWidget(export)
        queue_layout.addLayout(queue_toolbar)

        self.queue_table = QTableWidget(0, 3)
        self.queue_table.setHorizontalHeaderLabels(
            ["TRACK / SOURCE", "STATUS", "PROGRESS"]
        )
        self.queue_table.setAlternatingRowColors(True)
        self.queue_table.setShowGrid(False)
        self.queue_table.verticalHeader().setVisible(False)
        self.queue_table.verticalHeader().setDefaultSectionSize(38)
        self.queue_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.queue_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        q_header = self.queue_table.horizontalHeader()
        q_header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        q_header.setStretchLastSection(False)
        q_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        q_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        q_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.queue_table.setColumnWidth(1, 130)
        self.queue_table.setColumnWidth(2, 190)
        queue_layout.addWidget(self.queue_table, 1)

        summary_bar = QFrame()
        summary_bar.setObjectName("queueSummaryBar")
        summary_bar.setFixedHeight(36)
        summary_layout = QHBoxLayout(summary_bar)
        summary_layout.setContentsMargins(14, 0, 14, 0)
        self.queue_summary = QLabel("0 queued items")
        summary_layout.addWidget(self.queue_summary)
        summary_layout.addStretch(1)
        mode_note = QLabel("Sequential safe queue")
        summary_layout.addWidget(mode_note)
        queue_layout.addWidget(summary_bar)
        self.tabs.addTab(queue, "Queue")

        # Tab 3: Config
        self.build_config_tab()

        self.search_button.clicked.connect(self.search)
        self.download_button.clicked.connect(self.download)
        self.queue_button.clicked.connect(self.queue_selected)
        self.cancel_button.clicked.connect(self.cancel)
        self.start_button.clicked.connect(self.start_queue)
        self.query.returnPressed.connect(self.search)

        # Apply QSS after all widgets and variant properties are constructed.
        self.setStyleSheet(APP_STYLESHEET)

    def _make_checkbox(self, label: str = "", checked: bool = False) -> QCheckBox:
        box = QCheckBox(label)
        box.setChecked(checked)
        box.setStyle(self._check_style)
        return box

    def _toggle_log_drawer(self, visible: bool) -> None:
        self.log_drawer.setVisible(visible)
        self.log.setVisible(visible)

    def _make_status_item(self, status: str) -> QTableWidgetItem:
        item = QTableWidgetItem(status)
        color = STATUS_COLORS.get(status.lower(), TOKENS["text_secondary"])
        item.setForeground(QColor(color))
        return item

    def _set_row_status(self, row: int, status: str) -> None:
        item = self.queue_table.item(row, 1)
        if item is None:
            item = QTableWidgetItem(status)
            self.queue_table.setItem(row, 1, item)
        else:
            item.setText(status)
        color = STATUS_COLORS.get(status.lower(), TOKENS["text_secondary"])
        item.setForeground(QColor(color))
        self._update_queue_summary()

    def _update_queue_summary(self) -> None:
        total = len(self.queue_items)
        if total == 0:
            self.queue_summary.setText("0 queued items")
            return
        counts: dict[str, int] = {}
        for item in self.queue_items:
            key = str(item.get("status", "pending")).lower()
            counts[key] = counts.get(key, 0) + 1
        parts = [f"{total} queued item" + ("s" if total != 1 else "")]
        for key in (
            "downloaded",
            "running",
            "pending",
            "skipped",
            "failed",
            "cancelled",
        ):
            if counts.get(key):
                parts.append(f"{counts[key]} {key}")
        self.queue_summary.setText("   •   ".join(parts))

    def _build_section_group(self, section: str, values: dict[str, Any]) -> QGroupBox:
        group = QGroupBox(section.upper())
        form = QFormLayout(group)
        form.setContentsMargins(12, 12, 12, 12)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        for key, value in values.items():
            if isinstance(value, bool):
                widget = self._make_checkbox("", checked=value)
            elif isinstance(value, int) and -(2**31) <= value < 2**31:
                widget = QSpinBox()
                widget.setRange(-(2**31), 2**31 - 1)
                widget.setValue(value)
            elif isinstance(value, (str, float, list)):
                widget = QLineEdit()
                widget.setText(
                    tomlkit.dumps({"value": value}).split("=", 1)[1].strip()
                    if isinstance(value, list)
                    else str(value)
                )
                if any(word in key for word in ("arl", "secret", "token", "password")):
                    widget.setEchoMode(QLineEdit.EchoMode.Password)
            else:
                continue
            self.config_widgets[(section, key)] = widget
            self.original_values[(section, key)] = value
            help_text = {
                "arl": "Deezer credential; use a valid account cookie.",
                "quality": "Deezer: 1 requests 320kbps MP3, 2 requests FLAC.",
                "folder": "Audio output directory.",
                "downloads_path": "SQLite download-history path.",
                "failed_downloads_path": "SQLite failed-history path.",
                "track_format": "Filename template; add {id} to avoid ambiguous names.",
                "codec": "FFmpeg conversion codec; source file is removed after success.",
                "verify_ssl": "Keep enabled for certificate verification.",
                "max_connections": "Engine limit; current batch tracks remain sequential.",
            }.get(
                key,
                f"{section}.{key}: see docs/configuration.md for supported behavior.",
            )
            widget.setToolTip(help_text)
            form.addRow(key.replace("_", " ").title(), widget)
        return group

    def build_config_tab(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        action_bar = QHBoxLayout()
        action_bar.setSpacing(10)
        path_col = QVBoxLayout()
        path_col.setSpacing(2)
        self.config_path_label = QLabel(str(self.config_path))
        self.config_path_label.setObjectName("monoPath")
        path_col.addWidget(self.config_path_label)
        self.config_status = QLabel("")
        self.config_status.setObjectName("configStatus")
        path_col.addWidget(self.config_status)
        action_bar.addLayout(path_col, 1)

        setup = _set_variant(QPushButton("Setup wizard…"), "secondary")
        setup.clicked.connect(self.run_setup)
        save = _set_variant(QPushButton("Save config"), "primary")
        save.clicked.connect(self.save_config)
        action_bar.addWidget(setup)
        action_bar.addWidget(save)
        layout.addLayout(action_bar)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        fields = QWidget()
        groups = QVBoxLayout(fields)
        groups.setContentsMargins(0, 0, 8, 12)
        groups.setSpacing(14)
        self.other_sections_container = None
        self.other_sections_toggle = None

        try:
            document = tomlkit.parse(self.config_path.read_text(encoding="utf-8"))
            sections = [
                (sec, vals)
                for sec, vals in document.items()
                if isinstance(vals, dict) and vals
            ]
            core_order = {name: idx for idx, name in enumerate(CORE_CONFIG_SECTIONS)}
            core_sections = sorted(
                [(s, v) for s, v in sections if s in core_order],
                key=lambda pair: core_order[pair[0]],
            )
            other_sections = [(s, v) for s, v in sections if s not in core_order]

            if core_sections:
                core_grid = QGridLayout()
                core_grid.setSpacing(14)
                for idx, (sec, vals) in enumerate(core_sections):
                    group = self._build_section_group(sec, vals)
                    core_grid.addWidget(group, idx // 2, idx % 2)
                core_grid.setColumnStretch(0, 1)
                core_grid.setColumnStretch(1, 1)
                groups.addLayout(core_grid)

            if other_sections:
                names_preview = ", ".join(
                    s.replace("_", " ").title() for s, _ in other_sections[:6]
                )
                if len(other_sections) > 6:
                    names_preview += ", …"
                toggle = QPushButton(f"▸  Other streamrip sections ({names_preview})")
                toggle.setObjectName("collapseToggle")
                toggle.setCheckable(True)
                toggle.setChecked(False)
                other_box = QWidget()
                other_grid = QGridLayout(other_box)
                other_grid.setContentsMargins(0, 4, 0, 0)
                other_grid.setSpacing(14)
                for idx, (sec, vals) in enumerate(other_sections):
                    other_grid.addWidget(
                        self._build_section_group(sec, vals), idx // 2, idx % 2
                    )
                other_grid.setColumnStretch(0, 1)
                other_grid.setColumnStretch(1, 1)
                other_box.setVisible(False)

                def _toggle_other(expanded: bool) -> None:
                    other_box.setVisible(expanded)
                    arrow = "▾" if expanded else "▸"
                    toggle.setText(
                        f"{arrow}  Other streamrip sections ({names_preview})"
                    )

                toggle.toggled.connect(_toggle_other)
                self.other_sections_toggle = toggle
                self.other_sections_container = other_box
                groups.addWidget(toggle)
                groups.addWidget(other_box)
            groups.addStretch(1)
        except Exception:
            groups.addWidget(QLabel("No readable config. Run mdl --setup first."))
        scroll.setWidget(fields)
        layout.addWidget(scroll, 1)
        self.tabs.addTab(tab, "Config")

    def run_setup(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        dialog = WorkerDialog(self)
        dialog.setWindowTitle("Setup")
        dialog.setMinimumWidth(460)
        form = QFormLayout(dialog)
        form.setContentsMargins(20, 20, 20, 20)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        try:
            existing = (
                tomlkit.parse(self.config_path.read_text(encoding="utf-8"))
                if self.config_path.exists()
                else {}
            )
        except Exception as error:
            self._set_config_status(f"Error: {error}", is_error=True)
            return
        arl = QLineEdit(existing.get("deezer", {}).get("arl", ""))
        arl.setEchoMode(QLineEdit.EchoMode.Password)
        folder = QLineEdit(
            existing.get("downloads", {}).get(
                "folder", str(Path.home() / "Music" / "Music Downloader")
            )
        )
        quality = QSpinBox()
        quality.setRange(1, 2)
        quality.setValue(existing.get("deezer", {}).get("quality", 1))
        form.addRow("ARL", arl)
        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        folder_row.addWidget(folder, 1)
        browse = _set_variant(QPushButton("Browse…"), "secondary")
        browse.clicked.connect(
            lambda: folder.setText(
                QFileDialog.getExistingDirectory(
                    dialog, "Download folder", folder.text()
                )
                or folder.text()
            )
        )
        folder_row.addWidget(browse)
        form.addRow("Folder", folder_row)
        form.addRow("Quality (1 MP3 / 2 FLAC)", quality)
        save = _set_variant(QPushButton("Validate and save"), "primary")
        form.addRow("", save)
        dialog.setStyleSheet(APP_STYLESHEET)

        validated_arl = ""

        def validated(success: bool, message: str) -> None:
            save.setEnabled(True)
            if dialog.worker.cancel_requested:
                return
            if not success:
                QMessageBox.warning(
                    dialog,
                    "Login failed",
                    "ARL validation failed. No config was saved.",
                )
                return
            try:
                _write_or_update_config(
                    self.config_path,
                    {
                        "arl": validated_arl,
                        "quality": quality.value(),
                        "folder": folder.text(),
                    },
                )
                dialog.accept()
                self._set_config_status(
                    "Setup saved. Reopen the window to refresh config fields."
                )
            except Exception as error:
                QMessageBox.warning(dialog, "Save failed", str(error))

        def finish() -> None:
            nonlocal validated_arl
            if not arl.text().strip() or (
                dialog.worker is not None and dialog.worker.isRunning()
            ):
                return
            save.setEnabled(False)
            validated_arl = arl.text().strip()
            dialog.worker = Worker("validate", validated_arl)
            dialog.worker.setParent(dialog)
            dialog.worker.completed.connect(validated)
            dialog.worker.start()

        save.clicked.connect(finish)
        dialog.exec()

    def _set_config_status(self, message: str, *, is_error: bool = False) -> None:
        self.config_status.setProperty("error", "true" if is_error else "false")
        self.config_status.setText(message)
        style = self.config_status.style()
        if style is not None:
            style.unpolish(self.config_status)
            style.polish(self.config_status)

    def save_config(self) -> None:
        try:
            document = tomlkit.parse(self.config_path.read_bytes().decode("utf-8"))
            changed = []
            external_changes = []
            for (section, key), widget in self.config_widgets.items():
                original = self.original_values[(section, key)]
                if isinstance(widget, QCheckBox):
                    value = widget.isChecked()
                elif isinstance(widget, QSpinBox):
                    value = widget.value()
                elif isinstance(original, list):
                    value = tomlkit.parse("value = " + widget.text())["value"]
                    if not isinstance(value, list):
                        raise ValueError(f"{section}.{key} requires an array")
                elif isinstance(original, float):
                    value = float(widget.text())
                else:
                    value = widget.text()
                disk_value = document.get(section, {}).get(key)
                if value == original and disk_value != original:
                    external_changes.append(f"{section}.{key}")
                if value != original:
                    document[section][key] = value
                    changed.append(((section, key), value))
            if changed:
                _secure_write(self.config_path, tomlkit.dumps(document))
                for key, value in changed:
                    self.original_values[key] = value
            self._set_config_status(
                "Config saved; external changes preserved, reopen to refresh: "
                + ", ".join(external_changes)
                if external_changes
                else "Config saved"
            )
        except Exception as error:
            self._set_config_status(f"Error: {error}", is_error=True)

    def show_candidates(self, candidates: list[dict]) -> None:
        self.results.clear()
        artists = {}
        albums = {}
        for candidate in candidates:
            artist = candidate["artist"]
            album_key = (artist, candidate["album"])
            if artist not in artists:
                artist_item = QTreeWidgetItem(self.results, [artist])
                artist_font = artist_item.font(0)
                artist_font.setWeight(600)
                artist_item.setFont(0, artist_font)
                artists[artist] = artist_item
            if album_key not in albums:
                album_item = QTreeWidgetItem(artists[artist], [candidate["album"]])
                album_item.setForeground(
                    0,
                    QColor(
                        TOKENS["info_fg"]
                        if "soundcloud_track" in candidate
                        else TOKENS["text_secondary"]
                    ),
                )
                albums[album_key] = album_item
            item = QTreeWidgetItem(
                albums[album_key],
                [
                    candidate["title"],
                    f"{candidate['duration'] // 60}:{candidate['duration'] % 60:02d}"
                    if isinstance(candidate.get("duration"), int)
                    and candidate["duration"] > 0
                    else "",
                    "Yes" if candidate.get("explicit") else "No",
                ],
            )
            item.setTextAlignment(
                1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            item.setTextAlignment(2, Qt.AlignmentFlag.AlignCenter)
            item.setForeground(1, QColor(TOKENS["text_secondary"]))
            item.setForeground(
                2,
                QColor(
                    TOKENS["warning_fg"]
                    if candidate.get("explicit")
                    else TOKENS["text_muted"]
                ),
            )
            item.setData(0, Qt.ItemDataRole.UserRole, candidate)
        self.results.expandAll()

    def selected_candidates(self) -> list[dict]:
        candidates = {}

        def collect(item) -> None:
            value = item.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(value, dict):
                candidates.setdefault(("soundcloud_track" in value, value["id"]), value)
            for index in range(item.childCount()):
                collect(item.child(index))

        for item in self.results.selectedItems():
            collect(item)
        return list(candidates.values())

    def start_worker(
        self, mode: str, query: str, candidate: dict | None = None
    ) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        self.worker = Worker(
            mode,
            query,
            self.verbose.isChecked(),
            candidate,
            self.limit.value(),
            self.engine_config_path,
            self.retries.value(),
        )
        if self.active_row is not None:
            item = self.queue_items[self.active_row]
            self.worker.queue_items = item.pop("retry_batch", None)
            if self.worker.queue_items is not None:
                item.pop("retry_items", None)
        self.worker.progress.connect(self.log.append)
        self.worker.candidates.connect(self.show_candidates)
        owner = self.worker
        self.worker.completed.connect(
            lambda success, message: (
                self.worker_completed(success, message)
                if self.worker is owner
                else None
            )
        )
        self.worker.outcome.connect(
            lambda outcome: (
                self.record_outcome(outcome) if self.worker is owner else None
            )
        )
        self.worker.finished.connect(lambda: self.queue_after_worker(owner))
        self.start_button.setEnabled(False)
        self.search_button.setEnabled(False)
        self.download_button.setEnabled(False)
        self.worker.start()

    def _make_progress_bar(self) -> QProgressBar:
        progress = QProgressBar()
        progress.setRange(0, 100)
        progress.setValue(0)
        progress.setTextVisible(False)
        return progress

    def import_batch(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Batch file", "", "Text files (*.txt)"
        )
        if not path:
            return
        try:
            values = [
                line.strip()
                for line in Path(path).read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.lstrip().startswith("#")
            ]
            for value in values:
                self.queue_items.append({"query": value, "status": "Pending"})
                row = self.queue_table.rowCount()
                self.queue_table.insertRow(row)
                self.queue_table.setItem(row, 0, QTableWidgetItem(value))
                self.queue_table.setItem(row, 1, self._make_status_item("Pending"))
                self.queue_table.setCellWidget(row, 2, self._make_progress_bar())
            self._update_queue_summary()
        except Exception as error:
            self.log.append(f"Batch import failed: {error}")

    def export_results(self) -> None:
        import json

        path, _ = QFileDialog.getSaveFileName(
            self, "Queue results", "results.json", "JSON files (*.json)"
        )
        if path:
            try:
                _secure_write(
                    Path(path),
                    json.dumps(
                        [
                            outcome
                            for item in self.queue_items
                            for outcome in item.get("outcomes", [])
                        ],
                        indent=2,
                    ),
                )
            except Exception as error:
                self.log.append(f"Result export failed: {error}")

    def choose_engine_config(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Streamrip config", "", "TOML files (*.toml)"
        )
        if path:
            self.engine_config_path = path
            self.engine_label.setText(f"Engine: {Path(path).name}")
            self.engine_label.setToolTip(path)

    def record_outcome(self, outcome: dict) -> None:
        outcome = dict(outcome)
        retained_candidate = outcome.pop("candidate", None)
        if self.active_row is not None:
            row = self.queue_items[self.active_row]
            if (
                retained_candidate is not None
                and not is_spotify_link(row.get("query", ""))
                and not is_soundcloud_link(row.get("query", ""))
            ):
                row["candidate"] = retained_candidate
            row.setdefault("retry_items", []).append(
                {"query": outcome["query"], "candidate": retained_candidate}
            )
            self.queue_items[self.active_row].setdefault("outcomes", []).append(outcome)
            self.queue_items[self.active_row]["outcome"] = outcome
            statuses = [
                result["status"]
                for result in self.queue_items[self.active_row]["outcomes"]
            ]
            status = "failed" if "failed" in statuses else outcome["status"]
            self.queue_items[self.active_row]["status"] = status
            self._set_row_status(self.active_row, status)

    def search(self) -> None:
        if self.query.text().strip():
            self.start_worker("search", self.query.text().strip())

    def download(self) -> None:
        selected = self.selected_candidates()
        if selected:
            self.queue_selected()
            self.start_queue()
        elif self.query.text().strip():
            self.search()

    def queue_selected(self) -> None:
        for candidate in self.selected_candidates():
            candidate_key = ("soundcloud_track" in candidate, candidate["id"])
            if any(
                (
                    "soundcloud_track" in (existing := item.get("candidate") or {}),
                    existing.get("id"),
                )
                == candidate_key
                for item in self.queue_items
            ):
                continue
            self.queue_items.append({"candidate": candidate, "status": "Pending"})
            row = self.queue_table.rowCount()
            self.queue_table.insertRow(row)
            self.queue_table.setItem(
                row, 0, QTableWidgetItem(format_track_candidate(candidate))
            )
            self.queue_table.setItem(row, 1, self._make_status_item("Pending"))
            self.queue_table.setCellWidget(row, 2, self._make_progress_bar())
        self._update_queue_summary()

    def replace_queue_candidate(self, row: int, candidate: dict) -> None:
        self.queue_items[row].pop("outcome", None)
        self.queue_items[row].pop("outcomes", None)
        self.queue_items[row].pop("retry_items", None)
        self.queue_items[row].pop("retry_batch", None)
        self.queue_items[row]["candidate"] = candidate
        self.queue_items[row]["status"] = "Pending"
        self.queue_table.item(row, 0).setText(format_track_candidate(candidate))
        self._set_row_status(row, "Pending")
        progress = self.queue_table.cellWidget(row, 2)
        if progress is not None:
            progress.setRange(0, 100)
            progress.setValue(0)

    def retry_selected(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        for selected in self.queue_table.selectionModel().selectedRows():
            row = selected.row()
            self.queue_items[row].pop("outcome", None)
            self.queue_items[row].pop("outcomes", None)
            if "candidate" in self.queue_items[row]:
                self.replace_queue_candidate(row, self.queue_items[row]["candidate"])
            else:
                self.queue_items[row]["retry_batch"] = (
                    self.queue_items[row].get("retry_items", []) or None
                )
                self.queue_items[row]["status"] = "Pending"
                self._set_row_status(row, "Pending")
                progress = self.queue_table.cellWidget(row, 2)
                if progress is not None:
                    progress.setRange(0, 100)
                    progress.setValue(0)

    def rematch_selected(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        rows = self.queue_table.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        candidate = self.queue_items[row].get("candidate") or {
            "artist": "",
            "title": self.queue_items[row]["query"],
        }
        dialog = WorkerDialog(self)
        dialog.setWindowTitle("Rematch track")
        dialog.resize(560, 400)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        search_bar = QHBoxLayout()
        search_bar.setSpacing(8)
        query = QLineEdit(f"{candidate['artist']} {candidate['title']}")
        search_bar.addWidget(query, 1)
        search = _set_variant(QPushButton("Search matches"), "primary")
        search_bar.addWidget(search)
        layout.addLayout(search_bar)
        choices = QTreeWidget()
        choices.setHeaderLabels(["MATCH"])
        choices.setAlternatingRowColors(True)
        choices.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(choices, 1)
        select = _set_variant(QPushButton("Use selected match"), "primary")
        select.setEnabled(False)
        layout.addWidget(select)
        dialog.setStyleSheet(APP_STYLESHEET)
        worker = None

        def found(candidates) -> None:
            choices.clear()
            for result in candidates:
                item = QTreeWidgetItem(choices, [format_track_candidate(result)])
                item.setData(0, Qt.ItemDataRole.UserRole, result)
            select.setEnabled(False)

        def begin() -> None:
            nonlocal worker
            if worker is not None and worker.isRunning():
                return
            select.setEnabled(False)
            choices.clear()
            worker = Worker(
                "search",
                query.text(),
                self.verbose.isChecked(),
                limit=self.limit.value(),
                engine_config_path=self.engine_config_path,
            )
            dialog.worker = worker
            worker.setParent(dialog)
            worker.candidates.connect(found)
            worker.finished.connect(
                lambda: select.setEnabled(choices.topLevelItemCount() > 0)
            )
            worker.completed.connect(
                lambda success, message: (
                    self.log.append(message) if not success else None
                )
            )
            worker.start()

        def choose() -> None:
            if worker is not None and worker.isRunning():
                return
            item = choices.currentItem()
            if item is not None:
                self.replace_queue_candidate(
                    row, item.data(0, Qt.ItemDataRole.UserRole)
                )
                dialog.accept()

        search.clicked.connect(begin)
        select.clicked.connect(choose)
        dialog.exec()

    def start_queue(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        self.queue_running = True
        self.next_queued()

    def next_queued(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        for row, item in enumerate(self.queue_items):
            if item["status"] == "Pending":
                self.active_row = row
                item["status"] = "Running"
                self._set_row_status(row, "Running")
                progress = self.queue_table.cellWidget(row, 2)
                if progress is not None:
                    progress.setRange(0, 0)
                self.start_worker(
                    "download",
                    format_track_candidate(item["candidate"])
                    if "candidate" in item
                    else item["query"],
                    item.get("candidate"),
                )
                return
        self.queue_running = False

    def worker_completed(self, success: bool, message: str) -> None:
        self.log.append(message)
        self.search_button.setEnabled(True)
        self.download_button.setEnabled(True)
        if self.active_row is not None:
            if not success or "outcome" not in self.queue_items[self.active_row]:
                self.queue_items[self.active_row]["status"] = (
                    "cancelled" if message == "Cancelled" else "failed"
                )
            self._set_row_status(
                self.active_row, self.queue_items[self.active_row]["status"]
            )
            progress = self.queue_table.cellWidget(self.active_row, 2)
            if progress is not None:
                progress.setRange(0, 100)
                progress.setValue(100 if success else 0)
            self.active_row = None

    def queue_after_worker(self, owner=None) -> None:
        if owner is not None and self.worker is not owner:
            return
        self.start_button.setEnabled(True)
        if self.queue_running:
            self.next_queued()

    def cancel(self) -> None:
        self.queue_running = False
        if self.worker is not None:
            self.worker.cancel()

    def closeEvent(self, event: Any) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.cancel()
            event.ignore()
            self.log.append("Cancelling active work; close again after it finishes.")
        else:
            event.accept()


def launch_gui() -> None:
    application = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(application.exec())
