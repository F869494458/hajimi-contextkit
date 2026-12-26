# -*- coding: utf-8 -*-
"""
文件体检工具：官方数字签名核验（Authenticode）+ SHA-256 / MD5 哈希 + 路径速复制
零第三方依赖，直接调用 Windows 原生签名验证接口，呼应第 2 期安全习惯！
"""

import ctypes
import hashlib
import json
import os
import subprocess
import tkinter as tk
from typing import Dict

CREATE_NO_WINDOW = 0x08000000


def _human_size(b: int) -> str:
    if b < 1024:
        return f"{b} B"
    if b < 1024 * 1024:
        return f"{b / 1024:.2f} KB"
    if b < 1024 * 1024 * 1024:
        return f"{b / (1024 * 1024):.2f} MB"
    return f"{b / (1024 * 1024 * 1024):.2f} GB"


def inspect_file_info(file_path: str) -> Dict[str, str]:
    p = os.path.abspath(file_path)
    if not os.path.isfile(p):
        raise ValueError("请选择一个具体的文件进行体检。")

    sz = os.path.getsize(p)
    h_sha256 = hashlib.sha256()
    h_md5 = hashlib.md5()
    with open(p, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h_sha256.update(chunk)
            h_md5.update(chunk)

    sig_status = "未签名 / 不支持"
    sig_signer = "无数字签名"
    sig_issuer = "-"
    ps_script = (
        "$p = $env:HAJIMI_INSPECT_FILE; "
        "$s = Get-AuthenticodeSignature -LiteralPath $p -ErrorAction SilentlyContinue; "
        "if ($s) { "
        "  [ordered]@{ "
        "    status = $s.Status.ToString(); "
        "    signer = if ($s.SignerCertificate) { $s.SignerCertificate.Subject } else { '' }; "
        "    issuer = if ($s.SignerCertificate) { $s.SignerCertificate.Issuer } else { '' }; "
        "  } | ConvertTo-Json -Compress "
        "}"
    )
    env = os.environ.copy()
    env["HAJIMI_INSPECT_FILE"] = p
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            timeout=12,
            creationflags=CREATE_NO_WINDOW,
        )
        raw = res.stdout.decode("utf-8", errors="replace").strip()
        if raw.startswith("{"):
            js = json.loads(raw)
            st = js.get("status", "")
            status_map = {
                "Valid": "有效（通过官方数字签名校验）",
                "NotSigned": "未签名（该文件不含数字签名）",
                "HashMismatch": "异常（文件被篡改，签名哈希不匹配！）",
                "NotTrusted": "不受信任（证书链未受系统信任）",
                "UnknownError": "不支持数字签名格式",
            }
            sig_status = status_map.get(st, st or sig_status)
            if js.get("signer"):
                sig_signer = js["signer"]
            if js.get("issuer"):
                sig_issuer = js["issuer"]
    except Exception:
        pass

    return {
        "name": os.path.basename(p),
        "path": p,
        "size": f"{_human_size(sz)} ({sz:,} 字节)",
        "sha256": h_sha256.hexdigest().upper(),
        "md5": h_md5.hexdigest().upper(),
        "sig_status": sig_status,
        "sig_signer": sig_signer,
        "sig_issuer": sig_issuer,
    }


def show_inspect_dialog(file_path: str):
    """弹出清爽深色克制的文件体检报告窗口，支持一键复制 SHA-256 / 路径 / 全部报告。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass

    info = inspect_file_info(file_path)
    root = tk.Tk()
    root.title(f"文件体检报告 · {info['name']}")
    root.configure(bg="#1A1D24")
    root.resizable(False, False)

    w, h = 680, 440
    sw = root.winfo_screenwidth()
    sh = root.winfo_screenheight()
    root.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 2}")
    root.attributes("-topmost", True)

    pad = tk.Frame(root, bg="#1A1D24", padx=22, pady=18)
    pad.pack(fill="both", expand=True)

    is_valid = info["sig_status"].startswith("有效")
    is_bad = info["sig_status"].startswith("异常")
    badge_bg = "#064E3B" if is_valid else ("#7F1D1D" if is_bad else "#2D3342")
    badge_fg = "#6EE7B7" if is_valid else ("#FCA5A5" if is_bad else "#CBD5E1")

    tk.Label(
        pad, text=f"🔍  {info['name']}", bg="#1A1D24", fg="#F8FAFC",
        font=("Microsoft YaHei UI", 13, "bold"), anchor="w"
    ).pack(fill="x")

    tk.Label(
        pad, text=f"数字签名：{info['sig_status']}", bg=badge_bg, fg=badge_fg,
        font=("Microsoft YaHei UI", 10, "bold"), padx=10, pady=6, anchor="w"
    ).pack(fill="x", pady=(10, 12))

    rows = [
        ("签发主体", info["sig_signer"]),
        ("文件大小", info["size"]),
        ("SHA-256", info["sha256"]),
        ("MD5", info["md5"]),
        ("完整路径", info["path"]),
    ]

    for label, val in rows:
        row = tk.Frame(pad, bg="#232834", padx=12, pady=7)
        row.pack(fill="x", pady=3)
        tk.Label(
            row, text=label, width=9, anchor="w", bg="#232834", fg="#94A3B8",
            font=("Microsoft YaHei UI", 9, "bold")
        ).pack(side="left")
        ent = tk.Entry(
            row, bg="#232834", fg="#E2E8F0", relief="flat", readonlybackground="#232834",
            font=("Consolas" if label in ("SHA-256", "MD5") else "Microsoft YaHei UI", 9)
        )
        ent.insert(0, val)
        ent.configure(state="readonly")
        ent.pack(side="left", fill="x", expand=True)

    status_var = tk.StringVar(value="")

    def copy_text(txt: str, tip: str):
        root.clipboard_clear()
        root.clipboard_append(txt)
        root.update()
        status_var.set(f"✓ 已复制{tip}")

    btn_row = tk.Frame(pad, bg="#1A1D24")
    btn_row.pack(fill="x", pady=(14, 0))

    for text, payload, tip in [
        ("复制 SHA-256", info["sha256"], " SHA-256"),
        ("复制文件路径", info["path"], "文件路径"),
        ("复制完整报告", "\n".join(f"{k}: {v}" for k, v in rows), "完整报告"),
    ]:
        tk.Button(
            btn_row, text=text, bg="#2563EB", fg="#FFFFFF", activebackground="#1D4ED8",
            activeforeground="#FFFFFF", relief="flat", padx=12, pady=6, cursor="hand2",
            font=("Microsoft YaHei UI", 9, "bold"),
            command=lambda p=payload, t=tip: copy_text(p, t)
        ).pack(side="left", padx=(0, 8))

    tk.Button(
        btn_row, text="关闭", bg="#334155", fg="#E2E8F0", activebackground="#475569",
        activeforeground="#FFFFFF", relief="flat", padx=14, pady=6, cursor="hand2",
        font=("Microsoft YaHei UI", 9), command=root.destroy
    ).pack(side="right")

    tk.Label(
        pad, textvariable=status_var, bg="#1A1D24", fg="#34D399",
        font=("Microsoft YaHei UI", 9), anchor="w"
    ).pack(fill="x", pady=(8, 0))

    root.bind("<Escape>", lambda e: root.destroy())
    root.mainloop()
