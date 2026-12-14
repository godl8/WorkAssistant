# -*- coding: utf-8 -*-
"""提醒引擎。

规则：
- 提前天数与关键时间节点由用户在「更多-通用设置」配置（存 settings 表），见 get_days_ahead()/get_nodes()
- 默认：提前第 2 天和第 1 天，在 08:30 / 09:00 / 12:00 / 14:30 / 15:00 / 17:30 弹窗
- 当天日程：事件时刻之前遇到的关键节点 + 提前 1 小时 + 提前半小时（重叠去重）
- 事件时刻过后：当天不再有节点提醒
- 特殊日子（生日/纪念日）：提前 1 天 9:00 + 当天 9:00 各一次（轻提醒，不随节点配置变化）
- 法定节假日：只提前 1 天 9:00 提醒一次，当天不提醒
- 弹窗必须手动确认；【今日不再提醒】静音该日程当日所有提醒
"""
import datetime
import json
import re

from PySide6.QtCore import QObject, QTimer

from . import db, holiday

DEFAULT_NODES = ["08:30", "09:00", "12:00", "14:30", "15:00", "17:30"]
DEFAULT_DAYS_AHEAD = [2, 1]
WHEN_CN = {0: "今天", 1: "明天", 2: "后天", 3: "大后天"}

_NODE_RE = re.compile(r"^([01]?\d|2[0-3]):[0-5]\d$")


def _norm_node(text: str):
    """任意时间文本 -> 规范 'HH:MM'；非法返回 None。"""
    from .excel_io import parse_time_text
    try:
        return parse_time_text(text)
    except ValueError:
        return None


def get_nodes():
    """已启用的提醒时间节点（排序去重）。

    未配置过（键为空）时返回默认 6 节点；用户清空并保存过则返回空列表
    （即只保留当天提前1小时/半小时提醒）。
    """
    raw = db.setting_get("remind_nodes", "")
    if raw == "":
        return list(DEFAULT_NODES)
    nodes = set()
    if raw:
        try:
            for x in json.loads(raw):
                if isinstance(x, str) and _NODE_RE.match(x.strip()):
                    nodes.add(x.strip())
        except Exception:
            pass
    return sorted(nodes)


def set_nodes(nodes):
    cleaned = set()
    for n in nodes or []:
        v = _norm_node(str(n))
        if v:
            cleaned.add(v)
    db.setting_set("remind_nodes", json.dumps(sorted(cleaned)))


def get_days_ahead():
    """提前提醒天数列表（1~3，降序）。未配置过时返回默认 [2, 1]。"""
    raw = db.setting_get("remind_days_ahead", "")
    if raw == "":
        return list(DEFAULT_DAYS_AHEAD)
    days = set()
    if raw:
        try:
            for x in json.loads(raw):
                if isinstance(x, int) and 1 <= x <= 3:
                    days.add(x)
        except Exception:
            pass
    return sorted(days, reverse=True)


def set_days_ahead(days):
    cleaned = sorted({int(d) for d in (days or []) if 1 <= int(d) <= 3}, reverse=True)
    db.setting_set("remind_days_ahead", json.dumps(cleaned))


def _dt(d, h, m):
    return datetime.datetime.combine(d, datetime.time(h, m))


def _node_dt(node: str, day) -> datetime.datetime:
    h, m = int(node[:2]), int(node[3:5])
    return _dt(day, h, m)


def collect_reminders(now: datetime.datetime, since: datetime.datetime):
    """收集 (since, now] 触发且未确认/未静音的提醒列表。"""
    today = now.date()
    days_ahead = get_days_ahead()
    nodes = get_nodes()
    items = []

    # ---------------- 工作日程 ----------------
    for s in db.all_schedules():
        base = datetime.date.fromisoformat(s["date"])
        occs = [(today, 0)] + [
            (today + datetime.timedelta(days=a), a) for a in days_ahead
        ]
        for occ, ahead in occs:
            if not db.occurs_on(base, s["repeat_type"], occ):
                continue
            occ_s = occ.isoformat()
            hh, mm = (int(x) for x in s["time"].split(":"))
            event = _dt(occ, hh, mm)
            fire_times = set()
            if ahead == 0:
                for t in nodes:
                    nt = _node_dt(t, today)
                    if nt < event:
                        fire_times.add(nt)
                for mins in (60, 30):
                    r = event - datetime.timedelta(minutes=mins)
                    if r.date() == today and r < event:
                        fire_times.add(r)
            else:
                fire_times = {_node_dt(t, today) for t in nodes}
            for ft in sorted(fire_times):
                if not (since < ft <= now):
                    continue
                if ahead == 0 and now >= event:
                    continue  # 事件时刻过后不再提醒
                key = f"work:{s['id']}:{occ_s}:{ft.strftime('%H:%M')}"
                if db.is_acked(key):
                    continue
                if db.is_muted(s["id"], today.isoformat()):
                    continue
                tag = "" if ahead == 0 else f" · 提前{ahead}天提醒"
                items.append({
                    "key": key, "kind": "work", "urgency": s["urgency"],
                    "sid": s["id"], "occ": occ_s,
                    "title": s["content"],
                    "detail": f"{WHEN_CN.get(ahead, f'{ahead}天后')} {s['time']}{tag}",
                })

    # ---------------- 特殊日子 & 节假日（9:00 轻提醒，不随节点配置变化） ----------------
    tomorrow = today + datetime.timedelta(days=1)
    nine = _dt(today, 9, 0)
    if since < nine <= now:
        for occ, ahead in ((today, 0), (tomorrow, 1)):
            occ_s = occ.isoformat()
            for sp in db.specials_on(occ_s):
                key = f"special:{sp['id']}:{occ_s}"
                if db.is_acked(key):
                    continue
                if sp["type"] == "birthday":
                    icon, title = "🎂", f"{sp['name']} 的生日"
                else:
                    icon, title = "❤️", sp["name"]
                cal = "农历" if sp["cal_type"] == "lunar" else "阳历"
                items.append({
                    "key": key, "kind": "special", "icon": icon,
                    "title": title,
                    "detail": f"{WHEN_CN[ahead]} · {cal}{sp['month']}月{sp['day']}日",
                })
        info = holiday.holiday_info(tomorrow.isoformat())
        if info and not info[1]:
            key = f"holiday:{tomorrow.isoformat()}"
            if not db.is_acked(key):
                items.append({
                    "key": key, "kind": "holiday", "icon": "📅",
                    "title": f"明天 {info[0]}",
                    "detail": "国家法定节假日 · 明天放假",
                })
    return items


class ReminderEngine(QObject):
    """30 秒轮询触发提醒；启动时补发当天错过且未确认的提醒。"""

    def __init__(self):
        super().__init__()
        self.last_check = datetime.datetime.combine(datetime.date.today(), datetime.time(0, 0))
        self.popup = None
        self.popup_factory = None
        self.timer = QTimer(self)
        self.timer.setInterval(30 * 1000)
        self.timer.timeout.connect(self.tick)

    def start(self, popup_factory):
        self.popup_factory = popup_factory
        self.timer.start()
        QTimer.singleShot(800, self.catch_up)

    def catch_up(self):
        """启动补弹：since = 今天 00:00，把错过的都收进来（已过事件时刻的自动跳过）。"""
        self._run(reset_since=False)

    def tick(self):
        self._run()

    def _run(self, reset_since=True):
        now = datetime.datetime.now()
        try:
            items = collect_reminders(now, self.last_check)
        except Exception:
            items = []
        finally:
            if reset_since:
                self.last_check = now
        if not items:
            return
        self._notify(items)

    def _notify(self, items):
        if db.setting_get("sound", "on") == "on":
            try:
                import winsound
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            except Exception:
                pass
        popup = self._ensure_popup()
        popup.add_items(items)

    def _ensure_popup(self):
        if self.popup is None:
            self.popup = self.popup_factory()
            self.popup.ackRequested.connect(self._ack_all)
            self.popup.muteRequested.connect(self._mute_all)
        return self.popup

    def _ack_all(self):
        if self.popup:
            for it in self.popup.items:
                db.ack(it["key"])
            self.popup.close()
            self.popup = None

    def _mute_all(self):
        if self.popup:
            today_s = datetime.date.today().isoformat()
            for it in self.popup.items:
                if it.get("kind") == "work":
                    db.mute_schedule_day(it["sid"], today_s)
                db.ack(it["key"])
            self.popup.close()
            self.popup = None
