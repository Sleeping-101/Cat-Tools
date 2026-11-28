# -*- coding: utf-8 -*-
"""哔哩哔哩视频音频下载并转 MP3。

流程: 识别/解析输入 (BV/av/视频链接/b23 短链) -> 取视频信息 (view API)
-> WBI 签名取播放地址 (playurl) -> 选最高码率 DASH 音频 -> 下载 m4s
-> ffmpeg 转 MP3 (写入 title/artist 标签)。

仅依赖标准库 + 同包 ffmpeg_util / converter。converter 的 bili 分类支持
由本模块在导入时注册 (见文件末尾 _register_converter)。
"""
import gzip
import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request
import zlib

from . import ffmpeg_util

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
REFERER = 'https://www.bilibili.com/'

BV_RE = re.compile(r'BV[0-9A-Za-z]{10}')
AV_RE = re.compile(r'\bav(\d+)\b', re.I)
_EXT_RE = re.compile(r'\.[A-Za-z0-9]{1,5}$')

_MIXIN_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]


class BiliError(Exception):
    pass


# ---------------------------------------------------------------------------
# 输入识别 / 解析
# ---------------------------------------------------------------------------
def is_bili_input(s) -> bool:
    s = (s or '').strip()
    if not s:
        return False
    # 守卫: 非 http 且形如普通文件名 (带 1~5 位字母扩展名) 不误判,
    # 例如 av123.mp3 / song.mp3。
    if not s.lower().startswith('http') and _EXT_RE.search(s):
        return False
    return bool(BV_RE.search(s) or AV_RE.search(s)
                or 'bilibili.com/video/' in s or 'b23.tv/' in s)


def parse_input(s):
    s = (s or '').strip()
    if 'b23.tv/' in s:
        try:
            req = urllib.request.Request(
                s, headers={'User-Agent': UA, 'Referer': REFERER})
            with urllib.request.urlopen(req, timeout=30) as resp:
                s = resp.geturl()
        except Exception:
            pass
    m = BV_RE.search(s)
    if m:
        return ('bvid', m.group(0))
    m = AV_RE.search(s)
    if m:
        return ('aid', m.group(1))
    raise BiliError('无法识别的 B 站输入: %s' % s)


# ---------------------------------------------------------------------------
# HTTP 工具
# ---------------------------------------------------------------------------
def _get(url, cookies=None) -> bytes:
    headers = {'User-Agent': UA, 'Referer': REFERER,
               'Accept-Encoding': 'gzip, deflate'}
    if cookies:
        headers['Cookie'] = cookies
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
        enc = (resp.headers.get('Content-Encoding') or '').lower()
    if 'gzip' in enc:
        data = gzip.decompress(data)
    elif 'deflate' in enc:
        try:
            data = zlib.decompress(data)
        except zlib.error:
            data = zlib.decompress(data, -zlib.MAX_WBITS)
    return data


def _get_json(url, cookies=None):
    return json.loads(_get(url, cookies=cookies).decode('utf-8'))


# ---------------------------------------------------------------------------
# WBI 签名
# ---------------------------------------------------------------------------
def _mixin_key() -> str:
    nav = _get_json('https://api.bilibili.com/x/web-interface/nav')
    wbi = nav['data']['wbi_img']
    img = wbi['img_url'].rsplit('/', 1)[-1].split('.')[0]
    sub = wbi['sub_url'].rsplit('/', 1)[-1].split('.')[0]
    raw = img + sub
    return ''.join(raw[i] for i in _MIXIN_TAB)[:32]


def _wbi_sign(params) -> str:
    params = dict(params)
    params['wts'] = int(time.time())
    query = urllib.parse.urlencode(sorted(params.items()))
    w_rid = hashlib.md5((query + _mixin_key()).encode('utf-8')).hexdigest()
    return query + '&w_rid=' + w_rid


def _buvid() -> str:
    j = _get_json('https://api.bilibili.com/x/frontend/finger/spi')
    return j['data']['b_3']


# ---------------------------------------------------------------------------
# 视频信息 / 选流
# ---------------------------------------------------------------------------
def fetch_info(kind, vid):
    if kind == 'bvid':
        url = 'https://api.bilibili.com/x/web-interface/view?bvid=' + vid
    else:
        url = 'https://api.bilibili.com/x/web-interface/view?aid=' + vid
    j = _get_json(url)
    if j.get('code') != 0:
        raise BiliError(j.get('message') or '获取视频信息失败')
    d = j['data']
    info = {
        'title': d.get('title', ''),
        'owner': (d.get('owner') or {}).get('name', ''),
        'cid': d.get('cid'),
        'bvid': d.get('bvid'),
    }
    buvid = _buvid()
    params = {'bvid': info['bvid'], 'cid': info['cid'], 'qn': 64, 'fnval': 16,
              'fourk': 1, 'platform': 'pc', 'web_location': 1550101}
    query = _wbi_sign(params)
    play = _get_json('https://api.bilibili.com/x/player/wbi/playurl?' + query,
                     cookies='buvid3=' + buvid)
    return info, play


def pick_audio(play):
    try:
        audios = play['data']['dash']['audio']
    except (KeyError, TypeError):
        audios = None
    if not audios:
        raise BiliError('未找到可用音频流')
    best = max(audios, key=lambda a: a.get('bandwidth', 0))
    urls = []
    for u in [best.get('baseUrl')] + list(best.get('backupUrl') or []):
        if u and u not in urls:
            urls.append(u)
    if not urls:
        raise BiliError('未找到可用音频流')
    return urls, best.get('bandwidth', 0)


def download_stream(urls, dst, progress_cb=None):
    last_err = None
    for url in urls:
        try:
            req = urllib.request.Request(
                url, headers={'User-Agent': UA, 'Referer': REFERER})
            with urllib.request.urlopen(req, timeout=120) as resp:
                total = int(resp.headers.get('Content-Length') or 0)
                done = 0
                with open(dst, 'wb') as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        done += len(chunk)
                        if progress_cb:
                            try:
                                progress_cb(done, total)
                            except Exception:
                                pass
            return dst
        except Exception as e:  # noqa: BLE001 - 逐 CDN 重试
            last_err = e
            continue
    raise BiliError('音频下载失败: %s' % last_err)


def safe_name(s) -> str:
    return re.sub(r'[\\/:*?"<>|]', '_', s or '')


# ---------------------------------------------------------------------------
# 下载并转 MP3
# ---------------------------------------------------------------------------
def download_mp3(input, outdir, bitrate='320k', progress_cb=None, log=None):
    # 延迟导入 converter, 避免顶层循环导入。
    from . import converter

    log = log or (lambda *a: None)
    kind, vid = parse_input(input)
    info, play = fetch_info(kind, vid)
    title = info['title']
    owner = info['owner']
    urls, _bw = pick_audio(play)
    os.makedirs(outdir, exist_ok=True)
    tmp = os.path.join(outdir, '.~bili_%s.m4s' % vid)
    try:
        log('下载音频: %s' % title)
        download_stream(urls, tmp, progress_cb=progress_cb)
        out = converter.unique_output_path(outdir, safe_name(title), '.mp3')
        ffmpeg_util.transcode_to_mp3(
            tmp, out, bitrate=bitrate,
            tags={'title': title, 'artist': owner, 'album_artist': owner})
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass
    return out, title, owner


# ---------------------------------------------------------------------------
# 向 converter 注册 bili 分类支持 (幂等, 不改动 converter 源码)。
#
# 兼容两种情形:
#  1) converter 未内置 bili 分支 (本 checkout 原始状态): 以包装方式扩展
#     classify/accepts, 使 classify(BV...)=='bili'、accepts(path,'bili') 成立。
#  2) converter 已原生支持 bili (并可能 `from . import bili`): 检测到原生
#     支持即退让, 不重复包装, 避免覆盖对方实现。
#
# 循环导入安全: 若 converter 尚处部分初始化 (classify/accepts 未定义),
# 直接跳过; 任何异常都吞掉, 绝不影响 bili 自身导入。
# ---------------------------------------------------------------------------
def _register_converter():
    try:
        from . import converter as _conv
        if getattr(_conv, '_bili_registered', False):
            return
        # converter 部分初始化 (循环导入中) -> 跳过, 待其原生支持或后续导入处理。
        if not hasattr(_conv, 'classify') or not hasattr(_conv, 'accepts'):
            return
        # converter 已原生识别 bili -> 退让, 不包装。
        try:
            if _conv.classify('BV1GJ411x7h7') == 'bili':
                _conv._bili_registered = True
                return
        except Exception:
            pass
        _orig_classify = _conv.classify

        def classify(path):
            if is_bili_input(path):
                return 'bili'
            return _orig_classify(path)

        def accepts(path, category='audio'):
            if category == 'bili':
                return is_bili_input(path)
            return _orig_classify(path) != 'unknown'

        _conv.classify = classify
        _conv.accepts = accepts
        _conv._bili_registered = True
    except Exception:
        return


_register_converter()
