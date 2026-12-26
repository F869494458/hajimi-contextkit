# -*- coding: utf-8 -*-
r"""
Windows 右键二级折叠子菜单注册与无痕卸载管理器（仅写入 HKCU，无需管理员权限！）
设计原则：
  1. 所有功能统一收纳进单个二级折叠菜单「哈基米右键箱 ▶」，绝不污染右键菜单；
  2. 按文件扩展名精准挂载（PDF 文件只显示 PDF 命令、图片只显示图片命令、视频只显示视频命令），干净利落；
  3. 仅写入用户勾选的模块，并在 %APPDATA%\HajimiContextKit\installed_keys.json 记录所有写入项，
     支持一键彻底卸载、零注册表残留！
"""

import json
import os
import sys
import winreg
from typing import Dict, List, Tuple
from PIL import Image, ImageDraw

from contextkit.config import get_app_data_dir, get_project_root, get_pythonw_executable

ROOT_KEY_NAME = "HajimiContextKit"
KEY_PDF = "HajimiContextKit_PDF"
KEY_IMAGE = "HajimiContextKit_Image"
KEY_VIDEO = "HajimiContextKit_Video"
KEY_INSPECT = "HajimiContextKit_Inspect"
KEY_DIR = "HajimiContextKit_Dir"
KEY_BG = "HajimiContextKit_Bg"
KEY_DESK = "HajimiContextKit_Desk"
ALL_KEY_NAMES = (ROOT_KEY_NAME, KEY_PDF, KEY_IMAGE, KEY_VIDEO, KEY_INSPECT, KEY_DIR, KEY_BG, KEY_DESK)

MANIFEST_PATH = os.path.join(get_app_data_dir(), "installed_keys.json")

IMAGE_EXTS = [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".jfif", ".tif", ".tiff"]
VIDEO_EXTS = [".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".m4v"]


def ensure_app_icon(force: bool = False) -> str:
    """
    生成高清超采样抗锯齿星芒图标（512x512 渲染后 LANCZOS 下采样写入 16~256 全尺寸 .ico），
    同时输出 256px PNG 供窗口 iconphoto 使用，在高 DPI 任务栏上清晰锐利不发糊。
    """
    ico_path = os.path.join(get_app_data_dir(), "hajimi_contextkit_hd.ico")
    png_path = os.path.join(get_app_data_dir(), "hajimi_contextkit_hd.png")
    if not force and os.path.isfile(ico_path) and os.path.isfile(png_path):
        return ico_path

    S = 512
    # 纯 Pillow 绘制现代蓝紫粉轻渐变底色（零 NumPy 依赖，便携版打包更轻巧）
    base = Image.new("RGBA", (S, S))
    px_data = []
    inv = 1.0 / (S - 1)
    for y in range(S):
        ny = y * inv
        dy2 = ((ny - 0.18) ** 2) / 0.14
        for x in range(S):
            nx = x * inv
            hl = 42.0 * (2.718281828 ** (-(((nx - 0.24) ** 2) / 0.16 + dy2)))
            r = int(min(255, max(0, 45.0 + 95.0 * nx + 68.0 * (nx * ny) + hl)))
            g = int(min(255, max(0, 86.0 - 18.0 * nx + 16.0 * (1.0 - ny) + hl * 0.9)))
            b = int(min(255, max(0, 238.0 - 18.0 * nx + 12.0 * ny + hl * 0.7)))
            px_data.append((r, g, b, 255))
    base.putdata(px_data)

    # 4 倍超采样圆角矩形遮罩，消除任何锯齿
    M = S * 2
    mask_hi = Image.new("L", (M, M), 0)
    md = ImageDraw.Draw(mask_hi)
    pad = int(M * 0.055)
    md.rounded_rectangle([pad, pad, M - pad, M - pad], radius=int(M * 0.23), fill=255)
    mask = mask_hi.resize((S, S), Image.LANCZOS)

    # 4 倍超采样绘制平滑星芒（双贝塞尔感内凹四角星 + 右上角小副星）
    star_hi = Image.new("RGBA", (M, M), (0, 0, 0, 0))
    sd = ImageDraw.Draw(star_hi)
    cx, cy = M * 0.48, M * 0.51
    outer = M * 0.30
    inner = M * 0.085
    # 用平滑高密度曲线点构建柔和优雅的四芒星轮廓
    pts = []
    steps = 16
    corners = [
        (cx, cy - outer),
        (cx + inner, cy - inner),
        (cx + outer, cy),
        (cx + inner, cy + inner),
        (cx, cy + outer),
        (cx - inner, cy + inner),
        (cx - outer, cy),
        (cx - inner, cy - inner),
    ]
    for i in range(4):
        p0 = corners[i * 2]
        pc = corners[i * 2 + 1]
        p2 = corners[((i + 1) * 2) % 8]
        for s in range(steps):
            t = s / float(steps)
            mt = 1.0 - t
            px = mt * mt * p0[0] + 2 * mt * t * pc[0] + t * t * p2[0]
            py = mt * mt * p0[1] + 2 * mt * t * pc[1] + t * t * p2[1]
            pts.append((px, py))
    sd.polygon(pts, fill=(255, 255, 255, 255))

    # 右上角点缀一枚小星芒增加精致层次
    scx, scy = M * 0.74, M * 0.27
    so, si = M * 0.09, M * 0.028
    s_pts = [
        (scx, scy - so), (scx + si, scy - si), (scx + so, scy), (scx + si, scy + si),
        (scx, scy + so), (scx - si, scy + si), (scx - so, scy), (scx - si, scy - si),
    ]
    sd.polygon(s_pts, fill=(224, 242, 254, 245))

    # 细腻内描边增加质感
    sd.rounded_rectangle([pad + 4, pad + 4, M - pad - 4, M - pad - 4], radius=int(M * 0.225), outline=(255, 255, 255, 68), width=8)
    star_layer = star_hi.resize((S, S), Image.LANCZOS)

    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(base, (0, 0), mask)
    out.alpha_composite(star_layer)

    out.resize((256, 256), Image.LANCZOS).save(png_path, format="PNG")
    out.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return ico_path


def get_app_icon_png() -> str:
    ensure_app_icon()
    return os.path.join(get_app_data_dir(), "hajimi_contextkit_hd.png")


def _build_command(action: str, arg_placeholder: str = "%1") -> str:
    exe = get_pythonw_executable()
    if getattr(sys, "frozen", False):
        base = f'"{exe}" --action {action}'
    else:
        app_py = os.path.join(get_project_root(), "app.py")
        base = f'"{exe}" "{app_py}" --action {action}'
    if arg_placeholder:
        return f'{base} -- "{arg_placeholder}"'
    return base


def _delete_tree_hkcu(subkey_path: str) -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey_path, 0, winreg.KEY_ALL_ACCESS) as key:
            while True:
                try:
                    child = winreg.EnumKey(key, 0)
                    _delete_tree_hkcu(f"{subkey_path}\\{child}")
                except OSError:
                    break
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, subkey_path)
    except FileNotFoundError:
        pass
    except OSError:
        pass


def _write_cascading_menu(
    base_shell_path: str,
    key_name: str,
    menu_title: str,
    icon_path: str,
    items: List[Tuple],
    recorded_roots: List[str],
    applies_to: str = "",
) -> None:
    r"""
    写入一个标准 Windows Explorer 二级折叠菜单（使用各类型独立 key_name 彻底避免与 *\shell 同名覆盖冲突）：
      HKCU\<base_shell_path>\<key_name>  (MUIVerb, SubCommands="", Icon, 可选 AppliesTo)
        \shell\<item_id>                 (MUIVerb, 可选 CommandFlags=0x20 上方分隔线)
          \command                       ((Default) = cmd)
    items 元素格式：(item_id, label, cmd_str) 或 (item_id, label, cmd_str, separator_before: bool)
    """
    if not items:
        return
    root_path = f"{base_shell_path}\\{key_name}"
    recorded_roots.append(root_path)

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, root_path) as rk:
        winreg.SetValueEx(rk, "MUIVerb", 0, winreg.REG_SZ, menu_title)
        winreg.SetValueEx(rk, "SubCommands", 0, winreg.REG_SZ, "")
        if icon_path:
            winreg.SetValueEx(rk, "Icon", 0, winreg.REG_SZ, icon_path)
        if applies_to:
            winreg.SetValueEx(rk, "AppliesTo", 0, winreg.REG_SZ, applies_to)

    for entry in items:
        item_id, label, cmd_str = entry[0], entry[1], entry[2]
        sep_before = bool(entry[3]) if len(entry) >= 4 else False
        item_path = f"{root_path}\\shell\\{item_id}"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, item_path) as ik:
            winreg.SetValueEx(ik, "MUIVerb", 0, winreg.REG_SZ, label)
            if sep_before:
                # ECF_SEPARATORBEFORE (0x20)：在此子项上方画一条优雅分隔线
                winreg.SetValueEx(ik, "CommandFlags", 0, winreg.REG_DWORD, 0x20)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{item_path}\\command") as ck:
            winreg.SetValueEx(ck, "", 0, winreg.REG_SZ, cmd_str)


def uninstall_context_menus() -> int:
    """彻底清理全部由哈基米右键箱注册的 HKCU 右键项（兼容 v1.0.0 旧键名），返回清理数量。"""
    targets = set()
    if os.path.isfile(MANIFEST_PATH):
        try:
            with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                targets.update(data)
        except Exception:
            pass

    known_bases = [
        r"Software\Classes\*\shell",
        r"Software\Classes\Directory\shell",
        r"Software\Classes\Directory\Background\shell",
        r"Software\Classes\DesktopBackground\shell",
        r"Software\Classes\SystemFileAssociations\.pdf\shell",
        r"Software\Classes\SystemFileAssociations\image\shell",
    ]
    for ext in IMAGE_EXTS + VIDEO_EXTS:
        known_bases.append(rf"Software\Classes\SystemFileAssociations\{ext}\shell")
    for b in known_bases:
        for kn in ALL_KEY_NAMES:
            targets.add(f"{b}\\{kn}")

    removed = 0
    for path in sorted(targets):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path):
                exists = True
        except OSError:
            exists = False
        if exists:
            _delete_tree_hkcu(path)
            removed += 1

    if os.path.isfile(MANIFEST_PATH):
        try:
            os.remove(MANIFEST_PATH)
        except OSError:
            pass
    return removed


def apply_context_menus(cfg: Dict) -> int:
    r"""
    根据用户自选模块配置重新生成 HKCU 右键二级折叠菜单，返回注册的宿主数。
    统一保证任意位置（图片/PDF/视频/其他文件/文件夹/桌面空白处）永远只显示 1 个「哈基米右键箱 ▶」：
      - 若勾选了文件体检，自动并入 PDF/图片/视频 菜单底部（带分隔线），同时对 *\shell 用 AppliesTo
        排除已挂载专属菜单的后缀，彻底告别“两个菜单”重复观感；
      - 桌面空白处本身继承 Directory\Background，仅注册 Directory\Background，避免桌面出现双菜单。
    """
    uninstall_context_menus()

    mods = cfg.get("modules", {})
    menu_title = cfg.get("menu_name") or "哈基米右键箱"
    icon_path = ensure_app_icon()
    recorded: List[str] = []
    specialized_exts: List[str] = []
    inspect_on = bool(mods.get("inspect"))

    # 1. PDF 文件专属菜单（并入文件体检，单菜单收纳）
    if mods.get("pdf"):
        pdf_items: List[Tuple] = [
            ("01_pdf_merge", "合并选中的 PDF", _build_command("pdf_merge")),
            ("02_pdf_split", "按页拆分 PDF", _build_command("pdf_split")),
            ("03_pdf_to_png", "PDF 高清转 PNG 图片", _build_command("pdf_to_png")),
        ]
        if inspect_on:
            pdf_items.append(("90_inspect", "数字签名核验与哈希体检", _build_command("inspect"), True))
        _write_cascading_menu(
            r"Software\Classes\SystemFileAssociations\.pdf\shell",
            KEY_PDF, menu_title, icon_path, pdf_items, recorded
        )
        specialized_exts.append(".pdf")

    # 2. 图片文件专属菜单（压缩/格式转换/去EXIF/合PDF + 文件体检，单菜单收纳）
    if mods.get("image") or mods.get("pdf"):
        img_items: List[Tuple] = []
        if mods.get("image"):
            img_items.extend([
                ("01_img_compress", "图片一键压缩瘦身", _build_command("img_compress")),
                ("02_img_to_webp", "格式转换 → WebP（极小体积）", _build_command("img_to_webp")),
                ("03_img_to_jpg", "格式转换 → JPG", _build_command("img_to_jpg")),
                ("04_img_to_png", "格式转换 → PNG", _build_command("img_to_png")),
                ("05_img_strip_exif", "清除 EXIF 拍照与定位隐私", _build_command("img_strip_exif")),
            ])
        if mods.get("pdf"):
            img_items.append(("06_img_to_pdf", "选中图片合并为 PDF", _build_command("img_to_pdf")))
        if inspect_on:
            img_items.append(("90_inspect", "数字签名核验与哈希体检", _build_command("inspect"), True))
        for ext in IMAGE_EXTS:
            _write_cascading_menu(
                rf"Software\Classes\SystemFileAssociations\{ext}\shell",
                KEY_IMAGE, menu_title, icon_path, img_items, recorded
            )
            specialized_exts.append(ext)

    # 3. 视频文件专属菜单（瘦身/抽音频/转GIF + 文件体检，单菜单收纳）
    if mods.get("video"):
        vid_items: List[Tuple] = [
            ("01_vid_compress", "视频一键瘦身（适配微信/QQ）", _build_command("vid_compress")),
            ("02_vid_mp3", "提取纯音频 MP3", _build_command("vid_mp3")),
            ("03_vid_gif", "转换为轻量 GIF（长边自适应）", _build_command("vid_gif")),
        ]
        if inspect_on:
            vid_items.append(("90_inspect", "数字签名核验与哈希体检", _build_command("inspect"), True))
        for ext in VIDEO_EXTS:
            _write_cascading_menu(
                rf"Software\Classes\SystemFileAssociations\{ext}\shell",
                KEY_VIDEO, menu_title, icon_path, vid_items, recorded
            )
            specialized_exts.append(ext)

    # 4. 其余所有文件（.exe/.zip/.docx/.txt 等）的通用文件体检，通过 AppliesTo 精准排除已注册专属菜单的扩展名
    if inspect_on:
        inspect_items: List[Tuple] = [
            ("01_inspect", "数字签名核验与哈希体检", _build_command("inspect")),
        ]
        applies_to = " AND ".join(f'NOT System.FileExtension:="{ext}"' for ext in specialized_exts)
        _write_cascading_menu(
            r"Software\Classes\*\shell",
            KEY_INSPECT, menu_title, icon_path, inspect_items, recorded,
            applies_to=applies_to,
        )

    # 5. 文件夹右键（智能归类 + 一键撤销）
    if mods.get("folder"):
        dir_items: List[Tuple] = [
            ("01_folder_organize", "一键按类型智能归类", _build_command("folder_organize")),
            ("02_folder_undo", "撤销上次智能归类（原样恢复）", _build_command("folder_undo")),
        ]
        _write_cascading_menu(
            r"Software\Classes\Directory\shell",
            KEY_DIR, menu_title, icon_path, dir_items, recorded
        )

    # 6. 文件夹与桌面空白处右键（Windows 桌面天然继承 Directory\Background，无需再写 DesktopBackground，杜绝桌面双菜单）
    bg_items: List[Tuple] = []
    if mods.get("screenshot"):
        bg_items.append(("01_screenshot", "区域截图（打码 / 贴图置顶）", _build_command("screenshot", "")))
    if mods.get("folder"):
        bg_items.append(("02_folder_organize", "一键整理当前文件夹", _build_command("folder_organize", "%V")))
        bg_items.append(("03_folder_undo", "撤销上次整理", _build_command("folder_undo", "%V")))
    bg_items.append(("99_open_gui", "打开哈基米右键箱主控台", _build_command("open_gui", ""), True))

    _write_cascading_menu(
        r"Software\Classes\Directory\Background\shell",
        KEY_BG, menu_title, icon_path, bg_items, recorded
    )

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(recorded, f, ensure_ascii=False, indent=2)
    return len(recorded)


def is_registered() -> bool:
    return os.path.isfile(MANIFEST_PATH)
