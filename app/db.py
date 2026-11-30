# -*- coding: utf-8 -*-
"""本地数据层：SQLite。

约定：
- 日期字符串格式 YYYY-MM-DD，时间字符串格式 HH:MM
- 线程安全：全局 RLock 保护（联网刷新节假日与 UI 线程并发访问）
"""
import os
import sqlite3
import sys
import threading
import datetime


def data_root():
    """打包运行时数据放 %APPDATA%/WorkAssistant，开发态放项目 data/ 目录。"""
    env_dir = os.environ.get("WORKASSISTANT_DATA_DIR")
    if env_dir:
        return env_dir
    if getattr(sys, "frozen", False):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "WorkAssistant")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


DATA_DIR = data_root()
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "workassistant.db")

_lock = threading.RLock()
_conn: sqlite3.Connection = None


def _connect():
    global _conn
    _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    _conn.execute("PRAGMA journal_mode=WAL;")
    _conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS schedules(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,             -- 基准日期
            time TEXT NOT NULL,             -- HH:MM
            content TEXT NOT NULL,
            urgency INTEGER NOT NULL DEFAULT 1,          -- 1/2/3
            repeat_type TEXT NOT NULL DEFAULT 'none',    -- none/weekly/monthly/yearly
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS done_flags(
            schedule_id INTEGER NOT NULL,
            date TEXT NOT NULL,             -- 具体某次出现的日期
            PRIMARY KEY(schedule_id, date)
        );
        CREATE TABLE IF NOT EXISTS specials(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            type TEXT NOT NULL,             -- birthday / anniversary
            name TEXT NOT NULL,
            month INTEGER NOT NULL,
            day INTEGER NOT NULL,
            cal_type TEXT NOT NULL DEFAULT 'solar',      -- solar / lunar
            recurring INTEGER NOT NULL DEFAULT 1,        -- 1 每年循环 / 0 单次
            year INTEGER,                               -- 单次时使用
            note TEXT DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS acks(
            key TEXT PRIMARY KEY
        );
        CREATE TABLE IF NOT EXISTS mutes(
            schedule_id INTEGER NOT NULL,
            date TEXT NOT NULL,             -- 被静音的"提醒日"
            PRIMARY KEY(schedule_id, date)
        );
        CREATE TABLE IF NOT EXISTS holidays(
            date TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            is_work INTEGER NOT NULL DEFAULT 0   -- 1=调休上班 0=放假
        );
        CREATE TABLE IF NOT EXISTS settings(
            key TEXT PRIMARY KEY,
            value TEXT
        );
        """
    )
    _conn.commit()


def init_db():
    with _lock:
        if _conn is None:
            _connect()


def _q(sql, params=()):
    with _lock:
        return _conn.execute(sql, params).fetchall()


def _x(sql, params=()):
    with _lock:
        _conn.execute(sql, params)
        _conn.commit()


# ---------------------------------------------------------------- 日程 CRUD
def add_schedule(date, time, content, urgency=1, repeat_type="none"):
    with _lock:
        cur = _conn.execute(
            "INSERT INTO schedules(date,time,content,urgency,repeat_type,created_at) VALUES(?,?,?,?,?,?)",
            (date, time, content, urgency, repeat_type,
             datetime.datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        _conn.commit()
        return cur.lastrowid


def update_schedule(sid, date, time, content, urgency, repeat_type):
    _x("UPDATE schedules SET date=?,time=?,content=?,urgency=?,repeat_type=? WHERE id=?",
       (date, time, content, urgency, repeat_type, sid))


def delete_schedule(sid):
    _x("DELETE FROM schedules WHERE id=?", (sid,))
    _x("DELETE FROM done_flags WHERE schedule_id=?", (sid,))


def all_schedules():
    return [dict(r) for r in _q("SELECT * FROM schedules ORDER BY date,time")]


def set_done(sid, date_s, done: bool):
    if done:
        _x("INSERT OR IGNORE INTO done_flags(schedule_id,date) VALUES(?,?)", (sid, date_s))
    else:
        _x("DELETE FROM done_flags WHERE schedule_id=? AND date=?", (sid, date_s))


def is_done(sid, date_s):
    return len(_q("SELECT 1 FROM done_flags WHERE schedule_id=? AND date=?", (sid, date_s))) > 0


# ---------------------------------------------------------------- 周期展开
def occurs_on(base_date: datetime.date, repeat_type: str, target: datetime.date) -> bool:
    """基准日期 + 重复类型 → 是否在 target 这天出现。"""
    if target < base_date:
        return False
    if repeat_type == "none":
        return target == base_date
    if repeat_type == "daily":
        return True
    if repeat_type == "weekly":
        return target.weekday() == base_date.weekday()
    if repeat_type == "monthly":
        return target.day == base_date.day
    if repeat_type == "yearly":
        return (target.month, target.day) == (base_date.month, base_date.day)
    return False


def schedules_on(date_s: str):
    """返回 date_s 当天出现的日程（含周期展开），每项带 occ_date。"""
    target = datetime.date.fromisoformat(date_s)
    out = []
    for s in all_schedules():
        if occurs_on(datetime.date.fromisoformat(s["date"]), s["repeat_type"], target):
            item = dict(s)
            item["occ_date"] = date_s
            item["done"] = is_done(s["id"], date_s)
            out.append(item)
    out.sort(key=lambda x: x["time"])
    return out


def schedules_range(start: datetime.date, end: datetime.date):
    """{date_str: [schedule...]}，只包含有条目的日期。"""
    out = {}
    d = start
    while d <= end:
        items = schedules_on(d.isoformat())
        if items:
            out[d.isoformat()] = items
        d += datetime.timedelta(days=1)
    return out


# ---------------------------------------------------------------- 特殊日子
def add_special(type, name, month, day, cal_type="solar", recurring=1, year=None, note=""):
    with _lock:
        cur = _conn.execute(
            "INSERT INTO specials(type,name,month,day,cal_type,recurring,year,note) VALUES(?,?,?,?,?,?,?,?)",
            (type, name, month, day, cal_type, recurring, year, note),
        )
        _conn.commit()
        return cur.lastrowid


def update_special(sid, type, name, month, day, cal_type, recurring, year, note=""):
    _x("UPDATE specials SET type=?,name=?,month=?,day=?,cal_type=?,recurring=?,year=?,note=? WHERE id=?",
       (type, name, month, day, cal_type, recurring, year, note, sid))


def delete_special(sid):
    _x("DELETE FROM specials WHERE id=?", (sid,))


def all_specials():
    return [dict(r) for r in _q("SELECT * FROM specials ORDER BY month,day")]


def special_occurs(sp: dict, target: datetime.date) -> bool:
    if sp.get("recurring"):
        if sp["cal_type"] == "lunar":
            try:
                import cnlunar
                a = cnlunar.Lunar(datetime.datetime(target.year, target.month, target.day))
                # 闰月生日按普通月过：闰月日也按对应普通月匹配
                return a.lunarMonth == sp["month"] and a.lunarDay == sp["day"]
            except Exception:
                return False
        return (target.month, target.day) == (sp["month"], sp["day"])
    return sp.get("year") == target.year and (target.month, target.day) == (sp["month"], sp["day"])


def specials_on(date_s: str):
    target = datetime.date.fromisoformat(date_s)
    return [sp for sp in all_specials() if special_occurs(sp, target)]


# ---------------------------------------------------------------- 提醒确认/静音
def ack(key: str):
    _x("INSERT OR IGNORE INTO acks(key) VALUES(?)", (key,))


def is_acked(key: str):
    return len(_q("SELECT 1 FROM acks WHERE key=?", (key,))) > 0


def mute_schedule_day(sid, date_s):
    _x("INSERT OR REPLACE INTO mutes(schedule_id,date) VALUES(?,?)", (sid, date_s))


def is_muted(sid, date_s):
    return len(_q("SELECT 1 FROM mutes WHERE schedule_id=? AND date=?", (sid, date_s))) > 0


# ---------------------------------------------------------------- 节假日缓存
def holidays_replace(mapping: dict):
    with _lock:
        _conn.execute("DELETE FROM holidays")
        _conn.executemany(
            "INSERT OR REPLACE INTO holidays(date,name,is_work) VALUES(?,?,?)",
            [(d, v.get("name", ""), int(v.get("is_work", 0))) for d, v in mapping.items()],
        )
        _conn.commit()


def holiday_get(date_s: str):
    rows = _q("SELECT * FROM holidays WHERE date=?", (date_s,))
    return dict(rows[0]) if rows else None


def holidays_years_cached():
    rows = _q("SELECT date FROM holidays")
    years = sorted({r["date"][:4] for r in rows if r["date"]})
    return years


# ---------------------------------------------------------------- 设置
def setting_get(key, default=None):
    rows = _q("SELECT value FROM settings WHERE key=?", (key,))
    return rows[0]["value"] if rows else default


def setting_set(key, value):
    _x("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, str(value)))


# ---------------------------------------------------------------- 备份
def export_all():
    with _lock:
        return {
            "schedules": all_schedules(),
            "specials": all_specials(),
            "done_flags": [dict(r) for r in _q("SELECT * FROM done_flags")],
        }


def import_all(data: dict):
    with _lock:
        _conn.execute("DELETE FROM schedules")
        _conn.execute("DELETE FROM specials")
        _conn.execute("DELETE FROM done_flags")
        for s in data.get("schedules", []):
            _conn.execute(
                "INSERT INTO schedules(id,date,time,content,urgency,repeat_type,created_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (s["id"], s["date"], s["time"], s["content"], s["urgency"],
                 s["repeat_type"], s.get("created_at", "")),
            )
        for s in data.get("specials", []):
            _conn.execute(
                "INSERT INTO specials(id,type,name,month,day,cal_type,recurring,year,note) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (s["id"], s["type"], s["name"], s["month"], s["day"], s["cal_type"],
                 s["recurring"], s.get("year"), s.get("note", "")),
            )
        for r in data.get("done_flags", []):
            _conn.execute("INSERT OR IGNORE INTO done_flags(schedule_id,date) VALUES(?,?)",
                          (r["schedule_id"], r["date"]))
        _conn.commit()
