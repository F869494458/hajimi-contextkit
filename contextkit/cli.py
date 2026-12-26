# -*- coding: utf-8 -*-
"""右键菜单动作分发与多选聚合执行入口。"""

from typing import List, Tuple, Optional

from contextkit.batch_lock import collect_batch_files
from contextkit.config import load_config
from contextkit.toast import show_toast

# 需要多选文件聚合的批量动作
BATCH_ACTIONS = {
    "pdf_merge", "pdf_split", "pdf_to_png", "img_to_pdf",
    "img_compress", "img_to_webp", "img_to_jpg", "img_to_png", "img_strip_exif",
    "vid_compress", "vid_mp3", "vid_gif",
}


def execute_action(action: str, paths: List[str], use_batch_lock: bool = True, notify: bool = True) -> Tuple[Optional[str], str]:
    cfg = load_config()

    if action == "open_gui":
        from contextkit.gui import launch_gui
        launch_gui()
        return None, ""

    if action == "screenshot":
        from contextkit.modules.screenshot_tool import launch_screenshot_overlay
        out_p, msg = launch_screenshot_overlay(cfg.get("screenshot_dir", ""))
        if notify and msg and cfg.get("show_toast", True):
            show_toast("哈基米右键箱 · 截图完成", msg, open_target=out_p)
        return out_p, msg

    if use_batch_lock and action in BATCH_ACTIONS and len(paths) == 1:
        aggregated = collect_batch_files(action, paths)
        if aggregated is None:
            # 本进程为从进程，已将路径交给领队主进程，静默退出
            return None, ""
        paths = aggregated

    try:
        out_target: Optional[str] = None
        msg = ""

        if action == "pdf_merge":
            from contextkit.modules.pdf_tools import merge_pdfs
            out_target, msg = merge_pdfs(paths)
        elif action == "pdf_split":
            from contextkit.modules.pdf_tools import split_pdf
            out_target, msg = split_pdf(paths)
        elif action == "pdf_to_png":
            from contextkit.modules.pdf_tools import pdf_to_images
            out_target, msg = pdf_to_images(paths, dpi=int(cfg.get("pdf_dpi", 180)))
        elif action == "img_to_pdf":
            from contextkit.modules.pdf_tools import images_to_pdf
            out_target, msg = images_to_pdf(paths)

        elif action == "img_compress":
            from contextkit.modules.image_tools import compress_images
            out_target, msg = compress_images(
                paths,
                quality=int(cfg.get("image_quality", 82)),
                max_side=int(cfg.get("image_max_side", 2560)),
            )
        elif action == "img_to_webp":
            from contextkit.modules.image_tools import convert_images
            out_target, msg = convert_images(paths, "webp")
        elif action == "img_to_jpg":
            from contextkit.modules.image_tools import convert_images
            out_target, msg = convert_images(paths, "jpg")
        elif action == "img_to_png":
            from contextkit.modules.image_tools import convert_images
            out_target, msg = convert_images(paths, "png")
        elif action == "img_strip_exif":
            from contextkit.modules.image_tools import strip_exif
            out_target, msg = strip_exif(paths)

        elif action == "vid_compress":
            from contextkit.modules.video_tools import compress_videos
            out_target, msg = compress_videos(
                paths,
                ffmpeg_path=cfg.get("ffmpeg_path", ""),
                crf=int(cfg.get("video_crf", 26)),
                max_height=int(cfg.get("video_max_height", 1080)),
            )
        elif action == "vid_mp3":
            from contextkit.modules.video_tools import extract_audio_mp3
            out_target, msg = extract_audio_mp3(paths, ffmpeg_path=cfg.get("ffmpeg_path", ""))
        elif action == "vid_gif":
            from contextkit.modules.video_tools import video_to_gif
            out_target, msg = video_to_gif(paths, ffmpeg_path=cfg.get("ffmpeg_path", ""))

        elif action == "folder_organize":
            from contextkit.modules.folder_tools import organize_folder
            if not paths:
                raise ValueError("未传入目标文件夹路径。")
            out_target, msg = organize_folder(paths[0])
        elif action == "folder_undo":
            from contextkit.modules.folder_tools import undo_organize_folder
            if not paths:
                raise ValueError("未传入目标文件夹路径。")
            out_target, msg = undo_organize_folder(paths[0])

        elif action == "inspect":
            from contextkit.modules.inspect_tools import show_inspect_dialog
            if not paths:
                raise ValueError("未传入目标文件路径。")
            show_inspect_dialog(paths[0])
            return paths[0], "已打开文件体检报告"

        else:
            raise ValueError(f"未知动作：{action}")

        if notify and msg and cfg.get("show_toast", True):
            show_toast("哈基米右键箱 · 处理完成", msg, open_target=out_target)
        return out_target, msg

    except Exception as e:
        err_msg = str(e)
        if notify:
            show_toast("哈基米右键箱 · 提示", err_msg, is_error=True, duration_ms=6000)
        raise
