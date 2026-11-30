# -*- coding: utf-8 -*-
"""法定节假日数据：联网拉取（timor.tech 免费接口） + lunar_python 内置官方安排兜底。"""
import datetime
import json
import threading
import urllib.request

from lunar_python.util.HolidayUtil import HolidayUtil

from . import db

API_URL = "https://timor.tech/api/holiday/year/{year}"


def _fetch_year(year: int) -> dict:
    """返回 {date_str: {'name':…, 'is_work':0/1}}。"""
    url = API_URL.format(year=year)
    req = urllib.request.Request(url, headers={"User-Agent": "WorkAssistant/1.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if data.get("code") != 0:
        raise ValueError(f"节假日接口返回异常: {data}")
    out = {}
    for _, v in (data.get("holiday") or {}).items():
        date_s = v.get("date")
        if not date_s:
            continue
        out[date_s] = {"name": v.get("name", ""), "is_work": 0 if v.get("holiday") else 1}
    return out


def refresh(background=False):
    """拉取今年+明年数据写入缓存，返回结果描述（供 UI 显示）。"""
    def _do():
        today = datetime.date.today()
        got, ok_any = {}, False
        for yy in (today.year, today.year + 1):
            try:
                got.update(_fetch_year(yy))
                ok_any = True
            except Exception:
                pass
        if ok_any:
            db.holidays_replace(got)
            db.setting_set("last_holiday_fetch",
                           datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
            db.setting_set("holiday_years", ",".join(str(x) for x in sorted({d[:4] for d in got})))
            return f"✅ 已联网更新 {today.year}~{today.year+1} 年节假日（{len(got)} 条）"
        return "⚠️ 联网失败，正在使用内置官方数据兜底"

    if background:
        t = threading.Thread(target=_do, daemon=True)
        t.start()
        return None
    return _do()


def holiday_info(date_s: str):
    """返回 (名称, 是否调休上班) 或 None（无安排）。缓存优先，兜底用库内置数据。"""
    row = db.holiday_get(date_s)
    if row:
        return row["name"], bool(row["is_work"])
    try:
        h = HolidayUtil.getHoliday(date_s)
        if h is not None:
            return h.getName(), bool(h.isWork())
    except Exception:
        pass
    return None


def is_offday(date_s: str) -> bool:
    """当天是否法定放假（非调休上班）。"""
    info = holiday_info(date_s)
    return bool(info) and not info[1]


def cache_years_text() -> str:
    years = db.holidays_years_cached()
    last = db.setting_get("last_holiday_fetch", "从未")
    if years:
        return f"缓存年份：{', '.join(years)}　|　上次联网更新：{last}"
    return "暂无联网缓存（将使用内置官方数据兜底）　|　上次更新：从未"
