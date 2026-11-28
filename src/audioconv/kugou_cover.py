# -*- coding: utf-8 -*-
"""酷狗本地专辑封面找回。

酷狗客户端把专辑封面缓存在
``%APPDATA%\\KuGou8\\ImagesCache\\AlbumImg\\<歌手># <专辑>_<专辑ID>\\<尺寸>\\<时间戳>.jpg``。
kgg/kgm 解密得到的音频往往只带标题/艺术家/专辑文字标签而不带内嵌封面,
这里按专辑名(必要时结合歌手)到该缓存目录找回原始封面, 供转换时嵌入,
从而"封面保持原有的"。
"""
import os
import re

_CACHE_SUB = os.path.join('KuGou8', 'ImagesCache', 'AlbumImg')


def _cache_roots():
    roots = []
    appdata = os.environ.get('APPDATA')
    if appdata:
        roots.append(os.path.join(appdata, _CACHE_SUB))
    # 兼容自定义数据目录: 酷狗安装盘符下的 KuGou8
    for drive in ('C:', 'D:', 'E:'):
        p = os.path.join(drive + os.sep, 'KuGou8', 'ImagesCache', 'AlbumImg')
        if p not in roots:
            roots.append(p)
    return roots


def _norm(s):
    return re.sub(r'\s+', ' ', (s or '').strip().lower())


def _split_dir(name):
    """'Stevie Hoang# The Collection_12601447' -> (artist, album)。"""
    if '# ' in name:
        artist, rest = name.split('# ', 1)
    elif '#' in name:
        artist, rest = name.split('#', 1)
    else:
        return '', name
    album = rest.rsplit('_', 1)[0] if '_' in rest else rest
    return artist.strip(), album.strip()


def find_cover(tags, roots=None):
    """按标签到酷狗封面缓存找原始专辑封面, 返回图片路径或 None。"""
    album = _norm((tags or {}).get('album'))
    artist = _norm((tags or {}).get('artist'))
    if not album:
        return None
    best = None
    best_score = -1
    for root in (roots if roots is not None else _cache_roots()):
        try:
            entries = os.listdir(root)
        except OSError:
            continue
        for name in entries:
            dpath = os.path.join(root, name)
            if not os.path.isdir(dpath):
                continue
            d_artist, d_album = _split_dir(name)
            if _norm(d_album) != album:
                continue
            score = 1
            if artist and _norm(d_artist) == artist:
                score += 2
            # 尺寸子目录越大越清晰 (480 > 120)
            try:
                sizes = [int(s) for s in os.listdir(dpath)
                         if s.isdigit() and os.path.isdir(os.path.join(dpath, s))]
            except OSError:
                sizes = []
            size = max(sizes) if sizes else 0
            score += min(size, 1000) / 1000.0
            cand = _pick_image(dpath, size)
            if cand and score > best_score:
                best, best_score = cand, score
    return best


def _pick_image(dpath, size):
    dirs = []
    if size:
        dirs.append(os.path.join(dpath, str(size)))
    try:
        for s in sorted(os.listdir(dpath), reverse=True):
            p = os.path.join(dpath, s)
            if os.path.isdir(p) and p not in dirs:
                dirs.append(p)
    except OSError:
        return None
    for d in dirs:
        try:
            files = [f for f in os.listdir(d)
                     if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))]
        except OSError:
            continue
        if files:
            files.sort()
            return os.path.join(d, files[-1])
    return None