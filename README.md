# 工作助手 WorkAssistant

一款 Windows 桌面工作日程提醒工具：**贴边吸附 + 关键时间节点弹窗提醒 + 农历黄历 + 法定节假日**，纯本地运行，绿色免安装。

![平台](https://img.shields.io/badge/platform-Windows%2010/11-blue) ![License](https://img.shields.io/badge/license-GPL--3.0-green) ![Python](https://img.shields.io/badge/python-3.10%2B-yellow)

## ✨ 功能特性

- **贴边吸附窄条**：收成屏幕边缘竖排五标签（今日/本周/本月/日历/更多），悬浮滑出、单击钉住、点击外部自动收起；按住可拖拽换边（左/右）与调节高度
- **自动弹窗提醒**：日程提前 2 天和 1 天在 6 个关键时间节点（08:30/09:00/12:00/14:30/15:00/17:30）弹窗；当天另加提前 1 小时/半小时；事件时刻过后不再打扰；错过开机时段的提醒启动时合并补发
- **强制确认弹窗**：必须手动点击"我已知悉"才关闭，另有"今日不再提醒"静音逃生按钮
- **三级紧急程度**：3 级红色方框着重标注、2 级橙色、1 级灰色
- **周期日程**：每天 / 每周四 / 每月 20 号 / 每年，一次设置按周期自动出现
- **特殊日子**：生日（农历/阳历、闰月按普通月过）、结婚纪念日、自定义纪念日（可选每年循环）
- **法定节假日**：联网自动更新 + 内置官方数据离线兜底，日历红字 + 淡粉"休"标记、调休"班"标记
- **农历黄历**：日历点击任意一天查看农历、干支生肖、宜、忌
- **数据导入导出**：Excel/CSV 批量导入导出日程；JSON 全量备份/恢复
- **其他**：开机自启、托盘常驻、深浅色主题跟随系统、时间自由输入（9:30 / 9：30 / 9点30 均可）

## 📦 下载安装

前往 [Releases](../../releases) 页面下载最新的 `WorkAssistant.exe`，双击即用（无需安装 Python）。

- 数据保存在 `%APPDATA%\WorkAssistant\`，重装系统或迁移电脑请先在"更多"页导出备份
- 部分杀毒软件对 PyInstaller 打包的 exe 有误报，添加信任即可

## 🚀 从源码运行 / 打包

```bash
# 1. 安装依赖（Python 3.10+，建议 3.13）
pip install -r requirements.txt

# 2. 开发运行
python main.py

# 3. 打包 exe（Windows）
build.bat
# 或手动执行：
python make_icon.py
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
    --name WorkAssistant --icon icons/app.ico --add-data "icons;icons" main.py
```

详细使用说明见 [docs/使用说明.txt](docs/使用说明.txt)。

## 🗂 目录结构

```
├── main.py                  # 入口：单实例、托盘、启动编排
├── app/
│   ├── db.py                # SQLite 数据层（含周期展开）
│   ├── reminders.py         # 提醒引擎（关键节点/补发/静音规则）
│   ├── popup.py             # 强制确认提醒弹窗
│   ├── ui_main.py           # 贴边窄条 + 五页面主面板
│   ├── dialogs.py           # 新建/编辑日程、生日纪念日管理
│   ├── lunar_util.py        # 农历黄历
│   ├── holiday.py           # 法定节假日（联网 + 离线兜底）
│   ├── excel_io.py          # Excel/CSV 导入导出
│   ├── autostart.py         # 开机自启（注册表）
│   ├── theme.py             # 深浅色主题
│   └── ...
├── lunar_python/            # 内置第三方库（MIT，见声明）
├── cnlunar/                 # 内置第三方库（MIT，见声明）
├── icons/                   # 应用图标
├── make_icon.py             # 图标生成脚本
├── test_smoke.py            # 冒烟测试
├── requirements.txt
└── THIRD-PARTY-NOTICES.md   # 第三方组件声明
```

## 📄 许可证

本项目基于 [GPL-3.0](LICENSE) 许可证开源。

内置与使用的第三方组件详见 [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)。

## 🙏 致谢

- [6tail/lunar-python](https://github.com/6tail/lunar-python)（MIT）— 农历核心能力
- [OPN48/cnLunar](https://github.com/OPN48/cnLunar)（MIT）— 黄历宜忌
- Qt for Python（PySide6）团队 — 界面框架
