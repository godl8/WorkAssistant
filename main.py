# -*- coding: utf-8 -*-
"""工作助手 - 入口。

单实例：二次启动会唤起已有窗口。
托盘常驻：关闭主面板 = 最小化到托盘，提醒引擎持续运行。
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SINGLE_SERVER = "WorkAssistantSingleInstance"


def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def main():
    import traceback
    from PySide6.QtCore import Qt
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication, QMessageBox

    app = QApplication(sys.argv)

    # 全局异常可见化：任何未捕获异常弹窗提示，不再无声无息
    def _excepthook(etype, evalue, tb):
        try:
            box = QMessageBox()
            box.setIcon(QMessageBox.Critical)
            box.setWindowTitle("工作助手 - 运行错误")
            box.setText("程序遇到未处理的错误（不影响已保存的数据）：\n\n"
                        + "".join(traceback.format_exception(etype, evalue, tb))[-1200:])
            box.setWindowFlag(Qt.WindowStaysOnTopHint, True)
            box.exec()
        except Exception:
            pass

    sys.excepthook = _excepthook
    app.setApplicationName("工作助手")
    app.setApplicationDisplayName("工作助手")
    app.setQuitOnLastWindowClosed(False)
    # 供 excepthook 等使用
    globals()["_qt_app"] = app

    icon_path = resource_path(os.path.join("icons", "app.png"))
    if os.path.exists(icon_path):
        from PySide6.QtGui import QIcon
        app.setWindowIcon(QIcon(icon_path))

    # ---- 单实例检测：已在运行则唤起面板并退出 ----
    sock = QLocalSocket()
    sock.connectToServer(SINGLE_SERVER)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return 0

    from app import db, autostart, theme, holiday
    db.init_db()

    if db.setting_get("autostart_initialized") is None:
        autostart.set_enabled(True)
        db.setting_set("autostart_initialized", "1")

    theme.apply()
    if db.setting_get("last_holiday_fetch", "")[:10] != datetime.date.today().isoformat():
        holiday.refresh(background=True)

    from app.ui_main import AppShell
    shell = AppShell(icon_path=icon_path)

    from app.popup import ReminderPopup
    from app.reminders import ReminderEngine
    engine = ReminderEngine()
    engine.start(popup_factory=ReminderPopup)

    # ---- 单实例服务器：收到 show 时唤起面板 ----
    server = QLocalServer()
    QLocalServer.removeServer(SINGLE_SERVER)
    server.listen(SINGLE_SERVER)

    def _on_connection():
        conn = server.nextPendingConnection()
        if conn:
            conn.waitForReadyRead(200)
            conn.disconnectFromServer()
        shell.show_panel(pin=True)

    server.newConnection.connect(_on_connection)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
