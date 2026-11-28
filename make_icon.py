# -*- coding: utf-8 -*-
"""绘制应用图标: 一只睡觉的布偶猫 + 💤 (2x 超采样抗锯齿)。

输出: audioconv\app_icon.png (256x256) 和 audioconv\app_icon.ico (多尺寸)。
"""
import math
import os
import random

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
S = 512                      # 2x 超采样
img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# ------------------------------------------------------------ 圆角渐变背景
TOP = (58, 64, 106)          # #3A406A
BOT = (28, 31, 58)           # #1C1F3A
bg = Image.new('RGBA', (S, S), (0, 0, 0, 0))
bd = ImageDraw.Draw(bg)
for y in range(S):
    t = y / S
    c = tuple(int(TOP[i] + (BOT[i] - TOP[i]) * t) for i in range(3))
    bd.line([(0, y), (S, y)], fill=c + (255,))
# 圆角遮罩
mask = Image.new('L', (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=96, fill=255)
bg.putalpha(mask)
img.alpha_composite(bg)

# 星星
rnd = random.Random(42)
for _ in range(26):
    x, y = rnd.randint(24, S - 24), rnd.randint(20, 200)
    r = rnd.choice([1.6, 2.2, 3.0])
    a = rnd.randint(120, 230)
    d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 240, a))

# 月牙 (左上)
moon_x, moon_y, moon_r = 92, 92, 40
d.ellipse([moon_x - moon_r, moon_y - moon_r, moon_x + moon_r, moon_y + moon_r],
          fill=(255, 236, 179, 235))
d.ellipse([moon_x - moon_r + 22, moon_y - moon_r - 14,
           moon_x + moon_r + 22, moon_y + moon_r - 14], fill=(0, 0, 0, 0))
# 被月牙挖掉的区域要恢复背景: 重新合成一次
img2 = Image.new('RGBA', (S, S), (0, 0, 0, 0))
img2.alpha_composite(img)
d = ImageDraw.Draw(img2)
# 用背景色重画月牙缺口
for y in range(moon_y - moon_r - 16, moon_y - moon_r + 24 + 2 * moon_r):
    t = max(0.0, min(1.0, y / S))
    c = tuple(int(TOP[i] + (BOT[i] - TOP[i]) * t) for i in range(3))
    # 只在缺口圆内画背景色
    dy = y - (moon_y - 14 + 22 - 14)  # 缺口圆心 y = moon_y - 14
    cy = moon_y - 14
    r2 = moon_r
    dx2 = r2 * r2 - (y - cy) ** 2
    if dx2 > 0:
        dx = math.sqrt(dx2)
        cx = moon_x + 22
        # 与月亮圆的交集部分才涂背景
        for x in range(int(cx - dx), int(cx + dx) + 1):
            ddx = (x - moon_x) ** 2 + (y - moon_y) ** 2
            if ddx <= moon_r * moon_r:
                d.point((x, y), fill=c + (255,))
img = img2
d = ImageDraw.Draw(img)

# ------------------------------------------------------------ 睡觉的布偶猫
CREAM = (243, 233, 220, 255)      # 布偶奶油白
CREAM_DARK = (222, 208, 190, 255)
SEAL = (110, 86, 68, 255)         # 海豹色 (深棕)
SEAL_SOFT = (150, 122, 98, 255)
PINK = (233, 168, 160, 255)
LINE = (74, 56, 42, 255)          # 五官线条深棕

cx, cy = 256, 330                 # 身体中心 (蜷缩)

# 尾巴: 大弧从右侧绕到前下方
tail_pts = []
for a_deg in range(-60, 200, 4):
    a = math.radians(a_deg)
    rx, ry = 176, 118
    x = cx + 10 + rx * math.cos(a)
    y = cy + 26 + ry * math.sin(a) * 0.82
    tail_pts.append((x, y))
d.line(tail_pts, fill=SEAL, width=46, joint='curve')
d.line(tail_pts[:6], fill=SEAL_SOFT, width=46, joint='curve')   # 尾尖稍浅

# 身体: 大椭圆奶油色
d.ellipse([cx - 178, cy - 108, cx + 178, cy + 118], fill=CREAM)
# 背部阴影斑 (布偶双色)
d.ellipse([cx - 60, cy - 104, cx + 170, cy - 20], fill=CREAM_DARK)
d.ellipse([cx - 178, cy - 30, cx - 40, cy + 112], fill=CREAM_DARK)

# 后腿蜷缩线
d.arc([cx + 30, cy - 10, cx + 160, cy + 108], start=20, end=150, fill=SEAL_SOFT, width=7)

# 头: 靠在身体左上
hx, hy, hr = cx - 88, cy - 66, 96
# 耳朵 (海豹色三角, 内耳粉)
for side in (-1, 1):
    ex = hx + side * hr * 0.62
    ear = [(ex - 34, hy - hr * 0.52), (ex + 34, hy - hr * 0.52),
           (ex + side * 6, hy - hr * 0.52 - 62)]
    d.polygon(ear, fill=SEAL)
    inner = [(ex - 14, hy - hr * 0.52 - 6), (ex + 14, hy - hr * 0.52 - 6),
             (ex + side * 3, hy - hr * 0.52 - 36)]
    d.polygon(inner, fill=PINK)

# 脸 (奶油) + 浅色面罩
d.ellipse([hx - hr, hy - hr * 0.86, hx + hr, hy + hr * 1.06], fill=CREAM)
d.ellipse([hx - hr * 0.72, hy - hr * 0.3, hx + hr * 0.72, hy + hr * 0.9],
          fill=(236, 224, 209, 255))

# 闭着的眼睛: 两条下弯弧 + 睫毛
for side in (-1, 1):
    ex = hx + side * 40
    d.arc([ex - 24, hy - 14, ex + 24, hy + 22], start=20, end=160, fill=LINE, width=8)
    # 睫毛
    d.line([(ex + side * 22, hy + 6), (ex + side * 30, hy + 14)], fill=LINE, width=6)

# 鼻子 (粉三角) + 嘴
d.polygon([(hx - 10, hy + 30), (hx + 10, hy + 30), (hx, hy + 42)], fill=PINK)
d.arc([hx - 16, hy + 34, hx, hy + 54], start=0, end=140, fill=LINE, width=5)
d.arc([hx, hy + 34, hx + 16, hy + 54], start=40, end=180, fill=LINE, width=5)

# 胡须
for side in (-1, 1):
    for k, dy in ((0, 26), (1, 36), (2, 46)):
        x0 = hx + side * 30
        x1 = hx + side * (hr + 26)
        d.line([(x0, hy + dy), (x1, hy + dy - 10 + k * 12)],
               fill=(255, 255, 255, 200), width=4)

# 腮红
d.ellipse([hx - 78, hy + 24, hx - 44, hy + 46], fill=(240, 190, 185, 150))
d.ellipse([hx + 44, hy + 24, hx + 78, hy + 46], fill=(240, 190, 185, 150))

# 前爪搭在头下方
d.ellipse([hx - 34, hy + hr * 0.78, hx + 40, hy + hr * 0.78 + 44], fill=CREAM)
d.line([(hx - 6, hy + hr * 0.78 + 12), (hx - 6, hy + hr * 0.78 + 34)], fill=SEAL_SOFT, width=5)
d.line([(hx + 12, hy + hr * 0.78 + 12), (hx + 12, hy + hr * 0.78 + 34)], fill=SEAL_SOFT, width=5)

# ------------------------------------------------------------ 💤 (Z 序列)
def draw_z(d, x, y, size, fill, outline):
    """粗体 Z: 顶横 -> 斜线 -> 底横, 用多边形画粗笔画。"""
    t = max(3.0, size * 0.20)          # 笔画厚
    w, h = size, size * 1.06
    pts = [
        (x, y), (x + w, y), (x + w, y + t),
        (x + t * 1.15, y + h - t), (x + w, y + h - t), (x + w, y + h),
        (x, y + h), (x, y + h - t),
        (x + w - t * 1.15, y + t), (x, y + t),
    ]
    d.polygon(pts, fill=fill, outline=outline)


ZC = (176, 216, 255, 255)              # 淡蓝白
ZO = (96, 130, 190, 255)
draw_z(d, hx + hr - 6, hy - hr - 96, 40, ZC, ZO)
draw_z(d, hx + hr + 30, hy - hr - 140, 56, ZC, ZO)
draw_z(d, hx + hr + 82, hy - hr - 196, 74, ZC, ZO)

# ------------------------------------------------------------ 输出
out = img.resize((256, 256), Image.LANCZOS)
png_path = os.path.join(HERE, 'app_icon.png')
out.save(png_path)
ico_path = os.path.join(HERE, 'app_icon.ico')
out.save(ico_path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                          (64, 64), (128, 128), (256, 256)])
print('OK', png_path, os.path.getsize(png_path))
print('OK', ico_path, os.path.getsize(ico_path))
