# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置：桌面工作台入口为 desktop.py（pywebview + 本地服务）。
# 说明：仓库的正式启动方式是 start.bat（免安装、按 mtime 编译 TS）。
# 若要冻结成单exe，需同时打包 frontend 静态资源、docs 图片与 examples 算例，
# 使 backend/server.py 中的 ROOT 相对路径在 _MEIPASS 下仍可定位。
import os
from PyInstaller.utils.hooks import collect_data_files

root = os.path.dirname(os.path.abspath(SPEC))

datas = []
for folder in ('frontend', 'docs/images', 'examples'):
    src = os.path.join(root, folder)
    # 保持相对目录结构：frontend/*, docs/images/*, examples/*
    datas.append((src, folder))

a = Analysis(
    ['desktop.py'],
    pathex=[root],
    binaries=[],
    datas=datas,
    hiddenimports=[
        'docx',
        'matplotlib.backends.backend_agg',
        'webview',
        'webview.platforms.edgechromium',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PyQt5', 'PySide6'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='StabilitySystem',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
