# -*- coding: utf-8 -*-
"""网易云音乐 NCM 解码器。

移植自 OpenConverter src/decoders/ncm.js (算法源自 ncmdump)。
"""
import base64
import json
import os
import struct

try:
    import numpy as _np
except ImportError:  # pragma: no cover
    _np = None

try:
    from Crypto.Cipher import AES as _AES
except ImportError:  # pragma: no cover
    _AES = None

MAGIC = b'CTENFDAM'
CORE_KEY = bytes.fromhex('687A4852416D736F356B496E62617857')   # "hzHRAmso5kInbaxW"
META_KEY = bytes.fromhex('2331346C6A6B5F215C5D2630553C2728')   # "#14ljk_!\]&0U<'("
PREFIX = b'neteasecloudmusic'
PREFIX_LEN = 17   # "neteasecloudmusic\0"


class NcmError(Exception):
    pass


def _aes_ecb_decrypt(data: bytes, key: bytes) -> bytes:
    if _AES is None:
        raise NcmError('需要 pycryptodome (Crypto.Cipher.AES) 才能解密 NCM')
    return _AES.new(key, _AES.MODE_ECB).decrypt(data)


def _aes_ecb_encrypt(data: bytes, key: bytes) -> bytes:
    if _AES is None:
        raise NcmError('需要 pycryptodome (Crypto.Cipher.AES)')
    return _AES.new(key, _AES.MODE_ECB).encrypt(data)


def pkcs7_unpad(buf: bytes) -> bytes:
    pad = buf[-1]
    if pad < 1 or pad > 16:
        raise NcmError('Invalid PKCS7 padding')
    return buf[:-pad]


def pkcs7_pad(buf: bytes) -> bytes:
    pad = 16 - (len(buf) % 16)
    return buf + bytes([pad]) * pad


def build_rc4_sbox(key: bytes) -> bytearray:
    s = bytearray(range(256))
    j = 0
    klen = len(key)
    for i in range(256):
        j = (j + s[i] + key[i % klen]) & 0xFF
        s[i], s[j] = s[j], s[i]
    return s


def rc4_keystream(sbox) -> bytes:
    """改良 RC4: k[i] = S[(S[i] + S[(i + S[i]) & 0xff]) & 0xff], 256 字节周期。"""
    s = sbox
    return bytes(s[(s[i] + s[(i + s[i]) & 0xFF]) & 0xFF] for i in range(256))


def xor_keystream(buf: bytearray, k: bytes, start_offset: int) -> None:
    """data[i] ^= k[(start_offset + i + 1) % 256]"""
    n = len(buf)
    if n == 0:
        return
    if _np is not None:
        idx = (start_offset + _np.arange(n, dtype=_np.int64) + 1) % 256
        arr = _np.frombuffer(buf, dtype=_np.uint8, count=n).copy()
        arr ^= _np.frombuffer(k, dtype=_np.uint8)[idx]
        buf[:] = arr.tobytes()
        return
    for i in range(n):
        buf[i] ^= k[(start_offset + i + 1) % 256]


def parse_container(data: bytes):
    """解析 NCM 头部, 返回 (audio_offset, rc4_key, meta, image_data)。"""
    if data[:8] != MAGIC:
        raise NcmError('not a valid NCM file: missing CTENFDAM magic')
    off = 10  # 8 magic + 2 gap
    key_length = struct.unpack_from('<I', data, off)[0]
    off += 4
    if key_length <= 0 or key_length > len(data):
        raise NcmError('Invalid key length: %d' % key_length)
    key_enc = bytes(b ^ 0x64 for b in data[off:off + key_length])
    off += key_length
    key_plain = pkcs7_unpad(_aes_ecb_decrypt(key_enc, CORE_KEY))
    if len(key_plain) < PREFIX_LEN or key_plain[:len(PREFIX)] != PREFIX:
        raise NcmError('Key block did not start with neteasecloudmusic')
    rc4_key = key_plain[PREFIX_LEN:]

    meta = None
    meta_length = struct.unpack_from('<I', data, off)[0]
    off += 4
    if meta_length > 0:
        if off + meta_length > len(data):
            raise NcmError('Meta length exceeds file size')
        meta_enc = bytes(b ^ 0x63 for b in data[off:off + meta_length])
        off += meta_length
        try:
            b64 = meta_enc[22:].decode('utf-8', errors='replace')
            meta_aes = _aes_ecb_decrypt(base64.b64decode(b64), META_KEY)
            meta_json = pkcs7_unpad(meta_aes).decode('utf-8', errors='replace')[6:]
            meta = json.loads(meta_json)
        except Exception:
            meta = None

    off += 5  # gap
    image_space = struct.unpack_from('<I', data, off)[0]
    off += 4
    image_size = struct.unpack_from('<I', data, off)[0]
    off += 4
    image = data[off:off + image_size] if image_size > 0 else None
    off += image_size
    off += max(0, image_space - image_size)
    if off > len(data):
        raise NcmError('Header parsing ran past end of file')
    return off, rc4_key, meta, image


def decrypt_buffer(data: bytes):
    off, rc4_key, meta, image = parse_container(data)
    sbox = build_rc4_sbox(rc4_key)
    k = rc4_keystream(sbox)
    audio = bytearray(data[off:])
    xor_keystream(audio, k, 0)
    return bytes(audio), meta, image


def infer_extension(meta) -> str:
    if not meta:
        return 'mp3'
    fmt = str(meta.get('format', '')).lower()
    return 'flac' if fmt == 'flac' else 'mp3'


def extract_tags(meta):
    if not isinstance(meta, dict):
        return None
    tags = {}
    if meta.get('musicName'):
        tags['title'] = str(meta['musicName'])
    artist = meta.get('artist')
    if isinstance(artist, list) and artist:
        names = [a[0] if isinstance(a, list) else a for a in artist]
        tags['artist'] = ' / '.join(str(x) for x in names if x)
    if meta.get('album'):
        tags['album'] = str(meta['album'])
    return tags or None


def extract_music_id(meta):
    if not isinstance(meta, dict):
        return None
    raw = meta.get('musicId', meta.get('musicid'))
    if raw in (None, ''):
        return None
    s = str(raw).strip()
    return s or None


def image_extension(image: bytes) -> str:
    if not image or len(image) < 4:
        return 'jpg'
    return 'png' if image[0] == 0x89 and image[1] == 0x50 else 'jpg'


def decrypt_file(input_path: str, output_path: str, chunk_size: int = 64 * 1024,
                 progress_cb=None, want_image=True):
    """流式解密 .ncm -> 原始音频文件。

    返回 dict: format, meta, tags, music_id, image(bytes|None)。
    """
    size = os.path.getsize(input_path)
    with open(input_path, 'rb') as fin:
        head = fin.read(min(size, 1 << 20))   # 头部一般远小于 1MB
        off, rc4_key, meta, image = parse_container(head)
        if not want_image:
            image = None
        sbox = build_rc4_sbox(rc4_key)
        k = rc4_keystream(sbox)

        fin.seek(off)
        audio_total = size - off
        probe = b''
        audio_offset = 0
        with open(output_path, 'wb') as fout:
            while audio_offset < audio_total:
                data = fin.read(min(chunk_size, audio_total - audio_offset))
                if not data:
                    break
                buf = bytearray(data)
                xor_keystream(buf, k, audio_offset)
                if len(probe) < 16:
                    probe += bytes(buf[:16 - len(probe)])
                fout.write(buf)
                audio_offset += len(buf)
                if progress_cb:
                    progress_cb(audio_offset, audio_total)
    fmt = infer_extension(meta)
    if fmt == 'mp3' and probe[:4] == b'fLaC':
        fmt = 'flac'
    return {
        'format': fmt,
        'meta': meta,
        'tags': extract_tags(meta),
        'music_id': extract_music_id(meta),
        'image': image,
        'image_ext': image_extension(image) if image else 'jpg',
    }


# ---------------------------------------------------------------------------
# 合成 NCM 构造 (tests/ncm.test.js buildSyntheticNcm 移植, 用于自检)
# ---------------------------------------------------------------------------
def build_synthetic_ncm(audio: bytes, meta_obj=None, image: bytes = None,
                        rc4_key: bytes = None) -> bytes:
    if rc4_key is None:
        rc4_key = os.urandom(16)
    key_enc = bytearray(_aes_ecb_encrypt(pkcs7_pad(PREFIX + rc4_key), CORE_KEY))
    for i in range(len(key_enc)):
        key_enc[i] ^= 0x64

    meta_block = bytearray()
    if meta_obj is not None:
        payload = ('music:' + json.dumps(meta_obj, ensure_ascii=False)).encode('utf-8')
        enc = base64.b64encode(_aes_ecb_encrypt(pkcs7_pad(payload), META_KEY)).decode('ascii')
        meta_block = bytearray(("163 key(Don't modify):" + enc).encode('utf-8'))
        for i in range(len(meta_block)):
            meta_block[i] ^= 0x63

    img = image or b''
    k = rc4_keystream(build_rc4_sbox(rc4_key))
    enc_audio = bytearray(audio)
    xor_keystream(enc_audio, k, 0)

    return b''.join([
        MAGIC, b'\x00\x00',
        struct.pack('<I', len(key_enc)), bytes(key_enc),
        struct.pack('<I', len(meta_block)), bytes(meta_block),
        b'\x00' * 5,
        struct.pack('<I', len(img)), struct.pack('<I', len(img)), img,
        bytes(enc_audio),
    ])
