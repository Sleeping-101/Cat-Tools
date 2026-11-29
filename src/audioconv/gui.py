# -*- coding: utf-8 -*-
"""Cat Tools GUI — 布局参考 sunwoo 风格。

结构:
  渐变紫色顶栏 (品牌 + 页面导航)
  工具栏 (添加文件 / 添加文件夹 / 清空列表 ... 停止转换 / 开始转换)
  主体: 左侧虚线拖拽区 (空态) 或 文件列表 + 日志 | 右侧选项面板
  底部状态栏 (状态 / 进度 / 格式 / 版本)

保留能力: 转换 / 格式 / 设置 / 关于 四页, 设置含密钥分组与 "?" 悬停说明。
"""
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

from . import __version__, converter, media, bili
from .ffmpeg_util import FfmpegError, get_ffmpeg

try:
    import windnd
except ImportError:  # pragma: no cover
    windnd = None

APP_NAME = 'Cat Tools'
APP_NAME_EN = 'Cat Tools'
AUTHOR = 'Sleeping'
SETTINGS_NAME = 'audioconv_settings.json'
FONT = 'Microsoft YaHei UI'

# ---- 浅色 + 紫色主视觉 (参考图) ----
BG = '#F4F5F9'
CARD = '#FFFFFF'
CARD_BORDER = '#E6E8F0'
BORDER = '#DDE0EA'
TEXT = '#2B2F3A'
HEAD = '#1F2330'
SUB = '#8A90A2'
MUTED = '#F7F8FC'
HDR_L = '#8A7BF0'
HDR_R = '#A98CFA'
PRIMARY = '#8B7BF0'
PRIMARY_DK = '#7A6BE0'
SECONDARY = '#6D8DF0'
SECONDARY_DK = '#5C7BE0'
ACCENT = '#A78BFA'
RING = '#A78BFA'
OK_GREEN = '#22A06B'
ERR_RED = '#D9534F'
WARN = '#C8801A'
DROP_BORDER = '#D9DCE8'
FIELD_BG = '#FFFFFF'

# ---- 主题色调 (可切换) ----
THEMES = {
    'violet': {'disp': '紫罗兰', 'hdr_l': '#8A7BF0', 'hdr_r': '#A98CFA',
               'primary': '#8B7BF0', 'primary_dk': '#7A6BE0',
               'secondary': '#6D8DF0', 'secondary_dk': '#5C7BE0',
               'accent': '#A78BFA', 'ring': '#A78BFA'},
    'ocean': {'disp': '海盐蓝', 'hdr_l': '#4E8CF0', 'hdr_r': '#74B7FA',
              'primary': '#4A86E8', 'primary_dk': '#3B72CF',
              'secondary': '#48B5C9', 'secondary_dk': '#3B9AA9',
              'accent': '#63B3F2', 'ring': '#7FB8FA'},
    'sakura': {'disp': '樱花粉', 'hdr_l': '#E889B0', 'hdr_r': '#F6B3CE',
               'primary': '#E0709F', 'primary_dk': '#C85C89',
               'secondary': '#C98BD9', 'secondary_dk': '#B073C2',
               'accent': '#F2A6C4', 'ring': '#F6B3CE'},
    'emerald': {'disp': '森林绿', 'hdr_l': '#3FAE7A', 'hdr_r': '#6ACCA0',
                'primary': '#34A06C', 'primary_dk': '#2A855A',
                'secondary': '#4BB39A', 'secondary_dk': '#3D9883',
                'accent': '#5DC9A0', 'ring': '#7ED8B4'},
    'midnight': {'disp': '午夜蓝', 'hdr_l': '#3A4A7A', 'hdr_r': '#5A6CB0',
                 'primary': '#4356A8', 'primary_dk': '#36468C',
                 'secondary': '#5B6FC0', 'secondary_dk': '#4A5CA6',
                 'accent': '#7086D8', 'ring': '#8FA3E8'},
}
THEME_ORDER = ['violet', 'ocean', 'sakura', 'emerald', 'midnight']
THEME_DISP = {k: v['disp'] for k, v in THEMES.items()}
DISP_THEME = {v: k for k, v in THEME_DISP.items()}
_CUR_THEME = 'violet'


def apply_theme(name):
    """切换主题: 更新模块级颜色常量 (界面重建后生效)。"""
    global HDR_L, HDR_R, PRIMARY, PRIMARY_DK, SECONDARY, SECONDARY_DK
    global ACCENT, RING, _CUR_THEME
    key = name if name in THEMES else 'violet'
    p = THEMES[key]
    _CUR_THEME = key
    HDR_L, HDR_R = p['hdr_l'], p['hdr_r']
    PRIMARY, PRIMARY_DK = p['primary'], p['primary_dk']
    SECONDARY, SECONDARY_DK = p['secondary'], p['secondary_dk']
    ACCENT, RING = p['accent'], p['ring']

def _hex2rgb(h):
    h = h.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _rgb2hex(rgb):
    return '#%02X%02X%02X' % tuple(
        max(0, min(255, int(round(c)))) for c in rgb)


def _blend_hex(a, b, t):
    """两个 #RRGGBB 之间做线性插值。"""
    ra, rb = _hex2rgb(a), _hex2rgb(b)
    return _rgb2hex([ra[i] + (rb[i] - ra[i]) * t for i in range(3)])


def apply_theme_blend(a, b, t):
    """把主题 a→b 的中间色写回模块级颜色常量 (主题切换动画帧使用)。"""
    global HDR_L, HDR_R, PRIMARY, PRIMARY_DK, SECONDARY, SECONDARY_DK
    global ACCENT, RING
    pa, pb = THEMES[a], THEMES[b]
    HDR_L = _blend_hex(pa['hdr_l'], pb['hdr_l'], t)
    HDR_R = _blend_hex(pa['hdr_r'], pb['hdr_r'], t)
    PRIMARY = _blend_hex(pa['primary'], pb['primary'], t)
    PRIMARY_DK = _blend_hex(pa['primary_dk'], pb['primary_dk'], t)
    SECONDARY = _blend_hex(pa['secondary'], pb['secondary'], t)
    SECONDARY_DK = _blend_hex(pa['secondary_dk'], pb['secondary_dk'], t)
    ACCENT = _blend_hex(pa['accent'], pb['accent'], t)
    RING = _blend_hex(pa['ring'], pb['ring'], t)


XS, SM, MD, LG, XL = 4, 8, 16, 24, 32
PAGE_TITLE = (FONT, 15, 'bold')
CARD_TITLE = (FONT, 11, 'bold')
BODY = (FONT, 10)
SMALL = (FONT, 9)

ADD_FILETYPES = [
    ('所有支持的音频', ' '.join('*' + e for e in sorted(converter.ALL_EXTS))),
    ('网易云音乐', '*.ncm *.uc'),
    ('酷狗音乐', '*.kgg *.kgm *.kgma *.vpr'),
    ('酷我音乐', '*.kwm'),
    ('虾米音乐', '*.xm'),
    ('QQ音乐', '*.mflac *.mflac0 *.mflac2 *.mflac4 *.mflach *.mflaco *.mgg *.mgg0 '
              '*.mgg1 *.mgg2 *.mgg4 *.mggl *.mggl0 *.mggh *.mmp4 *.qqma *.tm0 *.tm2 '
              '*.tm3 *.tm6 *.tkm *.qmc0 *.qmc1 *.qmc2 *.qmc3 *.qmc4 *.qmc6 *.qmc8 '
              '*.qmcflac *.qmcogg *.bkc *.bkcmp3 *.bkcflac *.bkcogg *.bkcm4a '
              '*.bkcwav *.bkcwma *.bkcape *.bkcaac'),
    ('通用音频', '*.mp3 *.flac *.wav *.ogg *.m4a *.aac *.wma *.ape *.opus *.aiff *.amr'),
    ('所有文件', '*.*'),
]

KIND_LABEL = {
    'ncm': '网易云 NCM', 'uc': '网易云缓存', 'uc_bang': '缓存分块(不支持)',
    'kgg': '酷狗 KGG', 'kgm': '酷狗 KGM', 'kwm': '酷我 KWM',
    'xiami': '虾米 XM', 'tm_raw': 'QQ音乐 TM', 'tm_m4a': 'QQ音乐 TM',
    'qmc': 'QQ音乐 QMC', 'generic': '通用音频', 'unknown': '不支持',
    'video': '视频', 'm3u8': 'M3U8 流', 'image': '图片',
    'bili': 'B站视频',
}

# 分类栏: (settings.category, 图标名, 显示名)
CATEGORIES = [
    ('audio', 'audio', '音频'),
    ('video', 'video', '视频'),
    ('image', 'image', '图片'),
    ('bili', 'bili', 'B站'),
]
CAT_LABEL = {k: label for k, _icon, label in CATEGORIES}

# 显示值 <-> 内部值
BITRATES = ['320k', '256k', '192k', '128k', 'vbr v0', 'vbr v2']
BR_DISP = ['32Kbps', '64Kbps', '96Kbps', '128Kbps', '192Kbps', '256Kbps',
           '320Kbps', 'VBR V0', 'VBR V2']
BR_TO_INT = {'32Kbps': '32k', '64Kbps': '64k', '96Kbps': '96k',
             '128Kbps': '128k', '192Kbps': '192k', '256Kbps': '256k',
             '320Kbps': '320k', 'VBR V0': 'vbr v0', 'VBR V2': 'vbr v2'}
BR_TO_DISP = {v: k for k, v in BR_TO_INT.items()}
SR_DISP = ['与源音频一致', '44100 Hz', '48000 Hz']
SR_TO_INT = {'与源音频一致': 'auto', '44100 Hz': '44100', '48000 Hz': '48000'}
SR_TO_DISP = {v: k for k, v in SR_TO_INT.items()}
FMT_DISP = ['MP3', '保持原始格式']
FMT_TO_INT = {'MP3': 'mp3', '保持原始格式': 'keep'}
FMT_TO_DISP = {v: k for k, v in FMT_TO_INT.items()}
VFMT_DISP = [f.upper() for f in media.VIDEO_FORMATS]
VFMT_TO_INT = {f.upper(): f for f in media.VIDEO_FORMATS}
VFMT_TO_DISP = {v: k for k, v in VFMT_TO_INT.items()}
VQ_DISP = ['高', '标准', '小体积']
VQ_TO_INT = {'高': 'high', '标准': 'standard', '小体积': 'small'}
VQ_TO_DISP = {v: k for k, v in VQ_TO_INT.items()}
IFMT_DISP = [f.upper() for f in media.IMAGE_FORMATS]
IFMT_TO_INT = {f.upper(): f for f in media.IMAGE_FORMATS}
IFMT_TO_DISP = {v: k for k, v in IFMT_TO_INT.items()}
IQ_DISP = ['90', '75', '60']
IQ_TO_INT = {'90': 90, '75': 75, '60': 60}
IQ_TO_DISP = {v: k for k, v in IQ_TO_INT.items()}
BMODE_DISP = ['下载视频', '提取音频 MP3']
BMODE_TO_INT = {'下载视频': 'video', '提取音频 MP3': 'audio'}
BMODE_TO_DISP = {v: k for k, v in BMODE_TO_INT.items()}

TIPS = {
    'kgmusic_db': '酷狗密钥库 KGMusicV3.db，KGG 解密必需。\n'
                  '留空 = 自动使用程序同目录的 KGMusicV3.db (随程序携带)，\n'
                  '没有时再用 %APPDATA%\\KuGou8\\KGMusicV3.db。',
    'kgg_key_file': '可选密钥清单，每行一个 "id$ekey"，与密钥库合并使用。\n一般留空即可。',
    'qq_cookie': '多数文件密钥内嵌，可直接转换。\n'
                 '新加密 (musicex) 需粘贴 QQ 音乐 VIP Cookie 在线取密钥：\n'
                 '网页端登录 VIP → F12 → 网络 → Fetch/XHR → 刷新后任选请求 → 复制 Cookie 粘贴到此处。',
    'ekey': '手动指定 QMCv2 密钥，对所有 v2 文件生效。\n一般留空。',
    'output_format': '默认统一转 MP3。\n「保持原始格式」= 解密后直接输出原始音频，不再编码。',
    'bitrate': 'MP3 码率。320Kbps 最高 (推荐)；VBR 可变码率，文件更小。',
    'sample_rate': '输出采样率。与源音频一致 = 不改变。',
    'copy_mp3': '结果已是 MP3 时直接复制并写标签，避免二次编码损失音质。',
    'overwrite': '输出已存在时直接覆盖；关闭时自动改名，如 "歌名 (2).mp3"。',
    'keep_decrypted': '额外保留解密出的原始音频 (flac/ogg 等)，占用更多磁盘空间。',
    'tmp_dir': '解密临时文件目录。留空 = 输出目录，完成后自动删除。',
    'output_dir': '转换结果保存位置。默认 = 程序目录下的 download 文件夹；'
                  '清空输入框也会回到该默认值。',
    'theme': '界面主题色，选择后立即生效并记住 (标题栏同步变色)。',
    'animations': '页面切换滑动动效。关闭后更省资源。',
    'bili_input': '粘贴B站视频链接 (bilibili.com/video/… 或 b23.tv 短链)，\n'
                  '也可直接输入 BV 号 / av 号。可下载完整视频或仅提取音频。',
    'bili_mode': '下载视频 = 含声音的完整视频 (MP4/MKV)；\n'
                 '提取音频 MP3 = 仅声音。匿名通常最高 1080P，登录可更高。',
    'video_format': '视频输出容器格式。GIF 输出动图；MP3 仅提取音频。',
    'video_quality': '高 = 画质优先；标准 = 均衡；小体积 = 更低码率。',
    'image_format': '图片输出格式。JPG 适合照片，PNG 无损，WEBP 体积更小。',
    'image_quality': 'JPG/WEBP 压缩质量 (1-100)，越高越清晰、文件越大。',
}


def settings_path():
    d = converter.ffmpeg_util.app_dir()
    return os.path.join(d, SETTINGS_NAME)


def resource_path(name):
    cands = []
    base = getattr(sys, '_MEIPASS', None)
    if base:
        cands.append(os.path.join(base, name))
    try:
        cands.append(os.path.join(converter.ffmpeg_util.app_dir(), name))
    except Exception:
        pass
    cands.append(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              '..', '..', name))
    for c in cands:
        if os.path.exists(c):
            return os.path.abspath(c)
    return None


def _lerp(c1, c2, t):
    a = tuple(int(c1[i:i + 2], 16) for i in (1, 3, 5))
    b = tuple(int(c2[i:i + 2], 16) for i in (1, 3, 5))
    return '#%02x%02x%02x' % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


_FONT_CACHE = {}


def _font(size, bold=False):
    """带缓存的名义字体, 用于测量文本宽度 (自适应布局)。"""
    key = (size, bool(bold))
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = tkfont.Font(
            family=FONT, size=size, weight='bold' if bold else 'normal')
    return _FONT_CACHE[key]


# ------------------------------------------------- 抗锯齿绘制 (Pillow 超采样)
try:
    from PIL import Image, ImageDraw, ImageTk
    _HAS_PIL = True
except Exception:                                     # pragma: no cover
    _HAS_PIL = False

_SS = 4                    # 超采样倍数: 4x 绘制后 LANCZOS 缩放 → 边缘平滑
# 大背景从超采样图缩回目标尺寸时用 BILINEAR (比 LANCZOS 快一个数量级, 缩小时同样平滑)
_DOWNSAMPLE = getattr(Image, 'Resampling', Image).BILINEAR if _HAS_PIL else None
_IMG_CACHE = {}
_IMG_KEEP = []


def _rgba(color, alpha=255):
    color = color.lstrip('#')
    return (int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16), alpha)


def _photo(img):
    """PIL.Image → PhotoImage, 并保持引用防止被回收。"""
    ph = ImageTk.PhotoImage(img)
    _IMG_KEEP.append(ph)
    if len(_IMG_KEEP) > 600:
        del _IMG_KEEP[:300]
    return ph


def _cached(key, builder):
    if key in _IMG_CACHE:
        return _IMG_CACHE[key]
    if len(_IMG_CACHE) > 300:
        _IMG_CACHE.clear()
    ph = builder()
    _IMG_CACHE[key] = ph
    return ph


def _pill_photo(w, h, fill, outline=None, border=0):
    """圆角胶囊背景 (抗锯齿)。"""
    if not _HAS_PIL:
        return None
    w, h = max(2, int(w)), max(2, int(h))

    def build():
        img = Image.new('RGBA', (w * _SS, h * _SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle(
            [0, 0, w * _SS - 1, h * _SS - 1], radius=(h * _SS) / 2.0,
            fill=_rgba(fill), outline=_rgba(outline) if outline else None,
            width=max(1, int(border * _SS)))
        return _photo(img.resize((w, h), Image.LANCZOS))

    return _cached(('pill', w, h, fill, outline, border), build)


def _ss_for(w, h):
    """按面积自适应超采样: 小元素 4x, 大背景 2x (避免全屏时巨图重绘卡顿)。"""
    return 4 if (w * h) <= 60000 else 2


def _checkbox_photo(on=False, hover=False, size=18):
    """圆角复选框: 选中=实心主色+白色对勾, 未选=白底细边 (4x 抗锯齿)。"""
    if not _HAS_PIL:
        return None
    s = int(size)
    ss = 4

    def build():
        img = Image.new('RGBA', (s * ss, s * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        if on:
            fill, border = PRIMARY, PRIMARY
        else:
            fill = '#FFFFFF'
            border = '#A9B2C9' if hover else '#CDD3E1'
        d.rounded_rectangle([0, 0, s * ss - 1, s * ss - 1], radius=5 * ss,
                            fill=_rgba(fill), outline=_rgba(border), width=ss)
        if on:
            w = max(2 * ss, int(s * 0.15 * ss))
            pts = [(0.26, 0.53), (0.43, 0.71), (0.75, 0.32)]
            d.line([(x * s * ss, y * s * ss) for x, y in pts],
                   fill=(255, 255, 255, 255), width=w, joint='curve')
            r = w / 2.0
            for x, y in pts:
                d.ellipse([x * s * ss - r, y * s * ss - r,
                           x * s * ss + r, y * s * ss + r],
                          fill=(255, 255, 255, 255))
        return _photo(img.resize((s, s), Image.LANCZOS))

    return _cached(('cb', s, on, hover, PRIMARY), build)


def _rrect_photo(w, h, radius, fill, border, bw=1):
    """圆角卡片背景 (抗锯齿 + 1px 细边)。"""
    if not _HAS_PIL:
        return None
    w, h = max(2, int(w)), max(2, int(h))
    ss = _ss_for(w, h)

    def build():
        img = Image.new('RGBA', (w * ss, h * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([0, 0, w * ss - 1, h * ss - 1],
                            radius=radius * ss, fill=_rgba(fill),
                            outline=_rgba(border), width=max(1, int(bw * ss)))
        return _photo(img.resize((w, h), _DOWNSAMPLE))

    return _cached(('rrect', w, h, radius, fill, border, bw, ss), build)


def _circle_photo(size, color, alpha=46):
    """半透明圆点 (窗口按钮悬停底)。"""
    if not _HAS_PIL:
        return None

    def build():
        s = size * _SS
        img = Image.new('RGBA', (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse([0, 0, s - 1, s - 1], fill=_rgba(color, alpha))
        return _photo(img.resize((size, size), Image.LANCZOS))

    return _cached(('circle', size, color, alpha), build)


def _icon_pil(name, color, size=16):
    """把矢量图标渲染成 PIL 图 (超采样后 LANCZOS 缩放, 边缘平滑)。"""
    if not _HAS_PIL:
        return None
    size = int(size)
    s = size * _SS
    img = Image.new('RGBA', (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = _rgba(color)
    lw = max(2, int(1.9 * _SS))
    cx = cy = s / 2.0
    u = s / 16.0                       # 以 16px 为基准的缩放单位
    if name == 'add':
        d.line([cx, cy - 5 * u, cx, cy + 5 * u], fill=c, width=lw)
        d.line([cx - 5 * u, cy, cx + 5 * u, cy], fill=c, width=lw)
    elif name == 'folder':
        pts = [(cx - 6 * u, cy - 3 * u), (cx - 2 * u, cy - 3 * u),
               (cx - 0.5 * u, cy - 1.5 * u), (cx + 6 * u, cy - 1.5 * u),
               (cx + 6 * u, cy + 4 * u), (cx - 6 * u, cy + 4 * u)]
        d.line(pts + [pts[0]], fill=c, width=max(2, int(1.5 * _SS)),
               joint='curve')
    elif name == 'clear':
        d.line([cx - 5 * u, cy - 3 * u, cx + 5 * u, cy - 3 * u],
               fill=c, width=int(1.6 * _SS))
        d.line([cx - 3 * u, cy - 6 * u, cx - 3 * u, cy - 3 * u],
               fill=c, width=int(1.4 * _SS))
        d.line([cx + 3 * u, cy - 6 * u, cx + 3 * u, cy - 3 * u],
               fill=c, width=int(1.4 * _SS))
        d.line([cx - 4 * u, cy - 3 * u, cx - 3 * u, cy + 5 * u,
                cx + 3 * u, cy + 5 * u, cx + 4 * u, cy - 3 * u],
               fill=c, width=int(1.4 * _SS), joint='curve')
    elif name == 'stop':
        d.rounded_rectangle([cx - 4.5 * u, cy - 4.5 * u,
                             cx + 4.5 * u, cy + 4.5 * u],
                            radius=1.4 * _SS, fill=c)
    elif name == 'play':
        d.polygon([(cx - 4 * u, cy - 6 * u), (cx + 6 * u, cy),
                   (cx - 4 * u, cy + 6 * u)], fill=c)
    elif name == 'moon':
        d.ellipse([cx - 6 * u, cy - 6 * u, cx + 6 * u, cy + 6 * u], fill=c)
        d.ellipse([cx - 3 * u, cy - 8 * u, cx + 9 * u, cy + 4 * u],
                  fill=(0, 0, 0, 0))
    elif name == 'winmin':
        d.line([cx - 5 * u, cy, cx + 5 * u, cy], fill=c, width=lw)
    elif name == 'winmax':
        d.rounded_rectangle([cx - 5 * u, cy - 5 * u, cx + 5 * u, cy + 5 * u],
                            radius=1 * _SS, outline=c, width=lw)
    elif name == 'winrestore':
        d.rounded_rectangle([cx - 5 * u, cy - 2 * u, cx + 2 * u, cy + 5 * u],
                            radius=1 * _SS, outline=c, width=lw)
        d.line([cx - 2 * u, cy - 5 * u, cx + 5 * u, cy - 5 * u,
                cx + 5 * u, cy + 2 * u], fill=c, width=lw, joint='curve')
    elif name == 'winclose':
        d.line([cx - 4.5 * u, cy - 4.5 * u, cx + 4.5 * u, cy + 4.5 * u],
               fill=c, width=lw)
        d.line([cx + 4.5 * u, cy - 4.5 * u, cx - 4.5 * u, cy + 4.5 * u],
               fill=c, width=lw)
    elif name == 'audio':
        # 音符
        d.ellipse([cx - 5 * u, cy + 2 * u, cx - 1 * u, cy + 5.5 * u], fill=c)
        d.line([cx - 1.4 * u, cy + 3.5 * u, cx - 1.4 * u, cy - 5 * u],
               fill=c, width=lw)
        d.line([cx - 1.4 * u, cy - 5 * u, cx + 5 * u, cy - 3.4 * u],
               fill=c, width=lw)
        d.line([cx + 5 * u, cy - 3.4 * u, cx + 5 * u, cy + 1 * u],
               fill=c, width=int(1.4 * _SS))
    elif name == 'video':
        # 播放框: 圆角屏幕 + 播放三角
        d.rounded_rectangle([cx - 6.5 * u, cy - 5 * u,
                             cx + 6.5 * u, cy + 5 * u],
                            radius=1.6 * _SS, outline=c, width=lw)
        d.polygon([(cx - 1.8 * u, cy - 2.6 * u), (cx + 3.2 * u, cy),
                   (cx - 1.8 * u, cy + 2.6 * u)], fill=c)
    elif name == 'image':
        # 山 + 太阳
        d.rounded_rectangle([cx - 6.5 * u, cy - 5.5 * u,
                             cx + 6.5 * u, cy + 5.5 * u],
                            radius=1.6 * _SS, outline=c, width=lw)
        d.ellipse([cx + 1.2 * u, cy - 3.8 * u, cx + 4.2 * u, cy - 0.8 * u],
                  fill=c)
        d.polygon([(cx - 5.5 * u, cy + 3.8 * u), (cx - 1.5 * u, cy - 1.2 * u),
                   (cx + 1.0 * u, cy + 1.6 * u), (cx + 2.8 * u, cy - 0.2 * u),
                   (cx + 5.5 * u, cy + 3.8 * u)], fill=c)
    elif name == 'bili':
        # 小电视: 天线 + 圆角机身 + 播放三角
        d.line([cx - 3 * u, cy - 6.5 * u, cx - 1 * u, cy - 4 * u],
               fill=c, width=lw)
        d.line([cx + 3 * u, cy - 6.5 * u, cx + 1 * u, cy - 4 * u],
               fill=c, width=lw)
        d.rounded_rectangle([cx - 6.5 * u, cy - 4 * u,
                             cx + 6.5 * u, cy + 5.5 * u],
                            radius=2 * _SS, outline=c, width=lw)
        d.polygon([(cx - 1.8 * u, cy - 1.6 * u), (cx + 3 * u, cy + 0.8 * u),
                   (cx - 1.8 * u, cy + 3.2 * u)], fill=c)
    return img.resize((size, size), Image.LANCZOS)


def _radio_photo(on=False, hover=False, size=18):
    """单选框指示: 圆形外圈 + 选中实心圆点 (PIL 超采样抗锯齿)。"""
    if not _HAS_PIL:
        return None

    def build():
        ss = _SS
        s = size * ss
        img = Image.new('RGBA', (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        pad = 1 * ss
        if on:
            d.ellipse([pad, pad, s - pad, s - pad], fill=_rgba(PRIMARY),
                      outline=_rgba(PRIMARY), width=ss)
            r = s * 0.20
            c = s / 2.0
            d.ellipse([c - r, c - r, c + r, c + r], fill=_rgba('#FFFFFF'))
        else:
            edge = '#A9B2C9' if hover else '#CDD3E1'
            d.ellipse([pad, pad, s - pad, s - pad], fill=_rgba('#FFFFFF'),
                      outline=_rgba(edge), width=max(ss, int(1.4 * ss)))
        return _photo(img.resize((size, size), Image.LANCZOS))

    return _cached(('radio', size, on, hover, PRIMARY), build)


def _icon_photo(name, color, size=16):
    """矢量图标的 PhotoImage 版本。"""
    def build():
        im = _icon_pil(name, color, size)
        return _photo(im) if im is not None else None

    return _cached(('icon', name, color, size), build)


def _wc_button_photo(name, hover=False, size=38):
    """窗口控制按钮: 圆形悬停底 + 白色图标 (合成一张图)。"""
    if not _HAS_PIL:
        return None

    def build():
        s = int(size)
        base = Image.new('RGBA', (s, s), (0, 0, 0, 0))
        d = ImageDraw.Draw(base)
        if hover:
            red = name == 'winclose'
            d.ellipse([0, 0, s - 1, s - 1],
                      fill=_rgba('#E5484D' if red else '#FFFFFF',
                                 210 if red else 52))
        isz = max(16, int(size * 0.47))
        ic = _icon_pil(name, '#FFFFFF', isz)
        if ic is not None:
            base.alpha_composite(ic, ((s - isz) // 2, (s - isz) // 2))
        return _photo(base)

    return _cached(('wc', name, hover, size), build)


def _grad_photo(w, h, c1, c2):
    """竖向渐变背景。"""
    if not _HAS_PIL:
        return None
    w, h = max(2, int(w)), max(2, int(h))
    # 竖向渐变横向均匀: 宽度向上取整到 32 的倍数缓存, 拖动时不必逐像素重建
    gw = ((w + 31) // 32) * 32

    def build():
        img = Image.new('RGB', (gw, h))
        d = ImageDraw.Draw(img)
        for y in range(h):
            d.line([(0, y), (gw, y)], fill=_rgba(_lerp(c1, c2, y / float(h - 1)))[:3])
        return _photo(img)

    return _cached(('grad', gw, h, c1, c2), build)


def _corner_photo(radius, fill, border, quad):
    """圆角卡片四角的小尺寸抗锯齿图 (9-slice 用, 尺寸只与 radius 有关 → 可缓存)。"""
    if not _HAS_PIL:
        return None
    s = radius + 2

    def build():
        ss = _SS
        big = 2 * s * ss
        img = Image.new('RGBA', (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([0, 0, big - 1, big - 1], radius=radius * ss,
                            fill=_rgba(fill), outline=_rgba(border), width=ss)
        box = {'tl': (0, 0, s * ss, s * ss),
               'tr': (s * ss, 0, big, s * ss),
               'bl': (0, s * ss, s * ss, big),
               'br': (s * ss, s * ss, big, big)}[quad]
        return _photo(img.crop(box).resize((s, s), Image.LANCZOS))

    return _cached(('corner', s, fill, border, quad), build)


def _empty_art_photo(scale):
    """拖拽区中心插图 (固定尺寸, 与窗口大小无关 → 缩放窗口不重绘)。返回 (图, 边长)。"""
    if not _HAS_PIL:
        return None, 0
    a = int(180 * scale) + 8

    def build():
        ss = 2
        img = Image.new('RGBA', (a * ss, a * ss), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        cx = cy = a * 0.45 * ss
        r0 = 80 * scale * ss
        d.ellipse([cx - r0, cy - r0, cx + r0, cy + r0], fill=_rgba('#F3F0FF'))
        steps = 26
        for i in range(steps):
            r = (74 - i * 2) * scale * ss
            t = i / float(steps)
            d.ellipse([cx - r, cy - r, cx + r, cy + r],
                      fill=_rgba(_lerp('#E7E2FF', '#FBFAFF', t)))
        for off, bh in ((0, 16), (16, 30), (32, 46), (48, 30), (64, 16)):
            x = cx - 32 * scale * ss + off * scale * ss
            d.rounded_rectangle([x + 4 * scale * ss,
                                 cy - bh * scale * ss / 2,
                                 x + 8 * scale * ss,
                                 cy + bh * scale * ss / 2],
                                radius=2 * scale * ss, fill=_rgba('#FFFFFF'))
        bx, by = cx + 50 * scale * ss, cy + 50 * scale * ss
        br = 16 * scale * ss
        d.ellipse([bx - br, by - br, bx + br, by + br], fill=_rgba('#D9D2FB'),
                  outline=_rgba('#CFC6F9'), width=1 * ss)
        d.line([bx, by - 8 * scale * ss, bx, by + 8 * scale * ss],
               fill=_rgba('#FFFFFF'), width=max(2, int(3 * scale * ss)))
        d.line([bx - 8 * scale * ss, by, bx + 8 * scale * ss, by],
               fill=_rgba('#FFFFFF'), width=max(2, int(3 * scale * ss)))
        return _photo(img.resize((a, a), _DOWNSAMPLE))

    return _cached(('emptyart', a), build), a


class RoundedCard(tk.Canvas):
    """圆角卡片: 9-slice 抗锯齿圆角 (四角小图缓存 + 直边), 缩放只移动图元不重绘。"""

    def __init__(self, parent, radius=14, pad=12, fill=CARD,
                 border=CARD_BORDER, bg=None):
        try:
            pbg = parent.cget('bg')
        except Exception:
            pbg = BG
        super().__init__(parent, bg=bg or pbg, highlightthickness=0, bd=0,
                         height=60)
        self._radius = radius
        self._pad = pad
        self._fill_color = fill
        self._border_color = border
        self._size = (0, 0)
        self._last_req = -1
        self._items = None
        self.body = tk.Frame(self, bg=fill)
        self._win = self.create_window(pad, pad, anchor='nw', window=self.body)
        self.bind('<Configure>', self._redraw)
        self.body.bind('<Configure>', self._fit_height)

    def _ensure(self):
        if self._items is not None:
            return
        f, b = self._fill_color, self._border_color
        self._items = {
            'fv': self.create_rectangle(0, 0, 0, 0, fill=f, outline=''),
            'fh': self.create_rectangle(0, 0, 0, 0, fill=f, outline=''),
            'et': self.create_line(0, 0, 0, 0, fill=b),
            'eb': self.create_line(0, 0, 0, 0, fill=b),
            'el': self.create_line(0, 0, 0, 0, fill=b),
            'er': self.create_line(0, 0, 0, 0, fill=b),
            'ctl': self.create_image(0, 0, anchor='nw'),
            'ctr': self.create_image(0, 0, anchor='nw'),
            'cbl': self.create_image(0, 0, anchor='nw'),
            'cbr': self.create_image(0, 0, anchor='nw'),
        }
        self.tag_raise(self._win)

    def _redraw(self, e=None):
        w = int(e.width if e is not None else self.winfo_width())
        h = int(e.height if e is not None else self.winfo_height())
        if w < 4 or h < 4:
            return
        self._ensure()
        self._size = (w, h)
        r = min(self._radius, w // 2, h // 2)
        s = r + 2
        it = self._items
        self.coords(it['fv'], r, 1, w - r, h - 1)
        self.coords(it['fh'], 1, r, w - 1, h - r)
        self.coords(it['et'], r, 0, w - r, 0)
        self.coords(it['eb'], r, h - 1, w - r, h - 1)
        self.coords(it['el'], 0, r, 0, h - r)
        self.coords(it['er'], w - 1, r, w - 1, h - r)
        for quad, key in (('tl', 'ctl'), ('tr', 'ctr'),
                          ('bl', 'cbl'), ('br', 'cbr')):
            ph = _corner_photo(r, self._fill_color, self._border_color, quad)
            x = 0 if quad in ('tl', 'bl') else w - s
            y = 0 if quad in ('tl', 'tr') else h - s
            if ph is not None:
                self.itemconfigure(it[key], image=ph, state='normal')
                self.coords(it[key], x, y)
            else:
                self.itemconfigure(it[key], state='hidden')
        try:
            self.itemconfigure(self._win, width=max(10, w - 2 * self._pad),
                               height=max(10, h - 2 * self._pad))
            self.coords(self._win, self._pad, self._pad)
        except Exception:
            pass

    def _fit_height(self, _e=None):
        try:
            need = self.body.winfo_reqheight() + 2 * self._pad
        except Exception:
            return
        if need != self._last_req and need > 20:
            self._last_req = need
            self.configure(height=need)


# ------------------------------------------------------------- 胶囊按钮
def _pill_pal(kind):
    """按当前主题色返回胶囊按钮 (底, 悬停, 文字) 三色。"""
    if kind == 'primary':
        return (PRIMARY, PRIMARY_DK, '#FFFFFF')
    if kind == 'secondary':
        return (SECONDARY, SECONDARY_DK, '#FFFFFF')
    return ('#FFFFFF', '#F1F3F9', '#4A5060')


class PillButton(tk.Canvas):
    """圆角胶囊按钮 (图标 + 文字), 支持 primary / secondary / white 三种。"""

    def __init__(self, parent, text, command, icon=None, kind='white',
                 padx=18, h=38, disabled=False):
        self._font = tkfont.Font(family=FONT, size=10,
                                 weight='bold' if kind in ('primary', 'secondary')
                                 else 'normal')
        tw = self._font.measure(text)
        iw = 16 if icon else 0
        gap = 8 if icon else 0
        w = padx * 2 + iw + gap + tw
        try:
            pbg = parent.cget('bg')
        except Exception:
            pbg = BG
        super().__init__(parent, width=w, height=h, bg=pbg,
                         highlightthickness=0, bd=0,
                         cursor='arrow' if disabled else 'hand2',
                         takefocus=0)
        self._base, self._hover, self._fg = _pill_pal(kind)
        self._kind = kind
        self.command = command
        self._enabled = not disabled
        self._text = text
        self._icon = icon
        self._cw, self._ch = w, h
        self._bg_items = []
        self._ph_base = None
        self._ph_hover = None
        self._bg_img = None
        self._icon_img = None
        self._draw()

    def refresh_theme(self):
        """主题切换时原地换色 (不销毁控件, 避免整窗刷新闪屏)。"""
        self._base, self._hover, self._fg = _pill_pal(self._kind)
        self._draw()

    def _capsule(self, x0, y0, x1, y1, fill):
        r = (y1 - y0) / 2.0
        self.create_oval(x0, y0, x0 + 2 * r, y1, fill=fill, outline=fill)
        self.create_oval(x1 - 2 * r, y0, x1, y1, fill=fill, outline=fill)
        self.create_rectangle(x0 + r, y0, x1 - r, y1, fill=fill, outline=fill)

    def _draw(self):
        self.delete('all')
        self._bg_items = []
        w, h = self._cw, self._ch
        base = self._base if self._enabled else '#E9EBF2'
        hover = self._hover if self._enabled else '#E9EBF2'
        fg = self._fg if self._enabled else '#A9AEBD'
        border = '#DDE0EA' if self._kind == 'white' else None
        ph = _pill_photo(w, h, base, border, 1 if border else 0)
        ph_h = _pill_photo(w, h, hover, border, 1 if border else 0)
        if ph is None:
            # 无 Pillow 时退回 canvas 形状 (会有锯齿)
            if border:
                self._capsule(0.5, 0.5, w - 0.5, h - 0.5, border)
            self._capsule(1.5 if border else 0.5, 1.5 if border else 0.5,
                          w - 1.5 if border else w - 0.5,
                          h - 1.5 if border else h - 0.5, base)
            for it in self.find_all():
                if self.itemcget(it, 'fill') == base:
                    self._bg_items.append(it)
        else:
            self._ph_base, self._ph_hover = ph, ph_h
            self._bg_img = self.create_image(0, 0, anchor='nw', image=ph)
        cx = 18
        if self._icon:
            ip = _icon_photo(self._icon, fg, 16)
            if ip is not None:
                self._icon_img = self.create_image(cx + 8, h / 2.0, image=ip)
            else:
                self._icon_draw(cx + 8, h / 2.0, fg)
            cx += 16 + 8
        self.create_text(cx, h / 2.0, text=self._text, fill=fg,
                         font=self._font, anchor='w')
        self.bind('<Enter>', self._enter)
        self.bind('<Leave>', self._leave)
        self.bind('<Button-1>', self._click)

    def _icon_draw(self, cx, cy, fg):
        n = self._icon
        if n == 'add':
            self.create_line(cx, cy - 6, cx, cy + 6, fill=fg, width=2,
                             capstyle='round')
            self.create_line(cx - 6, cy, cx + 6, cy, fill=fg, width=2,
                             capstyle='round')
        elif n == 'folder':
            self.create_line(cx - 7, cy - 4, cx - 2, cy - 4, cx, cy - 2,
                             cx + 7, cy - 2, cx + 7, cy + 5, cx - 7, cy + 5,
                             cx - 7, cy - 4, fill=fg, width=1.8,
                             joinstyle='round', capstyle='round')
        elif n == 'clear':
            self.create_line(cx - 6, cy - 4, cx + 6, cy - 4, fill=fg, width=1.8)
            self.create_line(cx - 4, cy - 6, cx - 4, cy - 4, cx + 0,
                             cy - 6, cx + 0, cy - 4, fill=fg, width=1.6)
            self.create_line(cx - 5, cy - 4, cx - 4, cy + 6, cx + 4,
                             cy + 6, cx + 5, cy - 4, fill=fg, width=1.6,
                             joinstyle='round')
        elif n == 'stop':
            self.create_rectangle(cx - 5, cy - 5, cx + 5, cy + 5, fill=fg,
                                  outline=fg)
        elif n == 'play':
            self.create_polygon(cx - 5, cy - 7, cx + 7, cy, cx - 5, cy + 7,
                                fill=fg, outline=fg)

    def _enter(self, _e=None):
        if not self._enabled:
            return
        if self._bg_img is not None and self._ph_hover is not None:
            self.itemconfigure(self._bg_img, image=self._ph_hover)
        else:
            for it in self._bg_items:
                self.itemconfigure(it, fill=self._hover,
                                   outline=self._hover)

    def _leave(self, _e=None):
        if not self._enabled:
            return
        if self._bg_img is not None and self._ph_base is not None:
            self.itemconfigure(self._bg_img, image=self._ph_base)
        else:
            for it in self._bg_items:
                self.itemconfigure(it, fill=self._base,
                                   outline=self._base)

    def _click(self, _e=None):
        if self._enabled:
            self.command()

    def configure(self, cnf=None, **kw):
        if 'state' in kw:
            self.set_state(kw.pop('state'))
        if cnf:
            return super().configure(cnf, **kw)
        return super().configure(**kw)

    config = configure

    def set_state(self, state):
        self._enabled = str(state) == 'normal'
        self.configure(cursor='hand2' if self._enabled else 'arrow')
        self._draw()

    def set_text(self, text):
        self._text = text
        self._draw()


class ToolTip:
    def __init__(self, widget, text, delay=350):
        self.widget = widget
        self.text = text
        self.delay = delay
        self._after = None
        self._tip = None
        widget.bind('<Enter>', self._on_enter, add='+')
        widget.bind('<Leave>', self._on_leave, add='+')
        widget.bind('<Button-1>', self._on_leave, add='+')

    def _on_enter(self, _e=None):
        self._cancel()
        self._after = self.widget.after(self.delay, self._show)

    def _on_leave(self, _e=None):
        self._cancel()
        self._hide()

    def _cancel(self):
        if self._after:
            try:
                self.widget.after_cancel(self._after)
            except Exception:
                pass
            self._after = None

    def _show(self):
        self._after = None
        if self._tip or not self.widget.winfo_exists():
            return
        x = self.widget.winfo_rootx() + self.widget.winfo_width() + 8
        y = self.widget.winfo_rooty() - 2
        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)
        tip.wm_geometry('+%d+%d' % (x, y))
        tip.attributes('-topmost', True)
        frame = tk.Frame(tip, background='#FFFFFF', highlightbackground=BORDER,
                         highlightthickness=1)
        frame.pack()
        tk.Label(frame, text=self.text, justify='left', background='#FFFFFF',
                 foreground=TEXT, font=SMALL, padx=10, pady=7,
                 wraplength=360).pack()
        self._tip = tip

    def _hide(self):
        if self._tip:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None


class CheckBox(tk.Frame):
    """自绘复选框: 选中时显示白色对勾 (替换 ttk 默认的叉形指示)。"""

    def __init__(self, parent, text, variable, bg=None, fg=None,
                 font=None, command=None):
        bg = bg or CARD
        super().__init__(parent, bg=bg)
        self.var = variable
        self._bg = bg
        self._cmd = command
        self._hover = False
        self._img = None
        self.cv = tk.Canvas(self, width=18, height=18, bg=bg, bd=0,
                            highlightthickness=0, cursor='hand2', takefocus=1)
        self.cv.pack(side='left')
        self.lbl = tk.Label(self, text=text, bg=bg, fg=fg or TEXT,
                            font=font or BODY, cursor='hand2')
        self.lbl.pack(side='left', padx=(SM, 0))
        for w in (self.cv, self.lbl):
            w.bind('<Button-1>', self._toggle)
            w.bind('<Enter>', self._enter)
            w.bind('<Leave>', self._leave)
        self.cv.bind('<space>', self._toggle)
        self.cv.bind('<Return>', self._toggle)
        try:
            self._trace = variable.trace_add('write', self._on_var)
        except Exception:
            self._trace = None
        self._draw()

    def _draw(self):
        on = bool(self.var.get())
        self.cv.delete('all')
        ph = _checkbox_photo(on, self._hover, 18)
        if ph is not None:
            self._img = ph
            self.cv.create_image(9, 9, image=ph)
        else:
            self.cv.create_rectangle(1, 1, 17, 17, outline=BORDER)
            if on:
                self.cv.create_text(9, 9, text='✓', fill=PRIMARY,
                                    font=(FONT, 9, 'bold'))

    def _on_var(self, *_a):
        try:
            self._draw()
        except Exception:
            pass

    def _toggle(self, _e=None):
        self.var.set(not bool(self.var.get()))
        if self._cmd is not None:
            try:
                self._cmd()
            except Exception:
                pass
        return 'break'

    def _enter(self, _e=None):
        self._hover = True
        self._draw()

    def _leave(self, _e=None):
        self._hover = False
        self._draw()


class RadioBox(tk.Frame):
    """自绘单选框: 圆形指示+圆点, 与同变量其它 RadioBox 互斥, 抗锯齿不裁切。"""

    def __init__(self, parent, text, variable, value, bg=None, fg=None,
                 font=None, command=None):
        bg = bg or CARD
        super().__init__(parent, bg=bg)
        self.var = variable
        self.value = value
        self._bg = bg
        self._cmd = command
        self._hover = False
        self._img = None
        self.cv = tk.Canvas(self, width=18, height=18, bg=bg, bd=0,
                            highlightthickness=0, cursor='hand2', takefocus=1)
        self.cv.pack(side='left')
        self.lbl = tk.Label(self, text=text, bg=bg, fg=fg or TEXT,
                            font=font or BODY, cursor='hand2')
        self.lbl.pack(side='left', padx=(SM, 0))
        for w in (self.cv, self.lbl):
            w.bind('<Button-1>', self._select)
            w.bind('<Enter>', self._enter)
            w.bind('<Leave>', self._leave)
        self.cv.bind('<space>', self._select)
        self.cv.bind('<Return>', self._select)
        try:
            self._trace = variable.trace_add('write', self._on_var)
        except Exception:
            self._trace = None
        self._draw()

    def _draw(self):
        on = (self.var.get() == self.value)
        self.cv.delete('all')
        ph = _radio_photo(on, self._hover, 18)
        if ph is not None:
            self._img = ph
            self.cv.create_image(9, 9, image=ph)
        else:
            self.cv.create_oval(1, 1, 17, 17, outline=BORDER)
            if on:
                self.cv.create_oval(6, 6, 12, 12, fill=PRIMARY, outline=PRIMARY)

    def _on_var(self, *_a):
        try:
            self._draw()
        except Exception:
            pass

    def _select(self, _e=None):
        self.var.set(self.value)
        if self._cmd is not None:
            try:
                self._cmd()
            except Exception:
                pass
        return 'break'

    def _enter(self, _e=None):
        self._hover = True
        self._draw()

    def _leave(self, _e=None):
        self._hover = False
        self._draw()


def qmark(parent, tip_key, bg=CARD):
    """圆形小问号 (抗锯齿), 悬停显示说明。"""
    try:
        pbg = parent.cget('bg')
    except Exception:
        pbg = bg
    cv = tk.Canvas(parent, width=18, height=18, bg=pbg,
                   highlightthickness=0, bd=0, cursor='question_arrow')
    cv._ph_a = _pill_photo(18, 18, '#F0F1F7')
    cv._ph_b = _pill_photo(18, 18, '#E4E6EF')
    if cv._ph_a is not None:
        cv._img = cv.create_image(0, 0, anchor='nw', image=cv._ph_a)
    cv.create_text(9, 9, text='?', fill='#8B90A3', font=(FONT, 8, 'bold'))

    def _enter(_e=None):
        if cv._ph_b is not None:
            cv.itemconfigure(cv._img, image=cv._ph_b)

    def _leave(_e=None):
        if cv._ph_a is not None:
            cv.itemconfigure(cv._img, image=cv._ph_a)

    cv.bind('<Enter>', _enter, add='+')
    cv.bind('<Leave>', _leave, add='+')
    if tip_key in TIPS:
        ToolTip(cv, TIPS[tip_key])
    return cv


def auto_wrap(label, pad=28, minlen=260):
    """让标签的 wraplength 跟随父容器宽度, 实现自适应换行。"""
    state = {'w': -1}

    def upd(_e=None):
        try:
            w = label.master.winfo_width()
            if w > 1 and w != state['w']:
                state['w'] = w
                label.configure(wraplength=max(minlen, w - pad))
        except Exception:
            pass
    label.master.bind('<Configure>', upd, add='+')
    return label


def card(parent, title=None, desc=None):
    outer = RoundedCard(parent)
    body = tk.Frame(outer.body, bg=CARD)
    body.pack(fill='both', expand=True, padx=6, pady=6)
    if title:
        head = tk.Frame(body, bg=CARD)
        head.pack(fill='x', anchor='w')
        tk.Label(head, text=title, bg=CARD, fg=HEAD,
                 font=CARD_TITLE).pack(side='left')
        if desc:
            dl = tk.Label(body, text=desc, bg=CARD, fg=SUB, font=SMALL,
                          justify='left', anchor='w')
            dl.pack(fill='x', anchor='w', pady=(3, 0))
            auto_wrap(dl)
        tk.Frame(body, bg='#EEF0F6', height=1).pack(fill='x', pady=(8, 10))
    return outer, body


def page_header(parent, title, desc=None):
    head = tk.Frame(parent, bg=BG)
    head.pack(fill='x', padx=LG, pady=(LG, SM))
    tk.Label(head, text=title, bg=BG, fg=HEAD, font=PAGE_TITLE).pack(anchor='w')
    if desc:
        dl = tk.Label(head, text=desc, bg=BG, fg=SUB, font=SMALL,
                      justify='left', anchor='w')
        dl.pack(fill='x', anchor='w', pady=(XS, 0))
        auto_wrap(dl, pad=16)
    return head


class ScrollFrame(tk.Frame):
    def __init__(self, parent, bg=BG, min_width=0):
        super().__init__(parent, bg=bg)
        self.min_width = min_width
        self._h_visible = True
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0)
        self.vsb = ttk.Scrollbar(self, orient='vertical', command=self.canvas.yview)
        self.hsb = ttk.Scrollbar(self, orient='horizontal', command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=self.vsb.set, xscrollcommand=self.hsb.set)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        self.vsb.grid(row=0, column=1, sticky='ns')
        self.hsb.grid(row=1, column=0, sticky='ew')
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor='nw')
        self.inner.bind('<Configure>', self._on_inner)
        self.canvas.bind('<Configure>', self._on_canvas)
        self.canvas.bind_all('<MouseWheel>', self._on_wheel, add='+')
        self.canvas.bind_all('<Shift-MouseWheel>', self._on_hwheel, add='+')

    def _on_inner(self, _e=None):
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))
        self.after_idle(self._update_hscroll)

    def _on_canvas(self, e):
        w = max(e.width, self.min_width) if self.min_width else e.width
        self.canvas.itemconfigure(self._win, width=w)
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))
        self.after_idle(self._update_hscroll)

    def _update_hscroll(self):
        bbox = self.canvas.bbox('all')
        if not bbox:
            return
        need = bbox[2] > self.canvas.winfo_width() + 2
        if need and not self._h_visible:
            self._h_visible = True
            self.hsb.grid()
        elif not need and self._h_visible:
            self._h_visible = False
            self.hsb.grid_remove()
            self.canvas.xview_moveto(0)
        self.canvas.configure(scrollregion=self.canvas.bbox('all'))

    def _wheel_on_self(self, e):
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except Exception:
            return False
        while w is not None:
            if w is self:
                return True
            w = getattr(w, 'master', None)
        return False

    def _on_wheel(self, e):
        if not self._wheel_on_self(e):
            return
        self.canvas.yview_scroll(int(-e.delta / 120), 'units')

    def _on_hwheel(self, e):
        if not self._wheel_on_self(e):
            return
        self.canvas.xview_scroll(int(-e.delta / 120), 'units')


class NavState:
    def __init__(self):
        self.selected = False

    def set_selected(self, sel):
        self.selected = bool(sel)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('%s  V%s' % (APP_NAME, __version__))
        self._min_w, self._min_h = 860, 600
        self.geometry(self._fit_geometry())
        self.minsize(self._min_w, self._min_h)
        self.configure(bg=BG)
        self._icon_img = None
        self._icon_ico = None
        self._logo_imgs = []
        self._set_icon()

        self.settings = converter.Settings()
        self._load_settings()

        self.queue = queue.Queue()
        self.worker = None
        self._cancel = threading.Event()
        self._nav = {k: NavState() for k in
                     ('convert', 'formats', 'settings', 'about')}
        self._pages = {}
        self._nav_texts = {}
        self._nav_geo = {}
        self._sync_guard = False
        self._page = None
        self._ind_geo = None          # 当前导航指示条 (cx, halfwidth)
        self._anim_job = None
        self._ind_job = None
        self._rz_jobs = {}
        self._animating = False
        self._repaint_job = None
        self._in_repaint = False
        self._theme_job = None
        self._last_root_size = None
        self._resizing = False
        self._pending_rz = {}
        self._resize_end_job = None
        self._cards = []
        self._accent_labels = []
        self._accent_buttons = []
        apply_theme(getattr(self.settings, 'theme', 'violet'))
        self._anim_enabled = bool(getattr(self.settings, 'animations', True))
        self._hdr_h = self._calc_header_height()

        self._build_style()
        self._build_ui()
        self._collect_cards()
        self.bind('<Configure>', self._on_root_resize, add='+')
        self._bind_shortcuts()
        self._show_page('convert', animate=False)
        self._show_empty(True)
        self._hook_drag_drop()
        self.after(100, self._poll_queue)
        self.protocol('WM_DELETE_WINDOW', self._on_close)
        self.update_idletasks()
        self._install_borderless()
        self._style_titlebar()

    # -------------------------------------------------------------- 图标
    def _schedule(self, key, fn, delay=0):
        """合并连续的 <Configure> 事件: 每个空闲周期只重排一次。

        拖动缩放期间也实时执行 (不再挂起到松手), 因为重排现在只更新
        坐标/缓存图元 (9-slice 卡片 + 持久顶栏), 单帧开销 ~1ms, 可逐帧
        自适应而不撕裂; after_idle 保证同一帧内多次 Configure 只跑一次。
        """
        job = self._rz_jobs.get(key)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._rz_jobs[key] = self.after_idle(self._run_rz, key, fn)

    def _run_rz(self, key, fn):
        self._rz_jobs.pop(key, None)
        if self._animating:
            self._rz_jobs[key] = self.after(40, self._run_rz, key, fn)
            return
        try:
            fn()
        except Exception:
            pass

    def _calc_header_height(self):
        """顶栏高度按字体实际行高计算 (高 DPI 下文字不会挤出/重叠)。"""
        try:
            th = _font(15, True).metrics('linespace')
            sh = _font(8, False).metrics('linespace')
            return int(max(64, th + sh + 16))
        except Exception:
            return 64

    def _fit_geometry(self):
        """按屏幕可用区域决定初始窗口大小 (小屏笔记本不超出屏幕)。"""
        try:
            sw = self.winfo_screenwidth() or 1280
            sh = self.winfo_screenheight() or 800
        except Exception:
            sw, sh = 1280, 800
        w = max(760, min(1200, sw - 120))
        h = max(540, min(780, sh - 140))
        self._min_w = min(860, w)
        self._min_h = min(600, h)
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - 24)
        return '%dx%d+%d+%d' % (w, h, x, y)

    def _set_icon(self):
        png = resource_path('app_icon.png')
        ico = resource_path('app_icon.ico')
        try:
            if ico:
                self.iconbitmap(default=ico)
                self._icon_ico = ico
        except Exception:
            pass
        try:
            if png:
                if _HAS_PIL:
                    self._logo_src = Image.open(png).convert('RGBA')
                self._icon_img = tk.PhotoImage(file=png)
                self.iconphoto(True, self._icon_img)
        except Exception:
            self._logo_src = None

    def _logo_photo(self, px):
        """按像素尺寸平滑缩放应用图标 (LANCZOS), 避免 subsample 锯齿。"""
        px = int(px)
        src = getattr(self, '_logo_src', None)
        if src is not None and _HAS_PIL:
            def build():
                return _photo(src.resize((px, px), Image.LANCZOS))
            return _cached(('logo', px), build)
        base = self._icon_img
        if base is None:
            return None
        try:
            f = max(1, int(round(base.width() / float(px))))
            return base.subsample(f, f)
        except Exception:
            return None

    # ---------------------------------------------------------------- 样式
    def _build_style(self):
        st = ttk.Style(self)
        try:
            st.theme_use('clam')
        except Exception:
            pass
        st.configure('.', font=BODY, background=BG, foreground=TEXT)
        st.configure('TButton', font=BODY, background='#FFFFFF', foreground=TEXT,
                     bordercolor=BORDER, lightcolor='#FFFFFF', darkcolor='#FFFFFF',
                     focuscolor='#FFFFFF', relief='flat', padding=(12, 6))
        st.map('TButton', background=[('active', '#F1F3F9'), ('disabled', '#F1F3F9')],
               foreground=[('disabled', '#B3B8C6')],
               bordercolor=[('focus', RING), ('active', ACCENT)])
        st.configure('Accent.TButton', background=PRIMARY, foreground='#FFFFFF',
                     bordercolor=PRIMARY, lightcolor=PRIMARY, darkcolor=PRIMARY,
                     focuscolor=PRIMARY, font=(FONT, 10, 'bold'), padding=(18, 7))
        st.map('Accent.TButton', background=[('disabled', '#D8D2F7'),
                                             ('active', PRIMARY_DK)],
               bordercolor=[('focus', ACCENT)])
        st.configure('TEntry', fieldbackground=FIELD_BG, background=FIELD_BG,
                     bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                     insertcolor=TEXT, foreground=TEXT, padding=6)
        st.map('TEntry', bordercolor=[('focus', RING)],
               lightcolor=[('focus', RING)], darkcolor=[('focus', RING)])
        st.configure('TCombobox', fieldbackground=FIELD_BG, background='#FFFFFF',
                     bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER,
                     arrowcolor=SUB, foreground=TEXT, padding=5)
        st.map('TCombobox', bordercolor=[('focus', RING)],
               lightcolor=[('focus', RING)],
               fieldbackground=[('readonly', FIELD_BG)],
               arrowcolor=[('active', PRIMARY)])
        self.option_add('*TCombobox*Listbox.background', '#FFFFFF')
        self.option_add('*TCombobox*Listbox.foreground', TEXT)
        self.option_add('*TCombobox*Listbox.selectBackground', '#8FA9F5')
        self.option_add('*TCombobox*Listbox.selectForeground', '#FFFFFF')
        self.option_add('*TCombobox*Listbox.font', BODY)
        for name in ('White.TCheckbutton', 'White.TRadiobutton', 'BG.TRadiobutton'):
            base = BG if name == 'BG.TRadiobutton' else CARD
            st.configure(name, background=base, foreground=TEXT, font=BODY,
                         focuscolor=base)
            st.map(name, background=[('active', base)],
                   indicatorcolor=[('selected', PRIMARY), ('!selected', '#FFFFFF')])
        st.configure('Treeview', background=CARD, fieldbackground=CARD,
                     foreground=TEXT, rowheight=30, borderwidth=0, font=BODY)
        st.configure('Treeview.Heading', background=MUTED, foreground=SUB,
                     font=(FONT, 9, 'bold'), relief='flat', padding=(6, 7))
        st.map('Treeview', background=[('selected', '#DCE3FB')],
               foreground=[('selected', TEXT)])
        st.map('Treeview.Heading', background=[('active', '#EEF0F6')])
        st.configure('TProgressbar', background=ACCENT, troughcolor='#EEF0F6',
                     bordercolor='#EEF0F6', lightcolor=ACCENT, darkcolor=ACCENT,
                     thickness=6)
        for orient in ('Vertical', 'Horizontal'):
            st.configure('%s.TScrollbar' % orient, background='#D5D8E2',
                         troughcolor=BG, bordercolor=BG, arrowcolor=SUB,
                         lightcolor='#D5D8E2', darkcolor='#D5D8E2')
            st.map('%s.TScrollbar' % orient, background=[('active', ACCENT)])

    # ------------------------------------------------------------ 快捷键
    def _bind_shortcuts(self):
        self.bind('<Control-o>', lambda e: self.add_files())
        self.bind('<Control-O>', lambda e: self.add_folder())
        self.bind('<Control-Return>', lambda e: self.start())
        self.bind('<Control-l>', lambda e: self.clear_list())
        self.bind('<Control-comma>', lambda e: self._show_page('settings'))
        self.bind('<Escape>', lambda e: self.cancel())
        self.bind('<Control-Key-1>', lambda e: self._show_page('convert'))
        self.bind('<Control-Key-2>', lambda e: self._show_page('formats'))
        self.bind('<Control-Key-3>', lambda e: self._show_page('settings'))
        self.bind('<Control-Key-4>', lambda e: self._show_page('about'))

    # ---------------------------------------------------------------- 布局
    def _build_ui(self):
        self.header = tk.Canvas(self, height=self._hdr_h, bg=HDR_L,
                                highlightthickness=0)
        self.header.pack(fill='x')
        self.header.bind('<Configure>',
                         lambda e: self._schedule('hdr', self._paint_header))
        # 自绘标题栏: 拖动 / 双击最大化
        self.header.bind('<Button-1>', self._start_move, add='+')
        self.header.bind('<B1-Motion>', self._on_move, add='+')
        self.header.bind('<ButtonRelease-1>', self._stop_move, add='+')
        self.header.bind('<Double-Button-1>', self._header_dbl, add='+')

        self.body = tk.Frame(self, bg=BG)
        self.body.pack(fill='both', expand=True)
        self.catbar = tk.Frame(self.body, width=116, bg=CARD)
        self.catbar.pack(side='left', fill='y')
        self.catbar.pack_propagate(False)
        self._build_catbar()
        self.main = tk.Frame(self.body, bg=BG)
        self.main.pack(side='left', fill='both', expand=True)
        self._build_toolbar()
        self.content = tk.Frame(self.main, bg=BG)
        self.content.pack(fill='both', expand=True)
        self._page_built = {}
        self._page_builders = {}
        for key, builder in (('convert', self._page_convert),
                             ('formats', self._page_formats),
                             ('settings', self._page_settings),
                             ('about', self._page_about)):
            page = tk.Frame(self.content, bg=BG)
            self._pages[key] = page
            self._page_built[key] = False
            self._page_builders[key] = builder
        self._build_footer()

    def _ensure_page(self, key):
        """按需构建页面 (惰性): 主题切换/启动时只构建当前页, 其余首次访问时再建。"""
        if getattr(self, '_page_built', {}).get(key, True):
            return
        page = self._pages.get(key)
        builder = self._page_builders.get(key)
        if page is None or builder is None:
            return
        self._page_built[key] = True
        try:
            builder(page)
        except Exception:
            self._page_built[key] = False
            raise
        try:
            self._collect_cards()
        except Exception:
            pass

    def _hdr_create(self):
        """顶栏图元只创建一次, 重绘时原地更新 (避免 delete('all') 造成闪屏)。"""
        cv = self.header
        it = {}
        it['bg'] = cv.create_image(0, 0, anchor='nw', tags=('hdr_bg',))
        it['logo'] = cv.create_image(0, 0, anchor='w', tags=('hdr_logo',))
        cv.itemconfigure(it['logo'], state='hidden')
        it['brand'] = cv.create_text(0, 0, anchor='w', tags=('brand',))
        it['brand_sub'] = cv.create_text(0, 0, anchor='w', tags=('brand_sub',))
        cv.itemconfigure(it['brand'], state='hidden')
        cv.itemconfigure(it['brand_sub'], state='hidden')
        for key, label in (('convert', '转换'), ('formats', '格式'),
                           ('settings', '设置'), ('about', '关于')):
            it['nav_' + key] = cv.create_text(0, 0, text=label,
                                              tags=('nav_' + key,))
            cv.tag_bind('nav_' + key, '<Button-1>',
                        lambda e, k=key: self._show_page(k))
        it['ind'] = cv.create_line(0, 0, 0, 0, fill='#FFFFFF', width=2,
                                   capstyle='round', tags=('nav_ind',))
        self._wc_icon = {'winmin': 'winmin', 'winmax': 'winmax',
                         'winclose': 'winclose'}
        self._wc_items = {}
        for tag in ('winclose', 'winmax', 'winmin'):
            it[tag] = cv.create_image(0, 0, tags=(tag,))
            it[tag + '_txt'] = cv.create_text(0, 0, text='x', fill='#FFFFFF',
                                              font=(FONT, 10, 'bold'),
                                              tags=(tag + '_txt',))
            cv.itemconfigure(it[tag + '_txt'], state='hidden')
            self._wc_items[tag] = it[tag]
            cv.tag_bind(tag, '<Enter>',
                        lambda e, t=tag: self._wc_hover(t, True))
            cv.tag_bind(tag, '<Leave>',
                        lambda e, t=tag: self._wc_hover(t, False))
            cv.tag_bind(tag, '<Button-1>',
                        lambda e, t=tag: self._wc_click(t))
        self._hdr_items = it

    def _paint_header(self, _e=None, keep_ind=False):
        try:
            w = max(self.header.winfo_width(), 2)
        except Exception:
            return
        if getattr(self, '_hdr_items', None) is None:
            self._hdr_create()
        it = self._hdr_items
        cv = self.header
        h = self._hdr_h
        gp = _grad_photo(w, h, HDR_L, HDR_R)
        if gp is not None:
            self._hdr_ph = gp
            cv.itemconfigure(it['bg'], image=gp, state='normal')
            cv.delete('hdr_fb')
        else:
            cv.itemconfigure(it['bg'], state='hidden')
            cv.delete('hdr_fb')
            for y in range(0, h):
                cv.create_line(0, y, w, y, fill=_lerp(HDR_L, HDR_R, y / h),
                               tags=('hdr_fb',))

        order = [('convert', '转换'), ('formats', '格式'),
                 ('settings', '设置'), ('about', '关于')]
        fnt = _font(10, True)
        # 三档布局: 宽 / 中 / 窄
        mode = 'wide' if w >= 900 else ('mid' if w >= 700 else 'small')
        gap = 22 if mode == 'wide' else (16 if mode == 'mid' else 12)
        brand_size = 15 if mode == 'wide' else 13
        show_brand = mode != 'small'
        show_en = mode == 'wide'
        brand_end = 70 + _font(brand_size, True).measure(APP_NAME) + 16
        nav_total = sum(fnt.measure(lab) + gap for _k, lab in order)
        wc_size = int(max(38, min(46, round(h * 0.56))))
        wc_step = wc_size + 6
        ctl_w = wc_step * 3 + 14                    # 右侧窗口控制按钮区
        self._wc_size = wc_size
        if brand_end + nav_total + ctl_w + 16 > w:
            show_brand = False
        if not show_brand and 46 + nav_total + ctl_w + 16 > w and gap > 8:
            gap = 8
            nav_total = sum(fnt.measure(lab) + gap for _k, lab in order)

        logo = None
        if self._icon_img:
            try:
                px = 34 if mode == 'wide' else (30 if mode == 'mid' else 22)
                logo = self._logo_photo(px)
            except Exception:
                logo = None
        if logo is not None:
            self._header_logo = logo
            cv.itemconfigure(it['logo'], image=logo, state='normal')
            cv.coords(it['logo'], 20 if show_brand else 14, h / 2)
        else:
            cv.itemconfigure(it['logo'], state='hidden')
        if show_brand:
            tx = 70
            tf = _font(brand_size, True)
            sf = _font(8, False)
            th = max(tf.metrics('linespace'), 1)
            sh = max(sf.metrics('linespace'), 1) if show_en else 0
            gap2 = 4
            total = th + (gap2 + sh if show_en else 0)
            y0 = max(4.0, (h - total) / 2.0)
            cv.itemconfigure(it['brand'], text=APP_NAME, fill='#FFFFFF',
                             font=tf, state='normal')
            cv.coords(it['brand'], tx, y0 + th / 2.0)
            if show_en:
                cv.itemconfigure(it['brand_sub'],
                                 text='V%s' % __version__,
                                 fill='#EDE7FF', font=sf, state='normal')
                cv.coords(it['brand_sub'], tx, y0 + th + gap2 + sh / 2.0)
            else:
                cv.itemconfigure(it['brand_sub'], state='hidden')
        else:
            cv.itemconfigure(it['brand'], state='hidden')
            cv.itemconfigure(it['brand_sub'], state='hidden')

        # 右侧导航 (从右向左排布, 窄窗口自动收紧间距)
        self._nav_texts = {}
        self._nav_geo = {}
        cursor = w - 20 - ctl_w
        for key, label in reversed(order):
            width = fnt.measure(label) + gap
            cx = cursor - width / 2.0
            sel = getattr(self._nav[key], 'selected', False)
            cv.itemconfigure(it['nav_' + key],
                             fill='#FFFFFF' if sel else '#E9E3FF',
                             font=_font(10, sel), state='normal')
            cv.coords(it['nav_' + key], cx, h / 2)
            self._nav_texts[key] = cx
            self._nav_geo[key] = (cx, width / 2.0)
            cursor -= width + 2
        # 选中项指示条: 宽度变化后必须按"当前选中项"重新定位。
        # 否则 _ind_geo 仍是旧宽度下的坐标, 缩放后下划线会停在最左侧。
        if not keep_ind:
            for k, _lab in order:
                if getattr(self._nav[k], 'selected', False):
                    self._ind_geo = self._nav_geo[k]
                    break
        elif self._ind_geo is None:
            for k, _lab in order:
                if getattr(self._nav[k], 'selected', False):
                    self._ind_geo = self._nav_geo[k]
                    break
        if self._ind_geo is not None:
            cx, half = self._ind_geo
            cv.coords(it['ind'], cx - half + 4, h - 12, cx + half - 4, h - 12)
            cv.itemconfigure(it['ind'], state='normal')
        else:
            cv.itemconfigure(it['ind'], state='hidden')

        # 窗口控制按钮 (自绘标题栏: 最小化 / 最大化 / 关闭)
        bx = w - 14
        for tag in ('winclose', 'winmax', 'winmin'):
            cx = bx - wc_size / 2.0
            ph = _wc_button_photo(self._wc_icon[tag], False, wc_size)
            if ph is not None:
                cv.itemconfigure(it[tag], image=ph, state='normal')
                cv.coords(it[tag], cx, h / 2.0)
                cv.itemconfigure(it[tag + '_txt'], state='hidden')
            else:
                cv.itemconfigure(it[tag], state='hidden')
                cv.itemconfigure(it[tag + '_txt'], state='normal')
                cv.coords(it[tag + '_txt'], cx, h / 2.0)
            bx -= wc_step

    # ---- 左侧分类栏 (音频 / 视频 / 图片 / B站) ----
    def _build_catbar(self):
        bar = self.catbar
        for w in list(bar.winfo_children()):
            w.destroy()
        self._cat_items = {}
        tk.Frame(bar, bg=CARD_BORDER, width=1).pack(side='right', fill='y')
        tk.Label(bar, text='分类', bg=CARD, fg=SUB,
                 font=_font(9, True)).pack(anchor='w', padx=12, pady=(12, 4))
        for key, _icon, label in CATEGORIES:
            cv = tk.Canvas(bar, height=40, bg=CARD, highlightthickness=0,
                           bd=0, cursor='hand2')
            cv.pack(fill='x', padx=6, pady=2)
            it = {
                'bg': cv.create_image(0, 0, anchor='nw', state='hidden'),
                'bgfb': cv.create_rectangle(0, 0, 0, 0, fill=CARD,
                                            outline='', state='hidden'),
                'icon': cv.create_image(0, 0, anchor='w', state='hidden'),
                'text': cv.create_text(0, 0, anchor='w', text=label,
                                       fill=TEXT, font=_font(10)),
            }
            cv.bind('<Configure>', lambda e, k=key: self._paint_cat_row(k))
            cv.bind('<Button-1>', lambda e, k=key: self._set_category(k))
            self._cat_items[key] = (cv, it)
        self._refresh_catbar()

    def _paint_cat_row(self, key):
        ent = getattr(self, '_cat_items', {}).get(key)
        if not ent:
            return
        cv, it = ent
        try:
            w = max(int(cv.winfo_width()), 60)
        except Exception:
            return
        sel = getattr(self.settings, 'category', 'audio') == key
        h, pad = 40, 4
        if sel:
            fill = _blend_hex(PRIMARY, '#FFFFFF', 0.86)
            border = _blend_hex(PRIMARY, '#FFFFFF', 0.55)
            fg, icon_fg = PRIMARY_DK, PRIMARY
        else:
            fill = border = CARD
            fg, icon_fg = TEXT, SUB
        ph = _rrect_photo(w - 2 * pad, h - 8, 9, fill, border, 1 if sel else 0)
        if ph is not None:
            cv.itemconfigure(it['bg'], image=ph, state='normal')
            cv.coords(it['bg'], pad, 4)
            cv.itemconfigure(it['bgfb'], state='hidden')
        else:
            cv.itemconfigure(it['bg'], state='hidden')
            cv.itemconfigure(it['bgfb'], fill=fill, state='normal')
            cv.coords(it['bgfb'], pad, 4, w - pad, h - 4)
        icon = _icon_photo(key, icon_fg, 16)
        if icon is not None:
            cv.itemconfigure(it['icon'], image=icon, state='normal')
        else:
            cv.itemconfigure(it['icon'], state='hidden')
        cv.coords(it['icon'], pad + 12, h / 2.0)
        cv.itemconfigure(it['text'], fill=fg, font=_font(10, sel))
        cv.coords(it['text'], pad + 34, h / 2.0)

    def _refresh_catbar(self):
        for key in getattr(self, '_cat_items', {}):
            try:
                self._paint_cat_row(key)
            except Exception:
                pass

    def _set_category(self, cat):
        if cat not in CAT_LABEL:
            return
        # 先把当前面板的输入(输出目录/比特率等)写回设置再重建,
        # 否则重建会用旧设置初始化输入框, 丢失刚填写的输出目录。
        # 注意必须在更新 category 之前同步, 才能按旧分类读对变量。
        try:
            self._sync_settings_from_ui()
        except Exception:
            pass
        self.settings.category = cat
        # 重建右侧选项面板
        try:
            body = getattr(self, '_opt_body', None)
            if body is not None and body.winfo_exists():
                for w in list(body.winfo_children()):
                    w.destroy()
                self._build_options(body)
        except Exception:
            pass
        # 格式页标记未构建 (下次进入时按新分类重建)
        fp = self._pages.get('formats')
        if fp is not None and self._page_built.get('formats'):
            try:
                for w in list(fp.winfo_children()):
                    w.destroy()
            except Exception:
                pass
        self._page_built['formats'] = False
        if self._page == 'formats':
            self._ensure_page('formats')
        self._refresh_catbar()
        try:
            self._save_settings()
        except Exception:
            pass
        self.log('切换分类: %s' % CAT_LABEL[cat])

    def _build_toolbar(self):
        bar = tk.Frame(self.main, bg=BG)
        bar.pack(fill='x', padx=LG, pady=(SM, SM))
        bar.columnconfigure(0, weight=1)
        self._tb_bar = bar
        self._tb_state = None
        left = tk.Frame(bar, bg=BG)
        left.grid(row=0, column=0, sticky='w')
        self._tb_left = left
        self._tb_add = PillButton(left, '添加文件', self.add_files, icon='add',
                                  kind='primary')
        self._tb_add.pack(side='left')
        self._tb_folder = PillButton(left, '添加文件夹', self.add_folder,
                                     icon='folder', kind='secondary')
        self._tb_folder.pack(side='left', padx=SM)
        self._tb_clear = PillButton(left, '清空列表', self.clear_list,
                                    icon='clear', kind='white')
        self._tb_clear.pack(side='left')
        self._tb_remove = tk.Button(left, text='移除选中', command=self.remove_selected,
                                    bg=BG, fg=SUB, activebackground=BG,
                                    activeforeground=PRIMARY, relief='flat', bd=0,
                                    cursor='hand2', font=SMALL)
        self._tb_remove.pack(side='left', padx=(12, 0))
        self._accent_buttons.append(self._tb_remove)
        self.lbl_count = tk.Label(left, text='共 0 个文件', bg=BG, fg=SUB,
                                  font=SMALL)
        self.lbl_count.pack(side='left', padx=(12, 0))
        right = tk.Frame(bar, bg=BG)
        right.grid(row=0, column=1, sticky='e')
        self._tb_right = right
        self.btn_cancel = PillButton(right, '停止转换', self.cancel, icon='stop',
                                     kind='white', disabled=True)
        self.btn_cancel.pack(side='left', padx=(0, SM))
        self.btn_start = PillButton(right, '开始转换', self.start, icon='play',
                                    kind='primary')
        self.btn_start.pack(side='left')
        bar.bind('<Configure>',
                 lambda e: self._schedule('tb', self._reflow_toolbar))

    def _reflow_toolbar(self, e=None):
        """窄窗口时依次隐藏计数、隐藏「移除选中」、最后把操作按钮换到第二行。"""
        try:
            w = e.width if e is not None else self._tb_bar.winfo_width()
        except Exception:
            return
        if w < 2:
            return
        req = getattr(self, '_tb_req', None)
        if req is None:
            req = self._tb_req = {
                'add': self._tb_add.winfo_reqwidth(),
                'fold': self._tb_folder.winfo_reqwidth(),
                'clear': self._tb_clear.winfo_reqwidth(),
                'rem': self._tb_remove.winfo_reqwidth(),
                'right': self._tb_right.winfo_reqwidth(),
            }
        add_r = req['add']
        fold_r = req['fold']
        clear_r = req['clear']
        rem_r = req['rem']
        cnt_r = self.lbl_count.winfo_reqwidth()
        right_r = req['right']
        base = add_r + fold_r + clear_r + 2 * SM + MD

        if base + rem_r + cnt_r + 24 + right_r <= w:
            state = (True, True, False)
        elif base + rem_r + 24 + right_r <= w:
            state = (True, False, False)
        elif base + 12 + right_r <= w:
            state = (False, False, False)
        else:
            state = (False, False, True)
        if state == self._tb_state:
            return
        self._tb_state = state
        show_rem, show_cnt, two_rows = state
        for wdg in (self._tb_add, self._tb_folder, self._tb_clear,
                    self._tb_remove, self.lbl_count):
            wdg.pack_forget()
        self._tb_add.pack(side='left')
        self._tb_folder.pack(side='left', padx=SM)
        self._tb_clear.pack(side='left')
        if show_rem:
            self._tb_remove.pack(side='left', padx=(12, 0))
        if show_cnt:
            self.lbl_count.pack(side='left', padx=(12, 0))
        if two_rows:
            self._tb_right.grid_configure(row=1, column=0, columnspan=2,
                                          sticky='e', pady=(SM, 0))
        else:
            self._tb_right.grid_configure(row=0, column=1, columnspan=1,
                                          sticky='e', pady=0)

    def _build_footer(self):
        foot = tk.Frame(self, bg='#FFFFFF')
        foot.pack(fill='x', side='bottom')
        tk.Frame(foot, bg='#EDEFF5', height=1).pack(fill='x')
        inner = tk.Frame(foot, bg='#FFFFFF')
        inner.pack(fill='x', padx=LG, pady=7)
        inner.columnconfigure(1, weight=0)
        inner.columnconfigure(2, weight=1)
        self._foot_inner = inner
        self.var_status = tk.StringVar(value='就绪')
        tk.Label(inner, textvariable=self.var_status, bg='#FFFFFF', fg=SUB,
                 font=SMALL).grid(row=0, column=0, sticky='w')
        self.progress = ttk.Progressbar(inner, maximum=100, length=220)
        self.progress.grid(row=0, column=1, sticky='w', padx=12)
        self._foot_ver = tk.Label(inner, text='V%s' % __version__, bg='#FFFFFF',
                                  fg='#A9AEBD', font=SMALL)
        self._foot_ver.grid(row=0, column=3, sticky='e')
        self._foot_links = tk.Frame(inner, bg='#FFFFFF')
        self._foot_links.grid(row=0, column=2, sticky='e', padx=(0, 14))
        for key, label in (('about', '关于'), ('settings', '设置'),
                           ('formats', '格式')):
            b = tk.Button(self._foot_links, text=label,
                          command=lambda k=key: self._show_page(k),
                          bg='#FFFFFF', fg=SUB, activebackground='#FFFFFF',
                          activeforeground=PRIMARY, relief='flat', bd=0,
                          cursor='hand2', font=SMALL)
            b.pack(side='right', padx=(0, 14))
            self._accent_buttons.append(b)
        inner.bind('<Configure>',
                   lambda e: self._schedule('ft', self._reflow_footer))

    def _reflow_footer(self, e=None):
        """底栏自适应: 窄窗口隐藏次要链接/版本号, 并缩短进度条。"""
        try:
            w = e.width if e is not None else self._foot_inner.winfo_width()
        except Exception:
            return
        if w < 2:
            return
        if w >= 760:
            state = (220, True, True)
        elif w >= 560:
            state = (140, True, False)
        else:
            state = (90, False, False)
        if state == getattr(self, '_ft_state', None):
            return
        self._ft_state = state
        length, links, ver = state
        self.progress.configure(length=length)
        if links:
            self._foot_links.grid()
        else:
            self._foot_links.grid_remove()
        if ver:
            self._foot_ver.grid()
        else:
            self._foot_ver.grid_remove()

    def _show_page(self, key, animate=True):
        if key not in self._pages:
            return
        if key != self._page:
            self._ensure_page(key)
        if key == self._page:
            self._paint_header()
            return
        old_key = self._page
        self._page = key
        for k in self._nav:
            self._nav[k].set_selected(k == key)
        new_page = self._pages[key]
        old_page = self._pages.get(old_key) if old_key else None

        old_geo = self._ind_geo
        self._ind_geo = old_geo or self._nav_geo.get(key)
        # keep_ind: 滑动动画需要保留起点, 此处不按新宽度立即重算
        self._paint_header(keep_ind=True)
        target_geo = self._nav_geo.get(key)
        if old_geo is not None and target_geo is not None and self._anim_enabled:
            self._animate_indicator(old_geo, target_geo)
        elif target_geo is not None:
            self._ind_geo = target_geo
            self._move_indicator(target_geo)

        if old_page is None or not animate or not self._anim_enabled:
            for k, page in self._pages.items():
                if k == key:
                    page.place(x=0, y=0, relwidth=1, relheight=1)
                else:
                    page.place_forget()
            return

        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        for k, page in self._pages.items():
            if k not in (key, old_key):
                page.place_forget()
        width = max(self.content.winfo_width(), 1)
        old_page.place(x=0, y=0, relwidth=1, relheight=1)
        new_page.place(x=width, y=0, relwidth=1, relheight=1)
        self._animating = True
        steps = 14

        def step(i):
            t = min(1.0, i / float(steps))
            e = 1 - (1 - t) ** 3                      # ease-out cubic
            try:
                new_page.place_configure(x=int(width * (1 - e)))
                old_page.place_configure(x=int(-width * e))
            except Exception:
                pass
            if i < steps:
                self._anim_job = self.after(15, step, i + 1)
            else:
                try:
                    old_page.place_forget()
                    new_page.place(x=0)
                except Exception:
                    pass
                self._anim_job = None
                self._animating = False

        self._anim_job = self.after(15, step, 1)

    def _move_indicator(self, geo):
        try:
            cx, half = geo
            self.header.coords('nav_ind', cx - half + 4, self._hdr_h - 12,
                           cx + half - 4, self._hdr_h - 12)
        except Exception:
            pass

    def _animate_indicator(self, old_geo, new_geo):
        if self._ind_job is not None:
            try:
                self.after_cancel(self._ind_job)
            except Exception:
                pass
            self._ind_job = None
        cx0, h0 = old_geo
        cx1, h1 = new_geo
        steps = 10

        def step(i):
            t = min(1.0, i / float(steps))
            e = 1 - (1 - t) ** 3
            cx = cx0 + (cx1 - cx0) * e
            half = h0 + (h1 - h0) * e
            self._ind_geo = (cx, half)
            self._move_indicator(self._ind_geo)
            if i < steps:
                self._ind_job = self.after(16, step, i + 1)
            else:
                self._ind_geo = new_geo
                self._move_indicator(new_geo)
                self._ind_job = None

        self._ind_job = self.after(16, step, 1)

    # ------------------------------------------------------------ 标题栏/主题
    def _install_borderless(self):
        """去掉原生标题栏 (保留缩放边框), 让渐变顶栏与窗口顶部融为一体。"""
        self._borderless = False
        try:
            import ctypes
            user32 = ctypes.windll.user32
            user32.GetAncestor.restype = ctypes.c_void_p
            user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            hwnd = user32.GetAncestor(self.winfo_id(), 2) or self.winfo_id()
            GWL_STYLE = -16
            WS_CAPTION = 0x00C00000
            WS_CLIPCHILDREN = 0x02000000
            user32.GetWindowLongPtrW.restype = ctypes.c_longlong
            user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.SetWindowLongPtrW.restype = ctypes.c_longlong
            user32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                                 ctypes.c_longlong]
            style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
            # 去标题栏 + 裁剪子控件绘制 (最大化时减少重绘闪烁)
            new = (style & ~WS_CAPTION) | WS_CLIPCHILDREN
            if new != style:
                user32.SetWindowLongPtrW(hwnd, GWL_STYLE, new)
                SWP_NOSIZE, SWP_NOMOVE, SWP_NOZORDER = 0x0001, 0x0002, 0x0004
                SWP_NOACTIVATE, SWP_FRAMECHANGED = 0x0010, 0x0020
                user32.SetWindowPos(
                    hwnd, None, 0, 0, 0, 0,
                    SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER |
                    SWP_NOACTIVATE | SWP_FRAMECHANGED)
            # 窗口类背景刷 = 主题底色: 最大化过渡中尚未绘制的区域呈浅色而非黑色
            try:
                gdi = ctypes.windll.gdi32
                gdi.CreateSolidBrush.restype = ctypes.c_void_p
                gdi.CreateSolidBrush.argtypes = [ctypes.c_uint]
                rr = int(BG[1:3], 16)
                gg = int(BG[3:5], 16)
                bb = int(BG[5:7], 16)
                brush = gdi.CreateSolidBrush(rr | (gg << 8) | (bb << 16))
                user32.SetClassLongPtrW.restype = ctypes.c_void_p
                user32.SetClassLongPtrW.argtypes = [ctypes.c_void_p,
                                                    ctypes.c_int,
                                                    ctypes.c_void_p]
                user32.SetClassLongPtrW(hwnd, -10, brush)  # GCLP_HBRBACKGROUND
                self._bg_brush = brush                      # 保持引用不释放
            except Exception:
                pass
            self._borderless = True
        except Exception:
            self._borderless = False

    # ------------------------------------------------------ 尺寸骤变防闪
    def _on_root_resize(self, e):
        """拖动缩放: 实时自适应 (每个空闲周期重排一次), 松手后再整屏精修。"""
        if getattr(self, '_in_repaint', False):
            return
        if (e.width, e.height) == getattr(self, '_last_root_size', None):
            return
        self._last_root_size = (e.width, e.height)
        self._resizing = True
        self._schedule('rz', self._live_reflow)
        job = getattr(self, '_resize_end_job', None)
        if job:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._resize_end_job = self.after(90, self._end_resize)

    def _live_reflow(self):
        """拖动期间的逐帧自适应: 画布图元每帧跟随, 控件重排限频 ~40fps 防掉帧。"""
        if getattr(self, '_in_repaint', False):
            return
        now = time.monotonic()
        if now - getattr(self, '_last_heavy', 0.0) >= 0.024:
            self._last_heavy = now
            for fn in (self._reflow_toolbar, self._reflow_footer,
                       self._reflow_convert):
                try:
                    fn()
                except Exception:
                    pass
            try:
                self._adapt_tree_columns()
            except Exception:
                pass
        if getattr(self, '_hdr_items', None) is not None:
            try:
                self._paint_header()
            except Exception:
                pass
        if getattr(self, '_empty_items', None) is not None and \
                self.empty_canvas.winfo_ismapped():
            try:
                self._paint_empty()
            except Exception:
                pass
        for card in self._all_cards():
            try:
                card._redraw()
            except Exception:
                pass

    def _end_resize(self):
        """拖动结束: 整屏精修一次, 消除任何残留错位。"""
        self._resize_end_job = None
        self._resizing = False
        self._pending_rz.clear()
        self._tree_w_bucket = None
        self._force_repaint()

    def _force_repaint(self):
        """尺寸跳变 (最大化/还原/全屏) 后整屏重绘, 消除过渡残影。"""
        self._repaint_job = None
        if getattr(self, '_in_repaint', False):
            return
        self._in_repaint = True
        try:
            if getattr(self, '_hdr_items', None) is not None:
                self._paint_header()
            page = self._pages.get(getattr(self, '_page', 'convert'))
            if page is not None:
                page.place(x=0, y=0, relwidth=1, relheight=1)
            if getattr(self, '_empty_items', None) is not None and \
                    self.empty_canvas.winfo_ismapped():
                self._paint_empty()
            for card in self._all_cards():
                try:
                    card._redraw()
                except Exception:
                    pass
            self.update_idletasks()
            for fn in (self._reflow_toolbar, self._reflow_footer,
                       self._reflow_convert, self._adapt_tree_columns):
                try:
                    fn()
                except Exception:
                    pass
        finally:
            self._in_repaint = False

    def _all_cards(self):
        """卡片注册表 (避免每次遍历整棵控件树)。"""
        out = []
        for c in list(getattr(self, '_cards', [])):
            try:
                if c.winfo_exists():
                    out.append(c)
            except Exception:
                pass
        return out

    def _collect_cards(self):
        """构建/重建界面后一次性收集圆角卡片, 供重绘使用。"""
        out = []
        stack = [self]
        while stack:
            w = stack.pop()
            try:
                kids = w.winfo_children()
            except Exception:
                continue
            for c in kids:
                if isinstance(c, RoundedCard):
                    out.append(c)
                stack.append(c)
        self._cards = out

    def _recolor_live(self):
        """主题切换时原地给现有控件换色 (不销毁/重建 → 无整窗闪屏刷新)。"""
        try:
            self._build_style()
        except Exception:
            pass
        pills, cbs = [], []
        stack = [self]
        while stack:
            w = stack.pop()
            try:
                kids = w.winfo_children()
            except Exception:
                continue
            for c in kids:
                if isinstance(c, PillButton):
                    pills.append(c)
                elif isinstance(c, (CheckBox, RadioBox)):
                    cbs.append(c)
                stack.append(c)
        for b in pills:
            try:
                b.refresh_theme()
            except Exception:
                pass
        for c in cbs:
            try:
                c._draw()
            except Exception:
                pass
        for b in getattr(self, '_accent_buttons', ()):
            try:
                b.configure(activeforeground=PRIMARY)
            except Exception:
                pass
        for lb in getattr(self, '_accent_labels', ()):
            try:
                lb.configure(fg=PRIMARY)
            except Exception:
                pass
        try:
            self.tree.tag_configure('run', foreground=PRIMARY)
        except Exception:
            pass
        try:
            self._paint_header()
        except Exception:
            pass
        try:
            self._refresh_catbar()
        except Exception:
            pass

    def _style_titlebar(self):
        """窗口边框/圆角跟随主题, 让边框与顶栏同色 (不再出现分隔线)。"""
        try:
            import ctypes

            user32 = ctypes.windll.user32
            user32.GetAncestor.restype = ctypes.c_void_p
            user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            hwnd = user32.GetAncestor(self.winfo_id(), 2) or self.winfo_id()
            dwm = ctypes.windll.dwmapi
            dwm.DwmSetWindowAttribute.argtypes = [
                ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]

            def cref(h):
                h = h.lstrip('#')
                return int(h[0:2], 16) | (int(h[2:4], 16) << 8) | \
                    (int(h[4:6], 16) << 16)

            # 33: 圆角偏好 (2=圆角) | 34: 边框色 | 35: 标题栏色 | 36: 文字色
            for attr, color in ((33, 2), (34, HDR_L), (35, HDR_L),
                                (36, '#FFFFFF')):
                v = ctypes.c_int(color if attr == 33 else cref(color))
                dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v),
                                          ctypes.sizeof(v))
        except Exception:
            pass

    # ------------------------------------------------------ 自绘标题栏行为
    def _start_move(self, e):
        """把拖动交给 Windows 原生标题栏拖拽循环。

        无边框窗口上用 geometry() 逐帧移窗, Tk 事件节流会让窗口和内容
        脱节、留下残影; 发送 WM_NCLBUTTONDOWN(HTCAPTION) 后由系统平滑
        拖动, 同时保留贴靠、最大化后拖出还原等原生行为。
        """
        self._drag = None
        cur = self.header.find_withtag('current')
        if cur:
            for t in self.header.gettags(cur[0]):
                if t.startswith('win') or t.startswith('nav_'):
                    return
        try:
            import ctypes
            user32 = ctypes.windll.user32
            user32.GetAncestor.restype = ctypes.c_void_p
            user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            hwnd = user32.GetAncestor(self.winfo_id(), 2) or self.winfo_id()
            user32.ReleaseCapture()
            user32.PostMessageW.restype = ctypes.c_int
            user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                            ctypes.c_void_p, ctypes.c_void_p]
            # WM_NCLBUTTONDOWN = 0x00A1, HTCAPTION = 2
            # 必须用 PostMessage(入队)而非 SendMessage: SendMessage 会在当前
            # Tk 回调内部同步进入系统移动消息循环, 重入 Tcl 解释器导致闪退
            # (0xC0000409)。入队后由顶层消息泵进入移动循环, 不重入。
            user32.PostMessageW(hwnd, 0x00A1, ctypes.c_void_p(2), None)
        except Exception:
            pass

    def _on_move(self, e):
        # 拖动已交由系统移动循环处理, 这里不再逐帧改 geometry
        return

    def _stop_move(self, _e=None):
        self._drag = None

    def _header_dbl(self, _e=None):
        cur = self.header.find_withtag('current')
        if cur:
            for t in self.header.gettags(cur[0]):
                if t.startswith('win') or t.startswith('nav_'):
                    return
        self._toggle_max()

    def _toggle_max(self):
        try:
            self.state('normal' if self.state() == 'zoomed' else 'zoomed')
        except Exception:
            pass
        # 状态切换后立即补一次整屏重绘 (避免最大化过渡残影/闪屏)
        self.after(16, self._force_repaint)
        self.after(160, self._force_repaint)

    def _wc_hover(self, tag, on):
        item = getattr(self, '_wc_items', {}).get(tag)
        if item is None:
            return
        ph = _wc_button_photo(self._wc_icon.get(tag, 'winmax'), on,
                              getattr(self, '_wc_size', 38))
        if ph is not None:
            self.header.itemconfigure(item, image=ph)

    def _wc_click(self, tag):
        if tag == 'winclose':
            self._on_close()
        elif tag == 'winmin':
            self.iconify()
        elif tag == 'winmax':
            self._toggle_max()

    def _on_theme_change(self, disp):
        key = DISP_THEME.get(disp, 'violet')
        old = getattr(self.settings, 'theme', 'violet')
        if key == old:
            return
        if self.worker is not None and self.worker.is_alive():
            try:
                messagebox.showwarning('正在转换', '请等待当前转换结束后再切换主题。')
            except Exception:
                pass
            # 还原下拉框显示, 避免与实际主题不一致
            try:
                self.set_vars['theme'].set(THEME_DISP.get(old, '紫罗兰'))
            except Exception:
                pass
            return
        self.settings.theme = key
        try:
            self._sync_settings_from_ui()
        except Exception:
            pass
        self._save_settings()
        self._animate_theme(old, key)

    def _animate_theme(self, old, new):
        """主题切换: 顶栏/边框/强调色逐帧渐变, 全程原地换色, 不重建界面。

        旧实现切换主题时销毁并重建全部控件 → 整窗白闪一下; 现在所有控件
        保留, 只按插值色原地重绘, 过渡平滑无闪屏。
        """
        job = getattr(self, '_theme_job', None)
        if job is not None:
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._theme_job = None
        # 预热两套渐变图, 避免首帧生成造成停顿
        try:
            w = max(2, self.header.winfo_width())
            h = max(2, int(getattr(self, '_hdr_h', 64)))
            _grad_photo(w, h, THEMES[old]['hdr_l'], THEMES[old]['hdr_r'])
            _grad_photo(w, h, THEMES[new]['hdr_l'], THEMES[new]['hdr_r'])
        except Exception:
            pass

        steps = 14

        def frame(i):
            t = i / float(steps)
            ease = 1.0 - (1.0 - t) ** 3          # ease-out cubic
            apply_theme_blend(old, new, ease)
            try:
                self._recolor_live()
                self._style_titlebar()
            except Exception:
                pass
            if i < steps:
                self._theme_job = self.after(16, frame, i + 1)
            else:
                self._theme_job = None
                apply_theme(new)
                try:
                    self._recolor_live()
                    self._style_titlebar()
                except Exception:
                    pass

        frame(0)

    def _on_anim_change(self):
        self.settings.animations = bool(self.var_anim.get())
        self._anim_enabled = self.settings.animations
        try:
            self._sync_settings_from_ui()
        except Exception:
            pass
        self._save_settings()

    def _rebuild_ui(self):
        """按当前主题重建界面 (保留文件列表与日志)。"""
        if self.worker is not None and self.worker.is_alive():
            try:
                messagebox.showwarning('正在转换', '请等待当前转换结束后再切换主题。')
            except Exception:
                pass
            return
        page = self._page or 'convert'
        items = []
        try:
            for iid in self.tree.get_children():
                items.append((self.tree.item(iid, 'values'),
                              self.tree.item(iid, 'tags')))
        except Exception:
            pass
        log_text = ''
        try:
            log_text = self.log_text.get('1.0', 'end').strip()
        except Exception:
            pass
        self._sync_settings_from_ui()
        self._save_settings()
        apply_theme(self.settings.theme)
        self._anim_enabled = bool(self.settings.animations)
        for w in list(self.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass
        self._pages = {}
        self._nav_texts = {}
        self._nav_geo = {}
        self._ind_geo = None
        self._page = None
        self._anim_job = None
        self._ind_job = None
        for job in list(self._rz_jobs.values()):
            try:
                self.after_cancel(job)
            except Exception:
                pass
        self._rz_jobs = {}
        self._animating = False
        self._hdr_items = None
        self._repaint_job = None
        self._in_repaint = False
        if getattr(self, '_theme_job', None) is not None:
            try:
                self.after_cancel(self._theme_job)
            except Exception:
                pass
        self._theme_job = None
        self._last_root_size = None
        self._resizing = False
        self._pending_rz = {}
        self._resize_end_job = None
        self._cards = []
        self.configure(bg=BG)
        self._build_style()
        self._build_ui()
        self._ensure_page('convert')
        self._collect_cards()
        for values, tags in items:
            try:
                self.tree.insert('', 'end', values=values, tags=tags)
            except Exception:
                pass
        if log_text:
            try:
                self.log_text.configure(state='normal')
                self.log_text.insert('end', log_text + '\n')
                self.log_text.configure(state='disabled')
                self.log_text.see('end')
            except Exception:
                pass
        self._show_page(page, animate=False)
        self._show_empty(not items)
        self._update_count()
        # 不做同步 update_idletasks (会阻塞 ~150ms): 让几何布局在下一轮空闲
        # 时自然完成, Configure 回调会把顶栏/空状态/列宽刷新到正确尺寸。
        self._style_titlebar()
        self.after_idle(self._post_rebuild)

    def _post_rebuild(self):
        """重建后的一次轻量校正 (空闲时执行, 不阻塞主题切换动画)。"""
        try:
            self._paint_header()
            self._paint_empty()
            self._adapt_tree_columns()
            for c in list(getattr(self, '_cards', ())):
                try:
                    c._redraw()
                except Exception:
                    pass
        except Exception:
            pass

    # ------------------------------------------------------------ 转换页
    def _page_convert(self, page):
        body = tk.Frame(page, bg=BG)
        body.pack(fill='both', expand=True, padx=LG, pady=(0, SM))
        self._convert_body = body

        # 右侧选项面板 (宽度随窗口自适应: 268 ~ 320)
        right_wrap = tk.Frame(body, bg=BG, width=320)
        right_wrap.pack(side='right', fill='y', padx=(MD, 0))
        right_wrap.pack_propagate(False)
        self._opt_panel = right_wrap
        rcard, rbody = card(right_wrap)
        rcard.pack(fill='both', expand=True)
        self._opt_body = rbody
        self._build_options(rbody)

        # 左侧拖拽区 / 文件列表
        lcard, lbody = card(body)
        lcard.pack(side='left', fill='both', expand=True)
        self._lcard = lcard
        self.drop_holder = tk.Frame(lbody, bg=CARD)
        self.drop_holder.pack(fill='both', expand=True)
        self.empty_canvas = tk.Canvas(self.drop_holder, bg=CARD,
                                      highlightthickness=0)
        self.empty_canvas.pack(fill='both', expand=True)
        self.empty_canvas.bind('<Configure>',
                               lambda e: self._schedule('empty', self._paint_empty))
        self.empty_canvas.bind('<Button-1>', self._empty_click)
        self._build_list(self.drop_holder)
        body.bind('<Configure>',
                  lambda e: self._schedule('cv', self._reflow_convert))

    def _reflow_convert(self, e=None):
        """转换页自适应: 选项面板宽度、日志区高度随窗口尺寸变化。"""
        try:
            w = e.width if e is not None else self._convert_body.winfo_width()
            h = e.height if e is not None else self._convert_body.winfo_height()
        except Exception:
            return
        if w < 2:
            return
        if w >= 1040:
            pw = 320
        elif w >= 920:
            pw = 292
        else:
            pw = 268
        try:
            if int(self._opt_panel.cget('width')) != pw:
                self._opt_panel.configure(width=pw)
        except Exception:
            pass
        # 矮窗口把日志区压缩到 2~3 行, 给列表留出空间
        try:
            lh = 4 if h >= 560 else (3 if h >= 470 else 2)
            if int(self.log_text.cget('height')) != lh:
                self.log_text.configure(height=lh)
        except Exception:
            pass

    def _paint_empty(self):
        cv = self.empty_canvas
        if getattr(self, '_empty_items', None) is None:
            self._empty_items = {
                'border': cv.create_rectangle(0, 0, 0, 0, outline=DROP_BORDER,
                                              dash=(6, 4), width=1),
                'img': cv.create_image(0, 0, anchor='nw'),
                't1': cv.create_text(0, 0, fill='#6B7086', font=(FONT, 14)),
                't2': cv.create_text(0, 0, fill='#A0A5B6', font=(FONT, 10),
                                     tags=('help',)),
            }
        it = self._empty_items
        w = max(cv.winfo_width(), 60)
        h = max(cv.winfo_height(), 60)
        cx = w / 2.0
        cy = h / 2.0 - 26
        scale = min(1.0, max(0.45, (min(w, h) - 90) / 320.0))
        cv.coords(it['border'], 14, 14, w - 14, h - 14)
        ph, a = _empty_art_photo(scale)
        if ph is not None:
            self._empty_ph = ph
            cv.itemconfigure(it['img'], image=ph, state='normal')
            cv.coords(it['img'], cx - a * 0.45, cy - a * 0.45)
            cv.delete('empty_fb')
        else:
            cv.itemconfigure(it['img'], state='hidden')
            cv.delete('empty_fb')
            r0 = 80 * scale
            cv.create_oval(cx - r0, cy - r0, cx + r0, cy + r0,
                           fill='#F3F0FF', outline='', tags=('empty_fb',))
            for i in range(26):
                r = (74 - i * 2) * scale
                t = i / 26.0
                cv.create_oval(cx - r, cy - r, cx + r, cy + r,
                               fill=_lerp('#E7E2FF', '#FBFAFF', t), outline='',
                               tags=('empty_fb',))
        if h >= 300:
            cv.itemconfigure(it['t1'], text='点击添加文件或拖拽文件到此处',
                             font=(FONT, 14), state='normal')
            cv.coords(it['t1'], cx, cy + 108 * scale)
            cv.itemconfigure(it['t2'], text='无法导入? 查看帮助',
                             font=(FONT, 10), state='normal')
            cv.coords(it['t2'], cx, cy + 140 * scale)
        elif h >= 200:
            cv.itemconfigure(it['t1'], text='点击添加文件或拖拽文件到此处',
                             font=(FONT, 12), state='normal')
            cv.coords(it['t1'], cx, cy + 104 * scale)
            cv.itemconfigure(it['t2'], state='hidden')
        else:
            cv.itemconfigure(it['t1'], state='hidden')
            cv.itemconfigure(it['t2'], state='hidden')

    def _empty_click(self, e):
        cur = self.empty_canvas.find_withtag('current')
        tags = self.empty_canvas.gettags(cur[0]) if cur else ()
        if 'help' in tags:
            self._show_page('about')
        else:
            self.add_files()

    def _show_empty(self, show):
        if show:
            self.list_frame.pack_forget()
            self.empty_canvas.pack(fill='both', expand=True)
            self.after_idle(self._paint_empty)
        else:
            self.empty_canvas.pack_forget()
            self.list_frame.pack(fill='both', expand=True)

    def _build_options(self, rbody):
        # 清理旧分类变量, 防止跨分类残留读取
        for name in ('var_fmt', 'var_fmt_box', 'var_br', 'var_br_box',
                     'var_sr', 'var_sr_box', 'var_out', 'var_copy',
                     'var_vfmt', 'var_vfmt_box', 'var_vq', 'var_vq_box',
                     'var_ifmt', 'var_ifmt_box', 'var_iq', 'var_iq_box',
                     'var_bmode', 'var_bmode_box', 'var_bili_input'):
            if hasattr(self, name):
                try:
                    delattr(self, name)
                except Exception:
                    pass
        cat = getattr(self.settings, 'category', 'audio')
        if cat == 'video':
            return self._build_options_video(rbody)
        if cat == 'image':
            return self._build_options_image(rbody)
        if cat == 'bili':
            return self._build_options_bili(rbody)
        return self._build_options_audio(rbody)

    def _opt_lbl(self, parent, text, tip=None):
        fr = tk.Frame(parent, bg=CARD)
        tk.Label(fr, text=text, bg=CARD, fg=TEXT, font=BODY).pack(side='left')
        if tip:
            qmark(fr, tip).pack(side='left', padx=(5, 0))
        return fr

    def _options_outdir(self, parent):
        s = self.settings
        tk.Label(parent, text='转换文件保存至', bg=CARD, fg=TEXT,
                 font=BODY).pack(anchor='w', pady=(0, XS))
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill='x')
        self.var_out = tk.StringVar(value=s.output_dir)
        ttk.Entry(row, textvariable=self.var_out).pack(
            side='left', fill='x', expand=True)
        tk.Button(row, text='…', command=self.pick_out, bg='#F4F5FA', fg=TEXT,
                  activebackground='#E9EBF3', relief='flat', bd=0, width=2,
                  cursor='hand2', font=(FONT, 11)).pack(side='left', padx=(6, 0))

    def _options_bitrate(self, parent):
        s = self.settings
        self._opt_lbl(parent, 'MP3 比特率', 'bitrate').pack(anchor='w', pady=(0, XS))
        self.var_br = tk.StringVar(
            value=s.bitrate if s.bitrate in BITRATES else '320k')
        self.var_br_box = tk.StringVar(value=BR_TO_DISP.get(self.var_br.get(), '320Kbps'))
        ttk.Combobox(parent, textvariable=self.var_br_box, values=BR_DISP,
                     state='readonly').pack(fill='x', pady=(0, MD))
        self._link(self.var_br_box, self.var_br, BR_TO_INT, BR_TO_DISP)

    def _build_options_video(self, rbody):
        s = self.settings
        self._opt_lbl(rbody, '输出格式', 'video_format').pack(anchor='w', pady=(0, XS))
        vfmt = getattr(s, 'video_format', 'mp4')
        self.var_vfmt = tk.StringVar(value=vfmt if vfmt in VFMT_TO_DISP else 'mp4')
        self.var_vfmt_box = tk.StringVar(value=VFMT_TO_DISP.get(self.var_vfmt.get(), 'MP4'))
        ttk.Combobox(rbody, textvariable=self.var_vfmt_box, values=VFMT_DISP,
                     state='readonly').pack(fill='x', pady=(0, MD))
        self._link(self.var_vfmt_box, self.var_vfmt, VFMT_TO_INT, VFMT_TO_DISP)

        self._opt_lbl(rbody, '质量', 'video_quality').pack(anchor='w', pady=(0, XS))
        vq = getattr(s, 'video_quality', 'standard')
        self.var_vq = tk.StringVar(value=vq if vq in VQ_TO_DISP else 'standard')
        self.var_vq_box = tk.StringVar(value=VQ_TO_DISP.get(self.var_vq.get(), '标准'))
        ttk.Combobox(rbody, textvariable=self.var_vq_box, values=VQ_DISP,
                     state='readonly').pack(fill='x', pady=(0, MD))
        self._link(self.var_vq_box, self.var_vq, VQ_TO_INT, VQ_TO_DISP)

        self._options_bitrate(rbody)
        self._options_outdir(rbody)

    def _build_options_image(self, rbody):
        s = self.settings
        self._opt_lbl(rbody, '输出格式', 'image_format').pack(anchor='w', pady=(0, XS))
        ifmt = getattr(s, 'image_format', 'png')
        self.var_ifmt = tk.StringVar(value=ifmt if ifmt in IFMT_TO_DISP else 'png')
        self.var_ifmt_box = tk.StringVar(value=IFMT_TO_DISP.get(self.var_ifmt.get(), 'PNG'))
        ttk.Combobox(rbody, textvariable=self.var_ifmt_box, values=IFMT_DISP,
                     state='readonly').pack(fill='x', pady=(0, MD))
        self._link(self.var_ifmt_box, self.var_ifmt, IFMT_TO_INT, IFMT_TO_DISP)

        self._opt_lbl(rbody, '质量', 'image_quality').pack(anchor='w', pady=(0, XS))
        try:
            iq = int(getattr(s, 'image_quality', 90))
        except (TypeError, ValueError):
            iq = 90
        self.var_iq = tk.IntVar(value=iq if iq in IQ_TO_DISP else 90)
        self.var_iq_box = tk.StringVar(value=IQ_TO_DISP.get(self.var_iq.get(), '90'))
        ttk.Combobox(rbody, textvariable=self.var_iq_box, values=IQ_DISP,
                     state='readonly').pack(fill='x', pady=(0, MD))
        self._link(self.var_iq_box, self.var_iq, IQ_TO_INT, IQ_TO_DISP)

        self._options_outdir(rbody)

    def _build_options_bili(self, rbody):
        s = self.settings
        self._opt_lbl(rbody, 'B站视频链接 / BV号', 'bili_input').pack(anchor='w', pady=(0, XS))
        self.var_bili_input = tk.StringVar()
        ttk.Entry(rbody, textvariable=self.var_bili_input).pack(fill='x', pady=(0, SM))
        ttk.Button(rbody, text='添加到列表', style='Accent.TButton',
                   command=self._add_bili).pack(fill='x', pady=(0, SM))
        tk.Label(rbody,
                 text='支持 bilibili.com 视频链接、b23.tv 短链、BV/av 号；\n'
                      '可下载完整视频 (含声音) 或仅提取音频 MP3。',
                 bg=CARD, fg=SUB, font=SMALL, justify='left', anchor='w',
                 wraplength=280).pack(fill='x', pady=(0, MD))

        self._opt_lbl(rbody, '下载模式', 'bili_mode').pack(anchor='w', pady=(0, XS))
        bm = getattr(s, 'bili_mode', 'video')
        self.var_bmode = tk.StringVar(value=bm if bm in BMODE_TO_DISP else 'video')
        self.var_bmode_box = tk.StringVar(value=BMODE_TO_DISP.get(self.var_bmode.get(), '下载视频'))
        ttk.Combobox(rbody, textvariable=self.var_bmode_box, values=BMODE_DISP,
                     state='readonly').pack(fill='x', pady=(0, MD))
        self._link(self.var_bmode_box, self.var_bmode, BMODE_TO_INT, BMODE_TO_DISP)

        self._opt_lbl(rbody, '视频格式 (下载视频)', 'video_format').pack(anchor='w', pady=(0, XS))
        vfmt = getattr(s, 'video_format', 'mp4')
        if vfmt == 'mp3':
            vfmt = 'mp4'
        self.var_vfmt = tk.StringVar(value=vfmt if vfmt in VFMT_TO_DISP else 'mp4')
        self.var_vfmt_box = tk.StringVar(value=VFMT_TO_DISP.get(self.var_vfmt.get(), 'MP4'))
        ttk.Combobox(rbody, textvariable=self.var_vfmt_box, values=VFMT_DISP,
                     state='readonly').pack(fill='x', pady=(0, MD))
        self._link(self.var_vfmt_box, self.var_vfmt, VFMT_TO_INT, VFMT_TO_DISP)

        self._opt_lbl(rbody, '视频质量 (下载视频)', 'video_quality').pack(anchor='w', pady=(0, XS))
        vq = getattr(s, 'video_quality', 'standard')
        self.var_vq = tk.StringVar(value=vq if vq in VQ_TO_DISP else 'standard')
        self.var_vq_box = tk.StringVar(value=VQ_TO_DISP.get(self.var_vq.get(), '标准'))
        ttk.Combobox(rbody, textvariable=self.var_vq_box, values=VQ_DISP,
                     state='readonly').pack(fill='x', pady=(0, MD))
        self._link(self.var_vq_box, self.var_vq, VQ_TO_INT, VQ_TO_DISP)

        self._options_bitrate(rbody)
        self._options_outdir(rbody)

    def _build_options_audio(self, rbody):
        s = self.settings

        def lbl(parent, text, tip=None):
            fr = tk.Frame(parent, bg=CARD)
            tk.Label(fr, text=text, bg=CARD, fg=TEXT, font=BODY).pack(side='left')
            if tip:
                qmark(fr, tip).pack(side='left', padx=(5, 0))
            return fr

        lbl(rbody, '格式', 'output_format').pack(anchor='w', pady=(0, XS))
        self.var_fmt = tk.StringVar(value='keep' if s.output_format == 'keep' else 'mp3')
        self.var_fmt_box = tk.StringVar(value=FMT_TO_DISP.get(self.var_fmt.get(), 'MP3'))
        ttk.Combobox(rbody, textvariable=self.var_fmt_box, values=FMT_DISP,
                     state='readonly').pack(fill='x', pady=(0, MD))
        self._link(self.var_fmt_box, self.var_fmt, FMT_TO_INT, FMT_TO_DISP)

        lbl(rbody, '质量', 'bitrate').pack(anchor='w', pady=(0, XS))
        self.var_br = tk.StringVar(
            value=s.bitrate if s.bitrate in BITRATES else '320k')
        self.var_br_box = tk.StringVar(value=BR_TO_DISP.get(self.var_br.get(), '320Kbps'))
        ttk.Combobox(rbody, textvariable=self.var_br_box, values=BR_DISP,
                     state='readonly').pack(fill='x', pady=(0, MD))
        self._link(self.var_br_box, self.var_br, BR_TO_INT, BR_TO_DISP)

        lbl(rbody, '采样率', 'sample_rate').pack(anchor='w', pady=(0, XS))
        self.var_sr = tk.StringVar(
            value=s.sample_rate if s.sample_rate in ('auto', '44100', '48000') else 'auto')
        self.var_sr_box = tk.StringVar(value=SR_TO_DISP.get(self.var_sr.get(),
                                                            '与源音频一致'))
        ttk.Combobox(rbody, textvariable=self.var_sr_box, values=SR_DISP,
                     state='readonly').pack(fill='x', pady=(0, MD))

        tk.Label(rbody, text='转换文件保存至', bg=CARD, fg=TEXT,
                 font=BODY).pack(anchor='w', pady=(0, XS))
        row = tk.Frame(rbody, bg=CARD)
        row.pack(fill='x')
        self.var_out = tk.StringVar(value=s.output_dir)
        ttk.Entry(row, textvariable=self.var_out).pack(
            side='left', fill='x', expand=True)
        tk.Button(row, text='…', command=self.pick_out, bg='#F4F5FA', fg=TEXT,
                  activebackground='#E9EBF3', relief='flat', bd=0, width=2,
                  cursor='hand2', font=(FONT, 11)).pack(side='left', padx=(6, 0))

        tk.Frame(rbody, bg='#EEF0F6', height=1).pack(fill='x', pady=MD)
        self.var_copy = tk.BooleanVar(value=s.copy_mp3)
        CheckBox(rbody, 'MP3 不重编码', self.var_copy).pack(anchor='w')

    def _link(self, box, internal, to_int, to_disp):
        def b(*_):
            if self._sync_guard:
                return
            self._sync_guard = True
            try:
                internal.set(to_int.get(box.get(), internal.get()))
            finally:
                self._sync_guard = False

        def i(*_):
            if self._sync_guard:
                return
            self._sync_guard = True
            try:
                box.set(to_disp.get(internal.get(), box.get()))
            finally:
                self._sync_guard = False

        box.trace_add('write', b)
        internal.trace_add('write', i)

    def _build_list(self, holder):
        self.list_frame = tk.Frame(holder, bg=CARD)
        # 日志条固定在底部 (先 pack 底部, 表格再占满剩余空间)
        logwrap = tk.Frame(self.list_frame, bg=CARD)
        logwrap.pack(side='bottom', fill='x')
        tk.Frame(logwrap, bg='#EEF0F6', height=1).pack(fill='x')
        self.log_text = tk.Text(logwrap, height=4, state='disabled', wrap='none',
                                bg=MUTED, fg='#5A6070', relief='flat',
                                font=SMALL, borderwidth=0, insertbackground=TEXT,
                                highlightthickness=0)
        logsb = ttk.Scrollbar(logwrap, orient='vertical',
                              command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=logsb.set)
        self.log_text.pack(side='left', fill='both', expand=True)
        logsb.pack(side='left', fill='y')

        table = tk.Frame(self.list_frame, bg=CARD)
        table.pack(side='top', fill='both', expand=True, pady=(0, SM))
        cols = ('name', 'kind', 'status', 'progress')
        self.tree = ttk.Treeview(table, columns=cols, show='headings',
                                 selectmode='extended')
        for c, t, w, anchor, stretch, minw in (
                ('name', '文件', 320, 'w', True, 180),
                ('kind', '类型', 100, 'center', False, 90),
                ('status', '状态', 110, 'center', False, 100),
                ('progress', '进度', 200, 'w', True, 140)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor=anchor, stretch=stretch,
                             minwidth=minw)
        vsb = ttk.Scrollbar(table, orient='vertical',
                            command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        hsb = ttk.Scrollbar(table, orient='horizontal',
                            command=self.tree.xview)
        self.tree.configure(xscrollcommand=hsb.set)
        # 先放滚动条再放表格, 避免垂直滚动条压住最后一列
        hsb.pack(side='bottom', fill='x')
        vsb.pack(side='right', fill='y')
        self.tree.pack(side='left', fill='both', expand=True)
        self.tree.bind('<Configure>',
                       lambda e: self._schedule('tree', self._adapt_tree_columns))
        self.tree.tag_configure('ok', foreground=OK_GREEN)
        self.tree.tag_configure('error', foreground=ERR_RED)
        self.tree.tag_configure('run', foreground=PRIMARY)
        self.tree.tag_configure('skip', foreground=SUB)
        self.tree.bind('<Delete>', lambda e: self.remove_selected())

    def _adapt_tree_columns(self, e=None):
        """列表列宽按控件宽度等比分配 (窄窗口自动出横向滚动条)。"""
        try:
            w = e.width if e is not None else self.tree.winfo_width()
        except Exception:
            return
        if w < 60:
            return
        # 宽度按 24px 分桶: 拖动时不必逐像素重设列宽 (Treeview 重排很贵)
        bucket = (w // 24) * 24
        if bucket == getattr(self, '_tree_w_bucket', None):
            return
        self._tree_w_bucket = bucket
        total = max(bucket - 2, 420)
        name = int(total * 0.42)
        kind = int(total * 0.15)
        status = int(total * 0.15)
        prog = total - name - kind - status
        plan = (('name', max(180, name), 180), ('kind', max(90, kind), 90),
                ('status', max(100, status), 100), ('progress', max(140, prog), 140))
        for col, width, _mw in plan:
            try:
                if int(self.tree.column(col, 'width')) != width:
                    self.tree.column(col, width=width)
            except Exception:
                pass

    # ------------------------------------------------------------ 格式页
    def _page_formats(self, page):
        sf = ScrollFrame(page, bg=BG, min_width=900)
        sf.pack(fill='both', expand=True)
        self._fmt_scroll = sf
        host = sf.inner
        page_header(host, '支持的格式',
                    '音频 / 视频 / 图片 / B站 四分类，按扩展名自动识别。')
        tcard, tbody = card(host)
        tcard.pack(fill='both', expand=True, padx=LG, pady=(SM, SM))
        cols = ('hint', 'group', 'inputs', 'output')
        tv = ttk.Treeview(tbody, columns=cols, show='headings')
        for c, t, w, anchor, stretch, minw in (
                ('hint', '?', 34, 'center', False, 30),
                ('group', '平台 / 类型', 150, 'w', False, 120),
                ('inputs', '输入格式', 400, 'w', True, 280),
                ('output', '输出格式', 196, 'w', True, 170)):
            tv.heading(c, text=t)
            tv.column(c, width=w, anchor=anchor, stretch=stretch, minwidth=minw)
        vsb = ttk.Scrollbar(tbody, orient='vertical', command=tv.yview)
        hsb = ttk.Scrollbar(tbody, orient='horizontal', command=tv.xview)
        tv.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        # 先把滚动条放好, 再放 Treeview; 否则 vsb 会压在最后一列文字上
        hsb.pack(side='bottom', fill='x')
        vsb.pack(side='right', fill='y')
        tv.pack(side='left', fill='both', expand=True)
        tv.tag_configure('odd', background='#FAFBFE')
        tv.tag_configure('sec', background=MUTED, foreground=HEAD,
                         font=(FONT, 9, 'bold'))

        # 每平台完整格式清单（把鼠标移到该行最左侧的 "?" 上时显示）
        qq_exts = ' '.join(sorted(converter.qmc.EXT_MAP.keys()))
        full_lists = {
            '酷狗音乐': ('酷狗音乐（KGG / KGM / KGMA / VPR）\n'
                     '.kgg  .kgg.flac  .kgm  .kgma  .vpr'),
            'QQ 音乐': ('QQ 音乐（全部加密与直通格式）\n' + qq_exts),
            '网易云音乐': ('网易云音乐\n'
                      '.ncm  .uc（PC 缓存）\n'
                      '注：.uc! 分块缓存暂不支持'),
            '其他': ('其他平台\n'
                  '.kwm（酷我音乐）  .xm（虾米音乐）'),
            '通用音频': ('通用音频（无需解密，直接转码）\n'
                     '.mp3 .flac .wav .ogg .oga .opus .m4a .aac .wma .ape '
                     '.aiff .aif .mka .tta .amr .ac3 .dsf .dff .wv'),
            '视频互转': ('视频互转\n'
                     + ' '.join(sorted(converter.VIDEO_EXTS))),
            'M3U8 流': ('M3U8 播放列表（本地 / 远程）\n'
                      + ' '.join(sorted(converter.M3U8_EXTS))),
            '提取音频': ('提取音频\n视频文件 → MP3\nB站视频 → MP3'),
            '图片互转': ('图片互转\n'
                     + ' '.join(sorted(converter.IMAGE_EXTS))),
            'B站视频': ('B站视频\nbilibili.com/video/BV…\nb23.tv 短链\n'
                     'BV 号 / av 号\n下载完整视频 (MP4/MKV) 或提取音频 MP3'),
        }
        # 表格只放精简摘要, 完整扩展名清单在鼠标悬停最左侧 "?" 时弹出,
        # 避免列宽超出可视区导致文字被截断/盖住。
        rows = [
            ('sec', '── 音频 ──'),
            ('酷狗音乐', '.kgg .kgm .kgma 等', 'MP3 / 原格式'),
            ('QQ 音乐', '.mflac .mgg .mflac0 .mgg1 .qmc0 .qmcflac 等',
             'MP3 / 原格式'),
            ('网易云音乐', '.ncm .uc 等', 'MP3 / 原格式'),
            ('其他', '.kwm（酷我） .xm（虾米）', 'MP3 / 原格式'),
            ('通用音频', '.mp3 .flac .wav .ogg .m4a .aac 等', 'MP3 / 原样复制'),
            ('sec', '── 视频 ──'),
            ('视频互转', '.mp4 .mkv .mov .avi .flv .webm 等', 'MP4 / MKV / AVI'),
            ('M3U8 流', '.m3u .m3u8（本地 / 远程）', 'MP4 / MKV / MP3'),
            ('提取音频', '视频文件 / B站视频', 'MP3'),
            ('sec', '── 图片 ──'),
            ('图片互转', '.png .jpg .webp .bmp .gif 等', 'PNG / JPG / WEBP'),
            ('sec', '── B站 ──'),
            ('B站视频', 'bilibili.com / b23.tv / BV号', 'MP4 / MKV / MP3'),
        ]
        for i, row in enumerate(rows):
            if row[0] == 'sec':
                tv.insert('', 'end', values=('', row[1], '', ''), tags=('sec',))
                continue
            g, ins, outs = row
            tv.insert('', 'end', values=('?', g, ins, outs),
                      tags=('odd',) if i % 2 else ())

        # ---- 悬停 "?" 显示该平台全部可转格式 ----
        tip = {'win': None, 'row': None}

        def hide_fmt_tip(_e=None):
            if tip['win'] is not None:
                try:
                    tip['win'].destroy()
                except Exception:
                    pass
            tip['win'] = None
            tip['row'] = None

        def show_fmt_tip(text):
            hide_fmt_tip()
            win = tk.Toplevel(self)
            win.overrideredirect(True)
            win.configure(bg=BORDER)
            try:
                win.attributes('-topmost', True)
            except Exception:
                pass
            box = tk.Frame(win, bg=CARD)
            box.pack(fill='both', expand=True, padx=1, pady=1)
            tk.Label(box, text=text, bg=CARD, fg=TEXT, font=SMALL,
                     justify='left', anchor='w', wraplength=470).pack(
                padx=12, pady=9)
            win.update_idletasks()
            ww = win.winfo_reqwidth()
            wh = win.winfo_reqheight()
            sx = self.winfo_pointerx()
            sy = self.winfo_pointery()
            px = min(sx + 16, self.winfo_screenwidth() - ww - 12)
            py = min(sy + 18, self.winfo_screenheight() - wh - 48)
            win.geometry('+%d+%d' % (max(0, px), max(0, py)))
            tip['win'] = win

        def on_fmt_motion(e):
            row = tv.identify_row(e.y)
            col = tv.identify_column(e.x)
            if not row or col != '#1':
                hide_fmt_tip()
                return
            if tip['row'] == row and tip['win'] is not None:
                return
            vals = tv.item(row, 'values')
            if len(vals) < 2:
                hide_fmt_tip()
                return
            tip['row'] = row
            show_fmt_tip(full_lists.get(vals[1], vals[1]))

        tv.bind('<Motion>', on_fmt_motion, add='+')
        tv.bind('<Leave>', lambda e: hide_fmt_tip(), add='+')
        tv.bind('<MouseWheel>', lambda e: hide_fmt_tip(), add='+')
        tv.bind('<Button-4>', lambda e: hide_fmt_tip(), add='+')
        tv.bind('<Button-5>', lambda e: hide_fmt_tip(), add='+')
        self._fmt_tip_hide = hide_fmt_tip
        note, nbody = card(host)
        note.pack(fill='x', padx=LG, pady=(0, LG))
        for text, fg, fnt in (
                ('提示', HEAD, CARD_TITLE),
                ('• KGG 需酷狗密钥库：先在酷狗播放一次该歌曲，再转换。', SUB, SMALL),
                ('• QQ 音乐新加密格式需 VIP 账号 Cookie 在线换密钥。获取步骤：', SUB, SMALL),
                ('    1. 打开 QQ 音乐网页端，登录 VIP 账号；', SUB, SMALL),
                ('    2. 按 F12 打开浏览器开发者工具；', SUB, SMALL),
                ('    3. 点开「网络」面板，再点「Fetch/XHR」；', SUB, SMALL),
                ('    4. 按 F5 刷新，点击刷新后出现的请求文件；', SUB, SMALL),
                ('    5. 在其中找到 Cookie，复制其内容；', SUB, SMALL),
                ('    6. 粘贴到本软件「QQ 音乐 Cookie」输入栏并保存。', SUB, SMALL),
                ('• 网易云：.uc! 分块缓存不支持；.uc 完整缓存可转。', SUB, SMALL),
                ('• 保持原始格式 = 解密后直接输出原音频，不二次编码。', SUB, SMALL),
                ('• 视频转换 / 提取音频依赖 ffmpeg；B站下载需联网。', SUB, SMALL)):
            lb = tk.Label(nbody, text=text, bg=CARD, fg=fg, font=fnt,
                          justify='left', anchor='w')
            lb.pack(fill='x', anchor='w', pady=1)
            auto_wrap(lb, pad=20)

    # ------------------------------------------------------------ 设置页
    def _page_settings(self, page):
        page_header(page, '设置', '悬停选项前的 ? 查看说明。')
        sf = ScrollFrame(page, bg=BG, min_width=760)
        sf.pack(fill='both', expand=True, padx=LG, pady=(SM, SM))
        host = sf.inner
        s = self.settings
        self.set_vars = {}

        def label(parent, text, w=14):
            return tk.Label(parent, text=text, bg=CARD, fg=TEXT,
                            font=BODY, width=w, anchor='w')

        def row(parent, tip_key, text, widget_fn, browse=None, w=14):
            fr = tk.Frame(parent, bg=CARD)
            fr.pack(fill='x', pady=3)
            qmark(fr, tip_key).pack(side='left')
            label(fr, text, w).pack(side='left', padx=(6, 0))
            widget = widget_fn(fr)
            widget.pack(side='left', fill='x', expand=True, padx=SM)
            if browse:
                ttk.Button(fr, text='浏览…', width=7,
                           command=browse).pack(side='left')
            return widget

        ac0, ab0 = card(host, '外观', '修改后立即生效')
        ac0.pack(fill='x', pady=(0, MD))
        self.set_vars['theme'] = tk.StringVar(
            value=THEME_DISP.get(getattr(s, 'theme', 'violet'), '紫罗兰'))
        theme_box = row(ab0, 'theme', '主题色调', lambda p: ttk.Combobox(
            p, textvariable=self.set_vars['theme'],
            values=[THEME_DISP[k] for k in THEME_ORDER], state='readonly'))
        theme_box.bind('<<ComboboxSelected>>',
                       lambda e: self._on_theme_change(self.set_vars['theme'].get()))
        fr = tk.Frame(ab0, bg=CARD)
        fr.pack(fill='x', pady=3)
        qmark(fr, 'animations').pack(side='left')
        label(fr, '页面切换动效').pack(side='left', padx=(6, 0))
        self.var_anim = tk.BooleanVar(value=bool(getattr(s, 'animations', True)))
        CheckBox(fr, '使用滑动动效', self.var_anim,
                 command=self._on_anim_change).pack(side='left', padx=(6, 0))

        kc, kb = card(host, '密钥', 'KGG / 部分 QQ 音乐解密需在此配置密钥')
        kc.pack(fill='x', pady=(0, MD))
        self.set_vars['kgmusic_db'] = tk.StringVar(value=s.kgmusic_db)
        row(kb, 'kgmusic_db', '酷狗密钥库', lambda p: ttk.Entry(
            p, textvariable=self.set_vars['kgmusic_db']),
            browse=lambda: self._browse_entry(self.set_vars['kgmusic_db'], 'file-db'))
        self.set_vars['kgg_key_file'] = tk.StringVar(value=s.kgg_key_file)
        row(kb, 'kgg_key_file', 'kgg.key 文件', lambda p: ttk.Entry(
            p, textvariable=self.set_vars['kgg_key_file']),
            browse=lambda: self._browse_entry(self.set_vars['kgg_key_file'], 'file-key'))
        fr = tk.Frame(kb, bg=CARD)
        fr.pack(fill='x', pady=3)
        qmark(fr, 'qq_cookie').pack(side='left', anchor='n')
        label(fr, 'QQ 音乐 Cookie').pack(side='left', anchor='n', padx=(6, 0))
        self.cookie_text = tk.Text(fr, height=3, width=60, wrap='char',
                                   bg=MUTED, fg=TEXT, relief='flat',
                                   borderwidth=0, font=SMALL, insertbackground=TEXT,
                                   highlightthickness=1, highlightbackground=BORDER,
                                   highlightcolor=RING)
        self.cookie_text.pack(side='left', fill='x', expand=True, padx=SM)
        self.cookie_text.insert('1.0', s.qq_cookie or '')
        self.set_vars['ekey'] = tk.StringVar(value=s.ekey)
        row(kb, 'ekey', '手动 ekey', lambda p: ttk.Entry(
            p, textvariable=self.set_vars['ekey']))

        oc, ob = card(host, '输出与转换')
        oc.pack(fill='x', pady=(0, MD))
        fr = tk.Frame(ob, bg=CARD)
        fr.pack(fill='x', pady=3)
        qmark(fr, 'output_format').pack(side='left')
        label(fr, '输出格式').pack(side='left', padx=(6, 0))
        self.set_vars['outfmt'] = tk.StringVar(
            value='keep' if s.output_format == 'keep' else 'mp3')
        RadioBox(fr, '统一转成 MP3', self.set_vars['outfmt'], 'mp3').pack(
            side='left', padx=(6, 0))
        RadioBox(fr, '保持原始格式', self.set_vars['outfmt'], 'keep').pack(
            side='left', padx=(16, 0))
        self.set_vars['bitrate'] = tk.StringVar(
            value=s.bitrate if s.bitrate in BITRATES else '320k')
        row(ob, 'bitrate', 'MP3 比特率', lambda p: ttk.Combobox(
            p, textvariable=self.set_vars['bitrate'], values=BITRATES, width=10,
            state='readonly'))
        self.set_chk = {}
        for key, tip, text in (
                ('copy_mp3', 'copy_mp3', 'MP3 结果直接复制（不重编码）'),
                ('overwrite', 'overwrite', '覆盖已存在的输出文件'),
                ('keep_decrypted', 'keep_decrypted', '额外保留解密出的原始音频')):
            fr = tk.Frame(ob, bg=CARD)
            fr.pack(fill='x', pady=3)
            qmark(fr, tip).pack(side='left')
            var = tk.BooleanVar(value=bool(getattr(s, key)))
            self.set_chk[key] = var
            CheckBox(fr, text, var).pack(side='left', padx=(6, 0))

        ac, ab = card(host, '高级')
        ac.pack(fill='x', pady=(0, MD))
        self.set_vars['tmp_dir'] = tk.StringVar(value=s.tmp_dir)
        row(ab, 'tmp_dir', '临时目录', lambda p: ttk.Entry(
            p, textvariable=self.set_vars['tmp_dir']),
            browse=lambda: self._browse_entry(self.set_vars['tmp_dir'], 'dir'))

        btns = tk.Frame(page, bg=BG)
        btns.pack(fill='x', padx=LG, pady=(0, SM))
        self.save_status = tk.Label(btns, text='', bg=BG, fg=OK_GREEN,
                                    font=SMALL)
        self.save_status.pack(side='right', padx=10)
        ttk.Button(btns, text='保存设置', style='Accent.TButton',
                   command=self.save_settings).pack(side='right')

    # ------------------------------------------------------------ 关于页
    def _page_about(self, page):
        sf = ScrollFrame(page, bg=BG, min_width=800)
        sf.pack(fill='both', expand=True)
        wrap = tk.Frame(sf.inner, bg=BG)
        wrap.pack(fill='both', expand=True, padx=40, pady=36)
        head = tk.Frame(wrap, bg=BG)
        head.pack(fill='x')
        if self._icon_img:
            tk.Label(head, image=self._icon_img.subsample(2, 2), bg=BG).pack(side='left')
        info = tk.Frame(head, bg=BG)
        info.pack(side='left', padx=20)
        tk.Label(info, text=APP_NAME, bg=BG, fg=HEAD,
                 font=(FONT, 20, 'bold')).pack(anchor='w')
        _ver_lb = tk.Label(info, text='版本：V%s     作者：%s' % (__version__, AUTHOR),
                           bg=BG, fg=PRIMARY, font=(FONT, 11))
        _ver_lb.pack(anchor='w', pady=(8, 0))
        self._accent_labels.append(_ver_lb)
        body = tk.Frame(wrap, bg=BG)
        body.pack(fill='both', expand=True, pady=(24, 0))
        ac, ab = card(body, '介绍')
        ac.pack(fill='x', pady=(0, 14))
        intro = tk.Label(ab, text='自动解密网易云 / 酷狗 / QQ / 酷我 / 虾米加密音频；'
                                  '音频 / 视频 / 图片一站式互转，'
                                  '支持 M3U8 流与 B站视频下载 (完整视频或提取音频)。',
                         bg=CARD, fg=TEXT,
                         font=BODY, justify='left', anchor='w')
        intro.pack(fill='x', anchor='w')
        auto_wrap(intro, pad=20)
        tc, tb = card(body, '技术信息')
        tc.pack(fill='x', pady=(0, 14))
        for line in (
                '30+ 种加密扩展名按扩展名自动识别，无需手动选平台。',
                '解密基于 unlock-music / OpenConverter 公开研究；转码使用同目录 ffmpeg.exe。'):
            lb = tk.Label(tb, text='• ' + line, bg=CARD, fg=SUB, font=SMALL,
                          justify='left', anchor='w')
            lb.pack(fill='x', anchor='w', pady=1)
            auto_wrap(lb, pad=20)
        cc, cb = card(body, '快捷键')
        cc.pack(fill='x')
        for line in (
                'Ctrl+O 添加文件    Ctrl+Shift+O 添加文件夹    Ctrl+Enter 开始转换',
                'Delete 移除选中    Ctrl+L 清空    Esc 取消    Ctrl+, 设置    Ctrl+1~4 切页',
                '文件拖到窗口或 exe 图标上即可转换。'):
            lb = tk.Label(cb, text='• ' + line, bg=CARD, fg=SUB, font=SMALL,
                          justify='left', anchor='w')
            lb.pack(fill='x', anchor='w', pady=1)
            auto_wrap(lb, pad=20)

    # ------------------------------------------------------------- 设置存取
    def _load_settings(self):
        try:
            with open(settings_path(), 'r', encoding='utf-8') as f:
                self.settings.update(json.load(f))
        except Exception:
            pass
        # 兼容旧版把主题显示名写进配置的情况, 统一归一为内部 key
        t = getattr(self.settings, 'theme', 'violet')
        if t not in THEMES:
            self.settings.theme = DISP_THEME.get(t, 'violet')
        # 默认输出目录: 程序目录下的 download (未设置或清空时生效)
        if not getattr(self.settings, 'output_dir', ''):
            self.settings.output_dir = converter.default_output_dir()
        # 默认密钥库: 程序同目录 KGMusicV3.db (未设置时生效, 随程序位置走)
        if not getattr(self.settings, 'kgmusic_db', ''):
            db = converter.kgg.default_db_path()
            if os.path.isfile(db):
                self.settings.kgmusic_db = db

    def _save_settings(self):
        try:
            d = self.settings.to_dict()
            # 默认路径不写入绝对路径: 留空, 换电脑/移动目录后自动跟随程序位置;
            # 只有用户改过的自定义路径才持久化。
            if d.get('output_dir') == converter.default_output_dir():
                d['output_dir'] = ''
            if d.get('kgmusic_db') and d['kgmusic_db'] == converter.kgg.default_db_path():
                d['kgmusic_db'] = ''
            with open(settings_path(), 'w', encoding='utf-8') as f:
                json.dump(d, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def _sync_settings_from_ui(self):
        s = self.settings
        if hasattr(self, 'var_out'):
            # 清空输入框 = 回到默认 download 目录, 保证每次修改都生效
            s.output_dir = (self.var_out.get().strip()
                            or converter.default_output_dir())
        cat = getattr(s, 'category', 'audio')
        if cat == 'video':
            if hasattr(self, 'var_vfmt'):
                s.video_format = self.var_vfmt.get()
            if hasattr(self, 'var_vq'):
                s.video_quality = self.var_vq.get()
            if hasattr(self, 'var_br'):
                s.bitrate = self.var_br.get().strip()
        elif cat == 'image':
            if hasattr(self, 'var_ifmt'):
                s.image_format = self.var_ifmt.get()
            if hasattr(self, 'var_iq'):
                try:
                    s.image_quality = int(self.var_iq.get())
                except (TypeError, ValueError, tk.TclError):
                    pass
        elif cat == 'bili':
            if hasattr(self, 'var_bmode'):
                s.bili_mode = self.var_bmode.get()
            if hasattr(self, 'var_vfmt'):
                s.video_format = self.var_vfmt.get()
            if hasattr(self, 'var_vq'):
                s.video_quality = self.var_vq.get()
            if hasattr(self, 'var_br'):
                s.bitrate = self.var_br.get().strip()
        else:
            if hasattr(self, 'var_br'):
                s.bitrate = self.var_br.get().strip()
            if hasattr(self, 'var_copy'):
                s.copy_mp3 = bool(self.var_copy.get())
            if hasattr(self, 'var_fmt'):
                s.output_format = 'keep' if self.var_fmt.get() == 'keep' else 'mp3'
            if hasattr(self, 'var_sr'):
                s.sample_rate = self.var_sr.get().strip() or 'auto'

    def save_settings(self):
        self._sync_settings_from_ui()
        for key, var in self.set_vars.items():
            if key in ('outfmt', 'theme'):
                continue
            setattr(self.settings, key, var.get().strip())
        # 主题下拉框存的是显示名, 配置里要存内部 key
        self.settings.theme = DISP_THEME.get(
            self.set_vars['theme'].get().strip(),
            getattr(self.settings, 'theme', 'violet'))
        self.settings.output_format = ('keep' if self.set_vars['outfmt'].get() == 'keep'
                                       else 'mp3')
        self.settings.qq_cookie = self.cookie_text.get('1.0', 'end').strip()
        for key, var in self.set_chk.items():
            setattr(self.settings, key, bool(var.get()))
        self._save_settings()
        self.save_status.configure(text='✓ 设置已保存')
        self.after(2500, lambda: self.save_status.configure(text=''))

    def _browse_entry(self, var, kind):
        if kind == 'dir':
            d = filedialog.askdirectory(parent=self)
            if d:
                var.set(d)
            return
        ft = ([('密钥库', '*.db *.sqlite'), ('所有文件', '*.*')] if kind == 'file-db'
              else [('密钥文件', '*.key *.txt'), ('所有文件', '*.*')])
        f = filedialog.askopenfilename(parent=self, filetypes=ft)
        if f:
            var.set(f)

    # --------------------------------------------------------------- 文件
    def _hook_drag_drop(self):
        """启用 Windows 原生文件拖拽 (WM_DROPFILES), 拖到窗口任意位置即可。"""
        # 拖放回调运行于原生 WndProc 派发期间(可能正处于 Tcl 事件循环内部),
        # 任何 Tcl 调用(含 after)都会重入解释器导致闪退。因此回调只写纯 Python
        # 队列, 由一个独立的 Tcl 定时器轮询消费, 彻底解耦原生回调与 Tcl。
        self._drop_pending = []
        if windnd is None:
            return
        try:
            self.update_idletasks()
            windnd.hook_dropfiles(self, self._on_drop, force_unicode=True)
            self.after(100, self._poll_drop)
        except Exception as e:  # pragma: no cover
            try:
                self.log('拖拽支持不可用: %s' % e)
            except Exception:
                pass

    def _poll_drop(self):
        """在正常 Tcl 事件循环里消费拖放队列 (原生回调不碰 Tcl)。"""
        try:
            if self._drop_pending:
                paths = self._drop_pending[:]
                del self._drop_pending[:]
                self._apply_drop(paths)
        except Exception:
            pass
        try:
            self.after(100, self._poll_drop)
        except Exception:
            pass

    def _on_drop(self, files):
        # 纯 Python, 绝不触碰 Tcl / tkinter (见 _hook_drag_drop 注释)。
        try:
            for f in files or []:
                if isinstance(f, bytes):
                    try:
                        f = f.decode('utf-8')
                    except UnicodeDecodeError:
                        f = f.decode('gbk', errors='replace')
                f = str(f).strip().strip('"')
                if f and os.path.exists(f):
                    self._drop_pending.append(f)
        except Exception:
            pass

    def _apply_drop(self, paths):
        self._show_page('convert')
        self._add_paths(paths)
        try:
            self.lift()
            self.focus_force()
        except Exception:
            pass

    def _cat_filetypes(self):
        cat = getattr(self.settings, 'category', 'audio')
        if cat == 'video':
            exts = sorted(converter.VIDEO_EXTS | converter.M3U8_EXTS)
            return [('视频文件', ' '.join('*' + e for e in exts)),
                    ('所有文件', '*.*')]
        if cat == 'image':
            exts = sorted(converter.IMAGE_EXTS)
            return [('图片文件', ' '.join('*' + e for e in exts)),
                    ('所有文件', '*.*')]
        return ADD_FILETYPES

    def _add_bili(self, text=None):
        var = getattr(self, 'var_bili_input', None)
        s = (text if text is not None
             else (var.get() if var is not None else '')).strip()
        if not s:
            self.log('请先输入B站视频链接或 BV 号')
            return
        if not bili.is_bili_input(s):
            self.log('不是有效的B站视频链接/BV号: %s' % s)
            try:
                messagebox.showwarning(
                    '无效的B站输入',
                    '请输入 bilibili.com 视频链接、b23.tv 短链或 BV/av 号。',
                    parent=self)
            except Exception:
                pass
            return
        existing = {self.tree.item(i, 'values')[4]
                    for i in self.tree.get_children()}
        if s in existing:
            self.log('该B站视频已在列表中')
        else:
            self._insert(s, existing)
            self.log('已添加B站视频: %s' % s)
        if text is None and var is not None:
            var.set('')
        self._update_count()

    def add_files(self):
        if getattr(self.settings, 'category', 'audio') == 'bili':
            self._add_bili()
            return
        paths = filedialog.askopenfilenames(title='选择文件',
                                            filetypes=self._cat_filetypes())
        self._add_paths(paths)

    def add_folder(self):
        if getattr(self.settings, 'category', 'audio') == 'bili':
            self._add_bili()
            return
        d = filedialog.askdirectory(title='选择文件夹')
        if d:
            self._add_paths([d])

    def _add_paths(self, paths):
        added = 0
        existing = {self.tree.item(i, 'values')[4] for i in self.tree.get_children()}
        for p in paths:
            if os.path.isdir(p):
                for f in self._walk(p):
                    added += self._insert(f, existing)
            else:
                added += self._insert(p, existing)
        if added:
            self.log('已添加 %d 个文件' % added)
        elif paths:
            self.log('没有新文件被添加 (不支持的格式或已在列表中)')
        self._update_count()

    def _update_count(self):
        n = len(self.tree.get_children())
        self.lbl_count.configure(text='共 %d 个文件' % n)
        self._show_empty(n == 0)

    def _walk(self, d):
        out = []
        for root, _dirs, names in os.walk(d):
            for n in sorted(names):
                if n.startswith('.~'):
                    continue
                p = os.path.join(root, n)
                if converter.accepts(p, getattr(self.settings, 'category', 'audio')):
                    out.append(p)
        return out

    def _insert(self, path, existing):
        if path in existing:
            return 0
        existing.add(path)
        kind = converter.classify(path)
        if kind == 'unknown':
            mk = media.media_kind(path)
            if mk:
                kind = mk
        label = KIND_LABEL.get(kind, '?')
        self.tree.insert('', 'end',
                         values=(os.path.basename(path), label, '等待', '', path))
        return 1

    def remove_selected(self):
        for i in self.tree.selection():
            self.tree.delete(i)
        self._update_count()

    def clear_list(self):
        self.tree.delete(*self.tree.get_children())
        self._update_count()

    def pick_out(self):
        d = filedialog.askdirectory(title='选择输出目录')
        if d:
            self.var_out.set(d)

    # -------------------------------------------------------------- 转换
    def start(self):
        if self.worker and self.worker.is_alive():
            return
        items = self.tree.get_children()
        if not items:
            messagebox.showinfo('提示', '请先添加文件。')
            return
        self._sync_settings_from_ui()
        self._save_settings()
        try:
            get_ffmpeg()
        except FfmpegError as e:
            messagebox.showerror('缺少 ffmpeg', str(e))
            return
        for i in items:
            self.tree.set(i, 'status', '等待')
            self.tree.set(i, 'progress', '')
            self.tree.item(i, tags=())
        self._cancel.clear()
        self.btn_start.configure(state='disabled')
        self.btn_cancel.configure(state='normal')
        self.progress.configure(value=0)
        paths = [self.tree.item(i, 'values')[4] for i in items]
        self.worker = threading.Thread(target=self._run, args=(items, paths),
                                       daemon=True)
        self.worker.start()

    def _run(self, items, paths):
        q = self.queue
        total = len(paths)

        def file_cb(idx, frac, msg):
            q.put(('progress', idx, frac, msg))

        def result_cb(idx, r):
            q.put(('result', idx, r))

        def log(msg):
            q.put(('log', str(msg)))

        try:
            results = converter.convert_batch(
                paths, self.settings, result_cb=result_cb,
                file_progress_cb=file_cb, log=log,
                cancel=self._cancel.is_set)
        except Exception as e:
            log('批量转换异常: %r' % e)
            results = []
        done = sum(1 for r in results if r['status'] in ('ok', 'copied'))
        err = sum(1 for r in results if r['status'] == 'error')
        q.put(('finished', done, err, total))

    def cancel(self):
        self._cancel.set()
        self.log('正在取消 (当前文件完成后停止)…')

    def _poll_queue(self):
        try:
            while True:
                msg = self.queue.get_nowait()
                kind = msg[0]
                if kind == 'log':
                    self.log(msg[1])
                elif kind == 'progress':
                    _t, idx, frac, text = msg
                    items = self.tree.get_children()
                    if idx < len(items):
                        i = items[idx]
                        self.tree.set(i, 'progress',
                                      '%d%% %s' % (int(frac * 100), text))
                        self.tree.set(i, 'status', '转换中')
                        self.tree.item(i, tags=('run',))
                        self.tree.see(i)
                        self.progress.configure(
                            value=(idx + frac) / len(items) * 100)
                        self.var_status.set('文件 %d/%d' % (idx + 1, len(items)))
                elif kind == 'result':
                    _t, idx, r = msg
                    items = self.tree.get_children()
                    if idx < len(items):
                        i = items[idx]
                        st = r['status']
                        tag = {'ok': 'ok', 'copied': 'ok', 'error': 'error',
                               'skipped': 'skip'}.get(st, '')
                        self.tree.set(i, 'status',
                                      {'ok': '完成', 'copied': '完成(复制)',
                                       'error': '失败', 'skipped': '跳过'}.get(st, st))
                        self.tree.set(i, 'progress', r.get('message', '')[:120])
                        self.tree.item(i, tags=(tag,) if tag else ())
                        if st == 'error':
                            self.log('失败 %s: %s' % (os.path.basename(r['input']),
                                                     r['message']))
                elif kind == 'finished':
                    _t, done, err, total = msg
                    self.btn_start.configure(state='normal')
                    self.btn_cancel.configure(state='disabled')
                    self.progress.configure(value=100)
                    self.var_status.set('完成 %d/%d, 失败 %d' % (done, total, err))
                    self.log('=== 结束: 成功 %d, 失败 %d, 共 %d ===' % (done, err, total))
                    if err == 0 and done:
                        messagebox.showinfo('转换完成',
                                            '全部转换完成 (%d 个文件)' % done)
        except queue.Empty:
            pass
        self.after(100, self._poll_queue)

    def log(self, msg):
        self.log_text.configure(state='normal')
        self.log_text.insert('end', msg.rstrip() + '\n')
        self.log_text.see('end')
        self.log_text.configure(state='disabled')

    def _on_close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno('确认', '转换仍在进行, 确定退出?'):
                return
            self._cancel.set()
        # 退出前把界面上的输出目录等输入写回设置,
        # 否则未点"开始转换"直接退出时输出文件夹不会保存。
        try:
            self._sync_settings_from_ui()
        except Exception:
            pass
        self._save_settings()
        self.destroy()


def _enable_dpi_awareness():
    """声明 DPI 感知, 避免系统对窗口做位图拉伸 (边缘发虚/毛刺)。"""
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def main():
    _enable_dpi_awareness()
    app = App()
    app.mainloop()


if __name__ == '__main__':
    main()
