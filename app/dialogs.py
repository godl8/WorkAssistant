# -*- coding: utf-8 -*-
"""对话框：新建/编辑日程、特殊日子（生日/纪念日）管理。"""
import datetime

from PySide6.QtCore import QSize, Qt, QDate
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit,
    QDateEdit, QPlainTextEdit, QComboBox, QSpinBox, QCheckBox, QPushButton,
    QLabel, QListWidget, QListWidgetItem, QMessageBox, QStyle, QWidget,
)

from . import db
from .excel_io import parse_time_text

REPEAT_LABELS = [("none", "不重复"), ("daily", "每天循环"), ("weekly", "每周循环"), ("monthly", "每月循环"), ("yearly", "每年循环")]


def arrow_icon(direction: str) -> QIcon:
    """系统原生箭头图标。

    文字箭头 ◀/▶（几何形状区）在 Microsoft YaHei UI 字体下缺字形会渲染成空白，
    改用 QStyle 标准图标保证任何系统都可见。direction: "left" / "right"。
    """
    style = QApplication.style()
    pm = (QStyle.StandardPixmap.SP_ArrowLeft if direction == "left"
          else QStyle.StandardPixmap.SP_ArrowRight)
    return style.standardIcon(pm)


def _make_box(parent, icon, title, text) -> QMessageBox:
    """带置顶标志的消息框（否则会被置顶主面板遮挡）。"""
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(text)
    box.setWindowFlag(Qt.WindowStaysOnTopHint, True)
    return box


def info_msg(parent, title, text):
    _make_box(parent, QMessageBox.Information, title, text).exec()


def warn_msg(parent, title, text):
    _make_box(parent, QMessageBox.Warning, title, text).exec()


def confirm_msg(parent, title, text) -> bool:
    box = _make_box(parent, QMessageBox.Question, title, text)
    box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    box.setDefaultButton(QMessageBox.No)
    return box.exec() == QMessageBox.Yes


class ScheduleDialog(QDialog):
    def __init__(self, parent=None, schedule=None, preset_date=None):
        super().__init__(parent)
        self.setModal(True)
        self.setMinimumWidth(400)
        self.schedule = schedule
        self._result = None
        self._deleted = False
        self.setWindowTitle("编辑日程" if schedule else "新建日程")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        v = QVBoxLayout(self)
        v.setSpacing(10)
        form = QFormLayout()

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")

        self.time_input = QLineEdit()
        self.time_input.setPlaceholderText("可直接输入：9:30 / 14:00 / 9点30（中英文冒号均可）")
        self.time_input.setText((datetime.datetime.now() + datetime.timedelta(hours=1)).strftime("%H:%M"))

        self.content_edit = QPlainTextEdit()
        self.content_edit.setPlaceholderText("要做什么事？可多行输入，Ctrl+Enter 快速保存")
        self.content_edit.setFixedHeight(76)

        self.urgency_combo = QComboBox()
        for lv, text in ((1, "1 级 · 日常日程"), (2, "2 级 · 常规紧急"), (3, "3 级 · 最紧急（红框标注）")):
            self.urgency_combo.addItem(text, lv)

        self.repeat_combo = QComboBox()
        for val, label in REPEAT_LABELS:
            self.repeat_combo.addItem(label, val)

        form.addRow("日期", self.date_edit)
        form.addRow("时间", self.time_input)
        form.addRow("内容", self.content_edit)
        form.addRow("紧急程度", self.urgency_combo)
        form.addRow("周期重复", self.repeat_combo)
        v.addLayout(form)

        self.repeat_hint = QLabel()
        self.repeat_hint.setObjectName("muted")
        self.repeat_hint.setWordWrap(True)
        v.addWidget(self.repeat_hint)
        self.date_edit.dateChanged.connect(self._update_repeat_hint)
        self.repeat_combo.currentIndexChanged.connect(self._update_repeat_hint)
        self._update_repeat_hint()

        tip = QLabel("3 级最紧急将在待办中着重显示；周期重复的日程按周期自动出现。")
        tip.setObjectName("muted")
        tip.setWordWrap(True)
        v.addWidget(tip)

        btn_row = QHBoxLayout()
        if schedule:
            del_btn = QPushButton("删除日程")
            del_btn.setObjectName("danger")
            del_btn.clicked.connect(self._delete)
            btn_row.addWidget(del_btn)
        btn_row.addStretch(1)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        cancel_btn.setAutoDefault(True)
        save_btn = QPushButton("保存")
        save_btn.setObjectName("primary")
        save_btn.setDefault(True)  # 输入框里按 Enter = 保存，而不是取消
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        v.addLayout(btn_row)
        # 多行内容时 Enter 是换行，用 Ctrl+Enter / 按钮保存
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self._save)

        if schedule:
            self.date_edit.setDate(QDate.fromString(schedule["date"], "yyyy-MM-dd"))
            self.time_input.setText(schedule["time"])
            self.content_edit.setPlainText(schedule["content"])
            idx = self.urgency_combo.findData(schedule["urgency"])
            if idx >= 0:
                self.urgency_combo.setCurrentIndex(idx)
            idx = self.repeat_combo.findData(schedule["repeat_type"])
            if idx >= 0:
                self.repeat_combo.setCurrentIndex(idx)
        elif preset_date:
            self.date_edit.setDate(QDate(preset_date.year, preset_date.month, preset_date.day))
        else:
            self.date_edit.setDate(QDate.currentDate())
        self.content_edit.setFocus()

    def _update_repeat_hint(self):
        """动态提示：每周几 / 每月几号 / 每年哪天重复。"""
        rt = self.repeat_combo.currentData()
        d = self.date_edit.date()
        wd = "一二三四五六日"[d.dayOfWeek() - 1]
        if rt == "none":
            text = "仅出现一次"
        elif rt == "daily":
            text = "每天自动重复出现"
        elif rt == "weekly":
            text = f"每周（周{wd}）自动重复出现"
        elif rt == "monthly":
            text = f"每月（{d.day()}号）自动重复出现"
        else:
            text = f"每年（{d.month()}月{d.day()}日）自动重复出现"
        self.repeat_hint.setText(f"🔁 {text}")

    def _save(self):
        content = self.content_edit.toPlainText().strip()
        if not content:
            warn_msg(self, "提示", "请填写日程内容")
            return
        try:
            time_s = parse_time_text(self.time_input.text())
        except ValueError as e:
            warn_msg(self, "提示", str(e))
            return
        self._result = {
            "date": self.date_edit.date().toString("yyyy-MM-dd"),
            "time": time_s,
            "content": content,
            "urgency": self.urgency_combo.currentData(),
            "repeat_type": self.repeat_combo.currentData(),
        }
        self.accept()

    def _delete(self):
        if confirm_msg(self, "删除日程", "确定删除该日程吗？对应的时间提醒将自动取消。"):
            self._deleted = True
            self.accept()


class DateJumpDialog(QDialog):
    """跳转至指定年月日（范围 1900~2100）。"""

    def __init__(self, parent=None, initial=None):
        super().__init__(parent)
        self.setModal(True)
        self.setMinimumWidth(360)
        self._result = None
        self.setWindowTitle("跳转至指定日期")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        v = QVBoxLayout(self)
        form = QFormLayout()
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.setMinimumDate(QDate(1900, 1, 1))
        self.date_edit.setMaximumDate(QDate(2100, 12, 31))
        if initial:
            self.date_edit.setDate(QDate(initial.year, initial.month, initial.day))
        else:
            self.date_edit.setDate(QDate.currentDate())
        form.addRow("目标日期", self.date_edit)
        v.addLayout(form)
        tip = QLabel("可直接输入或用日历选择，范围 1900-01-01 ~ 2100-12-31")
        tip.setObjectName("muted")
        v.addWidget(tip)
        btn_row = QHBoxLayout()
        cancel_btn = QPushButton("取消")
        cancel_btn.setAutoDefault(True)
        ok_btn = QPushButton("确定跳转")
        ok_btn.setObjectName("primary")
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self._save)
        cancel_btn.clicked.connect(self.reject)
        btn_row.addStretch(1)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
        v.addLayout(btn_row)

    def _save(self):
        qd = self.date_edit.date()
        self._result = datetime.date(qd.year(), qd.month(), qd.day())
        self.accept()


class YearMonthPopup(QDialog):
    """点击年月标题：竖向月份列表，每屏约 10 行，滚轮翻页，左键选择。"""

    def __init__(self, parent=None, year=2026, month=12):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint)
        self.selected = None
        self._year = year
        self._orig = (year, month)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 8, 10, 10)
        v.setSpacing(6)
        head = QHBoxLayout()
        head.setSpacing(4)
        self.y_prev = QPushButton()
        self.y_prev.setFixedWidth(28)
        self.y_prev.setIcon(arrow_icon("left"))
        self.y_prev.setIconSize(QSize(12, 12))
        self.year_lbl = QLabel(f"{year} 年")
        self.year_lbl.setObjectName("appTitle")
        self.year_lbl.setAlignment(Qt.AlignCenter)
        self.y_next = QPushButton()
        self.y_next.setFixedWidth(28)
        self.y_next.setIcon(arrow_icon("right"))
        self.y_next.setIconSize(QSize(12, 12))
        head.addWidget(self.y_prev)
        head.addStretch(1)
        head.addWidget(self.year_lbl)
        head.addStretch(1)
        head.addWidget(self.y_next)
        v.addLayout(head)
        self.list = QListWidget()
        self.list.setWrapping(False)
        self.list.setFixedHeight(10 * 26 + 8)  # 每屏约 10 行
        v.addWidget(self.list)
        hint = QLabel("滚轮翻页 · 左键选择月份")
        hint.setObjectName("muted")
        hint.setAlignment(Qt.AlignCenter)
        v.addWidget(hint)
        self.y_prev.clicked.connect(lambda *_: self._change_year(-1))
        self.y_next.clicked.connect(lambda *_: self._change_year(1))
        self.list.itemClicked.connect(self._choose)
        self._fill()

    def _change_year(self, delta):
        self._year += delta
        self._fill()

    def _fill(self):
        self.year_lbl.setText(f"{self._year} 年")
        self.list.clear()
        cur_row = -1
        for m in range(1, 13):
            it = QListWidgetItem(f"{self._year}年{m}月")
            it.setData(Qt.UserRole, m)
            self.list.addItem(it)
            if (self._year, m) == self._orig:
                cur_row = m - 1
        if cur_row >= 0:
            self.list.setCurrentRow(cur_row)

    def _choose(self, item):
        self.selected = (self._year, item.data(Qt.UserRole))
        self.accept()


class SpecialDialog(QDialog):
    def __init__(self, parent=None, special=None, preset_date=None):
        super().__init__(parent)
        self.setModal(True)
        self.setMinimumWidth(400)
        self.special = special
        self._result = None
        self._deleted = False
        self.setWindowTitle("编辑特殊日子" if special else "添加生日 / 纪念日")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)

        v = QVBoxLayout(self)
        form = QFormLayout()

        self.type_combo = QComboBox()
        self.type_combo.addItem("🎂 生日", "birthday")
        self.type_combo.addItem("❤️ 纪念日（结婚纪念日/恋爱日等）", "anniversary")

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("称呼或名称，如：妈妈 / 结婚纪念日")

        self.cal_combo = QComboBox()
        self.cal_combo.addItem("阳历", "solar")
        self.cal_combo.addItem("农历", "lunar")

        self.month_spin = QSpinBox()
        self.month_spin.setRange(1, 12)
        self.day_spin = QSpinBox()
        self.day_spin.setRange(1, 31)

        self.recurring_cb = QCheckBox("每年循环提醒")
        self.recurring_cb.setChecked(True)
        self.year_spin = QSpinBox()
        self.year_spin.setRange(1900, 2100)
        self.year_spin.setValue(QDate.currentDate().year())
        self.year_spin.setVisible(False)

        form.addRow("类型", self.type_combo)
        form.addRow("名称", self.name_edit)
        form.addRow("历法", self.cal_combo)
        form.addRow("月 / 日", self._md_row())
        form.addRow("", self.recurring_cb)
        form.addRow("年份（单次时生效）", self.year_spin)
        v.addLayout(form)

        tip = QLabel("生日只需月和日，无需年份；农历生日遇闰月年份按普通月过。")
        tip.setObjectName("muted")
        tip.setWordWrap(True)
        v.addWidget(tip)

        btn_row = QHBoxLayout()
        if special:
            del_btn = QPushButton("删除")
            del_btn.setObjectName("danger")
            del_btn.clicked.connect(self._delete)
            btn_row.addWidget(del_btn)
        btn_row.addStretch(1)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        cancel_btn.setAutoDefault(True)
        save_btn = QPushButton("保存")
        save_btn.setObjectName("primary")
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._save)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        v.addLayout(btn_row)

        self.recurring_cb.toggled.connect(self.year_spin.setVisible)
        if special:
            idx = self.type_combo.findData(special["type"])
            if idx >= 0:
                self.type_combo.setCurrentIndex(idx)
            self.name_edit.setText(special["name"])
            idx = self.cal_combo.findData(special["cal_type"])
            if idx >= 0:
                self.cal_combo.setCurrentIndex(idx)
            self.month_spin.setValue(special["month"])
            self.day_spin.setValue(special["day"])
            self.recurring_cb.setChecked(bool(special["recurring"]))
            if special.get("year"):
                self.year_spin.setValue(special["year"])
        elif preset_date:
            self.month_spin.setValue(preset_date.month)
            self.day_spin.setValue(preset_date.day)
        self.name_edit.setFocus()

    def _md_row(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(self.month_spin)
        h.addWidget(QLabel("月"))
        h.addWidget(self.day_spin)
        h.addWidget(QLabel("日"))
        h.addStretch(1)
        return w

    def _save(self):
        name = self.name_edit.text().strip()
        if not name:
            warn_msg(self, "提示", "请填写名称")
            return
        self._result = {
            "type": self.type_combo.currentData(),
            "name": name,
            "month": self.month_spin.value(),
            "day": self.day_spin.value(),
            "cal_type": self.cal_combo.currentData(),
            "recurring": 1 if self.recurring_cb.isChecked() else 0,
            "year": None if self.recurring_cb.isChecked() else self.year_spin.value(),
            "note": "",
        }
        self.accept()

    def _delete(self):
        if confirm_msg(self, "删除", "确定删除该特殊日子吗？"):
            self._deleted = True
            self.accept()


class SpecialsManagerDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setModal(True)
        self.setMinimumSize(460, 420)
        self.setWindowTitle("生日 / 纪念日管理")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        v = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda *_: self._edit())
        v.addWidget(self.list, 1)
        btn_row = QHBoxLayout()
        add_btn = QPushButton("＋ 新增")
        add_btn.setObjectName("primary")
        add_btn.clicked.connect(self._add)
        edit_btn = QPushButton("编辑")
        edit_btn.clicked.connect(self._edit)
        del_btn = QPushButton("删除")
        del_btn.setObjectName("danger")
        del_btn.clicked.connect(self._del)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(add_btn)
        btn_row.addWidget(edit_btn)
        btn_row.addWidget(del_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)
        v.addLayout(btn_row)
        self._refresh()

    def _refresh(self):
        self.list.clear()
        for sp in db.all_specials():
            cal = "农历" if sp["cal_type"] == "lunar" else "阳历"
            loop = "每年" if sp["recurring"] else f"{sp['year']}年单次"
            icon = "🎂" if sp["type"] == "birthday" else "❤️"
            item = QListWidgetItem(f"{icon} {sp['name']}　·　{cal}{sp['month']}月{sp['day']}日　·　{loop}")
            item.setData(Qt.UserRole, sp["id"])
            self.list.addItem(item)

    def _selected_id(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def _add(self):
        dlg = SpecialDialog(self)
        if dlg.exec() and dlg._result:
            db.add_special(**dlg._result)
            self._refresh()

    def _edit(self):
        sid = self._selected_id()
        if sid is None:
            return
        sp = next((s for s in db.all_specials() if s["id"] == sid), None)
        if not sp:
            return
        dlg = SpecialDialog(self, special=sp)
        ok = dlg.exec()
        if ok and dlg._deleted:
            db.delete_special(sid)
        elif ok and dlg._result:
            db.update_special(sid, **dlg._result)
        self._refresh()

    def _del(self):
        sid = self._selected_id()
        if sid is None:
            return
        if confirm_msg(self, "删除", "确定删除选中的特殊日子吗？"):
            db.delete_special(sid)
            self._refresh()
