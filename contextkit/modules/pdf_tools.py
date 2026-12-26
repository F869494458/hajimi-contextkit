# -*- coding: utf-8 -*-
"""
PDF 纯本地处理模块（pypdf + pypdfium2 + Pillow）
协议友好（BSD / Apache-2.0 / HPND），零云端上传，绝不覆盖原文件。
支持：
  - merge_pdfs: 多选 PDF 一键合并
  - split_pdf: 单 PDF 按页拆分到独立文件夹
  - pdf_to_images: 使用 Chrome 同款 PDFium 内核高清转 PNG
  - images_to_pdf: 多选图片一键合成一个 PDF
"""

import os
from typing import List, Tuple
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter

from contextkit.config import unique_dir_path, unique_output_path

IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


def merge_pdfs(paths: List[str]) -> Tuple[str, str]:
    pdfs = [p for p in paths if os.path.isfile(p) and p.lower().endswith(".pdf")]
    if len(pdfs) < 2:
        raise ValueError("合并 PDF 需要至少选中 2 个 PDF 文件。")
    out_dir = os.path.dirname(pdfs[0])
    base = os.path.splitext(os.path.basename(pdfs[0]))[0]
    out_path = unique_output_path(os.path.join(out_dir, f"{base}_合并{len(pdfs)}个.pdf"))

    writer = PdfWriter()
    total_pages = 0
    for p in pdfs:
        reader = PdfReader(p)
        for page in reader.pages:
            writer.add_page(page)
            total_pages += 1
    with open(out_path, "wb") as f:
        writer.write(f)
    return out_path, f"已合并 {len(pdfs)} 个 PDF（共 {total_pages} 页）"


def split_pdf(paths: List[str]) -> Tuple[str, str]:
    pdfs = [p for p in paths if os.path.isfile(p) and p.lower().endswith(".pdf")]
    if not pdfs:
        raise ValueError("未找到可拆分的 PDF 文件。")

    last_dir = ""
    total_files = 0
    for p in pdfs:
        reader = PdfReader(p)
        n = len(reader.pages)
        stem = os.path.splitext(os.path.basename(p))[0]
        out_dir = unique_dir_path(os.path.join(os.path.dirname(p), f"{stem}_拆分页面"))
        os.makedirs(out_dir, exist_ok=True)
        digits = max(2, len(str(n)))
        for idx, page in enumerate(reader.pages, start=1):
            w = PdfWriter()
            w.add_page(page)
            page_path = os.path.join(out_dir, f"{stem}_P{idx:0{digits}d}.pdf")
            with open(page_path, "wb") as f:
                w.write(f)
            total_files += 1
        last_dir = out_dir
    return last_dir, f"已拆分 {len(pdfs)} 个 PDF，共输出 {total_files} 个单页文件"


def pdf_to_images(paths: List[str], dpi: int = 180) -> Tuple[str, str]:
    import pypdfium2 as pdfium

    pdfs = [p for p in paths if os.path.isfile(p) and p.lower().endswith(".pdf")]
    if not pdfs:
        raise ValueError("未找到可转图片的 PDF 文件。")

    scale = max(1.0, float(dpi) / 72.0)
    last_dir = ""
    total_imgs = 0
    for p in pdfs:
        stem = os.path.splitext(os.path.basename(p))[0]
        out_dir = unique_dir_path(os.path.join(os.path.dirname(p), f"{stem}_高清图片"))
        os.makedirs(out_dir, exist_ok=True)
        doc = pdfium.PdfDocument(p)
        try:
            n = len(doc)
            digits = max(2, len(str(n)))
            for idx in range(n):
                page = doc[idx]
                bitmap = page.render(scale=scale)
                pil_img = bitmap.to_pil()
                img_path = os.path.join(out_dir, f"{stem}_P{idx + 1:0{digits}d}.png")
                pil_img.save(img_path, format="PNG", optimize=True)
                total_imgs += 1
                page.close()
        finally:
            doc.close()
        last_dir = out_dir
    return last_dir, f"已转换 {len(pdfs)} 个 PDF，共导出 {total_imgs} 张 {dpi} DPI 高清 PNG"


def images_to_pdf(paths: List[str]) -> Tuple[str, str]:
    imgs = [p for p in paths if os.path.isfile(p) and os.path.splitext(p)[1].lower() in IMG_EXTS]
    if not imgs:
        raise ValueError("未找到可合成 PDF 的图片文件。")

    out_dir = os.path.dirname(imgs[0])
    stem = os.path.splitext(os.path.basename(imgs[0]))[0]
    out_path = unique_output_path(os.path.join(out_dir, f"{stem}_合集{len(imgs)}图.pdf"))

    rgb_pages = []
    for p in imgs:
        with Image.open(p) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", im.size, (255, 255, 255))
                if im.mode == "P":
                    im = im.convert("RGBA")
                alpha = im.split()[-1] if im.mode in ("RGBA", "LA") else None
                bg.paste(im.convert("RGB"), mask=alpha)
                rgb_pages.append(bg)
            else:
                rgb_pages.append(im.convert("RGB").copy())

    first, rest = rgb_pages[0], rgb_pages[1:]
    first.save(out_path, format="PDF", save_all=True, append_images=rest, resolution=150.0)
    return out_path, f"已将 {len(rgb_pages)} 张图片合成为 1 个 PDF"
