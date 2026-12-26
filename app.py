# -*- coding: utf-8 -*-
"""
哈基米右键箱 · Hajimi ContextKit 统一入口
用法：
  - 直接运行（无参数）：启动图形化自选配置与绿色快捷主控台
  - --action <动作> -- <路径...>：由 Windows 右键菜单静默触发执行
  - --hotkey-daemon：运行可选的极轻全局截图热键监听进程
  - --install / --uninstall：命令行静默应用或彻底卸载右键菜单
"""

import argparse
import sys

from contextkit.cli import execute_action
from contextkit.config import load_config
from contextkit.gui import launch_gui
from contextkit.hotkey_daemon import run_daemon_loop, stop_daemon
from contextkit.registry import apply_context_menus, uninstall_context_menus


def main():
    p = argparse.ArgumentParser(description="哈基米右键箱 · Hajimi ContextKit")
    p.add_argument("--action", default="", help="右键菜单触发的动作名")
    p.add_argument("--no-batch", action="store_true", help="禁用多选并发聚合锁")
    p.add_argument("--no-toast", action="store_true", help="禁用右下角轻提示卡")
    p.add_argument("--hotkey-daemon", action="store_true", help="启动全局截图热键守护")
    p.add_argument("--install", action="store_true", help="按当前配置注册 HKCU 右键菜单")
    p.add_argument("--uninstall", action="store_true", help="一键彻底卸载 HKCU 右键菜单")
    p.add_argument("paths", nargs="*", help="目标文件或文件夹路径")

    args = p.parse_args()

    if args.hotkey_daemon:
        run_daemon_loop()
        return

    if args.install:
        cfg = load_config()
        n = apply_context_menus(cfg)
        print(f"OK: 已注册 {n} 处 HKCU 右键菜单")
        return

    if args.uninstall:
        stop_daemon()
        n = uninstall_context_menus()
        print(f"OK: 已彻底清理 {n} 处 HKCU 右键菜单")
        return

    if args.action:
        execute_action(
            args.action,
            args.paths,
            use_batch_lock=not args.no_batch,
            notify=not args.no_toast,
        )
        return

    launch_gui()


if __name__ == "__main__":
    main()
