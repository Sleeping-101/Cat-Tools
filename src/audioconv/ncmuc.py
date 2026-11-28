# -*- coding: utf-8 -*-
"""网易云音乐 PC 端 .uc 缓存还原。

算法: 全文件逐字节 XOR 0xA3 (无头部跳过), 解密后按内容嗅探格式。
文件名模式 <songId>-<bitrate>-<32hex>.uc 可解析出 songId。
.uc! (分块缓存) 暂不支持, 由调用方拦截。
"""
import os
import re

from .sniff import sniff

try:
    import numpy as _np
except ImportError:  # pragma: no cover
    _np = None

XOR_KEY = 0xA3
PREVIEW_SIZE_HINT = 500 * 1024   # 小于此尺寸可能是 VIP 试听片段

_UC_NAME_RE = re.compile(r'^(\d+)-(\d+)-([0-9a-fA-F]{32})\.uc$', re.IGNORECASE)


class UcError(Exception):
    pass


def parse_uc_filename(path: str):
    """解析 .uc 文件名, 返回 {'song_id','bitrate','hash'} (不匹配时 song_id=文件名 stem)。"""
    base = os.path.basename(path)
    m = _UC_NAME_RE.match(base)
    if m:
        return {'song_id': m.group(1), 'bitrate': m.group(2), 'hash': m.group(3)}
    return {'song_id': os.path.splitext(base)[0], 'bitrate': None, 'hash': None}


def restore_buffer(data: bytes) -> bytes:
    if _np is not None:
        arr = _np.frombuffer(data, dtype=_np.uint8)
        return (arr ^ _np.uint8(XOR_KEY)).tobytes()
    return bytes(b ^ XOR_KEY for b in data)


def decrypt_file(input_path: str, output_path: str, progress_cb=None) -> str:
    """流式还原 .uc -> output_path, 返回嗅探到的格式。"""
    size = os.path.getsize(input_path)
    if size == 0:
        raise UcError('UC 缓存文件为空')
    CHUNK = 64 * 1024
    probe = b''
    with open(input_path, 'rb') as fin, open(output_path, 'wb') as fout:
        done = 0
        while done < size:
            data = fin.read(min(CHUNK, size - done))
            if not data:
                break
            out = restore_buffer(data)
            if len(probe) < 16:
                probe += out[:16 - len(probe)]
            fout.write(out)
            done += len(data)
            if progress_cb:
                progress_cb(done, size)
    fmt = sniff(probe)
    if not fmt:
        raise UcError('UC 还原失败: 解密结果不是可识别的音频流。'
                      '文件可能已损坏, 或为暂不支持的分块缓存变体')
    return fmt


def is_preview(input_path: str) -> bool:
    try:
        return os.path.getsize(input_path) < PREVIEW_SIZE_HINT
    except OSError:
        return False
