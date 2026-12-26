# -*- coding: utf-8 -*-
"""
图片纯本地处理模块（Pillow）
绝不覆盖原文件，零上传，支持：
  - compress_images: 智能无感压缩瘦身（自动适配超大图缩放 + 质量优化）
  - convert_images: 批量互转 PNG / JPG / WebP
  - strip_exif: 一键剥离 EXIF 隐私信息（GPS 定位、相机型号、拍摄时间等）
"""

import os
from typing import List, Tuple
from PIL import Image, ImageOps

from contextkit.config import unique_output_path

IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


def _human_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def _flatten_to_rgb(im: Image.Image) -> Image.Image:
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[3])
        return bg
    return im.convert("RGB")


def compress_images(paths: List[str], quality: int = 82, max_side: int = 2560) -> Tuple[str, str]:
    imgs = [p for p in paths if os.path.isfile(p) and os.path.splitext(p)[1].lower() in IMG_EXTS]
    if not imgs:
        raise ValueError("未找到可压缩的图片文件。")

    before_total = 0
    after_total = 0
    last_out = ""
    for p in imgs:
        before_total += os.path.getsize(p)
        ext = os.path.splitext(p)[1].lower()
        stem = os.path.splitext(p)[0]
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im)
            w, h = im.size
            if max_side > 0 and max(w, h) > max_side:
                ratio = max_side / float(max(w, h))
                im = im.resize((int(w * ratio), int(h * ratio)), Image.LANCZOS)

            if ext == ".png":
                # PNG 若无真实透明通道且体积大，或保留透明通道用 quantize+optimize 瘦身
                has_alpha = im.mode in ("RGBA", "LA") and im.getextrema()[-1][0] < 255
                out_p = unique_output_path(f"{stem}_已压缩.png")
                if has_alpha:
                    im.save(out_p, format="PNG", optimize=True, compress_level=9)
                else:
                    # 保留 PNG 格式的同时用高质量自适应调色板/压缩，或若大于原图则输出 WebP/JPG 备选
                    im.convert("RGB").save(out_p, format="PNG", optimize=True, compress_level=9)
                    if os.path.getsize(out_p) >= os.path.getsize(p) * 0.92:
                        # 无透明通道的超大照片 PNG 转成高质量 JPG 瘦身效果最直观
                        os.remove(out_p)
                        out_p = unique_output_path(f"{stem}_已压缩.jpg")
                        im.convert("RGB").save(out_p, format="JPEG", quality=quality, optimize=True, progressive=True)
            elif ext == ".webp":
                out_p = unique_output_path(f"{stem}_已压缩.webp")
                im.save(out_p, format="WEBP", quality=quality, method=6)
            else:
                out_p = unique_output_path(f"{stem}_已压缩.jpg")
                _flatten_to_rgb(im).save(out_p, format="JPEG", quality=quality, optimize=True, progressive=True)
            after_total += os.path.getsize(out_p)
            last_out = out_p

    saved_pct = max(0.0, (1.0 - after_total / max(1, before_total)) * 100.0)
    return last_out, (
        f"已压缩 {len(imgs)} 张图片：{_human_size(before_total)} → {_human_size(after_total)}（瘦身 {saved_pct:.0f}%）"
    )


def convert_images(paths: List[str], target_fmt: str = "webp", quality: int = 88) -> Tuple[str, str]:
    fmt = target_fmt.lower().strip(".")
    if fmt == "jpeg":
        fmt = "jpg"
    if fmt not in ("png", "jpg", "webp"):
        raise ValueError(f"不支持的目标格式：{target_fmt}")

    imgs = [p for p in paths if os.path.isfile(p) and os.path.splitext(p)[1].lower() in IMG_EXTS]
    if not imgs:
        raise ValueError("未找到可转换格式的图片文件。")

    last_out = ""
    for p in imgs:
        stem = os.path.splitext(p)[0]
        out_p = unique_output_path(f"{stem}.{fmt}")
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im)
            if fmt == "jpg":
                _flatten_to_rgb(im).save(out_p, format="JPEG", quality=quality, optimize=True, progressive=True)
            elif fmt == "png":
                im.save(out_p, format="PNG", optimize=True)
            else:
                im.save(out_p, format="WEBP", quality=quality, method=6)
        last_out = out_p
    return last_out, f"已将 {len(imgs)} 张图片转换为 {fmt.upper()} 格式"


def strip_exif(paths: List[str]) -> Tuple[str, str]:
    """剥离全部 EXIF/GPS/设备隐私元数据，生成干净新文件（保留正确旋转方向）。"""
    imgs = [p for p in paths if os.path.isfile(p) and os.path.splitext(p)[1].lower() in IMG_EXTS]
    if not imgs:
        raise ValueError("未找到可清理隐私信息的图片文件。")

    last_out = ""
    for p in imgs:
        stem, ext = os.path.splitext(p)
        ext_l = ext.lower()
        if ext_l not in (".jpg", ".jpeg", ".png", ".webp"):
            ext_l = ".png"
        out_p = unique_output_path(f"{stem}_已去隐私{ext_l}")
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im)
            clean = Image.new(im.mode, im.size)
            clean.putdata(list(im.getdata()))
            if ext_l in (".jpg", ".jpeg"):
                _flatten_to_rgb(clean).save(out_p, format="JPEG", quality=92, optimize=True)
            elif ext_l == ".webp":
                clean.save(out_p, format="WEBP", quality=92)
            else:
                clean.save(out_p, format="PNG", optimize=True)
        last_out = out_p
    return last_out, f"已彻底清除 {len(imgs)} 张图片的 EXIF 拍摄与定位隐私"
