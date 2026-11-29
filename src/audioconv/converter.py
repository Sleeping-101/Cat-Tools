# -*- coding: utf-8 -*-
"""转换编排: 输入文件 -> (解密) -> 原始音频 -> MP3 (或保持原始格式)。

支持的加密格式:
- 网易云 .ncm / .uc (PC 缓存, XOR 0xA3)
- 酷狗 .kgm/.kgma/.vpr (v2), .kgg (v5, 需 KGMusicV3.db 或 kgg.key)
- 酷我 .kwm (双密钥布局自动嗅探)
- 虾米 .xm (ifmt magic; 非加密内容透传)
- QQ 音乐 .tm0/.tm3 (MP3 透传), .tm2/.tm6 (ftyp 头修复 -> M4A),
  .qmc*/.tkm/.bkc*/666c6163 等 (v1 静态掩码),
  .mflac*/.mgg*/.mmp4/.qqma 等 (v2 内嵌 ekey; musicex 需 Cookie; 无 key 回退 v1)
通用格式 (flac/wav/ogg/m4a/aac/wma/ape/...) 直接 ffmpeg 转 MP3。
输出模式: output_format='mp3' 全部转 MP3; 'keep' 解密后保持原始格式。
"""
import os
import re
import shutil
import traceback

from . import ffmpeg_util, kgg, kgm, kuwo, kugou_cover, ncm, ncmuc, qmc, qqtm, xiami
from . import media, bili


def _norm_exts(exts):
    """归一化扩展名集合为小写带点形式 ('.mp4')。"""
    out = set()
    for e in exts or ():
        e = str(e).lower().strip()
        if e and not e.startswith('.'):
            e = '.' + e
        if e:
            out.add(e)
    return out


VIDEO_EXTS = _norm_exts(getattr(media, 'VIDEO_EXTS', ()))
M3U8_EXTS = _norm_exts(getattr(media, 'M3U8_EXTS', ()))
IMAGE_EXTS = _norm_exts(getattr(media, 'IMAGE_EXTS', ()))

DRM_EXTS = set()
DRM_EXTS.add('.ncm')
DRM_EXTS.update(('.kgm', '.kgma', '.vpr'))
DRM_EXTS.add('.kgg')
DRM_EXTS.add('.kwm')
DRM_EXTS.update(('.uc', '.uc!'))
DRM_EXTS.add('.xm')
DRM_EXTS.update(qqtm.RAW_MP3_EXTS)
DRM_EXTS.update(qqtm.M4A_EXTS)
DRM_EXTS.update(qmc.EXT_MAP.keys())

GENERIC_EXTS = {
    '.mp3', '.flac', '.wav', '.wave', '.ogg', '.oga', '.opus', '.m4a', '.mp4',
    '.aac', '.wma', '.ape', '.aiff', '.aif', '.mka', '.tta', '.amr', '.ac3',
    '.dsf', '.dff', '.wv',
}

ALL_EXTS = DRM_EXTS | GENERIC_EXTS

_ILLEGAL_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class ConvertError(Exception):
    pass


class Settings:
    def __init__(self):
        self.output_dir = ''          # 空 = 与源文件同目录
        self.bitrate = '320k'         # '320k'/'256k'/... 或 'vbr v2'
        self.output_format = 'mp3'    # 'mp3' = 全部转 MP3; 'keep' = 保持原始格式
        self.sample_rate = 'auto'      # 'auto' = 与源音频一致; 否则 '44100'/'48000'
        self.copy_mp3 = True          # 结果已是 MP3 时直接复制不重编码
        self.kgg_key_file = ''        # kgg.key 路径 (可选)
        self.kgmusic_db = ''          # KGMusicV3.db 路径 (空 = 默认位置)
        self.qq_cookie = ''           # QQ 音乐 VIP Cookie (musicex 需要)
        self.ekey = ''                # QMCv2 手动 ekey (可选)
        self.tmp_dir = ''             # 解密临时目录 (空 = 输出目录)
        self.overwrite = False
        self.keep_decrypted = False   # 保留解密出的原始音频 (调试)
        self.embed_cover = True       # 封面始终嵌入输出 (内置默认, 不提供开关)
        self.theme = 'violet'         # 界面主题色调
        self.animations = True        # 页面切换动效
        self.category = 'audio'       # 当前分类: audio/video/image/bili
        self.video_format = 'mp4'     # 视频输出格式
        self.video_quality = 'standard'  # high/standard/small
        self.image_format = 'png'     # 图片输出格式
        self.image_quality = 90       # 图片压缩质量 (1-100)
        self.bili_mode = 'video'      # B站下载模式: video=完整视频 / audio=提取音频MP3

    def to_dict(self):
        return {k: getattr(self, k) for k in (
            'output_dir', 'bitrate', 'output_format', 'sample_rate', 'copy_mp3',
            'kgg_key_file', 'kgmusic_db', 'qq_cookie', 'ekey', 'tmp_dir', 'overwrite',
            'keep_decrypted', 'theme', 'animations',
            'category', 'video_format', 'video_quality',
            'image_format', 'image_quality', 'bili_mode')}

    def update(self, d):
        for k, v in (d or {}).items():
            if hasattr(self, k):
                setattr(self, k, v)
        self.embed_cover = True   # 封面为内置默认行为, 不接受外部关闭


def default_output_dir() -> str:
    """程序默认输出目录: 程序所在目录下的 download 文件夹。

    GUI/CLI 未指定输出目录时使用; 转换时会自动创建该文件夹。
    """
    from .ffmpeg_util import app_dir
    return os.path.join(app_dir(), 'download')


def sanitize_filename(name: str) -> str:
    name = _ILLEGAL_RE.sub('_', name).strip('. ')
    return name or 'audio'


def unique_output_path(out_dir: str, stem: str, ext: str = '.mp3',
                       overwrite: bool = False) -> str:
    stem = sanitize_filename(stem)
    base = os.path.join(out_dir, stem + ext)
    if overwrite or not os.path.exists(base):
        return base
    i = 2
    while True:
        cand = os.path.join(out_dir, '%s (%d)%s' % (stem, i, ext))
        if not os.path.exists(cand):
            return cand
        i += 1


def tags_from_filename(path: str):
    stem = os.path.splitext(os.path.basename(path))[0]
    if ' - ' in stem:
        artist, _, title = stem.partition(' - ')
        return {'title': title.strip(), 'artist': artist.strip()}
    return {'title': stem.strip()}


def _effective_drm_ext(path: str):
    """复合下载扩展名 (xxx.mgg2.flac / xxx.mflac0.flac) 的真实 DRM 扩展名
    是倒数第二段。仅当外层是通用音频扩展名且内层是 DRM 扩展名时返回内层。"""
    base = os.path.basename(path)
    outer = os.path.splitext(base)[1].lower()
    if outer not in GENERIC_EXTS:
        return None
    inner = os.path.splitext(os.path.splitext(base)[0])[1].lower()
    if inner in DRM_EXTS:
        return inner
    return None


def _clean_stem(path: str) -> str:
    """输出文件名 stem: 去掉复合下载扩展名里的 DRM 段 (xxx.mgg2.flac -> xxx)。"""
    base = os.path.basename(path)
    stem = os.path.splitext(base)[0]
    if _effective_drm_ext(path):
        stem = os.path.splitext(stem)[0]
    return stem


def classify(path: str) -> str:
    if not os.path.exists(path) and bili.is_bili_input(path):
        return 'bili'
    ext = os.path.splitext(path)[1].lower()
    if ext in GENERIC_EXTS:
        inner = _effective_drm_ext(path)
        if inner:
            ext = inner
    if ext == '.ncm':
        return 'ncm'
    if ext == '.kgg':
        return 'kgg'
    if ext in ('.kgm', '.kgma', '.vpr'):
        return 'kgm'
    if ext == '.kwm':
        return 'kwm'
    if ext == '.uc':
        return 'uc'
    if ext == '.uc!':
        return 'uc_bang'
    if ext == '.xm':
        return 'xiami'
    if ext in qqtm.RAW_MP3_EXTS:
        return 'tm_raw'
    if ext in qqtm.M4A_EXTS:
        return 'tm_m4a'
    if ext in qmc.EXT_MAP:
        return 'qmc'
    if ext in GENERIC_EXTS:
        return 'generic'
    return 'unknown'


def accepts(path: str, category: str = 'audio') -> bool:
    """判断输入是否属于指定分类的可转换项。"""
    if category == 'bili':
        return bool(bili.is_bili_input(path))
    ext = os.path.splitext(path)[1].lower()
    if category == 'video':
        return ext in (VIDEO_EXTS | M3U8_EXTS)
    if category == 'image':
        return ext in IMAGE_EXTS
    return classify(path) != 'unknown'


class BatchContext:
    """跨文件共享资源 (KGG KeyStore 只加载一次)。"""

    def __init__(self, settings: Settings):
        self.settings = settings
        self._keystore = None

    @property
    def keystore(self) -> kgg.KeyStore:
        if self._keystore is None:
            ks = kgg.KeyStore()
            s = self.settings
            if s.kgg_key_file and os.path.isfile(s.kgg_key_file):
                try:
                    ks.load_key_file(s.kgg_key_file)
                except Exception:
                    pass
            db = s.kgmusic_db or kgg.default_db_path()
            if os.path.isfile(db):
                try:
                    ks.load_db(db)
                except Exception:
                    pass
            self._keystore = ks
        return self._keystore

    def close(self):
        if self._keystore is not None:
            self._keystore.cleanup()
            self._keystore = None


def _tmp_path_for(settings: Settings, out_dir: str, stem: str) -> str:
    tmp_dir = settings.tmp_dir or out_dir
    os.makedirs(tmp_dir, exist_ok=True)
    return os.path.join(tmp_dir, '.~%s.part' % sanitize_filename(stem))


def _decrypt_generic(path, kind, out_tmp, settings, ctx, progress_cb):
    """解密 DRM 文件到 out_tmp, 返回 (raw_format, tags, cover_path|None)。"""
    tags = tags_from_filename(path)
    cover = None
    if kind == 'kgg':
        fmt = kgg.decrypt_file(path, out_tmp, ctx.keystore, progress_cb=progress_cb)
    elif kind == 'kgm':
        fmt = kgm.decrypt_file(path, out_tmp, progress_cb=progress_cb)
    elif kind == 'ncm':
        info = ncm.decrypt_file(path, out_tmp, progress_cb=progress_cb,
                                want_image=True)
        fmt = info['format']
        if info.get('tags'):
            tags = info['tags']
        img = info.get('image')
        if img:
            cover = out_tmp + '.cover.' + info.get('image_ext', 'jpg')
            with open(cover, 'wb') as f:
                f.write(img)
    elif kind == 'kwm':
        fmt = kuwo.decrypt_file(path, out_tmp, progress_cb=progress_cb)
    elif kind == 'uc':
        fmt = ncmuc.decrypt_file(path, out_tmp, progress_cb=progress_cb)
        tc = ncmuc.parse_uc_filename(path)
        if tc.get('song_id') and re.match(r'^\d+$', tc['song_id']):
            tags = {'title': tc['song_id'],
                    'comment': '网易云音乐缓存 songId=%s' % tc['song_id']}
    elif kind == 'xiami':
        fmt = xiami.decrypt_file(path, out_tmp, progress_cb=progress_cb)
    elif kind in ('tm_raw', 'tm_m4a'):
        fmt = qqtm.decrypt_file(path, out_tmp, progress_cb=progress_cb)
    elif kind == 'qmc':
        fmt = qmc.decode_file(path, out_tmp,
                              ekey=settings.ekey or None,
                              qq_cookie=settings.qq_cookie or None,
                              progress_cb=progress_cb)
    else:
        raise ConvertError('未知格式')
    return fmt, tags, cover


def _progress_adapter(p, lo, hi, label):
    """把依赖模块的进度回调映射到 p(frac,msg)。

    兼容三种约定: (done,total) / (frac 0..1[,msg]) / (百分数 0-100)。
    """
    def cb(*args):
        try:
            if len(args) >= 2:
                done, tot = float(args[0]), float(args[1])
                frac = (done / tot) if tot else 0.0
            elif len(args) == 1:
                v = float(args[0])
                frac = v / 100.0 if v > 1.0 else v
            else:
                return
            p(lo + (hi - lo) * max(0.0, min(1.0, frac)), label)
        except Exception:
            pass
    return cb


def _convert_video(path, settings, p):
    stem = os.path.splitext(os.path.basename(path))[0]
    out_dir = settings.output_dir or os.path.dirname(os.path.abspath(path))
    os.makedirs(out_dir, exist_ok=True)
    fmt = (getattr(settings, 'video_format', 'mp4') or 'mp4').lower()
    out_path = unique_output_path(out_dir, stem, '.' + fmt, settings.overwrite)
    p(0.02, '视频转换中')
    media.convert_video(
        path, out_path, fmt,
        quality=getattr(settings, 'video_quality', 'standard'),
        bitrate=settings.bitrate,
        progress_cb=_progress_adapter(p, 0.02, 0.98, '视频转换中'))
    p(1.0, '完成')
    return {'input': path, 'output': out_path, 'status': 'ok',
            'message': '已转换为 %s' % fmt.upper()}


def _convert_image(path, settings, p):
    stem = os.path.splitext(os.path.basename(path))[0]
    out_dir = settings.output_dir or os.path.dirname(os.path.abspath(path))
    os.makedirs(out_dir, exist_ok=True)
    fmt = (getattr(settings, 'image_format', 'png') or 'png').lower()
    out_path = unique_output_path(out_dir, stem, '.' + fmt, settings.overwrite)
    p(0.05, '图片转换中')
    try:
        quality = int(getattr(settings, 'image_quality', 90))
    except (TypeError, ValueError):
        quality = 90
    media.convert_image(path, out_path, fmt, quality=quality,
                        progress_cb=_progress_adapter(p, 0.05, 0.98, '图片转换中'))
    p(1.0, '完成')
    return {'input': path, 'output': out_path, 'status': 'ok',
            'message': '已转换为 %s' % fmt.upper()}


def _convert_bili(path, settings, p, log):
    out_dir = settings.output_dir or os.getcwd()
    os.makedirs(out_dir, exist_ok=True)
    p(0.02, '解析B站视频')
    mode = getattr(settings, 'bili_mode', 'video')
    if mode == 'audio':
        out, title, owner = bili.download_mp3(
            path, out_dir, bitrate=settings.bitrate,
            progress_cb=_progress_adapter(p, 0.02, 0.98, '下载中'), log=log)
        done_msg = '已下载为 MP3'
    else:
        fmt = (getattr(settings, 'video_format', 'mp4') or 'mp4').lower()
        if fmt == 'mp3':   # B站完整视频不支持纯音频容器, 回退 MP4
            fmt = 'mp4'
        out, title, owner = bili.download_video(
            path, out_dir, fmt=fmt,
            quality=getattr(settings, 'video_quality', 'standard'),
            progress_cb=_progress_adapter(p, 0.02, 0.98, '下载中'), log=log)
        done_msg = '已下载为 %s' % fmt.upper()
    p(1.0, '完成')
    msg = done_msg
    if title:
        msg = '已下载: %s' % title
        if owner:
            msg += ' (%s)' % owner
    return {'input': path, 'output': out, 'status': 'ok', 'message': msg}


def convert_file(path: str, settings: Settings, ctx: BatchContext = None,
                 progress_cb=None, log=None):
    """转换单个文件为 MP3。

    progress_cb(frac 0..1, message)。返回 dict:
    {input, output, status: 'ok'|'copied'|'error'|'skipped', message}
    """
    log = log or (lambda *a: None)
    own_ctx = ctx is None
    if own_ctx:
        ctx = BatchContext(settings)

    def p(frac, msg=''):
        if progress_cb:
            try:
                progress_cb(max(0.0, min(1.0, frac)), msg)
            except Exception:
                pass

    out_tmp = None
    cover = None
    try:
        # --- 非音频分类分派: B站 / 视频 / 图片 / 文档 ---
        if bili.is_bili_input(path):
            return _convert_bili(path, settings, p, log)
        cat = getattr(settings, 'category', 'audio')
        if os.path.exists(path):
            mk = media.media_kind(path)
            if mk == 'image' and cat == 'image':
                return _convert_image(path, settings, p)
            if mk in ('video', 'm3u8') and cat == 'video':
                return _convert_video(path, settings, p)
        if not os.path.isfile(path):
            return {'input': path, 'output': None, 'status': 'error',
                    'message': '文件不存在'}
        kind = classify(path)
        if kind == 'unknown':
            return {'input': path, 'output': None, 'status': 'skipped',
                    'message': '不支持的扩展名 (%s)' % os.path.splitext(path)[1]}
        if kind == 'uc_bang':
            return {'input': path, 'output': None, 'status': 'error',
                    'message': '.uc! 分块缓存暂不支持 (请使用完整的 .uc 文件)'}

        stem = _clean_stem(path)
        out_dir = settings.output_dir or os.path.dirname(os.path.abspath(path))
        os.makedirs(out_dir, exist_ok=True)
        keep_fmt = (settings.output_format == 'keep')

        if kind == 'generic':
            ext = os.path.splitext(path)[1].lower()
            if keep_fmt:
                # 保持原始格式: 通用音频原样复制
                base = os.path.join(out_dir, sanitize_filename(stem) + ext)
                if os.path.abspath(base) == os.path.abspath(path):
                    return {'input': path, 'output': path, 'status': 'skipped',
                            'message': '输入输出相同 (已是原始格式)'}
                target = unique_output_path(out_dir, stem, ext, settings.overwrite)
                shutil.copyfile(path, target)
                p(1.0, '复制完成')
                return {'input': path, 'output': target, 'status': 'copied',
                        'message': '保持原始格式 (%s)' % ext.lstrip('.')}
            out_path = unique_output_path(out_dir, stem, '.mp3', settings.overwrite)
            if ext == '.mp3' and settings.copy_mp3:
                if not settings.overwrite and os.path.exists(out_path) \
                        and os.path.abspath(out_path) == os.path.abspath(path):
                    return {'input': path, 'output': out_path, 'status': 'skipped',
                            'message': '输入输出相同'}
                shutil.copyfile(path, out_path)
                p(1.0, '复制完成')
                return {'input': path, 'output': out_path, 'status': 'copied',
                        'message': 'MP3 直接复制'}
            p(0.05, '转码中')
            total = ffmpeg_util.probe_duration_seconds(path)
            ffmpeg_util.transcode_to_mp3(
                path, out_path, bitrate=settings.bitrate,
                tags=tags_from_filename(path),
                keep_source_metadata=True, progress_cb=None, total_seconds=total,
                sample_rate=getattr(settings, 'sample_rate', 'auto'))
            p(1.0, '转码完成')
            return {'input': path, 'output': out_path, 'status': 'ok',
                    'message': '已转码为 MP3'}

        # --- DRM 文件: 先解密到临时文件 ---
        if kind == 'uc' and ncmuc.is_preview(path):
            log('提示: 该 .uc 文件较小, 可能是网易云试听片段 (非完整歌曲)')
        out_tmp = _tmp_path_for(settings, out_dir, stem)
        dec_p = None
        if progress_cb:
            dec_p = lambda done, tot: p(0.5 * done / tot if tot else 0, '解密中')  # noqa: E731
        raw_fmt, tags, cover = _decrypt_generic(path, kind, out_tmp, settings, ctx, dec_p)
        p(0.5, '解密完成 (%s)' % raw_fmt)
        # 酷狗: 解密音频常只带文字标签而无内嵌封面 → 到酷狗本地封面缓存找回原专辑封面
        if cover is None and kind in ('kgg', 'kgm'):
            try:
                src_tags, src_cover = ffmpeg_util.probe_media(out_tmp)
                if not src_cover:
                    cover = kugou_cover.find_cover(src_tags)
            except Exception:
                cover = None

        if keep_fmt:
            # 保持原始格式: 直接输出解密得到的音频
            out_path = unique_output_path(out_dir, stem, '.' + raw_fmt, settings.overwrite)
            if os.path.abspath(out_path) == os.path.abspath(path):
                return {'input': path, 'output': path, 'status': 'skipped',
                        'message': '输入输出相同'}
            moved = False
            if raw_fmt == 'mp3' and (tags or cover):
                try:
                    ffmpeg_util.remux_tags(out_tmp, out_path, tags=tags,
                                           cover_path=cover)
                    moved = True
                except ffmpeg_util.FfmpegError as e:
                    log('写标签失败, 改为直接输出: %s' % e)
            if not moved:
                shutil.move(out_tmp, out_path)
            out_tmp = None
            p(1.0, '完成')
            return {'input': path, 'output': out_path, 'status': 'ok',
                    'message': '保持原始格式 (%s)' % raw_fmt}

        out_path = unique_output_path(out_dir, stem, '.mp3', settings.overwrite)
        if settings.keep_decrypted:
            keep = unique_output_path(out_dir, stem, '.' + raw_fmt, settings.overwrite)
            shutil.move(out_tmp, keep)
            out_tmp = None
            raw_path = keep
        else:
            raw_path = out_tmp

        if raw_fmt == 'mp3' and settings.copy_mp3:
            with open(raw_path, 'rb') as f:
                head = f.read(4)
            if ffmpeg_util.looks_like_mp3(head):
                saved = False
                if tags or cover:
                    try:
                        ffmpeg_util.remux_tags(raw_path, out_path, tags=tags,
                                               cover_path=cover)
                        saved = True
                    except ffmpeg_util.FfmpegError as e:
                        log('写标签失败, 改为直接复制: %s' % e)
                if not saved:
                    shutil.move(raw_path, out_path)
                p(1.0, '完成')
                return {'input': path, 'output': out_path, 'status': 'copied',
                        'message': '解密结果为 MP3, 已无损保存(含标签)'}
            log('元数据标记为 mp3 但内容不是, 改为转码')

        p(0.55, '转码中')
        total = ffmpeg_util.probe_duration_seconds(raw_path)
        if progress_cb and total:
            tc_p = lambda done, tot: p(0.55 + 0.45 * (done / tot), '转码中')  # noqa: E731
        else:
            tc_p = None
        ffmpeg_util.transcode_to_mp3(
            raw_path, out_path, bitrate=settings.bitrate, tags=tags,
            cover_path=cover, progress_cb=tc_p, total_seconds=total,
            sample_rate=getattr(settings, 'sample_rate', 'auto'))
        p(1.0, '完成')
        return {'input': path, 'output': out_path, 'status': 'ok',
                'message': '解密 %s -> MP3 完成' % raw_fmt}
    except (kgg.KggError, kgm.KgmError, ncm.NcmError, qmc.QmcError,
            kuwo.KwmError, ncmuc.UcError, xiami.XiamiError, qqtm.TmError,
            ffmpeg_util.FfmpegError, media.MediaError,
            bili.BiliError, ConvertError) as e:
        return {'input': path, 'output': None, 'status': 'error', 'message': str(e)}
    except Exception as e:
        log(traceback.format_exc())
        return {'input': path, 'output': None, 'status': 'error',
                'message': '意外错误: %s: %s' % (type(e).__name__, e)}
    finally:
        for f in (out_tmp, cover):
            if f:
                try:
                    if os.path.exists(f):
                        os.unlink(f)
                except OSError:
                    pass
        if own_ctx:
            ctx.close()


def convert_batch(paths, settings: Settings, result_cb=None,
                  file_progress_cb=None, log=None, cancel=None):
    """批量转换。

    result_cb(index, result_dict)；file_progress_cb(index, frac, msg)；
    cancel: callable 返回 True 则停止。返回 result 列表。
    """
    log = log or (lambda *a: None)
    ctx = BatchContext(settings)
    results = []
    try:
        for i, path in enumerate(paths):
            if cancel and cancel():
                results.append({'input': path, 'output': None,
                                'status': 'skipped', 'message': '已取消'})
                continue
            log('[%d/%d] %s' % (i + 1, len(paths), os.path.basename(path)))
            fp = None
            if file_progress_cb:
                fp = lambda frac, msg, _i=i: file_progress_cb(_i, frac, msg)  # noqa: E731
            r = convert_file(path, settings, ctx=ctx, progress_cb=fp, log=log)
            results.append(r)
            if result_cb:
                result_cb(i, r)
            log('    -> %s: %s' % (r['status'].upper(), r['message']))
    finally:
        ctx.close()
    ok = sum(1 for r in results if r['status'] in ('ok', 'copied'))
    log('全部完成: 成功 %d / %d' % (ok, len(results)))
    return results
