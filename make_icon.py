# -*- coding: utf-8 -*-
"""用 Pillow 生成应用图标（日历 + 时钟造型）。"""
import os
from PIL import Image, ImageDraw

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
os.makedirs(OUT_DIR, exist_ok=True)

S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 圆角背景（品牌蓝）
d.rounded_rectangle([8, 8, S - 8, S - 8], radius=56, fill=(74, 124, 255, 255))

# 白色日历卡片
d.rounded_rectangle([52, 76, 204, 212], radius=18, fill=(255, 255, 255, 255))
# 红色标题带
d.rounded_rectangle([52, 76, 204, 122], radius=18, fill=(229, 57, 53, 255))
d.rectangle([52, 104, 204, 122], fill=(229, 57, 53, 255))
# 挂环
for cx in (92, 164):
    d.rounded_rectangle([cx - 6, 52, cx + 6, 92], radius=6, fill=(230, 236, 245, 255))
# 日期点
for r in range(2):
    for c in range(4):
        x, y = 76 + c * 32, 140 + r * 30
        color = (74, 124, 255, 220) if (r, c) != (1, 3) else (229, 57, 53, 255)
        d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=color)

# 右下角时钟（强调"提醒"）
d.ellipse([150, 138, 250, 238], fill=(255, 255, 255, 255), outline=(74, 124, 255, 255), width=10)
d.line([200, 165, 200, 190], fill=(38, 48, 61, 255), width=10)
d.line([200, 188, 222, 200], fill=(229, 57, 53, 255), width=8)
d.ellipse([194, 182, 206, 194], fill=(38, 48, 61, 255))

img.save(os.path.join(OUT_DIR, "app.png"))
img.save(
    os.path.join(OUT_DIR, "app.ico"),
    format="ICO",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
)
print("icons generated:", OUT_DIR)
