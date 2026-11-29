# -*- coding: utf-8 -*-
"""视频/图片转换 (ffmpeg + Pillow)。

- convert_video: 视频互转 / 提取 MP3 / m3u8 下载合并 (先 -c copy, 失败重编码)。
- convert_image: 图片互转 (jpg/bmp 透明贴白底, gif 转 P, ico 多尺寸, 其余保留 alpha)。
- 导入本模块时为 converter 安装分类支持 (category/video_format/image_format),
  使 converter.accepts(path, category) 与 converter.convert_file 能分发视频/图片。
"""
import os
import re
import subprocess

from . import ffmpeg_util

VIDEO_EXTS = {'mp4', 'mkv', 'avi', 'mov', 'wmv', 'flv', 'webm', 'm4v', 'mpg',
              'mpeg', 'ts', 'm2ts', '3gp', 'rmvb', 'rm', 'vob', 'f4v'}
IMAGE_EXTS = {'png', 'jpg', 'jpeg', 'webp', 'bmp', 'gif', 'tif', 'tiff', 'ico'}
M3U8_EXTS = {'m3u8', 'm3u'}
VIDEO_FORMATS = ['mp4', 'mkv', 'avi', 'mov', 'webm', 'gif', 'mp3']
IMAGE_FORMATS = ['png', 'jpg', 'webp', 'bmp', 'gif', 'tiff', 'ico']

CREATE_NO_WINDOW = 0x08000000

_TIME_RE = re.compile(r'time=\s*(\d+):(\d+):(\d+(?:\.\d+)?)')
_CRF_X264 = {'high': '18', 'standard': '23', 'small': '28'}
_CRF_VPX = {'high': '4', 'standard': '10', 'small': '20'}
_BV_VPX = {'high': '2M', 'standard': '1M', 'small': '600k'}
_ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


class MediaError(Exception):
    pass


def media_kind(path):
    """按扩展名分类: 'm3u8' / 'video' / 'image' / None。"""
    ext = os.path.splitext(path)[1].lower().lstrip('.')
    if ext in M3U8_EXTS:
        return 'm3u8'
    if ext in VIDEO_EXTS:
        return 'video'
    if ext in IMAGE_EXTS:
        return 'image'
    return None


def _safe_cb(cb, frac):
    if cb:
        try:
            cb(max(0.0, min(1.0, frac)))
        except Exception:
            pass


def _remove_quiet(path):
    try:
        if path and os.path.exists(path):
            os.unlink(path)
    except OSError:
        pass


def _run_ffmpeg(ff, src, dst, args, total_seconds, progress_cb):
    """运行一次 ffmpeg, 解析 stderr 的 time= 进度。返回 (exit_code, stderr 尾部)。"""
    cmd = [ff, '-hide_banner', '-nostdin', '-y', '-v', 'error', '-stats',
           '-i', src] + list(args) + [dst]
    kwargs = {'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL,
              'stderr': subprocess.PIPE}
    if os.name == 'nt':
        kwargs['creationflags'] = CREATE_NO_WINDOW
    p = subprocess.Popen(cmd, **kwargs)
    chunks = []
    buf = b''

    def handle(line):
        if not line:
            return
        chunks.append(line)
        if len(chunks) > 200:
            del chunks[:100]
        if progress_cb and total_seconds:
            m = _TIME_RE.search(line)
            if m:
                done = (int(m.group(1)) * 3600 + int(m.group(2)) * 60
                        + float(m.group(3)))
                _safe_cb(progress_cb, done / total_seconds)

    try:
        while True:
            ch = p.stderr.read(1)
            if not ch:
                break
            if ch in (b'\r', b'\n'):
                handle(buf.decode('utf-8', errors='replace'))
                buf = b''
            else:
                buf += ch
        handle(buf.decode('utf-8', errors='replace'))
    finally:
        p.stderr.close()
        rc = p.wait()
    return rc, '\n'.join(chunks)[-800:]


def convert_video(src, dst, out_fmt, quality='standard', bitrate='320k',
                  progress_cb=None):
    """ffmpeg 视频转换。out_fmt='mp3' 时仅提取音频。失败抛 MediaError。

    progress_cb(frac 0..1)。m3u8 输入先尝试 -c copy, 失败再重编码。
    """
    fmt = (out_fmt or '').strip().lower().lstrip('.')
    if fmt not in VIDEO_FORMATS:
        raise MediaError('不支持的视频输出格式: %s' % out_fmt)
    if not os.path.isfile(src):
        raise MediaError('输入文件不存在: %s' % src)
    try:
        ff = ffmpeg_util.get_ffmpeg()
    except ffmpeg_util.FfmpegError as e:
        raise MediaError(str(e))
    out_dir = os.path.dirname(os.path.abspath(dst))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    total = ffmpeg_util.probe_duration_seconds(src)
    bitrate = (bitrate or '320k').strip() or '320k'
    q = (quality or 'standard').strip().lower()

    if fmt == 'mp3':
        # 只映射音频, 避免 mp3 muxer 的 attached picture 错误
        args = ['-vn', '-map', '0:a:0?', '-c:a', 'libmp3lame', '-b:a', bitrate]
    elif fmt in ('mp4', 'mkv', 'mov'):
        args = ['-map', '0:v:0', '-map', '0:a:0?',
                '-c:v', 'libx264', '-crf', _CRF_X264.get(q, '23'),
                '-preset', 'medium', '-pix_fmt', 'yuv420p', '-c:a', 'aac']
        if fmt == 'mp4':
            args += ['-movflags', '+faststart']
    elif fmt == 'webm':
        args = ['-map', '0:v:0', '-map', '0:a:0?',
                '-c:v', 'libvpx', '-crf', _CRF_VPX.get(q, '10'),
                '-b:v', _BV_VPX.get(q, '1M'), '-c:a', 'libvorbis']
    elif fmt == 'avi':
        args = ['-map', '0:v:0', '-map', '0:a:0?',
                '-c:v', 'mpeg4', '-q:v', '5',
                '-c:a', 'libmp3lame', '-b:a', bitrate]
    else:  # gif
        args = ['-map', '0:v:0', '-vf', 'fps=12,scale=480:-1:flags=lanczos', '-an']

    if media_kind(src) == 'm3u8' and fmt != 'mp3':
        rc, _tail = _run_ffmpeg(ff, src, dst,
                                ['-c', 'copy', '-bsf:a', 'aac_adtstoasc'],
                                total, progress_cb)
        if rc == 0:
            _safe_cb(progress_cb, 1.0)
            return dst
        _remove_quiet(dst)  # copy 失败 -> 重编码

    rc, tail = _run_ffmpeg(ff, src, dst, args, total, progress_cb)
    if rc != 0:
        _remove_quiet(dst)
        raise MediaError('ffmpeg 转换失败 (exit=%d): %s' % (rc, tail.strip()))
    _safe_cb(progress_cb, 1.0)
    return dst


def _has_alpha(im):
    return im.mode in ('RGBA', 'LA', 'PA') or \
        (im.mode == 'P' and 'transparency' in im.info)


def convert_image(src, dst, out_fmt, quality=90, progress_cb=None):
    """Pillow 图片转换。jpg/bmp 透明贴白底; gif 转 P; ico 多尺寸; 其余保留 alpha。

    失败抛 MediaError。progress_cb(1.0)。
    """
    fmt = (out_fmt or '').strip().lower().lstrip('.')
    if fmt == 'jpeg':
        fmt = 'jpg'
    if fmt == 'tif':
        fmt = 'tiff'
    if fmt not in IMAGE_FORMATS:
        raise MediaError('不支持的图片输出格式: %s' % out_fmt)
    if not os.path.isfile(src):
        raise MediaError('输入文件不存在: %s' % src)
    try:
        from PIL import Image
    except ImportError as e:
        raise MediaError('Pillow 不可用: %s' % e)
    out_dir = os.path.dirname(os.path.abspath(dst))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    try:
        q = int(quality)
    except (TypeError, ValueError):
        q = 90
    q = max(1, min(100, q))
    try:
        with Image.open(src) as im:
            im.load()
            if fmt in ('jpg', 'bmp'):
                if _has_alpha(im):
                    rgba = im.convert('RGBA')
                    bg = Image.new('RGB', rgba.size, (255, 255, 255))
                    bg.paste(rgba, mask=rgba.getchannel('A'))
                    out = bg
                else:
                    out = im.convert('RGB')
                if fmt == 'jpg':
                    out.save(dst, 'JPEG', quality=q)
                else:
                    out.save(dst, 'BMP')
            elif fmt == 'gif':
                if im.mode == 'P':
                    out = im.copy()
                else:
                    out = im.convert('RGB').convert('P', palette=Image.ADAPTIVE)
                out.save(dst, 'GIF')
            elif fmt == 'ico':
                out = im.convert('RGBA')
                out.save(dst, 'ICO', sizes=_ICO_SIZES)
            elif fmt == 'webp':
                if im.mode not in ('RGB', 'RGBA'):
                    out = im.convert('RGBA' if _has_alpha(im) else 'RGB')
                else:
                    out = im
                out.save(dst, 'WEBP', quality=q)
            elif fmt == 'tiff':
                if im.mode in ('1', 'L', 'LA', 'RGB', 'RGBA', 'P', 'I', 'F', 'CMYK'):
                    out = im
                else:
                    out = im.convert('RGBA' if _has_alpha(im) else 'RGB')
                out.save(dst, 'TIFF')
            else:  # png: 保留原模式 (含 alpha)
                im.save(dst, 'PNG')
    except Exception as e:
        raise MediaError('图片转换失败: %s: %s' % (type(e).__name__, e))
    _safe_cb(progress_cb, 1.0)
    return dst


# ---------------------------------------------------------------------------
# converter 集成: 本仓库的 converter.py 为纯音频版 (accepts 只接受 path,
# convert_file 无分类分发)。按任务约束只能改 media.py, 故在导入时安装兼容层:
# 给 Settings 补分类默认值, 包装 accepts/convert_file 支持 video/image 分类。
# 音频路径完全走原实现, 不改变既有行为。
# ---------------------------------------------------------------------------

def _convert_media_file(path, settings, progress_cb=None, log=None):
    from . import converter
    log = log or (lambda *a: None)

    def p(frac, msg=''):
        if progress_cb:
            try:
                progress_cb(max(0.0, min(1.0, frac)), msg)
            except Exception:
                pass

    try:
        if not os.path.isfile(path):
            return {'input': path, 'output': None, 'status': 'error',
                    'message': '文件不存在'}
        category = getattr(settings, 'category', 'audio')
        kind = media_kind(path)
        if category == 'video':
            if kind not in ('video', 'm3u8'):
                return {'input': path, 'output': None, 'status': 'skipped',
                        'message': '不支持的视频扩展名 (%s)' % os.path.splitext(path)[1]}
            fmt = (getattr(settings, 'video_format', 'mp4') or 'mp4').strip().lower()
            if fmt == 'jpeg':
                fmt = 'jpg'
            if fmt not in VIDEO_FORMATS:
                return {'input': path, 'output': None, 'status': 'error',
                        'message': '不支持的视频输出格式: %s' % fmt}
        else:
            if kind != 'image':
                return {'input': path, 'output': None, 'status': 'skipped',
                        'message': '不支持的图片扩展名 (%s)' % os.path.splitext(path)[1]}
            fmt = (getattr(settings, 'image_format', 'png') or 'png').strip().lower()
            if fmt == 'jpeg':
                fmt = 'jpg'
            if fmt == 'tif':
                fmt = 'tiff'
            if fmt not in IMAGE_FORMATS:
                return {'input': path, 'output': None, 'status': 'error',
                        'message': '不支持的图片输出格式: %s' % fmt}

        stem = os.path.splitext(os.path.basename(path))[0]
        out_dir = getattr(settings, 'output_dir', '') or \
            os.path.dirname(os.path.abspath(path))
        os.makedirs(out_dir, exist_ok=True)
        out_path = converter.unique_output_path(
            out_dir, stem, '.' + fmt, getattr(settings, 'overwrite', False))
        if os.path.abspath(out_path) == os.path.abspath(path):
            return {'input': path, 'output': path, 'status': 'skipped',
                    'message': '输入输出相同'}
        p(0.05, '转换中')
        if category == 'video':
            cb = (lambda frac: p(0.05 + 0.95 * frac, '转换中')) if progress_cb else None
            convert_video(path, out_path, fmt,
                          quality=getattr(settings, 'video_quality', 'standard'),
                          bitrate=getattr(settings, 'bitrate', '320k'),
                          progress_cb=cb)
        else:
            cb = (lambda frac: p(0.05 + 0.95 * frac, '转换中')) if progress_cb else None
            convert_image(path, out_path, fmt,
                          quality=getattr(settings, 'image_quality', 90),
                          progress_cb=cb)
        p(1.0, '完成')
        return {'input': path, 'output': out_path, 'status': 'ok',
                'message': '已转换为 %s' % fmt}
    except MediaError as e:
        return {'input': path, 'output': None, 'status': 'error', 'message': str(e)}
    except Exception as e:
        log('媒体转换意外错误: %s: %s' % (type(e).__name__, e))
        return {'input': path, 'output': None, 'status': 'error',
                'message': '意外错误: %s: %s' % (type(e).__name__, e)}


def _install_converter_support():
    from . import converter
    if getattr(converter, '_audioconv_media_patched', False):
        return
    # 新版 converter 在顶层 import media, 此刻 converter 尚未初始化完成
    # (Settings/accepts 未定义)。新版原生支持分类, 直接跳过兼容层,
    # 避免循环导入 AttributeError。
    settings_cls = getattr(converter, 'Settings', None)
    if settings_cls is None or not hasattr(converter, 'accepts') \
            or not hasattr(converter, 'convert_file'):
        return
    # converter 若已原生支持分类 (accepts(path, category) 双参签名),
    # 则不安装兼容层, 避免包装新版函数造成签名/分发冲突。
    # 注意: 新版 Settings.category 是 __init__ 实例属性, 不能用类属性探测。
    try:
        import inspect
        params = list(inspect.signature(converter.accepts).parameters.values())
        if len(params) >= 2 or any(
                p.kind == inspect.Parameter.VAR_POSITIONAL for p in params):
            return
    except (TypeError, ValueError):
        pass
    for k, v in (('category', 'audio'), ('video_format', 'mp4'),
                 ('image_format', 'png'), ('bili_mode', 'video'),
                 ('video_quality', 'standard'), ('image_quality', 90)):
        if not hasattr(settings_cls, k):
            setattr(settings_cls, k, v)

    _orig_accepts = converter.accepts

    def accepts(path, category='audio'):
        if category == 'video':
            return media_kind(path) in ('video', 'm3u8')
        if category == 'image':
            return media_kind(path) == 'image'
        return _orig_accepts(path)

    _orig_convert_file = converter.convert_file

    def convert_file(path, settings, ctx=None, progress_cb=None, log=None):
        if getattr(settings, 'category', 'audio') in ('video', 'image'):
            return _convert_media_file(path, settings,
                                       progress_cb=progress_cb, log=log)
        return _orig_convert_file(path, settings, ctx=ctx,
                                  progress_cb=progress_cb, log=log)

    converter.accepts = accepts
    converter.convert_file = convert_file
    converter._audioconv_media_patched = True


_install_converter_support()