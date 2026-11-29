# -*- coding: utf-8 -*-
"""命令行入口: audioconv / 音频转换器.exe <文件或目录...> [选项]"""
import argparse
import os
import sys

from . import __version__, converter
from .ffmpeg_util import FfmpegError, get_ffmpeg


def collect_files(inputs, recursive=True, category='audio'):
    files = []
    for item in inputs:
        if category == 'bili':
            from . import bili
            if bili.is_bili_input(item.strip()):
                files.append(item.strip())
                continue
        item = os.path.abspath(item)
        if os.path.isdir(item):
            if recursive:
                for root, _dirs, names in os.walk(item):
                    for n in sorted(names):
                        p = os.path.join(root, n)
                        if converter.accepts(p, category) and not n.startswith('.~'):
                            files.append(p)
            continue
        if os.path.isfile(item):
            files.append(item)
        else:
            print('警告: 跳过不存在的路径: %s' % item)
    return files


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if sys.stdout is None:   # windowed exe (无控制台): 吞掉文本输出
        import io
        sys.stdout = io.StringIO()
    if sys.stderr is None:
        import io
        sys.stderr = io.StringIO()
    _logpath = os.environ.get('AUDIOCONV_LOG')
    if _logpath:
        _lf = open(_logpath, 'w', encoding='utf-8')
        sys.stdout = _lf
        sys.stderr = _lf
    ap = argparse.ArgumentParser(
        prog='Cat Tools',
        description='音频格式转换器: 网易云(ncm/uc) 酷狗(kgg/kgm/kgma/vpr) 酷我(kwm) '
                    '虾米(xm) QQ音乐(mflac/mgg/tm/qmc/tkm/bkc...) 通用音频 -> MP3 或原始格式')
    ap.add_argument('inputs', nargs='*', help='输入文件或目录 (目录递归扫描)')
    ap.add_argument('-o', '--output', default='',
                    help='输出目录 (默认: 程序目录下的 download 文件夹)')
    ap.add_argument('-b', '--bitrate', default='320k',
                    help='MP3 比特率: 320k/256k/192k/128k 或 "vbr v2" (默认 320k)')
    ap.add_argument('--keep-format', action='store_true',
                    help='保持原始格式输出 (flac/ogg/wav/m4a...), 不转 MP3')
    ap.add_argument('--kgg-key', default='', help='kgg.key 密钥文件路径')
    ap.add_argument('--kgmusic-db', default='',
                    help='酷狗 KGMusicV3.db 路径 (默认: 优先程序同目录, 其次 %%APPDATA%%\\KuGou8)')
    ap.add_argument('--cookie', default='', help='QQ 音乐 VIP Cookie (musicex 文件需要)')
    ap.add_argument('--ekey', default='', help='QMCv2 手动 ekey (所有 v2 文件共用, 慎用)')
    ap.add_argument('--tmp-dir', default='', help='解密临时目录 (默认输出目录)')
    ap.add_argument('--no-copy-mp3', action='store_true',
                    help='结果已是 MP3 时也重新编码 (默认直接复制)')
    ap.add_argument('--keep-decrypted', action='store_true',
                    help='保留解密出的原始音频文件')
    ap.add_argument('--overwrite', action='store_true', help='覆盖已存在的输出文件')
    ap.add_argument('--category', default='audio',
                    choices=['audio', 'video', 'image', 'bili'],
                    help='转换分类 (默认 audio)')
    ap.add_argument('--video-format', default='mp4', help='视频输出格式 (默认 mp4)')
    ap.add_argument('--video-quality', default='standard',
                    choices=['high', 'standard', 'small'], help='视频质量 (默认 standard)')
    ap.add_argument('--image-format', default='png', help='图片输出格式 (默认 png)')
    ap.add_argument('--bili-mode', default='video', choices=['video', 'audio'],
                    help='B站下载模式: video=完整视频 / audio=提取音频MP3 (默认 video)')
    ap.add_argument('-r', '--recursive', action='store_true', default=True)
    ap.add_argument('--version', action='version', version='Cat Tools ' + __version__)
    args = ap.parse_args(argv)

    if not args.inputs:
        ap.print_help()
        return 2

    s = converter.Settings()
    s.output_dir = args.output or converter.default_output_dir()
    s.bitrate = args.bitrate
    s.copy_mp3 = not args.no_copy_mp3
    s.output_format = 'keep' if args.keep_format else 'mp3'
    s.kgg_key_file = args.kgg_key
    s.kgmusic_db = args.kgmusic_db
    s.qq_cookie = args.cookie
    s.ekey = args.ekey
    s.tmp_dir = args.tmp_dir
    s.keep_decrypted = args.keep_decrypted
    s.overwrite = args.overwrite
    s.category = args.category
    s.video_format = args.video_format
    s.video_quality = args.video_quality
    s.image_format = args.image_format
    s.bili_mode = args.bili_mode

    files = collect_files(args.inputs, category=s.category)
    if not files:
        print('没有找到可转换的文件。')
        return 1
    print('共 %d 个文件。输出目录: %s | 比特率: %s' % (
        len(files), os.path.abspath(s.output_dir) if s.output_dir else '(与源相同)',
        s.bitrate))
    try:
        print('ffmpeg: %s' % get_ffmpeg())
    except FfmpegError as e:
        print(str(e))
        return 3

    if os.environ.get('AUDIOCONV_THREADED'):
        import threading
        box = {}
        def _w():
            box['r'] = converter.convert_batch(files, s, log=lambda m: print(m))
        t = threading.Thread(target=_w); t.start(); t.join()
        results = box.get('r', [])
    else:
        results = converter.convert_batch(files, s, log=lambda m: print(m))
    failed = [r for r in results if r['status'] == 'error']
    if failed:
        print('\n失败 %d 个:' % len(failed))
        for r in failed:
            print('  %s: %s' % (os.path.basename(r['input']), r['message']))
        return 4
    return 0


if __name__ == '__main__':
    sys.exit(main())
