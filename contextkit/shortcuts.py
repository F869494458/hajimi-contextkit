# -*- coding: utf-8 -*-
"""
开始菜单 / 桌面快捷方式自愿创建与随卸载自动清理模块（零流氓行为，绝不偷偷创建）。
"""

import os
import subprocess
import sys
from typing import Tuple

from contextkit import __app_name__
from contextkit.config import get_project_root, get_pythonw_executable
from contextkit.registry import ensure_app_icon

CREATE_NO_WINDOW = 0x08000000
LNK_NAME = f"{__app_name__}.lnk"


def get_start_menu_lnk() -> str:
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", LNK_NAME)


def get_desktop_lnk() -> str:
    return os.path.join(os.path.expanduser("~"), "Desktop", LNK_NAME)


def _create_windows_lnk(lnk_path: str) -> None:
    os.makedirs(os.path.dirname(lnk_path), exist_ok=True)
    ico_path = ensure_app_icon()
    if getattr(sys, "frozen", False):
        target = os.path.abspath(sys.executable)
        args = ""
        workdir = os.path.dirname(target)
    else:
        target = get_pythonw_executable()
        workdir = get_project_root()
        args = f'"{os.path.join(workdir, "app.py")}"'

    ps = (
        "$ws = New-Object -ComObject WScript.Shell; "
        "$sc = $ws.CreateShortcut($env:HJ_LNK); "
        "$sc.TargetPath = $env:HJ_TGT; "
        "$sc.Arguments = $env:HJ_ARG; "
        "$sc.WorkingDirectory = $env:HJ_WD; "
        "$sc.IconLocation = $env:HJ_ICO + ',0'; "
        "$sc.Description = '哈基米右键箱 · 纯本地零广告效率工具箱'; "
        "$sc.Save()"
    )
    env = os.environ.copy()
    env.update({
        "HJ_LNK": lnk_path,
        "HJ_TGT": target,
        "HJ_ARG": args,
        "HJ_WD": workdir,
        "HJ_ICO": ico_path,
    })
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
        creationflags=CREATE_NO_WINDOW,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.decode("utf-8", errors="replace").strip() or "创建快捷方式失败")


def create_start_menu_shortcut() -> str:
    p = get_start_menu_lnk()
    _create_windows_lnk(p)
    return p


def create_desktop_shortcut() -> str:
    p = get_desktop_lnk()
    _create_windows_lnk(p)
    return p


def remove_all_shortcuts() -> int:
    removed = 0
    for p in (get_start_menu_lnk(), get_desktop_lnk()):
        if os.path.isfile(p):
            try:
                os.remove(p)
                removed += 1
            except OSError:
                pass
    return removed
