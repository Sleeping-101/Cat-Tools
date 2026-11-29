# -*- coding: utf-8 -*-
"""ffmpeg 定位与 MP3 转码封装。

查找顺序: 环境变量 AUDIOCONV_FFMPEG -> exe/项目同目录 ffmpeg.exe -> PATH
-> imageio_ffmpeg 捆绑二进制 (仅源码运行时可用, 打包版已排除)。
"""
import os
import re
import shutil
import subprocess
import sys

try:
    import imageio_ffmpeg as _imageio_ffmpeg
except ImportError:  # pragma: no cover
    _imageio_ffmpeg = None

CREATE_NO_WINDOW = 0x08000000 if os.name == 'nt' else 0

_FFMPEG_PATH = None

_DURATION_RE = re.compile(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)')
_TIME_RE = re.compile(r'time=\s*(\d+):(\d+):(\d+(?:\.\d+)?)')
_META_LINE_RE = re.compile(r'^\s{2,}([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.+)$')
_TAG_KEYS = {'title', 'artist', 'album', 'album_artist', 'genre', 'date', 'track',
             'disc', 'comment', 'composer', 'performer', 'copyright', 'encoded_by',
             'language'}


class FfmpegError(Exception):
    pass


def app_dir() -> str:
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def get_ffmpeg() -> str:
    global _FFMPEG_PATH
    if _FFMPEG_PATH:
        return _FFMPEG_PATH
    candidates = []
    env = os.environ.get('AUDIOCONV_FFMPEG')
    if env:
        candidates.append(env)
    candidates.append(os.path.join(app_dir(), 'ffmpeg.exe'))
    found = shutil.which('ffmpeg')
    if found:
        candidates.append(found)
    for c in candidates:
        if c and os.path.isfile(c):
            _FFMPEG_PATH = c
            return c
    if _imageio_ffmpeg is not None:
        try:
            p = _imageio_ffmpeg.get_ffmpeg_exe()
            if os.path.isfile(p):
                _FFMPEG_PATH = p
                return p
        except Exception:
            pass
    raise FfmpegError('未找到 ffmpeg。请将 ffmpeg.exe 放在本程序同目录，'
                      '或安装到系统 PATH，或设置环境变量 AUDIOCONV_FFMPEG。')


def _popen(cmd):
    kwargs = {}
    if os.name == 'nt':
        kwargs['creationflags'] = CREATE_NO_WINDOW
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)


def probe_duration_seconds(path: str):
    """返回媒体时长(秒), 失败返回 None。"""
    try:
        ff = get_ffmpeg()
    except FfmpegError:
        return None
    try:
        p = _popen([ff, '-hide_banner', '-i', path])
        _, err = p.communicate(timeout=30)
        m = _DURATION_RE.search(err.decode('utf-8', errors='replace'))
        if m:
            return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
    except Exception:
        pass
    return None


def probe_media(path: str):
    """返回 (源标签 dict, 是否含内嵌封面)。失败返回 ({}, False)。"""
    tags, has_cover = {}, False
    try:
        ff = get_ffmpeg()
    except FfmpegError:
        return tags, has_cover
    try:
        p = _popen([ff, '-hide_banner', '-i', path])
        _, err = p.communicate(timeout=30)
        text = err.decode('utf-8', errors='replace')
    except Exception:
        return tags, has_cover
    low = text.lower()
    if 'attached pic' in low or re.search(r'Stream #\d+:\d+[^\n]*Video:', text):
        has_cover = True
    for line in text.splitlines():
        m = _META_LINE_RE.match(line)
        if not m:
            continue
        k = m.group(1).strip().lower()
        v = m.group(2).strip()
        if k == 'albumartist':
            k = 'album_artist'
        if k in _TAG_KEYS and v and k not in tags:
            tags[k] = v
    return tags, has_cover


def _merge_tags(src_tags, extra):
    """源标签优先, 缺失的键用 extra(文件名/NCM 元数据) 补齐。"""
    merged = dict(src_tags or {})
    for k, v in (extra or {}).items():
        if v and not merged.get(k):
            merged[k] = v
    return merged


def _metadata_args(tags):
    args = []
    for k, v in (tags or {}).items():
        if v:
            args += ['-metadata', '%s=%s' % (k, v)]
    return args


def bitrate_args(bitrate: str):
    b = (bitrate or '320k').strip().lower()
    if b.startswith('vbr'):
        m = re.search(r'v\d?', b.replace(' ', ''))
        q = '2'
        if m and m.group(0) != 'v':
            q = m.group(0)[1]
        return ['-codec:a', 'libmp3lame', '-q:a', q]
    if not b.endswith('k'):
        b += 'k'
    return ['-codec:a', 'libmp3lame', '-b:a', b]


def transcode_to_mp3(input_path: str, output_path: str, bitrate: str = '320k',
                     tags=None, cover_path: str = None, keep_source_metadata: bool = False,
                     progress_cb=None, total_seconds=None, sample_rate: str = None):
    """用 ffmpeg 把 input_path 转成 MP3。

    tags: dict(title/artist/album...)；cover_path: 封面图片 (嵌入 attached_pic)；
    keep_source_metadata: 保留输入文件自带标签 (-map_metadata 0)；
    progress_cb(done_seconds, total_seconds)。
    失败抛 FfmpegError(含 stderr 尾部)。
    """
    ff = get_ffmpeg()
    src_tags, src_cover = probe_media(input_path)
    cmd = [ff, '-hide_banner', '-y', '-v', 'error', '-stats', '-i', input_path]
    have_cover_file = bool(cover_path and os.path.isfile(cover_path))
    if have_cover_file:
        cmd += ['-i', cover_path]
    cmd += ['-map', '0:a']
    if have_cover_file:
        ext = os.path.splitext(cover_path)[1].lower()
        vcodec = 'png' if ext == '.png' else 'mjpeg'
        cmd += ['-map', '1:v', '-c:v', vcodec, '-disposition:v:0', 'attached_pic']
    elif src_cover:
        # 保留源文件内嵌封面 (attached_pic 视频流)
        cmd += ['-map', '0:v', '-c:v', 'copy', '-disposition:v:0', 'attached_pic']
    else:
        cmd += ['-vn']
    cmd += bitrate_args(bitrate)
    sr = (sample_rate or '').strip().lower()
    if sr and sr not in ('auto', '与源音频一致'):
        cmd += ['-ar', sr.replace('hz', '').strip()]
    cmd += ['-id3v2_version', '3', '-write_id3v1', '1']
    cmd += _metadata_args(_merge_tags(src_tags, tags))
    cmd += [output_path]

    if total_seconds is None:
        total_seconds = probe_duration_seconds(input_path)

    p = _popen(cmd)
    err_chunks = []
    try:
        assert p.stderr is not None
        for raw in iter(p.stderr.readline, b''):
            line = raw.decode('utf-8', errors='replace')
            err_chunks.append(line)
            if len(err_chunks) > 200:
                del err_chunks[:100]
            if progress_cb and total_seconds:
                m = _TIME_RE.search(line)
                if m:
                    done = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                    try:
                        progress_cb(min(done, total_seconds), total_seconds)
                    except Exception:
                        pass
    finally:
        p.stderr.close()
        rc = p.wait()
    if rc != 0:
        tail = ''.join(err_chunks)[-800:]
        try:
            if os.path.exists(output_path):
                os.unlink(output_path)
        except OSError:
            pass
        raise FfmpegError('ffmpeg 转码失败 (exit=%d): %s' % (rc, tail.strip()))
    return output_path


def remux_tags(input_path: str, output_path: str, tags=None, cover_path: str = None):
    """不重编码地给 MP3 写入标签/封面 (-c copy)。失败抛 FfmpegError。"""
    ff = get_ffmpeg()
    src_tags, src_cover = probe_media(input_path)
    cmd = [ff, '-hide_banner', '-y', '-v', 'error', '-i', input_path]
    have_cover_file = bool(cover_path and os.path.isfile(cover_path))
    if have_cover_file:
        ext = os.path.splitext(cover_path)[1].lower()
        vcodec = 'png' if ext == '.png' else 'mjpeg'
        cmd += ['-i', cover_path, '-map', '0:a', '-map', '1:v',
                '-c:a', 'copy', '-c:v', vcodec,
                '-disposition:v:0', 'attached_pic']
    elif src_cover:
        cmd += ['-map', '0:a', '-map', '0:v', '-c:a', 'copy', '-c:v', 'copy',
                '-disposition:v:0', 'attached_pic']
    else:
        cmd += ['-map', '0:a', '-c:a', 'copy', '-vn']
    cmd += ['-id3v2_version', '3', '-write_id3v1', '1']
    cmd += _metadata_args(_merge_tags(src_tags, tags))
    cmd += [output_path]
    p = _popen(cmd)
    _, err = p.communicate()
    if p.returncode != 0:
        try:
            if os.path.exists(output_path):
                os.unlink(output_path)
        except OSError:
            pass
        raise FfmpegError('写入标签失败: %s' % err.decode('utf-8', errors='replace')[-400:])
    return output_path


def looks_like_mp3(head: bytes) -> bool:
    return (len(head) >= 3 and head[:3] == b'ID3') or \
           (len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0)


def validate_audio(path: str) -> bool:
    """ffmpeg 全量解码校验, 无错误返回 True。"""
    ff = get_ffmpeg()
    p = _popen([ff, '-v', 'error', '-i', path, '-f', 'null', '-'])
    _, err = p.communicate()
    return p.returncode == 0 and not err.strip()


def mux_streams(video_path: str, audio_path: str, output_path: str,
                tags=None, progress_cb=None, total_seconds=None):
    """不重编码合并视频流 + 音频流 (B站 DASH m4s) 到 output_path。

    -c copy 直接封装; MP4 加 faststart。失败抛 FfmpegError(含 stderr 尾部)。
    """
    ff = get_ffmpeg()
    cmd = [ff, '-hide_banner', '-y', '-v', 'error', '-stats',
           '-i', video_path, '-i', audio_path,
           '-map', '0:v:0', '-map', '1:a:0',
           '-c', 'copy', '-shortest']
    ext = os.path.splitext(output_path)[1].lower()
    if ext in ('.mp4', '.m4v', '.mov'):
        cmd += ['-movflags', '+faststart']
    cmd += _metadata_args(tags)
    cmd += [output_path]
    if total_seconds is None:
        total_seconds = probe_duration_seconds(video_path)
    p = _popen(cmd)
    err_chunks = []
    try:
        for raw in iter(p.stderr.readline, b''):
            line = raw.decode('utf-8', errors='replace')
            err_chunks.append(line)
            if len(err_chunks) > 200:
                del err_chunks[:100]
            if progress_cb and total_seconds:
                m = _TIME_RE.search(line)
                if m:
                    done = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
                    try:
                        progress_cb(min(done, total_seconds), total_seconds)
                    except Exception:
                        pass
    finally:
        p.stderr.close()
        rc = p.wait()
    if rc != 0:
        tail = ''.join(err_chunks)[-800:]
        try:
            if os.path.exists(output_path):
                os.unlink(output_path)
        except OSError:
            pass
        raise FfmpegError('音视频合并失败 (exit=%d): %s' % (rc, tail.strip()))
    return output_path
