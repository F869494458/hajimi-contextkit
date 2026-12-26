# -*- coding: utf-8 -*-
"""
文件夹一键智能归类整理（自带撤销日志，支持一键原样恢复，彻底打消误整理焦虑）
绝不触碰子文件夹、隐藏文件、系统文件与 .lnk 桌面快捷方式（除非按需分类）。
"""

import datetime
import json
import os
import shutil
from typing import Tuple

from contextkit.config import unique_output_path

UNDO_LOG_NAME = ".hajimi_undo.json"

CATEGORY_MAP = {
    "01_图片": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".ico", ".heic", ".tif", ".tiff", ".psd"},
    "02_文档与PDF": {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".md", ".csv", ".rtf", ".epub"},
    "03_视频": {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".wmv", ".m4v"},
    "04_音频": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".wma"},
    "05_压缩包": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"},
    "06_安装包与程序": {".exe", ".msi", ".msix", ".bat", ".cmd", ".ps1", ".apk"},
    "07_代码与配置": {".py", ".js", ".ts", ".html", ".css", ".json", ".yaml", ".yml", ".xml", ".ini", ".sql"},
}

SKIP_NAMES = {UNDO_LOG_NAME, "desktop.ini", "thumbs.db"}


def _pick_category(filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    if not ext or ext == ".lnk":
        return ""
    for cat, exts in CATEGORY_MAP.items():
        if ext in exts:
            return cat
    return "08_其他文件"


def organize_folder(folder_path: str) -> Tuple[str, str]:
    target = os.path.abspath(folder_path)
    if not os.path.isdir(target):
        raise ValueError("请选择一个有效的文件夹。")

    moves = []
    created_dirs = []
    for entry in os.listdir(target):
        if entry.lower() in SKIP_NAMES or entry.startswith("."):
            continue
        src = os.path.join(target, entry)
        if not os.path.isfile(src):
            continue
        cat = _pick_category(entry)
        if not cat:
            continue
        dst_dir = os.path.join(target, cat)
        if not os.path.exists(dst_dir):
            os.makedirs(dst_dir, exist_ok=True)
            created_dirs.append(dst_dir)
        dst = unique_output_path(os.path.join(dst_dir, entry))
        shutil.move(src, dst)
        moves.append({"src": src, "dst": dst})

    if not moves:
        return target, "当前文件夹已经很整洁，没有需要归类的散落文件"

    # 追加保存撤销栈（支持连续整理也能逐次撤销）
    undo_path = os.path.join(target, UNDO_LOG_NAME)
    history = []
    if os.path.exists(undo_path):
        try:
            with open(undo_path, "r", encoding="utf-8") as f:
                history = json.load(f)
            if not isinstance(history, list):
                history = []
        except Exception:
            history = []

    history.append({
        "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "moves": moves,
        "created_dirs": created_dirs,
    })
    with open(undo_path, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

    return target, f"已智能归类 {len(moves)} 个文件（右键随时可一键撤销恢复）"


def undo_organize_folder(folder_path: str) -> Tuple[str, str]:
    target = os.path.abspath(folder_path)
    undo_path = os.path.join(target, UNDO_LOG_NAME)
    if not os.path.exists(undo_path):
        raise ValueError("该文件夹没有找到可撤销的归类记录。")

    with open(undo_path, "r", encoding="utf-8") as f:
        history = json.load(f)
    if not isinstance(history, list) or not history:
        raise ValueError("撤销记录为空。")

    last = history.pop()
    restored = 0
    for mv in reversed(last.get("moves", [])):
        src, dst = mv["src"], mv["dst"]
        if os.path.exists(dst):
            dest_restore = unique_output_path(src)
            os.makedirs(os.path.dirname(dest_restore), exist_ok=True)
            shutil.move(dst, dest_restore)
            restored += 1

    # 仅清理变空的分类目录（绝不误删用户自己后来放进东西的目录）
    for d in reversed(last.get("created_dirs", [])):
        if os.path.isdir(d) and not os.listdir(d):
            try:
                os.rmdir(d)
            except OSError:
                pass

    if history:
        with open(undo_path, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)
    else:
        try:
            os.remove(undo_path)
        except OSError:
            pass

    return target, f"已原样恢复 {restored} 个文件，空分类目录已自动清理"
