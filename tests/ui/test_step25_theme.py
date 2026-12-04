from collections.abc import Iterator
from pathlib import Path

import pytest
from helpers import NOW, make_running, make_snapshot
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from orch_monitor.config.settings import Settings, load_settings, save_settings
from orch_monitor.services.queues import QueueRow
from orch_monitor.ui import theme
from orch_monitor.ui.main_window import MainWindow
from orch_monitor.ui.settings_dialog import SettingsDialog


@pytest.fixture
def manager(qapp: QApplication) -> Iterator[theme.ThemeManager]:
    m = theme.ThemeManager(qapp, "light")
    yield m
    m.apply("light")
    m.deleteLater()


def _luma(c: QColor) -> float:
    """Luminancja względna wg WCAG 2.x."""

    def lin(v: float) -> float:
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(c.redF()) + 0.7152 * lin(c.greenF()) + 0.0722 * lin(c.blueF())


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_luma(QColor(a)), _luma(QColor(b))), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_TC_25_1_settings_theme_default_and_roundtrip(tmp_path: Path) -> None:
    assert Settings().theme == "system"
    p = tmp_path / "s.toml"
    save_settings(Settings(theme="dark"), p)
    assert 'theme = "dark"' in p.read_text(encoding="utf-8")
    assert load_settings(p).theme == "dark"


def test_TC_25_2_invalid_theme_rejected() -> None:
    from orch_monitor.config.settings import SettingsError, parse_settings

    with pytest.raises(SettingsError, match="theme"):
        parse_settings({"theme": "fioletowy"})


def test_TC_25_3_dark_applies_dark_palette(manager: theme.ThemeManager, qapp: QApplication) -> None:
    c = manager.apply("dark")
    assert c is theme.DARK and theme.colors().dark
    assert qapp.style().name().lower() == "fusion"
    window = qapp.palette().color(QPalette.ColorRole.Window)
    text = qapp.palette().color(QPalette.ColorRole.WindowText)
    assert _luma(window) < 0.3 < _luma(text)
    manager.apply("light")
    assert theme.colors() is theme.LIGHT
    assert _luma(qapp.palette().color(QPalette.ColorRole.Window)) > 0.5


def test_TC_25_4_system_mode_follows_os(
    manager: theme.ThemeManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(theme, "system_prefers_dark", lambda app=None: True)
    assert manager.apply("system").dark
    monkeypatch.setattr(theme, "system_prefers_dark", lambda app=None: False)
    manager._on_system_change(Qt.ColorScheme.Light)  # zmiana motywu Windows w trakcie pracy
    assert not theme.colors().dark
    manager.apply("dark")
    manager._on_system_change(Qt.ColorScheme.Light)  # wymuszony ciemny ignoruje system
    assert theme.colors().dark


@pytest.mark.parametrize("c", [theme.LIGHT, theme.DARK], ids=["jasny", "ciemny"])
def test_TC_25_5_highlights_readable(c: theme.Colors) -> None:
    assert _contrast(c.long_bg, c.long_fg) >= 4.5
    for bg, fg in c.robot.values():
        assert _contrast(bg, fg) >= 4.5
    base = "#ffffff" if not c.dark else "#1f1f1f"
    for fg in (c.error, c.red, c.green, c.ok):
        assert _contrast(base, fg) >= 3.0


def test_TC_25_6_main_window_recolors_on_theme_change(
    qtbot: QtBot, manager: theme.ThemeManager
) -> None:
    w = MainWindow(clock=lambda: NOW)
    qtbot.addWidget(w)
    manager.changed.connect(w.apply_theme)
    q = QueueRow(1, "Q", "Finance", 5, 2, 0, 71.4, None, 0, 0, None)
    w.apply_snapshot(make_snapshot(running=[make_running(is_long=True)], queues=[q]))
    long_item = w.jobs_tab.running_table.item(0, 0)
    assert long_item.background().color() == QColor(theme.LIGHT.long_bg)

    manager.apply("dark")
    assert w.jobs_tab.running_table.item(0, 0).background().color() == QColor(theme.DARK.long_bg)
    ae = w.queues_tab.table.item(0, 3)
    assert ae.foreground().color() == QColor(theme.DARK.red)
    idx = w.robots_tab.model.index(0, 0)
    bg = w.robots_tab.model.data(idx, Qt.ItemDataRole.BackgroundRole)
    assert bg.color().name() in {p[0] for p in theme.DARK.robot.values()}
    assert theme.DARK.error in w.warning_label.styleSheet()


def test_TC_25_7_settings_dialog_theme_choice(qtbot: QtBot, tmp_path: Path) -> None:
    saved: list[Settings] = []
    d = SettingsDialog(
        Settings(theme="dark"),
        lambda *a: [],
        saved.append,
        secret_exists=False,
        settings_path=tmp_path / "s.toml",
        synchronous=True,
    )
    qtbot.addWidget(d)
    assert d.theme_combo.currentText() == "Ciemny"
    assert [d.theme_combo.itemText(i) for i in range(d.theme_combo.count())] == [
        "Jak w systemie",
        "Jasny",
        "Ciemny",
    ]
    d.theme_combo.setCurrentIndex(d.theme_combo.findData("light"))
    assert d.save()
    assert saved[0].theme == "light"
    assert load_settings(tmp_path / "s.toml").theme == "light"


def test_TC_25_8_app_applies_theme_on_save_without_restart(qtbot: QtBot) -> None:
    from orch_monitor.app import App

    qapp = QApplication.instance()
    assert isinstance(qapp, QApplication)
    app = App(qapp, Settings(theme="light"))
    qtbot.addWidget(app.window)
    app.scheduler.refresh_now = lambda: None  # type: ignore[method-assign]
    try:
        app.on_settings_saved(Settings(theme="dark"))
        assert app.theme.mode == "dark" and theme.colors().dark
        assert theme.DARK.error in app.window.warning_label.styleSheet()
    finally:
        app.theme.apply("light")
        app.scheduler.stop()
        app.backend.close()
