# -*- coding: utf-8 -*-
"""提醒弹窗：右下角置顶，必须手动确认（我已知悉 / 今日不再提醒）才能关闭。"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFrame, QPushButton, QScrollArea,
)

from . import theme


class ReminderPopup(QWidget):
    ackRequested = Signal()
    muteRequested = Signal()

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("工作提醒")
        self.setFixedWidth(430)
        self.items = []
        self._build()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(8)

        head = QHBoxLayout()
        title = QLabel("🔔 工作提醒")
        title.setObjectName("appTitle")
        self.count_lbl = QLabel("")
        self.count_lbl.setObjectName("muted")
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(self.count_lbl)
        root.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 4, 0, 4)
        self.body_layout.setSpacing(8)
        self.scroll.setWidget(self.body)
        self.scroll.setMinimumHeight(110)
        root.addWidget(self.scroll, 1)

        btn_row = QHBoxLayout()
        self.mute_btn = QPushButton("今日不再提醒")
        self.mute_btn.clicked.connect(self.muteRequested.emit)
        self.ok_btn = QPushButton("我已知悉")
        self.ok_btn.setObjectName("primary")
        self.ok_btn.clicked.connect(self.ackRequested.emit)
        btn_row.addWidget(self.mute_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.ok_btn)
        root.addLayout(btn_row)
        self._reposition()

    def _reposition(self):
        geo = QGuiApplication.primaryScreen().availableGeometry()
        self.adjustSize()
        self.move(geo.right() - self.width() - 16, geo.bottom() - self.height() - 16)

    def add_items(self, items):
        known = {i["key"] for i in self.items}
        self.items.extend([i for i in items if i["key"] not in known])
        self._rebuild()
        self.show()
        self.raise_()
        self._reposition()

    def _rebuild(self):
        while self.body_layout.count():
            it = self.body_layout.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        for item in self.items:
            self.body_layout.addWidget(self._row(item))
        self.body_layout.addStretch(1)
        self.count_lbl.setText(f"共 {len(self.items)} 条待确认")
        self.mute_btn.setVisible(any(i.get("kind") == "work" for i in self.items))

    def _row(self, item) -> QFrame:
        row = QFrame()
        row.setObjectName("card")
        lay = QHBoxLayout(row)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(10)
        if item.get("kind") == "work":
            badge = QLabel(str(item.get("urgency", 1)))
            badge.setFixedSize(24, 24)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(
                theme.urgency_qss(item.get("urgency", 1)) + "border-radius:6px; font-size:12px;")
            lay.addWidget(badge)
        else:
            icon = QLabel(item.get("icon", "🔔"))
            icon.setStyleSheet("font-size:16px;")
            lay.addWidget(icon)
        box = QVBoxLayout()
        box.setSpacing(2)
        title = QLabel(item.get("title", ""))
        title.setWordWrap(True)
        title.setStyleSheet("font-weight:700;")
        detail = QLabel(item.get("detail", ""))
        detail.setObjectName("muted")
        box.addWidget(title)
        box.addWidget(detail)
        lay.addLayout(box, 1)
        return row
