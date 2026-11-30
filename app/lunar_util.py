# -*- coding: utf-8 -*-
"""农历 / 黄历工具。

- 农历文本、宜忌、节气：cnlunar（vendored）
- 公历/农历节日：lunar_python（vendored）
- 数值农历（特殊日子匹配）：cnlunar
"""
import datetime

import cnlunar
from lunar_python import Solar


def lunar_info(y: int, m: int, d: int) -> dict:
    a = cnlunar.Lunar(datetime.datetime(y, m, d), godType="8字")
    solar = Solar.fromYmd(y, m, d)
    lunar = solar.getLunar()
    festivals = list(solar.getFestivals()) + list(lunar.getFestivals())
    jieqi = a.todaySolarTerms if a.todaySolarTerms and a.todaySolarTerms != "无" else ""
    month_cn = a.lunarMonthCn.replace("闰", "").replace("大", "").replace("小", "")
    return {
        "lunar_text": f"农历{month_cn}{a.lunarDayCn}",
        "ganzhi_year": f"{a.year8Char}年",
        "animal": f"{a.chineseYearZodiac}年",
        "yi": "、".join(a.goodThing[:8]) or "—",
        "ji": "、".join(a.badThing[:8]) or "—",
        "jieqi": jieqi,
        "festivals": festivals,
        "lunar_month": a.lunarMonth,
        "lunar_day": a.lunarDay,
        "lunar_leap": bool(a.isLunarLeapMonth),
    }


def lunar_info_str(date_s: str) -> str:
    y, m, d = (int(x) for x in date_s.split("-"))
    info = lunar_info(y, m, d)
    extra = []
    if info["festivals"]:
        extra.append("、".join(info["festivals"]))
    if info["jieqi"]:
        extra.append(info["jieqi"])
    tail = f"（{'/'.join(extra)}）" if extra else ""
    return f"{info['lunar_text']} {info['ganzhi_year']}{tail}"


def weekday_cn(date_s: str) -> str:
    d = datetime.date.fromisoformat(date_s)
    return "一二三四五六日"[d.weekday()]
