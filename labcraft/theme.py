"""Westlake Photonics theme engine and Phosphor Duotone icon registry for LabcraftStudio."""

from functools import lru_cache
from pathlib import Path
import tempfile

from PySide6.QtCore import QByteArray, QEvent, QObject, QPoint, QRectF, QSettings, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QComboBox, QFrame, QHBoxLayout, QProxyStyle, QStyle, QToolButton, QToolTip, QWidget
import pyqtgraph as pg

from .ui_language import ui_text

PRODUCT = "LabcraftStudio"
DEFAULT_THEME = "aurora_light"
THEME_ORDER = ("aurora_light", "darkroom", "titanium")

THEME_META = {
    "aurora_light": ("极光亮", "sun"),
    "darkroom": ("暗夜光", "moon"),
    "titanium": ("钛银", "titanium"),
}

THEMES = {
    "aurora_light": {
        "is_dark": False,
        "bg_app": "#f6f8fc",
        "bg_chrome": "#ffffff",
        "bg_panel": "#fafcff",
        "bg_card": "#ffffff",
        "bg_card_subtle": "#f5f8fd",
        "bg_canvas": "#ffffff",
        "bg_input": "#ffffff",
        "bg_hover": "#eef4fb",
        "bg_table_header": "#f4f8fc",
        "bg_table_stripe": "#fbfdff",
        "bg_badge": "#eef3f9",
        "border_subtle": "#eaf0f7",
        "border_default": "#dce5f0",
        "border_strong": "#c2d1e3",
        "text_primary": "#0d1d33",
        "text_secondary": "#465b75",
        "text_muted": "#8496ad",
        "text_on_accent": "#ffffff",
        "accent": "#004990",
        "accent_end": "#1474d6",
        "accent_hover": "#005bb5",
        "accent_active": "#003a73",
        "accent_soft": "#e8f1fa",
        "accent_soft_border": "#9ec2e6",
        "accent_text": "#004990",
        "highlight": "#f18d00",
        "highlight_soft": "#fef4e6",
        "highlight_border": "#f6c47e",
        "highlight_text": "#c26d00",
        "danger": "#d9264e",
        "disabled_bg": "#f0f4f8",
        "disabled_text": "#8a9bb0",
        "icon_stroke": "#294666",
        "icon_fill": "#004990",
        "plot_bg": "#ffffff",
        "plot_fg": "#33465b",
        "plot_title": "#0d1d33",
        "plot_empty": "#647a91",
        "plot_divider": "#243c50",
    },
    "darkroom": {
        "is_dark": True,
        "bg_app": "#060b14",
        "bg_chrome": "#09101d",
        "bg_panel": "#091120",
        "bg_card": "#0d172a",
        "bg_card_subtle": "#111e35",
        "bg_canvas": "#080f1c",
        "bg_input": "#091120",
        "bg_hover": "#14233d",
        "bg_table_header": "#101c32",
        "bg_table_stripe": "#0b1424",
        "bg_badge": "#162642",
        "border_subtle": "#152238",
        "border_default": "#1f3250",
        "border_strong": "#304b75",
        "text_primary": "#eef4fc",
        "text_secondary": "#98aec9",
        "text_muted": "#647b99",
        "text_on_accent": "#ffffff",
        "accent": "#2a85ff",
        "accent_end": "#0058b0",
        "accent_hover": "#4c9aff",
        "accent_active": "#004990",
        "accent_soft": "#12284a",
        "accent_soft_border": "#2b60ad",
        "accent_text": "#74b4ff",
        "highlight": "#ffa21f",
        "highlight_soft": "#2c1e0b",
        "highlight_border": "#8a560f",
        "highlight_text": "#ffbe5c",
        "danger": "#fb7185",
        "disabled_bg": "#101929",
        "disabled_text": "#566a85",
        "icon_stroke": "#bfd2ea",
        "icon_fill": "#2a85ff",
        "plot_bg": "#080f1c",
        "plot_fg": "#9eb5cf",
        "plot_title": "#eef4fc",
        "plot_empty": "#748ca8",
        "plot_divider": "#3b567d",
    },
    "titanium": {
        "is_dark": False,
        "bg_app": "#ebf0f7",
        "bg_chrome": "#f4f7fc",
        "bg_panel": "#f0f4fa",
        "bg_card": "#f9fbfe",
        "bg_card_subtle": "#edf2f9",
        "bg_canvas": "#fbfdff",
        "bg_input": "#ffffff",
        "bg_hover": "#e2eaf5",
        "bg_table_header": "#e9eff8",
        "bg_table_stripe": "#f4f7fc",
        "bg_badge": "#e3ebf5",
        "border_subtle": "#dce5f0",
        "border_default": "#c8d5e6",
        "border_strong": "#adc0d8",
        "text_primary": "#0f2036",
        "text_secondary": "#445973",
        "text_muted": "#7d90a8",
        "text_on_accent": "#ffffff",
        "accent": "#004990",
        "accent_end": "#1c7be0",
        "accent_hover": "#005ab0",
        "accent_active": "#003870",
        "accent_soft": "#dce8f6",
        "accent_soft_border": "#8eb5df",
        "accent_text": "#004990",
        "highlight": "#f18d00",
        "highlight_soft": "#fdf1df",
        "highlight_border": "#f2be72",
        "highlight_text": "#bf6b00",
        "danger": "#d9264e",
        "disabled_bg": "#e4ebf3",
        "disabled_text": "#7e90a6",
        "icon_stroke": "#254363",
        "icon_fill": "#004990",
        "plot_bg": "#fbfdff",
        "plot_fg": "#344a62",
        "plot_title": "#0f2036",
        "plot_empty": "#607790",
        "plot_divider": "#2f4a66",
    },
}

# Phosphor Duotone SVG paths (24x24 viewBox, 1.65px stroke + 0.16 duotone fill)
ICON_PATHS = {
    "sun": (
        '<circle cx="12" cy="12" r="4.2" fill="{fill}" fill-opacity="0.22"/>'
        '<path d="M12 2.5v2.2M12 19.3v2.2M4.8 4.8l1.6 1.6M17.6 17.6l1.6 1.6'
        'M2.5 12h2.2M19.3 12h2.2M4.8 19.2l1.6-1.6M17.6 6.4l1.6-1.6"/>'
    ),
    "moon": (
        '<path d="M20.2 14.5A8.2 8.2 0 0 1 9.5 3.8a8.2 8.2 0 1 0 10.7 10.7Z" '
        'fill="{fill}" fill-opacity="0.22"/>'
    ),
    "titanium": (
        '<polygon points="12,3 20.5,12 12,21 3.5,12" fill="{fill}" fill-opacity="0.18"/>'
        '<path d="M12 3v18M3.5 12h17"/>'
    ),
    "folder_open": (
        '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1H3V7Z" fill="{fill}" fill-opacity="0.18"/>'
        '<path d="M3 10h18l-1.5 7.4A2 2 0 0 1 17.5 19H6.5a2 2 0 0 1-2-1.6L3 10Z"/>'
    ),
    "folder": (
        '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" '
        'fill="{fill}" fill-opacity="0.16"/>'
    ),
    "folder_plus": (
        '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" '
        'fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M12 11v6M9 14h6"/>'
    ),
    "refresh": (
        '<path d="M19.2 12a7.2 7.2 0 1 1-2.1-5.1L19.2 9"/>'
        '<path d="M19.2 5v4h-4"/>'
    ),
    "undo": (
        '<path d="M9 14 4.5 9.5 9 5"/>'
        '<path d="M4.5 9.5h10a5 5 0 0 1 0 10H11"/>'
    ),
    "layers_plus": (
        '<path d="m12 4.5 8 3.8-8 3.8-8-3.8L12 4.5Z" fill="{fill}" fill-opacity="0.18"/>'
        '<path d="m4 12.2 8 3.8 8-3.8"/><path d="M4 16l8 3.8 3.2-1.5"/><path d="M18.5 14.5v5.5M15.8 17.2h5.4"/>'
    ),
    "layout_grid": (
        '<rect x="3.5" y="3.5" width="7" height="7" rx="1.5" fill="{fill}" fill-opacity="0.18"/>'
        '<rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/>'
        '<rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/>'
        '<rect x="13.5" y="13.5" width="7" height="7" rx="1.5" fill="{fill}" fill-opacity="0.18"/>'
    ),
    "save": (
        '<path d="M4 4h13l3 3v13H4Z M8 4v6h8V4 M8 20v-6h8v6"/>'
    ),
    "note_plus": (
        '<path d="M14 21H5V3h10l4 4v5M14 3v5h5M8 12h5M15 17h7M18.5 13.5v7"/>'
    ),
    "plot_plus": (
        '<path d="M3 4v16h17M6 15l4-6 4 4 3-3M18 2v6M15 5h6"/>'
    ),
    "clean_spike": (
        '<path d="M2 16h5L10 3l3 13h8M16 5l5 5m0-5-5 5"/>'
    ),
    "axis_range": (
        '<path d="M4 20V4M4 20h16"/>'
        '<path d="m8 12 3-3 3 4 4-6"/>'
        '<path d="M8 17v3M14 17v3M4 10h3M4 15h3"/>'
    ),
    "fit": (
        '<rect x="8" y="8" width="8" height="8" rx="1.2" fill="{fill}" fill-opacity="0.18"/>'
        '<path d="M4 9V5a1 1 0 0 1 1-1h4M15 4h4a1 1 0 0 1 1 1v4M20 15v4a1 1 0 0 1-1 1h-4M9 20H5a1 1 0 0 1-1-1v-4"/>'
    ),
    "export_img": (
        '<rect x="3" y="4" width="18" height="16" rx="2" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="m7 15 3.5-3.5L14 15l2.5-2.5L21 17"/><circle cx="8.5" cy="9" r="1.2"/>'
    ),
    "export_doc": (
        '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6Z" '
        'fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M14 3v6h6M12 12v6M9.5 14.5 12 12l2.5 2.5"/>'
    ),
    "file_chart": (
        '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6Z" '
        'fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M14 3v6h6"/><path d="M7.5 16.5c1.5 0 2-4.5 3.5-4.5s1.8 4.5 3.5 4.5h2"/>'
    ),
    "file_image": (
        '<rect x="4" y="4" width="16" height="16" rx="2" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="m7 16 3-3 3 3 2.5-2.5L19 17"/><circle cx="9" cy="9" r="1.2"/>'
    ),
    "file_text": (
        '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6Z" '
        'fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M14 3v6h6M8 13h8M8 17h5"/>'
    ),
    "recipe": (
        '<rect x="4" y="4" width="16" height="16" rx="2" fill="{fill}" fill-opacity="0.16"/>'
        '<path d="M7 15c2 0 3-6 5-6s3 6 5 6"/><path d="M7 9h2M15 9h2"/>'
    ),
    "trash": (
        '<path d="M6 7l1 13a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1l1-13" fill="{fill}" fill-opacity="0.14"/>'
        '<path d="M4 7h16M9 7V4h6v3M10 11v6M14 11v6"/>'
    ),
    "magnifier": (
        '<circle cx="10" cy="10" r="6.5"/><path d="m15 15 5 5M7 10h6M10 7v6"/>'
    ),
    "search": (
        '<circle cx="11" cy="11" r="6.5" fill="{fill}" fill-opacity="0.14"/>'
        '<path d="m16 16 4.2 4.2"/>'
    ),
    "spectrum": (
        '<path d="M3 18h18"/>'
        '<path d="M4 17.5c3 0 4.5-.6 5.6-3.5L11.5 6l2 8.2c.8 2.6 2.2 3.3 6.5 3.3" fill="{fill}" fill-opacity="0.18"/>'
    ),
    "split_h": (
        '<rect x="3.5" y="4.5" width="17" height="15" rx="2" fill="{fill}" fill-opacity="0.14"/>'
        '<path d="M12 4.5v15"/>'
    ),
    "split_v": (
        '<rect x="3.5" y="4.5" width="17" height="15" rx="2" fill="{fill}" fill-opacity="0.14"/>'
        '<path d="M3.5 12h17"/>'
    ),
    "more": (
        '<circle cx="6.5" cy="12" r="1.4" fill="{fill}"/>'
        '<circle cx="12" cy="12" r="1.4" fill="{fill}"/>'
        '<circle cx="17.5" cy="12" r="1.4" fill="{fill}"/>'
    ),
}


class _ThemeNotifier(QObject):
    changed = Signal(str)
    toolbar_labels_changed = Signal(bool)


_notifier = _ThemeNotifier()
_current_theme = DEFAULT_THEME
_toolbar_labels = False


def theme_notifier():
    return _notifier


def _settings():
    return QSettings("CraftStudio", PRODUCT)


def current_theme_name():
    return _current_theme


def show_toolbar_labels():
    return _toolbar_labels


def saved_toolbar_labels():
    val = _settings().value("ui/toolbar_labels", False)
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def set_toolbar_labels(enabled, persist=True):
    global _toolbar_labels
    flag = bool(enabled)
    changed = flag != _toolbar_labels
    _toolbar_labels = flag
    if persist:
        _settings().setValue("ui/toolbar_labels", flag)
    if changed:
        _notifier.toolbar_labels_changed.emit(flag)
    return flag


def theme_tokens(name=None):
    return THEMES.get(name or _current_theme, THEMES[DEFAULT_THEME])


def saved_theme_name():
    stored = str(_settings().value("ui/theme", DEFAULT_THEME) or DEFAULT_THEME)
    return stored if stored in THEMES else DEFAULT_THEME


@lru_cache(maxsize=256)
def _render_icon(name, stroke, fill, size):
    body = ICON_PATHS.get(name, ICON_PATHS["file_text"]).format(fill=fill)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" '
        f'fill="none" stroke="{stroke}" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">'
        f"{body}</svg>"
    )
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(painter, QRectF(0, 0, size, size))
    painter.end()
    return QIcon(pixmap)


def ui_icon(name, size=16, accent=False, highlight=False):
    tokens = theme_tokens()
    if highlight:
        stroke = fill = tokens["highlight"]
    elif accent:
        stroke = fill = tokens["accent_text"]
    else:
        stroke = tokens["icon_stroke"]
        fill = tokens["icon_fill"]
    return _render_icon(name, stroke, fill, size)


def _control_svg_urls(theme_name, tokens):
    """Write tiny theme-tinted SVG chevrons/checkmarks so Qt ComboBox/SpinBox/CheckBox never draw legacy 3D arrows."""
    folder = Path(tempfile.gettempdir()) / "craftstudio_ui_svgs" / theme_name
    folder.mkdir(parents=True, exist_ok=True)
    color = tokens["text_secondary"]
    disabled_color = tokens["disabled_text"]
    svgs = {
        "down": (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            f'<path d="M2.6 4.4 6 7.8 9.4 4.4" fill="none" stroke="{color}" stroke-width="1.6" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        ),
        "down_disabled": (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            f'<path d="M2.6 4.4 6 7.8 9.4 4.4" fill="none" stroke="{disabled_color}" stroke-width="1.5" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        ),
        "up": (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            f'<path d="M2.6 7.6 6 4.2 9.4 7.6" fill="none" stroke="{color}" stroke-width="1.6" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        ),
        "up_disabled": (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            f'<path d="M2.6 7.6 6 4.2 9.4 7.6" fill="none" stroke="{disabled_color}" stroke-width="1.5" '
            f'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        ),
        "check": (
            '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
            '<path d="M2.4 6.2 4.9 8.7 9.6 3.5" fill="none" stroke="#ffffff" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        ),
    }
    urls = {}
    for key, content in svgs.items():
        path = folder / f"{key}.svg"
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8")
        urls[key] = path.as_posix()
    return urls


def build_stylesheet(tokens, theme_name=None):
    svg = _control_svg_urls(theme_name or _current_theme, tokens)
    return f"""
QWidget {{
    color: {tokens['text_primary']};
    font-family: "Segoe UI", "Microsoft YaHei UI", sans-serif;
    font-size: 12px;
}}
QMainWindow, QDialog {{
    background: {tokens['bg_app']};
}}
QMenuBar {{
    background: {tokens['bg_chrome']};
    border-bottom: 1px solid {tokens['border_subtle']};
    padding: 0px 6px;
    font-size: 12px;
}}
QMenuBar::item {{
    padding: 4px 8px;
    margin: 1px 1px;
    border-radius: 4px;
    background: transparent;
}}
QMenuBar::item:selected, QMenu::item:selected {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
}}
QMenu {{
    background: {tokens['bg_card']};
    padding: 4px;
    border: 1px solid {tokens['border_default']};
    border-radius: 7px;
}}
QMenu::item {{
    padding: 5px 22px 5px 10px;
    border-radius: 5px;
}}
QMenu::separator {{
    height: 1px;
    background: {tokens['border_subtle']};
    margin: 4px 8px;
}}
QToolBar {{
    background: {tokens['bg_chrome']};
    spacing: 2px;
    padding: 1px 8px;
    border: none;
    border-bottom: 1px solid {tokens['border_default']};
}}
QToolBar::separator {{
    background: {tokens['border_default']};
    width: 1px;
    margin: 5px 5px;
}}
QToolBar QLabel#group {{
    font-size: 11px;
    font-weight: 600;
    color: {tokens['text_muted']};
    background: transparent;
    padding: 0px 4px;
}}
QToolBar QComboBox {{
    min-height: 20px;
    max-height: 24px;
    padding: 1px 22px 1px 7px;
    font-size: 12px;
    border-radius: 5px;
}}
QToolBar QToolButton {{
    border: 1px solid transparent;
    border-radius: 5px;
    background: transparent;
    padding: 3px 6px;
    font-size: 12px;
    color: {tokens['text_primary']};
}}
QToolBar QToolButton:hover {{
    background: {tokens['bg_hover']};
    border-color: {tokens['border_subtle']};
}}
QToolBar QToolButton:pressed, QToolBar QToolButton:checked {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
    border-color: {tokens['accent_soft_border']};
}}
QToolBar QToolButton:disabled {{
    color: {tokens['disabled_text']};
    background: transparent;
}}
QLabel {{
    background: transparent;
    padding: 2px;
}}
QLabel[role="heading"] {{
    font-size: 15px;
    font-weight: 600;
    color: {tokens['text_primary']};
}}
QLabel[role="accentTitle"] {{
    font-weight: 600;
    color: {tokens['accent_text']};
    padding: 2px;
}}
QLabel[role="secondary"] {{
    color: {tokens['text_secondary']};
    padding: 0px;
}}
QLabel[role="score"] {{
    color: {tokens['highlight_text']};
    font-size: 16pt;
    font-weight: 700;
}}
QLabel[role="statusBanner"] {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
    border: 1px solid {tokens['accent_soft_border']};
    border-radius: 7px;
    padding: 9px 10px;
}}
QTabWidget::pane {{
    border: 1px solid {tokens['border_default']};
    border-radius: 10px;
    background: {tokens['bg_card']};
}}
QTabWidget::pane QScrollArea,
QTabWidget::pane QScrollArea > QWidget > QWidget,
QTabWidget::pane QStackedWidget {{
    background: transparent;
}}
QTabBar {{
    background: transparent;
}}
QTabBar::tab {{
    padding: 7px 12px;
    color: {tokens['text_secondary']};
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:hover {{
    color: {tokens['text_primary']};
}}
QTabBar::tab:selected {{
    color: {tokens['accent_text']};
    border-bottom: 2px solid {tokens['highlight']};
    font-weight: 600;
}}
QTreeWidget, QListWidget, QTableWidget, QTableView {{
    background: {tokens['bg_card']};
    border: 1px solid {tokens['border_default']};
    border-radius: 7px;
    outline: none;
    gridline-color: {tokens['border_subtle']};
}}
QTreeWidget::item, QListWidget::item {{
    padding: 5px 6px;
    border-radius: 5px;
}}
QTreeWidget::item:hover, QListWidget::item:hover {{
    background: {tokens['bg_hover']};
}}
QTreeWidget::item:selected, QListWidget::item:selected {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
}}
QHeaderView::section {{
    background: {tokens['bg_table_header']};
    color: {tokens['text_secondary']};
    font-weight: 600;
    border: none;
    border-bottom: 1px solid {tokens['border_default']};
    padding: 6px;
}}
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox, QPlainTextEdit, QTextEdit {{
    background: {tokens['bg_input']};
    color: {tokens['text_primary']};
    border: 1px solid {tokens['border_default']};
    border-radius: 7px;
    padding: 4px 8px;
    min-height: 20px;
}}
QComboBox {{
    padding-right: 24px;
}}
QComboBox:hover {{
    border-color: {tokens['border_strong']};
}}
QComboBox:on {{
    border-color: {tokens['accent']};
}}
QComboBox QLineEdit {{
    background: transparent;
    border: none;
    padding: 0px;
    margin: 0px;
    min-height: 0px;
}}
QDoubleSpinBox, QSpinBox {{
    padding-right: 20px;
}}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{
    border-color: {tokens['accent']};
}}
QLineEdit:disabled, QComboBox:disabled, QDoubleSpinBox:disabled, QSpinBox:disabled, QPlainTextEdit:disabled, QTextEdit:disabled {{
    background: {tokens['disabled_bg']};
    color: {tokens['disabled_text']};
    border-color: {tokens['border_subtle']};
}}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 22px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: url("{svg['down']}");
    width: 11px;
    height: 11px;
}}
QComboBox::down-arrow:disabled {{
    image: url("{svg['down_disabled']}");
}}
QDoubleSpinBox::up-button, QSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 18px;
    border: none;
    background: transparent;
    border-top-right-radius: 6px;
}}
QDoubleSpinBox::down-button, QSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 18px;
    border: none;
    background: transparent;
    border-bottom-right-radius: 6px;
}}
QDoubleSpinBox::up-button:hover, QSpinBox::up-button:hover,
QDoubleSpinBox::down-button:hover, QSpinBox::down-button:hover {{
    background: {tokens['bg_hover']};
}}
QDoubleSpinBox::up-arrow, QSpinBox::up-arrow {{
    image: url("{svg['up']}");
    width: 9px;
    height: 9px;
}}
QDoubleSpinBox::up-arrow:disabled, QSpinBox::up-arrow:disabled {{
    image: url("{svg['up_disabled']}");
}}
QDoubleSpinBox::down-arrow, QSpinBox::down-arrow {{
    image: url("{svg['down']}");
    width: 9px;
    height: 9px;
}}
QDoubleSpinBox::down-arrow:disabled, QSpinBox::down-arrow:disabled {{
    image: url("{svg['down_disabled']}");
}}
QToolButton[popupMode="2"] {{
    padding-right: 18px;
}}
QToolButton::menu-indicator {{
    image: url("{svg['down']}");
    width: 10px;
    height: 10px;
    subcontrol-origin: padding;
    subcontrol-position: center right;
    padding-right: 4px;
}}
QToolButton::menu-indicator:disabled {{
    image: url("{svg['down_disabled']}");
}}
QToolButton[role="menuIcon"] {{
    padding: 4px 6px;
}}
QToolButton[role="menuIcon"]::menu-indicator {{
    image: none;
    width: 0px;
}}
QCheckBox {{
    spacing: 6px;
}}
QCheckBox::indicator {{
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid {tokens['border_strong']};
    background: {tokens['bg_input']};
}}
QCheckBox::indicator:hover {{
    border-color: {tokens['accent']};
}}
QCheckBox::indicator:checked {{
    background: {tokens['accent']};
    border-color: {tokens['accent']};
    image: url("{svg['check']}");
}}
QComboBox QAbstractItemView {{
    background: {tokens['bg_card']};
    color: {tokens['text_primary']};
    border: 1px solid {tokens['border_default']};
    border-radius: 8px;
    padding: 0px;
    selection-background-color: {tokens['accent_soft']};
    selection-color: {tokens['accent_text']};
    outline: 0px;
}}
QComboBox QAbstractItemView::item {{
    min-height: 24px;
    padding: 4px 10px;
    margin: 2px 3px;
    border-radius: 5px;
    border: none;
    background: transparent;
    color: {tokens['text_primary']};
}}
QComboBox QAbstractItemView::item:hover,
QComboBox QAbstractItemView::item:selected {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
}}
QFrame#sidebarCard {{
    background: {tokens['bg_card']};
    border: 1px solid {tokens['border_default']};
    border-radius: 10px;
}}
QFrame#sidebarCard QScrollArea,
QFrame#sidebarCard QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QFrame#cardHeader {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {tokens['border_subtle']};
}}
QLabel#cardTitle {{
    font-size: 12.5px;
    font-weight: 600;
    color: {tokens['text_primary']};
}}
QLabel#countBadge {{
    background: {tokens['bg_badge']};
    color: {tokens['text_secondary']};
    border-radius: 9px;
    padding: 1px 7px;
    font-size: 11px;
    font-weight: 600;
}}
QTreeWidget#projectTree {{
    background: transparent;
    border: none;
    outline: none;
}}
QLabel#hintFooter {{
    color: {tokens['text_muted']};
    font-size: 11px;
    padding: 6px 2px 0px 2px;
    border-top: 1px solid {tokens['border_subtle']};
}}
QFrame#inspectorCard {{
    background: {tokens['bg_card']};
    border: 1px solid {tokens['border_default']};
    border-radius: 10px;
}}
QTabWidget#cardTabs::pane {{
    border: none;
    border-top: 1px solid {tokens['border_subtle']};
    background: transparent;
}}
QTabWidget#cardTabs QTabBar {{
    background: transparent;
}}
QTabWidget#cardTabs QTabBar::tab {{
    padding: 8px 12px;
    font-size: 12px;
    color: {tokens['text_secondary']};
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
}}
QTabWidget#cardTabs QTabBar::tab:hover {{
    color: {tokens['text_primary']};
}}
QTabWidget#cardTabs QTabBar::tab:selected {{
    color: {tokens['accent_text']};
    border-bottom: 2px solid {tokens['highlight']};
    font-weight: 600;
}}
QFrame#panelHeader {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {tokens['border_subtle']};
}}
QFrame#modeCard {{
    background: {tokens['bg_card']};
    border: 1px solid {tokens['border_default']};
    border-radius: 9px;
}}
QFrame#modeCard QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 5px 8px;
    min-height: 20px;
    font-size: 12px;
    font-weight: 500;
    color: {tokens['text_secondary']};
}}
QFrame#modeCard QToolButton:hover {{
    color: {tokens['text_primary']};
    background: {tokens['bg_hover']};
}}
QFrame#modeCard QToolButton:checked {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
    border: 1px solid {tokens['accent_soft_border']};
    font-weight: 600;
}}
QPushButton {{
    background: {tokens['bg_card']};
    color: {tokens['text_primary']};
    border: 1px solid {tokens['border_default']};
    border-radius: 7px;
    font-weight: 500;
    padding: 5px 10px;
}}
QPushButton:hover {{
    background: {tokens['bg_hover']};
    border-color: {tokens['border_strong']};
}}
QPushButton:focus {{
    border-color: {tokens['accent']};
}}
QPushButton#primary,
QFrame#sidebarCard QPushButton#primary,
QTabWidget QPushButton#primary {{
    color: {tokens['text_on_accent']};
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {tokens['accent']}, stop:1 {tokens['accent_end']});
    border: 1px solid {tokens['accent']};
    border-radius: 7px;
    font-weight: 600;
    padding: 5px 12px;
}}
QPushButton#primary:hover,
QFrame#sidebarCard QPushButton#primary:hover,
QTabWidget QPushButton#primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {tokens['accent_hover']}, stop:1 {tokens['accent_end']});
}}
QPushButton#primary:pressed,
QFrame#sidebarCard QPushButton#primary:pressed,
QTabWidget QPushButton#primary:pressed {{
    background: {tokens['accent_active']};
}}
QPushButton:disabled, QPushButton#primary:disabled,
QFrame#sidebarCard QPushButton:disabled, QFrame#sidebarCard QPushButton#primary:disabled,
QTabWidget QPushButton:disabled, QTabWidget QPushButton#primary:disabled {{
    color: {tokens['disabled_text']};
    background: {tokens['disabled_bg']};
    border-color: {tokens['border_subtle']};
}}
QToolButton {{
    background: transparent;
    color: {tokens['text_primary']};
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 4px 6px;
}}
QToolButton:hover {{
    background: {tokens['bg_hover']};
    border-color: {tokens['border_subtle']};
}}
QToolButton:checked {{
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
    border-color: {tokens['accent_soft_border']};
}}
QToolButton:disabled {{
    color: {tokens['disabled_text']};
}}
QSlider#modeSwitch::groove:horizontal {{
    height: 22px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {tokens['accent']}, stop:1 {tokens['accent_end']});
    border-radius: 11px;
}}
QSlider#modeSwitch::handle:horizontal {{
    width: 18px;
    background: #ffffff;
    border: 1px solid {tokens['border_default']};
    border-radius: 9px;
    margin: 2px;
}}
QListWidget#galleryList {{
    background: transparent;
    border: none;
    padding: 2px;
}}
QListWidget#galleryList::item {{
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px;
}}
QListWidget#galleryList::item:hover {{
    background: {tokens['bg_hover']};
}}
QListWidget#galleryList::item:selected {{
    border-color: {tokens['accent']};
    background: {tokens['accent_soft']};
    color: {tokens['accent_text']};
}}
#layerPanel QLabel {{
    padding: 1px;
}}
#layerPanel QTreeWidget {{
    padding: 2px;
}}
#layerPanel QTreeWidget::item {{
    padding: 2px 4px;
}}
#layerPanel QLineEdit {{
    padding: 3px 6px;
    border-radius: 5px;
}}
#layerPanel QComboBox {{
    padding: 3px 22px 3px 6px;
    border-radius: 5px;
}}
#layerPanel QDoubleSpinBox {{
    padding: 3px 18px 3px 6px;
    border-radius: 5px;
}}
QFrame#workspacePanel {{
    background: {tokens['bg_card']};
    border: 1px solid {tokens['border_default']};
    border-radius: 10px;
}}
QFrame#workspacePanel[activePanel="true"] {{
    border: 1px solid {tokens['accent_soft_border']};
    border-top: 2px solid {tokens['highlight']};
}}
QToolButton[role="panelTool"] {{
    font-size: 13px;
    padding: 2px 5px;
    color: {tokens['text_secondary']};
}}
QToolButton[role="panelTool"]:hover {{
    color: {tokens['accent_text']};
    background: {tokens['bg_hover']};
}}
QSplitter::handle {{
    background: transparent;
    width: 10px;
    height: 10px;
}}
QSplitter::handle:hover {{
    background: {tokens['accent_soft']};
    border-radius: 3px;
}}
QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 6px;
    margin: 2px 0px;
}}
QScrollBar::handle:vertical {{
    background: {tokens['border_strong']};
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: {tokens['text_muted']};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
    height: 0px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 6px;
    margin: 0px 2px;
}}
QScrollBar::handle:horizontal {{
    background: {tokens['border_strong']};
    border-radius: 3px;
    min-width: 28px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {tokens['text_muted']};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
    width: 0px;
}}
QStatusBar {{
    background: {tokens['bg_chrome']};
    border-top: 1px solid {tokens['border_subtle']};
    color: {tokens['text_secondary']};
}}
QToolTip {{
    background: {tokens['bg_card']};
    color: {tokens['text_primary']};
    border: 1px solid {tokens['border_default']};
    border-radius: 5px;
    padding: 4px 7px;
}}
QFrame#themeSwitcher {{
    background: {tokens['bg_app']};
    border: 1px solid {tokens['border_default']};
    border-radius: 6px;
}}
QFrame#themeSwitcher QToolButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 0px;
    margin: 0px;
    min-width: 22px;
    max-width: 22px;
    min-height: 18px;
    max-height: 18px;
}}
QFrame#themeSwitcher QToolButton:hover {{
    background: {tokens['bg_hover']};
}}
QFrame#themeSwitcher QToolButton:checked {{
    background: {tokens['bg_card']};
    border-color: {tokens['highlight']};
}}
"""


class _FastToolTipStyle(QProxyStyle):
    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.SH_ToolTip_WakeUpDelay:
            return 180
        if hint == QStyle.SH_ComboBox_Popup:
            return 0
        return super().styleHint(hint, option, widget, returnData)

    def polish(self, obj):
        super().polish(obj)
        if isinstance(obj, QWidget) and obj.metaObject().className() == "QComboBoxPrivateContainer":
            obj.setAttribute(Qt.WA_TranslucentBackground, True)
            if not obj.isVisible():
                obj.setWindowFlags(obj.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
            if obj.layout() is not None:
                obj.layout().setContentsMargins(0, 0, 0, 0)
        elif isinstance(obj, QComboBox):
            view = obj.view()
            if view is not None:
                view.setFrameShape(QFrame.NoFrame)
                view.setAutoFillBackground(False)
                if view.viewport() is not None:
                    view.viewport().setAutoFillBackground(False)


@lru_cache(maxsize=len(THEMES))
def _stylesheet_for(name):
    return build_stylesheet(THEMES[name], name)


def apply_theme(app=None, theme_name=None, persist=False):
    global _current_theme, _toolbar_labels
    app = app or QApplication.instance()
    chosen = theme_name if theme_name in THEMES else saved_theme_name()
    if persist:
        _settings().setValue("ui/theme", chosen)
    # QApplication.style() returns Qt's stylesheet wrapper after a QSS is
    # installed, not our proxy. Keep track of initialization explicitly.
    installed = app is not None and getattr(app, "_labcraft_theme_installed", False)
    if installed and chosen == _current_theme and app.styleSheet() == _stylesheet_for(chosen):
        return chosen

    _current_theme = chosen
    if not installed:
        _toolbar_labels = saved_toolbar_labels()
    tokens = THEMES[chosen]
    pg.setConfigOptions(background=tokens["plot_bg"], foreground=tokens["plot_fg"], antialias=True)
    windows = []
    try:
        if app is not None:
            windows = [w for w in app.topLevelWidgets() if w.isVisible() and w.updatesEnabled()]
            for w in windows:
                w.setUpdatesEnabled(False)
            if not installed:
                app.setStyle(_FastToolTipStyle("Fusion"))
                app._labcraft_theme_installed = True
            palette = QPalette()
            roles = {
                "Window": tokens["bg_app"],
                "WindowText": tokens["text_primary"],
                "Base": tokens["bg_card"],
                "AlternateBase": tokens["bg_table_stripe"],
                "Text": tokens["text_primary"],
                "Button": tokens["bg_card"],
                "ButtonText": tokens["text_primary"],
                "Highlight": tokens["accent_soft"],
                "HighlightedText": tokens["accent_text"],
                "ToolTipBase": tokens["bg_card"],
                "ToolTipText": tokens["text_primary"],
                "PlaceholderText": tokens["text_muted"],
            }
            for role, color in roles.items():
                palette.setColor(getattr(QPalette, role), QColor(color))
            if app.palette() != palette:
                app.setPalette(palette)
            app.setStyleSheet(_stylesheet_for(chosen))
        _notifier.changed.emit(chosen)
    finally:
        for w in windows:
            w.setUpdatesEnabled(True)
    return chosen


def cycle_theme(persist=True):
    idx = THEME_ORDER.index(_current_theme) if _current_theme in THEME_ORDER else 0
    return apply_theme(theme_name=THEME_ORDER[(idx + 1) % len(THEME_ORDER)], persist=persist)


class _HoverTipController(QObject):
    """Reliable hover tooltip popup for toolbar & corner-switcher widgets (enabled or disabled)."""

    def __init__(self, container):
        super().__init__(container)
        self.container = container
        self.current = None
        self._watched = set()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._show_current)
        container.setMouseTracking(True)
        container.setAttribute(Qt.WA_Hover, True)
        container.setAttribute(Qt.WA_AlwaysShowToolTips, True)
        container.installEventFilter(self)

    def watch_children(self):
        for child in self.container.findChildren(QToolButton):
            if child not in self._watched:
                child.setAttribute(Qt.WA_Hover, True)
                child.setAttribute(Qt.WA_AlwaysShowToolTips, True)
                child.installEventFilter(self)
                self._watched.add(child)

    def _target_at(self, pos):
        w = self.container.childAt(pos)
        while w is not None and w is not self.container:
            if w.toolTip():
                return w
            w = w.parentWidget()
        return None

    def _activate(self, target):
        if target is self.current:
            return
        self.timer.stop()
        self.current = target
        if target is None or not (target.toolTip() or "").strip():
            QToolTip.hideText()
        elif QToolTip.isVisible():
            self._show_current()
        else:
            self.timer.start(140)

    def _show_current(self):
        w = self.current
        if w is None or not w.isVisible():
            return
        tip = (w.toolTip() or "").strip()
        if not tip:
            return
        anchor = w.mapToGlobal(QPoint(max(0, w.width() // 2 - 12), w.height() + 4))
        QToolTip.showText(anchor, tip, w)

    def eventFilter(self, obj, event):
        etype = event.type()
        if obj is self.container:
            if etype in (QEvent.HoverMove, QEvent.MouseMove):
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                self._activate(self._target_at(pos))
            elif etype in (QEvent.HoverLeave, QEvent.Leave, QEvent.MouseButtonPress, QEvent.Hide):
                self._activate(None)
        else:
            if etype in (QEvent.Enter, QEvent.HoverEnter):
                self._activate(obj)
            elif etype in (QEvent.Leave, QEvent.HoverLeave, QEvent.MouseButtonPress, QEvent.Hide):
                if self.current is obj:
                    self._activate(None)
        return False


def install_hover_tooltips(container):
    ctrl = getattr(container, "_hover_tip_controller", None)
    if ctrl is None:
        ctrl = _HoverTipController(container)
        container._hover_tip_controller = ctrl
    ctrl.watch_children()
    return ctrl


class ThemeSwitcher(QFrame):
    """Compact 3-icon theme switcher (极光亮 / 暗夜光 / 钛银)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("themeSwitcher")
        self.setFixedSize(76, 22)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 1, 2, 1)
        layout.setSpacing(2)
        self.buttons = {}
        for key in THEME_ORDER:
            label, icon_name = THEME_META[key]
            btn = QToolButton(self)
            btn.setCheckable(True)
            btn.setAutoExclusive(True)
            btn.setFixedSize(22, 18)
            btn.setIconSize(QSize(12, 12))
            btn.setToolTip(ui_text(label))
            btn.setAccessibleName(ui_text(label))
            btn.clicked.connect(lambda checked, name=key: checked and apply_theme(theme_name=name, persist=True))
            layout.addWidget(btn)
            self.buttons[key] = (btn, icon_name, label)
        theme_notifier().changed.connect(self.refresh)
        self.refresh(current_theme_name())
        install_hover_tooltips(self)

    def refresh(self, active=None):
        active = active or current_theme_name()
        for key, (btn, icon_name, label) in self.buttons.items():
            selected = key == active
            btn.setChecked(selected)
            btn.setToolTip(ui_text(label))
            btn.setIcon(ui_icon(icon_name, 12, highlight=selected))
