# -*- coding: utf-8 -*-
"""虾米音乐 .xm 解码器 (移植自 unlock-music xm.ts)。

布局: magic "ifmt"@0, typeText@4:8 (' WAV'/'FLAC'/' MP3'/' A4M'),
[fe fe fe fe]@8:12, dataOffset=u24LE@0xc, key=byte@0xf, 音频从 0x10 起。
解密: 音频相对偏移 i >= dataOffset 处 audio[i] = ((audio[i] - key) ^ 0xff) & 0xff。
magic 不符时: 内容本身是可识别音频则透传, 否则报"已损坏"。
"""
import os

from .sniff import sniff

try:
    import numpy as _np
except ImportError:  # pragma: no cover
    _np = None

MAGIC = b'ifmt'
MAGIC2 = b'\xfe\xfe\xfe\xfe'
HEADER_LEN = 0x10
TYPE_MAP = {' WAV': 'wav', 'FLAC': 'flac', ' MP3': 'mp3', ' A4M': 'm4a'}


class XiamiError(Exception):
    pass


def parse_header(prefix: bytes):
    """返回 (fmt, key, data_offset); magic 不符抛 XiamiError。"""
    if len(prefix) < HEADER_LEN or prefix[:4] != MAGIC or prefix[8:12] != MAGIC2:
        raise XiamiError('此 xm 文件已损坏 (magic 不匹配)')
    type_text = prefix[4:8].decode('ascii', errors='replace')
    fmt = TYPE_MAP.get(type_text)
    if not fmt:
        raise XiamiError('未知的 .xm 文件类型: %r' % type_text)
    key = prefix[0xF]
    data_offset = prefix[0xC] | (prefix[0xD] << 8) | (prefix[0xE] << 16)
    return fmt, key, data_offset


def _lut(key: int) -> bytes:
    return bytes(((b - key) ^ 0xFF) & 0xFF for b in range(256))


def decrypt_buffer(data: bytes) -> bytes:
    """整块解密, 返回音频字节 (magic 不符时按内容透传或抛错)。"""
    try:
        fmt, key, data_offset = parse_header(data[:HEADER_LEN])
    except XiamiError:
        raw_fmt = sniff(data[:16])
        if raw_fmt:
            return data          # 本身已是音频, 透传
        raise
    audio = bytearray(data[HEADER_LEN:])
    lut = _lut(key)
    start = min(data_offset, len(audio))
    if _np is not None:
        arr = _np.frombuffer(audio, dtype=_np.uint8).copy()
        arr[start:] = _np.frombuffer(lut, dtype=_np.uint8)[arr[start:]]
        audio = bytearray(arr.tobytes())
    else:
        for i in range(start, len(audio)):
            audio[i] = lut[audio[i]]
    return bytes(audio)


def decrypt_file(input_path: str, output_path: str, progress_cb=None) -> str:
    """流式解密 .xm -> output_path, 返回音频格式。"""
    size = os.path.getsize(input_path)
    CHUNK = 64 * 1024
    with open(input_path, 'rb') as fin, open(output_path, 'wb') as fout:
        prefix = fin.read(min(HEADER_LEN, size))
        try:
            fmt, key, data_offset = parse_header(prefix)
        except XiamiError:
            fin.seek(0)
            head = fin.read(16)
            raw_fmt = sniff(head)
            if not raw_fmt:
                raise
            # 原样透传
            fout.write(head)
            done = len(head)
            while done < size:
                data = fin.read(min(CHUNK, size - done))
                if not data:
                    break
                fout.write(data)
                done += len(data)
            return raw_fmt
        lut = _lut(key)
        np_lut = _np.frombuffer(lut, dtype=_np.uint8) if _np is not None else None
        audio_pos = 0            # 相对音频起点 (文件偏移 - 0x10) 的位置
        total = size - len(prefix)
        while audio_pos < total:
            data = fin.read(min(CHUNK, total - audio_pos))
            if not data:
                break
            buf = bytearray(data)
            # 本块需要解密的起点 (音频相对偏移 >= data_offset)
            if audio_pos < data_offset:
                skip = min(len(buf), data_offset - audio_pos)
            else:
                skip = 0
            if skip < len(buf):
                if _np is not None:
                    arr = _np.frombuffer(buf, dtype=_np.uint8, count=len(buf)).copy()
                    arr[skip:] = np_lut[arr[skip:]]
                    buf = bytearray(arr.tobytes())
                else:
                    for i in range(skip, len(buf)):
                        buf[i] = lut[buf[i]]
            fout.write(buf)
            audio_pos += len(data)
            if progress_cb:
                progress_cb(audio_pos, total)
    return fmt
