# -*- coding: utf-8 -*-
"""Cat Tools 安装程序：快速安装 / 自定义目录 / 可选快捷方式。

打包为 onefile 后内嵌 payload（完整应用目录）。
支持 --silent --target DIR [--desktop] [--startmenu] [--run] 用于自动化验证。
"""
import os
import sys
import shutil
import subprocess
import threading
import queue

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_NAME = 'Cat Tools'
VERSION = '2.2.1'
FONT = 'Microsoft YaHei UI'

BG = '#F4F5F9'
CARD = '#FFFFFF'
CARD_BORDER = '#E6E8F0'
TEXT = '#2B2F3A'
HEAD = '#1F2330'
SUB = '#8A90A2'
HDR_L = '#8A7BF0'
HDR_R = '#A98CFA'
PRIMARY = '#8B7BF0'
PRIMARY_DK = '#7A6BE0'
MUTED = '#F7F8FC'


def payload_dir():
    base = getattr(sys, '_MEIPASS', None)
    if base:
        return os.path.join(base, 'payload')
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, 'dist', APP_NAME)


def default_target():
    la = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    return os.path.join(la, 'Programs', APP_NAME)


def _shell_folder(csidl):
    """真实 shell 目录（桌面/开始菜单可能被 OneDrive 重定向）。"""
    import ctypes
    buf = ctypes.create_unicode_buffer(260)
    try:
        ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf)
        if buf.value and os.path.isdir(buf.value):
            return buf.value
    except Exception:  # noqa: BLE001
        pass
    return None


def _shortcut(lnk, target, workdir, icon):
    """纯 Python 写 Shell Link (.lnk) 二进制格式，不依赖 COM/子进程。"""
    import struct
    try:
        os.makedirs(os.path.dirname(lnk), exist_ok=True)
    except OSError:
        pass
    clsid = struct.pack('<IHH', 0x00021401, 0, 0) + b'\xC0\x00\x00\x00\x00\x00\x00\x46'
    flags = 0x8 | 0x10 | 0x40 | 0x80  # RelativePath|WorkingDir|IconLocation|IsUnicode
    hdr = struct.pack('<I', 0x4C) + clsid + struct.pack(
        '<II', flags, 0x80) + struct.pack('<QQQ', 0, 0, 0) + struct.pack(
        '<III', 0, 0, 1) + struct.pack('<HHII', 0, 0, 0, 0)

    def sdata(s):
        u = s.encode('utf-16-le')
        return struct.pack('<H', len(s)) + u
    blob = hdr + sdata(target) + sdata(workdir) + sdata(icon)
    with open(lnk, 'wb') as f:
        f.write(blob)


def install(target, desktop=True, startmenu=True, run_after=False,
            progress=None, log=None):
    src = payload_dir()
    exe_src = os.path.join(src, APP_NAME + '.exe')
    if not os.path.isfile(exe_src):
        raise RuntimeError('安装包内缺少应用文件: %s' % exe_src)
    target = os.path.abspath(target)
    if os.path.abspath(src).startswith(target + os.sep):
        raise RuntimeError('不能安装到安装包自身目录')
    os.makedirs(target, exist_ok=True)
    files = []
    for root, _dirs, names in os.walk(src):
        for n in names:
            p = os.path.join(root, n)
            files.append((p, os.path.relpath(p, src)))
    total = len(files) or 1
    # 旧版本清理（保留用户设置/输出）
    for old in ('_internal',):
        op = os.path.join(target, old)
        if os.path.isdir(op):
            shutil.rmtree(op, ignore_errors=True)
    for i, (p, rel) in enumerate(files):
        dst = os.path.join(target, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(p, dst)
        if progress:
            progress((i + 1) / total)
        if log and (i + 1) % 200 == 0:
            log('已复制 %d/%d 个文件…' % (i + 1, total))
    exe = os.path.join(target, APP_NAME + '.exe')
    if desktop:
        desk = _shell_folder(0) or os.path.join(os.path.expanduser('~'), 'Desktop')
        os.makedirs(desk, exist_ok=True)
        _shortcut(os.path.join(desk, APP_NAME + '.lnk'), exe, target, exe + ',0')
    if startmenu:
        sm = _shell_folder(2) or os.path.join(
            os.environ.get('APPDATA', ''), 'Microsoft', 'Windows',
            'Start Menu', 'Programs')
        os.makedirs(sm, exist_ok=True)
        _shortcut(os.path.join(sm, APP_NAME + '.lnk'), exe, target, exe + ',0')
    if log:
        log('安装完成: %s' % target)
    if run_after:
        subprocess.Popen([exe], cwd=target)
    return exe


class Installer(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('%s 安装程序  V%s' % (APP_NAME, VERSION))
        self.geometry('640x520')
        self.minsize(560, 460)
        self.configure(bg=BG)
        self._q = queue.Queue()
        self._build()
        self.after(80, self._poll)

    def _build(self):
        hdr = tk.Canvas(self, height=72, bg=HDR_L, highlightthickness=0)
        hdr.pack(fill='x')
        for i in range(0, 640, 2):
            t = i / 640.0
            c = '#%02X%02X%02X' % tuple(
                int(int(HDR_L[j:j + 2], 16) * (1 - t) + int(HDR_R[j:j + 2], 16) * t)
                for j in (1, 3, 5))
            hdr.create_line(i, 0, i, 72, fill=c)
        hdr.create_text(24, 26, anchor='w', text='%s 安装程序' % APP_NAME,
                        fill='#FFFFFF', font=(FONT, 15, 'bold'))
        hdr.create_text(24, 50, anchor='w', text='V%s · 快速安装 / 自定义目录 / 可选快捷方式' % VERSION,
                        fill='#E8E4FF', font=(FONT, 9))
        body = tk.Frame(self, bg=BG)
        body.pack(fill='both', expand=True, padx=24, pady=18)
        card = tk.Frame(body, bg=CARD, highlightbackground=CARD_BORDER,
                        highlightthickness=1)
        card.pack(fill='x')
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill='x', padx=18, pady=14)
        tk.Label(inner, text='安装模式', bg=CARD, fg=HEAD,
                 font=(FONT, 11, 'bold')).pack(anchor='w')
        self.var_mode = tk.StringVar(value='quick')
        for val, txt in (('quick', '快速安装（推荐，使用默认目录）'),
                         ('custom', '自定义安装（选择安装目录）')):
            tk.Radiobutton(inner, text=txt, variable=self.var_mode, value=val,
                           bg=CARD, fg=TEXT, font=(FONT, 10),
                           activebackground=CARD, selectcolor=MUTED,
                           command=self._mode).pack(anchor='w', pady=2)
        row = tk.Frame(inner, bg=CARD)
        row.pack(fill='x', pady=(8, 0))
        tk.Label(row, text='安装目录', bg=CARD, fg=SUB,
                 font=(FONT, 9)).pack(side='left')
        self.var_dir = tk.StringVar(value=default_target())
        self.ent = tk.Entry(row, textvariable=self.var_dir, font=(FONT, 9),
                            bg=MUTED, fg=TEXT, relief='flat')
        self.ent.pack(side='left', fill='x', expand=True, padx=8, ipady=4)
        self.btn_browse = tk.Button(row, text='浏览…', font=(FONT, 9), bg=MUTED,
                                    fg=TEXT, relief='flat', command=self._browse)
        self.btn_browse.pack(side='left')
        self.var_desktop = tk.BooleanVar(value=True)
        self.var_start = tk.BooleanVar(value=True)
        self.var_run = tk.BooleanVar(value=True)
        for var, txt in ((self.var_desktop, '创建桌面快捷方式'),
                         (self.var_start, '创建开始菜单快捷方式'),
                         (self.var_run, '安装完成后运行 Cat Tools')):
            tk.Checkbutton(inner, text=txt, variable=var, bg=CARD, fg=TEXT,
                           font=(FONT, 10), activebackground=CARD,
                           selectcolor=MUTED).pack(anchor='w', pady=2)
        self._mode()
        act = tk.Frame(body, bg=BG)
        act.pack(fill='x', pady=(14, 0))
        self.btn = tk.Button(act, text='开始安装', font=(FONT, 11, 'bold'),
                             bg=PRIMARY, fg='#FFFFFF', relief='flat',
                             activebackground=PRIMARY_DK,
                             activeforeground='#FFFFFF', command=self._start)
        self.btn.pack(side='left', ipadx=18, ipady=6)
        self.pb = ttk.Progressbar(act, length=260, maximum=1.0)
        self.pb.pack(side='left', padx=14)
        self.var_status = tk.StringVar(value='准备就绪')
        tk.Label(body, textvariable=self.var_status, bg=BG, fg=SUB,
                 font=(FONT, 9), anchor='w').pack(fill='x', pady=(10, 0))

    def _mode(self):
        custom = self.var_mode.get() == 'custom'
        self.ent.configure(state='normal' if custom else 'disabled')
        self.btn_browse.configure(state='normal' if custom else 'disabled')
        if not custom:
            self.var_dir.set(default_target())

    def _browse(self):
        d = filedialog.askdirectory(initialdir=self.var_dir.get() or 'C:\\')
        if d:
            self.var_dir.set(os.path.join(d, APP_NAME))

    def _start(self):
        target = self.var_dir.get().strip()
        if not target:
            messagebox.showwarning(APP_NAME, '请选择安装目录')
            return
        self.btn.configure(state='disabled')
        self.var_status.set('正在安装…')

        def work():
            try:
                exe = install(target, self.var_desktop.get(),
                              self.var_start.get(), self.var_run.get(),
                              progress=lambda f: self._q.put(('p', f)),
                              log=lambda m: self._q.put(('log', m)))
                self._q.put(('done', exe))
            except Exception as e:  # noqa: BLE001
                self._q.put(('err', str(e)))
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                kind, val = self._q.get_nowait()
                if kind == 'p':
                    self.pb['value'] = val
                elif kind == 'log':
                    self.var_status.set(val)
                elif kind == 'done':
                    self.pb['value'] = 1.0
                    self.var_status.set('安装完成')
                    self.btn.configure(state='normal')
                    messagebox.showinfo(APP_NAME, '安装完成！\n%s' % val)
                elif kind == 'err':
                    self.var_status.set('安装失败')
                    self.btn.configure(state='normal')
                    messagebox.showerror(APP_NAME, '安装失败: %s' % val)
        except queue.Empty:
            pass
        self.after(80, self._poll)


def main():
    argv = sys.argv[1:]
    if '--silent' in argv:
        target = default_target()
        if '--target' in argv:
            target = argv[argv.index('--target') + 1]
        exe = install(target,
                      desktop='--desktop' in argv,
                      startmenu='--startmenu' in argv,
                      run_after='--run' in argv,
                      progress=lambda f: None,
                      log=lambda m: print(m))
        print('INSTALLED', exe)
        return 0
    Installer().mainloop()
    return 0


if __name__ == '__main__':
    sys.exit(main())
