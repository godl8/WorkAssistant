# -*- coding: utf-8 -*-
"""主题：跟随 Windows 系统深/浅色，QSS 全局样式。"""
import winreg

from PySide6.QtWidgets import QApplication

FONT_FAMILY = '"Microsoft YaHei UI", "Microsoft YaHei", sans-serif'

_LIGHT = """
* { font-family: %(F)s; font-size: 13px; color: #26303d; }
QWidget { background: #f2f4f8; }
QFrame#dayCell, QFrame#card { background: #ffffff; border: 1px solid #e3e8ef; border-radius: 8px; }
QFrame#dayCellRest { background: #fdeaea; border: 1px solid #f2c1c1; border-radius: 8px; }
QFrame#dayCellSelected { background: #eef3ff; border: 2px solid #4a7cff; border-radius: 8px; }
QLabel#appTitle { font-size: 17px; font-weight: 800; color: #1f2a3d; }
QLabel#sectionTitle { font-size: 13px; font-weight: 700; color: #5a6572; }
QLabel#muted { color: #8a94a3; }
QLabel#holidayRed { color: #e53935; font-weight: 700; }
QLabel#workBlue { color: #1e88e5; font-weight: 700; }
QPushButton { background: #ffffff; border: 1px solid #d5dce5; border-radius: 6px; padding: 5px 12px; }
QPushButton:hover { background: #f0f4fa; }
QPushButton:pressed { background: #e4ebf5; }
QPushButton#primary { background: #4a7cff; color: #fff; border: none; font-weight: 700; }
QPushButton#primary:hover { background: #3d6ef0; }
QPushButton#danger { color: #e53935; }
QPushButton#tabBtn { background: transparent; border: none; border-radius: 8px; padding: 7px 4px; color: #46506a; font-weight: 600; }
QPushButton#tabBtn:hover { background: #e8eefb; }
QPushButton#tabBtn:checked { background: #4a7cff; color: #ffffff; }
QPushButton#cellBtn { background: transparent; border: none; text-align: left; padding: 2px; }
QCheckBox { spacing: 6px; }
QComboBox, QDateEdit, QTimeEdit, QSpinBox { background: #fff; border: 1px solid #d5dce5; border-radius: 6px; padding: 4px 8px; }
QLineEdit { background: #fff; border: 1px solid #d5dce5; border-radius: 6px; padding: 6px 8px; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #c3ccd8; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QMenu { background: #ffffff; border: 1px solid #d5dce5; }
QMenu::item { padding: 6px 22px; }
QMenu::item:selected { background: #eef3ff; }
QToolTip { background: #ffffff; color: #26303d; border: 1px solid #d5dce5; }
"""

_DARK = """
* { font-family: %(F)s; font-size: 13px; color: #dbe2ec; }
QWidget { background: #171b22; }
QFrame#dayCell, QFrame#card { background: #222833; border: 1px solid #2e3644; border-radius: 8px; }
QFrame#dayCellRest { background: #3b2a2e; border: 1px solid #5f3d43; border-radius: 8px; }
QFrame#dayCellSelected { background: #26324a; border: 2px solid #5b8cff; border-radius: 8px; }
QLabel#appTitle { font-size: 17px; font-weight: 800; color: #f0f4fa; }
QLabel#sectionTitle { font-size: 13px; font-weight: 700; color: #93a0b4; }
QLabel#muted { color: #7d8898; }
QLabel#holidayRed { color: #ff6b62; font-weight: 700; }
QLabel#workBlue { color: #6db3ff; font-weight: 700; }
QPushButton { background: #222833; border: 1px solid #39414f; border-radius: 6px; padding: 5px 12px; }
QPushButton:hover { background: #2a3140; }
QPushButton:pressed { background: #1f2530; }
QPushButton#primary { background: #4a7cff; color: #fff; border: none; font-weight: 700; }
QPushButton#primary:hover { background: #5b8cff; }
QPushButton#danger { color: #ff6b62; }
QPushButton#tabBtn { background: transparent; border: none; border-radius: 8px; padding: 7px 4px; color: #a9b4c4; font-weight: 600; }
QPushButton#tabBtn:hover { background: #26304a; }
QPushButton#tabBtn:checked { background: #4a7cff; color: #ffffff; }
QPushButton#cellBtn { background: transparent; border: none; text-align: left; padding: 2px; }
QCheckBox { spacing: 6px; }
QComboBox, QDateEdit, QTimeEdit, QSpinBox { background: #222833; border: 1px solid #39414f; border-radius: 6px; padding: 4px 8px; }
QLineEdit { background: #222833; border: 1px solid #39414f; border-radius: 6px; padding: 6px 8px; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #3a4452; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QMenu { background: #222833; border: 1px solid #39414f; }
QMenu::item { padding: 6px 22px; }
QMenu::item:selected { background: #26324a; }
QToolTip { background: #222833; color: #dbe2ec; border: 1px solid #39414f; }
"""


def system_is_dark() -> bool:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as k:
            val, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
            return val == 0
    except OSError:
        return False


def resolve_mode(setting: str) -> str:
    """setting: auto / light / dark → 实际 light|dark"""
    if setting == "light":
        return "light"
    if setting == "dark":
        return "dark"
    return "dark" if system_is_dark() else "light"


def apply():
    from . import db as _db
    setting = _db.setting_get("theme", "auto")
    mode = resolve_mode(setting)
    qss = (_DARK if mode == "dark" else _LIGHT) % {"F": FONT_FAMILY}
    QApplication.instance().setStyleSheet(qss)
    return mode


URGENCY_STYLES = {
    3: "color:#e53935;border:2px solid #e53935;background:rgba(229,57,53,.14);font-weight:800;",
    2: "color:#fb8c00;border:2px solid #fb8c00;background:rgba(251,140,0,.14);font-weight:700;",
    1: "color:#7d8898;border:2px solid #9aa7b8;font-weight:600;",
}


def urgency_qss(level: int) -> str:
    return URGENCY_STYLES.get(level, URGENCY_STYLES[1])
