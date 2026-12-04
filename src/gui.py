from __future__ import annotations

import asyncio
import contextlib
import sys
from pathlib import Path
from typing import Any

import tomlkit
from PyQt6.QtCore import QPointF, QRectF, QThread, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QProgressBar,
    QProxyStyle,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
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
    _get_mdl_config_path,
    _secure_write,
    _validate_deezer_arl,
    _write_or_update_config,
    load_config_with_path,
)
from .search import format_track_candidate, search_track_candidates
from .soundcloud import get_soundcloud_tracks_Async, is_soundcloud_link
from .spotify import get_spotify_tracks, is_spotify_link
from .workflow import run_queue

# Mirrored 1:1 from Figma "MDL Tokens" (mode: Studio Graphite, file QqitVF3gDUDHr2PapvKgPT) and DESIGN.md.
TOKENS = {
    "bg_canvas": "#141416",
    "bg_surface": "#1B1B1E",
    "bg_surface_alt": "#202024",
    "bg_surface_hover": "#28282E",
    "bg_input": "#101012",
    "bg_selected": "#2E2416",
    "border_subtle": "#2C2C32",
    "border_strong": "#62626C",
    "border_focus": "#E59A38",
    "text_primary": "#ECECEF",
    "text_secondary": "#B0B0B8",
    "text_muted": "#91919C",
    "text_on_accent": "#14110C",
    "accent_primary": "#E59A38",
    "accent_hover": "#F0AB4F",
    "accent_pressed": "#C98124",
    "success_bg": "#182920",
    "success_fg": "#5CC98A",
    "warning_bg": "#2D2313",
    "warning_fg": "#EAA949",
    "danger_bg": "#2E191B",
    "danger_fg": "#E87A7A",
    "info_bg": "#192433",
    "info_fg": "#7EB4F7",
}

CORE_CONFIG_SECTIONS = (
    "deezer",
    "soundcloud",
    "downloads",
    "spotify",
    "conversion",
    "database",
)

SECTION_TITLES = {
    "deezer": (
        "Deezer",
        "Account cookie and default audio quality for Deezer downloads.",
    ),
    "soundcloud": (
        "SoundCloud",
        "Direct stream quality and optional client credentials.",
    ),
    "downloads": (
        "Downloads",
        "Output directory, folder structure, and transfer limits.",
    ),
    "spotify": (
        "Spotify",
        "Optional Spotify app credentials for track and playlist lookup.",
    ),
    "conversion": (
        "Conversion",
        "Optional FFmpeg transcoding applied after download.",
    ),
    "database": (
        "Database",
        "Local SQLite download history used to skip duplicates.",
    ),
}

CONFIG_LABELS = {
    ("deezer", "arl"): "Deezer ARL cookie",
    ("deezer", "quality"): "Audio quality",
    ("deezer", "lower_quality_if_not_available"): "Lower quality fallback",
    ("deezer", "use_deezloader"): "Use Deezloader fallback",
    ("deezer", "deezloader_warnings"): "Deezloader warnings",
    ("soundcloud", "quality"): "Stream quality index",
    ("soundcloud", "client_id"): "Client ID",
    ("soundcloud", "app_version"): "App version",
    ("downloads", "folder"): "Download folder",
    ("downloads", "source_subdirectories"): "Source subdirectories",
    ("downloads", "disc_subdirectories"): "Disc subdirectories",
    ("downloads", "concurrency"): "Concurrent downloads",
    ("downloads", "max_connections"): "Max connections",
    ("downloads", "requests_per_minute"): "Requests per minute",
    ("downloads", "verify_ssl"): "Verify SSL certificates",
    ("spotify", "client_id"): "Client ID",
    ("spotify", "client_secret"): "Client secret",
    ("conversion", "enabled"): "Enable conversion",
    ("conversion", "codec"): "Target codec",
    ("conversion", "sampling_rate"): "Sampling rate (Hz)",
    ("conversion", "bit_depth"): "Bit depth",
    ("conversion", "lossy_bitrate"): "Lossy bitrate (kbps)",
    ("database", "downloads_enabled"): "Track download history",
    ("database", "downloads_path"): "Downloads database path",
    ("database", "failed_downloads_enabled"): "Track failed history",
    ("database", "failed_downloads_path"): "Failed database path",
}

CONFIG_TOOLTIPS = {
    (
        "deezer",
        "arl",
    ): "Deezer account session cookie; required for Deezer and Spotify audio.",
    (
        "deezer",
        "quality",
    ): "Deezer quality: 0 = 128 kbps MP3, 1 = 320 kbps MP3, 2 = FLAC lossless.",
    (
        "deezer",
        "lower_quality_if_not_available",
    ): "Fall back to a lower bitrate if requested quality is unavailable.",
    (
        "soundcloud",
        "quality",
    ): "SoundCloud stream quality index (0 = default best available stream).",
    (
        "downloads",
        "folder",
    ): "Output directory for downloaded audio files and playlists.",
    ("downloads", "verify_ssl"): "Keep enabled for TLS certificate verification.",
    (
        "downloads",
        "max_connections",
    ): "Engine connection limit; queued batch tracks run sequentially.",
    ("database", "downloads_path"): "SQLite download-history path.",
    ("database", "failed_downloads_path"): "SQLite failed-history path.",
    (
        "conversion",
        "codec",
    ): "FFmpeg conversion codec; source file is removed after success.",
    (
        "filepaths",
        "track_format",
    ): "Filename template; add {id} to avoid ambiguous names.",
}

KNOWN_SPIN_BOUNDS = {
    ("soundcloud", "quality"): (0, 4),
    ("downloads", "max_connections"): (-1, 64),
    ("downloads", "requests_per_minute"): (0, 600),
    ("conversion", "sampling_rate"): (8000, 384000),
    ("conversion", "bit_depth"): (8, 32),
    ("conversion", "lossy_bitrate"): (64, 512),
}

STATUS_BADGES = {
    "downloaded": ("✓", "Downloaded", TOKENS["success_bg"], TOKENS["success_fg"]),
    "running": ("●", "Running", TOKENS["info_bg"], TOKENS["info_fg"]),
    "pending": ("○", "Pending", TOKENS["warning_bg"], TOKENS["warning_fg"]),
    "skipped": ("–", "Skipped", TOKENS["bg_surface_alt"], TOKENS["text_secondary"]),
    "failed": ("✕", "Failed", TOKENS["danger_bg"], TOKENS["danger_fg"]),
    "cancelled": ("✕", "Cancelled", TOKENS["danger_bg"], TOKENS["danger_fg"]),
}

MONO_FONT_FAMILIES = ("SF Mono", "JetBrains Mono", "DejaVu Sans Mono", "Consolas")

APP_STYLESHEET = f"""
QWidget {{
    background-color: {TOKENS["bg_canvas"]};
    color: {TOKENS["text_primary"]};
    font-family: "SF Pro Text", "Segoe UI", "Inter", "Noto Sans", sans-serif;
    font-size: 13px;
}}
QDialog {{
    background-color: {TOKENS["bg_surface"]};
}}
QDialog QLabel {{
    background: transparent;
}}
QTabWidget {{
    background-color: {TOKENS["bg_surface"]};
}}
QTabWidget::pane {{
    border: none;
    border-top: 1px solid {TOKENS["border_subtle"]};
    background-color: {TOKENS["bg_canvas"]};
}}
QTabWidget::tab-bar {{
    background-color: {TOKENS["bg_surface"]};
}}
QTabBar {{
    background-color: {TOKENS["bg_surface"]};
}}
QTabBar::tab {{
    background: transparent;
    color: {TOKENS["text_muted"]};
    padding: 10px 16px;
    margin-right: 2px;
    font-size: 13px;
    font-weight: 400;
    border: none;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:hover {{
    color: {TOKENS["text_primary"]};
}}
QTabBar::tab:selected {{
    color: {TOKENS["text_primary"]};
    font-weight: 500;
    border-bottom: 2px solid {TOKENS["accent_primary"]};
}}
QWidget#tabCorner {{
    background-color: {TOKENS["bg_surface"]};
}}
QPushButton#engineLink {{
    background: transparent;
    color: {TOKENS["text_muted"]};
    border: none;
    border-radius: 4px;
    padding: 4px 8px;
    font-family: "SF Mono", "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    font-weight: 400;
}}
QPushButton#engineLink:hover {{
    background-color: {TOKENS["bg_surface_hover"]};
    color: {TOKENS["text_primary"]};
}}
QLabel#mutedCaption {{
    background: transparent;
    color: {TOKENS["text_muted"]};
    font-size: 12px;
}}
QLabel#emptyTitle {{
    background: transparent;
    color: {TOKENS["text_primary"]};
    font-size: 14px;
    font-weight: 600;
}}
QLabel#emptyHint {{
    background: transparent;
    color: {TOKENS["text_muted"]};
    font-size: 12px;
}}
QLabel#sectionTitle {{
    background: transparent;
    color: {TOKENS["text_primary"]};
    font-size: 16px;
    font-weight: 600;
}}
QLabel#fieldLabel {{
    background: transparent;
    color: {TOKENS["text_primary"]};
    font-size: 13px;
    font-weight: 500;
}}
QLabel#fieldHelper {{
    background: transparent;
    color: {TOKENS["text_muted"]};
    font-size: 12px;
}}
QLabel#railHeading {{
    background: transparent;
    color: {TOKENS["text_muted"]};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.5px;
    padding: 4px 8px;
}}
QLabel#inlineError {{
    background: transparent;
    color: {TOKENS["danger_fg"]};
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
QLabel#configStatus[dirty="true"] {{
    color: {TOKENS["warning_fg"]};
}}
QLineEdit, QSpinBox, QComboBox {{
    background-color: {TOKENS["bg_input"]};
    color: {TOKENS["text_primary"]};
    border: 1px solid {TOKENS["border_strong"]};
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: {TOKENS["bg_selected"]};
    selection-color: {TOKENS["text_primary"]};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border: 1px solid {TOKENS["border_focus"]};
}}
QSpinBox {{
    font-family: "SF Mono", "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    padding-right: 20px;
}}
QComboBox {{
    padding-right: 24px;
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background-color: {TOKENS["bg_surface"]};
    color: {TOKENS["text_primary"]};
    border: 1px solid {TOKENS["border_strong"]};
    selection-background-color: {TOKENS["bg_selected"]};
    selection-color: {TOKENS["text_primary"]};
    outline: none;
}}
QPushButton {{
    background-color: {TOKENS["bg_surface_hover"]};
    color: {TOKENS["text_primary"]};
    border: 1px solid {TOKENS["border_strong"]};
    border-radius: 6px;
    padding: 6px 14px;
    font-size: 13px;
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
    background-color: #3A2023;
}}
QPushButton[variant="destructive"]:disabled {{
    background-color: {TOKENS["bg_surface"]};
    color: {TOKENS["text_muted"]};
    border-color: {TOKENS["border_subtle"]};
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
QPushButton[variant="ghost"]:disabled {{
    background-color: {TOKENS["bg_surface"]};
    color: {TOKENS["text_muted"]};
    border-color: {TOKENS["border_subtle"]};
}}
QPushButton[role="sidebarNav"] {{
    background: transparent;
    color: {TOKENS["text_secondary"]};
    border: none;
    border-radius: 6px;
    padding: 7px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 400;
}}
QPushButton[role="sidebarNav"]:hover {{
    background-color: {TOKENS["bg_surface_hover"]};
    color: {TOKENS["text_primary"]};
}}
QPushButton[role="sidebarNav"][active="true"] {{
    background-color: {TOKENS["bg_selected"]};
    color: {TOKENS["text_primary"]};
    font-weight: 500;
}}
QPushButton#collapseToggle {{
    background: transparent;
    color: {TOKENS["text_muted"]};
    border: none;
    border-radius: 6px;
    padding: 7px 10px;
    text-align: left;
    font-size: 12px;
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
QCheckBox#logToggle {{
    color: {TOKENS["text_muted"]};
    font-size: 12px;
}}
QCheckBox#logToggle:hover, QCheckBox#logToggle:checked {{
    color: {TOKENS["text_primary"]};
}}
QFrame#emptyState {{
    background-color: {TOKENS["bg_surface"]};
    border: 1px solid {TOKENS["border_subtle"]};
    border-radius: 8px;
}}
QFrame#configRail {{
    background-color: {TOKENS["bg_surface"]};
    border-right: 1px solid {TOKENS["border_subtle"]};
}}
QFrame#hairline {{
    background-color: {TOKENS["border_subtle"]};
    max-height: 1px;
    min-height: 1px;
    border: none;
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
    font-family: "SF Mono", "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    padding: 4px 8px;
}}
QFrame#bottomBar {{
    background-color: {TOKENS["bg_surface"]};
    border-top: 1px solid {TOKENS["border_subtle"]};
}}
QFrame#bottomBar QLabel {{
    background: transparent;
    color: {TOKENS["text_secondary"]};
    font-family: "SF Mono", "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
}}
QLabel#bottomBarMuted {{
    background: transparent;
    color: {TOKENS["text_muted"]};
    font-family: "SF Mono", "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 11px;
}}
QProgressBar {{
    background-color: {TOKENS["bg_input"]};
    border: 1px solid {TOKENS["border_subtle"]};
    border-radius: 4px;
    margin: 15px 12px;
    min-height: 8px;
    max-height: 8px;
}}
QProgressBar::chunk {{
    background-color: {TOKENS["accent_primary"]};
    border-radius: 3px;
}}
QProgressBar[state="done"]::chunk {{
    background-color: {TOKENS["success_fg"]};
}}
QProgressBar[state="skipped"]::chunk {{
    background-color: {TOKENS["border_strong"]};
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


def _repolish(widget: QWidget) -> None:
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)


def _set_variant(button: QPushButton, variant: str) -> QPushButton:
    button.setProperty("variant", variant)
    return button


def _mono_font(size: int = 12) -> QFont:
    font = QFont(MONO_FONT_FAMILIES[0], size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setPixelSize(size)
    return font


def _shorten_path(path: Path | str, max_len: int = 44) -> str:
    text = str(path)
    home = str(Path.home())
    if text.startswith(home):
        text = "~" + text[len(home) :]
    if len(text) <= max_len:
        return text
    return "…" + text[-(max_len - 1) :]


class StudioStyle(QProxyStyle):
    """Paint crisp dark checkboxes and high-contrast spinbox/combobox chevrons across platforms."""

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

        if element in (
            QStyle.PrimitiveElement.PE_IndicatorSpinUp,
            QStyle.PrimitiveElement.PE_IndicatorSpinDown,
            QStyle.PrimitiveElement.PE_IndicatorArrowDown,
        ):
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
            color = TOKENS["text_secondary"] if enabled else TOKENS["text_muted"]
            pen = QPen(QColor(color), 1.6)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            cx = option.rect.center().x()
            cy = option.rect.center().y()
            if element == QStyle.PrimitiveElement.PE_IndicatorSpinUp:
                pts = [
                    QPointF(cx - 3.2, cy + 1.5),
                    QPointF(cx, cy - 1.8),
                    QPointF(cx + 3.2, cy + 1.5),
                ]
            elif element == QStyle.PrimitiveElement.PE_IndicatorSpinDown:
                pts = [
                    QPointF(cx - 3.2, cy - 1.5),
                    QPointF(cx, cy + 1.8),
                    QPointF(cx + 3.2, cy - 1.5),
                ]
            else:
                pts = [
                    QPointF(cx - 4.0, cy - 1.8),
                    QPointF(cx, cy + 2.2),
                    QPointF(cx + 4.0, cy - 1.8),
                ]
            painter.drawPolyline(pts)
            painter.restore()
            return

        super().drawPrimitive(element, option, painter, widget)


class StatusBadgeDelegate(QStyledItemDelegate):
    """Render color-vision-safe glyph + tinted status pills directly from QTableWidgetItem text."""

    def paint(self, painter, option, index) -> None:
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor(TOKENS["bg_selected"]))
        elif index.row() % 2 == 1:
            painter.fillRect(option.rect, QColor(TOKENS["bg_surface_alt"]))
        else:
            painter.fillRect(option.rect, QColor(TOKENS["bg_surface"]))

        raw = str(index.data(Qt.ItemDataRole.DisplayRole) or "Pending")
        glyph, label, bg_hex, fg_hex = STATUS_BADGES.get(
            raw.lower(),
            ("○", raw.title(), TOKENS["bg_surface_alt"], TOKENS["text_secondary"]),
        )
        pill_text = f"{glyph}  {label}"
        font = QFont(option.font)
        font.setPixelSize(12)
        font.setWeight(500)
        painter.setFont(font)
        fm = painter.fontMetrics()
        pill_w = min(option.rect.width() - 16, fm.horizontalAdvance(pill_text) + 18)
        pill_h = 24
        pill_rect = QRectF(
            option.rect.left() + 8,
            option.rect.center().y() - pill_h / 2,
            pill_w,
            pill_h,
        )
        painter.setBrush(QColor(bg_hex))
        painter.setPen(QPen(QColor(TOKENS["border_subtle"]), 1.0))
        painter.drawRoundedRect(pill_rect, 4.0, 4.0)
        painter.setPen(QColor(fg_hex))
        painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, pill_text)
        painter.restore()


class QualityComboBox(QComboBox):
    """Labeled Deezer audio quality picker exposing QSpinBox-compatible value()/setValue()."""

    CHOICES = (
        (0, "0 — 128 kbps MP3"),
        (1, "1 — 320 kbps MP3"),
        (2, "2 — FLAC Lossless"),
    )

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        for val, label in self.CHOICES:
            self.addItem(label, val)

    def value(self) -> int:
        data = self.currentData()
        return int(data) if data is not None else 1

    def setValue(self, value: int) -> None:
        idx = self.findData(int(value))
        if idx < 0:
            self.addItem(f"{int(value)} — Custom", int(value))
            idx = self.findData(int(value))
        self.setCurrentIndex(idx)

    def paintEvent(self, event: Any) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = TOKENS["text_secondary"] if self.isEnabled() else TOKENS["text_muted"]
        pen = QPen(QColor(color), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        cx = self.width() - 14.0
        cy = self.height() / 2.0
        painter.drawPolyline(
            [
                QPointF(cx - 4.0, cy - 1.8),
                QPointF(cx, cy + 2.2),
                QPointF(cx + 4.0, cy - 1.8),
            ]
        )
        painter.end()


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
        self._studio_style = StudioStyle()
        self.worker = None
        self.queue_items: list[dict] = []
        self.queue_running = False
        self.active_row: int | None = None
        self.config_widgets: dict[tuple[str, str], QWidget] = {}
        self.original_values: dict[tuple[str, str], Any] = {}
        self._config_nav_buttons: dict[str, QPushButton] = {}
        self._config_section_pages: dict[str, QWidget] = {}
        _, detected = load_config_with_path()
        self.config_path = Path(config_path or detected or _get_mdl_config_path())
        self.engine_config_path: str | None = None

        from importlib.metadata import PackageNotFoundError, version

        try:
            release_version = version("music-downloader")
        except PackageNotFoundError:
            release_version = "development"
        self.version_text = (
            f"v{release_version}"
            if release_version and release_version[0].isdigit()
            else release_version
        )

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Unified 40px top tab bar with quiet right-corner Engine picker
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        corner = QWidget()
        corner.setObjectName("tabCorner")
        corner.setFixedHeight(36)
        corner_layout = QHBoxLayout(corner)
        corner_layout.setContentsMargins(0, 0, 14, 0)
        corner_layout.setSpacing(0)
        self.engine_button = QPushButton("Engine: Default ▾")
        self.engine_button.setObjectName("engineLink")
        self.engine_button.setToolTip(
            f"Music Downloader {self.version_text} · Using default streamrip configuration"
        )
        self.engine_button.clicked.connect(self.choose_engine_config)
        self.engine_label = self.engine_button
        corner_layout.addWidget(self.engine_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.tabs.setCornerWidget(corner, Qt.Corner.TopRightCorner)
        root_layout.addWidget(self.tabs, 1)

        self._build_download_tab()
        self._build_queue_tab()
        self.build_config_tab()
        self._setup_shortcuts()

        self.search_button.clicked.connect(self.search)
        self.download_button.clicked.connect(self.download)
        self.queue_button.clicked.connect(self.queue_selected)
        self.cancel_button.clicked.connect(self.cancel)
        self.start_button.clicked.connect(self.start_queue)
        self.stop_button.clicked.connect(self.cancel)
        self.query.returnPressed.connect(self.search)
        self.query.textChanged.connect(self._sync_action_states)
        self.results.itemSelectionChanged.connect(self._sync_action_states)
        self.queue_table.itemSelectionChanged.connect(self._sync_action_states)

        # Apply QSS after all widgets and dynamic properties are constructed.
        self.setStyleSheet(APP_STYLESHEET)
        self._sync_action_states()

    def _make_checkbox(self, label: str = "", checked: bool = False) -> QCheckBox:
        box = QCheckBox(label)
        box.setChecked(checked)
        box.setStyle(self._studio_style)
        return box

    def _make_spinbox(self, minimum: int, maximum: int, value: int) -> QSpinBox:
        lo = min(minimum, value)
        hi = max(maximum, value)
        spin = QSpinBox()
        spin.setRange(lo, hi)
        spin.setValue(value)
        spin.setStyle(self._studio_style)
        return spin

    def _make_empty_panel(self, title: str, hint: str) -> QFrame:
        panel = QFrame()
        panel.setObjectName("emptyState")
        layout = QVBoxLayout(panel)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(6)
        t = QLabel(title)
        t.setObjectName("emptyTitle")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        h = QLabel(hint)
        h.setObjectName("emptyHint")
        h.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(t)
        layout.addWidget(h)
        return panel

    def _build_download_tab(self) -> None:
        download = QWidget()
        outer = QVBoxLayout(download)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        workspace = QWidget()
        controls = QVBoxLayout(workspace)
        controls.setContentsMargins(20, 16, 20, 14)
        controls.setSpacing(12)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.query = QLineEdit()
        self.query.setPlaceholderText(
            "Search artist or track, or paste a Spotify / SoundCloud link…"
        )
        self.query.setFixedHeight(36)
        search_row.addWidget(self.query, 1)
        self.search_button = _set_variant(QPushButton("Search"), "primary")
        self.search_button.setFixedHeight(36)
        search_row.addWidget(self.search_button)
        controls.addLayout(search_row)

        options_row = QHBoxLayout()
        options_row.setSpacing(8)
        self.download_button = _set_variant(QPushButton("Download"), "secondary")
        self.queue_button = _set_variant(QPushButton("Queue selected"), "secondary")
        self.cancel_button = _set_variant(QPushButton("Cancel"), "destructive")
        options_row.addWidget(self.download_button)
        options_row.addWidget(self.queue_button)
        options_row.addWidget(self.cancel_button)
        options_row.addStretch(1)

        limit_label = QLabel("Limit")
        limit_label.setObjectName("mutedCaption")
        options_row.addWidget(limit_label)
        self.limit = self._make_spinbox(1, 200, 10)
        self.limit.setFixedWidth(68)
        options_row.addWidget(self.limit)

        retries_label = QLabel("Retries")
        retries_label.setObjectName("mutedCaption")
        options_row.addWidget(retries_label)
        self.retries = self._make_spinbox(0, 10, 0)
        self.retries.setFixedWidth(62)
        options_row.addWidget(self.retries)

        self.verbose = self._make_checkbox("Verbose")
        options_row.addWidget(self.verbose)
        controls.addLayout(options_row)

        self.results = QTreeWidget()
        self.results.setHeaderLabels(["Artist / Album / Track", "Duration", "Explicit"])
        self.results.setAlternatingRowColors(True)
        self.results.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.results.setUniformRowHeights(True)
        tree_header = self.results.header()
        tree_header.setStretchLastSection(False)
        tree_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        tree_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        tree_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.results.setColumnWidth(1, 84)
        self.results.setColumnWidth(2, 72)

        self.results_stack = QStackedWidget()
        self.results_stack.addWidget(
            self._make_empty_panel(
                "Search Deezer or paste a Spotify / SoundCloud link",
                "Press Enter to search  ·  Ctrl/Cmd+F to focus  ·  Select tracks to download or add to queue",
            )
        )
        self.results_stack.addWidget(self.results)
        self.results_stack.setCurrentIndex(0)

        self.log_drawer = QFrame()
        self.log_drawer.setObjectName("logDrawer")
        log_layout = QVBoxLayout(self.log_drawer)
        log_layout.setContentsMargins(10, 6, 10, 6)
        log_layout.setSpacing(4)
        self.log = QTextEdit()
        self.log.setObjectName("activityLog")
        self.log.setReadOnly(True)
        log_layout.addWidget(self.log, 1)
        self.log_drawer.setVisible(False)
        self.log.setVisible(False)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.addWidget(self.results_stack)
        self.splitter.addWidget(self.log_drawer)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setCollapsible(0, False)
        controls.addWidget(self.splitter, 1)
        outer.addWidget(workspace, 1)

        status_bar = QFrame()
        status_bar.setObjectName("bottomBar")
        status_bar.setFixedHeight(30)
        sb_layout = QHBoxLayout(status_bar)
        sb_layout.setContentsMargins(20, 0, 20, 0)
        self.download_status = QLabel("Ready  ·  0 queued")
        sb_layout.addWidget(self.download_status)
        sb_layout.addStretch(1)
        self.show_log = self._make_checkbox("Activity log", checked=False)
        self.show_log.setObjectName("logToggle")
        self.show_log.toggled.connect(self._toggle_log_drawer)
        sb_layout.addWidget(self.show_log)
        outer.addWidget(status_bar)

        self.tabs.addTab(download, "Download")

    def _build_queue_tab(self) -> None:
        queue = QWidget()
        outer = QVBoxLayout(queue)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        workspace = QWidget()
        queue_layout = QVBoxLayout(workspace)
        queue_layout.setContentsMargins(20, 16, 20, 14)
        queue_layout.setSpacing(12)

        queue_toolbar = QHBoxLayout()
        queue_toolbar.setSpacing(8)
        self.start_button = _set_variant(QPushButton("Start queue"), "primary")
        self.stop_button = _set_variant(QPushButton("Stop"), "destructive")
        self.retry_button = _set_variant(QPushButton("Retry"), "secondary")
        self.retry_button.clicked.connect(self.retry_selected)
        self.rematch_button = _set_variant(QPushButton("Rematch"), "secondary")
        self.rematch_button.clicked.connect(self.rematch_selected)
        self.remove_button = _set_variant(QPushButton("Remove"), "ghost")
        self.remove_button.clicked.connect(self.remove_selected)
        self.clear_finished_button = _set_variant(
            QPushButton("Clear finished"), "ghost"
        )
        self.clear_finished_button.clicked.connect(self.clear_finished)
        for btn in (
            self.start_button,
            self.stop_button,
            self.retry_button,
            self.rematch_button,
            self.remove_button,
            self.clear_finished_button,
        ):
            queue_toolbar.addWidget(btn)
        queue_toolbar.addStretch(1)
        self.import_batch_button = _set_variant(
            QPushButton("Import batch…"), "secondary"
        )
        self.import_batch_button.clicked.connect(self.import_batch)
        self.export_button = _set_variant(QPushButton("Export JSON…"), "ghost")
        self.export_button.clicked.connect(self.export_results)
        queue_toolbar.addWidget(self.import_batch_button)
        queue_toolbar.addWidget(self.export_button)
        queue_layout.addLayout(queue_toolbar)

        self.queue_table = QTableWidget(0, 3)
        self.queue_table.setHorizontalHeaderLabels(
            ["Track / Source", "Status", "Progress"]
        )
        self.queue_table.setAlternatingRowColors(True)
        self.queue_table.setShowGrid(False)
        self.queue_table.verticalHeader().setVisible(False)
        self.queue_table.verticalHeader().setDefaultSectionSize(40)
        self.queue_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.queue_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.queue_table.setItemDelegateForColumn(
            1, StatusBadgeDelegate(self.queue_table)
        )
        q_header = self.queue_table.horizontalHeader()
        q_header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        q_header.setStretchLastSection(False)
        q_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        q_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        q_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.queue_table.setColumnWidth(1, 138)
        self.queue_table.setColumnWidth(2, 172)

        self.queue_stack = QStackedWidget()
        self.queue_stack.addWidget(
            self._make_empty_panel(
                "Queue is empty",
                "Select tracks from Download or import a .txt batch file to queue multiple links",
            )
        )
        self.queue_stack.addWidget(self.queue_table)
        self.queue_stack.setCurrentIndex(0)
        queue_layout.addWidget(self.queue_stack, 1)
        outer.addWidget(workspace, 1)

        summary_bar = QFrame()
        summary_bar.setObjectName("bottomBar")
        summary_bar.setFixedHeight(30)
        summary_layout = QHBoxLayout(summary_bar)
        summary_layout.setContentsMargins(20, 0, 20, 0)
        self.queue_summary = QLabel("0 queued items")
        summary_layout.addWidget(self.queue_summary)
        summary_layout.addStretch(1)
        self.queue_output_label = QLabel("")
        self.queue_output_label.setObjectName("bottomBarMuted")
        summary_layout.addWidget(self.queue_output_label)
        outer.addWidget(summary_bar)

        self.tabs.addTab(queue, "Queue")

    def _setup_shortcuts(self) -> None:
        focus_search = QShortcut(QKeySequence("Ctrl+F"), self)
        focus_search.activated.connect(self._focus_search)

        quick_run = QShortcut(QKeySequence("Ctrl+Return"), self)
        quick_run.activated.connect(self._trigger_primary_action)

        esc_cancel = QShortcut(QKeySequence("Escape"), self)
        esc_cancel.activated.connect(self._cancel_if_running)

        save_cfg = QShortcut(QKeySequence("Ctrl+S"), self)
        save_cfg.activated.connect(self._save_if_config_tab)

        del_row = QShortcut(
            QKeySequence("Delete"),
            self.queue_table,
            context=Qt.ShortcutContext.WidgetWithChildrenShortcut,
        )
        del_row.activated.connect(self.remove_selected)

    def _focus_search(self) -> None:
        self.tabs.setCurrentIndex(0)
        self.query.setFocus()
        self.query.selectAll()

    def _trigger_primary_action(self) -> None:
        if self.tabs.currentIndex() == 0:
            self.download()
        elif self.tabs.currentIndex() == 1 and self.start_button.isEnabled():
            self.start_queue()

    def _cancel_if_running(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.cancel()

    def _save_if_config_tab(self) -> None:
        if self.tabs.currentIndex() == 2:
            self.save_config()

    def _toggle_log_drawer(self, visible: bool) -> None:
        self.log_drawer.setVisible(visible)
        self.log.setVisible(visible)
        if visible:
            total = max(self.splitter.height(), 540)
            log_h = max(130, total // 4)
            self.splitter.setSizes([total - log_h, log_h])

    def _sync_action_states(self) -> None:
        running = self.worker is not None and self.worker.isRunning()
        has_query = bool(self.query.text().strip())
        selected_tracks = self.selected_candidates()
        has_selection = bool(selected_tracks)

        self.search_button.setEnabled(not running and has_query)
        self.download_button.setEnabled(not running and (has_selection or has_query))
        self.queue_button.setEnabled(not running and has_selection)
        self.cancel_button.setEnabled(running)
        self.download_button.setProperty(
            "variant", "primary" if (has_selection and not running) else "secondary"
        )
        _repolish(self.download_button)

        pending_count = sum(
            1
            for item in self.queue_items
            if str(item.get("status", "")).lower() == "pending"
        )
        finished_count = sum(
            1
            for item in self.queue_items
            if str(item.get("status", "")).lower()
            in ("downloaded", "skipped", "cancelled")
        )
        has_outcomes = any(item.get("outcomes") for item in self.queue_items)
        sel_rows = (
            [idx.row() for idx in self.queue_table.selectionModel().selectedRows()]
            if self.queue_table.selectionModel() is not None
            else []
        )

        self.start_button.setEnabled(not running and pending_count > 0)
        self.stop_button.setEnabled(running)
        self.retry_button.setEnabled(not running and bool(sel_rows))
        self.rematch_button.setEnabled(not running and len(sel_rows) == 1)
        self.remove_button.setEnabled(not running and bool(sel_rows))
        self.clear_finished_button.setEnabled(not running and finished_count > 0)
        self.import_batch_button.setEnabled(not running)
        self.export_button.setEnabled(has_outcomes)

        q_total = len(self.queue_items)
        if running:
            self.download_status.setText(f"Working…  ·  {q_total} queued")
        elif has_selection:
            self.download_status.setText(
                f"{len(selected_tracks)} selected  ·  {q_total} queued"
            )
        else:
            self.download_status.setText(f"Ready  ·  {q_total} queued")

    def _set_row_status(self, row: int, status: str) -> None:
        item = self.queue_table.item(row, 1)
        if item is None:
            item = QTableWidgetItem(status)
            self.queue_table.setItem(row, 1, item)
        else:
            item.setText(status)
        self._update_queue_summary()

    def _set_progress_state(
        self, row: int, state: str, value: int = 0, indeterminate: bool = False
    ) -> None:
        progress = self.queue_table.cellWidget(row, 2)
        if progress is None:
            return
        if indeterminate:
            progress.setRange(0, 0)
        else:
            progress.setRange(0, 100)
            progress.setValue(value)
        progress.setProperty("state", state)
        _repolish(progress)

    def _update_queue_summary(self) -> None:
        total = len(self.queue_items)
        self.queue_stack.setCurrentIndex(1 if total > 0 else 0)
        if total == 0:
            self.queue_summary.setText("0 queued items")
        else:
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
            self.queue_summary.setText("  ·  ".join(parts))
        self._sync_action_states()

    def _refresh_queue_output_label(
        self, document: dict[str, Any] | None = None
    ) -> None:
        folder = None
        if isinstance(document, dict):
            folder = document.get("downloads", {}).get("folder")
        if folder:
            self.queue_output_label.setText(f"Output: {_shorten_path(folder, 42)}")
            self.queue_output_label.setToolTip(str(folder))
        else:
            self.queue_output_label.setText("")
            self.queue_output_label.setToolTip("")

    def _build_section_page(self, section: str, values: dict[str, Any]) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 20, 28, 24)
        layout.setSpacing(14)

        title_text, desc_text = SECTION_TITLES.get(
            section,
            (
                section.replace("_", " ").title(),
                f"Inherited streamrip [{section}] settings.",
            ),
        )
        title = QLabel(title_text)
        title.setObjectName("sectionTitle")
        layout.addWidget(title)
        desc = QLabel(desc_text)
        desc.setObjectName("mutedCaption")
        layout.addWidget(desc)

        rule = QFrame()
        rule.setObjectName("hairline")
        layout.addWidget(rule)

        form_host = QWidget()
        form_host.setMaximumWidth(680)
        form = QVBoxLayout(form_host)
        form.setContentsMargins(0, 4, 0, 0)
        form.setSpacing(14)

        for key, value in values.items():
            if isinstance(value, bool):
                widget: QWidget = self._make_checkbox("Enabled", checked=value)
                widget.toggled.connect(self._mark_config_dirty)
            elif section == "deezer" and key == "quality" and isinstance(value, int):
                combo = QualityComboBox()
                combo.setValue(value)
                combo.setStyle(self._studio_style)
                combo.setFixedWidth(220)
                combo.currentIndexChanged.connect(self._mark_config_dirty)
                widget = combo
            elif isinstance(value, int) and -(2**31) <= value < 2**31:
                lo, hi = KNOWN_SPIN_BOUNDS.get((section, key), (-(2**31), 2**31 - 1))
                spin = self._make_spinbox(lo, hi, value)
                spin.setFixedWidth(160)
                spin.valueChanged.connect(self._mark_config_dirty)
                widget = spin
            elif isinstance(value, (str, float, list)):
                edit = QLineEdit()
                edit.setText(
                    tomlkit.dumps({"value": value}).split("=", 1)[1].strip()
                    if isinstance(value, list)
                    else str(value)
                )
                is_secret = any(
                    word in key for word in ("arl", "secret", "token", "password")
                )
                if is_secret:
                    edit.setEchoMode(QLineEdit.EchoMode.Password)
                edit.textChanged.connect(self._mark_config_dirty)
                widget = edit
            else:
                continue

            self.config_widgets[(section, key)] = widget
            self.original_values[(section, key)] = value
            help_text = CONFIG_TOOLTIPS.get(
                (section, key),
                f"{section}.{key}: see docs/configuration.md for supported behavior.",
            )
            widget.setToolTip(help_text)

            row = QHBoxLayout()
            row.setSpacing(16)
            meta = QVBoxLayout()
            meta.setSpacing(2)
            label_text = CONFIG_LABELS.get(
                (section, key), key.replace("_", " ").title()
            )
            lbl = QLabel(label_text)
            lbl.setObjectName("fieldLabel")
            hlp = QLabel(help_text)
            hlp.setObjectName("fieldHelper")
            hlp.setWordWrap(True)
            meta.addWidget(lbl)
            meta.addWidget(hlp)
            meta_wrap = QWidget()
            meta_wrap.setLayout(meta)
            meta_wrap.setMinimumWidth(240)
            row.addWidget(meta_wrap, 1)

            ctrl_box = QHBoxLayout()
            ctrl_box.setContentsMargins(0, 0, 0, 0)
            ctrl_box.setSpacing(6)
            if isinstance(widget, QLineEdit):
                ctrl_box.addWidget(widget, 1)
            else:
                ctrl_box.addWidget(widget)
                ctrl_box.addStretch(1)

            if (
                isinstance(widget, QLineEdit)
                and widget.echoMode() == QLineEdit.EchoMode.Password
            ):
                reveal = _set_variant(QPushButton("Show"), "ghost")
                reveal.setFixedWidth(64)

                def _toggle_secret(
                    checked: bool = False,
                    e: QLineEdit = widget,
                    b: QPushButton = reveal,
                ) -> None:
                    hidden = e.echoMode() == QLineEdit.EchoMode.Password
                    e.setEchoMode(
                        QLineEdit.EchoMode.Normal
                        if hidden
                        else QLineEdit.EchoMode.Password
                    )
                    b.setText("Hide" if hidden else "Show")

                reveal.clicked.connect(_toggle_secret)
                ctrl_box.addWidget(reveal)
            elif (
                section == "downloads"
                and key == "folder"
                and isinstance(widget, QLineEdit)
            ):
                browse = _set_variant(QPushButton("Browse…"), "secondary")

                def _pick_folder(checked: bool = False, e: QLineEdit = widget) -> None:
                    picked = QFileDialog.getExistingDirectory(
                        self, "Download folder", e.text()
                    )
                    if picked:
                        e.setText(picked)

                browse.clicked.connect(_pick_folder)
                ctrl_box.addWidget(browse)

            ctrl_wrap = QWidget()
            ctrl_wrap.setLayout(ctrl_box)
            ctrl_wrap.setMinimumWidth(280)
            row.addWidget(ctrl_wrap, 1)
            form.addLayout(row)

        layout.addWidget(form_host)
        layout.addStretch(1)
        scroll.setWidget(page)
        return scroll

    def _select_config_section(self, section: str) -> None:
        if section not in self._config_section_pages:
            return
        self.config_pages.setCurrentWidget(self._config_section_pages[section])
        for sec, btn in self._config_nav_buttons.items():
            btn.setProperty("active", "true" if sec == section else "false")
            _repolish(btn)

    def _mark_config_dirty(self, *_args: Any) -> None:
        if getattr(self, "_loading_config", False):
            return
        self.config_status.setProperty("error", "false")
        self.config_status.setProperty("dirty", "true")
        self.config_status.setText("Unsaved changes")
        _repolish(self.config_status)

    def _clear_layout(self, layout: Any) -> None:
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def reload_config_fields(self) -> None:
        self._loading_config = True
        try:
            self.config_widgets.clear()
            self.original_values.clear()
            self._config_nav_buttons.clear()
            self._config_section_pages = {}
            self._clear_layout(self._rail_layout)
            while self.config_pages.count():
                w = self.config_pages.widget(0)
                self.config_pages.removeWidget(w)
                w.deleteLater()

            self.other_sections_toggle = None
            self.other_sections_container = None

            try:
                document = tomlkit.parse(self.config_path.read_text(encoding="utf-8"))
                self._refresh_queue_output_label(document)
                sections = [
                    (sec, vals)
                    for sec, vals in document.items()
                    if isinstance(vals, dict) and vals
                ]
                core_order = {
                    name: idx for idx, name in enumerate(CORE_CONFIG_SECTIONS)
                }
                core_sections = sorted(
                    [(s, v) for s, v in sections if s in core_order],
                    key=lambda pair: core_order[pair[0]],
                )
                other_sections = [(s, v) for s, v in sections if s not in core_order]

                if core_sections:
                    core_hdr = QLabel("CORE")
                    core_hdr.setObjectName("railHeading")
                    self._rail_layout.addWidget(core_hdr)
                    for sec, vals in core_sections:
                        page = self._build_section_page(sec, vals)
                        self._config_section_pages[sec] = page
                        self.config_pages.addWidget(page)
                        btn = QPushButton(SECTION_TITLES.get(sec, (sec.title(), ""))[0])
                        btn.setProperty("role", "sidebarNav")
                        btn.clicked.connect(
                            lambda _=False, s=sec: self._select_config_section(s)
                        )
                        self._config_nav_buttons[sec] = btn
                        self._rail_layout.addWidget(btn)

                if other_sections:
                    sep = QFrame()
                    sep.setObjectName("hairline")
                    self._rail_layout.addWidget(sep)
                    toggle = QPushButton(f"▸  Other engines ({len(other_sections)})")
                    toggle.setObjectName("collapseToggle")
                    toggle.setCheckable(True)
                    toggle.setChecked(False)

                    other_box = QWidget()
                    other_layout = QVBoxLayout(other_box)
                    other_layout.setContentsMargins(0, 0, 0, 0)
                    other_layout.setSpacing(2)
                    for sec, vals in other_sections:
                        page = self._build_section_page(sec, vals)
                        self._config_section_pages[sec] = page
                        self.config_pages.addWidget(page)
                        btn = QPushButton(sec.replace("_", " ").title())
                        btn.setProperty("role", "sidebarNav")
                        btn.clicked.connect(
                            lambda _=False, s=sec: self._select_config_section(s)
                        )
                        self._config_nav_buttons[sec] = btn
                        other_layout.addWidget(btn)
                    other_box.setVisible(False)

                    def _toggle_other(
                        expanded: bool, count: int = len(other_sections)
                    ) -> None:
                        other_box.setVisible(expanded)
                        arrow = "▾" if expanded else "▸"
                        toggle.setText(f"{arrow}  Other engines ({count})")

                    toggle.toggled.connect(_toggle_other)
                    self.other_sections_toggle = toggle
                    self.other_sections_container = other_box
                    self._rail_layout.addWidget(toggle)
                    self._rail_layout.addWidget(other_box)

                self._rail_layout.addStretch(1)
                first_sec = (
                    core_sections[0][0]
                    if core_sections
                    else (other_sections[0][0] if other_sections else None)
                )
                if first_sec is not None:
                    self._select_config_section(first_sec)
            except Exception:
                self._refresh_queue_output_label(None)
                err_page = self._make_empty_panel(
                    "No readable configuration file",
                    "Click Setup wizard… or run mdl --setup to create mdl-config.toml",
                )
                self.config_pages.addWidget(err_page)
        finally:
            self._loading_config = False

    def build_config_tab(self) -> None:
        tab = QWidget()
        outer = QVBoxLayout(tab)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        body = QWidget()
        split = QHBoxLayout(body)
        split.setContentsMargins(0, 0, 0, 0)
        split.setSpacing(0)

        rail_scroll = QScrollArea()
        rail_scroll.setWidgetResizable(True)
        rail_scroll.setFixedWidth(208)
        rail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rail = QFrame()
        rail.setObjectName("configRail")
        self._rail_layout = QVBoxLayout(rail)
        self._rail_layout.setContentsMargins(12, 14, 12, 14)
        self._rail_layout.setSpacing(4)
        rail_scroll.setWidget(rail)
        split.addWidget(rail_scroll)

        right_col = QWidget()
        right_layout = QVBoxLayout(right_col)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        action_bar = QFrame()
        action_layout = QHBoxLayout(action_bar)
        action_layout.setContentsMargins(28, 12, 28, 10)
        action_layout.setSpacing(8)
        self.config_status = QLabel("")
        self.config_status.setObjectName("configStatus")
        action_layout.addWidget(self.config_status, 1)
        setup = _set_variant(QPushButton("Setup wizard…"), "secondary")
        setup.clicked.connect(self.run_setup)
        save = _set_variant(QPushButton("Save config"), "primary")
        save.clicked.connect(self.save_config)
        action_layout.addWidget(setup)
        action_layout.addWidget(save)
        right_layout.addWidget(action_bar)

        self.config_pages = QStackedWidget()
        right_layout.addWidget(self.config_pages, 1)
        split.addWidget(right_col, 1)
        outer.addWidget(body, 1)

        footer = QFrame()
        footer.setObjectName("bottomBar")
        footer.setFixedHeight(30)
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(20, 0, 20, 0)
        self.config_path_label = QLabel(_shorten_path(self.config_path, 60))
        self.config_path_label.setToolTip(str(self.config_path))
        f_layout.addWidget(self.config_path_label)
        f_layout.addStretch(1)
        ver_label = QLabel(self.version_text)
        ver_label.setObjectName("bottomBarMuted")
        f_layout.addWidget(ver_label)
        outer.addWidget(footer)

        self.reload_config_fields()
        self.tabs.addTab(tab, "Config")

    def run_setup(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        dialog = WorkerDialog(self)
        dialog.setWindowTitle("Setup Music Downloader")
        dialog.setMinimumWidth(540)
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(14)

        hdr = QLabel("Setup Music Downloader")
        hdr.setObjectName("sectionTitle")
        outer.addWidget(hdr)
        sub = QLabel(
            "Configure your Deezer ARL cookie, download folder, and default audio quality."
        )
        sub.setObjectName("mutedCaption")
        outer.addWidget(sub)

        try:
            existing = (
                tomlkit.parse(self.config_path.read_text(encoding="utf-8"))
                if self.config_path.exists()
                else {}
            )
        except Exception as error:
            self._set_config_status(f"Error: {error}", is_error=True)
            return

        form = QFormLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)

        arl = QLineEdit(existing.get("deezer", {}).get("arl", ""))
        arl.setEchoMode(QLineEdit.EchoMode.Password)
        arl_row = QHBoxLayout()
        arl_row.setSpacing(8)
        arl_row.addWidget(arl, 1)
        show_arl = _set_variant(QPushButton("Show"), "ghost")
        show_arl.setAutoDefault(False)
        show_arl.setDefault(False)

        def _toggle_arl() -> None:
            hidden = arl.echoMode() == QLineEdit.EchoMode.Password
            arl.setEchoMode(
                QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password
            )
            show_arl.setText("Hide" if hidden else "Show")

        show_arl.clicked.connect(_toggle_arl)
        arl_row.addWidget(show_arl)
        form.addRow("Deezer ARL", arl_row)

        folder = QLineEdit(
            existing.get("downloads", {}).get(
                "folder", str(Path.home() / "Music" / "Music Downloader")
            )
        )
        folder_row = QHBoxLayout()
        folder_row.setSpacing(8)
        folder_row.addWidget(folder, 1)
        browse = _set_variant(QPushButton("Browse…"), "secondary")
        browse.setAutoDefault(False)
        browse.setDefault(False)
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

        quality = QualityComboBox()
        quality.setValue(int(existing.get("deezer", {}).get("quality", 1)))
        quality.setStyle(self._studio_style)
        quality.setFixedWidth(220)
        form.addRow("Audio quality", quality)
        outer.addLayout(form)

        error_label = QLabel("")
        error_label.setObjectName("inlineError")
        error_label.setWordWrap(True)
        outer.addWidget(error_label)

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel_btn = _set_variant(QPushButton("Cancel"), "ghost")
        cancel_btn.setAutoDefault(False)
        cancel_btn.setDefault(False)
        cancel_btn.clicked.connect(dialog.reject)
        save_btn = _set_variant(QPushButton("Validate and save"), "primary")
        save_btn.setAutoDefault(False)
        save_btn.setDefault(False)
        footer.addWidget(cancel_btn)
        footer.addWidget(save_btn)
        outer.addLayout(footer)
        dialog.setStyleSheet(APP_STYLESHEET)

        validated_arl = ""

        def finish(valid: bool, message: str) -> None:
            save_btn.setEnabled(True)
            if dialog.worker is not None and dialog.worker.cancel_requested:
                return
            if not valid:
                error_label.setText(
                    "Deezer rejected this ARL cookie. Check the value and try again."
                )
                return
            try:
                _write_or_update_config(
                    self.config_path,
                    {
                        "arl": validated_arl,
                        "folder": folder.text().strip(),
                        "quality": quality.value(),
                    },
                )
                dialog.accept()
                self.reload_config_fields()
                self._set_config_status("Setup saved")
            except Exception as error:
                error_label.setText(f"Could not save config: {error}")

        def submit() -> None:
            nonlocal validated_arl
            if dialog.worker is not None and dialog.worker.isRunning():
                return
            if not arl.text().strip():
                error_label.setText("Enter a Deezer ARL cookie before saving.")
                return
            error_label.setText("")
            save_btn.setEnabled(False)
            validated_arl = arl.text().strip()
            dialog.worker = Worker("validate", validated_arl)
            dialog.worker.setParent(dialog)
            dialog.worker.completed.connect(finish)
            dialog.worker.start()

        save_btn.clicked.connect(submit)
        dialog.exec()

    def _set_config_status(self, message: str, *, is_error: bool = False) -> None:
        self.config_status.setProperty("error", "true" if is_error else "false")
        self.config_status.setProperty("dirty", "false")
        self.config_status.setText(message)
        _repolish(self.config_status)

    def save_config(self) -> None:
        try:
            document = tomlkit.parse(self.config_path.read_bytes().decode("utf-8"))
            changed = []
            external_changes = []
            for (section, key), widget in self.config_widgets.items():
                original = self.original_values[(section, key)]
                if isinstance(widget, QCheckBox):
                    value = widget.isChecked()
                elif isinstance(widget, (QSpinBox, QualityComboBox)):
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
            self._refresh_queue_output_label(document)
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
        mono = _mono_font(12)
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
                album_item.setForeground(0, QColor(TOKENS["text_secondary"]))
                albums[album_key] = album_item
            item = QTreeWidgetItem(
                albums[album_key],
                [
                    candidate["title"],
                    f"{candidate['duration'] // 60}:{candidate['duration'] % 60:02d}"
                    if isinstance(candidate.get("duration"), int)
                    and candidate["duration"] > 0
                    else "",
                    "Yes" if candidate.get("explicit") else "",
                ],
            )
            item.setFont(1, mono)
            item.setTextAlignment(
                1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            item.setTextAlignment(2, Qt.AlignmentFlag.AlignCenter)
            item.setForeground(1, QColor(TOKENS["text_secondary"]))
            if candidate.get("explicit"):
                item.setForeground(2, QColor(TOKENS["warning_fg"]))
            item.setData(0, Qt.ItemDataRole.UserRole, candidate)
        self.results.expandAll()
        self.results_stack.setCurrentIndex(1 if candidates else 0)
        self._sync_action_states()

    def selected_candidates(self) -> list[dict]:
        candidates = {}

        def collect(item: QTreeWidgetItem) -> None:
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
        self.worker.start()
        self._sync_action_states()

    def _make_progress_bar(self) -> QProgressBar:
        progress = QProgressBar()
        progress.setRange(0, 100)
        progress.setValue(0)
        progress.setTextVisible(False)
        progress.setProperty("state", "idle")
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
                self.queue_table.setItem(row, 1, QTableWidgetItem("Pending"))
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
            name = Path(path).name
            if len(name) > 22:
                name = name[:19] + "…"
            self.engine_button.setText(f"Engine: {name} ▾")
            self.engine_button.setToolTip(
                f"Music Downloader {self.version_text} · Engine config: {path}"
            )
            self.engine_button.adjustSize()
            self.tabs.updateGeometry()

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
            return
        text = self.query.text().strip()
        if not text:
            return
        if is_spotify_link(text) or is_soundcloud_link(text):
            self.queue_items.append({"query": text, "status": "Pending"})
            row = self.queue_table.rowCount()
            self.queue_table.insertRow(row)
            self.queue_table.setItem(row, 0, QTableWidgetItem(text))
            self.queue_table.setItem(row, 1, QTableWidgetItem("Pending"))
            self.queue_table.setCellWidget(row, 2, self._make_progress_bar())
            self._update_queue_summary()
            self.tabs.setCurrentIndex(1)
            self.start_queue()
        else:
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
            self.queue_table.setItem(row, 1, QTableWidgetItem("Pending"))
            self.queue_table.setCellWidget(row, 2, self._make_progress_bar())
        self._update_queue_summary()

    def remove_selected(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        if self.queue_table.selectionModel() is None:
            return
        rows = sorted(
            {idx.row() for idx in self.queue_table.selectionModel().selectedRows()},
            reverse=True,
        )
        for row in rows:
            if 0 <= row < len(self.queue_items):
                self.queue_items.pop(row)
                self.queue_table.removeRow(row)
        self._update_queue_summary()

    def clear_finished(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            return
        for row in range(len(self.queue_items) - 1, -1, -1):
            if str(self.queue_items[row].get("status", "")).lower() in (
                "downloaded",
                "skipped",
                "cancelled",
            ):
                self.queue_items.pop(row)
                self.queue_table.removeRow(row)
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
        self._set_progress_state(row, "idle", value=0)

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
                self._set_progress_state(row, "idle", value=0)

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
        dialog.resize(620, 440)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        hdr = QLabel("Rematch track")
        hdr.setObjectName("sectionTitle")
        layout.addWidget(hdr)

        search_bar = QHBoxLayout()
        search_bar.setSpacing(8)
        initial_query = f"{candidate['artist']} {candidate['title']}".strip()
        query = QLineEdit(initial_query)
        query.setFixedHeight(36)
        search_bar.addWidget(query, 1)
        search_btn = _set_variant(QPushButton("Search"), "secondary")
        search_btn.setFixedHeight(36)
        search_btn.setAutoDefault(False)
        search_btn.setDefault(False)
        search_bar.addWidget(search_btn)
        layout.addLayout(search_bar)

        choices = QTreeWidget()
        choices.setHeaderLabels(["Track / Artist / Album", "Duration", "Source"])
        choices.setAlternatingRowColors(True)
        choices.setRootIsDecorated(False)
        choices.setUniformRowHeights(True)
        c_hdr = choices.header()
        c_hdr.setStretchLastSection(False)
        c_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        c_hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        c_hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        choices.setColumnWidth(1, 86)
        choices.setColumnWidth(2, 92)
        layout.addWidget(choices, 1)

        error_label = QLabel("")
        error_label.setObjectName("inlineError")
        error_label.setWordWrap(True)
        layout.addWidget(error_label)

        footer = QHBoxLayout()
        footer.addStretch(1)
        cancel_btn = _set_variant(QPushButton("Cancel"), "ghost")
        cancel_btn.setAutoDefault(False)
        cancel_btn.setDefault(False)
        cancel_btn.clicked.connect(dialog.reject)
        select_btn = _set_variant(QPushButton("Use selected match"), "primary")
        select_btn.setEnabled(False)
        select_btn.setAutoDefault(False)
        select_btn.setDefault(False)
        footer.addWidget(cancel_btn)
        footer.addWidget(select_btn)
        layout.addLayout(footer)
        dialog.setStyleSheet(APP_STYLESHEET)

        worker = None
        mono = _mono_font(12)

        def sync_select() -> None:
            busy = worker is not None and worker.isRunning()
            select_btn.setEnabled(not busy and choices.currentItem() is not None)

        def found(candidates: list[dict]) -> None:
            choices.clear()
            for result in candidates:
                dur = (
                    f"{result['duration'] // 60}:{result['duration'] % 60:02d}"
                    if isinstance(result.get("duration"), int)
                    and result["duration"] > 0
                    else ""
                )
                src = "SoundCloud" if "soundcloud_track" in result else "Deezer"
                item = QTreeWidgetItem(
                    choices, [format_track_candidate(result), dur, src]
                )
                item.setFont(1, mono)
                item.setTextAlignment(
                    1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                item.setTextAlignment(
                    2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                )
                item.setForeground(1, QColor(TOKENS["text_secondary"]))
                item.setForeground(2, QColor(TOKENS["text_muted"]))
                item.setData(0, Qt.ItemDataRole.UserRole, result)
            if choices.topLevelItemCount() > 0:
                choices.setCurrentItem(choices.topLevelItem(0))
            else:
                error_label.setText(
                    "No matching tracks found. Try editing the search query."
                )
            sync_select()

        def begin() -> None:
            nonlocal worker
            if worker is not None and worker.isRunning():
                return
            text = query.text().strip()
            if not text:
                error_label.setText("Enter a search query first.")
                return
            error_label.setText("")
            select_btn.setEnabled(False)
            search_btn.setEnabled(False)
            choices.clear()
            worker = Worker(
                "search",
                text,
                self.verbose.isChecked(),
                limit=self.limit.value(),
                engine_config_path=self.engine_config_path,
            )
            dialog.worker = worker
            worker.setParent(dialog)
            worker.candidates.connect(found)
            worker.finished.connect(
                lambda: (search_btn.setEnabled(True), sync_select())
            )
            worker.completed.connect(
                lambda success, message: (
                    error_label.setText(message) if not success else None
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

        search_btn.clicked.connect(begin)
        query.returnPressed.connect(begin)
        choices.itemSelectionChanged.connect(sync_select)
        choices.itemDoubleClicked.connect(lambda *_: choose())
        select_btn.clicked.connect(choose)
        if initial_query:
            QTimer.singleShot(0, begin)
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
                self._set_progress_state(row, "running", indeterminate=True)
                self.start_worker(
                    "download",
                    format_track_candidate(item["candidate"])
                    if "candidate" in item
                    else item["query"],
                    item.get("candidate"),
                )
                return
        self.queue_running = False
        self._sync_action_states()

    def worker_completed(self, success: bool, message: str) -> None:
        self.log.append(message)
        if self.active_row is not None:
            if not success or "outcome" not in self.queue_items[self.active_row]:
                self.queue_items[self.active_row]["status"] = (
                    "cancelled" if message == "Cancelled" else "failed"
                )
            final_status = str(self.queue_items[self.active_row]["status"])
            self._set_row_status(self.active_row, final_status)
            lower = final_status.lower()
            if lower == "downloaded":
                self._set_progress_state(self.active_row, "done", value=100)
            elif lower == "skipped":
                self._set_progress_state(self.active_row, "skipped", value=100)
            else:
                self._set_progress_state(self.active_row, "idle", value=0)
            self.active_row = None
        self._sync_action_states()

    def queue_after_worker(self, owner=None) -> None:
        if owner is not None and self.worker is not owner:
            return
        if self.queue_running:
            self.next_queued()
        else:
            self._sync_action_states()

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
