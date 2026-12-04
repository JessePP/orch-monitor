"""Motyw jasny/ciemny: paleta Qt i kolory wyróżnień czytelne w obu wariantach.

Tryb z ustawień: "system" (jak Windows), "light", "dark". Ciemny motyw to styl Fusion
z ciemną paletą (działa także na Windows 10, gdzie natywny styl nie ma trybu ciemnego).
Widoki czytają kolory wyróżnień przez `colors()` w chwili rysowania, więc po zmianie motywu
wystarczy je przerysować (`MainWindow.apply_theme`).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory

from orch_monitor.config.settings import ThemeMode

THEME_LABELS: dict[ThemeMode, str] = {
    "system": "Jak w systemie",
    "light": "Jasny",
    "dark": "Ciemny",
}


@dataclass(frozen=True)
class Colors:
    dark: bool
    error: str  # tekst błędu / ostrzeżenia
    ok: str  # tekst „wszystko w porządku”
    muted: str  # wyszarzone wartości (zera, zamknięte błędy)
    red: str  # liczniki AE/BE > 0, spadek % sukcesu
    green: str  # wzrost % sukcesu
    long_bg: str  # job dłuższy niż próg
    long_fg: str
    robot: dict[str, tuple[str, str]] = field(default_factory=dict)  # status -> (tło, tekst)


LIGHT = Colors(
    dark=False,
    error="#b71c1c",
    ok="#1b5e20",
    muted="#8a8a8a",
    red="#c62828",
    green="#2e7d32",
    long_bg="#ffe0b2",
    long_fg="#7a3b00",
    robot={
        "Available": ("#d7f2dc", "#14532d"),
        "Busy": ("#d6e6fb", "#0b3d91"),
        "Disconnected": ("#f8d7da", "#7f1d1d"),
        "Unresponsive": ("#f8d7da", "#7f1d1d"),
    },
)

DARK = Colors(
    dark=True,
    error="#ff8a80",
    ok="#81c784",
    muted="#8f8f8f",
    red="#ef5350",
    green="#66bb6a",
    long_bg="#5a3a10",
    long_fg="#ffd8a8",
    robot={
        "Available": ("#1d4228", "#c6f0d0"),
        "Busy": ("#17365e", "#cfe2ff"),
        "Disconnected": ("#5a1d24", "#ffd5da"),
        "Unresponsive": ("#5a1d24", "#ffd5da"),
    },
)

_current: Colors = LIGHT


def colors() -> Colors:
    """Kolory wyróżnień dla aktualnie użytego motywu."""
    return _current


def dark_palette() -> QPalette:
    p = QPalette()
    roles = QPalette.ColorRole
    text, window, base, button = "#e6e6e6", "#2b2b2b", "#1f1f1f", "#353535"
    for role, value in (
        (roles.Window, window),
        (roles.WindowText, text),
        (roles.Base, base),
        (roles.AlternateBase, "#2a2a2a"),
        (roles.ToolTipBase, "#3a3a3a"),
        (roles.ToolTipText, text),
        (roles.PlaceholderText, "#8f8f8f"),
        (roles.Text, text),
        (roles.Button, button),
        (roles.ButtonText, text),
        (roles.BrightText, "#ff6e6e"),
        (roles.Light, "#4a4a4a"),
        (roles.Midlight, "#3e3e3e"),
        (roles.Mid, "#2f2f2f"),
        (roles.Dark, "#1a1a1a"),
        (roles.Shadow, "#000000"),
        (roles.Highlight, "#2f6fd0"),
        (roles.HighlightedText, "#ffffff"),
        (roles.Link, "#6cb4ff"),
        (roles.LinkVisited, "#b39ddb"),
    ):
        p.setColor(role, QColor(value))
    disabled = QPalette.ColorGroup.Disabled
    for role in (roles.WindowText, roles.Text, roles.ButtonText):
        p.setColor(disabled, role, QColor("#7a7a7a"))
    p.setColor(disabled, roles.Highlight, QColor("#4a4a4a"))
    return p


def system_prefers_dark(app: QGuiApplication | None = None) -> bool:
    app = app or QGuiApplication.instance()  # type: ignore[assignment]
    if app is None:
        return False
    return app.styleHints().colorScheme() == Qt.ColorScheme.Dark


def is_dark(mode: ThemeMode, app: QGuiApplication | None = None) -> bool:
    if mode == "dark":
        return True
    if mode == "light":
        return False
    return system_prefers_dark(app)


class ThemeManager(QObject):
    """Stosuje motyw do aplikacji i pilnuje zmian motywu systemu w trybie "system"."""

    changed = Signal(object)  # Colors

    def __init__(self, app: QApplication, mode: ThemeMode = "system") -> None:
        super().__init__(app)
        self._app = app
        self._mode: ThemeMode = mode
        self._native_style = app.style().name()
        self._applying = False
        app.styleHints().colorSchemeChanged.connect(self._on_system_change)
        self.apply(mode)

    @property
    def mode(self) -> ThemeMode:
        return self._mode

    def apply(self, mode: ThemeMode) -> Colors:
        global _current
        self._mode = mode
        hints = self._app.styleHints()
        self._applying = True
        try:
            # Pasek tytułu okien (Windows 11) i natywne kontrolki idą za tym ustawieniem.
            hints.setColorScheme(
                {
                    "dark": Qt.ColorScheme.Dark,
                    "light": Qt.ColorScheme.Light,
                    "system": Qt.ColorScheme.Unknown,
                }[mode]
            )
            dark = is_dark(mode, self._app)
            if dark:
                self._app.setStyle(QStyleFactory.create("Fusion"))
                self._app.setPalette(dark_palette())
            else:
                style = QStyleFactory.create(self._native_style) or QStyleFactory.create("Fusion")
                self._app.setStyle(style)
                self._app.setPalette(self._app.style().standardPalette())
        finally:
            self._applying = False
        _current = DARK if dark else LIGHT
        self.changed.emit(_current)
        return _current

    def _on_system_change(self, _scheme: Qt.ColorScheme) -> None:
        if self._mode == "system" and not self._applying:
            self.apply("system")
