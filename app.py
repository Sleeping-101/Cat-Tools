# -*- coding: utf-8 -*-
"""音频转换器入口: 无参数启动 GUI; 带参数走命令行模式。"""
import sys


def main():
    argv = [a for a in sys.argv[1:]]
    silent = '--silent' in argv
    if silent:
        argv.remove('--silent')
    if argv:
        sys.argv = [sys.argv[0]] + argv
        from audioconv import cli
        rc = cli.main()
        if getattr(sys, 'frozen', False) and not silent:
            # 窗口版 exe 无控制台: 拖放文件到 exe 上转换完成后弹窗提示
            try:
                import tkinter as tk
                from tkinter import messagebox
                root = tk.Tk()
                root.withdraw()
                if rc == 0:
                    messagebox.showinfo('Cat Tools', '转换全部完成！输出文件在程序目录的 download 文件夹（或 -o 指定目录）。')
                else:
                    messagebox.showwarning('Cat Tools', '转换结束，退出码 %d。详情见输出目录同名日志或改用命令行运行。' % rc)
                root.destroy()
            except Exception:
                pass
        sys.exit(rc)
    if getattr(sys, 'frozen', False) and silent:
        sys.exit(0)
    from audioconv import gui
    gui.main()


if __name__ == '__main__':
    main()
