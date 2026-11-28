# -*- coding: utf-8 -*-
r"""打包后精简: 删除 pymupdf 冗余 (layout/onnx 模型、mupdf-devel), UPX 压缩大二进制。

用法: python tools\slim_dist.py [dist应用目录]
默认目录: <项目>\dist\Cat Tools
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
UPX = os.path.join(HERE, 'upx.exe')

REMOVE_DIRS = [
    os.path.join('_internal', 'pymupdf', 'layout'),
    os.path.join('_internal', 'pymupdf', 'mupdf-devel'),
]


def mb(n):
    return n / 1048576.0


def main():
    app = sys.argv[1] if len(sys.argv) > 1 else os.path.join(PROJ, 'dist', 'Cat Tools')
    internal = os.path.join(app, '_internal')
    if not os.path.isdir(internal):
        print('不存在:', internal)
        return 1

    for rel in REMOVE_DIRS:
        p = os.path.join(app, rel)
        if os.path.isdir(p):
            n = sum(os.path.getsize(os.path.join(dp, f))
                    for dp, _, fns in os.walk(p) for f in fns)
            shutil.rmtree(p)
            print('删除 %-40s %.1f MB' % (rel, mb(n)))

    # 大二进制 UPX 压缩 (包内 + 根目录副本)
    targets = []
    for rel in (os.path.join('pymupdf', 'mupdfcpp64.dll'),
                os.path.join('pymupdf', '_mupdf.pyd'),
                'mupdfcpp64.dll'):
        p = os.path.join(internal, rel)
        if os.path.isfile(p):
            targets.append(p)
    for dp, _, fns in os.walk(internal):
        for f in fns:
            if f.startswith('libscipy_openblas') and f.endswith('.dll'):
                targets.append(os.path.join(dp, f))

    for p in targets:
        before = os.path.getsize(p)
        r = subprocess.run([UPX, '--best', '-f', '-q', p],
                           capture_output=True, text=True)
        after = os.path.getsize(p)
        ok = r.returncode == 0 and after < before
        print('%s %-60s %.2f -> %.2f MB' %
              ('OK ' if ok else 'FAIL', os.path.relpath(p, internal), mb(before), mb(after)))
        if not ok:
            print(r.stdout, r.stderr)

    # 去重: 根目录 DLL 副本与 pymupdf/、numpy.libs/ 内重复。
    # _mupdf.pyd 从自身目录加载 dll, numpy 经 delvewheel 全路径加载 numpy.libs, 根副本无用 (已验证启动)。
    pairs = [('mupdfcpp64.dll', os.path.join('pymupdf', 'mupdfcpp64.dll'))]
    for f in os.listdir(internal):
        if f.startswith('libscipy_openblas') and f.endswith('.dll'):
            pairs.append((f, os.path.join('numpy.libs', f)))
    for rel, keep in pairs:
        root = os.path.join(internal, rel)
        if os.path.isfile(root) and os.path.isfile(os.path.join(internal, keep)):
            n = os.path.getsize(root)
            os.remove(root)
            print('去重 %-40s %.1f MB' % (rel, mb(n)))

    total = sum(os.path.getsize(os.path.join(dp, f))
                for dp, _, fns in os.walk(app) for f in fns)
    print('应用目录总大小: %.1f MB' % mb(total))
    return 0


if __name__ == '__main__':
    sys.exit(main())
