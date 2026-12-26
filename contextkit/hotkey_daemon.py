# -*- coding: utf-8 -*-
"""
可选全局截图热键轻守护进程（默认不运行！仅用户主动开启“全局截图热键”开关时启动）
纯 Win32 RegisterHotKey 实现，零第三方依赖、极低内存占用、纯本地零联网。
"""

import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys

from contextkit.config import get_app_data_dir, get_project_root, get_pythonw_executable, load_config

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
HOTKEY_ID = 0x484A  # 'HJ'

PID_FILE = os.path.join(get_app_data_dir(), "hotkey_daemon.pid")
CREATE_NO_WINDOW = 0x08000000


def parse_hotkey(spec: str):
    """解析类似 'Alt+A' / 'Ctrl+Shift+A' / 'Alt+Q' 的快捷键字符串。"""
    parts = [p.strip().upper() for p in spec.split("+") if p.strip()]
    mods = MOD_NOREPEAT
    vk = ord("A")
    for p in parts:
        if p in ("ALT",):
            mods |= MOD_ALT
        elif p in ("CTRL", "CONTROL"):
            mods |= MOD_CONTROL
        elif p in ("SHIFT",):
            mods |= MOD_SHIFT
        elif len(p) == 1 and ("A" <= p <= "Z" or "0" <= p <= "9"):
            vk = ord(p)
        elif p.startswith("F") and p[1:].isdigit():
            fn = int(p[1:])
            if 1 <= fn <= 12:
                vk = 0x6F + fn
    return mods, vk


def stop_daemon() -> bool:
    if not os.path.isfile(PID_FILE):
        return False
    try:
        pid = int(open(PID_FILE, "r", encoding="utf-8").read().strip())
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/F"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        pass
    try:
        os.remove(PID_FILE)
    except OSError:
        pass
    return True


def is_daemon_running() -> bool:
    if not os.path.isfile(PID_FILE):
        return False
    try:
        pid = int(open(PID_FILE, "r", encoding="utf-8").read().strip())
        res = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )
        out = res.stdout.decode("gbk", errors="replace")
        return str(pid) in out
    except Exception:
        return False


def start_daemon_background() -> None:
    stop_daemon()
    exe = get_pythonw_executable()
    if getattr(sys, "frozen", False):
        cmd = [exe, "--hotkey-daemon"]
    else:
        cmd = [exe, os.path.join(get_project_root(), "app.py"), "--hotkey-daemon"]
    subprocess.Popen(cmd, creationflags=CREATE_NO_WINDOW)


def run_daemon_loop():
    cfg = load_config()
    hotkey_str = cfg.get("screenshot_hotkey") or "Alt+A"
    mods, vk = parse_hotkey(hotkey_str)

    user32 = ctypes.windll.user32
    if not user32.RegisterHotKey(None, HOTKEY_ID, mods, vk):
        raise SystemExit(f"注册全局热键 {hotkey_str} 失败（可能已被其他软件占用）。")

    with open(PID_FILE, "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))

    msg = wt.MSG()
    exe = get_pythonw_executable()
    app_py = os.path.join(get_project_root(), "app.py")

    try:
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                if getattr(sys, "frozen", False):
                    cmd = [exe, "--action", "screenshot"]
                else:
                    cmd = [exe, app_py, "--action", "screenshot"]
                subprocess.Popen(cmd, creationflags=CREATE_NO_WINDOW)
    finally:
        user32.UnregisterHotKey(None, HOTKEY_ID)
        try:
            if os.path.isfile(PID_FILE):
                os.remove(PID_FILE)
        except OSError:
            pass
