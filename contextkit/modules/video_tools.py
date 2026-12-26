# -*- coding: utf-8 -*-
"""
视频纯本地处理模块（调用用户本机 FFmpeg，绝不强制捆绑，仅勾选本模块时使用）
支持：
  - compress_videos: 一键瘦身 MP4（H.264 兼容性最佳，适配微信/QQ直接发送）
  - extract_audio_mp3: 一键提取纯音频 MP3
  - video_to_gif: 一键转高清调色板轻量 GIF（自动限宽 640px、12fps，体积小不糊）
"""

import os
import subprocess
from typing import List, Tuple

from contextkit.config import detect_ffmpeg, unique_output_path

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".m4v", ".wmv"}

CREATE_NO_WINDOW = 0x08000000


def _ensure_ffmpeg(ffmpeg_path: str = "") -> str:
    ff = detect_ffmpeg(ffmpeg_path)
    if not ff:
        raise RuntimeError(
            "未检测到本机 FFmpeg。请先在「哈基米右键箱」管理界面指定 ffmpeg.exe 路径，"
            "或取消勾选视频模块（其余模块完全不需要 FFmpeg）。"
        )
    return ff


def _human_mb(b: int) -> str:
    return f"{b / (1024 * 1024):.1f} MB"


def _run_ffmpeg(cmd: List[str]):
    res = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=CREATE_NO_WINDOW,
    )
    if res.returncode != 0:
        err = res.stderr.decode("utf-8", errors="replace")[-500:]
        raise RuntimeError(f"FFmpeg 执行失败：{err}")


def compress_videos(paths: List[str], ffmpeg_path: str = "", crf: int = 26, max_height: int = 1080) -> Tuple[str, str]:
    ff = _ensure_ffmpeg(ffmpeg_path)
    vids = [p for p in paths if os.path.isfile(p) and os.path.splitext(p)[1].lower() in VIDEO_EXTS]
    if not vids:
        raise ValueError("未找到可瘦身的视频文件。")

    before_total = 0
    after_total = 0
    last_out = ""
    for p in vids:
        before_total += os.path.getsize(p)
        stem = os.path.splitext(p)[0]
        out_p = unique_output_path(f"{stem}_已瘦身.mp4")
        vf = f"scale=-2:'min({max_height},ih)'"
        cmd = [
            ff, "-y", "-i", p,
            "-vf", vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            out_p,
        ]
        _run_ffmpeg(cmd)
        after_total += os.path.getsize(out_p)
        last_out = out_p

    saved_pct = max(0.0, (1.0 - after_total / max(1, before_total)) * 100.0)
    return last_out, f"已瘦身 {len(vids)} 个视频：{_human_mb(before_total)} → {_human_mb(after_total)}（减少 {saved_pct:.0f}%）"


def extract_audio_mp3(paths: List[str], ffmpeg_path: str = "") -> Tuple[str, str]:
    ff = _ensure_ffmpeg(ffmpeg_path)
    vids = [p for p in paths if os.path.isfile(p) and os.path.splitext(p)[1].lower() in VIDEO_EXTS]
    if not vids:
        raise ValueError("未找到可提取音频的视频文件。")

    last_out = ""
    for p in vids:
        stem = os.path.splitext(p)[0]
        out_p = unique_output_path(f"{stem}_音频.mp3")
        cmd = [
            ff, "-y", "-i", p,
            "-vn", "-c:a", "libmp3lame", "-b:a", "192k",
            out_p,
        ]
        _run_ffmpeg(cmd)
        last_out = out_p
    return last_out, f"已从 {len(vids)} 个视频提取 MP3 纯音频"


def _encode_gif_pass(ff: str, src: str, dst: str, max_sec: int, fps: int, max_side: int, max_colors: int):
    # 按长边自适应缩放：横屏限宽、竖屏限高，避免 9:16 竖屏变成 640x1138 超大尺寸！
    scale_expr = (
        f"scale='if(gte(iw,ih),min({max_side},iw),-2)':'if(gte(iw,ih),-2,min({max_side},ih))':flags=lanczos"
    )
    flt = (
        f"fps={fps},{scale_expr},"
        f"split[s0][s1];[s0]palettegen=max_colors={max_colors}:stats_mode=diff[p];"
        "[s1][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle"
    )
    cmd = [
        ff, "-y", "-t", str(max_sec), "-i", src,
        "-vf", flt,
        "-loop", "0",
        dst,
    ]
    _run_ffmpeg(cmd)


def video_to_gif(paths: List[str], ffmpeg_path: str = "", max_sec: int = 15, fps: int = 10, max_side: int = 480, target_max_mb: float = 8.0) -> Tuple[str, str]:
    ff = _ensure_ffmpeg(ffmpeg_path)
    vids = [p for p in paths if os.path.isfile(p) and os.path.splitext(p)[1].lower() in VIDEO_EXTS]
    if not vids:
        raise ValueError("未找到可转 GIF 的视频文件。")

    last_out = ""
    total_bytes = 0
    for p in vids:
        stem = os.path.splitext(p)[0]
        out_p = unique_output_path(f"{stem}.gif")
        _encode_gif_pass(ff, p, out_p, max_sec=max_sec, fps=fps, max_side=max_side, max_colors=96)
        # 若仍超过目标体积（如高动态长片段），自动降一档规格再压一次，保证轻量可发微信/网页
        if target_max_mb > 0 and os.path.getsize(out_p) > target_max_mb * 1024 * 1024:
            _encode_gif_pass(ff, p, out_p, max_sec=max_sec, fps=max(8, fps - 2), max_side=min(360, max_side), max_colors=64)
        total_bytes += os.path.getsize(out_p)
        last_out = out_p
    return last_out, f"已生成 {len(vids)} 个轻量 GIF（共 {_human_mb(total_bytes)}，长边≤{max_side}px）"
