# 第三方组件声明（Third-Party Notices）

本项目以 **GPL-3.0** 许可证分发，包含以下第三方代码与组件。感谢原作者。

## 1. lunar_python（随源码内置：`./lunar_python/`）

- 来源：<https://github.com/6tail/lunar-python>
- 许可证：MIT License，Copyright (c) 6tail
- 用途：公历/农历转换、节日、节气、全国法定节假日安排数据（HolidayUtil，作为离线兜底）

```
MIT License

Copyright (c) 6tail

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 2. cnlunar（随源码内置：`./cnlunar/`）

- 来源：<https://github.com/OPN48/cnLunar>
- 许可证：MIT License，Copyright (c) 2025 OPN48
- 用途：黄历宜忌、干支生肖

> 其 MIT 许可证文本同上，版权人替换为 OPN48。

## 3. PySide6（运行时依赖，`pip install` 获取，不随源码分发）

- 来源：<https://pyside.org>
- 许可证：`LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only`（Qt for Python 官方双/三授权）
- 说明：本项目按 **GPL-3.0** 选项使用；以 PyInstaller 打包分发可执行文件时遵循对应条款即可。

## 4. 构建与运行依赖（`pip install -r requirements.txt`，不随源码分发）

| 组件 | 许可证 | 用途 |
|------|--------|------|
| PyInstaller | GPL-2.0（附带允许打包任意程序的特别豁免） | 打包 exe |
| pillow | MIT-CMU | 生成应用图标 |
| openpyxl | MIT | Excel 导入导出 |

以上组件与本项目的 GPL-3.0 许可均兼容。
