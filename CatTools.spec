# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置（onedir）: pyinstaller --noconfirm --clean CatTools.spec
# 产物 dist\Cat Tools\；打包后请把 ffmpeg.exe 复制到主程序同目录，
# 并可运行 tools\slim_dist.py 做精简压缩（UPX + DLL 去重）。
# 依赖见 requirements.txt（numpy / pycryptodome / Pillow / windnd）。
# 文档转换功能已移除，不再打包 pymupdf / python-docx / python-pptx / openpyxl。

from PyInstaller.utils.hooks import collect_all

# windnd 携带原生 DLL，显式收集确保拖放功能可用。
_windnd = collect_all('windnd')

_datas = [('app_icon.png', '.'), ('app_icon.ico', '.')]
_binaries = []
_hidden = []
for _d, _b, _h in (_windnd,):
    _datas += _d
    _binaries += _b
    _hidden += _h

a = Analysis(
    ['app.py'],
    pathex=['src'],
    binaries=_binaries,
    datas=_datas,
    hiddenimports=_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['imageio_ffmpeg', 'pymupdf', 'pymupdf.layout', 'pymupdf4llm',
              'docx', 'pptx', 'openpyxl',
              'onnxruntime', 'scipy', 'pandas', 'unittest', 'pydoc', 'doctest',
              # pywin32 家族: 本程序用 ctypes (DWM/windnd), 不需要; 且 vendor 内
              # pywin32 不完整 (缺 pywintypes), 其 PyInstaller hook 会报错。
              'win32com', 'win32comext', 'pythoncom', 'pywintypes',
              'win32api', 'win32gui', 'win32con', 'win32ctypes', 'isapi',
              'win32com.client', 'win32com.server', 'pythonwin'],
    noarchive=False,
    optimize=0,
)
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