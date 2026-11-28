# -*- coding: utf-8 -*-
"""QQ 音乐 .tm 系列处理 (移植自 unlock-music tm.ts / index.ts 路由)。

- .tm0/.tm3: 无需解密, 内容就是 MP3, 直接透传。
- .tm2/.tm6: 前 8 字节替换为 [00 00 00 20 66 74 79 70] ("\\0\\0\\0 ftyp") 即为 M4A。
"""
import os
import shutil

TM_HEADER = bytes([0x00, 0x00, 0x00, 0x20, 0x66, 0x74, 0x79, 0x70])

RAW_MP3_EXTS = ('.tm0', '.tm3')
M4A_EXTS = ('.tm2', '.tm6')


class TmError(Exception):
    pass


def fix_tm_header(data: bytes) -> bytes:
    """替换前 8 字节为 m4a ftyp 头。"""
    if len(data) < 8:
        raise TmError('TM 文件过小')
    return TM_HEADER + data[8:]


def decrypt_file(input_path: str, output_path: str, progress_cb=None) -> str:
    """处理 .tm 系列文件 -> output_path, 返回音频格式。"""
    ext = os.path.splitext(input_path)[1].lower()
    size = os.path.getsize(input_path)
    if ext in RAW_MP3_EXTS:
        shutil.copyfile(input_path, output_path)
        fmt = 'mp3'
    elif ext in M4A_EXTS:
        with open(input_path, 'rb') as fin, open(output_path, 'wb') as fout:
            head = fin.read(8)
            if len(head) < 8:
                raise TmError('TM 文件过小')
            fout.write(TM_HEADER)
            done = 8
            CHUNK = 64 * 1024
            while done < size:
                data = fin.read(min(CHUNK, size - done))
                if not data:
                    break
                fout.write(data)
                done += len(data)
        fmt = 'm4a'
    else:
        raise TmError('不支持的 TM 扩展名: %s' % ext)
    if progress_cb and size:
        progress_cb(size, size)
    return fmt
