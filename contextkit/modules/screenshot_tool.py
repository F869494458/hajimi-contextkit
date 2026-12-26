# -*- coding: utf-8 -*-
"""
纯本地顺手截图模块（DPI 感知原生像素抓取 + 红框标注 + 马赛克打码 + 贴图置顶 Pin + 剪贴板直拷 + 保存 PNG）
默认随叫随用、截完即退（0 后台常驻），也可搭配可选全局热键随时随地唤起。
"""

import ctypes
import datetime
import io
import os
import tkinter as tk
from typing import List, Optional, Tuple
from PIL import Image, ImageDraw, ImageEnhance, ImageGrab, ImageTk

from contextkit.config import load_config, unique_output_path

# Win32 剪贴板常量
CF_DIB = 8
GMEM_MOVEABLE = 0x0002


def _enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def copy_image_to_clipboard(pil_img: Image.Image) -> None:
    """使用纯 Win32 ctypes 将 PIL Image 以 CF_DIB 格式写入 Windows 剪贴板（零 pywin32 依赖）。"""
    output = io.BytesIO()
    pil_img.convert("RGB").save(output, "BMP")
    dib_data = output.getvalue()[14:]  # 去掉 14 字节 BITMAPFILEHEADER，保留 BITMAPINFOHEADER + 像素
    output.close()

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]

    h_mem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(dib_data))
    if not h_mem:
        raise RuntimeError("剪贴板内存分配失败")
    ptr = kernel32.GlobalLock(h_mem)
    if not ptr:
        raise RuntimeError("剪贴板内存锁定失败")
    try:
        ctypes.memmove(ptr, dib_data, len(dib_data))
    finally:
        kernel32.GlobalUnlock(h_mem)

    if not user32.OpenClipboard(None):
        raise RuntimeError("无法打开系统剪贴板")
    try:
        user32.EmptyClipboard()
        user32.SetClipboardData(CF_DIB, h_mem)
    finally:
        user32.CloseClipboard()


def _apply_mosaic(img: Image.Image, box: Tuple[int, int, int, int], block: int = 12) -> None:
    x0, y0, x1, y1 = box
    x0, x1 = max(0, min(x0, x1)), min(img.width, max(x0, x1))
    y0, y1 = max(0, min(y0, y1)), min(img.height, max(y0, y1))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return
    region = img.crop((x0, y0, x1, y1))
    sw = max(1, (x1 - x0) // block)
    sh = max(1, (y1 - y0) // block)
    small = region.resize((sw, sh), Image.BILINEAR)
    mosaic = small.resize((x1 - x0, y1 - y0), Image.NEAREST)
    img.paste(mosaic, (x0, y0))


def open_pinned_window(pil_img: Image.Image, init_x: int = 120, init_y: int = 120):
    """将截取的图片作为无边框、可拖拽、滚轮缩放的顶层贴图固定在屏幕上。"""
    _enable_dpi_awareness()
    win = tk.Tk()
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.configure(bg="#3B82F6")

    orig = pil_img.convert("RGB")
    state = {"scale": 1.0, "drag_x": 0, "drag_y": 0}

    lbl = tk.Label(win, bd=0, highlightthickness=0, cursor="fleur")
    lbl.pack(padx=2, pady=2)

    def refresh_img():
        nw = max(48, int(orig.width * state["scale"]))
        nh = max(48, int(orig.height * state["scale"]))
        resized = orig.resize((nw, nh), Image.LANCZOS)
        tk_img = ImageTk.PhotoImage(resized, master=win)
        lbl.configure(image=tk_img)
        lbl.image = tk_img
        win.geometry(f"{nw + 4}x{nh + 4}+{win.winfo_x() if win.winfo_ismapped() else init_x}+{win.winfo_y() if win.winfo_ismapped() else init_y}")

    def on_press(e):
        state["drag_x"] = e.x_root - win.winfo_x()
        state["drag_y"] = e.y_root - win.winfo_y()

    def on_drag(e):
        win.geometry(f"+{e.x_root - state['drag_x']}+{e.y_root - state['drag_y']}")

    def on_wheel(e):
        factor = 1.08 if e.delta > 0 else 0.92
        state["scale"] = max(0.25, min(3.0, state["scale"] * factor))
        refresh_img()

    def on_copy_and_tip(_=None):
        copy_image_to_clipboard(orig)

    # 右键菜单：复制 / 保存 / 关闭贴图
    menu = tk.Menu(win, tearoff=0)
    menu.add_command(label="复制图片到剪贴板 (Ctrl+C)", command=on_copy_and_tip)
    menu.add_command(label="关闭贴图 (Esc / 双击)", command=win.destroy)

    lbl.bind("<ButtonPress-1>", on_press)
    lbl.bind("<B1-Motion>", on_drag)
    lbl.bind("<MouseWheel>", on_wheel)
    lbl.bind("<Double-Button-1>", lambda e: win.destroy())
    lbl.bind("<Button-3>", lambda e: menu.tk_popup(e.x_root, e.y_root))
    win.bind("<Escape>", lambda e: win.destroy())
    win.bind("<Control-c>", on_copy_and_tip)

    refresh_img()
    win.mainloop()


def launch_screenshot_overlay(save_dir: str = "") -> Tuple[Optional[str], str]:
    """
    启动全屏暗化框选截图界面。
    返回 (保存路径或 None, 提示文案)；若用户取消则返回 (None, "")。
    """
    _enable_dpi_awareness()
    cfg = load_config()
    out_dir = save_dir or cfg.get("screenshot_dir") or os.path.join(os.path.expanduser("~"), "Pictures", "HajimiScreenshots")

    # 抓取虚拟全屏（支持多显示器）
    user32 = ctypes.windll.user32
    vx = user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
    vy = user32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
    vw = user32.GetSystemMetrics(78)  # SM_CXVIRTUALSCREEN
    vh = user32.GetSystemMetrics(79)  # SM_CYVIRTUALSCREEN

    full_img = ImageGrab.grab(all_screens=True).convert("RGB")
    dim_img = ImageEnhance.Brightness(full_img).enhance(0.55)

    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.geometry(f"{vw}x{vh}+{vx}+{vy}")
    root.configure(cursor="crosshair")

    canvas = tk.Canvas(root, width=vw, height=vh, highlightthickness=0, bd=0)
    canvas.pack(fill="both", expand=True)

    dim_tk = ImageTk.PhotoImage(dim_img, master=root)
    canvas.create_image(0, 0, anchor="nw", image=dim_tk)

    # 顶部简洁操作提示条
    tip_bg = canvas.create_rectangle(vw // 2 - 220, 18, vw // 2 + 220, 56, fill="#111827", outline="#3B82F6", width=1)
    tip_txt = canvas.create_text(
        vw // 2, 37,
        text="拖动鼠标框选截图区域 · 右键或 Esc 取消",
        fill="#F8FAFC", font=("Microsoft YaHei UI", 10, "bold")
    )

    state = {
        "phase": "select",  # select -> edit
        "tool": "none",     # none / rect / mosaic
        "start": None,
        "sel": None,        # (x0, y0, x1, y1)
        "crop_img": None,
        "history": [],      # 编辑历史栈（用于撤销）
        "crop_tk": None,
        "crop_item": None,
        "border_item": None,
        "size_item": None,
        "temp_shape": None,
        "draw_start": None,
        "toolbar": None,
        "result": (None, ""),
        "pin_img": None,
        "pin_pos": (120, 120),
    }

    def render_selection(x0, y0, x1, y1, img_override=None):
        x0, x1 = max(0, min(x0, x1)), min(vw, max(x0, x1))
        y0, y1 = max(0, min(y0, y1)), min(vh, max(y0, y1))
        if x1 - x0 < 6 or y1 - y0 < 6:
            return
        crop = img_override if img_override is not None else full_img.crop((x0, y0, x1, y1))
        state["crop_tk"] = ImageTk.PhotoImage(crop, master=root)
        if state["crop_item"]:
            canvas.delete(state["crop_item"])
        if state["border_item"]:
            canvas.delete(state["border_item"])
        if state["size_item"]:
            canvas.delete(state["size_item"])
        state["crop_item"] = canvas.create_image(x0, y0, anchor="nw", image=state["crop_tk"])
        state["border_item"] = canvas.create_rectangle(x0, y0, x1, y1, outline="#3B82F6", width=2)
        lbl_y = max(14, y0 - 14)
        state["size_item"] = canvas.create_text(
            x0 + 4, lbl_y, anchor="w",
            text=f"{x1 - x0} × {y1 - y0}",
            fill="#93C5FD", font=("Consolas", 10, "bold")
        )

    def destroy_toolbar():
        if state["toolbar"] is not None:
            state["toolbar"].destroy()
            state["toolbar"] = None

    def show_toolbar():
        destroy_toolbar()
        x0, y0, x1, y1 = state["sel"]
        tb = tk.Frame(root, bg="#181C24", highlightbackground="#334155", highlightthickness=1, padx=6, pady=5)
        state["toolbar"] = tb

        btns = {}

        def set_tool(tname: str):
            state["tool"] = "none" if state["tool"] == tname else tname
            for k, b in btns.items():
                b.configure(bg="#2563EB" if state["tool"] == k else "#262C3A")
            root.configure(cursor="crosshair" if state["tool"] != "none" else "arrow")

        def do_undo():
            if len(state["history"]) > 1:
                state["history"].pop()
                state["crop_img"] = state["history"][-1].copy()
                render_selection(*state["sel"], img_override=state["crop_img"])

        def do_copy():
            copy_image_to_clipboard(state["crop_img"])
            state["result"] = (None, f"已复制截图到剪贴板（{state['crop_img'].width}×{state['crop_img'].height}）")
            root.destroy()

        def do_save():
            os.makedirs(out_dir, exist_ok=True)
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            out_p = unique_output_path(os.path.join(out_dir, f"Hajimi_{ts}.png"))
            state["crop_img"].save(out_p, format="PNG", optimize=True)
            copy_image_to_clipboard(state["crop_img"])
            state["result"] = (out_p, "已保存截图并同步复制到剪贴板")
            root.destroy()

        def do_pin():
            state["pin_img"] = state["crop_img"].copy()
            state["pin_pos"] = (vx + x0, vy + y0)
            copy_image_to_clipboard(state["crop_img"])
            # 贴图模式直接立刻弹出置顶便利贴，关闭贴图时不补弹延迟提示
            state["result"] = (None, "")
            root.destroy()

        def mk_btn(text, cmd, bg="#262C3A", fg="#F1F5F9"):
            b = tk.Button(
                tb, text=text, command=cmd, bg=bg, fg=fg,
                activebackground="#3B82F6", activeforeground="#FFFFFF",
                relief="flat", padx=10, pady=5, cursor="hand2",
                font=("Microsoft YaHei UI", 9, "bold")
            )
            b.pack(side="left", padx=3)
            return b

        btns["rect"] = mk_btn("红框", lambda: set_tool("rect"))
        btns["mosaic"] = mk_btn("打码", lambda: set_tool("mosaic"))
        mk_btn("撤销", do_undo)
        mk_btn("贴图置顶", do_pin, bg="#4F46E5")
        mk_btn("保存 PNG", do_save, bg="#059669")
        mk_btn("复制完成", do_copy, bg="#2563EB")
        mk_btn("✕", root.destroy, bg="#334155")

        tb.update_idletasks()
        tw, th = tb.winfo_reqwidth(), tb.winfo_reqheight()
        tx = max(10, min(vw - tw - 10, x1 - tw))
        ty = y1 + 10 if (y1 + th + 16 < vh) else max(10, y0 - th - 10)
        tb.place(x=tx, y=ty)

    def on_down(e):
        if state["phase"] == "select":
            canvas.delete(tip_bg)
            canvas.delete(tip_txt)
            state["start"] = (e.x, e.y)
        elif state["phase"] == "edit" and state["tool"] in ("rect", "mosaic"):
            x0, y0, x1, y1 = state["sel"]
            if x0 <= e.x <= x1 and y0 <= e.y <= y1:
                state["draw_start"] = (e.x, e.y)

    def on_move(e):
        if state["phase"] == "select" and state["start"]:
            sx, sy = state["start"]
            render_selection(sx, sy, e.x, e.y)
        elif state["phase"] == "edit" and state["draw_start"]:
            x0, y0, x1, y1 = state["sel"]
            cx = max(x0, min(x1, e.x))
            cy = max(y0, min(y1, e.y))
            dx0, dy0 = state["draw_start"]
            if state["temp_shape"]:
                canvas.delete(state["temp_shape"])
            col = "#EF4444" if state["tool"] == "rect" else "#34D399"
            state["temp_shape"] = canvas.create_rectangle(dx0, dy0, cx, cy, outline=col, width=3)

    def on_up(e):
        if state["phase"] == "select" and state["start"]:
            sx, sy = state["start"]
            x0, x1 = max(0, min(sx, e.x)), min(vw, max(sx, e.x))
            y0, y1 = max(0, min(sy, e.y)), min(vh, max(sy, e.y))
            state["start"] = None
            if x1 - x0 < 10 or y1 - y0 < 10:
                return
            state["sel"] = (x0, y0, x1, y1)
            state["crop_img"] = full_img.crop((x0, y0, x1, y1)).copy()
            state["history"] = [state["crop_img"].copy()]
            state["phase"] = "edit"
            root.configure(cursor="arrow")
            render_selection(x0, y0, x1, y1, img_override=state["crop_img"])
            show_toolbar()
        elif state["phase"] == "edit" and state["draw_start"]:
            if state["temp_shape"]:
                canvas.delete(state["temp_shape"])
                state["temp_shape"] = None
            x0, y0, x1, y1 = state["sel"]
            dx0, dy0 = state["draw_start"]
            dx1, dy1 = max(x0, min(x1, e.x)), max(y0, min(y1, e.y))
            state["draw_start"] = None
            # 转换到裁剪图局部坐标
            lx0, ly0 = dx0 - x0, dy0 - y0
            lx1, ly1 = dx1 - x0, dy1 - y0
            if abs(lx1 - lx0) < 4 or abs(ly1 - ly0) < 4:
                return
            img = state["crop_img"].copy()
            if state["tool"] == "rect":
                d = ImageDraw.Draw(img)
                d.rectangle([min(lx0, lx1), min(ly0, ly1), max(lx0, lx1), max(ly0, ly1)], outline=(239, 68, 68), width=4)
            elif state["tool"] == "mosaic":
                _apply_mosaic(img, (lx0, ly0, lx1, ly1), block=12)
            state["crop_img"] = img
            state["history"].append(img.copy())
            render_selection(x0, y0, x1, y1, img_override=state["crop_img"])

    def on_double_click(e):
        if state["phase"] == "edit" and state["crop_img"] is not None:
            copy_image_to_clipboard(state["crop_img"])
            state["result"] = (None, f"已复制截图到剪贴板（{state['crop_img'].width}×{state['crop_img'].height}）")
            root.destroy()

    canvas.bind("<ButtonPress-1>", on_down)
    canvas.bind("<B1-Motion>", on_move)
    canvas.bind("<ButtonRelease-1>", on_up)
    canvas.bind("<Double-Button-1>", on_double_click)
    canvas.bind("<Button-3>", lambda e: root.destroy())
    root.bind("<Escape>", lambda e: root.destroy())

    root.mainloop()

    if state["pin_img"] is not None:
        open_pinned_window(state["pin_img"], *state["pin_pos"])

    return state["result"]
