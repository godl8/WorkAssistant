# -*- coding: utf-8 -*-
"""冒烟测试：offscreen 下验证数据层/提醒引擎/农历黄历/节假日/UI 装配。"""
import os
import shutil
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["WORKASSISTANT_DATA_DIR"] = os.path.join(tempfile.gettempdir(), "wa_smoke_test")
shutil.rmtree(os.environ["WORKASSISTANT_DATA_DIR"], ignore_errors=True)  # 每轮干净库，避免残留数据干扰
os.environ["QT_LOGGING_RULES"] = "*.debug=false"

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import datetime

from app import db

db.init_db()

# ---------------- 逻辑层测试 ----------------
from app import reminders

now = datetime.datetime.now()
today = now.date()
mid = datetime.datetime.combine(today, datetime.time(0, 0))

# 1) 当天日程：用合成时间做确定性测试（事件 10:00）
#    1a) 08:35 时补发 08:30 关键节点提醒
sid1 = db.add_schedule(today.isoformat(), "10:00", "测试日程A", urgency=3)
sim_now = datetime.datetime.combine(today, datetime.time(8, 35))
items = reminders.collect_reminders(sim_now, mid)
work_a = [i for i in items if i.get("title") == "测试日程A"]
assert work_a, f"日程A节点提醒失败: {items}"
assert work_a[0]["urgency"] == 3
db.ack(work_a[0]["key"])
items2 = reminders.collect_reminders(sim_now, mid)
assert not [i for i in items2 if i.get("title") == "测试日程A"], "已确认提醒仍触发"

#    1b) 09:32 时触发"提前半小时"(09:30)，且事件后(10:05)不再提醒
sim_now2 = datetime.datetime.combine(today, datetime.time(9, 32))
items_half = reminders.collect_reminders(
    sim_now2, datetime.datetime.combine(today, datetime.time(9, 0)))
ha = [i for i in items_half if i.get("title") == "测试日程A"]
assert ha and ha[0]["detail"].startswith("今天 10:00"), f"提前半小时未触发: {items_half}"
db.mute_schedule_day(sid1, today.isoformat())
assert not [i for i in reminders.collect_reminders(sim_now2, mid)
            if i.get("title") == "测试日程A"], "静音后仍触发"
sim_past = datetime.datetime.combine(today, datetime.time(10, 5))
assert not [i for i in reminders.collect_reminders(sim_past, mid)
            if i.get("title") == "测试日程A"], "事件后仍触发"

# 2) 明天日程 → 今天关键节点提醒（合成时间 09:05，确保 8:30/9:00 已过）
tomorrow = today + datetime.timedelta(days=1)
db.add_schedule(tomorrow.isoformat(), "10:00", "测试日程B", urgency=1)
sim_morning = datetime.datetime.combine(today, datetime.time(9, 5))
items3 = reminders.collect_reminders(sim_morning, mid)
assert len([i for i in items3 if i.get("title") == "测试日程B"]) >= 1, f"明天日程未提醒: {[(i['title'], i['detail']) for i in items3]}"

# 2b) 自定义提醒配置：仅提前1天、节点仅 10:00 → 明天日程只在今天 10:00 提醒
reminders.set_days_ahead([1])
reminders.set_nodes(["10:00"])
assert reminders.get_days_ahead() == [1] and reminders.get_nodes() == ["10:00"]
sim_custom = datetime.datetime.combine(today, datetime.time(10, 5))
items_c = reminders.collect_reminders(
    sim_custom, datetime.datetime.combine(today, datetime.time(9, 5)))
cb_list = [i for i in items_c if i.get("title") == "测试日程B"]
assert cb_list and cb_list[0]["detail"].startswith("明天 10:00"), \
    f"自定义节点未生效: {[(i['title'], i['detail']) for i in items_c]}"
assert "提前1天提醒" in cb_list[0]["detail"], cb_list[0]["detail"]

# 2c) 提前3天 + 多节点（含自定义 16:45，写法 4点半45 不行就用 16:45）→ 大后天日程在后天不弹
reminders.set_days_ahead([3])
reminders.set_nodes(["08:30", "16:45"])
day3 = today + datetime.timedelta(days=3)
sid_d3 = db.add_schedule(day3.isoformat(), "12:00", "测试日程D3", urgency=2)
items_d3 = reminders.collect_reminders(
    datetime.datetime.combine(today, datetime.time(16, 46)), mid)
d3 = [i for i in items_d3 if i.get("title") == "测试日程D3"]
assert d3 and d3[0]["detail"].startswith("大后天 12:00"), \
    f"提前3天未生效: {[(i['title'], i['detail']) for i in items_d3]}"
assert not [i for i in reminders.collect_reminders(sim_morning, mid)
            if i.get("title") == "测试日程B"], "仅提前3天时，明天日程仍被提醒"

# 2d) 清空节点与恢复默认
reminders.set_nodes([])
assert reminders.get_nodes() == [], "清空节点未保存"
reminders.set_days_ahead(reminders.DEFAULT_DAYS_AHEAD)
reminders.set_nodes(reminders.DEFAULT_NODES)
db.delete_schedule(sid_d3)
assert reminders.get_days_ahead() == [2, 1]
assert reminders.get_nodes() == reminders.DEFAULT_NODES

# 3) 特殊日子：阳历今天生日 → 9 点轻提醒（sim_morning 已过 9 点，必须触发）
db.add_special("birthday", "张三", today.month, today.day, "solar", 1)
items4 = reminders.collect_reminders(sim_morning, mid)
has_special = any(i.get("kind") == "special" for i in items4)
assert has_special, f"生日提醒未触发: {items4}"

# 5) 周期展开
assert db.occurs_on(datetime.date(2026, 1, 5), "weekly", datetime.date(2026, 1, 12))
assert not db.occurs_on(datetime.date(2026, 1, 5), "weekly", datetime.date(2026, 1, 13))
assert db.occurs_on(datetime.date(2026, 1, 31), "monthly", datetime.date(2026, 3, 31))
assert db.occurs_on(datetime.date(2024, 2, 29), "yearly", datetime.date(2026, 2, 28)) is False

# 6) 农历/黄历
from app import lunar_util

info = lunar_util.lunar_info(2026, 2, 17)
assert "正月初一" in info["lunar_text"], info["lunar_text"]
assert info["yi"] and info["ji"]
info_str = lunar_util.lunar_info_str("2026-10-01")
assert "国庆节" in info_str

# 7) 节假日兜底（HolidayUtil 内置官方数据，2026/2027 已含）
from app import holiday

h = holiday.holiday_info("2026-10-01")
assert h and not h[1], f"国庆兜底失败: {h}"
h2 = holiday.holiday_info("2026-02-17")
assert h2 and h2[0] == "春节", f"春节兜底失败: {h2}"

# 8) 导出/导入
data = db.export_all()
assert len(data["schedules"]) >= 2 and len(data["specials"]) >= 1

# 9) Excel / CSV 导入导出
from app import excel_io

assert excel_io.HAS_OPENPYXL, "openpyxl 未安装"
data_dir = os.environ["WORKASSISTANT_DATA_DIR"]
xp = os.path.join(data_dir, "test_export.xlsx")
n = excel_io.export_xlsx(xp, db.all_schedules())
assert n >= 2
items_e, errors_e = excel_io.import_file(xp)
assert len(items_e) >= 2 and not errors_e, (items_e, errors_e)

from openpyxl import Workbook

wb = Workbook()
ws = wb.active
ws.append(excel_io.HEADER)
ws.append(["2026-12-10", "09:30", "周四例会", 2, "每周"])
ws.append(["12/20", "9点", "月度盘点", "高", "每月"])
ws.append(["坏日期", "xx:xx", "", 5, ""])
xp2 = os.path.join(data_dir, "test_import.xlsx")
wb.save(xp2)
items_x, errors_x = excel_io.import_file(xp2)
assert len(items_x) == 2 and len(errors_x) == 1, (items_x, errors_x)
assert items_x[0]["date"] == "2026-12-10" and items_x[0]["repeat_type"] == "weekly"
assert items_x[1]["date"] == datetime.date(datetime.date.today().year, 12, 20).isoformat()
assert items_x[1]["time"] == "09:00" and items_x[1]["urgency"] == 3

import csv as _csv

csv_path = os.path.join(data_dir, "test_import.csv")
with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
    w = _csv.writer(f)
    w.writerow(excel_io.HEADER)
    w.writerow(["2026-12-25", "14:00", "CSV日程", 3, "不重复"])
items_c, _ = excel_io.import_file(csv_path)
assert len(items_c) == 1 and items_c[0]["content"] == "CSV日程"

print("[OK] Excel/CSV 导入导出测试通过")

print("[OK] 逻辑层测试通过")

# ---------------- UI 冒烟 ----------------
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
from app import theme

theme.apply()

from app.ui_main import AppShell
from app.popup import ReminderPopup

shell = AppShell(icon_path=None)
shell.bar.show()
for idx in range(5):
    shell.panel.show_page(idx)

p = ReminderPopup()
p.add_items([
    {"key": "t1", "kind": "work", "urgency": 3, "title": "冒烟日程", "detail": "今天 12:00"},
    {"key": "t2", "kind": "special", "icon": "🎂", "title": "张三 的生日", "detail": "今天 · 阳历12月1日"},
])

from app.dialogs import ScheduleDialog, SpecialDialog

d1 = ScheduleDialog(shell.panel)
d2 = SpecialDialog(shell.panel)

# ---- 回归：对话框 _save → 数据库（关键字传参链路，曾因参数名不一致全员炸过） ----
from PySide6.QtCore import QDate, QTime

d1.date_edit.setDate(QDate(2026, 12, 3))
d1.time_input.setText("09:00")
d1.content_edit.setPlainText("每周四回归测试")
d1.urgency_combo.setCurrentIndex(1)
d1.repeat_combo.setCurrentIndex(1)  # weekly
d1._save()
assert d1._result and d1._result["date"] == "2026-12-03", d1._result
db.add_schedule(**d1._result)  # ← 曾在这里 TypeError
assert any(s["content"] == "每周四回归测试" for s in db.schedules_on("2026-12-03")), \
    "对话框保存的每周四日程未按周期出现"

s0 = [s for s in db.all_schedules() if s["content"] == "每周四回归测试"][-1]
d3 = ScheduleDialog(shell.panel, schedule=s0)
d3.content_edit.setPlainText("每周四已编辑")
d3._save()
db.update_schedule(s0["id"], **d3._result)  # ← 编辑链路同样按关键字传参

d2.name_edit.setText("妈妈")
d2.month_spin.setValue(5)
d2.day_spin.setValue(20)
d2._save()
db.add_special(**d2._result)  # ← 特殊日子链路
assert any(sp["name"] == "妈妈" for sp in db.specials_on("2027-05-20")), "特殊日子未按每年循环出现"

print("[OK] 对话框→数据库 保存链路回归通过")

# ---- 回归：每天循环 + 自由输入时间 + 多行内容 ----
from app.excel_io import parse_time_text

assert parse_time_text("9：30") == "09:30", "全角冒号未支持"
assert parse_time_text("9点30") == "09:30"
assert parse_time_text("9点") == "09:00"
assert parse_time_text("14:00:00") == "14:00"

d4 = ScheduleDialog(shell.panel)
d4.date_edit.setDate(QDate(2026, 12, 2))
d4.time_input.setText("9：30")           # 全角冒号手动输入
d4.content_edit.setPlainText("每日站会\n第二行内容")  # 多行内容
d4.repeat_combo.setCurrentIndex(d4.repeat_combo.findData("daily"))
d4._save()
assert d4._result["time"] == "09:30", d4._result
assert "\n" in d4._result["content"]
db.add_schedule(**d4._result)
assert db.occurs_on(datetime.date(2026, 12, 2), "daily", datetime.date(2026, 12, 31))
assert not db.occurs_on(datetime.date(2026, 12, 2), "daily", datetime.date(2026, 12, 1))
assert any(s["content"].startswith("每日站会") for s in db.schedules_on("2026-12-25")), \
    "每天循环日程未在 12-25 出现"

print("[OK] 每天循环/自由时间输入/多行内容 回归通过")

# ---- 回归：跳转至对话框 + 年月弹窗 ----
from app.dialogs import DateJumpDialog, YearMonthPopup

d5 = DateJumpDialog(shell.panel)
d5.date_edit.setDate(QDate(2000, 1, 15))
d5._save()
assert d5._result == datetime.date(2000, 1, 15), d5._result
ym = YearMonthPopup(shell.panel, 2026, 12)
assert ym.list.count() == 12
assert ym.year_lbl.text() == "2026 年"
ym._change_year(-26)
assert ym.year_lbl.text() == "2000 年"
ym._choose(ym.list.item(0))   # 左键选择 2000年1月
assert ym.selected == (2000, 1), ym.selected
cal = shell.panel.pages[3]
cal.goto_date(datetime.date(2000, 1, 15))   # 跳到 2000 年（节假日数据之外的年份也要不崩）
cal.goto_date(datetime.date.today())
print("[OK] 跳转至/年月列表 回归通过")

# ---- 回归：本周/本月/日历详情任意日期可勾选"完成" + 已完成/未完成计数联动 ----
import re as _re

from PySide6.QtWidgets import QCheckBox
from app.ui_main import ScheduleRow


def _find_row(container, content):
    for r in container.findChildren(ScheduleRow):
        if r.sched.get("content") == content:
            return r
    return None


def _counts(text):
    m = _re.search(r"已完成 (\d+) 项 / 未完成 (\d+) 项", text)
    assert m, f"汇总行缺少已完成/未完成计数: {text}"
    return int(m.group(1)), int(m.group(2))


yday = datetime.date.today() - datetime.timedelta(days=1)  # 12-18 周五 → 昨日周四同周同月
sid_y = db.add_schedule(yday.isoformat(), "10:00", "昨日待补勾日程", urgency=2)

week_page = shell.panel.pages[1]
shell.panel.show_page(1)
wrow = _find_row(week_page.body, "昨日待补勾日程")
assert wrow is not None, "本周页未找到昨日日程"
wcb = wrow.findChild(QCheckBox)
assert wcb is not None, "本周页昨日日程没有完成勾选框（修复前只有今天有）"
done0, undo0 = _counts(week_page.summary_lbl.text())
wcb.setChecked(True)
assert db.is_done(sid_y, yday.isoformat()), "本周页勾选完成未写入数据库"
done1, undo1 = _counts(week_page.summary_lbl.text())
assert (done1, undo1) == (done0 + 1, undo0 - 1), \
    f"本周汇总计数未联动: {(done0, undo0)} -> {(done1, undo1)}"

month_page = shell.panel.pages[2]
shell.panel.show_page(2)
mrow = _find_row(month_page.body, "昨日待补勾日程")
assert mrow is not None and mrow.findChild(QCheckBox) is not None, \
    "本月页昨日日程没有完成勾选框"
assert mrow.sched.get("done") is True, "本月页未反映已勾选状态"
mdone0, muns0 = _counts(month_page.summary_lbl.text())
mrow.findChild(QCheckBox).setChecked(False)
assert not db.is_done(sid_y, yday.isoformat()), "本月页取消勾选未生效"
mdone1, muns1 = _counts(month_page.summary_lbl.text())
assert (mdone1, muns1) == (mdone0 - 1, muns0 + 1), \
    f"本月汇总计数未联动: {(mdone0, muns0)} -> {(mdone1, muns1)}"

cal.goto_date(yday)
crow = _find_row(cal, "昨日待补勾日程")
assert crow is not None and crow.findChild(QCheckBox) is not None, \
    "日历详情页昨日日程缺少完成勾选框"
cal.goto_date(datetime.date.today())
print("[OK] 本周/本月任意日期勾选完成 + 计数汇总 回归通过")

# ---- 预览回归：日历左右布局（左黄历/日程，右日历）+ 面板宽度自适应 ----
shell.panel.show_page(3)
assert shell.panel.width() == 860, f"日历页未加宽: {shell.panel.width()}"
assert cal.cols.indexOf(cal.detail) < cal.cols.indexOf(cal.grid_card), \
    "黄历/日程详情不在日历左侧"
shell.panel.show_page(0)
assert shell.panel.width() == 508, f"切回今日页未恢复宽度: {shell.panel.width()}"
print("[OK] 日历左右布局预览 回归通过")

QTimer.singleShot(2000, app.quit)
app.exec()
print("[OK] UI 冒烟测试通过")
print("SMOKE ALL PASS")
