# -*- coding: utf-8 -*-
r"""打包后精简: UPX 压缩大二进制 (numpy openblas 等), 去重根目录 DLL 副本。

文档转换功能已移除, 包内不再含 pymupdf/docx/pptx/openpyxl。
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

# 防御性清理: 若旧依赖残留则删除 (新 spec 已 excludes, 通常不存在)。
REMOVE_DIRS = [
    os.path.join('_internal', 'pymupdf'),
    os.path.join('_internal', 'docx'),
    os.path.join('_internal', 'pptx'),
    os.path.join('_internal', 'openpyxl'),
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

    # UPX 压缩 numpy 的 openblas 大 dll (包内 numpy.libs + 根目录副本)。
    targets = []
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

    # 去重: 根目录 openblas 副本与 numpy.libs/ 内重复 (numpy 经 delvewheel 全路径加载)。
    for f in os.listdir(internal):
        if f.startswith('libscipy_openblas') and f.endswith('.dll'):
            root = os.path.join(internal, f)
            keep = os.path.join(internal, 'numpy.libs', f)
            if os.path.isfile(root) and os.path.isfile(keep):
                n = os.path.getsize(root)
                os.remove(root)
                print('去重 %-40s %.1f MB' % (f, mb(n)))

    total = sum(os.path.getsize(os.path.join(dp, f))
                for dp, _, fns in os.walk(app) for f in fns)
    print('应用目录总大小: %.1f MB' % mb(total))
    return 0


if __name__ == '__main__':
    sys.exit(main())