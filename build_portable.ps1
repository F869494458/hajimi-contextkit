# -*- coding: utf-8 -*-
# 一键打包绿色便携版 EXE（源码完全透明，用户亦可本地自行编译核验）
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python -m pip install --upgrade pyinstaller
python -c "from contextkit.registry import ensure_app_icon; print(ensure_app_icon(force=True))"
$ico = "$env:APPDATA\HajimiContextKit\hajimi_contextkit_hd.ico"

python -m PyInstaller `
  --noconfirm `
  --clean `
  --windowed `
  --onedir `
  --name "HajimiContextKit" `
  --icon "$ico" `
  --exclude-module numpy `
  --exclude-module scipy `
  --exclude-module matplotlib `
  --collect-all "pypdfium2" `
  app.py

Write-Output "打包完成：dist\HajimiContextKit\HajimiContextKit.exe"
