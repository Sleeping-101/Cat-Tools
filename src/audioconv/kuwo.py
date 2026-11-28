# -*- coding: utf-8 -*-
"""酷我音乐 .kwm 解码器。

兼容两种已知密钥布局 (自动嗅探选择):
- um 变体 (主流): fileKey = u64LE @0x18 -> 十进制字符串 -> 截断/重复填充到 32 字符
  -> 逐字节 XOR ROOT。magic "yeelion-kuwo-tme" 或 "yeelion-kuwo\\0\\0\\0\\0"。
- OpenConverter 变体: seed = u32LE @0x10 -> 十进制 ASCII 填入 32 字节前段 (余 0)
  -> XOR ROOT。
文件布局: 0x000 magic; 0x400 起为密文; audio[i] ^= mask[i % 32] (i 相对音频起点)。
magic 不符但内容是可识别音频 (如裸 AAC) 时按原样透传 (um 行为)。
"""
import os
import struct

from .sniff import sniff

try:
    import numpy as _np
except ImportError:  # pragma: no cover
    _np = None

MAGIC_BASE = b'yeelion-kuwo'          # 两种 magic 变体的公共前缀 (12 字节)
ROOT = b'MoOtOiTvINGwd2E6n0E1i7L5t2IoOoNk'   # 32 字节
MASK_SIZE = 32
AUDIO_OFFSET = 0x400
SEED_OFFSET_U32 = 0x10
KEY_OFFSET_U64 = 0x18


class KwmError(Exception):
    pass


def _pad_repeat(s: str, length: int) -> str:
    """JS String.padEnd(length, s) 语义: 重复 s 直到达到 length。"""
    if len(s) >= length:
        return s[:length]
    reps = -(-length // len(s))
    return (s * reps)[:length]


def build_mask_um(prefix: bytes) -> bytes:
    """u64LE @0x18 -> 十进制字符串 -> padEnd 重复到 32 -> XOR ROOT。"""
    key_int = struct.unpack_from('<Q', prefix, KEY_OFFSET_U64)[0]
    s = _pad_repeat(str(key_int), MASK_SIZE)
    return bytes(ROOT[i] ^ ord(s[i]) for i in range(MASK_SIZE))


def build_mask_u32(prefix: bytes) -> bytes:
    """u32LE @0x10 -> 十进制 ASCII 填前段, 其余 0 -> XOR ROOT (OpenConverter 变体)。"""
    seed = struct.unpack_from('<I', prefix, SEED_OFFSET_U32)[0]
    dec = str(seed).encode('ascii')[:MASK_SIZE]
    m = bytearray(MASK_SIZE)
    m[:len(dec)] = dec
    return bytes(ROOT[i] ^ m[i] for i in range(MASK_SIZE))


def _xor_mask(buf: bytearray, mask: bytes, audio_start: int) -> None:
    n = len(buf)
    if n == 0:
        return
    if _np is not None:
        arr = _np.frombuffer(buf, dtype=_np.uint8, count=n).copy()
        idx = (audio_start + _np.arange(n, dtype=_np.int64)) % MASK_SIZE
        arr ^= _np.frombuffer(mask, dtype=_np.uint8)[idx]
        buf[:] = arr.tobytes()
        return
    for i in range(n):
        buf[i] ^= mask[(audio_start + i) % MASK_SIZE]


def _select_mask(fin, prefix: bytes, file_size: int):
    """读取音频头 16 字节, 依次尝试两种 mask, 返回 (mask, fmt)。"""
    fin.seek(AUDIO_OFFSET)
    probe = fin.read(16)
    if not probe:
        raise KwmError('KWM 文件没有音频数据 (文件过小)')
    for build in (build_mask_um, build_mask_u32):
        mask = build(prefix)
        head = bytes(probe[i] ^ mask[i % MASK_SIZE] for i in range(len(probe)))
        fmt = sniff(head)
        if fmt:
            return mask, fmt
    return None, None


def decrypt_file(input_path: str, output_path: str, progress_cb=None) -> str:
    """流式解密 .kwm -> output_path, 返回音频格式。"""
    size = os.path.getsize(input_path)
    if size < AUDIO_OFFSET:
        raise KwmError('KWM 文件过小 (%d < %d)' % (size, AUDIO_OFFSET))
    CHUNK = 64 * 1024
    with open(input_path, 'rb') as fin, open(output_path, 'wb') as fout:
        prefix = fin.read(AUDIO_OFFSET)
        if prefix[:len(MAGIC_BASE)] != MAGIC_BASE:
            # magic 不符: 若本身就是可识别音频则原样透传 (um 对裸 AAC 的处理)
            fmt = sniff(prefix)
            if not fmt:
                raise KwmError('不是有效的 KWM 文件 (magic 不匹配且内容不是音频)')
            fout.write(prefix)
            done = len(prefix)
            while done < size:
                data = fin.read(min(CHUNK, size - done))
                if not data:
                    break
                fout.write(data)
                done += len(data)
            return fmt
        mask, fmt = _select_mask(fin, prefix, size)
        if mask is None:
            raise KwmError('KWM 解密失败: 两种密钥布局都无法得到可识别的音频流, '
                           '文件可能已损坏或为更新的加密变体')
        fin.seek(AUDIO_OFFSET)
        audio_pos = 0
        total = size - AUDIO_OFFSET
        while audio_pos < total:
            data = fin.read(min(CHUNK, total - audio_pos))
            if not data:
                break
            buf = bytearray(data)
            _xor_mask(buf, mask, audio_pos)
            fout.write(buf)
            audio_pos += len(buf)
            if progress_cb:
                progress_cb(audio_pos, total)
    return fmt


def decrypt_buffer(data: bytes) -> bytes:
    """整块解密 (测试用)。"""
    if len(data) < AUDIO_OFFSET or data[:len(MAGIC_BASE)] != MAGIC_BASE:
        raise KwmError('不是有效的 KWM 文件')
    audio = data[AUDIO_OFFSET:]
    for build in (build_mask_um, build_mask_u32):
        mask = build(data[:AUDIO_OFFSET])
        out = bytes(audio[i] ^ mask[i % MASK_SIZE] for i in range(len(audio)))
        if sniff(out[:16]):
            return out
    raise KwmError('KWM 解密失败: 无法得到可识别的音频流')


def build_fake_kwm(audio: bytes, key_u64: int) -> bytes:
    """合成加密 (自检用, um 变体)。"""
    prefix = bytearray(AUDIO_OFFSET)
    prefix[0:16] = b'yeelion-kuwo-tme'
    struct.pack_into('<Q', prefix, KEY_OFFSET_U64, key_u64)
    mask = build_mask_um(bytes(prefix))
    body = bytes(audio[i] ^ mask[i % MASK_SIZE] for i in range(len(audio)))
    return bytes(prefix) + body
