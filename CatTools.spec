# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置（onedir）: pyinstaller --noconfirm --clean CatTools.spec
# 产物 dist\Cat Tools\；打包后请把 ffmpeg.exe 复制到主程序同目录，
# 并可运行 tools\slim_dist.py 做精简压缩（UPX + DLL 去重）。
# 依赖见 requirements.txt（pip install -r requirements.txt）。

from PyInstaller.utils.hooks import collect_all

_pymupdf = collect_all('pymupdf')
_docx = collect_all('docx')
_pptx = collect_all('pptx')
_openpyxl = collect_all('openpyxl')

_datas = [('app_icon.png', '.'), ('app_icon.ico', '.')]
_binaries = []
_hidden = []
for _d, _b, _h in (_pymupdf, _docx, _pptx, _openpyxl):
    _datas += _d
    _binaries += _b
    _hidden += _h


def _slim(toc):
    # 去掉 PyMuPDF 的布局分析引擎与开发头文件（本程序用不到，体积大头）
    return [t for t in toc
            if 'pymupdf/layout/' not in t[0].replace('\\', '/')
            and 'pymupdf/mupdf-devel/' not in t[0].replace('\\', '/')]


a = Analysis(
    ['app.py'],
    pathex=['src'],
    binaries=_binaries,
    datas=_datas,
    hiddenimports=_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['imageio_ffmpeg', 'pymupdf.layout', 'pymupdf4llm',
              'onnxruntime', 'scipy', 'pandas', 'unittest', 'pydoc', 'doctest'],
    noarchive=False,
    optimize=0,
)
a.datas = _slim(a.datas)
a.binaries = _slim(a.binaries)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Cat Tools',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='app_icon.ico',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Cat Tools',
)
