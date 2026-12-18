# -*- coding: utf-8 -*-
"""主 UI：贴边窄条 + 悬浮滑出/单击钉住的主面板（今日/本周/本月/日历/更多）。"""
import calendar
import datetime
import os
import sys
import threading
import time

from PySide6.QtCore import QObject, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QCursor, QFont, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QScrollArea,
    QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget,
)

from . import autostart, db, excel_io, holiday, lunar_util, reminders, theme
from lunar_python import Solar as _Solar
from .dialogs import (
    DateJumpDialog, ScheduleDialog, SpecialDialog, SpecialsManagerDialog,
    YearMonthPopup, arrow_icon, confirm_msg, info_msg, warn_msg,
)

APP_VERSION = "v1.5.0-preview"


def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, rel)


def _clear_layout(layout):
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:
            w.deleteLater()
        elif it.layout() is not None:
            _clear_layout(it.layout())


def make_badge(level: int) -> QLabel:
    b = QLabel(str(level))
    b.setFixedSize(24, 24)
    b.setAlignment(Qt.AlignCenter)
    b.setStyleSheet(theme.urgency_qss(level) + "border-radius:6px; font-size:12px;")
    return b


def _strike_label(label: QLabel, done: bool):
    f = label.font()
    f.setStrikeOut(done)
    label.setFont(f)
    label.setStyleSheet("color:#8a94a3;" if done else "")


class ScheduleRow(QFrame):
    REPEAT_TAG = {"daily": "每天", "weekly": "每周", "monthly": "每月", "yearly": "每年"}

    def __init__(self, sched: dict, show_done=False, shell=None, parent=None, on_done=None):
        super().__init__(parent)
        self.sched = sched
        self.shell = shell
        self.on_done = on_done
        self.setObjectName("card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(10)
        lay.addWidget(make_badge(sched["urgency"]))
        t = QLabel(sched["time"])
        t.setObjectName("muted")
        t.setFixedWidth(48)
        lay.addWidget(t)
        rt = sched.get("repeat_type")
        if rt in self.REPEAT_TAG:
            tag = QLabel(self.REPEAT_TAG[rt])  # ⟳ 字形部分系统缺字体，改纯文字
            tag.setObjectName("muted")
            tag.setStyleSheet("font-size:11px;")
            lay.addWidget(tag)
        c = QLabel(sched["content"])
        c.setWordWrap(True)
        c.setStyleSheet("font-weight:600;")
        lay.addWidget(c, 1)
        _strike_label(c, bool(sched.get("done")))
        if show_done:
            cb = QCheckBox("完成")
            cb.setChecked(bool(sched.get("done")))
            cb.toggled.connect(self._toggle_done)
            lay.addWidget(cb)
        edit_btn = QPushButton("编辑")
        edit_btn.clicked.connect(lambda *_: self.shell.edit_schedule(self.sched) if self.shell else None)
        lay.addWidget(edit_btn)

    def _toggle_done(self, checked: bool):
        db.set_done(self.sched["id"], self.sched["occ_date"], checked)
        self.sched["done"] = checked
        for lbl in self.findChildren(QLabel):
            if lbl.text() == self.sched["content"]:
                _strike_label(lbl, checked)
        if self.on_done:
            self.on_done()


# ------------------------------------------------------------------ 页面
class TodayPage(QWidget):
    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        head = QFrame()
        head.setObjectName("card")
        hv = QVBoxLayout(head)
        hv.setContentsMargins(12, 10, 12, 10)
        r1 = QHBoxLayout()
        self.date_lbl = QLabel()
        self.date_lbl.setObjectName("appTitle")
        self.holiday_lbl = QLabel()
        self.holiday_lbl.setObjectName("holidayRed")
        r1.addWidget(self.date_lbl)
        r1.addStretch(1)
        r1.addWidget(self.holiday_lbl)
        self.lunar_lbl = QLabel()
        self.lunar_lbl.setObjectName("muted")
        hv.addLayout(r1)
        hv.addWidget(self.lunar_lbl)
        v.addWidget(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        bv = QVBoxLayout(body)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(6)
        s1 = QLabel("📋 工作日程")
        s1.setObjectName("sectionTitle")
        bv.addWidget(s1)
        self.rows_layout = QVBoxLayout()
        self.rows_layout.setSpacing(6)
        bv.addLayout(self.rows_layout)
        s2 = QLabel("🎉 特殊日子")
        s2.setObjectName("sectionTitle")
        bv.addWidget(s2)
        self.special_layout = QVBoxLayout()
        self.special_layout.setSpacing(4)
        bv.addLayout(self.special_layout)
        bv.addStretch(1)
        scroll.setWidget(body)
        v.addWidget(scroll, 1)

    def refresh(self):
        today = datetime.date.today()
        today_s = today.isoformat()
        self.date_lbl.setText(
            f"{today.year}年{today.month}月{today.day}日 星期{lunar_util.weekday_cn(today_s)}")
        _clear_layout(self.rows_layout)
        _clear_layout(self.special_layout)

        self.lunar_lbl.setText(lunar_util.lunar_info_str(today_s))
        info = holiday.holiday_info(today_s)
        if info and not info[1]:
            self.holiday_lbl.setText(f"📅 {info[0]} · 放假")
        elif info and info[1]:
            self.holiday_lbl.setText("调休上班")
            self.holiday_lbl.setObjectName("workBlue")
        else:
            self.holiday_lbl.setText("")

        scheds = db.schedules_on(today_s)
        if not scheds:
            empty = QLabel("今天暂无日程，点击右上角「＋ 新建日程」添加")
            empty.setObjectName("muted")
            empty.setAlignment(Qt.AlignCenter)
            self.rows_layout.addWidget(empty)
        for s in scheds:
            self.rows_layout.addWidget(ScheduleRow(s, show_done=True, shell=self.shell))

        for sp in db.specials_on(today_s):
            icon = "🎂" if sp["type"] == "birthday" else "❤️"
            lbl = QLabel(f"{icon} 今天是「{sp['name']}」")
            lbl.setObjectName("holidayRed")
            self.special_layout.addWidget(lbl)
        info = holiday.holiday_info(today_s)
        if info and not info[1]:
            lbl = QLabel(f"📅 今天{info[0]}，法定节假日")
            lbl.setObjectName("holidayRed")
            self.special_layout.addWidget(lbl)
        if not self.special_layout.count():
            none_lbl = QLabel("无")
            none_lbl.setObjectName("muted")
            self.special_layout.addWidget(none_lbl)


class _RangePage(QWidget):
    """本周/本月共用：按日期分组的列表（所有日期均可勾选完成，含已完成/未完成汇总）。"""

    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self._summary_base = ""
        self._items = []
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.summary_lbl = QLabel()
        self.summary_lbl.setObjectName("sectionTitle")
        v.addWidget(self.summary_lbl)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(8)
        scroll.setWidget(self.body)
        v.addWidget(scroll, 1)

    def _set_summary(self, base_text: str, items):
        """记录本页展示的全部日程（含 done 状态）并刷新汇总行。"""
        self._summary_base = base_text
        self._items = list(items)
        self._refresh_summary()

    def _refresh_summary(self):
        total = len(self._items)
        done_n = sum(1 for it in self._items if it.get("done"))
        text = f"{self._summary_base} · 已完成 {done_n} 项 / 未完成 {total - done_n} 项"
        self.summary_lbl.setText(text)

    def _after_done(self):
        self._refresh_summary()

    def _section(self, d: datetime.date, scheds, specials, hinfo):
        d_s = d.isoformat()
        box = QFrame()
        box.setObjectName("card")
        bv = QVBoxLayout(box)
        bv.setContentsMargins(10, 8, 10, 8)
        bv.setSpacing(6)
        head = QHBoxLayout()
        is_today = d == datetime.date.today()
        title = f"{d.month}月{d.day}日 周{lunar_util.weekday_cn(d_s)}"
        lbl = QLabel(title + ("  ·  今天" if is_today else ""))
        lbl.setStyleSheet("font-weight:700;")
        head.addWidget(lbl)
        head.addStretch(1)
        if hinfo and not hinfo[1]:
            h = QLabel(f"{hinfo[0]}(休)")
            h.setObjectName("holidayRed")
            head.addWidget(h)
        elif hinfo and hinfo[1]:
            h = QLabel("班")
            h.setObjectName("workBlue")
            head.addWidget(h)
        bv.addLayout(head)
        for s in scheds:
            # 本周/本月任意日期的日程都可勾选“完成”（补记过去几天完成情况）
            bv.addWidget(ScheduleRow(s, show_done=True, shell=self.shell,
                                     on_done=self._after_done))
        for sp in specials:
            icon = "🎂" if sp["type"] == "birthday" else "❤️"
            sl = QLabel(f"{icon} {sp['name']}（{('农历' if sp['cal_type']=='lunar' else '阳历')}{sp['month']}月{sp['day']}日）")
            sl.setObjectName("holidayRed")
            bv.addWidget(sl)
        return box


class WeekPage(_RangePage):
    def refresh(self):
        _clear_layout(self.body_layout)
        today = datetime.date.today()
        monday = today - datetime.timedelta(days=today.weekday())
        items = []
        for i in range(7):
            d = monday + datetime.timedelta(days=i)
            d_s = d.isoformat()
            scheds = db.schedules_on(d_s)
            specials = db.specials_on(d_s)
            hinfo = holiday.holiday_info(d_s)
            items.extend(scheds)
            if scheds or specials or hinfo:
                self.body_layout.addWidget(self._section(d, scheds, specials, hinfo))
        self._set_summary(
            f"🗓 本周（{monday.month}月{monday.day}日 ~ "
            f"{(monday + datetime.timedelta(days=6)).month}月"
            f"{(monday + datetime.timedelta(days=6)).day}日）", items)


class MonthPage(_RangePage):
    def refresh(self):
        _clear_layout(self.body_layout)
        today = datetime.date.today()
        start = today.replace(day=1)
        nxt = (start + datetime.timedelta(days=32)).replace(day=1)
        items, shown = [], 0
        d = start
        while d < nxt:
            d_s = d.isoformat()
            scheds = db.schedules_on(d_s)
            specials = db.specials_on(d_s)
            items.extend(scheds)
            if scheds or specials:
                self.body_layout.addWidget(
                    self._section(d, scheds, specials, holiday.holiday_info(d_s)))
                shown += 1
            d += datetime.timedelta(days=1)
        self._set_summary(f"🗓 本月（{start.year}年{start.month}月）", items)
        if shown == 0:
            empty = QLabel("本月暂无日程")
            empty.setObjectName("muted")
            empty.setAlignment(Qt.AlignCenter)
            self.body_layout.addWidget(empty)


class ClickableLabel(QLabel):
    """可左键点击的 QLabel（用于年月标题）。"""

    clicked = Signal()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class DayCell(QFrame):
    def __init__(self, page, d: datetime.date):
        super().__init__()
        self.page = page
        self.date = d
        self._rest = False
        self.setObjectName("dayCell")
        self.setFixedSize(60, 66)
        v = QVBoxLayout(self)
        v.setContentsMargins(2, 3, 2, 3)
        v.setSpacing(0)
        self.dlbl = QLabel()
        self.dlbl.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.dlbl.setStyleSheet("font-weight:700; font-size:14px;")
        self.llbl = QLabel()
        self.llbl.setAlignment(Qt.AlignCenter)
        self.llbl.setObjectName("muted")
        self.llbl.setStyleSheet("font-size:10px;")
        self.mlbl = QLabel()
        self.mlbl.setAlignment(Qt.AlignCenter)
        self.mlbl.setTextFormat(Qt.RichText)
        self.mlbl.setStyleSheet("font-size:10px;")
        v.addWidget(self.dlbl)
        v.addWidget(self.llbl)
        v.addWidget(self.mlbl)
        v.addStretch(1)

    def set_rest(self, rest: bool):
        self._rest = rest

    def set_selected(self, selected: bool):
        name = "dayCellSelected" if selected else ("dayCellRest" if self._rest else "dayCell")
        self.setObjectName(name)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event):
        self.page.select_date(self.date)


class CalendarPage(QWidget):
    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        self.sel_date = datetime.date.today()
        self.view = self.sel_date.replace(day=1)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.jump_btn = QPushButton("跳转至")
        self.jump_btn.setToolTip("跳转到指定年月日（1900~2100）")
        self.jump_btn.clicked.connect(self._open_jump_dialog)
        top.addWidget(self.jump_btn)
        top.addStretch(1)
        self.prev_btn = QPushButton()
        self.prev_btn.setFixedWidth(26)
        self.prev_btn.setIcon(arrow_icon("left"))
        self.prev_btn.setIconSize(QSize(12, 12))
        self.next_btn = QPushButton()
        self.next_btn.setFixedWidth(26)
        self.next_btn.setIcon(arrow_icon("right"))
        self.next_btn.setIconSize(QSize(12, 12))
        self.title_lbl = ClickableLabel()
        self.title_lbl.setObjectName("appTitle")
        self.title_lbl.setAlignment(Qt.AlignCenter)
        self.title_lbl.setCursor(Qt.PointingHandCursor)
        self.title_lbl.setToolTip("点击选择年月")
        self.title_lbl.clicked.connect(self._open_year_month)
        top.addWidget(self.prev_btn)
        top.addWidget(self.title_lbl)
        top.addWidget(self.next_btn)
        top.addStretch(1)
        self.today_btn = QPushButton("跳转今日")
        self.today_btn.setToolTip("回到当前月份并选中今天")
        self.today_btn.clicked.connect(lambda *_: self.goto_date(datetime.date.today()))
        top.addWidget(self.today_btn)
        v.addLayout(top)

        self.grid_card = QFrame()
        self.grid_card.setObjectName("card")
        self.grid_outer = QVBoxLayout(self.grid_card)
        self.grid_outer.setContentsMargins(8, 8, 8, 8)
        self.grid = QGridLayout()
        self.grid.setSpacing(3)
        self.grid_outer.addLayout(self.grid)
        self.grid_outer.addStretch(1)  # 网格顶对齐，避免多余高度被星期表头行吃掉

        # 【预览】左右布局：左 = 黄历 + 当日日程（点日期即刷新，无需下滚），右 = 日历网格
        self.detail = QScrollArea()
        self.detail.setWidgetResizable(True)
        self.detail.setMinimumWidth(300)
        self.detail_body = QWidget()
        self.detail_layout = QVBoxLayout(self.detail_body)
        self.detail_layout.setContentsMargins(0, 0, 0, 0)
        self.detail_layout.setSpacing(6)
        self.detail.setWidget(self.detail_body)
        self.cols = QHBoxLayout()
        self.cols.setSpacing(8)
        self.cols.addWidget(self.detail, 1)
        self.cols.addWidget(self.grid_card, 0)
        v.addLayout(self.cols, 1)

        self.prev_btn.clicked.connect(lambda: self._nav(-1))
        self.next_btn.clicked.connect(lambda: self._nav(1))

    def _nav(self, delta):
        m = self.view.month + delta
        y = self.view.year
        if m < 1:
            y, m = y - 1, 12
        elif m > 12:
            y, m = y + 1, 1
        self.view = datetime.date(y, m, 1)
        if self.sel_date.month != m or self.sel_date.year != y:
            self.sel_date = self.view
        self.refresh()

    def select_date(self, d):
        self.sel_date = d
        self.refresh()

    def goto_date(self, d):
        """跳到指定日期所在月份并选中（新建周期日程后定位展示）。"""
        self.view = d.replace(day=1)
        self.sel_date = d
        self.refresh()

    def _open_jump_dialog(self):
        dlg = DateJumpDialog(self.shell.panel, initial=self.sel_date)
        if dlg.exec() and dlg._result:
            self.goto_date(dlg._result)

    def _open_year_month(self):
        pop = YearMonthPopup(self.shell.panel, self.view.year, self.view.month)
        pos = self.title_lbl.mapToGlobal(QPoint(0, self.title_lbl.height() + 2))
        pop.move(pos)
        pop.exec()
        if pop.selected:
            y, m = pop.selected
            last = calendar.monthrange(y, m)[1]
            self.view = datetime.date(y, m, 1)
            self.sel_date = datetime.date(y, m, min(self.sel_date.day, last))
            self.refresh()

    def refresh(self):
        self.title_lbl.setText(f"{self.view.year}年{self.view.month}月")
        # 清空旧网格
        while self.grid.count():
            it = self.grid.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()
        for c, name in enumerate(["一", "二", "三", "四", "五", "六", "日"]):
            h = QLabel(name)
            h.setAlignment(Qt.AlignCenter)
            h.setObjectName("muted")
            h.setStyleSheet("font-weight:700;")
            self.grid.addWidget(h, 0, c)

        month_scheds = db.schedules_range(self.view, self.view + datetime.timedelta(days=31))
        month_scheds = {k: v for k, v in month_scheds.items() if k.startswith(
            f"{self.view.year:04d}-{self.view.month:02d}")}
        specials_all = db.all_specials()
        first = self.view
        start = first - datetime.timedelta(days=first.weekday())
        today = datetime.date.today()
        for i in range(42):
            d = start + datetime.timedelta(days=i)
            cell = DayCell(self, d)
            in_month = d.month == self.view.month
            d_s = d.isoformat()
            hinfo = holiday.holiday_info(d_s)
            rest = d.weekday() >= 5 or bool(hinfo and not hinfo[1])
            cell.set_rest(rest)
            # 日号：休息日红色（含周末与法定节假日）
            cell.dlbl.setText(str(d.day))
            style = ""
            if rest:
                style = "font-weight:700; font-size:14px; color:#e53935;"
            elif d == today:
                style = "font-weight:800; font-size:14px; color:#4a7cff;"
            elif not in_month:
                style = "color:#b0b8c4;"
            if style:
                cell.dlbl.setStyleSheet(style)
            # 小字：节日/节气/农历日
            lunar = _Solar.fromYmd(d.year, d.month, d.day).getLunar()
            small_fest = list(lunar.getFestivals()) + list(_Solar.fromYmd(d.year, d.month, d.day).getFestivals())
            jieqi = lunar.getJieQi()
            if hinfo and not hinfo[1] and hinfo[0]:
                cell.llbl.setText(hinfo[0][:4])
                cell.llbl.setStyleSheet("font-size:10px; color:#e53935;")
            elif small_fest:
                cell.llbl.setText(small_fest[0][:4])
                cell.llbl.setStyleSheet("font-size:10px; color:#e53935;")
            elif jieqi:
                cell.llbl.setText(jieqi)
                cell.llbl.setStyleSheet("font-size:10px; color:#43a047;")
            else:
                cell.llbl.setText(lunar.getDayInChinese())
                cell.llbl.setStyleSheet("font-size:10px; color:#8a94a3;")
            if hinfo and hinfo[1]:
                cell.llbl.setText("班")
                cell.llbl.setStyleSheet("font-size:10px; color:#1e88e5; font-weight:700;")
            if not in_month:
                cell.llbl.setStyleSheet("font-size:10px; color:#c3cad4;")
            # 标记
            marks = []
            for sp in specials_all:
                if db.special_occurs(sp, d):
                    marks.append("🎂" if sp["type"] == "birthday" else "❤️")
            n = len(month_scheds.get(d_s, []))
            if n:
                marks.append(f"•{n}")  # ● 与 ◀ 同几何形状区块，存在缺字形风险，换 •
            if rest:
                marks.insert(0, '<span style="color:#e53935;font-weight:700;">休</span>')
            cell.mlbl.setText(" ".join(marks))
            cell.set_selected(d == self.sel_date)
            self.grid.addWidget(cell, 1 + i // 7, i % 7)

        self._refresh_detail()

    def _refresh_detail(self):
        _clear_layout(self.detail_layout)
        d = self.sel_date
        d_s = d.isoformat()
        info = lunar_util.lunar_info(d.year, d.month, d.day)

        head_card = QFrame()
        head_card.setObjectName("card")
        hv = QVBoxLayout(head_card)
        hv.setContentsMargins(12, 10, 12, 10)
        hv.setSpacing(4)
        r = QHBoxLayout()
        title = QLabel(f"{d.month}月{d.day}日 星期{lunar_util.weekday_cn(d_s)}"
                       + ("  ·  今天" if d == datetime.date.today() else ""))
        title.setObjectName("appTitle")
        r.addWidget(title)
        r.addStretch(1)
        hinfo = holiday.holiday_info(d_s)
        if hinfo and not hinfo[1]:
            h = QLabel(f"📅 {hinfo[0]}(休)")
            h.setObjectName("holidayRed")
            r.addWidget(h)
        elif hinfo and hinfo[1]:
            h = QLabel("调休上班")
            h.setObjectName("workBlue")
            r.addWidget(h)
        add_btn = QPushButton("＋ 新建日程")
        add_btn.clicked.connect(lambda *_: self.shell.new_schedule(preset_date=d))
        r.addWidget(add_btn)
        hv.addLayout(r)
        hv.addWidget(QLabel(f"{info['lunar_text']}　{info['ganzhi_year']}　{info['animal']}"))
        extra = []
        if info["festivals"]:
            extra.append("、".join(info["festivals"]))
        if info["jieqi"]:
            extra.append(info["jieqi"])
        if extra:
            fe = QLabel(" / ".join(extra))
            fe.setObjectName("holidayRed")
            hv.addWidget(fe)
        yi = QLabel(f"宜：{info['yi']}")
        yi.setWordWrap(True)
        ji = QLabel(f"忌：{info['ji']}")
        ji.setWordWrap(True)
        hv.addWidget(yi)
        hv.addWidget(ji)
        sp_btn = QPushButton("＋ 添加生日/纪念日（该日）")
        sp_btn.clicked.connect(lambda *_: self.shell.add_special_for(d))
        hv.addWidget(sp_btn)
        self.detail_layout.addWidget(head_card)

        scheds = db.schedules_on(d_s)
        s1 = QLabel("📋 当日日程")
        s1.setObjectName("sectionTitle")
        self.detail_layout.addWidget(s1)
        if not scheds:
            e = QLabel("无")
            e.setObjectName("muted")
            self.detail_layout.addWidget(e)
        for s in scheds:
            self.detail_layout.addWidget(ScheduleRow(s, show_done=True, shell=self.shell))

        s2 = QLabel("🎉 特殊日子")
        s2.setObjectName("sectionTitle")
        self.detail_layout.addWidget(s2)
        specials = db.specials_on(d_s)
        if not specials:
            e2 = QLabel("无")
            e2.setObjectName("muted")
            self.detail_layout.addWidget(e2)
        for sp in specials:
            icon = "🎂" if sp["type"] == "birthday" else "❤️"
            cal = "农历" if sp["cal_type"] == "lunar" else "阳历"
            lbl = QLabel(f"{icon} {sp['name']}（{cal}{sp['month']}月{sp['day']}日）")
            lbl.setObjectName("holidayRed")
            self.detail_layout.addWidget(lbl)
        self.detail_layout.addStretch(1)


class _HolidayRefresher(QObject):
    done = Signal(str)


class MorePage(QWidget):
    def __init__(self, shell):
        super().__init__()
        self.shell = shell
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        body = QWidget()
        bv = QVBoxLayout(body)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(8)

        # 通用设置
        c1 = QFrame()
        c1.setObjectName("card")
        f1 = QVBoxLayout(c1)
        f1.setContentsMargins(12, 10, 12, 10)
        t1 = QLabel("⚙️ 通用设置")
        t1.setObjectName("sectionTitle")
        f1.addWidget(t1)
        self.autostart_cb = QCheckBox("开机自启动")
        self.autostart_cb.setChecked(autostart.is_enabled())
        self.autostart_cb.toggled.connect(self._toggle_autostart)
        f1.addWidget(self.autostart_cb)
        self.sound_cb = QCheckBox("提醒声音")
        self.sound_cb.setChecked(db.setting_get("sound", "on") == "on")
        self.sound_cb.toggled.connect(
            lambda v_: db.setting_set("sound", "on" if v_ else "off"))
        f1.addWidget(self.sound_cb)
        dock_row = QHBoxLayout()
        dock_row.addWidget(QLabel("贴边位置"))
        self.dock_combo = QComboBox()
        self.dock_combo.addItem("屏幕右侧", "right")
        self.dock_combo.addItem("屏幕左侧", "left")
        self.dock_combo.setCurrentIndex(0 if db.setting_get("dock_side", "right") == "right" else 1)
        self.dock_combo.currentIndexChanged.connect(self._change_dock)
        dock_row.addWidget(self.dock_combo)
        dock_row.addStretch(1)
        f1.addLayout(dock_row)
        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("界面主题"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("跟随系统", "auto")
        self.theme_combo.addItem("浅色", "light")
        self.theme_combo.addItem("深色", "dark")
        self.theme_combo.setCurrentIndex(self.theme_combo.findData(db.setting_get("theme", "auto")))
        self.theme_combo.currentIndexChanged.connect(self._change_theme)
        theme_row.addWidget(self.theme_combo)
        theme_row.addStretch(1)
        f1.addLayout(theme_row)

        # 提醒时间节点配置（提前天数多选 + 节点多选/自定义添加）
        r_title = QLabel("⏰ 提醒时间节点")
        r_title.setObjectName("sectionTitle")
        f1.addWidget(r_title)
        days_row = QHBoxLayout()
        days_row.addWidget(QLabel("提前提醒"))
        self.day_cbs = {}
        for a in (3, 2, 1):
            cb = QCheckBox(f"{a}天前")
            self.day_cbs[a] = cb
            cb.blockSignals(True)
            cb.setChecked(a in reminders.get_days_ahead())
            cb.blockSignals(False)
            cb.toggled.connect(self._save_days_ahead)
            days_row.addWidget(cb)
        days_row.addStretch(1)
        f1.addLayout(days_row)
        self.nodes_lay = QVBoxLayout()
        self.nodes_lay.setSpacing(2)
        f1.addLayout(self.nodes_lay)
        add_row = QHBoxLayout()
        self.node_input = QLineEdit()
        self.node_input.setPlaceholderText("添加时间节点：10:00 / 9点30（中英文冒号均可）")
        self.node_input.returnPressed.connect(self._add_node)
        add_row.addWidget(self.node_input, 1)
        add_btn = QPushButton("添加节点")
        add_btn.clicked.connect(self._add_node)
        add_row.addWidget(add_btn)
        f1.addLayout(add_row)
        reset_row = QHBoxLayout()
        reset_btn = QPushButton("恢复默认提醒配置")
        reset_btn.clicked.connect(self._reset_remind)
        reset_row.addWidget(reset_btn)
        reset_row.addStretch(1)
        f1.addLayout(reset_row)
        self.remind_hint = QLabel()
        self.remind_hint.setObjectName("muted")
        self.remind_hint.setWordWrap(True)
        f1.addWidget(self.remind_hint)
        self._rebuild_nodes()
        self._update_remind_hint()
        bv.addWidget(c1)

        # 节假日
        c2 = QFrame()
        c2.setObjectName("card")
        f2 = QVBoxLayout(c2)
        f2.setContentsMargins(12, 10, 12, 10)
        t2 = QLabel("🇨🇳 法定节假日数据")
        t2.setObjectName("sectionTitle")
        f2.addWidget(t2)
        self.holiday_status = QLabel(holiday.cache_years_text())
        self.holiday_status.setWordWrap(True)
        self.holiday_status.setObjectName("muted")
        f2.addWidget(self.holiday_status)
        self.refresh_btn = QPushButton("联网刷新节假日")
        self.refresh_btn.clicked.connect(self._refresh_holidays)
        f2.addWidget(self.refresh_btn)
        bv.addWidget(c2)

        # 特殊日子
        c3 = QFrame()
        c3.setObjectName("card")
        f3 = QVBoxLayout(c3)
        f3.setContentsMargins(12, 10, 12, 10)
        t3 = QLabel("🎂 特殊日子管理")
        t3.setObjectName("sectionTitle")
        f3.addWidget(t3)
        manage_btn = QPushButton("管理生日 / 纪念日")
        manage_btn.clicked.connect(lambda *_: self.shell.open_specials_manager())
        f3.addWidget(manage_btn)
        bv.addWidget(c3)

        # 数据备份 + Excel 导入导出
        c4 = QFrame()
        c4.setObjectName("card")
        f4 = QVBoxLayout(c4)
        f4.setContentsMargins(12, 10, 12, 10)
        t4 = QLabel("💾 数据备份 / Excel 导入")
        t4.setObjectName("sectionTitle")
        f4.addWidget(t4)
        row = QHBoxLayout()
        export_btn = QPushButton("导出备份(JSON)")
        export_btn.clicked.connect(self._export)
        import_btn = QPushButton("导入备份(JSON)")
        import_btn.clicked.connect(self._import)
        row.addWidget(export_btn)
        row.addWidget(import_btn)
        row.addStretch(1)
        f4.addLayout(row)
        row2 = QHBoxLayout()
        export_x_btn = QPushButton("导出 Excel 日程")
        export_x_btn.clicked.connect(self._export_excel)
        import_x_btn = QPushButton("从 Excel 导入日程")
        import_x_btn.setObjectName("primary")
        import_x_btn.clicked.connect(self._import_excel)
        row2.addWidget(export_x_btn)
        row2.addWidget(import_x_btn)
        row2.addStretch(1)
        f4.addLayout(row2)
        excel_hint = QLabel(
            "Excel 列（第一行表头）：日期、时间、内容、紧急程度(1-3)、重复(不重复/每天/每周/每月/每年)，"
            "支持 .xlsx 与 .csv；导出后可直接编辑再导入，不覆盖现有日程。")
        excel_hint.setObjectName("muted")
        excel_hint.setWordWrap(True)
        f4.addWidget(excel_hint)
        data_hint = QLabel(f"数据目录：{db.DATA_DIR}")
        data_hint.setObjectName("muted")
        data_hint.setWordWrap(True)
        f4.addWidget(data_hint)
        bv.addWidget(c4)

        # 关于
        c5 = QFrame()
        c5.setObjectName("card")
        f5 = QVBoxLayout(c5)
        f5.setContentsMargins(12, 10, 12, 10)
        t5 = QLabel("ℹ️ 关于")
        t5.setObjectName("sectionTitle")
        f5.addWidget(t5)
        about = QLabel(f"工作助手 {APP_VERSION}\n桌面日程提醒 · 贴边吸附 · 农历黄历 · 法定节假日")
        about.setObjectName("muted")
        f5.addWidget(about)
        bv.addWidget(c5)

        bv.addStretch(1)
        scroll.setWidget(body)
        v.addWidget(scroll)

    def _toggle_autostart(self, on):
        if not autostart.set_enabled(on):
            warn_msg(self, "失败", "设置开机自启动失败（注册表写入被拒绝）")
            self.autostart_cb.blockSignals(True)
            self.autostart_cb.setChecked(autostart.is_enabled())
            self.autostart_cb.blockSignals(False)

    def _change_dock(self):
        db.setting_set("dock_side", self.dock_combo.currentData())
        self.shell.place_bar()

    def _change_theme(self):
        db.setting_set("theme", self.theme_combo.currentData())
        theme.apply()

    # ---------- 提醒时间节点配置 ----------

    def _rebuild_nodes(self):
        """按当前配置重建节点勾选行：默认 6 节点恒可见（可取消勾选），自定义节点可删除。"""
        while self.nodes_lay.count():
            item = self.nodes_lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        active = set(reminders.get_nodes())
        self.node_cbs = {}
        for t in sorted(set(reminders.DEFAULT_NODES) | active):
            row = QHBoxLayout()
            row.setSpacing(6)
            cb = QCheckBox(t)
            cb.blockSignals(True)
            cb.setChecked(t in active)
            cb.blockSignals(False)
            cb.toggled.connect(self._save_nodes)
            self.node_cbs[t] = cb
            row.addWidget(cb)
            if t not in reminders.DEFAULT_NODES:
                del_btn = QPushButton("删除")
                del_btn.setToolTip("彻底移除该自定义节点")
                del_btn.clicked.connect(lambda _=False, n=t: self._del_node(n))
                row.addWidget(del_btn)
            row.addStretch(1)
            holder = QWidget()
            holder.setLayout(row)
            self.nodes_lay.addWidget(holder)

    def _save_nodes(self):
        reminders.set_nodes([t for t, cb in self.node_cbs.items() if cb.isChecked()])
        self._update_remind_hint()

    def _add_node(self):
        text = self.node_input.text().strip()
        if not text:
            return
        norm = reminders._norm_node(text)
        if not norm:
            warn_msg(self, "无法识别", f"时间“{text}”看不懂，请输入如 10:00 或 9点30")
            return
        if norm in self.node_cbs:
            self.node_cbs[norm].setChecked(True)  # 已存在 → 直接勾选启用
        else:
            reminders.set_nodes(set(reminders.get_nodes()) | {norm})
            self._rebuild_nodes()
        self.node_input.clear()
        self._update_remind_hint()

    def _del_node(self, node):
        reminders.set_nodes(set(reminders.get_nodes()) - {node})
        self._rebuild_nodes()
        self._update_remind_hint()

    def _save_days_ahead(self):
        reminders.set_days_ahead(
            [a for a, cb in self.day_cbs.items() if cb.isChecked()])
        self._update_remind_hint()

    def _reset_remind(self):
        reminders.set_nodes(reminders.DEFAULT_NODES)
        reminders.set_days_ahead(reminders.DEFAULT_DAYS_AHEAD)
        self._rebuild_nodes()
        for a, cb in self.day_cbs.items():
            cb.blockSignals(True)
            cb.setChecked(a in reminders.get_days_ahead())
            cb.blockSignals(False)
        self._update_remind_hint()

    def _update_remind_hint(self):
        nodes = reminders.get_nodes()
        days = reminders.get_days_ahead()
        d_txt = "、".join(f"提前{a}天" for a in days) if days else "不提前"
        n_txt = "、".join(nodes) if nodes else "（未选节点，仅当天提前1小时/半小时提醒）"
        self.remind_hint.setText(
            f"当前配置：{d_txt}的日程，在 {n_txt} 弹窗提醒。"
            "当天日程始终有提前1小时/半小时提醒；改动立即生效。")

    def _refresh_holidays(self):
        self.refresh_btn.setEnabled(False)
        self.holiday_status.setText("正在联网刷新节假日…")
        holder = {}

        def work():
            try:
                holder["msg"] = holiday.refresh()
            except Exception as e:
                holder["msg"] = f"刷新失败：{e}"

        threading.Thread(target=work, daemon=True).start()

        def poll():
            if "msg" in holder:
                self.holiday_status.setText(holder["msg"])
                self.refresh_btn.setEnabled(True)
            else:
                QTimer.singleShot(400, poll)

        QTimer.singleShot(400, poll)

    def _export(self):
        path, _ = QFileDialog.getSaveFileName(self, "导出备份", "workassistant_backup.json", "JSON (*.json)")
        if not path:
            return
        import json
        data = db.export_all()
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        info_msg(self, "导出成功", f"备份已导出到：\n{path}")

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(self, "导入备份", "", "JSON (*.json)")
        if not path:
            return
        if not confirm_msg(self, "导入备份",
                           "导入将覆盖当前所有日程与特殊日子数据，确定继续吗？"):
            return
        import json
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            db.import_all(data)
            info_msg(self, "导入成功", "数据已导入")
        except Exception as e:
            warn_msg(self, "导入失败", f"文件解析失败：{e}")

    def _export_excel(self):
        try:
            path, _ = QFileDialog.getSaveFileName(
                self, "导出 Excel 日程", "日程表.xlsx", "Excel (*.xlsx)")
            if not path:
                return
            n = excel_io.export_xlsx(path, db.all_schedules())
            info_msg(self, "导出成功",
                     f"已导出 {n} 条日程到：\n{path}\n\n可直接编辑后用「从 Excel 导入日程」批量加回。")
        except Exception as e:
            warn_msg(self, "导出失败", str(e))

    def _import_excel(self):
        try:
            path, _ = QFileDialog.getOpenFileName(
                self, "从 Excel 导入日程", "", "表格文件 (*.xlsx *.csv)")
            if not path:
                return
            items, errors = excel_io.import_file(path)
            if not items:
                detail = "\n".join(errors[:8]) if errors else "未解析到有效数据行"
                warn_msg(self, "没有可导入的日程", detail)
                return
            preview = "\n".join(
                f"· {i['date']} {i['time']}  {i['content']}" for i in items[:8])
            if len(items) > 8:
                preview += f"\n… 共 {len(items)} 条"
            msg = f"解析到 {len(items)} 条有效日程：\n{preview}"
            if errors:
                msg += f"\n\n另有 {len(errors)} 行无法解析：\n" + "\n".join(errors[:5])
            msg += "\n\n确认添加这些日程吗？（不覆盖现有数据）"
            if confirm_msg(self, "确认导入", msg):
                for it in items:
                    db.add_schedule(**it)
                self.shell.panel.show_page(self.shell.current_page)
                info_msg(self, "导入成功", f"已添加 {len(items)} 条日程")
        except Exception as e:
            warn_msg(self, "导入失败", str(e))


# ------------------------------------------------------------------ 面板与贴边窄条
PANEL_W = 508           # 常规页面宽度
PANEL_W_CALENDAR = 860  # 日历页：左黄历/日程 + 右日历网格 并排显示
PANEL_H = 660
CALENDAR_PAGE_INDEX = 3


class MainPanel(QWidget):
    def __init__(self, shell):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.shell = shell
        self.pinned = False
        self.setFixedSize(PANEL_W, PANEL_H)
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(8)

        head = QHBoxLayout()
        title = QLabel("📅 工作助手")
        title.setObjectName("appTitle")
        head.addWidget(title)
        head.addStretch(1)
        new_btn = QPushButton("＋ 新建日程")
        new_btn.setObjectName("primary")
        new_btn.clicked.connect(lambda *_: self.shell.new_schedule())
        collapse_btn = QPushButton("收起 ×")
        collapse_btn.clicked.connect(lambda *_: self.shell.collapse_panel())
        head.addWidget(new_btn)
        head.addWidget(collapse_btn)
        v.addLayout(head)

        self.stack = QStackedWidget()
        self.pages = [
            TodayPage(shell), WeekPage(shell), MonthPage(shell),
            CalendarPage(shell), MorePage(shell),
        ]
        for p in self.pages:
            self.stack.addWidget(p)
        v.addWidget(self.stack, 1)

    def show_page(self, idx):
        # 日历页加宽面板（左黄历/日程 + 右日历并排），其他页面恢复常规宽度
        w = PANEL_W_CALENDAR if idx == CALENDAR_PAGE_INDEX else PANEL_W
        if self.width() != w:
            self.setFixedSize(w, PANEL_H)
            try:
                self.shell._position_panel()
            except Exception:
                pass
        self.stack.setCurrentIndex(idx)
        try:
            self.pages[idx].refresh()
        except Exception:
            pass

    def closeEvent(self, event):
        event.ignore()
        self.hide()


class EdgeBar(QWidget):
    def __init__(self, shell):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.shell = shell
        self.setFixedSize(64, 348)
        v = QVBoxLayout(self)
        v.setContentsMargins(5, 8, 5, 8)
        v.setSpacing(4)
        logo = QLabel("📅")
        logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet("font-size:22px;")
        v.addWidget(logo)
        self.tabs = []
        for i, name in enumerate(["今日", "本周", "本月", "日历", "更多"]):
            b = QPushButton(name)
            b.setObjectName("tabBtn")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, idx=i: self.shell.on_tab_clicked(idx))
            v.addWidget(b)
            self.tabs.append(b)
        v.addStretch(1)
        # 拖拽贴边：按住空白处可上下移动，拖到另一侧换边
        self._dragging = False
        self._drag_offset = None
        self.setCursor(Qt.SizeAllCursor)
        self.setToolTip("按住空白处拖动：上下调节位置；拖到屏幕另一侧可换边贴靠")

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._drag_offset = (event.globalPosition().toPoint()
                                 - self.frameGeometry().topLeft())
            self.shell.collapse_panel()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and self._drag_offset is not None:
            pos = event.globalPosition().toPoint() - self._drag_offset
            geo = QGuiApplication.primaryScreen().availableGeometry()
            pos.setX(max(geo.left(), min(pos.x(), geo.right() - self.width())))
            pos.setY(max(geo.top(), min(pos.y(), geo.bottom() - self.height())))
            self.move(pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._dragging and event.button() == Qt.LeftButton:
            self._dragging = False
            self.shell.snap_after_drag()
        super().mouseReleaseEvent(event)

    def set_active(self, idx: int, active: bool):
        for i, b in enumerate(self.tabs):
            b.setChecked(active and i == idx)

    def enterEvent(self, event):
        self.shell.show_panel(pin=False)

    def leaveEvent(self, event):
        pass  # 收起由 AppShell 的悬浮看门狗统一处理


class AppShell(QObject):
    def __init__(self, icon_path=None):
        super().__init__()
        self.current_page = 0
        self.bar = EdgeBar(self)
        self.panel = MainPanel(self)
        self._had_focus = False
        self._none_count = 0
        self._last_pin_ts = 0.0

        self._hover_timer = QTimer(self)
        self._hover_timer.setInterval(400)
        self._hover_timer.timeout.connect(self._watch_hover)
        self._hover_timer.start()

        self.tray = QSystemTrayIcon()
        icon = QIcon(icon_path) if icon_path and os.path.exists(icon_path) else QIcon()
        self.tray.setIcon(icon)
        menu = QMenu()
        act_show = QAction("显示主面板", menu, triggered=lambda: self.show_panel(True))
        act_new = QAction("新建日程", menu, triggered=lambda: self.new_schedule())
        act_special = QAction("生日/纪念日管理", menu, triggered=lambda: self.open_specials_manager())
        act_quit = QAction("退出", menu, triggered=self.quit)
        for a in (act_show, act_new, act_special):
            menu.addAction(a)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("工作助手")
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()
        self.tray.activated.connect(
            lambda reason: self.show_panel(True)
            if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)

        self.place_bar()
        self.show_panel(pin=False)

    # ---- 位置 ----
    def place_bar(self):
        side = db.setting_get("dock_side", "right")
        geo = QGuiApplication.primaryScreen().availableGeometry()
        x = geo.right() - self.bar.width() - 1 if side == "right" else geo.left() + 1
        y_s = db.setting_get("bar_y", "")
        y = None
        if y_s:
            try:
                y = int(y_s)
            except ValueError:
                y = None
        if y is None or not (geo.top() <= y <= geo.bottom() - self.bar.height()):
            y = geo.center().y() - self.bar.height() // 2
        self.bar.move(x, y)
        self.bar.show()
        if self.panel.isVisible():
            self._position_panel()

    def snap_after_drag(self):
        """拖拽释放：按中心点判定贴左/贴右并记忆位置。"""
        geo = QGuiApplication.primaryScreen().availableGeometry()
        center_x = self.bar.x() + self.bar.width() / 2
        side = "left" if center_x < geo.center().x() else "right"
        db.setting_set("dock_side", side)
        db.setting_set("bar_y", self.bar.y())
        self.place_bar()

    def _position_panel(self):
        side = db.setting_get("dock_side", "right")
        geo = QGuiApplication.primaryScreen().availableGeometry()
        bg = self.bar.frameGeometry()
        x = bg.left() - self.panel.width() if side == "right" else bg.right() + 1
        y = min(max(bg.top(), geo.top() + 8), geo.bottom() - self.panel.height() - 8)
        self.panel.move(x, y)

    # ---- 显示/收起 ----
    def show_panel(self, pin=False):
        if pin:
            self.panel.pinned = True
            self._last_pin_ts = time.time()
            self._had_focus = False
            self._none_count = 0
        self._position_panel()
        self.panel.show()
        self.panel.raise_()
        if pin:
            self.panel.activateWindow()
        self.panel.show_page(self.current_page)
        self.sync_tabs()

    def collapse_panel(self):
        self.panel.pinned = False
        self.panel.hide()
        self.sync_tabs()

    def on_tab_clicked(self, idx):
        if self.panel.isVisible() and self.panel.pinned and self.current_page == idx:
            self.collapse_panel()
        else:
            self.current_page = idx
            self.show_panel(pin=True)

    def _watch_hover(self):
        if not self.panel.isVisible():
            self._had_focus = False
            self._none_count = 0
            return
        pos = QCursor.pos()
        inside = (self.bar.frameGeometry().contains(pos)
                  or self.panel.frameGeometry().contains(pos))
        if not self.panel.pinned:
            # 悬浮预览态：鼠标移出面板与窄条即收起
            if not inside:
                self.panel.hide()
                self.sync_tabs()
            return
        # 钉住态：点击工作助手以外的地方（面板失焦）→ 自动收起贴边
        active = QApplication.activeWindow()
        ours = active is not None and (
            active is self.panel or active is self.bar
            or isinstance(active, QDialog))
        if ours:
            self._had_focus = True
            self._none_count = 0
        else:
            self._none_count += 1
        if (self._had_focus and self._none_count >= 2
                and time.time() - self._last_pin_ts > 1.5):
            self.collapse_panel()
            self._had_focus = False
            self._none_count = 0

    def sync_tabs(self):
        self.bar.set_active(self.current_page, self.panel.isVisible() and self.panel.pinned)

    # ---- 业务动作 ----
    def new_schedule(self, preset_date=None):
        dlg = ScheduleDialog(self.panel, preset_date=preset_date)
        if dlg.exec() and dlg._result:
            try:
                db.add_schedule(**dlg._result)
            except Exception as e:
                warn_msg(self.panel, "保存失败", f"写入数据库失败：{e}")
                return
            self._reveal_after_add(dlg._result["date"], dlg._result["repeat_type"])

    def _reveal_after_add(self, date_s: str, repeat_type: str):
        """保存后若该日程今天不可见（如每周四的日程在周一），自动跳到日历页定位，避免"以为没保存上"。"""
        d = datetime.date.fromisoformat(date_s)
        if db.occurs_on(d, repeat_type, datetime.date.today()):
            self.panel.show_page(self.current_page)
            return
        self.current_page = 3  # 日历页
        self.panel.pages[3].goto_date(d)
        self.show_panel(pin=True)

    def edit_schedule(self, sched):
        dlg = ScheduleDialog(self.panel, schedule=sched)
        ok = dlg.exec()
        if ok and dlg._deleted:
            try:
                db.delete_schedule(sched["id"])
            except Exception as e:
                warn_msg(self.panel, "删除失败", str(e))
        elif ok and dlg._result:
            try:
                db.update_schedule(sched["id"], **dlg._result)
            except Exception as e:
                warn_msg(self.panel, "保存失败", str(e))
        self.panel.show_page(self.current_page)

    def open_specials_manager(self):
        dlg = SpecialsManagerDialog(self.panel)
        dlg.exec()
        self.panel.show_page(self.current_page)

    def add_special_for(self, preset_date):
        dlg = SpecialDialog(self.panel, preset_date=preset_date)
        if dlg.exec() and dlg._result:
            db.add_special(**dlg._result)
            self.panel.show_page(self.current_page)

    def quit(self):
        self.tray.hide()
        QApplication.quit()
