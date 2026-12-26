# -*- coding: utf-8 -*-
"""
Windows 右键多选文件防并发聚合锁（Batch Aggregator）
解决痛点：在资源管理器中一次框选 N 个文件点击右键命令时，Windows 会并发启动 N 个独立进程。
本模块通过系统级命名互斥体 + 临时队列文件，在极短窗口（默认 350ms）内把同批次多选文件
自动聚合到第一个主进程中一次性执行（如合并多个 PDF、多张图片合 PDF、批量压缩），其余从进程静默退出。
"""

import ctypes
import hashlib
import json
import os
import tempfile
import time
from typing import List, Optional

ERROR_ALREADY_EXISTS = 183
_KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
_KERNEL32.CreateMutexW.restype = ctypes.c_void_p
_KERNEL32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
_KERNEL32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
_KERNEL32.ReleaseMutex.argtypes = [ctypes.c_void_p]
_KERNEL32.CloseHandle.argtypes = [ctypes.c_void_p]


class _WinMutex:
    """轻量级 Windows 命名互斥体（跨进程同步，进程退出自动释放）。"""

    def __init__(self, name: str):
        self.name = name
        self.handle = None
        self.already_exists = False

    def acquire(self) -> bool:
        self.handle = _KERNEL32.CreateMutexW(None, False, self.name)
        if not self.handle:
            return False
        err = ctypes.get_last_error()
        self.already_exists = (err == ERROR_ALREADY_EXISTS)
        # 等待拿到锁（最多 5 秒）
        _KERNEL32.WaitForSingleObject(self.handle, 5000)
        return True

    def release(self):
        if self.handle:
            _KERNEL32.ReleaseMutex(self.handle)
            _KERNEL32.CloseHandle(self.handle)
            self.handle = None


def _safe_key(action: str, parent_dir: str) -> str:
    raw = f"{action}|{os.path.normcase(os.path.abspath(parent_dir))}".encode("utf-8")
    return hashlib.md5(raw).hexdigest()[:12]


def collect_batch_files(action: str, initial_paths: List[str], wait_ms: int = 360) -> Optional[List[str]]:
    """
    将同目录同动作的并发右键调用聚合到单个主进程。
    - 主进程返回：去重并按自然顺序排好的完整路径列表
    - 从进程返回：None（表示已将自己的路径交给主进程，可以直接静默退出）
    """
    paths = [os.path.abspath(p) for p in initial_paths if p]
    if not paths:
        return []
    # 如果调用方本身已经传入了多个路径（如 GUI 拖拽/命令行批处理），直接放行无需聚合
    if len(paths) > 1:
        return paths

    target = paths[0]
    parent_dir = target if os.path.isdir(target) else os.path.dirname(target)
    key = _safe_key(action, parent_dir)
    queue_file = os.path.join(tempfile.gettempdir(), f"hajimi_batch_{key}.jsonl")
    leader_mutex_name = f"Local\\HajimiContextKit_Leader_{key}"
    io_mutex_name = f"Local\\HajimiContextKit_IO_{key}"

    # 1. 先抢占“主进程领队”互斥体（use_last_error=True 确保 GetLastError 精确可靠）
    leader_handle = _KERNEL32.CreateMutexW(None, True, leader_mutex_name)
    is_leader = (leader_handle is not None and leader_handle != 0) and (ctypes.get_last_error() != ERROR_ALREADY_EXISTS)

    # 2. 加短 IO 锁把自己的文件路径追加进队列文件
    io_lock = _WinMutex(io_mutex_name)
    io_lock.acquire()
    try:
        if is_leader and os.path.exists(queue_file):
            # 清理可能残留的旧队列（超过 5 秒视为陈旧）
            if time.time() - os.path.getmtime(queue_file) > 5.0:
                try:
                    os.remove(queue_file)
                except OSError:
                    pass
        with open(queue_file, "a", encoding="utf-8") as f:
            f.write(json.dumps({"p": target, "t": time.time()}, ensure_ascii=False) + "\n")
    finally:
        io_lock.release()

    if not is_leader:
        if leader_handle:
            _KERNEL32.CloseHandle(leader_handle)
        return None

    # 3. 主进程短暂等待同批次的兄弟进程投递路径（若持续有新文件进来，适当延长小窗）
    try:
        deadline = time.time() + (wait_ms / 1000.0)
        last_size = -1
        while time.time() < deadline:
            time.sleep(0.05)
            try:
                sz = os.path.getsize(queue_file)
                if sz != last_size:
                    last_size = sz
                    # 若在最后 120ms 内还有新文件到达，顺延 160ms（上限 1.2s），确保大批量多选不漏项
                    deadline = min(deadline + 0.16, time.time() + 1.2)
            except OSError:
                pass

        io_lock.acquire()
        collected = []
        try:
            if os.path.exists(queue_file):
                with open(queue_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            collected.append(json.loads(line)["p"])
                        except Exception:
                            pass
                try:
                    os.remove(queue_file)
                except OSError:
                    pass
        finally:
            io_lock.release()

        # 去重 + 自然排序（保证如 page1.pdf, page2.pdf, page10.pdf 顺序符合人类直觉）
        seen = set()
        unique = []
        for p in collected:
            np = os.path.normcase(p)
            if np not in seen:
                seen.add(np)
                unique.append(p)
        unique.sort(key=lambda s: [int(t) if t.isdigit() else t.lower() for t in _split_digits(os.path.basename(s))])
        return unique if unique else paths
    finally:
        _KERNEL32.ReleaseMutex(leader_handle)
        _KERNEL32.CloseHandle(leader_handle)


def _split_digits(s: str):
    import re
    return re.split(r"(\d+)", s)
