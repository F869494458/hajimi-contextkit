# -*- coding: utf-8 -*-
"""用户配置管理、FFmpeg 自动探测与防覆盖安全命名工具。"""

import copy
import json
import os
import shutil
import sys

APP_DIR_NAME = "HajimiContextKit"


def get_app_data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_DIR_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def get_config_path() -> str:
    return os.path.join(get_app_data_dir(), "config.json")


def get_project_root() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def detect_ffmpeg(custom_path: str = "") -> str:
    """按优先顺序自动探测可用 FFmpeg 可执行路径。"""
    candidates = []
    if custom_path:
        candidates.append(custom_path)
    which_ff = shutil.which("ffmpeg")
    if which_ff:
        candidates.append(which_ff)
    candidates.extend([
        os.path.join(get_project_root(), "bin", "ffmpeg.exe"),
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
    ])
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return ""


DEFAULT_CONFIG = {
    "modules": {
        "pdf": True,
        "image": True,
        "video": True,
        "folder": True,
        "inspect": True,
        "screenshot": True,
    },
    "menu_name": "哈基米右键箱",
    "ffmpeg_path": "",
    "image_quality": 82,
    "image_max_side": 2560,
    "video_crf": 26,
    "video_max_height": 1080,
    "pdf_dpi": 180,
    "screenshot_dir": "",
    "screenshot_hotkey_enabled": False,
    "screenshot_hotkey": "Alt+A",
    "show_toast": True,
}


def load_config() -> dict:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    path = get_config_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                mods = saved.get("modules")
                if isinstance(mods, dict):
                    cfg["modules"].update(mods)
                for k, v in saved.items():
                    if k != "modules" and k in cfg:
                        cfg[k] = v
        except Exception:
            pass
    if not cfg["ffmpeg_path"]:
        cfg["ffmpeg_path"] = detect_ffmpeg()
    if not cfg["screenshot_dir"]:
        pics = os.path.join(os.path.expanduser("~"), "Pictures", "HajimiScreenshots")
        cfg["screenshot_dir"] = pics
    return cfg


def save_config(cfg: dict) -> None:
    path = get_config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def unique_output_path(path: str) -> str:
    """防覆盖：若目标文件已存在，自动追加 _1 / _2 ... 绝不覆盖原文件。"""
    if not os.path.exists(path):
        return path
    root, ext = os.path.splitext(path)
    idx = 1
    while True:
        cand = f"{root}_{idx}{ext}"
        if not os.path.exists(cand):
            return cand
        idx += 1


def unique_dir_path(path: str) -> str:
    if not os.path.exists(path):
        return path
    idx = 1
    while True:
        cand = f"{path}_{idx}"
        if not os.path.exists(cand):
            return cand
        idx += 1


def get_pythonw_executable() -> str:
    """优先返回无黑框的 pythonw.exe 路径（打包态直接返回 exe 自身）。"""
    if getattr(sys, "frozen", False):
        return os.path.abspath(sys.executable)
    exe = os.path.abspath(sys.executable)
    pw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    return pw if os.path.isfile(pw) else exe
