# -*- coding: utf-8 -*-
"""QMC2 流密码 (酷狗 KGG 与 QQ 音乐 QMCv2 共用)。

移植自 unlock-music qmc_cipher.ts / kgg qmc2.js (已用 unlock-music 官方黄金向量验证)。
- MapCipher  (key <= 300B): 每字节 eff=offset>0x7fff ? offset%0x7fff : offset;
  idx=(eff^2+71214)%keyLen; mask=rotate(key[idx], (idx&7)) 其中 rotate 为
  c 风格移位 ((v<<r)|(v>>r))&0xff, r=(bits+4)%8 (与 JS 参考实现逐位一致)。
- Rc4Cipher  (key > 300B): RC4 变体, 5120 字节分段 + segmentSkip。
numpy 用于向量化加速; 无 numpy 时回退纯 Python。
"""
try:
    import numpy as _np
except ImportError:  # pragma: no cover
    _np = None

MAP_OFFSET_BOUNDARY = 0x7FFF
MAP_INDEX_OFFSET = 71214
RC4_FIRST_SEGMENT_SIZE = 128
RC4_SEGMENT_SIZE = 5120


def _rot(value: int, bits: int) -> int:
    """JS rotate(value,bits): r=(bits+4)%8; ((value<<r)|(value>>r))&0xff (c 风格移位)。"""
    r = (bits + 4) % 8
    return ((value << r) | (value >> r)) & 0xFF


# ---------------------------------------------------------------------------
# KGG MapCipher (kgg/qmc2.js)
# ---------------------------------------------------------------------------
class KggMapCipher:
    """key <= 300 字节时的 KGG 掩码密码。掩码按 eff-offset 周期化 (0..0x7fff)。"""

    def __init__(self, key: bytes):
        if not key:
            raise ValueError('QMC2 key is empty')
        self.key = bytes(key)
        n = len(self.key)
        # 预计算 eff in [0, 0x7fff] 的掩码表 (JS: offset > 0x7fff 才取模)
        table = bytearray(0x8000)
        for eff in range(0x8000):
            idx = (eff * eff + MAP_INDEX_OFFSET) % n
            table[eff] = _rot(self.key[idx], idx & 7)
        self._table = bytes(table)
        if _np is not None:
            self._np_table = _np.frombuffer(self._table, dtype=_np.uint8)

    def apply(self, buf: bytearray, absolute_offset: int) -> None:
        """就地对 buf 应用掩码, absolute_offset 为其在音频流中的绝对偏移。"""
        if _np is not None:
            arr = _np.frombuffer(buf, dtype=_np.uint8, count=len(buf)).copy()
            o = absolute_offset + _np.arange(len(buf), dtype=_np.int64)
            eff = _np.where(o <= MAP_OFFSET_BOUNDARY, o, o % MAP_OFFSET_BOUNDARY)
            arr ^= self._np_table[eff]
            buf[:] = arr.tobytes()
            return
        key = self._table
        for i in range(len(buf)):
            o = absolute_offset + i
            if o > MAP_OFFSET_BOUNDARY:
                o %= MAP_OFFSET_BOUNDARY
            buf[i] ^= key[o]


# ---------------------------------------------------------------------------
# RC4 (kgg/qmc2.js Rc4Cipher == qmc.js QmcRC4Cipher)
# ---------------------------------------------------------------------------
class Qmc2Rc4Cipher:
    """key > 300 字节时的 RC4 变体流密码。"""

    def __init__(self, key: bytes):
        if not key:
            raise ValueError('QMC2 key is empty')
        self.key = bytes(key)
        n = self.n = len(self.key)
        box = [i & 0xFF for i in range(n)]          # Uint8Array 截断语义
        j = 0
        for i in range(n):
            j = (j + box[i] + self.key[i]) % n
            box[i], box[j] = box[j], box[i]
        self.box = box

        h = 1
        for b in self.key:
            if b == 0:
                continue
            nxt = (h * b) & 0xFFFFFFFF
            if nxt == 0 or nxt <= h:
                break
            h = nxt
        self.hash = h

    def segment_skip(self, segment_id: int) -> int:
        seed = self.key[segment_id % self.n]
        if seed == 0:
            return 0
        idx = int((self.hash / ((segment_id + 1) * seed)) * 100.0)   # 浮点除法与 JS 一致
        return idx % self.n

    def _apply_segment(self, buf: bytearray, start: int, seg_len: int, seg_offset: int) -> None:
        state = self.box[:]
        n = self.n
        skip = (seg_offset % RC4_SEGMENT_SIZE) + self.segment_skip(seg_offset // RC4_SEGMENT_SIZE)
        j = 0
        k = 0
        pos = start
        end = start + seg_len
        for step in range(skip + seg_len):
            j = (j + 1) % n
            k = (state[j] + k) % n
            state[j], state[k] = state[k], state[j]
            if step >= skip:
                buf[pos] ^= state[(state[j] + state[k]) % n]
                pos += 1

    def apply(self, buf: bytearray, absolute_offset: int) -> None:
        length = len(buf)
        offset = absolute_offset
        processed = 0
        remaining = length

        # 前 128 字节: 直接 key[segmentSkip(offset+i)]
        if offset < RC4_FIRST_SEGMENT_SIZE:
            count = min(remaining, RC4_FIRST_SEGMENT_SIZE - offset)
            key = self.key
            for i in range(count):
                buf[processed + i] ^= key[self.segment_skip(offset + i)]
            offset += count
            processed += count
            remaining -= count

        # 对齐到 5120 边界
        if remaining > 0 and offset % RC4_SEGMENT_SIZE != 0:
            count = min(remaining, RC4_SEGMENT_SIZE - (offset % RC4_SEGMENT_SIZE))
            self._apply_segment(buf, processed, count, offset)
            offset += count
            processed += count
            remaining -= count

        # 完整分段
        while remaining > RC4_SEGMENT_SIZE:
            self._apply_segment(buf, processed, RC4_SEGMENT_SIZE, offset)
            offset += RC4_SEGMENT_SIZE
            processed += RC4_SEGMENT_SIZE
            remaining -= RC4_SEGMENT_SIZE

        # 尾段
        if remaining > 0:
            self._apply_segment(buf, processed, remaining, offset)


def make_kgg_cipher(key: bytes):
    """KGG: 按 v1 key 长度选择 MapCipher / Rc4Cipher。"""
    if not key:
        raise ValueError('QMC2 key is empty')
    if len(key) <= 300:
        return KggMapCipher(key)
    return Qmc2Rc4Cipher(key)


def make_qmc_cipher(derived_key: bytes):
    """QQ QMCv2: 派生 key <=300B 走 MapCipher, >300B 走 RC4 (unlock-music 语义)。"""
    if not derived_key:
        raise ValueError('QMCv2: derived key is empty')
    if len(derived_key) > 300:
        return Qmc2Rc4Cipher(derived_key)
    return KggMapCipher(derived_key)
