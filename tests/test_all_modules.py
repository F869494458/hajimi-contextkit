# -*- coding: utf-8 -*-
"""哈基米右键箱全模块端到端自动化测试（纯临时目录执行，零系统残留）。"""

import os
import shutil
import subprocess
import sys
import tempfile
import winreg
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from contextkit.config import detect_ffmpeg, load_config
from contextkit.modules.folder_tools import organize_folder, undo_organize_folder
from contextkit.modules.image_tools import compress_images, convert_images, strip_exif
from contextkit.modules.inspect_tools import inspect_file_info
from contextkit.modules.pdf_tools import images_to_pdf, merge_pdfs, pdf_to_images, split_pdf
from contextkit.modules.screenshot_tool import _apply_mosaic, copy_image_to_clipboard
from contextkit.modules.video_tools import compress_videos, extract_audio_mp3, video_to_gif
from contextkit.registry import apply_context_menus, ensure_app_icon, is_registered, uninstall_context_menus


def run_all_tests():
    tmp = tempfile.mkdtemp(prefix="hajimi_ctx_test_")
    try:
        # 1. 准备测试图片（带模拟 EXIF）
        p1 = os.path.join(tmp, "pic_01.jpg")
        p2 = os.path.join(tmp, "pic_02.png")
        im1 = Image.new("RGB", (800, 600), (60, 120, 220))
        ImageDraw.Draw(im1).rectangle([100, 100, 700, 500], fill=(240, 245, 255))
        exif = im1.getexif()
        exif[271] = "TestCameraBrand"
        exif[272] = "SecretPhoneModel"
        im1.save(p1, format="JPEG", quality=95, exif=exif)

        im2 = Image.new("RGBA", (640, 480), (16, 185, 129, 255))
        im2.save(p2, format="PNG")

        # 2. 图片模块测试：压缩、格式互转、清除 EXIF
        out_c, msg_c = compress_images([p1, p2])
        assert os.path.isfile(out_c), "压缩输出缺失"
        print("[PASS] 图片压缩:", msg_c)

        out_w, msg_w = convert_images([p1], "webp")
        assert out_w.endswith(".webp") and os.path.isfile(out_w)
        print("[PASS] 图片转 WebP:", msg_w)

        out_ex, msg_ex = strip_exif([p1])
        with Image.open(out_ex) as clean_im:
            assert len(clean_im.getexif()) == 0, "EXIF 未彻底清空！"
        print("[PASS] 清除 EXIF 隐私:", msg_ex)

        # 3. PDF 模块测试：多图合 PDF -> 拆分 -> 合并 -> pypdfium2 高清转 PNG
        pdf_all, msg_i2p = images_to_pdf([p1, p2])
        assert os.path.isfile(pdf_all)
        print("[PASS] 图片合成 PDF:", msg_i2p)

        split_dir, msg_sp = split_pdf([pdf_all])
        split_pdfs = sorted(
            os.path.join(split_dir, x) for x in os.listdir(split_dir) if x.endswith(".pdf")
        )
        assert len(split_pdfs) == 2, f"期望 2 个单页 PDF，实际 {len(split_pdfs)}"
        print("[PASS] PDF 按页拆分:", msg_sp)

        merged_pdf, msg_mg = merge_pdfs(split_pdfs)
        assert os.path.isfile(merged_pdf)
        print("[PASS] 多选 PDF 合并:", msg_mg)

        png_dir, msg_p2i = pdf_to_images([merged_pdf], dpi=150)
        pngs = [x for x in os.listdir(png_dir) if x.endswith(".png")]
        assert len(pngs) == 2, f"期望 2 张高清 PNG，实际 {len(pngs)}"
        print("[PASS] PDF 高清转 PNG (pypdfium2):", msg_p2i)

        # 4. 视频模块测试（使用本机 FFmpeg 生成 2 秒测试片并测试瘦身/抽音频/转GIF）
        ff = detect_ffmpeg()
        assert ff, "未检测到本机 FFmpeg"
        test_mp4 = os.path.join(tmp, "sample.mp4")
        subprocess.run(
            [
                ff, "-y",
                "-f", "lavfi", "-i", "testsrc=duration=2:size=640x360:rate=24",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                test_mp4,
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        out_vc, msg_vc = compress_videos([test_mp4], ffmpeg_path=ff)
        assert os.path.isfile(out_vc)
        print("[PASS] 视频瘦身:", msg_vc)

        out_mp3, msg_mp3 = extract_audio_mp3([test_mp4], ffmpeg_path=ff)
        assert os.path.isfile(out_mp3) and os.path.getsize(out_mp3) > 1000
        print("[PASS] 提取音频 MP3:", msg_mp3)

        out_gif, msg_gif = video_to_gif([test_mp4], ffmpeg_path=ff)
        assert os.path.isfile(out_gif) and os.path.getsize(out_gif) > 1000
        print("[PASS] 视频转轻量 GIF:", msg_gif)

        # 5. 文件夹一键整理 + 一键撤销恢复测试
        messy = os.path.join(tmp, "messy_dir")
        os.makedirs(messy)
        sample_names = ["a.png", "b.pdf", "c.mp4", "d.zip", "e.py", "f.exe"]
        for fn in sample_names:
            with open(os.path.join(messy, fn), "w", encoding="utf-8") as f:
                f.write("test")
        _, msg_org = organize_folder(messy)
        assert not os.path.exists(os.path.join(messy, "a.png"))
        assert os.path.exists(os.path.join(messy, "01_图片", "a.png"))
        print("[PASS] 文件夹归类:", msg_org)

        _, msg_undo = undo_organize_folder(messy)
        for fn in sample_names:
            assert os.path.isfile(os.path.join(messy, fn)), f"撤销未恢复：{fn}"
        assert not os.path.exists(os.path.join(messy, "01_图片")), "空分类目录未清理"
        print("[PASS] 文件夹撤销恢复:", msg_undo)

        # 6. 文件数字签名与哈希体检测试（使用微软正牌 notepad.exe）
        info = inspect_file_info(r"C:\Windows\System32\notepad.exe")
        assert len(info["sha256"]) == 64 and "有效" in info["sig_status"], f"签名检验异常: {info}"
        print("[PASS] 文件数字签名与哈希体检:", info["sig_status"], "|", info["sha256"][:16] + "...")

        # 7. 多选文件并发聚合锁测试（模拟资源管理器同时拉起 3 个进程）
        worker_code = (
            "import sys, json; sys.path.insert(0, r'" + ROOT + "'); "
            "from contextkit.batch_lock import collect_batch_files; "
            "res = collect_batch_files('test_merge', [sys.argv[1]], wait_ms=300); "
            "print(json.dumps(res, ensure_ascii=False))"
        )
        procs = [
            subprocess.Popen([sys.executable, "-c", worker_code, os.path.join(tmp, f"doc_{i}.pdf")], stdout=subprocess.PIPE, text=True)
            for i in (3, 1, 2)
        ]
        outs = [p.communicate()[0].strip() for p in procs]
        leaders = [o for o in outs if o != "null" and o != ""]
        followers = [o for o in outs if o == "null"]
        assert len(leaders) == 1 and len(followers) == 2, f"聚合锁异常: {outs}"
        assert "doc_1.pdf" in leaders[0] and "doc_2.pdf" in leaders[0] and "doc_3.pdf" in leaders[0]
        print("[PASS] 多选防并发聚合锁: 1 主进程聚合全部 3 个文件，2 从进程静默退出")

        # 8. 截图马赛克与剪贴板直拷测试
        _apply_mosaic(im1, (100, 100, 300, 300), block=12)
        copy_image_to_clipboard(im1)
        print("[PASS] 截图马赛克算法 + Win32 原生剪贴板直拷")

        # 9. HKCU 免管理员二级折叠右键注册 -> 校验 -> 一键无痕卸载测试
        ico = ensure_app_icon()
        assert os.path.isfile(ico)
        cfg = load_config()
        reg_cnt = apply_context_menus(cfg)
        assert reg_cnt >= 10 and is_registered()
        # 校验单菜单合并规则：图片/PDF 菜单内置体检子项、*\shell 使用 AppliesTo 排除专属后缀、桌面不重复注册 DesktopBackground
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\SystemFileAssociations\.pdf\shell\HajimiContextKit_PDF") as k:
            val, _ = winreg.QueryValueEx(k, "SubCommands")
            assert val == ""
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\SystemFileAssociations\.png\shell\HajimiContextKit_Image\shell\90_inspect") as k:
            flags, _ = winreg.QueryValueEx(k, "CommandFlags")
            assert flags == 0x20
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\*\shell\HajimiContextKit_Inspect") as k:
            val, _ = winreg.QueryValueEx(k, "SubCommands")
            applies, _ = winreg.QueryValueEx(k, "AppliesTo")
            assert val == "" and 'NOT System.FileExtension:=".png"' in applies and 'NOT System.FileExtension:=".pdf"' in applies
        try:
            winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\DesktopBackground\shell\HajimiContextKit_Desk")
            raise AssertionError("不应该再单独注册 DesktopBackground，否则桌面会出现两个菜单")
        except FileNotFoundError:
            pass
        rem_cnt = uninstall_context_menus()
        assert rem_cnt == reg_cnt and not is_registered()
        print(f"[PASS] HKCU 免管理员二级菜单注册 ({reg_cnt} 处) 与零残留卸载 ({rem_cnt} 处)")

        print("\n=== ALL 9 END-TO-END TESTS PASSED 100% ===")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    run_all_tests()
