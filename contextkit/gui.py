# -*- coding: utf-8 -*-
"""
哈基米右键箱 · 图形化主控台（高 DPI 自适应布局）
特点：
  - 底部常驻主操作栏（先 pack 底部再 pack 主体，任何 DPI 缩放下绝不裁切核心按钮）
  - 左侧 2x3 现代模块自选卡片网格 + FFmpeg 与可选热键设置
  - 右侧免注册纯绿色快捷工作台（点选即用）
  - 彻底避开 Tkinter 彩色 Emoji 宽度错位 Bug，改用清爽彩色标签徽章
"""

import ctypes
import os
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, List

from contextkit import __app_en__, __app_name__, __version__
from contextkit.cli import execute_action
from contextkit.config import detect_ffmpeg, get_project_root, get_pythonw_executable, load_config, save_config
from contextkit.hotkey_daemon import is_daemon_running, start_daemon_background, stop_daemon
from contextkit.registry import (
    apply_context_menus,
    ensure_app_icon,
    get_app_icon_png,
    is_registered,
    uninstall_context_menus,
)
from contextkit.shortcuts import create_desktop_shortcut, create_start_menu_shortcut, remove_all_shortcuts

CREATE_NO_WINDOW = 0x08000000

MODULE_META = [
    ("pdf", "PDF", "#EFF6FF", "#1D4ED8", "PDF 纯本地处理", "多选合并 · 单文件拆页 · 高清转 PNG（PDFium）· 多图合 PDF"),
    ("image", "图片", "#ECFDF5", "#047857", "图片纯本地处理", "智能压瘦 · PNG / JPG / WebP 互转 · 清除 EXIF 定位隐私"),
    ("video", "视频", "#F5F3FF", "#6D28D9", "视频纯本地处理", "一键瘦身适配微信 · 提取纯音频 MP3 · 转轻量 GIF（需 FFmpeg）"),
    ("folder", "整理", "#FFFBEB", "#B45309", "文件夹一键整理", "按文件类型自动归类，内置 .hajimi_undo 日志一键原样撤销"),
    ("inspect", "体检", "#F1F5F9", "#334155", "文件安全体检", "核验 Windows 官方数字签名真伪 + SHA-256 / MD5 哈希"),
    ("screenshot", "截图", "#EEF2FF", "#4338CA", "顺手区域截图", "框选截图 · 红框标注 · 马赛克打码 · 屏幕贴图置顶（便利贴）"),
]


def launch_gui():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass

    cfg = load_config()
    root = tk.Tk()
    # 先隐身完成布局、图标加载与居中坐标计算，避免左上角闪现默认 200x200 空白小窗
    root.withdraw()
    root.title(f"{__app_name__} · {__app_en__} v{__version__}")
    try:
        from PIL import Image, ImageTk
        ico_p = ensure_app_icon()
        root.iconbitmap(ico_p)
        _icon_photo = ImageTk.PhotoImage(Image.open(get_app_icon_png()), master=root)
        root.iconphoto(True, _icon_photo)
        root._icon_photo_ref = _icon_photo
    except Exception:
        pass

    BG = "#F5F7FB"
    CARD = "#FFFFFF"
    BORDER = "#DCE3EE"
    TEXT = "#0F172A"
    MUTED = "#475569"
    PRIMARY = "#2563EB"
    DANGER = "#DC2626"

    root.configure(bg=BG)

    # ==================== 1. 顶部标题栏 ====================
    hdr = tk.Frame(root, bg="#FFFFFF", highlightbackground=BORDER, highlightthickness=1)
    hdr.pack(fill="x", side="top")

    hdr_in = tk.Frame(hdr, bg="#FFFFFF", padx=22, pady=12)
    hdr_in.pack(fill="x")

    tk.Label(
        hdr_in, text=f"✦  {__app_name__}", bg="#FFFFFF", fg=TEXT,
        font=("Microsoft YaHei UI", 13, "bold")
    ).pack(side="left")

    tk.Label(
        hdr_in, text="100% 纯本地离线 · 零广告 · 默认 0 后台常驻",
        bg="#EFF6FF", fg="#1D4ED8", padx=10, pady=3,
        font=("Microsoft YaHei UI", 9, "bold")
    ).pack(side="left", padx=14)

    reg_badge_var = tk.StringVar()
    reg_badge = tk.Label(
        hdr_in, textvariable=reg_badge_var, padx=10, pady=3,
        font=("Microsoft YaHei UI", 9, "bold")
    )
    reg_badge.pack(side="right")

    def refresh_reg_badge():
        if is_registered():
            reg_badge_var.set("● 右键菜单已启用 (HKCU)")
            reg_badge.configure(bg="#ECFDF5", fg="#047857")
        else:
            reg_badge_var.set("○ 未注册右键（纯绿色模式）")
            reg_badge.configure(bg="#F1F5F9", fg="#64748B")

    refresh_reg_badge()

    # ==================== 2. 底部常驻操作栏与状态条（先 pack 确保永远完整可见！） ====================
    status_var = tk.StringVar(
        value="提示：Win11 右键请点「显示更多选项」（或按 Shift + 右键）展开二级菜单；也可直接用右侧快捷台免注册运行。"
    )

    foot_status = tk.Frame(root, bg="#EEF2F8", highlightbackground=BORDER, highlightthickness=1)
    foot_status.pack(fill="x", side="bottom")
    tk.Label(
        foot_status, textvariable=status_var, bg="#EEF2F8", fg=MUTED,
        font=("Microsoft YaHei UI", 8), anchor="w", padx=22, pady=6
    ).pack(fill="x")

    action_dock = tk.Frame(root, bg="#FFFFFF", highlightbackground=BORDER, highlightthickness=1)
    action_dock.pack(fill="x", side="bottom")
    action_in = tk.Frame(action_dock, bg="#FFFFFF", padx=22, pady=12)
    action_in.pack(fill="x")

    # ==================== 3. 中间主区域（左右双栏） ====================
    body = tk.Frame(root, bg=BG, padx=20, pady=14)
    body.pack(fill="both", expand=True)
    body.columnconfigure(0, weight=13)
    body.columnconfigure(1, weight=7)
    body.rowconfigure(0, weight=1)

    left_col = tk.Frame(body, bg=BG)
    left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

    right_col = tk.Frame(body, bg=BG)
    right_col.grid(row=0, column=1, sticky="nsew")

    # ---------- 左栏：2x3 模块自选卡片 + 进阶选项 ----------
    tk.Label(
        left_col, text="一、自选功能模块（想用哪个勾哪个，绝不捆绑）",
        bg=BG, fg=TEXT, font=("Microsoft YaHei UI", 10, "bold"), anchor="w"
    ).pack(fill="x", pady=(0, 8))

    grid_box = tk.Frame(left_col, bg=BG)
    grid_box.pack(fill="x")
    grid_box.columnconfigure(0, weight=1, uniform="mcol")
    grid_box.columnconfigure(1, weight=1, uniform="mcol")

    mod_vars = {}
    for idx, (key, tag, tag_bg, tag_fg, title, desc) in enumerate(MODULE_META):
        r, c = divmod(idx, 2)
        var = tk.BooleanVar(value=bool(cfg["modules"].get(key, True)))
        mod_vars[key] = var

        card = tk.Frame(grid_box, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=12, pady=10)
        card.grid(row=r, column=c, sticky="nsew", padx=(0 if c == 0 else 6, 6 if c == 0 else 0), pady=5)

        top_r = tk.Frame(card, bg=CARD)
        top_r.pack(fill="x")

        cb = tk.Checkbutton(
            top_r, text=title, variable=var, bg=CARD, fg=TEXT,
            activebackground=CARD, activeforeground=TEXT, selectcolor="#FFFFFF",
            font=("Microsoft YaHei UI", 10, "bold"), anchor="w", cursor="hand2"
        )
        cb.pack(side="left")

        tk.Label(
            top_r, text=tag, bg=tag_bg, fg=tag_fg, padx=7, pady=1,
            font=("Microsoft YaHei UI", 8, "bold")
        ).pack(side="right")

        tk.Label(
            card, text=desc, bg=CARD, fg=MUTED,
            font=("Microsoft YaHei UI", 8), justify="left", anchor="w", wraplength=260
        ).pack(fill="x", pady=(5, 0), padx=(20, 0))

    # 进阶选项卡片（FFmpeg + 可选全局截图热键）
    opt_card = tk.Frame(left_col, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=11)
    opt_card.pack(fill="x", pady=(10, 0))

    ff_row = tk.Frame(opt_card, bg=CARD)
    ff_row.pack(fill="x", pady=(0, 8))
    tk.Label(ff_row, text="FFmpeg 路径（仅视频模块需要）：", bg=CARD, fg=TEXT, font=("Microsoft YaHei UI", 9, "bold")).pack(side="left")
    ff_var = tk.StringVar(value=cfg.get("ffmpeg_path", ""))
    tk.Entry(ff_row, textvariable=ff_var, font=("Consolas", 9), relief="solid", bd=1).pack(side="left", fill="x", expand=True, padx=8)

    def browse_ffmpeg():
        p = filedialog.askopenfilename(title="选择 ffmpeg.exe", filetypes=[("FFmpeg", "ffmpeg.exe"), ("可执行文件", "*.exe")])
        if p:
            ff_var.set(p)

    tk.Button(
        ff_row, text="浏览", command=browse_ffmpeg, bg="#E2E8F0", fg=TEXT,
        relief="flat", padx=10, pady=2, cursor="hand2", font=("Microsoft YaHei UI", 8, "bold")
    ).pack(side="left")

    hk_row = tk.Frame(opt_card, bg=CARD)
    hk_row.pack(fill="x")
    hk_enabled_var = tk.BooleanVar(value=is_daemon_running() or bool(cfg.get("screenshot_hotkey_enabled", False)))
    tk.Checkbutton(
        hk_row, text="可选：启用全局截图热键（勾上才启动极轻监听，否则 0 常驻）",
        variable=hk_enabled_var, bg=CARD, fg=TEXT, activebackground=CARD,
        selectcolor="#FFFFFF", font=("Microsoft YaHei UI", 9), cursor="hand2"
    ).pack(side="left")

    hk_combo_var = tk.StringVar(value=cfg.get("screenshot_hotkey", "Alt+A"))
    ttk.Combobox(
        hk_row, textvariable=hk_combo_var, width=11, state="readonly",
        values=["Alt+A", "Alt+Q", "Ctrl+Shift+A", "F9"]
    ).pack(side="right")

    # ---------- 绑定底部常驻核心按钮 ----------
    def sync_cfg_from_ui():
        for k, v in mod_vars.items():
            cfg["modules"][k] = bool(v.get())
        cfg["ffmpeg_path"] = ff_var.get().strip() or detect_ffmpeg()
        cfg["screenshot_hotkey_enabled"] = bool(hk_enabled_var.get())
        cfg["screenshot_hotkey"] = hk_combo_var.get().strip() or "Alt+A"
        save_config(cfg)

    def on_apply():
        sync_cfg_from_ui()
        if not any(cfg["modules"].values()):
            messagebox.showwarning("提示", "请至少勾选一个功能模块，或点击右侧「彻底卸载」。")
            return
        try:
            cnt = apply_context_menus(cfg)
            if cfg["screenshot_hotkey_enabled"] and cfg["modules"].get("screenshot"):
                start_daemon_background()
                hk_note = f"；全局截图热键 {cfg['screenshot_hotkey']} 已开启"
            else:
                stop_daemon()
                hk_note = "；后台热键保持关闭（0 常驻）"
            refresh_reg_badge()
            status_var.set(f"✓ 已按自选模块写入 HKCU 二级折叠右键菜单（共 {cnt} 处挂载，无需管理员权限）{hk_note}")
        except Exception as e:
            messagebox.showerror("应用失败", str(e))

    def on_uninstall():
        stop_daemon()
        hk_enabled_var.set(False)
        cfg["screenshot_hotkey_enabled"] = False
        save_config(cfg)
        removed = uninstall_context_menus()
        sc_removed = remove_all_shortcuts()
        refresh_reg_badge()
        sc_note = f"、快捷方式 {sc_removed} 个" if sc_removed else ""
        status_var.set(f"✓ 已彻底清理右键注册项 {removed} 项{sc_note}并停止热键进程，系统零残留！")

    def on_add_start_menu():
        try:
            create_start_menu_shortcut()
            status_var.set("✓ 已添加到「开始菜单」，现在按 Win 键直接搜索“哈基米右键箱”即可秒开！")
        except Exception as e:
            messagebox.showerror("创建失败", str(e))

    def on_add_desktop():
        try:
            create_desktop_shortcut()
            status_var.set("✓ 已在桌面创建「哈基米右键箱」快捷方式（点击彻底卸载时会自动一并清理）。")
        except Exception as e:
            messagebox.showerror("创建失败", str(e))

    tk.Button(
        action_in, text="✓  保存配置并应用右键菜单（免管理员）", command=on_apply,
        bg=PRIMARY, fg="#FFFFFF", activebackground="#1D4ED8", activeforeground="#FFFFFF",
        relief="flat", padx=16, pady=8, cursor="hand2", font=("Microsoft YaHei UI", 10, "bold")
    ).pack(side="left")

    tk.Button(
        action_in, text="✕  一键彻底卸载（零残留）", command=on_uninstall,
        bg="#FEE2E2", fg=DANGER, activebackground="#FECACA", activeforeground=DANGER,
        relief="flat", padx=12, pady=8, cursor="hand2", font=("Microsoft YaHei UI", 9, "bold")
    ).pack(side="left", padx=(10, 0))

    tk.Button(
        action_in, text="创建桌面快捷方式", command=on_add_desktop,
        bg="#F1F5F9", fg=TEXT, activebackground="#E2E8F0", activeforeground=TEXT,
        relief="flat", padx=10, pady=8, cursor="hand2", font=("Microsoft YaHei UI", 8, "bold")
    ).pack(side="right", padx=(8, 0))

    tk.Button(
        action_in, text="添加到开始菜单", command=on_add_start_menu,
        bg="#EEF2FF", fg="#3730A3", activebackground="#E0E7FF", activeforeground="#3730A3",
        relief="flat", padx=10, pady=8, cursor="hand2", font=("Microsoft YaHei UI", 8, "bold")
    ).pack(side="right")

    # ---------- 右栏：免注册纯绿色快捷工作台 ----------
    tk.Label(
        right_col, text="二、免注册快捷工作台（点选即用）",
        bg=BG, fg=TEXT, font=("Microsoft YaHei UI", 10, "bold"), anchor="w"
    ).pack(fill="x", pady=(0, 8))

    quick_card = tk.Frame(right_col, bg=CARD, highlightbackground=BORDER, highlightthickness=1, padx=14, pady=12)
    quick_card.pack(fill="both", expand=True)

    tk.Label(
        quick_card,
        text="不想改任何注册表？直接点下方按钮选文件即可纯绿色运行（绝不覆盖原文件）：",
        bg=CARD, fg=MUTED, font=("Microsoft YaHei UI", 8), wraplength=320, justify="left", anchor="w"
    ).pack(fill="x", pady=(0, 10))

    def run_bg(action: str, picker: Callable[[], List[str]], label: str):
        sync_cfg_from_ui()
        paths = picker()
        if paths is None:
            return
        status_var.set(f"正在执行：{label} ...")
        root.update_idletasks()

        def worker():
            try:
                out_p, msg = execute_action(action, paths, use_batch_lock=False, notify=False)
                root.after(0, lambda: _finish_quick(label, msg, out_p, False))
            except Exception as exc:
                root.after(0, lambda err=str(exc): _finish_quick(label, err, None, True))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_quick(label: str, msg: str, out_p, is_err: bool):
        if is_err:
            status_var.set(f"✕ {label} 失败：{msg}")
            messagebox.showerror(label, msg)
            return
        status_var.set(f"✓ {msg}")
        if out_p and os.path.exists(out_p):
            if messagebox.askyesno(f"{label}完成", f"{msg}\n\n是否立即在资源管理器中打开输出位置？"):
                if os.path.isdir(out_p):
                    subprocess.Popen(["explorer", out_p], creationflags=CREATE_NO_WINDOW)
                else:
                    subprocess.Popen(["explorer", "/select,", os.path.abspath(out_p)], creationflags=CREATE_NO_WINDOW)

    def pick_pdfs(multi=True):
        if multi:
            res = filedialog.askopenfilenames(title="选择 PDF 文件", filetypes=[("PDF 文档", "*.pdf")])
            return list(res) if res else None
        res = filedialog.askopenfilename(title="选择 PDF 文件", filetypes=[("PDF 文档", "*.pdf")])
        return [res] if res else None

    def pick_imgs():
        res = filedialog.askopenfilenames(
            title="选择图片文件",
            filetypes=[("图片", "*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff")]
        )
        return list(res) if res else None

    def pick_vids():
        res = filedialog.askopenfilenames(
            title="选择视频文件",
            filetypes=[("视频", "*.mp4 *.mkv *.mov *.avi *.webm *.flv")]
        )
        return list(res) if res else None

    def pick_dir():
        res = filedialog.askdirectory(title="选择需要整理的文件夹")
        return [res] if res else None

    def pick_any():
        res = filedialog.askopenfilename(title="选择需要体检的文件")
        return [res] if res else None

    def do_screenshot_now():
        sync_cfg_from_ui()
        root.iconify()
        root.after(220, _launch_ss)

    def _launch_ss():
        try:
            exe = get_pythonw_executable()
            if getattr(sys, "frozen", False):
                cmd = [exe, "--action", "screenshot"]
            else:
                cmd = [exe, os.path.join(get_project_root(), "app.py"), "--action", "screenshot"]
            subprocess.Popen(cmd, creationflags=CREATE_NO_WINDOW)
            status_var.set("✦ 已在独立进程启动框选截图（贴图置顶可随时多张并存，关闭主控台也不受影响）")
        except Exception as e:
            root.deiconify()
            status_var.set(f"✕ 启动截图失败：{e}")

    def _run_inspect_direct():
        p = pick_any()
        if not p:
            return
        exe = get_pythonw_executable()
        if getattr(sys, "frozen", False):
            cmd = [exe, "--action", "inspect", "--", p[0]]
        else:
            cmd = [exe, os.path.join(get_project_root(), "app.py"), "--action", "inspect", "--", p[0]]
        subprocess.Popen(cmd, creationflags=CREATE_NO_WINDOW)
        status_var.set(f"✦ 已打开文件体检报告：{os.path.basename(p[0])}")

    # 顶置全宽截图按钮
    tk.Button(
        quick_card, text="✦  立即框选截图（红框 / 打码 / 贴图置顶）", command=do_screenshot_now,
        bg="#4F46E5", fg="#FFFFFF", activebackground="#4338CA", activeforeground="#FFFFFF",
        relief="flat", anchor="center", padx=12, pady=8, cursor="hand2",
        font=("Microsoft YaHei UI", 9, "bold")
    ).pack(fill="x", pady=(0, 8))

    # 其余 10 个按钮排成紧凑 2 列，高 DPI 下绝不溢出！
    qgrid = tk.Frame(quick_card, bg=CARD)
    qgrid.pack(fill="both", expand=True)
    qgrid.columnconfigure(0, weight=1, uniform="qcol")
    qgrid.columnconfigure(1, weight=1, uniform="qcol")

    quick_items = [
        ("多选 PDF 合并", lambda: run_bg("pdf_merge", lambda: pick_pdfs(True), "合并 PDF"), "#EFF6FF", "#1D4ED8"),
        ("PDF 高清转 PNG", lambda: run_bg("pdf_to_png", lambda: pick_pdfs(True), "PDF 转图片"), "#EFF6FF", "#1D4ED8"),
        ("多图合成 PDF", lambda: run_bg("img_to_pdf", pick_imgs, "图片合 PDF"), "#EFF6FF", "#1D4ED8"),
        ("单 PDF 按页拆分", lambda: run_bg("pdf_split", lambda: pick_pdfs(True), "PDF 拆分"), "#EFF6FF", "#1D4ED8"),
        ("图片一键压瘦", lambda: run_bg("img_compress", pick_imgs, "图片压缩"), "#ECFDF5", "#047857"),
        ("图片去 EXIF 隐私", lambda: run_bg("img_strip_exif", pick_imgs, "清除 EXIF"), "#ECFDF5", "#047857"),
        ("图片转 WebP", lambda: run_bg("img_to_webp", pick_imgs, "图片转 WebP"), "#ECFDF5", "#047857"),
        ("图片转 PNG / JPG", lambda: _pick_img_fmt_and_run(), "#ECFDF5", "#047857"),
        ("视频瘦身发微信", lambda: run_bg("vid_compress", pick_vids, "视频瘦身"), "#F5F3FF", "#6D28D9"),
        ("视频转轻量 GIF", lambda: run_bg("vid_gif", pick_vids, "视频转 GIF"), "#F5F3FF", "#6D28D9"),
        ("文件夹智能归类", lambda: run_bg("folder_organize", pick_dir, "文件夹整理"), "#FFFBEB", "#B45309"),
        ("撤销上次归类", lambda: run_bg("folder_undo", pick_dir, "撤销归类"), "#FFFBEB", "#B45309"),
    ]

    def _pick_img_fmt_and_run():
        ans = messagebox.askyesnocancel(
            "选择目标图片格式",
            "点击「是」转换为 PNG 格式\n点击「否」转换为 JPG 格式\n点击「取消」返回"
        )
        if ans is None:
            return
        if ans:
            run_bg("img_to_png", pick_imgs, "图片转 PNG")
        else:
            run_bg("img_to_jpg", pick_imgs, "图片转 JPG")

    for idx, (label, cmd, bg_c, fg_c) in enumerate(quick_items):
        r, c = divmod(idx, 2)
        tk.Button(
            qgrid, text=label, command=cmd, bg=bg_c, fg=fg_c,
            activebackground="#DBEAFE", activeforeground="#0F172A",
            relief="flat", anchor="center", padx=8, pady=7, cursor="hand2",
            font=("Microsoft YaHei UI", 9, "bold")
        ).grid(row=r, column=c, sticky="ew", padx=(0 if c == 0 else 4, 4 if c == 0 else 0), pady=4)

    # 底部全宽文件体检按钮
    tk.Button(
        quick_card, text="🔍  文件官方数字签名与 SHA-256 哈希体检", command=_run_inspect_direct,
        bg="#F1F5F9", fg="#0F172A", activebackground="#E2E8F0", activeforeground="#0F172A",
        relief="flat", anchor="center", padx=10, pady=7, cursor="hand2",
        font=("Microsoft YaHei UI", 9, "bold")
    ).pack(fill="x", pady=(6, 0))

    # ==================== 4. 自适应高 DPI 尺寸并居中 ====================
    root.update_idletasks()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    req_w = max(root.winfo_reqwidth() + 24, 1020)
    req_h = max(root.winfo_reqheight() + 16, 620)
    final_w = min(req_w, int(sw * 0.90))
    final_h = min(req_h, int(sh * 0.88))
    root.geometry(f"{final_w}x{final_h}+{(sw - final_w) // 2}+{(sh - final_h) // 2}")
    root.minsize(min(960, final_w), min(580, final_h))
    root.deiconify()
    root.lift()

    root.mainloop()
