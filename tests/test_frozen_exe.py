# -*- coding: utf-8 -*-
r"""
对最终打包产物 dist\HajimiContextKit\HajimiContextKit.exe 进行真机全链路端到端实测！
专门验证 PyInstaller 冻结环境下：pypdfium2 动态库加载、多选并发聚合锁、音视频/图片/PDF/文件夹撤销全部无报错。
"""

import os
import shutil
import subprocess
import sys
import tempfile
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from contextkit.config import detect_ffmpeg, load_config

EXE = os.path.join(ROOT, "dist", "HajimiContextKit", "HajimiContextKit.exe")
FFMPEG = load_config().get("ffmpeg_path") or detect_ffmpeg()


def run_exe(*args):
    res = subprocess.run([EXE, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    if res.returncode != 0:
        raise RuntimeError(
            f"EXE 执行失败 ({args}) code={res.returncode}\nSTDOUT: {res.stdout.decode('utf-8', 'replace')}\nSTDERR: {res.stderr.decode('utf-8', 'replace')}"
        )


def main():
    assert os.path.isfile(EXE), f"找不到打包产物: {EXE}"
    tmp = tempfile.mkdtemp(prefix="hajimi_exe_qa_")
    try:
        # 1. 生成 2 张测试图（含假 EXIF）
        p1 = os.path.join(tmp, "a_01.jpg")
        p2 = os.path.join(tmp, "a_02.png")
        im1 = Image.new("RGB", (900, 600), (45, 95, 225))
        ImageDraw.Draw(im1).ellipse([200, 100, 700, 500], fill=(248, 250, 252))
        ex = im1.getexif()
        ex[271] = "PrivateCamera"
        im1.save(p1, format="JPEG", quality=95, exif=ex)
        Image.new("RGBA", (640, 480), (16, 185, 129, 255)).save(p2, format="PNG")

        # 2. EXE 图片处理：压瘦、转 WebP、清 EXIF
        run_exe("--action", "img_compress", "--no-batch", "--no-toast", p1, p2)
        assert any("_已压缩" in f for f in os.listdir(tmp)), "EXE 图片压缩未生成文件"
        run_exe("--action", "img_to_webp", "--no-batch", "--no-toast", p1)
        assert os.path.isfile(os.path.join(tmp, "a_01.webp")), "EXE 转 WebP 失败"
        run_exe("--action", "img_strip_exif", "--no-batch", "--no-toast", p1)
        clean_f = [os.path.join(tmp, f) for f in os.listdir(tmp) if "_已去隐私" in f][0]
        with Image.open(clean_f) as cim:
            assert len(cim.getexif()) == 0, "EXE 去 EXIF 不彻底"
        print("[EXE PASS] 图片压缩 / 转 WebP / 彻底清除 EXIF")

        # 3. EXE PDF 处理：图合 PDF -> 拆分 -> 模拟 2 进程并发右键合并 -> pypdfium2 转 PNG
        run_exe("--action", "img_to_pdf", "--no-batch", "--no-toast", p1, p2)
        pdf1 = [os.path.join(tmp, f) for f in os.listdir(tmp) if f.endswith(".pdf")][0]
        run_exe("--action", "pdf_split", "--no-batch", "--no-toast", pdf1)
        sp_dir = [os.path.join(tmp, f) for f in os.listdir(tmp) if f.endswith("_拆分页面")][0]
        sp_pdfs = sorted(os.path.join(sp_dir, f) for f in os.listdir(sp_dir) if f.endswith(".pdf"))
        assert len(sp_pdfs) == 2

        # 关键测试：真实并发启动 2 个 EXE 实例触发多选聚合锁合并 PDF！
        procs = [subprocess.Popen([EXE, "--action", "pdf_merge", "--no-toast", sp]) for sp in sp_pdfs]
        for pr in procs:
            assert pr.wait(timeout=30) == 0
        merged_list = [os.path.join(sp_dir, f) for f in os.listdir(sp_dir) if "_合并2个.pdf" in f]
        assert len(merged_list) == 1, f"并发合并数量异常: {merged_list}"

        # 关键测试：验证冻结 EXE 内 pypdfium2 原生 DLL 正常渲染高清 PNG！
        run_exe("--action", "pdf_to_png", "--no-batch", "--no-toast", merged_list[0])
        png_dir = [os.path.join(sp_dir, f) for f in os.listdir(sp_dir) if f.endswith("_高清图片")][0]
        pngs = [f for f in os.listdir(png_dir) if f.endswith(".png")]
        assert len(pngs) == 2, f"PDF 转 PNG 页数异常: {pngs}"
        print("[EXE PASS] 图合 PDF / 拆页 / 真实并发 EXE 聚合合并 / PDFium 高清转 PNG")

        # 4. EXE 视频处理：瘦身、抽 MP3、竖屏轻量 GIF
        test_mp4 = os.path.join(tmp, "v_vert.mp4")
        subprocess.run(
            [
                FFMPEG, "-y",
                "-f", "lavfi", "-i", "testsrc=duration=2:size=360x640:rate=24",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                test_mp4,
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        run_exe("--action", "vid_compress", "--no-batch", "--no-toast", test_mp4)
        run_exe("--action", "vid_mp3", "--no-batch", "--no-toast", test_mp4)
        run_exe("--action", "vid_gif", "--no-batch", "--no-toast", test_mp4)
        assert os.path.isfile(os.path.join(tmp, "v_vert_已瘦身.mp4"))
        assert os.path.isfile(os.path.join(tmp, "v_vert_音频.mp3"))
        gif_p = os.path.join(tmp, "v_vert.gif")
        assert os.path.isfile(gif_p)
        with Image.open(gif_p) as gim:
            assert max(gim.size) <= 480, f"竖屏 GIF 长边超限: {gim.size}"
        print(f"[EXE PASS] 视频瘦身 / 抽 MP3 / 竖屏自适应 GIF ({os.path.getsize(gif_p)//1024} KB)")

        # 5. EXE 文件夹归类与一键撤销
        messy = os.path.join(tmp, "messy")
        os.makedirs(messy)
        for fn in ("1.png", "2.pdf", "3.zip", "4.py"):
            open(os.path.join(messy, fn), "w", encoding="utf-8").write("x")
        run_exe("--action", "folder_organize", "--no-toast", messy)
        assert os.path.isfile(os.path.join(messy, "01_图片", "1.png"))
        run_exe("--action", "folder_undo", "--no-toast", messy)
        for fn in ("1.png", "2.pdf", "3.zip", "4.py"):
            assert os.path.isfile(os.path.join(messy, fn))
        assert not os.path.exists(os.path.join(messy, "01_图片"))
        print("[EXE PASS] 文件夹智能归类 + 一键原样撤销恢复")

        print("\n=== FROZEN EXE FULL QA PASSED 100% ===")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
