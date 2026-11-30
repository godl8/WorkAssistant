# -*- coding: utf-8 -*-
"""Excel / CSV 日程导入导出。

模板列（第一行表头）：日期 | 时间 | 内容 | 紧急程度 | 重复
- 日期：2026-12-05 / 2026/12/05 / 12-05 / 12/05（补当年）/ Excel 日期单元格
- 时间：09:30 / 9:30 / 9:30:00 / Excel 时间单元格
- 紧急程度：1/2/3，或 日常/常规/紧急
- 重复：不重复 / 每周 / 每月 / 每年（留空=不重复）
"""
import datetime
import os

try:
    from openpyxl import Workbook, load_workbook
    HAS_OPENPYXL = True
except Exception:
    HAS_OPENPYXL = False

HEADER = ["日期", "时间", "内容", "紧急程度", "重复"]

_URGENCY_WORDS = {
    "1": 1, "2": 2, "3": 3,
    "低": 1, "日常": 1, "普通": 1, "一般": 1,
    "中": 2, "常规": 2, "中紧急": 2, "重点关注": 2,
    "高": 3, "紧急": 3, "最高": 3, "特急": 3, "最紧急": 3,
}


def repeat_cn(rt: str) -> str:
    return {"daily": "每天", "weekly": "每周", "monthly": "每月", "yearly": "每年"}.get(rt, "不重复")


def export_xlsx(path: str, schedules) -> int:
    if not HAS_OPENPYXL:
        raise RuntimeError("缺少 openpyxl 组件")
    wb = Workbook()
    ws = wb.active
    ws.title = "日程"
    ws.append(HEADER)
    for s in schedules:
        ws.append([s["date"], s["time"], s["content"], s["urgency"], repeat_cn(s["repeat_type"])])
    for col, w in zip("ABCDE", (13, 9, 40, 10, 9)):
        ws.column_dimensions[col].width = w
    wb.save(path)
    return len(schedules)


def import_file(path: str):
    """返回 (有效日程列表, 错误列表)。"""
    rows = _read_rows(path)
    if not rows:
        raise ValueError("表格为空")
    items, errors = [], []
    for idx, row in enumerate(rows, start=1):
        vals = (list(row) + [""] * 5)[:5]
        date_v, time_v, content_v, urg_v, rep_v = vals
        if isinstance(date_v, str) and "日期" in date_v and "时间" in str(row):
            continue  # 表头行
        try:
            if (date_v in ("", None)) and (content_v in ("", None) or not str(content_v).strip()):
                continue  # 空行
            date_s = _parse_date(date_v)
            time_s = _parse_time(time_v)
            content = str(content_v).strip()
            if not content:
                raise ValueError("内容为空")
            items.append({
                "date": date_s,
                "time": time_s,
                "content": content,
                "urgency": _parse_urgency(urg_v),
                "repeat_type": _parse_repeat(rep_v),
            })
        except Exception as e:
            errors.append(f"第{idx}行：{e}")
    return items, errors


def _read_rows(path: str):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        if not HAS_OPENPYXL:
            raise RuntimeError("缺少 openpyxl 组件，无法读取 Excel")
        wb = load_workbook(path, data_only=True, read_only=True)
        ws = wb.active
        return [list(r) for r in ws.iter_rows(values_only=True)]
    if ext == ".csv":
        last_err = None
        for enc in ("utf-8-sig", "gbk", "utf-8"):
            try:
                with open(path, newline="", encoding=enc) as f:
                    return list(csv_rows(f))
            except UnicodeDecodeError as e:
                last_err = e
        raise ValueError(f"CSV 编码无法识别：{last_err}")
    raise ValueError("不支持的文件类型，请使用 .xlsx 或 .csv")


def csv_rows(f):
    import csv as _csv
    for row in _csv.reader(f):
        yield row


def _parse_date(v) -> str:
    if isinstance(v, datetime.datetime):
        return v.date().isoformat()
    if isinstance(v, datetime.date):
        return v.isoformat()
    s = str(v).strip().replace("：", ":").replace("/", "-")
    s = s.replace("年", "-").replace("月", "-").replace("日", "")
    for fmt in ("%Y-%m-%d", "%m-%d", "%Y-%m", "%m%d"):
        try:
            d = datetime.datetime.strptime(s, fmt)
            if d.year == 1900:  # 只给了月-日 → 补当年
                d = d.replace(year=datetime.date.today().year)
            return d.date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"日期无法识别：{v!r}（示例 2026-12-05 或 12-05）")


def parse_time_text(v) -> str:
    """自由文本时间 → HH:MM。支持 9:30 / 9：30（全角冒号）/ 9点30 / 9点 / 09:30:00。"""
    if isinstance(v, datetime.datetime):
        return v.strftime("%H:%M")
    if isinstance(v, datetime.time):
        return v.strftime("%H:%M")
    s = str(v).strip().replace("：", ":").replace("点", ":").replace("分", "")
    if s.endswith(":"):
        s += "00"
    s = s.rstrip(":")
    for fmt in ("%H:%M:%S", "%H:%M", "%H%M"):
        try:
            return datetime.datetime.strptime(s, fmt).strftime("%H:%M")
        except ValueError:
            continue
    raise ValueError(f"时间无法识别：{v!r}（示例 09:30 / 9点30）")


_parse_time = parse_time_text  # 内部兼容别名


def _parse_urgency(v) -> int:
    if isinstance(v, (int, float)):
        return max(1, min(3, int(v)))
    s = str(v).strip()
    if not s:
        return 1
    if s in _URGENCY_WORDS:
        return _URGENCY_WORDS[s]
    try:
        return max(1, min(3, int(float(s))))
    except ValueError:
        raise ValueError(f"紧急程度无法识别：{v!r}（用 1/2/3）")


def _parse_repeat(v) -> str:
    s = str(v if v is not None else "").strip()
    if "每天" in s:
        return "daily"
    if "每月" in s:
        return "monthly"
    if "每周" in s:
        return "weekly"
    if "每年" in s:
        return "yearly"
    return "none"
