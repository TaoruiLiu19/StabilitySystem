# -*- mode: python ; coding: utf-8 -*-
# PyInstaller onedir build for the portable (green) folder.
# The exe and its Python runtime land in dist/稳行绿色版/; static assets and
# algorithm sources are copied next to the exe under resources/ by
# tools/build_green.py after this build finishes (see app/paths.py::resource_root).
import os

root = os.path.dirname(os.path.abspath(SPEC))

# Runtime data shipped inside _internal (webview js/lib, matplotlib mpl-data, etc.)
# are handled by PyInstaller hooks. We only need to make sure the hidden imports
# for the WebView2 (pythonnet/clr) backend are present.
hidden = [
    'webview',
    'webview.platforms.edgechromium',
    'webview.platforms.winforms',
    'clr',
    'clr_loader',
    'docx',
    'ezdxf',
    'matplotlib.backends.backend_agg',
    'packaging',
    'packaging.requirements',
]

a = Analysis(
    ['desktop.py'],
    pathex=[root],
    binaries=[],
    datas=[],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={'matplotlib': {'backends': ['Agg']}},
    runtime_hooks=[],
    # Desktop uses WebView2. Charts and report figures only need PNG.
    excludes=['PyQt5', 'PyQt6', 'PySide2', 'PySide6', 'tkinter',
              'PIL.AvifImagePlugin', 'PIL._avif', 'PIL.WebPImagePlugin', 'PIL._webp',
              'PIL.ImageTk', 'PIL._imagingtk', 'PIL.ImageCms', 'PIL._imagingcms'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='稳行稳定性工作台',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='稳行绿色版',
)
