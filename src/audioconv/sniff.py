# -*- coding: utf-8 -*-
"""音频格式嗅探 (严格模式: 无法识别返回 None)。

与 unlock-music utils.ts SniffAudioExt 同序。
"""

_WMA_HEAD = bytes([0x30, 0x26, 0xB2, 0x75, 0x8E, 0x66, 0xCF, 0x11,
                   0xA6, 0xD9, 0x00, 0xAA, 0x00, 0x62, 0xCE, 0x6C])


def sniff(data: bytes):
    """按文件头识别音频格式, 返回 'mp3'/'flac'/'ogg'/'wav'/'m4a'/'wma'/'aac'/'dff' 或 None。"""
    if not data or len(data) < 4:
        return None
    if data[:3] == b'ID3':
        return 'mp3'
    if data[:4] == b'fLaC':
        return 'flac'
    if data[:4] == b'OggS':
        return 'ogg'
    if data[:4] == b'RIFF':
        return 'wav'
    if data[0] == 0xFF and (data[1] & 0xE0) == 0xE0:
        return 'mp3'
    if len(data) >= 16 and data[:16] == _WMA_HEAD:
        return 'wma'
    if data[0] == 0xFF and data[1] == 0xF1:
        return 'aac'
    if data[:4] == b'FRM8':
        return 'dff'
    if len(data) >= 8 and data[4:8] == b'ftyp':
        return 'm4a'
    return None
