# -*- coding: utf-8 -*-
"""酷狗 KGG (kgm 家族 crypto v5) 解码器。

移植自 OpenConverter src/decoders/kgg/{header,ekey,db-cipher,index}.js 与
android/.../KggDatabaseReader.kt。

流程: 读 1024B 前缀 -> 解析 key id -> 在密钥库(kgg.key 或 KGMusicV3.db)中查 ekey
-> unwrap/deriveV1 -> QMC2 流密码解密音频体。
"""
import base64
import hashlib
import os
import sqlite3
import struct
import tempfile

from . import tea
from .qmc2 import make_kgg_cipher

try:
    from Crypto.Cipher import AES as _AES
except ImportError:  # pragma: no cover
    _AES = None

MAGIC = bytes([0x7C, 0xD5, 0x32, 0xEB, 0x86, 0x02, 0x7F, 0x4B,
               0xA8, 0xAF, 0xA6, 0x8E, 0x0F, 0xFF, 0x99, 0x14])
PREFIX_SIZE = 1024
ID_LENGTH_OFFSET = 0x44
ID_OFFSET = 0x48
MAX_ID_LENGTH = 256

# --- ekey 常量 (kgg/ekey.js) ---
V2_PREFIX = b'QQMusic EncV2,Key:'
SIMPLE_KEY = bytes([0x69, 0x56, 0x46, 0x38, 0x2B, 0x20, 0x15, 0x0B])
V2_KEY_1 = bytes([0x33, 0x38, 0x36, 0x5A, 0x4A, 0x59, 0x21, 0x40,
                  0x23, 0x2A, 0x24, 0x25, 0x5E, 0x26, 0x29, 0x28])
V2_KEY_2 = bytes([0x2A, 0x2A, 0x23, 0x21, 0x28, 0x23, 0x24, 0x25,
                  0x26, 0x5E, 0x61, 0x31, 0x63, 0x5A, 0x2C, 0x54])

# --- KGMusicV3.db 页加密常量 (kgg/db-cipher.js) ---
DB_PAGE_SIZE = 1024
DB_MASTER_KEY = bytes([0x1D, 0x61, 0x31, 0x45, 0xB2, 0x47, 0xBF, 0x7F,
                       0x3D, 0x18, 0x96, 0x72, 0x14, 0x4F, 0xE4, 0xBF])
DB_PAGE_KEY_SALT = 0x546C4173
SQLITE_HEADER = b'SQLite format 3\x00'

DEFAULT_DB_PATH = os.path.join(
    os.environ.get('APPDATA', ''), 'KuGou8', 'KGMusicV3.db')


def default_db_path() -> str:
    """默认密钥库: 优先程序同目录 KGMusicV3.db (随程序位置走, 换电脑不变),
    不存在时回退酷狗客户端 %APPDATA%\\KuGou8\\KGMusicV3.db。"""
    from .ffmpeg_util import app_dir
    local = os.path.join(app_dir(), 'KGMusicV3.db')
    if os.path.isfile(local):
        return local
    return DEFAULT_DB_PATH


class KggError(Exception):
    pass


# ---------------------------------------------------------------------------
# 头部解析 (header.js)
# ---------------------------------------------------------------------------
class KggHeader:
    __slots__ = ('header_length', 'crypto_version', 'key_id')

    def __init__(self, header_length, crypto_version, key_id):
        self.header_length = header_length
        self.crypto_version = crypto_version
        self.key_id = key_id


def parse_header(prefix: bytes) -> KggHeader:
    if len(prefix) < ID_OFFSET:
        raise KggError('KGG header is truncated: %d < %d' % (len(prefix), ID_OFFSET))
    if prefix[:16] != MAGIC:
        raise KggError('KGG magic is invalid')
    header_length = struct.unpack_from('<I', prefix, 0x10)[0]
    if header_length < ID_OFFSET or header_length > len(prefix):
        raise KggError('KGG header length is invalid: %d' % header_length)
    version = struct.unpack_from('<I', prefix, 0x14)[0]
    if version not in (3, 5):
        if version == 7:
            raise KggError('检测到 KGG crypto version 7, 当前版本暂不支持')
        raise KggError('Unsupported KGG crypto version: %d' % version)
    id_length = struct.unpack_from('<I', prefix, ID_LENGTH_OFFSET)[0]
    if id_length < 1 or id_length > MAX_ID_LENGTH:
        raise KggError('KGG key id length is invalid: %d' % id_length)
    if ID_OFFSET + id_length > header_length:
        raise KggError('KGG key id exceeds header length')
    if ID_OFFSET + id_length > len(prefix):
        raise KggError('KGG key id is truncated')
    try:
        key_id = prefix[ID_OFFSET:ID_OFFSET + id_length].decode('utf-8')
    except UnicodeDecodeError:
        raise KggError('KGG key id is not valid UTF-8')
    if not key_id.strip():
        raise KggError('KGG key id is empty')
    return KggHeader(header_length, version, key_id)


# ---------------------------------------------------------------------------
# ekey unwrap (ekey.js)
# ---------------------------------------------------------------------------
def derive_v1(raw: bytes) -> bytes:
    if len(raw) < 16:
        raise KggError('KGG ekey is too short')
    tea_key = bytearray(16)
    for i in range(8):
        tea_key[i * 2] = SIMPLE_KEY[i]
        tea_key[i * 2 + 1] = raw[i]
    suffix = tea.decrypt_tencent_tea(raw[8:], bytes(tea_key))
    return raw[:8] + suffix


def unwrap_ekey(encoded: str) -> bytes:
    raw = base64.b64decode(encoded.strip(), validate=True)
    if raw.startswith(V2_PREFIX):
        raw = raw[len(V2_PREFIX):]
        raw = tea.decrypt_tencent_tea(raw, V2_KEY_1)
        raw = tea.decrypt_tencent_tea(raw, V2_KEY_2)
        try:
            inner = raw.decode('ascii')
        except UnicodeDecodeError:
            raise KggError('KGG V2 ekey inner is not valid ASCII')
        raw = base64.b64decode(inner.strip(), validate=True)
    return derive_v1(raw)


# ---------------------------------------------------------------------------
# KGMusicV3.db 解密 (db-cipher.js)
# ---------------------------------------------------------------------------
def _require_aes():
    if _AES is None:
        raise KggError('需要 pycryptodome (Crypto.Cipher.AES) 才能解密 KGMusicV3.db')


def db_page_key(page_number: int, master_key: bytes = DB_MASTER_KEY) -> bytes:
    material = master_key + struct.pack('<II', page_number & 0xFFFFFFFF, DB_PAGE_KEY_SALT)
    return hashlib.md5(material).digest()


def db_page_iv(page_number: int) -> bytes:
    seed = page_number + 1
    material = bytearray(16)
    for i in range(4):
        value = (seed * 0x9EF4 - (seed // 0xCE26) * 0x7FFFFF07) & 0xFFFFFFFF
        if value & 0x80000000:
            value = (value + 0x7FFFFF07) & 0xFFFFFFFF
        seed = value
        struct.pack_into('<I', material, i * 4, value)
    return hashlib.md5(bytes(material)).digest()


def _is_encrypted_header(page: bytes) -> bool:
    if len(page) < 24:
        return False
    magic = struct.unpack_from('<I', page, 20)[0]
    if magic != 0x20204000:
        return False
    page_size = ((page[16] & 0xFF) << 8) | ((page[17] & 0xFF) << 16)
    diff = page_size - 0x200
    if diff < 0 or diff > 0xFE00:
        return False
    return (page_size & (page_size - 1)) == 0 and page_size != 0


def decrypt_db_file(src_path: str, dst_path: str) -> None:
    """把加密的 KGMusicV3.db 解密成明文 SQLite 文件。已是明文则直接复制。"""
    _require_aes()
    size = os.path.getsize(src_path)
    if size < DB_PAGE_SIZE:
        raise KggError('KGMusicV3.db ended before first page')

    with open(src_path, 'rb') as fin, open(dst_path, 'wb') as fout:
        first = bytearray(fin.read(DB_PAGE_SIZE))
        if len(first) < DB_PAGE_SIZE:
            raise KggError('KGMusicV3.db ended before first page')

        if bytes(first[:16]) == SQLITE_HEADER:
            # 已是明文数据库
            encrypted = False
            fout.write(first)
        else:
            encrypted = True
            if not _is_encrypted_header(first):
                raise KggError('Invalid encrypted KGG database header')
            expected = bytes(first[16:24])
            first[16:24] = first[8:16]
            cipher = _AES.new(db_page_key(1), _AES.MODE_CBC, db_page_iv(1))
            dec = cipher.decrypt(bytes(first[16:DB_PAGE_SIZE]))
            first[16:] = dec
            if bytes(first[16:24]) != expected:
                raise KggError('KGG database page 1 integrity check failed (wrong master key?)')
            first[0:16] = SQLITE_HEADER
            fout.write(first)

        page_number = 2
        while True:
            page = fin.read(DB_PAGE_SIZE)
            if not page:
                break
            if len(page) < DB_PAGE_SIZE:
                raise KggError('KGMusicV3.db truncated mid-page at page %d' % page_number)
            if encrypted:
                cipher = _AES.new(db_page_key(page_number), _AES.MODE_CBC, db_page_iv(page_number))
                page = cipher.decrypt(page)
            fout.write(page)
            page_number += 1


# ---------------------------------------------------------------------------
# 密钥库 (index.js parseKeyMap + KggDatabaseReader.kt)
# ---------------------------------------------------------------------------
def parse_key_map(text: str) -> dict:
    """解析 kgg.key 文本 ("id$ekey" 每行)。"""
    result = {}
    for i, line in enumerate(text.splitlines()):
        line = line.strip()
        if not line:
            continue
        sep = line.find('$')
        if sep <= 0 or sep != line.rfind('$'):
            raise KggError('Invalid kgg.key line %d: %s' % (i + 1, line[:40]))
        key_id, key = line[:sep], line[sep + 1:]
        if not key_id or not key:
            raise KggError('Invalid kgg.key line %d: %s' % (i + 1, line[:40]))
        result[key_id] = key
    return result


def _query_keys(db_path: str) -> dict:
    """在明文 SQLite 中查询 EncryptionKeyId -> EncryptionKey。"""
    keys = {}
    conn = sqlite3.connect('file:%s?mode=ro' % db_path.replace('\\', '/'), uri=True)
    try:
        cur = conn.cursor()
        tables = []
        try:
            rows = cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            tables = [r[0] for r in rows]
        except sqlite3.DatabaseError:
            return keys
        # 优先 ShareFileItems, 其次扫描同名列的表
        if 'ShareFileItems' in tables:
            candidates = ['ShareFileItems'] + [t for t in tables if t != 'ShareFileItems']
        else:
            candidates = tables
        for name in candidates:
            try:
                cols = [r[1] for r in cur.execute('PRAGMA table_info("%s")' % name)]
            except sqlite3.DatabaseError:
                continue
            if 'EncryptionKeyId' in cols and 'EncryptionKey' in cols:
                try:
                    rows = cur.execute(
                        'SELECT EncryptionKeyId, EncryptionKey FROM "%s" '
                        "WHERE EncryptionKeyId IS NOT NULL AND EncryptionKeyId != '' "
                        "AND EncryptionKey IS NOT NULL AND EncryptionKey != ''" % name).fetchall()
                except sqlite3.DatabaseError:
                    continue
                for key_id, key in rows:
                    if key_id and key and str(key_id).strip() and str(key).strip():
                        keys[str(key_id)] = str(key)
                if keys:
                    break
        return keys
    finally:
        conn.close()


class KeyStore:
    """KGG 密钥提供者: kgg.key 文本文件 + KGMusicV3.db。带缓存。"""

    def __init__(self):
        self._keys = {}
        self._db_cache_path = None     # 已解密的 db 路径 (mtime 缓存)
        self._db_cache_mtime = None
        self.sources = []
        self.tmp_dir = None            # 解密 db 的临时目录 (None = 系统默认)

    def __len__(self):
        return len(self._keys)

    def find(self, key_id: str):
        return self._keys.get(key_id)

    def load_key_file(self, path: str) -> int:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            loaded = parse_key_map(f.read())
        self._keys.update(loaded)
        self.sources.append(path)
        return len(loaded)

    def load_db(self, path: str, force: bool = False) -> int:
        """解密 KGMusicV3.db (带缓存) 并加载密钥。返回加载数量。"""
        if not os.path.isfile(path):
            return 0
        mtime = os.path.getmtime(path)
        if (not force and self._db_cache_path == path and self._db_cache_mtime == mtime
                and os.path.exists(self._temp_db or '')):
            loaded = _query_keys(self._temp_db)
            self._keys.update(loaded)
            return len(loaded)
        fd, tmp = tempfile.mkstemp(prefix='kggdb-', suffix='.sqlite', dir=self.tmp_dir)
        os.close(fd)
        try:
            decrypt_db_file(path, tmp)
            loaded = _query_keys(tmp)
        finally:
            # 保留临时文件用于缓存; 进程退出时由系统清理
            self._old_temp = getattr(self, '_temp_db', None)
            self._temp_db = tmp
        if getattr(self, '_old_temp', None):
            try:
                os.unlink(self._old_temp)
            except OSError:
                pass
        self._db_cache_path = path
        self._db_cache_mtime = mtime
        self._keys.update(loaded)
        if path not in self.sources:
            self.sources.append(path)
        return len(loaded)

    _temp_db = None

    def load_defaults(self) -> None:
        """自动加载默认位置的 KGMusicV3.db (优先程序同目录, 其次 APPDATA)。"""
        path = default_db_path()
        if os.path.isfile(path):
            try:
                self.load_db(path)
            except Exception:
                pass

    def cleanup(self):
        tmp = getattr(self, '_temp_db', None)
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            self._temp_db = None


# ---------------------------------------------------------------------------
# 文件解密 (index.js decrypt/decodeFile)
# ---------------------------------------------------------------------------
def sniff_format(probe: bytes) -> str:
    if len(probe) < 4:
        return 'mp3'
    if probe[0] == 0x49 and probe[1] == 0x44 and probe[2] == 0x33:
        return 'mp3'
    if probe[:4] == b'fLaC':
        return 'flac'
    if probe[:4] == b'OggS':
        return 'ogg'
    if probe[:4] == b'RIFF':
        return 'wav'
    if probe[0] == 0xFF and (probe[1] & 0xE0) == 0xE0:
        return 'mp3'
    if len(probe) >= 8 and probe[4:8] == b'ftyp':
        return 'm4a'
    return 'mp3'


def decrypt_file(input_path: str, output_path: str, keystore: KeyStore,
                 chunk_size: int = 64 * 1024, progress_cb=None) -> str:
    """解密 .kgg -> 原始音频文件, 返回嗅探出的格式 (mp3/flac/ogg/...)。"""
    size = os.path.getsize(input_path)
    with open(input_path, 'rb') as fin:
        prefix = fin.read(min(PREFIX_SIZE, size))
        if len(prefix) < 16 or prefix[:16] != MAGIC:
            raise KggError('Not a valid KGG v5 file (invalid magic)')
        hdr = parse_header(prefix)
        if hdr.crypto_version != 5:
            raise KggError('KGG crypto version %d 不受支持 (仅支持 v5)' % hdr.crypto_version)

        encoded = keystore.find(hdr.key_id)
        if not encoded:
            total = len(keystore)
            if total == 0:
                raise KggError('未导入任何 KGG 密钥: 请确认酷狗密钥库 KGMusicV3.db 存在'
                               ' (默认 %s), 或在设置中导入 kgg.key / KGMusicV3.db' % default_db_path())
            raise KggError('缺少该文件的 KGG 密钥 (id=%s)。请在酷狗客户端播放一次该歌曲后重试。' % hdr.key_id)

        v1_key = unwrap_ekey(encoded)
        cipher = make_kgg_cipher(v1_key)

        audio_len = size - hdr.header_length
        if audio_len <= 0:
            raise KggError('KGG audio data is empty')

        fin.seek(hdr.header_length)
        probe = b''
        offset = 0
        with open(output_path, 'wb') as fout:
            while offset < audio_len:
                data = fin.read(min(chunk_size, audio_len - offset))
                if not data:
                    break
                buf = bytearray(data)
                cipher.apply(buf, offset)
                if len(probe) < 16:
                    probe += bytes(buf[:16 - len(probe)])
                fout.write(buf)
                offset += len(buf)
                if progress_cb:
                    progress_cb(offset, audio_len)
    return sniff_format(probe)
