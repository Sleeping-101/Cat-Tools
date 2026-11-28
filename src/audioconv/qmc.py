# -*- coding: utf-8 -*-
"""QQ 音乐 QMC 解码器 (qmc0/qmc3/qmcflac/qmcogg, mflac/mgg/mmp4/bkc/tkm 全家族)。

算法以 unlock-music (qmc.ts/qmc_cipher.ts/qmc_key.ts) 为准, 官方黄金向量验证通过:
- 统一入口 decode_file(): 先检测文件内嵌 ekey (STag头/QTag尾/raw尾/musicex尾),
  检测到则派生密钥解密 (<=300B Map / >300B RC4); 未检测到或解密结果不可识别时
  回退 v1 静态掩码 (um 对 keySize>=0x400 的语义), 覆盖 qmc0/tkm/bkc* 等 v1 文件。
- v1 静态掩码: mask[eff]=QMC1_STATIC_BOX[(eff^2+27)&0xff], eff=offset>0x7fff 时取模。
- musicex 布局无内嵌密钥, 需 QQ 音乐 VIP Cookie 在线取 ekey。
"""
import base64
import json
import math
import os
import re
import struct
import urllib.request

from . import tea
from .qmc2 import make_qmc_cipher, Qmc2Rc4Cipher  # noqa: F401 (RC4 复用)

try:
    import numpy as _np
except ImportError:  # pragma: no cover
    _np = None

V1_OFFSET_BOUNDARY = 0x7FFF

# v1 家族 (无内嵌 key 时静态掩码; um HandlerMap version=1 + OpenConverter v1)
EXT_MAP_V1 = {
    '.qmc0': 'mp3', '.qmc1': 'mp3', '.qmc2': 'mp3', '.qmc3': 'mp3',
    '.qmc4': 'mp3', '.qmc6': 'mp3', '.qmc8': 'mp3',
    '.qmcflac': 'flac', '.qmcogg': 'ogg',
    '.tkm': 'm4a',
    '.bkcmp3': 'mp3', '.bkcflac': 'flac',
    '.666c6163': 'flac', '.6d7033': 'mp3', '.6f6767': 'ogg',
    '.6d3461': 'm4a', '.776176': 'wav',
}
# v2 家族 (内嵌 ekey; 检测不到时同样回退静态掩码)
EXT_MAP_V2 = {
    '.mflac': 'flac', '.mflac0': 'flac', '.mflac2': 'flac', '.mflac4': 'flac',
    '.mflach': 'flac', '.mflaco': 'flac',
    '.mgg': 'ogg', '.mgg0': 'ogg', '.mgg1': 'ogg', '.mgg2': 'ogg',
    '.mgg4': 'ogg', '.mggl': 'ogg', '.mggl0': 'ogg', '.mggh': 'ogg',
    '.mmp4': 'm4a', '.qqma': 'm4a',
    '.bkc': 'mp3', '.bkcogg': 'ogg', '.bkcm4a': 'm4a', '.bkcwav': 'wav',
    '.bkcwma': 'wma', '.bkcape': 'ape', '.bkcaac': 'aac',
}
EXT_MAP = dict(EXT_MAP_V1)
EXT_MAP.update(EXT_MAP_V2)

QMC1_STATIC_BOX = bytes([
    0x77, 0x48, 0x32, 0x73, 0xDE, 0xF2, 0xC0, 0xC8, 0x95, 0xEC, 0x30, 0xB2, 0x51, 0xC3, 0xE1, 0xA0,
    0x9E, 0xE6, 0x9D, 0xCF, 0xFA, 0x7F, 0x14, 0xD1, 0xCE, 0xB8, 0xDC, 0xC3, 0x4A, 0x67, 0x93, 0xD6,
    0x28, 0xC2, 0x91, 0x70, 0xCA, 0x8D, 0xA2, 0xA4, 0xF0, 0x08, 0x61, 0x90, 0x7E, 0x6F, 0xA2, 0xE0,
    0xEB, 0xAE, 0x3E, 0xB6, 0x67, 0xC7, 0x92, 0xF4, 0x91, 0xB5, 0xF6, 0x6C, 0x5E, 0x84, 0x40, 0xF7,
    0xF3, 0x1B, 0x02, 0x7F, 0xD5, 0xAB, 0x41, 0x89, 0x28, 0xF4, 0x25, 0xCC, 0x52, 0x11, 0xAD, 0x43,
    0x68, 0xA6, 0x41, 0x8B, 0x84, 0xB5, 0xFF, 0x2C, 0x92, 0x4A, 0x26, 0xD8, 0x47, 0x6A, 0x7C, 0x95,
    0x61, 0xCC, 0xE6, 0xCB, 0xBB, 0x3F, 0x47, 0x58, 0x89, 0x75, 0xC3, 0x75, 0xA1, 0xD9, 0xAF, 0xCC,
    0x08, 0x73, 0x17, 0xDC, 0xAA, 0x9A, 0xA2, 0x16, 0x41, 0xD8, 0xA2, 0x06, 0xC6, 0x8B, 0xFC, 0x66,
    0x34, 0x9F, 0xCF, 0x18, 0x23, 0xA0, 0x0A, 0x74, 0xE7, 0x2B, 0x27, 0x70, 0x92, 0xE9, 0xAF, 0x37,
    0xE6, 0x8C, 0xA7, 0xBC, 0x62, 0x65, 0x9C, 0xC2, 0x08, 0xC9, 0x88, 0xB3, 0xF3, 0x43, 0xAC, 0x74,
    0x2C, 0x0F, 0xD4, 0xAF, 0xA1, 0xC3, 0x01, 0x64, 0x95, 0x4E, 0x48, 0x9F, 0xF4, 0x35, 0x78, 0x95,
    0x7A, 0x39, 0xD6, 0x6A, 0xA0, 0x6D, 0x40, 0xE8, 0x4F, 0xA8, 0xEF, 0x11, 0x1D, 0xF3, 0x1B, 0x3F,
    0x3F, 0x07, 0xDD, 0x6F, 0x5B, 0x19, 0x30, 0x19, 0xFB, 0xEF, 0x0E, 0x37, 0xF0, 0x0E, 0xCD, 0x16,
    0x49, 0xFE, 0x53, 0x47, 0x13, 0x1A, 0xBD, 0xA4, 0xF1, 0x40, 0x19, 0x60, 0x0E, 0xED, 0x68, 0x09,
    0x06, 0x5F, 0x4D, 0xCF, 0x3D, 0x1A, 0xFE, 0x20, 0x77, 0xE4, 0xD9, 0xDA, 0xF9, 0xA4, 0x2B, 0x76,
    0x1C, 0x71, 0xDB, 0x00, 0xBC, 0xFD, 0x0C, 0x6C, 0xA5, 0x47, 0xF7, 0xF6, 0x00, 0x79, 0x4A, 0x11,
])

# v1 静态掩码表 (um StaticCipher): mask[eff]=box[(eff*eff+27)&0xff], eff<=0x7fff
V1_STATIC_TABLE = bytes(QMC1_STATIC_BOX[(eff * eff + 27) & 0xFF] for eff in range(0x8000))
if _np is not None:
    _NP_V1_TABLE = _np.frombuffer(V1_STATIC_TABLE, dtype=_np.uint8)

# 周期 256 基模式 (数学上 V1_STATIC_TABLE[eff]=V1_BASE[eff&0xff] 对 eff<0x7fff 成立)
V1_BASE = bytes(QMC1_STATIC_BOX[(j * j + 27) & 0xFF] for j in range(256))

MIX_KEY_1 = bytes([0x33, 0x38, 0x36, 0x5A, 0x4A, 0x59, 0x21, 0x40,
                   0x23, 0x2A, 0x24, 0x25, 0x5E, 0x26, 0x29, 0x28])
# um qmc_key.ts mixKey2 (= kgg ekey.js V2_KEY_2, 已用真实样本与官方源码双重确认)
MIX_KEY_2 = bytes([0x2A, 0x2A, 0x23, 0x21, 0x28, 0x23, 0x24, 0x25,
                   0x26, 0x5E, 0x61, 0x31, 0x63, 0x5A, 0x2C, 0x54])

EKEY_RE = re.compile(r'^[A-Za-z0-9+/=]+$')
MAX_EKEY_LEN = 0xFFFF
MIN_TAIL_CONTAINER_LEN = 0x20

_MUSICEX_COOKIE_MSG = ('此文件由新版 QQ 音乐客户端加密 (musicex)，文件内没有内嵌密钥。'
                       '请在设置中提供 QQ 音乐 VIP 账号 Cookie 后重试。')
_STAG_TAIL_MSG = ('检测到 QQ 音乐 STag 尾部变体格式（文件含 STag 但无内嵌密钥，当前版本暂不支持该变体转换）。')


class QmcError(Exception):
    pass


# ---------------------------------------------------------------------------
# V1
# ---------------------------------------------------------------------------
def _apply_v1_mask(buf: bytearray, start: int) -> None:
    """um StaticCipher: offset>0x7fff 时 offset%=0x7fff 再查表 XOR。"""
    n = len(buf)
    if n == 0:
        return
    if _np is not None:
        arr = _np.frombuffer(buf, dtype=_np.uint8, count=n).copy()
        o = start + _np.arange(n, dtype=_np.int64)
        eff = _np.where(o <= V1_OFFSET_BOUNDARY, o, o % V1_OFFSET_BOUNDARY)
        arr ^= _NP_V1_TABLE[eff]
        buf[:] = arr.tobytes()
        return
    table = V1_STATIC_TABLE
    for i in range(n):
        o = start + i
        if o > V1_OFFSET_BOUNDARY:
            o %= V1_OFFSET_BOUNDARY
        buf[i] ^= table[o]


def decrypt_v1_buffer(data: bytes) -> bytes:
    out = bytearray(data)
    _apply_v1_mask(out, 0)
    return bytes(out)


# ---------------------------------------------------------------------------
# V2 key 派生
# ---------------------------------------------------------------------------
def simple_make_key(salt: float, length: int) -> bytes:
    return bytes(int(abs(math.tan(salt + i * 0.1)) * 100.0) & 0xFF for i in range(length))


def decrypt_v2_key(key_buf: bytes) -> bytes:
    if len(key_buf) >= 18 and key_buf[:18] == b'QQMusic EncV2,Key:':
        out = tea.decrypt_tencent_tea(key_buf[18:], MIX_KEY_1)
        out = tea.decrypt_tencent_tea(out, MIX_KEY_2)
        key_dec = base64.b64decode(out.decode('ascii'))
        if len(key_dec) < 16:
            raise QmcError('EncV2 key decode failed')
        return key_dec
    return key_buf


def qmc_derive_key(b64_string: str) -> bytes:
    raw_dec = base64.b64decode(b64_string)
    if len(raw_dec) < 16:
        return raw_dec
    original = raw_dec
    try:
        raw_dec = decrypt_v2_key(raw_dec)
        simple_key = simple_make_key(106, 8)
        tea_key = bytearray(16)
        for i in range(8):
            tea_key[i << 1] = simple_key[i]
            tea_key[(i << 1) + 1] = raw_dec[i]
        sub = tea.decrypt_tencent_tea(raw_dec[8:], bytes(tea_key))
        return raw_dec[:8] + sub
    except Exception:
        return original


# ---------------------------------------------------------------------------
# ekey 检测 (容器布局)
# ---------------------------------------------------------------------------
def _strip_nul(s: str) -> str:
    return re.sub(r'\0+$', '', s)


def _parse_musicex_tail(tail: bytes, audio_len: int):
    if len(tail) < 184:
        raise QmcError(_MUSICEX_COOKIE_MSG)
    song_mid = _strip_nul(tail[28:88].decode('utf-16-le', errors='replace'))
    filename = _strip_nul(tail[88:184].decode('utf-16-le', errors='replace'))
    file_mid = re.sub(r'\.(mflac|mgg)$', '', filename, flags=re.IGNORECASE)
    return {'format': 'musicex', 'song_mid': song_mid, 'file_mid': file_mid,
            'audio_offset': 0, 'audio_len': audio_len}


def detect_key(buf: bytes):
    """整块缓冲检测 ekey 布局。返回 dict 或 None (无内嵌 key)。"""
    length = len(buf)
    if length < 0x18:
        return None
    # 1. STag 头
    if buf[:4] == b'STag':
        ekey_len = struct.unpack_from('<I', buf, 0x14)[0]
        audio_offset = 0x18 + ekey_len
        if 0 < ekey_len <= MAX_EKEY_LEN and audio_offset < length:
            ekey = buf[0x18:audio_offset].decode('ascii', errors='replace').strip()
            if EKEY_RE.match(ekey):
                return {'ekey': ekey, 'audio_offset': audio_offset,
                        'audio_len': length - audio_offset}
        return None
    tail4 = buf[length - 4:].decode('ascii', errors='replace')
    # 2. musicex 尾
    if buf[length - 8:] == b'musicex\x00':
        tail_size = struct.unpack_from('<I', buf, length - 16)[0]
        if 0 < tail_size < length - 16:
            tail = buf[length - 16 - tail_size:length - 16]
            return _parse_musicex_tail(tail, length - 16 - tail_size)
        raise QmcError(_MUSICEX_COOKIE_MSG)
    # 3. STag 尾 (无内嵌 key)
    if tail4 == 'STag' and length >= MIN_TAIL_CONTAINER_LEN:
        raise QmcError(_STAG_TAIL_MSG)
    # 4. QTag 尾
    if tail4 == 'QTag':
        meta_len = struct.unpack_from('>I', buf, length - 8)[0]
        if 0 < meta_len < length - 8:
            audio_len = length - 8 - meta_len
            raw_meta = buf[audio_len:length - 8].decode('utf-8', errors='replace')
            ekey = raw_meta.split(',')[0].strip()
            if ekey and EKEY_RE.match(ekey):
                return {'ekey': ekey, 'audio_offset': 0, 'audio_len': audio_len}
        return None
    # 5. raw ekey 尾
    raw_len = struct.unpack_from('<I', buf, length - 4)[0]
    if 0 < raw_len <= MAX_EKEY_LEN and raw_len < length - 4:
        audio_len = length - 4 - raw_len
        ekey = buf[audio_len:length - 4].decode('ascii', errors='replace').strip()
        if EKEY_RE.match(ekey):
            return {'ekey': ekey, 'audio_offset': 0, 'audio_len': audio_len}
    return None


def detect_key_file(f, size: int):
    """流式版 detect_key: f 为已打开的二进制文件对象 (随机可读)。"""
    if size < 0x18:
        return None
    f.seek(0)
    head = f.read(4)
    if head == b'STag':
        f.seek(0x14)
        ekey_len = struct.unpack('<I', f.read(4))[0]
        audio_offset = 0x18 + ekey_len
        if 0 < ekey_len <= MAX_EKEY_LEN and audio_offset < size:
            f.seek(0x18)
            ekey = f.read(ekey_len).decode('ascii', errors='replace').strip()
            if EKEY_RE.match(ekey):
                return {'ekey': ekey, 'audio_offset': audio_offset,
                        'audio_len': size - audio_offset}
        return None
    tail_start = max(0, size - 16)
    f.seek(tail_start)
    tail16 = f.read(min(16, size))
    tail4 = tail16[-4:].decode('ascii', errors='replace')
    if len(tail16) >= 8 and tail16[-8:] == b'musicex\x00':
        tail_size = struct.unpack_from('<I', tail16, len(tail16) - 16)[0]
        if 0 < tail_size < size - 16:
            f.seek(size - 16 - tail_size)
            tail = f.read(tail_size)
            return _parse_musicex_tail(tail, size - 16 - tail_size)
        raise QmcError(_MUSICEX_COOKIE_MSG)
    if tail4 == 'STag' and size >= MIN_TAIL_CONTAINER_LEN:
        raise QmcError(_STAG_TAIL_MSG)
    if tail4 == 'QTag':
        meta_len = struct.unpack_from('>I', tail16, len(tail16) - 8)[0]
        if 0 < meta_len < size - 8:
            audio_len = size - 8 - meta_len
            f.seek(audio_len)
            raw_meta = f.read(meta_len).decode('utf-8', errors='replace')
            ekey = raw_meta.split(',')[0].strip()
            if ekey and EKEY_RE.match(ekey):
                return {'ekey': ekey, 'audio_offset': 0, 'audio_len': audio_len}
        return None
    raw_len = struct.unpack_from('<I', tail16, len(tail16) - 4)[0]
    if 0 < raw_len <= MAX_EKEY_LEN and raw_len < size - 4:
        audio_len = size - 4 - raw_len
        f.seek(audio_len)
        ekey = f.read(raw_len).decode('ascii', errors='replace').strip()
        if EKEY_RE.match(ekey):
            return {'ekey': ekey, 'audio_offset': 0, 'audio_len': audio_len}
    return None


# ---------------------------------------------------------------------------
# 在线取 ekey (musicex 布局, 需 QQ 音乐 Cookie)
# ---------------------------------------------------------------------------
def _extract_uin(cookie: str) -> str:
    for pat in (r'qqmusic_uin=o?(\d+)', r'(?:^|;\s*)uin=o?(\d+)',
                r'qm_hideuin=o?(\d+)', r'uid=o?(\d+)', r'ptui_loginuin=o?([^;]+)'):
        m = re.search(pat, cookie)
        if m:
            return re.sub(r'^o0*', '', m.group(1))
    return ''


def fetch_ekey_from_api(song_mid: str, file_mid: str, cookie: str,
                        qq_guid: str = None, timeout: int = 15):
    if not cookie:
        return None
    uin = _extract_uin(cookie).lstrip('0')
    if not uin:
        return None
    if not qq_guid:
        m = re.search(r'qqmusic_guid=([^;]+)', cookie)
        qq_guid = m.group(1) if m else '10000'
    ext = '.mflac' if file_mid.startswith('F0') else '.mgg'
    request_data = {
        'comm': {
            'cv': 4747474, 'ct': 24, 'format': 'json',
            'inCharset': 'utf-8', 'outCharset': 'utf-8',
            'notice': 0, 'platform': 'yqq.json', 'needNewCode': 1,
            'uin': uin, 'g_tk_new_20200303': 5381, 'g_tk': 5381,
        },
        'req_1': {
            'module': 'vkey.GetVkeyServer',
            'method': 'CgiGetVkey',
            'param': {
                'filename': [file_mid + ext],
                'guid': qq_guid,
                'songmid': [song_mid],
                'songtype': [0],
                'uin': uin,
                'loginflag': 1,
                'platform': '20',
            },
        },
    }
    body = json.dumps(request_data).encode('utf-8')
    req = urllib.request.Request(
        'https://u.y.qq.com/cgi-bin/musicu.fcg', data=body, method='POST',
        headers={'Content-Type': 'application/json', 'Cookie': cookie,
                 'User-Agent': 'QQMusic/21'})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        result = json.loads(resp.read().decode('utf-8'))
    midurlinfo = (result.get('req_1') or {}).get('data', {}).get('midurlinfo')
    if midurlinfo:
        ekey = midurlinfo[0].get('ekey')
        if ekey:
            return ekey
        raise QmcError('QQ 音乐 API 拒绝了请求 (Cookie 可能已过期或非 VIP): %s'
                       % json.dumps((result.get('req_1') or {}).get('data', {}),
                                    ensure_ascii=False)[:300])
    raise QmcError('QQ 音乐 API 响应无效: %s' % json.dumps(result, ensure_ascii=False)[:300])


# ---------------------------------------------------------------------------
# 音频格式嗅探
# ---------------------------------------------------------------------------
def detect_audio_format(audio: bytes):
    if len(audio) < 4:
        return None
    if audio[:3] == b'ID3':
        return 'mp3'
    if audio[:4] == b'fLaC':
        return 'flac'
    if audio[:4] == b'OggS':
        return 'ogg'
    if audio[:4] == b'RIFF':
        return 'wav'
    if audio[0] == 0xFF and (audio[1] & 0xE0) == 0xE0:
        return 'mp3'
    if len(audio) >= 8 and audio[4:8] == b'ftyp':
        return 'm4a'
    return None


# ---------------------------------------------------------------------------
# 文件级解密入口 (流式)
# ---------------------------------------------------------------------------
def _stream_decrypt(fin, start, audio_len, fout, decrypt_chunk, progress_cb=None):
    CHUNK = 64 * 1024
    offset = 0
    probe = b''
    while offset < audio_len:
        data = fin.read(min(CHUNK, audio_len - offset))
        if not data:
            break
        buf = bytearray(data)
        decrypt_chunk(buf, offset)
        if len(probe) < 16:
            probe += bytes(buf[:16 - len(probe)])
        fout.write(buf)
        offset += len(buf)
        if progress_cb:
            progress_cb(offset, audio_len)
    return probe


def decode_v1_file(input_path: str, output_path: str, progress_cb=None) -> str:
    """纯静态掩码解密 (v1 文件) -> output_path, 返回嗅探格式。"""
    ext = os.path.splitext(input_path)[1].lower()
    hint = EXT_MAP.get(ext, 'mp3')
    size = os.path.getsize(input_path)
    with open(input_path, 'rb') as fin, open(output_path, 'wb') as fout:
        probe = _stream_decrypt(fin, 0, size, fout,
                                lambda chunk, start: _apply_v1_mask(chunk, start),
                                progress_cb)
    fmt = detect_audio_format(probe)
    if not fmt:
        raise QmcError('QMCv1 解密失败：解密结果不是可识别的音频流（预期 %s）。'
                       '文件可能已损坏，或并非 QMCv1 加密缓存。' % hint)
    return fmt


def decode_file(input_path: str, output_path: str, ekey: str = None,
                qq_cookie: str = None, progress_cb=None) -> str:
    """统一 QMC 解密入口 (um 语义): 内嵌 ekey 优先, 失败/缺失回退 v1 静态掩码。

    返回嗅探到的音频格式。
    """
    ext = os.path.splitext(input_path)[1].lower()
    hint = EXT_MAP.get(ext, 'mp3')
    size = os.path.getsize(input_path)
    with open(input_path, 'rb') as fin, open(output_path, 'wb') as fout:
        detected = detect_key_file(fin, size)   # musicex/STag尾 会抛 QmcError
        audio_offset = 0
        audio_len = size
        ekey_use = ekey
        if detected:
            if detected.get('format') == 'musicex':
                ekey_use = fetch_ekey_from_api(detected['song_mid'], detected['file_mid'],
                                               qq_cookie)
                if not ekey_use:
                    raise QmcError('需要 QQ 音乐 VIP Cookie（或 Cookie 已过期）。'
                                   '请用 VIP 账号登录 QQ 音乐后，在设置中粘贴 Cookie 重试。')
            else:
                ekey_use = detected.get('ekey') or ekey
            audio_offset = detected['audio_offset']
            audio_len = detected['audio_len']
        fmt = None
        if ekey_use:
            derived = qmc_derive_key(ekey_use)
            cipher = make_qmc_cipher(derived)
            fin.seek(audio_offset)
            probe = _stream_decrypt(fin, audio_offset, audio_len, fout,
                                    lambda chunk, start: cipher.apply(chunk, start),
                                    progress_cb)
            fmt = detect_audio_format(probe)
        if not fmt:
            # v1 静态掩码回退 (无内嵌 key 的 v1 文件 / ekey 误判或失配)
            fout.seek(0)
            fout.truncate(0)
            fin.seek(0)
            probe = _stream_decrypt(fin, 0, size, fout,
                                    lambda chunk, start: _apply_v1_mask(chunk, start),
                                    progress_cb)
            fmt = detect_audio_format(probe)
        if not fmt:
            raise QmcError('QMC 解密失败：解密结果不是可识别的音频流（预期 %s）。'
                           'ekey / QQ 音乐 Cookie 可能与文件不匹配或已过期，'
                           '文件也可能已损坏。' % hint)
        return fmt


# 兼容旧接口
def decode_v2_file(input_path: str, output_path: str, ekey: str = None,
                   qq_cookie: str = None, progress_cb=None) -> str:
    return decode_file(input_path, output_path, ekey=ekey,
                       qq_cookie=qq_cookie, progress_cb=progress_cb)


def decrypt_v2_buffer(qmc_buf: bytes, ekey_b64: str) -> bytes:
    """整块解密 QMCv2 (测试用)。"""
    if not ekey_b64:
        raise QmcError('QMCv2 requires an ekey string')
    derived = qmc_derive_key(ekey_b64)
    out = bytearray(qmc_buf)
    cipher = make_qmc_cipher(derived)
    cipher.apply(out, 0)
    return bytes(out)
