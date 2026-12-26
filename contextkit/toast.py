# -*- coding: utf-8 -*-
"""
极简深色右下角轻提示卡片（克制不抢焦点，点击可关闭，带「打开位置」直达按钮）
替代烦人的老式 Windows MessageBox 弹窗！
"""

import ctypes
import os
import subprocess
import tkinter as tk
from typing import Optional

CREATE_NO_WINDOW = 0x08000000


def show_toast(title: str, message: str, open_target: Optional[str] = None, is_error: bool = False, duration_ms: int = 4500):
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass

    root = tk.Tk()
    root.withdraw()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    bg = "#20232B"
    border = "#EF4444" if is_error else "#34D399"
    root.configure(bg=border)

    w = 390
    h = 128 if open_target else 104
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    x = sw - w - 22
    y = sh - h - 64
    root.geometry(f"{w}x{h}+{x}+{y}")

    inner = tk.Frame(root, bg=bg, padx=16, pady=12)
    inner.pack(fill="both", expand=True, padx=1, pady=1)

    hdr = tk.Frame(inner, bg=bg)
    hdr.pack(fill="x")
    accent = "#F87171" if is_error else "#34D399"
    tk.Label(hdr, text="●", bg=bg, fg=accent, font=("Microsoft YaHei UI", 10)).pack(side="left", padx=(0, 6))
    tk.Label(hdr, text=title, bg=bg, fg="#F8FAFC", font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
    tk.Button(
        hdr, text="✕", bg=bg, fg="#94A3B8", activebackground=bg, activeforeground="#FFFFFF",
        relief="flat", bd=0, cursor="hand2", command=root.destroy
    ).pack(side="right")

    tk.Label(
        inner, text=message, bg=bg, fg="#CBD5E1", font=("Microsoft YaHei UI", 9),
        wraplength=352, justify="left", anchor="w"
    ).pack(fill="x", pady=(6, 0))

    if open_target and os.path.exists(open_target):
        def open_in_explorer():
            if os.path.isdir(open_target):
                subprocess.Popen(["explorer", open_target], creationflags=CREATE_NO_WINDOW)
            else:
                subprocess.Popen(["explorer", "/select,", os.path.abspath(open_target)], creationflags=CREATE_NO_WINDOW)
            root.destroy()

        btn_f = tk.Frame(inner, bg=bg)
        btn_f.pack(fill="x", pady=(8, 0))
        tk.Button(
            btn_f, text="打开输出位置", command=open_in_explorer,
            bg="#2563EB", fg="#FFFFFF", activebackground="#1D4ED8", activeforeground="#FFFFFF",
            relief="flat", padx=10, pady=3, cursor="hand2", font=("Microsoft YaHei UI", 8, "bold")
        ).pack(side="right")

    inner.bind("<Button-1>", lambda e: root.destroy())
    root.update_idletasks()
    root.deiconify()
    root.after(duration_ms, root.destroy)
    root.mainloop()
